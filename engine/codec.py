# -*- coding: utf-8 -*-
"""转成 MP3 —— 可选的外挂 ffmpeg

主程序 12 MB，不带转码器。原因很实在：静态编译的 ffmpeg 一个文件就 100 MB，
塞进 exe 会让每个用户都为「多数人用不到」的功能多下 90 MB。所以拆成两件东西：

    Heronry.exe         12 MB     不装组件也能用，只是没有「转成 MP3」
    codec\\ffmpeg.exe    ~100 MB   要转码时自己下，放进软件旁边的 codec 目录

找的顺序不猜、也不乱翻硬盘：
    1. <exe 目录>\\codec\\ffmpeg.exe（codec 下面再套一层 bin\\ 也认）
    2. <exe 目录>\\ffmpeg.exe（解压时直接倒在软件旁边的情况）
    3. PATH 里的 ffmpeg（本来就装过的用户不用再放一份）

转码只出 MP3（libmp3lame 固定码率）。视频文件只取音轨，转完通常只有原视频的
几十分之一，车载、老播放器、剪辑软件都直接认。

两条底线：
  · 组件不在就明确说「没装」，不去猜、不去下、不偷偷联网 —— 下载页由用户自己点开；
  · 转码失败只影响这一个文件，原文件不动（除非用户自己勾了「转完删原文件」）。
"""
import os
import queue
import re
import shutil
import subprocess
import threading

from engine.store import app_dir

AUDIO_EXT = (".m4a", ".mp3", ".aac", ".flac", ".wav", ".ogg", ".opus", ".wma")
VIDEO_EXT = (".mp4", ".webm", ".mov", ".flv", ".mkv", ".ts", ".m4v", ".m4s")
MEDIA_EXT = AUDIO_EXT + VIDEO_EXT

FFMPEG = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
_NO_WIN = 0x08000000 if os.name == "nt" else 0     # CREATE_NO_WINDOW
_MIN_SIZE = 1 << 20                                # 不到 1 MB 的 ffmpeg 是没下完的残片

_DUR = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
_TIME = re.compile(r"time=\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
_VER = re.compile(r"ffmpeg version (\S+)")

_ff = ""          # find() 的缓存
_ver = ""         # version() 的缓存


# ---------- 找组件 ----------
def codec_dir():
    """组件该放的地方：exe 旁边的 codec 目录"""
    return os.path.join(app_dir(), "codec")


def candidates():
    """所有认的位置。界面上照这个说，用户就知道该往哪儿放"""
    root = codec_dir()
    out = [os.path.join(root, FFMPEG),
           os.path.join(root, "bin", FFMPEG),
           os.path.join(app_dir(), FFMPEG)]
    # 解压时常见多套一层：codec\ffmpeg-9.0.2-essentials_build\bin\ffmpeg.exe
    if os.path.isdir(root):
        for dp, _dn, fn in os.walk(root):
            if os.path.normcase(dp) == os.path.normcase(root):
                continue
            for f in fn:
                if f.lower() == FFMPEG.lower():
                    out.append(os.path.join(dp, f))
            if len(out) > 16:
                break
    return out


def find(refresh=False):
    """返回 ffmpeg 的完整路径，没装返回空串（不抛异常）"""
    global _ff
    if _ff and not refresh and os.path.isfile(_ff):
        return _ff
    _ff = ""
    for p in candidates():
        try:
            if os.path.isfile(p) and os.path.getsize(p) >= _MIN_SIZE:
                _ff = p
                return p
        except Exception:
            continue
    w = shutil.which("ffmpeg")
    if w:
        _ff = w
        return w
    return ""


def version(ff="", refresh=False):
    """组件版本号（「9.0.2」这种），取不到返回空串"""
    global _ver
    if _ver and not refresh:
        return _ver
    ff = ff or find()
    if not ff:
        return ""
    try:
        r = subprocess.run([ff, "-hide_banner", "-version"], capture_output=True,
                           timeout=8, creationflags=_NO_WIN)
        txt = (r.stdout or b"").decode("utf-8", "replace")
        m = _VER.search(txt)
        if m:
            _ver = m.group(1).split("-")[0]
    except Exception:
        pass
    return _ver


def can_do(path):
    """这个文件能不能转（认扩展名；mp3 本来就是，不重复编码）"""
    ext = os.path.splitext(str(path or ""))[1].lower()
    return ext in MEDIA_EXT and ext != ".mp3"


def mp3_path(src):
    """同名 .mp3；已经有了就 (2)、(3)…… 绝不覆盖别人的文件"""
    base = os.path.splitext(src)[0]
    p = base + ".mp3"
    if not os.path.exists(p):
        return p
    for i in range(2, 1000):
        q = "%s(%d).mp3" % (base, i)
        if not os.path.exists(q):
            return q
    return base + ".mp3"


def _hms(m):
    try:
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    except Exception:
        return 0.0


def _rm(p):
    try:
        if p and os.path.exists(p):
            os.remove(p)
    except Exception:
        pass


# ---------- 转一个文件 ----------
def transcode(src, dst, kbps=192, progress=None, stop=None, ffmpeg=""):
    """把一个文件转成 MP3，返回落盘路径；失败抛 RuntimeError

    progress(ratio, 已转秒数, 总秒数) 每行日志回一次；stop 是 threading.Event，
    置位后立刻掐掉 ffmpeg（同时删掉 .part，不留半截文件）。
    """
    ff = ffmpeg or find()
    if not ff:
        raise RuntimeError("没装转码组件")
    if not src or not os.path.isfile(src):
        raise RuntimeError("源文件不在了")
    if not dst:
        raise RuntimeError("没有输出路径")
    if os.path.normcase(os.path.abspath(src)) == os.path.normcase(os.path.abspath(dst)):
        raise RuntimeError("输出会覆盖源文件")
    d = os.path.dirname(dst)
    if d:
        try:
            os.makedirs(d, exist_ok=True)
        except Exception:
            pass

    tmp = dst + ".part"
    _rm(tmp)
    # -f mp3：临时文件名是 .part，不显式给容器 ffmpeg 认不出来
    cmd = [ff, "-hide_banner", "-nostdin", "-y", "-stats",
           "-i", src,
           "-vn",                       # 视频文件只要声音
           "-map", "0:a:0",             # 明确要第一条音轨：没有音轨就报错，别静默出空文件
           "-c:a", "libmp3lame",
           "-b:a", "%dk" % int(kbps),
           "-id3v2_version", "3",
           "-map_metadata", "0",        # 标题、作者这些标签一起带过去
           "-f", "mp3", tmp]

    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                            universal_newlines=True, encoding="utf-8",
                            errors="replace", bufsize=1, creationflags=_NO_WIN)
    total, tail = 0.0, []
    stopped = False
    try:
        for line in proc.stderr:
            line = (line or "").strip()
            if line:
                tail.append(line)
                if len(tail) > 14:
                    tail.pop(0)
            if stop is not None and stop.is_set():
                stopped = True
                break
            if not total:
                m = _DUR.search(line)
                if m:
                    total = _hms(m)
                continue
            m = _TIME.search(line)
            if m and progress:
                try:
                    cur = _hms(m)
                    progress(min(1.0, cur / total) if total else 0.0, cur, total)
                except Exception:
                    pass
    finally:
        try:
            proc.stderr.close()
        except Exception:
            pass
        if stopped:
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        else:
            try:
                proc.wait(timeout=1800)
            except Exception:
                pass

    if stopped:
        _rm(tmp)
        raise RuntimeError("已取消")
    size = 0
    try:
        size = os.path.getsize(tmp)
    except Exception:
        size = 0
    if proc.returncode != 0 or size < 2048:
        _rm(tmp)
        msg = " / ".join(tail[-3:])
        low = msg.lower()
        # 「没有音轨」有好几种说法，归根到底都是一件事：这个文件里没声音
        if ("matches no streams" in low or "does not contain any stream" in low
                or ("0:a:" in low and "invalid argument" in low)
                or "stream specifier" in low):
            raise RuntimeError("这个文件里没有音轨")
        raise RuntimeError(msg[:280] or ("ffmpeg 返回 %s" % proc.returncode))
    os.replace(tmp, dst)
    return dst


# ---------- 排队转（不挡界面） ----------
class Transcoder:
    """一条后台线程按顺序转；转码吃 CPU 和磁盘，并发只会把下载也拖慢"""

    def __init__(self, on_start=None, on_progress=None, on_done=None,
                 on_fail=None):
        self.on_start = on_start or (lambda src, dst: None)
        self.on_progress = on_progress or (lambda src, r, cur, total: None)
        self.on_done = on_done or (lambda src, dst, keep: None)
        self.on_fail = on_fail or (lambda src, err: None)
        self._q = queue.Queue()
        self._stop = threading.Event()
        self._th = None
        self._lock = threading.Lock()
        self._busy = ""          # 正在转的那个（normcase 全路径）
        self._wait = []          # 排着队的（同一个文件别排两遍）
        self.tag = ""            # 由调用方挂上去（"auto" / "manual"），回调用得到

    # ---------- 提交 ----------
    def submit(self, src, kbps=192, keep=True, ffmpeg="", tag=""):
        """排一条；同一文件重复提交返回 False"""
        try:
            low = os.path.normcase(os.path.abspath(src))
        except Exception:
            return False
        with self._lock:
            if low == self._busy or low in self._wait:
                return False
            self._wait.append(low)
        self._ensure()
        self._q.put((src, int(kbps or 192), bool(keep), ffmpeg or "", tag or ""))
        return True

    def pending(self):
        with self._lock:
            return len(self._wait) + (1 if self._busy else 0)

    def busy_name(self):
        with self._lock:
            return os.path.basename(self._busy) if self._busy else ""

    # ---------- 线程 ----------
    def _ensure(self):
        if self._th is not None and self._th.is_alive():
            return
        self._stop.clear()
        self._th = threading.Thread(target=self._run, daemon=True)
        self._th.start()

    def _run(self):
        while not self._stop.is_set():
            try:
                task = self._q.get(timeout=0.5)
            except queue.Empty:
                continue
            if task is None:
                return
            src, kbps, keep, ff, tag = task
            try:
                low = os.path.normcase(os.path.abspath(src))
            except Exception:
                low = src
            with self._lock:
                self._busy = low
                try:
                    self._wait.remove(low)
                except ValueError:
                    pass
            dst = ""
            try:
                if not can_do(src):
                    raise RuntimeError("这个格式不用转")
                dst = mp3_path(src)
                try:
                    self.on_start(src, dst)
                except Exception:
                    pass
                transcode(src, dst, kbps, stop=self._stop, ffmpeg=ff,
                          progress=lambda r, cur, total, _s=src:
                          self.on_progress(_s, r, cur, total))
                if not keep:
                    _rm(src)
                try:
                    self.on_done(src, dst, keep)
                except Exception:
                    pass
            except Exception as e:
                try:
                    self.on_fail(src, str(e) or e.__class__.__name__)
                except Exception:
                    pass
            finally:
                with self._lock:
                    self._busy = ""

    def stop(self):
        """掐掉当前这条并退出线程（关窗口时调）"""
        self._stop.set()
        try:
            self._q.put(None)
        except Exception:
            pass

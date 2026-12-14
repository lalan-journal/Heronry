# -*- coding: utf-8 -*-
"""转成 MP3 —— ffmpeg 内置在 exe 尾部，第一次用到才解出来

ffmpeg.exe 有 100 MB，压进包只有 37 MB。做法是把它「贴」在 exe 的最后面：
PyInstaller 的启动器是从文件尾往前找自己的包头，多挂一截照样认（实测过），
运行时按包尾那 80 字节页脚定位、边拷边校验，解到 codec 目录 —— 只解一次。

    Heronry.exe    ~52 MB    一个文件，转码能力就在里面（ffmpeg 压着放）
    codec\\ffmpeg.exe         第一次转码时自动解出（约 100 MB），之后离线可用

两件不做的事，各有理由：
  · 不在启动时解 —— 多数人不用转码，没必要每次开软件都往磁盘写 100 MB；
  · 不塞进 PyInstaller 归档 —— onefile 每次启动都要把归档整个解到临时目录，
    挂上 100 MB 的 ffmpeg 就是每次开窗都慢一两秒。

找的顺序不猜、也不乱翻硬盘：
    1. <数据目录>\\codec\\ffmpeg.exe（默认 %LOCALAPPDATA%\\Heronry\\codec；
       codec 下面再套一层 bin\\ 也认）
    2. <exe 目录>\\codec\\ffmpeg.exe（旧版解在这儿，升级上来的照旧认）
    3. 上面两处的 ffmpeg.exe（有人习惯直接丢旁边）
    4. PATH 里的 ffmpeg（本来就装过的用户不用再解一份）

转码只出 MP3（libmp3lame 固定码率）。视频文件只取音轨，转完通常只有原视频的
几十分之一，车载、老播放器、剪辑软件都直接认。

三条底线：
  · 全离线：解包只读自己这个 exe，不联网、不下载、不传任何东西；
  · 组件实在解不出来就明确说「没找到」，让人手动放一个，不假装能转；
  · 转码失败只影响这一个文件，原文件不动（除非用户自己关了「保留原文件」）。
"""
import hashlib
import os
import queue
import re
import shutil
import struct
import subprocess
import sys
import threading
import time

from engine.store import app_dir, data_dir

AUDIO_EXT = (".m4a", ".mp3", ".aac", ".flac", ".wav", ".ogg", ".opus", ".wma")
VIDEO_EXT = (".mp4", ".webm", ".mov", ".flv", ".mkv", ".ts", ".m4v", ".m4s")
MEDIA_EXT = AUDIO_EXT + VIDEO_EXT

FFMPEG = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
_NO_WIN = 0x08000000 if os.name == "nt" else 0     # CREATE_NO_WINDOW
_MIN_SIZE = 1 << 20                                # 不到 1 MB 的 ffmpeg 是没下完的残片

# 贴在 exe 尾部的页脚：魔数 + 压缩长度 + 原始长度 + sha256(原文)，共 88 字节
PAY_MAGIC = b"HRNCODEC"
PAY_FOOT = 88
_CHUNK = 1 << 20

_DUR = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
_TIME = re.compile(r"time=\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
_VER = re.compile(r"ffmpeg version (\S+)")

_ff = ""          # find() 的缓存
_ver = ""         # version() 的缓存


# ---------- 找组件 ----------
def codec_dir():
    """组件该放的地方：数据目录下的 codec（不往桌面写 100 MB）"""
    return os.path.join(data_dir(), "codec")


def local_dir():
    """exe 放在只读地方（U 盘、Program Files）时的退路：用户自己的目录"""
    base = (os.environ.get("LOCALAPPDATA")
            or os.environ.get("APPDATA")
            or os.path.expanduser("~"))
    return os.path.join(base, "Heronry", "codec")


def candidates():
    """所有认的位置。界面上照这个说，用户就知道该往哪儿放"""
    root = codec_dir()
    loc = local_dir()
    old = os.path.join(app_dir(), "codec")
    out = [os.path.join(root, FFMPEG),
           os.path.join(root, "bin", FFMPEG),
           os.path.join(old, FFMPEG),
           os.path.join(old, "bin", FFMPEG),
           os.path.join(loc, FFMPEG),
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


# ---------- exe 里带的那份组件（deflate 压着放，解的时候再还原） ----------
def _self_exe():
    """自己的 exe；源码运行时没有可解的东西"""
    if getattr(sys, "frozen", False):
        return sys.executable or ""
    return ""


def payload_info():
    """返回 {"off","packed","raw","sha256"}；没有内置载荷返回 None

    只读最后 88 字节，不翻整个文件 —— 50 MB 的 exe 每次开窗都扫一遍没意义。
    """
    exe = _self_exe()
    if not exe:
        return None
    try:
        total = os.path.getsize(exe)
        if total <= PAY_FOOT + _MIN_SIZE:
            return None
        with open(exe, "rb") as f:
            f.seek(total - PAY_FOOT)
            foot = f.read(PAY_FOOT)
    except Exception:
        return None
    if len(foot) != PAY_FOOT or foot[:8] != PAY_MAGIC:
        return None
    try:
        packed, raw = struct.unpack("<QQ", foot[8:24])
        digest = foot[24:].decode("ascii", "replace").strip().lower()
    except Exception:
        return None
    off = total - PAY_FOOT - packed
    if (packed < 1024 or raw < _MIN_SIZE or off <= 0 or len(digest) != 64
            or packed > raw * 2):
        return None
    return {"off": off, "packed": packed, "raw": raw, "sha256": digest}


def has_payload():
    """这个 exe 里带没带组件（源码运行时永远 False）"""
    return payload_info() is not None


def payload_size():
    """组件在 exe 里占多少字节（压着的）"""
    info = payload_info()
    return info["packed"] if info else 0


def payload_raw():
    """组件解出来以后多大"""
    info = payload_info()
    return info["raw"] if info else 0


def unpack(dst="", progress=None, stop=None):
    """把内置组件解到 dst（默认 codec\\ffmpeg.exe）：边解压边校验

    progress(0~1)；stop 是 threading.Event（关窗口时置位）。
    先写 .part 再改名 —— 解到一半被打断不会留下一个「看着像能用」的半截文件。
    """
    import zlib
    info = payload_info()
    if not info:
        raise RuntimeError("这个包里没有内置组件")
    off, packed, raw, digest = info["off"], info["packed"], info["raw"], info["sha256"]
    dst = dst or os.path.join(codec_dir(), FFMPEG)
    try:
        if (os.path.isfile(dst) and os.path.getsize(dst) == raw
                and dst.lower().endswith(FFMPEG.lower())):
            return dst                      # 已经解好了，别再写 100 MB
    except Exception:
        pass
    d = os.path.dirname(dst)
    if d:
        os.makedirs(d, exist_ok=True)
    tmp = dst + ".part"
    _rm(tmp)
    h = hashlib.sha256()
    done = 0
    try:
        dec = zlib.decompressobj(-15)       # 裸 deflate，没有 zlib 包头
        with open(_self_exe(), "rb") as src, open(tmp, "wb") as out:
            src.seek(off)
            left = packed
            while left > 0:
                if stop is not None and stop.is_set():
                    raise RuntimeError("已取消")
                blob = src.read(min(_CHUNK, left))
                if not blob:
                    break
                left -= len(blob)
                chunk = dec.decompress(blob)
                if chunk:
                    out.write(chunk)
                    h.update(chunk)
                    done += len(chunk)
                if progress:
                    try:
                        progress(min(1.0, done / float(raw)))
                    except Exception:
                        pass
            tail = dec.flush()
            if tail:
                out.write(tail)
                h.update(tail)
                done += len(tail)
    except Exception:
        _rm(tmp)
        raise
    if done != raw or h.hexdigest() != digest:
        _rm(tmp)
        raise RuntimeError("内置组件校验不对（可能被杀毒软件动过）")
    os.replace(tmp, dst)
    return dst


def ensure(progress=None, stop=None):
    """要用 ffmpeg 之前的准备：已经能找到就直接用，否则从自己 exe 里解一份

    返回可用路径，实在没有返回空串。解不出来不抛异常 —— 调用方按「没有」处理，
    别让转码队列因为一个 IO 问题整条挂掉。
    """
    ff = find()
    if ff:
        return ff
    if not has_payload():
        return ""
    for d in (codec_dir(), local_dir()):
        try:
            dst = unpack(os.path.join(d, FFMPEG), progress=progress, stop=stop)
        except Exception:
            if stop is not None and stop.is_set():
                return ""
            continue
        _ff_reset()
        ff = find(refresh=True)
        if ff:
            version(refresh=True)
            return ff
    return ""


def _ff_reset():
    global _ff, _ver
    _ff = ""
    _ver = ""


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


def mp3_path_in(folder, src):
    """输出到指定目录里，沿用源文件名；重名同样加 (2)、(3)，绝不覆盖"""
    base = os.path.splitext(os.path.basename(src))[0]
    p = os.path.join(folder, base + ".mp3")
    if not os.path.exists(p):
        return p
    for i in range(2, 1000):
        q = os.path.join(folder, "%s(%d).mp3" % (base, i))
        if not os.path.exists(q):
            return q
    return p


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
def transcode(src, dst, kbps=192, progress=None, stop=None, ffmpeg="",
              loudnorm=False):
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
           "-map", "0:a:0"]             # 明确要第一条音轨：没有音轨就报错，别静默出空文件
    if loudnorm:
        # 单遍响度统一。-16 LUFS 是播客 / 车机「听得清又不炸」的常用目标；
        # TP=-1.5 留一点峰值余量，LRA=11 别把一段安静的开场压得跟正文一样响。
        # 两遍（先量再压）更准，但要整首跑两遍，对「批量转一堆播客」不值。
        cmd += ["-af", "loudnorm=I=-16:TP=-1.5:LRA=11"]
    cmd += ["-c:a", "libmp3lame",
            "-b:a", "%dk" % int(kbps),
            "-id3v2_version", "3",
            "-map_metadata", "0",       # 标题、作者这些标签一起带过去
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
                 on_fail=None, on_prep=None):
        self.on_start = on_start or (lambda src, dst: None)
        # on_prep(0~1)：第一次转码时把内置组件解出来，界面照这个显示进度
        self.on_prep = on_prep or (lambda ratio: None)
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
    def submit(self, src, kbps=192, keep=True, ffmpeg="", tag="", out_dir="",
               loudnorm=False):
        """排一条；同一文件重复提交返回 False

        out_dir 空着 = 写在源文件旁边（下载完就地转）；
        给了目录 = 那个目录里同名落盘（批量转窗用）；
        loudnorm=True 顺手做响度统一（-16 LUFS，车机 / 手机听播客省得老调音量）
        """
        try:
            low = os.path.normcase(os.path.abspath(src))
        except Exception:
            return False
        # 同一个文件、不同响度设置是两条活：不加这个后缀，第二次提交会被当成重复
        sk = low + ("|ln" if loudnorm else "")
        with self._lock:
            if sk == self._busy or sk in self._wait:
                return False
            self._wait.append(sk)
        self._ensure()
        self._q.put((src, int(kbps or 192), bool(keep), ffmpeg or "", tag or "",
                     out_dir or "", bool(loudnorm)))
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
            src, kbps, keep, ff, tag, out_dir, loudnorm = task
            try:
                low = os.path.normcase(os.path.abspath(src)) + ("|ln" if loudnorm else "")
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
                if not ff:
                    ff = ensure(progress=self.on_prep, stop=self._stop)
                    if not ff:
                        raise RuntimeError("转码组件没能就位")
                dst = (mp3_path_in(out_dir, src) if out_dir else mp3_path(src))
                try:
                    self.on_start(src, dst)
                except Exception:
                    pass
                transcode(src, dst, kbps, stop=self._stop, ffmpeg=ff,
                          loudnorm=loudnorm,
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


# ---------- 合流（B 站 1080P 以上才用得到） ----------
def merge(video, audio, out, stop=None, ffmpeg="", timeout=1800):
    """把分离的画面轨和声音轨合成一个 mp4，返回落盘路径；失败抛 RuntimeError

    B 站 1080P 及以上给的是两条流：一条纯画面、一条纯声音，各自是能从中间
    切片的 fMP4。两条下完必须合起来才是能播的文件 —— 这也是以前这一版
    只做到 720P 的原因（720P 走另一条通道，给的就是整段带音轨的 mp4）。

    用 -c copy：不重新编码，所以不掉画质，350 MB 的片子也就一两秒。
    """
    ff = ffmpeg or find()
    if not ff:
        raise RuntimeError("没装转码组件")
    for p in (video, audio):
        if not p or not os.path.isfile(p):
            raise RuntimeError("合并的输入文件不在了")
    if not out:
        raise RuntimeError("没有输出路径")
    d = os.path.dirname(out)
    if d:
        try:
            os.makedirs(d, exist_ok=True)
        except Exception:
            pass
    tmp = out + ".part"
    _rm(tmp)
    cmd = [ff, "-hide_banner", "-nostdin", "-y",
           "-i", video, "-i", audio,
           "-map", "0:v:0", "-map", "1:a:0",
           "-c", "copy", "-movflags", "+faststart",
           "-f", "mp4", tmp]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                            creationflags=_NO_WIN)
    stopped = False
    try:
        t0 = time.time()
        while proc.poll() is None:
            if stop is not None and stop.is_set():
                stopped = True
                break
            if time.time() - t0 > timeout:
                stopped = True
                break
            time.sleep(0.15)
    finally:
        if stopped and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        try:
            err = (proc.stderr.read() or b"").decode("utf-8", "replace")
            proc.stderr.close()
        except Exception:
            err = ""
    if stopped:
        _rm(tmp)
        raise RuntimeError("已取消")
    size = os.path.getsize(tmp) if os.path.exists(tmp) else 0
    if proc.returncode != 0 or size < 16384:
        _rm(tmp)
        tail = [l for l in err.strip().splitlines() if l.strip()][-3:]
        raise RuntimeError("合并失败：%s" % (" / ".join(tail)[:140] or "未知原因"))
    os.replace(tmp, out)
    return out

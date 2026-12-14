# -*- coding: utf-8 -*-
"""本地播放：用 Windows 自带的 MCI 播，不引入任何音频库

为什么是 MCI：
- 装不了包（本机 pip 全挂过），也不该为「试听一下」给 exe 塞 20 MB 音频库
- MCI 是系统自带（winmm.dll），需求只有「播 / 停 / 拖 / 音量 / 循环」，它都有
- 实测：mp3 直开（77260 ms 的文件，seek to 5000 立刻生效），m4a 打不开（错误码 277）
- **MCI 的设备别名是按线程的**：子线程 open 的设备，主线程一问就是
  「指定的设备未打开」→ 整条播放通道收在一条专用线程里，界面只读快照

m4a / flac / aac 这些不认的格式，先用内置 ffmpeg 转一份**临时 mp3** 再播 ——
放在数据目录的 _play 里，切歌或关软件就删，不进你的下载文件夹。
转一份 40 分钟的播客要几秒，所以界面要先说「正在准备」，别装成秒开。

刻意不做：十段均衡器、无缝衔接、读几十种格式。均衡器要 Web Audio 或实时 DSP，
那是网页内核的活（闲听干这个），塞进 tkinter 只会两边都变差。
"""

import ctypes
import hashlib
import os
import queue
import random
import subprocess
import threading
from ctypes import wintypes

# 能被 MCI 直接播的（不用转）
DIRECT_EXT = (".mp3", ".wav")

# 会进播放队列的（其余一律当不是音频）
AUDIO_EXT = (".mp3", ".m4a", ".m4b", ".aac", ".wav", ".flac", ".ogg", ".opus", ".wma")

# 需要先转成临时 mp3 才能播的
RENDER_EXT = AUDIO_EXT  # 除了 DIRECT_EXT 之外的那些

# 倍速档位。MCI 自己不能变速，atempo 单级只认 0.5~2.0 —— 正好都在里面，
# 不用链两段。转一份 40 分钟的播客大约十几秒，切回 1.0 倍不用转。
RATES = (1.0, 1.25, 1.5, 1.75, 2.0)

_NOWIN = 0x08000000 if os.name == "nt" else 0

_mci = None


def _api():
    """取 mciSendStringW；非 Windows 或取不到就返回 None（调用方按「播不了」处理）"""
    global _mci
    if _mci is not None:
        return _mci or None
    try:
        fn = ctypes.windll.winmm.mciSendStringW
        fn.argtypes = (wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.UINT, wintypes.HWND)
        fn.restype = wintypes.DWORD
        _mci = fn
        return fn
    except Exception:
        _mci = False
        return None


def _err_text(code):
    try:
        buf = ctypes.create_unicode_buffer(512)
        ctypes.windll.winmm.mciGetErrorStringW(int(code), buf, 512)
        return buf.value or ("MCI %s" % code)
    except Exception:
        return "MCI %s" % code


def friendly(code):
    """把 MCI 的错误码翻成人话：这两个码最常见，其余原样给出去"""
    # 277 = MCIERR_CANNOT_LOAD_DRIVER，263 = MCIERR_DEVICE_NOT_INSTALLED
    if int(code) in (263, 277, 275):
        return "（这个格式系统播放器不认，需要先转成临时 mp3）"
    return "（%s）" % _err_text(code)


def is_audio(path):
    return os.path.splitext(str(path or ""))[1].lower() in AUDIO_EXT


def available():
    """这台机器能不能播（就是 MCI 在不在）"""
    return _api() is not None


def list_audio(folder, recursive=True):
    """把文件夹里的音频按名字排好；用来「听下载目录」"""
    out = []
    try:
        if recursive:
            for root, _dirs, files in os.walk(folder):
                for f in files:
                    if os.path.splitext(f)[1].lower() in AUDIO_EXT:
                        out.append(os.path.join(root, f))
        else:
            for f in os.listdir(folder):
                p = os.path.join(folder, f)
                if os.path.isfile(p) and os.path.splitext(f)[1].lower() in AUDIO_EXT:
                    out.append(p)
    except Exception:
        return []
    out.sort(key=lambda p: (os.path.basename(p).lower(), p.lower()))
    return out


class Player:
    """一条常驻线程管着 MCI：播 / 停 / 拖 / 音量 / 换歌全在里面排队

    对外两套口子：
      · 命令（阻塞等结果，毫秒级）：prepare / play / pause / resume / toggle /
        stop / seek / set_volume / close / sweep
      · 状态（读快照，永不阻塞）：position / duration / mode / is_playing / snapshot

    快照由那条线程每 150ms 刷一次，界面刷新永远拿得到东西，不会因为正在
    转一个 40 分钟的 m4a 就把进度条冻住。
    """

    def __init__(self, tmp_dir, ffmpeg_getter=None, alias="hrnPly", log=None):
        self.tmp_dir = tmp_dir
        self.ffmpeg_getter = ffmpeg_getter or (lambda: "")
        self.alias = alias
        self.log = log or (lambda s: None)
        self.path = ""            # 用户点的那个源文件
        self.playing_file = ""    # 实际交给 MCI 的（可能是临时 mp3）
        self._temp = ""
        self._dur = 0
        self.rate = 1.0           # 当前倍速（界面按它换算内容时间）
        self._vol = 800           # 0~1000，MCI 的口径
        self._opened = False
        self._lock = threading.Lock()
        self._snap = {"path": "", "pos": 0, "dur": 0, "mode": "",
                      "playing": False, "opened": False}
        self._q = queue.Queue()
        self._alive = True
        self._th = threading.Thread(target=self._loop, name="heronry-player",
                                    daemon=True)
        self._th.start()

    # ---------- 线程 ----------
    def _loop(self):
        while True:
            try:
                fn, box = self._q.get(timeout=0.15)
            except queue.Empty:
                self._heartbeat()
                continue
            if fn is None:                 # 收工
                self._heartbeat()
                box["ev"].set()
                return
            try:
                box["val"] = fn()
            except Exception as e:
                box["err"] = e
            finally:
                self._heartbeat()          # 先刷快照再放行，调用方读到的就是新的
                box["ev"].set()

    def _call(self, fn, timeout=3.0):
        """往播放线程投一条命令并等它做完；超时返回 None（界面用旧快照顶上）"""
        box = {"ev": threading.Event(), "val": None, "err": None}
        try:
            self._q.put((fn, box))
        except Exception:
            return None
        if not box["ev"].wait(timeout):
            return None
        if box["err"] is not None:
            raise box["err"]
        return box["val"]

    def _heartbeat(self):
        snap = {"path": self.path, "pos": 0, "dur": self._dur,
                "mode": "", "playing": False, "opened": self._opened}
        if self._opened:
            m = self._mode_raw()
            snap["mode"] = m
            snap["playing"] = (m == "playing")
            if m:
                snap["pos"] = self._pos_raw()
                if not self._dur:
                    self._dur = self._length()
                snap["dur"] = self._dur
        with self._lock:
            self._snap = snap

    # ---------- 底层（只在这条线程里调） ----------
    def _cmd(self, cmd):
        fn = _api()
        if not fn:
            return False, "这台机器没有 MCI（播不了）"
        buf = ctypes.create_unicode_buffer(512)
        code = fn(cmd, buf, 512, None)
        if code:
            return False, _err_text(code)
        return True, buf.value

    def _mode_raw(self):
        ok, val = self._cmd("status %s mode" % self.alias)
        return (val or "").strip() if ok else ""

    def _pos_raw(self):
        ok, val = self._cmd("status %s position" % self.alias)
        try:
            return int(val) if ok else 0
        except Exception:
            return 0

    def _length(self):
        ok, val = self._cmd("status %s length" % self.alias)
        try:
            return int(val) if ok else 0
        except Exception:
            return 0

    def _close_mci(self):
        if self._opened:
            self._cmd("close %s" % self.alias)
            self._opened = False

    def _drop_temp(self):
        """删掉上一首留下的临时 mp3 —— 缓存只在「这一首」有效"""
        p, self._temp = self._temp, ""
        if p:
            try:
                if os.path.exists(p):
                    os.remove(p)
            except Exception:
                pass

    def _open_mci(self, target):
        ok, err = self._cmd('open "%s" alias %s' % (target, self.alias))
        if not ok:
            ok2, err2 = self._cmd('open "%s" type mpegvideo alias %s' % (target, self.alias))
            if not ok2:
                return False, "打不开：%s" % (err or err2)
        self._opened = True
        return True, ""

    # ---------- 准备（可能要几秒，由调用方放在后台线程） ----------
    def _prepare(self, path, stop=None, on_step=None, rate=1.0):
        say = on_step or (lambda s: None)
        self._close()
        if not path or not os.path.isfile(path):
            return False, "文件不在了"
        self.path = path
        say("打开")
        ext = os.path.splitext(path)[1].lower()
        target = path
        note = ""
        try:
            rate = float(rate or 1.0)
        except Exception:
            rate = 1.0
        if rate not in RATES:
            rate = 1.0
        self.rate = rate
        # 倍速只能靠 pre-render：MCI 放什么就是什么，改不了速率
        if ext not in DIRECT_EXT or rate != 1.0:
            say(("按 %g 倍速转一份" % rate) if rate != 1.0 else "转临时文件")
            ok, target, note = self._render(path, stop, rate=rate)
            if not ok:
                self.path = ""
                return False, note
            self._temp = target
        say("就位")
        ok, err = self._open_mci(target)
        if not ok and ext in DIRECT_EXT and rate == 1.0:
            # 直开失败：有的 mp3 头不规整，转一份再试一次
            say("转临时文件")
            ok2, target, note = self._render(path, stop, rate=rate)
            if ok2:
                self._temp = target
                ok, err = self._open_mci(target)
                if ok:
                    note = "原文件头不规整，转了一份临时 mp3 播的"
        if not ok:
            self.path = ""
            self._drop_temp()
            return False, err
        self.playing_file = target
        self._dur = self._length()
        if self._vol != 800:
            self._cmd("setaudio %s volume to %d" % (self.alias, self._vol))
        return True, note

    def _render(self, src, stop=None, kbps=128, rate=1.0):
        """把任意音频转成临时 mp3；返回 (ok, 路径 或 错误话, 说明)"""
        try:
            os.makedirs(self.tmp_dir, exist_ok=True)
        except Exception as e:
            return False, "建不了临时目录：%s" % e, ""
        ff = self.ffmpeg_getter() or ""
        if not ff:
            return False, "需要转码组件（第一次会解出来，稍等再点）", ""
        key = hashlib.sha1(("%s|%d|%d" % (
            os.path.normcase(os.path.abspath(src)),
            os.path.getsize(src) if os.path.isfile(src) else 0,
            int(os.path.getmtime(src)) if os.path.isfile(src) else 0)
        ).encode("utf-8")).hexdigest()[:12]
        tag = "" if rate == 1.0 else "_x" + ("%g" % rate).replace(".", "")
        dst = os.path.join(self.tmp_dir, "p%s%s.mp3" % (key, tag))
        if os.path.isfile(dst) and os.path.getsize(dst) > 1024:
            return True, dst, "已就绪"
        tmp = dst + ".part"
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except Exception:
            pass
        cmd = [ff, "-hide_banner", "-nostdin", "-y",
               "-i", src, "-vn", "-map", "0:a:0"]
        if rate != 1.0:
            # atempo 变速不变调；单级上限 2.0，档位都在里面
            cmd += ["-af", "atempo=%g" % rate]
        cmd += ["-c:a", "libmp3lame", "-b:a", "%dk" % int(kbps),
                "-f", "mp3", tmp]
        try:
            p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.PIPE, universal_newlines=True,
                                 encoding="utf-8", errors="replace",
                                 creationflags=_NOWIN)
        except Exception as e:
            return False, "转不了：%s" % e, ""
        tail = []
        try:
            for line in p.stderr:
                line = (line or "").strip()
                if line:
                    tail.append(line)
                    if len(tail) > 8:
                        tail.pop(0)
                if stop is not None and stop.is_set():
                    try:
                        p.terminate()
                    except Exception:
                        pass
                    break
        finally:
            try:
                p.stderr.close()
            except Exception:
                pass
            p.wait()
        if not (os.path.isfile(tmp) and os.path.getsize(tmp) > 1024):
            msg = " / ".join(tail[-3:])[:200] or "转不出来"
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
            except Exception:
                pass
            return False, msg, ""
        try:
            os.replace(tmp, dst)
        except Exception as e:
            return False, "写不进临时目录：%s" % e, ""
        return True, dst, ("按 %g 倍速转了一份临时 mp3（原文件不动）" % rate
                           if rate != 1.0 else "转了一份临时 mp3（原文件不动）")

    # ---------- 命令 ----------
    def prepare(self, path, stop=None, on_step=None, rate=1.0):
        """返回 (ok, note)。ok 后文件已交给 MCI 打开，但不自动播

        rate 不是 1.0 时先用 ffmpeg 转一份变速的临时 mp3（十几秒），
        转出来的时长是 原时长/rate，调用方换算播放位置时要按这个来。
        """
        try:
            return self._call(lambda: self._prepare(path, stop, on_step, rate),
                              timeout=1800) or (False, "没准备好")
        except Exception as e:
            return False, str(e) or e.__class__.__name__

    def play(self):
        return bool(self._call(lambda: self._cmd("play %s" % self.alias)[0]))

    def play_from(self, ms):
        return bool(self._call(lambda: (
            self._cmd("seek %s to %d" % (self.alias, max(0, int(ms)))),
            self._cmd("play %s" % self.alias))[1][0]))

    def pause(self):
        return bool(self._call(lambda: self._cmd("pause %s" % self.alias)[0]))

    def resume(self):
        return bool(self._call(lambda: self._cmd("resume %s" % self.alias)[0]))

    def toggle(self):
        return bool(self._call(self._toggle))

    def _toggle(self):
        m = self._mode_raw()
        if m == "playing":
            return self._cmd("pause %s" % self.alias)[0]
        if m == "paused":
            return self._cmd("resume %s" % self.alias)[0]
        return self._cmd("play %s" % self.alias)[0]

    def stop(self):
        def go():
            if not self._opened:
                return False
            ok = self._cmd("stop %s" % self.alias)[0]
            self._cmd("seek %s to 0" % self.alias)
            return ok
        return bool(self._call(go))

    def seek(self, ms):
        def go():
            if not self._opened:
                return False
            dur = self._dur or self._length()
            ms2 = max(0, min(int(ms), max(0, dur - 120)))
            if self._mode_raw() == "playing":
                return self._cmd("play %s from %d" % (self.alias, ms2))[0]
            return self._cmd("seek %s to %d" % (self.alias, ms2))[0]
        return bool(self._call(go))

    def set_volume(self, pct):
        """0~100 的音量（存着，换歌后自动再套一次）；MCI 口径 0~1000"""
        try:
            pct = max(0, min(100, int(pct)))
        except Exception:
            return
        self._vol = pct * 10

        def go():
            if self._opened:
                self._cmd("setaudio %s volume to %d" % (self.alias, self._vol))
        try:
            self._call(go, timeout=1.0)
        except Exception:
            pass

    def volume(self):
        return self._vol // 10

    def close(self):
        """停掉、关掉 MCI、删临时文件。切歌和关窗口都走这儿"""
        try:
            self._call(self._close, timeout=6.0)
        except Exception:
            pass

    def _close(self):
        try:
            self._cmd("stop %s" % self.alias)
        except Exception:
            pass
        self._close_mci()
        self._drop_temp()
        self.path = ""
        self.playing_file = ""
        self._dur = 0
        self._heartbeat()

    def sweep(self):
        """清空临时目录里所有残留（关软件时调；上次异常退出留下的也一起清）"""
        try:
            self._call(self._sweep, timeout=6.0)
        except Exception:
            pass

    def _sweep(self):
        try:
            for f in os.listdir(self.tmp_dir):
                if f.lower().endswith((".mp3", ".part")):
                    try:
                        os.remove(os.path.join(self.tmp_dir, f))
                    except Exception:
                        pass
        except Exception:
            pass

    # ---------- 状态（读快照，不阻塞） ----------
    def snapshot(self):
        with self._lock:
            return dict(self._snap)

    def position(self):
        return self.snapshot()["pos"]

    def duration(self):
        s = self.snapshot()
        return s["dur"] or self._dur

    def mode(self):
        return self.snapshot()["mode"]

    def is_playing(self):
        return bool(self.snapshot()["playing"])


class Playlist:
    """队列：一串文件 + 现在第几首 + 循环方式。纯数据，不碰界面也不碰 MCI"""

    def __init__(self):
        self.items = []
        self.i = -1
        self.loop = "all"          # off / one / all
        self.shuffle = False
        self._order = []           # 随机时用：打乱的索引表
        self._pos = 0

    # ---------- 装 ----------
    def set(self, paths):
        self.items = [p for p in paths if p]
        self.i = -1
        self._reshuffle()
        return len(self.items)

    def add(self, paths):
        """同一路径不重复加；返回真正加进去几个"""
        seen = set(os.path.normcase(os.path.abspath(p)) for p in self.items)
        n = 0
        for p in paths:
            try:
                k = os.path.normcase(os.path.abspath(p))
            except Exception:
                continue
            if k in seen:
                continue
            seen.add(k)
            self.items.append(p)
            n += 1
        if n:
            self._reshuffle()
        return n

    def clear(self):
        self.items = []
        self.i = -1
        self._order = []
        self._pos = 0

    def _reshuffle(self):
        self._order = list(range(len(self.items)))
        if self.shuffle:
            random.shuffle(self._order)
        self._pos = 0 if self.i < 0 else max(0, self._pos)

    def set_shuffle(self, on):
        self.shuffle = bool(on)
        self._reshuffle()

    def set_loop(self, mode):
        if mode in ("off", "one", "all"):
            self.loop = mode
        return self.loop

    def cycle_loop(self):
        order = ("all", "one", "off")
        return self.set_loop(order[(order.index(self.loop) + 1) % 3])

    # ---------- 取 ----------
    def __len__(self):
        return len(self.items)

    def current(self):
        if 0 <= self.i < len(self.items):
            return self.items[self.i]
        return ""

    def index(self):
        return self.i

    def label(self, n=None):
        n = self.i if n is None else n
        if not (0 <= n < len(self.items)):
            return ""
        return os.path.basename(self.items[n])

    def goto(self, n):
        if 0 <= n < len(self.items):
            self.i = n
            try:
                self._pos = self._order.index(n)
            except ValueError:
                self._pos = n
            return True
        return False

    def next(self, auto=False):
        """auto=True 表示是「放完了自己走下一首」——循环关时到尾巴就停"""
        if not self.items:
            return ""
        if auto and self.loop == "one":
            self.goto(self.i)
            return self.current()
        if self.shuffle and len(self.items) > 1:
            for _ in range(30):
                n = random.randrange(len(self.items))
                if n != self.i:
                    self.goto(n)
                    return self.current()
        n = self.i + 1
        if n >= len(self.items):
            if auto and self.loop == "off":
                self.i = -1
                return ""
            n = 0
        self.goto(n)
        return self.current()

    def prev(self):
        if not self.items:
            return ""
        n = self.i - 1
        if n < 0:
            n = len(self.items) - 1
        self.goto(n)
        return self.current()

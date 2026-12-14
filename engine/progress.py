# -*- coding: utf-8 -*-
"""播放进度：听过哪儿、听完了没

播客一集四十分钟，听到一半关掉、明天再开，是从头放还是接着放，决定这个
播放器「能不能用」。这里只存一件事：每个文件听到第几毫秒。

三条原则：
  · 按「文件路径 + 大小」认，不按文件名 —— 换目录、改名都还认得出；
    内容换了（大小变了）就当没听过，绝不把进度套到另一集上。
  · 存的是**内容时间**（毫秒），不是播放器的时间轴。倍速播放时播放器的
    时间轴走得快，换回 1.0 倍要换算，换算在调用方做，这里只认内容时间。
  · 写在数据目录（`播放位置.json`），不往下载文件夹里塞文件。

已听判定：听到 95% 以上算听完；可以手动标，也可以手动取消。
"""

import hashlib
import json
import os
import threading
import time

from engine.store import data_dir

# 听完的比例：留 5% 是给「片尾音乐 + 下一集自动接上」，别为最后 30 秒重放
DONE_RATIO = 0.95

# 少于这个就不算听过（片头重新开始听，没必要接着）
MIN_POS = 3000


def key(path):
    """文件指纹：路径 + 大小。大小取不到就只用路径"""
    p = os.path.abspath(str(path or ""))
    try:
        size = os.path.getsize(p)
    except Exception:
        size = 0
    raw = "%s|%d" % (os.path.normcase(p), size)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def _now():
    return int(time.time())


class Progress:
    """一个 json：{v:1, items:{<key>:{p, pos, dur, rate, ts, done}}}"""

    def __init__(self, path=""):
        self.path = path or os.path.join(data_dir(), "播放位置.json")
        self._lock = threading.Lock()
        self.data = {"v": 1, "items": {}}
        self._dirty = False
        self._last_flush = 0.0
        self.load()

    # ---------- 读写 ----------
    def load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict) and isinstance(d.get("items"), dict):
                self.data = d
        except Exception:
            pass

    def save(self):
        tmp = self.path + ".tmp"
        try:
            d = os.path.dirname(self.path)
            if d:
                os.makedirs(d, exist_ok=True)
            with self._lock:
                payload = json.dumps(self.data, ensure_ascii=False, indent=1)
                self._dirty = False
                self._last_flush = time.time()
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(payload)
            os.replace(tmp, self.path)
        except Exception:
            pass

    def flush(self, force=False):
        """节流落盘：每 3 秒最多一次；force=True 立刻写（切歌 / 关窗）"""
        if force or (self._dirty and time.time() - self._last_flush >= 3.0):
            self.save()

    # ---------- 记 ----------
    def get(self, path):
        return (self.data.get("items") or {}).get(key(path)) or {}

    def position(self, path):
        """上次听到哪儿（内容毫秒）；没记过返回 0"""
        try:
            return int((self.get(path) or {}).get("pos") or 0)
        except Exception:
            return 0

    def rate(self, path):
        try:
            r = float((self.get(path) or {}).get("rate") or 1.0)
        except Exception:
            r = 1.0
        return r if r > 0 else 1.0

    def duration(self, path):
        try:
            return int((self.get(path) or {}).get("dur") or 0)
        except Exception:
            return 0

    def is_done(self, path):
        return bool((self.get(path) or {}).get("done"))

    def note(self, path, pos, dur=0, rate=1.0, done=None):
        """记一条进度。pos / dur 都是**内容时间**（毫秒）

        done 给 True/False 就是手动标；不给就按 95% 自动判。
        """
        k = key(path)
        if not k:
            return
        try:
            pos = max(0, int(pos))
        except Exception:
            return
        try:
            dur = max(0, int(dur))
        except Exception:
            dur = 0
        try:
            rate = float(rate or 1.0)
        except Exception:
            rate = 1.0
        with self._lock:
            it = self.data.setdefault("items", {}).setdefault(k, {})
            it["p"] = str(path)[:400]
            it["pos"] = pos
            if dur:
                it["dur"] = dur
            it["rate"] = rate
            it["ts"] = _now()
            if done is None:
                d = it.get("dur") or 0
                # 听完了就记成听完；往回拖到中间不算「没听完」，只有手动才改
                if d and pos >= d * DONE_RATIO:
                    it["done"] = True
                elif not it.get("done"):
                    it["done"] = False
            else:
                it["done"] = bool(done)
            self._dirty = True
        self.flush()

    def mark_done(self, path, dur=0, yes=True):
        """手动标已听 / 取消已听（yes=False）"""
        return self._mark(path, dur, yes)

    def _mark(self, path, dur, yes):
        k = key(path)
        with self._lock:
            it = self.data.setdefault("items", {}).setdefault(k, {})
            it["p"] = str(path)[:400]
            it["done"] = bool(yes)
            it["ts"] = _now()
            if dur:
                it["dur"] = int(dur)
            if yes and it.get("dur"):
                it["pos"] = it["dur"]
            self._dirty = True
        self.flush(force=True)

    def forget(self, path):
        with self._lock:
            (self.data.get("items") or {}).pop(key(path), None)
            self._dirty = True
        self.flush(force=True)

    def done_count(self):
        items = self.data.get("items") or {}
        return sum(1 for v in items.values() if isinstance(v, dict) and v.get("done"))

    def prune(self, alive_paths=None, max_items=4000):
        """把记录控制住：超出上限就按最近播放时间丢最旧的

        不按「文件还在不在」清 —— 文件可能临时拔了 U 盘，进度留着才对。
        """
        items = self.data.get("items") or {}
        if len(items) <= max_items:
            return 0
        order = sorted(items.items(),
                       key=lambda kv: int((kv[1] or {}).get("ts") or 0))
        drop = len(items) - max_items
        with self._lock:
            for k, _v in order[:drop]:
                items.pop(k, None)
            self.data["items"] = items
            self._dirty = True
        self.flush(force=True)
        return drop


def resume_of(path, pr=None):
    """给播放器用的一句人话提示：该从哪儿接、听完了没

    pr 可以传进来（界面手里那份就够，不必每次重读 json）。
    """
    try:
        pr = pr or Progress()
        pos = pr.position(path)
        dur = pr.duration(path)
        if pr.is_done(path):
            return 0, "听完了"
        if pos >= MIN_POS and (not dur or pos < dur * DONE_RATIO):
            return pos, "接着上次 %s" % hms(pos)
    except Exception:
        pass
    return 0, ""


def hms(ms):
    """毫秒 → 12:34 / 1:02:03"""
    try:
        s = max(0, int(ms) // 1000)
    except Exception:
        return "0:00"
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    return ("%d:%02d:%02d" % (h, m, s)) if h else ("%d:%02d" % (m, s))

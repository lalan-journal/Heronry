# -*- coding: utf-8 -*-
"""下载历史 —— 下过的每一条都留一份档

「已下载记录.json」只管两件事：这个 ID 下过没有、什么时候下的。
它不记标题、不记文件在哪、不记这条属于哪个专辑，所以翻不回来。
「作品索引.json」只有抖音有，B 站和喜马拉雅一直是个空白。

这里补的就是那块空白：下载成功那一刻，把来源、标题、专辑、落盘路径、
文件大小、原始页面地址一起写进「下载历史.json」。三个来源用同一张表，
界面上一屏就能看到「哪天从哪个站下了哪一条、多大、文件还在不在」。

两条硬规矩：
  · 只记元数据，不碰媒体文件。删记录 ≠ 删文件，删文件也不自动删记录
    （文件丢了在界面上标「已丢失」，反而有用）。
  · 账本坏了不能让下载失败。所有写入都包在 try 里，出错就静默跳过。

落盘用和作品库一样的节流：攒够 25 条或过 5 秒写一次。
几千条记录几 MB，但不值得为了记一条就全量重写一遍 JSON。
"""
import csv
import hashlib
import json
import os
import re
import threading
import time

from engine.store import data_dir

MAX_ITEMS = 20000        # 上限；再多就把最旧的裁掉
FLUSH_EVERY = 25
FLUSH_SEC = 5.0

SRC_DOUYIN = "douyin"
SRC_BILI = "bili"
SRC_XM = "xm"

_AUDIO_EXT = (".m4a", ".mp3", ".aac", ".flac", ".wav", ".ogg", ".m4s")
_VIDEO_EXT = (".mp4", ".webm", ".mov", ".flv", ".mkv", ".ts")
_IMG_EXT = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".heic", ".bmp")

_DATE_HEAD = re.compile(r"^(\d{8})_(.+)$")
_TAIL6 = re.compile(r"_(\d{6})$")


def kind_of(path):
    """音频 / 视频 / 图片，按扩展名分——不认识的返回空串"""
    ext = os.path.splitext(str(path or ""))[1].lower()
    if ext in _AUDIO_EXT:
        return "audio"
    if ext in _VIDEO_EXT:
        return "video"
    if ext in _IMG_EXT:
        return "image"
    return ""


def _now():
    return int(time.time())


def _ymd_key(ts):
    try:
        return time.strftime("%Y%m%d", time.localtime(int(ts)))
    except Exception:
        return "00000000"


class History:
    def __init__(self):
        self.path = os.path.join(data_dir(), "下载历史.json")
        # RLock：add() 里持锁时会顺带调 save()，普通 Lock 会自己锁死自己
        self._lock = threading.RLock()
        self.data = {"version": 1, "items": {}}
        self._dirty = 0
        self._last = time.time()
        self._by_path = {}          # path(小写) -> key，按路径判重用
        self.load()

    # ---------- 读写 ----------
    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict) and isinstance(d.get("items"), dict):
                self.data = d
        except Exception:
            pass
        with self._lock:
            self._by_path = {}
            for k, r in (self.data.get("items") or {}).items():
                p = (r.get("path") or "").lower()
                if p:
                    self._by_path[p] = k

    def save(self, force=False):
        with self._lock:
            if not force and not self._dirty:
                return
            tmp = self.path + ".tmp"
            try:
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(self.data, f, ensure_ascii=False)
                os.replace(tmp, self.path)
                self._dirty = 0
                self._last = time.time()
            except Exception:
                pass

    # ---------- 写入 ----------
    def add(self, src, uid, aid, title="", album="", kind="", path="",
            size=0, page="", when=None, scan=False):
        """记一条下载成功；返回它的 key（重复记录会合并到同一条）

        key 用「来源 + 账号 + 条目 ID」：
          · B 站音频 / 视频是两条（aid 里本来就带 mode），分开记才对得上
          · 抖音图文一个作品多个文件，合并成一条、files 累加
        """
        src = (src or "").strip() or SRC_DOUYIN
        aid = str(aid or "").strip()
        if not aid:
            return ""
        key = "%s|%s|%s" % (src, uid or "-", aid)
        p = (path or "").strip()
        low = p.lower()
        with self._lock:
            items = self.data.setdefault("items", {})
            # 同一个文件第二次记（失败重试、批量里重复排了一次）不再累加
            if low and self._by_path.get(low) == key:
                old = items.get(key) or {}
                if p and not old.get("path"):
                    old["path"] = p
                return key
            old = items.get(key)
            try:
                sz = int(size or 0)
            except Exception:
                sz = 0
            if not sz and p:
                try:
                    sz = os.path.getsize(p)
                except Exception:
                    sz = 0
            rec = dict(old or {})
            rec.update({
                "src": src,
                "uid": uid or rec.get("uid") or "",
                "aid": aid,
                "title": (title or rec.get("title") or "")[:200],
                "album": (album or rec.get("album") or "")[:120],
                "kind": kind or rec.get("kind") or kind_of(p),
                "page": page or rec.get("page") or "",
                "t": int(when or _now()),
                "last": int(when or _now()),
            })
            if p:
                # 文件路径只留第一条：图文那种一条十几个文件的，逐条记没意义
                if not rec.get("path"):
                    rec["path"] = p
            rec["files"] = int(rec.get("files") or 0) + 1
            rec["size"] = int(rec.get("size") or 0) + sz
            if scan:
                rec["scan"] = 1
            items[key] = rec
            if low:
                self._by_path[low] = key
            self._trim()
            self._dirty += 1
            if self._dirty >= FLUSH_EVERY or time.time() - self._last > FLUSH_SEC:
                self.save()
        return key

    def _trim(self):
        items = self.data.get("items") or {}
        if len(items) <= MAX_ITEMS:
            return
        rows = sorted(items.items(), key=lambda kv: int((kv[1] or {}).get("last") or 0))
        for k, _r in rows[:len(items) - MAX_ITEMS]:
            items.pop(k, None)

    def retarget(self, old_path, new_path, size=None):
        """转成 MP3 之后文件换了名字：把这条记录的路径改到新文件上

        不改的话，历史里那条会亮着「已丢失」—— 明明是刚转好的文件。
        只动路径（顺带大小），标题、页面地址、完成时间都留着。
        """
        old = (old_path or "").strip().lower()
        new = (new_path or "").strip()
        if not old or not new:
            return ""
        with self._lock:
            key = self._by_path.get(old)
            if not key:
                return ""
            rec = (self.data.get("items") or {}).get(key)
            if not isinstance(rec, dict):
                return ""
            rec["path"] = new
            if size:
                try:
                    rec["size"] = int(size)
                except Exception:
                    pass
            if self._by_path.get(old) == key:
                self._by_path.pop(old, None)
            self._by_path[new.lower()] = key
            self._dirty += 1
        self.save()
        return key

    def remove(self, key):
        with self._lock:
            r = (self.data.get("items") or {}).pop(key, None)
            if r:
                p = (r.get("path") or "").lower()
                if p and self._by_path.get(p) == key:
                    self._by_path.pop(p, None)
        self.save(force=True)

    def clear(self):
        with self._lock:
            self.data["items"] = {}
            self._by_path = {}
        self.save(force=True)

    # ---------- 查询 ----------
    def count(self):
        return len(self.data.get("items") or {})

    def total_size(self):
        return sum(int((r or {}).get("size") or 0)
                   for r in (self.data.get("items") or {}).values())

    def rows(self, src="", kind="", kw="", since=0, limit=0):
        """返回 [(key, rec)]，按完成时间倒序

        kw 同时命中文档名、标题、专辑、条目 ID —— 用户记不住标题时
        常常只记得「文件名叫什么」，那就得让文件名也能搜。
        """
        kw = (kw or "").strip().lower()
        out = []
        for key, r in (self.data.get("items") or {}).items():
            if not isinstance(r, dict):
                continue
            if src and r.get("src") != src:
                continue
            if kind and r.get("kind") != kind:
                continue
            if since and int(r.get("last") or r.get("t") or 0) < since:
                continue
            if kw:
                blob = " ".join((r.get("title") or "", r.get("album") or "",
                                 r.get("path") or "", r.get("aid") or "",
                                 os.path.basename(r.get("path") or ""))).lower()
                if kw not in blob:
                    continue
            out.append((key, r))
        out.sort(key=lambda kv: int((kv[1] or {}).get("t") or 0), reverse=True)
        if limit:
            out = out[:limit]
        return out

    def albums(self, src="", kind="", kw="", since=0):
        """按「来源 + 专辑」聚起来：[(src, album, n, size, last_t, [(key, rec)...])]"""
        buckets = {}
        for k, r in self.rows(src, kind, kw, since):
            a = (r.get("album") or "").strip() or "（未归入专辑）"
            bk = (r.get("src") or "", a)
            b = buckets.get(bk)
            if not b:
                b = buckets[bk] = {"n": 0, "size": 0, "last": 0, "items": []}
            b["n"] += 1
            b["size"] += int(r.get("size") or 0)
            b["last"] = max(b["last"], int(r.get("t") or 0))
            b["items"].append((k, r))
        out = []
        for (s, a), b in buckets.items():
            out.append((s, a, b["n"], b["size"], b["last"], b["items"]))
        out.sort(key=lambda x: x[4], reverse=True)
        return out

    # ---------- 导出 ----------
    def export_csv(self, path, rows=None):
        rows = rows if rows is not None else self.rows()
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["完成时间", "来源", "类型", "标题", "专辑 / 合集",
                        "大小", "文件数", "文件路径", "页面地址"])
            names = {SRC_DOUYIN: "抖音", SRC_BILI: "B站", SRC_XM: "喜马拉雅"}
            kinds = {"audio": "音频", "video": "视频", "image": "图片"}
            for _k, r in rows:
                try:
                    ts = time.strftime("%Y-%m-%d %H:%M:%S",
                                       time.localtime(int(r.get("t") or 0)))
                except Exception:
                    ts = ""
                w.writerow([ts, names.get(r.get("src"), r.get("src") or ""),
                            kinds.get(r.get("kind"), r.get("kind") or ""),
                            r.get("title") or "", r.get("album") or "",
                            int(r.get("size") or 0), int(r.get("files") or 0),
                            r.get("path") or "", r.get("page") or ""])
        return len(rows)

    # ---------- 补录：把这一版之前下过的，从文件名反推回来 ----------
    def scan(self, root, log=None):
        """扫下载目录，把已经躺在盘上的文件补进历史

        为什么能补：三个来源的文件名都带日期和标题
          B站      B站/<合集>/20261213_标题[_307867].m4a
          喜马拉雅  喜马拉雅/<专辑>/20261213_标题_123456.m4a
          抖音      抖音备份/<昵称>/20261213_文案_123456.mp4
        补出来的条目和真下载记的差别只有两点：没有原始页面地址、
        完成时间用文件的修改时间。够回溯了。
        """
        say = log or (lambda *a: None)
        root = (root or "").strip()
        if not root or not os.path.isdir(root):
            return 0, 0
        added = files = 0
        plans = ((SRC_BILI, os.path.join(root, "B站")),
                 (SRC_XM, os.path.join(root, "喜马拉雅")),
                 (SRC_DOUYIN, os.path.join(root, "抖音备份")))
        for src, base in plans:
            if not os.path.isdir(base):
                continue
            for full in self._walk_media(base, depth=3):
                files += 1
                low = full.lower()
                if low in self._by_path:
                    continue
                rel = os.path.relpath(full, base)
                parts = rel.split(os.sep)
                album = parts[0] if len(parts) > 1 else ""
                if album and re.match(r"^\d{4}-\d{2}$", album):
                    album = ""
                stem = os.path.splitext(parts[-1])[0]
                title, ts, tail = self._parse_stem(stem, full)
                aid = tail or ("scan" + hashlib.md5(low.encode("utf-8")).hexdigest()[:10])
                if self.add(src, "scan", aid, title=title, album=album,
                            kind=kind_of(full), path=full, page="",
                            when=ts, scan=True):
                    added += 1
        if added:
            self.save(force=True)
        say("扫描 %d 个文件，补录 %d 条" % (files, added))
        return added, files

    @staticmethod
    def _walk_media(base, depth=3):
        """只往下走 depth 层；月目录 / 合集目录都不会更深"""
        stack = [(base, 0)]
        while stack:
            d, lv = stack.pop()
            try:
                names = os.listdir(d)
            except Exception:
                continue
            for n in names:
                p = os.path.join(d, n)
                if os.path.isdir(p):
                    if lv + 1 < depth:
                        stack.append((p, lv + 1))
                    continue
                if kind_of(p):
                    yield p

    @staticmethod
    def _parse_stem(stem, full=""):
        """文件名 → (标题, 时间戳, 末尾编号)

        认 `20261213_标题_123456` 这种；认不出日期就用文件的修改时间。
        """
        title, ts = stem, 0
        m = _DATE_HEAD.match(stem)
        if m:
            try:
                ts = int(time.mktime(time.strptime(m.group(1), "%Y%m%d")))
            except Exception:
                ts = 0
            title = m.group(2)
        tail = ""
        t = _TAIL6.search(title)
        if t:
            tail = t.group(1)
            title = title[:t.start()]
        if not ts and full:
            try:
                ts = int(os.path.getmtime(full))
            except Exception:
                ts = _now()
        return (title or stem)[:200], ts or _now(), tail

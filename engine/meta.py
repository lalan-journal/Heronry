# -*- coding: utf-8 -*-
"""作品索引 —— 每个下到硬盘的作品，顺手把文案和时间也存一份

解决的问题：视频存下来了，可"这条讲的是什么"只有文件名里截断的 30 个字，
翻几十个文件夹找一条旧作品基本靠运气。

所以下载成功时把作品的原始信息一并落盘：完整文案、发布时间、点赞/评论/
收藏数、时长、封面地址、落地文件路径。以后能按文案关键词搜、能按热度排、
能在原页面已经删掉之后还查到这条当初是什么。

存的是元数据，不碰媒体文件。纯 JSON，随时能看能改。
"""
import csv
import json
import os
import threading
import time

from engine.store import data_dir

MAX_DESC = 160          # 文案截断，够检索了，不必存整段长文
FLUSH_EVERY = 25        # 每 25 条落一次盘，避免下载时反复全量写文件
FLUSH_SEC = 5.0


def _ymd(ts):
    try:
        return time.strftime("%Y-%m-%d", time.localtime(int(ts)))
    except Exception:
        return ""


class Meta:
    def __init__(self):
        self.path = os.path.join(data_dir(), "作品索引.json")
        # 用 RLock：add() 持锁时会顺带调 save()，普通 Lock 会自己把自己锁死
        self._lock = threading.RLock()
        self.data = {"version": 1, "items": {}}
        self._dirty = 0
        self._last = time.time()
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
    def add(self, item, path="", nick="", uid=""):
        """记一个下载成功的作品；同一作品的多张图只算一条，另计文件数"""
        if not isinstance(item, dict):
            return
        aid = str(item.get("id") or "").strip()
        if not aid:
            return
        # 下载是多线程的，写字典和落盘必须串起来，
        # 否则 json.dump 正在遍历时另一个线程插了新 key，会抛「字典changed」
        with self._lock:
            items = self.data.setdefault("items", {})
            old = items.get(aid) or {}
            rec = {
                "uid": uid or item.get("uid") or old.get("uid") or "",
                "nick": nick or item.get("nick") or old.get("nick") or "",
                "desc": (item.get("desc") or old.get("desc") or "")[:MAX_DESC],
                "ct": int(item.get("ct") or old.get("ct") or 0),
                "dur": int(item.get("dur") or old.get("dur") or 0),
                "digg": int(item.get("digg") or old.get("digg") or 0),
                "cmt": int(item.get("cmt") or old.get("cmt") or 0),
                "shr": int(item.get("shr") or old.get("shr") or 0),
                "fav": int(item.get("fav") or old.get("fav") or 0),
                "img": 1 if item.get("imgs") else old.get("img") or 0,
                "cover": item.get("cover") or old.get("cover") or "",
                # 第一个文件的路径留着，双击就打开它
                "path": old.get("path") or path or "",
                "files": int(old.get("files") or 0) + 1,
                "t": int(time.time()),
            }
            items[aid] = rec
            self._dirty += 1
            if self._dirty >= FLUSH_EVERY or time.time() - self._last > FLUSH_SEC:
                self.save()

    # ---------- 读取 ----------
    def get(self, aid):
        return (self.data.get("items") or {}).get(str(aid or ""))

    def rows(self, kw="", uid="", limit=0):
        """返回 [(aid, rec)]，按发布时间倒序

        kw 命中文案 / 昵称 / 抖音号线索（uid 只做精确匹配用，不参与模糊搜）
        """
        kw = (kw or "").strip().lower()
        out = []
        for aid, r in (self.data.get("items") or {}).items():
            if uid and (r.get("uid") or "") != uid:
                continue
            if kw:
                blob = ("%s %s" % (r.get("desc") or "", r.get("nick") or "")).lower()
                if kw not in blob:
                    continue
            out.append((aid, r))
        out.sort(key=lambda kv: int(kv[1].get("ct") or 0), reverse=True)
        if limit:
            out = out[:limit]
        return out

    def totals(self):
        items = self.data.get("items") or {}
        files = sum(int(r.get("files") or 0) for r in items.values())
        return len(items), files

    def remove(self, aid):
        with self._lock:
            (self.data.get("items") or {}).pop(str(aid or ""), None)
        self.save(force=True)

    # ---------- 导出 ----------
    def export_csv(self, path, kw="", uid=""):
        rows = self.rows(kw, uid)
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["发布日期", "文案", "点赞", "评论", "收藏", "时长(秒)",
                        "类型", "账号", "作品ID", "文件路径"])
            for aid, r in rows:
                w.writerow([_ymd(r.get("ct")), r.get("desc"),
                            r.get("digg"), r.get("cmt"), r.get("fav"),
                            round(int(r.get("dur") or 0) / 1000.0, 1),
                            "图文" if r.get("img") else "视频",
                            r.get("nick"), aid, r.get("path")])
        return len(rows)

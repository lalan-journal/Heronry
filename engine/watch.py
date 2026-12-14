# -*- coding: utf-8 -*-
"""追更：记住每个专辑 / 合集查到哪一天，下次只问「有没有新的」

一个下载器跟一个「归档器」的差别就在这：播客每周更新、合集每月加几集，
每次都要自己回想「上次下到哪儿了」不现实。这里只做一件事 —— 把每次
查到的最新发布时间记下来，下次查的时候跟它比，就能说出「3 条新的」，
而不是让你把整本专辑再下一遍靠「跳过已下载」兜着。

三条原则：
  · 只记时间戳和条数，不记内容，不上报；
  · 不自动联网：只有你点「查更新」才去问一次，平时一个请求都不发；
  · 抖音那个源不算：它得连着浏览器滑页面才知道有没有新的，成本跟真下
    一遍差不多，所以界面上直说，不假装查过。
"""
import json
import os
import threading
import time

from engine.store import data_dir


def _now():
    return int(time.time())


class Watch:
    def __init__(self):
        self.path = os.path.join(data_dir(), "追更.json")
        self._lock = threading.Lock()
        self.data = {"v": 1, "items": {}}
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
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)
        except Exception:
            pass

    # ---------- 记 ----------
    @staticmethod
    def key(src, ident):
        return "%s:%s" % (src or "", ident or "")

    def get(self, key):
        return (self.data.get("items") or {}).get(key) or {}

    def last(self, key):
        """上次看到的最新发布时间（毫秒）；没记过返回 0"""
        try:
            return int((self.get(key) or {}).get("last") or 0)
        except Exception:
            return 0

    def note(self, key, title="", last=0, count=0, src=""):
        """记一条：查到的最新时间、总条数、查的时间"""
        if not key:
            return
        with self._lock:
            it = self.data.setdefault("items", {}).setdefault(key, {})
            it["src"] = src or key.split(":", 1)[0]
            if title:
                it["title"] = str(title)[:120]
            old = int(it.get("last") or 0)
            # 只往后推：列表顺序变了、旧集被删，都不该把进度倒回去
            it["last"] = max(old, int(last or 0))
            it["count"] = int(count or 0)
            it["checked"] = _now()
        self.save()

    def fresh(self, key, last, count=0):
        """这条有没有新的：比上次记的时间戳更晚（或第一次见但已有内容）"""
        it = self.get(key)
        if not it:
            return 0
        try:
            old = int(it.get("last") or 0)
        except Exception:
            old = 0
        last = int(last or 0)
        if last and old and last > old:
            return 1                 # 有更新的（具体几条要下载时才知道）
        if old and last and last == old:
            return 0
        if not old and last:
            return 1
        return 0

    def drop(self, key):
        with self._lock:
            (self.data.get("items") or {}).pop(key, None)
        self.save()

    def prune(self, alive):
        """把已经从列表里删掉的条目也清出追更记录，别越攒越多"""
        alive = set(alive or ())
        with self._lock:
            items = self.data.get("items") or {}
            for k in [k for k in items if k not in alive]:
                items.pop(k, None)
        self.save()

# -*- coding: utf-8 -*-
"""失败队列 —— 没下完的文件落盘，下次开机接着下

以前失败项只活在内存里，关掉程序就没了。批量备份几百个视频、
中间断网或者被 CDN 掐一下，那批任务等于白跑。

现在每个失败项都写进「待重试.json」，下次打开程序按钮上直接显示还有几个，
点一下从断点接着下（配合 downloader 的 .part 续传，能不重头来）。

注意：抖音的播放地址带时效签名，隔太久会失效（表现为 403）。
所以队列里超过 24 小时的项会标成 stale，界面上提示"建议重新采集"。
"""
import json
import os
import threading
import time

from engine.downloader import Job
from engine.store import data_dir

MAX_ITEMS = 3000
STALE_SEC = 24 * 3600


class FailQueue:
    def __init__(self):
        self.path = os.path.join(data_dir(), "待重试.json")
        self._lock = threading.Lock()
        self.data = {"version": 1, "items": []}
        self.load()

    # ---------- 读写 ----------
    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict) and isinstance(d.get("items"), list):
                self.data = d
        except Exception:
            pass

    def save(self):
        with self._lock:
            tmp = self.path + ".tmp"
            try:
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(self.data, f, ensure_ascii=False)
                os.replace(tmp, self.path)
            except Exception:
                pass

    # ---------- 写入 ----------
    def add(self, job, err=""):
        """记一个失败项；同一个地址只留一条，失败次数累加"""
        url = getattr(job, "url", "") or ""
        if not url:
            return
        with self._lock:
            items = self.data.setdefault("items", [])
            key = (url, getattr(job, "path", "") or "")
            for it in items:
                if (it.get("url"), it.get("path")) == key:
                    it["t"] = int(time.time())
                    it["n"] = int(it.get("n") or 1) + 1
                    it["err"] = err[:120]
                    return
            items.append({
                "url": url,
                "path": getattr(job, "path", "") or "",
                "aid": getattr(job, "aid", "") or "",
                "label": getattr(job, "label", "") or "",
                "uid": getattr(job, "uid", "") or "",
                "n": 1,
                "err": err[:120],
                "t": int(time.time()),
            })
            if len(items) > MAX_ITEMS:
                del items[:-MAX_ITEMS]

    def drop_url(self, url, path=""):
        with self._lock:
            items = self.data.get("items") or []
            keep = [it for it in items
                    if not (it.get("url") == url and (not path or it.get("path") == path))]
            self.data["items"] = keep

    def clear(self):
        with self._lock:
            self.data["items"] = []
        self.save()

    # ---------- 读取 ----------
    def raw(self):
        return list(self.data.get("items") or [])

    def count(self):
        return len(self.data.get("items") or [])

    def stale_count(self):
        now = time.time()
        return sum(1 for it in self.raw() if now - int(it.get("t") or 0) > STALE_SEC)

    def jobs(self):
        """转回 Job 列表，可直接丢给 Downloader"""
        out = []
        for it in self.raw():
            u, p = it.get("url"), it.get("path")
            if not (u and p):
                continue
            out.append(Job(u, p, it.get("aid") or "", it.get("label") or "失败项",
                           uid=it.get("uid") or ""))
        return out

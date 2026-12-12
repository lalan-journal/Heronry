"""本地记录：已下载的 aweme_id（用于去重）"""
import json
import os
import sys
import threading
import time


def app_dir():
    """exe 所在目录；源码运行时用文件所在目录"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Store:
    def __init__(self):
        self.path = os.path.join(app_dir(), "已下载记录.json")
        self._lock = threading.Lock()
        self.data = {"version": 1, "done": {}}
        self.load()

    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict) and isinstance(d.get("done"), dict):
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

    def is_done(self, uid, aid):
        return bool(uid and aid and (self.data["done"].get(uid) or {}).get(aid))

    def mark(self, uid, aid):
        if not uid or not aid:
            return
        with self._lock:
            self.data["done"].setdefault(uid, {})[aid] = int(time.time())

    def count(self, uid, ids=None):
        m = self.data["done"].get(uid) or {}
        if ids is None:
            return len(m)
        return sum(1 for i in ids if i in m)

    def clear(self, uid):
        with self._lock:
            self.data["done"].pop(uid, None)
        self.save()

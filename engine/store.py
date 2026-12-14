"""本地记录：已下载的 aweme_id（用于去重）

两件事在这里定下来，全软件都跟着走：

1. **可写数据放数据目录，不散在 exe 旁边。**
   把 exe 放桌面直接双击，是绝大多数人的用法。旧版把 settings / 记录 /
   历史 / 日志全写在 exe 同目录，第一次运行桌面上就冒出七八个文件 ——
   用户会以为中招了。现在默认写 %LOCALAPPDATA%\\Heronry（Windows 惯用位置，
   桌面一个文件都不多）；想随身带（U 盘），在 exe 旁边放一个 portable.txt
   或 便携.txt，数据就收在 exe 旁边的 Heronry数据\\ 里 —— 也只是**一个文件夹**。

2. **旧数据自动搬一次。**
   升级上来的用户，exe 旁边那堆旧文件（登录态、下载记录、账号库、codec）
   第一次运行就搬进新目录，不丢历史、不重下。
"""
import json
import os
import shutil
import sys
import threading
import time

APP_NAME = "Heronry"
# 便携模式标记：exe 旁边有它就把数据留在身边（两个名字都认，中文那个更好懂）
PORTABLE_MARKS = ("portable.txt", "便携.txt")
# 想自己指定位置（测试、绿色版分发）就设这个环境变量
DATA_ENV = "HERONRY_DATA"

_data = ""


def app_dir():
    """exe 所在目录；源码运行时用文件所在目录（只读资产在这儿找）"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _local_base():
    return (os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
            or os.path.expanduser("~"))


def portable():
    """exe 旁边放了 portable.txt / 便携.txt 就是便携模式"""
    try:
        d = app_dir()
    except Exception:
        return False
    return any(os.path.isfile(os.path.join(d, n)) for n in PORTABLE_MARKS)


def _usable(d):
    """这个目录能建、能写吗（exe 放 Program Files 时旁边写不进去）"""
    if not d:
        return False
    try:
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, ".wtest")
        with open(p, "wb") as f:
            f.write(b"1")
        os.remove(p)
        return True
    except Exception:
        return False


def data_dir():
    """可写数据都放这儿。顺序：环境变量 → 便携目录 → 用户目录 → 实在不行退回 exe 旁"""
    global _data
    if _data:
        return _data
    beside = os.path.join(app_dir(), "Heronry数据")
    order = [os.environ.get(DATA_ENV) or ""]
    order.append(beside if portable() else "")
    order.append(os.path.join(_local_base(), APP_NAME))
    order.append(beside)
    for d in order:
        if d and _usable(d):
            _data = d
            break
    else:
        _data = app_dir()
    return _data


# 旧版写在 exe 旁边的这些，升级时搬进数据目录
OLD_FILES = ("settings.json", "已下载记录.json", "待重试.json", "下载历史.json",
             "作品索引.json", "待下载.json", "追更.json", "B站登录.json",
             "账号库.json", "账号列表.json", "B站列表.json", "专辑列表.json",
             "vault_seed.json", "run.log", "run_trace.txt")


def migrate(log=None):
    """把 exe 旁边的旧数据搬进数据目录，只搬一次；返回搬了哪些"""
    if getattr(migrate, "_done", False):
        return []
    migrate._done = True
    try:
        src, dst = app_dir(), data_dir()
    except Exception:
        return []
    if os.path.normcase(src) == os.path.normcase(dst):
        return []
    moved = []
    for n in OLD_FILES:
        a, b = os.path.join(src, n), os.path.join(dst, n)
        if os.path.isfile(a) and not os.path.exists(b):
            try:
                shutil.move(a, b)
                moved.append(n)
            except Exception:
                pass
    # codec 目录里有 100 MB 的 ffmpeg —— 同一个盘上移动只是改名，瞬间完成
    a, b = os.path.join(src, "codec"), os.path.join(dst, "codec")
    if os.path.isdir(a) and not os.path.exists(b):
        try:
            shutil.move(a, b)
            moved.append("codec\\")
        except Exception:
            pass
    if moved and log:
        try:
            log("旧数据已搬进 %s（%d 项）" % (dst, len(moved)))
        except Exception:
            pass
    return moved


class Store:
    def __init__(self):
        self.path = os.path.join(data_dir(), "已下载记录.json")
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

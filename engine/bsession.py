# -*- coding: utf-8 -*-
"""B 站登录（可选）：借你自己的 Edge 扫码一次，本机记住

为什么要登录：不登录时 B 站的 DASH 只给 480P / 360P，720P 走的是另一条
「整段 mp4」通道。1080P / 4K 必须登录才给，而且给的是画面、声音两条流。
另外收藏夹、稍后再看也是账号数据，未登录一律 -101。

账号密码不经过本程序：
  1. 打开一个专用 Edge 窗口（独立配置目录，跟你平时用的浏览器互不影响）
  2. 你自己在里面扫码 / 登录，程序不碰键盘、不填表单、不知道你的密码
  3. 登录成功后，程序从浏览器的调试接口读一次 cookie（SESSDATA 等），
     用 Windows 自带的 DPAPI 加密，存到 exe 旁边的「B站登录.json」
  4. 关掉窗口。之后每次启动读回来直接用；点「退出登录」就删掉

DPAPI 的意思是「只有这台机器、这个 Windows 用户能解开」：把那个文件拷到
别人电脑上、或者换一个 Windows 账号，都解不出来。不上传、不联网、不写注册表。
"""
import base64
import ctypes
import json
import os
import threading
import time
from ctypes import wintypes

from engine.store import data_dir

from . import bilibili as bl
from . import browser
from .cdp import CDP

FILE = "B站登录.json"
PROFILE = "BiliLogin"           # 与抖音那套完全分开的浏览器配置目录
LOGIN_PAGE = "https://www.bilibili.com/"
KEEP = ("SESSDATA", "bili_jct", "DedeUserID", "DedeUserID__ckMd5", "sid",
        "buvid3", "buvid4", "b_nut")

_lock = threading.Lock()


def path():
    return os.path.join(data_dir(), FILE)


# ===================== DPAPI =====================

class _BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD),
                ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(data):
    buf = ctypes.create_string_buffer(data, len(data))
    return _BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def protect(data):
    """Windows DPAPI 加密。失败抛 RuntimeError（宁可存不成，也不明文落盘）"""
    if os.name != "nt":
        raise RuntimeError("只有 Windows 才有 DPAPI")
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    src, keep = _blob(bytes(data))
    out = _BLOB()
    if not crypt32.CryptProtectData(ctypes.byref(src), "Heronry", None, None,
                                    None, 0, ctypes.byref(out)):
        raise RuntimeError("加密失败（错误 %d）" % kernel32.GetLastError())
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(out.pbData)


def unprotect(data):
    """DPAPI 解密；换机器 / 换用户 / 文件被改过都会失败，返回 b"" """
    if os.name != "nt":
        return b""
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    src, keep = _blob(bytes(data))
    out = _BLOB()
    if not crypt32.CryptUnprotectData(ctypes.byref(src), None, None, None,
                                      None, 0, ctypes.byref(out)):
        return b""
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(out.pbData)


# ===================== 存 / 取 =====================

def save(cookies, info=None):
    """存一份登录凭据（cookies 只挑 B 站那几个），返回 True/False"""
    ck = {k: str(v) for k, v in (cookies or {}).items() if k in KEEP and v}
    if not ck.get("SESSDATA"):
        return False
    info = dict(info or {})
    info["at"] = int(time.time())
    try:
        enc = protect(json.dumps(ck, ensure_ascii=False).encode("utf-8"))
    except Exception:
        return False
    doc = {"v": 1, "at": info["at"],
           "enc": base64.b64encode(enc).decode("ascii"),
           "info": {k: info.get(k) for k in ("uname", "mid", "vip", "face")}}
    p = path()
    with _lock:
        tmp = p + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(doc, f, ensure_ascii=False)
            try:
                os.chmod(tmp, 0o600)
            except Exception:
                pass
            os.replace(tmp, p)
        except Exception:
            try:
                os.remove(tmp)
            except Exception:
                pass
            return False
    return True


def load():
    """读回本机存的凭据，返回 (cookies, info)；没有或解不开返回 ({}, {})"""
    p = path()
    if not os.path.exists(p):
        return {}, {}
    try:
        with open(p, encoding="utf-8") as f:
            doc = json.load(f)
        enc = base64.b64decode(doc.get("enc") or "")
    except Exception:
        return {}, {}
    raw = unprotect(enc)
    if not raw:
        return {}, {}
    try:
        ck = json.loads(raw.decode("utf-8"))
    except Exception:
        return {}, {}
    if not isinstance(ck, dict) or not ck.get("SESSDATA"):
        return {}, {}
    return ck, (doc.get("info") or {})


def clear():
    """退出登录：删文件 + 清掉内存里的 cookie"""
    bl.clear_cookies()
    try:
        os.remove(path())
    except Exception:
        pass


def saved_info():
    """只看「本机有没有存过、存的是谁」，不解密 cookie —— 启动时画界面用"""
    try:
        with open(path(), encoding="utf-8") as f:
            doc = json.load(f)
        return doc.get("info") or {}
    except Exception:
        return {}


def apply():
    """启动时把存着的凭据装进 bilibili 模块，返回 info（无凭据返回 {}）"""
    ck, info = load()
    if ck:
        bl.set_cookies(ck)
    else:
        bl.clear_cookies()
    return info


def verify(timeout=15):
    """拿当前 cookie 问一次 nav：有效返回 info，无效返回 {}"""
    if not bl.has_cookie():
        return {}
    try:
        n = bl.nav(timeout)
    except Exception:
        return {}
    if not n.get("isLogin"):
        return {}
    return {"uname": n.get("uname") or "", "mid": n.get("mid") or "",
            "vip": bool(n.get("vip")), "face": n.get("face") or ""}


# ===================== 登录（借浏览器扫码） =====================

def cookies_from(cdp):
    """从浏览器里读一次 B 站 cookie，返回 {name: value}"""
    try:
        r = cdp.call("Network.getAllCookies", {}, timeout=10)
    except Exception:
        return {}
    out = {}
    for c in (r.get("cookies") or []):
        dom = (c.get("domain") or "").lower()
        name = c.get("name") or ""
        if "bilibili" not in dom or name not in KEEP:
            continue
        if c.get("value"):
            out[name] = c["value"]
    return out


def login(log=print, on_step=None, stop=None, timeout=300):
    """打开专用 Edge，让用户自己扫码；成功返回 info，取消/超时返回 {}

    整个过程程序只看浏览器里的 cookie，不碰账号密码、不填任何表单。
    """
    say = on_step or (lambda t, c=None: None)
    br = browser.Browser(LOGIN_PAGE, log=log, match="bilibili.com", profile=PROFILE)
    old = dict(bl.COOKIES)
    cdp = None
    try:
        say("正在打开登录窗口…")
        ws = br.start()
        cdp = CDP(ws)
        say("请在窗口里扫码或登录（完成后这一页会自动关掉）")
        deadline = time.time() + max(30, int(timeout))
        last = ""
        while time.time() < deadline:
            if stop is not None and stop.is_set():
                bl.set_cookies(old)
                return {}
            try:
                ck = cookies_from(cdp)
            except Exception:
                ck = {}
            if ck.get("SESSDATA"):
                bl.set_cookies(ck)
                info = verify()
                if info:
                    ok = save(ck, info)
                    if not ok:
                        log("登录成功，但本地加密保存失败（可能被安全软件拦了）")
                    say("登录成功：%s" % (info.get("uname") or "已登录"))
                    return info
                last = "读到 cookie 但还没生效，稍等…"
            else:
                last = "等待扫码…"
            say(last)
            time.sleep(1.6)
        bl.set_cookies(old)
        say("等太久了，先不登了")
        return {}
    except Exception as e:
        bl.set_cookies(old)
        raise
    finally:
        try:
            if cdp is not None:
                cdp.close()
        except Exception:
            pass
        try:
            br.close()
        except Exception:
            pass


def logout():
    """退出登录，顺带把浏览器里那份也清掉（下次要登录会重新扫码）"""
    clear()
    try:
        d = browser.profile_dir(PROFILE)
        import shutil
        shutil.rmtree(d, ignore_errors=True)
    except Exception:
        pass

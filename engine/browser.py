"""启动 / 关闭一个专用的 Edge 实例（独立配置目录，不干扰你平时用的浏览器）"""
import json
import os
import socket
import subprocess
import sys
import time

from .cdp import http_json

EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
]


def find_browser():
    # 1) 注册表 App Paths
    try:
        import winreg
        for key in (r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe",
                    r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe"):
            for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                try:
                    h = winreg.OpenKey(root, key)
                    p = winreg.QueryValueEx(h, "")[0]
                    if p and os.path.exists(p):
                        return p
                except Exception:
                    pass
    except Exception:
        pass
    # 2) 常见路径
    for p in EDGE_CANDIDATES:
        if os.path.exists(p):
            return p
    return None


def _free_port(start=9411, end=9500):
    for p in range(start, end):
        s = socket.socket()
        try:
            s.bind(("127.0.0.1", p))
            s.close()
            return p
        except OSError:
            s.close()
    raise RuntimeError("找不到可用端口")


def _home(profile=None):
    """浏览器数据放哪儿。profile 是给「B 站登录」另开一套用的，
    默认还是抖音那个目录 —— 两边的登录态不能混在一个配置里。"""
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    d = os.path.join(base, profile or "DouyinBackup")
    os.makedirs(d, exist_ok=True)
    return d


def profile_dir(profile=None):
    d = os.path.join(_home(profile), "browser-profile")
    os.makedirs(d, exist_ok=True)
    return d


def cookie_file(profile=None):
    return os.path.join(_home(profile), "login.json")


def port_file(profile=None):
    return os.path.join(_home(profile), "port.txt")


def save_cookies(cdp):
    """把抖音登录 cookie 另存一份到本地。

    浏览器自己会把 cookie 写进配置目录，但如果程序被任务管理器强杀、
    或者关机时进程被硬结束，内存里的 sessionid 就来不及落盘，只能重新扫码。
    这里额外留一份，下次启动发现没登录就用它还原。
    """
    try:
        r = cdp.call("Network.getAllCookies", {}, timeout=10)
    except Exception:
        return 0
    keep = [c for c in (r.get("cookies") or [])
            if "douyin" in (c.get("domain") or "")]
    if not any(c.get("name") == "sessionid" and c.get("value") for c in keep):
        return 0
    try:
        with open(cookie_file(), "w", encoding="utf-8") as f:
            json.dump(keep, f)
        try:
            os.chmod(cookie_file(), 0o600)
        except Exception:
            pass
    except Exception:
        return 0
    return len(keep)


def load_cookies(cdp):
    """从本地备份还原登录态，返回成功写入的条数"""
    p = cookie_file()
    if not os.path.exists(p):
        return 0
    try:
        with open(p, "r", encoding="utf-8") as f:
            arr = json.load(f)
    except Exception:
        return 0
    n = 0
    for c in arr:
        if not c.get("name") or c.get("value") is None:
            continue
        params = {
            "name": c["name"],
            "value": c["value"],
            "domain": c.get("domain") or ".douyin.com",
            "path": c.get("path") or "/",
            "secure": bool(c.get("secure")),
            "httpOnly": bool(c.get("httpOnly")),
        }
        try:
            if c.get("expires") and float(c["expires"]) > 0:
                params["expires"] = float(c["expires"])
        except Exception:
            pass
        ss = (c.get("sameSite") or "").capitalize()
        if ss in ("Strict", "Lax", "None"):
            params["sameSite"] = ss
        try:
            if cdp.call("Network.setCookie", params, timeout=5).get("success"):
                n += 1
        except Exception:
            pass
    return n


def _port_open(port, timeout=0.08):
    """先快速摸一下端口通不通。直接 http_json 挨个试，遇到防火墙丢包会白等很久。"""
    s = socket.socket()
    s.settimeout(timeout)
    try:
        s.connect(("127.0.0.1", port))
        return True
    except Exception:
        return False
    finally:
        try:
            s.close()
        except Exception:
            pass


def _try_reuse_port(port, exact, match="douyin.com"):
    try:
        targets = http_json("http://127.0.0.1:%d/json/list" % port, timeout=0.8)
    except Exception:
        return None
    pages = [t for t in targets if t.get("type") == "page"]
    if not pages:
        return None
    pick = None
    for t in pages:
        if match in (t.get("url") or ""):
            pick = t
            break
    if pick is None:
        if not exact:
            return None           # 扫到的端口必须能确认是我们的，否则不乱接管
        pick = pages[0]
    return pick.get("webSocketDebuggerUrl")


class Browser:
    def __init__(self, url="https://www.douyin.com/", log=print,
                 match="douyin.com", profile="DouyinBackup"):
        self.url = url
        self.log = log
        self.match = match            # 认页面用：接管已开窗口时只认带这个域名的
        self.profile = profile        # 配置目录：B 站登录用另一套，别混进抖音的
        self.proc = None
        self.port = None
        self.exe = None
        self.ws = None
        self.reused = False

    def _try_reuse(self):
        """上次的浏览器窗口还开着就直接接管。

        同一个配置目录只能有一个 Chromium 实例，硬启第二个必然失败；
        与其报错让用户自己去关窗口，不如直接连上还开着的那个。
        先看上次记下的端口，没有就扫一遍（扫的时候只认带抖音页面的实例）。
        """
        saved = None
        try:
            p = port_file(self.profile)
            if os.path.exists(p):
                saved = int(open(p, "r").read().strip())
        except Exception:
            saved = None

        # 上次记的端口先试，通了就直接用（最常见的情况：窗口还开着）
        if saved and _port_open(saved):
            ws = _try_reuse_port(saved, exact=True, match=self.match)
            if ws:
                self.port = saved
                self.reused = True
                self.ws = ws
                self.log("接管已开着的浏览器窗口（端口 %d）" % saved)
                return ws

        # 记的端口不通：快速扫一遍。先用 socket 摸，只有通的才去问 /json/list
        for port in range(9411, 9500):
            if port == saved or not _port_open(port):
                continue
            ws = _try_reuse_port(port, exact=False, match=self.match)
            if ws:
                self.port = port
                self.reused = True
                self.ws = ws
                self.log("接管已开着的浏览器窗口（端口 %d）" % port)
                try:
                    with open(port_file(self.profile), "w") as f:
                        f.write(str(port))
                except Exception:
                    pass
                return ws
        return None

    def start(self, headless=False):
        self.exe = find_browser()
        ws = self._try_reuse()
        if ws:
            return ws
        if not self.exe:
            raise RuntimeError("没有找到 Edge 或 Chrome 浏览器，请先安装 Microsoft Edge。")
        self.port = _free_port()
        args = [
            self.exe,
            "--remote-debugging-port=%d" % self.port,
            "--user-data-dir=%s" % profile_dir(self.profile),
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-features=msEdgeFirstRunExperience,msEdgeSidebarV2,msImplicitSignin",
            "--disable-background-timer-throttling",
            "--disable-backgrounding-occluded-windows",
            "--disable-renderer-backgrounding",
            "--window-size=1280,900",
            "--app=%s" % self.url,
        ]
        if headless:
            args.insert(1, "--headless=new")

        creation = 0
        if sys.platform == "win32":
            creation = subprocess.CREATE_NO_WINDOW
        self.proc = subprocess.Popen(args, creationflags=creation)
        self.log("浏览器已启动（端口 %d）" % self.port)

        # 等调试端口就绪
        ws = None
        first_page = None
        deadline = time.time() + 30
        while time.time() < deadline:
            try:
                targets = http_json("http://127.0.0.1:%d/json/list" % self.port)
                pages = [t for t in targets if t.get("type") == "page"]
                for t in pages:
                    if self.match in (t.get("url") or ""):
                        ws = t.get("webSocketDebuggerUrl")
                        break
                if ws:
                    break
                if pages and first_page is None:
                    first_page = pages[0].get("webSocketDebuggerUrl")
            except Exception:
                pass
            time.sleep(0.4)

        if not ws:
            ws = first_page

        if not ws:
            raise RuntimeError("浏览器调试端口连接失败，可能被安全软件拦截了。")
        self.ws = ws
        try:
            with open(port_file(self.profile), "w") as f:
                f.write(str(self.port))
        except Exception:
            pass
        return ws

    def alive(self):
        if self.proc is not None:
            return self.proc.poll() is None
        if self.reused and self.port:
            try:
                http_json("http://127.0.0.1:%d/json/version" % self.port, timeout=1.5)
                return True
            except Exception:
                return False
        return False

    def close(self, kill=False):
        """关闭浏览器。

        关键：必须让浏览器自己走正常退出流程，否则登录 cookie 不会写盘——
        用 taskkill /F 强杀，内存里的 sessionid 会直接丢掉，下次就得重新扫码。
        """
        if not self.proc and not (self.reused and self.ws):
            return
        # 1) 优雅退出
        if not kill and self.ws:
            try:
                from .cdp import CDP
                c = CDP(self.ws)
                try:
                    c.call("Browser.close", {}, timeout=3)
                except Exception:
                    pass          # 正常退出时这条不会回响应，超时属正常
                try:
                    c.close()
                except Exception:
                    pass
            except Exception:
                pass
        deadline = time.time() + (0 if kill else 6)
        if self.proc is not None:
            while time.time() < deadline:
                if self.proc.poll() is not None:
                    break
                time.sleep(0.25)
        # 2) 仍不退出就强杀
        if self.proc is not None and self.proc.poll() is None:
            try:
                subprocess.run(["taskkill", "/PID", str(self.proc.pid), "/T", "/F"],
                               capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
            except Exception:
                pass
        self.proc = None
        self.ws = None
        self.reused = False
        try:
            os.remove(port_file(self.profile))
        except Exception:
            pass

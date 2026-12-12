"""
极简 WebSocket + Chrome DevTools Protocol 客户端
仅依赖 Python 标准库。
"""
import base64
import json
import os
import socket
import struct
import threading
import urllib.request


class _Reader:
    def __init__(self, sock):
        self.s = sock
        self.buf = b""

    def read_exact(self, n):
        while len(self.buf) < n:
            chunk = self.s.recv(max(8192, n - len(self.buf)))
            if not chunk:
                raise ConnectionError("websocket closed")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def read_until(self, sep):
        while sep not in self.buf:
            chunk = self.s.recv(8192)
            if not chunk:
                raise ConnectionError("websocket closed")
            self.buf += chunk
        i = self.buf.index(sep) + len(sep)
        out, self.buf = self.buf[:i], self.buf[i:]
        return out


class WebSocket:
    def __init__(self, url, timeout=60):
        assert url.startswith("ws://"), url
        rest = url[5:]
        if "/" in rest:
            hostport, path = rest.split("/", 1)
            path = "/" + path
        else:
            hostport, path = rest, "/"
        host, _, port = hostport.partition(":")
        port = int(port or 80)

        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.settimeout(None)
        self.rd = _Reader(self.sock)

        key = base64.b64encode(os.urandom(16)).decode()
        req = (
            "GET %s HTTP/1.1\r\n"
            "Host: %s\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            "Sec-WebSocket-Key: %s\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n" % (path, hostport, key)
        )
        self.sock.sendall(req.encode())

        head = self.rd.read_until(b"\r\n\r\n").decode("latin-1")
        if "101" not in head.split("\r\n")[0]:
            raise ConnectionError("handshake failed: " + head.split("\r\n")[0])
        self.closed = False
        self._lock = threading.Lock()

    # ---------- 发送 ----------
    def send_text(self, text):
        data = text.encode("utf-8")
        n = len(data)
        hdr = bytearray([0x81])
        if n < 126:
            hdr.append(0x80 | n)
        elif n < 65536:
            hdr.append(0x80 | 126)
            hdr += struct.pack(">H", n)
        else:
            hdr.append(0x80 | 127)
            hdr += struct.pack(">Q", n)
        mask = os.urandom(4)
        hdr += mask
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        with self._lock:
            self.sock.sendall(bytes(hdr) + masked)

    # ---------- 接收 ----------
    def recv_text(self):
        chunks = []
        while True:
            b1, b2 = self.rd.read_exact(2)
            fin = b1 & 0x80
            opcode = b1 & 0x0F
            masked = b2 & 0x80
            ln = b2 & 0x7F
            if ln == 126:
                ln = struct.unpack(">H", self.rd.read_exact(2))[0]
            elif ln == 127:
                ln = struct.unpack(">Q", self.rd.read_exact(8))[0]
            mask = self.rd.read_exact(4) if masked else None
            payload = self.rd.read_exact(ln) if ln else b""
            if mask:
                payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))

            if opcode == 0x8:      # close
                self.closed = True
                raise ConnectionError("closed by peer")
            if opcode == 0x9:      # ping
                continue
            if opcode == 0xA:      # pong
                continue
            chunks.append(payload)
            if fin:
                return b"".join(chunks).decode("utf-8", "replace")

    def close(self):
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except Exception:
            pass
        try:
            self.sock.close()
        except Exception:
            pass


class CDP:
    """一个 page target 上的 CDP 会话。"""

    def __init__(self, ws_url):
        self.ws = WebSocket(ws_url)
        self._id = 0
        self._lock = threading.Lock()
        self._waiters = {}
        self._handlers = {}
        self._closed = False
        self._t = threading.Thread(target=self._loop, daemon=True)
        self._t.start()

    def on(self, method, fn):
        self._handlers.setdefault(method, []).append(fn)

    def clear_handlers(self):
        """重新采集时清掉上一轮的监听，避免重复处理同一条响应"""
        self._handlers = {}

    def _loop(self):
        while not self._closed:
            try:
                raw = self.ws.recv_text()
            except Exception:
                self._closed = True
                break
            try:
                msg = json.loads(raw)
            except Exception:
                continue
            mid = msg.get("id")
            if mid is not None:
                w = self._waiters.pop(mid, None)
                if w:
                    w[1] = msg
                    w[0].set()
            else:
                m = msg.get("method")
                if m:
                    for fn in self._handlers.get(m, ()):
                        try:
                            fn(msg.get("params") or {})
                        except Exception:
                            pass
        # 唤醒所有等待者
        for mid, w in list(self._waiters.items()):
            w[1] = {"error": {"message": "connection closed"}}
            w[0].set()

    def call(self, method, params=None, timeout=30):
        if self._closed:
            raise ConnectionError("cdp closed")
        with self._lock:
            self._id += 1
            mid = self._id
        ev = threading.Event()
        slot = [ev, None]
        self._waiters[mid] = slot
        self.ws.send_text(json.dumps({"id": mid, "method": method, "params": params or {}}))
        if not ev.wait(timeout):
            self._waiters.pop(mid, None)
            raise TimeoutError("CDP timeout: " + method)
        resp = slot[1] or {}
        if "error" in resp:
            raise RuntimeError(resp["error"].get("message") or "cdp error")
        return resp.get("result") or {}

    def evaluate(self, expr, await_promise=False):
        r = self.call("Runtime.evaluate", {
            "expression": expr,
            "returnByValue": True,
            "awaitPromise": await_promise,
            "userGesture": True,
        })
        if r.get("exceptionDetails"):
            raise RuntimeError(str(r["exceptionDetails"].get("text")))
        return (r.get("result") or {}).get("value")

    def close(self):
        self._closed = True
        try:
            self.ws.close()
        except Exception:
            pass


_OPENER = None


def http_json(url, timeout=5):
    """读 CDP 的 /json/* 接口。

    注意：这里必须绕过系统代理。本机开着 HTTP_PROXY=http://127.0.0.1:14043 时，
    urllib 会把 http://127.0.0.1:9411/... 这种回环请求也丢给代理，
    结果每个探测都要白等超时——启动浏览器因此慢到 50 多秒。
    """
    global _OPENER
    if _OPENER is None:
        _OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with _OPENER.open(url, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))

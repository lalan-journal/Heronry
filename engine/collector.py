"""采集器：用 CDP 观察页面自身的作品列表请求 + 自动滚动加载"""
import json
import queue
import re
import threading
import time

API_RE = re.compile(r"(/aweme/v[12]/web/|/aweme/v[12]/aweme/)")
# 作品列表（作者主页）与"喜欢"列表是两个完全不同的接口：
#   /aweme/v1/web/aweme/post/      → 该作者自己发的作品      ← 要的
#   /aweme/v1/web/aweme/favorite/  → 该作者点过赞的别人作品  ← 绝不能混进来
POST_RE = re.compile(r"/aweme/v\d/web/aweme/post/")
FAV_RE = re.compile(r"/aweme/v\d/web/aweme/favorite/")

SCROLL_JS = """
(function(){
  try{
    var sc = document.scrollingElement || document.documentElement;
    window.scrollTo(0, sc.scrollHeight);
    var ns = document.querySelectorAll('div');
    for (var i=0;i<ns.length;i++){
      var e = ns[i];
      if (e.scrollHeight - e.clientHeight > 400 && e.clientHeight > 250){
        e.scrollTop = e.scrollHeight;
      }
    }
    return sc.scrollHeight;
  }catch(e){ return -1; }
})()
"""

NO_MORE_JS = """
(function(){
  try{
    var t = document.body ? document.body.innerText : '';
    return /暂时没有更多了|暂无更多|没有更多作品/.test(t);
  }catch(e){ return false; }
})()
"""


def slim(a):
    v = a.get("video") or {}
    imgs = None
    if a.get("images"):
        imgs = []
        for im in a["images"]:
            urls = (im or {}).get("url_list") or []
            if urls:
                imgs.append(urls[:3])
    play = ((v.get("play_addr") or {}).get("url_list") or [])[:2]
    br = []
    for b in (v.get("bit_rate") or [])[:4]:
        u = ((b.get("play_addr") or {}).get("url_list") or [None])[0]
        if u:
            br.append({"u": u, "w": b.get("width") or 0, "h": b.get("height") or 0})
    cover = ""
    for key in ("cover", "origin_cover", "dynamic_cover"):
        L = ((v.get(key) or {}).get("url_list") or [])
        if L:
            cover = L[0]
            break
    if not cover and imgs:
        cover = imgs[0][0]
    author = a.get("author") or {}
    st = a.get("statistics") or {}
    return {
        "id": str(a.get("aweme_id") or ""),
        "desc": a.get("desc") or "",
        "ct": int(a.get("create_time") or 0),
        "imgs": imgs,
        "play": play,
        "br": br,
        "cover": cover,
        "dur": v.get("duration") or 0,
        "nick": author.get("nickname") or "",
        "uid": author.get("sec_uid") or "",
        # 互动数据：备份下来以后能按热度筛，页面没了也还留着
        "digg": int(st.get("digg_count") or 0),
        "cmt": int(st.get("comment_count") or 0),
        "shr": int(st.get("share_count") or 0),
        "fav": int(st.get("collect_count") or 0),
    }


class Collector:
    def __init__(self, cdp, on_items=None, on_status=None, log=print,
                 target_uid="", want="post"):
        self.cdp = cdp
        self.on_items = on_items or (lambda items: None)
        self.on_status = on_status or (lambda **kw: None)
        self.log = log
        self.items = {}
        self.ids = set()
        self.seen_urls = set()
        self.target_uid = target_uid   # 只收这个 sec_uid 的作品
        self.want = want               # post=作品列表 / favorite=喜欢列表
        self.dropped = 0               # 被过滤掉的条数（别人的作品）
        self._req = {}          # requestId -> url
        self._body_q = queue.Queue()
        self._stop = threading.Event()
        self._running = False
        self._n = 0

    # ---------- 事件 ----------
    def install(self):
        cdp = self.cdp
        # 上一轮的监听先清掉，否则重复采集会收到重复事件
        try:
            cdp.clear_handlers()
        except Exception:
            pass

        def on_resp(p):
            url = ((p.get("response") or {}).get("url") or "")
            mime = ((p.get("response") or {}).get("mimeType") or "")
            if API_RE.search(url) and ("json" in mime or mime == ""):
                self._req[p.get("requestId")] = url

        def on_finish(p):
            rid = p.get("requestId")
            if rid in self._req:
                self._body_q.put((rid, self._req.pop(rid)))

        cdp.on("Network.responseReceived", on_resp)
        cdp.on("Network.loadingFinished", on_finish)
        cdp.call("Network.enable", {"maxTotalBufferSize": 200 * 1024 * 1024})
        t = threading.Thread(target=self._body_worker, daemon=True)
        t.start()
        return self

    def _body_worker(self):
        """单独的线程取响应体，避免在 CDP 读线程里同步调用造成死锁"""
        while not self._stop.is_set():
            try:
                rid, url = self._body_q.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                r = self.cdp.call("Network.getResponseBody", {"requestId": rid}, timeout=15)
                body = r.get("body") or ""
                if r.get("base64Encoded"):
                    import base64
                    body = base64.b64decode(body).decode("utf-8", "replace")
                self._ingest(url, body)
            except Exception:
                pass

    def _ingest(self, url, body):
        try:
            data = json.loads(body)
        except Exception:
            return
        lst = data.get("aweme_list") if isinstance(data, dict) else None
        if not lst:
            return

        # ① 先按接口归类。抖音页面上会同时加载"作品"和"喜欢"两个列表，
        #    "喜欢"里全是别人点过赞的视频，混进来就会把别人的作品下走。
        if POST_RE.search(url):
            kind = "post"
        elif FAV_RE.search(url):
            kind = "favorite"
        else:
            kind = "other"

        if kind in ("post", "favorite"):
            if kind != self.want:
                self.dropped += len(lst)
                return
            # 作品列表一定是"某个作者自己的作品"，所以第一批就能认出目标作者是谁。
            # 但"喜欢"列表里全是别人被点赞的视频，作者和主页主人不同，不能这么认。
            if kind == "post" and not self.target_uid:
                try:
                    u0 = ((lst[0] or {}).get("author") or {}).get("sec_uid") or ""
                    if u0:
                        self.target_uid = u0
                        self.log("已识别作者 ID：%s…" % u0[:18])
                except Exception:
                    pass
        elif not self.target_uid:
            # 未知接口又不知道目标作者是谁 → 无法判断归属，宁可不收
            self.dropped += len(lst)
            return

        # 只有抓"作品列表"时才按作者过滤；抓"点赞"时作者本来就都不是主页主人
        filter_by_author = (self.want == "post" and bool(self.target_uid))

        fresh = []
        for a in lst:
            try:
                it = slim(a)
            except Exception:
                continue
            if not it["id"] or it["id"] in self.ids:
                continue
            # ② 再按作者二次校验：只留目标账号自己的作品
            if filter_by_author and it["uid"] != self.target_uid:
                self.dropped += 1
                continue
            self.ids.add(it["id"])
            self.items[it["id"]] = it
            fresh.append(it)
        if fresh:
            self._n = len(self.items)
            try:
                self.on_items(fresh)
            except Exception:
                pass
            self.on_status(total=self._n, running=self._running)

    # ---------- 滚动采集 ----------
    def current_secuid(self):
        try:
            href = self.cdp.evaluate("location.href") or ""
        except Exception:
            href = ""
        m = re.search(r"/user/([^/?#]+)", href)
        uid = m.group(1) if m else ""
        if uid and uid != "self":
            return uid, href
        # /user/self 不会自动改地址栏，只能从页面里把 sec_uid 挖出来
        try:
            js = ("(function(){try{"
                  "var h=document.documentElement.innerHTML;"
                  "var i=h.indexOf('/user/MS4w');"
                  "if(i<0){return '';}"
                  "var s=h.slice(i+6);var m=s.match(/^[A-Za-z0-9_\\-]+/);"
                  "return m?m[0]:'';}catch(e){return '';}})()")
            u = self.cdp.evaluate(js) or ""
            if u:
                return u, href
        except Exception:
            pass
        return "", href

    def scroll_until_done(self, max_items=0, idle_rounds=7, tick=1.15):
        self._running = True
        self._stop.clear()
        stall = 0
        last = self._n
        rounds = 0
        self.on_status(total=self._n, running=True)
        while not self._stop.is_set():
            rounds += 1
            try:
                self.cdp.evaluate(SCROLL_JS)
            except Exception as e:
                self.log("滚动异常：%s" % e)
                break
            time.sleep(tick)
            if self._n > last:
                last = self._n
                stall = 0
            else:
                stall += 1
            self.on_status(total=self._n, running=True, stall=stall)
            if max_items and self._n >= max_items:
                self.log("已达到上限 %d 条，停止" % max_items)
                break
            if stall >= idle_rounds:
                break
            if stall >= 2:
                try:
                    if self.cdp.evaluate(NO_MORE_JS):
                        break
                except Exception:
                    pass
        self._running = False
        self.on_status(total=self._n, running=False, done=True)
        return list(self.items.values())

    def stop(self):
        self._stop.set()
        self._running = False

    def is_running(self):
        return self._running

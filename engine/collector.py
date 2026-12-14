"""采集器：用 CDP 观察页面自身的作品列表请求 + 自动滚动加载"""
import json
import queue
import re
import threading
import time

try:                      # 日志也要跟着中英切换；万一取不到就退回中文原文
    from i18n import tr
except Exception:
    def tr(s):
        return s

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

TOP_JS = """
(function(){
  try{
    window.scrollTo(0, 0);
    var ns = document.querySelectorAll('div');
    for (var i=0;i<ns.length;i++){
      var e = ns[i];
      if (e.scrollHeight - e.clientHeight > 400 && e.clientHeight > 250){
        e.scrollTop = 0;
      }
    }
    return 1;
  }catch(e){ return 0; }
})()
"""

# 页面"到底了没有"的探针。判据不能只看它的自述文字——抖音主页里
# 「暂时没有更多了」这句在其它标签页/模板里一直躺在 DOM 里，作品列表明明
# 还有几十条也会读到，于是采 6 条就收工。所以这里改成量进度：
#   滚动容器总高度、滚动位置、作品卡片数 —— 三个数有没有长。
PROBE_JS = """
(function(){
  try{
    var out = {csh: 0, cst: 0, cch: 0, dsh: 0, cards: 0, vh: 0, vw: 0};
    var ns = document.querySelectorAll('div');
    for (var i=0;i<ns.length;i++){
      var e = ns[i];
      if (e.clientHeight > 250 && e.scrollHeight - e.clientHeight > 300){
        if (e.scrollHeight > out.csh){
          out.csh = e.scrollHeight; out.cst = Math.round(e.scrollTop);
          out.cch = e.clientHeight;
        }
      }
    }
    var de = document.documentElement;
    out.dsh = de ? de.scrollHeight : 0;
    if (!out.cst) { out.cst = Math.round(window.pageYOffset || 0); }
    out.cards = document.querySelectorAll(
      'a[href*="/video/"], a[href*="/note/"], li[data-e2e*="post"]').length;
    out.vh = window.innerHeight || 0;
    out.vw = window.innerWidth || 0;
    return out;
  }catch(e){ return {csh:0,cst:0,cch:0,dsh:0,cards:0,vh:0,vw:0}; }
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

# 主页上头写着"作品 43"这种数字。采集完拿它对一下，就知道有没有漏。
# 只当"要不要再滚一会儿"的参考，读错了最多多滚几屏，不会少采。
COUNT_JS = """
(function(){
  try{
    var t = document.body ? document.body.innerText : '';
    var m = t.match(/作品\\s*[:：]?\\s*([0-9][0-9,]*)/);
    if (!m) { m = t.match(/([0-9][0-9,]*)\\s*作品/); }
    if (!m) return 0;
    return parseInt(String(m[1]).replace(/,/g, ''), 10) || 0;
  }catch(e){ return 0; }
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
        self.author_total = 0          # 主页上显示的作品总数（用来判断采全了没有）
        self._req = {}          # requestId -> url
        self._body_q = queue.Queue()
        self._stop = threading.Event()
        self._running = False
        self._n = 0
        # 单条作品页：接口给的是 aweme_detail（一个对象，不是列表）
        self.got_one = threading.Event()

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
        # 单条作品页走的是 /aweme/v1/web/aweme/detail/，回的是 aweme_detail。
        # 这条只看一条，所以不按作者过滤：用户点名要的就是它。
        if isinstance(data, dict) and data.get("aweme_detail"):
            self._take_one(data["aweme_detail"])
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
            # 顺手记下作者的作品总数：接口里带着，比读页面文字准
            if kind == "post":
                try:
                    at = int(((lst[0] or {}).get("author") or {}).get("aweme_count") or 0)
                    if at > self.author_total:
                        self.author_total = at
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

    def _take_one(self, det):
        """收下这一条（want 不是 one 就不收，别让详情页的数据混进列表采集）"""
        if self.want != "one":
            return
        try:
            it = slim(det)
        except Exception:
            return
        if not it.get("id") or it["id"] in self.ids:
            return
        self.ids.add(it["id"])
        self.items[it["id"]] = it
        self._n = len(self.items)
        try:
            self.on_items([it])
        except Exception:
            pass
        self.on_status(total=self._n, running=self._running)
        self.got_one.set()

    def wait_one(self, timeout=30.0, log=None):
        """等单条的数据到位；超时返回空（调用方如实说「没读到」）"""
        say = log or self.log
        say(tr("等这一条的数据…"))
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.got_one.is_set():
                break
            if self._stop.is_set():
                return []
            time.sleep(0.4)
        return list(self.items.values())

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

    def _probe(self):
        try:
            v = self.cdp.evaluate(PROBE_JS)
        except Exception:
            v = None
        return v if isinstance(v, dict) else {}

    def _wheel(self, probe):
        """发一次真实的滚轮事件。

        JS 里改 scrollTop 有时不触发页面自己的懒加载（抖音用的是观察者 +
        滚动事件），发一个浏览器层面的滚轮更接近人手滚，命中率高得多。
        两者都发，谁生效算谁的。
        """
        try:
            w = int(probe.get("vw") or 0) or 1200
            h = int(probe.get("vh") or 0) or 800
            self.cdp.call("Input.dispatchMouseEvent", {
                "type": "mouseWheel",
                "x": w // 2, "y": h // 2,
                "deltaX": 0, "deltaY": 1200,
                "pointerType": "mouse",
            }, timeout=8)
        except Exception:
            pass

    def wait_for_list(self, timeout=25.0, log=None):
        """等作品列表真的渲染出来再开始滚。

        刚导航完就滚，列表容器还没挂上，滚的是空气——滚了几轮没有新数据，
        就误判成"这个号只有几条"。
        """
        t0 = time.time()
        logged = False
        while time.time() - t0 < timeout:
            p = self._probe()
            if (p.get("cards") or 0) > 0 or (p.get("dsh") or 0) > 1500:
                # 再给它一点时间把首屏那批接口发出去
                time.sleep(0.8)
                return True
            if not logged and time.time() - t0 > 6:
                if log:
                    log(tr("等页面把作品列表渲染出来…"))
                logged = True
            time.sleep(0.5)
        return False

    def scroll_until_done(self, max_items=0, idle_rounds=12, tick=1.15,
                          expect=0, grace_rounds=0, max_seconds=240,
                          reset=False, quiet=False):
        """滚到底为止。

        判据只有一条：**加载进度有没有前进**。
        进度 = 已采条数 / 滚动容器高度 / 文档高度 / 作品卡片数，任意一个变大。

        两处和以前不同，都是实测踩出来的：
        1. 不再信页面里那句「暂时没有更多了」——它一直躺在 DOM 里，
           于是"60 个作品采 6 个"就收工了。只在条数够了或确实没进度时才停。
        2. 停住不等于到底。停够 idle_rounds 轮且离主页显示的总数还差得远，
           就**回到顶部再滚下来**重新触发一次加载（最多 6 次），而不是直接放弃。
        """
        self._running = True
        self._stop.clear()
        stall = 0
        last_n = self._n
        last_shape = None
        kicks = 0
        t0 = time.time()
        want = expect or self.author_total
        if not want:
            try:
                v = self.cdp.evaluate(COUNT_JS)
                if isinstance(v, (int, float)) and v > 0:
                    want = int(v)
                    self.author_total = want
            except Exception:
                pass

        if not self.wait_for_list(log=None if quiet else self.log):
            if not quiet:
                self.log(tr("页面作品列表迟迟没出来，先按现有的采"))

        if reset:
            try:
                self.cdp.evaluate(TOP_JS)
            except Exception:
                pass
            time.sleep(1.4)      # 回到顶部再落下来，等于重新触发一次懒加载

        self.on_status(total=self._n, running=True)
        while not self._stop.is_set():
            if want and self._n >= want:
                break
            if max_items and self._n >= max_items:
                self.log(tr("已达到上限 %d 条，停止") % max_items)
                break
            p = self._probe()
            self._wheel(p)
            try:
                self.cdp.evaluate(SCROLL_JS)
            except Exception as e:
                self.log(tr("滚动异常：%s") % e)
                break
            time.sleep(tick)

            p = self._probe()
            shape = (p.get("csh") or 0, p.get("dsh") or 0, p.get("cards") or 0)
            moved = last_shape is not None and shape != last_shape
            last_shape = shape
            if self._n > last_n or moved:
                last_n = self._n
                stall = 0
            else:
                stall += 1
            self.on_status(total=self._n, running=True, stall=stall)

            if stall >= idle_rounds:
                short = bool(want) and not max_items and (self._n + 2 < want)
                if short and (time.time() - t0) < max_seconds and kicks < 3:
                    kicks += 1
                    if not quiet:
                        self.log(tr("滚动停住了（已有 %d 条 / 主页显示 %d 条），"
                                    "回到顶部重新触发第 %d 次…")
                                 % (self._n, want, kicks))
                    try:
                        self.cdp.evaluate(TOP_JS)
                    except Exception:
                        pass
                    time.sleep(1.6)
                    stall = 0
                    last_shape = None
                    continue
                break
            # 页面自己说"没有更多了"，只在条数已经对得上（或本来就不知道总数）时才作数
            if stall >= 4 and stall % 4 == 0:
                enough = (not want) or (self._n + 1 >= want)
                if enough:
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

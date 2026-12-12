"""按「抖音号 / 昵称」找作者。

做法和采集一样：不碰抖音的签名算法，而是让页面自己去搜，我们在旁边收响应。
搜索页会请求 /aweme/v1/web/discover/search/，响应里带 nickname / unique_id / sec_uid。
"""
import json
import queue
import threading
import time
import urllib.parse

SEARCH_URL = "https://www.douyin.com/search/%s?type=user"


def _walk_users(o, out, depth=0):
    if depth > 12:
        return
    if isinstance(o, dict):
        if o.get("sec_uid") and (o.get("nickname") or o.get("unique_id")):
            out.append(o)
        for v in o.values():
            _walk_users(v, out, depth + 1)
    elif isinstance(o, list):
        for v in o:
            _walk_users(v, out, depth + 1)


def _norm(u):
    return {
        "nick": (u.get("nickname") or "").strip(),
        "uid": (u.get("sec_uid") or "").strip(),
        "uniq": (u.get("unique_id") or u.get("short_id") or "").strip(),
        "fans": u.get("follower_count") or 0,
        "avatar": ((u.get("avatar_thumb") or {}).get("url_list") or [""])[0],
    }


def search_users(cdp, keyword, log=print, wait=6.0):
    """返回候选作者列表，按"匹配度 + 粉丝数"排序

    两条提前收工的路子（批量导入要搜几十次，硬等满 wait 太慢）：
    ① 已经出现抖音号精确命中 / 昵称完全一致 → 目标找到了，不再等；
    ② 有结果且 1.0 秒没再增加 → 认为翻完了。
    """
    keyword = (keyword or "").strip().lstrip("@")
    if not keyword:
        return []
    kwl = keyword.lower()

    cdp.clear_handlers()
    pend = {}
    box = queue.Queue()
    out = []
    seen = set()
    stop = threading.Event()

    def on_resp(p):
        resp = p.get("response") or {}
        url = resp.get("url") or ""
        # 只留搜索接口，别把页面那几百个请求都塞进队列（原来会拖慢 getResponseBody）
        if "search" in url and "json" in (resp.get("mimeType") or ""):
            pend[p.get("requestId")] = url

    def on_fin(p):
        rid = p.get("requestId")
        if rid in pend:
            # 这里跑在 CDP 读线程里，只能投递，不能同步 call
            box.put((rid, pend.pop(rid)))

    def worker():
        while not stop.is_set():
            try:
                rid, url = box.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                r = cdp.call("Network.getResponseBody", {"requestId": rid}, timeout=6)
                body = r.get("body") or ""
                if r.get("base64Encoded"):
                    import base64
                    body = base64.b64decode(body).decode("utf-8", "replace")
                data = json.loads(body)
            except Exception:
                continue
            found = []
            _walk_users(data, found)
            for u in found:
                item = _norm(u)
                if not item["uid"] or item["uid"] in seen:
                    continue
                seen.add(item["uid"])
                out.append(item)

    cdp.on("Network.responseReceived", on_resp)
    cdp.on("Network.loadingFinished", on_fin)
    cdp.call("Network.enable", {"maxTotalBufferSize": 64 * 1024 * 1024})
    threading.Thread(target=worker, daemon=True).start()

    url = SEARCH_URL % urllib.parse.quote(keyword)
    log("搜索「%s」…" % keyword)
    cdp.call("Page.navigate", {"url": url}, timeout=20)

    t0 = time.time()
    last_n, last_t = 0, time.time()
    scrolled = 0
    while time.time() - t0 < wait:
        time.sleep(0.25)
        if len(out) != last_n:
            last_n = len(out)
            last_t = time.time()
        if out:
            # ① 已经能确定就是这个号了 → 不用再等
            hit = any((u["uniq"] and u["uniq"].lower() == kwl) or
                      (u["nick"] and u["nick"].lower() == kwl) for u in out)
            if hit:
                break
            # ② 1 秒没再增加 → 认为翻完了
            if (time.time() - last_t) > 1.0:
                break
        if out and scrolled < 1 and time.time() - t0 > 1.2:
            try:
                cdp.evaluate("(function(){var s=document.scrollingElement||document.documentElement;"
                             "window.scrollTo(0,s.scrollHeight);return s.scrollHeight;})()")
            except Exception:
                pass
            scrolled += 1
            time.sleep(0.8)

    stop.set()

    # 排序：抖音号精确命中 > 昵称完全一致 > 昵称包含 > 粉丝多
    kw = keyword.lower()

    def key(it):
        uniq_hit = 1 if (it["uniq"] and it["uniq"].lower() == kw) else 0
        nick_hit = 1 if it["nick"].lower() == kw else 0
        nick_in = 1 if kw in it["nick"].lower() else 0
        return (-uniq_hit, -nick_hit, -nick_in, -(it["fans"] or 0))

    out.sort(key=key)
    return out

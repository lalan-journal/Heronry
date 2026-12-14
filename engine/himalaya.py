"""喜马拉雅：只读公开 RSS 的免费播客专辑

设计前提（实测 2026-12-13）：
  · 专辑的公开 feed 在 https://www.ximalaya.com/album/<ID>.xml
  · 免费播客专辑返回 200；付费 / 会员 / 没开 RSS 的专辑返回 204 空内容
    —— 也就是说「只下非会员」不是靠程序自觉，接口层面就把它们挡住了
  · feed 里的音频一律是 M4A（MP4 容器 + AAC），实测 2900 条 100% 如此
  · 音频直链 302 到腾讯云 CDN，不需要 cookie、不需要 Referer、没有加密

所以这里不模拟登录、不带任何登录态，只用 urllib 读一个公开 XML。
"""
import os
import re
import json
import time
import urllib.parse
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

from .downloader import Job, clean

FEED = "https://www.ximalaya.com/album/%s.xml"
SEARCH = "https://www.ximalaya.com/so/%s"
SITE = "https://www.ximalaya.com/album/%s"
SUGGEST = "https://search.ximalaya.com/suggest"
SUGGEST_V2 = "https://search.ximalaya.com/suggest/v2"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
ITUNES = "http://www.itunes.com/dtds/podcast-1.0.dtd"

# 专辑 ID 一般 6~9 位；太长的多半是单集 ID 或别的编号，不接
_ID_MIN, _ID_MAX = 5, 12


def album_id(text):
    """从链接 / 分享文案 / 纯数字里取出专辑 ID，取不到返回 ''

    认这几种：
      79488738
      https://www.ximalaya.com/album/79488738
      https://www.ximalaya.com/album/79488738?from=x
      喜马拉雅 分享文案…… https://www.ximalaya.com/album/79488738 （更多）
    """
    s = (text or "").strip()
    if not s:
        return ""
    m = re.search(r"album/(\d{%d,%d})" % (_ID_MIN, _ID_MAX), s)
    if m:
        return m.group(1)
    # 分享文案里的“专辑ID：12345”之类，先认带前缀的
    m = re.search(r"(?:专辑|album)\D{0,6}(\d{%d,%d})" % (_ID_MIN, _ID_MAX), s, re.I)
    if m:
        return m.group(1)
    m = re.search(r"(?<!\d)(\d{%d,%d})(?!\d)" % (_ID_MIN, _ID_MAX), s)
    return m.group(1) if m else ""


def feed_url(aid):
    return FEED % aid


def site_url(aid):
    return SITE % aid


def search_url(keyword):
    """按名称搜专辑用的网页地址：/so/<关键词>

    站内的搜索 JSON 接口（m-revision/page/search）现在要登录才给数据，
    返回 {"ret":303,"needLogin":true}，所以搜名称只能借浏览器打开这个页面。
    挑好之后把专辑链接粘回来，一样是一次到位。

    路径踩过的坑（2026-12-13 实测）：/search/album?kw= 、/search/<kw>、
    /sou/<kw> 在前端路由里都会落成 404 页，只有 /so/<kw> 是对的
    —— 前端路由表里 /so/:keyword 挂着搜索页组件（SearchPage）。
    """
    return SEARCH % urllib.parse.quote((keyword or "").strip())


def probe_feed(aid, timeout=8):
    """这个专辑的公开 feed 到底有没有东西（不解析，只看开头）

    204 空内容 = 会员 / 付费 / 没开 RSS，只能下免费播客。
    搜索接口里的 is_paid 不可靠：有些标着 false 的照样是 204。
    """
    try:
        req = urllib.request.Request(FEED % str(aid).strip(),
                                     headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            if r.status != 200:
                return False
            return b"<channel" in r.read(8192)
    except Exception:
        return False


def _suggest(path, kw, timeout=10, size=20):
    url = "%s?kw=%s&size=%d" % (path, urllib.parse.quote(kw), size)
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": "application/json",
        "Referer": "https://www.ximalaya.com/"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def search_albums(kw, limit=10, timeout=10, probe=True):
    """按专辑名找候选，返回 [{"id","title","tracks","paid"}, ...]

    不需要登录、不需要浏览器，也不会触发点选验证码。
    联网失败一律返回 []，调用方据此提示「没搜到」。
    """
    kw = (kw or "").strip()
    if not kw:
        return []
    got, seen = [], set()

    def take(lst):
        for a in (lst or []):
            i = str(a.get("id") or "")
            if not i or i in seen:
                continue
            seen.add(i)
            got.append({"id": i,
                        "title": (a.get("keyword") or "").strip(),
                        "tracks": int(a.get("tracks") or 0),
                        "paid": bool(a.get("is_paid"))})

    try:
        d = _suggest(SUGGEST_V2, kw, timeout)
    except Exception:
        return []
    take(d.get("albumResultList"))
    # v2 里的「搜索词建议」没有 id，但拿它们回头各问一次就能落到具体专辑
    for q in (d.get("queryResultList") or [])[:max(0, limit - 1)]:
        if len(got) >= limit:
            break
        k = (q.get("keyword") or "").strip()
        if not k or k == kw:
            continue
        try:
            take(_suggest(SUGGEST, k, timeout).get("albumResultList"))
        except Exception:
            continue
    got = got[:limit]
    if probe and got:
        # 并发探一遍，别让用户挑中一个加不进去的
        try:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=6) as ex:
                flags = list(ex.map(lambda a: probe_feed(a["id"], timeout), got))
            for a, f in zip(got, flags):
                a["ok"] = bool(f)
                if not a.get("tracks") and a["ok"]:
                    a["tracks"] = 0
        except Exception:
            for a in got:
                a.setdefault("ok", True)
    else:
        for a in got:
            a.setdefault("ok", True)
    return got


def _ms(rfc2822):
    """RFC 2822 日期 -> 毫秒时间戳；解析不了返回 0"""
    try:
        return int(parsedate_to_datetime(rfc2822).timestamp() * 1000)
    except Exception:
        return 0


def _hms(s):
    """itunes:duration 可能是 06:19 或 1:02:33 或纯秒数"""
    s = (s or "").strip()
    if not s:
        return 0
    if ":" not in s:
        try:
            return int(float(s))
        except Exception:
            return 0
    total = 0
    try:
        for p in s.split(":"):
            total = total * 60 + int(float(p))
    except Exception:
        return 0
    return total


def fetch_feed(aid, timeout=30, meta=None):
    """读一个专辑的公开 feed，返回 (专辑标题, 音轨列表)

    音轨：{"id", "title", "url", "ct", "dur"}
    传了 meta（一个 dict）就顺手把主播名填进 meta["author"]，
    同名专辑靠它和集数分辨。
    失败一律抛 RuntimeError，文案直接用中文（调用方原样写进日志）
    """
    aid = str(aid or "").strip()
    if not album_id(aid):
        raise RuntimeError("专辑 ID 不对：%s" % (aid or "（空）"))
    url = feed_url(aid)
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "application/xml,text/xml,*/*",
        "Accept-Language": "zh-CN,zh;q=0.9",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        if e.code == 204:
            raise RuntimeError("该专辑没有公开 Feed（会员 / 付费 / 没开 RSS，只能下免费播客）")
        if e.code == 404:
            raise RuntimeError("专辑不存在（ID %s）" % aid)
        raise RuntimeError("请求 Feed 失败：HTTP %d" % e.code)
    except urllib.error.URLError as e:
        raise RuntimeError("网络错误：%s" % (getattr(e, "reason", e),))

    if not raw or not raw.strip():
        raise RuntimeError("该专辑没有公开 Feed（会员 / 付费 / 没开 RSS，只能下免费播客）")

    try:
        root = ET.fromstring(raw)
    except ET.ParseError as e:
        raise RuntimeError("Feed 解析失败：%s" % e)

    ch = root.find("channel")
    if ch is None:
        raise RuntimeError("Feed 格式不对：没有 <channel>")

    title = (ch.findtext("title") or "").strip() or ("专辑 %s" % aid)
    if meta is not None:
        meta["author"] = (ch.findtext("{%s}author" % ITUNES) or "").strip()
    tracks = []
    for it in ch.findall("item"):
        enc = it.find("enclosure")
        if enc is None:
            continue
        src = (enc.get("url") or "").strip()
        if not src:
            continue
        guid = (it.findtext("guid") or "").strip()
        tid = guid[len("xmly_track_"):] if guid.startswith("xmly_track_") else ""
        if not tid:
            m = re.search(r"track_id=(\d+)", src) or re.search(r"/([A-Za-z0-9_\-]{6,})\.m4a", src)
            tid = m.group(1) if m else ""
        if not tid:
            m = re.search(r"/([^/]+?)(?:\.\w+)?$", src.split("?")[0])
            tid = m.group(1) if m else ""
        name = (it.findtext("title") or "").strip()
        if not name:
            name = (it.findtext("{%s}title" % ITUNES) or "").strip()
        if not name:
            name = tid or "无标题"
        dur = _hms(it.findtext("{%s}duration" % ITUNES))
        tracks.append({
            "id": tid,
            "title": name,
            "url": src,
            "ct": _ms(it.findtext("pubDate")),
            "dur": dur,
        })

    tracks.sort(key=lambda x: x.get("ct") or 0)
    return title, tracks


def _to_ms(v):
    """时间戳统一成毫秒。

    feed 里的 pubDate 是 13 位毫秒，而 app 那边 parse_date() 给的是 10 位秒。
    2.3.1 之前直接把两者相比，1702303200000 < 1798732800 永远不成立，
    填了日期范围等于没填（整专辑照下）。这里统一换算，两边都认。
    """
    try:
        v = int(v or 0)
    except Exception:
        return 0
    if 0 < v < 100000000000:        # 10 位 = 秒
        return v * 1000
    return v


def ymd(ts):
    try:
        return time.strftime("%Y%m%d", time.localtime(int(ts) / 1000.0))
    except Exception:
        return "00000000"


def span(tracks):
    """专辑里最早 ~ 最晚的发布日期，返回 'YYYY-MM-DD ~ YYYY-MM-DD'；没有就返回 ''"""
    cts = [_to_ms(t.get("ct")) for t in tracks]
    cts = [c for c in cts if c]
    if not cts:
        return ""
    f = lambda c: time.strftime("%Y-%m-%d", time.localtime(c / 1000.0))
    lo, hi = f(min(cts)), f(max(cts))
    return lo if lo == hi else "%s ~ %s" % (lo, hi)


def build_jobs(tracks, download_root, album_title, uid,
               date_from=None, date_to=None, skip_done=None, present=None,
               by_month=False, group="喜马拉雅"):
    """返回 (jobs, stat)

    去重规则与抖音那边一致：记录里有 **并且** 文件确实在目标目录里，才跳过。
    换了保存目录、或者自己删过文件，就重新下一份。
    """
    base = os.path.join(download_root, group or "喜马拉雅",
                        clean(album_title or "专辑", 40))
    jobs = []
    stat = {"dated_out": 0, "skipped_done": 0, "redownload": 0, "no_url": 0,
            "no_date": 0}
    lo = _to_ms(date_from)
    hi = _to_ms(date_to)

    for it in tracks:
        tid = it.get("id") or ""
        if not tid:
            stat["no_url"] += 1
            continue
        src = it.get("url") or ""
        if not src:
            stat["no_url"] += 1
            continue
        ct = _to_ms(it.get("ct"))
        if lo or hi:
            # 设了范围却读不到发布日期：不猜、也不偷偷放行，单独计数后跳过
            if not ct:
                stat["no_date"] += 1
                continue
            if lo and ct < lo:
                stat["dated_out"] += 1
                continue
            if hi and ct > hi:
                stat["dated_out"] += 1
                continue
        if skip_done and uid and skip_done.is_done(uid, tid):
            if present is None or tid[-6:] in present:
                stat["skipped_done"] += 1
                continue
            stat["redownload"] += 1

        head = "%s_%s_%s" % (ymd(ct), clean(it.get("title"), 30), tid[-6:])
        if by_month and ct:
            folder = os.path.join(base, time.strftime("%Y-%m", time.localtime(ct / 1000.0)))
        else:
            folder = base
        jobs.append(Job(src, os.path.join(folder, head + ".m4a"),
                        tid, it.get("title") or "", uid=uid,
                        src="xm", album=album_title or "",
                        page="https://www.ximalaya.com/sound/%s" % tid))
    return jobs, stat


def latest(aid, since=0, timeout=30):
    """读一次 Feed，只返回最近更新时间与集数 —— 给「查更新」用

    只读专辑自己的公开 RSS，跟下载走的是同一条路，没有第二套接口。
    """
    meta = {}
    title, tracks = fetch_feed(aid, timeout=timeout, meta=meta)
    cts = [_to_ms(t.get("ct")) for t in (tracks or [])]
    cts = [c for c in cts if c]
    since = int(since or 0)
    return {"title": title, "author": meta.get("author") or "",
            "count": len(tracks or []), "last": max(cts) if cts else 0,
            "new": sum(1 for c in cts if since and c > since) if since else 0}

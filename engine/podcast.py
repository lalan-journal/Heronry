# -*- coding: utf-8 -*-
"""任意播客 RSS：一个地址就能收一本

喜马拉雅那一套本来就读的是公开 RSS（`album/<ID>.xml`），只是地址被写死了。
播客这个东西的公共约定就是 RSS，换一家（自己的网站、Anchor、Libsyn、
各家托管）拿到的都是同一个结构：channel 里一串 item，item 里一个 enclosure。

所以这里不新增任何「平台」概念，只把地址放开：
  · 贴一个 http(s) 的 feed 地址 → 拉一次 → 解析 → 跟喜马拉雅一样出 tracks
  · tracks 的字段与 `himalaya.fetch_feed` 完全一致（id/title/url/ct/dur），
    下游 `build_jobs`、下载、账本、转码一个字都不用改
  · 不碰小宇宙 / 网易云这类**没有公开 RSS** 的平台，也不去猜它们的接口

解析上宽容一点：iOS 上常见的几种坏毛病都兜着 —— pubDate 不是 RFC822、
itunes:duration 写成 `1:02:03` 或纯秒、没有 guid 只有 url、enclosure 用
`media:content`。兜不住就跳过那一条，不让整本 feed 白读。
"""
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

ITUNES = "http://www.itunes.com/dtds/podcast-1.0.dtd"
MEDIA = "http://search.yahoo.com/mrss/"
ATOM = "http://www.w3.org/2005/Atom"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

AUDIO_HINT = (".mp3", ".m4a", ".m4b", ".aac", ".ogg", ".opus", ".flac", ".wav")


def looks_feed(text):
    """这一串像不像一个 feed 地址（而不是专辑 ID 或站内链接）"""
    s = (text or "").strip()
    if not s.lower().startswith(("http://", "https://")):
        return False
    if re.search(r"ximalaya\.com/album/\d+", s, re.I):
        return False                      # 那是喜马专辑，走原来的路
    host = (urllib.parse.urlparse(s).hostname or "").lower()
    if not host:
        return False
    return True


def feed_id(url):
    """给一个 feed 地址算个稳定短 id（同一地址每次都一样，不随进程变）"""
    h = 0
    for ch in (url or "").strip():
        h = (h * 131 + ord(ch)) % 1000000007
    return "rss%08d" % (h % 100000000)


def _tag(name):
    return "{%s}%s" % (ITUNES, name)


def _ms(rfc):
    """pubDate → 毫秒。RFC822 优先，兜不住就试几种常见的写法"""
    s = (rfc or "").strip()
    if not s:
        return 0
    try:
        return int(parsedate_to_datetime(s).timestamp() * 1000)
    except Exception:
        pass
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d %H:%M:%S",
                "%Y-%m-%d"):
        try:
            return int(time.mktime(time.strptime(s[:len(fmt) + 6], fmt)) * 1000)
        except Exception:
            continue
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        try:
            return int(time.mktime((int(m.group(1)), int(m.group(2)),
                                    int(m.group(3)), 0, 0, 0, 0, 0, -1)) * 1000)
        except Exception:
            pass
    return 0


def _dur(v):
    """itunes:duration：'1234' / '20:34' / '1:02:03' → 秒"""
    s = (v or "").strip()
    if not s:
        return 0
    if re.fullmatch(r"\d+", s):
        try:
            return int(s)
        except Exception:
            return 0
    parts = s.split(":")
    try:
        parts = [int(float(x)) for x in parts]
    except Exception:
        return 0
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    return 0


def _ident(it, src, guid):
    """给这一集编个稳定的 id：优先 guid，其次地址里的文件名"""
    g = (guid or "").strip()
    if g and not g.lower().startswith("http"):
        return g[:120]
    if g:
        src = src or g
    base = (src or "").split("?")[0]
    m = re.search(r"/([^/]+?)(?:\.\w+)?$", base)
    return (m.group(1) if m else "")[:120] or ("t%d" % int(time.time() * 1000))


def parse(raw):
    """解析一份 feed，返回 (title, tracks, meta)

    tracks 的字段跟喜马拉雅那边一模一样：id / title / url / ct / dur
    """
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as e:
        raise RuntimeError("Feed 解析失败：%s" % e)

    # 注意：ElementTree 里「没有子元素的节点」布尔值是 False，
    # `<itunes:image href="..."/>` 正好是这种，写成 `a or b` 会被静默跳过。
    ch = root.find("channel")
    if ch is None and root.tag == "{%s}feed" % ATOM:
        ch = root                        # atom feed：entry 直接挂在 feed 下面
    if ch is None:
        raise RuntimeError("这个地址不是播客 feed（没有 <channel>），"
                           "可能贴成了网页地址")

    title = (ch.findtext("title") or "").strip()
    if not title:
        title = (ch.findtext("{%s}title" % ATOM) or "").strip() or "播客"

    meta = {
        "author": (ch.findtext(_tag("author")) or "").strip()
                  or (ch.findtext("{%s}author" % ATOM) or "").strip(),
        "link": (ch.findtext("link") or "").strip(),
    }
    img = ch.find(_tag("image"))
    if img is None:
        img = ch.find("{%s}image" % ATOM)
    if img is not None:
        meta["image"] = (img.get("href") or img.findtext("url") or "").strip()

    tracks = []
    items = ch.findall("item") or ch.findall("{%s}entry" % ATOM)
    for it in items:
        src = ""
        enc = it.find("enclosure")
        if enc is not None:
            src = (enc.get("url") or "").strip()
        if not src:
            mc = it.find("{%s}content" % MEDIA)
            if mc is not None:
                src = (mc.get("url") or "").strip()
        if not src:
            for ln in it.findall("link"):
                u = (ln.get("href") or ln.text or "").strip()
                if u.lower().split("?")[0].endswith(AUDIO_HINT):
                    src = u
                    break
        if not src:
            continue
        if src.startswith("//"):
            src = "https:" + src
        name = ((it.findtext("title") or "").strip()
                or (it.findtext(_tag("title")) or "").strip()
                or (it.findtext("{%s}title" % ATOM) or "").strip())
        guid = (it.findtext("guid") or "").strip()
        tracks.append({
            "id": _ident(it, src, guid),
            "title": name or "无标题",
            "url": src,
            "ct": _ms(it.findtext("pubDate") or it.findtext("{%s}updated" % ATOM)),
            "dur": _dur(it.findtext(_tag("duration"))),
        })

    if not tracks:
        raise RuntimeError("这本 feed 里没有音频（可能是纯文字博客，或者要付费）")
    tracks.sort(key=lambda x: x.get("ct") or 0)
    return title, tracks, meta


def latest(url, since=0, timeout=30):
    """只报「上次之后有没有新的」——跟 himalaya.latest 同一个口径

    真正拉一次 feed，不比 RSS 聪明也不比它笨：feed 本身就是「最新一版列表」。
    """
    title, tracks, _meta = fetch(url, timeout=timeout)
    cts = [int(t.get("ct") or 0) for t in tracks]
    cts = [c for c in cts if c]
    last = max(cts) if cts else 0
    since = int(since or 0)
    new = sum(1 for c in cts if c > since) if since else 0
    return {"title": title, "count": len(tracks), "last": last, "new": new}


def fetch(url, timeout=30, max_bytes=8 * 1024 * 1024):
    """拉一份 feed 并解析。网络错误都翻成人话"""
    u = (url or "").strip()
    if u.startswith("feed://"):
        u = "https://" + u[len("feed://"):]
    if not u.lower().startswith(("http://", "https://")):
        raise RuntimeError("地址要 http:// 或 https:// 开头")
    req = urllib.request.Request(u, headers={
        "User-Agent": UA,
        "Accept": "application/rss+xml,application/xml,text/xml,*/*",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Accept-Encoding": "identity",     # 不要 gzip：urllib 不自动解
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(max_bytes + 1)
            final = r.geturl() or u
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise RuntimeError("这个 feed 不给看（HTTP %d），可能需要登录或已停更" % e.code)
        if e.code == 404:
            raise RuntimeError("feed 地址不存在（HTTP 404），核对一下是不是贴错了")
        raise RuntimeError("读 feed 失败：HTTP %d" % e.code)
    except urllib.error.URLError as e:
        raise RuntimeError("网络错误：%s" % (getattr(e, "reason", e),))
    except Exception as e:
        raise RuntimeError("读 feed 失败：%s" % e)

    if len(raw) > max_bytes:
        raise RuntimeError("这个 feed 超过 %d MB，不像播客，先不读" % (max_bytes // 1048576))
    if not raw.strip():
        raise RuntimeError("feed 是空的（可能这个地址要付费订阅）")
    title, tracks, meta = parse(raw)
    meta["url"] = final
    meta["host"] = (urllib.parse.urlparse(final).hostname or "").lower()
    return title, tracks, meta

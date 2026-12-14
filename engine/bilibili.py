"""B 站：单个视频 / 多 P / 合集，只取公开能看的那部分

实测依据（2026-12-13，全部免登录，且用本程序自己的 urllib 复验过）：
  · x/web-interface/view        给 bvid / aid / cid / pages / ugc_season / rights / pubdate
  · x/player/playurl（DASH）    音频给三档：30216 = 64K、30232 = 132K、30280 = 192K
                                视频流只给 360P / 480P（accept_quality 会列出 1080P，
                                但 dash.video 里根本没有那些流，列着好看而已）
  · x/player/playurl（fnval=1） 整段 mp4 直接给到 720P，**自带音轨、单文件**
                                —— 前 1 MB 里 avc1 + mp4a + moov 齐全，边下边播
  · b23.tv 短链                 200 跳到 /video/BVxxx/
  · ugc_season                  合集的分章、每集 cid 与发布日全在 view 里

登录是可选的（2.7.0 起）：
  · 不登录：720P 走 durl，给的是整段 mp4、自带音轨，单文件不用合并（与以前一样）
  · 登录后：1080P / 1080P+ / 4K 走 DASH —— 画面和声音是两条流，各自下完再用
    内置的 ffmpeg 合流（-c copy，不重新编码，350 MB 的片子一两秒）
  · x/player/wbi/playurl 实测不校验 WBI 签名（2026-12-14 复验，未登录也返 code 0），
    所以这里不带签名参数，省掉一套容易过期的算法
  · 登录凭据不经过本程序：在 Edge 里扫码登录，程序只把浏览器里已有的 cookie
    读出来，DPAPI 加密存本机（见 engine/bsession.py），不外传、不上报

明确不碰（都是实测撞过墙的，硬做只会时好时坏）：
  · UP 主主页整号：x/space/wbi/arc/search 的 WBI 签名算对了，仍返 -352 风控
  · 番剧 / 影视：另一套 pgc 接口，地区限制 + 大会员
  · 直播
  · 付费 / 充电专属：rights.pay、rights.ugc_pay、is_upower_exclusive 能读出来，
    直接跳过并在日志里说明，不去试绕

所以这里不登录、不带 cookie、不模拟浏览器，只用公开 JSON 接口 + 公开 CDN。
"""
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from .downloader import Job, clean

API = "https://api.bilibili.com"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36")
REF = "https://www.bilibili.com"

# 登录后的 cookie（SESSDATA / bili_jct / DedeUserID …）。空 dict = 未登录。
# 由 bsession 在启动时从本地加密文件读进来，界面「退出登录」时清空。
COOKIES = {}


def set_cookies(d):
    """装上一份登录凭据（来自用户自己的浏览器）"""
    global COOKIES
    COOKIES = {str(k): str(v) for k, v in (d or {}).items() if k and v}


def clear_cookies():
    global COOKIES
    COOKIES = {}


def has_cookie():
    return bool(COOKIES.get("SESSDATA"))


def _cookie_header():
    if not COOKIES:
        return ""
    # 只带 B 站自己的那几个，别把浏览器里别的站点 cookie 捎带出去
    keep = ("SESSDATA", "bili_jct", "DedeUserID", "DedeUserID__ckMd5", "sid",
            "buvid3", "buvid4", "b_nut", "buvid_fp", "_uuid")
    return "; ".join("%s=%s" % (k, COOKIES[k]) for k in keep if COOKIES.get(k))

# 音频档位：B 站自己的三条流，不用转码
AUDIO_KBPS = {64: 30216, 132: 30232, 192: 30280}
# 视频档位：走 durl 整段 mp4，qn 是 B 站的老清晰度编号。
# 实测（2026-12-13）：qn=64 实得 720P、qn=32 实得 360P —— 中间那档 480P
# 在 durl 通道上根本不给（要 480P 只能走 DASH，那就没音轨了，得 ffmpeg 合）。
# 所以界面上只摆 720P / 360P 两档，不摆一个拿不到的 480P 骗人。
VIDEO_QN = {720: 64, 360: 16}

BV_RE = re.compile(r"(BV[0-9A-Za-z]{10})")
AV_RE = re.compile(r"(?:^|[^0-9A-Za-z])av(\d{3,})", re.I)
SHORT_RE = re.compile(r"https?://(?:b23\.tv|bili2233\.cn)/[A-Za-z0-9]+", re.I)
PAGE_RE = re.compile(r"[?&]p=(\d+)")


# ===================== 认输入 =====================

def parse_inputs(text):
    """一段文本里能认出几个 B 站视频，返回 [{"bvid":...} | {"short":...}]，带去重

    认这几种（顺序有讲究：先短链，再 BV，再 av）：
      https://www.bilibili.com/video/BV1GJ411x7h7/?spm_id_from=333
      BV1GJ411x7h7
      av80433022
      https://b23.tv/AbCdEf
      【某个标题】 https://b23.tv/AbCdEf （分享文案）
    """
    s = str(text or "")
    out, seen = [], set()
    if not s.strip():
        return out

    keep = []                       # 先把短链抠出来，否则后面的 BV 正则会把跳转后的也认一遍
    for m in SHORT_RE.finditer(s):
        u = m.group(0)
        if u in seen:
            continue
        seen.add(u)
        out.append({"short": u})
        keep.append(u)
    rest = s
    for u in keep:
        rest = rest.replace(u, " ")

    for m in BV_RE.finditer(rest):
        b = m.group(1)
        if b in seen:
            continue
        seen.add(b)
        out.append({"bvid": b})

    for m in AV_RE.finditer(rest):
        a = m.group(1)
        if ("av" + a) in seen:
            continue
        seen.add("av" + a)
        out.append({"aid": a})
    return out


def page_of(text):
    """链接里的 ?p=3 → 3（只下这一 P）；没有返回 0"""
    m = PAGE_RE.search(str(text or ""))
    try:
        return int(m.group(1)) if m else 0
    except Exception:
        return 0


def _req(url, timeout=20, cookie=True):
    h = {
        "User-Agent": UA,
        "Referer": REF,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
    ck = _cookie_header() if cookie else ""
    if ck:
        h["Cookie"] = ck
    r = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        return resp.read()


def _api(path, params, timeout=20, allow=(), cookie=True):
    """调一次 JSON 接口，code 不为 0 一律抛中文错误

    allow 里的 code 当成「有数据但状态非零」放行 —— nav 未登录返 -101，
    可 wbi_img 与登录状态都在里面，不放过就等于什么都拿不到。
    """
    url = API + path
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    try:
        raw = _req(url, timeout, cookie=cookie)
    except urllib.error.HTTPError as e:
        raise RuntimeError("请求被拒：HTTP %d" % e.code)
    except urllib.error.URLError as e:
        raise RuntimeError("网络错误：%s" % (getattr(e, "reason", e),))
    try:
        d = json.loads(raw.decode("utf-8", "replace"))
    except Exception:
        raise RuntimeError("接口返回的不是 JSON（可能被风控拦了）")
    code = d.get("code")
    if code == 0 or code in allow:
        return d.get("data") or {}
    raise RuntimeError(_code_msg(code, d.get("message")))


def _code_msg(code, msg):
    if code == -400:
        return "参数不对（%s）" % (msg or code)
    if code == -404:
        return "视频不存在或已被删"
    if code in (-403, -412):
        return "被 B 站拦了（%s），过一会儿再试" % (msg or code)
    if code == 62002:
        return "稿件不可见（私密 / 已删 / 审核中）"
    if code in (87007, 87008):
        return "付费或充电专属内容，不下载"
    if code == -10403:
        return "地区限制，这个视频在本机所在的网络看不了"
    if code == -101:
        return "这个要登录才能读（先点右上角「登录 B站」）"
    return "B 站返回错误 %s（%s）" % (code, msg or "")


def resolve_short(url, timeout=20):
    """b23.tv 短链 → 真实地址里的 BV 号；解析不出来返回 ''"""
    try:
        r = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": REF})
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            final = resp.geturl() or ""
    except urllib.error.HTTPError as e:
        # 有些短链直接 302，urlopen 跟随后仍可能抛，尽量从 location 里捞
        final = (getattr(e, "url", "") or "")
    except Exception:
        return ""
    m = BV_RE.search(final)
    return m.group(1) if m else ""


# ===================== 元数据 =====================

def view(bvid="", aid="", timeout=20):
    """取一次视频信息（含 pages / ugc_season / rights）"""
    p = {"bvid": bvid} if bvid else {"aid": str(aid)}
    return _api("/x/web-interface/view", p, timeout)


def nav(timeout=15):
    """当前登录状态：{"isLogin":bool,"uname":…,"mid":…,"vip":bool}

    未登录时接口返 code -101，但 wbi_img 之类的数据仍在里面，所以放行 -101。
    """
    d = _api("/x/web-interface/nav", {}, timeout, allow=(-101,))
    vip = d.get("vip") or {}
    try:
        vip_on = int(d.get("vipStatus") or vip.get("status") or 0) == 1
    except Exception:
        vip_on = False
    return {"isLogin": bool(d.get("isLogin")),
            "uname": (d.get("uname") or "").strip(),
            "mid": str(d.get("mid") or ""),
            "vip": vip_on,
            "face": (d.get("face") or "").strip()}


def expand(v):
    """把 view 的返回摊成待下载条目，返回 (条目列表, 用哪个标题当目录名)

    哪一级优先：
      有合集（ugc_season）→ 合集的分章全要（一个合集就是一个系列，几十集一起下）
      多 P（pages > 1）   → 每 P 一条
      单 P                → 就一条

    条目：{"bvid","cid","title","ct"(秒，统一换算成毫秒在 build_jobs 里做),"no"}
    """
    vid = v.get("bvid") or ""
    pub = int(v.get("pubdate") or 0)
    out = []

    season = v.get("ugc_season") or {}
    secs = season.get("sections") or []
    eps = []
    for sec in secs:
        for ep in (sec.get("episodes") or []):
            eps.append(ep)
    if eps:
        for ep in eps:
            arc = ep.get("arc") or {}
            # 合集里的 page 是个 dict（{cid, page, part...}），不是一个数字
            pg = ep.get("page")
            no = int((pg.get("page") if isinstance(pg, dict) else (pg or 0)) or 0)
            out.append({
                "bvid": ep.get("bvid") or vid,
                "cid": ep.get("cid") or (pg.get("cid") if isinstance(pg, dict) else 0) or 0,
                "title": (ep.get("title") or "").strip(),
                "ct": int(arc.get("pubdate") or pub or 0),
                "no": no,
                "cover": (arc.get("pic") or v.get("pic") or "").strip(),
                "artist": ((arc.get("owner") or {}).get("name")
                           or (v.get("owner") or {}).get("name") or "").strip(),
            })
        return out, (season.get("title") or v.get("title") or vid).strip()

    pic = (v.get("pic") or "").strip()
    who = ((v.get("owner") or {}).get("name") or "").strip()
    pages = v.get("pages") or []
    if len(pages) <= 1:
        return [{
            "bvid": vid,
            "cid": v.get("cid") or 0,
            "title": (v.get("title") or "").strip(),
            "ct": pub,
            "no": 1,
            "cover": pic,
            "artist": who,
        }], (v.get("title") or vid).strip()

    for p in pages:
        out.append({
            "bvid": vid,
            "cid": p.get("cid") or 0,
            "title": (p.get("part") or ("P%s" % p.get("page"))).strip(),
            "ct": pub,
            "no": int(p.get("page") or 0),
            "cover": pic,
            "artist": who,
        })
    return out, (v.get("title") or vid).strip()


def paid_reason(v):
    """付费 / 充电专属返回原因文字，能下返回 ''"""
    rt = v.get("rights") or {}
    try:
        if int(rt.get("pay") or 0):
            return "付费视频，不下载"
        if int(rt.get("ugc_pay") or 0):
            return "付费视频，不下载"
    except Exception:
        pass
    if v.get("is_upower_exclusive"):
        return "充电专属视频，不下载"
    return ""


# ===================== 取真实媒体地址 =====================

def _ms(sec):
    """B 站的 pubdate 是 10 位秒；app 那边 parse_date 给的也是秒，
    但喜马拉雅那条用的是毫秒 —— 统一在这里做成毫秒，两边都认。"""
    try:
        sec = int(sec or 0)
    except Exception:
        return 0
    if 0 < sec < 100000000000:
        return sec * 1000
    return sec


def pick_audio(dash, kbps=132):
    """在 dash.audio 里挑最接近想要的那条；要不到就退到最高的可用档"""
    auds = []
    for a in (dash.get("audio") or []):
        try:
            auds.append((int(a.get("id") or 0), a))
        except Exception:
            continue
    if not auds:
        return None
    want = AUDIO_KBPS.get(int(kbps or 132), 30232)
    for q, a in auds:
        if q == want:
            return a
    # 没有这一档：取不超过想要的最高一档；都不行就取最低的
    below = [(q, a) for q, a in auds if q <= want]
    if below:
        return max(below, key=lambda x: x[0])[1]
    return min(auds, key=lambda x: x[0])[1]


def _pick_url(main, backups):
    """在 baseUrl 与 backupUrl 里挑一条真能跑的

    实测（2026-12-13）：主地址经常指向 PCDN 边缘节点（如 *.mountaintoys.cn），
    对本程序这种「一次性拉整段」的客户端只有 ~35 KB/s；而 backupUrl 里的
    upos 官方镜像能到 6 MB/s，差一百多倍。所以 upos 排前面、主地址垫底兜底。
    """
    cands = list(backups or [])
    upos = [u for u in cands if "upos" in u]
    other = [u for u in cands if "upos" not in u]
    order = upos + ([main] if main else []) + other
    return order[0] if order else ""


def _all_urls(main, backups):
    """全部候选地址，upos 优先、去重

    比 _pick_url 多做一件事：把整条候选链都留下。同为 upos 镜像，
    实测也有 0.2 MB/s 与 7.6 MB/s 的差别（mirrorhw 对上 mirrorhwb），
    光看域名猜不出来，只能下之前各拉一小段比一比。见 downloader.probe_best。
    """
    cands = list(backups or [])
    upos = [u for u in cands if "upos" in u]
    other = [u for u in cands if "upos" not in u]
    order = upos + ([main] if main else []) + other
    seen, out = set(), []
    for u in order:
        if not u:
            continue
        key = u.split("?")[0]
        if key in seen:
            continue
        seen.add(key)
        out.append(u)
    return out


def media(bvid, cid, mode="audio", quality=132, timeout=25):
    """取一条可下的地址，返回 {"url","ext","kbps"/"qh","size"}，失败抛 RuntimeError

    mode = "audio"：走 DASH，拿 B 站自己的 AAC 音频流（不转码，直接存 .m4a）
    mode = "video"：走 durl，拿整段 mp4（自带音轨，不用合并）
    """
    if not bvid or not cid:
        raise RuntimeError("缺 bvid / cid")

    if mode == "audio":
        d = _api("/x/player/playurl",
                 {"bvid": bvid, "cid": cid, "qn": 127, "fnval": 4048, "fourk": 1}, timeout)
        dash = d.get("dash") or {}
        a = pick_audio(dash, quality)
        if not a:
            # 极老的视频没有 DASH，退到整段 mp4，事后再当音频用也能播
            d2 = _api("/x/player/playurl",
                      {"bvid": bvid, "cid": cid, "qn": 64, "fnval": 1}, timeout)
            durl = d2.get("durl") or []
            if not durl:
                raise RuntimeError("这个视频没有可下的音频流")
            d0 = durl[0]
            u_all = _all_urls(d0.get("url") or "",
                              d0.get("backup_url") or d0.get("backupUrl") or [])
            return {"url": u_all[0] if u_all else "", "urls": u_all,
                    "ext": "mp4", "kbps": 0,
                    "note": "这个视频没有单独的音频流，按整段 mp4 存（一样能听）",
                    "size": sum(int(x.get("size") or 0) for x in durl)}
        qid = int(a.get("id") or 0)
        kbps = {v: k for k, v in AUDIO_KBPS.items()}.get(qid, 0)
        dur = int(dash.get("duration") or 0) or int(d.get("timelength") or 0) // 1000
        bw = int(a.get("bandwidth") or 0)
        main = a.get("baseUrl") or a.get("base_url") or ""
        baks = a.get("backupUrl") or a.get("backup_url") or []
        u_all = _all_urls(main, baks)
        return {"url": u_all[0] if u_all else "", "urls": u_all,
                "ext": "m4a", "kbps": kbps,
                "size": int(bw * dur / 8) if (bw and dur) else 0}

    qv = int(quality or 720)
    if qv > 720:
        # 1080P 以上没有「整段带音轨」这条路，只能画面声音分开下再合
        return _dash_video(bvid, cid, qv, timeout)

    qn = VIDEO_QN.get(qv, 64)
    d = _api("/x/player/playurl",
             {"bvid": bvid, "cid": cid, "qn": qn, "fnval": 1}, timeout)
    durl = d.get("durl") or []
    if not durl:
        raise RuntimeError("这个视频没有可下的视频流")
    if len(durl) > 1:
        # 分段下发（老视频偶见）。直接拼 mp4 会坏，宁可说清楚也不给个坏文件
        raise RuntimeError("这个视频是分 %d 段下发的，本版只能存单段，换个视频或等后续" % len(durl))
    d0 = durl[0]
    main = d0.get("url") or ""
    baks = d0.get("backup_url") or d0.get("backupUrl") or []
    u_all = _all_urls(main, baks)
    return {"url": u_all[0] if u_all else "", "urls": u_all,
            "ext": "mp4",
            "qh": int(d.get("quality") or 0),
            "size": int(d0.get("size") or 0)}


def qh_name(q):
    return {127: "8K", 126: "杜比视界", 125: "HDR", 120: "4K", 116: "1080P60",
            112: "1080P+", 80: "1080P", 74: "720P60", 64: "720P",
            32: "480P", 16: "360P"}.get(int(q or 0), "%sP" % q if q else "?")


# 想给到的档位 → 依次退让的 qn。拿不到就退到「实际有的最高」并在日志里说清
DASH_QN = {2160: [120, 116, 112, 80, 64],
           1440: [116, 120, 112, 80, 64],
           1080: [80, 112, 74, 64]}
_AUDIO_ORDER = (30280, 30232, 30216)      # 192K / 132K / 64K


def _pick_by_id(items, want, key="id"):
    """在同一个 qn 的几条里挑编码最兼容的那条：avc(7) > hevc(12) > av1(13)"""
    rank = {7: 0, 12: 1, 13: 2}
    same = [x for x in items if int(x.get(key) or 0) == want]
    if not same:
        return None
    return sorted(same, key=lambda x: rank.get(int(x.get("codecid") or 0), 3))[0]


def _dash_video(bvid, cid, quality, timeout=25):
    """1080P 及以上：DASH 两条流，返回给下载器合流用

    实测（2026-12-13 / 12-14）：未登录时 dash.video 里只有 480P 与 360P，
    accept_quality 却列着 1080P —— 列着好看而已，真去取没有。
    登录后才有 64 / 80 / 112；4K（120）与 HDR 要大会员。
    """
    if not has_cookie():
        # 未登录时 dash 里只有 480P / 360P —— 那还不如 durl 的 720P 整段 mp4，
        # 所以这条路直接不接，让上层留在 720P，别拿个更差的画质骗人
        raise RuntimeError("1080P 及以上要先登录（点右上角「登录 B站」，不登录最高 720P）")
    d = _api("/x/player/wbi/playurl",
             {"bvid": bvid, "cid": cid, "qn": 127, "fnval": 4048, "fourk": 1},
             timeout)
    dash = d.get("dash") or {}
    vids = [v for v in (dash.get("video") or []) if int(v.get("id") or 0)]
    if not vids:
        raise RuntimeError("这个视频没有可下的视频流")
    avail = sorted({int(v.get("id") or 0) for v in vids}, reverse=True)
    want = DASH_QN.get(int(quality or 1080), DASH_QN[1080])
    got = 0
    for q in want:
        if q in avail:
            got = q
            break
    if not got:
        got = max(avail)
    v = _pick_by_id(vids, got) or vids[0]

    auds = [a for a in (dash.get("audio") or []) if int(a.get("id") or 0)]
    if not auds:
        raise RuntimeError("这个视频没有可下的音频流")
    aid_map = {int(a.get("id") or 0): a for a in auds}
    a = None
    for q in _AUDIO_ORDER:
        if q in aid_map:
            a = aid_map[q]
            break
    a = a or auds[0]

    dur = int(dash.get("duration") or 0) or int(d.get("timelength") or 0) // 1000

    def urls_of(x):
        return _all_urls(x.get("baseUrl") or x.get("base_url") or "",
                         x.get("backupUrl") or x.get("backup_url") or [])

    vu, au = urls_of(v), urls_of(a)
    if not vu or not au:
        raise RuntimeError("这个视频没给可下的地址")
    vsz = int(int(v.get("bandwidth") or 0) * dur / 8) if dur else 0
    asz = int(int(a.get("bandwidth") or 0) * dur / 8) if dur else 0
    note = ""
    if got != want[0]:
        note = ("这条最高只到 %s（%s 要登录或大会员），按 %s 存"
                % (qh_name(got), qh_name(want[0]), qh_name(got)))
    return {"url": vu[0], "urls": vu, "ext": "mp4", "qh": got,
            "size": vsz + asz, "note": note,
            "parts": [{"kind": "video", "urls": vu, "size": vsz,
                       "qh": got, "codecid": int(v.get("codecid") or 0)},
                      {"kind": "audio", "urls": au, "size": asz,
                       "kbps": {v2: k for k, v2 in AUDIO_KBPS.items()}.get(
                           int(a.get("id") or 0), 0)}]}


# ---------- 收藏夹 / 稍后再看 ----------
FAV_RE = re.compile(r"(?:space\.bilibili\.com/\d+/favlist\?[^\s#]*?\bfid=(\d+))"
                    r"|(?:/medialist/detail/ml(\d+))"
                    r"|(?:/list/ml(\d+))", re.I)
LATER_RE = re.compile(r"bilibili\.com/(?:list/)?watchlater", re.I)


def parse_list(text):
    """认收藏夹 / 稍后再看链接 → {"fav": id} / {"later": True} / None

    认这几种：
      https://space.bilibili.com/123456/favlist?fid=789012&ftype=create
      https://www.bilibili.com/medialist/detail/ml789012
      https://www.bilibili.com/list/watchlater?bvid=BVxxx
      https://www.bilibili.com/watchlater/
    """
    s = str(text or "")
    if LATER_RE.search(s):
        return {"later": True}
    m = FAV_RE.search(s)
    if m:
        mid = m.group(1) or m.group(2) or m.group(3)
        if mid:
            return {"fav": mid}
    return None


def fav_list(media_id, max_pages=30, timeout=20):
    """读一个收藏夹里的全部视频，返回 (标题, [{"bvid","title","ct"}])

    要登录：收藏夹属于账号，未登录接口给 -101。
    """
    if not has_cookie():
        raise RuntimeError("读收藏夹要先登录（点右上角「登录 B站」）")
    out, title = [], ""
    for pn in range(1, int(max_pages) + 1):
        d = _api("/x/v3/fav/resource/list",
                 {"media_id": str(media_id), "pn": pn, "ps": 20,
                  "platform": "web", "order": "mtime", "type": 0, "tid": 0},
                 timeout)
        if pn == 1:
            title = (d.get("info") or {}).get("title") or ""
        medias = d.get("medias") or []
        if not medias:
            break
        for m in medias:
            if int(m.get("type") or 2) != 2:      # 2 = 视频；音频 / 合集条目跳过
                continue
            bv = (m.get("bvid") or "").strip()
            if not bv:
                continue
            out.append({"bvid": bv,
                        "title": (m.get("title") or "").strip(),
                        "ct": int(m.get("pubtime") or 0)})
        if not d.get("has_more"):
            break
    return title, out


def watchlater(max_pages=10, timeout=20):
    """读稍后再看，返回 [{"bvid","title","ct","cid"}]；要登录"""
    if not has_cookie():
        raise RuntimeError("读稍后再看要先登录（点右上角「登录 B站」）")
    out, seen = [], set()
    for pn in range(1, int(max_pages) + 1):
        d = _api("/x/v2/history/toview", {"pn": pn, "ps": 40}, timeout)
        lst = d.get("list") or []
        for m in lst:
            bv = (m.get("bvid") or "").strip()
            if not bv or bv in seen:
                continue
            seen.add(bv)
            out.append({"bvid": bv,
                        "title": (m.get("title") or "").strip(),
                        "ct": int(m.get("pubdate") or 0),
                        "cid": int(m.get("cid") or 0)})
        if not lst:
            break
    return out


def latest(ident, since=0, timeout=20):
    """某条 B 站内容最近一次更新的时间（毫秒）、总集数、比 since 新的有几条

    给「查更新」用：since 是上次记下的时间戳，传 0 就是第一次见。
    """
    v = view(bvid=ident) if str(ident).startswith("BV") else view(aid=ident[2:])
    eps, title = expand(v)
    cts = [_ms(e.get("ct")) for e in eps]
    cts = [c for c in cts if c]
    since = int(since or 0)
    return {"title": title, "count": len(eps),
            "last": max(cts) if cts else 0,
            "new": sum(1 for c in cts if since and c > since) if since else 0}


# ===================== 组装下载任务 =====================

def build_jobs(entries, download_root, title, uid, mode="audio", quality=132,
               date_from=None, date_to=None, skip_done=None, present=None,
               by_month=False, log=None, stop=None, max_items=0,
               name_date=True, name_id=False, subdir=None):
    """返回 (jobs, stat, base)

    entries 是 expand() 的产物（可能来自好几个视频 / 合集拼在一起）。
    base 给调用方存进 _cur_base，用于 present_files 判断文件真在不在。

    present 传的是**文件名集合**（小写、带扩展名），不是编号尾巴：
    同一个 cid 的音频和视频都叫 `xxx_307867.m4a` / `.mp4`，光看编号分不出格式，
    换了「存什么」会被当成已下过。判据必须带上扩展名。

    name_date / name_id 决定文件名要不要带日期前缀、编号后缀：
      · 都不带 → `标题.m4a`
      · 带日期 → `20261209_标题.m4a`（默认，便于按时间排）
      · 带编号 → `标题_307867.m4a`
    不带编号时，遇到同名（同目录已有同标题的另一条）才自动补编号，
    保证不覆盖、不漏条。

    subdir 显式指定「要不要给这个标题建子目录」。默认按条目数判断，
    但合集只勾了 1 集时条目数是 1 —— 那也还是合集，文件该留在合集目录里，
    调用方传 subdir=True 即可。
    """
    say = log or (lambda *a: None)
    multi = (len(entries) > 1) if subdir is None else bool(subdir)
    base = os.path.join(download_root, "B站")
    if multi:
        base = os.path.join(base, clean(title or "B站", 40))

    jobs, stat = [], {"dated_out": 0, "skipped_done": 0, "redownload": 0,
                      "no_url": 0, "no_date": 0, "paid": 0, "failed": 0}
    lo, hi = _ms(date_from), _ms(date_to)
    kept = 0
    taken = {str(n).lower() for n in (present or ())}   # 盘上已有的 + 本批已排队的文件名
    seen = set()                     # 同一个视频被加了两遍，只排一次
    for i, e in enumerate(entries, 1):
        if stop and stop():
            break
        bvid, cid = e.get("bvid") or "", e.get("cid") or ""
        # 记录键必须带格式：下了音频再要视频是另一件事，不能算「下过」
        tid = "%s_%s_%s" % (bvid, cid, mode)
        if not bvid or not cid:
            stat["no_url"] += 1
            continue
        if tid in seen:
            continue
        seen.add(tid)
        ct = _ms(e.get("ct"))
        if lo or hi:
            if not ct:
                stat["no_date"] += 1
                continue
            if lo and ct < lo:
                stat["dated_out"] += 1
                continue
            if hi and ct > hi:
                stat["dated_out"] += 1
                continue
        cid6 = str(cid)[-6:]
        stem = _stem(e, name_date)
        ext = "m4a" if mode == "audio" else "mp4"
        plain = "%s.%s" % (stem, ext)
        withid = "%s_%s.%s" % (stem, cid6, ext)

        def has(name):
            """盘上和本批里都按小写比 —— Windows 不分大小写，英文标题常带大写

            转成 MP3 之后原 M4A 会被删掉，盘上只剩同名 .mp3。
            那也算「这条下过」，否则每跑一次就重下一份。
            """
            low = name.lower()
            if low in taken:
                return True
            if mode == "audio" and low.endswith(".m4a"):
                return low[:-4] + ".mp3" in taken
            return False

        done = bool(skip_done and uid and skip_done.is_done(uid, tid))
        if not done and skip_done and uid and present is not None:
            # 2.4.0 时代强制带编号，记录键也没分格式。那些文件还在盘上的，
            # 按「盘上有就算下过」认下来，别为了改个名再下一份。
            if has(withid) and not has(plain):
                try:
                    skip_done.mark(uid, tid)
                except Exception:
                    pass
                done = True
        if done:
            if present is None or has(plain) or has(withid):
                stat["skipped_done"] += 1
                continue
            stat["redownload"] += 1

        if max_items and kept >= max_items:
            break
        if len(entries) > 3:
            say("  [%d/%d] 取地址：%s" % (i, len(entries), (e.get("title") or "")[:34]))
        try:
            m = media(e["bvid"], e["cid"], mode, quality)
        except RuntimeError as ex:
            stat["failed"] += 1
            msg = str(ex)
            if "付费" in msg or "充电" in msg:
                stat["paid"] += 1
            say("  ✗ %s：%s" % ((e.get("title") or "")[:30], msg))
            continue
        url = m.get("url") or ""
        parts = m.get("parts") or []
        if not url and not parts:
            stat["no_url"] += 1
            continue
        if m.get("note"):
            say("  · %s" % m["note"])

        # 文件名：日期前缀 / 编号后缀都可选；不带编号时只在撞名才补
        ext = m["ext"] or ext
        plain = "%s.%s" % (stem, ext)
        withid = "%s_%s.%s" % (stem, cid6, ext)
        if name_id:
            fname = withid
        elif not has(plain):
            fname = plain
        else:
            # 撞名了就补编号；盘上本来就是这个带编号的名字也沿用，别另存一份
            fname = withid
        taken.add(fname.lower())
        head = fname[:-(len(ext) + 1)]

        if by_month and ct:
            folder = os.path.join(base, time.strftime("%Y-%m", time.localtime(ct / 1000.0)))
        else:
            folder = base
        # 候选链一起塞给 Job：同为 upos 镜像也有 0.2 与 7.6 MB/s 的差别，
        # 下之前让下载器各探一小段挑最快的（见 downloader.probe_best）
        jobs.append(Job(url, os.path.join(folder, fname), tid,
                        e.get("title") or head, uid=uid,
                        urls=m.get("urls") or ([url] if url else []),
                        src="bili",
                        album=(clean(title or "", 40) if multi else ""),
                        page=("https://www.bilibili.com/video/%s/%s"
                              % (bvid, ("?p=%d" % int(e.get("no") or 1))
                                 if int(e.get("no") or 1) > 1 else "")),
                        cover=e.get("cover") or "",
                        artist=e.get("artist") or "",
                        parts=parts))
        if m.get("size"):
            say("  · %s，约 %.1f MB" % (ext.upper(), m["size"] / 1048576.0))
        kept += 1
        # 连打接口容易被限速，取一条地址歇一下
        if len(entries) > 3:
            time.sleep(0.35)
    return jobs, stat, base


def _ymd(ms):
    try:
        return time.strftime("%Y%m%d", time.localtime(int(ms) / 1000.0))
    except Exception:
        return "00000000"


def _stem(e, name_date=True):
    """一条的「不含编号、不含扩展名」的名字：默认 日期_标题"""
    title = clean(e.get("title") or "", 30) or ("视频" + str(e.get("cid") or "")[-6:])
    ymd = _ymd(_ms(e.get("ct")))
    if name_date and ymd and ymd != "00000000":
        return "%s_%s" % (ymd, title)
    return title


def span(entries):
    """条目里最早 ~ 最晚的发布日期，'YYYY-MM-DD ~ YYYY-MM-DD'；没有返回 ''"""
    cts = [_ms(e.get("ct")) for e in entries]
    cts = [c for c in cts if c]
    if not cts:
        return ""
    f = lambda c: time.strftime("%Y-%m-%d", time.localtime(c / 1000.0))
    lo, hi = f(min(cts)), f(max(cts))
    return lo if lo == hi else "%s ~ %s" % (lo, hi)


def selfcheck():
    """不建窗口的自检：真连一次接口，确认 B 站这条路还通

    发版前跑 `Heronry.exe --selfcheck bili` 用得到；平时也用来发现
    「接口改版了」这种只有联网才知道的事。
    """
    lines = []
    v = view("BV1GJ411x7h7")
    lines.append("view ok：%s（%d 秒）" % ((v.get("title") or "")[:30], int(v.get("duration") or 0)))
    eps, t = expand(v)
    lines.append("expand ok：%d 条 / 目录名 %s" % (len(eps), t[:30]))
    m = media(eps[0]["bvid"], eps[0]["cid"], "audio", 132)
    lines.append("audio ok：%s %sK %d 字节" % (m["ext"], m.get("kbps"), m.get("size") or 0))
    mv = media(eps[0]["bvid"], eps[0]["cid"], "video", 720)
    lines.append("video ok：%s %s %d 字节" % (mv["ext"], qh_name(mv.get("qh")), mv.get("size") or 0))
    return lines

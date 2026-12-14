# -*- coding: utf-8 -*-
"""顺带把「字幕」和「文案」也存下来

做短视频的人最缺的不是素材，是素材里的话：一条视频剪出来，标题、话题、
口播稿常常要重新敲一遍。这些东西本来就在页面上，下视频时顺手存一份
`.srt` / `.txt`，比事后回头找强。

  · B站：`x/player/v2` 的 `subtitle.subtitles` 里给字幕列表，
    每条的 `subtitle_url` 是一份 JSON（`body[{from,to,content}]`），转成标准 SRT。
    字幕要登录态才看得到，拿不到就静默跳过 —— 字幕失败绝不能影响下载。
  · 抖音：作品的 `desc`（文案）、`text_extra`（话题）、`share_url` 本来就
    在采集到的数据里，写成 txt。

一个原则：写不出来就算了，不报错、不拦下载、不留半截文件。
"""

import json
import os
import re
import urllib.error
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

PLAYER_V2 = "https://api.bilibili.com/x/player/v2?aid=%s&cid=%s"


# ---------- 通用 ----------
def hms(ms, comma=True):
    """毫秒 → 00:01:02,500（SRT 用逗号，很多播放器只认逗号）"""
    try:
        ms = max(0, int(ms))
    except Exception:
        ms = 0
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return "%02d:%02d:%02d%s%03d" % (h, m, s, "," if comma else ".", ms)


def _write(path, text):
    """原子写：先 .part 再换名，写一半断了不留半截"""
    tmp = path + ".part"
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, path)
        return path
    except Exception:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except Exception:
            pass
        return ""


def beside(media_path, ext):
    """媒体文件旁边的同名文件：a/b.mp4 → a/b.srt"""
    base = os.path.splitext(str(media_path or ""))[0]
    return base + ext if base else ""


def save_text(media_path, text, ext=".txt"):
    """把 text 写成媒体文件旁边的同名文件；已经有内容就不覆盖"""
    p = beside(media_path, ext)
    if not p or not (text or "").strip():
        return ""
    if os.path.isfile(p) and os.path.getsize(p) > 8:
        return p                       # 上一版已经存过，别覆盖
    return _write(p, text)


# ---------- B站字幕 ----------
def _get(url, cookie="", referer="https://www.bilibili.com/", timeout=12):
    if url.startswith("//"):
        url = "https:" + url
    headers = {
        "User-Agent": UA,
        "Referer": referer,
        "Accept": "application/json,text/plain,*/*",
        "Accept-Encoding": "identity",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
    if cookie:
        headers["Cookie"] = cookie
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
    try:
        return json.loads(raw.decode("utf-8", "replace"))
    except Exception:
        return {}


def bili_tracks(aid, cid, cookie="", timeout=12):
    """列出这个分 P 有哪些字幕：[{lan, label, url}]；没有就返回 []"""
    try:
        d = _get(PLAYER_V2 % (aid, cid), cookie=cookie, timeout=timeout)
    except Exception:
        return []
    sub = ((d or {}).get("data") or {}).get("subtitle") or {}
    out = []
    for s in (sub.get("subtitles") or []):
        u = (s.get("subtitle_url") or "").strip()
        if not u:
            continue
        out.append({"lan": (s.get("lan") or "").strip(),
                    "label": (s.get("lan_doc") or s.get("lan") or "").strip(),
                    "url": u,
                    "ai": bool(s.get("ai_status"))})
    return out


def bili_srt(url, cookie="", timeout=20):
    """把一条字幕 JSON 转成 SRT 文本；失败返回空串"""
    try:
        d = _get(url, cookie=cookie, timeout=timeout)
    except Exception:
        return ""
    body = (d or {}).get("body") or []
    lines, n = [], 0
    for it in body:
        txt = (it.get("content") or "").strip()
        if not txt:
            continue
        try:
            a = float(it.get("from") or 0) * 1000
            b = float(it.get("to") or 0) * 1000
        except Exception:
            continue
        if b <= a:
            b = a + 800
        n += 1
        lines.append("%d\n%s --> %s\n%s\n" % (n, hms(a), hms(b), txt))
    return "\n".join(lines)


def save_bili_subtitle(media_path, aid, cid, cookie="", prefer=("zh", "ai")):
    """给下好的视频/音频存一份 .srt。返回 (存到哪, 说明)

    多个语言时优先中文；同语言有「人工」和「AI」时优先人工。
    """
    tr = bili_tracks(aid, cid, cookie=cookie)
    if not tr:
        return "", "没字幕（可能是没登录，或者这集本来没字幕）"
    pick = None
    for t in tr:
        if t["lan"].lower().startswith("zh") and not t["ai"]:
            pick = t
            break
    if not pick:
        for t in tr:
            if t["lan"].lower().startswith("zh"):
                pick = t
                break
    if not pick:
        for t in tr:
            if not t["ai"]:
                pick = t
                break
    pick = pick or tr[0]
    srt = bili_srt(pick["url"], cookie=cookie)
    if not srt:
        return "", "字幕拉不下来（%s）" % (pick.get("label") or pick.get("lan"))
    p = save_text(media_path, srt, ".srt")
    return p, ("存了字幕：%s" % (pick.get("label") or pick.get("lan"))) if p else ""


# ---------- 抖音文案 ----------
def _tags_of(item):
    out = []
    for t in (item.get("text_extra") or []):
        try:
            n = (t.get("hashtag_name") or "").strip()
        except Exception:
            n = ""
        if n and n not in out:
            out.append(n)
    s = item.get("desc") or item.get("title") or ""
    for m in re.finditer(r"#([^#\s]{1,40})", s or ""):
        n = m.group(1).strip()
        if n and n not in out:
            out.append(n)
    return out


def douyin_txt(item, url=""):
    """把一条作品写成一段可读的文案稿；没有文案就返回空串"""
    if not isinstance(item, dict):
        return ""
    desc = (item.get("desc") or item.get("title") or "").strip()
    tags = _tags_of(item)
    if not desc and not tags:
        return ""
    author = item.get("author") or {}
    nick = (author.get("nickname") if isinstance(author, dict) else "") or ""
    aweme = str(item.get("aweme_id") or item.get("id") or "")
    link = url or (("https://www.douyin.com/video/" + aweme) if aweme else "")
    ts = item.get("create_time") or 0
    when = ""
    if ts:
        try:
            import time as _t
            when = _t.strftime("%Y-%m-%d %H:%M", _t.localtime(int(ts)))
        except Exception:
            when = ""
    lines = []
    if desc:
        lines.append(desc)
        lines.append("")
    if tags:
        lines.append("话题：" + " ".join("#" + t for t in tags))
    if nick:
        lines.append("作者：" + nick)
    if when:
        lines.append("发布：" + when)
    if link:
        lines.append("链接：" + link)
    if aweme:
        lines.append("作品：" + aweme)
    return "\n".join(lines) + "\n"


def save_douyin_text(media_path, item, url=""):
    txt = douyin_txt(item, url)
    if not txt:
        return ""
    return save_text(media_path, txt, ".txt")

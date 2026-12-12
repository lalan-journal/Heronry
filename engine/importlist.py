"""把记事本 / Markdown / CSV 里的账号清单解析成结构化条目。

兰兰习惯用记事本记账号，所以这里要能容忍各种手写格式：

    91718726759                        纯抖音号
    郭老师                              纯昵称
    https://www.douyin.com/user/MS4w…  主页链接
    - 小姐姐A：91718726759              MD 列表 + 冒号
    **小美**  44556603912               MD 强调 + 空格分隔
    3. 某某 抖音号 123456789           有序列表 + "抖音号"字样
    > 抖音号: 987654321                MD 引用
    【备注】名字（舞蹈） : 55443322     全角括号注释

只做本地文本解析，不联网。
"""
import os
import re

# 行里出现这些词时不要当成昵称（它们是标签，不是账号）
LABELS = {
    "抖音号", "抖音号码", "抖音id", "账号", "帐号", "id", "uid", "sec_uid",
    "昵称", "名字", "名称", "备注", "说明", "链接", "主页", "主页链接",
    "用户", "用户名", "user", "douyin", "抖音", "作品数", "粉丝",
}

URL_RE = re.compile(r"https?://[^\s，,。；;、'\"<>（）()\[\]【】]+", re.I)
DY_RE = re.compile(r"(douyin\.com|iesdouyin\.com)", re.I)
USER_RE = re.compile(r"/user/([A-Za-z0-9_\-]+)")
SEC_RE = re.compile(r"^MS4wLjAB[A-Za-z0-9_\-]+$")

# 像抖音号/ID：字母数字下划线，4~30 位，且至少含一个数字
UNIQ_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{3,29}$")

PAREN_RE = re.compile(r"[（(\[【][^）)\]】]{0,40}[）)\]】]")
PREFIX_RE = re.compile(r"^\s*(?:#{1,6}\s*|[-*+•·]\s+|>\s*|\d{1,3}[.)、]\s*)")
MDLINK_RE = re.compile(r"!?\[([^\]]{0,80})\]\([^)]{0,200}\)")


def _strip_prefix(s):
    """剥掉 markdown 前缀（可能叠了好几层，如 `> - xxx`）"""
    for _ in range(4):
        t = PREFIX_RE.sub("", s, count=1)
        if t == s:
            break
        s = t
    return s


def _tidy(s):
    s = s.replace("**", "").replace("__", "").replace("`", "")
    s = MDLINK_RE.sub(r"\1", s)
    s = _strip_prefix(s)
    s = PAREN_RE.sub(" ", s)
    s = re.sub(r"\s+", " ", s).strip(" \t.．。-_~:：")
    return s


def _is_label(w):
    return w.strip().lower().replace(" ", "") in LABELS


def _looks_like_uniq(w):
    if not UNIQ_RE.match(w):
        return False
    if SEC_RE.match(w):
        return False            # 这是 sec_uid，走 uid 分支
    return any(c.isdigit() for c in w)


def _split_clear(s):
    """切开分隔符，返回 (抖音号候选, 其他文字片段)"""
    parts = re.split(r"[：:、|｜,，/／\t]+", s)
    uniq, words = "", []
    for p in parts:
        p = _tidy(p)
        if not p or _is_label(p):
            continue
        if _looks_like_uniq(p):
            uniq = p
        elif SEC_RE.match(p):
            return "", ["__SEC__" + p]
        else:
            words.append(p)
    # 只有空格分隔的情况：`某某舞蹈 抖音号 123456789`
    if not uniq:
        for i, w in enumerate(words):
            toks = [t for t in re.split(r"\s+", w) if t]
            if len(toks) < 2:
                continue
            hit, rest = "", []
            for t in toks:
                tt = _tidy(t)
                if not tt or _is_label(tt):
                    continue
                if _looks_like_uniq(tt):
                    hit = tt
                else:
                    rest.append(tt)
            if hit:
                uniq = hit
                words[i] = " ".join(rest)
                break
    words = [w for w in words if w]
    return uniq, words


def parse_line(line):
    """解析一行，返回 dict 或 None

    kind: uid（主页有 sec_uid）/ url（短链或其它主页链接）/ uniq（抖音号）/ nick（昵称）
    """
    raw = (line or "").rstrip("\r\n")
    if not raw.strip():
        return None
    s = raw.strip()

    # 分隔线、纯符号行
    core = s.strip("-=*_#~+ ")
    if not core:
        return None
    if re.fullmatch(r"[-=*_~\s]{3,}", s):
        return None

    heading = s.lstrip().startswith("#")

    # 1) 有抖音链接 → 链接优先（非抖音链接会被清掉，文字保留）
    urls = [u.rstrip(".,;、）。") for u in URL_RE.findall(s)]
    dy = [u for u in urls if DY_RE.search(u)]
    if dy:
        url = dy[0]
        label = _tidy(MDLINK_RE.sub(r"\1", URL_RE.sub(" ", s)))
        if label and _is_label(label):
            label = ""
        mu = USER_RE.search(url)
        if mu:
            return {"kind": "uid", "value": mu.group(1), "label": label}
        return {"kind": "url", "value": url, "label": label}
    if urls:
        s = URL_RE.sub(" ", s)               # 外链不是账号，抹掉文字继续

    # 2) 无链接 → 按分隔符拆
    body = _tidy(s)
    if not body:
        return None
    uniq, words = _split_clear(body)
    for w in list(words):
        if w.startswith("__SEC__"):
            return {"kind": "uid", "value": w[7:], "label": ""}
    if uniq:
        return {"kind": "uniq", "value": uniq,
                "label": words[0] if words else ""}
    if heading:
        return None                          # MD 标题行不当账号
    if words:
        return {"kind": "nick", "value": words[0], "label": ""}
    return None


def read_text(path):
    """记事本可能是 UTF-8 / GBK / UTF-16，逐个试"""
    with open(path, "rb") as f:
        raw = f.read()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace")
    if raw[:3] == b"\xef\xbb\xbf":
        return raw[3:].decode("utf-8", "replace")
    for enc in ("utf-8", "gbk", "big5"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def parse_text(text, limit=800):
    """返回 (entries, 统计)

    entries 里同一目标只保留一次；顺序按文件出现顺序。
    """
    out, seen = [], set()
    stat = {"lines": 0, "ok": 0, "dup": 0, "skip": 0, "bad": 0}
    for line in (text or "").splitlines():
        stat["lines"] += 1
        e = parse_line(line)
        if not e:
            if line.strip():
                stat["skip"] += 1
            continue
        key = (e["kind"], e["value"].lower())
        # sec_uid 与链接指向同一个号时也算重复
        if key in seen:
            stat["dup"] += 1
            continue
        seen.add(key)
        out.append(e)
        stat["ok"] += 1
        if len(out) >= limit:
            stat["bad"] += 1
            break
    return out, stat


def parse_file(path, limit=800):
    return parse_text(read_text(path), limit=limit)


def describe(e):
    k = e["kind"]
    if k == "uid":
        v = e["value"]
        return "主页 %s…" % v[:18]
    if k == "url":
        return "短链 %s" % e["value"][:38]
    if k == "uniq":
        return "抖音号 %s" % e["value"]
    return "昵称 %s" % e["value"]

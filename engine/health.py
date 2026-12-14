# -*- coding: utf-8 -*-
"""库体检：下一半的、零字节的、重复的，一次说清

下载器最难受的不是「下不到」，是「以为下到了」：
  · 断网那一刻留下的 `.part`，下次看着像文件，其实是半截
  · 服务端返回一个 0 字节的 200，记录里打了勾，播的时候才发现是空的
  · 同一集先后下过两次（改了码率、改了目录），占着两份空间
  · 标题特别长的，路径超过 240 字符，Windows 直接写不进去

这里只做**报告**，把该看的列出来；删什么由人定。
能自动清的就两样：`.part` 和 0 字节 —— 这两种一定是废的，没有第二种解释。
"""

import os

AUDIO_EXT = (".mp3", ".m4a", ".m4b", ".aac", ".wav", ".flac", ".ogg", ".opus",
             ".wma", ".mp4", ".mkv", ".flv", ".ts", ".m4v")

# 12 KB：128kbps 下不到 0.8 秒。比这还小的音频文件基本是坏的
TINY = 12 * 1024

# Windows 上稳妥的长度上限（MAX_PATH 是 260，留出 .part / (2) 的余量）
LONG_PATH = 240

# 不算进体检的目录：临时播放、解出来的组件
SKIP_DIRS = {"_play", "codec", "Heronry数据"}

# 「同名 (2)」这种：转码或重下没覆盖时留下的副本
_DUP_RE = None


def _dup_name(base):
    """'xxx(2)' / 'xxx (2)' / 'xxx(2).mp3' 的 base 是不是同一个"""
    global _DUP_RE
    if _DUP_RE is None:
        import re
        _DUP_RE = re.compile(r"^(.*?)\s*[（(](\d{1,3})[)）]$")
    m = _DUP_RE.match(base)
    if m:
        return m.group(1)
    return base


def scan(root, max_files=200000):
    """扫一遍目录，返回报告 dict。慢是应该的：一次到底比天天猜强"""
    root = os.path.abspath(str(root or ""))
    res = {"root": root, "ok": False, "n_files": 0, "n_audio": 0, "bytes": 0,
           "part": [], "empty": [], "tiny": [], "dup": [], "long": [],
           "err": ""}
    if not root or not os.path.isdir(root):
        res["err"] = "目录不在"
        return res

    by_dir = {}          # 目录 → {stem: [路径…]}，用来找同名多份
    n = 0
    try:
        for cur, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
            local = {}
            for f in files:
                n += 1
                if n > max_files:
                    res["err"] = "文件太多，只看了前 %d 个" % max_files
                    break
                p = os.path.join(cur, f)
                try:
                    sz = os.path.getsize(p)
                except Exception:
                    continue
                res["n_files"] += 1
                res["bytes"] += sz
                low = f.lower()
                if low.endswith(".part"):
                    res["part"].append(p)
                    continue
                if len(p) > LONG_PATH:
                    res["long"].append(p)
                if os.path.splitext(low)[1] not in AUDIO_EXT:
                    continue
                res["n_audio"] += 1
                if sz == 0:
                    res["empty"].append(p)
                elif sz < TINY:
                    res["tiny"].append(p)
                stem = os.path.splitext(f)[0]
                local.setdefault(_dup_name(stem), []).append(p)
            for stem, paths in local.items():
                if len(paths) > 1:
                    res["dup"].append(sorted(paths))
            if n > max_files:
                break
        res["ok"] = True
    except Exception as e:
        res["err"] = str(e) or e.__class__.__name__
    for k in ("part", "empty", "tiny", "long"):
        res[k].sort()
    res["dup"].sort()
    return res


def problems(res):
    """一共几处要人看一眼（重复按「组」算一处）"""
    return sum(len(res.get(k) or []) for k in ("part", "empty", "tiny", "long")) \
        + len(res.get("dup") or [])


def cleanable(res):
    """能自动清的：.part + 0 字节。别的都得人决定"""
    return list(res.get("part") or []) + list(res.get("empty") or [])


def clean(res, log=None):
    """删掉 .part 和 0 字节文件，返回 (删了几个, 失败说明列表)"""
    say = log or (lambda s: None)
    ok, bad = 0, []
    for p in cleanable(res):
        try:
            if os.path.isfile(p) and os.path.getsize(p) == 0:
                os.remove(p)
                ok += 1
            elif os.path.isfile(p) and p.lower().endswith(".part"):
                os.remove(p)
                ok += 1
        except Exception as e:
            bad.append("%s（%s）" % (os.path.basename(p), e))
    if ok:
        say("清掉了 %d 个（.part 与 0 字节）" % ok)
    if bad:
        say("有 %d 个没删掉：%s" % (len(bad), "；".join(bad[:3])))
    return ok, bad


def mb(n):
    try:
        n = float(n)
    except Exception:
        return "0 MB"
    return ("%.1f GB" % (n / 1073741824.0)) if n >= 1073741824 else \
           ("%.1f MB" % (n / 1048576.0) if n >= 1048576 else "%.0f KB" % (n / 1024.0))


def summary(res):
    """报告头一行：看了多少、占多大"""
    return "看了 %d 个文件（音频 %d 个），共 %s" % (
        res.get("n_files") or 0, res.get("n_audio") or 0,
        mb(res.get("bytes") or 0))

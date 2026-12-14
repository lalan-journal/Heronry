# -*- coding: utf-8 -*-
"""把「这条是什么」写进文件本身：标题、作者、专辑、集数、封面

为什么非做不可：下载器给的文件名只是一个名字。文件进了车机、手机播客 App、
车载 U 盘、剪辑软件，显示的永远是「未知艺术家 / 未知专辑」——哪天把文件夹
改名或者拷到别处，连「这是谁的哪一集」都问不出来。而这些信息在下载那一刻
手里全都有（抖音有文案和作者，B 站有 UP 主和分 P 名，喜马拉雅 RSS 里有
主播和专辑名），只是以前没写进文件。

做法：调 ffmpeg 重封一次（-c copy，不重新编码，几百毫秒），把标签和封面塞进去。
- MP3：ID3v2.3 + attached_pic（封面单独转成 mjpeg，耳机、车机、Foobar 都认）
- M4A：mp4 容器的 covr，iPhone / 安卓播客 App 都认
- MP4：只写标签，不塞封面 —— mp4 里挂张图会被某些播放器当成一条额外的视频轨
没有 ffmpeg（被人删了、被安全软件拦了）就什么都不做，安静跳过，不报错刷屏。
"""
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

from . import codec

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36")
NO_WIN = 0x08000000 if sys.platform == "win32" else 0

# 能挂封面的容器。mp4 不算：挂上去容易被当成额外视频轨
COVER_EXT = (".mp3", ".m4a", ".m4b", ".aac", ".flac", ".ogg", ".opus")
TAG_EXT = COVER_EXT + (".mp4", ".m4v", ".mov", ".webm")

MAX_COVER = 6 * 1024 * 1024          # 封面超过 6 MB 基本是拿错东西了


def _rm(p):
    try:
        if p and os.path.exists(p):
            os.remove(p)
    except Exception:
        pass


def fetch(url, timeout=15):
    """下载封面图，返回 bytes；失败返回 b''（封面失败绝不该影响下载）"""
    url = (url or "").strip()
    if not url.startswith("http"):
        return b""
    try:
        r = urllib.request.Request(url, headers={
            "User-Agent": UA,
            "Referer": "https://www.bilibili.com/",
            "Accept": "image/avif,image/webp,image/*,*/*;q=0.8",
        })
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            data = resp.read(MAX_COVER + 1)
    except (urllib.error.URLError, urllib.error.HTTPError, OSError, ValueError):
        return b""
    if len(data) > MAX_COVER or len(data) < 256:
        return b""
    return data


def _clean(v, n=300):
    s = str(v or "").replace("\r", " ").replace("\n", " ").strip()
    return s[:n]


def write(path, title="", artist="", album="", track="", date="", comment="",
          cover=b"", ffmpeg="", timeout=120):
    """给一个已经下好的文件写标签（有封面就一起挂上）

    返回 (是否动过这个文件, 说明)。说明只用于日志与自检，不弹窗。
    """
    path = str(path or "")
    if not path or not os.path.isfile(path):
        return False, "no-file"
    ext = os.path.splitext(path)[1].lower()
    if ext not in TAG_EXT:
        return False, "skip-ext"

    meta = [("title", title), ("artist", artist), ("album", album),
            ("track", track), ("date", date), ("comment", comment)]
    meta = [(k, _clean(v)) for k, v in meta if _clean(v)]
    use_cover = bool(cover) and ext in COVER_EXT
    if not meta and not use_cover:
        return False, "nothing"

    ff = ffmpeg or codec.find()
    if not ff:
        return False, "no-codec"

    dst = os.path.splitext(path)[0] + ".tagged" + ext
    cover_file = ""
    try:
        args = [ff, "-hide_banner", "-nostdin", "-y", "-i", path]
        if use_cover:
            fd, cover_file = tempfile.mkstemp(suffix=".img")
            with os.fdopen(fd, "wb") as f:
                f.write(cover)
            args += ["-i", cover_file]
        if use_cover:
            if ext == ".mp3":
                # mp3 里的封面必须是 mjpeg / png 的一帧
                args += ["-map", "0:a:0", "-map", "1:v:0",
                         "-c:a", "copy", "-c:v", "mjpeg",
                         "-disposition:v:0", "attached_pic",
                         "-id3v2_version", "3"]
            else:
                # m4a / flac / ogg：包装层自带封面位
                args += ["-map", "0", "-map", "1:v:0",
                         "-c", "copy", "-disposition:v:0", "attached_pic"]
        else:
            args += ["-map", "0", "-c", "copy"]
            if ext == ".mp3":
                args += ["-id3v2_version", "3"]
        for k, v in meta:
            args += ["-metadata", "%s=%s" % (k, v)]
        args += [dst]
        p = subprocess.run(args, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                           creationflags=NO_WIN, timeout=timeout)
        size = os.path.getsize(dst) if os.path.exists(dst) else 0
        if p.returncode != 0 or size < 1024:
            _rm(dst)
            tail = (p.stderr or b"").decode("utf-8", "replace").strip().splitlines()
            return False, (tail[-1][:120] if tail else "ffmpeg 失败")
        # 同名同大小才算成功；差太多说明这次重封出了别的问题，宁可不动原文件
        old = os.path.getsize(path)
        if abs(size - old) > max(old * 0.2, 65536):
            _rm(dst)
            return False, "大小异常"
        os.replace(dst, path)
        return True, ("tag+cover" if use_cover else "tag")
    except subprocess.TimeoutExpired:
        _rm(dst)
        return False, "超时"
    except Exception as e:
        _rm(dst)
        return False, str(e)[:120]
    finally:
        _rm(cover_file)


_QQ = re.compile(r"[\\/:*?\"<>|]")


def guess(path):
    """从文件名反推 title —— 只给「历史里手动转 MP3」这种没有原始信息的情况用。

    `20261209_某个标题_307867.mp3` → `某个标题`
    """
    stem = os.path.splitext(os.path.basename(str(path or "")))[0]
    m = re.match(r"^(\d{8})_(.+?)(?:_(\d{6}))?$", stem)
    if m:
        title = m.group(2)
        return {"title": _QQ.sub("_", title), "date": m.group(1)}
    return {"title": _QQ.sub("_", stem)} if stem else {}

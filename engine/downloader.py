"""下载器：并发下载视频 / 图片，自动命名与去重"""
import os
import re
import threading
import time
import urllib.request
import urllib.error

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36")
REFERER = "https://www.douyin.com/"

# 失败退避：第一次等 1 秒，之后 2 / 5 / 10 秒。抖音 CDN 偶发抽风时，
# 死磕固定间隔只会让风控更快盯上，拉开间隔命中率反而高。
BACKOFF = (1.0, 2.0, 5.0, 10.0)
MIN_BYTES = 1024          # 小于这个数基本是拿到了错误页，不是真的媒体文件

_BAD = re.compile(r'[\\/:*?"<>|\r\n\t]')
_EMOJI = re.compile('[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE00-\uFE0F\u2B00-\u2BFF]')
_TOPIC = re.compile(r"#[^#\s]{1,40}")


def clean(s, n=30):
    s = str(s or "")
    s = _TOPIC.sub(" ", s)          # 去掉 #话题 标签，文件名干净些
    s = _EMOJI.sub("", s)
    s = _BAD.sub("_", s)
    s = re.sub(r"\s+", " ", s).strip(" ._")
    if len(s) > n:
        s = s[:n].strip(" ._")
    return s or "无标题"


def ymd(ts):
    try:
        return time.strftime("%Y%m%d", time.localtime(int(ts)))
    except Exception:
        return "00000000"


def ext_of(url, fallback):
    try:
        p = url.split("?")[0].split("#")[0]
        m = re.search(r"\.([A-Za-z0-9]{2,5})$", p)
        if m:
            e = m.group(1).lower()
            if e in ("mp4", "m4a", "jpg", "jpeg", "png", "webp", "heic", "gif"):
                return e
    except Exception:
        pass
    return fallback


def default_download_dir():
    try:
        import winreg
        k = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
        h = winreg.OpenKey(winreg.HKEY_CURRENT_USER, k)
        v = winreg.QueryValueEx(h, "{374DE290-123F-4565-9164-39C4925E467B}")[0]
        return os.path.expandvars(v)
    except Exception:
        p = os.path.join(os.path.expanduser("~"), "Downloads")
        return p if os.path.isdir(p) else os.path.expanduser("~")


class Job:
    # src / album / page 只给「下载历史」用：source 是哪个站，album 是合集 /
    # 专辑 / 账号名，page 是这一条的原页面。
    # cover / artist 给「写标签」用；parts 非空时表示这是一条分流任务
    # （B 站 1080P 以上画面、声音分两条），下完要合流。
    __slots__ = ("url", "path", "aid", "label", "last", "uid", "urls",
                 "src", "album", "page", "cover", "artist", "parts")

    def __init__(self, url, path, aid, label, last=False, uid="", urls=None,
                 src="", album="", page="", cover="", artist="", parts=None):
        self.url = url
        self.path = path
        self.aid = aid
        self.label = label
        self.last = last
        self.uid = uid
        # 同一个文件的其它镜像地址。B 站同一档位会给好几条 upos 镜像，
        # 实测快慢差 20 倍以上（mirrorhw 0.2 MB/s vs mirrorhwb 7.6 MB/s），
        # 下之前各探一小段挑最快的。见 probe_best。
        self.urls = list(urls or [])
        self.src = src or ""
        self.album = album or ""
        self.page = page or ""
        self.cover = cover or ""
        self.artist = artist or ""
        self.parts = list(parts or [])


def _unique_path(path):
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    for i in range(1, 999):
        p = "%s(%d)%s" % (base, i, ext)
        if not os.path.exists(p):
            return p
    return path


def _real_ext(path):
    """按文件头判断真实类型，抖音图片常常是 webp 但 URL 后缀看不出来"""
    try:
        with open(path, "rb") as f:
            h = f.read(16)
    except Exception:
        return None
    if h[:4] == b"RIFF" and h[8:12] == b"WEBP":
        return "webp"
    if h[:2] == b"\xff\xd8":
        return "jpg"
    if h[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if h[4:8] == b"ftyp":
        return "mp4"
    if h[:3] == b"GIF":
        return "gif"
    return None


def _fix_ext(path):
    real = _real_ext(path)
    if not real:
        return path
    base, ext = os.path.splitext(path)
    cur = ext.lower().lstrip(".")
    if cur == real or (real == "jpg" and cur == "jpeg"):
        return path
    # m4a 和 mp4 是一个容器（ftyp），按文件头只能认出 mp4。
    # 喜马拉雅给的是 .m4a 音频，别把它改名成 .mp4，否则播放器会当视频打开。
    if real == "mp4" and cur in ("m4a", "m4v", "mov"):
        return path
    newp = base + "." + real
    if os.path.exists(newp):
        newp = _unique_path(newp)
    try:
        os.replace(path, newp)
        return newp
    except Exception:
        return path


def _size(p):
    try:
        return os.path.getsize(p)
    except Exception:
        return 0


def _mb(n):
    """字节数说成人话：350 MB 比 351602688 好读"""
    n = float(n or 0)
    if n >= 1073741824:
        return "%.2f GB" % (n / 1073741824.0)
    if n >= 1048576:
        return "%.1f MB" % (n / 1048576.0)
    return "%.0f KB" % (n / 1024.0)


def _rm(p):
    try:
        if os.path.exists(p):
            os.remove(p)
    except Exception:
        pass


def probe_best(urls, referer=REFERER, chunk=262144, timeout=8, stop_flag=None,
               max_probe=6, log=None):
    """各镜像并发拉一小段，按实测速度从快到慢排好序

    为什么不按域名猜：B 站同一档位给的几条候选常常只有主机后缀差一个字母
    （upos-sz-mirrorhw / upos-sz-mirrorhwb），实测 0.2 MB/s 与 7.6 MB/s，
    同一个 350 MB 的文件就是 30 分钟和 46 秒的区别。只能真拉一下才知道。
    """
    cands = [u for u in urls if u]
    if len(cands) < 2:
        return cands
    head, tail = cands[:max_probe], cands[max_probe:]
    res = [None] * len(head)

    def one(i, u):
        t0 = time.time()
        n = 0
        try:
            req = urllib.request.Request(u, headers={
                "User-Agent": UA, "Referer": referer or REFERER,
                "Accept": "*/*", "Range": "bytes=0-%d" % (chunk - 1)})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                while n < chunk:
                    if stop_flag is not None and stop_flag.is_set():
                        break
                    c = r.read(65536)
                    if not c:
                        break
                    n += len(c)
        except Exception:
            res[i] = (u, -1.0)
            return
        dt = max(time.time() - t0, 0.001)
        res[i] = (u, n / dt / 1048576.0)

    ths = [threading.Thread(target=one, args=(i, u), daemon=True)
           for i, u in enumerate(head)]
    for t in ths:
        t.start()
    for t in ths:
        t.join(timeout + 3)

    ranked = []
    for item in res:
        if item is None:                       # 线程没回来，当兜底候选
            continue
        ranked.append(item)
    ranked.sort(key=lambda x: x[1], reverse=True)
    if log and ranked:
        try:
            log("  · 镜像实测：" + " / ".join(
                "%s %.1f MB/s" % (u.split("/")[2].split(".")[0], s)
                if s >= 0 else "%s 不通" % u.split("/")[2].split(".")[0]
                for u, s in ranked[:3]))
        except Exception:
            pass
    return [u for u, _ in ranked] + tail


def _pull(url, tmp, have, timeout, stop_flag, referer=REFERER, progress=None,
          min_kbps=0, grace=6.0):
    """真正拉一次数据，返回 (已写入字节数, 期望总字节数)

    have > 0 时带 Range 头续传；服务端回 200 说明不认 Range，只能从头写。
    referer 由调用方给：抖音要带，喜马拉雅的 CDN 不带也能下。
    min_kbps > 0 时开「慢速跳车」：grace 秒后还没到 min_kbps 就抛错，
    让 calller 换下一条镜像（并发探测只拉 256 KB，偶尔会看走眼）。
    """
    headers = {
        "User-Agent": UA,
        "Referer": referer or REFERER,
        "Accept": "*/*",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
    if have > 0:
        headers["Range"] = "bytes=%d-" % have
    req = urllib.request.Request(url, headers=headers)
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        code = getattr(r, "status", 200) or 200
        clen = int(r.headers.get("Content-Length") or 0)
        if code == 206 and have > 0:
            # Content-Range: bytes 1024-9999/10000 —— 末尾才是文件总长
            m = re.search(r"/(\d+)\s*$", r.headers.get("Content-Range") or "")
            total = int(m.group(1)) if m else (have + clen if clen else 0)
            mode, got = "ab", have
        else:
            total, mode, got = clen, "wb", 0
        base_got = got
        tick, tick_got = t0, got
        with open(tmp, mode) as f:
            while True:
                if stop_flag and stop_flag.is_set():
                    raise RuntimeError("已取消")
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                got += len(chunk)
                now = time.time()
                if now - tick >= 0.4:
                    span = max(now - tick, 0.001)
                    sp = (got - tick_got) / span / 1048576.0
                    tick, tick_got = now, got
                    if progress:
                        try:
                            progress(got, total, sp)
                        except Exception:
                            pass
                    if min_kbps and now - t0 >= grace:
                        add = got - base_got
                        if add < min_kbps * 1024.0 * (now - t0):
                            raise RuntimeError("这条镜像太慢（%.0f KB/s），换下一条"
                                               % (add / (now - t0) / 1024.0))
    if progress:
        try:
            progress(got, total, 0.0)
        except Exception:
            pass
    return got, total


def download_one(url, path, retries=4, timeout=30, stop_flag=None, referer=REFERER,
                 urls=None, progress=None):
    """下载单个文件，支持断点续传

    与旧版的区别：
      1. 上次中断留下的 .part 会从断点接着下（Ctrl+停止 后再开也不会重头来）
      2. 长度严格比对，不再「到 90% 就算完」—— 差一个字节都重下
      3. 空文件 / 错误页（< 1KB）直接判失败，不写进已下载记录
      4. 网络类失败保留 .part，内容类失败清掉 .part
      5. urls 给多条镜像时先测速排序，慢的自动跳车换下一条
      6. progress(got, total, MB/s) 每 0.4 秒回一次，界面才有真实进度
    """
    os.makedirs(os.path.dirname(path), exist_ok=True)
    path = _unique_path(path)
    tmp = path + ".part"

    cands = [u for u in (urls or []) if u]
    if url and url not in cands:
        cands.insert(0, url)
    if not cands:
        cands = [url]
    if len(cands) > 1:
        cands = probe_best(cands, referer=referer, stop_flag=stop_flag)

    last_err = ""
    for i, u in enumerate(cands):
        if stop_flag and stop_flag.is_set():
            raise RuntimeError("已取消")
        # 后面还有镜像可试时，这条太慢就直接换（探测只拉 256 KB，偶尔看走眼）
        min_kbps = 300 if i < len(cands) - 1 else 0
        try:
            return _download_from(u, path, tmp, retries, timeout, stop_flag,
                                  referer, progress, min_kbps)
        except Exception as e:
            last_err = str(e) or e.__class__.__name__
            if "已取消" in last_err:
                raise RuntimeError("已取消")

    if _size(tmp):
        last_err += "（已保留 %d 字节，下次接着下）" % _size(tmp)
    raise RuntimeError(last_err or "下载失败")


def _download_from(url, path, tmp, retries, timeout, stop_flag, referer,
                   progress=None, min_kbps=0):
    """对一条地址下到底（含 retries 次重试）；失败抛异常，交给外层换镜像"""
    last_err = ""
    keep = True

    for attempt in range(retries):
        if stop_flag and stop_flag.is_set():
            raise RuntimeError("已取消")

        have = _size(tmp)
        keep = True                     # 失败时是否留着 .part 下次续
        try:
            size, total = _pull(url, tmp, have, timeout, stop_flag, referer,
                                progress=progress, min_kbps=min_kbps)
            if total and size < total:
                keep = False            # 长度对不上，文件多半是坏的，删了重下
                raise RuntimeError("下载不完整 %d/%d" % (size, total))
            if size < MIN_BYTES:
                keep = False
                raise RuntimeError("只拿到 %d 字节，可能被拦了" % size)
            os.replace(tmp, path)
            return _fix_ext(path)

        except Exception as e:
            last_err = str(e) or e.__class__.__name__

            if isinstance(e, urllib.error.HTTPError):
                # 416 = Range 起点越过文件末尾，说明上次其实已经下全了
                if e.code == 416 and have > 0 and _size(tmp) > 0:
                    os.replace(tmp, path)
                    return _fix_ext(path)
                if e.code in (401, 403, 404, 410):
                    keep = False        # 链接失效，续传没意义
                last_err = "HTTP %d" % e.code

            if "已取消" in last_err:
                raise RuntimeError("已取消")
            if "太慢" in last_err:
                raise RuntimeError(last_err)    # 保留 .part，换镜像续传
            if not keep:
                _rm(tmp)
            if attempt < retries - 1:
                time.sleep(BACKOFF[min(attempt, len(BACKOFF) - 1)])

    if keep and _size(tmp):
        last_err += "（已保留 %d 字节，下次接着下）" % _size(tmp)
    raise RuntimeError(last_err or "下载失败")


def present_tails(base):
    """扫一遍目标目录，收集文件名里带的「作品编号后 6 位」。

    去重不能只看记录表：换了保存目录、或者用户自己删过文件，记录还在、
    盘上却没有——照旧跳过就成了"少下 40 个还以为下过了"。
    所以判据改成：记录里有 **并且** 文件确实在这个目录里，才跳过。
    """
    tails = set()
    if not base or not os.path.isdir(base):
        return tails
    for root, dirs, files in os.walk(base):
        depth = root[len(base):].count(os.sep)
        if depth >= 2:
            dirs[:] = []
        for f in files:
            stem = os.path.splitext(f)[0]
            tail = stem.rsplit("_", 1)[-1]
            if len(tail) == 6 and tail.isdigit():
                tails.add(tail)
    return tails


def present_files(base):
    """扫目标目录，收集文件名（小写、带扩展名）。

    B 站要用这个而不是 present_tails：同一个 cid 的音频和视频分别叫
    `xxx_307867.m4a` 和 `xxx_307867.mp4`，光看编号尾巴分不出格式，
    换了「存什么」会把没下的那种也当成已下过。
    """
    names = set()
    if not base or not os.path.isdir(base):
        return names
    for root, dirs, files in os.walk(base):
        depth = root[len(base):].count(os.sep)
        if depth >= 2:
            dirs[:] = []
        for f in files:
            names.add(f.lower())
    return names


def build_jobs(items, download_root, nick, uid, types="all", skip_done=None,
               date_from=None, date_to=None, by_month=False, present=None):
    """返回 (jobs, stat)

    present: 目标目录里已经存在的「编号后 6 位」集合；给了就要求文件真在才算下过。
    """
    base = os.path.join(download_root, "抖音备份", clean(nick or "抖音作品", 30))
    jobs = []
    stat = {"dated_out": 0, "skipped_done": 0, "type_out": 0, "no_url": 0,
            "redownload": 0}

    ordered = sorted(items, key=lambda x: x.get("ct") or 0)
    for it in ordered:
        aid = it.get("id") or ""
        if not aid:
            continue
        is_img = bool(it.get("imgs"))
        if types == "video" and is_img:
            stat["type_out"] += 1
            continue
        if types == "image" and not is_img:
            stat["type_out"] += 1
            continue
        ct = int(it.get("ct") or 0)
        if date_from and ct and ct < date_from:
            stat["dated_out"] += 1
            continue
        if date_to and ct and ct > date_to:
            stat["dated_out"] += 1
            continue
        if skip_done and uid and skip_done.is_done(uid, aid):
            if present is None or aid[-6:] in present:
                stat["skipped_done"] += 1
                continue
            # 记录里有，但这个目录里找不到文件 → 当没下过，重新下一份
            stat["redownload"] += 1

        head = "%s_%s_%s" % (ymd(ct), clean(it.get("desc"), 30), aid[-6:])
        # 作品多的号平铺几百个文件不好找，按"年-月"分一层子目录
        if by_month and ct:
            folder = os.path.join(base, time.strftime("%Y-%m", time.localtime(ct)))
        else:
            folder = base
        if is_img:
            imgs = it["imgs"]
            n = len(imgs)
            for k, urls in enumerate(imgs):
                u = urls[0] if urls else None
                if not u:
                    stat["no_url"] += 1
                    continue
                idx = "_%02d" % (k + 1) if n > 1 else ""
                jobs.append(Job(u, os.path.join(folder, head + idx + "." + ext_of(u, "jpg")),
                                aid, head + idx, uid=uid, src="douyin",
                                album=nick or "",
                                page="https://www.douyin.com/note/%s" % aid))
        else:
            play = it.get("play") or []
            u = play[0] if play else ((it.get("br") or [{}])[0].get("u") if it.get("br") else None)
            if not u:
                stat["no_url"] += 1
                continue
            jobs.append(Job(u, os.path.join(folder, head + "." + ext_of(u, "mp4")), aid, head,
                            uid=uid, src="douyin", album=nick or "",
                            page="https://www.douyin.com/video/%s" % aid))
    return jobs, stat


class Downloader:
    def __init__(self, concurrency=2, interval=0.8, on_progress=None,
                 on_item_done=None, log=print, on_fail=None, referer=REFERER):
        self.n = max(1, int(concurrency))
        self.interval = float(interval)
        self.referer = referer
        self.on_progress = on_progress or (lambda **kw: None)
        self.on_item_done = on_item_done or (lambda job, path: None)
        self.on_fail = on_fail or (lambda job, err: None)
        self.log = log
        self.stop_flag = threading.Event()
        self._q = []
        self._lock = threading.Lock()
        self.total = 0
        self.done = 0
        self.fail = 0
        self.failed_jobs = []
        # 字节级进度：一个 350 MB 的整段视频，光靠「完成数」看着就像没动
        self._bytes = {}            # seq -> [已下, 总长, 速度MB/s]
        self._blk = threading.Lock()
        self._last_push = 0.0
        self._marks = {}            # seq -> 上次打日志的百分比

    def _report(self, seq, label, got, total, speed):
        now = time.time()
        with self._blk:
            self._bytes[seq] = [got, total, speed]
            if now - self._last_push < 0.4:
                return
            self._last_push = now
            bd = sum(v[0] for v in self._bytes.values())
            bt = sum(v[1] for v in self._bytes.values())
            sp = sum(v[2] for v in self._bytes.values())
        # 每跨 10% 在日志里留一行 —— 队列拉满时也能看出真在走
        pct = int(got * 100 / total) if total else 0
        mark = self._marks.get(seq, -1)
        if pct >= mark + 10 and pct < 100:
            self._marks[seq] = pct
            try:
                self.log("  %s %d%%  %s / %s  %.1f MB/s" % (
                    label[:22], pct, _mb(got), _mb(total), speed))
            except Exception:
                pass
        self.on_progress(done=self.done, fail=self.fail, total=self.total,
                         seq=seq, label=label, bytes_done=bd,
                         bytes_total=bt, speed=sp)

    def _pull_parts(self, job, seq):
        """分流任务：画面、声音各下一份，再用 ffmpeg 合成一个 mp4

        两段各自带进度上报，界面上的字节数照样在走；合成只在最后几秒，
        用 -c copy，不做第二次编码。
        """
        from . import codec                     # 避免顶层循环导入
        tmp_parts = []
        try:
            for k, part in enumerate(job.parts):
                if self.stop_flag.is_set():
                    raise RuntimeError("已取消")
                ext = ".m4s" if part.get("kind") == "video" else ".m4a"
                tmp = "%s.p%d%s" % (job.path, k, ext)
                got_path = download_one(
                    (part.get("urls") or [""])[0], tmp, stop_flag=self.stop_flag,
                    referer=self.referer, urls=part.get("urls"),
                    progress=lambda got, total, sp, _s=seq, _l=job.label:
                    self._report(_s, _l, got, total, sp))
                tmp_parts.append(got_path)
            return codec.merge(tmp_parts[0], tmp_parts[1], job.path,
                               stop=self.stop_flag)
        finally:
            for f in tmp_parts:
                try:
                    if f and os.path.exists(f):
                        os.remove(f)
                except Exception:
                    pass

    def run(self, jobs):
        self.stop_flag.clear()
        self.total = len(jobs)
        self.done = 0
        self.fail = 0
        self.failed_jobs = []
        with self._blk:
            self._bytes = {}
            self._marks = {}
            self._last_push = 0.0
        idx = [0]
        lock = threading.Lock()

        def worker():
            while not self.stop_flag.is_set():
                with self._lock:
                    if not self._q:
                        return
                    job = self._q.pop(0)
                    idx[0] += 1
                    seq = idx[0]
                try:
                    if getattr(job, "parts", None):
                        p = self._pull_parts(job, seq)
                    else:
                        p = download_one(job.url, job.path, stop_flag=self.stop_flag,
                                         referer=self.referer,
                                         urls=getattr(job, "urls", None),
                                         progress=lambda got, total, sp, _s=seq, _l=job.label:
                                         self._report(_s, _l, got, total, sp))
                    with lock:
                        self.done += 1
                    self.on_item_done(job, p)
                except Exception as e:
                    with lock:
                        self.fail += 1
                        self.failed_jobs.append(job)
                    self.log("✗ %s（%s）" % (job.label[:40], e))
                    try:
                        self.on_fail(job, str(e))
                    except Exception:
                        pass
                with self._blk:
                    self._bytes.pop(seq, None)
                self.on_progress(done=self.done, fail=self.fail, total=self.total,
                                 seq=seq, label=job.label)
                # 主动降速：每个文件之间停一下，别把抖音 CDN 惹毛
                if self.interval > 0:
                    time.sleep(self.interval + (time.time() % 1) * 0.4)

        self._q = list(jobs)
        threads = [threading.Thread(target=worker, daemon=True) for _ in range(self.n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        return self.done, self.fail

    def cancel(self):
        self.stop_flag.set()

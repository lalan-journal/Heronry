# -*- coding: utf-8 -*-
"""账号库 —— 每个账号一份档案

记的是「这个号我下过什么、什么时候下的、下到哪个目录」，
下次要用直接从库里挑出来塞回采集列表，不用再翻记事本。

只存元数据，不存作品本身，文件仍然是明文 JSON，随时能看能改。
"""
import json
import os
import threading
import time

from engine.store import data_dir


def _now():
    return time.strftime("%Y-%m-%d %H:%M")


def _today():
    return time.strftime("%Y-%m-%d")


def _key(rec):
    return (rec.get("sec_uid") or rec.get("uid") or rec.get("uniq")
            or rec.get("nick") or "").strip()


class Vault:
    MAX_RUNS = 60          # 每个号只留最近 60 次下载，免得文件越长越大

    # 状态 → 排序权重 / 显示色
    STATUS_ORDER = {"重点": 0, "正常": 1, "冷": 2, "停更": 3, "空": 4, "失效": 5}

    def __init__(self):
        self.path = os.path.join(data_dir(), "账号库.json")
        self._lock = threading.Lock()
        self.data = {"version": 1, "accounts": {}}
        self.load()

    # ---------- 读写 ----------
    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict) and isinstance(d.get("accounts"), dict):
                self.data = d
        except Exception:
            pass

    def save(self):
        with self._lock:
            tmp = self.path + ".tmp"
            try:
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(self.data, f, ensure_ascii=False, indent=1)
                os.replace(tmp, self.path)
            except Exception:
                pass

    # ---------- 查询 ----------
    @property
    def accounts(self):
        return self.data["accounts"]

    def get(self, key):
        return self.accounts.get((key or "").strip())

    def find(self, nick="", uniq="", sec_uid=""):
        """按 sec_uid → 抖音号 → 昵称 的顺序找已有档案"""
        for k in (sec_uid, uniq, nick):
            if not k:
                continue
            if k in self.accounts:
                return self.accounts[k]
        if uniq:
            for rec in self.accounts.values():
                if (rec.get("uniq") or "").lower() == uniq.lower():
                    return rec
        return None

    def rows(self, kw="", status=""):
        """返回 [(key, rec)]，按最近下载时间倒序；kw 命中昵称/抖音号/目录/来源

        status 传 ""=全部，其余按状态精确过滤（"重点" 只看重点项目）
        """
        kw = (kw or "").strip().lower()
        out = []
        for k, rec in self.accounts.items():
            if status and (rec.get("status") or "") != status:
                continue
            if kw:
                blob = " ".join(str(rec.get(f) or "") for f in
                                ("nick", "uniq", "sec_uid", "dir", "source", "note")).lower()
                if kw not in blob:
                    continue
            out.append((k, rec))
        out.sort(key=lambda kv: (self.STATUS_ORDER.get(kv[1].get("status") or "", 9),
                                 -(int(kv[1].get("count") or 0)),
                                 kv[1].get("last") or kv[1].get("seen") or ""))
        return out

    def counts_by_status(self):
        c = {}
        for r in self.accounts.values():
            s = r.get("status") or "未体检"
            c[s] = c.get(s, 0) + 1
        return c

    def totals(self):
        tot = sum(int(r.get("count") or 0) for r in self.accounts.values())
        return len(self.accounts), tot

    # ---------- 写入 ----------
    def upsert(self, nick="", uniq="", sec_uid="", url="", source="", note=""):
        """采集时登记：有就更新名字，没有就建档"""
        rec = self.find(nick=nick, uniq=uniq, sec_uid=sec_uid)
        if rec is None:
            rec = {"nick": "", "uniq": "", "sec_uid": "", "dir": "",
                   "count": 0, "videos": 0, "images": 0,
                   "first": _now(), "last": "", "seen": _now(),
                   "runs": [], "source": source, "note": note,
                   "last_work": "", "n_works": 0, "status": "", "check_at": ""}
            k = sec_uid or uniq or nick
            self.accounts[k] = rec
        for f, v in (("nick", nick), ("uniq", uniq), ("sec_uid", sec_uid),
                     ("url", url), ("source", source), ("note", note)):
            if v:
                rec[f] = v
        rec["seen"] = _now()
        rec["seen_n"] = int(rec.get("seen_n") or 0) + 1
        self.save()
        return rec

    def add_result(self, sec_uid="", nick="", uniq="", n_ok=0, dir_path="",
                   videos=0, images=0):
        """一次下载结束后记账：数量累加、时间刷新、目录记住"""
        if not (n_ok or dir_path):
            return None
        rec = self.upsert(nick=nick, uniq=uniq, sec_uid=sec_uid)
        n_ok = int(n_ok or 0)
        rec["count"] = int(rec.get("count") or 0) + n_ok
        rec["videos"] = int(rec.get("videos") or 0) + int(videos or 0)
        rec["images"] = int(rec.get("images") or 0) + int(images or 0)
        rec["last"] = _now()
        rec["last_day"] = _today()
        if dir_path:
            rec["dir"] = dir_path
        runs = rec.setdefault("runs", [])
        runs.insert(0, {"t": _now(), "n": n_ok, "dir": dir_path or ""})
        del runs[self.MAX_RUNS:]
        self.save()
        return rec

    def remove(self, key):
        with self._lock:
            self.accounts.pop((key or "").strip(), None)
        self.save()

    # ---------- 体检 ----------
    def apply_check(self, items):
        """把体检结果写进档案

        items: [{"sec_uid","uniq","nick","last_work","n_works","n_vids","n_imgs","status"}]
        已有档案就更新，没有就补建（体检时才知道存在的号也收进来）
        """
        n = 0
        for it in items:
            sec = (it.get("sec_uid") or "").strip()
            uniq = (it.get("uniq") or "").strip()
            nick = (it.get("nick") or "").strip()
            rec = self.find(nick=nick, uniq=uniq, sec_uid=sec)
            if rec is None:
                if not (sec or uniq):
                    continue
                rec = {"nick": nick, "uniq": uniq, "sec_uid": sec, "dir": "",
                       "count": 0, "videos": 0, "images": 0,
                       "first": _now(), "last": "", "seen": _now(), "runs": [],
                       "source": it.get("source") or "体检补录", "note": "",
                       "last_work": "", "n_works": 0, "status": "", "check_at": ""}
                self.accounts[sec or uniq] = rec
            for f in ("nick", "uniq", "sec_uid"):
                if it.get(f):
                    rec[f] = it[f]
            rec["last_work"] = it.get("last_work") or ""
            rec["n_works"] = int(it.get("n_works") or 0)
            rec["n_vids"] = int(it.get("n_vids") or 0)
            rec["n_imgs"] = int(it.get("n_imgs") or 0)
            rec["status"] = it.get("status") or ""
            rec["check_at"] = _now()
            n += 1
        self.save()
        return n

    def purge(self, statuses=("失效",), keep_downloaded=True):
        """按状态清理档案；keep_downloaded=True 时下过东西的不删（文件还在硬盘上）"""
        killed = []
        with self._lock:
            for k, r in list(self.accounts.items()):
                if (r.get("status") or "") not in statuses:
                    continue
                if keep_downloaded and int(r.get("count") or 0) > 0:
                    continue
                killed.append((k, r))
                self.accounts.pop(k, None)
        self.save()
        return killed

    def clear_empty(self):
        """清掉从没下过东西的空档案"""
        with self._lock:
            for k in [k for k, r in self.accounts.items()
                      if not int(r.get("count") or 0)]:
                self.accounts.pop(k, None)
        self.save()

    def import_seed(self, path):
        """首次运行导入旧软件导出的账号清单（只补名字，不动已有档案）"""
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                seeds = json.load(f)
        except Exception:
            return 0
        n = 0
        for s in seeds if isinstance(seeds, list) else []:
            sec = (s.get("sec_uid") or "").strip()
            if not sec or sec in self.accounts:
                continue
            self.accounts[sec] = {
                "nick": s.get("nick") or "", "uniq": s.get("uniq") or "",
                "sec_uid": sec, "url": s.get("url") or ("https://www.douyin.com/user/" + sec),
                "dir": "", "count": 0, "videos": 0, "images": 0,
                "first": _now(), "last": "", "seen": "", "runs": [],
                "source": s.get("source") or "旧软件导入", "note": "",
                "last_work": s.get("last_work") or "",
                "n_works": int(s.get("n_works") or 0),
                "n_vids": int(s.get("n_vids") or 0),
                "n_imgs": int(s.get("n_imgs") or 0),
                "status": s.get("status") or "",
                "check_at": _now() if s.get("status") else "",
            }
            n += 1
        if n:
            self.save()
        return n

    def export_csv(self, path):
        import csv
        rows = self.rows()
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["作者昵称", "抖音号", "状态", "最近作品", "本地作品数",
                        "下载总数", "视频", "图文", "首次建档", "最近下载",
                        "保存目录", "主页链接", "来源"])
            for _k, r in rows:
                w.writerow([r.get("nick"), r.get("uniq"), r.get("status"),
                            r.get("last_work"), r.get("n_works"),
                            r.get("count"), r.get("videos"), r.get("images"),
                            r.get("first"), r.get("last"), r.get("dir"),
                            r.get("url") or ("https://www.douyin.com/user/" + (r.get("sec_uid") or "")),
                            r.get("source")])
        return len(rows)

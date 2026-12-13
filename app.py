# -*- coding: utf-8 -*-
"""
Heronry —— 桌面内容备份器
采集指定账号的公开作品（视频 / 图文），按日期范围下载到本地，自动跳过已下载的。
内核使用系统自带 Edge（独立配置目录），不碰平台签名算法，全部本地运行。
只有点「检查更新」时才发一次 GET，不带标识、不传内容。
"""
import json
import os
import queue
import re
import shutil
import sys
import threading
import time
import urllib.request
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from engine import CDP
from engine.browser import Browser, find_browser, load_cookies, save_cookies
from engine.collector import Collector
from engine.downloader import (Downloader, build_jobs, clean, default_download_dir,
                               present_tails)
from engine.failq import FailQueue
from engine.meta import Meta
from engine.store import Store, app_dir
from engine.vault import Vault
from i18n import tr, get_lang, set_lang

APP_TITLE = "Heronry"
VERSION = "2.2.2"

REPO = "lalan-journal/Heronry"
REPO_URL = "https://github.com/" + REPO
# 兰兰软件集（主号）：所有工具都在这儿，用户点一下有更多选择
SITE_URL = "https://podcatcher962.github.io/"
API_LATEST = "https://api.github.com/repos/%s/releases/latest" % REPO
RELEASES_URL = REPO_URL + "/releases/latest"

# 只放行这两个账号名下的地址，别的一律不打开
ALLOW_PREFIX = ("https://github.com/lalan-journal",
                "https://lalan-journal.github.io/",
                "https://github.com/podcatcher962",
                "https://podcatcher962.github.io/")

# ---------- 配色 ----------
# 两套调色板：名字不变，只换值。切主题就是改这批全局值 + 重建一次界面。
PALETTES = {
    "dark": {
        "BG": "#161823", "PANEL": "#1f2129", "PANEL2": "#1a1c24", "LINE": "#2b2e3a",
        "FG": "#e9eaee", "MUTED": "#8b90a0", "CYAN": "#25f4ee", "RED": "#fe2c55",
        "GREEN": "#37d67a", "ORANGE": "#ffb454",
        "BTN": "#2a2d38", "ON_ACCENT": "#06181c",
        "SB": "#33363f", "SB_ARROW": "#4b4f5c", "SB_ACT": "#3d414d",
        "DIM": "#5d6272", "LOGFG": "#8f95a6", "HOVER": "#7ff9f4", "DISABLED": "#5b6070",
    },
    "light": {
        "BG": "#f2f3f5", "PANEL": "#ffffff", "PANEL2": "#f7f8fa", "LINE": "#e1e5ea",
        "FG": "#1d2129", "MUTED": "#6b7280", "CYAN": "#0b8079", "RED": "#d92b4b",
        "GREEN": "#128a4d", "ORANGE": "#a8620a",
        "BTN": "#ecf0f4", "ON_ACCENT": "#ffffff",
        "SB": "#d7dce3", "SB_ARROW": "#8b929c", "SB_ACT": "#c3c9d3",
        "DIM": "#9aa1ad", "LOGFG": "#4a5261", "HOVER": "#096b65", "DISABLED": "#b3b9c4",
    },
}
THEME = "dark"


def apply_theme(name):
    """把调色板的值写进模块全局；界面重建时读到的就是新的"""
    global THEME
    THEME = "light" if name == "light" else "dark"
    globals().update(PALETTES[THEME])
    return THEME


# 这里同时把 BG/PANEL/CYAN… 这批名字注入模块（后面到处引用）
apply_theme("dark")


# ---------- 界面偏好（深色/浅色、中/英） ----------
def _pref_file():
    return os.path.join(app_dir(), "settings.json")


def load_prefs():
    """读上次的界面偏好；读不出来就深色 + 中文"""
    try:
        with open(_pref_file(), "r", encoding="utf-8") as f:
            j = json.load(f) or {}
    except Exception:
        j = {}
    theme = apply_theme(j.get("theme") or "dark")
    lang = set_lang(j.get("lang") or "zh")
    return {"theme": theme, "lang": lang}


def save_prefs(theme=None, lang=None):
    """只改传进来的那项，别把另一项冲掉"""
    cur = {}
    try:
        with open(_pref_file(), "r", encoding="utf-8") as f:
            cur = json.load(f) or {}
            if not isinstance(cur, dict):
                cur = {}
    except Exception:
        cur = {}
    if theme:
        cur["theme"] = theme
    if lang:
        cur["lang"] = lang
    try:
        with open(_pref_file(), "w", encoding="utf-8") as f:
            json.dump(cur, f, ensure_ascii=False, indent=1)
    except Exception:
        pass
    return cur

FONT = ("Microsoft YaHei UI", 10)
FONT_S = ("Microsoft YaHei UI", 9)
FONT_B = ("Microsoft YaHei UI", 10, "bold")
FONT_T = ("Microsoft YaHei UI", 15, "bold")
MONO = ("Consolas", 9)


def _fans(n):
    """粉丝数：中文按「万」，英文按 k，两边都读得惯"""
    n = int(n or 0)
    if get_lang() == "en":
        return ("%.1fk fans" % (n / 1000.0)) if n >= 10000 else ("%d fans" % n)
    return (tr("%.1f 万粉") % (n / 10000.0)) if n >= 10000 else (tr("%d 粉") % n)


def _ds(ts):
    """时间戳 → 2026-01-01 这种好读的样子"""
    try:
        return time.strftime("%Y-%m-%d", time.localtime(int(ts)))
    except Exception:
        return ""


def parse_date(s, end=False):
    s = (s or "").strip().replace("/", "-").replace(".", "-")
    if not s:
        return 0
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})$", s)
    if not m:
        return 0
    y, mo, d = (int(x) for x in m.groups())
    try:
        return int(time.mktime((y, mo, d, 23 if end else 0, 59 if end else 0,
                                59 if end else 0, 0, 0, -1)))
    except Exception:
        return 0


def extract_url(text):
    text = (text or "").strip()
    m = re.search(r"https?://[^\s，,。；;\"'<>]+", text)
    if m:
        return m.group(0)
    m = re.search(r"(?:v\.douyin\.com|www\.douyin\.com)/[^\s，,。；;]+", text)
    if m:
        return "https://" + m.group(0)
    return ""


# 一次粘多个账号时的分隔符：中英文逗号、顿号、分号、换行都用
SPLIT_RE = re.compile(r"[，,、;；\n\r]+")


class UserPicker(tk.Toplevel):
    """搜出多个同名账号时，让用户自己挑（绝不替用户猜）"""

    def __init__(self, master, users, keyword):
        super().__init__(master)
        self.result = None
        self.users = users
        self.title(tr("选择要备份的账号"))
        self.configure(bg=BG)
        self.resizable(False, False)
        self.transient(master)

        tk.Label(self, text=tr("搜索「%s」找到 %d 个账号") % (keyword, len(users)),
                 bg=BG, fg=CYAN, font=FONT_B).pack(anchor="w", padx=14, pady=(12, 2))
        tk.Label(self, text=tr("按住 Ctrl 可以多选；双击直接确定"), bg=BG, fg=MUTED,
                 font=FONT_S).pack(anchor="w", padx=14, pady=(0, 8))

        wrap = tk.Frame(self, bg=PANEL2, highlightthickness=1, highlightbackground=LINE)
        wrap.pack(fill="both", expand=True, padx=14)
        self.lb = tk.Listbox(wrap, bg=PANEL2, fg=FG, selectbackground=CYAN,
                             selectforeground=ON_ACCENT, font=FONT, bd=0,
                             highlightthickness=0, activestyle="none",
                             selectmode="extended", height=12)
        sb = ttk.Scrollbar(wrap, command=self.lb.yview, style="Dark.Vertical.TScrollbar")
        self.lb.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.lb.pack(side="left", fill="both", expand=True, padx=4, pady=4)

        for u in users:
            ftxt = _fans(u.get("fans"))
            uniq = u.get("uniq") or tr("无 Douyin 号")
            self.lb.insert("end", "%s    · %s · %s" % (u.get("nick") or "?", uniq, ftxt))
        self.lb.selection_set(0)
        self.lb.bind("<Double-Button-1>", lambda e: self._ok())
        self.lb.bind("<Return>", lambda e: self._ok())

        row = tk.Frame(self, bg=BG)
        row.pack(fill="x", padx=14, pady=12)
        ok = tk.Button(row, text=tr("确定"), command=self._ok, bg=CYAN, fg=ON_ACCENT,
                       relief="flat", bd=0, font=FONT_B, padx=18, pady=7,
                       cursor="hand2", highlightthickness=0)
        ok.pack(side="right")
        tk.Button(row, text=tr("取消"), command=self.destroy, bg=PANEL2, fg=FG,
                  relief="flat", bd=0, font=FONT_S, padx=14, pady=7,
                  cursor="hand2", highlightthickness=0).pack(side="right", padx=8)

        self.geometry("600x460")
        self.update_idletasks()
        try:
            x = master.winfo_rootx() + (master.winfo_width() - 600) // 2
            y = master.winfo_rooty() + 120
            self.geometry("+%d+%d" % (max(0, x), max(0, y)))
        except Exception:
            pass
        self.grab_set()
        self.lb.focus_set()

    def _ok(self):
        idx = list(self.lb.curselection())
        if not idx:
            return
        self.result = [self.users[i] for i in idx if 0 <= i < len(self.users)]
        self.destroy()


class ImportReview(tk.Toplevel):
    """导入前核对：把识别结果摆出来，点一下可以勾掉不对的。

    昵称同名的太多了（搜「郭老师」能出 30 个），程序自己猜错就会下错一整批作品，
    所以这一步必须让用户过一眼。默认全勾，错的点掉就行。
    """

    def __init__(self, master, rows, filename):
        super().__init__(master)
        self.result = None
        self.rows = rows                       # [{sel,nick,uniq,uid,src,kw,note}]
        self.title(tr("核对要导入的账号"))
        self.configure(bg=BG)
        self.resizable(True, True)
        self.transient(master)

        ok_n = sum(1 for r in rows if r.get("uid"))
        tk.Label(self, text=tr("从「%s」认出 %d 个账号") % (filename, len(rows)),
                 bg=BG, fg=CYAN, font=FONT_B).pack(anchor="w", padx=14, pady=(12, 2))
        tk.Label(self, text=tr("点一下某行可以取消 / 恢复勾选。认错人的一定要点掉，"
                            "否则会下错一整批作品。"),
                 bg=BG, fg=MUTED, font=FONT_S).pack(anchor="w", padx=14, pady=(0, 8))

        wrap = tk.Frame(self, bg=PANEL2, highlightthickness=1, highlightbackground=LINE)
        wrap.pack(fill="both", expand=True, padx=14)
        self.lb = tk.Listbox(wrap, bg=PANEL2, fg=FG, selectbackground=CYAN,
                             selectforeground=ON_ACCENT, font=FONT, bd=0,
                             highlightthickness=0, activestyle="none",
                             selectmode="browse", height=14)
        sb = ttk.Scrollbar(wrap, command=self.lb.yview, style="Dark.Vertical.TScrollbar")
        self.lb.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.lb.pack(side="left", fill="both", expand=True, padx=4, pady=4)
        self.lb.bind("<Button-1>", self._toggle)
        self.lb.bind("<space>", self._toggle_key)

        row = tk.Frame(self, bg=BG)
        row.pack(fill="x", padx=14, pady=12)
        ok = tk.Button(row, text=tr("确定导入"), command=self._ok, bg=CYAN, fg=ON_ACCENT,
                       relief="flat", bd=0, font=FONT_B, padx=18, pady=7,
                       cursor="hand2", highlightthickness=0)
        ok.pack(side="right")
        tk.Button(row, text=tr("取消"), command=self.destroy, bg=PANEL2, fg=FG,
                  relief="flat", bd=0, font=FONT_S, padx=14, pady=7,
                  cursor="hand2", highlightthickness=0).pack(side="right", padx=8)
        tk.Button(row, text=tr("全不选"), command=lambda: self._all(False), bg=PANEL2, fg=FG,
                  relief="flat", bd=0, font=FONT_S, padx=12, pady=7,
                  cursor="hand2", highlightthickness=0).pack(side="left")
        tk.Button(row, text=tr("全选"), command=lambda: self._all(True), bg=PANEL2, fg=FG,
                  relief="flat", bd=0, font=FONT_S, padx=12, pady=7,
                  cursor="hand2", highlightthickness=0).pack(side="left", padx=(0, 6))
        self.cnt = tk.Label(row, text="", bg=BG, fg=MUTED, font=FONT_S)
        self.cnt.pack(side="left", padx=10)

        self._render()
        w, h = 720, 520
        self.geometry("%dx%d" % (w, h))
        self.update_idletasks()
        try:
            x = master.winfo_rootx() + (master.winfo_width() - w) // 2
            y = master.winfo_rooty() + 80
            self.geometry("+%d+%d" % (max(0, x), max(0, y)))
        except Exception:
            pass
        self.grab_set()
        self.lb.focus_set()

    def _render(self):
        try:
            pos = self.lb.yview()[0]
        except Exception:
            pos = 0
        self.lb.delete(0, "end")
        for i, r in enumerate(self.rows):
            mark = "☑" if r.get("sel") else "☐"
            if r.get("uid"):
                who = tr("%s　Douyin 号 %s") % (r.get("nick") or tr("（未知）"), r.get("uniq") or "—")
            elif r.get("src"):
                who = tr("%s　主页链接（采集时解析）") % (r.get("nick") or "—")
            else:
                who = tr("（没搜到这个人，勾上也只会在采集时再试）")
            src = r.get("kw") or ""
            if len(src) > 26:
                src = "…" + src[-24:]
            note = ("　· %s" % r["note"]) if r.get("note") else ""
            self.lb.insert("end", "%s %2d. %s%s　← %s" % (mark, i + 1, who, note, src))
            if not r.get("sel"):
                self.lb.itemconfig(i, foreground=MUTED)
        self.lb.yview_moveto(pos)
        n = sum(1 for r in self.rows if r.get("sel"))
        self.cnt.configure(text=tr("共 %d 个，勾了 %d 个") % (len(self.rows), n))

    def _hit(self, ev):
        i = self.lb.nearest(ev.y)
        if not (0 <= i < len(self.rows)):
            return None
        try:
            bbox = self.lb.bbox(i)
        except Exception:
            bbox = None
        if bbox and not (bbox[1] <= ev.y <= bbox[1] + bbox[3]):
            return None
        return i

    def _toggle(self, ev):
        i = self._hit(ev)
        if i is None:
            return
        self.rows[i]["sel"] = not self.rows[i].get("sel")
        self.lb.selection_clear(0, "end")
        self.lb.selection_set(i)
        self._render()

    def _toggle_key(self, ev):
        sel = list(self.lb.curselection())
        if not sel:
            return
        i = sel[0]
        self.rows[i]["sel"] = not self.rows[i].get("sel")
        self._render()

    def _all(self, v):
        for r in self.rows:
            r["sel"] = v
        self._render()

    def _ok(self):
        self.result = [r for r in self.rows if r.get("sel")]
        self.destroy()


class VaultWindow(tk.Toplevel):
    """账号库：谁下过、下了多少、什么时候下的、落在哪个目录，一搜就出来"""

    COLS = (("status", tr("状态"), 62, "center"),
            ("nick", tr("作者昵称"), 150, "w"),
            ("uniq", tr("Douyin 号"), 134, "w"),
            ("work", tr("最近作品"), 116, "center"),   # 2026-12-12 08:30 全放得下
            ("count", tr("下载数"), 66, "center"),
            ("last", tr("最近下载"), 108, "center"),
            ("dir", tr("保存目录"), 250, "w"))

    def __init__(self, app):
        tk.Toplevel.__init__(self, app.root)
        self.app = app
        self.vault = app.vault
        self.title(tr("账号库 · %s") % APP_TITLE)
        self.configure(bg=BG)
        try:
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
            self.geometry("%dx%d+%d+%d" % (min(1080, sw - 120), min(660, sh - 140),
                                           max(40, (sw - 1080) // 2), max(40, (sh - 660) // 2)))
        except Exception:
            self.geometry("980x620")
        self.minsize(820, 480)
        self.transient(app.root)
        self._build()
        self.refresh()

    # ---------- 界面 ----------
    def _build(self):
        try:
            st = ttk.Style()
            try:
                st.theme_use("default")
            except Exception:
                pass
            st.configure("Vault.Treeview", background=PANEL2, fieldbackground=PANEL2,
                         foreground=FG, rowheight=26, borderwidth=0, font=FONT_S)
            st.configure("Vault.Treeview.Heading", background=PANEL, foreground=CYAN,
                         font=FONT_S, relief="flat", borderwidth=0, padding=(6, 6))
            st.map("Vault.Treeview",
                   background=[("selected", CYAN)], foreground=[("selected", ON_ACCENT)])
        except Exception:
            pass

        wrap = tk.Frame(self, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        wrap.pack(fill="both", expand=True, padx=12, pady=12)

        head = tk.Frame(wrap, bg=PANEL)
        head.pack(fill="x", padx=12, pady=(10, 6))
        tk.Label(head, text=tr("账号库"), bg=PANEL, fg=CYAN, font=FONT_B).pack(side="left")
        self.stat = tk.Label(head, text="", bg=PANEL, fg=MUTED, font=FONT_S)
        self.stat.pack(side="left", padx=10)

        row = tk.Frame(wrap, bg=PANEL)
        row.pack(fill="x", padx=12)
        tk.Label(row, text=tr("搜"), bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left")
        self.kw_var = tk.StringVar()
        e = tk.Entry(row, textvariable=self.kw_var, bg=PANEL2, fg=FG, insertbackground=CYAN,
                     relief="flat", bd=0, font=FONT, highlightthickness=1,
                     highlightbackground=LINE, highlightcolor=CYAN)
        e.pack(side="left", fill="x", expand=True, padx=(6, 6), ipady=4)
        e.bind("<KeyRelease>", lambda ev: self.refresh())
        tk.Button(row, text=tr("清空"), command=lambda: (self.kw_var.set(""), self.refresh()),
                  bg=PANEL2, fg=FG, relief="flat", bd=0, font=FONT_S, cursor="hand2",
                  padx=10, pady=4, highlightthickness=0).pack(side="left")
        tk.Label(wrap, text=tr("可搜昵称、Douyin 号、保存目录、来源；双击一行 = 加进采集列表"),
                 bg=PANEL, fg=MUTED, font=FONT_S, anchor="w").pack(fill="x", padx=12, pady=(4, 4))

        flt = tk.Frame(wrap, bg=PANEL)
        flt.pack(fill="x", padx=12, pady=(0, 6))
        tk.Label(flt, text=tr("只看"), bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left")
        self.filter_var = tk.StringVar(value="")
        self._flt_btns = {}
        for val, txt in (("", "全部"), ("重点", "★ 重点"), ("正常", "正常"),
                         ("冷", "冷门"), ("停更", "停更"), ("空", "无作品"), ("失效", "失效")):
            b = tk.Radiobutton(flt, text=tr(txt), variable=self.filter_var, value=val,
                               command=self.refresh, bg=PANEL, fg=FG, selectcolor=PANEL2,
                               activebackground=PANEL, activeforeground=CYAN,
                               font=FONT_S, bd=0, highlightthickness=0, indicatoron=0,
                               padx=8, pady=3, cursor="hand2")
            b.pack(side="left", padx=1)
            self._flt_btns[val] = b

        box = tk.Frame(wrap, bg=PANEL2, highlightthickness=1, highlightbackground=LINE)
        box.pack(fill="both", expand=True, padx=12)
        self.tree = ttk.Treeview(box, columns=[c[0] for c in self.COLS],
                                 show="headings", style="Vault.Treeview",
                                 selectmode="extended")
        for key, title, w, anchor in self.COLS:
            self.tree.heading(key, text=tr(title), anchor=anchor)
            self.tree.column(key, width=w, anchor=anchor,
                             stretch=(key == "dir"))
        sb = ttk.Scrollbar(box, command=self.tree.yview, style="Dark.Vertical.TScrollbar")
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True, padx=(2, 0), pady=2)
        self.tree.bind("<Double-1>", lambda ev: self.add_to_list())

        bar = tk.Frame(wrap, bg=PANEL)
        bar.pack(fill="x", padx=12, pady=(8, 12))
        self._b(bar, tr("加进采集列表"), self.add_to_list, "primary").pack(side="left")
        self._b(bar, tr("打开目录"), self.open_dir, "normal").pack(side="left", padx=6)
        self._b(bar, tr("复制主页链接"), self.copy_url, "normal").pack(side="left")
        self._b(bar, tr("下载明细"), self.show_runs, "normal").pack(side="left", padx=6)
        self._b(bar, tr("导出 CSV"), self.export_csv, "normal").pack(side="left")
        self._b(bar, tr("删除档案"), self.remove_one, "ghost").pack(side="right")
        self._b(bar, tr("清理失效"), self.purge_dead, "ghost").pack(side="right", padx=6)
        self._b(bar, tr("清理无作品"), self.purge_empty, "ghost").pack(side="right")

    def _b(self, parent, text, cmd, kind="normal"):
        bg = {"normal": BTN, "primary": CYAN, "ghost": PANEL2}[kind]
        fg = ON_ACCENT if kind == "primary" else FG
        return tk.Button(parent, text=text, command=cmd, bg=bg, fg=fg,
                         activebackground=bg, activeforeground=fg, relief="flat", bd=0,
                         font=FONT_B if kind == "primary" else FONT_S,
                         cursor="hand2", padx=12, pady=6, highlightthickness=0)

    # ---------- 数据 ----------
    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        # 状态配色：重点绿、失效灰、无作品更灰
        self.tree.tag_configure("重点", foreground=GREEN)
        self.tree.tag_configure("失效", foreground=DIM)
        self.tree.tag_configure("空", foreground=DIM)
        self.tree.tag_configure("停更", foreground=MUTED)

        rows = self.vault.rows(self.kw_var.get(), self.filter_var.get())
        for k, r in rows:
            n = int(r.get("count") or 0)
            last = r.get("last") or (tr("（未下载）") if r.get("seen") else "")
            st = r.get("status") or tr("未体检")
            self.tree.insert("", "end", iid=k, tags=(st,),
                             values=(("★ " + tr(st)) if st == "重点" else tr(st),
                                     r.get("nick") or tr("（未知）"),
                                     r.get("uniq") or "—",
                                     r.get("last_work") or "—",
                                     ("%d" % n) if n else "—",
                                     last or "—",
                                     r.get("dir") or "—"))

        total_n, total_f = self.vault.totals()
        c = self.vault.counts_by_status()
        parts = []
        for s, label in (("重点", tr("重点")), ("正常", tr("正常")), ("冷", tr("冷门")),
                         ("停更", tr("停更")), ("空", tr("无作品")), ("失效", tr("失效"))):
            if c.get(s):
                parts.append("%s %d" % (label, c[s]))
        self.stat.configure(
            text=tr("共 %d 个 · 累计 %d 个文件　|　%s%s")
                 % (total_n, total_f, "　".join(parts) or tr("还没体检过"),
                    (tr("　（筛出 %d）") % len(rows)) if (self.kw_var.get().strip()
                                                  or self.filter_var.get()) else ""))

    def _sel_recs(self):
        out = []
        for k in self.tree.selection():
            r = self.vault.get(k)
            if r:
                out.append((k, r))
        return out

    # ---------- 操作 ----------
    def add_to_list(self):
        recs = self._sel_recs()
        if not recs:
            messagebox.showinfo(tr("提示"), tr("先在表格里点一行（Ctrl 可以多选）。"), parent=self)
            return
        n0 = len(self.app.accounts)
        for _k, r in recs:
            sec = r.get("sec_uid") or ""
            if sec:
                self.app._add_account({"nick": r.get("nick") or "", "uid": sec,
                                       "uniq": r.get("uniq") or "", "src": ""})
            elif r.get("uniq"):
                self.app._add_account({"nick": r.get("nick") or "", "uid": "",
                                       "uniq": r["uniq"], "kw": r["uniq"], "src": ""})
        added = len(self.app.accounts) - n0
        self.app.log(tr("从账号库加入 %d 个账号（列表原有 %d 个）") % (added, n0))
        self.app.set_status(tr("已从账号库加入 %d 个") % added, GREEN)

    def open_dir(self):
        recs = self._sel_recs()
        if not recs:
            messagebox.showinfo(tr("提示"), tr("先选一个账号。"), parent=self)
            return
        d = recs[0][1].get("dir") or ""
        if d and os.path.isdir(d):
            os.startfile(d)
        elif d:
            messagebox.showwarning(tr("目录不在了"), tr("记录里的目录已不存在：\n%s") % d, parent=self)
        else:
            messagebox.showinfo(tr("还没下载过"), tr("这个账号在本机还没有下载记录。"), parent=self)

    def copy_url(self):
        recs = self._sel_recs()
        if not recs:
            messagebox.showinfo(tr("提示"), tr("先选一个账号。"), parent=self)
            return
        r = recs[0][1]
        url = r.get("url") or ("https://www.douyin.com/user/" + (r.get("sec_uid") or ""))
        self.clipboard_clear()
        self.clipboard_append(url)
        self.app.log(tr("已复制：%s") % url)

    def show_runs(self):
        recs = self._sel_recs()
        if not recs:
            messagebox.showinfo(tr("提示"), tr("先选一个账号。"), parent=self)
            return
        r = recs[0][1]
        runs = r.get("runs") or []
        if not runs:
            messagebox.showinfo(tr("没有下载记录"), tr("「%s」还没有下载过东西。") % (r.get("nick") or tr("这个号")),
                                parent=self)
            return
        top = tk.Toplevel(self)
        top.title(tr("下载明细 · %s") % (r.get("nick") or ""))
        top.configure(bg=BG)
        top.geometry("620x360")
        tk.Label(top, text=tr("%s　Douyin 号 %s")
                 % (r.get("nick") or tr("（未知）"), r.get("uniq") or "—"),
                 bg=BG, fg=CYAN, font=FONT_B).pack(anchor="w", padx=12, pady=(10, 4))
        tk.Label(top, text=tr("累计 %s 个文件（视频 %s / 图文 %s）")
                 % (r.get("count") or 0, r.get("videos") or 0, r.get("images") or 0),
                 bg=BG, fg=MUTED, font=FONT_S).pack(anchor="w", padx=12)
        body = tk.Text(top, bg=PANEL2, fg=FG, relief="flat", bd=0, font=MONO,
                       state="normal", padx=8, pady=6, wrap="none")
        sb = ttk.Scrollbar(top, command=body.yview, style="Dark.Vertical.TScrollbar")
        body.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y", pady=(6, 10))
        body.pack(fill="both", expand=True, padx=12, pady=(6, 10))
        for it in runs:
            body.insert("end", tr("%s   %4s 个   %s\n")
                        % (it.get("t") or "", it.get("n") or 0, it.get("dir") or ""))
        body.configure(state="disabled")

    def remove_one(self):
        recs = self._sel_recs()
        if not recs:
            messagebox.showinfo(tr("提示"), tr("先选一个账号。"), parent=self)
            return
        names = "、".join((r.get("nick") or r.get("uniq") or tr("未命名")) for _k, r in recs[:5])
        if len(recs) > 5:
            names += tr(" 等 %d 个") % len(recs)
        if not messagebox.askokcancel(
                tr("删除档案"),
                tr("从账号库里删掉「%s」的档案？\n\n"
                "只删这条记录，硬盘里的视频文件一个都不动。") % names, parent=self):
            return
        for k, _r in recs:
            self.vault.remove(k)
        self.refresh()

    def _purge(self, statuses, label, hint):
        targets = [(k, r) for k, r in self.vault.rows()
                   if (r.get("status") or "") in statuses and int(r.get("count") or 0) == 0]
        if not targets:
            messagebox.showinfo(
                tr("没有可清理的"),
                tr("当前没有「%s」状态的空档案。\n\n%s") % (label, hint), parent=self)
            return
        names = "、".join((r.get("nick") or r.get("uniq") or tr("未命名")) for _k, r in targets[:8])
        if len(targets) > 8:
            names += tr(" 等 %d 个") % len(targets)
        if not messagebox.askokcancel(
                tr("清理 %d 个档案") % len(targets),
                tr("将删掉这些档案（只是记录，硬盘里的文件一个不动）：\n\n%s\n\n%s")
                % (names, hint), parent=self):
            return
        killed = self.vault.purge(statuses, keep_downloaded=True)
        self.app.log(tr("账号库清理：删掉 %d 个「%s」档案") % (len(killed), label))
        self.refresh()

    def purge_dead(self):
        self._purge(("失效",), tr("失效"),
                    tr("判定依据：主页打不开 / 账号已注销 / 主页没内容。"))

    def purge_empty(self):
        self._purge(("空",), tr("无作品"),
                    tr("这些号在旧软件里一条作品都没采到（可能私密、可能只是当时没采到）。"
                    "下过东西的不会被删。"))

    def export_csv(self):
        p = filedialog.asksaveasfilename(
            parent=self, title=tr("导出账号库"), defaultextension=".csv",
            initialfile=tr("账号库-%s.csv") % time.strftime("%Y%m%d"),
            filetypes=[(tr("CSV 表格"), "*.csv")])
        if not p:
            return
        n = self.vault.export_csv(p)
        messagebox.showinfo(tr("导出好了"), tr("已导出 %d 个账号到：\n%s") % (n, p), parent=self)


class WorkWindow(tk.Toplevel):
    """作品库：每条下过的作品都能按文案找回来，双击直接播"""

    COLS = (("date", tr("发布日期"), 94, "center"),
            ("desc", tr("文案"), 380, "w"),
            ("digg", tr("赞"), 62, "center"),
            ("cmt", tr("评论"), 78, "center"),
            ("kind", tr("类型"), 62, "center"),
            ("nick", tr("账号"), 140, "w"))

    LIMIT = 3000

    def __init__(self, app):
        tk.Toplevel.__init__(self, app.root)
        self.app = app
        self.meta = app.meta
        self.title(tr("作品库 · %s") % APP_TITLE)
        self.configure(bg=BG)
        try:
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
            self.geometry("%dx%d+%d+%d" % (min(1120, sw - 100), min(680, sh - 140),
                                           max(30, (sw - 1120) // 2), max(40, (sh - 680) // 2)))
        except Exception:
            self.geometry("1060x640")
        self.minsize(860, 480)
        self.transient(app.root)
        self._build()
        self.refresh()

    def _build(self):
        try:
            st = ttk.Style()
            try:
                st.theme_use("default")
            except Exception:
                pass
            st.configure("Work.Treeview", background=PANEL2, fieldbackground=PANEL2,
                         foreground=FG, rowheight=26, borderwidth=0, font=FONT_S)
            st.configure("Work.Treeview.Heading", background=PANEL, foreground=CYAN,
                         font=FONT_S, relief="flat", borderwidth=0, padding=(6, 6))
            st.map("Work.Treeview",
                   background=[("selected", CYAN)], foreground=[("selected", ON_ACCENT)])
        except Exception:
            pass

        wrap = tk.Frame(self, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        wrap.pack(fill="both", expand=True, padx=12, pady=12)

        head = tk.Frame(wrap, bg=PANEL)
        head.pack(fill="x", padx=12, pady=(10, 6))
        tk.Label(head, text=tr("作品库"), bg=PANEL, fg=CYAN, font=FONT_B).pack(side="left")
        self.stat = tk.Label(head, text="", bg=PANEL, fg=MUTED, font=FONT_S)
        self.stat.pack(side="left", padx=10)

        row = tk.Frame(wrap, bg=PANEL)
        row.pack(fill="x", padx=12)
        tk.Label(row, text=tr("搜"), bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left")
        self.kw_var = tk.StringVar()
        e = tk.Entry(row, textvariable=self.kw_var, bg=PANEL2, fg=FG, insertbackground=CYAN,
                     relief="flat", bd=0, font=FONT, highlightthickness=1,
                     highlightbackground=LINE, highlightcolor=CYAN)
        e.pack(side="left", fill="x", expand=True, padx=(6, 6), ipady=4)
        e.bind("<KeyRelease>", lambda ev: self.refresh())
        tk.Button(row, text=tr("清空"), command=lambda: (self.kw_var.set(""), self.refresh()),
                  bg=PANEL2, fg=FG, relief="flat", bd=0, font=FONT_S, cursor="hand2",
                  padx=10, pady=4, highlightthickness=0).pack(side="left")
        tk.Label(wrap, text=tr("搜文案里的任意几个字，或者账号昵称；双击一行直接打开文件"),
                 bg=PANEL, fg=MUTED, font=FONT_S, anchor="w").pack(fill="x", padx=12, pady=(4, 6))

        box = tk.Frame(wrap, bg=PANEL2, highlightthickness=1, highlightbackground=LINE)
        box.pack(fill="both", expand=True, padx=12)
        self.tree = ttk.Treeview(box, columns=[c[0] for c in self.COLS],
                                 show="headings", style="Work.Treeview",
                                 selectmode="extended")
        for key, title, w, anchor in self.COLS:
            self.tree.heading(key, text=tr(title), anchor=anchor)
            self.tree.column(key, width=w, anchor=anchor,
                             stretch=(key == "desc"))
        sb = ttk.Scrollbar(box, command=self.tree.yview, style="Dark.Vertical.TScrollbar")
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True, padx=(2, 0), pady=2)
        self.tree.bind("<Double-1>", lambda ev: self.open_file())

        bar = tk.Frame(wrap, bg=PANEL)
        bar.pack(fill="x", padx=12, pady=(8, 12))
        self._b(bar, tr("打开文件"), self.open_file, "primary").pack(side="left")
        self._b(bar, tr("打开所在目录"), self.open_dir, "normal").pack(side="left", padx=6)
        self._b(bar, tr("复制文案"), self.copy_desc, "normal").pack(side="left")
        self._b(bar, tr("导出 CSV"), self.export_csv, "normal").pack(side="left", padx=6)
        self._b(bar, tr("刷新"), self.refresh, "ghost").pack(side="right")

    def _b(self, parent, text, cmd, kind="normal"):
        bg = {"normal": BTN, "primary": CYAN, "ghost": PANEL2}[kind]
        fg = ON_ACCENT if kind == "primary" else FG
        return tk.Button(parent, text=text, command=cmd, bg=bg, fg=fg,
                         activebackground=bg, activeforeground=fg, relief="flat", bd=0,
                         font=FONT_B if kind == "primary" else FONT_S,
                         cursor="hand2", padx=12, pady=6, highlightthickness=0)

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        kw = self.kw_var.get().strip()
        rows = self.meta.rows(kw, limit=self.LIMIT)
        for aid, r in rows:
            self.tree.insert("", "end", iid=aid, values=(
                _ds(r.get("ct")),
                r.get("desc") or tr("（无文案）"),
                r.get("digg") or 0,
                r.get("cmt") or 0,
                tr("图文") if r.get("img") else tr("视频"),
                r.get("nick") or "—"))
        n, files = self.meta.totals()
        extra = tr("　（筛出 %d 条%s）") % (len(rows), tr("，只显示最近 %d 条") % self.LIMIT
                                     if len(rows) >= self.LIMIT else "") if kw else ""
        self.stat.configure(text=tr("共 %d 个作品 · %d 个文件%s") % (n, files, extra))

    def _sel(self):
        return (self.tree.selection() or [None])[0]

    def _path_of(self, aid):
        r = self.meta.get(aid) or {}
        return r.get("path") or ""

    def open_file(self):
        aid = self._sel()
        if not aid:
            return
        p = self._path_of(aid)
        if p and os.path.exists(p):
            try:
                os.startfile(p)
            except Exception as e:
                messagebox.showerror(tr("打不开"), str(e))
        else:
            messagebox.showinfo(tr("文件不在了"),
                                tr("这个文件可能被移动或删掉了。\n\n原路径：\n%s") % (p or tr("（没记录）")))

    def open_dir(self):
        aid = self._sel()
        if not aid:
            return
        p = self._path_of(aid)
        d = os.path.dirname(p) if p else ""
        if d and os.path.isdir(d):
            try:
                os.startfile(d)
            except Exception as e:
                messagebox.showerror(tr("打不开"), str(e))
        else:
            messagebox.showinfo(tr("目录不在"), tr("文件夹已经不存在了：\n%s") % (d or tr("（没记录）")))

    def copy_desc(self):
        aid = self._sel()
        if not aid:
            return
        r = self.meta.get(aid) or {}
        txt = r.get("desc") or ""
        if not txt:
            messagebox.showinfo(tr("没有文案"), tr("这条作品没有文案。"))
            return
        self.clipboard_clear()
        self.clipboard_append(txt)
        self.app.log(tr("已复制文案：%s") % (txt[:40] + ("…" if len(txt) > 40 else "")))

    def export_csv(self):
        n, _f = self.meta.totals()
        if not n:
            messagebox.showinfo(tr("还没有记录"), tr("还没下载过任何作品。"))
            return
        p = filedialog.asksaveasfilename(
            title=tr("导出作品清单"), defaultextension=".csv",
            initialfile=tr("作品库清单.csv"), filetypes=[(tr("CSV 表格"), "*.csv")])
        if not p:
            return
        try:
            k = self.meta.export_csv(p, self.kw_var.get().strip())
            self.app.log(tr("已导出 %d 条作品记录 → %s") % (k, p))
            messagebox.showinfo(tr("导出好了"), tr("共 %d 条，存到：\n%s") % (k, p))
        except Exception as e:
            messagebox.showerror(tr("导出失败"), str(e))


class Bar(tk.Frame):
    """自绘进度条。ttk 的进度条在暗色主题下会露出白底，很扎眼"""

    def __init__(self, parent, width=240, height=14):
        super().__init__(parent, bg=PANEL2, width=width, height=height,
                         highlightthickness=1, highlightbackground=LINE)
        self.pack_propagate(False)
        self._fill = tk.Frame(self, bg=CYAN)
        self._fill.place(x=0, y=0, relheight=1.0, relwidth=0.0)

    def set(self, ratio):
        try:
            self._fill.place_configure(relwidth=max(0.0, min(1.0, float(ratio))))
        except Exception:
            pass


class AboutWindow(tk.Toplevel):
    """关于 —— 软件名、版本、仓库、许可，都摆在这儿"""

    W = 620

    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.title(tr("关于 %s") % APP_TITLE)
        self.configure(bg=BG)
        self.resizable(False, False)
        self.transient(app.root)
        self._upd = tk.StringVar()
        self._new_tag = ""

        pad = tk.Frame(self, bg=BG)
        pad.pack(fill="both", expand=True, padx=22, pady=18)
        wrap = self.W - 44

        head = tk.Frame(pad, bg=BG)
        head.pack(fill="x")
        tk.Label(head, text=APP_TITLE, bg=BG, fg=CYAN,
                 font=("Microsoft YaHei UI", 22, "bold")).pack(side="left")
        tk.Label(head, text="v%s" % VERSION, bg=BG, fg=MUTED,
                 font=FONT).pack(side="left", padx=(10, 0), pady=(10, 0))

        tk.Label(pad, text=tr("把账号里的公开作品，按日期存到本地。"),
                 bg=BG, fg=FG, font=FONT, anchor="w").pack(fill="x", pady=(6, 0))

        row = tk.Frame(pad, bg=BG)
        row.pack(fill="x", pady=(16, 0))
        app._btn(row, tr("打开 GitHub 仓库"), lambda: app._open_url(REPO_URL),
                 "primary").pack(side="left")
        app._btn(row, tr("检查更新"), self._check, "normal").pack(side="left", padx=8)
        self._btn_up = app._btn(row, tr("升级"), self._upgrade, "ghost")
        self._btn_up.pack(side="left")
        self._btn_up.configure(state="disabled", disabledforeground=DISABLED)
        app._btn(row, tr("打开兰兰软件集"), lambda: app._open_url(SITE_URL),
                 "normal").pack(side="left", padx=(8, 0))

        tk.Label(pad, textvariable=self._upd, bg=BG, fg=ORANGE, font=FONT_S,
                 anchor="w").pack(fill="x", pady=(8, 0))

        # 地址留成可选中的中等宽文本，方便复制
        e = tk.Entry(pad, bg=PANEL2, fg=FG, relief="flat", bd=0, font=MONO,
                     highlightthickness=1, highlightbackground=LINE,
                     readonlybackground=PANEL2, insertbackground=CYAN)
        e.insert(0, REPO_URL)
        e.configure(state="readonly")
        e.pack(fill="x", ipady=5, pady=(10, 0))

        tk.Frame(pad, bg=LINE, height=1).pack(fill="x", pady=(16, 12))

        def para(text, fg=MUTED, font=FONT, gap=(0, 0)):
            tk.Label(pad, text=text, bg=BG, fg=fg, font=font, anchor="w",
                     justify="left", wraplength=wrap).pack(fill="x", pady=gap)

        para(tr("把 Douyin 账号主页上公开可见的作品（视频、图文）存到你自己电脑里，"
             "按日期归档，下过的自动跳过，多账号排队，没下全的会自己补一遍。"), gap=(0, 8))
        para(tr("平时不联网。只有你点「检查更新」时，程序才发一次 GET 到 "
             "api.github.com，不带标识、不传任何内容。"), gap=(0, 8))
        para(tr("采集时用的是系统自带的 Edge，登录状态只存在本机这个目录里。"),
             gap=(0, 16))

        para(tr("许可"), fg=FG, font=FONT_B, gap=(0, 8))
        para(tr("本软件以 MIT 许可发布。欢迎任何人 fork、修改、再分发——包括做成"
             "你自己的版本，都不用事先告知作者。官方构建只在本仓库的 Releases "
             "发布；其它账号下的同名项目由各自的作者维护，版本号与构建也由他们决定。"),
             gap=(0, 10))
        para(tr("Copyright (c) 2026 永远的兰兰 (Lanlan Eternal)"), fg=FG, gap=(0, 10))
        para(tr("许可要求就两条，两样都在这份包里：上面那行版权署名，和 MIT 许可"
             "全文（LICENSE 文件）。"), gap=(0, 18))
        para(tr("© 永远的兰兰 · Lanlan Eternal"), fg=FG, font=FONT_B)

        def _c():
            self.destroy()
        app._btn(pad, tr("关闭"), _c, "ghost").pack(anchor="e", pady=(22, 2))

        # 挂在主窗右侧偏上，别压住主窗
        self.update_idletasks()
        self._center()

    def _center(self):
        """放在主窗中间偏上，别跑到屏幕角落"""
        try:
            pw = self.app.root
            px, py = pw.winfo_rootx(), pw.winfo_rooty()
            pwid, phei = pw.winfo_width(), pw.winfo_height()
            w, h = self.winfo_width(), self.winfo_height()
            x = max(10, px + (pwid - w) // 2)
            y = max(10, py + (phei - h) // 3)
            self.geometry("+%d+%d" % (x, y))
        except Exception:
            pass

    def _check(self):
        self._upd.set(tr("正在查…"))
        self._btn_up.configure(state="disabled")
        self._btn_up.configure(text=tr("升级"))
        self.app.check_update(self._upd.set, self._found_new)

    def _found_new(self, tag):
        """查到更高的版本，才把升级按钮点亮"""
        self._new_tag = tag
        self._btn_up.configure(state="normal", text=tr("升级到 %s") % tag)

    def _upgrade(self):
        self.app._open_url(RELEASES_URL)


class DisclaimerWindow(tk.Toplevel):
    """免责声明 —— 说清楚这软件能做什么、不能拿它做什么"""

    W = 600

    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.title(tr("免责声明"))
        self.configure(bg=BG)
        self.resizable(False, False)
        self.transient(app.root)

        pad = tk.Frame(self, bg=BG)
        pad.pack(fill="both", expand=True, padx=22, pady=18)
        wrap = self.W - 44

        tk.Label(pad, text=tr("免责声明"), bg=BG, fg=CYAN, font=FONT_T,
                 anchor="w").pack(fill="x")
        tk.Frame(pad, bg=LINE, height=1).pack(fill="x", pady=(10, 12))

        items = [
            (tr("做什么"), tr("把你在浏览器里本来就能看到的公开作品，在你自己的电脑上存一份。")),
            (tr("只备份你有权保存的内容"), tr("转载、二次发布、商用，请自己先取得授权。")),
            (tr("不碰平台"), tr("不破解、不绕过登录、不改动平台上的任何数据；用的是你自己扫码的登录状态。")),
            (tr("下载节奏自己节制"), tr("别让平台和作者的服务器多扛额外的压力。")),
            (tr("按原样提供"), tr("软件以 MIT 许可发布，不附带任何形式的担保；使用中产生的后果由使用者承担。")),
        ]
        for head, body in items:
            tk.Label(pad, text=head, bg=BG, fg=FG, font=FONT_B, anchor="w",
                     justify="left", wraplength=wrap).pack(fill="x", pady=(0, 2))
            tk.Label(pad, text=body, bg=BG, fg=MUTED, font=FONT, anchor="w",
                     justify="left", wraplength=wrap).pack(fill="x", pady=(0, 10))

        tk.Frame(pad, bg=LINE, height=1).pack(fill="x", pady=(2, 12))
        tk.Label(pad, text=tr("官方构建只在本仓库的 Releases 发布。"), bg=BG, fg=MUTED,
                 font=FONT_S, anchor="w").pack(fill="x", pady=(0, 6))
        tk.Label(pad, text=tr("© 永远的兰兰 · Lanlan Eternal"), bg=BG, fg=FG,
                 font=FONT_B, anchor="w").pack(fill="x")

        app._btn(pad, tr("关闭"), self.destroy, "ghost").pack(anchor="e", pady=(18, 2))

        self.update_idletasks()
        try:
            pw = app.root
            self.geometry("+%d+%d" % (
                max(10, pw.winfo_rootx() + (pw.winfo_width() - self.winfo_width()) // 2),
                max(10, pw.winfo_rooty() + (pw.winfo_height() - self.winfo_height()) // 3)))
        except Exception:
            pass


class App:
    def __init__(self, root):
        self.root = root
        self.q = queue.Queue()
        self.store = Store()
        self.vault = Vault()
        self.meta = Meta()
        self.failq = FailQueue()
        self.browser = None
        self.cdp = None
        self.collector = None
        self.downloader = None

        self.items = {}
        self.secuid = ""
        self.nick = ""
        self.accounts = []
        self.collecting = False
        self.downloading = False
        self.busy = False
        self.stop_flag = False
        # 上次没下完的，从磁盘捞回来，按钮上直接显示还剩几个
        self.pending_failed = self.failq.jobs()
        self._clip_last = ""                   # 剪贴板里已经提示过的内容，别反复弹
        self._search_lock = threading.Lock()   # search_users 会清 handler，不能并发跑
        self.download_dir = default_download_dir()
        self._cur_base = ""                    # 当前账号的落地目录，写账号库用

        root.title("%s v%s" % (APP_TITLE, VERSION))
        root.configure(bg=BG)
        # 高度按屏幕算，别在小屏上把日志区挤没
        try:
            _sh = root.winfo_screenheight()
        except Exception:
            _sh = 900
        _h = max(650, min(880, _sh - 120))
        root.geometry("900x%d" % _h)
        root.minsize(820, 640)
        self._set_icon()
        self._build_menu()

        self._build()
        self._seed_vault()
        self._load_accounts()
        self.refresh_accounts()
        self.pump()
        self._watch_clip()
        root.protocol("WM_DELETE_WINDOW", self.on_close)

    # ================= 界面 =================
    def _set_icon(self):
        try:
            ico = os.path.join(app_dir(), "app.ico")
            if getattr(sys, "frozen", False):
                ico = os.path.join(sys._MEIPASS, "app.ico")
            if os.path.exists(ico):
                self.root.iconbitmap(ico)
        except Exception:
            pass

    def _btn(self, parent, text, cmd, kind="normal", width=None):
        bg = {"normal": BTN, "primary": CYAN, "go": RED, "ghost": PANEL2}[kind]
        fg = ON_ACCENT if kind == "primary" else ("#ffffff" if kind == "go" else FG)
        b = tk.Button(parent, text=text, command=cmd, bg=bg, fg=fg,
                      activebackground=bg, activeforeground=fg,
                      relief="flat", bd=0, font=FONT_B if kind != "ghost" else FONT_S,
                      cursor="hand2", padx=14, pady=7, highlightthickness=0)
        if width:
            b.configure(width=width)
        return b

    def _pill(self, parent, text, cmd):
        """顶栏上的小胶囊开关（语言 / 主题），比菜单里的单选更显眼"""
        return tk.Button(parent, text=text, command=cmd, bg=PANEL, fg=FG,
                         activebackground=PANEL2, activeforeground=CYAN,
                         relief="flat", bd=0, font=FONT_S, cursor="hand2",
                         padx=11, pady=4, highlightthickness=1,
                         highlightbackground=LINE, highlightcolor=LINE)

    def _entry(self, parent, var, width=None, show=None):
        e = tk.Entry(parent, textvariable=var, bg=PANEL2, fg=FG, insertbackground=CYAN,
                     relief="flat", bd=0, font=FONT, highlightthickness=1,
                     highlightbackground=LINE, highlightcolor=CYAN)
        if width:
            e.configure(width=width)
        return e

    def _label(self, parent, text, fg=FG, font=FONT, **kw):
        return tk.Label(parent, text=text, bg=kw.pop("bg", BG), fg=fg, font=font, **kw)

    def _card(self, parent, title):
        outer = tk.Frame(parent, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        head = tk.Frame(outer, bg=PANEL)
        head.pack(fill="x", padx=14, pady=(10, 4))
        tk.Label(head, text=title, bg=PANEL, fg=CYAN, font=FONT_B).pack(side="left")
        body = tk.Frame(outer, bg=PANEL)
        body.pack(fill="both", expand=True, padx=14, pady=(0, 12))
        return outer, body, head

    def _build_menu(self):
        """菜单栏：文件 / 显示 / 帮助，四项功能都从这儿能点到"""
        m = tk.Menu(self.root)

        fm = tk.Menu(m, tearoff=0)
        fm.add_command(label=tr("打开下载目录"), command=self._open_download_dir)
        fm.add_separator()
        fm.add_command(label=tr("退出"), command=self.on_close)
        m.add_cascade(label=tr("文件"), menu=fm)

        vm = tk.Menu(m, tearoff=0)
        self._theme_var = tk.StringVar(value=THEME)
        vm.add_radiobutton(label=tr("深色模式"), variable=self._theme_var, value="dark",
                           command=lambda: self.switch_theme("dark"))
        vm.add_radiobutton(label=tr("浅色模式"), variable=self._theme_var, value="light",
                           command=lambda: self.switch_theme("light"))
        vm.add_separator()
        self._lang_var = tk.StringVar(value=get_lang())
        vm.add_radiobutton(label="中文", variable=self._lang_var, value="zh",
                           command=lambda: self.switch_lang("zh"))
        vm.add_radiobutton(label="English", variable=self._lang_var, value="en",
                           command=lambda: self.switch_lang("en"))
        m.add_cascade(label=tr("显示"), menu=vm)

        hm = tk.Menu(m, tearoff=0)
        hm.add_command(label=tr("使用说明"), command=self.show_help)
        hm.add_command(label=tr("免责声明"), command=self.open_disclaimer)
        hm.add_separator()
        hm.add_command(label=tr("检查更新"), command=self._menu_check_update)
        hm.add_command(label=tr("关于"), command=self.open_about)
        m.add_cascade(label=tr("帮助"), menu=hm)

        self.root.config(menu=m)

    # ---------- 主题 / 语言 ----------
    def switch_theme(self, name):
        name = "light" if name == "light" else "dark"
        if name == THEME:
            return
        apply_theme(name)
        save_prefs(theme=name)
        self._rebuild_ui()

    def switch_lang(self, code):
        old = get_lang()
        new = set_lang(code)
        if new == old:
            return
        save_prefs(lang=new)
        self._rebuild_ui()

    def _rebuild_ui(self):
        """换主题 / 换语言后整体重画一遍；输入框、日志、状态、开着的子窗都留住"""
        keep = {}
        for k in ("url_var", "max_var", "want_var", "type_var", "skip_var", "month_var",
                  "from_var", "to_var", "dir_var", "pace_var"):
            v = getattr(self, k, None)
            try:
                keep[k] = v.get()
            except Exception:
                pass
        try:
            log_txt = self.log_text.get("1.0", "end").strip("\n")
        except Exception:
            log_txt = ""
        try:
            status = self.status_lbl.cget("text")
        except Exception:
            status = ""
        clip = ""
        try:
            if self.clip_bar.winfo_ismapped():
                clip = self.clip_bar.cget("text")
        except Exception:
            pass

        # 子窗还是旧配色，先记下哪些开着，重画完再按新配色开回来
        opened = []
        for attr in ("_vault_win", "_work_win", "_about_win", "_disc_win"):
            w = getattr(self, attr, None)
            try:
                if w is not None and w.winfo_exists():
                    opened.append(attr)
                    w.destroy()
            except Exception:
                pass
            setattr(self, attr, None)

        try:
            self.root.config(menu="")
        except Exception:
            pass
        for w in list(self.root.winfo_children()):
            try:
                w.destroy()
            except Exception:
                pass
        try:
            self.root.configure(bg=BG)
        except Exception:
            pass

        self._build_menu()
        self._build()
        for k, v in keep.items():
            try:
                getattr(self, k).set(v)
            except Exception:
                pass
        if log_txt:
            try:
                self.log_text.configure(state="normal")
                self.log_text.insert("1.0", log_txt + "\n")
                self.log_text.see("end")
                self.log_text.configure(state="disabled")
            except Exception:
                pass
        if status:
            try:
                self.status_lbl.configure(text=tr(status))
            except Exception:
                pass
        if clip:
            try:
                self.clip_bar.configure(text=clip)
                self.clip_bar.pack(fill="x", pady=(0, 6), before=self.acc_box)
            except Exception:
                pass
        try:
            self.refresh_accounts()
        except Exception:
            pass
        try:
            self.refresh_stat()
        except Exception:
            pass
        try:
            self._upd_retry_btn()
        except Exception:
            pass
        for attr in opened:
            fn = {"_vault_win": self.open_vault, "_work_win": self.open_works,
                  "_about_win": self.open_about, "_disc_win": self.open_disclaimer}.get(attr)
            try:
                if fn:
                    fn()
            except Exception:
                pass
        self.log(tr("界面已切换：%s / %s") % (tr("深色模式") if THEME == "dark" else tr("浅色模式"),
                                         "English" if get_lang() == "en" else "中文"))

    def _open_download_dir(self):
        try:
            os.makedirs(self.download_dir, exist_ok=True)
            os.startfile(self.download_dir)
        except Exception as e:
            self.log(tr("打不开下载目录：%s") % e)

    def _menu_check_update(self):
        self.check_update(lambda t: messagebox.showinfo(tr("检查更新"), t, parent=self.root))

    def _build(self):
        root = self.root

        # 进度条用深色，别在暗色界面上戳一条白杠
        try:
            st = ttk.Style()
            try:
                st.theme_use("default")
            except Exception:
                pass
            st.configure("Dl.Horizontal.TProgressbar", background=CYAN, troughcolor=PANEL2,
                         bordercolor=LINE, lightcolor=CYAN, darkcolor=CYAN, thickness=14)
            # tk 原生 Scrollbar 在 Windows 上忽略背景色，会戳出白条，改用 ttk 自定义
            st.configure("Dark.Vertical.TScrollbar", background=SB, troughcolor=PANEL2,
                         bordercolor=PANEL2, arrowcolor=SB_ARROW, darkcolor=SB,
                         lightcolor=SB, gripcount=0, arrowsize=12, width=10)
            st.map("Dark.Vertical.TScrollbar",
                   background=[("active", SB_ACT), ("pressed", CYAN)])
        except Exception:
            pass

        # ---------- 顶栏：品牌名 + 语言/主题开关 ----------
        # 开关直接摆在标题栏上：不进菜单也能看见，看不懂中文菜单的人也能切
        top = tk.Frame(root, bg=BG)
        top.pack(fill="x", padx=16, pady=(12, 0))
        tk.Label(top, text="Heronry", bg=BG, fg=CYAN, font=FONT_T).pack(side="left")
        tk.Label(top, text=tr("短视频 · 音频备份"), bg=BG, fg=FG,
                 font=FONT_T).pack(side="left", padx=(8, 0))

        # 按钮上写的是"点一下会变成什么"，不是"现在是什么"。
        # 语言：中文界面显示 EN，英文界面显示 中文
        self._pill(top, "EN" if get_lang() == "zh" else "中文",
                   lambda: self.switch_lang("en" if get_lang() == "zh" else "zh")
                   ).pack(side="right")
        # 主题：深色界面显示「浅色」，浅色界面显示「深色」
        self._pill(top, tr("浅色") if THEME == "dark" else tr("深色"),
                   lambda: self.switch_theme("light" if THEME == "dark" else "dark")
                   ).pack(side="right", padx=(0, 6))

        # 第二行：功能条
        bar = tk.Frame(root, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        bar.pack(fill="x", padx=16, pady=(9, 9))
        tk.Label(bar, text=tr("本地运行 · 仅「检查更新」时联网一次"), bg=PANEL, fg=MUTED,
                 font=FONT_S).pack(side="left", padx=12, pady=8)
        self._btn(bar, tr("关于"), self.open_about, "ghost").pack(side="right", padx=(0, 8), pady=5)
        self._btn(bar, tr("免责"), self.open_disclaimer, "ghost").pack(side="right", padx=(0, 6), pady=5)
        self._btn(bar, tr("使用说明"), self.show_help, "ghost").pack(side="right", padx=(0, 6), pady=5)
        self._btn(bar, tr("作品库"), self.open_works, "normal").pack(side="right", padx=(0, 6), pady=5)
        self._btn(bar, tr("账号库"), self.open_vault, "primary").pack(side="right", padx=(0, 8), pady=5)

        # ---------- ① 账号列表 ----------
        card1, body1, head1 = self._card(root, tr("① 添加要备份的账号（可以加多个）"))
        card1.pack(fill="x", padx=16, pady=(4, 8))
        self.status_lbl = tk.Label(head1, text=tr("● 未连接"), bg=PANEL, fg=MUTED, font=FONT_S)
        self.status_lbl.pack(side="right")

        row = tk.Frame(body1, bg=PANEL)
        row.pack(fill="x")
        self.url_var = tk.StringVar()
        e = self._entry(row, self.url_var)
        e.pack(side="left", fill="x", expand=True, ipady=5)
        e.bind("<Return>", lambda ev: self.add_account())
        self.btn_add = self._btn(row, tr("添加"), self.add_account, "primary")
        self.btn_add.pack(side="left", padx=(8, 0))

        tk.Label(body1, text=tr("粘主页链接 / 分享文案，或直接打 Douyin 号、昵称（如 91718726759）"),
                 bg=PANEL, fg=MUTED, font=FONT_S, anchor="w").pack(fill="x", pady=(4, 2))
        tk.Label(body1, text=tr("多个账号可以用逗号或换行隔开，一次全加进来"),
                 bg=PANEL, fg=DIM, font=FONT_S, anchor="w").pack(fill="x", pady=(0, 5))

        # 剪贴板里发现 Douyin 链接时，这里冒出一条可点的提示（不弹窗、不抢焦点）
        self.clip_bar = tk.Label(body1, text="", bg=PANEL2, fg=CYAN, font=FONT_S,
                                 anchor="w", cursor="hand2", padx=9, pady=5,
                                 highlightthickness=1, highlightbackground=LINE)
        self.clip_bar.bind("<Button-1>", lambda ev: self._use_clip())
        self.clip_bar.bind("<Enter>", lambda ev: self.clip_bar.configure(fg=HOVER))
        self.clip_bar.bind("<Leave>", lambda ev: self.clip_bar.configure(fg=CYAN))

        lw = tk.Frame(body1, bg=PANEL2, highlightthickness=1, highlightbackground=LINE)
        lw.pack(fill="x")
        self.acc_box = lw
        self.acc_list = tk.Listbox(lw, bg=PANEL2, fg=FG, selectbackground=CYAN,
                                   selectforeground=ON_ACCENT, font=FONT_S, height=4,
                                   bd=0, highlightthickness=0, activestyle="none",
                                   selectmode="extended")
        absb = ttk.Scrollbar(lw, command=self.acc_list.yview, style="Dark.Vertical.TScrollbar")
        self.acc_list.configure(yscrollcommand=absb.set)
        absb.pack(side="right", fill="y")
        self.acc_list.pack(side="left", fill="both", expand=True, padx=4, pady=4)

        row2 = tk.Frame(body1, bg=PANEL)
        row2.pack(fill="x", pady=(8, 0))
        self.btn_import = self._btn(row2, tr("从文本导入"), self.import_list, "primary")
        self.btn_import.pack(side="left")
        self._btn(row2, tr("删除选中"), self.remove_account, "ghost").pack(side="left", padx=(6, 0))
        self._btn(row2, tr("清空列表"), self.clear_accounts, "ghost").pack(side="left", padx=6)
        self.acc_cnt = tk.Label(row2, text=tr("共 0 个"), bg=PANEL, fg=MUTED, font=FONT_S)
        self.acc_cnt.pack(side="right")
        self._btn(row2, tr("导出清单"), self.export_list, "ghost").pack(side="right", padx=(0, 10))

        row3 = tk.Frame(body1, bg=PANEL)
        row3.pack(fill="x", pady=(8, 0))
        tk.Label(row3, text=tr("每个号最多抓"), bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left")
        self.max_var = tk.StringVar(value="0")
        me = self._entry(row3, self.max_var, width=7)
        me.pack(side="left", padx=4, ipady=3)
        tk.Label(row3, text=tr("条（0 = 全部）"), bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left")

        tk.Label(row3, text=tr("　抓取"), bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left")
        self.want_var = tk.StringVar(value="post")
        for val, txt in (("post", tr("该作者的作品")), ("favorite", tr("他的点赞"))):
            tk.Radiobutton(row3, text=txt, variable=self.want_var, value=val,
                           bg=PANEL, fg=FG, selectcolor=PANEL2, activebackground=PANEL,
                           activeforeground=CYAN, font=FONT_S, bd=0,
                           highlightthickness=0).pack(side="left")

        self.mix_lbl = tk.Label(row3, text=tr("视频 — / 图文 —"),
                                bg=PANEL, fg=MUTED, font=FONT_S, anchor="e")
        self.mix_lbl.pack(side="right")

        # ---------- ② 下载 ----------
        card2, body2, head2 = self._card(root, tr("② 下载设置"))
        card2.pack(fill="x", padx=16, pady=(0, 8))
        self.done_lbl = tk.Label(head2, text=tr("本地已记录 0 条"), bg=PANEL, fg=MUTED, font=FONT_S)
        self.done_lbl.pack(side="right")

        r = tk.Frame(body2, bg=PANEL)
        r.pack(fill="x")
        tk.Label(r, text=tr("日期"), bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left")
        self.from_var = tk.StringVar()
        self.to_var = tk.StringVar()
        self._entry(r, self.from_var, width=12).pack(side="left", padx=(6, 0), ipady=3)
        tk.Label(r, text="→", bg=PANEL, fg=MUTED).pack(side="left", padx=4)
        self._entry(r, self.to_var, width=12).pack(side="left", ipady=3)
        self._btn(r, tr("全部"), self.fill_all_dates, "ghost").pack(side="left", padx=6)
        tk.Label(r, text=tr("格式 YYYY-MM-DD，留空表示不限"), bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left", padx=6)

        r2 = tk.Frame(body2, bg=PANEL)
        r2.pack(fill="x", pady=(8, 0))
        tk.Label(r2, text=tr("类型"), bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left")
        self.type_var = tk.StringVar(value="all")
        for val, txt in (("all", tr("视频 + 图文")), ("video", tr("只要视频")), ("image", tr("只要图文"))):
            tk.Radiobutton(r2, text=txt, variable=self.type_var, value=val,
                           bg=PANEL, fg=FG, selectcolor=PANEL2, activebackground=PANEL,
                           activeforeground=CYAN, font=FONT_S, bd=0,
                           highlightthickness=0).pack(side="left", padx=(6, 0))
        self.skip_var = tk.BooleanVar(value=True)
        tk.Checkbutton(r2, text=tr("跳过已下载过的"), variable=self.skip_var,
                       bg=PANEL, fg=FG, selectcolor=PANEL2, activebackground=PANEL,
                       activeforeground=CYAN, font=FONT_S, bd=0,
                       highlightthickness=0).pack(side="right")
        self.month_var = tk.BooleanVar(value=True)
        tk.Checkbutton(r2, text=tr("按月分文件夹"), variable=self.month_var,
                       bg=PANEL, fg=FG, selectcolor=PANEL2, activebackground=PANEL,
                       activeforeground=CYAN, font=FONT_S, bd=0,
                       highlightthickness=0).pack(side="right", padx=(0, 10))

        r3 = tk.Frame(body2, bg=PANEL)
        r3.pack(fill="x", pady=(8, 0))
        tk.Label(r3, text=tr("保存到"), bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left")
        self.dir_var = tk.StringVar(value=self.download_dir)
        self._entry(r3, self.dir_var).pack(side="left", fill="x", expand=True, padx=6, ipady=3)
        self._btn(r3, tr("更改"), self.pick_dir, "ghost").pack(side="left")

        r3b = tk.Frame(body2, bg=PANEL)
        r3b.pack(fill="x", pady=(8, 0))
        tk.Label(r3b, text=tr("下载节奏"), bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left")
        self.pace_var = tk.StringVar(value="standard")
        for val, txt in (("slow", tr("保守（一个一个来）")), ("standard", tr("标准（推荐）")), ("fast", tr("快速"))):
            tk.Radiobutton(r3b, text=txt, variable=self.pace_var, value=val,
                           bg=PANEL, fg=FG, selectcolor=PANEL2, activebackground=PANEL,
                           activeforeground=CYAN, font=FONT_S, bd=0,
                           highlightthickness=0).pack(side="left", padx=(6, 0))
        tk.Label(r3b, text=tr("慢一点不容易被限速"), bg=PANEL, fg=MUTED, font=FONT_S).pack(side="right")

        r4 = tk.Frame(body2, bg=PANEL)
        r4.pack(fill="x", pady=(10, 0))
        self.btn_go = self._btn(r4, tr("全部采集并下载"), self.start_batch, "go")
        self.btn_go.pack(side="left")
        self.btn_stop = self._btn(r4, tr("停止"), self.stop_collect, "ghost")
        self.btn_stop.pack(side="left", padx=6)
        self.btn_stop.configure(state="disabled")
        _nf = len(self.pending_failed)
        self.btn_retry = self._btn(r4, (tr("重试失败项(%d)") % _nf) if _nf else tr("重试失败项"),
                                   self.retry_failed, "ghost")
        self.btn_retry.pack(side="left")
        self.btn_retry.configure(state=("normal" if _nf else "disabled"))
        self.prog = Bar(r4, width=240, height=14)
        self.prog.pack(side="left", padx=10)
        self.prog_lbl = tk.Label(r4, text="", bg=PANEL, fg=MUTED, font=FONT_S)
        self.prog_lbl.pack(side="left")

        # ---------- 日志 ----------
        card3, body3, head3 = self._card(root, tr("运行日志"))
        card3.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        self._btn(head3, tr("打开下载目录"), self.open_dir, "ghost").pack(side="right")

        wrap = tk.Frame(body3, bg=PANEL2)
        wrap.pack(fill="both", expand=True)
        self.log_text = tk.Text(wrap, bg=PANEL2, fg=LOGFG, insertbackground=FG,
                                relief="flat", bd=0, font=MONO, height=8, wrap="word",
                                state="disabled", padx=8, pady=6)
        sb = ttk.Scrollbar(wrap, command=self.log_text.yview, style="Dark.Vertical.TScrollbar")
        self.log_text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.log_text.pack(side="left", fill="both", expand=True)

    # ================= 工具 =================
    def ui(self, fn):
        self.q.put(fn)

    def pump(self):
        try:
            while True:
                fn = self.q.get_nowait()
                try:
                    fn()
                except Exception as e:
                    print("ui err", e)
        except queue.Empty:
            pass
        self.root.after(120, self.pump)

    def log(self, msg):
        try:
            p = os.path.join(app_dir(), "run.log")
            if os.path.exists(p) and os.path.getsize(p) > 2 * 1024 * 1024:
                os.remove(p)
            with open(p, "a", encoding="utf-8") as f:
                f.write("[%s] %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg))
        except Exception:
            pass

        def _do():
            self.log_text.configure(state="normal")
            ts = time.strftime("%H:%M:%S")
            self.log_text.insert("end", "[%s] %s\n" % (ts, msg))
            self.log_text.see("end")
            self.log_text.configure(state="disabled")
        self.ui(_do)

    def set_status(self, text, color=MUTED, running=False):
        self.status_lbl.configure(text=("◉ " if running else "● ") + text, fg=color)

    def refresh_stat(self):
        n = len(self.items)
        v = sum(1 for it in self.items.values() if not it.get("imgs"))
        im = n - v
        cts = [it["ct"] for it in self.items.values() if it.get("ct")]
        rng = ""
        if cts:
            rng = " · %s~%s" % (time.strftime("%Y-%m-%d", time.localtime(min(cts))),
                                time.strftime("%Y-%m-%d", time.localtime(max(cts))))
        self.mix_lbl.configure(text=tr("本次采集 %d 条　视频 %d ／ 图文 %d%s") % (n, v, im, rng))
        if self.secuid:
            done = self.store.count(self.secuid, list(self.items.keys())) if n else self.store.count(self.secuid)
            self.done_lbl.configure(text=tr("该号本地已记录 %d 条") % done)

    # ================= 账号列表 =================
    # ---------- 从文本 / Markdown 导入 ----------
    def import_list(self):
        if self.busy:
            messagebox.showinfo(tr("稍等一下"), tr("正在批量采集 / 下载中，等这一轮跑完再导入。"))
            return
        p = filedialog.askopenfilename(
            title=tr("选择账号清单（记事本 / Markdown / CSV 都行）"),
            filetypes=[(tr("文本文件"), "*.txt *.md *.markdown *.csv *.log"),
                       (tr("所有文件"), "*.*")])
        if not p:
            return
        try:
            from engine.importlist import parse_file
            entries, stat = parse_file(p)
        except Exception as e:
            messagebox.showerror(tr("读不了这个文件"), "%s\n\n%s" % (p, e))
            return
        if not entries:
            messagebox.showinfo(
                tr("没找到账号"),
                tr("这个文件里没解析出账号。\n\n"
                "每行写一个就行，下面几种都认：\n"
                "  91718726759\n"
                "  小姐姐A：44556603912\n"
                "  郭老师\n"
                "  https://www.douyin.com/user/MS4w...\n"
                "  - **[小美](链接)**  88776655443"))
            return

        # 和已经在列表里的比对，别重复加
        have_uid = set(a.get("uid") for a in self.accounts if a.get("uid"))
        have_uniq = set((a.get("uniq") or "").lower() for a in self.accounts if a.get("uniq"))
        have_src = set(a.get("src") for a in self.accounts if a.get("src"))
        todo, dup = [], 0
        for e in entries:
            k, v = e["kind"], e["value"]
            if k == "uid" and v in have_uid:
                dup += 1
                continue
            if k == "uniq" and v.lower() in have_uniq:
                dup += 1
                continue
            if k == "url" and v in have_src:
                dup += 1
                continue
            todo.append(e)

        if not todo:
            messagebox.showinfo(tr("都是重复的"),
                                tr("文件里 %d 个账号，列表里全都有了。") % len(entries))
            return

        # 带主页链接的不用联网，信息是确定的
        rows = []
        for e in todo:
            if e["kind"] not in ("uid", "url"):
                continue
            rows.append({"sel": True,
                         "nick": e.get("label") or "",
                         "uniq": "",
                         "uid": e["value"] if e["kind"] == "uid" else "",
                         "src": "" if e["kind"] == "uid" else e["value"],
                         "kw": e["value"],
                         "note": tr("来自链接")})

        need = [e for e in todo if e["kind"] in ("uniq", "nick")]

        # 浏览器没起就别为"搜名字"去等——实测冷启动要 30~60 秒，导入不该卡这儿。
        # 先瞬间导进列表，名字交给后台慢慢补。
        ready = bool(self.cdp and self.browser and self.browser.alive())
        if not ready:
            for e in need:
                rows.append({"sel": True, "nick": e.get("label") or "", "uniq": "",
                             "uid": "", "src": "", "kw": e["value"], "note": tr("待识别")})
            self._commit_rows(rows)
            n_unknown = sum(1 for r in rows if not r.get("uid"))
            if n_unknown:
                messagebox.showinfo(
                    tr("已导入"),
                    tr("全部 %d 个都加进列表了。\n\n"
                    "其中 %d 个只写了 Douyin 号 / 昵称，现在显示「待识别」，"
                    "程序正在后台起浏览器把名字认出来，认一个填一个，列表会自己刷新。\n\n"
                    "认错的可以点一下那行，再按「删除选中」。")
                    % (len(rows), n_unknown))
                threading.Thread(target=self._resolve_unknown, daemon=True).start()
            return

        if not need:
            self._review(rows, p)
            return

        est = max(3, int(len(need) * 3.6))
        ok_go = messagebox.askyesno(
            tr("要不要先认一下名字"),
            tr("从文件里认出 %d 个账号，%s\n\n"
            "· 带主页链接的 %d 个：信息是确定的，不用搜\n"
            "· 只有 Douyin 号或昵称的 %d 个：搜一下就知道是谁，大概 %d 秒\n\n"
            "现在搜吗？\n"
            "点「否」就直接导入，名字等采集时再自动识别。")
            % (len(entries),
               (tr("其中 %d 个和列表里重复，已跳过。") % dup) if dup else "",
               len(rows), len(need), est))
        if not ok_go:
            for e in need:
                rows.append({"sel": True, "nick": e.get("label") or "", "uniq": "",
                             "uid": "", "src": "", "kw": e["value"], "note": tr("待识别")})
            self._review(rows, p)
            return

        self.btn_add.configure(state="disabled")
        self.btn_import.configure(state="disabled")
        self.set_status(tr("正在搜索 %d 个账号…") % len(need), ORANGE, True)
        self.log("")
        self.log(tr("==== 从文件导入：%s（%d 个待识别）====") % (os.path.basename(p), len(need)))
        threading.Thread(target=self._import_thread, args=(need, rows, p),
                         daemon=True).start()

    def _import_thread(self, need, rows, path):
        try:
            if not self._ensure_browser():
                for e in need:
                    rows.append({"sel": True, "nick": e.get("label") or "", "uniq": "",
                                 "uid": "", "src": "", "kw": e["value"], "note": tr("未识别")})
                self.log(tr("浏览器没起来，先全按原样导入"))
                return
            from engine.search import search_users
            total = len(need)
            for i, e in enumerate(need, 1):
                if self.stop_flag:
                    self.log(tr("已停止，剩下的不再搜"))
                    break
                kw = e["value"]
                self.ui(lambda i=i, t=total, kw=kw: self.set_status(
                    tr("搜索中 %d/%d · %s") % (i, t, kw), CYAN, True))
                self.log(tr("[%d/%d] 搜「%s」…") % (i, total, kw))
                try:
                    with self._search_lock:
                        users = search_users(self.cdp, kw, log=lambda m: None)
                except Exception as ex:
                    self.log(tr("   搜索出错：%s") % ex)
                    users = []
                pick = self._best_match(users, e)
                if pick:
                    rows.append({"sel": True,
                                 "nick": pick.get("nick") or "",
                                 "uniq": pick.get("uniq") or "",
                                 "uid": pick.get("uid") or "",
                                 "src": "", "kw": kw, "note": tr("搜到的")})
                    self.log("   ✓ %s%s" % (pick.get("nick") or "",
                                            ("（%s）" % pick["uniq"]) if pick.get("uniq") else ""))
                else:
                    n = len(users or [])
                    rows.append({"sel": False, "nick": "", "uniq": "", "uid": "",
                                 "src": "", "kw": kw,
                                 "note": (tr("搜到 %d 个同名") % n) if n else tr("搜不到")})
                    self.log(tr("   ✗ 没确定是哪一个（搜到 %d 个）") % n)
        except Exception as e:
            self.log(tr("导入过程出错：%s") % e)
        finally:
            self.ui(lambda: self._review(rows, path))

    def _commit_rows(self, rows):
        for r in rows:
            self._add_account({"nick": r.get("nick") or "", "uid": r.get("uid") or "",
                               "uniq": r.get("uniq") or "", "src": r.get("src") or "",
                               "kw": r.get("kw") or ""})
        self.refresh_accounts()
        self._save_accounts()

    def _resolve_unknown(self):
        """后台把列表里「待识别」的账号补上真名（起浏览器慢，所以放在后台）"""
        todo = [a for a in self.accounts
                if not a.get("uid") and (a.get("kw") or a.get("uniq"))]
        if not todo:
            return
        if not self._ensure_browser():
            self.log(tr("浏览器没起来，名字暂时不认了；采集时会再试"))
            return
        from engine.search import search_users
        n = len(todo)
        self.log(tr("开始认名字：%d 个待识别") % n)
        got = 0
        for i, acc in enumerate(todo, 1):
            if self.busy:
                self.log(tr("已经开始采集了，剩下的名字交给采集流程处理"))
                break
            kw = acc.get("kw") or acc.get("uniq") or ""
            if not kw:
                continue
            self.ui(lambda i=i, kw=kw: self.set_status(
                tr("认名字 %d/%d · %s") % (i, n, kw), CYAN, True))
            try:
                with self._search_lock:
                    users = search_users(self.cdp, kw, log=lambda m: None)
            except Exception as ex:
                self.log(tr("  搜「%s」出错：%s") % (kw, ex))
                continue
            pick = self._best_match(users, {"value": kw,
                                            "label": acc.get("nick") or ""})
            if not pick:
                self.log(tr("  ✗「%s」没确定是哪个（搜到 %d 个同名）")
                         % (kw, len(users or [])))
                continue
            acc["uid"] = pick.get("uid") or ""
            acc["uniq"] = pick.get("uniq") or acc.get("uniq") or ""
            acc["nick"] = pick.get("nick") or ""
            acc["kw"] = ""
            got += 1
            self.log("  ✓「%s」→ %s" % (kw, acc["nick"]))
            self.ui(self.refresh_accounts)
            self._save_accounts()
        self.log(tr("名字识别结束：%d 个认出 %d 个") % (n, got))
        self.ui(lambda: self.set_status(tr("识别完成"), GREEN))

    def _review(self, rows, path):
        self.btn_add.configure(state="normal")
        self.btn_import.configure(state="normal")
        if not rows:
            self.set_status(tr("没有可导入的"), MUTED)
            messagebox.showinfo(tr("没有可导入的"), tr("这个文件里的账号都已经在列表里了。"))
            return
        dlg = ImportReview(self.root, rows, os.path.basename(path))
        self.root.wait_window(dlg)
        picked = dlg.result or []
        self._commit_rows(picked)
        if picked:
            self.set_status(tr("导入完成，共 %d 个") % len(self.accounts), GREEN)
            self.log(tr("导入完成：这次加了 %d 个，列表共 %d 个") % (len(picked), len(self.accounts)))
        else:
            self.set_status(tr("已取消导入"), MUTED)

    @staticmethod
    def _best_match(users, e):
        """从搜索结果里挑最可能是目标的那一个，挑不出就返回 None（不替用户猜）"""
        if not users:
            return None
        kw = (e.get("value") or "").strip().lower()
        lab = (e.get("label") or "").strip().lower()
        for u in users:                       # ① Douyin 号精确命中
            if u.get("uniq") and u["uniq"].lower() == kw:
                return u
        for u in users:                       # ② 昵称完全一致
            n = (u.get("nick") or "").lower()
            if n and n in (kw, lab):
                return u
        if len(users) == 1:                   # ③ 只搜到一个，就信它
            return users[0]
        return None

    def export_list(self):
        if not self.accounts:
            messagebox.showinfo(tr("列表是空的"), tr("先加几个账号再导出。"))
            return
        p = filedialog.asksaveasfilename(
            title=tr("导出账号清单"), defaultextension=".txt",
            initialfile=tr("Douyin-账号清单.txt"),
            filetypes=[(tr("文本文件"), "*.txt"), ("Markdown", "*.md")])
        if not p:
            return
        is_md = p.lower().endswith(".md")
        lines = [tr("# Douyin 账号清单"), ""] if is_md else [tr("Douyin 账号清单"), ""]
        for i, a in enumerate(self.accounts, 1):
            name = a.get("nick") or ""
            uid, uq = a.get("uid") or "", a.get("uniq") or ""
            if uid:
                if is_md:
                    lines.append("- %s：https://www.douyin.com/user/%s"
                                 % (name or tr("账号%d") % i, uid))
                else:
                    lines.append("%s  https://www.douyin.com/user/%s"
                                 % (name or tr("账号%d") % i, uid))
            elif uq:
                lines.append(("%s：%s" % (name, uq)) if name else uq)
            elif a.get("kw"):
                lines.append(a["kw"])
        try:
            # utf-8-sig 带 BOM，记事本打开不会乱码
            with open(p, "w", encoding="utf-8-sig") as f:
                f.write("\n".join(lines) + "\n")
            self.log(tr("已导出清单 → %s") % p)
            messagebox.showinfo(tr("导出好了"), tr("存到：\n%s") % p)
        except Exception as e:
            messagebox.showerror(tr("导出失败"), str(e))

    def add_account(self):
        text = self.url_var.get().strip()
        if not text:
            messagebox.showinfo(tr("提示"), tr("先粘一个主页链接，或者直接打 Douyin 号 / 昵称。"))
            return
        if not find_browser():
            messagebox.showerror(tr("缺少浏览器"), tr("没有找到 Microsoft Edge 或 Chrome。\n"
                                              "本程序借浏览器完成采集，请先安装 Edge（Windows 一般自带）。"))
            return
        # 一次粘了好几行、或者用逗号隔开 → 批量加，不用一个个粘贴再点添加
        parts = [s.strip() for s in SPLIT_RE.split(text) if s.strip()]
        if len(parts) > 1:
            self._add_many(parts)
            return
        url = extract_url(text)
        if url:
            m = re.search(r"/user/([A-Za-z0-9_\-]+)", url)
            if m:
                self._add_account({"nick": "", "uid": m.group(1), "uniq": "", "src": ""})
                self.url_var.set("")
                return
            self._add_account({"nick": "", "uid": "", "uniq": "", "src": url})
            self.url_var.set("")
            return
        self.btn_add.configure(state="disabled")
        self.set_status(tr("正在搜索「%s」…") % text, ORANGE, True)
        threading.Thread(target=self._search_thread, args=(text,), daemon=True).start()

    def _add_many(self, parts):
        """一次加多个：链接当场就位，昵称 / 号排队去搜，末尾报一次总数"""
        quick, need = [], []
        for p in parts:
            u = extract_url(p)
            if u:
                m = re.search(r"/user/([A-Za-z0-9_\-]+)", u)
                if m:
                    quick.append({"nick": "", "uid": m.group(1), "uniq": "", "src": ""})
                else:
                    quick.append({"nick": "", "uid": "", "uniq": "", "src": u})
            else:
                need.append(p)
        for u in quick:
            self._add_account(u)
        self.url_var.set("")
        if not need:
            self.set_status(tr("已添加 %d 个") % len(quick), GREEN)
            return
        self.log(tr("一次收到 %d 个：%d 个是链接、直接加好；剩下 %d 个要搜名字，正在查…")
                 % (len(parts), len(quick), len(need)))
        self.btn_add.configure(state="disabled")
        threading.Thread(target=self._resolve_many_thread, args=(need,), daemon=True).start()

    def _resolve_many_thread(self, kws):
        """批量搜名字：挨个来，搜不到就跳过，不打断后面的"""
        total = len(kws)
        hit = 0
        try:
            if not self._ensure_browser():
                return
            from engine.search import search_users
            for i, kw in enumerate(kws, 1):
                if self.stop_flag:
                    break
                self.ui(lambda i=i, kw=kw: self.set_status(
                    tr("正在查 %d/%d：%s") % (i, total, kw), CYAN, True))
                try:
                    with self._search_lock:
                        users = search_users(self.cdp, kw, log=self.log)
                except Exception as ex:
                    self.log(tr("「%s」搜索出错：%s") % (kw, ex))
                    continue
                pick = self._best_match(users, {"value": kw, "label": ""})
                if not pick:
                    self.log(tr("✗「%s」没搜到，跳过（同名 %d 个，可以单个粘主页链接）")
                             % (kw, len(users or [])))
                    continue
                hit += 1
                self.ui(lambda p=pick: self._add_account(p))
                time.sleep(0.2)
        except Exception as e:
            self.log(tr("批量添加出错：%s") % e)
        finally:
            self.ui(lambda: self.btn_add.configure(state="normal"))
            self.ui(lambda: self.set_status(tr("批量添加完成：新增 %d 个") % hit, GREEN))
            self.log(tr("批量添加完成：新增 %d 个") % hit)

    # ---------- 剪贴板 ----------
    def _is_foreground(self):
        """程序在前台才看剪贴板，切到别的窗口时不打扰"""
        try:
            return self.root.focus_displayof() is not None
        except Exception:
            return False

    def _watch_clip(self):
        try:
            self.root.after(1600, self._watch_clip)
        except Exception:
            return
        if self.busy or not self._is_foreground():
            return
        try:
            s = (self.root.clipboard_get() or "").strip()
        except Exception:
            return
        if not s or s == self._clip_last or len(s) > 3000:
            return
        if "douyin.com" not in s:
            return
        u = extract_url(s)
        if not u or "douyin.com" not in u:
            return
        self._clip_last = s
        self._clip_url = u
        short = u if len(u) <= 52 else u[:49] + "…"
        self.clip_bar.configure(text=tr("剪贴板里有个 Douyin 链接，点这里直接加入  %s") % short)
        if not self.clip_bar.winfo_ismapped():
            self.clip_bar.pack(fill="x", pady=(0, 6), before=self.acc_box)

    def _use_clip(self):
        u = getattr(self, "_clip_url", "")
        if not u:
            return
        self.clip_bar.pack_forget()
        self.url_var.set(u)
        self.add_account()

    def _search_thread(self, kw):
        try:
            if not self._ensure_browser():
                return
            from engine.search import search_users
            users = search_users(self.cdp, kw, log=self.log)
            if not users:
                self.log(tr("没搜到「%s」——可能名字打错了，或者这个号设置了不让人搜到。") % kw)
                self.ui(lambda: self.set_status(tr("没搜到"), RED))
                return
            self.log(tr("搜到 %d 个候选") % len(users))
            self.ui(lambda: self._pick_user(users, kw))
        except Exception as e:
            self.log(tr("搜索出错：%s") % e)
            self.ui(lambda: self.set_status(tr("搜索出错"), RED))
        finally:
            self.ui(lambda: self.btn_add.configure(state="normal"))

    def _pick_user(self, users, kw):
        exact = [u for u in users if u.get("uniq") and u["uniq"].lower() == kw.lower()]
        if len(users) == 1:
            self._add_account(users[0])
            self.set_status(tr("已添加"), GREEN)
            return
        if len(exact) == 1:
            self._add_account(exact[0])
            self.set_status(tr("已添加"), GREEN)
            return
        dlg = UserPicker(self.root, users, kw)
        self.root.wait_window(dlg)
        picked = dlg.result or []
        for u in picked:
            self._add_account(u)
        if picked:
            self.set_status(tr("已添加 %d 个") % len(picked), GREEN)
        else:
            self.set_status(tr("已取消"), MUTED)

    def _add_account(self, u):
        uid = (u.get("uid") or "").strip()
        src = (u.get("src") or "").strip()
        for a in self.accounts:
            if uid and a.get("uid") == uid:
                self.log(tr("「%s」已经在列表里了") % (u.get("nick") or uid))
                return
            if src and a.get("src") == src:
                self.log(tr("这个链接已经在列表里了"))
                return
        self.accounts.append({"nick": u.get("nick") or "", "uid": uid,
                              "uniq": u.get("uniq") or "", "src": src,
                              "kw": u.get("kw") or ""})
        self.refresh_accounts()
        self._save_accounts()
        self.log(tr("已添加：%s") % (u.get("nick") or uid or src or tr("（待识别）")))

    def refresh_accounts(self):
        self.acc_list.delete(0, "end")
        for i, a in enumerate(self.accounts):
            name = a.get("nick") or tr("（待识别）")
            tail = (tr("　Douyin 号 ") + a["uniq"]) if a.get("uniq") else ""
            if not a.get("uid"):
                tail += tr("　[待识别]")
            self.acc_list.insert("end", "  %d. %s%s" % (i + 1, name, tail))
        self.acc_cnt.configure(text=tr("共 %d 个") % len(self.accounts))

    def remove_account(self):
        sel = list(self.acc_list.curselection())
        if not sel:
            messagebox.showinfo(tr("提示"), tr("先在列表里点一下要删的账号（按住 Ctrl 可以多选）。"))
            return
        for i in reversed(sel):
            if 0 <= i < len(self.accounts):
                gone = self.accounts.pop(i)
                self.log(tr("已移除：%s") % (gone.get("nick") or gone.get("uid") or tr("（未命名）")))
        self.refresh_accounts()
        self._save_accounts()

    def clear_accounts(self):
        if not self.accounts:
            return
        if not messagebox.askokcancel(
                tr("清空列表"),
                tr("把列表里的 %d 个账号都清掉？\n\n只清列表，已经下到硬盘的文件不受影响。")
                % len(self.accounts)):
            return
        self.accounts = []
        self.refresh_accounts()
        self._save_accounts()

    # ================= 账号库 =================
    def _seed_vault(self):
        """第一次运行时，把旧软件里导出来的账号名单建成档案（只补空库）"""
        if self.vault.accounts:
            return
        p = ""
        if getattr(sys, "frozen", False):
            p = os.path.join(getattr(sys, "_MEIPASS", ""), "vault_seed.json")
        if not os.path.exists(p):
            p = os.path.join(app_dir(), "vault_seed.json")
        if not os.path.exists(p):
            return
        try:
            n = self.vault.import_seed(p)
            if n:
                self.log(tr("账号库已建档 %d 个（从旧软件导出的名单导入）") % n)
        except Exception as e:
            self.log(tr("账号库初始化失败：%s") % e)

    def open_vault(self):
        try:
            w = getattr(self, "_vault_win", None)
            if w is not None and w.winfo_exists():
                w.lift()
                w.focus_force()
                w.refresh()
                return
        except Exception:
            pass
        self._vault_win = VaultWindow(self)

    def open_works(self):
        try:
            w = getattr(self, "_work_win", None)
            if w is not None and w.winfo_exists():
                w.lift()
                w.focus_force()
                w.refresh()
                return
        except Exception:
            pass
        self._work_win = WorkWindow(self)

    def _acc_file(self):
        return os.path.join(app_dir(), "账号列表.json")

    def _save_accounts(self):
        try:
            with open(self._acc_file(), "w", encoding="utf-8") as f:
                json.dump(self.accounts, f, ensure_ascii=False, indent=1)
        except Exception:
            pass

    def _load_accounts(self):
        try:
            with open(self._acc_file(), "r", encoding="utf-8") as f:
                arr = json.load(f)
            if isinstance(arr, list):
                self.accounts = [a for a in arr if isinstance(a, dict)]
        except Exception:
            pass

    # ================= 采集 + 下载 =================
    def _ensure_browser(self):
        if self.browser and self.browser.alive() and self.cdp:
            return True
        self.ui(lambda: self.set_status(tr("正在启动浏览器…"), ORANGE, True))
        try:
            self.log(tr("启动专用浏览器（独立配置，不影响你平时的浏览器）"))
            self.browser = Browser("https://www.douyin.com/", log=self.log)
            ws = self.browser.start()
            self.log(tr("浏览器已就绪，接管调试端口"))
            self.cdp = CDP(ws)
            self.cdp.call("Page.enable", {})
            self.cdp.call("Runtime.enable", {})
        except Exception as e:
            self.log(tr("浏览器启动失败：%s") % e)
            self.ui(lambda: self.set_status(tr("浏览器启动失败"), RED))
            return False

        if not self._has_login():
            n = load_cookies(self.cdp)
            if n:
                self.log(tr("从本地备份恢复了 %d 条登录信息，正在刷新…") % n)
                try:
                    self.cdp.call("Page.reload", {})
                except Exception:
                    pass
                time.sleep(4.5)
        if not self._has_login():
            self.ui(lambda: self.set_status(tr("等待你在窗口里登录 Douyin…"), ORANGE, True))
            self.log(tr("没有登录状态，请在弹出窗口里扫码登录（只需一次）"))
            if not self._wait_login(300):
                self.log(tr("等待登录超时"))
                self.ui(lambda: self.set_status(tr("等待登录超时"), RED))
                return False
            self.log(tr("已登录"))
        try:
            if save_cookies(self.cdp):
                self.log(tr("登录状态已保存，下次不用再扫码"))
        except Exception:
            pass
        return True

    def _wait_ready(self, timeout=16.0):
        """等页面真正加载出来再动手。

        原来导航后固定等 5 秒就开始滚，网慢的时候页面还没出作品列表，
        滚了个空就判定"这个号没内容"——用户实测中确实踩到过。
        """
        t0 = time.time()
        while time.time() - t0 < timeout:
            try:
                if (self.cdp.evaluate("document.readyState") or "") == "complete":
                    break
            except Exception:
                pass
            time.sleep(0.45)
        # readyState 到 complete 之后，首屏那几个作品接口还要再跑一会儿
        time.sleep(2.2)

    def _collect_one(self, acc):
        """采集单个账号，返回它的作品列表。采空会自动刷新重试一次"""
        uid0 = acc.get("uid") or ""
        url = acc.get("src") or ("https://www.douyin.com/user/" + uid0 if uid0 else "")

        # 只有 Douyin 号 / 昵称（没 ID 也没链接）→ 先搜出真实主页
        if not url:
            kw = (acc.get("kw") or acc.get("uniq") or acc.get("nick") or "").strip()
            if not kw:
                return []
            self.log(tr("这个号还不知道 ID，先搜一下「%s」") % kw)
            try:
                from engine.search import search_users
                with self._search_lock:
                    users = search_users(self.cdp, kw, log=self.log)
            except Exception as ex:
                self.log(tr("搜索出错：%s") % ex)
                users = []
            pick = self._best_match(users, {"value": kw, "label": acc.get("nick") or ""})
            if not pick:
                self.log(tr("✗ 搜不到「%s」，跳过（同名 %d 个，可以去输入框手动挑）")
                         % (kw, len(users or [])))
                return []
            acc["uid"] = pick.get("uid") or ""
            acc["uniq"] = pick.get("uniq") or acc.get("uniq") or ""
            acc["nick"] = pick.get("nick") or acc.get("nick") or ""
            acc["kw"] = ""
            self._save_accounts()
            self.ui(self.refresh_accounts)
            uid0 = acc["uid"]
            url = "https://www.douyin.com/user/" + uid0 if uid0 else ""
            if not url:
                self.log(tr("搜到了名字但拿不到主页 ID，跳过"))
                return []
            self.log(tr("认出来了：%s → %s…") % (acc.get("nick"), uid0[:18]))

        try:
            mx = int(self.max_var.get() or 0)
        except Exception:
            mx = 0

        items = []
        for attempt in range(2):
            if self.stop_flag:
                return []
            # 换号必须清掉上一个号的痕迹，否则会拿旧 ID 去查"已下载"记录
            if self.collector:
                try:
                    self.collector.stop()
                except Exception:
                    pass
            self.items = {}
            self.secuid = uid0
            self.nick = acc.get("nick") or ""
            self.ui(self.refresh_stat)

            if attempt:
                self.log(tr("这个号没采到东西，刷新页面再来一次…"))

            # 监听必须装在导航之前。
            # 抖音主页一打开就把作品列表那批接口发完了（首屏 + 预取），
            # 等页面读完再装监听，那几批响应早就过去了、取不到 body，
            # 结果就是「60 个作品只采到 6 个」。实测：先装监听后导航，60/60 一次采全。
            col = Collector(self.cdp, on_items=self._on_items, on_status=self._on_status,
                            log=self.log, target_uid=uid0, want=self.want_var.get())
            col.install()
            self.collector = col

            try:
                if attempt == 0:
                    self.cdp.call("Page.navigate", {"url": url}, timeout=25)
                else:
                    self.cdp.call("Page.reload", {})
            except Exception:
                try:
                    self.cdp.call("Page.navigate", {"url": url}, timeout=25)
                except Exception as e:
                    self.log(tr("打开页面失败：%s") % e)
                    return []
            self._wait_ready()

            uid = uid0
            if not uid:
                for _ in range(3):
                    got, _h = col.current_secuid()
                    if got:
                        uid = got
                        break
                    time.sleep(2.0)
                if uid:
                    acc["uid"] = uid
                    acc["src"] = ""
                    self.secuid = uid
                    self.log(tr("识别到账号 ID：%s…") % uid[:20])
                else:
                    self.log(tr("读不到这个账号的 ID，可能是短链失效或页面没加载出来"))
            col.target_uid = uid
            try:
                self.cdp.call("Page.bringToFront", {})
            except Exception:
                pass

            self.ui(lambda: self.set_status(tr("采集中…"), CYAN, True))
            self.log(tr("开始滚动采集，请勿在这个窗口里手动操作"))
            col.scroll_until_done(max_items=mx, idle_rounds=10, max_seconds=240)

            items = list(col.items.values())
            # 采完先对个数：主页上写着"作品 43"，真采到 6 条就明显不对。
            # 这里自动再补滚一遍，不用人盯着判断要不要重来。
            want = col.author_total
            if items and want and not mx and len(items) + 2 < want:
                self.log(tr("⚠ 主页显示共 %d 条，只采到 %d 条，自动再补一遍…")
                         % (want, len(items)))
                self.ui(lambda w=want, g=len(items): self.set_status(
                    tr("补采中… %d/%d") % (g, w), ORANGE, True))
                try:
                    # reset=True：先回到顶部再落下来，等于重新触发一次懒加载。
                    # 停在底部原地重滚，页面往往不会理你。
                    col.scroll_until_done(max_items=mx, idle_rounds=10,
                                          max_seconds=200, reset=True, quiet=True)
                except Exception as e:
                    self.log(tr("补采出错：%s") % e)
                items = list(col.items.values())
                if want and len(items) + 2 < want:
                    self.log(tr("补采后仍只有 %d 条 / 共 %d 条，可能被限流；"
                                "歇几分钟再点一次会接着补") % (len(items), want))
            if col.dropped:
                self.log(tr("（顺手挡掉了 %d 条不属于这个号的内容）") % col.dropped)
            if items:
                break
            if attempt == 0:
                self.ui(lambda: self.set_status(tr("没采到，重试中…"), ORANGE, True))

        if items:
            if not acc.get("nick"):
                acc["nick"] = items[0].get("nick") or ""
            self.nick = acc.get("nick") or ""
            self.log(tr("这个号采到 %d 条") % len(items)
                     + ((tr("（主页显示共 %d 条）") % col.author_total)
                        if col.author_total else ""))
            self.ui(self.refresh_stat)
        else:
            self.log(tr("两次都没采到：可能这个号的作品对你不可见（私密 / 仅好友），或者链接不对"))
        self._save_accounts()
        self.ui(self.refresh_accounts)
        return items

    def _make_jobs(self, items, acc):
        d = (self.dir_var.get() or "").strip() or self.download_dir
        from_ts = parse_date(self.from_var.get(), False)
        to_ts = parse_date(self.to_var.get(), True)
        self._cur_base = os.path.join(d, "抖音备份",
                                     clean(acc.get("nick") or "抖音作品", 30))
        # 「下过没下过」以盘上的文件为准：换了保存目录、自己删过文件，
        # 记录还在但文件不在，就该老老实实重下一份。
        return build_jobs(items, d, acc.get("nick") or "抖音作品",
                          acc.get("uid") or self.secuid, self.type_var.get(),
                          self.store if self.skip_var.get() else None,
                          from_ts, to_ts, by_month=self.month_var.get(),
                          present=present_tails(self._cur_base))

    def start_batch(self):
        if self.busy:
            return
        if not self.accounts:
            messagebox.showinfo(tr("还没加账号"), tr("先在 ① 里添加要备份的账号。\n\n"
                                            "可以直接打 Douyin 号或昵称，程序会自己去搜。"))
            return
        if not find_browser():
            messagebox.showerror(tr("缺少浏览器"), tr("没有找到 Microsoft Edge 或 Chrome。\n"
                                              "本程序借浏览器完成采集，请先安装 Edge（Windows 一般自带）。"))
            return
        d = (self.dir_var.get() or "").strip() or self.download_dir
        if not os.path.isdir(d):
            try:
                os.makedirs(d, exist_ok=True)
            except Exception as e:
                messagebox.showerror(tr("目录不可用"), str(e))
                return
        if self.from_var.get().strip() and not parse_date(self.from_var.get(), False):
            messagebox.showwarning(tr("日期格式"), tr("起始日期请按 YYYY-MM-DD 填写"))
            return
        if self.to_var.get().strip() and not parse_date(self.to_var.get(), True):
            messagebox.showwarning(tr("日期格式"), tr("结束日期请按 YYYY-MM-DD 填写"))
            return

        self.busy = True
        self.stop_flag = False
        self.btn_go.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        self.btn_add.configure(state="disabled")
        self.set_status(tr("开始处理 %d 个账号…") % len(self.accounts), CYAN, True)
        self.log("")
        self.log(tr("======== 开始批量处理 %d 个账号 ========") % len(self.accounts))
        threading.Thread(target=self._batch_thread, daemon=True).start()

    def _batch_thread(self):
        ok_sum = 0
        fail_sum = 0
        try:
            if not self._ensure_browser():
                return
            total = len(self.accounts)
            for i, acc in enumerate(list(self.accounts)):
                if self.stop_flag:
                    self.log(tr("已停止，剩下的号不再处理"))
                    break
                who = acc.get("nick") or acc.get("uid") or tr("（待识别）")
                self.log("")
                self.log("——— [%d/%d] %s ———" % (i + 1, total, who))
                self.ui(lambda i=i: self.set_status(tr("第 %d/%d 个账号") % (i + 1, total), CYAN, True))
                items = self._collect_one(acc)
                if not items:
                    self.log(tr("⚠ 这个号没抓到作品，跳过"))
                    continue
                if self.stop_flag:
                    break
                # 采到就登记进账号库，哪怕这次没有新东西可下
                try:
                    self.vault.upsert(nick=acc.get("nick") or "", uniq=acc.get("uniq") or "",
                                      sec_uid=acc.get("uid") or "",
                                      url=("https://www.douyin.com/user/" + acc["uid"])
                                      if acc.get("uid") else "")
                except Exception as ve:
                    self.log(tr("（账号库写入失败：%s）") % ve)
                jobs, stat = self._make_jobs(items, acc)
                if stat.get("redownload"):
                    self.log(tr("其中 %d 个以前下过、但当前目录里找不到，重新下一份")
                             % stat["redownload"])
                if not jobs:
                    self.log(tr("没有需要下载的（日期外 %d、已下过 %d、类型不符 %d）")
                             % (stat["dated_out"], stat["skipped_done"], stat["type_out"]))
                    continue
                self.log(tr("开始下载 %d 个文件") % len(jobs))
                self._ok_kinds = []
                ok, fail = self._download_batch(jobs)
                ok_sum += ok
                fail_sum += fail
                if ok:
                    try:
                        self.vault.add_result(
                            sec_uid=acc.get("uid") or "", nick=acc.get("nick") or "",
                            uniq=acc.get("uniq") or "", n_ok=ok,
                            dir_path=self._cur_base,
                            videos=self._ok_kinds.count("v"),
                            images=self._ok_kinds.count("i"))
                    except Exception as ve:
                        self.log(tr("（账号库记账失败：%s）") % ve)
                self.log(tr("[%d/%d] 完成：成功 %d，失败 %d") % (i + 1, total, ok, fail))
        except Exception as e:
            self.log(tr("批量处理出错：%s") % e)
        finally:
            self.busy = False
            self.ui(lambda: self.btn_go.configure(state="normal"))
            self.ui(lambda: self.btn_stop.configure(state="disabled"))
            self.ui(lambda: self.btn_add.configure(state="normal"))
            self.ui(self._upd_retry_btn)
            if ok_sum or fail_sum:
                self.log("")
                self.log(tr("======== 全部结束：成功 %d，失败 %d ========") % (ok_sum, fail_sum))
                self.ui(lambda: self.set_status(tr("全部完成"), GREEN))

    def _download_batch(self, jobs):
        conf = {"slow": (1, 1.6), "standard": (2, 0.8),
                "fast": (3, 0.15)}.get(self.pace_var.get(), (2, 0.8))
        n = max(1, len(jobs))
        self.ui(lambda: (self.prog.set(0),
                         self.prog_lbl.configure(text="0 / %d" % n)))
        dl = Downloader(concurrency=conf[0], interval=conf[1],
                        on_progress=self._on_dl, on_item_done=self._on_item_done,
                        log=self.log, on_fail=self._on_fail)
        self.downloader = dl
        ok, fail = dl.run(jobs)
        # 失败的自动再试一遍：多半是 CDN 抽一下，没必要留给人工去点重试。
        # 连试两次都不行的才进「待重试」，界面上那个按钮就是给它们留的。
        if fail and not self.stop_flag.is_set():
            again = list(dl.failed_jobs)
            self.log(tr("有 %d 个没下来，自动再试一遍…") % fail)
            ok2, fail2 = dl.run(again)
            ok, fail = ok + ok2, fail2
        self.store.save()
        self.meta.save(force=True)
        self.failq.save()
        self.pending_failed = list(dl.failed_jobs)
        return ok, fail

    def _on_fail(self, job, err):
        """下载失败立刻落盘，程序被关掉也不会丢"""
        try:
            self.failq.add(job, err)
        except Exception:
            pass
    def _on_items(self, fresh):
        # 过滤已经在采集器里做完了（接口白名单 + 作者 ID 双重校验），
        # 这里只负责入库，不再做"对不上就全收"的兜底——那正是别人作品混进来的原因。
        for it in fresh:
            self.items[it["id"]] = it
            if it.get("uid") and not self.secuid:
                self.secuid = it["uid"]
            if it.get("nick") and not self.nick:
                self.nick = it["nick"]
        if self.collector and self.collector.target_uid and not self.secuid:
            self.secuid = self.collector.target_uid
        self.ui(self.refresh_stat)

    def _on_status(self, **kw):
        if kw.get("running"):
            self.ui(lambda: self.set_status(tr("采集中 · %d 条") % kw.get("total", 0), CYAN, True))
            st = kw.get("stall") or 0
            if st == 6 and kw.get("total", 0) == 0:
                self.log(tr("已经滚了几屏还是没数据：多半是没登录、或者这个账号的作品对你不可见"))

    @staticmethod
    def _needs_nav(href, url):
        if "/user/" not in href:
            return True
        tail = url.rstrip("/").split("?")[0].rsplit("/", 1)[-1]
        if tail and len(tail) > 12 and tail in href:
            return False
        if "v.douyin.com" in url:
            return False
        return True

    def _has_login(self):
        try:
            r = self.cdp.call("Network.getAllCookies", {})
            for c in r.get("cookies", []):
                if c.get("name") in ("sessionid", "sessionid_ss") and c.get("value"):
                    return True
        except Exception:
            pass
        return False

    def _wait_login(self, seconds):
        t0 = time.time()
        while time.time() - t0 < seconds:
            if not (self.browser and self.browser.alive()):
                return False
            if self._has_login():
                return True
            left = int(seconds - (time.time() - t0))
            self.ui(lambda: self.set_status(tr("等待登录… 剩余 %ds") % left, ORANGE, True))
            time.sleep(2)
        return False

    def stop_collect(self):
        self.stop_flag = True
        if self.collector:
            try:
                self.collector.stop()
            except Exception:
                pass
        if self.downloader:
            try:
                self.downloader.cancel()
            except Exception:
                pass
        self.log(tr("已请求停止：当前文件下完就停，剩下的号不再处理"))
        self.set_status(tr("正在停止…"), ORANGE)

    def auto_fill_dates(self):
        if not self.items:
            return
        cts = [it["ct"] for it in self.items.values() if it.get("ct")]
        if not cts:
            return
        self.from_var.set(time.strftime("%Y-%m-%d", time.localtime(min(cts))))
        self.to_var.set(time.strftime("%Y-%m-%d", time.localtime(max(cts))))

    def fill_all_dates(self):
        self.auto_fill_dates()

    # ================= 下载 =================
    def pick_dir(self):
        d = filedialog.askdirectory(initialdir=self.download_dir, title=tr("选择保存位置的上一级目录"))
        if d:
            self.download_dir = d
            self.dir_var.set(d)

    def open_dir(self):
        d = os.path.join(self.dir_var.get() or self.download_dir, "抖音备份")
        if not os.path.isdir(d):
            d = self.dir_var.get() or self.download_dir
        try:
            os.startfile(d)
        except Exception as e:
            messagebox.showerror(tr("打不开"), str(e))

    def _upd_retry_btn(self):
        n = len(self.pending_failed or [])
        try:
            self.btn_retry.configure(text=(tr("重试失败项(%d)") % n) if n else tr("重试失败项"),
                                     state=("normal" if n else "disabled"))
        except Exception:
            pass

    def retry_failed(self):
        if self.busy:
            return
        jobs = list(getattr(self, "pending_failed", None) or [])
        if not jobs:
            jobs = self.failq.jobs()          # 内存空了就从磁盘再捞一次
        if not jobs:
            messagebox.showinfo(tr("没有失败项"), tr("上一次下载没有失败的文件。"))
            return
        stale = self.failq.stale_count()
        if stale:
            self.log(tr("⚠ 有 %d 个失败项搁了一天以上，Douyin 的播放地址多半已经过期（会报 403）。"
                     "这种直接重新采集那个号更快，别死磕。") % stale)
        self.busy = True
        self.stop_flag = False
        self.btn_go.configure(state="disabled")
        self.btn_retry.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        threading.Thread(target=self._retry_thread, args=(jobs,), daemon=True).start()

    def _retry_thread(self, jobs):
        try:
            if not self._ensure_browser():
                return
            self.log(tr("重试 %d 个失败项…") % len(jobs))
            ok, fail = self._download_batch(jobs)
            self.log(tr("重试结束：成功 %d，失败 %d") % (ok, fail))
        except Exception as e:
            self.log(tr("重试出错：%s") % e)
        finally:
            self.busy = False
            self.ui(lambda: self.btn_go.configure(state="normal"))
            self.ui(lambda: self.btn_stop.configure(state="disabled"))
            self.ui(self._upd_retry_btn)

    def _on_dl(self, **kw):
        done = kw.get("done", 0)
        total = max(1, kw.get("total", 1))
        self.ui(lambda: (self.prog.set(done / float(total)),
                         self.prog_lbl.configure(
                             text="%d / %d" % (done, kw.get("total", 0)))))

    def _on_item_done(self, job, path):
        uid = getattr(job, "uid", "") or self.secuid
        self.store.mark(uid, job.aid)
        self.store.save()
        # 作品元数据：完整文案、发布时间、互动数、落地路径
        try:
            it = self.items.get(job.aid) or {}
            self.meta.add(it, path=path, nick=it.get("nick") or self.nick, uid=uid)
        except Exception:
            pass
        # 这个文件这次下成功了，待重试里如果有一模一样的地址就划掉
        try:
            if self.failq.count():
                self.failq.drop_url(job.url, job.path)
        except Exception:
            pass
        ext = os.path.splitext(path or "")[1].lower()
        try:
            # list.append 在 GIL 下是原子的，多个下载线程同时记不会串
            getattr(self, "_ok_kinds", []).append(
                "v" if ext in (".mp4", ".webm", ".mov", ".flv") else "i")
        except Exception:
            pass

    # ================= 其他 =================
    # ================= 关于 / 更新 =================
    def _open_url(self, url):
        """只放行白名单里的地址，别的一律不打开

        按「协议 + 主机 + 路径前缀」三段都比，不是简单 startswith，
        免得 lalan-journal-xxx 这种蹭前缀的地址混过去。
        """
        ok = False
        low = (url or "").strip()
        if low.startswith("https://"):
            host, _, path = low[8:].partition("/")
            host = host.lower()
            path = "/" + path
            if host in ("github.com", "www.github.com"):
                ok = (path == "/lalan-journal" or path.startswith("/lalan-journal/")
                      or path == "/podcatcher962" or path.startswith("/podcatcher962/"))
            elif host in ("lalan-journal.github.io", "podcatcher962.github.io"):
                ok = True
        if not ok:
            self.log(tr("已拦下不在名单里的地址：%s") % url)
            return
        try:
            import webbrowser
            webbrowser.open(url)
        except Exception as e:
            self.log(tr("打不开浏览器：%s") % e)

    def open_about(self):
        try:
            w = getattr(self, "_about_win", None)
            if w is not None and w.winfo_exists():
                w.lift()
                w.focus_force()
                return
        except Exception:
            pass
        self._about_win = AboutWindow(self)

    def open_disclaimer(self):
        try:
            w = getattr(self, "_disc_win", None)
            if w is not None and w.winfo_exists():
                w.lift()
                w.focus_force()
                return
        except Exception:
            pass
        self._disc_win = DisclaimerWindow(self)

    def check_update(self, cb=None, on_new=None):
        """按下才发这一次 GET；版本判断只说两句话

        on_new(tag)：查到更高的版本时回调一次，给「升级」按钮点亮用。
        """
        if getattr(self, "_upd_busy", False):
            return
        self._upd_busy = True

        def _say(t):
            if cb:
                try:
                    cb(t)
                except Exception:
                    pass
            self.log(t)

        def work():
            txt = tr("暂时查不到版本信息，稍后再试。")
            _found = ""
            try:
                req = urllib.request.Request(
                    API_LATEST,
                    headers={"User-Agent": "%s/%s" % (APP_TITLE, VERSION),
                             "Accept": "application/vnd.github+json"})
                with urllib.request.urlopen(req, timeout=8) as r:
                    j = json.loads(r.read().decode("utf-8", "replace"))
                tag = str(j.get("tag_name") or "").strip().lstrip("vV")
                if tag:
                    _found = tag
                    txt = (tr("已是最新。") if tag == VERSION
                           else tr("有新版本 %s，点「升级」去官方页面看看。") % tag)
            except Exception:
                pass
            self._upd_busy = False

            def done():
                if on_new and _found and _found != VERSION:
                    try:
                        on_new(_found)
                    except Exception:
                        pass
                _say(txt)

            self.ui(done)

        threading.Thread(target=work, daemon=True).start()

    def show_help(self):
        messagebox.showinfo(
            tr("%s 使用说明") % APP_TITLE,
            tr("① 添加要备份的账号（可以加很多个）\n"
            "   · 直接打 Douyin 号（如 91718726759）或昵称 → 点「添加」，程序自己去搜；\n"
            "     搜到多个同名账号会弹窗让你选，绝不替你猜。\n"
            "   · 也可以粘主页链接或分享文案。\n"
            "   · 一次要加好几个：用逗号或换行隔开，粘一次、点一次「添加」就全进来了。\n"
            "   · 列表里点一下 →「删除选中」删掉；「清空列表」全部清掉。\n"
            "   · 列表自动保存，下次打开还在。\n\n"
            "② 设置下载范围\n"
            "   · 日期留空 = 不限；点「全部」自动填成作品的真实范围\n"
            "   · 类型：视频+图文 / 只要视频 / 只要图文\n"
            "   · 按月分文件夹：作品多的号建议勾上\n"
            "   · 节奏：保守最不容易被限速，标准是推荐的\n\n"
            "③ 点「全部采集并下载」\n"
            "   · 会按列表顺序，一个号一个号采集 + 下载；\n"
            "   · 第一次需要在一个专用的浏览器窗口里扫码登录一次，之后会记住；\n"
            "   · 每个号单独一个文件夹，文件名是「日期_描述_编号」；\n"
            "   · 下过的会记住，重复跑也不会重复下；\n"
            "   · 采完会跟主页上的作品数对一下，差得多的自动再采一遍；\n"
            "     下载失败的也会自动重试一次，两次都不行的才留给你点「重试失败项」。\n\n"
            "说明：\n"
            "· 语言和深浅色直接点右上角那两个按钮，不用进菜单。\n"
            "· 平时不联网，不经过任何服务器，不上传任何数据；\n"
            "  只有点「检查更新」时才发一次 GET，不带标识、不传内容。\n"
            "· 采集时别在那个浏览器窗口里手动滚动，会打断它。\n"
            "· 一次下太多（几百个）可能被 Douyin 限速，歇几分钟点「重试失败项」。"))

    def on_close(self):
        if getattr(self, "_closing", False):
            return
        self._closing = True
        try:
            self.root.withdraw()   # 先让窗口消失，关浏览器要一两秒，别让人以为卡住了
        except Exception:
            pass
        try:
            if self.downloader:
                self.downloader.cancel()
            if self.collector:
                self.collector.stop()
            # 先把登录态另存一份，再优雅关闭浏览器（强杀会导致 cookie 不落盘）
            try:
                if self.cdp and self.browser and self.browser.alive():
                    save_cookies(self.cdp)
            except Exception:
                pass
            if self.cdp:
                self.cdp.close()
            if self.browser:
                self.browser.close()
            self.store.save()
            # 元数据是攒够 25 条才落盘的，退出必须强制写一次
            self.meta.save(force=True)
            self.failq.save()
            self.vault.save()
        except Exception:
            pass
        self.root.destroy()


def _sanitize_env():
    """把打包临时目录从 PATH 里摘掉。

    PyInstaller 的 onefile 启动时会把 _MEIPASS 塞进 PATH，之后由本程序拉起来的
    子进程都会继承这个 PATH。默认浏览器（这台机器上是夸克）按 PATH 搜 DLL 时，
    就会把 _MEI 里的 VCRUNTIME140.dll 映射到自己身上；那个文件一被别的进程锁住，
    PyInstaller 退出时删不掉临时目录，就弹
        Failed to remove temporary directory: ...\\Temp\\_MEIxxxxx
    在 main() 最前面摘一次，后面所有子进程的环境就干净了。
    """
    meipass = getattr(sys, "_MEIPASS", "") or ""
    if not meipass:
        return
    try:
        target = os.path.normcase(os.path.abspath(meipass))
        old = os.environ.get("PATH", "")
        keep = [p for p in old.split(os.pathsep)
                if p and os.path.normcase(os.path.abspath(p)) != target]
        os.environ["PATH"] = os.pathsep.join(keep)
    except Exception:
        pass


def _force_rm(func, path, exc_info):
    """只读文件先摘属性再删一次；还是不行就放过（别人的程序可能正占着）"""
    try:
        os.chmod(path, 0o700)
        func(path)
    except Exception:
        pass


def _sweep_old_mei(days=3):
    """扫掉以前几次运行留下的 _MEI* 临时目录（只动三天前的，绝不碰正在运行的）"""
    cur = os.path.normcase(getattr(sys, "_MEIPASS", "") or "")
    if not cur:
        return 0
    base = os.environ.get("TEMP") or os.environ.get("TMP") or ""
    if not base or not os.path.isdir(base):
        return 0
    cutoff = time.time() - days * 86400
    n = 0
    try:
        names = os.listdir(base)
    except Exception:
        return 0
    for name in names:
        if not name.startswith("_MEI"):
            continue
        p = os.path.join(base, name)
        if os.path.normcase(os.path.abspath(p)) == cur:
            continue
        try:
            if os.path.getmtime(p) > cutoff:
                continue          # 还新，可能是别的程序正在跑
            shutil.rmtree(p, onerror=_force_rm)
            n += 1                # 删干净了才算
        except Exception:
            pass
    return n


def main():
    _sanitize_env()
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass

    # 硬崩溃（访问违例、栈溢出这类）不会走 sys.excepthook，进程直接没了、
    # 什么字都不留。faulthandler 把出事那一刻的调用栈写进 run_trace.txt，
    # 下次"软件自己退了"就能有据可查。
    try:
        import faulthandler
        _tf = open(os.path.join(app_dir(), "run_trace.txt"), "a", encoding="utf-8")
        _tf.write("\n==== %s 启动 v%s ====\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), VERSION))
        _tf.flush()
        faulthandler.enable(file=_tf, all_threads=True)
    except Exception:
        pass

    threading.Thread(target=_sweep_old_mei, daemon=True).start()

    def _crash(t, v, tb):
        import traceback
        try:
            with open(os.path.join(app_dir(), "run.log"), "a", encoding="utf-8") as f:
                f.write("\n[CRASH] " + "".join(traceback.format_exception(t, v, tb)) + "\n")
        except Exception:
            pass

    sys.excepthook = _crash
    try:
        threading.excepthook = lambda a: _crash(a.exc_type, a.exc_value, a.exc_traceback)
    except Exception:
        pass

    root = tk.Tk()
    load_prefs()          # 深/浅色、中/英，建界面之前先定下来
    App(root)
    root.mainloop()


def _selfcheck():
    """不建窗口的自检：联网、打包资源、关键模块都过一遍

        Heronry.exe --selfcheck

    结果写到 exe 同目录的 _selfcheck.txt（窗口版没有控制台）。
    """
    out = ["version %s" % VERSION]
    base = getattr(sys, "_MEIPASS", app_dir())

    # ① 联网
    try:
        req = urllib.request.Request(
            API_LATEST,
            headers={"User-Agent": "%s/%s" % (APP_TITLE, VERSION)})
        with urllib.request.urlopen(req, timeout=8) as r:
            out.append("update HTTP %s" % r.status)
            j = json.loads(r.read().decode("utf-8", "replace"))
            out.append("update tag %s" % (j.get("tag_name") or "(空)"))
    except Exception as e:
        out.append("update 失败 %s: %s" % (type(e).__name__, e))

    # ② 打包进来的文件
    for name in ("app.ico", "vault_seed.json"):
        p = os.path.join(base, name)
        out.append("%s %s" % (name, "有" if os.path.exists(p) else "缺"))
    try:
        with open(os.path.join(base, "vault_seed.json"), encoding="utf-8") as f:
            arr = json.load(f)
        out.append("seed 条数 %d" % (len(arr) if isinstance(arr, list) else -1))
    except Exception as e:
        out.append("seed 读不出 %s" % e)

    # ③ 引擎与函数内 import 的东西（打包最容易漏）
    try:
        import winreg  # noqa: F401
        from engine.browser import find_browser
        from engine import CDP  # noqa: F401
        out.append("engine ok，浏览器 %s" % (find_browser() or "未找到"))
    except Exception as e:
        out.append("engine 失败 %s: %s" % (type(e).__name__, e))

    # ⑤ 双语 + 两套配色（换主题/换语言最容易在打包时掉链子）
    try:
        import i18n as _i
        need = ("BG", "PANEL", "PANEL2", "LINE", "FG", "MUTED", "CYAN", "RED", "GREEN",
                "ORANGE", "BTN", "ON_ACCENT", "SB", "SB_ARROW", "SB_ACT", "DIM",
                "LOGFG", "HOVER", "DISABLED")
        lack = [k for k in need
                if k not in PALETTES["dark"] or k not in PALETTES["light"]]
        zh_word = _i.tr("确定")
        _i.set_lang("en")
        en_word = _i.tr("确定")
        _i.set_lang("zh")
        out.append("主题两套 %s；%s→%s；英文词条 %d；界面 %s/%s" % (
            "齐" if not lack else "缺 " + ",".join(lack),
            zh_word, en_word, len(_i.EN), THEME, get_lang()))
    except Exception as e:
        out.append("i18n 失败 %s: %s" % (type(e).__name__, e))

    # ④ tkinter 能不能建根
    try:
        r = tk.Tk()
        r.withdraw()
        r.destroy()
        out.append("tkinter ok")
    except Exception as e:
        out.append("tkinter 失败 %s" % e)

    # ⑤ 临时目录有没有留在 PATH 里
    #    留着的话，默认浏览器一启动就会把它里面的 VCRUNTIME140.dll 映射走，
    #    退出时 PyInstaller 删不掉临时目录，就弹「Failed to remove temporary directory」
    mp = getattr(sys, "_MEIPASS", "") or ""
    if mp:
        left = mp in (os.environ.get("PATH") or "")
        out.append("PATH 残留 _MEI：%s" % ("是（异常）" if left else "否"))
    else:
        out.append("PATH 残留 _MEI：源码运行，跳过")

    txt = "\n".join(out)
    try:
        with open(os.path.join(app_dir(), "_selfcheck.txt"), "w", encoding="utf-8") as f:
            f.write(txt + "\n")
    except Exception:
        pass
    return txt


if __name__ == "__main__":
    _sanitize_env()      # 第一件事：把打包临时目录从 PATH 里摘掉（自检分支也要）
    if "--selfcheck" in sys.argv:
        _selfcheck()
    else:
        main()

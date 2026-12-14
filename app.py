# -*- coding: utf-8 -*-
"""
Heronry —— 抖音 / B站 / 喜马拉雅 下载器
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
                               present_files, present_tails, _mb)
from engine.failq import FailQueue
from engine import bilibili as bl
from engine import himalaya as xm
from engine.history import History, SRC_BILI, SRC_DOUYIN, SRC_XM
from engine.meta import Meta
from engine.store import Store, app_dir, data_dir, migrate
from engine.vault import Vault
from engine import codec
from engine.codec import Transcoder
from engine import tags
from engine import bsession
from engine.watch import Watch
from engine import player as pl
from engine import progress as playpos
from engine import podcast as pod
from engine import health as hlth
from engine import subtitle as subeng
from engine import autowatch as awat
from i18n import tr, get_lang, set_lang

APP_TITLE = "Heronry"
VERSION = "2.9.0"

REPO = "lalan-journal/Heronry"
REPO_URL = "https://github.com/" + REPO
# 兰兰软件集（主号）：所有工具都在这儿，用户点一下有更多选择
SITE_URL = "https://podcatcher962.github.io/"
API_LATEST = "https://api.github.com/repos/%s/releases/latest" % REPO
RELEASES_URL = REPO_URL + "/releases/latest"

# 下载格式：orig = 原样保存；"128"/"192"/"320" = 下完转成 MP3。元组顺序就是下拉顺序
FORMATS = ("orig", "128", "192", "320")


def _fmt_label(fmt):
    """下拉里那一行字 —— 码率直接写在上面，不用点开才知道"""
    if fmt not in FORMATS or fmt == "orig":
        return tr("原样保存（不转码）")
    return tr("MP3 %dK") % int(fmt)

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
    return os.path.join(data_dir(), "settings.json")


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


def save_prefs(theme=None, lang=None, source=None, **kw):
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
    if source:
        cur["source"] = source
    # 转码这几项要能存 False / 0，不能照上面那种「真值才写」
    for k, v in kw.items():
        if v is not None:
            cur[k] = v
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


def _ymd_of(ms):
    """毫秒时间戳 → 2026-08-09；0 给「（没有日期）」"""
    try:
        ms = int(ms or 0)
    except Exception:
        return "—"
    if not ms:
        return "—"
    return time.strftime("%Y-%m-%d", time.localtime(ms / 1000.0))


def _mmss(sec):
    """秒数 → 3:07。转码进度上看到「3:07 / 42:10」比看到 187 秒直观"""
    try:
        s = int(round(float(sec or 0)))
    except Exception:
        return "0:00"
    if s < 0:
        s = 0
    return "%d:%02d" % (s // 60, s % 60)


_MDAYS = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)


def _dim(year, month):
    """这个月有多少天"""
    if month == 2 and (year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)):
        return 29
    return _MDAYS[month - 1]


def parse_date_ok(s, end=False):
    """把用户填的日期解析成时间戳，返回 (时间戳, 是否合法)

    认这几种写法（都算合法）：
        2026            → 整年
        2026-12         → 整月
        2026-12-13      → 整天
        2026-12-13 17:05   2026/12/13 17:05   2026年12月13日 17:05
    留空 → (0, True)，0 就是「不限」。
    写错了 → (0, False)，调用方据此提示，不会把错字悄悄当成不限。
    """
    t = (s or "").strip()
    if not t:
        return 0, True
    t = (t.replace("/", "-").replace(".", "-")
          .replace("年", "-").replace("月", "-").replace("日", " "))
    t = re.sub(r"[\sT]+", " ", t).strip().strip("-").strip()
    m = re.match(r"^(\d{4})(?:-(\d{1,2}))?(?:-(\d{1,2}))?"
                 r"(?:\s+(\d{1,2}):(\d{1,2})(?::(\d{1,2}))?)?$", t)
    if not m:
        return 0, False
    y, mo, d, hh, mi, ss = m.groups()
    y = int(y)
    if y < 1970 or y > 2100:
        return 0, False
    has_mo, has_d = mo is not None, d is not None
    mo = int(mo) if has_mo else (12 if end else 1)
    if not 1 <= mo <= 12:
        return 0, False
    d = int(d) if has_d else (_dim(y, mo) if end else 1)
    if not 1 <= d <= _dim(y, mo):
        return 0, False
    if hh is None:
        hh, mi, ss = (23, 59, 59) if end else (0, 0, 0)
    else:
        hh = int(hh)
        mi = int(mi or 0)
        ss = int(ss) if ss is not None else (59 if end else 0)
        if not (0 <= hh <= 23 and 0 <= mi <= 59 and 0 <= ss <= 59):
            return 0, False
    try:
        return int(time.mktime((y, mo, d, hh, mi, ss, 0, 0, -1))), True
    except Exception:
        return 0, False


def parse_date(s, end=False):
    """留空或写错都返回 0（＝不限）；要区分这两种情况用 parse_date_ok()"""
    ts, _ok = parse_date_ok(s, end)
    return ts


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


class DatePicker(tk.Toplevel):
    """点日期框旁边的小箭头弹出来的选择器

    · 年 / 月 / 日 / 时 / 分 五档，每档都能留「不限」
    · 从左边开始留空，右边选了也没意义 —— 下方实时预览会告诉你会写成什么
    · 选完只是把字符串写回输入框，跟手打完全等价，随时可以再手改
    """

    BACK_YEARS = 20          # 往前列多少年（喜马拉雅 2012 年就有节目）

    def __init__(self, master, var, widget, on_close=None):
        super().__init__(master)
        self.withdraw()
        self.var = var
        self.on_close = on_close
        self.overrideredirect(True)          # 不要标题栏，做成贴着输入框的小浮层
        self.configure(bg=LINE)
        self._v = {k: tk.StringVar(value=tr("不限"))
                   for k in ("y", "mo", "d", "h", "mi")}
        self._mb = {}
        self._menus = {}
        self._build()
        self._load(var.get() or "")
        self._place(widget)
        self.deiconify()
        try:
            self.lift()
            self.focus_force()
        except Exception:
            pass
        self.bind("<Escape>", lambda e: self.close())

    # ---------- 界面 ----------
    def _build(self):
        box = tk.Frame(self, bg=PANEL, padx=10, pady=9)
        box.pack(padx=1, pady=1)

        grid = tk.Frame(box, bg=PANEL)
        grid.pack()
        cols = (("年", "y", 6), ("月", "mo", 4), ("日", "d", 4),
                ("时", "h", 4), ("分", "mi", 4))
        for i, (label, key, w) in enumerate(cols):
            tk.Label(grid, text=tr(label), bg=PANEL, fg=MUTED,
                     font=FONT_S).grid(row=0, column=i, sticky="w", padx=(0 if i == 0 else 6, 0))
            self._drop(grid, key, w).grid(row=1, column=i, sticky="ew",
                                          padx=(0 if i == 0 else 6, 0), pady=(2, 0))

        self._prev = tk.Label(box, text="", bg=PANEL, fg=CYAN, font=FONT_S, anchor="w")
        self._prev.pack(fill="x", pady=(8, 0))

        brow = tk.Frame(box, bg=PANEL)
        brow.pack(fill="x", pady=(7, 0))
        for txt, cmd in ((tr("不限"), self._clear), (tr("今天"), self._today)):
            tk.Button(brow, text=txt, command=cmd, bg=BTN, fg=FG, font=FONT_S,
                      relief="flat", bd=0, padx=10, pady=3, cursor="hand2",
                      activebackground=PANEL2, activeforeground=CYAN,
                      highlightthickness=0).pack(side="left", padx=(0, 6))
        tk.Button(brow, text=tr("确定"), command=self._ok, bg=BTN, fg=CYAN,
                  font=FONT_S, relief="flat", bd=0, padx=14, pady=3, cursor="hand2",
                  activebackground=PANEL2, activeforeground=HOVER,
                  highlightthickness=0).pack(side="right")

    def _drop(self, parent, key, width):
        """一个下拉：Menubutton + Menu，颜色完全跟着主题走"""
        mb = tk.Menubutton(parent, textvariable=self._v[key], bg=PANEL2, fg=FG,
                           font=FONT_S, relief="flat", bd=0, width=width,
                           anchor="w", padx=5, pady=3, cursor="hand2",
                           activebackground=BTN, activeforeground=CYAN,
                           highlightthickness=1, highlightbackground=LINE,
                           direction="below", indicatoron=True)
        m = tk.Menu(mb, tearoff=0, bg=PANEL2, fg=FG, font=FONT_S,
                    activebackground=CYAN, activeforeground=BG, bd=0)
        mb["menu"] = m
        self._mb[key] = mb
        self._menus[key] = m
        self._fill(key)
        return mb

    def _values(self, key):
        now = time.localtime()
        if key == "y":
            ys = list(range(now.tm_year, now.tm_year - self.BACK_YEARS, -1))
            return [tr("不限")] + [str(y) for y in ys]
        if key == "mo":
            return [tr("不限")] + ["%02d" % i for i in range(1, 13)]
        if key == "d":
            return [tr("不限")] + ["%02d" % i for i in range(1, self._days() + 1)]
        if key == "h":
            return [tr("不限")] + ["%02d" % i for i in range(0, 24)]
        return [tr("不限")] + ["%02d" % i for i in range(0, 60)]

    def _days(self):
        """当前选中的年月有几天；年月都没选就按 31 天列，确定时再校验"""
        y, mo = self._v["y"].get(), self._v["mo"].get()
        try:
            if mo != tr("不限"):
                return _dim(int(y), int(mo))
        except Exception:
            pass
        return 31

    def _fill(self, key):
        m = self._menus[key]
        m.delete(0, "end")
        cur = self._v[key].get()
        vals = self._values(key)
        for v in vals:
            m.add_command(label=v, command=(lambda k=key, x=v: self._set(k, x)))
        if cur not in vals:
            self._v[key].set(vals[0])

    def _set(self, key, val):
        self._v[key].set(val)
        if key in ("y", "mo"):        # 换了年月，日的范围跟着变（2 月只有 28 天）
            self._fill("d")
        self._preview()

    def _clear(self):
        for k in self._v:
            self._v[k].set(tr("不限"))
        self._fill("d")
        self._preview()

    def _today(self):
        now = time.localtime()
        self._v["y"].set(str(now.tm_year))
        self._v["mo"].set("%02d" % now.tm_mon)
        self._fill("d")
        self._v["d"].set("%02d" % now.tm_mday)
        self._v["h"].set(tr("不限"))
        self._v["mi"].set(tr("不限"))
        self._preview()

    # ---------- 组装 ----------
    def _text(self):
        N = tr("不限")
        y = self._v["y"].get()
        if y == N:
            return ""
        out = y
        mo = self._v["mo"].get()
        if mo == N:
            return out
        out += "-" + mo
        d = self._v["d"].get()
        if d == N:
            return out
        out += "-" + d
        h = self._v["h"].get()
        if h != N:
            mi = self._v["mi"].get()
            out += " %s:%s" % (h, "00" if mi == N else mi)
        return out

    def _preview(self):
        t = self._text()
        self._prev.configure(text=tr("结果：%s（留空＝不限）") % (t or tr("不限")),
                             fg=CYAN if t else MUTED)

    def _load(self, text):
        """把输入框里已有的字符串读回下拉，方便在原有基础上改"""
        N = tr("不限")
        t = (text or "").strip()
        t = (t.replace("/", "-").replace(".", "-")
              .replace("年", "-").replace("月", "-").replace("日", " "))
        t = re.sub(r"[\sT]+", " ", t).strip().strip("-").strip()
        m = re.match(r"^(\d{4})(?:-(\d{1,2}))?(?:-(\d{1,2}))?"
                     r"(?:\s+(\d{1,2}):(\d{1,2}))?$", t)
        if m:
            y, mo, d, hh, mi = m.groups()
            self._v["y"].set(y)
            self._v["mo"].set("%02d" % int(mo) if mo else N)
            self._fill("d")
            self._v["d"].set("%02d" % int(d) if d else N)
            self._v["h"].set("%02d" % int(hh) if hh else N)
            self._v["mi"].set("%02d" % int(mi) if mi else N)
        self._preview()

    # ---------- 收尾 ----------
    def _ok(self):
        self.var.set(self._text())
        self.close()

    def close(self):
        try:
            if self.on_close:
                self.on_close()
        except Exception:
            pass
        try:
            self.destroy()
        except Exception:
            pass

    def _place(self, widget):
        self.update_idletasks()
        try:
            x = widget.winfo_rootx()
            y = widget.winfo_rooty() + widget.winfo_height() + 3
        except Exception:
            x = y = 200
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        if x + w > sw - 8:
            x = max(0, sw - 8 - w)
        if y + h > sh - 48:                     # 下面放不下就翻到上面去
            try:
                y = widget.winfo_rooty() - h - 3
            except Exception:
                y = max(0, sh - 48 - h)
        self.geometry("+%d+%d" % (max(0, x), max(0, y)))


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
        self.title(tr("抖音账号库 · %s") % APP_TITLE)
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
        tk.Label(head, text=tr("抖音账号库"), bg=PANEL, fg=CYAN,
                 font=FONT_B).pack(side="left")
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
        self.title(tr("抖音作品库 · %s") % APP_TITLE)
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
        tk.Label(head, text=tr("抖音作品库"), bg=PANEL, fg=CYAN,
                 font=FONT_B).pack(side="left")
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


# ---------- 下载历史 ----------
# 来源的中文叫法。显示时再套一次 tr()，英文界面下就跟着变
_SRC_LABEL = {SRC_DOUYIN: "抖音", SRC_BILI: "B站", SRC_XM: "喜马拉雅"}
_KIND_LABEL = {"audio": "音频", "video": "视频", "image": "图片"}


def _when(ts):
    """今年的只写月日，跨年的带上年份 —— 一列里能省下 5 个字宽"""
    try:
        t = time.localtime(int(ts))
    except Exception:
        return ""
    if t.tm_year == time.localtime().tm_year:
        return time.strftime("%m-%d %H:%M", t)
    return time.strftime("%Y-%m-%d", t)


class HistoryWindow(tk.Toplevel):
    """下载历史：下过的每一条都留了档

    三件事是别处做不到的：
      · 按来源 / 类型 / 时间 / 关键词（标题、专辑、文件名、条目 ID）翻旧账
      · 「按专辑看」把磁盘上散着的文件夹收成一棵：一个合集 / 专辑 / 账号一行
      · 文件被挪走或删掉的行标「已丢失」—— 它是「下过什么」的账本，
        不是「磁盘上有什么」的清单，两件事不一样
    """

    COLS = (("t", "完成时间", 96, "center"),
            ("src", "来源", 70, "center"),
            ("kind", "类型", 64, "center"),
            ("title", "标题", 320, "w"),
            ("album", "专辑 / 合集", 168, "w"),
            ("size", "大小", 76, "e"),
            ("st", "状态", 62, "center"))

    # 专辑视图列更少：专辑名和单集标题都放在 #0 那一列，否则同一句话要说三遍。
    # 「条数 / 类型」共用一列：父行是「3 条」，子行是「音频」。
    ACOLS = (("t", "完成时间", 100, "center"),
             ("src", "来源", 80, "center"),
             ("n", "条数 / 类型", 100, "center"),
             ("size", "大小", 86, "e"),
             ("st", "状态", 110, "center"))

    LIMIT = 3000          # 一屏最多摆这么多行，再多翻不动也没意义

    def __init__(self, app):
        tk.Toplevel.__init__(self, app.root)
        self.app = app
        self.hist = app.hist
        self.title(tr("下载历史 · %s") % APP_TITLE)
        self.configure(bg=BG)
        try:
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
            w, h = min(1180, sw - 80), min(720, sh - 120)
            self.geometry("%dx%d+%d+%d" % (w, h, max(20, (sw - w) // 2),
                                           max(20, (sh - h) // 2)))
        except Exception:
            self.geometry("1100x660")
        self.minsize(900, 500)
        self.transient(app.root)

        self.src = ""                 # "" = 全部
        self.kind = ""
        self.view = tk.StringVar(value="detail")
        self._view_btns = {}
        self._src_btns = {}
        self._kind_btns = {}
        self._days = 0
        self._rows = []
        self._idx = {}
        self._grp = {}
        self.missing = 0
        self._build()
        self.refresh()

    # ---------- 界面 ----------
    def _style(self):
        try:
            st = ttk.Style()
            try:
                st.theme_use("default")
            except Exception:
                pass
            st.configure("Hist.Treeview", background=PANEL2, fieldbackground=PANEL2,
                         foreground=FG, rowheight=26, borderwidth=0, font=FONT_S)
            st.configure("Hist.Treeview.Heading", background=PANEL, foreground=CYAN,
                         font=FONT_S, relief="flat", borderwidth=0, padding=(6, 6))
            st.map("Hist.Treeview",
                   background=[("selected", CYAN)], foreground=[("selected", ON_ACCENT)])
            st.configure("Hist.Vertical.TScrollbar", background=SB, troughcolor=PANEL2,
                         bordercolor=PANEL2, arrowcolor=SB_ARROW, darkcolor=SB,
                         lightcolor=SB, gripcount=0, arrowsize=12, width=10)
            st.map("Hist.Vertical.TScrollbar",
                   background=[("active", SB_ACT), ("pressed", CYAN)])
        except Exception:
            pass

    def _build(self):
        self._style()
        wrap = tk.Frame(self, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        wrap.pack(fill="both", expand=True, padx=12, pady=12)

        head = tk.Frame(wrap, bg=PANEL)
        head.pack(fill="x", padx=12, pady=(10, 6))
        tk.Label(head, text=tr("下载历史"), bg=PANEL, fg=CYAN, font=FONT_B).pack(side="left")
        self.stat = tk.Label(head, text="", bg=PANEL, fg=MUTED, font=FONT_S)
        self.stat.pack(side="left", padx=10)
        tk.Button(head, text=tr("清空历史"), command=self.clear_all, bg=PANEL2, fg=MUTED,
                  relief="flat", bd=0, font=FONT_S, cursor="hand2", padx=9, pady=3,
                  activebackground=BTN, activeforeground=FG,
                  highlightthickness=0).pack(side="right")

        # ---- 第一排：来源 + 视图 ----
        r1 = tk.Frame(wrap, bg=PANEL)
        r1.pack(fill="x", padx=12)
        tk.Label(r1, text=tr("来源"), bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left")
        for val, txt in (("", tr("全部")), (SRC_DOUYIN, tr("抖音")),
                         (SRC_BILI, tr("B站")), (SRC_XM, tr("喜马拉雅"))):
            b = self._seg(r1, txt, lambda v=val: self._set_src(v))
            b.pack(side="left", padx=(6, 0))
            self._src_btns[val] = b
        for val, txt in (("album", tr("按专辑")), ("detail", tr("明细"))):
            b = self._seg(r1, txt, lambda v=val: self._set_view(v))
            b.pack(side="right", padx=(6, 0))
            self._view_btns[val] = b

        # ---- 第二排：搜索框占中间，类型 / 时间 / 清空贴右边 ----
        r2 = tk.Frame(wrap, bg=PANEL)
        r2.pack(fill="x", padx=12, pady=(7, 0))
        tk.Label(r2, text=tr("搜"), bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left")
        self.kw_var = tk.StringVar()
        e = tk.Entry(r2, textvariable=self.kw_var, bg=PANEL2, fg=FG, insertbackground=CYAN,
                     relief="flat", bd=0, font=FONT, highlightthickness=1,
                     highlightbackground=LINE, highlightcolor=CYAN)
        e.pack(side="left", fill="x", expand=True, padx=(6, 8), ipady=4)
        e.bind("<KeyRelease>", lambda ev: self.refresh())
        self._entry = e
        # 右对齐的这几个要逆着 pack，屏幕上才是「类型 → 各档 → 时间 → 清空」的正序
        tk.Button(r2, text=tr("清空"), command=self._clear_filter,
                  bg=PANEL2, fg=FG, relief="flat", bd=0, font=FONT_S, cursor="hand2",
                  padx=9, pady=4, highlightthickness=0).pack(side="right", padx=(8, 0))
        self.days_mb = self._time_drop(r2)
        self.days_mb.pack(side="right", padx=(10, 0))
        for val, txt in (("image", tr("图片")), ("video", tr("视频")),
                         ("audio", tr("音频")), ("", tr("全部"))):
            b = self._seg(r2, txt, lambda v=val: self._set_kind(v))
            b.pack(side="right", padx=(5, 0))
            self._kind_btns[val] = b
        tk.Label(r2, text=tr("类型"), bg=PANEL, fg=MUTED,
                 font=FONT_S).pack(side="right", padx=(12, 0))

        # 空账本时这行字会改成引导语 —— 第一次打开就是空表，得说清楚下一步点哪儿
        self._hint = tk.Label(wrap, text="", bg=PANEL, fg=DIM, font=FONT_S, anchor="w")
        self._hint.pack(fill="x", padx=12, pady=(5, 6))
        self._hint_full = tr("下载成功时自动记一笔；双击一行打开文件，"
                             "按 Delete 只删这条记录、不动磁盘上的文件")
        self._hint_empty = tr("还没有记录。下一条下载成功就会自动进来；"
                              "这一版之前下过的，点右下角「扫描补录」，按文件名补回来")

        # ---- 表格：明细 / 按专辑 两棵树，切的时候换 ----
        self.box_detail = tk.Frame(wrap, bg=PANEL2, highlightthickness=1,
                                   highlightbackground=LINE)
        self.box_album = tk.Frame(wrap, bg=PANEL2, highlightthickness=1,
                                  highlightbackground=LINE)
        self.box_detail.pack(fill="both", expand=True, padx=12)
        self.tree = self._make_tree(self.box_detail, show="headings")
        self.atree = self._make_tree(self.box_album, show="tree headings",
                                     cols=self.ACOLS, tree_w=420)
        for tv in (self.tree, self.atree):
            tv.tag_configure("lost", foreground=DIM)
            tv.tag_configure("grp", foreground=CYAN)
            tv.bind("<Double-1>", lambda ev, t=tv: self._on_double(t))
            tv.bind("<Button-3>", self._on_right)
            tv.bind("<Delete>", lambda ev: self._remove())
            tv.bind("<Return>", lambda ev, t=tv: self._on_double(t))

        # ---- 底栏 ----
        bar = tk.Frame(wrap, bg=PANEL)
        bar.pack(fill="x", padx=12, pady=(8, 12))
        self._bar = bar
        self._b(bar, tr("打开文件"), self.open_file, "primary").pack(side="left")
        self._b(bar, tr("打开所在目录"), self.open_dir, "normal").pack(side="left", padx=6)
        self._b(bar, tr("打开原页面"), self.open_page, "normal").pack(side="left")
        self._b(bar, tr("复制标题"), self.copy_title, "normal").pack(side="left", padx=6)
        self._b(bar, tr("转成 MP3"), self.to_mp3, "normal").pack(side="left", padx=(0, 6))
        self._b(bar, tr("刷新"), self.refresh, "ghost").pack(side="right")
        self._b(bar, tr("导出 CSV"), self.export_csv, "normal").pack(side="right", padx=6)
        self._b(bar, tr("扫描补录"), self.scan, "normal").pack(side="right")

        self._paint()
        self._show_tree()

    def _seg(self, parent, text, cmd):
        """一排小开关，选中的那个是实心的"""
        return tk.Button(parent, text=text, command=cmd, bg=BTN, fg=FG, font=FONT_S,
                         relief="flat", bd=0, padx=10, pady=3, cursor="hand2",
                         activebackground=PANEL2, activeforeground=CYAN,
                         highlightthickness=0)

    def _b(self, parent, text, cmd, kind="normal"):
        bg = {"normal": BTN, "primary": CYAN, "ghost": PANEL2}[kind]
        fg = ON_ACCENT if kind == "primary" else FG
        return tk.Button(parent, text=text, command=cmd, bg=bg, fg=fg,
                         activebackground=bg, activeforeground=fg, relief="flat", bd=0,
                         font=FONT_B if kind == "primary" else FONT_S,
                         cursor="hand2", padx=12, pady=6, highlightthickness=0)

    def _time_drop(self, parent):
        """时间范围：够用的几档，不做日历——翻旧账时没人按小时找

        indicatoron=False + 自己画一个 ▾：tk 默认那个三角在浅色主题下
        渲染成一条横杠，看着像未完成的控件。
        """
        mb = tk.Menubutton(parent, text=tr("不限时间") + " ▾", bg=PANEL2, fg=FG,
                           font=FONT_S, relief="flat", bd=0, padx=8, pady=4, cursor="hand2",
                           activebackground=BTN, activeforeground=CYAN,
                           highlightthickness=1, highlightbackground=LINE,
                           direction="below", indicatoron=False)
        m = tk.Menu(mb, tearoff=0, bg=PANEL2, fg=FG, font=FONT_S,
                    activebackground=CYAN, activeforeground=BG, bd=0)
        mb["menu"] = m
        for days, txt in ((0, tr("不限时间")), (1, tr("今天")),
                          (7, tr("最近 7 天")), (30, tr("最近 30 天")),
                          (365, tr("今年 / 一年内"))):
            m.add_command(label=txt,
                          command=lambda d=days, t=txt: self._set_days(d, t + " ▾"))
        return mb

    def _make_tree(self, parent, show="headings", cols=None, tree_w=0):
        cols = cols or self.COLS
        tv = ttk.Treeview(parent, columns=[c[0] for c in cols], show=show,
                          style="Hist.Treeview", selectmode="extended")
        for key, title, w, anchor in cols:
            tv.heading(key, text=tr(title), anchor=anchor)
            tv.column(key, width=w, anchor=anchor, stretch=(key == "title"))
        if tree_w:
            tv.heading("#0", text=tr("标题 / 专辑"), anchor="w")
            tv.column("#0", width=tree_w, anchor="w", stretch=True)
        sb = ttk.Scrollbar(parent, command=tv.yview, style="Hist.Vertical.TScrollbar")
        tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        tv.pack(side="left", fill="both", expand=True, padx=(2, 0), pady=2)
        return tv

    def _paint(self):
        """把「当前选中」画成实心 —— 光靠颜色深浅分不出来"""
        def paint(d, cur):
            for k, b in d.items():
                on = (k == cur)
                b.configure(bg=CYAN if on else BTN, fg=ON_ACCENT if on else FG,
                            activebackground=CYAN if on else PANEL2,
                            activeforeground=ON_ACCENT if on else CYAN)
        paint(self._src_btns, self.src)
        paint(self._kind_btns, self.kind)
        paint(self._view_btns, self.view.get())

    def _show_tree(self):
        album = (self.view.get() == "album")
        for w in (self.box_detail, self.box_album):
            w.pack_forget()
        # before=self._bar：表格必须留在按钮栏上面。后 pack 的控件会排到更下方，
        # 这个顺序错了就是「按钮在表格上方」，2.4.5 第一版正是这么错的
        (self.box_album if album else self.box_detail).pack(
            fill="both", expand=True, padx=12, before=self._bar)

    # ---------- 筛选 ----------
    def _set_src(self, v):
        self.src = v
        self._paint()
        self.refresh()

    def _set_kind(self, v):
        self.kind = v
        self._paint()
        self.refresh()

    def _set_days(self, days, txt):
        self._days = days
        self.days_mb.configure(text=txt)
        self.refresh()

    def _set_view(self, v):
        self.view.set(v)
        self._paint()
        self._show_tree()
        self.refresh()

    def _clear_filter(self):
        self.src, self.kind, self._days = "", "", 0
        self.kw_var.set("")
        self.days_mb.configure(text=tr("不限时间") + " ▾")
        self._paint()
        self.refresh()

    def _since(self):
        if not self._days:
            return 0
        return int(time.time()) - self._days * 86400

    # ---------- 刷新 ----------
    def refresh(self):
        rows = self.hist.rows(self.src, self.kind, self.kw_var.get().strip(), self._since())
        total = len(rows)
        shown = rows[:self.LIMIT]
        self._rows = shown
        self._idx = {k: r for k, r in rows}
        self._grp = {}
        self.missing = 0
        if self.view.get() == "album":
            self._fill_album()
        else:
            self._fill_detail(shown)
        size = sum(int(r.get("size") or 0) for _k, r in shown)
        # 一条都没有时别写「0 KB」，那句话看着像文件是空的
        txt = (tr("共 %d 条 · %s") % (total, _mb(size))) if size else (tr("共 %d 条") % total)
        if total > len(shown):
            txt += tr("　（只显示最近 %d 条）") % len(shown)
        if self.missing:
            txt += tr("　· %d 个文件已不在盘上") % self.missing
        self.stat.configure(text=txt)
        try:
            if total:
                self._hint.configure(text=self._hint_full, fg=DIM)
            else:
                self._hint.configure(text=self._hint_empty, fg=CYAN)
        except Exception:
            pass

    def _missing_of(self, r):
        p = r.get("path") or ""
        return not (p and os.path.exists(p))

    def _fill_detail(self, rows):
        self.tree.delete(*self.tree.get_children())
        self.missing = 0
        for k, r in rows:
            lost = self._missing_of(r)
            if lost:
                self.missing += 1
            sz = r.get("size") or 0
            self.tree.insert("", "end", iid=k, tags=("lost",) if lost else (),
                             values=(_when(r.get("t")),
                                     tr(_SRC_LABEL.get(r.get("src"), "")) or "—",
                                     tr(_KIND_LABEL.get(r.get("kind"), "")) or "—",
                                     r.get("title") or tr("（无标题）"),
                                     r.get("album") or "—",
                                     _mb(sz) if sz else "—",
                                     tr("已丢失") if lost else tr("在盘")))

    def _fill_album(self):
        self.atree.delete(*self.atree.get_children())
        for i, (src, album, n, size, last, items) in enumerate(
                self.hist.albums(self.src, self.kind, self.kw_var.get().strip(),
                                 self._since())):
            miss = sum(1 for _k, r in items if self._missing_of(r))
            self.missing += miss
            gid = "g:%d" % i
            self._grp[gid] = [r for _k, r in items]
            self.atree.insert("", "end", iid=gid, open=False, tags=("grp",),
                              text=album,
                              values=(_when(last), tr(_SRC_LABEL.get(src, "")) or "—",
                                      tr("%d 条") % n, _mb(size),
                                      tr("%d 个丢失") % miss if miss else tr("都在")))
            for key, r in items:
                lost = self._missing_of(r)
                sz = r.get("size") or 0
                self.atree.insert(gid, "end", iid="r:" + key,
                                  tags=("lost",) if lost else (),
                                  text=r.get("title") or tr("（无标题）"),
                                  values=(_when(r.get("t")),
                                          tr(_SRC_LABEL.get(r.get("src"), "")) or "—",
                                          tr(_KIND_LABEL.get(r.get("kind"), "")) or "—",
                                          _mb(sz) if sz else "—",
                                          tr("已丢失") if lost else tr("在盘")))

    # ---------- 选中项 ----------
    def _tree(self):
        return self.atree if self.view.get() == "album" else self.tree

    def _sel(self):
        """返回 (iid, rec)；父行返回 (iid, None)，没选中返回 (None, None)"""
        tv = self._tree()
        sel = tv.selection()
        if not sel:
            return None, None
        iid = sel[0]
        if iid.startswith("g:"):
            return iid, None
        k = iid[2:] if iid.startswith("r:") else iid
        return iid, self._idx.get(k)

    def _album_members(self, iid):
        return self._grp.get(iid) or []

    def _on_double(self, tv):
        iid, rec = self._sel()
        if not iid:
            return
        if rec is None:
            self.open_dir()
        else:
            self.open_file()

    # ---------- 动作 ----------
    def open_file(self):
        iid, r = self._sel()
        if not iid:
            return
        if r is None:
            self.open_dir()
            return
        p = r.get("path") or ""
        if p and os.path.exists(p):
            try:
                os.startfile(p)
            except Exception as e:
                messagebox.showerror(tr("打不开"), str(e))
        else:
            messagebox.showinfo(tr("文件不在了"),
                                tr("这条记录的文件已经被移动或删掉了。\n\n原路径：\n%s")
                                % (p or tr("（没记录）")))

    def open_dir(self):
        iid, r = self._sel()
        if not iid:
            return
        if r is None:
            members = self._album_members(iid)
            p = ""
            for m in members:
                q = m.get("path") or ""
                if q and os.path.exists(q):
                    p = q
                    break
            if not p and members:
                p = members[0].get("path") or ""
        else:
            p = r.get("path") or ""
        d = os.path.dirname(p) if p else ""
        if d and os.path.isdir(d):
            try:
                # 先在资源管理器里选中这个文件，比只打开文件夹好找
                if p and os.path.exists(p):
                    import subprocess
                    subprocess.Popen(["explorer", "/select,%s" % p.replace("/", "\\")])
                else:
                    os.startfile(d)
            except Exception as e:
                messagebox.showerror(tr("打不开"), str(e))
        else:
            messagebox.showinfo(tr("目录不在"), tr("文件夹已经不存在了：\n%s")
                                % (d or tr("（没记录）")))

    def open_page(self):
        iid, r = self._sel()
        if not iid or r is None:
            return
        u = (r.get("page") or "").strip()
        if not u:
            messagebox.showinfo(tr("没有原页面"),
                                tr("这条是扫描磁盘补录的，当时没记页面地址。"))
            return
        self.app._open_url(u)

    def copy_title(self):
        iid, r = self._sel()
        if not iid:
            return
        if r is None:
            txt = self.atree.item(iid, "text")
        else:
            txt = r.get("title") or ""
        if not txt:
            return
        self.clipboard_clear()
        self.clipboard_append(txt)
        self.app.log(tr("已复制标题：%s") % (txt[:40] + ("…" if len(txt) > 40 else "")))

    def copy_link(self):
        """复制原页面地址不清空账本、也不重下 —— 只是把地址给用户，
        粘进添加框就能重新下一条（B 站 / 喜马拉雅都认自己的页面地址）"""
        iid, r = self._sel()
        if not iid or r is None:
            return
        u = (r.get("page") or "").strip()
        if not u:
            messagebox.showinfo(tr("没有原页面"),
                                tr("这条是扫描磁盘补录的，当时没记页面地址。"))
            return
        self.clipboard_clear()
        self.clipboard_append(u)
        self.app.log(tr("已复制页面地址：%s") % u)

    def _on_right(self, ev):
        tv = ev.widget
        row = tv.identify_row(ev.y)
        if row:
            tv.selection_set(row)
        _, r = self._sel()
        m = tk.Menu(self, tearoff=0, bg=PANEL2, fg=FG, font=FONT_S,
                    activebackground=CYAN, activeforeground=BG, bd=0)
        if r is None:
            m.add_command(label=tr("打开专辑目录"), command=self.open_dir)
            m.add_command(label=tr("复制专辑名"), command=self.copy_title)
        else:
            m.add_command(label=tr("打开文件"), command=self.open_file)
            m.add_command(label=tr("打开所在目录"), command=self.open_dir)
            m.add_command(label=tr("打开原页面"), command=self.open_page)
            m.add_command(label=tr("复制标题"), command=self.copy_title)
            # 文件丢了想重下：复制地址，粘进上面的添加框就行（B 站 / 喜马拉雅都认）
            m.add_command(label=tr("复制页面地址"), command=self.copy_link)
            if r.get("kind") in ("audio", "video"):
                m.add_command(label=tr("转成 MP3"), command=self.to_mp3)
            m.add_separator()
            m.add_command(label=tr("删除这条记录"), command=self._remove)
        try:
            m.tk_popup(ev.x_root, ev.y_root)
        finally:
            m.grab_release()

    def to_mp3(self):
        """把选中的音频 / 视频转成 MP3（先得装组件，没装就弹「怎么装」）"""
        tv = self._tree()
        recs = []
        for iid in tv.selection():
            if iid.startswith("g:"):
                continue
            k = iid[2:] if iid.startswith("r:") else iid
            r = self._idx.get(k)
            if r:
                recs.append(r)
        if not recs:
            messagebox.showinfo(tr("先选一条"),
                                tr("先在表格里选要转的那几条（按住 Ctrl 可以多选）。"),
                                parent=self)
            return
        if not codec.find():
            self.app.open_codec()
            return
        n = sum(1 for r in recs
                if self.app._queue_transcode(r.get("path") or "",
                                             r.get("kind") or "", manual=True))
        if n:
            self.app.log(tr("已排进转码队列 %d 条") % n)

    def _remove(self):
        tv = self._tree()
        sel = [i for i in tv.selection() if not i.startswith("g:")]
        if not sel:
            return
        keys = [i[2:] if i.startswith("r:") else i for i in sel]
        if not messagebox.askyesno(tr("删除记录"),
                                   tr("删掉 %d 条下载记录？\n\n只删这份账，"
                                      "磁盘上的文件一个都不动。") % len(keys)):
            return
        for k in keys:
            try:
                self.hist.remove(k)
            except Exception:
                pass
        self.app.log(tr("已从下载历史里删掉 %d 条记录（文件没动）") % len(keys))
        self.refresh()

    def clear_all(self):
        if not messagebox.askyesno(tr("清空历史"),
                                   tr("把所有下载记录都清掉？\n\n只删这份账，"
                                      "磁盘上的文件一个都不动。")):
            return
        self.hist.clear()
        self.app.log(tr("下载历史已清空（文件没动）"))
        self.refresh()

    def export_csv(self):
        if not self._rows:
            messagebox.showinfo(tr("还没有记录"), tr("这个筛选下一条都没有。"))
            return
        p = filedialog.asksaveasfilename(
            title=tr("导出下载历史"), defaultextension=".csv",
            initialfile=tr("下载历史.csv"), filetypes=[(tr("CSV 表格"), "*.csv")])
        if not p:
            return
        try:
            n = self.hist.export_csv(p, self._rows)
            self.app.log(tr("已导出 %d 条下载记录 → %s") % (n, p))
            messagebox.showinfo(tr("导出好了"), tr("共 %d 条，存到：\n%s") % (n, p))
        except Exception as e:
            messagebox.showerror(tr("导出失败"), str(e))

    def scan(self):
        """扫下载目录，把这一版之前下过的补进来"""
        d = ""
        try:
            d = (self.app.dir_var.get() or "").strip()
        except Exception:
            d = ""
        if not d:
            d = getattr(self.app, "download_dir", "") or default_download_dir()
        if not messagebox.askyesno(
                tr("扫描补录"),
                tr("扫描这个目录里已经下过的文件，补进历史：\n\n%s\n\n"
                   "只按文件名反推（日期 + 标题），不会改动任何文件。") % d):
            return
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            added, files = self.hist.scan(d, log=self.app.log)
            self.app.log(tr("扫描 %d 个文件，补录 %d 条") % (files, added))
            if not added:
                messagebox.showinfo(tr("扫描完成"),
                                    tr("看了 %d 个文件，没有新的可补（要么都记过了，"
                                       "要么这个目录下没有抖音 / B站 / 喜马拉雅的文件）。")
                                    % files)
        except Exception as e:
            messagebox.showerror(tr("扫描出错"), str(e))
        finally:
            try:
                self.configure(cursor="")
            except Exception:
                pass
        self.refresh()



class CodecWindow(tk.Toplevel):
    """转码组件：内置在 exe 里，第一次转码时自己解出来

    做成窗口而不是弹窗，因为这里要说清三件事：现在什么状态、解到哪儿去了、
    解不出来的时候怎么手动补一个。「重新检测」放这儿 —— 放完文件能自己验。
    这里不替用户下任何东西，只把发布页打开（跟「检查更新」一个口径）。
    """

    def __init__(self, app):
        tk.Toplevel.__init__(self, app.root)
        self.app = app
        self.title(tr("转成 MP3 · 组件"))
        self.configure(bg=PANEL)
        self.transient(app.root)
        self.resizable(False, False)
        self._build()
        self.refresh()
        self._center()

    def _build(self):
        wrap = tk.Frame(self, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        wrap.pack(fill="both", expand=True, padx=12, pady=12)
        body = tk.Frame(wrap, bg=PANEL)
        body.pack(fill="both", expand=True, padx=16, pady=(14, 12))

        tk.Label(body, text=tr("转码组件是内置的"), bg=PANEL, fg=CYAN,
                 font=FONT_T, anchor="w").pack(fill="x")
        tk.Label(body, text=tr("这个软件自带 ffmpeg（约 100 MB），第一次转码时自动解到"
                              "下面这个目录，只做一次；之后完全离线也能转。"),
                 bg=PANEL, fg=FG, font=FONT, justify="left", anchor="w",
                 wraplength=540).pack(fill="x", pady=(8, 12))

        self.state = tk.Label(body, text="", bg=PANEL, fg=MUTED, font=FONT_B,
                              anchor="w", justify="left", wraplength=540)
        self.state.pack(fill="x")
        self.where = tk.Label(body, text="", bg=PANEL, fg=DIM, font=MONO, justify="left",
                              anchor="w", wraplength=540)
        self.where.pack(fill="x", pady=(6, 10))

        tk.Label(body, text=tr("要是解不出来（目录只读、被杀毒软件拦了），也可以自己下个 "
                              "ffmpeg，把 ffmpeg.exe 放进上面这个目录，再点「重新检测」。"),
                 bg=PANEL, fg=MUTED, font=FONT_S, justify="left", anchor="w",
                 wraplength=540).pack(fill="x")
        tk.Label(body, text=tr("解包只读自己这个 exe，不联网、不下载、不传任何东西。"),
                 bg=PANEL, fg=DIM, font=FONT_S, justify="left", anchor="w",
                 wraplength=540).pack(fill="x", pady=(8, 0))

        bar = tk.Frame(body, bg=PANEL)
        bar.pack(fill="x", pady=(14, 0))
        self.app._btn(bar, tr("重新检测"), self._recheck, "primary").pack(side="left")
        self.app._btn(bar, tr("建好文件夹并打开"), self._mkdir, "normal").pack(side="left", padx=8)
        self.app._btn(bar, tr("打开下载页"), self._open_page, "ghost").pack(side="left")
        self.app._btn(bar, tr("关闭"), self.close, "ghost").pack(side="right")

    def _center(self):
        try:
            self.update_idletasks()
            w = max(580, self.winfo_reqwidth())
            h = self.winfo_reqheight()
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
            self.geometry("%dx%d+%d+%d" % (w, h, max(20, (sw - w) // 2),
                                           max(30, (sh - h) // 3)))
        except Exception:
            self.geometry("620x420+200+160")

    def refresh(self):
        ff = codec.find()
        try:
            self.where.configure(text=tr("解出来会放在：%s")
                                 % os.path.join(codec.codec_dir(), "ffmpeg.exe"))
        except Exception:
            pass
        try:
            if ff:
                v = codec.version()
                self.state.configure(
                    fg=GREEN,
                    text=(tr("已经好了：ffmpeg %s") % v) if v else tr("已经好了"))
            elif codec.has_payload():
                self.state.configure(fg=MUTED, text=tr("还没解出来 · 第一次转码时自动就位"))
            else:
                self.state.configure(fg=MUTED,
                                     text=tr("这个位置没带组件（源码运行时就是这样）"))
        except Exception:
            pass

    # ---------- 三个动作 ----------
    def _open_page(self):
        self.app._open_url(RELEASES_URL)

    def _mkdir(self):
        """把 codec 目录先建出来并打开 —— 用户不用自己找路径、不用怕建错层级"""
        d = codec.codec_dir()
        try:
            os.makedirs(d, exist_ok=True)
            os.startfile(d)
            self.app.log(tr("已建好组件目录：%s") % d)
        except Exception as e:
            messagebox.showerror(tr("建不了这个目录"), str(e), parent=self)
        self.refresh()

    def _recheck(self):
        codec.find(refresh=True)
        codec.version(refresh=True)
        self.refresh()
        try:
            self.app._paint_codec()
        except Exception:
            pass
        ff = codec.find()
        self.app.log(tr("重新检测转码组件：%s") % (ff or tr("还是没有")))

    def close(self):
        try:
            self.destroy()
        except Exception:
            pass


class TranscodeWindow(tk.Toplevel):
    """批量转码：把本地已有的 M4A / MP4 / FLAC 压成 MP3（64K 起）

    这就是「瘦音」那件事搬进来 —— 下载完想塞车机、想手机省空间，不用再开一个软件。
    队列直接复用下载器的 codec.Transcoder：进度、重名保护、临时文件、组件解包都是现成的。
    原文件一律不动（删原文件这种事不替用户做），这是一条硬规矩。
    """

    def __init__(self, app):
        tk.Toplevel.__init__(self, app.root)
        self.app = app
        self.title(tr("批量转码 · 压成 MP3"))
        self.configure(bg=PANEL)
        self.transient(app.root)
        self.resizable(False, False)
        self.files = []
        self.rows = []                 # [{"src": .., "text": .., "state": 排队/好/坏}]
        self.kbps = 128
        self.out_dir = ""
        self.n_todo = 0
        self.n_ok = 0
        self.n_fail = 0
        self.tc = Transcoder(
            on_start=self._ui(self._on_start),
            on_progress=self._ui(self._on_prog),
            on_done=self._ui(self._on_done),
            on_fail=self._ui(self._on_fail),
            on_prep=self._ui(self._on_prep))
        self._build()
        self._refresh()
        self._center()

    # ---------- 线程 → 界面 ----------
    def _ui(self, fn):
        """工作线程回界面的唯一通道：走 App 的队列，由 pump 在主线程执行

        别用 self.after() —— 从子线程调 Tk 会间歇性抛
        「main thread is not in main loop」，回调就悄悄丢了（进度条永远不动）。
        """
        def wrap(*a):
            try:
                self.app.ui(lambda: self._safe(fn, *a))
            except Exception:
                pass
        return wrap

    def _safe(self, fn, *a):
        try:
            if self.winfo_exists():
                fn(*a)
        except Exception:
            pass

    # ---------- 界面 ----------
    def _build(self):
        wrap = tk.Frame(self, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        wrap.pack(fill="both", expand=True, padx=12, pady=12)
        body = tk.Frame(wrap, bg=PANEL)
        body.pack(fill="both", expand=True, padx=16, pady=(14, 12))

        tk.Label(body, text=tr("把已有的音频压小"), bg=PANEL, fg=CYAN,
                 font=FONT_T, anchor="w").pack(fill="x")
        tk.Label(body, text=tr("选几个文件或一整个文件夹都行：M4A / MP4 / FLAC / OGG / AAC / WAV。"
                              "转好的 MP3 写在源文件旁边（也可以指定一个文件夹），"
                              "原文件一个都不删。全在本机做，不联网。"),
                 bg=PANEL, fg=FG, font=FONT_S, anchor="w", justify="left",
                 wraplength=560).pack(fill="x", pady=(8, 10))

        box = tk.Frame(body, bg=PANEL2, highlightthickness=1, highlightbackground=LINE)
        box.pack(fill="both", expand=True)
        self.lb = tk.Listbox(box, height=7, bg=PANEL2, fg=FG, selectbackground=BTN,
                             selectforeground=FG, bd=0, highlightthickness=0,
                             activestyle="none", font=FONT_S)
        sb = ttk.Scrollbar(box, command=self.lb.yview,
                           style="Dark.Vertical.TScrollbar")
        self.lb.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.lb.pack(side="left", fill="both", expand=True, padx=(6, 0), pady=4)

        r1 = tk.Frame(body, bg=PANEL)
        r1.pack(fill="x", pady=(8, 0))
        self.app._btn(r1, tr("加入文件"), self.add_files, "normal").pack(side="left")
        self.app._btn(r1, tr("加入文件夹"), self.add_folder_pick, "normal").pack(side="left", padx=6)
        self.app._btn(r1, tr("清空"), self.clear, "ghost").pack(side="left")
        self.cnt = tk.Label(r1, text="", bg=PANEL, fg=MUTED, font=FONT_S)
        self.cnt.pack(side="right")

        r2 = tk.Frame(body, bg=PANEL)
        r2.pack(fill="x", pady=(10, 0))
        tk.Label(r2, text=tr("码率"), bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left")
        self.kbps_var = tk.StringVar(value="128")
        for kb in (64, 96, 128, 192, 320):
            tk.Radiobutton(r2, text="%dK" % kb, variable=self.kbps_var, value=str(kb),
                           command=self._on_kbps, bg=PANEL, fg=FG, selectcolor=PANEL2,
                           activebackground=PANEL, activeforeground=CYAN, font=FONT_S,
                           bd=0, highlightthickness=0).pack(side="left", padx=(6, 0))
        # 说明单独一行：跟单选挤一排时右边会被窗口边缘切掉
        self.hint = tk.Label(body, text="", bg=PANEL, fg=DIM, font=FONT_S,
                             anchor="w", justify="left", wraplength=560)
        self.hint.pack(fill="x", pady=(4, 0))

        r3 = tk.Frame(body, bg=PANEL)
        r3.pack(fill="x", pady=(8, 0))
        tk.Label(r3, text=tr("放哪儿"), bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left")
        self.out_var = tk.StringVar(value="near")
        for val, txt in (("near", tr("源文件旁边")), ("pick", tr("指定文件夹"))):
            tk.Radiobutton(r3, text=txt, variable=self.out_var, value=val,
                           command=self._on_out, bg=PANEL, fg=FG, selectcolor=PANEL2,
                           activebackground=PANEL, activeforeground=CYAN, font=FONT_S,
                           bd=0, highlightthickness=0).pack(side="left", padx=(6, 0))
        self.app._btn(r3, tr("选择…"), self.pick_out, "ghost").pack(side="right")
        self.out_lbl = tk.Label(body, text="", bg=PANEL, fg=DIM, font=FONT_S, anchor="w")
        self.out_lbl.pack(fill="x", pady=(2, 0))

        r3b = tk.Frame(body, bg=PANEL)
        r3b.pack(fill="x", pady=(8, 0))
        self.loud_var = tk.BooleanVar(value=False)
        tk.Checkbutton(r3b, text=tr("响度统一（-16 LUFS）"), variable=self.loud_var,
                       bg=PANEL, fg=FG, selectcolor=PANEL2, activebackground=PANEL,
                       activeforeground=CYAN, font=FONT_S, bd=0,
                       highlightthickness=0).pack(side="left")
        tk.Label(r3b, text=tr("播客录音忽大忽小，车上不用一直调音量"), bg=PANEL,
                 fg=DIM, font=FONT_S).pack(side="left", padx=(6, 0))

        r4 = tk.Frame(body, bg=PANEL)
        r4.pack(fill="x", pady=(12, 0))
        self.btn_go = self.app._btn(r4, tr("开始转码"), self.start, "go")
        self.btn_go.pack(side="left")
        self.btn_stop = self.app._btn(r4, tr("停止"), self.stop, "ghost")
        self.btn_stop.pack(side="left", padx=6)
        self.btn_stop.configure(state="disabled")
        self.bar = Bar(r4, width=150, height=12)
        self.bar.pack(side="left", padx=(8, 0))
        self.app._btn(r4, tr("关闭"), self.close, "ghost").pack(side="right")

        self.stat = tk.Label(body, text="", bg=PANEL, fg=MUTED, font=FONT_S,
                             anchor="w", justify="left", wraplength=560)
        self.stat.pack(fill="x", pady=(8, 0))

    def _center(self):
        try:
            self.update_idletasks()
            w = max(620, self.winfo_reqwidth())
            h = self.winfo_reqheight()
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
            self.geometry("%dx%d+%d+%d" % (w, h, max(20, (sw - w) // 2),
                                           max(30, (sh - h) // 3)))
        except Exception:
            self.geometry("660x560+200+140")

    # ---------- 列表 ----------
    def _refresh(self):
        try:
            self.cnt.configure(text=tr("共 %d 个") % len(self.files)
                               if self.files else tr("还没加文件"))
            self.lb.delete(0, "end")
            for r in self.rows:
                self.lb.insert("end", r["text"])
        except Exception:
            pass

    def _say(self, text):
        try:
            self.stat.configure(text=text)
        except Exception:
            pass

    def _row_of(self, src):
        key = os.path.normcase(os.path.abspath(src))
        for r in self.rows:
            if r["key"] == key:
                return r
        return None

    def _add(self, paths):
        n_skip = 0
        for p in paths:
            p = str(p or "")
            if not p or not os.path.isfile(p):
                continue
            if not codec.can_do(p):
                n_skip += 1
                continue
            key = os.path.normcase(os.path.abspath(p))
            if any(r["key"] == key for r in self.rows):
                continue
            self.files.append(p)
            self.rows.append({"key": key, "src": p,
                              "text": tr("待转：%s") % os.path.basename(p),
                              "state": "wait"})
        self._refresh()
        if n_skip:
            self._say(tr("跳过 %d 个：MP3 已经不用再压了，别的不是声音文件") % n_skip)
        elif self.files:
            self._say(tr("加了 %d 个，选好码率点「开始转码」") % len(self.files))

    def add_files(self):
        types = [(tr("音频 / 视频"),
                  "*.m4a *.mp4 *.m4b *.aac *.flac *.ogg *.opus *.wma *.wav *.mov *.webm"),
                 (tr("全部文件"), "*.*")]
        try:
            sel = filedialog.askopenfilenames(parent=self, title=tr("选要压小的文件"),
                                              filetypes=types)
        except Exception:
            sel = []
        if sel:
            self._add(list(sel))

    def add_folder_pick(self):
        try:
            d = filedialog.askdirectory(parent=self, title=tr("选一个文件夹"))
        except Exception:
            d = ""
        if d:
            self.add_folder(d)

    def add_folder(self, folder):
        got = []
        try:
            for root, _dirs, names in os.walk(folder):
                for n in sorted(names):
                    p = os.path.join(root, n)
                    if codec.can_do(p):
                        got.append(p)
        except Exception:
            pass
        if got:
            self._add(got)
        else:
            self._say(tr("这个文件夹里没有要压的东西（MP3 不用再压）"))

    def clear(self):
        if self.tc.pending():
            self._say(tr("还在转，先「停止」再清"))
            return
        self.files = []
        self.rows = []
        self.n_todo = self.n_ok = self.n_fail = 0
        self.bar.set(0)
        self._refresh()
        self._say("")

    # ---------- 选项 ----------
    def _on_kbps(self):
        try:
            self.kbps = int(self.kbps_var.get())
        except Exception:
            self.kbps = 128
        hint = {64: tr("64K：语音够用，一集 40 分钟播客约 19 MB，车机最省"),
                96: tr("96K：语音更稳一点"),
                128: tr("128K：音乐也够听"),
                192: tr("192K：留档"),
                320: tr("320K：跟原文件差不多大，意义有限")}.get(self.kbps, "")
        try:
            self.hint.configure(text=hint)
        except Exception:
            pass

    def _on_out(self):
        self._paint_out()

    @staticmethod
    def _short(p, n=56):
        """长路径掐头：用户认的是最后那两级文件夹名"""
        p = str(p or "")
        return p if len(p) <= n else "…" + p[-(n - 1):]

    def _paint_out(self):
        try:
            if self.out_var.get() == "pick":
                self.out_lbl.configure(text=self._short(self.out_dir) or tr("还没选"))
            else:
                self.out_lbl.configure(text=tr("跟源文件放一起"))
        except Exception:
            pass

    def pick_out(self):
        try:
            d = filedialog.askdirectory(parent=self, title=tr("选输出文件夹"))
        except Exception:
            d = ""
        if d:
            self.out_dir = d
            self.out_var.set("pick")
            self._paint_out()

    # ---------- 转 ----------
    def start(self):
        if self.tc.pending():
            self._say(tr("上一批还在转，等它转完（或者点「停止」）"))
            return
        if not self.files:
            self._say(tr("先加入几个文件"))
            return
        self._on_kbps()
        out_dir = self.out_dir if self.out_var.get() == "pick" else ""
        if out_dir:
            try:
                os.makedirs(out_dir, exist_ok=True)
            except Exception as e:
                messagebox.showerror(tr("这个文件夹用不了"), str(e), parent=self)
                return
        for r in self.rows:
            r["state"] = "wait"
            r["text"] = tr("待转：%s") % os.path.basename(r["src"])
        self.n_todo = self.n_ok = self.n_fail = 0
        self.bar.set(0)
        todo = list(self.files)
        for p in todo:
            if self.tc.submit(p, self.kbps, True, "", "batch", out_dir,
                              loudnorm=bool(self.loud_var.get())):
                self.n_todo += 1
            else:
                r = self._row_of(p)
                if r:
                    r["state"] = "skip"
                    r["text"] = tr("跳过：%s") % os.path.basename(p)
        self._refresh()
        self.btn_go.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        self._say(tr("排了 %d 个，正在转 %dK —— 原文件不动，转好会写在这里") % (self.n_todo, self.kbps))
        self.app.log(tr("批量转码：%d 个文件 → %dK MP3%s（%s）")
                     % (self.n_todo, self.kbps,
                        tr("，响度统一") if self.loud_var.get() else "",
                        out_dir or tr("源文件旁边")))

    def stop(self):
        self.tc.stop()
        self.btn_go.configure(state="normal")
        self.btn_stop.configure(state="disabled")
        self._say(tr("已停止（已经写好的文件保留，半截的临时文件会删掉）"))
        self.app.log(tr("批量转码已停止"))

    def _on_prep(self, ratio):
        try:
            self.bar.set(float(ratio) * 0.15)
        except Exception:
            pass
        self._say(tr("第一次用：正在把内置的转码组件解出来 %d%%") % int(float(ratio) * 100))

    def _on_start(self, src, _dst):
        r = self._row_of(src)
        if r:
            r["state"] = "run"
            r["text"] = tr("正在转：%s") % os.path.basename(src)
            self._refresh()

    def _on_prog(self, _src, ratio, cur, total):
        try:
            self.bar.set(max(0.0, min(1.0, float(ratio))))
            if total:
                self._say(tr("正在转 %d/%d 秒") % (int(cur), int(total)))
        except Exception:
            pass

    def _on_done(self, src, dst, _keep):
        self.n_ok += 1
        r = self._row_of(src)
        if r:
            try:
                mb = os.path.getsize(dst) / 1048576.0
            except Exception:
                mb = 0.0
            r["state"] = "ok"
            r["text"] = tr("✓ %s → %s（%.1f MB）") % (
                os.path.basename(src), os.path.basename(dst), mb)
        self._refresh()
        self.app.log(tr("转好了：%s → %s") % (os.path.basename(src), dst))
        self._maybe_finish()

    def _on_fail(self, src, err):
        self.n_fail += 1
        r = self._row_of(src)
        if r:
            r["state"] = "bad"
            r["text"] = tr("✗ %s：%s") % (os.path.basename(src), err)
        self._refresh()
        self.app.log(tr("没转成：%s（%s）") % (os.path.basename(src), err))
        self._maybe_finish()

    def _maybe_finish(self):
        if self.n_ok + self.n_fail < self.n_todo:
            return
        self.bar.set(1 if not self.n_fail else self.bar)
        self.btn_go.configure(state="normal")
        self.btn_stop.configure(state="disabled")
        self._say(tr("完成：成功 %d 个，失败 %d 个（原文件都还在）") % (self.n_ok, self.n_fail))
        self.app.log(tr("批量转码结束：成功 %d，失败 %d") % (self.n_ok, self.n_fail))

    def close(self):
        try:
            self.tc.stop()
        except Exception:
            pass
        try:
            self.destroy()
        except Exception:
            pass


class ExportWindow(tk.Toplevel):
    """导出到手机 / 车机：把听的东西整成一份能拷走的

    跟「批量转码」不一样的地方：这里要的是**能直接塞进车机和手机的顺序**——
    序号开头、只挑没听过的、音量统一。所以判据、命名、落盘各有一套。

    只读下载目录，绝不删、绝不移动原件；目标目录里已有同名文件就加 (2)，
    不覆盖你上一版导出的东西。
    """

    def __init__(self, app):
        tk.Toplevel.__init__(self, app.root)
        self.app = app
        self.title(tr("导出到手机 / 车机"))
        self.configure(bg=PANEL)
        self.transient(app.root)
        self.resizable(False, False)
        self.stop_flag = threading.Event()
        self.th = None
        self.out_dir = ""
        self._build()
        self._center()

    # ---------- 界面 ----------
    def _build(self):
        wrap = tk.Frame(self, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        wrap.pack(fill="both", expand=True, padx=12, pady=12)
        body = tk.Frame(wrap, bg=PANEL)
        body.pack(fill="both", expand=True, padx=16, pady=(14, 12))

        tk.Label(body, text=tr("导出到手机 / 车机"), bg=PANEL, fg=CYAN,
                 font=FONT_T, anchor="w").pack(fill="x")
        tk.Label(body, text=tr("从下载目录里挑出来，按序号排好、转成 MP3、音量压齐，"
                              "落到一个文件夹里 —— 拷 U 盘、扔进网盘同步都行。"
                              "原文件一个都不动。"),
                 bg=PANEL, fg=FG, font=FONT_S, anchor="w", justify="left",
                 wraplength=560).pack(fill="x", pady=(8, 10))

        r1 = tk.Frame(body, bg=PANEL)
        r1.pack(fill="x")
        tk.Label(r1, text=tr("从哪儿"), bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left")
        self.src_var = tk.StringVar(value=(self.app.dir_var.get() or "").strip()
                                    or getattr(self.app, "download_dir", ""))
        tk.Entry(r1, textvariable=self.src_var, bg=PANEL2, fg=FG, insertbackground=FG,
                 relief="flat", bd=0, font=FONT_S,
                 highlightthickness=1, highlightbackground=LINE).pack(
            side="left", fill="x", expand=True, padx=8, ipady=4)
        self.app._btn(r1, tr("选择…"), self.pick_src, "ghost").pack(side="left")

        r2 = tk.Frame(body, bg=PANEL)
        r2.pack(fill="x", pady=(8, 0))
        tk.Label(r2, text=tr("导到哪儿"), bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left")
        self.dst_var = tk.StringVar(value="")
        tk.Entry(r2, textvariable=self.dst_var, bg=PANEL2, fg=FG, insertbackground=FG,
                 relief="flat", bd=0, font=FONT_S,
                 highlightthickness=1, highlightbackground=LINE).pack(
            side="left", fill="x", expand=True, padx=8, ipady=4)
        self.app._btn(r2, tr("选择…"), self.pick_dst, "ghost").pack(side="left")

        r3 = tk.Frame(body, bg=PANEL)
        r3.pack(fill="x", pady=(10, 0))
        self.only_var = tk.BooleanVar(value=True)
        tk.Checkbutton(r3, text=tr("只导没听过的"), variable=self.only_var, bg=PANEL,
                       fg=FG, selectcolor=PANEL2, activebackground=PANEL,
                       activeforeground=CYAN, font=FONT_S, bd=0,
                       highlightthickness=0).pack(side="left")
        self.num_var = tk.BooleanVar(value=True)
        tk.Checkbutton(r3, text=tr("文件名加序号"), variable=self.num_var, bg=PANEL,
                       fg=FG, selectcolor=PANEL2, activebackground=PANEL,
                       activeforeground=CYAN, font=FONT_S, bd=0,
                       highlightthickness=0).pack(side="left", padx=(12, 0))
        self.loud_var = tk.BooleanVar(value=True)
        tk.Checkbutton(r3, text=tr("响度统一"), variable=self.loud_var, bg=PANEL,
                       fg=FG, selectcolor=PANEL2, activebackground=PANEL,
                       activeforeground=CYAN, font=FONT_S, bd=0,
                       highlightthickness=0).pack(side="left", padx=(12, 0))

        r4 = tk.Frame(body, bg=PANEL)
        r4.pack(fill="x", pady=(8, 0))
        tk.Label(r4, text=tr("格式"), bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left")
        self.kbps_var = tk.StringVar(value="128")
        for val, txt in (("orig", tr("原样拷")), ("128", "128K"),
                         ("192", "192K"), ("320", "320K")):
            tk.Radiobutton(r4, text=txt, variable=self.kbps_var, value=val,
                           bg=PANEL, fg=FG, selectcolor=PANEL2,
                           activebackground=PANEL, activeforeground=CYAN,
                           font=FONT_S, bd=0, highlightthickness=0).pack(
                side="left", padx=(6, 0))
        tk.Label(r4, text=tr("车机只认 MP3 就选一档码率"), bg=PANEL, fg=DIM,
                 font=FONT_S).pack(side="left", padx=(8, 0))

        r5 = tk.Frame(body, bg=PANEL)
        r5.pack(fill="x", pady=(14, 0))
        self.btn_go = self.app._btn(r5, tr("开始导出"), self.start, "go")
        self.btn_go.pack(side="left")
        self.btn_stop = self.app._btn(r5, tr("停止"), self.stop, "ghost")
        self.btn_stop.pack(side="left", padx=6)
        self.btn_stop.configure(state="disabled")
        self.bar = Bar(r5, width=150, height=12)
        self.bar.pack(side="left", padx=(8, 0))
        self.app._btn(r5, tr("关闭"), self.close, "ghost").pack(side="right")

        self.stat = tk.Label(body, text="", bg=PANEL, fg=MUTED, font=FONT_S,
                             anchor="w", justify="left", wraplength=560)
        self.stat.pack(fill="x", pady=(10, 0))

    def _center(self):
        try:
            self.update_idletasks()
            w = max(660, self.winfo_reqwidth())
            h = self.winfo_reqheight()
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
            self.geometry("%dx%d+%d+%d" % (w, h, max(20, (sw - w) // 2),
                                           max(30, (sh - h) // 3)))
        except Exception:
            self.geometry("660x420+220+160")

    def _say(self, text, color=None):
        try:
            self.stat.configure(text=text, fg=color or MUTED)
        except Exception:
            pass

    def _ui(self, fn):
        try:
            self.app.ui(fn)
        except Exception:
            pass

    # ---------- 选目录 ----------
    def pick_src(self):
        try:
            d = filedialog.askdirectory(parent=self, title=tr("选要导出的目录"),
                                        initialdir=self.src_var.get() or None)
        except Exception:
            d = ""
        if d:
            self.src_var.set(d)

    def pick_dst(self):
        try:
            d = filedialog.askdirectory(parent=self, title=tr("导到哪个文件夹"))
        except Exception:
            d = ""
        if d:
            self.dst_var.set(d)

    # ---------- 导 ----------
    def start(self):
        if self.th is not None and self.th.is_alive():
            return
        src = (self.src_var.get() or "").strip()
        dst = (self.dst_var.get() or "").strip()
        if not src or not os.path.isdir(src):
            self._say(tr("来源目录不存在"), RED)
            return
        if not dst:
            self._say(tr("先选一个导出的目标文件夹"), RED)
            return
        try:
            os.makedirs(dst, exist_ok=True)
        except Exception as e:
            self._say(tr("目标文件夹用不了：%s") % e, RED)
            return
        files = pl.list_audio(src)
        if not files:
            self._say(tr("这个目录里没有音频"), RED)
            return
        only = bool(self.only_var.get())
        todo = [f for f in files if not (only and self.app.play_pos.is_done(f))]
        if not todo:
            self._say(tr("都听过了（%d 首）—— 想再导一遍就把「只导没听过的」去掉")
                      % len(files), GREEN)
            return
        if self.kbps_var.get() != "orig" and not codec.find():
            self._say(tr("要转码得先有转码组件（第一次点「批量转码」时会解出来）"), RED)
            return

        self.stop_flag = threading.Event()
        self.btn_go.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        self.bar.set(0)
        self._say(tr("开始导出 %d 首…") % len(todo), CYAN)
        self.app.log(tr("导出：%d 首 → %s") % (len(todo), dst))
        args = (src, dst, only, self.kbps_var.get(), bool(self.loud_var.get()),
                bool(self.num_var.get()), todo)
        self.th = threading.Thread(target=self._work, args=args, daemon=True)
        self.th.start()

    def stop(self):
        try:
            self.stop_flag.set()
        except Exception:
            pass
        self._say(tr("已停止（已经导出的文件保留）"))

    def _uniq(self, folder, stem, ext):
        p = os.path.join(folder, stem + ext)
        if not os.path.exists(p):
            return p
        for i in range(2, 1000):
            q = os.path.join(folder, "%s(%d)%s" % (stem, i, ext))
            if not os.path.exists(q):
                return q
        return p

    def _work(self, src, dst, only, kbps, loud, numbered, todo):
        ok = fail = 0
        ff = codec.find() or ""
        lines = [u"序号\t文件名\t时长\t来源"]
        total = len(todo)
        for i, f in enumerate(todo):
            if self.stop_flag.is_set():
                break
            base = os.path.splitext(os.path.basename(f))[0]
            stem = ("%03d_%s" % (i + 1, base)) if numbered else base
            want_mp3 = (kbps != "orig") or loud
            ext = ".mp3" if want_mp3 else (os.path.splitext(f)[1].lower() or ".mp3")
            out = self._uniq(dst, stem, ext)
            last = [0.0]

            def prog(r, cur, tot, _i=i, _n=total, _last=last):
                if r - _last[0] < 0.02 and r < 0.999:
                    return
                _last[0] = r
                frac = (_i + max(0.0, min(1.0, r))) / float(max(1, _n))
                self._ui(lambda f=frac, t="%d / %d 首" % (_i + 1, _n):
                         (self.bar.set(f), self._say(t, CYAN)))
            try:
                if want_mp3:
                    codec.transcode(f, out, int(kbps) if kbps != "orig" else 192,
                                    ffmpeg=ff, loudnorm=loud, stop=self.stop_flag,
                                    progress=prog)
                else:
                    shutil.copy2(f, out)
                ok += 1
                try:
                    lines.append(u"%03d\t%s\t%s\t%s" % (
                        i + 1, os.path.basename(out),
                        playpos.hms(max(0, self.app.play_pos.duration(f))),
                        f))
                except Exception:
                    pass
            except Exception as e:
                msg = str(e) or e.__class__.__name__
                fail += 1
                if "已取消" not in msg:
                    self._ui(lambda m=msg, b=os.path.basename(f):
                             self._say(tr("这个没导成：%s（%s）") % (b, m), RED))
        try:
            with open(os.path.join(dst, "清单.txt"), "w", encoding="utf-8-sig",
                      newline="\r\n") as fp:
                fp.write("\n".join(lines) + "\n")
        except Exception:
            pass
        done_msg = tr("导出结束：成功 %d，失败 %d → %s") % (ok, fail, dst)

        def fin():
            self.btn_go.configure(state="normal")
            self.btn_stop.configure(state="disabled")
            self.bar.set(1.0 if ok else 0.0)
            self._say(done_msg, GREEN if ok and not fail else MUTED)
        self._ui(fin)
        self.app.log(done_msg)

    def close(self):
        try:
            self.stop_flag.set()
        except Exception:
            pass
        try:
            self.destroy()
        except Exception:
            pass


class PlayerWindow(tk.Toplevel):
    """本地播放：下载完当场听一下对不对

    播放靠 Windows 自带的 MCI（engine/player.py 里有实测记录）：
    MP3 / WAV 直开秒播，M4A 这些先用内置 ffmpeg 转一份临时 mp3（存数据目录，切歌就删）。

    刻意没有十段均衡器 —— 那要 Web Audio 或实时 DSP，是网页内核的活（闲听干这个）。
    这里要的是「点开就响、能拖能换」。
    """

    def __init__(self, app, folder=""):
        tk.Toplevel.__init__(self, app.root)
        self.app = app
        self.q = app.playlist
        self.pl = app.player
        self.title(tr("本地播放 · 听下好的"))
        self.configure(bg=PANEL)
        self.transient(app.root)
        self.resizable(False, False)
        self._loading = False
        self._stop = threading.Event()
        self._drag = False
        self._drag_r = 0.0
        self._was = False
        self.rate = 1.0                 # 当前倍速（换窗口不记，下次还是原速）
        self.pr = getattr(app, "play_pos", None) or playpos.Progress()  # 听过哪儿、听完没
        self._resume_from = 0           # 这次从哪儿接（内容毫秒）
        self._last_note = 0.0
        self._build()
        self._fill_queue()
        self._center()
        if folder:
            self.after(150, lambda: self.add_folder(folder))
        self.after(400, self._tick)
        self._restore()

    # ---------- 界面 ----------
    def _build(self):
        wrap = tk.Frame(self, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        wrap.pack(fill="both", expand=True, padx=12, pady=12)
        body = tk.Frame(wrap, bg=PANEL)
        body.pack(fill="both", expand=True, padx=16, pady=(14, 12))

        self.now = tk.Label(body, text=tr("还没有在放"), bg=PANEL, fg=CYAN,
                            font=FONT_T, anchor="w", justify="left", wraplength=540)
        self.now.pack(fill="x")
        self.sub = tk.Label(body, text=tr("点下面的「听下载目录」，或者把文件加进来"),
                            bg=PANEL, fg=MUTED, font=FONT_S, anchor="w",
                            justify="left", wraplength=540)
        self.sub.pack(fill="x", pady=(4, 0))

        self.sk = tk.Canvas(body, bg=PANEL2, height=24, highlightthickness=0, bd=0)
        self.sk.pack(fill="x", pady=(12, 2))
        self.sk.bind("<Configure>", lambda e: self._draw_seek())
        self.sk.bind("<Button-1>", self._seek_press)
        self.sk.bind("<B1-Motion>", self._seek_drag)
        self.sk.bind("<ButtonRelease-1>", self._seek_release)

        self.time = tk.Label(body, text="0:00 / 0:00", bg=PANEL, fg=MUTED, font=MONO)
        self.time.pack(anchor="w")

        ctl = tk.Frame(body, bg=PANEL)
        ctl.pack(fill="x", pady=(8, 0))
        self.app._btn(ctl, tr("上一首"), self.prev, "normal").pack(side="left")
        self.btn_play = self.app._btn(ctl, tr("播放"), self.toggle, "go")
        self.btn_play.pack(side="left", padx=6)
        self.btn_play.configure(width=6)
        self.app._btn(ctl, tr("下一首"), self.next, "normal").pack(side="left")
        self.btn_loop = self.app._btn(ctl, "", self.cycle_loop, "ghost")
        self.btn_loop.pack(side="left", padx=(12, 0))
        self.btn_shuf = self.app._btn(ctl, "", self.toggle_shuffle, "ghost")
        self.btn_shuf.pack(side="left", padx=(6, 0))
        # 倍速：MCI 放什么就是什么，改不了速率 —— 所以是按新速度转一份再放。
        # 40 分钟的播客转十几秒，切回 1.0 不用转。
        self.btn_rate = self.app._btn(ctl, "%g×" % 1.0, self.cycle_rate, "ghost")
        self.btn_rate.pack(side="left", padx=(8, 0))

        vol = tk.Frame(body, bg=PANEL)
        vol.pack(fill="x", pady=(10, 0))
        tk.Label(vol, text=tr("音量"), bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left")
        # 音量滑杆：trough 用 BTN（比 PANEL2 亮一档），否则深色下整条看不见
        self.vol = tk.Scale(vol, from_=0, to=100, orient="horizontal", showvalue=0,
                            length=150, bg=PANEL, fg=FG, troughcolor=BTN,
                            activebackground=CYAN, highlightthickness=1,
                            highlightbackground=LINE, bd=0,
                            sliderrelief="raised", sliderlength=16, width=10,
                            command=self._on_vol)
        self.vol.set(80)
        self.vol.pack(side="left", padx=8)
        self.skip_done = tk.BooleanVar(value=False)
        tk.Checkbutton(vol, text=tr("跳过已听"), variable=self.skip_done, bg=PANEL,
                       fg=MUTED, selectcolor=PANEL2, activebackground=PANEL,
                       activeforeground=CYAN, font=FONT_S, bd=0,
                       highlightthickness=0).pack(side="right")
        self.status = tk.Label(vol, text="", bg=PANEL, fg=MUTED, font=FONT_S)
        self.status.pack(side="left", padx=8)

        box = tk.Frame(body, bg=PANEL2, highlightthickness=1, highlightbackground=LINE)
        box.pack(fill="both", expand=True, pady=(10, 8))
        self.lb = tk.Listbox(box, height=7, bg=PANEL2, fg=FG, selectbackground=BTN,
                             selectforeground=FG, bd=0, highlightthickness=0,
                             activestyle="none", font=FONT_S)
        sb = ttk.Scrollbar(box, command=self.lb.yview, style="Dark.Vertical.TScrollbar")
        self.lb.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.lb.pack(side="left", fill="both", expand=True, padx=(6, 0), pady=4)
        self.lb.bind("<Double-Button-1>", self._pick)

        row = tk.Frame(body, bg=PANEL)
        row.pack(fill="x")
        self.app._btn(row, tr("听下载目录"), self.from_download_dir, "primary").pack(side="left")
        self.app._btn(row, tr("加入文件"), self.add_files, "normal").pack(side="left", padx=6)
        self.app._btn(row, tr("加入文件夹"), self.add_folder_pick, "normal").pack(side="left")
        self.app._btn(row, tr("清空队列"), self.clear, "ghost").pack(side="left", padx=6)
        self.cnt = tk.Label(row, text="", bg=PANEL, fg=MUTED, font=FONT_S)
        self.cnt.pack(side="right")
        self._paint_loop()

    def _center(self):
        try:
            self.update_idletasks()
            w = max(620, self.winfo_reqwidth())
            h = self.winfo_reqheight()
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
            self.geometry("%dx%d+%d+%d" % (w, h, max(20, (sw - w) // 2),
                                           max(30, (sh - h) // 3)))
        except Exception:
            self.geometry("660x560+220+150")

    def _restore(self):
        """换主题 / 换语言会把窗口重画一遍；正在放的那首别因为画一遍就断了"""
        try:
            if not self.pl.path:
                return
            self.now.configure(text=os.path.basename(self.pl.path))
            self.sub.configure(text=os.path.dirname(self.pl.path))
            self.btn_play.configure(text=tr("暂停") if self.pl.is_playing() else tr("播放"))
            self.time.configure(text="%s / %s" % (_mmss(self.pl.position() / 1000.0),
                                                 _mmss(self.pl.duration() / 1000.0)))
            self._mark()
            self._draw_seek()
            self._paint_rate()
        except Exception:
            pass

    # ---------- 画 ----------
    def _draw_seek(self):
        try:
            w = max(40, self.sk.winfo_width())
            h = max(20, self.sk.winfo_height())
            self.sk.delete("all")
            mid = h // 2
            self.sk.create_line(3, mid, w - 3, mid, fill=LINE, width=4, capstyle="round")
            dur = self.pl.duration()
            r = self._drag_r if self._drag else ((self.pl.position() / float(dur)) if dur else 0.0)
            r = max(0.0, min(1.0, r))
            x = 3 + (w - 6) * r
            self.sk.create_line(3, mid, x, mid, fill=CYAN, width=4, capstyle="round")
            self.sk.create_oval(x - 5, mid - 5, x + 5, mid + 5, fill=CYAN, outline="")
        except Exception:
            pass

    def _seek_press(self, ev):
        try:
            self._drag = True
            self._drag_r = max(0.0, min(1.0, (ev.x - 3) / float(max(1, self.sk.winfo_width() - 6))))
            self._draw_seek()
        except Exception:
            pass

    def _seek_drag(self, ev):
        if not self._drag:
            return
        try:
            self._drag_r = max(0.0, min(1.0, (ev.x - 3) / float(max(1, self.sk.winfo_width() - 6))))
            self._draw_seek()
        except Exception:
            pass

    def _seek_release(self, _ev):
        if not self._drag:
            return
        self._drag = False
        try:
            dur = self.pl.duration()
            if dur:
                self.pl.seek(int(dur * self._drag_r))
                # 拖完接着放：MCI 在 seek 之后要重新 play 才会出声
                if self._was:
                    self.pl.play()
            self._draw_seek()
        except Exception:
            pass

    def _paint_loop(self):
        txt = {"all": tr("循环：列表"), "one": tr("循环：单曲"),
               "off": tr("循环：关")}.get(self.q.loop, tr("循环：列表"))
        sh = tr("随机：开") if self.q.shuffle else tr("随机：关")
        try:
            self.btn_loop.configure(text=txt)
            self.btn_shuf.configure(text=sh)
        except Exception:
            pass

    def _fill_queue(self):
        try:
            self.lb.delete(0, "end")
            for i, p in enumerate(self.q.items):
                tail = "  ✓" if self.pr.is_done(p) else ""
                self.lb.insert("end", "%02d · %s%s"
                               % (i + 1, os.path.basename(p), tail))
            self.cnt.configure(text=(tr("队列 %d 首") % len(self.q.items))
                               if self.q.items else tr("队列是空的"))
            self._mark()
        except Exception:
            pass

    def _mark(self):
        try:
            self.lb.selection_clear(0, "end")
            i = self.q.index()
            if 0 <= i < len(self.q.items):
                self.lb.selection_set(i)
                self.lb.see(i)
        except Exception:
            pass

    # ---------- 队列 ----------
    def add_files(self):
        types = [(tr("音频"), "*.mp3 *.m4a *.m4b *.aac *.wav *.flac *.ogg *.opus *.wma"),
                 (tr("全部文件"), "*.*")]
        try:
            sel = filedialog.askopenfilenames(parent=self, title=tr("选要听的文件"),
                                              filetypes=types)
        except Exception:
            sel = []
        if sel:
            n = self.q.add(list(sel))
            self._fill_queue()
            self._say(tr("加了 %d 首") % n)

    def add_folder_pick(self):
        try:
            d = filedialog.askdirectory(parent=self, title=tr("选一个文件夹"))
        except Exception:
            d = ""
        if d:
            self.add_folder(d)

    def add_folder(self, folder):
        got = pl.list_audio(folder)
        if not got:
            self._say(tr("这个文件夹里没有音频"))
            return
        n = self.q.add(got)
        self._fill_queue()
        self._say(tr("整夹入队：%d 首") % n)

    def from_download_dir(self):
        d = ""
        try:
            d = (self.app.dir_var.get() or "").strip() or self.app.download_dir
        except Exception:
            d = getattr(self.app, "download_dir", "")
        if not d or not os.path.isdir(d):
            self._say(tr("下载目录还不存在，先下一两个就有了"))
            return
        self.add_folder(d)

    def clear(self):
        self.pl.close()
        self.q.clear()
        self._fill_queue()
        self._ready_ui("")
        self._say("")

    def _pick(self, _ev=None):
        try:
            sel = self.lb.curselection()
            if sel:
                self.play_at(int(sel[0]))
        except Exception:
            pass

    # ---------- 播 ----------
    def _say(self, text, color=None):
        try:
            self.status.configure(text=text, fg=color or MUTED)
        except Exception:
            pass

    def _ready_ui(self, note):
        try:
            self.now.configure(text=os.path.basename(self.q.current()) or tr("还没有在放"))
            self.sub.configure(text=os.path.dirname(self.q.current()) or "")
            self.btn_play.configure(text=tr("暂停") if self.pl.is_playing() else tr("播放"))
            self.time.configure(text="0:00 / %s" % _mmss(self.pl.duration() / 1000.0))
            self._draw_seek()
        except Exception:
            pass

    def play_at(self, i):
        if not self.q.goto(i):
            return
        self._load(self.q.current())

    def _load(self, path, from_pos=None):
        if not path:
            return
        self._loading = True
        try:
            self._stop.set()
        except Exception:
            pass
        self._stop = threading.Event()
        stop = self._stop
        try:
            self.now.configure(text=os.path.basename(path))
            self.sub.configure(text=os.path.dirname(path))
        except Exception:
            pass
        # 续听：手动给了位置就用给的（切倍速时用），否则读上次记下的
        if from_pos is None:
            start, hint = playpos.resume_of(path, self.pr)
        else:
            start, hint = max(0, int(from_pos or 0)), ""
        self._resume_from = max(0, int(start or 0))
        self._say(hint or tr("正在准备…（M4A 这类要先用内置 ffmpeg 转一份临时文件）"))
        self._mark()
        rate = self.rate

        def work():
            ok, note = self.pl.prepare(path, stop=stop, rate=rate)
            try:
                self.app.ui(lambda: self._ready(ok, note, path, stop))
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()

    def _ready(self, ok, note, path, stop):
        if stop is not self._stop:
            return                      # 已经切到别的了，这条结果作废
        if not ok:
            self._loading = False
            self._say(tr("播不了：%s") % note, RED)
            self.app.log(tr("本地播放没成功：%s（%s）") % (os.path.basename(path), note))
            return
        dur = self.pl.duration()
        skip = 0
        # 续听位置是「内容时间」，这份转好的文件是按倍速压过的，得除回去
        if self._resume_from > 0 and dur:
            skip = min(int(self._resume_from / (self.pl.rate or 1.0)),
                       max(0, dur - 2000))
        if skip > 500:
            self.pl.play_from(skip)
            self._say(tr("接着上次 %s") % playpos.hms(self._resume_from), GREEN)
        else:
            self.pl.play()
            self._say(note or tr("正在播放"), GREEN if not note else MUTED)
        self._was = True
        self.btn_play.configure(text=tr("暂停"))
        self.sub.configure(text=os.path.dirname(path))
        self.time.configure(text="%s / %s" % (_mmss(skip / 1000.0),
                                             _mmss(dur / 1000.0)))
        self._draw_seek()
        self._paint_rate()
        self._last_note = time.time()
        self._loading = False

    def toggle(self):
        if self._loading:
            return
        if not self.pl.path:
            if len(self.q):
                self.play_at(self.q.index() if self.q.index() >= 0 else 0)
            return
        if self.pl.is_playing():
            self.pl.pause()
            self.btn_play.configure(text=tr("播放"))
        else:
            self.pl.play()
            self.btn_play.configure(text=tr("暂停"))
        self._was = self.pl.is_playing()

    def next(self):
        nxt = self.q.next(auto=False)
        if nxt:
            self._load(nxt)
        else:
            self._say(tr("队列是空的"))

    def prev(self):
        p = self.q.prev()
        if p:
            self._load(p)
        else:
            self._say(tr("队列是空的"))

    def cycle_loop(self):
        self.q.cycle_loop()
        self._paint_loop()
        self._say({"all": tr("放完整个队列再从头"),
                   "one": tr("这首放完重复这首"),
                   "off": tr("放完这首就停")}.get(self.q.loop, ""))

    def toggle_shuffle(self):
        self.q.set_shuffle(not self.q.shuffle)
        self._paint_loop()
        self._say(tr("随机开了：下一首随机挑") if self.q.shuffle else tr("随机关了：按顺序放"))

    def _content_pos(self):
        """现在是内容里的第几毫秒（倍速下播放器的时间轴走得快）"""
        try:
            return int(self.pl.position() * (self.pl.rate or 1.0))
        except Exception:
            return 0

    def cycle_rate(self):
        """按 1.0 → 1.25 → 1.5 → 1.75 → 2.0 → 1.0 转一圈，转的时候位置不动"""
        if not self.pl.path:
            self._say(tr("先放一首，再调倍速"))
            return
        old = self.rate if self.rate in pl.RATES else 1.0
        new = pl.RATES[(pl.RATES.index(old) + 1) % len(pl.RATES)]
        path = self.pl.path
        content = self._content_pos()
        self.rate = new
        self._paint_rate()
        self._say((tr("切到 %g 倍速，正在转…") % new) if new != 1.0
                  else tr("切回原速，正在转…"))
        self._load(path, from_pos=content)

    def _paint_rate(self):
        try:
            self.btn_rate.configure(text="%g×" % (self.rate or 1.0))
        except Exception:
            pass

    def _next_auto(self):
        """自动接下一首；勾了「跳过已听」就一路跳到没听过的"""
        skip = False
        try:
            skip = bool(self.skip_done.get())
        except Exception:
            pass
        for _ in range(max(1, len(self.q))):
            nxt = self.q.next(auto=True)
            if not nxt:
                return ""
            if not (skip and self.pr.is_done(nxt)):
                return nxt
        return ""

    def _on_vol(self, val):
        try:
            self.pl.set_volume(int(float(val)))
        except Exception:
            pass

    def _tick(self):
        if not self.winfo_exists():
            return
        try:
            dur = self.pl.duration()
            pos = self.pl.position() if dur else 0
            self.time.configure(text="%s / %s" % (_mmss(pos / 1000.0), _mmss(dur / 1000.0)))
            if not self._drag:
                self._draw_seek()
            playing = self.pl.is_playing()
            want = tr("暂停") if playing else tr("播放")
            if str(self.btn_play.cget("text")) != want:
                self.btn_play.configure(text=want)
            # 进度落盘：每 5 秒记一次。存的是内容时间，倍速下要乘回去。
            r = self.pl.rate or 1.0
            if playing and dur and not self._loading:
                now = time.time()
                if now - self._last_note >= 5:
                    self._last_note = now
                    self.pr.note(self.pl.path, int(pos * r), int(dur * r), rate=r)
            if (self._was and not playing and not self._loading
                    and dur and pos >= dur - 500):
                self._was = False
                # 放完 = 听完：标上，队列里那个 ✓ 立刻出现
                try:
                    self.pr.mark_done(self.pl.path, int(dur * r), True)
                    self._fill_queue()
                except Exception:
                    pass
                nxt = self._next_auto()
                if nxt:
                    self._load(nxt)
                else:
                    self._say(tr("放完了"))
            self._was = playing
        except Exception:
            pass
        try:
            self.after(400, self._tick)
        except Exception:
            pass

    def close(self):
        try:
            self._stop.set()
        except Exception:
            pass
        # 5 秒节流可能差最后一截，关窗前补记一次
        try:
            dur = self.pl.duration()
            if self.pl.path and dur:
                r = self.pl.rate or 1.0
                self.pr.note(self.pl.path, int(self.pl.position() * r),
                             int(dur * r), rate=r)
            self.pr.flush(force=True)
        except Exception:
            pass
        try:
            self.pl.close()
        except Exception:
            pass
        try:
            self.destroy()
        except Exception:
            pass


class WatchWindow(tk.Toplevel):
    """自动追更：一天一次，到点自己查一遍、有新的就下

    口径直接印在界面上，不藏在文档里：
      · 只在设定时刻发一轮列表请求（每个专辑 / 视频一次），一天一次；
      · 关掉就一个请求都不发；
      · 正在下载 / 采集时不插队，当天跳过，第二天照旧。

    真正干活的是既有的「全部下载」那条线程（`_xm_batch_thread` /
    `_bili_batch_thread`）—— 去重、账本、失败重试全都在那儿，这里只管「几点叫醒它」。
    """

    def __init__(self, app):
        tk.Toplevel.__init__(self, app.root)
        self.app = app
        self.title(tr("自动追更"))
        self.configure(bg=PANEL)
        self.transient(app.root)
        self.resizable(False, False)
        cfg = app.watch_cfg
        self.var_auto = tk.BooleanVar(value=bool(cfg.get("auto")))
        self.var_at = tk.StringVar(value=cfg.get("at") or "09:00")
        try:
            boot_on = awat.boot_enabled()
        except Exception:
            boot_on = False
        self.var_boot = tk.BooleanVar(value=bool(boot_on))
        self._build()
        self._paint()
        self._center()

    def _build(self):
        wrap = tk.Frame(self, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        wrap.pack(fill="both", expand=True, padx=12, pady=12)
        body = tk.Frame(wrap, bg=PANEL)
        body.pack(fill="both", expand=True, padx=16, pady=(14, 12))

        tk.Label(body, text=tr("自动追更"), bg=PANEL, fg=CYAN, font=FONT_T,
                 anchor="w").pack(fill="x")
        tk.Label(body, text=tr("播客每周更新、合集每月加几集，天天手动点「查更新」太笨。"
                              "打开这个，到点它自己查一遍：有新的按你现在的设置下，"
                              "下过的一律跳过。"),
                 bg=PANEL, fg=FG, font=FONT_S, anchor="w", justify="left",
                 wraplength=520).pack(fill="x", pady=(8, 12))

        r1 = tk.Frame(body, bg=PANEL)
        r1.pack(fill="x")
        tk.Checkbutton(r1, text=tr("每天自动查一次"), variable=self.var_auto,
                       bg=PANEL, fg=FG, selectcolor=PANEL2, activebackground=PANEL,
                       activeforeground=CYAN, font=FONT_S, bd=0,
                       highlightthickness=0).pack(side="left")
        tk.Label(r1, text=tr("在"), bg=PANEL, fg=MUTED, font=FONT_S).pack(
            side="left", padx=(12, 4))
        tk.Entry(r1, textvariable=self.var_at, width=7, bg=PANEL2, fg=FG,
                 insertbackground=FG, relief="flat", bd=0, font=MONO,
                 justify="center", highlightthickness=1,
                 highlightbackground=LINE).pack(side="left", ipady=3)
        tk.Label(r1, text=tr("（按 09:00 这样写）"), bg=PANEL, fg=DIM,
                 font=FONT_S).pack(side="left", padx=(6, 0))

        r2 = tk.Frame(body, bg=PANEL)
        r2.pack(fill="x", pady=(10, 0))
        tk.Checkbutton(r2, text=tr("开机就自动打开（最小化）"), variable=self.var_boot,
                       bg=PANEL, fg=FG, selectcolor=PANEL2, activebackground=PANEL,
                       activeforeground=CYAN, font=FONT_S, bd=0,
                       highlightthickness=0).pack(side="left")

        self.stat = tk.Label(body, text="", bg=PANEL, fg=MUTED, font=FONT_S,
                             anchor="w", justify="left", wraplength=520)
        self.stat.pack(fill="x", pady=(12, 0))

        tk.Label(body, text=tr("它只做一件事：到点在本地发一轮「有没有新的」请求（每个专辑 / 视频一次），"
                              "不带标识、不传内容。关掉这个开关就一个请求都不发。"
                              "正在下载时它不插队，当天跳过。"),
                 bg=PANEL, fg=DIM, font=FONT_S, anchor="w", justify="left",
                 wraplength=520).pack(fill="x", pady=(10, 0))

        r4 = tk.Frame(body, bg=PANEL)
        r4.pack(fill="x", pady=(14, 0))
        self.app._btn(r4, tr("保存"), self.save, "go").pack(side="left")
        self.app._btn(r4, tr("现在跑一次"), self.run_now, "normal").pack(
            side="left", padx=6)
        self.app._btn(r4, tr("关闭"), self.close, "ghost").pack(side="right")

    def _center(self):
        try:
            self.update_idletasks()
            w = max(600, self.winfo_reqwidth())
            h = self.winfo_reqheight()
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
            self.geometry("%dx%d+%d+%d" % (w, h, max(20, (sw - w) // 2),
                                           max(30, (sh - h) // 3)))
        except Exception:
            self.geometry("600x400+240+180")

    def _paint(self):
        cfg = self.app.watch_cfg
        try:
            n = (len(getattr(self.app, "xm_albums", []) or [])
                 + len(getattr(self.app, "bili_items", []) or []))
        except Exception:
            n = 0
        if not cfg.get("auto"):
            when = tr("关着")
        elif awat.ran_today(cfg):
            when = tr("今天跑完了，明天 %s") % (cfg.get("at") or "09:00")
        else:
            when = tr("今天 %s 到点就跑") % (cfg.get("at") or "09:00")
        last = ""
        if cfg.get("last_run"):
            try:
                last = time.strftime("%m-%d %H:%M",
                                     time.localtime(int(cfg["last_run"])))
            except Exception:
                last = ""
        msg = tr("列表里 %d 项 · %s") % (n, when)
        if last:
            msg += tr("；上次 %s") % last
        if cfg.get("last_note"):
            msg += "（%s）" % str(cfg["last_note"])[:50]
        try:
            self.stat.configure(text=msg)
        except Exception:
            pass

    def save(self):
        t = (self.var_at.get() or "").strip()
        mins = awat.at_minutes(t)
        if mins is None:
            messagebox.showwarning(tr("时间看不懂"),
                                   tr("按 09:00 这样写，24 小时制。"), parent=self)
            return False
        cfg = awat.load()
        cfg["auto"] = bool(self.var_auto.get())
        cfg["at"] = awat.at_text(mins)
        boot_ok, err = awat.set_boot(bool(self.var_boot.get()))
        cfg["boot"] = bool(boot_ok)
        awat.save(cfg)
        self.app.watch_cfg = cfg
        if err:
            self.app.log(tr("开机自启没设上：%s") % err)
        self._paint()
        self.app.log(tr("自动追更：%s，每天 %s%s")
                     % (tr("开") if cfg["auto"] else tr("关"), cfg["at"],
                        tr("，开机自动打开") if boot_ok else ""))
        return True

    def run_now(self):
        if not self.save():
            return
        self.app._auto_watch_run(force=True)
        self._paint()

    def close(self):
        try:
            self.destroy()
        except Exception:
            pass


class HealthWindow(tk.Toplevel):
    """库体检：下一半的、零字节的、重复的，列出来

    下载器最难受的不是下不到，是「以为下到了」。这里只报告，删什么由人定；
    能自动清的只有两样 —— `.part` 和 0 字节，这两种一定是废的，没有第二种解释。
    """

    def __init__(self, app):
        tk.Toplevel.__init__(self, app.root)
        self.app = app
        self.title(tr("库体检"))
        self.configure(bg=PANEL)
        self.transient(app.root)
        self.resizable(False, False)
        self.res = None
        self.th = None
        self._build()
        self._center()

    def _build(self):
        wrap = tk.Frame(self, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        wrap.pack(fill="both", expand=True, padx=12, pady=12)
        body = tk.Frame(wrap, bg=PANEL)
        body.pack(fill="both", expand=True, padx=16, pady=(14, 12))

        tk.Label(body, text=tr("库体检"), bg=PANEL, fg=CYAN, font=FONT_T,
                 anchor="w").pack(fill="x")
        tk.Label(body, text=tr("看一遍下载目录：下了一半的 .part、0 字节的空壳、"
                              "同一集存了两份的、路径太长写不进去的。"
                              "只报告，不动你的文件。"),
                 bg=PANEL, fg=FG, font=FONT_S, anchor="w", justify="left",
                 wraplength=560).pack(fill="x", pady=(8, 10))

        r1 = tk.Frame(body, bg=PANEL)
        r1.pack(fill="x")
        tk.Label(r1, text=tr("查哪儿"), bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left")
        self.dir_var = tk.StringVar(value=(self.app.dir_var.get() or "").strip()
                                    or getattr(self.app, "download_dir", ""))
        tk.Entry(r1, textvariable=self.dir_var, bg=PANEL2, fg=FG, insertbackground=FG,
                 relief="flat", bd=0, font=FONT_S, highlightthickness=1,
                 highlightbackground=LINE).pack(side="left", fill="x", expand=True,
                                                padx=8, ipady=4)
        self.app._btn(r1, tr("选择…"), self.pick, "ghost").pack(side="left")

        # Text 与滚动条的爹必须是 box：以前用 pack(in_=box) 交叉管理，
        # 控件实际仍挂在 body 上、被后建的 box 整块盖住 —— 报告区一片空白，
        # 界面上只看到「体检完了：N 处」，正文怎么也刷不出来。
        box = tk.Frame(body, bg=PANEL)
        box.pack(fill="both", expand=True, pady=(8, 0))
        self.txt = tk.Text(box, height=13, bg=PANEL2, fg=FG, relief="flat", bd=0,
                           font=MONO, wrap="none", state="disabled", padx=8, pady=6,
                           highlightthickness=1, highlightbackground=LINE)
        sbv = ttk.Scrollbar(box, command=self.txt.yview,
                            style="Dark.Vertical.TScrollbar")
        self.txt.configure(yscrollcommand=sbv.set)
        sbv.pack(side="right", fill="y")
        self.txt.pack(side="left", fill="both", expand=True)

        r4 = tk.Frame(body, bg=PANEL)
        r4.pack(fill="x", pady=(12, 0))
        self.btn_go = self.app._btn(r4, tr("开始体检"), self.scan, "go")
        self.btn_go.pack(side="left")
        self.btn_clean = self.app._btn(r4, tr("清掉 .part 与 0 字节"), self.clean, "normal")
        self.btn_clean.pack(side="left", padx=6)
        self.btn_clean.configure(state="disabled")
        self.app._btn(r4, tr("关闭"), self.close, "ghost").pack(side="right")

        self.stat = tk.Label(body, text="", bg=PANEL, fg=MUTED, font=FONT_S,
                             anchor="w", justify="left", wraplength=560)
        self.stat.pack(fill="x", pady=(8, 0))

    def _center(self):
        try:
            self.update_idletasks()
            w = max(680, self.winfo_reqwidth())
            h = self.winfo_reqheight()
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
            self.geometry("%dx%d+%d+%d" % (w, h, max(20, (sw - w) // 2),
                                           max(30, (sh - h) // 3)))
        except Exception:
            self.geometry("680x480+200+140")

    def _say(self, text, color=None):
        try:
            self.stat.configure(text=text, fg=color or MUTED)
        except Exception:
            pass

    def _put(self, text):
        try:
            self.txt.configure(state="normal")
            self.txt.delete("1.0", "end")
            self.txt.insert("1.0", text)
            self.txt.configure(state="disabled")
        except Exception:
            pass

    def pick(self):
        try:
            d = filedialog.askdirectory(parent=self, title=tr("选要体检的目录"))
        except Exception:
            d = ""
        if d:
            self.dir_var.set(d)

    def scan(self):
        d = (self.dir_var.get() or "").strip()
        if not d or not os.path.isdir(d):
            self._say(tr("目录不存在"), RED)
            return
        self._say(tr("正在看…（文件多要几十秒）"), CYAN)
        try:
            self.btn_go.configure(state="disabled")
        except Exception:
            pass

        def work():
            r = hlth.scan(d)
            self.app.ui(lambda: self._show(r))

        self.th = threading.Thread(target=work, daemon=True)
        self.th.start()

    def _show(self, r):
        try:
            self.btn_go.configure(state="normal")
        except Exception:
            pass
        self.res = r
        if not r.get("ok"):
            self._say(tr("没看完：%s") % (r.get("err") or "?"), RED)
            return
        L = [hlth.summary(r), ""]
        for key, title in (("part", tr("下了一半（.part）")),
                           ("empty", tr("0 字节（空壳）")),
                           ("tiny", tr("过小的（不到 12 KB，多半是坏的）")),
                           ("dup", tr("同名多份（转码或重下留下的）")),
                           ("long", tr("路径太长（Windows 会写不进去）"))):
            items = r.get(key) or []
            L.append("%s：%d" % (title, len(items)))
            for it in items[:40]:
                if isinstance(it, (list, tuple)):
                    for p in it:
                        L.append("    " + p)
                    L.append("")
                else:
                    L.append("    " + it)
            if len(items) > 40:
                L.append("    …… 还有 %d 条" % (len(items) - 40))
            L.append("")
        n = hlth.problems(r)
        L.append(tr("一共 %d 处要你看一眼") % n if n else tr("没发现问题"))
        self._put("\n".join(L))
        try:
            self.btn_clean.configure(state=("normal" if hlth.cleanable(r) else "disabled"))
        except Exception:
            pass
        self._say(tr("体检完了：%d 处") % n, GREEN if not n else MUTED)

    def clean(self):
        if not self.res:
            return
        can = hlth.cleanable(self.res)
        if not can:
            self._say(tr("没有能自动清的了"))
            return
        if not messagebox.askyesno(
                tr("确认清理"),
                tr("要删掉 %d 个文件：%d 个 .part（下了一半）和 %d 个 0 字节的空壳。\n\n"
                   "这两种一定是废的；其它文件一个都不动。删了就找不回来了。")
                % (len(can), len(self.res.get("part") or []),
                   len(self.res.get("empty") or [])), parent=self):
            return
        n, bad = hlth.clean(self.res, log=self.app.log)
        self._say(tr("清掉了 %d 个") % n, GREEN if not bad else MUTED)
        self.app.log(tr("库体检：清掉 %d 个 .part / 0 字节文件") % n)
        self.scan()

    def close(self):
        try:
            self.destroy()
        except Exception:
            pass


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


def _scroll_host(win, width, padx, pady):
    """给长文案窗口（关于 / 免责）装一层可滚动主体

    窗口高度按内容算，但不超过屏幕；放不下时右侧才出现滚动条，
    这样 1366×768 的笔记本上底部的按钮也点得到。
    """
    host = tk.Frame(win, bg=BG)
    host.pack(fill="both", expand=True)
    host.rowconfigure(0, weight=1)
    host.columnconfigure(0, weight=1)

    cv = tk.Canvas(host, bg=BG, highlightthickness=0, bd=0, takefocus=0,
                   width=width, height=10)
    cv.grid(row=0, column=0, sticky="nsew")
    sb = ttk.Scrollbar(host, orient="vertical", command=cv.yview,
                       style="Dark.Vertical.TScrollbar")
    sb.grid(row=0, column=1, sticky="ns")
    sb.grid_remove()

    def _set(first, last):
        try:
            if float(first) <= 0.0 and float(last) >= 1.0:
                sb.grid_remove()
            else:
                sb.grid()
        except Exception:
            pass
        try:
            sb.set(first, last)
        except Exception:
            pass

    cv.configure(yscrollcommand=_set)
    body = tk.Frame(cv, bg=BG)
    wid = cv.create_window((0, 0), window=body, anchor="nw")
    cv.bind("<Configure>", lambda e: cv.itemconfigure(wid, width=e.width))
    body.bind("<Configure>",
              lambda e: cv.configure(scrollregion=(0, 0, e.width, e.height)))
    win.bind("<MouseWheel>",
             lambda e: cv.yview_scroll(int(-e.delta / 120), "units"), add="+")

    inner = tk.Frame(body, bg=BG)
    inner.pack(fill="both", expand=True, padx=padx, pady=pady)
    win._cv = cv
    return inner


def _fit_window(win, width, min_h=240, keep=130):
    """按内容定尺寸，同时把窗口摆进屏幕里；返回 (宽, 高)

    尺寸和位置一次算清：等窗口映射出来再量 winfo_height() 会拿到旧值，
    位置就会算偏，小屏上底部按钮直接掉到屏幕外。
    """
    win.update_idletasks()
    try:
        box = win._cv.bbox("all")
        need = (box[3] - box[1]) + 4 if box else min_h
    except Exception:
        need = min_h
    sh, sw = win.winfo_screenheight(), win.winfo_screenwidth()
    h = max(min_h, min(need, max(min_h, sh - keep)))
    try:
        pw = win.master
        px, py = pw.winfo_rootx(), pw.winfo_rooty()
        pwid, phei = pw.winfo_width(), pw.winfo_height()
        x = px + (pwid - width) // 2
        y = py + max(0, (phei - h) // 3)
    except Exception:
        x, y = 80, 80
    x = max(10, min(x, sw - width - 10))
    y = max(10, min(y, sh - h - 62))
    win.geometry("%dx%d+%d+%d" % (width, h, x, y))
    win._fit = (width, h)
    return width, h


class AlbumPickWindow(tk.Toplevel):
    """搜到的候选专辑，让用户自己挑（同名靠标题 + 集数 + ID 分辨）"""

    def __init__(self, app, kw, items):
        tk.Toplevel.__init__(self, app.root)
        self.app = app
        self.items = list(items)
        self.title(tr("搜「%s」的结果") % kw[:24])
        self.configure(bg=BG)
        self.transient(app.root)

        body = tk.Frame(self, bg=BG, padx=18, pady=14)
        body.pack(fill="both", expand=True)

        tk.Label(body, text=tr("选一个要添加的专辑（双击也能加）"),
                 bg=BG, fg=FG, font=FONT_B, anchor="w").pack(fill="x")
        tk.Label(body, text=tr("✓ 是能下的；✗ 是会员或没开 RSS，加进来也读不到。ID 用来分辨同名专辑"),
                 bg=BG, fg=DIM, font=FONT_S, anchor="w",
                 justify="left", wraplength=700).pack(fill="x", pady=(2, 8))

        wrap = tk.Frame(body, bg=PANEL2, bd=0)
        wrap.pack(fill="both", expand=True)
        sb = tk.Scrollbar(wrap, orient="vertical")
        sb.pack(side="right", fill="y")
        self.lb = tk.Listbox(wrap, bg=PANEL2, fg=FG, font=FONT,
                             selectbackground=CYAN, selectforeground=ON_ACCENT,
                             activestyle="none", bd=0, highlightthickness=0,
                             exportselection=False,   # 焦点一动就丢选中，必须关掉
                             yscrollcommand=sb.set, height=min(10, max(4, len(self.items))))
        self.lb.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=6)
        sb.configure(command=self.lb.yview)

        for it in self.items:
            n = it.get("tracks") or 0
            tail = (tr("%d 集  ") % n) if n else ""
            if it.get("ok") is False:
                mark = tr("✗ 会员 / 没开 RSS  ")
            else:
                mark = "✓  "
            self.lb.insert("end", "%s   %s%sID %s"
                           % ((it.get("title") or "")[:28], mark, tail, it.get("id")))
        if self.items:
            self.lb.selection_set(0)
        self.lb.bind("<Double-Button-1>", lambda _e: self.take())

        row = tk.Frame(body, bg=BG)
        row.pack(fill="x", pady=(10, 0))
        app._btn(row, tr("添加选中的"), self.take, "primary").pack(side="left")
        app._btn(row, tr("全部添加"), self.take_all, "normal").pack(side="left", padx=(8, 0))
        app._btn(row, tr("取消"), self.destroy, "normal").pack(side="right")

        self.bind("<Escape>", lambda _e: self.destroy())
        self.bind("<Return>", lambda _e: self.take())
        self.update_idletasks()
        w = max(760, self.winfo_reqwidth())
        h = self.winfo_reqheight()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry("%dx%d+%d+%d" % (w, min(h, sh - 120),
                                       (sw - w) // 2, max(40, (sh - min(h, sh - 120)) // 2 - 30)))
        self.grab_set()
        self.lb.focus_set()
        self.lift()

    def take(self):
        sel = list(self.lb.curselection())
        if not sel:
            return
        ids = [self.items[int(i)].get("id") for i in sel]
        ids = [i for i in ids if i]
        self.destroy()
        if ids:
            self.app.add_albums("\n".join(ids))

    def take_all(self):
        ids = [it.get("id") for it in self.items if it.get("id")]
        self.destroy()
        if ids:
            self.app.add_albums("\n".join(ids))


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

        pad = _scroll_host(self, self.W - 62, 22, 18)
        wrap = self.W - 44 - 18      # 右边留出滚动条的位置

        head = tk.Frame(pad, bg=BG)
        head.pack(fill="x")
        tk.Label(head, text=APP_TITLE, bg=BG, fg=CYAN,
                 font=("Microsoft YaHei UI", 22, "bold")).pack(side="left")
        tk.Label(head, text="v%s" % VERSION, bg=BG, fg=MUTED,
                 font=FONT).pack(side="left", padx=(10, 0), pady=(10, 0))

        tk.Label(pad, text=tr("把公开的作品和播客音频，按日期存到本地。"),
                 bg=BG, fg=FG, font=FONT, anchor="w").pack(fill="x", pady=(6, 0))
        tk.Label(pad, text=tr("非官方工具 · 由个人开发，与抖音、哔哩哔哩、喜马拉雅及其运营方"
                             "没有隶属、合作或授权关系；名字里的平台名只说明能处理哪家的内容。"),
                 bg=BG, fg=MUTED, font=FONT_S, anchor="w", justify="left",
                 wraplength=wrap).pack(fill="x", pady=(4, 0))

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

        # 登录这件事必须写在明面上：它改变了「不碰账号」的说法
        tk.Label(pad, text=tr("B 站登录是可选的：凭据用 Windows 自带的 DPAPI 加密存本机，"
                              "不上传；不登录也能下 720P。"),
                 bg=BG, fg=MUTED, font=FONT_S, anchor="w",
                 justify="left", wraplength=wrap).pack(fill="x", pady=(0, 6))
        # 抖音不登录只放最新约 35 条 —— 这是平台的限制，不是软件抠门，得说清
        tk.Label(pad, text=tr("抖音登录办一次就行：不登录时抖音主页只放最新约 35 条，"
                              "登录后才会一路翻下去。走专用浏览器扫码，程序不碰密码、不上传。"),
                 bg=BG, fg=MUTED, font=FONT_S, anchor="w",
                 justify="left", wraplength=wrap).pack(fill="x", pady=(0, 6))
        # 放桌面双击的人最多，数据去哪儿必须交代
        tk.Label(pad, text=tr("记录、设置、日志、登录态都在 %LOCALAPPDATA%\\Heronry 这一个"
                              "文件夹里，不往 exe 旁边散；想随身带就在 exe 旁边放个 portable.txt。"),
                 bg=BG, fg=MUTED, font=FONT_S, anchor="w",
                 justify="left", wraplength=wrap).pack(fill="x", pady=(0, 6))

        def para(text, fg=MUTED, font=FONT, gap=(0, 0)):
            tk.Label(pad, text=text, bg=BG, fg=fg, font=font, anchor="w",
                     justify="left", wraplength=wrap).pack(fill="x", pady=gap)

        para(tr("三个内容源：抖音账号主页上公开的视频、图文；B 站公开的视频与音频；"
             "喜马拉雅免费播客专辑的音频。都按日期归档，下过的自动跳过，"
             "多个账号 / 视频 / 专辑排队，没下全的会自己补一遍。"
             "喜马拉雅只读专辑自己的公开 RSS，会员和付费专辑根本没有 Feed，也就抓不到；"
             "B 站只取公开能看的部分，付费与充电专属直接跳过。"
             "音频默认原样保存成 M4A；想要 MP3 就在「下载格式」里挑码率，转码在本机做。"), gap=(0, 8))
        para(tr("抖音源平时不联网。选喜马拉雅要连 www.ximalaya.com 读公开 RSS，"
             "再连 xmcdn.com 取文件；选 B 站要连 api.bilibili.com 读视频信息，"
             "再连 bilivideo.com 取文件本身。三处都只读、不登录、不上传任何内容；"
             "「检查更新」是唯一一次主动去 api.github.com 的请求，带上软件名与版本号，不带标识。"),
             gap=(0, 8))
        para(tr("抖音采集用的是系统自带的 Edge，登录状态只存在本机这个目录里；"
             "喜马拉雅和 B 站都不用浏览器，也不需要登录。"), gap=(0, 16))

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

        # 尺寸和位置一次算好（_fit_window 会把窗口夹在屏幕内）
        _fit_window(self, self.W)

    def _center(self):
        """重新摆一次位置（尺寸沿用 _fit_window 记下的那个）"""
        try:
            w, h = getattr(self, "_fit", (self.winfo_width(), self.winfo_height()))
            pw = self.app.root
            px, py = pw.winfo_rootx(), pw.winfo_rooty()
            x = px + (pw.winfo_width() - w) // 2
            y = py + max(0, (pw.winfo_height() - h) // 3)
            x = max(10, min(x, self.winfo_screenwidth() - w - 10))
            y = max(10, min(y, self.winfo_screenheight() - h - 62))
            self.geometry("%dx%d+%d+%d" % (w, h, x, y))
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

        pad = _scroll_host(self, self.W - 62, 22, 18)
        wrap = self.W - 44 - 18      # 右边留出滚动条的位置

        tk.Label(pad, text=tr("免责声明"), bg=BG, fg=CYAN, font=FONT_T,
                 anchor="w").pack(fill="x")
        tk.Frame(pad, bg=LINE, height=1).pack(fill="x", pady=(10, 12))

        xm = (getattr(app, "source", "") == "xm")
        on_bili = (getattr(app, "source", "") == "bili")
        items = [
            # 这条放最前面：名字里带平台名，必须把「不是官方」说清楚，也顺带说明白为什么能这么写
            (tr("非官方工具"),
             tr("本软件由个人开发，与抖音、哔哩哔哩、喜马拉雅及其运营方没有隶属、合作或授权关系。"
                "名字里出现平台名称，只是说明能处理哪个平台的内容，不带官方色彩，"
                "也没有得到平台的认可或推荐。")),
            (tr("做什么"), tr("把平台上公开可访问的内容，在你自己的电脑上存一份。")),
            (tr("只备份你有权保存的内容"), tr("转载、二次发布、商用，请自己先取得授权。")),
            (tr("不碰平台"),
             (tr("只调 B 站的公开接口，不登录、不破解、不模拟客户端，"
                 "不下载付费视频与充电专属内容。") if on_bili else
              tr("只读专辑自己的公开 RSS，不登录、不模拟客户端、不碰会员和付费内容。")
              if xm else
              tr("不破解、不绕过登录、不改动平台上的任何数据；用的是你自己扫码的登录状态。"))),
            (tr("不提供内容"),
             tr("软件本身不提供、不托管、不分发任何音视频；下下来的东西只在你自己的硬盘上。")),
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

        _fit_window(self, self.W)


class App:
    def __init__(self, root):
        self.root = root
        self.q = queue.Queue()
        self.store = Store()
        self.vault = Vault()
        self.meta = Meta()
        self.failq = FailQueue()
        self.hist = History()
        self.watch = Watch()               # 追更：每条列表查到哪天了
        # 本地播放：MCI 播，临时 mp3 落在数据目录的 _play 里，切歌/退出就删
        # 听过哪儿 / 听完没：播放器和导出共用这一份，别各读各写同一个 json
        # 名字不能叫 prog：主窗上已经有一个进度条 self.prog（Bar）
        self.play_pos = playpos.Progress()
        self.player = pl.Player(tmp_dir=os.path.join(data_dir(), "_play"),
                                ffmpeg_getter=lambda: (codec.find() or ""))
        self.playlist = pl.Playlist()
        self.browser = None
        self.cdp = None
        self.collector = None
        self.downloader = None

        self.items = {}
        self.secuid = ""
        self.nick = ""
        self.accounts = []
        # 内容源：douyin = 视频/图文，xm = 喜马拉雅公开 RSS（音频）
        self.source = "douyin"
        # 下载格式：默认「原样保存」。转码要花时间，替用户默认开着不礼貌 ——
        # 想要 MP3 的人自己挑码率，不要的人一个字节都不多等。
        self.codec_fmt = "orig"
        self.codec_keep = True
        # 写入封面与标签：默认开。它只改文件头，不重新编码，几百毫秒一条；
        # 关了下载器就只给你文件名（车机、播客 App 里全是「未知艺术家」）
        self.tag_on = True
        # 顺带存的东西：B站 CC 字幕存 .srt、抖音文案存 .txt。
        # 都只在「下完一条」时试一次，失败不报错、不影响下载。
        self.sub_on = True
        self.copy_on = True
        self._cover_cache = {}             # 源文件 → 封面字节（转 MP3 后要再挂一次）
        self._bsess = {}                   # B 站登录信息（不存密码，只存昵称/mid）
        self._login_stop = None
        self._codec_warned = False
        self._tc_step = -1
        self._tc_busy = False          # 正在转：这一行归进度用，别被状态覆盖
        self._prep_logged = False
        self._prep_step = 0
        try:
            with open(_pref_file(), "r", encoding="utf-8") as f:
                _pf = json.load(f) or {}
            self.source = _pf.get("source") or "douyin"
            _fmt = str(_pf.get("fmt") or "")
            if not _fmt:
                # 2.5.0 存的是 codec(True/False) + kbps，搬过来
                _fmt = str(_pf.get("kbps") or 192) if _pf.get("codec") else "orig"
            self.codec_fmt = _fmt if _fmt in FORMATS else "orig"
            self.codec_keep = bool(_pf.get("keep", True))
            self.tag_on = bool(_pf.get("tags", True))
        except Exception:
            pass
        # B 站登录凭据：本机 DPAPI 加密的那份，启动时装上（解不开就当没登录）
        try:
            self._bsess = bsession.apply() or {}
        except Exception:
            self._bsess = {}
        if self.source not in ("douyin", "xm", "bili"):
            self.source = "douyin"
        self.xm_albums = []                    # [{"id","title"}]
        self.bili_items = []                   # [{"ident","title","n"}] B 站视频 / 多P / 合集
        self._bili_kind = "audio"              # audio = 只取音频，video = 存视频
        # 记住每一档上次选的音质 / 画质：4K 得登录才有，重启就悄悄掉回 720P
        # 会让人以为 4K 不见了，所以这一项要存下来
        self._bili_q = {"audio": 192, "video": 720}
        try:
            with open(_pref_file(), "r", encoding="utf-8") as f:
                _pq = json.load(f) or {}
            for _k, _d in (("audio", 192), ("video", 720)):
                _v = int(_pq.get("bq_" + _k) or _d)
                self._bili_q[_k] = _v if _v > 0 else _d
        except Exception:
            pass
        # 文件名：日期前缀默认带（便于按时间排），编号后缀默认不带（只在同名时自动补）
        self.bili_namedate_var = tk.BooleanVar(value=True)
        self.bili_nameid_var = tk.BooleanVar(value=False)
        self._bili_detail = {}                 # ident -> 摊开后的条目，下载时不用再查一遍
        self._xm_titles = {}                   # 专辑 ID -> 标题（下载时回填列表用）
        self.collecting = False
        self.downloading = False
        self.busy = False
        self.stop_flag = False
        # 上次没下完的，从磁盘捞回来，按钮上直接显示还剩几个
        self.pending_failed = self.failq.jobs()
        self._clip_last = ""                   # 剪贴板里已经提示过的内容，别反复弹
        self._clip_url = ""                    # 提示条对应的地址
        self._clip_auto = ""                   # 上一次由剪贴板自动填进输入框的内容
        self._search_lock = threading.Lock()   # search_users 会清 handler，不能并发跑
        self.download_dir = default_download_dir()
        self._cur_base = ""                    # 当前账号的落地目录，写账号库用

        # 转码队列：一条线程按顺序转。转码吃 CPU 和磁盘，跟下载抢着跑
        # 只会两边都变慢，所以永远是「下完一批再一条一条转」。
        self.transcoder = Transcoder(on_start=self._tc_start,
                                     on_progress=self._tc_prog,
                                     on_done=self._tc_done,
                                     on_fail=self._tc_fail,
                                     on_prep=self._tc_prep)

        root.title("%s v%s" % (APP_TITLE, VERSION))
        root.configure(bg=BG)
        # 高度严格按屏幕可用高度算。笔记本常见 1366×768，1080 屏开 125% / 150%
        # 缩放后逻辑高度只有 864 / 720 —— 以前那个 max(650, ...) 的硬下限
        # 会把窗口撑出屏幕，最底下的「全部下载」就看不见了。
        # 内容按自然高度要 930 左右，放不下由右侧滚动条接管，不靠压日志区硬塞。
        try:
            _sh = root.winfo_screenheight()
        except Exception:
            _sh = 900
        # 2.8.0b：整屏内容收紧到约 970，窗口给到 1000 —— 1080 屏上底部的
        # 「运行日志」不用最大化也能看见；更矮的屏仍旧照旧出滚动条。
        _h = max(520, min(1010, _sh - 90))
        root.geometry("900x%d" % _h)
        root.minsize(800, 460)
        self._set_icon()
        self._build_menu()

        self._build()
        self._seed_vault()
        self._load_accounts()
        self._load_xm()
        self._load_bili()
        self.refresh_accounts()
        self.refresh_stat()
        self.pump()
        self._watch_clip()
        # 自动追更：默认关（文件不在就是关）。定时器 30 秒看一次表，到点叫醒
        # 既有的「全部下载」那条线程；不发标识、不轮询接口。
        self.watch_cfg = awat.load()
        root.after(30000, self._watch_tick)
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
        # 右键就能粘：不是每个人都知道 Ctrl+V，笔记本上还有触控板
        for seq in ("<Button-3>", "<Button-2>"):        # Windows / Linux 都照顾到
            e.bind(seq, lambda ev, w=e: self._entry_menu(w, ev))
        return e

    def _entry_menu(self, e, ev):
        """输入框右键菜单：粘贴 / 复制 / 剪切 / 全选 / 清空"""
        try:
            e.focus_set()
        except Exception:
            pass
        m = tk.Menu(self.root, tearoff=0, bg=PANEL2, fg=FG, bd=0,
                    activebackground=CYAN, activeforeground=ON_ACCENT, font=FONT_S)
        m.add_command(label=tr("粘贴"), command=lambda: self._entry_paste(e))
        m.add_command(label=tr("复制"), command=lambda: self._entry_copy(e, False))
        m.add_command(label=tr("剪切"), command=lambda: self._entry_copy(e, True))
        m.add_separator()
        m.add_command(label=tr("全选"),
                      command=lambda: (e.selection_range(0, "end"), e.icursor("end")))
        m.add_command(label=tr("清空"), command=lambda: e.delete(0, "end"))
        try:
            m.tk_popup(ev.x_root, ev.y_root)
        finally:
            try:
                m.grab_release()
            except Exception:
                pass
            try:
                m.destroy()
            except Exception:
                pass

    def _entry_paste(self, e):
        try:
            txt = self.root.clipboard_get() or ""
        except Exception:
            self.log(tr("剪贴板里没有文字"))
            return
        # 单行输入框塞不进换行：分享文案里那种多行文本压成一行，解析照样认
        txt = txt.replace("\r\n", " ").replace("\n", " ").replace("\r", " ")
        try:
            e.delete("sel.first", "sel.last")
        except Exception:
            pass
        try:
            e.insert("insert", txt)
        except Exception:
            pass
        e.focus_set()

    def _entry_copy(self, e, cut=False):
        try:
            txt = e.selection_get()
        except Exception:
            txt = ""
        if not txt:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(txt)
        if cut:
            try:
                e.delete("sel.first", "sel.last")
            except Exception:
                pass

    def _label(self, parent, text, fg=FG, font=FONT, **kw):
        return tk.Label(parent, text=text, bg=kw.pop("bg", BG), fg=fg, font=font, **kw)

    def _card(self, parent, title):
        outer = tk.Frame(parent, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        head = tk.Frame(outer, bg=PANEL)
        head.pack(fill="x", padx=14, pady=(8, 3))
        tk.Label(head, text=title, bg=PANEL, fg=CYAN, font=FONT_B).pack(side="left")
        body = tk.Frame(outer, bg=PANEL)
        body.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        return outer, body, head

    def _build_menu(self):
        """这里原先是窗口菜单栏（文件 / 显示 / 帮助），现在不再挂上去。

        菜单里的每一项窗口里都已经有按钮了：主题与语言在标题栏右上角，
        使用说明 / 免责 / 关于在第二行工具条，打开下载目录在日志区右边，
        「退出」这一版补到了工具条最右。「检查更新」在「关于」窗里。
        留一整行只为了把已有功能重复一遍，白占高度，所以整行去掉。
        方法名和调用点都留着，以后要加真·菜单直接往里写就行。
        """
        return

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
                  "from_var", "to_var", "dir_var", "pace_var", "bili_kind_var",
                  "bili_q_var"):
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
        # 换内容源时把旧状态丢掉，别把「● 未连接」带到喜马拉雅界面上
        if getattr(self, "_drop_status", False):
            status = ""
            self._drop_status = False

        # 子窗还是旧配色，先记下哪些开着，重画完再按新配色开回来
        opened = []
        for attr in ("_vault_win", "_work_win", "_about_win", "_disc_win",
                     "_hist_win", "_codec_win", "_login_win",
                     "_trans_win", "_play_win", "_export_win", "_watch_win",
                     "_health_win"):
            w = getattr(self, attr, None)
            try:
                if w is not None and w.winfo_exists():
                    opened.append(attr)
                    w.destroy()
            except Exception:
                pass
            setattr(self, attr, None)

        try:
            self.root.unbind_all("<MouseWheel>")   # 旧画布挂了就解绑，别越积越多
        except Exception:
            pass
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
                  "_about_win": self.open_about, "_disc_win": self.open_disclaimer,
                  "_hist_win": self.open_history, "_codec_win": self.open_codec,
                  "_trans_win": self.open_transcode, "_play_win": self.open_player,
                  "_export_win": self.open_export,
                  "_watch_win": self.open_watch,
                  "_health_win": self.open_health}.get(attr)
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

    # ---------- 可滚动主体 ----------
    def _make_scroller(self):
        """把整屏内容装进可滚动的画布，返回真正该往里放东西的 frame。

        笔记本上常见 1366×768，1080 屏开 125% / 150% 缩放后逻辑高度只有
        864 / 720。整屏内容按自然高度要 880，硬塞会把底部的「全部下载」顶出
        屏幕。所以装不下就在右侧出滚动条，装得下时它根本不显示。
        """
        host = tk.Frame(self.root, bg=BG)
        host.pack(fill="both", expand=True)
        host.rowconfigure(0, weight=1)
        host.columnconfigure(0, weight=1)

        cv = tk.Canvas(host, bg=BG, highlightthickness=0, bd=0, takefocus=0)
        cv.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(host, orient="vertical", command=cv.yview,
                           style="Dark.Vertical.TScrollbar")
        sb.grid(row=0, column=1, sticky="ns")
        sb.grid_remove()          # 先藏起来，真滚得动才出来
        cv.configure(yscrollcommand=lambda a, b: self._scroll_set(sb, a, b))

        body = tk.Frame(cv, bg=BG)
        wid = cv.create_window((0, 0), window=body, anchor="nw")
        cv.bind("<Configure>", lambda e: cv.itemconfigure(wid, width=e.width))
        body.bind("<Configure>",
                  lambda e: cv.configure(scrollregion=(0, 0, e.width, e.height)))
        self._cv, self._sb, self._body = cv, sb, body

        try:
            self.root.unbind_all("<MouseWheel>")
        except Exception:
            pass
        self.root.bind_all("<MouseWheel>", self._on_wheel, add="+")
        return body

    def _scroll_set(self, sb, first, last):
        """滚动条只在真的滚得动的时候出现，装得下时缩回去"""
        try:
            if float(first) <= 0.0 and float(last) >= 1.0:
                sb.grid_remove()
            else:
                sb.grid()
        except Exception:
            pass
        try:
            sb.set(first, last)
        except Exception:
            pass

    def _on_wheel(self, e):
        """滚轮只在指针落在这层主体上时接管；里面的列表、文本框自己会滚，别抢"""
        try:
            if not self._sb.winfo_ismapped():
                return
            w = self.root.winfo_containing(e.x_root, e.y_root)
        except Exception:
            return
        while w is not None:
            try:
                cls = w.winfo_class()
            except Exception:
                break
            if cls in ("Treeview", "Text", "Listbox", "TScrollbar"):
                return
            if w is self._body:
                break
            w = getattr(w, "master", None)
        try:
            self._cv.yview_scroll(int(-e.delta / 120), "units")
        except Exception:
            pass

    def _build(self):
        # 这两个控件只在 B 站源下建，换源时旧引用要清掉，别指向已销毁的窗口
        self._bili_q_row = None
        self._bili_fmt_lbl = None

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

        root = self._make_scroller()
        # 点窗口里任何地方都先收掉日期浮层（浮层自己是独立窗口，不会触发这条）
        try:
            self.root.unbind("<Button-1>")
        except Exception:
            pass
        self.root.bind("<Button-1>", self._any_click, add="+")

        # ---------- 顶栏：品牌名 + 语言/主题开关 ----------
        # 开关直接摆在标题栏上：不进菜单也能看见，看不懂中文菜单的人也能切
        top = tk.Frame(root, bg=BG)
        top.pack(fill="x", padx=16, pady=(9, 0))
        tk.Label(top, text="Heronry", bg=BG, fg=CYAN, font=FONT_T).pack(side="left")
        tk.Label(top, text=tr("抖音 · B站 · 喜马拉雅 下载器"), bg=BG, fg=FG,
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
        bar.pack(fill="x", padx=16, pady=(7, 7))
        # 措辞按内容源走：喜马拉雅要读 RSS、取音频，不能说「本地运行」
        if self.source == "xm":
            note = tr("联网读公开 RSS · 不上传任何内容")
        elif self.source == "bili":
            note = tr("联网读公开接口 · 不登录、不上传任何内容")
        else:
            note = tr("本地运行 · 仅「检查更新」时联网一次")
        tk.Label(bar, text=note, bg=PANEL, fg=MUTED,
                 font=FONT_S).pack(side="left", padx=12, pady=6)
        self._btn(bar, tr("退出"), self.on_close, "ghost").pack(side="right", padx=(0, 8), pady=5)
        self._btn(bar, tr("关于"), self.open_about, "ghost").pack(side="right", padx=(0, 8), pady=5)
        self._btn(bar, tr("免责"), self.open_disclaimer, "ghost").pack(side="right", padx=(0, 6), pady=5)
        self._btn(bar, tr("使用说明"), self.show_help, "ghost").pack(side="right", padx=(0, 6), pady=5)
        self._btn(bar, tr("下载历史"), self.open_history, "normal").pack(side="right", padx=(0, 6), pady=5)
        self._btn(bar, tr("抖音账号库"), self.open_vault, "primary").pack(side="right", padx=(0, 6), pady=5)
        self._btn(bar, tr("抖音作品库"), self.open_works, "normal").pack(side="right", padx=(0, 6), pady=5)

        # ---------- ① 内容源 + 列表 ----------
        _xm = (self.source == "xm")
        _bili = (self.source == "bili")
        card1, body1, head1 = self._card(
            root, tr("① 添加要下载的视频 / 合集（可以加多个）") if _bili
            else (tr("① 添加要下载的专辑（可以加多个）") if _xm
                  else tr("① 添加要备份的账号（可以加多个）")))
        card1.pack(fill="x", padx=16, pady=(3, 6))
        self.status_lbl = tk.Label(head1,
                                   text=(tr("● 公开 RSS · 不用登录") if _xm else
                                         (tr("● 公开接口 · 登录可选") if _bili
                                          else tr("● 未连接"))),
                                   bg=PANEL, fg=MUTED, font=FONT_S)
        self.status_lbl.pack(side="right")

        # 内容源：两个按钮，当前那个是实心的 —— 单选圆点在深浅两套配色下
        # 看起来几乎一样，用户分不清现在在哪一边，换成实心按钮一目了然。
        srow = tk.Frame(body1, bg=PANEL)
        srow.pack(fill="x", pady=(0, 6))
        tk.Label(srow, text=tr("内容源"), bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left")
        for val, txt in (("douyin", tr("抖音 · 视频 / 图文")),
                         ("bili", tr("B站 · 视频 / 音频")),
                         ("xm", tr("喜马拉雅 · 播客音频"))):
            self._btn(srow, txt, (lambda v=val: self.switch_source(v)),
                      "primary" if self.source == val else "normal"
                      ).pack(side="left", padx=(8, 0))
        # B 站登录：只有 B 站源才摆。登录是可选的 —— 不登也能下 720P
        self.bili_login_btn = None
        self.btn_dy_login = None
        if _bili:
            self.bili_login_btn = self._pill(srow, "", self.bili_login)
            self.bili_login_btn.pack(side="right")
            self._paint_login()
        elif not _xm:
            # 抖音登录：不登录时抖音主页只放最新约 35 条，早晚要办一次。
            # 摆在这里（跟 B 站胶囊对称），想登就登，不必等点「开始」被拦。
            # 不放顶栏：顶栏按钮多，多一个就把最后那个挤成一条缝。
            self.btn_dy_login = self._pill(srow, "", self.douyin_login)
            self.btn_dy_login.pack(side="right")
            self._paint_dy_login()

        row = tk.Frame(body1, bg=PANEL)
        row.pack(fill="x")
        self.url_var = tk.StringVar()
        e = self._entry(row, self.url_var)
        e.pack(side="left", fill="x", expand=True, ipady=5)
        e.bind("<Return>", lambda ev: self.add_account())
        self.btn_add = self._btn(row, tr("添加"), self.add_account, "primary")
        self.btn_add.pack(side="left", padx=(8, 0))
        if _xm:
            # 站内搜索接口要登录，搜名称改成借浏览器打开搜索结果页
            self.btn_search = self._btn(row, tr("搜名称"), self.search_album, "normal")
            self.btn_search.pack(side="left", padx=(6, 0))
        elif _bili:
            self.btn_search = self._btn(row, tr("打开视频页"), self._open_bili_sel, "normal")
            self.btn_search.pack(side="left", padx=(6, 0))

        if _xm:
            tk.Label(body1, text=tr("粘专辑链接，或直接打专辑 ID（如 79488738），"
                                    "也可以贴任何播客的 RSS 地址"),
                     bg=PANEL, fg=MUTED, font=FONT_S, anchor="w").pack(fill="x", pady=(3, 1))
            tk.Label(body1, text=tr("多个专辑可以用逗号或换行隔开，一次全加进来；"
                                   "只认免费播客，会员 / 付费专辑抓不到；"
                                   "只知道名字就点「搜名称」，双击列表里的专辑能打开网页核对"),
                     bg=PANEL, fg=DIM, font=FONT_S, anchor="w").pack(fill="x", pady=(0, 4))
        elif _bili:
            tk.Label(body1, text=tr("粘链接 / BV 号（如 BV1GJ411x7h7）/ av 号 / b23.tv 短链；"
                                   "从网页复制会自动填上来"),
                     bg=PANEL, fg=MUTED, font=FONT_S, anchor="w").pack(fill="x", pady=(3, 1))
            tk.Label(body1, text=tr("合集 / 多 P 默认整章全下，双击条目或点「选集」可只挑几集；"
                                   "付费 / 充电专属会跳过；贴收藏夹 / 稍后再看链接可以整夹导入"),
                     bg=PANEL, fg=DIM, font=FONT_S, anchor="w").pack(fill="x", pady=(0, 4))
        else:
            tk.Label(body1, text=tr("粘主页链接 / 分享文案，或直接打 Douyin 号、昵称（如 91718726759）"),
                     bg=PANEL, fg=MUTED, font=FONT_S, anchor="w").pack(fill="x", pady=(3, 1))
            tk.Label(body1, text=tr("多个账号可以用逗号或换行隔开；单条作品的链接只下那一条"),
                     bg=PANEL, fg=DIM, font=FONT_S, anchor="w").pack(fill="x", pady=(0, 4))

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
        # B 站多了「音质 / 画质」一行，列表矮一行刚好装得下整屏（950 时不用出滚动条）
        self.acc_list = tk.Listbox(lw, bg=PANEL2, fg=FG, selectbackground=CYAN,
                                   selectforeground=ON_ACCENT, font=FONT_S,
                                   height=3,
                                   bd=0, highlightthickness=0, activestyle="none",
                                   selectmode="extended")
        absb = ttk.Scrollbar(lw, command=self.acc_list.yview, style="Dark.Vertical.TScrollbar")
        self.acc_list.configure(yscrollcommand=absb.set)
        absb.pack(side="right", fill="y")
        self.acc_list.pack(side="left", fill="both", expand=True, padx=4, pady=4)
        self.acc_list.bind("<Double-Button-1>", self._acc_dbl)

        row2 = tk.Frame(body1, bg=PANEL)
        row2.pack(fill="x", pady=(6, 0))
        self.btn_import = self._btn(row2, tr("从文本导入"),
                                    self.import_bili if _bili
                                    else (self.import_albums if _xm else self.import_list),
                                    "primary")
        self.btn_import.pack(side="left")
        if _bili:
            # 合集 / 多 P 就在这一条里挑几集下（不选就整章全下）
            self._btn(row2, tr("选集"), self._bili_pick_eps, "ghost").pack(
                side="left", padx=(6, 0))
        self._btn(row2, tr("删除选中"), self.remove_account, "ghost").pack(side="left", padx=(6, 0))
        self._btn(row2, tr("清空列表"), self.clear_accounts, "ghost").pack(side="left", padx=6)
        self.acc_cnt = tk.Label(row2, text=tr("共 0 个"), bg=PANEL, fg=MUTED, font=FONT_S)
        self.acc_cnt.pack(side="right")
        self._btn(row2, tr("导出清单"), self.export_list, "ghost").pack(side="right", padx=(0, 10))

        row3 = tk.Frame(body1, bg=PANEL)
        row3.pack(fill="x", pady=(6, 0))
        if _xm:
            # 音频没有「视频/图文」之分，也没有点赞可抓，这一行换成格式说明
            tk.Label(row3, text=tr("格式：M4A，可选转 MP3"),
                     bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left")
            tk.Label(row3, text=tr("音频来自专辑自己的公开 Feed"),
                     bg=PANEL, fg=DIM, font=FONT_S).pack(side="right")
            self.max_var = tk.StringVar(value="0")
            self.want_var = tk.StringVar(value="post")
            self.mix_lbl = None
        elif _bili:
            self._bili_fmt_lbl = tk.Label(row3, text="", bg=PANEL, fg=MUTED, font=FONT_S)
            self._bili_fmt_lbl.pack(side="left")
            tk.Label(row3, text=tr("音频是 B 站自己的 AAC 流"),
                     bg=PANEL, fg=DIM, font=FONT_S).pack(side="right")
            self.max_var = tk.StringVar(value="0")
            self.want_var = tk.StringVar(value="post")
            self.mix_lbl = None
        else:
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
        card2.pack(fill="x", padx=16, pady=(0, 6))
        self.done_lbl = tk.Label(head2, text=tr("本地已记录 0 条"), bg=PANEL, fg=MUTED, font=FONT_S)
        self.done_lbl.pack(side="right")
        # 追更：只有点了才去问一次（平时一个请求都不发）。
        # 抖音这个源没法查（要连浏览器滑主页），所以只在另外两个源摆出来 ——
        # 摆一个只会告诉你「查不了」的按钮，不如不摆
        self._btn(head2, tr("自动追更"), self.open_watch, "ghost").pack(
            side="right", padx=(0, 6))
        self.btn_check = self._btn(head2, tr("查更新"), self.check_updates, "ghost")
        if self.source != "douyin":
            self.btn_check.pack(side="right", padx=(0, 10))

        r = tk.Frame(body2, bg=PANEL)
        r.pack(fill="x")
        tk.Label(r, text=tr("日期"), bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left")
        self.from_var = tk.StringVar()
        self.to_var = tk.StringVar()
        self._entry(r, self.from_var, width=17).pack(side="left", padx=(6, 0), ipady=3)
        self._pick_btn(r, self.from_var).pack(side="left", padx=(2, 0))
        tk.Label(r, text="→", bg=PANEL, fg=MUTED).pack(side="left", padx=4)
        self._entry(r, self.to_var, width=17).pack(side="left", ipady=3)
        self._pick_btn(r, self.to_var).pack(side="left", padx=(2, 0))
        self._btn(r, tr("全部"), self.fill_all_dates, "ghost").pack(side="left", padx=6)
        tk.Label(r, text=tr("可下拉选，也可手填；留空不限"), bg=PANEL, fg=MUTED,
                 font=FONT_S).pack(side="left", padx=6)

        r2 = tk.Frame(body2, bg=PANEL)
        r2.pack(fill="x", pady=(6, 0))
        self.type_var = tk.StringVar(value="all")
        self.bili_kind_var = tk.StringVar(value=self._bili_kind)
        self.bili_q_var = tk.StringVar(
            value=str(self._bili_q.get(self._bili_kind, 192 if self._bili_kind == "audio" else 720)))
        if _xm:
            tk.Label(r2, text=tr("音频不分类别，专辑里有什么就下什么"),
                     bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left")
        elif _bili:
            tk.Label(r2, text=tr("存什么"), bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left")
            for val, txt in (("audio", tr("只要音频")), ("video", tr("存视频（含音轨）"))):
                tk.Radiobutton(r2, text=txt, variable=self.bili_kind_var, value=val,
                               command=self._bili_kind_changed,
                               bg=PANEL, fg=FG, selectcolor=PANEL2, activebackground=PANEL,
                               activeforeground=CYAN, font=FONT_S, bd=0,
                               highlightthickness=0).pack(side="left", padx=(6, 0))
        else:
            tk.Label(r2, text=tr("类型"), bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left")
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
        # 抖音作品多，默认按月分；B 站单视频常常就一个文件，默认不分
        self.month_var = tk.BooleanVar(value=(not _xm and not _bili))
        tk.Checkbutton(r2, text=tr("按月分文件夹"), variable=self.month_var,
                       bg=PANEL, fg=FG, selectcolor=PANEL2, activebackground=PANEL,
                       activeforeground=CYAN, font=FONT_S, bd=0,
                       highlightthickness=0).pack(side="right", padx=(0, 10))

        if _bili:
            self._bili_q_row = tk.Frame(body2, bg=PANEL)
            self._bili_q_row.pack(fill="x", pady=(6, 0))
            self._bili_quality_fill()

        r3 = tk.Frame(body2, bg=PANEL)
        r3.pack(fill="x", pady=(6, 0))
        tk.Label(r3, text=tr("保存到"), bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left")
        self.dir_var = tk.StringVar(value=self.download_dir)
        self._entry(r3, self.dir_var).pack(side="left", fill="x", expand=True, padx=6, ipady=3)
        self._btn(r3, tr("更改"), self.pick_dir, "ghost").pack(side="left")

        r3b = tk.Frame(body2, bg=PANEL)
        r3b.pack(fill="x", pady=(6, 0))
        tk.Label(r3b, text=tr("下载节奏"), bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left")
        self.pace_var = tk.StringVar(value="standard")
        for val, txt in (("slow", tr("保守（一个一个来）")), ("standard", tr("标准（推荐）")), ("fast", tr("快速"))):
            tk.Radiobutton(r3b, text=txt, variable=self.pace_var, value=val,
                           bg=PANEL, fg=FG, selectcolor=PANEL2, activebackground=PANEL,
                           activeforeground=CYAN, font=FONT_S, bd=0,
                           highlightthickness=0).pack(side="left", padx=(6, 0))
        tk.Label(r3b, text=tr("慢一点不容易被限速"), bg=PANEL, fg=MUTED, font=FONT_S).pack(side="right")

        # 下载格式：原样 / MP3 三种码率。转码要耗时间，所以是用户自己挑，
        # 不替他默认开。右边那行同时兼作状态和进度：
        # 不转的时候说组件在哪儿，转的时候说转到几成、还要几分几秒。
        r3c = tk.Frame(body2, bg=PANEL)
        r3c.pack(fill="x", pady=(6, 0))
        tk.Label(r3c, text=tr("下载格式"), bg=PANEL, fg=MUTED,
                 font=FONT_S).pack(side="left")
        self._fmt_drop(r3c).pack(side="left", padx=(6, 0))
        self.tc_keep_var = tk.BooleanVar(value=bool(self.codec_keep))
        self.tc_keep = tk.Checkbutton(r3c, text=tr("保留原文件"), variable=self.tc_keep_var,
                                      command=self._on_tc_keep, bg=PANEL, fg=FG,
                                      selectcolor=PANEL2, activebackground=PANEL,
                                      activeforeground=CYAN, font=FONT_S,
                                      bd=0, highlightthickness=0)
        self.tc_keep.pack(side="left", padx=(10, 0))
        if not self.codec_on:
            self.tc_keep.configure(state="disabled")
        # 把标题 / 作者 / 封面写进文件本身（车机、播客 App 里才认得出是谁的）
        self.tag_var = tk.BooleanVar(value=bool(self.tag_on))
        self.tag_chk = tk.Checkbutton(r3c, text=tr("写入封面与标签"),
                                      variable=self.tag_var, command=self._on_tag,
                                      bg=PANEL, fg=FG, selectcolor=PANEL2,
                                      activebackground=PANEL, activeforeground=CYAN,
                                      font=FONT_S, bd=0, highlightthickness=0)
        self.tag_chk.pack(side="left", padx=(10, 0))
        self.tc_btn = self._btn(r3c, tr("组件"), self.open_codec, "ghost")
        self.tc_btn.pack(side="right")
        self.tc_lbl = tk.Label(r3c, text="", bg=PANEL, fg=MUTED, font=FONT_S)
        self.tc_lbl.pack(side="right", padx=(0, 8))
        self._paint_codec()

        r4 = tk.Frame(body2, bg=PANEL)
        r4.pack(fill="x", pady=(8, 0))
        self.btn_go = self._btn(r4, (tr("全部下载") if (_xm or _bili)
                                     else tr("全部采集并下载")),
                                self.start_batch, "go")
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

        # ---------- ③ 本地文件：转码 / 播放 ----------
        # 这两件事跟内容源无关（本地任何文件都能用），所以单独一小卡。
        # 不往顶栏挤 —— 顶栏多一个按钮，最左边那个就会被压成一条缝（2.7.1 踩过一次）。
        card2b, body2b, head2b = self._card(root, tr("③ 本地文件 · 转码与播放"))
        card2b.pack(fill="x", padx=16, pady=(0, 6))
        self._btn(head2b, tr("打开播放器"), self.open_player, "ghost").pack(side="right")
        self._btn(head2b, tr("导出到手机"), self.open_export, "ghost").pack(
            side="right", padx=(0, 6))
        self._btn(head2b, tr("批量转码"), self.open_transcode, "ghost").pack(
            side="right", padx=(0, 6))
        self._btn(head2b, tr("库体检"), self.open_health, "ghost").pack(
            side="right", padx=(0, 6))
        tk.Label(body2b,
                 text=tr("转码：M4A / MP4 / FLAC 压成 MP3（64K 起，原文件一个都不删）；"
                         "播放：下好的直接听。都在本机做，不联网。"),
                 bg=PANEL, fg=MUTED, font=FONT_S, anchor="w", justify="left",
                 wraplength=760).pack(fill="x")

        # ---------- 日志 ----------
        card3, body3, head3 = self._card(root, tr("运行日志"))
        card3.pack(fill="both", expand=True, padx=16, pady=(0, 8))
        self._btn(head3, tr("打开下载目录"), self.open_dir, "ghost").pack(side="right")

        wrap = tk.Frame(body3, bg=PANEL2)
        wrap.pack(fill="both", expand=True)
        self.log_text = tk.Text(wrap, bg=PANEL2, fg=LOGFG, insertbackground=FG,
                                relief="flat", bd=0, font=MONO, height=6, wrap="word",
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
            p = os.path.join(data_dir(), "run.log")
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
        if self.source == "xm":
            self._refresh_stat_xm()
            return
        if self.source == "bili":
            self._refresh_stat_bili()
            return
        n = len(self.items)
        v = sum(1 for it in self.items.values() if not it.get("imgs"))
        im = n - v
        cts = [it["ct"] for it in self.items.values() if it.get("ct")]
        rng = ""
        if cts:
            rng = " · %s~%s" % (time.strftime("%Y-%m-%d", time.localtime(min(cts))),
                                time.strftime("%Y-%m-%d", time.localtime(max(cts))))
        if self.mix_lbl is not None:
            self.mix_lbl.configure(text=tr("本次采集 %d 条　视频 %d ／ 图文 %d%s")
                                   % (n, v, im, rng))
        if self.secuid:
            done = self.store.count(self.secuid, list(self.items.keys())) if n else self.store.count(self.secuid)
            self.done_lbl.configure(text=tr("该号本地已记录 %d 条") % done)

    def _refresh_stat_bili(self):
        """B 站：只报「列表里这些视频一共下过多少集」"""
        try:
            total = sum(self.store.count("bili:" + a["ident"]) for a in self.bili_items)
        except Exception:
            total = 0
        try:
            self.done_lbl.configure(text=tr("本地已记录 %d 个") % total)
        except Exception:
            pass

    def _refresh_stat_xm(self):
        """喜马拉雅：不显示视频/图文配比，只报「列表里这些专辑一共下过多少集」"""
        total = sum(self.store.count("xm:" + a["id"]) for a in self.xm_albums)
        try:
            self.done_lbl.configure(text=tr("本地已记录 %d 集") % total)
        except Exception:
            pass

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
        if self.source == "xm":
            self._export_albums()
            return
        if self.source == "bili":
            self.export_bili()
            return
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

    def _export_albums(self):
        if not self.xm_albums:
            messagebox.showinfo(tr("列表是空的"), tr("先加几个专辑再导出。"))
            return
        p = filedialog.asksaveasfilename(
            title=tr("导出专辑清单"), defaultextension=".txt",
            initialfile=tr("喜马拉雅-专辑清单.txt"),
            filetypes=[(tr("文本文件"), "*.txt"), ("Markdown", "*.md")])
        if not p:
            return
        is_md = p.lower().endswith(".md")
        lines = [tr("# 喜马拉雅专辑清单"), ""] if is_md else [tr("喜马拉雅专辑清单"), ""]
        for a in self.xm_albums:
            aid, name = a.get("id") or "", a.get("title") or ""
            if is_md:
                lines.append("- %s：https://www.ximalaya.com/album/%s" % (name or aid, aid))
            else:
                lines.append("%s  https://www.ximalaya.com/album/%s" % (name or aid, aid))
        try:
            with open(p, "w", encoding="utf-8-sig") as f:
                f.write("\n".join(lines) + "\n")
            self.log(tr("已导出清单 → %s") % p)
            messagebox.showinfo(tr("导出好了"), tr("存到：\n%s") % p)
        except Exception as e:
            messagebox.showerror(tr("导出失败"), str(e))

    def add_account(self):
        text = self.url_var.get().strip()
        if self.source == "xm":
            # 贴的是播客 RSS（不是专辑链接 / ID）就走另一条：
            # 先真读一次，读不到当场说原因，不往列表里塞一个坏源
            if pod.looks_feed(text):
                self.add_rss(text)
                return
            self.add_albums(text)
            return
        if self.source == "bili":
            self.add_bili(text)
            return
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
            m1 = re.search(r"/(?:video|note)/(\d{6,})", url)
            if m1:
                # 单条作品：不进账号列表，单独走一条（不碰账号库、不跑批量）
                self.url_var.set("")
                self.one_video(url, m1.group(1))
                return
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

    # ================= 喜马拉雅：专辑列表 =================
    def switch_source(self, src):
        """换内容源：整体重画一次，输入框、日期、目录这些都留着"""
        src = src if src in ("douyin", "xm", "bili") else "douyin"
        if src == self.source:
            return
        self.source = src
        save_prefs(source=src)
        self._drop_status = True          # 换源时状态文字重新算，别沿用上一个源的
        self._rebuild_ui()

    # ================= 封面与标签 =================
    @staticmethod
    def _title_of(label):
        """文件名主干 → 干净的标题（去掉日期前缀和编号尾巴）"""
        m = re.match(r"^\d{8}_(.+?)(?:_\d{6})?$", str(label or ""))
        return (m.group(1) if m else str(label or "")).strip()

    def _cover_for(self, job):
        """这条任务的封面地址：B 站从 expand 带下来，抖音从作品索引里取"""
        src = getattr(job, "src", "") or self.source
        if src == "bili" and getattr(job, "cover", ""):
            return job.cover
        if src == "douyin":
            it = (self.items or {}).get(getattr(job, "aid", "")) or {}
            return it.get("cover") or ""
        return ""

    def _tag_file(self, path, job):
        """把标题 / 作者 / 专辑 / 封面写进文件。失败只记一行日志，绝不拖累下载"""
        if not self.tag_on or not path or not os.path.isfile(path):
            return
        ext = os.path.splitext(path)[1].lower()
        if ext not in tags.TAG_EXT:
            return
        src = getattr(job, "src", "") or self.source
        title = self._title_of(getattr(job, "label", ""))
        artist = getattr(job, "artist", "") or ""
        album = getattr(job, "album", "") or ""
        if src == "douyin":
            artist = artist or self.nick or ""
            album = album or self.nick or ""
        cov = b""
        url = self._cover_for(job)
        if url:
            cov = tags.fetch(url)
        ok, why = tags.write(path, title=title, artist=artist, album=album,
                             comment=getattr(job, "page", "") or "",
                             cover=cov)
        if ok:
            if cov:
                self._save_cover(path, cov)
                # 转 MP3 之后封面会丢（mp3 装不进视频流），这里留一份给转码线程
                if len(self._cover_cache) > 60:
                    self._cover_cache.clear()
                self._cover_cache[os.path.normcase(path)] = cov
        elif why not in ("nothing", "skip-ext", "no-file"):
            self.log(tr("标签没写进去：%s（%s）") % (os.path.basename(path), why))

    def _save_cover(self, path, cov):
        """封面另存一份同名 .jpg：做封面墙、给视频号当首图都要文件"""
        if not cov or not path:
            return ""
        p = os.path.splitext(path)[0] + ".jpg"
        if os.path.isfile(p) and os.path.getsize(p) > 512:
            return p
        try:
            with open(p, "wb") as f:
                f.write(cov)
            return p
        except Exception:
            return ""

    def _save_subs(self, path, job):
        """B站：把 CC 字幕存成同名 .srt

        要登录态才看得到字幕（未登录 x/player/v2 返回空），所以没登录直接跳过，
        不白打一次请求。字幕语言优先中文人工、其次中文 AI。
        """
        if not self.sub_on:
            return
        if (getattr(job, "src", "") or "") != "bili":
            return
        try:
            if not bl.has_cookie():
                return
        except Exception:
            return
        try:
            page = getattr(job, "page", "") or ""
            m = re.search(r"/video/(BV[0-9A-Za-z]+)", page)
            if not m:
                return
            bvid = m.group(1)
            no = 1
            mp = re.search(r"[?&]p=(\d+)", page)
            if mp:
                no = max(1, int(mp.group(1)))
            v = bl.view(bvid=bvid)
            aid = v.get("aid") or ""
            pages = v.get("pages") or []
            cid = ""
            if pages:
                cid = (pages[min(no - 1, len(pages) - 1)] or {}).get("cid") or ""
            if not (aid and cid):
                return
            dst, note = subeng.save_bili_subtitle(path, aid, cid,
                                                 cookie=bl._cookie_header())
            if dst:
                self.log(tr("顺手存了字幕：%s") % os.path.basename(dst))
            elif note and "没字幕" not in note:
                self.log(tr("字幕没存下来：%s") % note)
        except Exception:
            pass

    def _save_copy(self, path, job):
        """抖音：把文案、话题、发布信息存成同名 .txt（剪片子要抄文案）"""
        if not self.copy_on:
            return
        if (getattr(job, "src", "") or "") != "douyin":
            return
        try:
            it = (self.items or {}).get(getattr(job, "aid", "")) or {}
            if not it:
                return
            p = subeng.save_douyin_text(path, it,
                                        url=getattr(job, "page", "") or "")
            if p:
                self.log(tr("顺手存了文案：%s") % os.path.basename(p))
        except Exception:
            pass

    def _on_tag(self):
        self.tag_on = bool(self.tag_var.get())
        try:
            save_prefs(tags=self.tag_on)
        except Exception:
            pass
        if self.tag_on:
            self.log(tr("会写入封面与标签：标题、作者、专辑写进文件本身"))
        else:
            self.log(tr("不写标签了：文件里只有文件名，播放器会显示「未知艺术家」"))

    # ================= B 站登录（可选） =================
    def _paint_login(self):
        b = getattr(self, "bili_login_btn", None)
        if b is None:
            return
        try:
            if bl.has_cookie():
                name = (self._bsess or {}).get("uname") or tr("已登录")
                if (self._bsess or {}).get("vip"):
                    name += tr("（大会员）")
                b.configure(text=tr("已登录：%s") % name, fg=GREEN)
            else:
                b.configure(text=tr("登录 B站"), fg=FG)
        except Exception:
            pass

    # ---------- 抖音登录 ----------
    def _dy_remembered(self):
        """本地存过抖音登录态吗？（只读那个备份文件，不启动浏览器）"""
        try:
            from engine.browser import cookie_file
            p = cookie_file()
            if not os.path.isfile(p) or os.path.getsize(p) < 32:
                return False
            with open(p, "r", encoding="utf-8") as f:
                arr = json.load(f)
            return any(isinstance(c, dict)
                       and c.get("name") in ("sessionid", "sessionid_ss")
                       and c.get("value") for c in arr)
        except Exception:
            return False

    def _paint_dy_login(self):
        """按钮自己就说清状态，别让人点进去才知道登没登"""
        bt = getattr(self, "btn_dy_login", None)
        if bt is None:
            return
        try:
            if self.cdp and self.browser and self.browser.alive() and self._has_login():
                bt.configure(text=tr("抖音已登录"), fg=GREEN)
            elif self._dy_remembered():
                bt.configure(text=tr("登录抖音（已记住）"), fg=FG)
            else:
                bt.configure(text=tr("登录抖音"), fg=FG)
        except Exception:
            pass

    def douyin_login(self):
        """提前扫码登录抖音。

        为什么必须有这一步：抖音**没登录只放最新约 35 条**（江湖工具箱那个现象
        也是这个原因），登录后主页才会一路翻下去。所以第一次采集本来就会弹窗等扫码 ——
        这个按钮只是让你想登的时候随手登，不必等到点「开始」才被拦。
        """
        if self.busy:
            self.log(tr("正在跑别的任务，等它跑完再登录"))
            return
        if self.cdp and self.browser and self.browser.alive() and self._has_login():
            self.log(tr("抖音已经登录了，可以直接开始"))
            self._paint_dy_login()
            return
        self.busy = True
        self.log(tr("打开专用浏览器，请在窗口里扫码登录抖音（只需一次）"))

        def run():
            ok = False
            try:
                ok = self._ensure_browser()
            except Exception as e:
                self.log(tr("登录失败：%s") % e)
            try:
                if ok:
                    self.log(tr("抖音已登录，状态存在本机，下次不用再扫"))
                    self.ui(lambda: self.set_status(tr("抖音已登录"), GREEN))
                else:
                    self.log(tr("这次没登上；点「开始」时会再等你一次"))
                    self.ui(lambda: self.set_status(tr("抖音未登录"), MUTED))
            finally:
                self.busy = False
                self.ui(self._paint_dy_login)

        threading.Thread(target=run, daemon=True).start()

    def bili_login(self):
        """已登录 → 问要不要退出；未登录 → 开窗口扫码"""
        if bl.has_cookie():
            if not messagebox.askokcancel(
                    tr("退出 B 站登录"),
                    tr("忘掉本机存的 B 站登录凭据？\n\n"
                       "凭据只是本机的一个加密文件，删掉之后 1080P / 4K、"
                       "收藏夹就又不能用了；已经下好的文件一个都不受影响。")):
                return
            try:
                bsession.logout()
            except Exception:
                pass
            self._bsess = {}
            self._paint_login()
            self._bili_quality_fill()
            self.log(tr("已退出 B 站登录，本机凭据已删除"))
            return
        self._open_login_win()

    def _open_login_win(self):
        w = getattr(self, "_login_win", None)
        if w is not None and w.winfo_exists():
            w.lift()
            return
        w = tk.Toplevel(self.root)
        self._login_win = w
        w.title(tr("登录 B站"))
        w.configure(bg=BG)
        w.transient(self.root)
        w.resizable(False, False)
        box = tk.Frame(w, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        box.pack(fill="both", expand=True, padx=12, pady=12)
        tk.Label(box, text=tr("在打开的浏览器窗口里扫码登录"),
                 bg=PANEL, fg=FG, font=FONT_B).pack(anchor="w", padx=14, pady=(12, 4))
        for line in (tr("· 用的是你自己的 Edge，独立配置目录，跟你平时用的浏览器互不影响"),
                     tr("· 程序不碰账号密码、不填表单，只在你登录成功后读一次 cookie"),
                     tr("· 读到的凭据用 Windows 自带的 DPAPI 加密，存在本机的「B站登录.json」"),
                     tr("· 换个 Windows 账号或者拷到别的电脑上都解不开；不上传、不联网"),
                     tr("· 登录之后能下 1080P / 4K，也能整夹导入收藏夹和稍后再看")):
            tk.Label(box, text=line, bg=PANEL, fg=MUTED, font=FONT_S,
                     anchor="w", justify="left").pack(fill="x", padx=14, pady=(0, 2))
        self._login_st = tk.Label(box, text=tr("正在打开登录窗口…"), bg=PANEL,
                                  fg=CYAN, font=FONT_S, anchor="w")
        self._login_st.pack(fill="x", padx=14, pady=(8, 10))
        row = tk.Frame(box, bg=PANEL)
        row.pack(fill="x", padx=14, pady=(0, 12))
        self._login_cancel = self._btn(row, tr("取消"), self._cancel_login, "ghost")
        self._login_cancel.pack(side="right")
        self._login_stop = threading.Event()
        w.protocol("WM_DELETE_WINDOW", self._cancel_login)
        threading.Thread(target=self._login_thread, daemon=True).start()

    def _login_step(self, text):
        try:
            if self._login_win is not None and self._login_win.winfo_exists():
                self._login_st.configure(text=text)
        except Exception:
            pass

    def _cancel_login(self):
        try:
            if self._login_stop is not None:
                self._login_stop.set()
        except Exception:
            pass
        self._close_login_win()
        self.log(tr("已取消登录"))

    def _close_login_win(self):
        w = getattr(self, "_login_win", None)
        self._login_win = None
        try:
            if w is not None and w.winfo_exists():
                w.destroy()
        except Exception:
            pass

    def _login_thread(self):
        info = {}
        try:
            info = bsession.login(log=self.log,
                                  on_step=lambda t, c=None:
                                  self.ui(lambda: self._login_step(t)),
                                  stop=self._login_stop) or {}
        except Exception as e:
            self.log(tr("登录出错：%s") % e)
        def done():
            self._close_login_win()
            if info:
                self._bsess = info
                self._paint_login()
                self._bili_quality_fill()
                self.log(tr("登录成功：%s%s") % (
                    info.get("uname") or "",
                    tr("（大会员）") if info.get("vip") else ""))
                self.log(tr("现在可以下 1080P / 4K，也能贴收藏夹、稍后再看链接整夹导入"))
            else:
                self.log(tr("这次没登上，随时可以再点「登录 B站」"))
        self.ui(done)

    # ================= 追更：查更新 =================
    def check_updates(self):
        """点一下才去问：每条列表里有没有新的。平时一个请求都不发"""
        if self.busy or self.collecting or self.downloading:
            self.log(tr("正在跑别的任务，等这一轮停下再查"))
            return
        if self.source == "douyin":
            messagebox.showinfo(
                tr("查更新"),
                tr("抖音这个源要看有没有新的，得连着浏览器把主页滑一遍，\n"
                   "成本跟真下一遍差不多，所以这里不猜。\n\n"
                   "直接点「全部采集并下载」就行：已下过的会跳过，只下新的。\n"
                   "喜马拉雅和 B 站可以直接查。"))
            return
        src = list(self.bili_items if self.source == "bili" else self.xm_albums)
        if not src:
            messagebox.showinfo(tr("查更新"), tr("列表里还没有内容，先添加几个。"))
            return
        threading.Thread(target=self._check_thread, args=(src,), daemon=True).start()

    def _check_thread(self, items):
        self.busy = True
        self.ui(lambda: self.btn_check.configure(state="disabled"))
        total_new = 0
        try:
            first_time = 0
            for i, a in enumerate(items):
                if self.stop_flag:
                    break
                if self.source == "bili":
                    ident = a.get("ident") or ""
                    key = Watch.key("bili", ident)
                    try:
                        r = bl.latest(ident, since=self.watch.last(key))
                    except Exception as e:
                        self.log(tr("查不到《%s》：%s") % (a.get("title") or ident, e))
                        continue
                else:
                    aid = a.get("id") or ""
                    key = Watch.key("xm", aid)
                    try:
                        if a.get("feed"):
                            r = pod.latest(a["feed"], since=self.watch.last(key))
                        else:
                            r = xm.latest(aid, since=self.watch.last(key))
                    except Exception as e:
                        self.log(tr("查不到《%s》：%s") % (a.get("title") or aid, e))
                        continue
                last = self.watch.last(key)
                name = (r.get("title") or a.get("title") or "")[:30]
                if not last:
                    first_time += 1
                    a["_new"] = 0
                    self.log(tr("《%s》：%d 集，第一次记下进度（%s）")
                             % (name, int(r.get("count") or 0),
                                _ymd_of(r.get("last"))))
                else:
                    n = int(r.get("new") or 0)
                    a["_new"] = n
                    total_new += n
                    if n:
                        self.log(tr("《%s》：有 %d 条新的（上次记到 %s）")
                                 % (name, n, _ymd_of(last)))
                    else:
                        self.log(tr("《%s》：没有更新") % name)
                self.ui(self.refresh_accounts)
                if self.source == "bili":
                    self._save_bili()
                else:
                    self._save_xm()
                time.sleep(0.2)
        except Exception as e:
            self.log(tr("查更新出错：%s") % e)
        finally:
            self.busy = False
            self.ui(lambda: self.btn_check.configure(state="normal"))
            self.ui(self.refresh_accounts)
        if total_new:
            self.log(tr("======== 查到 %d 条新的，点「全部下载」只下这些 ========")
                     % total_new)
        elif first_time:
            self.log(tr("======== 第一次查，进度已经记下了；以后只报新增 ========"))
        else:
            self.log(tr("======== 都看过了，没有新的 ========"))

    # ================= B 站：视频 / 多 P / 合集 =================
    def _bili_file(self):
        return os.path.join(data_dir(), "B站列表.json")

    def _save_bili(self):
        try:
            with open(self._bili_file(), "w", encoding="utf-8") as f:
                json.dump(self.bili_items, f, ensure_ascii=False, indent=1)
        except Exception:
            pass

    def _load_bili(self):
        try:
            with open(self._bili_file(), "r", encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, list):
                self.bili_items = [a for a in d
                                   if isinstance(a, dict) and a.get("ident")]
        except Exception:
            pass

    def _save_q(self):
        try:
            save_prefs(bq_audio=int(self._bili_q.get("audio") or 192),
                       bq_video=int(self._bili_q.get("video") or 720))
        except Exception:
            pass

    def _bili_pick_q(self):
        """用户点了音质 / 画质：这一档就是「想要的」，存下来下次还用它

        注意只有这里会写 _bili_q。自动回退（未登录时 4K → 720P）是显示层的事，
        不能把用户想要的档位覆盖掉，否则重新登录就回不到 4K 了。
        """
        kind = self.bili_kind_var.get()
        try:
            self._bili_q[kind] = int(self.bili_q_var.get())
        except Exception:
            pass
        self._save_q()
        self._bili_fmt_update()

    def _bili_fmt_update(self):
        """列表下面那行格式说明，跟着「存什么」换；顺带说明文件名长什么样"""
        lbl = getattr(self, "_bili_fmt_lbl", None)
        if lbl is None:
            return
        try:
            try:
                _named = bool(self.bili_namedate_var.get())
                _nameid = bool(self.bili_nameid_var.get())
            except Exception:
                _named, _nameid = True, False
            tail = ""
            if not _nameid:
                tail = tr("；同名时自动补编号，不会覆盖")
            if self.bili_kind_var.get() == "video":
                lbl.configure(text=tr("格式：MP4 · 整段单文件，含音轨") + tail)
            elif self.codec_on:
                lbl.configure(text=(tr("格式：MP3 %dK · 下载完自动转")
                                    % self.codec_kbps) + tail)
            else:
                lbl.configure(text=tr("格式：M4A，可选转 MP3") + tail)
        except Exception:
            pass

    def _bili_kind_changed(self):
        """"存什么"换了：把这一档想要的音质 / 画质摆出来，再重画那一行"""
        kind = self.bili_kind_var.get()
        self._bili_kind = kind
        self.bili_q_var.set(str(self._bili_q.get(
            kind, 192 if kind == "audio" else 720)))
        self._bili_quality_fill()
        self._bili_fmt_update()

    def _bili_quality_fill(self):
        """音质 / 画质单选：音频三档（64 / 132 / 192），视频看有没有登录

        未登录：720P / 360P。整段 mp4 那条通道给到 720P 就到底了，再往上
        必须是分离流（要登录 + 要合流），摆一个点不出东西的档位比不摆更糟。
        登录后：多出 1080P / 4K，画面声音分开下，下完用 ffmpeg 合成（-c copy）。
        所以档位是跟着登录态长出来的，退出登录就把高过 720P 的选择收回来。
        """
        row = getattr(self, "_bili_q_row", None)
        if row is None:
            return
        try:
            kids = list(row.winfo_children())
        except Exception:
            return                      # 窗口已经跟着换源销毁了，没什么可画的
        for w in kids:
            try:
                w.destroy()
            except Exception:
                pass
        kind = self.bili_kind_var.get()
        if kind != "audio":
            _logged = False
            try:
                _logged = bl.has_cookie()
            except Exception:
                _logged = False
            tiers = ((2160, "4K"), (1080, "1080P"), (720, "720P"), (360, "360P")) \
                if _logged else ((720, "720P"), (360, "360P"))
            # 显示的那一档 = 想要的那一档，取不到就退到最近的低档：
            # 未登录时 4K 摆出来也点不出东西，就先显示 720P；但 _bili_q 里
            # 记的「想要」不动，重新登录会自动跳回 4K
            try:
                want = int(self._bili_q.get("video") or 720)
                vals = [q for q, _t in tiers]
                low = [q for q in vals if q <= want]
                eff = want if want in vals else (max(low) if low else min(vals))
                if str(eff) != str(self.bili_q_var.get()):
                    self.bili_q_var.set(str(eff))
            except Exception:
                pass
        if kind == "audio":
            tk.Label(row, text=tr("音质"), bg=PANEL, fg=MUTED,
                     font=FONT_S).pack(side="left")
            for kb in (64, 132, 192):
                tk.Radiobutton(row, text="%dK" % kb, variable=self.bili_q_var,
                               value=str(kb), command=self._bili_pick_q,
                               bg=PANEL, fg=FG, selectcolor=PANEL2,
                               activebackground=PANEL, activeforeground=CYAN,
                               font=FONT_S, bd=0,
                               highlightthickness=0).pack(side="left", padx=(6, 0))
            tk.Label(row, text=tr("132K 够听，192K 留着听音乐"), bg=PANEL, fg=MUTED,
                     font=FONT_S).pack(side="left", padx=6)
        else:
            tk.Label(row, text=tr("画质"), bg=PANEL, fg=MUTED,
                     font=FONT_S).pack(side="left")
            for q, txt in tiers:
                tk.Radiobutton(row, text=txt, variable=self.bili_q_var,
                               value=str(q), command=self._bili_pick_q,
                               bg=PANEL, fg=FG, selectcolor=PANEL2,
                               activebackground=PANEL, activeforeground=CYAN,
                               font=FONT_S, bd=0,
                               highlightthickness=0).pack(side="left", padx=(6, 0))
            if _logged:
                tk.Label(row, text=tr("1080P 以上画面声音分开下，下完自动合成"),
                         bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left", padx=6)
            else:
                tk.Label(row, text=tr("整段 mp4，自带音轨"), bg=PANEL, fg=MUTED,
                         font=FONT_S).pack(side="left", padx=6)
                tk.Label(row, text=tr("登录后可下 1080P / 4K"), bg=PANEL, fg=CYAN,
                         font=FONT_S).pack(side="left", padx=4)
        # 右侧：文件名两个开关（日期前缀 / 编号后缀），默认只带日期
        tk.Checkbutton(row, text=tr("带编号"), variable=self.bili_nameid_var,
                       command=self._bili_fmt_update,
                       bg=PANEL, fg=FG, selectcolor=PANEL2, activebackground=PANEL,
                       activeforeground=CYAN, font=FONT_S, bd=0,
                       highlightthickness=0).pack(side="right", padx=(0, 8))
        tk.Checkbutton(row, text=tr("带日期"), variable=self.bili_namedate_var,
                       command=self._bili_fmt_update,
                       bg=PANEL, fg=FG, selectcolor=PANEL2, activebackground=PANEL,
                       activeforeground=CYAN, font=FONT_S, bd=0,
                       highlightthickness=0).pack(side="right", padx=(0, 4))
        tk.Label(row, text=tr("文件名"), bg=PANEL, fg=MUTED,
                 font=FONT_S).pack(side="right", padx=(0, 6))
        self._bili_fmt_update()

    def _bili_sel_count(self, it):
        """这条选了几集。没挑过（=全要）返回 None，别在列表上写「已选 12」"""
        saved = it.get("eps") or []
        sel = it.get("sel")
        if sel is None or not saved:
            return None
        try:
            return len([k for k in sel if 0 <= int(k) < len(saved)])
        except Exception:
            return None

    def _bili_pick(self, it, eps_all):
        """按列表里存的选集，从这次 expand 的结果里挑出真的要下的那几集

        存的是分集表里的下标，比对用 cid —— B 站把顺序换了也认得出来。
        返回 (条目列表, 是不是真的筛过)。
        """
        saved = it.get("eps") or []
        sel = it.get("sel")
        if sel is None or not saved:
            return eps_all, False
        want = set()
        for k in sel:
            try:
                k = int(k)
            except Exception:
                continue
            if 0 <= k < len(saved):
                cid = saved[k].get("cid")
                if cid:
                    want.add(str(cid))
        if not want:
            return eps_all, False
        got = [e for e in eps_all if str(e.get("cid")) in want]
        if not got:
            self.log(tr("选集里那几集这次没取到，改成整章下"))
            return eps_all, False
        return got, True

    def _bili_ident_of(self, it):
        """parse_inputs 的一条 → 统一的标识（BVxxx / av12345）"""
        if it.get("short"):
            return bl.resolve_short(it["short"])
        if it.get("bvid"):
            return it["bvid"]
        if it.get("aid"):
            return "av" + str(it["aid"])
        return ""

    def _bili_view(self, ident):
        if ident.startswith("BV"):
            return bl.view(bvid=ident)
        return bl.view(aid=ident[2:])

    def add_bili(self, text):
        """一次粘一个或一堆：链接 / BV / av / 短链都认，重复的自动跳过"""
        text = (text or "").strip()
        if not text:
            messagebox.showinfo(tr("提示"),
                                tr("先粘一个 B 站视频链接，或者直接打 BV 号（如 BV1GJ411x7h7）。"))
            return
        # 先看是不是收藏夹 / 稍后再看（这两类要整夹读，跟单个视频不是一条路）
        lst = bl.parse_list(text)
        if lst:
            self.url_var.set("")
            self.btn_add.configure(state="disabled")
            self.set_status(tr("正在读列表…"), ORANGE, True)
            threading.Thread(target=self._bili_add_list_thread, args=(lst,),
                             daemon=True).start()
            return
        got = bl.parse_inputs(text)
        if not got:
            self.log(tr("这一条里没认出 B 站视频：%s") % text[:60])
            self.log(tr("粘视频链接、BV 号、av 号或 b23.tv 短链都行"))
            return
        self.url_var.set("")
        self.btn_add.configure(state="disabled")
        self.set_status(tr("正在读取视频信息…"), ORANGE, True)
        threading.Thread(target=self._bili_add_thread, args=(got,), daemon=True).start()

    def _bili_add_thread(self, got):
        added = 0
        try:
            for it in got:
                if self.stop_flag:
                    break
                ident = self._bili_ident_of(it)
                if not ident:
                    self.log(tr("这条链接打不开：%s") % (it.get("short") or "?"))
                    continue
                if any(a.get("ident") == ident for a in self.bili_items):
                    continue
                try:
                    v = self._bili_view(ident)
                except RuntimeError as e:
                    self.log(tr("%s 读不到：%s") % (ident, e))
                    continue
                why = bl.paid_reason(v)
                if why:
                    self.log(tr("《%s》：%s，跳过")
                             % ((v.get("title") or ident)[:30], why))
                    continue
                eps, title = bl.expand(v)
                if (v.get("ugc_season") or {}).get("sections"):
                    kind = tr("合集")
                elif len(v.get("pages") or []) > 1:
                    kind = tr("多 P")
                else:
                    kind = tr("单个")
                fresh = {"ident": ident, "title": title,
                         "n": len(eps), "kind": kind}
                if len(eps) > 1:
                    # 顺手把分集目录存下来：选集窗口直接读，不用再联网问一次
                    fresh["eps"] = [{"cid": e.get("cid"),
                                     "title": (e.get("title") or "")[:80],
                                     "no": e.get("no") or 0} for e in eps]
                self.bili_items.append(fresh)
                added += 1
                _sp = bl.span(eps)
                self.log(tr("已加入：《%s》%s %s %d 集")
                         % (title[:40], kind, _sp, len(eps)))
                if len(eps) > 1:
                    self.log(tr("只想下其中几集：双击这一条，或者点「选集」"))
                self.ui(self.refresh_accounts)
        except Exception as e:
            self.log(tr("批量添加出错：%s") % e)
        finally:
            self._save_bili()
            self.ui(lambda: self.btn_add.configure(state="normal"))
            self.ui(self.refresh_stat)
            if added:
                self.set_status(tr("已添加 %d 个") % added, GREEN)
            else:
                self.set_status(tr("一个也没加进来"), RED)

    def _bili_add_list_thread(self, lst):
        """收藏夹 / 稍后再看：整夹读成一个条目，下载时再逐个展开

        为什么不在添加时就拆成几十条：那要几十次 view 请求，加一次等半分钟，
        列表还会被刷满。这里只记下 bvid 清单，下载时按条走同一条老路。
        """
        added = 0
        try:
            if lst.get("later"):
                vids = bl.watchlater()
                title = tr("稍后再看")
                ident = "later"
                kind = tr("稍后再看")
            else:
                title, vids = bl.fav_list(lst["fav"])
                title = title or (tr("收藏夹 %s") % lst["fav"])
                ident = "fav:%s" % lst["fav"]
                kind = tr("收藏夹")
            if not vids:
                self.log(tr("《%s》是空的，或者里面没有视频") % title[:30])
                return
            if any(a.get("ident") == ident for a in self.bili_items):
                self.log(tr("《%s》已经在列表里了") % title[:30])
                return
            self.bili_items.append({"ident": ident, "title": title,
                                    "n": len(vids), "kind": kind,
                                    "_list": [v.get("bvid") for v in vids
                                              if v.get("bvid")]})
            added = 1
            self.log(tr("已加入%s：《%s》%d 条") % (kind, title[:40], len(vids)))
            self.log(tr("下载时按条展开，已下过的照样跳过"))
            self.ui(self.refresh_accounts)
        except Exception as e:
            self.log(tr("读列表出错：%s") % e)
        finally:
            self._save_bili()
            self.ui(lambda: self.btn_add.configure(state="normal"))
            self.ui(self.refresh_stat)
            if added:
                self.set_status(tr("已添加 %d 个") % added, GREEN)
            else:
                self.set_status(tr("没加进来"), RED)

    def import_bili(self):
        p = filedialog.askopenfilename(
            title=tr("选择 B 站链接清单"),
            filetypes=[(tr("文本文件"), "*.txt"), (tr("所有文件"), "*.*")])
        if not p:
            return
        try:
            with open(p, "r", encoding="utf-8", errors="replace") as f:
                txt = f.read()
        except Exception as e:
            messagebox.showerror(tr("读不了这个文件"), str(e))
            return
        self.add_bili(txt)

    def export_bili(self):
        if not self.bili_items:
            messagebox.showinfo(tr("列表是空的"), tr("先加几个视频再导出。"))
            return
        p = filedialog.asksaveasfilename(
            title=tr("导出 B 站清单"), defaultextension=".txt",
            initialfile=tr("Bilibili-视频清单.txt"),
            filetypes=[(tr("文本文件"), "*.txt"), ("Markdown", "*.md")])
        if not p:
            return
        is_md = p.lower().endswith(".md")
        lines = [tr("# B 站视频清单"), ""] if is_md else [tr("B 站视频清单"), ""]
        for i, a in enumerate(self.bili_items, 1):
            ident = a.get("ident") or ""
            url = "https://www.bilibili.com/video/%s/" % ident
            head = a.get("title") or (tr("视频 %d") % i)
            lines.append(("- [%s](%s)" % (head, url)) if is_md
                         else ("%s  %s" % (head, url)))
        try:
            with open(p, "w", encoding="utf-8-sig") as f:
                f.write("\n".join(lines) + "\n")
            self.log(tr("已导出 %d 条到 %s") % (len(self.bili_items), p))
        except Exception as e:
            messagebox.showerror(tr("写不了这个文件"), str(e))

    def _open_bili_sel(self, _ev=None):
        """双击列表 / 点「打开视频页」：用系统浏览器打开核对一眼"""
        if self.source != "bili":
            return
        ident = ""
        sel = list(self.acc_list.curselection())
        if sel:
            try:
                ident = self.bili_items[sel[0]].get("ident") or ""
            except Exception:
                ident = ""
        if not ident:
            got = bl.parse_inputs(self.url_var.get())
            if got:
                ident = self._bili_ident_of(got[0])
        if not ident:
            self.log(tr("先在列表里选一个视频，或者在上面的框里粘链接"))
            return
        self._open_url("https://www.bilibili.com/video/%s/" % ident)

    def _acc_dbl(self, ev=None):
        """双击列表：B 站多集就直接挑几集，其余源还是原来的「打开网页核对」"""
        if self.source == "bili":
            it = self._bili_sel_item()
            if it is not None and int(it.get("n") or 0) > 1:
                self._bili_pick_eps()
                return
            self._open_bili_sel()
            return
        self._open_album_sel(ev)

    def _bili_sel_item(self):
        """列表里选中的第一个 B 站条目（没选返回 None）"""
        try:
            sel = list(self.acc_list.curselection())
        except Exception:
            sel = []
        if not sel:
            return None
        i = int(sel[0])
        if 0 <= i < len(self.bili_items):
            return self.bili_items[i]
        return None

    def _bili_pick_eps(self, ev=None):
        """选集：合集 / 多 P 里只挑几集下；不挑就整章全下"""
        if self.source != "bili":
            return
        it = self._bili_sel_item()
        if it is None:
            messagebox.showinfo(tr("提示"), tr("先在列表里点一下要挑集的视频。"))
            return
        eps = it.get("eps") or []
        if not eps:
            # 旧版本加的条目没存分集表，联网取一次并回填，以后就不用再问接口
            self.set_status(tr("正在读取分集…"), ORANGE, True)
            try:
                v = self._bili_view(it.get("ident") or "")
                got, title = bl.expand(v)
            except Exception as e:
                self.set_status(tr("读不到这一条"), RED)
                self.log(tr("读不到分集：%s") % e)
                return
            eps = [{"cid": e.get("cid"), "title": (e.get("title") or "")[:80],
                    "no": e.get("no") or 0} for e in got]
            it["n"] = len(got) or it.get("n")
            if title:
                it["title"] = title
            it["eps"] = eps
            self._save_bili()
            self.refresh_accounts()
        if len(eps) <= 1:
            messagebox.showinfo(tr("这一条只有一集"),
                                tr("单个视频不用挑，直接下载就行。"))
            return
        self._bili_eps_win(it, eps)

    def _bili_eps_win(self, it, eps):
        """选集窗口：每集一个勾，勾着的才下"""
        old = getattr(self, "_bili_ep_win", None)
        try:
            if old is not None and old.winfo_exists():
                old.lift()
                old.focus_force()
                return
        except Exception:
            pass
        title = (it.get("title") or it.get("ident") or "").strip()
        win = tk.Toplevel(self.root)
        win.title(tr("选集 — %s") % (title[:40] or tr("B 站视频")))
        win.configure(bg=BG)
        try:
            win.transient(self.root)
        except Exception:
            pass
        self._bili_ep_win = win

        head = tk.Frame(win, bg=BG)
        head.pack(fill="x", padx=14, pady=(12, 2))
        tk.Label(head, text=title[:70] or tr("B 站视频"), bg=BG, fg=FG, font=FONT_B,
                 anchor="w", justify="left").pack(fill="x")
        tk.Label(head, text=tr("点一下勾上 / 再点取消；全勾着就是整章全下"),
                 bg=BG, fg=MUTED, font=FONT_S, anchor="w").pack(fill="x", pady=(2, 0))

        host = tk.Frame(win, bg=PANEL2, highlightthickness=1, highlightbackground=LINE)
        host.pack(fill="both", expand=True, padx=14, pady=(8, 8))
        host.rowconfigure(0, weight=1)
        host.columnconfigure(0, weight=1)
        cv = tk.Canvas(host, bg=PANEL2, highlightthickness=0, bd=0, takefocus=0)
        cv.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(host, orient="vertical", command=cv.yview,
                           style="Dark.Vertical.TScrollbar")
        sb.grid(row=0, column=1, sticky="ns")
        cv.configure(yscrollcommand=sb.set)
        inner = tk.Frame(cv, bg=PANEL2)
        wid = cv.create_window((0, 0), window=inner, anchor="nw")
        cv.bind("<Configure>", lambda e: cv.itemconfigure(wid, width=e.width))
        inner.bind("<Configure>",
                   lambda e: cv.configure(scrollregion=(0, 0, e.width, e.height)))

        def roll(e):
            try:
                cv.yview_scroll(int(-e.delta / 120), "units")
            except Exception:
                pass
            return "break"            # 别把滚轮事件漏给主窗

        win.bind("<MouseWheel>", roll)

        vars_ = []
        saved = it.get("eps") or []
        chosen = None
        if it.get("sel") is not None:
            chosen = set()
            for k in it.get("sel") or []:
                try:
                    chosen.add(int(k))
                except Exception:
                    pass
        for i, e in enumerate(eps):
            v = tk.BooleanVar(value=(chosen is None) or (i in chosen))
            vars_.append(v)
            no = e.get("no") or (i + 1)
            t = (e.get("title") or "").strip() or tr("第 %d 集") % no
            cb = tk.Checkbutton(inner, text="%02d  %s" % (no, t), variable=v,
                                bg=PANEL2, fg=FG, selectcolor=PANEL,
                                activebackground=PANEL2, activeforeground=CYAN,
                                font=FONT_S, bd=0, highlightthickness=0,
                                anchor="w", justify="left", wraplength=600,
                                command=lambda: upd())
            cb.pack(fill="x", padx=4, pady=1)
            cb.bind("<MouseWheel>", roll)

        bot = tk.Frame(win, bg=BG)
        bot.pack(fill="x", padx=14, pady=(0, 12))
        cnt = tk.Label(bot, text="", bg=BG, fg=CYAN, font=FONT_S)
        cnt.pack(side="left")

        def upd():
            n = sum(1 for v in vars_ if v.get())
            try:
                cnt.configure(text=tr("共 %d 集，已选 %d 集") % (len(vars_), n))
            except Exception:
                pass
            try:
                ok_btn.configure(state=("normal" if n else "disabled"))
            except Exception:
                pass

        def sel_all():
            for v in vars_:
                v.set(True)
            upd()

        def sel_none():
            for v in vars_:
                v.set(False)
            upd()

        def invert():
            for v in vars_:
                v.set(not v.get())
            upd()

        self._btn(bot, tr("全选"), sel_all, "ghost").pack(side="left", padx=(10, 0))
        self._btn(bot, tr("全不选"), sel_none, "ghost").pack(side="left", padx=6)
        self._btn(bot, tr("反选"), invert, "ghost").pack(side="left")
        ok_btn = self._btn(bot, tr("确定"), None, "primary")
        ok_btn.pack(side="right")

        def close():
            try:
                win.destroy()
            except Exception:
                pass
            if getattr(self, "_bili_ep_win", None) is win:
                self._bili_ep_win = None

        def apply_sel():
            idx = [i for i, v in enumerate(vars_) if v.get()]
            if not idx:
                messagebox.showinfo(tr("提示"), tr("一集都没勾，那就别下这条了。"))
                return
            if len(idx) == len(vars_):
                it.pop("sel", None)          # 全勾 = 不挑，下次加新集也自动带上
            else:
                it["sel"] = idx
            self._save_bili()
            self.refresh_accounts()
            self.refresh_stat()
            self.log(tr("《%s》选了 %d / %d 集")
                     % ((it.get("title") or "")[:30], len(idx), len(vars_)))
            self.set_status(tr("已选 %d 集") % len(idx), GREEN)
            close()

        ok_btn.configure(command=apply_sel)
        self._btn(bot, tr("取消"), close, "ghost").pack(side="right", padx=(0, 6))

        upd()
        try:
            win.update_idletasks()
            px, py = self.root.winfo_rootx(), self.root.winfo_rooty()
            pw, ph = self.root.winfo_width(), self.root.winfo_height()
            w = min(780, max(520, pw - 120))
            h = min(600, max(360, len(eps) * 27 + 200))
            win.geometry("%dx%d+%d+%d"
                         % (w, h, px + max(0, (pw - w) // 2),
                            py + max(20, (ph - h) // 3)))
        except Exception:
            win.geometry("740x560")
        try:
            win.grab_set()
        except Exception:
            pass
        win.protocol("WM_DELETE_WINDOW", close)

    def _start_bili_batch(self):
        if not self.bili_items:
            messagebox.showinfo(tr("还没加视频"),
                                tr("先在 ① 里添加要下载的视频或合集。\n\n"
                                   "粘视频链接、BV 号，或 b23.tv 短链都行。"))
            return
        d = (self.dir_var.get() or "").strip() or self.download_dir
        if not os.path.isdir(d):
            try:
                os.makedirs(d, exist_ok=True)
            except Exception as e:
                messagebox.showerror(tr("目录不可用"), str(e))
                return
        if not parse_date_ok(self.from_var.get(), False)[1]:
            messagebox.showwarning(tr("日期格式"),
                                   tr("起始日期看不懂。可以写 2026、2026-12、2026-12-13、"
                                      "2026-12-13 17:05，或者留空表示不限"))
            return
        if not parse_date_ok(self.to_var.get(), True)[1]:
            messagebox.showwarning(tr("日期格式"),
                                   tr("结束日期看不懂。可以写 2026、2026-12、2026-12-13、"
                                      "2026-12-13 17:05，或者留空表示不限"))
            return

        self.busy = True
        self.stop_flag = False
        self.btn_go.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        self.btn_add.configure(state="disabled")
        self.set_status(tr("开始处理 %d 个视频…") % len(self.bili_items), CYAN, True)
        self.log("")
        self.log(tr("======== 开始下载 %d 个视频 / 合集 ========") % len(self.bili_items))
        threading.Thread(target=self._bili_batch_thread, daemon=True).start()

    def _bili_batch_thread(self):
        ok_sum = 0
        fail_sum = 0
        try:
            # 收藏夹 / 稍后再看先在内存里摊成一条条，别写回列表
            queue = []
            for _it in list(self.bili_items):
                if _it.get("_list"):
                    for _bv in _it["_list"]:
                        queue.append({"ident": _bv, "title": "",
                                      "_from": _it.get("title") or ""})
                else:
                    queue.append(_it)
            total = len(queue)
            for i, it in enumerate(queue):
                if self.stop_flag:
                    self.log(tr("已停止，剩下的不再处理"))
                    break
                ident = it.get("ident") or ""
                self.log("")
                self.log("——— [%d/%d] %s ———" % (i + 1, total,
                                                it.get("title") or ident))
                self.ui(lambda i=i: self.set_status(
                    tr("第 %d/%d 个") % (i + 1, total), CYAN, True))
                try:
                    v = self._bili_view(ident)
                except RuntimeError as e:
                    self.log(tr("读不到这个视频：%s") % e)
                    fail_sum += 1
                    continue
                why = bl.paid_reason(v)
                if why:
                    self.log(tr("%s，跳过") % why)
                    continue
                eps_all, title = bl.expand(v)
                if title and title != it.get("title"):
                    it["title"] = title
                    self.ui(self.refresh_accounts)
                _sp = bl.span(eps_all)
                if _sp:
                    self.log(tr("《%s》：共 %d 集（%s）") % (title, len(eps_all), _sp))
                else:
                    self.log(tr("《%s》：共 %d 集") % (title, len(eps_all)))
                if not eps_all:
                    self.log(tr("这个视频里没有可下载的内容"))
                    continue
                eps, picked = self._bili_pick(it, eps_all)
                if picked:
                    self.log(tr("这条只勾了 %d 集，其余不下") % len(eps))
                # 只勾了一集也还是合集，文件该留在合集自己的目录里
                jobs, stat, base = self._bili_make_jobs(
                    eps, title, ident, subdir=(len(eps_all) > 1))
                if stat.get("paid"):
                    self.log(tr("有 %d 集是付费 / 充电专属，没下") % stat["paid"])
                if stat.get("failed"):
                    self.log(tr("有 %d 集取不到地址，没下") % stat["failed"])
                if not jobs:
                    self.log(tr("没有需要下载的：日期范围外 %d 集、下过 %d 集")
                             % (stat["dated_out"], stat["skipped_done"]))
                    continue
                self.log(tr("待下载 %d 集，开始") % len(jobs))
                # 追更的水位线：这一条查到的最新日期记下来，下次只报比它新的
                try:
                    _ts = [int(e.get("ct") or 0) for e in eps_all]
                    _ts = [t for t in _ts if t]
                    if _ts:
                        self.watch.note(Watch.key("bili", ident), title,
                                        bl._ms(max(_ts)), len(eps_all), "bili")
                except Exception:
                    pass
                ok, fail = self._bili_download(jobs)
                ok_sum += ok
                fail_sum += fail
                self.log(tr("[%d/%d] 完成：成功 %d，失败 %d") % (i + 1, total, ok, fail))
        except Exception as e:
            self.log(tr("批量下载出错：%s") % e)
        finally:
            self._save_bili()
            self.busy = False
            self.ui(lambda: self.btn_go.configure(state="normal"))
            self.ui(lambda: self.btn_stop.configure(state="disabled"))
            self.ui(lambda: self.btn_add.configure(state="normal"))
            self.ui(self._upd_retry_btn)
            self.ui(self.refresh_stat)
            if ok_sum or fail_sum:
                self.log("")
                self.log(tr("======== 全部结束：成功 %d，失败 %d ========") % (ok_sum, fail_sum))
                self.ui(lambda: self.set_status(tr("全部完成"), GREEN))

    def _bili_make_jobs(self, eps, title, ident, subdir=None):
        d = (self.dir_var.get() or "").strip() or self.download_dir
        from_ts = parse_date(self.from_var.get(), False)
        to_ts = parse_date(self.to_var.get(), True)
        kind = self.bili_kind_var.get()
        try:
            q = int(self.bili_q_var.get())
        except Exception:
            q = 192 if kind == "audio" else 720
        multi = (len(eps) > 1) if subdir is None else bool(subdir)
        guess = os.path.join(d, "B站")
        if multi:
            guess = os.path.join(guess, clean(title or "B站", 40))
        jobs, stat, base = bl.build_jobs(
            eps, d, title, "bili:" + ident, mode=kind, quality=q,
            date_from=from_ts, date_to=to_ts,
            skip_done=self.store if self.skip_var.get() else None,
            present=present_files(guess),
            by_month=self.month_var.get(), log=self.log,
            stop=lambda: self.stop_flag,
            name_date=self.bili_namedate_var.get(),
            name_id=self.bili_nameid_var.get(),
            subdir=multi)
        self._cur_base = base
        return jobs, stat, base

    def _bili_download(self, jobs):
        conf = {"slow": (1, 1.6), "standard": (2, 0.8),
                "fast": (3, 0.15)}.get(self.pace_var.get(), (2, 0.8))
        n = max(1, len(jobs))
        self.ui(lambda: (self.prog.set(0),
                         self.prog_lbl.configure(text="0 / %d" % n)))
        dl = Downloader(concurrency=conf[0], interval=conf[1],
                        on_progress=self._on_dl, on_item_done=self._on_item_done,
                        log=self.log, on_fail=self._on_fail,
                        referer="https://www.bilibili.com/")
        self.downloader = dl
        ok, fail = dl.run(jobs)
        if fail and not self.stop_flag:
            again = list(dl.failed_jobs)
            self.log(tr("有 %d 个没下来，自动再试一遍…") % fail)
            ok2, fail2 = dl.run(again)
            ok, fail = ok + ok2, fail2
        self.store.save()
        self.failq.save()
        self.pending_failed = list(dl.failed_jobs)
        return ok, fail

    def _xm_file(self):
        return os.path.join(data_dir(), "专辑列表.json")

    def _save_xm(self):
        try:
            with open(self._xm_file(), "w", encoding="utf-8") as f:
                json.dump(self.xm_albums, f, ensure_ascii=False, indent=1)
        except Exception:
            pass

    def _load_xm(self):
        try:
            with open(self._xm_file(), "r", encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, list):
                self.xm_albums = [{"id": str(a.get("id") or ""), "title": a.get("title") or ""}
                                  for a in d if isinstance(a, dict) and a.get("id")]
        except Exception:
            pass

    def add_rss(self, url):
        """把一个公开播客 RSS 加进列表：先读一次，读得到才加"""
        url = (url or "").strip()
        if not url:
            return
        try:
            self.btn_add.configure(state="disabled")
        except Exception:
            pass
        self.log(tr("读一下这个 feed：%s") % url[:92])

        def work():
            try:
                title, tracks, meta = pod.fetch(url)
            except Exception as e:
                msg = str(e) or e.__class__.__name__
                self.ui(lambda: self._rss_fail(msg))
                return
            self.ui(lambda: self._rss_done(url, title, len(tracks), meta))

        threading.Thread(target=work, daemon=True).start()

    def _rss_fail(self, msg):
        try:
            self.btn_add.configure(state="normal")
        except Exception:
            pass
        self.log(tr("这个 feed 读不了：%s") % msg)

    def _rss_done(self, url, title, n, meta):
        try:
            self.btn_add.configure(state="normal")
        except Exception:
            pass
        ident = pod.feed_id(url)
        for a in self.xm_albums:
            if a.get("id") == ident:
                self.log(tr("《%s》已经在列表里了") % (a.get("title") or title))
                self.url_var.set("")
                return
        item = {"id": ident, "title": title, "n": int(n or 0),
                "feed": url,
                "author": (meta.get("author") or meta.get("host") or "").strip()}
        self.xm_albums.append(item)
        self._save_xm()
        self.url_var.set("")
        self.refresh_accounts()
        self.refresh_stat()
        self.log(tr("加进去了：%s（%d 集，RSS）") % (title, int(n or 0)))
        self.set_status(tr("已加：%s") % title[:24], GREEN)

    def search_album(self):
        """按名称搜：在程序内直接出候选，拿 ID 就能下"""
        if self.source != "xm":
            return
        text = (self.url_var.get() or "").strip()
        if not text:
            self.log(tr("先在上面填专辑名称（比如：红楼梦），再点「搜名称」"))
            return
        if xm.album_id(text):
            self.add_albums(text)          # 已经是链接或 ID，不用搜
            return
        if getattr(self, "_searching", False):
            return
        self._searching = True
        try:
            self.btn_search.configure(state="disabled")
        except Exception:
            pass
        self.set_status(tr("正在搜「%s」…") % text[:16], CYAN, True)
        self.log(tr("按名称搜「%s」…") % text[:40])

        def work():
            try:
                got = xm.search_albums(text, limit=10)
                err = ""
            except Exception as e:
                got, err = [], "%s" % e
            self.ui(lambda: self._search_done(text, got, err))

        threading.Thread(target=work, daemon=True).start()

    def _search_done(self, kw, got, err=""):
        self._searching = False
        try:
            self.btn_search.configure(state="normal")
        except Exception:
            pass
        if err:
            self.log(tr("搜索出错：%s") % err)
            self.set_status(tr("搜索失败"), RED)
            return
        if not got:
            self.log(tr("没搜到「%s」。换个更完整的专辑名，或直接粘专辑链接 / ID。") % kw[:24])
            self.set_status(tr("没搜到"), RED)
            return
        self.log(tr("搜到 %d 个候选，挑一个添加") % len(got))
        self.set_status(tr("搜到 %d 个候选") % len(got), GREEN)
        AlbumPickWindow(self, kw, got)

    def _open_album_page(self, url):
        """只放行喜马拉雅的页面，别的地址一律不开"""
        u = (url or "").strip()
        if not u.startswith("https://www.ximalaya.com/"):
            return False
        try:
            import webbrowser
            webbrowser.open(u)
            return True
        except Exception:
            return False

    def _open_album_sel(self, _ev=None):
        """双击列表里的专辑 → 浏览器打开它的网页，用来核对是不是想要的那个"""
        if self.source != "xm":
            return
        sel = list(self.acc_list.curselection())
        if not sel:
            return
        i = int(sel[0])
        if not (0 <= i < len(self.xm_albums)):
            return
        aid = self.xm_albums[i].get("id")
        if aid:
            self._open_album_page(xm.site_url(aid))

    def add_albums(self, text):
        """一次加多个专辑：ID 当场认出来，标题排队去 Feed 里取"""
        if not text:
            messagebox.showinfo(tr("提示"), tr("先粘专辑链接，或者直接打专辑 ID（如 79488738）。"))
            return
        parts = [s for s in SPLIT_RE.split(text) if s.strip()]
        ids, seen = [], set()
        for p in parts:
            aid = xm.album_id(p)
            if not aid:
                if len(p.strip()) >= 2:
                    self.log(tr("「%s」里没有专辑 ID。只知道名字的话，点右边的「搜名称」，"
                                "出候选后挑一个就行") % p.strip()[:30])
                else:
                    self.log(tr("看不懂这一条，跳过：%s") % p[:40])
                continue
            if aid in seen or any(a.get("id") == aid for a in self.xm_albums):
                continue
            seen.add(aid)
            ids.append(aid)
        if not ids:
            self.log(tr("没有可加的专辑"))
            return
        self.url_var.set("")
        self.btn_add.configure(state="disabled")
        self.set_status(tr("正在读取专辑信息…"), ORANGE, True)
        threading.Thread(target=self._xm_add_thread, args=(ids,), daemon=True).start()

    def _xm_add_thread(self, ids):
        added = 0
        try:
            for aid in ids:
                meta = {}
                try:
                    title, tracks = xm.fetch_feed(aid, meta=meta)
                except RuntimeError as e:
                    self.log(tr("专辑 %s 读不到：%s") % (aid, e))
                    continue
                self._xm_titles[aid] = title
                self.xm_albums.append({"id": aid, "title": title,
                                       "author": meta.get("author") or "",
                                       "n": len(tracks)})
                added += 1
                self.log(tr("已加入：《%s》%s %d 集")
                         % (title, ("· " + meta["author"]) if meta.get("author") else "",
                            len(tracks)))
                self.ui(self.refresh_accounts)
        except Exception as e:
            self.log(tr("批量添加出错：%s") % e)
        finally:
            self._save_xm()
            self.ui(lambda: self.btn_add.configure(state="normal"))
            self.ui(self.refresh_stat)
            if added:
                self.set_status(tr("已添加 %d 个专辑") % added, GREEN)
            else:
                self.set_status(tr("一个也没加进来"), RED)

    def import_albums(self):
        p = filedialog.askopenfilename(
            title=tr("选择专辑 ID 清单"),
            filetypes=[(tr("文本文件"), "*.txt"), (tr("所有文件"), "*.*")])
        if not p:
            return
        try:
            with open(p, "r", encoding="utf-8", errors="replace") as f:
                txt = f.read()
        except Exception as e:
            messagebox.showerror(tr("读不了这个文件"), str(e))
            return
        self.add_albums(txt)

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
            self.root.after(1500, self._watch_clip)
        except Exception:
            return
        if self.busy or not self._is_foreground():
            return
        if self.source == "xm":
            return
        try:
            s = (self.root.clipboard_get() or "").strip()
        except Exception:
            return
        if not s or s == self._clip_last or len(s) > 3000:
            return
        if self.source == "bili":
            self._clip_take_bili(s)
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

    def _clip_take_bili(self, s):
        """B 站：复制到链接就自己填进上面的框，点一下提示条才真的加进列表

        只填不加是有意的：复制链接常常只是想存着，自动加进列表会越堆越多。
        """
        try:
            got = bl.parse_inputs(s)
        except Exception:
            got = []
        if not got:
            return
        it = got[0]
        if it.get("short"):
            u = it["short"]
        elif it.get("bvid"):
            u = "https://www.bilibili.com/video/%s/" % it["bvid"]
        elif it.get("aid"):
            u = "https://www.bilibili.com/video/av%s/" % it["aid"]
        else:
            return
        self._clip_last = s
        self._clip_url = u
        tip = tr("剪贴板里有个 B 站链接，点这里直接加入")
        cur = (self.url_var.get() or "").strip()
        if not cur or cur == getattr(self, "_clip_auto", ""):
            try:
                self.url_var.set(u)
                self._clip_auto = u
                tip = tr("剪贴板里有个 B 站链接，已填到上面的框里 — 点这里直接加入")
            except Exception:
                pass
        short = u if len(u) <= 58 else u[:55] + "…"
        try:
            self.clip_bar.configure(text="%s  %s" % (tip, short))
            if not self.clip_bar.winfo_ismapped():
                self.clip_bar.pack(fill="x", pady=(0, 6), before=self.acc_box)
        except Exception:
            pass

    def _use_clip(self):
        u = getattr(self, "_clip_url", "")
        if not u:
            return
        self.clip_bar.pack_forget()
        self.url_var.set(u)
        self._clip_auto = ""
        if self.source == "bili":
            self.add_bili(u)
            return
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
        if self.source == "bili":
            for i, a in enumerate(self.bili_items):
                name = a.get("title") or tr("（待取名）")
                tail = ""
                if a.get("n"):
                    tail += " · " + tr("%d 集") % int(a["n"])
                if a.get("kind"):
                    tail += " · " + a["kind"]
                if int(a.get("_new") or 0) > 0:
                    tail += " · " + tr("↑ %d 条新") % int(a["_new"])
                n_sel = self._bili_sel_count(a)
                if n_sel is not None and n_sel < int(a.get("n") or 0):
                    tail += " · " + tr("已选 %d") % n_sel
                self.acc_list.insert("end", "  %d. %s%s　%s"
                                     % (i + 1, name, tail, a.get("ident") or "?"))
            self.acc_cnt.configure(text=tr("共 %d 个视频 / 合集") % len(self.bili_items))
            return
        if self.source == "xm":
            for i, a in enumerate(self.xm_albums):
                name = a.get("title") or tr("（待取名）")
                # 同名专辑很多，主播 + 集数是最好认的两个特征
                tail = ""
                if a.get("author"):
                    tail += " · %s" % a["author"]
                if a.get("n"):
                    tail += " · " + tr("%d 集") % int(a["n"])
                if int(a.get("_new") or 0) > 0:
                    tail += " · " + tr("↑ %d 条新") % int(a["_new"])
                self.acc_list.insert("end", "  %d. %s%s　ID %s"
                                     % (i + 1, name, tail, a.get("id") or "?"))
            self.acc_cnt.configure(text=tr("共 %d 个专辑") % len(self.xm_albums))
            return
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
            messagebox.showinfo(tr("提示"), tr("先在列表里点一下要删的（按住 Ctrl 可以多选）。"))
            return
        src = (self.bili_items if self.source == "bili"
               else (self.xm_albums if self.source == "xm" else self.accounts))
        for i in reversed(sel):
            if 0 <= i < len(src):
                gone = src.pop(i)
                self.log(tr("已移除：%s") % (gone.get("nick") or gone.get("title")
                                             or gone.get("uid") or gone.get("id")
                                             or tr("（未命名）")))
        self.refresh_accounts()
        self._save_accounts()

    def clear_accounts(self):
        src = (self.bili_items if self.source == "bili"
               else (self.xm_albums if self.source == "xm" else self.accounts))
        if not src:
            return
        if not messagebox.askokcancel(
                tr("清空列表"),
                tr("把列表里的 %d 个都清掉？\n\n只清列表，已经下到硬盘的文件不受影响。")
                % len(src)):
            return
        if self.source == "xm":
            self.xm_albums = []
        elif self.source == "bili":
            self.bili_items = []
        else:
            self.accounts = []
        self.refresh_accounts()
        self._save_accounts()
        self.refresh_stat()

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

    def open_transcode(self):
        """批量转码窗：把本地已有的压成 MP3（跟下载时的转码共用一套队列）"""
        try:
            w = getattr(self, "_trans_win", None)
            if w is not None and w.winfo_exists():
                w.lift()
                w.focus_force()
                return
        except Exception:
            pass
        self._trans_win = TranscodeWindow(self)

    def open_player(self, folder=""):
        """本地播放窗：单例；已经开着就抬起来（切主题重画后也走这儿）"""
        try:
            w = getattr(self, "_play_win", None)
            if w is not None and w.winfo_exists():
                w.lift()
                w.focus_force()
                if folder:
                    w.add_folder(folder)
                return
        except Exception:
            pass
        self._play_win = PlayerWindow(self, folder)

    # ================= 自动追更 =================
    def _watch_tick(self):
        """30 秒看一次表；够用，也不用起线程"""
        try:
            if awat.should_run(self.watch_cfg):
                self._auto_watch_run()
        except Exception as e:
            try:
                self.log(tr("自动追更的表没看成：%s") % e)
            except Exception:
                pass
        try:
            self.root.after(30000, self._watch_tick)
        except Exception:
            pass

    def _auto_watch_run(self, force=False):
        """到点了（或用户点了「现在跑一次」）：跑一轮批量下载"""
        if not force and not awat.should_run(self.watch_cfg):
            return
        if self.busy or self.collecting or self.downloading:
            self.log(tr("自动追更：正在跑别的任务，这一轮跳过"))
            awat.mark(self.watch_cfg, note=tr("跳过：正在跑别的任务"))
            awat.save(self.watch_cfg)
            return
        if not (self.xm_albums or self.bili_items):
            self.log(tr("自动追更：列表里还没有内容，跳过"))
            awat.mark(self.watch_cfg, note=tr("列表是空的"))
            awat.save(self.watch_cfg)
            return
        self.busy = True
        self.stop_flag = False
        self.ui(lambda: self.btn_go.configure(state="disabled"))
        self.log("")
        self.log(tr("======== 自动追更开始（%s）：喜马 %d 个专辑 · B站 %d 项 ========")
                 % (time.strftime("%H:%M"), len(self.xm_albums),
                    len(self.bili_items)))
        threading.Thread(target=self._auto_watch_thread, daemon=True).start()

    def _auto_watch_thread(self):
        note = ""
        try:
            if self.xm_albums and not self.stop_flag:
                self._xm_batch_thread()
            if self.bili_items and not self.stop_flag:
                self._bili_batch_thread()
            note = tr("喜马 %d · B站 %d") % (len(self.xm_albums),
                                            len(self.bili_items))
        except Exception as e:
            note = tr("出错：%s") % e
            self.log(tr("自动追更出错：%s") % e)
        finally:
            awat.mark(self.watch_cfg, note=note)
            awat.save(self.watch_cfg)
            self.busy = False
            self.ui(lambda: self.btn_go.configure(state="normal"))
            self.log(tr("======== 自动追更结束 ========"))
            try:
                w = getattr(self, "_watch_win", None)
                if w is not None and w.winfo_exists():
                    self.ui(w._paint)
            except Exception:
                pass

    def open_watch(self):
        """追更设置窗：单例"""
        try:
            w = getattr(self, "_watch_win", None)
            if w is not None and w.winfo_exists():
                w.lift()
                w.focus_force()
                return
        except Exception:
            pass
        self._watch_win = WatchWindow(self)

    def open_health(self):
        """库体检窗：单例"""
        try:
            w = getattr(self, "_health_win", None)
            if w is not None and w.winfo_exists():
                w.lift()
                w.focus_force()
                return
        except Exception:
            pass
        self._health_win = HealthWindow(self)

    def open_export(self):
        """导出窗：单例；开着就抬起来"""
        try:
            w = getattr(self, "_export_win", None)
            if w is not None and w.winfo_exists():
                w.lift()
                w.focus_force()
                return
        except Exception:
            pass
        self._export_win = ExportWindow(self)

    def open_history(self):
        try:
            w = getattr(self, "_hist_win", None)
            if w is not None and w.winfo_exists():
                w.lift()
                w.focus_force()
                w.refresh()
                return
        except Exception:
            pass
        self._hist_win = HistoryWindow(self)

    def _acc_file(self):
        return os.path.join(data_dir(), "账号列表.json")

    def _save_accounts(self):
        if self.source == "xm":
            self._save_xm()
            return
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

    def one_video(self, url, aid):
        """下载单条作品：打开作品页，从页面自己的接口里读这一条

        跟采集主页同一套（CDP 读页面已有数据，不碰签名、不破解），
        区别只是不滚动、只等一条。
        """
        if self.busy or self.collecting or self.downloading:
            self.log(tr("正在跑别的任务，等这一轮停下再说"))
            return
        if not find_browser():
            messagebox.showerror(tr("缺少浏览器"),
                                 tr("没有找到 Microsoft Edge 或 Chrome。\n"
                                    "本程序借浏览器完成采集，请先安装 Edge（Windows 一般自带）。"))
            return
        self.busy = True
        self.stop_flag = False
        self.collecting = True
        try:
            self.btn_go.configure(state="disabled")
            self.btn_add.configure(state="disabled")
        except Exception:
            pass
        self.log("")
        self.log(tr("======== 单条作品：%s ========") % aid)
        threading.Thread(target=self._one_thread, args=(url, aid),
                         daemon=True).start()

    def _one_thread(self, url, aid):
        ok_sum = fail_sum = 0
        try:
            if not self._ensure_browser():
                return
            self.items = {}
            self.secuid = "one:" + aid
            self.nick = ""
            try:
                if self.collector:
                    self.collector.stop()
            except Exception:
                pass
            col = Collector(self.cdp, on_items=self._on_items,
                            on_status=self._on_status, log=self.log,
                            target_uid="", want="one")
            col.install()
            self.collector = col
            try:
                self.cdp.call("Page.navigate", {"url": url}, timeout=25)
            except Exception as e:
                self.log(tr("打开页面失败：%s") % e)
                return
            self._wait_ready()
            try:
                self.cdp.call("Page.bringToFront", {})
            except Exception:
                pass
            items = col.wait_one(30.0)
            try:
                col.stop()
            except Exception:
                pass
            if not items:
                self.log(tr("没读到这条作品的数据（页面可能改版、或者要登录）"))
                return
            it = items[0]
            self.log(tr("拿到了：%s") % (it.get("title") or it.get("id")))
            jobs, stat = self._make_jobs(items, {"uniq": "one:" + aid, "nick": ""})
            if not jobs:
                self.log(tr("这条不用下（已经下过，或者日期范围外）"))
                return
            self.log(tr("开始下载 %d 个文件") % len(jobs))
            self._ok_kinds = []
            ok_sum, fail_sum = self._download_batch(jobs)
        except Exception as e:
            self.log(tr("单条下载出错：%s") % e)
        finally:
            self.busy = False
            self.collecting = False
            try:
                self.btn_go.configure(state="normal")
                self.btn_add.configure(state="normal")
            except Exception:
                pass
            self.log(tr("======== 单条结束：成功 %d，失败 %d ========") % (ok_sum, fail_sum))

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
        if self.source == "xm":
            self._start_xm_batch()
            return
        if self.source == "bili":
            self._start_bili_batch()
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
        if not parse_date_ok(self.from_var.get(), False)[1]:
            messagebox.showwarning(tr("日期格式"),
                                   tr("起始日期看不懂。可以写 2026、2026-12、2026-12-13、"
                                      "2026-12-13 17:05，或者留空表示不限"))
            return
        if not parse_date_ok(self.to_var.get(), True)[1]:
            messagebox.showwarning(tr("日期格式"),
                                   tr("结束日期看不懂。可以写 2026、2026-12、2026-12-13、"
                                      "2026-12-13 17:05，或者留空表示不限"))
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

    # ================= 喜马拉雅：批处理 =================
    def _start_xm_batch(self):
        if not self.xm_albums:
            messagebox.showinfo(tr("还没加专辑"), tr("先在 ① 里添加要下载的专辑。\n\n"
                                              "粘专辑链接，或直接打专辑 ID（如 79488738）。"))
            return
        d = (self.dir_var.get() or "").strip() or self.download_dir
        if not os.path.isdir(d):
            try:
                os.makedirs(d, exist_ok=True)
            except Exception as e:
                messagebox.showerror(tr("目录不可用"), str(e))
                return
        if not parse_date_ok(self.from_var.get(), False)[1]:
            messagebox.showwarning(tr("日期格式"),
                                   tr("起始日期看不懂。可以写 2026、2026-12、2026-12-13、"
                                      "2026-12-13 17:05，或者留空表示不限"))
            return
        if not parse_date_ok(self.to_var.get(), True)[1]:
            messagebox.showwarning(tr("日期格式"),
                                   tr("结束日期看不懂。可以写 2026、2026-12、2026-12-13、"
                                      "2026-12-13 17:05，或者留空表示不限"))
            return

        self.busy = True
        self.stop_flag = False
        self.btn_go.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        self.btn_add.configure(state="disabled")
        self.set_status(tr("开始处理 %d 个专辑…") % len(self.xm_albums), CYAN, True)
        self.log("")
        self.log(tr("======== 开始下载 %d 个专辑 ========") % len(self.xm_albums))
        threading.Thread(target=self._xm_batch_thread, daemon=True).start()

    def _xm_batch_thread(self):
        ok_sum = 0
        fail_sum = 0
        try:
            total = len(self.xm_albums)
            for i, alb in enumerate(list(self.xm_albums)):
                if self.stop_flag:
                    self.log(tr("已停止，剩下的专辑不再处理"))
                    break
                aid = alb.get("id") or ""
                self.log("")
                self.log("——— [%d/%d] %s ———" % (i + 1, total, alb.get("title") or aid))
                self.ui(lambda i=i: self.set_status(tr("第 %d/%d 个专辑") % (i + 1, total), CYAN, True))
                _meta = {}
                try:
                    if alb.get("feed"):
                        title, tracks, _m = pod.fetch(alb["feed"])
                        _meta.update(_m or {})
                    else:
                        title, tracks = xm.fetch_feed(aid, meta=_meta)
                except RuntimeError as e:
                    self.log(tr("读不到这个专辑：%s") % e)
                    fail_sum += 1
                    continue
                if title and title != alb.get("title"):
                    alb["title"] = title
                    self._xm_titles[aid] = title
                # 集数和主播顺手记下：同名专辑在列表里靠这两样分辨
                alb["n"] = len(tracks)
                if _meta.get("author") and not alb.get("author"):
                    alb["author"] = _meta["author"]
                self.ui(self.refresh_accounts)
                _sp = xm.span(tracks)
                if _sp:
                    self.log(tr("《%s》：共 %d 集（%s）") % (title, len(tracks), _sp))
                else:
                    self.log(tr("《%s》：共 %d 集") % (title, len(tracks)))
                if not tracks:
                    self.log(tr("这个专辑里没有可下载的音频"))
                    continue
                jobs, stat = self._xm_make_jobs(tracks, title, aid, alb)
                if stat.get("redownload"):
                    self.log(tr("其中 %d 集以前下过、但当前目录里找不到，重新下一份")
                             % stat["redownload"])
                if stat.get("no_date"):
                    self.log(tr("有 %d 集读不到发布日期，已跳过") % stat["no_date"])
                if not jobs:
                    self.log(tr("没有需要下载的：日期范围外 %d 集、下过 %d 集")
                             % (stat["dated_out"], stat["skipped_done"]))
                    continue
                self.log(tr("日期范围内 %d 集，开始下载") % len(jobs))
                # 追更水位线：这本专辑查到的最新日期记下来
                try:
                    _ts = [int(t.get("ct") or 0) for t in tracks]
                    _ts = [t for t in _ts if t]
                    if _ts:
                        self.watch.note(Watch.key("xm", aid), title,
                                        max(_ts), len(tracks), "xm")
                except Exception:
                    pass
                ok, fail = self._xm_download(jobs)
                ok_sum += ok
                fail_sum += fail
                self.log(tr("[%d/%d] 完成：成功 %d，失败 %d") % (i + 1, total, ok, fail))
        except Exception as e:
            self.log(tr("批量下载出错：%s") % e)
        finally:
            self._save_xm()
            self.busy = False
            self.ui(lambda: self.btn_go.configure(state="normal"))
            self.ui(lambda: self.btn_stop.configure(state="disabled"))
            self.ui(lambda: self.btn_add.configure(state="normal"))
            self.ui(self._upd_retry_btn)
            self.ui(self.refresh_stat)
            if ok_sum or fail_sum:
                self.log("")
                self.log(tr("======== 全部结束：成功 %d，失败 %d ========") % (ok_sum, fail_sum))
                self.ui(lambda: self.set_status(tr("全部完成"), GREEN))

    def _xm_make_jobs(self, tracks, title, aid, alb=None):
        d = (self.dir_var.get() or "").strip() or self.download_dir
        from_ts = parse_date(self.from_var.get(), False)
        to_ts = parse_date(self.to_var.get(), True)
        self._cur_base = os.path.join(d, "喜马拉雅", clean(title or "专辑", 40))
        group = "播客" if (alb or {}).get("feed") else "喜马拉雅"
        return xm.build_jobs(tracks, d, title, "xm:" + aid, group=group,
                             date_from=from_ts, date_to=to_ts,
                             skip_done=self.store if self.skip_var.get() else None,
                             present=present_tails(self._cur_base),
                             by_month=self.month_var.get())

    def _xm_download(self, jobs):
        conf = {"slow": (1, 1.6), "standard": (2, 0.8),
                "fast": (3, 0.15)}.get(self.pace_var.get(), (2, 0.8))
        n = max(1, len(jobs))
        self.ui(lambda: (self.prog.set(0),
                         self.prog_lbl.configure(text="0 / %d" % n)))
        dl = Downloader(concurrency=conf[0], interval=conf[1],
                        on_progress=self._on_dl, on_item_done=self._on_item_done,
                        log=self.log, on_fail=self._on_fail,
                        referer="https://www.ximalaya.com/")
        self.downloader = dl
        ok, fail = dl.run(jobs)
        # 与抖音那条链路一致：失败自动再来一次，两次都不行的进「待重试」
        if fail and not self.stop_flag:
            again = list(dl.failed_jobs)
            self.log(tr("有 %d 个没下来，自动再试一遍…") % fail)
            ok2, fail2 = dl.run(again)
            ok, fail = ok + ok2, fail2
        self.store.save()
        self.failq.save()
        self.pending_failed = list(dl.failed_jobs)
        return ok, fail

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

    # ================= 下载格式 / 转成 MP3 =================
    @property
    def codec_on(self):
        """选了 MP3 才算「要转」；「原样保存」时完全不走转码那条路"""
        return self.codec_fmt not in ("", "orig")

    @property
    def codec_kbps(self):
        try:
            return int(self.codec_fmt)
        except Exception:
            return 192

    def _fmt_btn_text(self):
        """按钮上那行字，末尾自己画 ▾。

        tk 默认的指示器（indicatoron=True）在浅色主题下是条细横杠，看着像分隔线；
        早先为了避这个把 indicatoron 关了又忘了画箭头 —— 于是它长得像「只读的当前值」，
        用户不知道要点。现在箭头写进文字里，深浅两套配色都看得清。
        """
        return _fmt_label(self.codec_fmt) + "  ▾"

    def _fmt_drop(self, parent):
        """格式下拉。indicatoron=False + 文字里带 ▾ —— 箭头在两种主题下都稳"""
        mb = tk.Menubutton(parent, text=self._fmt_btn_text(), bg=PANEL2,
                           fg=FG, font=FONT_S, relief="flat", bd=0, padx=8, pady=2,
                           cursor="hand2", activebackground=BTN, activeforeground=CYAN,
                           highlightthickness=1, highlightbackground=LINE,
                           direction="below", indicatoron=False)
        m = tk.Menu(mb, tearoff=0, bg=PANEL2, fg=FG, font=FONT_S,
                    activebackground=CYAN, activeforeground=BG, bd=0)
        mb["menu"] = m
        for f in FORMATS:
            m.add_command(label=_fmt_label(f), command=lambda v=f: self._on_fmt(v))
        self._fmt_mb = mb
        return mb

    def _set_tc_lbl(self, text, color=None):
        try:
            self.tc_lbl.configure(text=text, fg=(color or MUTED))
        except Exception:
            pass

    def _paint_codec(self):
        """不转的时候这一行是组件状态；转的时候归进度用，别互相盖"""
        if getattr(self, "_tc_busy", False):
            return
        try:
            if codec.find():
                v = codec.version()
                self._set_tc_lbl((tr("组件已就绪（ffmpeg %s）") % v) if v
                                 else tr("组件已就绪"), GREEN)
            elif codec.has_payload():
                self._set_tc_lbl(tr("内置组件 · 第一次转码时自动就位"), DIM)
            else:
                self._set_tc_lbl(tr("没找到转码组件"), DIM)
        except Exception:
            pass

    def _on_fmt(self, fmt):
        """换格式只改设置，不偷偷开始转；已经在下的那条也照旧按原样存"""
        fmt = fmt if fmt in FORMATS else "orig"
        self.codec_fmt = fmt
        try:
            self._fmt_mb.configure(text=self._fmt_btn_text())
        except Exception:
            pass
        try:
            self.tc_keep.configure(state=("normal" if fmt != "orig" else "disabled"))
        except Exception:
            pass
        try:
            save_prefs(fmt=fmt)
        except Exception:
            pass
        self._paint_codec()
        try:
            self._bili_fmt_update()
        except Exception:
            pass
        if fmt == "orig":
            self.log(tr("下载格式：原样保存，不转码"))
        else:
            self.log(tr("下载格式：MP3 %dK，下载完一条条转") % self.codec_kbps)

    def _on_tc_keep(self):
        self.codec_keep = bool(self.tc_keep_var.get())
        try:
            save_prefs(keep=self.codec_keep)
        except Exception:
            pass
        if not self.codec_keep:
            self.log(tr("转完会删掉原文件，只留 MP3"))

    def open_codec(self):
        try:
            w = getattr(self, "_codec_win", None)
            if w is not None and w.winfo_exists():
                w.lift()
                w.focus_force()
                w.refresh()
                return
        except Exception:
            pass
        self._codec_win = CodecWindow(self)

    def _queue_transcode(self, path, kind="", manual=False):
        """把一个文件排进转码队列。返回 True = 真排上了"""
        path = (path or "").strip()
        if not path or not os.path.isfile(path):
            if manual:
                self.log(tr("这个文件不在了：%s") % path)
            return False
        if kind == "image" or not codec.can_do(path):
            if manual:
                self.log(tr("这个格式不用转：%s") % os.path.basename(path))
            return False
        # 内置组件还没解出来也照样能排 —— 转码线程会先把它解出来
        if not codec.find() and not codec.has_payload():
            if not self._codec_warned:
                self._codec_warned = True
                self.log(tr("没找到转码组件，这次先存原文件"
                            "（右边「组件」里能看到状态）"))
            if manual:
                self.open_codec()
            return False
        name = os.path.basename(path)
        if self.transcoder.submit(path, self.codec_kbps, self.codec_keep,
                                  tag=("manual" if manual else "auto")):
            if manual:
                self.log(tr("已排进转码队列：%s") % name)
            return True
        if manual:
            self.log(tr("这条已经在排队或者正在转：%s") % name)
        return False

    # ---------- 转码线程的回调（在后台线程里调，界面一律走 self.ui） ----------
    def _tc_prep(self, ratio):
        """第一次转码：内置组件解出来这一段（100 MB 上下，只这一次）"""
        if not getattr(self, "_prep_logged", False):
            self._prep_logged = True
            self.log(tr("第一次转码，先把内置的 ffmpeg 解出来（只这一次）"))
        pct = int(max(0.0, min(1.0, float(ratio or 0))) * 100)
        text = tr("正在解出内置组件 %d%%") % pct
        self.ui(lambda: self._set_tc_lbl(text, CYAN))
        if pct >= getattr(self, "_prep_step", 0) + 25:
            self._prep_step = pct
            self.log("  " + text)

    def _tc_start(self, src, dst):
        self._tc_step = -1
        self._tc_busy = True
        self._prep_logged = False
        self._prep_step = 0
        text = tr("转成 MP3：%s") % os.path.basename(src)
        self.ui(lambda: self._set_tc_lbl(text, CYAN))
        self.log(text)

    def _tc_prog(self, src, ratio, cur, total):
        pct = int(max(0.0, min(1.0, float(ratio or 0))) * 100)
        try:
            n = self.transcoder.pending()
        except Exception:
            n = 0
        text = tr("转码 %d%%（%s / %s）") % (pct, _mmss(cur), _mmss(total))
        if n > 1:
            text += tr(" · 后面还有 %d 个") % (n - 1)
        self.ui(lambda: self._set_tc_lbl(text, CYAN))
        step = int(pct / 25)                   # 每 25% 一行，别把日志刷满
        if step <= self._tc_step:
            return
        self._tc_step = step
        self.log("  %s %d%%（%s / %s）" % (os.path.basename(src)[:26], pct,
                                          _mmss(cur), _mmss(total)))

    def _tc_done(self, src, dst, keep):
        self._tc_busy = False
        try:
            # 账本跟着改成 MP3 —— 不然历史里那条会变成「已丢失」
            self.hist.retarget(src, dst)
        except Exception:
            pass
        # MP3 里装不了视频流，封面得单独再挂一次；文字标签已经在 -map_metadata 里带过来了
        try:
            cov = self._cover_cache.pop(os.path.normcase(src), b"")
            if cov and str(dst).lower().endswith(".mp3"):
                tags.write(dst, cover=cov)
        except Exception:
            pass
        try:
            sz = os.path.getsize(dst)
        except Exception:
            sz = 0
        self.log(tr("✓ 转好了：%s（%s%s）") % (
            os.path.basename(dst), _mb(sz), tr("，原文件已删") if not keep else ""))
        self.ui(self._refresh_hist)
        self.ui(self._paint_codec)

    def _tc_fail(self, src, err):
        self._tc_busy = False
        self.log(tr("转码失败：%s（%s）") % (os.path.basename(src), err))
        self.ui(self._paint_codec)

    def _refresh_hist(self):
        try:
            w = getattr(self, "_hist_win", None)
            if w is not None and w.winfo_exists():
                w.refresh()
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
        self.log(tr("已请求停止：当前文件下完就停，剩下的不再处理"))
        self.set_status(tr("正在停止…"), ORANGE)

    def _pick_btn(self, parent, var):
        """日期框右边的 ▾：点一下弹日期选择器，再点一下收起"""
        b = tk.Button(parent, text="▾", command=(lambda: self._pick_date(var, b)),
                      bg=BTN, fg=CYAN, font=FONT_S, relief="flat", bd=0,
                      padx=8, pady=1, cursor="hand2", highlightthickness=1,
                      highlightbackground=LINE, activebackground=PANEL2,
                      activeforeground=HOVER)
        return b

    def _pick_date(self, var, widget):
        cur = getattr(self, "_picker", None)
        if cur is not None and getattr(cur, "var", None) is var:
            self._close_picker()
            return
        self._close_picker()
        # 等这一下点击彻底结束再弹，免得被「点别处就关」的处理立刻关掉
        self.root.after(30, lambda: self._show_picker(var, widget))

    def _show_picker(self, var, widget):
        try:
            self._picker = DatePicker(self.root, var, widget,
                                      on_close=self._on_picker_closed)
        except Exception:
            self._picker = None

    def _on_picker_closed(self):
        self._picker = None

    def _close_picker(self):
        w = getattr(self, "_picker", None)
        self._picker = None
        if w is not None:
            try:
                w.destroy()
            except Exception:
                pass

    def _any_click(self, _ev=None):
        """点窗口别处就把日期浮层收起来"""
        self._close_picker()

    def auto_fill_dates(self):
        if not self.items:
            return
        cts = [it["ct"] for it in self.items.values() if it.get("ct")]
        if not cts:
            return
        self.from_var.set(time.strftime("%Y-%m-%d", time.localtime(min(cts))))
        self.to_var.set(time.strftime("%Y-%m-%d", time.localtime(max(cts))))

    def fill_all_dates(self):
        if self.source == "xm":
            self.log(tr("音频这边日期留空就是全部；要限范围可以点 ▾ 下拉选，也能手填"))
            return
        self.auto_fill_dates()

    # ================= 下载 =================
    def pick_dir(self):
        d = filedialog.askdirectory(initialdir=self.download_dir, title=tr("选择保存位置的上一级目录"))
        if d:
            self.download_dir = d
            self.dir_var.set(d)

    def open_dir(self):
        sub = ("B站" if self.source == "bili"
               else ("喜马拉雅" if self.source == "xm" else "抖音备份"))
        d = os.path.join(self.dir_var.get() or self.download_dir, sub)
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
            # 音频重试不需要浏览器，直接走 HTTP
            if self.source == "xm":
                self.log(tr("重试 %d 个失败项…") % len(jobs))
                ok, fail = self._xm_download(jobs)
                self.log(tr("重试结束：成功 %d，失败 %d") % (ok, fail))
            else:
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
            self.ui(self.refresh_stat)

    def _on_dl(self, **kw):
        done = kw.get("done", 0)
        total = max(1, kw.get("total", 1))
        bd = kw.get("bytes_done") or 0
        bt = kw.get("bytes_total") or 0
        sp = kw.get("speed") or 0
        if bd and bt:
            # 正在下的那条还没算进 done，用它的字节补在小数点上：
            # 一个 350 MB 的整段视频，只显示「0 / 1」看着就像卡住没动
            frac = (done + min(0.995, bd / float(bt))) / total
            txt = "%d / %d · %s / %s · %.1f MB/s" % (
                done, kw.get("total", 0), _mb(bd), _mb(bt), sp)
        else:
            frac = done / float(total)
            txt = "%d / %d" % (done, kw.get("total", 0))
        self.ui(lambda: (self.prog.set(min(1.0, frac)),
                         self.prog_lbl.configure(text=txt)))

    def _on_item_done(self, job, path):
        uid = getattr(job, "uid", "") or self.secuid
        ext = os.path.splitext(path or "")[1].lower()
        kind = ("audio" if ext in (".m4a", ".mp3", ".aac", ".flac", ".wav", ".ogg")
                else ("video" if ext in (".mp4", ".webm", ".mov", ".flv", ".mkv")
                      else ("image" if ext in (".jpg", ".jpeg", ".png", ".webp",
                                               ".gif", ".heic") else "")))
        self.store.mark(uid, job.aid)
        self.store.save()
        # 下载历史：三个来源都记。这里只落元数据，写失败绝不能拖累下载
        try:
            self.hist.add(getattr(job, "src", "") or self.source, uid, job.aid,
                          title=getattr(job, "label", "") or "",
                          album=getattr(job, "album", "") or "",
                          kind=kind, path=path,
                          page=getattr(job, "page", "") or "")
        except Exception:
            pass
        # 先把标题 / 作者 / 封面写进文件本身（只改文件头，不重新编码）
        try:
            if self.tag_on and kind in ("audio", "video"):
                self._tag_file(path, job)
        except Exception:
            pass
        # 顺手存的东西：抖音文案 / B站字幕。都不影响下载，失败只当没发生
        if kind in ("audio", "video"):
            try:
                self._save_copy(path, job)
            except Exception:
                pass
            try:
                self._save_subs(path, job)
            except Exception:
                pass
        # 勾了「下载完自动转」的，下成功一条就排一条。
        # 没组件时 _queue_transcode 只提醒一次，不会把日志刷爆。
        try:
            if self.codec_on and kind in ("audio", "video"):
                self._queue_transcode(path, kind)
        except Exception:
            pass
        # 作品元数据只有抖音那条链路有，音频不去凑这个表
        if self.source != "xm":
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
                "a" if ext in (".m4a", ".mp3", ".aac")
                else ("v" if ext in (".mp4", ".webm", ".mov", ".flv") else "i"))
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
            elif host in ("www.bilibili.com", "bilibili.com") and path.startswith("/video/"):
                ok = True
            # 下载历史里「打开原页面」只放行作品 / 单集页，别的一概不认
            elif host in ("www.douyin.com", "douyin.com") and (
                    path.startswith("/video/") or path.startswith("/note/")):
                ok = True
            elif host in ("www.ximalaya.com", "ximalaya.com") and path.startswith("/sound/"):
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
            tr("⓪ 先选内容源（① 卡片最上面两个按钮）\n"
            "   · 抖音 · 视频 / 图文：走浏览器采集，要扫一次码登录；\n"
            "   · 喜马拉雅 · 播客音频：只读专辑自己的公开 RSS，不用浏览器、不用登录、不碰付费墙；\n"
            "     免费播客有 Feed，会员 / 付费专辑服务端直接返回空，本来就抓不到。\n"
            "   · 音频默认原样存成 M4A（手机、电脑、剪辑软件都能直接放），不转码，不损失音质；\n"
            "     要 MP3 就在「下载格式」里挑 128K / 192K / 320K —— 转码在本机做，会多花点时间，\n"
            "     进度就显示在下拉框右边那行；不挑就一直存原样，谁也不多等。\n\n"
            "① 添加要备份的账号（可以加很多个）\n"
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
            "   · 第一次要在专用浏览器窗口里扫码登录一次（抖音不登录只放最新约 35 条，\n"
            "     登了才会一路往下翻；① 区「内容源」右边那个「登录抖音」可以随时先登好），\n"
            "   · 每个号单独一个文件夹，文件名是「日期_描述_编号」；\n"
            "   · 下过的会记住，重复跑也不会重复下；\n"
            "   · 采完会跟主页上的作品数对一下，差得多的自动再采一遍；\n"
            "     下载失败的也会自动重试一次，两次都不行的才留给你点「重试失败项」。\n\n"
            "说明：\n"
            "· 语言和深浅色直接点右上角那两个按钮。\n"
            "· 抖音源平时不联网，不经过任何服务器，不上传任何数据；\n"
            "  喜马拉雅源要联网：连 ximalaya.com 读专辑的公开 RSS、连 xmcdn.com 取音频；\n"
            "  「检查更新」是唯一一次主动去 api.github.com 的请求，不带标识、不传内容。\n"
            "· 采集时别在那个浏览器窗口里手动滚动，会打断它。\n"
            "· 一次下太多（几百个）可能被 Douyin 限速，歇几分钟点「重试失败项」。")
            + "\n\n" + tr(
            "④ 转码 / 封面标签 / 查更新 / B 站登录\n"
            "   · 下载格式（就是右边带 ▾ 那个，点开挑）：原样保存 或 MP3 128K / 192K / 320K。\n"
            "     转码在本机做，进度与「后面还有几个」写在下拉框右边；\n"
            "     第一次会先把内置的 ffmpeg 解出来。\n"
            "   · 写入封面与标签：标题、作者、专辑、封面写进文件本身 ——\n"
            "     不然车机、手机播客 App 里只显示「未知艺术家」。只改文件头，不重新编码。\n"
            "   · 查更新：喜马拉雅和 B 站可以直接查，第一次只记进度，以后只报新增；\n"
            "     抖音要看有没有新的得连着浏览器滑一遍，所以直接点下载就行（只下新的）。\n"
            "   · B 站登录（可选）：右上角「登录 B站」，用你自己的 Edge 扫码。\n"
            "     登录后能下 1080P / 4K（画面声音分开下、下完自动合成），\n"
            "     也能贴收藏夹 / 稍后再看链接整夹导入；不登录照样能下 720P。\n"
            "     凭据用 Windows 自带的 DPAPI 加密存在本机，不上传、不联网；点一下就能退出。")
            + "\n\n" + tr(
            "⑤ 数据放在哪儿（桌面不会被弄乱）\n"
            "   · 记录、设置、日志、登录态都在 %LOCALAPPDATA%\\Heronry 这一个文件夹里；\n"
            "     exe 放桌面也只是桌面多一个图标。资源管理器地址栏粘 %LOCALAPPDATA% 就能找到。\n"
            "   · 想整个带走（U 盘）：在 exe 旁边放一个空文件 portable.txt（或 便携.txt），\n"
            "     数据就收在 exe 旁边的「Heronry数据」文件夹里，拷这一个文件夹就全带走。\n"
            "   · 老版本升级上来：以前散在 exe 旁边的记录、登录态、组件，\n"
            "     第一次运行会自动搬进数据目录，不用手动搬，也不会重下。"))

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
            # 转码那条线程要先掐掉，否则退出时 ffmpeg 还攥着文件不放
            try:
                self.transcoder.stop()
            except Exception:
                pass
            # 播放：停掉 MCI、删掉临时 mp3（下次异常退出的残留也一起扫掉）
            try:
                self.player.close()
                self.player.sweep()
            except Exception:
                pass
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
            self.hist.save(force=True)
            self.failq.save()
            self.vault.save()
            self._save_bili()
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
    # 旧版把记录 / 设置 / 日志写在 exe 旁边（放桌面就散一桌面）→ 先搬进数据目录，
    # 再读 settings、再建界面。搬完桌面就只剩 exe 这一个文件。
    try:
        migrate(log=lambda s: print(s))
    except Exception:
        pass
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
        _tf = open(os.path.join(data_dir(), "run_trace.txt"), "a", encoding="utf-8")
        _tf.write("\n==== %s 启动 v%s ====\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), VERSION))
        _tf.flush()
        faulthandler.enable(file=_tf, all_threads=True)
    except Exception:
        pass

    threading.Thread(target=_sweep_old_mei, daemon=True).start()

    def _crash(t, v, tb):
        import traceback
        try:
            with open(os.path.join(data_dir(), "run.log"), "a", encoding="utf-8") as f:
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
    if "--min" in sys.argv:
        # 开机自启带过来的：起来就最小化，不挡人（自动追更照跑）
        try:
            root.iconify()
        except Exception:
            pass
    root.mainloop()


def _selfcheck():
    """不建窗口的自检：联网、打包资源、关键模块都过一遍

        Heronry.exe --selfcheck

    结果写到 exe 同目录的 _selfcheck.txt（窗口版没有控制台）。
    """
    out = ["version %s" % VERSION]
    try:
        out.append("数据目录 %s" % data_dir())
    except Exception:
        pass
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

    # ④ 喜马拉雅引擎：新加的模块在打包时最容易漏
    try:
        from engine import himalaya as _xm
        ok_id = _xm.album_id("https://www.ximalaya.com/album/79488738?from=x") == "79488738"
        out.append("himalaya 模块 ok，ID 解析%s" % ("对" if ok_id else "错"))
        try:
            _t, _tr = _xm.fetch_feed("79488738", timeout=10)
            out.append("himalaya feed ok：《%s》%d 集" % (_t[:18], len(_tr)))
        except Exception as e:
            out.append("himalaya feed 失败 %s: %s" % (type(e).__name__, e))
    except Exception as e:
        out.append("himalaya 模块失败 %s: %s" % (type(e).__name__, e))

    # ④b B 站引擎：第三个内容源，打包时最容易漏的就是这种函数内 import 的模块
    try:
        from engine import bilibili as _bl
        _ids = _bl.parse_inputs("BV1GJ411x7h7 av80433022 https://b23.tv/abcDef")
        out.append("bilibili 模块 ok，认输入 %d 条" % len(_ids))
        if "bili" in sys.argv:            # --selfcheck bili：真连一次，四步全走
            for _ln in _bl.selfcheck():
                out.append("bilibili " + _ln)
        else:
            _v = _bl.view("BV1GJ411x7h7")
            _eps, _tt = _bl.expand(_v)
            out.append("bilibili view ok：《%s》%d 条" % ((_tt or "")[:16], len(_eps)))
    except Exception as e:
        out.append("bilibili 失败 %s: %s" % (type(e).__name__, e))

    # ④c 下载历史：记账 → 查询 → 聚合 → 补录，四条路各走一步
    try:
        import tempfile
        from engine.history import History
        _td = tempfile.mkdtemp(prefix="hchk_")
        _h = History()
        _h.path = os.path.join(_td, "下载历史.json")
        _h.data = {"version": 1, "items": {}}
        _h._by_path = {}
        _p = os.path.join(_td, "B站", "某合集", "20261213_标题_123456.m4a")
        os.makedirs(os.path.dirname(_p), exist_ok=True)
        with open(_p, "wb") as _f:
            _f.write(b"x" * 2048)
        _h.add("bili", "bili:BV1x", "BV1x_1_audio", "标题", "某合集", "audio", _p)
        _q = os.path.join(_td, "喜马拉雅", "某专辑", "20261212_另一条_654321.m4a")
        os.makedirs(os.path.dirname(_q), exist_ok=True)
        with open(_q, "wb") as _f:
            _f.write(b"y" * 1024)
        _got = len(_h.rows())
        _alb = len(_h.albums())
        _added, _files = _h.scan(_td)
        out.append("history ok：记 %d 条 → 查 %d / 专辑 %d / 补录 %d（扫 %d 文件）"
                   % (_h.count(), _got, _alb, _added, _files))
        shutil.rmtree(_td, ignore_errors=True)
    except Exception as e:
        out.append("history 失败 %s: %s" % (type(e).__name__, e))

    # ④d 转码组件（内置）：报载荷、位置、版本；带 codec 参数就真解一遍、真转一条
    try:
        from engine import codec as _cd
        _info = _cd.payload_info()
        if _info:
            out.append("codec 内置 %.1f MB 压着（解开 %.1f MB，sha256 %s…）"
                       % (_info["packed"] / 1048576.0, _info["raw"] / 1048576.0,
                          _info["sha256"][:12]))
        else:
            out.append("codec 无内置载荷（源码运行或没打包载荷）")
        _ff = _cd.find()
        if not _ff and _info and "codec" in sys.argv:
            _ff = _cd.ensure()
            out.append("codec 解出 ok → %s" % (_ff or "失败"))
        if _ff:
            out.append("codec ok：ffmpeg %s → %s" % (_cd.version(), _ff))
            if "codec" in sys.argv:        # --selfcheck codec：真转一条，端到端
                import struct
                import tempfile as _tf
                import wave
                import math
                _td = _tf.mkdtemp(prefix="cck_")
                _wav = os.path.join(_td, "20261213_自检_000001.wav")
                with wave.open(_wav, "wb") as _w:
                    _w.setnchannels(1)
                    _w.setsampwidth(2)
                    _w.setframerate(16000)
                    _w.writeframes(b"".join(
                        struct.pack("<h", int(6000 * math.sin(i * 0.3)))
                        for i in range(16000)))
                _dst = _cd.transcode(_wav, _cd.mp3_path(_wav), 64)
                out.append("codec 转码 ok：%.0f KB → %.0f KB"
                           % (os.path.getsize(_wav) / 1024.0,
                              os.path.getsize(_dst) / 1024.0))
                shutil.rmtree(_td, ignore_errors=True)
        else:
            out.append("codec 未就位（这个位置没有组件，下载不受影响）")
            out.append("codec 目录 %s" % _cd.codec_dir())
    except Exception as e:
        out.append("codec 失败 %s: %s" % (type(e).__name__, e))

    # ④e 登录凭据（DPAPI）与追更：2.7.0 新加的两块，打包最容易漏 ctypes
    try:
        from engine import bsession as _bs
        import ctypes as _ct
        _raw = "heronry-selftest".encode("utf-8")
        _ok = _bs.unprotect(_bs.protect(_raw)) == _raw
        out.append("session DPAPI %s（%s）" % ("ok" if _ok else "失败",
                                               "本机可加解密" if _ok else "加密不可用"))
        out.append("session 状态：%s" % ("已登录（%s）" % (_bs.saved_info().get("uname") or "?")
                                        if _bs.saved_info() else "未登录"))
    except Exception as e:
        out.append("session 失败 %s: %s" % (type(e).__name__, e))

    try:
        from engine.watch import Watch as _W
        _w = _W()
        _k = _W.key("bili", "BV1selftest")
        _w.note(_k, "自检", 1700000000000, 3, "bili")
        _hit = _w.last(_k) == 1700000000000 and _w.fresh(_k, 1700000001000)
        _w.drop(_k)
        out.append("watch ok：水位 %s" % ("记得住" if _hit else "没记住"))
    except Exception as e:
        out.append("watch 失败 %s: %s" % (type(e).__name__, e))

    # ④f 标签与封面：有 ffmpeg 就真写一条（造 1 秒音频 + 一张 64x64 jpg）
    try:
        from engine import tags as _tg
        _ff = None
        try:
            from engine import codec as _cd2
            _ff = _cd2.find()
        except Exception:
            _ff = None
        if not _ff:
            out.append("tags 跳过：这台机器上没有 ffmpeg")
        else:
            import subprocess as _sp
            import tempfile as _tf2
            _td2 = _tf2.mkdtemp(prefix="tag_")
            _src = os.path.join(_td2, "20261214_自检标签.m4a")
            _sp.run([_ff, "-hide_banner", "-y", "-f", "lavfi", "-i",
                     "sine=f=440:d=1", "-c:a", "aac", "-b:a", "96k", _src],
                    stdout=_sp.DEVNULL, stderr=_sp.DEVNULL, timeout=60)
            _jpg = os.path.join(_td2, "c.jpg")
            _sp.run([_ff, "-hide_banner", "-y", "-f", "lavfi", "-i",
                     "color=c=0x1ec8dc:s=64x64:d=1", "-frames:v", "1", _jpg],
                    stdout=_sp.DEVNULL, stderr=_sp.DEVNULL, timeout=60)
            _cov = open(_jpg, "rb").read() if os.path.exists(_jpg) else b""
            _ok2, _why = _tg.write(_src, title="自检标题", artist="自检作者",
                                   album="自检专辑", cover=_cov, ffmpeg=_ff)
            out.append("tags %s：%s（%d KB）" % ("ok" if _ok2 else "没写成", _why,
                                                os.path.getsize(_src) / 1024.0))
            shutil.rmtree(_td2, ignore_errors=True)
    except Exception as e:
        out.append("tags 失败 %s: %s" % (type(e).__name__, e))

    # ④g 本地播放：造 2 秒正弦波 → MCI 打开 → 播 0.4 秒 → 位置真的在走
    try:
        from engine import player as _pl2
        if not _pl2.available():
            out.append("play 跳过：这台机器没有 MCI")
        else:
            import subprocess as _sp2
            import tempfile as _tf3
            import time as _t2
            _ff2 = None
            try:
                from engine import codec as _cd3
                _ff2 = _cd3.find()
            except Exception:
                _ff2 = None
            _td3 = _tf3.mkdtemp(prefix="play_")
            _wav = os.path.join(_td3, "tone.wav")
            if _ff2:
                _sp2.run([_ff2, "-hide_banner", "-y", "-f", "lavfi", "-i",
                          "sine=f=440:d=2", "-c:a", "pcm_s16le", _wav],
                         stdout=_sp2.DEVNULL, stderr=_sp2.DEVNULL, timeout=60)
            _p = _pl2.Player(tmp_dir=_td3, ffmpeg_getter=lambda: _ff2 or "")
            try:
                _okp, _notep = _p.prepare(_wav)
                if not _okp:
                    out.append("play 没播成：%s" % _notep)
                else:
                    _p.play()
                    _t2.sleep(0.4)
                    _pos, _dur = _p.position(), _p.duration()
                    _p.close()
                    out.append("play ok：%d ms / 播到 %d ms" % (_dur, _pos))
            finally:
                try:
                    _p.close()
                    _p.sweep()
                except Exception:
                    pass
            shutil.rmtree(_td3, ignore_errors=True)
    except Exception as e:
        out.append("play 失败 %s: %s" % (type(e).__name__, e))

    # ④ tkinter 能不能建根（顺手记下这台机的屏幕与算出来的主窗高度：
    #    打包版可能带 DPI 感知清单，和源码跑的量法不一样，写进自检才查得清）
    try:
        r = tk.Tk()
        r.withdraw()
        _sw, _sh = r.winfo_screenwidth(), r.winfo_screenheight()
        r.destroy()
        out.append("tkinter ok")
        out.append("屏幕 %dx%d → 主窗 900x%d（高度 = min(1010, 屏高-90)）"
                   % (_sw, _sh, max(520, min(1010, _sh - 90))))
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
    # 结果落哪儿：默认数据目录（不往 exe 旁边写），测试时可用环境变量指定
    dst = (os.environ.get("HERONRY_SELFCHECK_OUT")
           or os.path.join(data_dir(), "_selfcheck.txt"))
    try:
        with open(dst, "w", encoding="utf-8") as f:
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

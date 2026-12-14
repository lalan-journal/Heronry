# -*- coding: utf-8 -*-
"""自动追更：到点自己看一眼，有新的就下

跟「查更新」的区别只有一个字：谁按的按钮。策略没变 ——
  · **只在设定时刻发一轮请求**，一天一次，不轮询、不心跳；
  · 默认关，开了才跑；关掉就一个请求都不发；
  · 跑的时候不弹窗、不抢焦点，结果只写日志和下载历史；
  · 正在下载 / 采集时**不插队**，当天就跳过，免得两拨抢同一个目录。

时间判定用「今天还没跑过 + 现在已过设定时刻」：
开机晚了（比如设 9:00、11:00 才开机）也补跑一次，不然笔记本一合盖就漏一天。
"""

import json
import os
import re
import sys
import time

from engine.store import app_dir, data_dir

DEFAULT_AT = "09:00"


def _path(path=""):
    return path or os.path.join(data_dir(), "追更设置.json")


def load(path=""):
    """读设置；文件不在 / 坏了都给一份默认（自动是关的）"""
    d = {"auto": False, "at": DEFAULT_AT, "boot": False, "last_run": 0, "last_note": ""}
    try:
        with open(_path(path), encoding="utf-8") as f:
            got = json.load(f)
        if isinstance(got, dict):
            for k in d:
                if k in got:
                    d[k] = got[k]
    except Exception:
        pass
    if at_minutes(d.get("at")) is None:
        d["at"] = DEFAULT_AT
    return d


def save(cfg, path=""):
    p = _path(path)
    tmp = p + ".tmp"
    try:
        d = os.path.dirname(p)
        if d:
            os.makedirs(d, exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=1)
        os.replace(tmp, p)
        return True
    except Exception:
        return False


def at_minutes(s):
    """'09:00' / '9:00' / '0900' → 540；看不懂返回 None"""
    t = (s or "").strip().replace("：", ":")
    if not t:
        return None
    m = re.fullmatch(r"(\d{1,2}):(\d{1,2})", t)
    if not m:
        m = re.fullmatch(r"(\d{2})(\d{2})", t)
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    if not (0 <= h <= 23 and 0 <= mi <= 59):
        return None
    return h * 60 + mi


def at_text(minutes):
    m = int(minutes or 0) % 1440
    return "%02d:%02d" % (m // 60, m % 60)


def _ymd(ts=None):
    """时间戳 → 年月日。0 表示"从没跑过"，不能当成"现在"——
    否则新装的那台机器会永远认为"今天跑过了"，自动追更一次都不会触发。"""
    t = time.time() if ts is None else ts
    if not t:
        return ""
    return time.strftime("%Y-%m-%d", time.localtime(t))


def should_run(cfg, now=None):
    """现在该不该跑：开了自动 + 今天还没跑 + 已过设定时刻"""
    if not cfg or not cfg.get("auto"):
        return False
    at = at_minutes(cfg.get("at"))
    if at is None:
        return False
    t = now or time.time()
    lt = time.localtime(t)
    if _ymd(t) == _ymd(cfg.get("last_run") or 0):
        return False                     # 今天跑过了
    return (lt.tm_hour * 60 + lt.tm_min) >= at


def mark(cfg, ts=None, note=""):
    """记一次「跑了」，顺手写结果（失败也记，免得一分钟一次重试）"""
    cfg = cfg or {}
    cfg["last_run"] = int(ts or time.time())
    if note:
        cfg["last_note"] = str(note)[:200]
    return cfg


def ran_today(cfg):
    """今天已经跑过一轮了没"""
    return _ymd() == _ymd((cfg or {}).get("last_run") or 0)


def next_hint(cfg):
    """界面上那句「下次什么时候跑」"""
    if not cfg.get("auto"):
        return "关着"
    at = at_minutes(cfg.get("at"))
    if at is None:
        return "时间看不懂"
    if _ymd() == _ymd(cfg.get("last_run") or 0):
        return "今天跑过了，明天 %s" % at_text(at)
    return "今天 %s（还没跑）" % at_text(at)


# ---------- 开机自启（HKCU 的 Run 键，不需要管理员） ----------
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "Heronry"


def exe_path():
    if getattr(sys, "frozen", False):
        return sys.executable
    return os.path.join(app_dir(), "Heronry.exe")


def boot_command(exe=""):
    """开机跑的命令行：带 --min，起来就最小化，不挡人"""
    p = exe or exe_path()
    return '"%s" --min' % p


def boot_enabled(exe="", name=RUN_NAME):
    if os.name != "nt":
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            try:
                val = winreg.QueryValueEx(k, name)[0]
            except FileNotFoundError:
                return False
        want = (exe or exe_path())
        return os.path.normcase(want) in os.path.normcase(str(val))
    except Exception:
        return False


def set_boot(on, exe="", name=RUN_NAME):
    """开关开机自启；返回 (现在的状态, 出错说明)"""
    if os.name != "nt":
        return False, "只有 Windows 才有这一项"
    try:
        import winreg
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                                winreg.KEY_SET_VALUE) as k:
            if on:
                winreg.SetValueEx(k, name, 0, winreg.REG_SZ, boot_command(exe))
            else:
                try:
                    winreg.DeleteValue(k, name)
                except FileNotFoundError:
                    pass
        return bool(on), ""
    except Exception as e:
        return boot_enabled(exe, name), str(e)

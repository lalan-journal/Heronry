# -*- coding: utf-8 -*-
"""界面文案的中英对照表。

做法很简单：源码里写中文原文，外面套一层 tr()。
tr() 在英文模式下查这张表，查到就返回英文，查不到原样返回（不会崩、不会空）。
带 %s / %d 的条目，参数顺序跟中文原文一致，所以调用处的 % 不用改。
"""

LANG = "zh"

EN = {
    # ---------- 通用 ----------
    "确定": "OK",
    "取消": "Cancel",
    "关闭": "Close",
    "提示": "Note",
    "未命名": "unnamed",
    "（未知）": "(unknown)",
    "（未命名）": "(unnamed)",
    "（没记录）": "(not recorded)",
    "（待识别）": "(to resolve)",
    "（未下载）": "(never)",
    "未体检": "Not checked",
    "　（筛出 %d）": "　(%d matched)",
    " 等 %d 个": " and %d more",
    "共 %d 个": "%d accounts",
    "已登录": "Logged in",
    "已添加": "Added",
    "已添加 %d 个": "Added %d",
    "已取消": "Cancelled",
    "全部完成": "All done",
    "识别完成": "Resolved",
    "正在停止…": "Stopping…",
    "正在查…": "Checking…",
    "还没体检过": "never checked",

    # ---------- 选账号 / 核对导入 ----------
    "选择要备份的账号": "Choose accounts to archive",
    "搜索「%s」找到 %d 个账号": "Search \"%s\": %d accounts found",
    "按住 Ctrl 可以多选；双击直接确定": "Hold Ctrl to pick several; double-click to confirm",
    "无 Douyin 号": "no Douyin ID",
    "核对要导入的账号": "Review accounts to import",
    "从「%s」认出 %d 个账号": "From \"%s\": %d accounts recognised",
    "点一下某行可以取消 / 恢复勾选。认错人的一定要点掉，否则会下错一整批作品。":
        "Click a row to uncheck or recheck it. Definitely uncheck anyone the app got wrong, "
        "or you will download the wrong batch.",
    "确定导入": "Import",
    "全不选": "None",
    "全选": "All",
    "%s　Douyin 号 %s": "%s　Douyin ID %s",
    "%s　主页链接（采集时解析）": "%s　profile link (resolved while collecting)",
    "（没搜到这个人，勾上也只会在采集时再试）":
        "(not found — even if checked, it only retries during collection)",
    "共 %d 个，勾了 %d 个": "%d total, %d checked",

    # ---------- 账号库 ----------
    "状态": "Status",
    "作者昵称": "Creator",
    "Douyin 号": "Douyin ID",
    "最近作品": "Latest work",
    "下载数": "Files",
    "最近下载": "Last download",
    "保存目录": "Folder",
    "账号库 · %s": "Account vault · %s",
    "账号库": "Vault",
    "搜": "Find",
    "清空": "Clear",
    "可搜昵称、Douyin 号、保存目录、来源；双击一行 = 加进采集列表":
        "Search nickname, Douyin ID, folder or source; double-click a row to add it to the list",
    "只看": "Show",
    "全部": "All",
    "重点": "Key",
    "★ 重点": "★ Key",
    "正常": "Normal",
    "冷": "Cold",
    "冷门": "Cold",
    "停更": "Dormant",
    "空": "Empty",
    "无作品": "No posts",
    "失效": "Dead",
    "加进采集列表": "Add to list",
    "打开目录": "Open folder",
    "复制主页链接": "Copy profile link",
    "下载明细": "Download history",
    "导出 CSV": "Export CSV",
    "删除档案": "Delete record",
    "清理失效": "Purge dead",
    "清理无作品": "Purge empty",
    "共 %d 个 · 累计 %d 个文件　|　%s%s": "%d accounts · %d files total　|　%s%s",
    "先在表格里点一行（Ctrl 可以多选）。": "Pick a row in the table first (Ctrl for several).",
    "从账号库加入 %d 个账号（列表原有 %d 个）": "Added %d accounts from the vault (list had %d)",
    "已从账号库加入 %d 个": "Added %d from the vault",
    "先选一个账号。": "Pick an account first.",
    "目录不在了": "Folder is gone",
    "记录里的目录已不存在：\n%s": "The saved folder no longer exists:\n%s",
    "还没下载过": "Nothing downloaded yet",
    "这个账号在本机还没有下载记录。": "This account has no download record on this machine yet.",
    "已复制：%s": "Copied: %s",
    "没有下载记录": "No download history",
    "「%s」还没有下载过东西。": "\"%s\" has nothing downloaded yet.",
    "这个号": "this account",
    "下载明细 · %s": "Download history · %s",
    "累计 %s 个文件（视频 %s / 图文 %s）": "%s files in total (%s videos / %s photo posts)",
    "%s   %4s 个   %s\n": "%s   %4s files   %s\n",
    "从账号库里删掉「%s」的档案？\n\n只删这条记录，硬盘里的视频文件一个都不动。":
        "Delete the record for \"%s\" from the vault?\n\n"
        "Only the record goes away; not a single file on disk is touched.",
    "没有可清理的": "Nothing to purge",
    "当前没有「%s」状态的空档案。\n\n%s": "There are no empty records in the \"%s\" state right now.\n\n%s",
    "清理 %d 个档案": "Purge %d records",
    "将删掉这些档案（只是记录，硬盘里的文件一个不动）：\n\n%s\n\n%s":
        "These records will be removed (records only — nothing on disk is touched):\n\n%s\n\n%s",
    "账号库清理：删掉 %d 个「%s」档案": "Vault purge: removed %d \"%s\" records",
    "判定依据：主页打不开 / 账号已注销 / 主页没内容。":
        "Why: profile won't open / account deleted / profile has no content.",
    "这些号在旧软件里一条作品都没采到（可能私密、可能只是当时没采到）。下过东西的不会被删。":
        "These accounts yielded nothing in the old app (maybe private, maybe just not collected "
        "back then). Accounts with downloads are never removed.",
    "导出账号库": "Export vault",
    "账号库-%s.csv": "account-vault-%s.csv",
    "CSV 表格": "CSV file",
    "导出好了": "Export finished",
    "已导出 %d 个账号到：\n%s": "Exported %d accounts to:\n%s",

    # ---------- 作品库 ----------
    "发布日期": "Posted",
    "文案": "Caption",
    "赞": "Likes",
    "评论": "Comments",
    "类型": "Kind",
    "账号": "Account",
    "作品库 · %s": "Library · %s",
    "作品库": "Library",
    "搜文案里的任意几个字，或者账号昵称；双击一行直接打开文件":
        "Search any words from a caption or the account name; double-click a row to open the file",
    "打开文件": "Open file",
    "打开所在目录": "Show in folder",
    "复制文案": "Copy caption",
    "刷新": "Refresh",
    "（无文案）": "(no caption)",
    "图文": "Photo",
    "视频": "Video",
    "　（筛出 %d 条%s）": "　(%d shown%s)",
    "，只显示最近 %d 条": ", latest %d only",
    "共 %d 个作品 · %d 个文件%s": "%d works · %d files%s",
    "打不开": "Can't open",
    "文件不在了": "File is gone",
    "这个文件可能被移动或删掉了。\n\n原路径：\n%s":
        "This file may have been moved or deleted.\n\nOriginal path:\n%s",
    "目录不在": "Folder is gone",
    "文件夹已经不存在了：\n%s": "That folder no longer exists:\n%s",
    "没有文案": "No caption",
    "这条作品没有文案。": "This work has no caption.",
    "已复制文案：%s": "Caption copied: %s",
    "还没有记录": "No records yet",
    "还没下载过任何作品。": "Nothing has been downloaded yet.",
    "导出作品清单": "Export work list",
    "作品库清单.csv": "work-library.csv",
    "已导出 %d 条作品记录 → %s": "Exported %d work records → %s",
    "共 %d 条，存到：\n%s": "%d records saved to:\n%s",
    "导出失败": "Export failed",

    # ---------- 关于 ----------
    "关于 %s": "About %s",
    "把账号里的公开作品，按日期存到本地。": "Public posts from an account, saved locally by date.",
    "打开 GitHub 仓库": "Open GitHub repo",
    "检查更新": "Check for updates",
    "升级": "Upgrade",
    "升级到 %s": "Upgrade to %s",
    "更多小工具": "More tools",
    "打开兰兰软件集": "More apps by Lanlan",
    "把 Douyin 账号主页上公开可见的作品（视频、图文）存到你自己电脑里，按日期归档，下过的自动跳过，多账号排队，没下全的会自己补一遍。":
        "Public posts (videos and photo posts) from a Douyin profile, saved to your own computer, "
        "filed by date, already-downloaded ones skipped, several accounts queued, shortfalls "
        "topped up automatically.",
    "抖音源平时不联网。选喜马拉雅时要联网：连 www.ximalaya.com 读专辑的公开 RSS，"
    "再连音频服务器 xmcdn.com 取文件本身。两处都只读、不带账号、不上传任何内容；"
    "「检查更新」是唯一一次主动去 api.github.com 的请求，带上软件名与版本号，不带标识。":
        "Offline for Douyin. With Ximalaya the app does go online: it reads the album's"
        " public RSS from www.ximalaya.com, then fetches the audio file itself from xmcdn.com."
        " Both are read-only, carry no account and upload nothing. The one request to"
        " api.github.com is \"Check for updates\", carrying the app name and version and no"
        " identifier.",
    "采集时用的是系统自带的 Edge，登录状态只存在本机这个目录里。":
        "Collection uses the Edge that is already on your system; the login state stays in this "
        "folder on this machine only.",
    "许可": "License",
    "本软件以 MIT 许可发布。欢迎任何人 fork、修改、再分发——包括做成你自己的版本，都不用事先告知作者。官方构建只在本仓库的 Releases 发布；其它账号下的同名项目由各自的作者维护，版本号与构建也由他们决定。":
        "Released under the MIT License. Forking, modifying and redistributing are all welcome — "
        "including shipping your own edition — with no need to ask first. Official builds are "
        "published only in this repository's Releases; same-named projects under other accounts "
        "are maintained by their own authors, with their own version numbers and builds.",
    "Copyright (c) 2026 永远的兰兰 (Lanlan Eternal)":
        "Copyright (c) 2026 永远的兰兰 (Lanlan Eternal)",
    "许可要求就两条，两样都在这份包里：上面那行版权署名，和 MIT 许可全文（LICENSE 文件）。":
        "The license asks for two things, and both are in this package: the copyright line above, "
        "and the full MIT text (the LICENSE file).",
    "© 永远的兰兰 · Lanlan Eternal": "© 永远的兰兰 · Lanlan Eternal",

    # ---------- 免责 ----------
    "免责声明": "Disclaimer",
    "做什么": "What it does",
    "把你在浏览器里本来就能看到的公开作品，在你自己的电脑上存一份。":
        "Keeps a copy, on your own computer, of the public posts you could already see in the browser.",
    "只备份你有权保存的内容": "Only archive what you have the right to keep",
    "转载、二次发布、商用，请自己先取得授权。":
        "Reposting, re-publishing or commercial use: get permission first.",
    "不碰平台": "Leaves the platform alone",
    "不破解、不绕过登录、不改动平台上的任何数据；用的是你自己扫码的登录状态。":
        "No cracking, no bypassing logins, no changes to anything on the platform; it uses the "
        "login state you scanned yourself.",
    "下载节奏自己节制": "Pace yourself",
    "别让平台和作者的服务器多扛额外的压力。":
        "Don't put extra load on the platform's or the creators' servers.",
    "按原样提供": "Provided as is",
    "软件以 MIT 许可发布，不附带任何形式的担保；使用中产生的后果由使用者承担。":
        "Released under the MIT License, with no warranty of any kind; whatever follows from using "
        "it is on the user.",
    "官方构建只在本仓库的 Releases 发布。":
        "Official builds are published only in this repository's Releases.",

    # ---------- 菜单 / 顶栏 ----------
    "打开下载目录": "Open download folder",
    "退出": "Quit",
    "文件": "File",
    "使用说明": "Guide",
    "关于": "About",
    "帮助": "Help",
    "显示": "View",
    "深色模式": "Dark mode",
    "界面已切换：%s / %s": "Switched to %s / %s",
    "浅色模式": "Light mode",
    "语言": "Language",
    "打不开下载目录：%s": "Can't open the download folder: %s",
    "内容备份": "Content archiver",
    # 顶栏副标题：说的是"存什么"，不绑死某个平台，将来接别的内容源也不用改
    "抖音 · 喜马拉雅 下载器": "Douyin & Ximalaya downloader",
    "浅色": "Light",
    "深色": "Dark",
    "本地运行 · 仅「检查更新」时联网一次":
        "Offline · one GET on update check",
    "联网读公开 RSS · 不上传任何内容":
        "Reads the public RSS online · nothing uploaded",
    "免责": "Legal",

    # ---------- 主界面 ----------
    "① 添加要备份的账号（可以加多个）": "① Add the accounts to archive (as many as you like)",
    "● 未连接": "● Not connected",
    "添加": "Add",
    "粘主页链接 / 分享文案，或直接打 Douyin 号、昵称（如 91718726759）":
        "Paste a profile link / share text, or type a Douyin ID or nickname (e.g. 91718726759)",
    "多个账号可以用逗号或换行隔开，一次全加进来":
        "Separate several with commas or newlines to add them all at once",
    "一次收到 %d 个：%d 个是链接、直接加好；剩下 %d 个要搜名字，正在查…":
        "%d pasted: %d links added directly, resolving the other %d by name…",
    "正在查 %d/%d：%s": "Resolving %d/%d: %s",
    "「%s」搜索出错：%s": "Search failed for \"%s\": %s",
    "✗「%s」没搜到，跳过（同名 %d 个，可以单个粘主页链接）":
        "✗ \"%s\" not found, skipped (%d same-named; paste its profile link instead)",
    "批量添加完成：新增 %d 个": "Bulk add done: %d new",
    "批量添加出错：%s": "Bulk add failed: %s",
    "⚠ 主页显示共 %d 条，只采到 %d 条，自动再补一遍…":
        "⚠ Profile shows %d posts but only %d came through — collecting again…",
    "补采中… %d/%d": "Collecting more… %d/%d",
    "补采出错：%s": "Top-up failed: %s",
    "（主页显示共 %d 条）": " (profile shows %d in total)",
    "有 %d 个没下来，自动再试一遍…": "%d failed — retrying automatically…",
    # 下面两条只有中文分支会用（英文分支在 _fans 里直接算好），留着是为了表里不缺项
    "%d 粉": "%d fans",
    "%.1f 万粉": "%.1f ×10k fans",
    "从文本导入": "Import from file",
    "删除选中": "Remove selected",
    "清空列表": "Clear list",
    "共 0 个": "0 accounts",
    "导出清单": "Export list",
    "每个号最多抓": "Max per account",
    "条（0 = 全部）": "items (0 = all)",
    "　抓取": "　Collect",
    "该作者的作品": "Their posts",
    "他的点赞": "Their likes",
    "视频 — / 图文 —": "Video — / Photo —",
    "② 下载设置": "② Download settings",
    "本地已记录 0 条": "0 recorded locally",
    "日期": "Dates",
    "格式 YYYY-MM-DD，留空表示不限": "Format YYYY-MM-DD; leave blank for no limit",
    "视频 + 图文": "Video + photo",
    "只要视频": "Video only",
    "只要图文": "Photo only",
    "跳过已下载过的": "Skip already downloaded",
    "按月分文件夹": "Split by month",
    "保存到": "Save to",
    "更改": "Change",
    "下载节奏": "Pace",
    "保守（一个一个来）": "Cautious (one at a time)",
    "标准（推荐）": "Standard (recommended)",
    "快速": "Fast",
    "慢一点不容易被限速": "Slower is less likely to get rate-limited",
    "全部采集并下载": "Collect and download all",
    "停止": "Stop",
    "重试失败项(%d)": "Retry failed (%d)",
    "重试失败项": "Retry failed",
    "运行日志": "Log",
    "本次采集 %d 条　视频 %d ／ 图文 %d%s": "This run: %d items　%d video / %d photo%s",
    "该号本地已记录 %d 条": "%d already recorded for this account",

    # ---------- 导入 ----------
    "稍等一下": "One moment",
    "正在批量采集 / 下载中，等这一轮跑完再导入。":
        "A batch is running; import again once this round finishes.",
    "选择账号清单（记事本 / Markdown / CSV 都行）":
        "Choose an account list (Notepad / Markdown / CSV all fine)",
    "文本文件": "Text file",
    "所有文件": "All files",
    "读不了这个文件": "Can't read this file",
    "没找到账号": "No accounts found",
    "这个文件里没解析出账号。\n\n每行写一个就行，下面几种都认：\n  91718726759\n  小姐姐A：44556603912\n  郭老师\n  https://www.douyin.com/user/MS4w...\n  - **[小美](链接)**  88776655443":
        "No account could be parsed from this file.\n\nOne per line is enough; all of these work:\n"
        "  91718726759\n  Alice: 44556603912\n  teacher\n"
        "  https://www.douyin.com/user/MS4w...\n  - **[Amy](link)**  88776655443",
    "都是重复的": "All duplicates",
    "文件里 %d 个账号，列表里全都有了。": "All %d accounts from the file are already in the list.",
    "来自链接": "from link",
    "待识别": "to resolve",
    "已导入": "Imported",
    "全部 %d 个都加进列表了。\n\n其中 %d 个只写了 Douyin 号 / 昵称，现在显示「待识别」，程序正在后台起浏览器把名字认出来，认一个填一个，列表会自己刷新。\n\n认错的可以点一下那行，再按「删除选中」。":
        "All %d accounts are in the list.\n\nFor the %d that only had a Douyin ID / nickname, the app "
        "is starting the browser in the background to resolve their names, filling them in one by "
        "one — the list refreshes itself.\n\nIf one is wrong, click that row and press "
        "\"Remove selected\".",
    "要不要先认一下名字": "Resolve names first?",
    "从文件里认出 %d 个账号，%s\n\n· 带主页链接的 %d 个：信息是确定的，不用搜\n· 只有 Douyin 号或昵称的 %d 个：搜一下就知道是谁，大概 %d 秒\n\n现在搜吗？\n点「否」就直接导入，名字等采集时再自动识别。":
        "Found %d accounts in the file.%s\n\n· %d with a profile link: already certain, no search "
        "needed\n· %d with only a Douyin ID or nickname: one search tells us who it is, about %d "
        "seconds\n\nSearch now?\nChoose \"No\" to import as is and let names resolve during collection.",
    "其中 %d 个和列表里重复，已跳过。": "%d of them were duplicates and were skipped.",
    "正在搜索 %d 个账号…": "Searching %d accounts…",
    "==== 从文件导入：%s（%d 个待识别）====": "==== Import from file: %s (%d to resolve) ====",
    "未识别": "unresolved",
    "浏览器没起来，先全按原样导入": "Browser didn't start; importing everything as is for now",
    "已停止，剩下的不再搜": "Stopped; the rest won't be searched",
    "搜索中 %d/%d · %s": "Searching %d/%d · %s",
    "[%d/%d] 搜「%s」…": "[%d/%d] searching \"%s\"…",
    "   搜索出错：%s": "   search error: %s",
    "搜到的": "found",
    "搜到 %d 个同名": "%d same-name hits",
    "搜不到": "not found",
    "   ✗ 没确定是哪一个（搜到 %d 个）": "   ✗ couldn't tell which one (%d hits)",
    "导入过程出错：%s": "Import failed: %s",
    "浏览器没起来，名字暂时不认了；采集时会再试":
        "Browser didn't start; names left as is for now, retried during collection",
    "开始认名字：%d 个待识别": "Resolving names: %d pending",
    "已经开始采集了，剩下的名字交给采集流程处理":
        "Collection already started; remaining names are handled by the collection flow",
    "认名字 %d/%d · %s": "Resolving %d/%d · %s",
    "  搜「%s」出错：%s": "  search \"%s\" failed: %s",
    "  ✗「%s」没确定是哪个（搜到 %d 个同名）": "  ✗ \"%s\" is ambiguous (%d same-name hits)",
    "名字识别结束：%d 个认出 %d 个": "Name resolution done: %d of %d resolved",
    "没有可导入的": "Nothing to import",
    "这个文件里的账号都已经在列表里了。": "Every account in this file is already in the list.",
    "导入完成，共 %d 个": "Import finished, %d accounts",
    "导入完成：这次加了 %d 个，列表共 %d 个": "Import finished: %d added, %d in the list",
    "已取消导入": "Import cancelled",

    # ---------- 导出 ----------
    "列表是空的": "The list is empty",
    "先加几个账号再导出。": "Add a few accounts before exporting.",
    "导出账号清单": "Export account list",
    "Douyin-账号清单.txt": "Douyin-account-list.txt",
    "# Douyin 账号清单": "# Douyin account list",
    "Douyin 账号清单": "Douyin account list",
    "账号%d": "account %d",
    "已导出清单 → %s": "List exported → %s",
    "存到：\n%s": "Saved to:\n%s",

    # ---------- 添加 / 搜索 ----------
    "先粘一个主页链接，或者直接打 Douyin 号 / 昵称。":
        "Paste a profile link first, or type a Douyin ID / nickname.",
    "缺少浏览器": "Browser missing",
    "没有找到 Microsoft Edge 或 Chrome。\n本程序借浏览器完成采集，请先安装 Edge（Windows 一般自带）。":
        "Microsoft Edge or Chrome was not found.\nThis app borrows a browser for collection; please "
        "install Edge (usually built into Windows).",
    "正在搜索「%s」…": "Searching \"%s\"…",
    "剪贴板里有个 Douyin 链接，点这里直接加入  %s":
        "A Douyin link is on the clipboard — click to add it  %s",
    "没搜到「%s」——可能名字打错了，或者这个号设置了不让人搜到。":
        "Nothing found for \"%s\" — maybe a typo, or the account is not searchable.",
    "没搜到": "Not found",
    "搜到 %d 个候选": "%d candidates found",
    "搜索出错：%s": "Search failed: %s",
    "搜索出错": "Search failed",
    "「%s」已经在列表里了": "\"%s\" is already in the list",
    "这个链接已经在列表里了": "This link is already in the list",
    "已添加：%s": "Added: %s",
    "　Douyin 号 ": "　Douyin ID ",
    "　[待识别]": "　[pending]",
    "先在列表里点一下要删的账号（按住 Ctrl 可以多选）。":
        "Click the account you want to remove first (hold Ctrl for several).",
    "已移除：%s": "Removed: %s",
    "把列表里的 %d 个账号都清掉？\n\n只清列表，已经下到硬盘的文件不受影响。":
        "Clear all %d accounts from the list?\n\nOnly the list is cleared; files already on disk are "
        "untouched.",

    # ---------- 账号库初始化 ----------
    "账号库已建档 %d 个（从旧软件导出的名单导入）":
        "Vault seeded with %d accounts (imported from the old app's list)",
    "账号库初始化失败：%s": "Vault init failed: %s",

    # ---------- 采集 / 浏览器 ----------
    "正在启动浏览器…": "Starting the browser…",
    "启动专用浏览器（独立配置，不影响你平时的浏览器）":
        "Starting a dedicated browser (separate profile; your everyday browser is untouched)",
    "浏览器已就绪，接管调试端口":
        "Browser ready, attached to its debugging port",
    "浏览器启动失败：%s": "Browser failed to start: %s",
    "浏览器启动失败": "Browser failed to start",
    "从本地备份恢复了 %d 条登录信息，正在刷新…":
        "Restored %d cookies from the local backup, refreshing…",
    "等待你在窗口里登录 Douyin…": "Waiting for you to log in to Douyin in that window…",
    "没有登录状态，请在弹出窗口里扫码登录（只需一次）":
        "No login state; scan the QR code in the popup window (once only)",
    "等待登录超时": "Timed out waiting for login",
    "登录状态已保存，下次不用再扫码": "Login state saved; no need to scan again next time",
    "这个号还不知道 ID，先搜一下「%s」": "This account has no ID yet; searching \"%s\" first",
    "✗ 搜不到「%s」，跳过（同名 %d 个，可以去输入框手动挑）":
        "✗ Nothing found for \"%s\", skipping (%d same-name hits; you can pick manually in the input box)",
    "搜到了名字但拿不到主页 ID，跳过": "Name resolved but no profile ID; skipping",
    "认出来了：%s → %s…": "Resolved: %s → %s…",
    "这个号没采到东西，刷新页面再来一次…":
        "Nothing collected from this account; reloading and trying once more…",
    "打开页面失败：%s": "Failed to open the page: %s",
    "识别到账号 ID：%s…": "Account ID detected: %s…",
    "读不到这个账号的 ID，可能是短链失效或页面没加载出来":
        "Couldn't read this account's ID; the short link may be dead or the page didn't load",
    "采集中…": "Collecting…",
    "开始滚动采集，请勿在这个窗口里手动操作":
        "Scrolling to collect — please don't touch that window while it runs",
    "（顺手挡掉了 %d 条不属于这个号的内容）":
        "(also filtered out %d items that belong to someone else)",
    "等页面把作品列表渲染出来…": "Waiting for the post grid to render…",
    "页面作品列表迟迟没出来，先按现有的采":
        "The post grid still hasn't appeared; working with what's loaded",
    "滚动停住了（已有 %d 条 / 主页显示 %d 条），回到顶部重新触发第 %d 次…":
        "Scrolling stalled at %d of %d — restarting from the top, attempt %d…",
    "补采后仍只有 %d 条 / 共 %d 条，可能被限流；歇几分钟再点一次会接着补":
        "Still only %d of %d after the retry — possibly rate-limited; "
        "wait a few minutes and run it again to continue",
    "已达到上限 %d 条，停止": "Reached the %d-item limit, stopping",
    "滚动异常：%s": "Scroll error: %s",
    "没采到，重试中…": "Nothing collected; retrying…",
    "这个号采到 %d 条": "%d items collected from this account",
    "两次都没采到：可能这个号的作品对你不可见（私密 / 仅好友），或者链接不对":
        "Both attempts found nothing: this account's posts may not be visible to you "
        "(private / friends-only), or the link is wrong",
    "采集中 · %d 条": "Collecting · %d items",
    "已经滚了几屏还是没数据：多半是没登录、或者这个账号的作品对你不可见":
        "Several screens scrolled with no data: most likely not logged in, or this account's posts "
        "aren't visible to you",
    "等待登录… 剩余 %ds": "Waiting for login… %ds left",
    "已请求停止：当前文件下完就停，剩下的号不再处理":
        "Stop requested: the current file finishes, then everything else is skipped",

    # ---------- 批量 ----------
    "还没加账号": "No accounts yet",
    "先在 ① 里添加要备份的账号。\n\n可以直接打 Douyin 号或昵称，程序会自己去搜。":
        "Add the accounts to archive in ① first.\n\nYou can just type a Douyin ID or nickname; the "
        "app searches for it.",
    "目录不可用": "Folder unavailable",
    "日期格式": "Date format",
    "起始日期请按 YYYY-MM-DD 填写": "Please enter the start date as YYYY-MM-DD",
    "结束日期请按 YYYY-MM-DD 填写": "Please enter the end date as YYYY-MM-DD",
    "开始处理 %d 个账号…": "Processing %d accounts…",
    "======== 开始批量处理 %d 个账号 ========": "======== Batch start: %d accounts ========",
    "已停止，剩下的号不再处理": "Stopped; remaining accounts are skipped",
    "第 %d/%d 个账号": "Account %d/%d",
    "⚠ 这个号没抓到作品，跳过": "⚠ Nothing collected from this account, skipping",
    "（账号库写入失败：%s）": "(vault write failed: %s)",
    "没有需要下载的（日期外 %d、已下过 %d、类型不符 %d）":
        "Nothing to download (out of range %d, already downloaded %d, kind mismatch %d)",
    "其中 %d 个以前下过、但当前目录里找不到，重新下一份":
        "%d of them were downloaded before but aren't in this folder — fetching again",
    "开始下载 %d 个文件": "Downloading %d files",
    "（账号库记账失败：%s）": "(vault bookkeeping failed: %s)",
    "[%d/%d] 完成：成功 %d，失败 %d": "[%d/%d] done: %d ok, %d failed",
    "批量处理出错：%s": "Batch failed: %s",
    "======== 全部结束：成功 %d，失败 %d ========": "======== All done: %d ok, %d failed ========",

    # ---------- 其他 ----------
    "选择保存位置的上一级目录": "Choose the parent folder to save into",
    "没有失败项": "Nothing failed",
    "上一次下载没有失败的文件。": "The last download had no failures.",
    "⚠ 有 %d 个失败项搁了一天以上，Douyin 的播放地址多半已经过期（会报 403）。这种直接重新采集那个号更快，别死磕。":
        "⚠ %d failed items are over a day old; Douyin's playback URLs have probably expired (403). "
        "Re-collecting that account is faster than retrying.",
    "重试 %d 个失败项…": "Retrying %d failed items…",
    "重试结束：成功 %d，失败 %d": "Retry done: %d ok, %d failed",
    "重试出错：%s": "Retry failed: %s",
    "已拦下不在名单里的地址：%s": "Blocked an address that isn't on the allow-list: %s",
    "打不开浏览器：%s": "Can't open the browser: %s",
    "暂时查不到版本信息，稍后再试。": "Can't reach the version info right now; try again later.",
    "已是最新。": "You're up to date.",
    "有新版本 %s，点「升级」去官方页面看看。": "Version %s is available; press \"Upgrade\" to visit "
                                        "the official page.",
    "%s 使用说明": "%s — how to use",

    # ---------- 使用说明（整段） ----------
    "⓪ 先选内容源（① 卡片最上面两个按钮）\n"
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
    "   · 第一次需要在一个专用的浏览器窗口里扫码登录一次，之后会记住；\n"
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
    "· 一次下太多（几百个）可能被 Douyin 限速，歇几分钟点「重试失败项」。":
        "⓪ Pick a source first (the two buttons at the top of card ①)\n"
        "   · Douyin · video / photo posts: collected through a browser; one QR login;\n"
        "   · Ximalaya · podcast audio: reads only each album's public RSS — no browser, no "
        "login, no paywall;\n"
        "     free podcasts have a feed; member and paid albums return nothing, so they are out "
        "of reach by design.\n"
        "   · Audio is saved as M4A untouched by default (phones, computers and editors all play "
        "it) — no transcoding, no quality loss;\n"
        "     pick 128K / 192K / 320K under Download format if you want MP3: conversion runs on "
        "this machine and takes a little time,\n"
        "     with the progress right next to that menu. Leave it as is and nothing waits.\n\n"
        "① Add the accounts to archive (as many as you like)\n"
        "   · Type a Douyin ID (e.g. 91718726759) or a nickname → press \"Add\"; the app searches "
        "for it.\n"
        "     If several accounts share the name, it asks you to pick — it never guesses.\n"
        "   · You can also paste a profile link or share text.\n"
        "   · Adding several at once: separate them with commas or newlines, paste once, press "
        "\"Add\" once.\n"
        "   · Click a row, then \"Remove selected\"; \"Clear list\" empties the whole list.\n"
        "   · The list saves itself and is still there next time.\n\n"
        "② Set the download range\n"
        "   · Blank dates = no limit; \"All\" fills in the real range of the works\n"
        "   · Kind: video + photo / video only / photo only\n"
        "   · Split by month: worth ticking for accounts with a lot of posts\n"
        "   · Pace: cautious is least likely to be rate-limited; standard is recommended\n\n"
        "③ Press \"Collect and download all\"\n"
        "   · It works down the list, one account at a time: collect, then download;\n"
        "   · The first run needs one QR login in a dedicated browser window; it is remembered "
        "after that;\n"
        "   · Each account gets its own folder, files named \"date_caption_id\";\n"
        "   · Downloaded items are remembered, so re-running never downloads them twice;\n"
        "   · After collecting, the count is checked against the profile; big shortfalls are "
        "collected again automatically;\n"
        "     failed downloads are retried once too — only what fails twice waits for \"Retry "
        "failed\".\n\n"
        "Notes:\n"
        "· Language and dark/light are the two buttons at the top right.\n"
        "· Douyin runs offline: no server in between, nothing uploaded;\n"
        "  Ximalaya does go online — it reads the public RSS from ximalaya.com and the audio\n"
        "  from xmcdn.com, nothing else. \"Check for updates\" is the single request to\n"
        "  api.github.com: no identifier, none of your content.\n"
        "· Don't scroll that browser window by hand while collecting — it interrupts the run.\n"
        "· Downloading hundreds at once may get you rate-limited by Douyin; wait a few minutes and "
        "press \"Retry failed\".",

    # ---------- 喜马拉雅（公开 RSS，音频） ----------
    "内容源": "Source",
    "抖音 · 视频 / 图文": "Douyin · video / photo posts",
    "喜马拉雅 · 播客音频": "Ximalaya · podcast audio",
    "① 添加要下载的专辑（可以加多个）": "① Albums to download (add as many as you like)",
    "● 公开 RSS · 不用登录": "● Public RSS · no login",
    "粘专辑链接，或直接打专辑 ID（如 79488738）":
        "Paste an album link, or type the album ID (e.g. 79488738)",
    "多个专辑可以用逗号或换行隔开，一次全加进来；只认免费播客，会员 / 付费专辑抓不到":
        "Separate several albums with commas or new lines to add them at once; "
        "free podcasts only — member and paid albums have no public feed",
    "格式：M4A · 原样保存，不转码": "Format: M4A · saved as is, no transcoding",
    "音频来自专辑自己的公开 Feed": "Audio comes from each album's own public feed",
    "音频不分类别，专辑里有什么就下什么":
        "Audio has no categories — whatever the album holds gets downloaded",
    "全部下载": "Download all",
    "把公开的作品和播客音频，按日期存到本地。":
        "Public posts and podcast audio, filed by date on your own computer.",
    "两个内容源：抖音账号主页上公开的视频、图文；喜马拉雅免费播客专辑的音频。"
    "都按日期归档，下过的自动跳过，多个账号 / 专辑排队，没下全的会自己补一遍。"
    "喜马拉雅只读专辑自己的公开 RSS，会员和付费专辑根本没有 Feed，也就抓不到；"
    "音频原样保存成 M4A，不转码、不损失音质。":
        "Two sources: public videos and photo posts from Douyin profiles, and audio from free "
        "Ximalaya podcast albums. Both are filed by date, already-downloaded items are skipped, "
        "accounts and albums are queued, and short runs are collected again automatically. "
        "For Ximalaya it only reads each album's own public RSS — member and paid albums have no "
        "feed at all, so they simply cannot be reached. Audio is saved as M4A untouched: no "
        "transcoding, no quality loss.",
    "抖音采集用的是系统自带的 Edge，登录状态只存在本机这个目录里；"
    "喜马拉雅不用浏览器，也不需要登录。":
        "Douyin collection uses the built-in Edge, and the login state stays in this folder on "
        "your own machine. Ximalaya needs neither a browser nor a login.",
    "⓪ 先选内容源（① 卡片最上面两个按钮）":
        "⓪ Pick a source first (the two buttons at the top of card ①)",
    "共 %d 个专辑": "%d albums",
    "（待取名）": "(no title yet)",
    "本地已记录 %d 集": "%d episodes on record",
    "先在列表里点一下要删的（按住 Ctrl 可以多选）。":
        "Click the row you want to remove first (hold Ctrl to pick several).",
    "把列表里的 %d 个都清掉？\n\n只清列表，已经下到硬盘的文件不受影响。":
        "Clear all %d items in the list?\n\nOnly the list is cleared; "
        "files already on disk are untouched.",
    "先粘专辑链接，或者直接打专辑 ID（如 79488738）。":
        "Paste an album link, or just type the album ID (e.g. 79488738).",
    "正在读取专辑信息…": "Reading album info…",
    "看不懂这一条，跳过：%s": "Can't read this line, skipped: %s",
    "没有可加的专辑": "No album to add",
    "专辑 %s 读不到：%s": "Album %s unreadable: %s",
    "已加入：《%s》 %d 集": "Added: %s — %d episodes",
    "已添加 %d 个专辑": "Added %d albums",
    "一个也没加进来": "Nothing was added",
    "选择专辑 ID 清单": "Choose an album-ID list",
    "先加几个专辑再导出。": "Add a few albums first.",
    "导出专辑清单": "Export album list",
    "喜马拉雅-专辑清单.txt": "Ximalaya-albums.txt",
    "# 喜马拉雅专辑清单": "# Ximalaya album list",
    "喜马拉雅专辑清单": "Ximalaya album list",
    "还没加专辑": "No album yet",
    "先在 ① 里添加要下载的专辑。\n\n粘专辑链接，或直接打专辑 ID（如 79488738）。":
        "Add the albums you want in ①.\n\nPaste an album link, or just type the album ID "
        "(e.g. 79488738).",
    "开始处理 %d 个专辑…": "Starting %d albums…",
    "======== 开始下载 %d 个专辑 ========": "======== downloading %d albums ========",
    "第 %d/%d 个专辑": "Album %d/%d",
    "读不到这个专辑：%s": "Can't read this album: %s",
    "《%s》：共 %d 集": "%s: %d episodes",
    "这个专辑里没有可下载的音频": "This album has no downloadable audio",
    "其中 %d 集以前下过、但当前目录里找不到，重新下一份":
        "%d episodes were downloaded before but are missing from this folder — fetching again",
    "没有需要下载的（日期外 %d、已下过 %d）":
        "Nothing to download (outside range %d, already have %d)",
    "已停止，剩下的专辑不再处理": "Stopped; the remaining albums are skipped",
    "批量下载出错：%s": "Batch download failed: %s",
    "音频这边日期留空就是全部；要限范围就手填 YYYY-MM-DD":
        "Leave the dates empty for everything; type YYYY-MM-DD to limit the range",
    "已请求停止：当前文件下完就停，剩下的不再处理":
        "Stop requested: the current file finishes, nothing else starts",
    "抖音 · B站 · 喜马拉雅 下载器": "Douyin · Bilibili · Ximalaya Downloader",
    "联网读公开接口 · 不登录、不上传任何内容": "Reads public APIs · no login, nothing uploaded",
    "B站 · 视频 / 音频": "Bilibili · Video / Audio",
    "① 添加要下载的视频 / 合集（可以加多个）": "① Add videos or collections (several at a time)",
    "● 公开接口 · 不用登录": "● Public API · no login",
    "打开视频页": "Open video page",
    "粘视频链接、BV 号、av 号，或 b23.tv 短链（如 BV1GJ411x7h7）": "Paste a video link, BV id, av id or b23.tv short link (e.g. BV1GJ411x7h7)",
    "多 P 视频一次全要；属于合集的整章一起下；只取公开能看的部分，付费 / 充电专属会跳过": "Every part of a multi-part video, the whole collection when there is one; only what is publicly watchable — paid and members-only are skipped",
    "存什么": "Save as",
    "只要音频": "Audio only",
    "存视频（含音轨）": "Video (with audio)",
    "音质": "Audio quality",
    "132K 够听，192K 留着听音乐": "132K is plenty; pick 192K for music",
    "画质": "Video quality",
    "整段 mp4，自带音轨": "One mp4, audio included",
    "格式：MP4 · 整段单文件，含音轨": "Format: MP4 · one whole file, audio included",
    "音频是 B 站自己的 AAC 流，不转码": "Audio is Bilibili's own AAC stream, not re-encoded",
    "共 %d 个视频 / 合集": "%d videos / collections",
    "合集": "Collection",
    "多 P": "Multi-part",
    "单个": "Single",
    "已加入：《%s》%s %s %d 集": "Added: %s %s %s, %d parts",
    "《%s》：%s，跳过": "%s: %s, skipped",
    "%s 读不到：%s": "Cannot read %s: %s",
    "读不到这个视频：%s": "Cannot read this video: %s",
    "%s，跳过": "%s, skipped",
    "这条链接打不开：%s": "Cannot open this link: %s",
    "这一条里没认出 B 站视频：%s": "No Bilibili video found in: %s",
    "粘视频链接、BV 号、av 号或 b23.tv 短链都行": "Paste a link, BV id, av id or a b23.tv short link",
    "先粘一个 B 站视频链接，或者直接打 BV 号（如 BV1GJ411x7h7）。": "Paste a Bilibili link, or just type the BV id (e.g. BV1GJ411x7h7).",
    "正在读取视频信息…": "Reading video info…",
    "选择 B 站链接清单": "Choose a Bilibili link list",
    "导出 B 站清单": "Export Bilibili list",
    "Bilibili-视频清单.txt": "Bilibili-video-list.txt",
    "B 站视频清单": "Bilibili video list",
    "# B 站视频清单": "# Bilibili video list",
    "视频 %d": "Video %d",
    "已导出 %d 条到 %s": "Exported %d items to %s",
    "写不了这个文件": "Cannot write this file",
    "先加几个视频再导出。": "Add a few videos first, then export.",
    "先在列表里选一个视频，或者在上面的框里粘链接": "Select a video in the list, or paste a link above",
    "还没加视频": "No videos yet",
    "先在 ① 里添加要下载的视频或合集。\n\n粘视频链接、BV 号，或 b23.tv 短链都行。": "Add a video or collection in ① first.\n\nA video link, a BV id or a b23.tv short link all work.",
    "开始处理 %d 个视频…": "Processing %d videos…",
    "======== 开始下载 %d 个视频 / 合集 ========": "======== Downloading %d videos / collections ========",
    "第 %d/%d 个": "Item %d/%d",
    "这个视频里没有可下载的内容": "Nothing downloadable in this video",
    "有 %d 集是付费 / 充电专属，没下": "%d parts are paid or members-only, skipped",
    "有 %d 集取不到地址，没下": "%d parts had no usable stream, skipped",
    "待下载 %d 集，开始": "%d parts to download, starting",
    "已停止，剩下的不再处理": "Stopped; the rest is skipped",
    "本地已记录 %d 个": "%d items on record",
    "非官方工具 · 由个人开发，与抖音、哔哩哔哩、喜马拉雅及其运营方没有隶属、合作或授权关系；名字里的平台名只说明能处理哪家的内容。": "Unofficial tool · made by one person, with no affiliation, partnership or authorisation from Douyin, Bilibili or Ximalaya; the platform names only say what kind of content it handles.",
    "三个内容源：抖音账号主页上公开的视频、图文；B 站公开的视频与音频；喜马拉雅免费播客专辑的音频。都按日期归档，下过的自动跳过，多个账号 / 视频 / 专辑排队，没下全的会自己补一遍。喜马拉雅只读专辑自己的公开 RSS，会员和付费专辑根本没有 Feed，也就抓不到；B 站只取公开能看的部分，付费与充电专属直接跳过。音频默认原样保存成 M4A；想要 MP3 就在「下载格式」里挑码率，转码在本机做。": "Three sources: public posts from Douyin account pages; public videos and audio from Bilibili; audio from free Ximalaya podcast albums. All filed by date, anything already downloaded is skipped, accounts / videos / albums queue up, and a partial run tops itself up. Ximalaya only reads an album's own public RSS — members-only and paid albums have no feed at all, so they cannot be reached. Bilibili only takes what is publicly watchable; paid and members-only videos are skipped outright. Audio is saved as M4A exactly as served by default; pick an MP3 bitrate under Download format if you want MP3 — that conversion runs on your machine.",
    "抖音源平时不联网。选喜马拉雅要连 www.ximalaya.com 读公开 RSS，再连 xmcdn.com 取文件；选 B 站要连 api.bilibili.com 读视频信息，再连 bilivideo.com 取文件本身。三处都只读、不登录、不上传任何内容；「检查更新」是唯一一次主动去 api.github.com 的请求，带上软件名与版本号，不带标识。": "The Douyin source stays offline. Ximalaya reads public RSS from www.ximalaya.com and fetches files from xmcdn.com; Bilibili reads video info from api.bilibili.com and fetches files from bilivideo.com. All three are read-only, never log in and upload nothing. The one request this app ever makes on its own is Check for updates to api.github.com, carrying the app name and version, no identifiers.",
    "抖音采集用的是系统自带的 Edge，登录状态只存在本机这个目录里；喜马拉雅和 B 站都不用浏览器，也不需要登录。": "Douyin collection drives the built-in Edge; the login state lives only in this folder on your machine. Ximalaya and Bilibili need no browser and no login.",
    "本软件由个人开发，与抖音、哔哩哔哩、喜马拉雅及其运营方没有隶属、合作或授权关系。名字里出现平台名称，只是说明能处理哪个平台的内容，不带官方色彩，也没有得到平台的认可或推荐。": "This app is made by one person, with no affiliation, partnership or authorisation from Douyin, Bilibili or Ximalaya. Platform names appear only to say which platform's content it handles; they carry no official status, and no platform has endorsed or recommended it.",
    "只调 B 站的公开接口，不登录、不破解、不模拟客户端，不下载付费视频与充电专属内容。": "It only calls Bilibili's public endpoints: no login, no cracking, no client impersonation, and paid or members-only videos are not downloaded.",
    "文件名": "File name",
    "带日期": "date",
    "带编号": "id",
    "；同名时自动补编号，不会覆盖": "; same title gets an id appended, never overwritten",
}


def tr(s):
    """中文原文 → 当前语言。英文模式下查不到就原样返回。"""
    if LANG == "zh":
        return s
    return EN.get(s, s)


def get_lang():
    return LANG


def set_lang(code):
    global LANG
    LANG = "en" if str(code).lower().startswith("en") else "zh"
    return LANG


def untranslated(zh_strings):
    """自检用：列出还没英文的原文（英文模式下会露出中文的那些）"""
    return [s for s in zh_strings if s not in EN]

# ---------- 2.3.1 新增（日期下拉、非官方说明、标题改名） ----------
_EN_231 = {
    '不限':
        'Any',
    '今天':
        'Today',
    '非官方工具':
        'Not an official tool',
    '本软件由个人开发，与抖音、喜马拉雅及其运营方没有隶属、合作或授权关系。名字里出现平台名称，只是说明能处理哪个平台的内容，不带官方色彩，也没有得到平台的认可或推荐。':
        "This is a tool built by one person. It has no affiliation, partnership or authorisation from Douyin, Ximalaya or their operators. The platform names appear only to say which platform's content it can handle — they carry no official status, and imply no endorsement by the platform.",
    '把平台上公开可访问的内容，在你自己的电脑上存一份。':
        'Saves content that is publicly reachable on the platform onto your own computer.',
    '不提供内容':
        'No content is provided',
    '软件本身不提供、不托管、不分发任何音视频；下下来的东西只在你自己的硬盘上。':
        'The software itself does not supply, host or distribute any audio or video; what it downloads stays on your own disk.',
    '只读专辑自己的公开 RSS，不登录、不模拟客户端、不碰会员和付费内容。':
        "It only reads the album's own public RSS: no login, no client imitation, and nothing member-only or paid.",
    '起始日期看不懂。可以写 2026、2026-12、2026-12-13、2026-12-13 17:05，或者留空表示不限':
        "The start date doesn't parse. You can write 2026, 2026-12, 2026-12-13 or 2026-12-13 17:05 — or leave it empty for no limit.",
    '结束日期看不懂。可以写 2026、2026-12、2026-12-13、2026-12-13 17:05，或者留空表示不限':
        "The end date doesn't parse. You can write 2026, 2026-12, 2026-12-13 or 2026-12-13 17:05 — or leave it empty for no limit.",
    '音频这边日期留空就是全部；要限范围可以点 ▾ 下拉选，也能手填':
        'For audio, empty dates mean everything; click ▾ to pick a range, or type it in.',
    '结果：%s（留空＝不限）':
        'Result: %s (empty = any)',
    '非官方工具 · 由个人开发，与抖音、喜马拉雅及其运营方没有隶属、合作或授权关系；名字里的平台名只说明能处理哪家的内容。':
        'Not an official tool — built by one person, with no affiliation, partnership or authorisation from Douyin, Ximalaya or their operators. The platform names only say whose content it can handle.',
    '可下拉选，也可手填；留空不限':
        'Pick from the list or type it in; empty = no limit',
}
EN.update(_EN_231)

# ---------- 2.3.1 第二批（按名称搜、列表带主播与集数） ----------
_EN_232 = {
    '✗ 会员 / 没开 RSS  ': '✗ paid / no public RSS  ',
    '✓ 是能下的；✗ 是会员或没开 RSS，加进来也读不到。ID 用来分辨同名专辑': '✓ means downloadable; ✗ means paid or no public RSS, which cannot be fetched. The ID tells same-named albums apart.',
    '%d 集  ': '%d episodes  ',
    '会员  ': 'paid  ',
    '「%s」里没有专辑 ID。只知道名字的话，点右边的「搜名称」，出候选后挑一个就行': '"%s" has no album ID. If you only know the name, hit "Search" on the right and pick from the results.',
    '搜「%s」的结果': 'Results for "%s"',
    '集数未知': 'episode count unknown',
    ' · 会员': ' · paid',
    '正在搜「%s」…': 'Searching "%s"...',
    '按名称搜「%s」…': 'Searching by name "%s"...',
    '搜索失败': 'Search failed',
    '搜到 %d 个候选，挑一个添加': '%d matches found - pick one to add',
    '添加选中的': 'Add selected',
    '全部添加': 'Add all',
    '没搜到「%s」。换个更完整的专辑名，或直接粘专辑链接 / ID。': 'Nothing found for "%s". Try a fuller album name, or paste the album link / ID directly.',
    '选一个要添加的专辑（双击也能加）': 'Pick an album to add (double-click works too)',
    '标题后面的数字是集数；后面那串是专辑 ID，同一个名字就靠它对': 'The number after the title is the episode count; the trailing string is the album ID, which is what tells same-named albums apart.',
    '日期范围内 %d 集，开始下载': '%d episodes inside the date range - starting download',
    '《%s》：共 %d 集（%s）': '%s: %d episodes (%s)',
    '有 %d 集读不到发布日期，已跳过': '%d episodes have no publish date - skipped',
    '没有需要下载的：日期范围外 %d 集、下过 %d 集': 'Nothing to download: %d outside the date range, %d already downloaded',
}
EN.update(_EN_232)

_EN_231B = {
    '搜名称':
        'Search',
    '先在上面填专辑名称（比如：红楼梦），再点「搜名称」':
        'Type an album name above (e.g. 红楼梦), then click Search.',
    '在浏览器里挑专辑':
        'Pick the album in your browser',
    '已在浏览器里搜「%s」。挑好专辑后，把它的链接粘回上面，再点 添加。':
        'Searched “%s” in your browser. Pick the album there, paste its link back into the box above, then click Add.',
    '打不开浏览器，请手动访问：%s':
        "Couldn't open a browser — please visit: %s",
    '已加入：《%s》%s %d 集':
        'Added: “%s”%s — %d episodes',
    '%d 集':
        '%d episodes',
    '多个专辑可以用逗号或换行隔开，一次全加进来；只认免费播客，会员 / 付费专辑抓不到；只知道名字就点「搜名称」，双击列表里的专辑能打开网页核对':
        'Separate several albums with commas or new lines to add them all at once; only free podcasts work (member-only or paid albums have no feed). If you only know the name, click Search; double-click an album in the list to check its page.',
    '「%s」里没有专辑 ID。只知道名字的话，点右边的「搜名称」，在浏览器里挑好再把链接粘回来':
        'No album ID in “%s”. If you only have the name, click Search on the right, pick the album there, then paste the link back.',
}
EN.update(_EN_231B)

# ---------- 2.3.1 第三批（年月日时分、英文提示压短） ----------
_EN_231C = {
    '年':
        'Year',
    '月':
        'Month',
    '日':
        'Day',
    '时':
        'Hour',
    '分':
        'Min',
    '共 %d 集':
        '%d episodes',
    '多个专辑可以用逗号或换行隔开，一次全加进来；只认免费播客，会员 / 付费专辑抓不到；只知道名字就点「搜名称」，双击列表里的专辑能打开网页核对':
        'Commas or new lines separate several albums · free podcasts only · know just a name? Click Search',
}
EN.update(_EN_231C)


# ---------- 2.4.4（右键菜单 / 剪贴板自动填入 / 选集） ----------
_EN_244 = {
    "粘贴":
        "Paste",
    "复制":
        "Copy",
    "剪切":
        "Cut",
    "剪贴板里没有文字":
        "Nothing to paste - the clipboard has no text",
    "剪贴板里有个 B 站链接，点这里直接加入":
        "A Bilibili link is on the clipboard - click here to add it",
    "剪贴板里有个 B 站链接，已填到上面的框里 — 点这里直接加入":
        "A Bilibili link is on the clipboard and already in the box above - click here to add it",
    "选集":
        "Pick episodes",
    "选集 — %s":
        "Pick episodes - %s",
    "B 站视频":
        "Bilibili video",
    "先在列表里点一下要挑集的视频。":
        "Click a video in the list first.",
    "只想下其中几集：双击这一条，或者点「选集」":
        "Only want some episodes? Double-click this line, or click Pick episodes",
    "已选 %d":
        "%d picked",
    "已选 %d 集":
        "%d episodes picked",
    "共 %d 集，已选 %d 集":
        "%d episodes, %d picked",
    "《%s》选了 %d / %d 集":
        "%s: picked %d of %d episodes",
    "点一下勾上 / 再点取消；全勾着就是整章全下":
        "Click to tick, click again to untick. All ticked means the whole season.",
    "第 %d 集":
        "Episode %d",
    "全不选":
        "None",
    "反选":
        "Invert",
    "一集都没勾，那就别下这条了。":
        "Nothing ticked - there is nothing to download for this one.",
    "正在读取分集…":
        "Reading the episode list...",
    "读不到这一条":
        "Could not read this one",
    "读不到分集：%s":
        "Could not read the episode list: %s",
    "这一条只有一集":
        "Just one episode",
    "单个视频不用挑，直接下载就行。":
        "A single video needs no picking - just download it.",
    "选集里那几集这次没取到，改成整章下":
        "The picked episodes were not returned this time - downloading the whole season instead",
    "这条只勾了 %d 集，其余不下":
        "Only %d picked for this one - the rest are skipped",
    "粘链接 / BV 号（如 BV1GJ411x7h7）/ av 号 / b23.tv 短链；从网页复制会自动填上来":
        "Paste a link, BV ID (e.g. BV1GJ411x7h7), av ID or b23.tv short link · copying on the web fills it in",
    "合集 / 多 P 默认整章全下，双击条目或点「选集」可只挑几集；付费 / 充电专属会跳过":
        "Seasons and multi-part videos download in full by default · double-click a line to pick episodes · paid or members-only ones are skipped",
}
EN.update(_EN_244)

_EN_245 = {
    "完成时间": "Finished",
    "来源": "Source",
    "专辑 / 合集": "Album / Collection",
    "大小": "Size",
    "标题": "Title",
    "条数 / 类型": "Count / Kind",
    "标题 / 专辑": "Title / Album",
    "下载历史": "History",
    "下载历史 · %s": "Download history · %s",
    "明细": "List",
    "按专辑": "By album",
    "全部": "All",
    "抖音": "Douyin",
    "B站": "Bilibili",
    "喜马拉雅": "Ximalaya",
    "音频": "Audio",
    "图片": "Images",
    "不限时间": "Any time",
    "最近 7 天": "Last 7 days",
    "最近 30 天": "Last 30 days",
    "今年 / 一年内": "This year / 12 months",
    "清空历史": "Clear history",
    "扫描补录": "Scan & backfill",
    "打开原页面": "Open source page",
    "复制标题": "Copy title",
    "（无标题）": "(no title)",
    "已丢失": "Missing",
    "在盘": "On disk",
    "都在": "All present",
    "%d 条": "%d item(s)",
    "%d 个丢失": "%d missing",
    "共 %d 条 · %s": "%d records · %s",
    "　（只显示最近 %d 条）": "　(only the newest %d shown)",
    "　· %d 个文件已不在盘上": "　· %d file(s) gone from disk",
    "下载成功时自动记一笔；双击一行打开文件，按 Delete 只删这条记录、不动磁盘上的文件": "Recorded automatically on each successful download · double-click a line to open the file · Delete removes the record only, never the file",
    "这条记录的文件已经被移动或删掉了。\n\n原路径：\n%s": "The file for this record has been moved or deleted.\n\nOriginal path:\n%s",
    "没有原页面": "No source page",
    "这条是扫描磁盘补录的，当时没记页面地址。": "This one came from the disk scan, so no page address was recorded.",
    "已复制标题：%s": "Title copied: %s",
    "打开专辑目录": "Open album folder",
    "复制专辑名": "Copy album name",
    "这个筛选下一条都没有。": "Nothing matches this filter.",
    "扫描完成": "Scan finished",
    "扫描出错": "Scan failed",
    "扫描 %d 个文件，补录 %d 条": "Scanned %d files, added %d records",
    "看了 %d 个文件，没有新的可补（要么都记过了，要么这个目录下没有抖音 / B站 / 喜马拉雅的文件）。": "Checked %d files, nothing new to add (either already recorded, or no Douyin / Bilibili / Ximalaya files in this folder).",
    "删除记录": "Remove record",
    "删除这条记录": "Remove this record",
    "删掉 %d 条下载记录？\n\n只删这份账，磁盘上的文件一个都不动。": "Remove %d download records?\n\nOnly this ledger is touched - files on disk stay.",
    "已从下载历史里删掉 %d 条记录（文件没动）": "Removed %d records from the history (files untouched)",
    "把所有下载记录都清掉？\n\n只删这份账，磁盘上的文件一个都不动。": "Clear every download record?\n\nOnly this ledger is cleared - files on disk stay.",
    "下载历史已清空（文件没动）": "Download history cleared (files untouched)",
    "导出下载历史": "Export download history",
    "下载历史.csv": "download-history.csv",
    "已导出 %d 条下载记录 → %s": "Exported %d download records → %s",
    "扫描这个目录里已经下过的文件，补进历史：\n\n%s\n\n只按文件名反推（日期 + 标题），不会改动任何文件。": "Scan this folder for files already downloaded and add them to the history:\n\n%s\n\nOnly reads file names (date + title). Nothing is modified."
}
EN.update(_EN_245)

_EN_245B = {
    "还没有记录。下一条下载成功就会自动进来；这一版之前下过的，点右下角「扫描补录」，按文件名补回来": "Nothing recorded yet. The next finished download lands here by itself - and anything downloaded before this version can be pulled back with Scan & backfill in the bottom-right corner, reading file names only",
    "复制页面地址": "Copy page address",
    "已复制页面地址：%s": "Page address copied: %s"
}
EN.update(_EN_245B)

_EN_245C = {
    "共 %d 条": "%d records"
}
EN.update(_EN_245C)

_EN_250 = {
    # ---------- 转成 MP3（可选组件） ----------
    "转成 MP3": "Convert to MP3",
    "下载完自动转": "Auto-convert",
    "保留原文件": "Keep original",
    "获取": "Get it",
    "重新检测": "Recheck",
    "组件已就绪（ffmpeg %s）": "Codec ready (ffmpeg %s)",
    "组件已就绪": "Codec ready",
    "组件未安装": "Codec not installed",
    "开着": "on",
    "关掉": "off",
    "勾了「下载完自动转」，但转码组件还没装 —— 这次先存原文件":
        "Auto-convert is ticked, but the codec is not installed — this one is saved as-is",
    "下载完自动转成 MP3：%s": "Auto-convert to MP3: %s",
    "转码码率改成 %dK": "MP3 bitrate set to %dK",
    "转完会删掉原文件，只留 MP3": "The original file will be removed after conversion; only the MP3 stays",
    "这个文件不在了：%s": "This file is gone: %s",
    "这个格式不用转：%s": "No need to convert this format: %s",
    "转码组件没装，这次先存原文件（点「转成 MP3」右边的「获取」看怎么装）":
        "The codec is not installed, so this one is saved as-is (press Get it next to "
        "Convert to MP3 to see how)",
    "已排进转码队列：%s": "Queued for conversion: %s",
    "这条已经在排队或者正在转：%s": "Already queued or converting: %s",
    "转成 MP3：%s": "Converting to MP3: %s",
    "✓ 转好了：%s（%s%s）": "✓ Converted: %s (%s%s)",
    "，原文件已删": ", original removed",
    "转码失败：%s（%s）": "Conversion failed: %s (%s)",
    "先选一条": "Pick a row first",
    "先在表格里选要转的那几条（按住 Ctrl 可以多选）。":
        "Select the rows to convert in the table (hold Ctrl for several).",
    "已排进转码队列 %d 条": "%d files queued for conversion",
    "转成 MP3 · 组件": "Convert to MP3 · codec",
    "转成 MP3 要多一个组件": "MP3 conversion needs one more component",
    "主程序 12 MB，没带转码器。要用这个功能，另外下一个组件包就行 —— "
    "不装也不影响其它任何功能。":
        "The main program is 12 MB and carries no converter. For this one feature, download "
        "the codec pack separately — skipping it changes nothing else.",
    "① 点「打开下载页」，在 Releases 里下 %s":
        "① Press Open download page and grab %s from the Releases",
    "② 解压，把 ffmpeg.exe 放进软件旁边的 codec 文件夹":
        "② Unzip it and put ffmpeg.exe into the codec folder next to the app",
    "③ 回来点「重新检测」，再勾上上面的「下载完自动转」":
        "③ Come back, press Recheck, then tick Auto-convert above",
    "放好之后是这样：%s": "When it is in place: %s",
    "已经找到 ffmpeg %s，可以转码了。": "Found ffmpeg %s — conversion works now.",
    "已经找到 ffmpeg，可以转码了。": "Found ffmpeg — conversion works now.",
    "现在还没找到 ffmpeg.exe。": "ffmpeg.exe is not there yet.",
    "软件不会替你去下这个包，也不会把任何东西传出去 —— 只是把下载页打开。":
        "The app never fetches that pack for you and never sends anything out — it only opens "
        "the download page.",
    "打开下载页": "Open download page",
    "建好文件夹并打开": "Make the folder",
    "已建好组件目录：%s": "Codec folder created: %s",
    "建不了这个目录": "Cannot create that folder",
    "重新检测转码组件：%s": "Codec recheck: %s",
    "还是没有": "still missing",
}
EN.update(_EN_250)

_EN_260 = {
    # ---------- 下载格式（内置转码） ----------
    "下载格式": "Download format",
    "原样保存（不转码）": "Keep as is (no conversion)",
    "保留原文件": "Keep the original",
    "组件": "Codec",
    "内置组件 · 第一次转码时自动就位":
        "Built in · unpacked on the first conversion",
    "没找到转码组件": "No codec found",
    "下载格式：原样保存，不转码": "Download format: keep as is, no conversion",
    "下载格式：MP3 %dK，下载完一条条转":
        "Download format: MP3 %dK, converted one item at a time",
    "没找到转码组件，这次先存原文件（右边「组件」里能看到状态）":
        "No codec found, so this one is saved as is (the Codec button on the right shows why)",
    "第一次转码，先把内置的 ffmpeg 解出来（只这一次）":
        "First conversion: unpacking the built-in ffmpeg (this happens once)",
    "正在解出内置组件 %d%%": "Unpacking the built-in codec %d%%",
    "转码 %d%%（%s / %s）": "Converting %d%% (%s / %s)",
    " · 后面还有 %d 个": " · %d more queued",
    "格式：M4A，可选转 MP3": "Format: M4A, MP3 optional",
    "格式：MP3 %dK · 下载完自动转": "Format: MP3 %dK · converted after download",
    "音频是 B 站自己的 AAC 流": "Audio is Bilibili's own AAC stream",

    # ---------- 组件窗口 ----------
    "转码组件是内置的": "The codec is built in",
    "这个软件自带 ffmpeg（约 100 MB），第一次转码时自动解到下面这个目录，只做一次；之后完全离线也能转。":
        "ffmpeg (about 100 MB) ships inside this app. On the first conversion it is unpacked "
        "into the folder below — once, and offline from then on.",
    "解出来会放在：%s": "It gets unpacked to: %s",
    "已经好了：ffmpeg %s": "Ready: ffmpeg %s",
    "已经好了": "Ready",
    "还没解出来 · 第一次转码时自动就位":
        "Not unpacked yet · happens automatically on the first conversion",
    "这个位置没带组件（源码运行时就是这样）":
        "No codec in this location (that is what a source run looks like)",
    "要是解不出来（目录只读、被杀毒软件拦了），也可以自己下个 ffmpeg，把 ffmpeg.exe 放进上面这个目录，再点「重新检测」。":
        "If it cannot be unpacked (read-only folder, blocked by antivirus), download ffmpeg "
        "yourself, drop ffmpeg.exe into the folder above and press Recheck.",
    "解包只读自己这个 exe，不联网、不下载、不传任何东西。":
        "Unpacking only reads this app's own exe: no network, no download, nothing sent out.",
}
EN.update(_EN_260)
_EN_270 = {
    # ---------- 查更新 ----------
    "查更新": "Check for new",
    "正在跑别的任务，等这一轮停下再查": "Something else is running; try again when it stops",
    "列表里还没有内容，先添加几个。": "The list is empty. Add something first.",
    "抖音这个源要看有没有新的，得连着浏览器把主页滑一遍，\n"
    "成本跟真下一遍差不多，所以这里不猜。\n\n"
    "直接点「全部采集并下载」就行：已下过的会跳过，只下新的。\n"
    "喜马拉雅和 B 站可以直接查。":
        "For Douyin, knowing whether there is anything new means scrolling the profile "
        "in a browser, which costs about as much as downloading it again, so this one "
        "does not guess.\n\nJust press Collect and download: files already saved are "
        "skipped and only new ones come down.\nXimalaya and Bilibili can be checked directly.",
    "======== 查到 %d 条新的，点「全部下载」只下这些 ========":
        "======== %d new item(s) found; press Download all to fetch only these ========",
    "======== 第一次查，进度已经记下了；以后只报新增 ========":
        "======== First check done, progress recorded; from now on only new items are reported ========",
    "======== 都看过了，没有新的 ========":
        "======== All checked, nothing new ========",
    "《%s》：有 %d 条新的（上次记到 %s）": "%s: %d new (last seen %s)",
    "《%s》：没有更新": "%s: no updates",
    "《%s》：%d 集，第一次记下进度（%s）":
        "%s: %d episode(s), first time recorded (%s)",
    "查不到《%s》：%s": "Cannot read %s: %s",
    "查更新出错：%s": "Check failed: %s",
    "↑ %d 条新": "↑ %d new",

    # ---------- B 站登录 ----------
    "登录 B站": "Sign in to Bilibili",
    "已登录：%s": "Signed in: %s",
    "（大会员）": " (Premium)",
    "退出 B 站登录": "Sign out of Bilibili",
    "忘掉本机存的 B 站登录凭据？\n\n"
    "凭据只是本机的一个加密文件，删掉之后 1080P / 4K、收藏夹就又不能用了；"
    "已经下好的文件一个都不受影响。":
        "Forget the Bilibili credentials stored on this machine?\n\nThey are just one "
        "encrypted file. Deleting it means 1080P / 4K and favourites stop working "
        "again; files already downloaded are not affected.",
    "已退出 B 站登录，本机凭据已删除":
        "Signed out of Bilibili; the local credentials are deleted",
    "在打开的浏览器窗口里扫码登录": "Scan the QR code in the browser window",
    "· 用的是你自己的 Edge，独立配置目录，跟你平时用的浏览器互不影响":
        "· Uses your own Edge in a separate profile, so your everyday browser is untouched",
    "· 程序不碰账号密码、不填表单，只在你登录成功后读一次 cookie":
        "· This app never touches your password or fills any form; it reads the cookies "
        "once, after you have signed in yourself",
    "· 读到的凭据用 Windows 自带的 DPAPI 加密，存在本机的「B站登录.json」":
        "· The credentials are encrypted with the built-in Windows DPAPI and stored in "
        "B站登录.json next to the app",
    "· 换个 Windows 账号或者拷到别的电脑上都解不开；不上传、不联网":
        "· Another Windows account or another PC cannot decrypt it; nothing is uploaded",
    "· 登录之后能下 1080P / 4K，也能整夹导入收藏夹和稍后再看":
        "· Signing in unlocks 1080P / 4K and lets you import whole favourites and Watch Later",
    "正在打开登录窗口…": "Opening the sign-in window…",
    "登录成功：%s%s": "Signed in: %s%s",
    "登录出错：%s": "Sign-in failed: %s",
    "这次没登上，随时可以再点「登录 B站」":
        "Not signed in this time; press Sign in to Bilibili whenever you like",
    "已取消登录": "Sign-in cancelled",
    "现在可以下 1080P / 4K，也能贴收藏夹、稍后再看链接整夹导入":
        "1080P / 4K is available now, and you can paste a favourites or Watch Later link "
        "to import the whole list",

    # ---------- 收藏夹 / 稍后再看 ----------
    "收藏夹": "Favourites",
    "稍后再看": "Watch Later",
    "收藏夹 %s": "Favourites %s",
    "正在读列表…": "Reading the list…",
    "已加入%s：《%s》%d 条": "%s added: %s (%d item(s))",
    "没加进来": "Nothing added",
    "下载时按条展开，已下过的照样跳过":
        "Items are expanded one by one when downloading; saved ones are still skipped",
    "《%s》是空的，或者里面没有视频": "%s is empty, or has no videos in it",
    "《%s》已经在列表里了": "%s is already in the list",
    "读列表出错：%s": "Could not read the list: %s",

    # ---------- 封面与标签 ----------
    "写入封面与标签": "Write cover and tags",
    "会写入封面与标签：标题、作者、专辑写进文件本身":
        "Tags on: title, artist and album are written into the file itself",
    "不写标签了：文件里只有文件名，播放器会显示「未知艺术家」":
        "Tags off: only the file name remains, players will show Unknown Artist",
    "标签没写进去：%s（%s）": "Tags not written: %s (%s)",

    # ---------- B 站画质 ----------
    "1080P 以上画面声音分开下，下完自动合成":
        "Above 720P video and audio come as two streams and are merged after download",
    "登录后可下 1080P / 4K": "Sign in to get 1080P / 4K",
    "合集 / 多 P 默认整章全下，双击条目或点「选集」可只挑几集；"
    "付费 / 充电专属会跳过；贴收藏夹 / 稍后再看链接可以整夹导入":
        "Collections and multi-part videos download whole by default; double-click an item "
        "or press Select episodes to pick a few. Paid and members-only videos are skipped. "
        "Paste a favourites or Watch Later link to import the whole list.",
}
EN.update(_EN_270)
_EN_270B = {
    "④ 转码 / 封面标签 / 查更新 / B 站登录\n"
    "   · 下载格式：原样保存 或 MP3 128K / 192K / 320K。转码在本机做，\n"
    "     进度与「后面还有几个」写在下拉框右边；第一次会先把内置的 ffmpeg 解出来。\n"
    "   · 写入封面与标签：标题、作者、专辑、封面写进文件本身 ——\n"
    "     不然车机、手机播客 App 里只显示「未知艺术家」。只改文件头，不重新编码。\n"
    "   · 查更新：喜马拉雅和 B 站可以直接查，第一次只记进度，以后只报新增；\n"
    "     抖音要看有没有新的得连着浏览器滑一遍，所以直接点下载就行（只下新的）。\n"
    "   · B 站登录（可选）：右上角「登录 B站」，用你自己的 Edge 扫码。\n"
    "     登录后能下 1080P / 4K（画面声音分开下、下完自动合成），\n"
    "     也能贴收藏夹 / 稍后再看链接整夹导入；不登录照样能下 720P。\n"
    "     凭据用 Windows 自带的 DPAPI 加密存在本机，不上传、不联网；点一下就能退出。":
        "④ Conversion / tags / new-episode check / Bilibili sign-in\n"
        "   · Download format: keep as is, or MP3 at 128K / 192K / 320K. Conversion runs "
        "locally; the progress and queue count sit right of the drop-down. "
        "The first conversion unpacks the built-in ffmpeg.\n"
        "   · Write cover and tags: title, artist, album and cover go into the file itself, "
        "otherwise car stereos and podcast apps only show Unknown Artist. "
        "Only the header is rewritten, nothing is re-encoded.\n"
        "   · Check for new: works directly for Ximalaya and Bilibili. The first check just "
        "records progress; after that only new items are reported. For Douyin, knowing what "
        "is new means scrolling the profile in a browser, so just press download "
        "(already saved files are skipped).\n"
        "   · Bilibili sign-in (optional): press Sign in to Bilibili and scan with your own "
        "Edge. It unlocks 1080P / 4K (video and audio arrive as two streams and are merged "
        "after download) and lets you import whole favourites or Watch Later lists. "
        "720P works without signing in. Credentials are encrypted with the Windows DPAPI "
        "and stay on this machine; you can sign out at any time.",
    "B 站登录是可选的：凭据用 Windows 自带的 DPAPI 加密存本机，"
    "不上传；不登录也能下 720P。":
        "Bilibili sign-in is optional: the credentials are encrypted with the built-in "
        "Windows DPAPI and stay on this machine. Nothing is uploaded. 720P works without it.",
    "● 公开接口 · 登录可选": "● Public API · login optional",
}
EN.update(_EN_270B)

# ---------- 2.7.1：数据目录、抖音登录、标签写清「抖音」 ----------
_EN_271 = {
    "抖音账号库": "Douyin vault",
    "抖音账号库 · %s": "Douyin vault · %s",
    "抖音作品库": "Douyin works",
    "抖音作品库 · %s": "Douyin works · %s",
    "登录抖音": "Sign in to Douyin",
    "登录抖音（已记住）": "Sign in to Douyin (remembered)",
    "抖音已登录": "Douyin signed in",
    "抖音未登录": "Douyin not signed in",
    "登录失败：%s": "Sign-in failed: %s",
    "正在跑别的任务，等它跑完再登录":
        "Another task is running — sign in once it finishes",
    "抖音已经登录了，可以直接开始": "Douyin is already signed in — go ahead",
    "打开专用浏览器，请在窗口里扫码登录抖音（只需一次）":
        "Opening the dedicated browser — scan the QR code there to sign in "
        "to Douyin (only once)",
    "抖音已登录，状态存在本机，下次不用再扫":
        "Signed in to Douyin; the session stays on this machine, no re-scan next time",
    "这次没登上；点「开始」时会再等你一次":
        "Not signed in this time; Start will wait for the scan again",
}
EN.update(_EN_271)

# ---------- 2.7.1 第二批：帮助正文 / 关于窗（原文有改动，整段重译） ----------
_EN_271B = {
    "⓪ 先选内容源（① 卡片最上面两个按钮）\n"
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
    "· 一次下太多（几百个）可能被 Douyin 限速，歇几分钟点「重试失败项」。":
        "⓪ Pick a source first (the two big buttons at the top of card ①)\n"
        "   · Douyin · videos / image posts: read through a browser, one QR sign-in;\n"
        "   · Ximalaya · podcast audio: reads the album's own public RSS — no browser, no sign-in,\n"
        "     no paywall to touch; free podcasts have a feed, member / paid albums come back empty.\n"
        "   · Audio is kept as M4A by default (phones, PCs and editors all play it), no conversion,\n"
        "     no quality loss; want MP3? pick 128K / 192K / 320K under Download format — the\n"
        "     conversion runs on your machine and takes longer; progress shows right of the drop-down.\n\n"
        "① Add the accounts to back up (as many as you like)\n"
        "   · Type a Douyin ID (e.g. 91718726759) or nickname → Add, it looks it up itself;\n"
        "     if several accounts share a name it asks you to pick — it never guesses.\n"
        "   · You can also paste a profile link or a share message.\n"
        "   · Several at once: separate with commas or newlines, paste once and press Add.\n"
        "   · Click a row, then Remove selected; Clear list empties it.\n"
        "   · The list is saved automatically and comes back next launch.\n\n"
        "② Set the range\n"
        "   · Empty dates = everything; All fills in the real range\n"
        "   · Type: videos + posts / videos only / posts only\n"
        "   · Monthly folders: worth it for accounts with many posts\n"
        "   · Pace: Conservative is least likely to hit rate limits, Standard is recommended\n\n"
        "③ Press Collect and download all\n"
        "   · goes through the list in order, one account at a time;\n"
        "   · the first run needs one QR sign-in in a dedicated browser window (while signed out\n"
        "     Douyin only exposes about the latest 35 items; signing in lets it keep scrolling;\n"
        "     the Sign in to Douyin button beside the source buttons does it ahead of time).\n"
        "   · one folder per account, files named date_description_id;\n"
        "   · finished items are remembered, so re-running never re-downloads;\n"
        "   · afterwards it compares against the profile count and re-collects if it came up short;\n"
        "     failed downloads are retried once, then left for Retry failed.\n\n"
        "Notes:\n"
        "· Language and theme are the two buttons in the top right.\n"
        "· The Douyin source stays offline while working: no server in between, nothing uploaded;\n"
        "  Ximalaya needs the network: ximalaya.com for the album's public RSS, xmcdn.com for audio;\n"
        "  Check for updates is the only request to api.github.com — no identifiers, no content.\n"
        "· Do not scroll in that browser window while it is collecting — it breaks the scroll.\n"
        "· Hundreds at once may get you rate-limited by Douyin; wait a few minutes, press Retry failed.",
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
    "     凭据用 Windows 自带的 DPAPI 加密存在本机，不上传、不联网；点一下就能退出。":
        "④ Conversion / cover art and tags / update check / Bilibili sign-in\n"
        "   · Download format (the one with ▾ — click it to choose): keep as is, or\n"
        "     MP3 128K / 192K / 320K. Conversion runs on your machine; progress and the remaining\n"
        "     count show to its right; the first conversion unpacks the bundled ffmpeg.\n"
        "   · Write cover art and tags: title, artist, album and cover go into the file itself —\n"
        "     otherwise car stereos and podcast apps show Unknown artist. Header only, no re-encoding.\n"
        "   · Check for updates: Ximalaya and Bilibili can be checked directly; the first check only\n"
        "     records where it got to, later ones report just what is new. Douyin would need a browser\n"
        "     scroll to see new items, so just download normally (it only fetches what is new).\n"
        "   · Bilibili sign-in (optional): Sign in to Bilibili at the top right, scan with your Edge.\n"
        "     Signed in you get 1080P / 4K (video and audio fetched separately, merged afterwards),\n"
        "     and favourites / Watch later links import as a whole list; 720P works signed out.\n"
        "     Credentials are encrypted with the built-in Windows DPAPI and stay on this machine;\n"
        "     one click signs out.",
    "⑤ 数据放在哪儿（桌面不会被弄乱）\n"
    "   · 记录、设置、日志、登录态都在 %LOCALAPPDATA%\\Heronry 这一个文件夹里；\n"
    "     exe 放桌面也只是桌面多一个图标。资源管理器地址栏粘 %LOCALAPPDATA% 就能找到。\n"
    "   · 想整个带走（U 盘）：在 exe 旁边放一个空文件 portable.txt（或 便携.txt），\n"
    "     数据就收在 exe 旁边的「Heronry数据」文件夹里，拷这一个文件夹就全带走。\n"
    "   · 老版本升级上来：以前散在 exe 旁边的记录、登录态、组件，\n"
    "     第一次运行会自动搬进数据目录，不用手动搬，也不会重下。":
        "⑤ Where the data lives (your desktop stays clean)\n"
        "   · Records, settings, logs and sign-in state live in one folder, %LOCALAPPDATA%\\Heronry;\n"
        "     putting the exe on the desktop adds just one icon. Paste %LOCALAPPDATA% into Explorer\n"
        "     to find it.\n"
        "   · To carry everything (USB stick): drop an empty portable.txt (or 便携.txt) next to the\n"
        "     exe and the data goes into a Heronry数据 folder beside it — copy that one folder.\n"
        "   · Upgrading from an older version: whatever used to sit next to the exe (records, sign-in\n"
        "     state, the codec) is moved into the data folder on first run. Nothing to do by hand,\n"
        "     nothing gets downloaded twice.",
    "抖音登录办一次就行：不登录时抖音主页只放最新约 35 条，"
    "登录后才会一路翻下去。走专用浏览器扫码，程序不碰密码、不上传。":
        "Douyin sign-in is a one-time thing: while signed out the profile only exposes about the\n"
        "latest 35 items; signed in it keeps scrolling. The sign-in uses a dedicated browser\n"
        "window — no password is touched, nothing is uploaded.",
    "记录、设置、日志、登录态都在 %LOCALAPPDATA%\\Heronry 这一个"
    "文件夹里，不往 exe 旁边散；想随身带就在 exe 旁边放个 portable.txt。":
        "Records, settings, logs and sign-in state all live in one folder,\n"
        "%LOCALAPPDATA%\\Heronry — nothing is scattered next to the exe. For a portable copy,\n"
        "put a portable.txt beside the exe.",
}
EN.update(_EN_271B)

# ---------- 2.8.0：批量转码 / 本地播放 ----------
_EN_280 = {
    '本地播放 · 听下好的':
        'Local playback',
    '批量转码 · 压成 MP3':
        'Batch convert · shrink to MP3',
    '开始转码':
        'Start converting',
    '已停止（已经写好的文件保留，半截的临时文件会删掉）':
        'Stopped. Finished files are kept; half-written temp files get removed.',
    '批量转码已停止':
        'Batch convert stopped',
    '播放':
        'Play',
    '暂停':
        'Pause',
    '上一首':
        'Previous',
    '下一首':
        'Next',
    '循环：列表':
        'Loop: list',
    '循环：单曲':
        'Loop: one',
    '循环：关':
        'Loop: off',
    '随机：开':
        'Shuffle: on',
    '随机：关':
        'Shuffle: off',
    '放完整个队列再从头':
        'Start over when the queue ends',
    '这首放完重复这首':
        'Repeat this track',
    '放完这首就停':
        'Stop after this track',
    '放完了':
        'Playback finished',
    '随机开了：下一首随机挑':
        'Shuffle on: the next track is picked at random',
    '随机关了：按顺序放':
        'Shuffle off: playing in order',
    '音量':
        'Volume',
    '正在播放':
        'Playing',
    '还没有在放':
        'Nothing playing',
    '点下面的「听下载目录」，或者把文件加进来':
        'Hit "Play the download folder" below, or add files',
    '正在准备…（M4A 这类要先用内置 ffmpeg 转一份临时文件）':
        'Preparing… (M4A and friends get a temporary file from the built-in ffmpeg first)',
    '播不了：%s':
        "Can't play: %s",
    '本地播放没成功：%s（%s）':
        'Local playback failed: %s (%s)',
    '队列是空的':
        'The queue is empty',
    '队列 %d 首':
        '%d in queue',
    '加入文件':
        'Add files',
    '加入文件夹':
        'Add folder',
    '听下载目录':
        'Play the download folder',
    '清空队列':
        'Clear queue',
    '选要听的文件':
        'Pick files to play',
    '选一个文件夹':
        'Pick a folder',
    '这个文件夹里没有音频':
        'No audio in this folder',
    '整夹入队：%d 首':
        'Whole folder queued: %d tracks',
    '加了 %d 首':
        'Added %d tracks',
    '下载目录还不存在，先下一两个就有了':
        "The download folder doesn't exist yet — download something first",
    '③ 本地文件 · 转码与播放':
        '③ Local files · convert & play',
    '打开播放器':
        'Open player',
    '批量转码':
        'Batch convert',
    '转码：M4A / MP4 / FLAC 压成 MP3（64K 起，原文件一个都不删）；播放：下好的直接听。都在本机做，不联网。':
        'Convert: M4A / MP4 / FLAC into MP3 (from 64K, originals kept).\nPlay: listen to what you already downloaded. All local, no network.',
    '把已有的音频压小':
        'Shrink the audio you already have',
    '选几个文件或一整个文件夹都行：M4A / MP4 / FLAC / OGG / AAC / WAV。转好的 MP3 写在源文件旁边（也可以指定一个文件夹），原文件一个都不删。全在本机做，不联网。':
        'Pick a few files or a whole folder: M4A / MP4 / FLAC / OGG / AAC / WAV.\nThe MP3 lands next to the source (or in a folder you pick) and no original\nis ever deleted. Everything runs locally — no network.',
    '码率':
        'Bitrate',
    '放哪儿':
        'Where',
    '源文件旁边':
        'Next to the source',
    '指定文件夹':
        'A folder I pick',
    '跟源文件放一起':
        'Same place as the source',
    '还没选':
        'Not chosen',
    '选择…':
        'Choose…',
    '选输出文件夹':
        'Pick the output folder',
    '这个文件夹用不了':
        "Can't use this folder",
    '64K：语音够用，一集 40 分钟播客约 19 MB，车机最省':
        '64K: fine for speech — a 40-minute episode is about 19 MB, easiest on car stereos',
    '96K：语音更稳一点':
        '96K: a bit safer for speech',
    '128K：音乐也够听':
        '128K: good enough for music',
    '192K：留档':
        '192K: for archiving',
    '320K：跟原文件差不多大，意义有限':
        '320K: nearly the original size, rarely worth it',
    '音频 / 视频':
        'Audio / video',
    '全部文件':
        'All files',
    '选要压小的文件':
        'Pick files to shrink',
    '还没加文件':
        'No files yet',
    '共 %d 个':
        '%d in total',
    '加入':
        'Add',
    '待转：%s':
        'Queued: %s',
    '正在转：%s':
        'Converting: %s',
    '跳过：%s':
        'Skipped: %s',
    '跳过 %d 个：MP3 已经不用再压了，别的不是声音文件':
        "Skipped %d: MP3s need no shrinking and the rest aren't audio",
    '加了 %d 个，选好码率点「开始转码」':
        '%d added — pick a bitrate, then hit "Start converting"',
    '这个文件夹里没有要压的东西（MP3 不用再压）':
        "Nothing to shrink in this folder (MP3s don't need it)",
    '还在转，先「停止」再清':
        'Still converting — press Stop first',
    '上一批还在转，等它转完（或者点「停止」）':
        'The previous batch is still running — wait for it (or press Stop)',
    '先加入几个文件':
        'Add some files first',
    '排了 %d 个，正在转 %dK —— 原文件不动，转好会写在这里':
        '%d queued, converting to %dK — originals untouched, results land here',
    '批量转码：%d 个文件 → %dK MP3（%s）':
        'Batch convert: %d files → %dK MP3 (%s)',
    '第一次用：正在把内置的转码组件解出来 %d%%':
        'First run: unpacking the built-in converter %d%%',
    '正在转 %d/%d 秒':
        'Converting %d/%d s',
    '转好了：%s → %s':
        'Converted: %s → %s',
    '没转成：%s（%s）':
        'Failed: %s (%s)',
    '没有转成：%s（%s）':
        'Failed: %s (%s)',
    '完成：成功 %d 个，失败 %d 个（原文件都还在）':
        'Done: %d succeeded, %d failed (every original is still there)',
    '批量转码结束：成功 %d，失败 %d':
        'Batch convert finished: %d ok, %d failed',
}
EN.update(_EN_280)


# ---- 2.9.0：自动追更 / 导出 / 体检 / 倍速 / 字幕文案 ----
_EN_290 = {
    '0 字节（空壳）': '0 bytes (empty shell)',
    '======== 单条作品：%s ========': '======== Single post: %s ========',
    '======== 单条结束：成功 %d，失败 %d ========': '======== Single post done: %d ok, %d failed ========',
    '======== 自动追更开始（%s）：喜马 %d 个专辑 · B站 %d 项 ========': '======== Auto-follow (%s): %d albums on Ximalaya, %d items on Bilibili ========',
    '======== 自动追更结束 ========': '======== Auto-follow finished ========',
    '一共 %d 处要你看一眼': '%d spots worth a look',
    '下了一半（.part）': 'Half downloaded (.part)',
    '今天 %s 到点就跑': 'Runs at %s today',
    '今天跑完了，明天 %s': 'Done for today, next %s',
    '从下载目录里挑出来，按序号排好、转成 MP3、音量压齐，落到一个文件夹里 —— 拷 U 盘、扔进网盘同步都行。原文件一个都不动。': 'Picks items from the download folder, numbers them, converts to MP3 and levels the volume into one folder — copy it to a USB stick or a synced cloud folder. Not one original is touched.',
    '从哪儿': 'From',
    '体检完了：%d 处': 'Checkup done: %d spots',
    '保存': 'Save',
    '先放一首，再调倍速': 'Play something first, then change the speed',
    '先选一个导出的目标文件夹': 'Pick a target folder first',
    '关': 'Off',
    '关着': 'Off',
    '出错：%s': 'Error: %s',
    '切到 %g 倍速，正在转…': 'Switching to %gx, converting…',
    '切回原速，正在转…': 'Back to normal speed, converting…',
    '列表里 %d 项 · %s': '%d items · %s',
    '加进去了：%s（%d 集，RSS）': 'Added: %s (%d episodes, RSS)',
    '单条下载出错：%s': 'Single post failed: %s',
    '原样拷': 'Copy as is',
    '只导没听过的': 'Only unheard',
    '同名多份（转码或重下留下的）': 'Same name, several copies (left by a convert or re-download)',
    '响度统一': 'Level loudness',
    '响度统一（-16 LUFS）': 'Level loudness (-16 LUFS)',
    '喜马 %d · B站 %d': 'Ximalaya %d · Bilibili %d',
    '在': 'at',
    '字幕没存下来：%s': 'Subtitles were not saved: %s',
    '它只做一件事：到点在本地发一轮「有没有新的」请求（每个专辑 / 视频一次），不带标识、不传内容。关掉这个开关就一个请求都不发。正在下载时它不插队，当天跳过。': 'It does one thing: at that time it sends one round of "anything new?" requests from this machine (one per album / video), with no identifier and no content. Turn the switch off and it sends nothing at all. It never cuts in while a download is running; that day is skipped.',
    '导出到手机': 'Export',
    '导出到手机 / 车机': 'Export to phone / car',
    '导出结束：成功 %d，失败 %d → %s': 'Export done: %d ok, %d failed → %s',
    '导出：%d 首 → %s': 'Export: %d tracks → %s',
    '导到哪个文件夹': 'Pick the target folder',
    '导到哪儿': 'To',
    '已停止（已经导出的文件保留）': 'Stopped (files already exported are kept)',
    '已加：%s': 'Added: %s',
    '库体检': 'Library checkup',
    '库体检：清掉 %d 个 .part / 0 字节文件': 'Checkup: removed %d .part / 0-byte files',
    '开': 'On',
    '开始体检': 'Run checkup',
    '开始导出': 'Start export',
    '开始导出 %d 首…': 'Exporting %d tracks…',
    '开机就自动打开（最小化）': 'Open at startup (minimised)',
    '开机自启没设上：%s': 'Could not set the startup entry: %s',
    '批量转码：%d 个文件 → %dK MP3%s（%s）': 'Batch convert: %d files → %dK MP3%s (%s)',
    '拿到了：%s': 'Got: %s',
    '按 09:00 这样写，24 小时制。': 'Write it like 09:00, 24-hour clock.',
    '接着上次 %s': 'Resuming at %s',
    '播客录音忽大忽小，车上不用一直调音量': 'Podcasts vary in volume; no more fiddling with the knob in the car',
    '播客每周更新、合集每月加几集，天天手动点「查更新」太笨。打开这个，到点它自己查一遍：有新的按你现在的设置下，下过的一律跳过。': 'Podcasts update weekly, collections add a few episodes a month; clicking "Check updates" every day is silly. Turn this on and it checks by itself: new items download with your current settings, anything already downloaded is skipped.',
    '文件名加序号': 'Number the files',
    '时间看不懂': 'Cannot read that time',
    '来源目录不存在': 'The source folder does not exist',
    '查哪儿': 'Folder',
    '格式': 'Format',
    '正在看…（文件多要几十秒）': 'Scanning… (a big folder takes a few tens of seconds)',
    '正在跑别的任务，等这一轮停下再说': 'Another task is running, wait until it stops',
    '每天自动查一次': 'Check once a day',
    '没发现问题': 'No problems found',
    '没有能自动清的了': 'Nothing left to clean automatically',
    '没看完：%s': 'Could not finish: %s',
    '没读到这条作品的数据（页面可能改版、或者要登录）': 'Could not read this post (the page may have changed, or it needs a login)',
    '清掉 .part 与 0 字节': 'Clean .part and 0-byte files',
    '清掉了 %d 个': 'Removed %d files',
    '现在跑一次': 'Run now',
    '目录不存在': 'The folder does not exist',
    '目标文件夹用不了：%s': 'The target folder is not usable: %s',
    '看一遍下载目录：下了一半的 .part、0 字节的空壳、同一集存了两份的、路径太长写不进去的。只报告，不动你的文件。': 'Looks through the download folder for half-downloaded .part files, 0-byte shells, the same episode stored twice, and paths too long to write. It only reports; nothing is touched.',
    '确认清理': 'Confirm clean-up',
    '粘专辑链接，或直接打专辑 ID（如 79488738），也可以贴任何播客的 RSS 地址': 'Paste an album link or just its ID (e.g. 79488738); any podcast RSS address works too',
    '自动追更': 'Auto-follow',
    '自动追更出错：%s': 'Auto-follow failed: %s',
    '自动追更的表没看成：%s': 'Auto-follow could not check the clock: %s',
    '自动追更：%s，每天 %s%s': 'Auto-follow: %s, daily at %s%s',
    '自动追更：列表里还没有内容，跳过': 'Auto-follow: the list is empty, skipping',
    '自动追更：正在跑别的任务，这一轮跳过': 'Auto-follow: another task is running, skipping this round',
    '要删掉 %d 个文件：%d 个 .part（下了一半）和 %d 个 0 字节的空壳。\n\n这两种一定是废的；其它文件一个都不动。删了就找不回来了。': 'About to delete %d files: %d .part (half downloaded) and %d 0-byte shells.\n\nBoth kinds are certainly waste; nothing else is touched. Deleted files cannot be recovered.',
    '要转码得先有转码组件（第一次点「批量转码」时会解出来）': 'Converting needs the codec, which unpacks on the first Batch convert',
    '读一下这个 feed：%s': 'Reading the feed: %s',
    '路径太长（Windows 会写不进去）': 'Path too long (Windows cannot write it)',
    '跳过已听': 'Skip heard',
    '跳过：正在跑别的任务': 'Skipped: another task is running',
    '车机只认 MP3 就选一档码率': 'Pick a bitrate if the car only plays MP3',
    '过小的（不到 12 KB，多半是坏的）': 'Too small (under 12 KB, probably broken)',
    '这个 feed 读不了：%s': 'Cannot read this feed: %s',
    '这个没导成：%s（%s）': 'This one did not export: %s (%s)',
    '这个目录里没有音频': 'No audio in this folder',
    '这条不用下（已经下过，或者日期范围外）': 'Nothing to download (already downloaded, or outside the date range)',
    '选要体检的目录': 'Pick the folder to check',
    '选要导出的目录': 'Pick the folder to export from',
    '都听过了（%d 首）—— 想再导一遍就把「只导没听过的」去掉': 'All %d tracks have been heard; uncheck "Only unheard" to export them again',
    '顺手存了字幕：%s': 'Saved the subtitles too: %s',
    '顺手存了文案：%s': 'Saved the caption too: %s',
    '（按 09:00 这样写）': '(write it like 09:00)',
    '，响度统一': ', loudness leveled',
    '，开机自动打开': ', opens at startup',
    '；上次 %s': '; last %s',
    '多个账号可以用逗号或换行隔开；单条作品的链接只下那一条': 'Several accounts can be separated by commas or newlines; a single post link downloads just that one',
}
EN.update(_EN_290)

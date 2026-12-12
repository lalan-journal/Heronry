# Heronry

把 Douyin 账号主页上的公开作品，按日期存到本地。

Windows 桌面工具。输入 Douyin 主页链接、分享文案，或者直接打 Douyin 号 / 昵称，
程序自己去找人、翻作品、按日期范围下载。下过的记着，重复跑不会重下。

不自带任何账号，不带任何数据，不用注册。

详细操作看 [使用说明.txt](使用说明.txt)

---

## 能做什么

- 一次加很多个账号，按列表顺序一个一个采
- 只要某个日期区间（比如 `2026-01-01` 到今天），也可以完全不限
- 视频 + 图文、只要视频、只要图文，三种都行
- 作品多的号可以按月份分文件夹
- 每天下过什么、下到哪个目录，记在「账号库」里，下次从库里挑就行
- 失败的条目单独排队，隔天点「重试失败项」接着下，不用从头再来
- 作品库按账号/关键词翻已下载的东西，双击直接打开文件

## 它是怎么拿的

Douyin 的网页版，用系统自带的 Microsoft Edge 打开，开一个独立的配置目录，
由你自己扫码登录。程序只通过浏览器的调试接口读页面已经有的数据，
不碰签名算法、不破解、不改包。

## 联网情况

平时完全离线。只有你点「检查更新」时，程序才发一次 GET 到
`api.github.com/repos/lalan-journal/Heronry/releases/latest`，
请求头只带软件名和版本号，不带任何标识、不传任何内容。

## 跑它需要

- Windows 10 / 11
- Microsoft Edge（Win10 以后系统自带）

## 从源码跑

```bat
python app.py
```

打包成单文件 exe：

```bat
python -m PyInstaller --clean --noconfirm Heronry.spec
```

`vault_seed.json` 可以不放——没有这个文件，程序就当空库启动。

## 自检

```bat
Heronry.exe --selfcheck
```

不建窗口，把版本号、联网结果、打包进来的资源、Edge 查找结果写到 exe 同目录的
`_selfcheck.txt`。发版前跑一遍，能提前发现「界面能开、点功能就闪退」这类打包漏模块的问题。

## 版本记录

**2.0.0** · 2026-12-12

- 改名 Heronry，换了图标（鹭站在水边，低头的那个姿势）
- 新增菜单栏（文件 / 帮助）与「关于」「免责声明」窗口：
  使用说明、免责声明、检查更新、关于，四处都能点到
- 「关于」里能直接检查版本：查到更高版本才点亮「升级」，点了打开官方 Releases 页面
- 顶栏、关于、免责三处的链接都过同一套白名单
- 新增 `--selfcheck` 无窗口自检
- 实测：干净包 11.8 MB；把 exe 整个解开（998 条归档 + 142 个 PYZ 模块）
  逐条比对 133 个账号的 341 个特征串，0 命中，种子文件为 `[]`；
  自检通过——联网取到最新 tag、Edge 路径命中、tkinter 可建根、种子 0 条
- 「关于」里的链接按协议 + 主机 + 路径前缀三段核对，只放行
  `github.com/lalan-journal/` 与 `lalan-journal.github.io`
- 对外文案里的平台写法统一成 `Douyin`。磁盘上的下载目录名仍是原来的
  `抖音备份`，没动——改了老数据就找不到了

**1.6.0**

- 账号库：每个号一份档案，记下过什么、下到哪儿
- 作品库：按账号/关键词翻已下载的
- 失败队列：隔天接着下

---

# Heronry (English)

A Windows desktop tool that archives the public posts of given Douyin accounts,
filtered by date range, into local folders.

It opens Douyin's web version in a dedicated Microsoft Edge profile and lets
you sign in yourself;
it reads what the page has already loaded instead of reverse-engineering
any signing algorithm. Nothing is uploaded. The only network request happens
when you press *Check for updates* — one GET, no identifiers, no payload.

Requires Windows 10/11 with Microsoft Edge. Build with
`python -m PyInstaller --clean --noconfirm Heronry.spec`.

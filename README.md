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
- 界面中英双语：菜单「显示 → English」一键切换，按钮、日志、关于、免责、
  使用说明一起变；账号昵称和磁盘目录名这些属于你的内容原样保留
- 深色 / 浅色两套配色，也是菜单「显示」里切，切完不用重启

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

**2.2.2** · 2026-12-13

- 「下过没有」改成以磁盘上有没有这个文件为准：记录里有、但当前保存目录里找不到，
  就重新下一份，日志写明「其中 N 个以前下过、但当前目录里找不到，重新下一份」
- 换保存目录不再被当成「全都下过」：以前记录表里存了就跳过，换目录后新目录是空的，
  看起来像少下了几十个
- 认文件靠文件名里的作品编号后 6 位（`2026-05-29_标题_000166.mp4`），不额外建索引
- 实测：同目录已有的仍跳过、换到空目录后补全、记录里删掉但文件还在的不重下

**2.2.1** · 2026-12-13

- 采集改成「先挂网络监听，再打开页面」。以前是先加载完再监听，首屏那几批
  `aweme/post` 响应已经跑掉了，40 多个作品的号只采到 6 个
- 不再把页面里的「暂时没有更多了」当成到底，改为看滚动容器高度、卡片数、
  已采条数有没有在长
- 停住不等于放弃：离主页总数还差得多时，回到顶部重新落下来触发加载（最多 3 次）
- 发真实滚轮事件，比只改 `scrollTop` 更容易唤醒页面自己的懒加载
- 主页写着 60 条、实际能采 58 条这种（有私密/审核中的），不再反复重试
- 起不来时留下崩溃栈 `run_trace.txt`，启动全过程写进日志
- 实测：60 条作品一次采全 60/60，4.4 秒，0 条被误挡

**2.2.0** · 2026-12-13

- 「更多小工具」→「兰兰软件集」，打开主站，能看到其它工具
- 账号可以一次加一批：链接、昵称、Douyin 号，用逗号、顿号、分号或换行隔开，
  粘一次点一次「添加」；按昵称搜的排队自动搜，搜不到只写日志不打断
- 下载失败的自动重试一次，两次都不行才进「待重试」
- 语言与主题开关搬到标题栏右上角，按钮上写的是「点了会变成什么」
- 副标题改成「短视频 · 音频备份」，不再写死某个平台
- 修「关闭时弹 Failed to remove temporary directory」：启动时把打包临时目录
  从 PATH 里摘掉，拉起来的子进程不会再去映射那里的 DLL

**2.1.1** · 2026-12-12

- 账号库「最近作品」列宽 90 → 116：`2026-12-12 08:50` 以前只显示到小时，
  现在中英文都放得下
- 界面与功能没有其它改动

**2.1.0** · 2026-12-12

- 双语界面：中文 / English 随时切。按钮、卡片、弹窗提示、运行日志、
  账号库与作品库的列名，以及关于、免责、使用说明的正文都跟着变
- 浅色模式：浅灰底配白卡片，深色仍是默认；两套只换颜色，布局尺寸完全一样
- 切换即时生效，不重启：已经加的账号、填好的日期、跑出来的日志都留在原地；
  开着的子窗口按新配色重开
- 选择记在 exe 旁边的 `settings.json`（两行：`theme` 与 `lang`），
  删掉就回到「深色 + 中文」
- 文案做成中英对照表（`i18n.py`），源码里一句一行；查不到英文的条目原样显示
  中文，不会变空白也不会崩
- 属于你的内容不翻：账号昵称、作品文案、文件名、磁盘上的 `抖音备份\` 目录名
- 实测：深/浅 × 中/英 四种组合逐一切换截图核对，关于、免责、账号库、作品库
  四个子窗单独验过；英文表头 `Comments` 在 56 px 里被截成 `Comme`，
  列宽加到 78 px
- 偏好持久化实测：写到 `light/en` 退出、重开读回 `light/en`，再复位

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

The interface is bilingual (Chinese / English) and comes in a dark or a light
palette — both switchable under *View* without restarting, and both remembered
in `settings.json` next to the exe.

Requires Windows 10/11 with Microsoft Edge. Build with
`python -m PyInstaller --clean --noconfirm Heronry.spec`.

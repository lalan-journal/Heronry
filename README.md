# Heronry

把 Douyin 账号主页上的公开作品、哔哩哔哩的公开视频（或只取其中的音频）、
喜马拉雅免费播客专辑里的音频，按日期存到本地。

> 窗口标题是「抖音 · B站 · 喜马拉雅 下载器」。本软件由个人开发，与抖音、
> 哔哩哔哩、喜马拉雅及其运营方没有隶属、合作或授权关系；名字里出现平台名，
> 只是说明能处理哪家的内容，不带官方色彩，也没有得到平台的认可或推荐。

Windows 桌面工具。顶部三个按钮切内容源：

- **抖音 · 视频 / 图文** —— 输入主页链接、分享文案，或者直接打 Douyin 号 / 昵称，
  程序自己去找人、翻作品、按日期范围下载
- **单条作品** —— 粘一条作品的链接（`/video/` 或 `/note/`）就只下这一条，
  不进账号列表、不跑批量
- **喜马拉雅 · 播客音频** —— 贴专辑链接或专辑 ID，程序读专辑自己的公开 RSS，
  把音频原样存成 M4A。只知道名字也行：打名字点「搜名称」，程序直接列出候选
  （带集数和 ID，标 ✓ 能下 / ✗ 会员），挑一个就加进来，不开浏览器也不弹验证码
- **任何播客的公开 RSS** —— 喜马拉雅那一栏也能贴别的节目的 feed，先真读一次，
  读得到才加进列表；存到 `播客\节目名\`，查更新 / 账本 / 转码 / 封面标签 /
  播放器全通用。只有网页没有对外 RSS 的（小宇宙、Apple Podcasts 页面），
  贴网页地址会直说「不是播客 feed（没有 `<channel>`）」
- **B站 · 视频 / 音频** —— 贴视频链接 / BV 号 / av 号 / b23.tv 短链，自动认出是
  单个、多 P 还是合集；只要声音就存 M4A（64K / 132K / 192K 三档），要画面就存
  720P 整段 mp4（自带音轨），登录一次可下 1080P / 4K（画面声音两条流，下完自动合成）。
  文件名默认「日期_标题」，带不带日期 / 编号两个开关自己定。合集默认整章全下，
  双击条目能只挑几集；收藏夹、稍后再看链接可以整夹导入。不碰付费与充电专属

下过的记着，重复跑不会重下。不自带任何账号，不带任何数据，不用注册。

不想自己打包的话，Releases 里有编好的 exe。

详细操作看 [使用说明.txt](使用说明.txt)

---

## 能做什么

- 一次加很多个账号 / 专辑，按列表顺序一个一个来
- 只要某个日期区间，也可以完全不限：点日期框旁的 ▾ 能选年 / 月 / 日 / 时 / 分，
  每档都有「不限」；也能直接手打 `2026`、`2026-12`、`2026-12-13`、
  `2026-12-13 17:05`。写错了会提示，不会悄悄当成不限
- 抖音：视频 + 图文、只要视频、只要图文，三种都行
- 喜马拉雅：专辑里有几集就下几集，不分类别；也可以只挑一段日期，
  日志会先打出这本专辑的日期跨度（`2023-12-11 ~ 2026-08-09`），
  填了个没有更新的月份时，一眼就知道是空的而不是没生效
- B站：一个视频、一个多 P 稿件、一整章合集都能加，收藏夹 / 稍后再看能整夹导入；
  音频三档，视频按登录态分档（未登录 720P / 360P，登录后多出 1080P / 4K），
  存的是平台自己的原始流（AAC / H.264 / HEVC），不二次编码
- 合集 / 多 P 能挑集：双击条目（或选中点「选集」），每一集一个勾，
  单选、多选都行；默认整章全下，挑过的选择会存下来，下次打开还在
- 输入框点右键就有「粘贴 / 复制 / 剪切 / 全选 / 清空」，不用记快捷键；
  B 站源下在网页里复制了链接，切回来它自己填进框里，点提示条才加进列表
- 作品多的号可以按月份分文件夹
- 每天下过什么、下到哪个目录，记在「抖音账号库」里，下次从库里挑就行
- 失败的条目单独排队，隔天点「重试失败项」接着下，不用从头再来
- 抖音作品库按账号/关键词翻已下载的东西，双击直接打开文件
- 下载历史：三个来源共用一本账，下过的每一条都在——按来源 / 类型 / 时间 /
  关键词筛，还能「按专辑」把文件夹收成一棵树；文件被删的那行标「已丢失」，
  记录不丢。「扫描补录」能把这一版之前下过的按文件名补进来
- 转成 MP3（内置 ffmpeg）：`下载格式` 选 128K / 192K / 320K 就自动转，也能在
  下载历史里挑几条手动转；视频只取音轨。转码器压着放在 exe 里，第一次转时
  自动解出来，不用另外下组件
- 写入封面与标签：每下完一条，标题 / 作者 / 专辑 / 集数 / 日期写进文件本身，
  MP3 走 ID3v2.3、M4A 走 MP4 covr，能挂封面的挂封面。重封装，不重新编码，
  一条几百毫秒；关掉就只给文件名
- B站登录（可选）：借你自己的 Edge 独立窗口扫码，程序不碰密码，只从浏览器读
  一次 cookie，用 Windows 自带的 DPAPI 加密存本机（换机器 / 换 Windows 账号都解不开）
- 追更：B站 / 喜马拉雅卡片上点「查更新」，只报新增（列表上标 `· ↑ 3 条新`），
  平时一个请求都不发。也可以开「自动追更」：一天只查一次、到点才发，
  有新的按当前设置下，可以顺带写开机启动项（最小化启动）。抖音源直说查不了
  （要滑主页，成本等同重下），不假装
- 本地播放（③ 区「打开播放器」）：下载目录整夹入队，上下首、拖进度、音量、
  循环 / 随机；MP3 / WAV 点开就响，M4A / FLAC 先用内置 ffmpeg 转一份临时 mp3 再播。
  倍速 1× / 1.25× / 1.5× / 1.75× / 2×（MCI 不能变速，换速是 atempo 预转一份），
  续听（同一集从上次停的地方接上），勾「跳过已听」放完自动找没听完的
- 批量转码（③ 区「批量转码」）：手上已有的 M4A / MP4 / FLAC 整夹丢进去，
  选 64K～320K，写在源文件旁边或指定目录，原文件一个都不删
- 导出到手机 / 车机（③ 区「导出到手机」）：序号开头（`001_`）、只挑没听过的、
  响度压到 -16 LUFS、转成 MP3，另附一份 `清单.txt`（UTF-8 BOM + CRLF，
  Excel 直接开）。原文件不动；重名加 `(2)`，不覆盖上一版导的
- 库体检（③ 区「库体检」）：扫 `.part`、0 字节、过小的、重复的、路径过长的，
  只报告不动手；能自动清的只有 `.part` 与 0 字节这两种一定是废的
- 下完顺手存：B站 CC 字幕 → 同名 `.srt`（要登录态，优先中文人工再中文 AI）、
  抖音文案 → 同名 `.txt`、封面 → 同名 `.jpg`。都在下完那一下试一次，
  失败只记一行日志，不影响下载
- 界面中英双语：标题栏右上角点「EN」一键切换，按钮、日志、关于、免责、
  使用说明一起变；账号昵称和磁盘目录名这些属于你的内容原样保留
- 深色 / 浅色两套配色，也在标题栏右上角切，切完不用重启
- 专辑列表每项带「主播 · 集数 · ID」，同名专辑一眼分清；双击某一项能用浏览器
  打开它的网页核对
- 没有菜单栏：所有入口都是按钮，一眼能看到，竖向不占地方

## 它是怎么拿的

**抖音**：用系统自带的 Microsoft Edge 打开网页版，开一个独立的配置目录，
由你自己扫码登录。程序只通过浏览器的调试接口读页面已经有的数据，
不碰签名算法、不破解、不改包。

**喜马拉雅**：只读专辑自己的公开 RSS，也就是
`https://www.ximalaya.com/album/<专辑ID>.xml`。不模拟登录、不带 cookie、
不碰任何付费墙。会员专辑和付费专辑服务端直接返回空，程序连一集都拿不到——
这是接口层面的事实，不是靠程序自己判断。

**B站**：只调 `api.bilibili.com` 的公开接口读视频信息（`x/web-interface/view`）
和取文件地址（`x/player/playurl`），不登录、不带 cookie、不模拟客户端。
音频三档是 B 站自己就存好的三条 AAC 流（30216 / 30232 / 30280），挑一条直接下；
720P 走它自己的 durl 通道，给的就是整段 mp4、自带音轨。两档都不需要 ffmpeg。

登录之后高画质走的是另一条：`x/player/wbi/playurl` 给 DASH，画面（avc / hevc / av1）
与声音（30280 / 30232 / 30216）各一条流，同档位里挑编码最兼容的那条，两条下完用
内置的 ffmpeg 合成一个 mp4（`-c copy`，不重新编码，350 MB 一秒多）。
实测这个接口不校验 wbi 签名；未登录时 DASH 里只有 480P / 360P，所以这条路只在
登录后接，不登录就老实留在 720P —— 摆一个点不出东西的 4K 比不摆更糟。

登录这件事不碰账号密码：开一个专用 Edge 配置目录让你自己扫码，程序只读一次
cookie（`SESSDATA` 等 8 个键），用 DPAPI 加密存成数据目录里的 `B站登录.json`
（默认 `%LOCALAPPDATA%\Heronry`，见下面「数据放哪儿」）。
取地址时优先挑 `upos` 官方镜像：B 站返回的主地址常指向 PCDN 边缘节点，
实测只有 35 KB/s，换成 upos 后 4～8 MB/s。

音频默认不转码：喜马拉雅给的是 M4A（AAC），原样落盘，手机、电脑、剪辑软件、
车机都能直接放。要 MP3 就在「下载格式」里选一档，见下面一节。

## 数据放哪儿

exe 放桌面双击是最常见的用法，所以数据不往 exe 旁边写：

```
%LOCALAPPDATA%\Heronry
```

记录、设置、日志、B 站凭据、第一次转码解出来的 ffmpeg 都在里面；桌面只多一个图标。
exe 放在只读位置时旁边写不进去，也自动回落到这儿，不报错。

想把整份数据带在身边（U 盘 / 换电脑）：在 exe 旁边放一个空文件 `portable.txt`
（或 `便携.txt`），数据就收在 exe 旁边的 `Heronry数据` 文件夹里 —— 一个文件夹，
拷走就全带走了。

老版本升级上来的，以前散在 exe 旁边的文件第一次运行会自动搬进新位置：
下载记录、登录态、已解出来的组件都跟着走，不丢历史、不重下。

## 联网情况

分源说，不含糊：

- **抖音源平时不联网**，不经过任何服务器，不上传任何数据
- **喜马拉雅源要联网**：连 `ximalaya.com` 读专辑的公开 RSS，连 `xmcdn.com`
  取音频文件本身。两处都只读，不带账号、不带标识、不上传任何内容
- **B站源也要联网**：连 `api.bilibili.com` 读视频信息、连 `bilivideo.com`
  取文件本身。两处都只读，不上传任何内容。默认不带账号；登录之后请求会带上
  你自己的 cookie —— 那只是把你自己的观看权限借过来用，仍然只读，
  也不会把 cookie 发到别的地方去
- 三种情况都一样：唯一一次主动去 `api.github.com` 的请求是「检查更新」，
  请求头只带软件名和版本号
- 「查更新」是另一回事：只有你按下时，才往 B站 / 喜马拉雅各发一次请求问
  「内容有没有新集」，不点就一个都不发。「自动追更」开了就是一天一轮、
  到点才发（每个专辑 / 视频一次），关着同样一个都不发。抖音源不查
  （要连浏览器滑主页，成本跟真下一遍差不多），界面上直说

## 跑它需要

- Windows 10 / 11
- Microsoft Edge（Win10 以后系统自带）—— 只有抖音源需要，喜马拉雅和 B站都不用浏览器

## 从源码跑

```bat
python app.py
```

打包成单文件 exe：

```bat
python -m PyInstaller --clean --noconfirm Heronry.spec
```

`vault_seed.json` 可以不放——没有这个文件，程序就当空库启动。

## 转成 MP3（内置 ffmpeg）

`ffmpeg.exe` 一个文件就 100 MB。原样摊进安装包，exe 会变成 113 MB；压着放只有
37 MB，exe 也就 49.6 MB。所以它是 deflate 压着放在 exe 最后的，第一次真转的时候
才解到 `codec\ffmpeg.exe` —— 只解一次，之后离线也能转。

不塞进 PyInstaller 的归档是有原因的：onefile 每次启动都要把归档整个解到临时目录，
挂上 100 MB 的 ffmpeg 就是每次开窗都慢一两秒、每次写 100 MB 临时文件。贴在尾部
则启动一点都不受影响 —— 启动器是从文件尾往前找自己的包头，多挂一截它照样认
（100 MB 真 ffmpeg 实测过），只有真正转码时才去读那 88 字节页脚。

| 文件 | 大小 | 作用 |
| --- | --- | --- |
| `Heronry-2.9.0.exe` | 49.6 MB | 采集、下载、记账、转码、播放，全都在这里 |
| （自动解出的）`codec\ffmpeg.exe` | 100.5 MB | 第一次转码时解出来，不用你下 |

用法是 ② 区那一行「下载格式」：

- `原样保存（不转码）` —— 默认。什么都不做，存原始音轨。
- `MP3 128K / 192K / 320K` —— 每下完一条音频 / 视频，排队转一份 MP3。
  语音播客 128K 就够；音乐 192K 起步，320K 最接近原声。
- 「保留原文件」默认勾着 —— 转完两个都在，取消勾选才删原件。

转码要花时间（40 分钟的音频十几秒），所以不默认开。进度就写在下拉框右边那行：
「转码 42%（3:07 / 7:22）」，排队还有几条也会说。下载历史里也能右键「转成 MP3」，
支持多选。视频只取音轨。

上面这套只转「这次刚下的」。手上早有一堆想一起压小，就点 ③ 区「批量转码」：
「加入文件」/「加入文件夹」（子文件夹也翻），码率 64 / 96 / 128 / 192 / 320，
落在源文件旁边（重名加 `(2)`）或指定目录。**原文件一个都不删** —— 转完自己看。
那一行还有个「响度统一」勾（默认不勾）：挂 `loudnorm=I=-16:TP=-1.5:LRA=11`，
单遍跑一遍就够 —— 两遍更准，但要整首跑两遍，批量不值。

「导出到手机 / 车机」是另一件事：从下载目录挑出来，按 `001_` 序号排好、
只挑没听过的（听过 95% 以上不算）、音量压齐、转成 MP3，落到一个文件夹里，
另附一份 `清单.txt`（序号 / 文件名 / 时长 / 来源）。原文件一个都不动，
重名加 `(2)`，不覆盖上一版导出的东西。

解包按这个顺序找，不翻硬盘：

1. `<exe 目录>\codec\ffmpeg.exe`（codec 下面再套一层 `bin\` 也认）
2. `%LOCALAPPDATA%\Heronry\codec\ffmpeg.exe`（exe 放在只读目录时的退路）
3. `<exe 目录>\ffmpeg.exe`、以及系统 PATH 里的 ffmpeg

状态就写在那一行：`组件已就绪（ffmpeg 9.0.2）` / `内置组件 · 第一次转码时自动就位`。
解不出来（目录只读、被杀毒软件拦了）时点右边「组件」：能看到解到哪儿、重新检测、
或者自己放一份进去。**软件不下任何东西、不上传任何东西** —— 它只把自己身上那份解开。

内置的是 Gyan essentials 静态构建（9.0.2，GPLv3），只作为独立进程被调用，
没有任何代码链进 Heronry。许可全文与组件说明在 `THIRD-PARTY-NOTICES.md`。

## 本地播放（Windows 自带的 MCI）

不引入任何音频库：Windows 自带的 MCI（`winmm.dll`，ctypes 直调）就够 ——
播 / 停 / 拖 / 音量 / 循环都有，exe 一个字节都不加。

| 格式 | 怎么播 |
| --- | --- |
| MP3 / WAV | 直接播，点开就响 |
| M4A / FLAC / AAC / OGG | 先用内置 ffmpeg 转一份临时 mp3（40 分钟播客约 2 秒） |

临时 mp3 落在数据目录的 `_play`，切歌就删、退出就删；上次异常退出留下的，
下次退出时一起清掉。下载文件夹里不会多东西。

**倍速**（1× / 1.25× / 1.5× / 1.75× / 2×）不是「播放器调速率」——MCI 放什么
就是什么。换速是拿内置 ffmpeg 按新速度转一份临时 mp3（`atempo`，单级够用，
五档都在 0.5~2.0 里），再从原来的位置接上：40 分钟的播客转一份十几秒；
切回 1× 不用转，原件本来就能直接放。位置按「内容里的时间」换算，
1.5 倍速下播放器时间轴走得快，但记的仍是内容时间，切回去不会跳。

**续听**记在数据目录的 `播放位置.json`，每条只有三个数：听到第几毫秒、
听完没、当时的倍速。按「文件路径 + 文件大小」认这一集（哈希前 12 位）——
文件在、大小没变就认得出；换了目录、改了名、重新下过（大小变了）就认不出，
当新的一集从头放。宁可从头，也不把位置套到别的节目上。听到 95% 以上算听完，
「只导没听过的」和「跳过已听」都按这个判。记的只是本地数字，不联网。

一个实测踩到的坑记在这儿：**MCI 的设备别名是按线程的** —— 子线程里 `open` 的
设备，主线程调 `status` / `play` 一律回「指定的设备未打开」。所以整条播放通道
收在一条专用线程里排队，界面只读它每 150 ms 刷新的快照（转长音频时进度条也
不会冻住）。

没有十段均衡器，也不打算有：那要靠 Web Audio 或实时 DSP，是网页内核的活
（另一个工具「闲听 XianTuner」干这个）。

## 自检

```bat
Heronry.exe --selfcheck
```

不建窗口，把版本号、联网结果、打包进来的资源、Edge 查找结果、喜马拉雅 RSS 能不能读
写到数据目录的 `_selfcheck.txt`（`HERONRY_SELFCHECK_OUT` 可以指定到别处）。加一个 `codec` 参数会连转码一起验：把内置的
ffmpeg 解出来、报版本、真转一条 MP3。发版前跑一遍，能提前发现「界面能开、点功能就闪退」
这类打包漏模块的问题。

## 版本记录

**2.9.0** · 2026-12-14

- **自动追更**（② 卡右上角）：默认关。开了之后一天只查一次、到点才发
  （每个专辑 / 视频一次），有新的按当前设置下、下过的跳过。可以顺带写
  `HKCU\...\Run` 开机启动项，起来最小化、追更照跑；正在采集 / 下载时不插队，
  当天跳过；同一天开机晚了（已过设定时刻）会补跑一轮
- **播放器：续听 / 倍速 / 跳过已听**：同一集再点开从上次停的地方接上
  （状态行写「接着上次 3:20」）；倍速 1× / 1.25× / 1.5× / 1.75× / 2×，
  换速用 ffmpeg `atempo` 预转一份临时 mp3，位置按内容时间换算；
  勾「跳过已听」放完自动找没听完的，队列里听过的后面带 ✓
- **导出到手机 / 车机**（③ 卡）：`001_` 序号、只导没听过的、-16 LUFS 压齐、
  转 MP3，另附 `清单.txt`（UTF-8 BOM + CRLF，Excel 直接开）。
  原文件一个都不动，重名加 `(2)`
- **响度统一**：转码窗多一个勾（默认不勾），导出窗默认勾上，
  `loudnorm=I=-16:TP=-1.5:LRA=11` 单遍跑 —— 两遍更准但要整首跑两遍
- **B站 CC 字幕 / 抖音文案 / 封面**：下完顺手存成同名 `.srt` / `.txt` / `.jpg`；
  字幕要登录态，优先中文人工再中文 AI；失败只记一行日志，不影响下载
- **抖音单条**：粘一条作品链接（`/video/`、`/note/`）就只下这一条，
  不进账号列表、不跑批量
- **任意播客 RSS**：喜马拉雅那一栏能贴任何公开 feed，先真读一次、
  读得到才入列表（没有 `<channel>` 会当场说），存到 `播客\节目名\`；
  查更新 / 账本 / 转码 / 标签 / 播放全通用
- **库体检**（③ 卡）：扫 `.part`、0 字节、过小的（<12 KB）、重复的、
  路径过长的（>240），只报告不动手；能自动清的只有 `.part` 与 0 字节
- 顺手修的：「追更.json」的日期判断把「从没跑过」（记的是 0）当成「今天跑过」，
  新装的机器永远不触发；换倍速后位置按内容时间换算，不会跳回开头
- 计划里的另外两项：断点续传 2.6 就有（这次没重做）；B站 UP 主整号
  按风控结论不做（签名算对了接口照样 -352）

**2.8.0** · 2026-12-14

- **新增 ③ 区「本地文件 · 转码与播放」**：下载器顺手接上「把已有的压小」
  和「把下好的听一遍」两件事，都不联网，都只碰本地文件
- **批量转码**：整夹 M4A / MP4 / FLAC → MP3，64K / 96K / 128K / 192K / 320K，
  落在源文件旁边（重名不覆盖）或指定目录。跟下载时的转码共用同一套实现，
  原文件一个都不删
- **本地播放**：整夹入队、上下首、拖进度、音量、循环（列表 / 单曲 / 关）、随机。
  MP3 / WAV 直开；M4A 这类先用内置 ffmpeg 转临时 mp3。临时文件在数据目录的
  `_play`，切歌 / 退出即删。没有均衡器（那要网页内核）
- **播放通道收成一条专用线程**：MCI 的设备别名是按线程的，子线程 `open` 的设备
  主线程问就是「未打开」（实测）。不收拢会变成「界面能点、就是没声音」；
  界面改为读快照，转长音频时也不会冻住
- **竖向收紧：运行日志不用最大化也看得见**。窗口高度按屏幕给到 1010（原 950），
  卡片间距、行距、列表行数各收一点，整屏内容 1077 → 976，1080 屏上一次看全；
  更矮的屏照旧按屏幕降高、右侧出滚动条
- 顺带修掉三处布局瑕疵：转码窗「码率」说明被窗口边缘切掉（改单独一行）、
  输出路径太长左边被裁（改掐头留尾，末级文件夹名留着）、深色下音量滑杆
  跟面板同色几乎看不见（换亮一档轨道 + 细边框）

**2.7.1** · 2026-12-14

- **数据不再散在 exe 旁边**：记录、设置、日志、登录态、解出来的 ffmpeg 全收进
  `%LOCALAPPDATA%\Heronry`。exe 放桌面也只是桌面多一个图标 —— 以前第一次运行
  会冒出七八个文件，看着像中招。想便携就在 exe 旁边放 `portable.txt`（或 `便携.txt`），
  数据收在旁边的 `Heronry数据` 文件夹里。老版本升级会自动搬，不丢记录、不重下
- **① 区「内容源」右边加了「登录抖音」**：抖音没登录只放最新约 35 条，登录才往下翻。
  以前只能等点「开始」被拦，现在按钮自己写状态（`登录抖音` / `登录抖音（已记住）` /
  绿色 `抖音已登录`）。放内容源行而不是顶栏：顶栏已有 7 个按钮，多一个会把最左边那个
  压成一条缝
- **「账号库」「作品库」改名「抖音账号库」「抖音作品库」**：它们本来只管抖音，
  跟 B 站 / 喜马拉雅摆一起容易被当全局功能。按钮、窗口标题一起改
- **「下载格式」看得出能点了**：以前关掉 tk 默认指示器之后忘了自己画箭头，
  看着像只读的当前值。现在 `▾` 写进按钮文字，深浅两套配色都清楚
- 实测：30 项引擎回归（目录选择 / 便携 / 回落 / 迁移 / 不覆盖 / 七模块路径）+
  28 项界面回归（中英 × 深浅、按钮三态、`▾`、菜单四项、不出框），
  2.7.0 的 95 + 88 项重跑全过

**2.7.0** · 2026-12-14

- **写入封面与标签**：每下完一条，标题 / 作者 / 专辑 / 集数 / 日期写进文件本身，
  MP3 用 ID3v2.3、M4A 用 MP4 covr，能挂封面的挂上（`-disposition:v:0 attached_pic`）。
  走 `-c copy` 重封装，不重新编码，一条几百毫秒，体积只多出封面那几十 KB；
  mp4 故意不塞封面（有的播放器会当成多出来的一条视频轨）。转成 MP3 之后
  再把封面挂回去一次，否则 MP3 里只剩文字
- **B站登录（可选）+ 1080P / 4K**：借用户自己的 Edge 独立配置窗口扫码，
  程序不碰键盘、不填表单、不知道密码；只从调试接口读一次 cookie（8 个键），
  用 Windows 自带的 DPAPI 加密存成 `B站登录.json`，换机器 / 换 Windows 账号都解不开。
  登录后走 DASH 双流（画面 + 声音），下完用内置 ffmpeg 合流（`-c copy`，
  5.29 MB / 0.16 秒）。实测 `x/player/wbi/playurl` 不校验 wbi 签名，
  未登录时 DASH 只有 480P / 360P，所以高画质只在登录后接
- **收藏夹 / 稍后再看整夹导入**：`favlist?fid=`、`medialist/detail/ml`、
  `list/ml`、`watchlater` 四种链接都认；添加时只存清单，下载时才逐条取地址
  （不然一次加几十条会把界面卡住半分钟）
- **追更（查更新）**：B站 / 喜马拉雅卡片标题右边加了「查更新」，按下才联网，
  只报新增（列表上标 `· ↑ 3 条新`）。水位记在 `追更.json`，只存时间戳与条数；
  只往后推，列表顺序变了、旧集被删了都不会把进度倒回去。抖音源直说查不了
- 画质档位跟着登录态长：未登录只摆 720P / 360P，登录后多出 1080P / 4K。
  选过的档位写进 `settings.json`（`bq_audio` / `bq_video`）；退出登录只把「显示」
  收回 720P，「想要 4K」这件事留着，重新登录自动跳回去
- 实测：95 项引擎回归（标签 m4a / mp3 / mp4 三种容器、DPAPI 加解密与篡改、
  追更水位只进不退、收藏夹四种链接、未登录拦 1080P、双流下载 + 合流 + 临时文件清理、
  缺一段判失败）、86 项双语双主题界面回归（登录胶囊、查更新、标签开关、
  档位随登录态增减、重建界面后状态不丢）；中英词条 654 串 / 732 条，缺 0；
  公开版 49.5 MB，干净 PATH 下自解包并转码通过，`PATH 残留 _MEI：否`

**2.6.0** · 2026-12-14

- 转码器不再单独下载：`ffmpeg.exe` 压着放进 exe 里（37 MB），第一次转码时自动
  解到 `codec\`，只解一次。一个文件 49.5 MB，取代以前「12 MB 主程序 + 37 MB 组件包」
- 原来的「☑ 下载完自动转 + 码率下拉」合成一个「下载格式」下拉：原样保存 /
  MP3 128K / 192K / 320K。转码要花时间，默认仍然是原样，谁要谁自己选
- 进度显示在下拉框右边：「转码 42%（3:07 / 7:22）」，排队数量也会说；第一次
  解组件时显示「正在解出内置组件 45%」
- 老版本设置（`codec: true` + `kbps: 128`）自动搬到 `fmt: "128"`，不用重设
- B 站、喜马拉雅卡片上的格式说明改成「可选转 MP3」，不再写「不转码」
- 实测：46 项引擎回归（页脚定位、压缩解包、校验失败不留残片、取消清理、
  100.5 MB 真解包 0.97 秒、真转一条 MP3）、72 项双语双主题界面回归；公开版 exe
  在没装 ffmpeg 的干净 PATH 下自解包并转码通过，`PATH 残留 _MEI：否`

**2.5.0** · 2026-12-14

- 新增「转成 MP3」：勾「下载完自动转」就自动转，也能在下载历史里挑几条手动转
  （右键或底栏按钮，支持多选）。码率 64K / 128K / 192K / 320K，视频只取音轨
- 转码器做成可选组件：`Heronry-codec-ffmpeg.zip`（37 MB）解压出 `ffmpeg.exe`，
  放进 `codec\` 子目录即可。主程序仍是 12 MB，不装组件一切照旧
- 状态条就在设置里：「组件已就绪（ffmpeg x.y.z）」/「组件未安装」+「获取」；
  没装却勾了自动转，会弹窗说清三步怎么装，不偷偷失败
- 下载历史里转完的那条自动改指 `.mp3`，不会变成「已丢失」；删记录仍然不碰文件
- B 站音频转成 MP3、又把原 M4A 删掉之后，下一批按同名 `.mp3` 认作已下过，
  不会每跑一次重下一份
- 实测：63 项引擎 / 界面 / 设置持久化回归（真 ffmpeg 转码、无音轨报错、
  取消清理半截文件、队列去重、自动转链路、缺组件只提醒一次），
  70 项双语双主题界面回归（中文 / 英文 × 深色 / 浅色，含换主题换语言后设置不丢）
- 顺手把使用说明里两个「十二」的编号理顺了

**2.4.5** · 2026-12-13

- 新增「下载历史」：三个内容源共用一本账，下载成功一条记一条 —— 来源、类型、
  标题、专辑 / 合集、文件路径、大小、原始页面地址，一屏看全
- 按来源 / 类型 / 时间 / 关键词（标题、专辑、文件名、条目编号）筛；
  「按专辑」把磁盘上散着的文件夹收成一棵树，一个合集 / 专辑 / 账号一行，
  父行写「12 条 · 1 个丢失」，点开就是里面每一条
- 双击打开文件、打开所在目录（在资源管理器里直接选中它）、打开原页面、
  复制标题、导出 CSV
- 文件被挪走或删掉的那行标「已丢失」并灰掉 —— 它是「下过什么」的账本，
  不是「磁盘上有什么」的清单，两件事不一样
- 「删除这条记录」「清空历史」只删账，磁盘上的文件一个都不动
- 「扫描补录」把这一版之前下过的按文件名补进来（B站 / 喜马拉雅 / 抖音三种
  命名规则都认），只读，不改动任何文件
- 记录落在数据目录的 `下载历史.json`，明文，能备份、能带走、能直接看
- 实测：新增 37 项记账 / 查询 / 聚合 / 补录 / 并发写 / 坏账本回归、
  25 项界面回归（筛选 4 / 搜索 3 / 专辑视图 4 / 动作与删除 7 / 空账本 2，中英 × 深浅各跑一遍）全过；
  原 2.4.4 的 40 项、B 站 64 项、下载器 14 项等既有回归全过；
  中英词条 615 条 0 缺

**2.4.4** · 2026-12-13

- 输入框加了右键菜单：粘贴 / 复制 / 剪切 / 全选 / 清空。三个内容源的所有输入框都有，
  不用记 Ctrl+V，触控板也能用。粘贴时多行的分享文案会压成一行
- **B 站源下复制链接就自动填进输入框**：在网页或手机上复制一条视频链接，
  切回窗口它自己就出现在添加栏里，下面冒出一条青色提示，点一下才加进列表。
  只填不加是有意的——复制常常只是想存着，自动加进去会越堆越多；
  框里已经有别的内容时不会被覆盖
- **合集 / 多 P 能挑集了**：双击列表条目（或选中点「选集」）弹出分集窗口，
  每一集一个勾，单选、多选都行，还有「全选 / 全不选 / 反选」。
  默认整章全下；挑过之后列表上写「已选 3」，下载时只下这三集。
  选择存在 `B站列表.json` 里，关掉软件再开还在
- 只勾一集也还是算合集，文件照样落在 `B站/<合集名>/` 里，不会散到外面
  （给 `build_jobs` 加了 `subdir` 参数，不再按「条目数 > 1」猜）
- 判据仍是 cid：B 站把分集顺序换了也认得出来；库里那几集真取不到时退回整章下，
  不会下出个空
- 实测：新增 40 项（选集过滤 7 项 / 合集目录 3 项 / 右键与剪贴板 8 项 /
  选集窗勾选与确定 12 项 / 双击分派与提示 2 项等）全过；
  原 B 站 64 项、2.4.1 的 22 项、下载器 14 项、界面 8 项、抖音与日期等既有回归全过；
  中英词条 556 条 0 缺

**2.4.3** · 2026-12-13

- **视频下得慢的真正原因**：B 站给同一个文件好几条镜像，程序以前只是「upos 优先」，
  但 upos 自己也分快慢——实测 `upos-sz-mirrorhw` 只有 0.2～1 MB/s，
  `upos-sz-mirrorhwb` 能到 10 MB/s，两个域名只差一个字母。
  一个 55 分钟的 720P 视频（350 MB）就是这样从 **6 分钟变成 40 秒**
- 开下之前各拉 256 KB 比速度，挑最快的那条；探测看走眼（网络抖一下会误判）时，
  开下 6 秒内还跑不到 300 KB/s 自动换下一条，从断点续，不重头来
- 大文件不再像卡死：进度条按**字节**走，右边跟着「12.3 MB / 351.6 MB · 10.0 MB/s」，
  日志每 10% 留一行。以前一个 350 MB 的文件从头到尾只显示「0 / 1」
- 取到地址时先报本条多大（「· MP4，约 351.6 MB」）
- 说明里补一句：下载节奏那三档管的是「同时下几个文件」，
  单个文件只走一条连接，调它不会更快——快不快取决于镜像，程序自己会挑
- 实测：新增 14 项（本地起三个镜像模拟快/慢/404：最快排第一、404 垫底、
  探测并发、成品与源一致、不在慢镜像上磨、单镜像不跳车、慢于阈值报「太慢」、
  进度多次采样与字节单调、下载器上报字节总量）全过；
  真链路：同一 351.6 MB 视频，续传接上后 10 MB/s，整条估算 **38 秒**
- 原 B 站 64 项、2.4.1 的 22 项、界面 8 项、抖音与日期等既有回归全过

**2.4.2** · 2026-12-13

- 修 2.4.1 里的一个漏：**英文（或任何带大写）标题下过之后还会重下**。
  盘上的文件名统一转小写去比对，内存里的名字还带大写，两边永远对不上；
  中文标题没有大小写，试一两条看不出来。现在两边都按小写比，Windows 本来也不分大小写
- 同名的判断也按小写，英文标题不会因为大小写不同而互相覆盖
- 实测：新增 22 项（含「英文标题大小写不同也认作已下」「英文同名补编号」）全过；
  真链路复验（真连 B 站、真下 2.7 MB 音频）：再跑跳过、切视频照常排出 1 条 `.mp4`

**2.4.1** · 2026-12-13

- 文件名不再强制带编号：默认就是 **「日期_标题」**，后面不再跟那 6 位数字。
  「音质 / 画质」那一行最右边多了两个开关 **带日期 / 带编号**，
  默认只勾日期；两个都取消就是干净的「标题.m4a」
- 不勾编号也不会撞名：同一文件夹里已有同名但不同的视频时，程序自动给新的那条
  补上编号（`标题_866008.m4a`），不覆盖也不漏条
- 修了个真错误：**先下音频、再切「存视频」，会被当成「下过 1 集」直接跳过**。
  两个原因叠在一起——记录键只按「BV 号 + 分 P 号」记，没区分要的是音频还是视频；
  磁盘判重又只看文件名里的 6 位数字，扩展名不同也认不出来。现在两边都带上格式，
  音频与视频各记一条，换格式照常下载
- 顺手：同一个视频在列表里加了两遍，只排一次队
- 2.4.0 时代已经下过、名字还带编号的那些文件：盘上还在就认作已下，
  不为改个名再下一份（认下之后记录里也会补上一条）
- 实测：新增 19 项（默认命名 / 关日期 / 开编号 / 只带编号 / 同名补编号 /
  一批两条同标题 / 同一条加两遍 / 换格式要重下 / 记录在盘上没有→重下 /
  换目录→重下 / 老名字文件认下 / 老 mp4 不顶替音频）全过；
  原 B 站 64 项、界面 8 项、抖音回归全过；中英词条 528 条 0 缺

**2.4.0** · 2026-12-13

- 新增第三个内容源：**B站**。贴链接 / BV 号 / av 号 / b23.tv 短链都认，自动认出
  是**单个**、**多 P** 还是**合集**；合集里每一集按它自己的发布日算，日期范围照旧能用
- **只存音频**（默认）：64K / 132K / 192K 三档任选，存 `.m4a`。这三档不是转出来的——
  B 站自己就存了三条 AAC 流（30216 / 30232 / 30280），挑一条直接下，不重新编码，
  所以不掉音质，也不用往软件里塞 ffmpeg
- **存视频**：720P 走它自己的 durl 通道，给的就是整段 mp4、自带音轨，双击就能播；
  360P 更小。两档都不需要合并。1080P 以上要登录、音视频还分两条流得另用 ffmpeg，
  这一版没做，所以按钮也不摆——不给你一个点了没反应的档位
- 修了个看不见但很难受的问题：B 站返回的主地址常指向 PCDN 边缘节点（`*.mountaintoys.cn`
  这类），对这类工具实测只有 **35 KB/s**；改用它自己的 `upos` 官方镜像后
  **4～8 MB/s**，同一个文件从 54 秒变成 2 秒
- 明确不碰：**UP 主整号批量**（`x/space/wbi/arc/search` 签名算对了照样返 -352 风控，
  免登录过不去）、**1080P 以上**、**番剧影视**、**直播**、**付费与充电专属**。
  付费内容能识别出来直接跳过，日志里写明是哪一条
- 标题改成 **「抖音 · B站 · 喜马拉雅 下载器」**，关于页与免责声明同步写了三家的口径；
  关于页的联网说明按源分开写：B站源连 `api.bilibili.com` 读信息、连 `bilivideo.com` 取文件
- 实测：B 站链路 64 项（认输入 / 短链 / 多 P 与合集展开 / 三档音频 / 两档视频 /
  组装任务 / 日期过滤 / 去重 / 真下载完整性 / 三源界面切换）全过；端到端点「添加」
  →「全部下载」，盘上落出完整 1.16 MB 的 `.m4a`；既有回归（日期 / 喜马拉雅 / 抖音 /
  滚动 / 弹窗 / 选择窗 / 主题 / 关于 / 免责）全过；中英词条 524 条 0 缺失；
  公开版 12.4 MB

**2.3.2** · 2026-12-13

- 修了一个真错误：**喜马拉雅填了日期范围，却把整本专辑全套下来**。两边的日期
  一个按秒、一个按毫秒，比较永远不成立，填了等于没填。现在统一按毫秒比
  （抖音那条一直是对的，它本来就是秒）。同一本 316 集的专辑实测：填 `2026-12`
  → 0 集（它最新只到 2026-08）、填 `2026-08` → 9 集、填 `2026` → 76 集
- 顺手把「为什么一个都没下」讲清楚：日志先打印专辑的实际日期跨度，再打印
  「日期范围外 N 集、下过 M 集」。读不到发布日期的音轨不再默默放行，
  单独数出来告诉你跳过了几集
- **「搜名称」不再打开浏览器**：直接在程序里查，弹出候选窗让你挑，
  标 ✓ / ✗ 告诉你哪个能下。实测「软件那些事」→ 直接命中 550 集；
  「红楼梦」→ 4 条不同版本，集数和 ID 都列出来。以前那个「打开站内搜索页」
  的做法会撞 404（路径已变）和点选验证码，去掉了
- 只读公开接口这条没变：搜名字和取音频都走公开地址，不登录、不带 cookie

**2.3.1** · 2026-12-13

- 窗口标题从「短视频 · 音频备份」改成 **「抖音 · 喜马拉雅 下载器」**：打开就知道
  能干什么。平台名只是说明能处理哪家的内容，不是官方出品（关于与免责里写明了）
- 日期不用只靠手打了：输入框旁边的 ▾ 弹出 **年 / 月 / 日 / 时 / 分** 五档下拉，
  每档都能选「不限」，另有「今天」「不限」两个快按钮，底部一行实时预览
- 手打也照旧能用，而且现在认这几种写法：`2026`（整年）、`2026-12`（整月）、
  `2026-12-13`（整天）、`2026-12-13 17:05`（到分钟）。斜杠、点号、中文年月日都行
- 日期写错了会弹提示，以前会被悄悄当成「不限」把全部内容下一遍
- 喜马拉雅新增 **「搜名称」**（2.3.2 起改为程序内直接出候选，见上）
- 专辑列表每项带上 **「主播 · 集数 · ID」**，同名专辑一眼分得清；
  **双击**某一项会用浏览器打开它的网页，封面、简介、目录都能核对
- 免责声明新增两条：**「非官方工具」**（放在最前面：由个人开发，与抖音、
  喜马拉雅及其运营方没有隶属、合作或授权关系；名字里的平台名只说明能处理
  哪家的内容，不带官方色彩，也没有得到平台的认可或推荐）、**「不提供内容」**
  （不提供、不托管、不分发任何音视频）。「不碰平台」按内容源分别写准
- 「关于」窗顶部补了一行同样的非官方说明
- **「关于」「免责」两个窗以前在小屏上会超出屏幕**：英文版关于窗自然高度 894，
  1366×768 或 1080 屏 150% 缩放时底部的「关闭」点不到。现在按内容定高、
  按屏幕夹紧，放不下时右侧出滚动条
- 实测：日期解析 45 项、喜马拉雅 16 项、搜索候选窗 15 项、抖音回归 38 项、窗口高度 10 项、
  小屏（1440 / 900 / 760 / 720 四种屏高）16 项，共 125 项全过；中英词条
  411 条 0 缺失；公开版 12.1 MB，解开后 341 个账号特征串 0 命中，种子 `[]`

**2.3.0** · 2026-12-13

- 新增第二个内容源：**喜马拉雅播客音频**。卡片顶部两个按钮切换，切完界面整体重画，
  填好的日期、选好的目录、跑出来的日志都留在原地
- 只下免费播客：读的是专辑自己的公开 RSS（`album/<ID>.xml`）。会员 / 付费专辑
  服务端返回 204 空内容，程序当场报「该专辑没有公开 Feed」，不会去猜、去绕
- 音频原样存成 `.m4a`，不转码。同一个 6:19 的样本实测：原样 3.07 MB、
  15 kHz 以上能量 −65.2 dB；转 64k MP3 后体积 3.04 MB，但那段能量掉到 −74.9 dB。
  省下 1% 的体积，丢掉 9.7 dB 的高频——不值
- 修掉一个容器陷阱：m4a 和 mp4 的文件头都是 `ftyp`，以前按文件头认扩展名会把
  `.m4a` 改成 `.mp4`，播放器当视频打开。现在 m4a/m4v/mov 不参与重命名
- 专辑可以一次贴多个（链接、分享文案、纯数字都认），也可以从文本导入 / 导出清单
- 去掉窗口顶部那行菜单（文件 / 显示 / 帮助）：里面每一项在标题栏开关和工具条
  按钮上都已经有了，「退出」补到工具条最右。竖向省一行，列表和日志更高
- 顶栏联网提示按源切换：抖音说「本地运行」，喜马拉雅说「联网读公开 RSS」
- 窗口高度按屏幕可用高度算：1366×768 的笔记本、或者 1080 屏开 125% / 150% 缩放，
  都能完整放下（原来的硬下限会把窗口撑出屏幕）；实在太矮就在右侧出滚动条，
  而不是把日志区挤成一条缝
- 「下过没有」仍以磁盘文件为准：记录里有、目录里没有，就重新下一份
- 抖音那条链路一行没动，2.2.2 的采集与去重逻辑照旧
- 实测：真专辑 316 集能读全，单集 2.37 MB / 0.3 秒落盘，后缀正确为 `.m4a`；
  抖音侧 34 项回归 + 喜马拉雅侧 16 项断言全过；公开版 12.0 MB，
  解开后 341 个账号特征串 0 命中，种子 `[]`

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
- 选择记在数据目录的 `settings.json`（两行：`theme` 与 `lang`），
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

A Windows desktop tool that archives public posts from Douyin profiles, public
Bilibili videos (or just their audio) and audio from free Ximalaya podcast albums,
filtered by date range, into local folders.

Three sources, switched by the buttons at the top of the window:

- **Douyin · video / photo posts** — opens Douyin's web version in a dedicated
  Microsoft Edge profile and lets you sign in yourself; it reads what the page
  has already loaded instead of reverse-engineering any signing algorithm
- **Ximalaya · podcast audio** — reads only each album's own public RSS
  (`https://www.ximalaya.com/album/<album-id>.xml`), with no login, no cookie and
  no paywall. Member and paid albums return nothing from the server, so there is
  nothing to reach in the first place
- **Any public podcast feed** — the Ximalaya box also takes any podcast RSS.
  It is really fetched once before being added (a web page answers with
  "not a podcast feed: no `<channel>`" and is not added), and files go to
  `播客\<show>\`. Check for updates, the ledger, transcoding, tags and the
  player all work the same way
- **Bilibili · video / audio** — paste a video link, a BV id, an av id or a
  b23.tv short link and it works out whether that is a single video, a
  multi-part upload or a whole collection. Favourites and Watch Later links
  import as a whole list. Keep the sound only as M4A (64K / 132K / 192K) or
  keep the picture: 720P / 360P as a single mp4 with its audio track, and
  after an optional sign-in 1080P / 4K as DASH video + audio merged locally
  with `-c copy`. Collections download in full by default; double-click one in
  the list to tick only the episodes you want. Paid or membership-only items
  are skipped
- Right-click any input box for Paste / Copy / Cut / Select all / Clear.
  With the Bilibili source a link copied on the web fills the box by itself;
  click the hint bar to actually add it
- Audio is saved exactly as served: M4A (AAC), no transcoding
- **Tags and covers written into the file** — title, artist, album, track and
  date go into the file itself (ID3v2.3 for MP3, MP4 `covr` for M4A), with the
  cover art attached where the container allows it. Re-muxed with `-c copy`,
  never re-encoded, a few hundred milliseconds per file
- **Optional Bilibili sign-in** — a dedicated Edge profile opens, you scan the
  code yourself, and the app reads one set of cookies through the debugging
  protocol and encrypts them with Windows DPAPI (`B站登录.json`). No password
  ever reaches the app; another machine or another Windows account cannot
  decrypt that file
- **Update check per item** — `Check for updates` on a Bilibili / Ximalaya card
  asks whether that album or collection has anything new, marks it inline
  (`· up 3 new`) and sends nothing unless you press it. The Douyin source says
  plainly that it cannot check (that would mean scrolling the profile again)
- **Auto-follow** (optional, off by default) — one round a day at a time you set:
  one request per album / video, nothing in between, and nothing at all while it
  is off. It can also write a `HKCU\...\Run` entry so the app starts minimised at
  login and follows anyway. If the machine boots later the same day, the missed
  round runs then; it never cuts in while a download is running
- **Player: resume / speed / skip heard** — reopening an episode continues where
  it stopped (`接着上次 3:20`). Speed 1× / 1.25× / 1.5× / 1.75× / 2× is done by
  pre-rendering a temporary mp3 with ffmpeg `atempo` (MCI cannot change rate),
  and the position is converted through content time so it never jumps.
  Tick *Skip heard* and it walks on to the next unheard episode; heard items in
  the queue carry a ✓. Positions live in `播放位置.json`, keyed by path + size
  (a renamed or re-downloaded file starts over — on purpose)
- **Export to phone / car head unit** — `001_` numbering, only unheard, loudness
  levelled to -16 LUFS, converted to MP3, plus a `清单.txt`
  (index / name / duration / source). Originals are never touched; an existing
  name gets `(2)` instead of being overwritten
- **Library check-up** — reports half-finished `.part`, 0-byte shells, files
  under 12 KB, duplicates and over-long paths. Report only; the only two things
  it will delete are `.part` and 0-byte files, which cannot be anything else
- **Saved alongside** — Bilibili CC subtitles as a same-name `.srt` (needs the
  optional sign-in; human Chinese first, then AI Chinese), Douyin captions as
  `.txt`, cover art as `.jpg`. Each is tried once after a download and a failure
  only writes one log line
- **Single Douyin post** — paste one post link (`/video/` or `/note/`) and only
  that post is fetched; it never enters the account list
- **Loudness levelling** — `loudnorm=I=-16:TP=-1.5:LRA=11`, single pass, in both
  Batch convert (off by default) and Export (on by default)
- **Download history** — one ledger for all three sources: every finished
  download is recorded with its source, title, album, path, size and page
  address. Filter by source / kind / time / keyword, or switch to *By album*
  to fold the folders on disk into a tree. Rows whose file has been moved or
  deleted are greyed out and marked *Missing* — the record stays.
  *Scan & backfill* adds whatever was downloaded before this version, read
  from file names only

The interface is bilingual (Chinese / English) and comes in a dark or a light
palette — both switched from the two buttons at the top right corner, without
restarting, and both remembered in `settings.json` next to the exe. There is no
menu bar: every entry point is a visible button.

**Network:** the Douyin source runs entirely offline. The Bilibili source goes
online — it reads video info from `api.bilibili.com` and fetches the file from
`bilivideo.com`, read-only, with nothing uploaded. No account is used unless you
sign in; once you do, the requests carry your own cookies, which only lends the
app your own viewing permissions and is never sent anywhere else.
The Ximalaya source does go online — it reads the album RSS from `ximalaya.com`
and fetches the audio from `xmcdn.com`, both read-only, carrying no account and nothing of yours. In every
case the only request to `api.github.com` is *Check for updates*, carrying the
app name and version only. *Check for updates* on an album or video is a separate
thing: it asks whether there is anything new, only when you press it. Auto-follow,
when enabled, sends that same round once a day at the time you set; when it is
off, nothing is sent at all.

Requires Windows 10/11; Microsoft Edge is needed for the Douyin source only.
Build with `python -m PyInstaller --clean --noconfirm Heronry.spec`.

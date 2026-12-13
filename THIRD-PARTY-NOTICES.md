# 第三方组件说明

本程序只有一份第三方程序，就是 ffmpeg。它**压着放在 exe 里**，第一次转码时解到
`codec\ffmpeg.exe`，之后以**独立进程**被调用 —— 没有编译进 Heronry，也没有链接
任何 ffmpeg 代码，两者之间只有一条命令行。

## ffmpeg

- 版本：9.0.2（Gyan.dev essentials 静态构建）
- 许可：GNU General Public License v3（GPLv3）
- 下载来源：https://www.gyan.dev/ffmpeg/builds/
- 源码：https://ffmpeg.org/download.html
- 许可全文：https://www.gnu.org/licenses/gpl-3.0.txt

调用方式只有下面这一条，参数由用户在界面上选（码率），没有别的交互：

```bat
ffmpeg -hide_banner -nostdin -y -i <源文件> -vn -map 0:a:0 ^
       -c:a libmp3lame -b:a <码率>k -id3v2_version 3 -map_metadata 0 -f mp3 <输出>.part
```

`-vn` = 视频文件只要声音；`-map 0:a:0` = 明确要第一条音轨，没有音轨就报错，
不静默产出空文件；`-map_metadata 0` = 标题、作者这些标签一起带过去。

GPLv3 要求分发者提供对应源码。ffmpeg 的源码在上面的链接里，能直接下；
本程序没有修改 ffmpeg 的任何一行代码。如果需要一个固定版本的源码包，
开个 issue，我把构建这份二进制用的那份源码打给你。

## 其它

- Python 3.12 运行时、Tkinter、以及 PyInstaller 打包器：Python Software Foundation
  许可与各自的许可，只作为运行时 / 打包工具使用。
- 界面字体用的是系统自带的「Microsoft YaHei UI」，没有随程序分发字体文件。

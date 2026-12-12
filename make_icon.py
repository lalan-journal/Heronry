# -*- coding: utf-8 -*-
"""生成 Heronry 图标：深底圆角方块 + 一只站着的鹭 + 一条水面。

用 Pillow 在 1024 的画布上画，再缩小到各尺寸，边缘才干净。
    python make_icon.py
"""
import os

from PIL import Image, ImageDraw

OUT = os.path.dirname(os.path.abspath(__file__))
S = 1024                      # 大画布
SS = 4                        # 超采样倍率

BG = (22, 24, 35, 255)        # #161823，跟界面同色
BIRD = (238, 242, 246, 255)   # 近乎纯白，别用死白
WATER = (37, 244, 238, 255)   # #25f4ee


def bez(p0, p1, p2, p3, n=48):
    """三次贝塞尔采样，用来画 S 形的脖子"""
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        x = u * u * u * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t * t * t * p3[0]
        y = u * u * u * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t * t * t * p3[1]
        pts.append((x, y))
    return pts


def render(px):
    """px = 超采样画布边长"""
    k = px / float(S)

    def sc(p):
        return (p[0] * k, p[1] * k)

    def w(v):
        return max(1, int(round(v * k)))

    img = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # 底板：圆角方块
    m = 8 * k
    d.rounded_rectangle((m, m, px - m, px - m), radius=230 * k, fill=BG)

    # ---- 腿（先画，压在身体下面） ----
    for x0, x1 in ((505, 470), (558, 590)):
        d.line([sc((x0, 640)), sc((x1, 880))], fill=BIRD, width=w(20), joint="curve")
        d.line([sc((x1 - 26, 884)), sc((x1 + 26, 884))], fill=BIRD, width=w(16))

    # ---- 身体：椭圆；尾羽往后拉一个尖 ----
    d.ellipse([190 * k, 450 * k, 700 * k, 690 * k], fill=BIRD)
    d.polygon([sc((232, 516)), sc((112, 508)), sc((202, 598))], fill=BIRD)

    # ---- 脖子：S 形，从身体前上方弯到头部 ----
    neck = bez((615, 500), (700, 430), (560, 330), (610, 262))
    d.line([sc(p) for p in neck], fill=BIRD, width=w(52), joint="curve")

    # ---- 头 + 喙 ----
    d.ellipse([566 * k, 206 * k, 674 * k, 314 * k], fill=BIRD)
    d.polygon([sc((650, 236)), sc((832, 266)), sc((650, 296))], fill=BIRD)

    # ---- 水面 ----
    d.rounded_rectangle([150 * k, 900 * k, 874 * k, 928 * k],
                        radius=14 * k, fill=WATER)
    for x0, x1, y in ((210, 330, 960), (700, 820, 960)):
        d.rounded_rectangle([x0 * k, y * k, x1 * k, (y + 12) * k],
                            radius=6 * k, fill=WATER)

    return img


big = render(S * SS).resize((S, S), Image.LANCZOS)
big.save(os.path.join(OUT, "icon_master.png"))

icons = os.path.join(OUT, "icons")
os.makedirs(icons, exist_ok=True)

sizes = [16, 32, 48, 64, 128, 256]
imgs = []
for s in sizes:
    im = big.resize((s, s), Image.LANCZOS)
    imgs.append((s, im))
    if s in (16, 48, 128):
        im.save(os.path.join(icons, "icon%d.png" % s))

big.save(os.path.join(OUT, "app.ico"), format="ICO",
         sizes=[(s, s) for s in sizes])

print("已生成 app.ico / icon_master.png / icons/*.png")
for s, im in imgs:
    print("  %3d px" % s, im.size)

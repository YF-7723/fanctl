#!/usr/bin/env python3
"""生成 B 站专栏封面：docs/bilibili/封面.png"""
import os
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1600, 1000
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_BOLD = "/System/Library/Fonts/Hiragino Sans GB.ttc"
FONT_REG = "/System/Library/Fonts/STHeiti Medium.ttc"

BG1, BG2 = (251, 246, 239), (240, 227, 210)
INK, SUB, ACCENT = (44, 38, 32), (138, 124, 107), (222, 111, 43)


def gradient(size):
    g = Image.new("RGB", (1, size[1]))
    for y in range(size[1]):
        t = y / (size[1] - 1)
        g.putpixel((0, y), tuple(int(BG1[i] + (BG2[i] - BG1[i]) * t) for i in range(3)))
    return g.resize(size)


def rounded(im, radius):
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, im.size[0] - 1, im.size[1] - 1],
                                           radius=radius, fill=255)
    out = im.convert("RGBA")
    out.putalpha(mask)
    return out


def font(path, size, index=0):
    return ImageFont.truetype(path, size, index=index)


def main():
    canvas = gradient((W, H)).convert("RGBA")

    # 右上角柔光
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([W * 0.45, -H * 0.4, W * 1.3, H * 0.9],
                                 fill=(255, 200, 150, 60))
    canvas = Image.alpha_composite(canvas, glow.filter(ImageFilter.GaussianBlur(90)))

    # 右侧截图 + 阴影
    shot = Image.open(os.path.join(BASE, "docs/curve.png")).convert("RGBA")
    sw = 820
    sh = round(shot.height * sw / shot.width)
    shot = shot.resize((sw, sh), Image.LANCZOS)
    shot = rounded(shot, 26)

    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sx, sy = 690, (H - sh) // 2 + 10
    ImageDraw.Draw(shadow).rounded_rectangle(
        [sx - 6, sy + 18, sx + sw + 6, sy + sh + 26], radius=34, fill=(140, 90, 50, 70))
    canvas = Image.alpha_composite(canvas, shadow.filter(ImageFilter.GaussianBlur(26)))
    canvas.alpha_composite(shot, (sx, sy))

    # 左侧图标
    icon = Image.open(os.path.join(BASE, "docs/icon.png")).convert("RGBA")
    icon = icon.resize((180, 180), Image.LANCZOS)
    canvas.alpha_composite(icon, (100, 120))

    d = ImageDraw.Draw(canvas)
    d.text((100, 360), "自己画风扇曲线", font=font(FONT_BOLD, 76), fill=INK)
    d.text((100, 492), "FanCtl · macOS 风扇控制", font=font(FONT_REG, 40), fill=SUB)

    # 三个小标签
    x, y = 100, 596
    for text in ["自动 / 手动 / 曲线", "菜单栏常驻", "开源免费"]:
        f = font(FONT_REG, 24)
        tw = d.textlength(text, font=f)
        d.rounded_rectangle([x, y, x + tw + 34, y + 52], radius=26,
                            fill=(255, 255, 255, 190), outline=(222, 111, 43, 90), width=1)
        d.text((x + 17, y + 11), text, font=f, fill=ACCENT)
        x += tw + 34 + 14

    out = os.path.join(BASE, "docs/bilibili")
    os.makedirs(out, exist_ok=True)
    canvas.convert("RGB").save(os.path.join(out, "封面.png"))
    print("cover ok")


if __name__ == "__main__":
    main()

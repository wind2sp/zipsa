"""Microsoft Store 표시용 이미지 (네 언어 공통, 글자는 'Zipsa' 이름뿐이거나 없음).

python packaging/msix/store_listing/make_store_art.py
→ store_listing/art/poster_2x3_1440x2160.png      (2:3 포스터 아트, 이름 포함)
   store_listing/art/box_1x1_2160x2160.png         (1:1 박스 아트, 이름 포함)
   store_listing/art/superhero_16x9_3840x2160.png  (16:9 수퍼히어로 아트, 글자 없음)

Microsoft 지침: 아래쪽 1/3에는 글자·중요한 그림을 두지 않는다(Store가 그라데이션·글자를 겹침).
수퍼히어로 아트는 제품 이름을 포함한 어떤 글자도, 앱 화면도 넣지 않는다. 중요한 것은 가운데.

디자인: 앱 화면과 같은 종이색 바탕(theme.PAPER)과 먹색 글자. 초록은 아이콘에만 둔다. 그라데이션·빛번짐 없이 평면.
아이콘 뒤로 아이콘의 지퍼를 옮겨 온 가는 이빨 줄 하나가 가로지르고(종이색의 2~3단 명도), 아이콘에는 짧은 평면 그늘만 준다.
"""
from __future__ import annotations

import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
OUT = os.path.join(HERE, "art")
ICON = os.path.join(ROOT, "assets", "app_1024.png")
FONT_B = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "segoeuib.ttf")

PAPER = (250, 248, 242)        # #FAF8F2 바탕 (theme.PAPER)
SUNK = (240, 237, 228)         # 한 단 어둡게: 아래 띠 (theme.SUNK 근처)
TAPE = (226, 222, 211)         # 지퍼 테이프 (theme.LINE 근처)
TEETH = (204, 199, 186)        # 지퍼 이빨 (theme.LINE_STRONG 근처)
SHADE = (31, 36, 33)           # #1F2421 그늘·글자 (theme.INK)


def base(w, h, band_from):
    """위는 종이색, 아래(band_from 비율부터)는 한 단 어두운 평면 띠."""
    img = Image.new("RGBA", (w, h), PAPER + (255,))
    ImageDraw.Draw(img).rectangle([0, int(h * band_from), w, h], fill=SUNK + (255,))
    return img


def zipper_line(img, y, scale):
    """화면을 가로지르는 지퍼 한 줄: 어두운 테이프 위에 번갈아 맞물린 이빨."""
    w = img.width
    d = ImageDraw.Draw(img)
    tape = int(46 * scale)
    d.rectangle([0, y - tape // 2, w, y + tape // 2], fill=TAPE + (255,))
    tw, th, gap = int(30 * scale), int(22 * scale), int(30 * scale)
    x, up = -tw, True
    while x < w + tw:
        y0 = y - th if up else y
        d.rounded_rectangle([x, y0, x + tw, y0 + th], radius=max(2, int(5 * scale)), fill=TEETH + (255,))
        x += gap
        up = not up


def icon_with_shadow(img, size, cx, cy):
    ic = Image.open(ICON).convert("RGBA").resize((size, size), Image.LANCZOS)
    a = ic.split()[3].point(lambda v: int(v * 0.22))
    sh = Image.new("RGBA", ic.size, SHADE + (255,))
    sh.putalpha(a)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    layer.alpha_composite(sh, (int(cx - size / 2), int(cy - size / 2 + size * 0.035)))
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(size * 0.012)))   # 짧고 또렷한 평면 그늘
    img.alpha_composite(ic, (int(cx - size / 2), int(cy - size / 2)))


def wordmark(img, text, cx, top, size):
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(FONT_B, size)
    w = d.textlength(text, font=f)
    d.text((cx - w / 2, top), text, font=f, fill=SHADE)


def poster():                       # 2:3, 1440×2160 — 아이콘·이름은 위쪽 2/3 안
    W, H = 1440, 2160
    img = base(W, H, 0.67)
    cx, cy = W // 2, int(H * 0.29)
    zipper_line(img, cy + 40, 1.0)
    icon_with_shadow(img, 640, cx, cy)
    wordmark(img, "Zipsa", cx, cy + 400, 180)
    return img


def box():                          # 1:1, 2160×2160 — 아이콘·이름은 위쪽 2/3 안
    W = H = 2160
    img = base(W, H, 0.67)
    cx, cy = W // 2, int(H * 0.31)
    zipper_line(img, cy + 50, 1.3)
    icon_with_shadow(img, 760, cx, cy)
    wordmark(img, "Zipsa", cx, cy + 470, 200)
    return img


def superhero():                    # 16:9, 3840×2160 — 글자·앱 화면 없음, 중요한 것은 가운데
    W, H = 3840, 2160
    img = base(W, H, 0.70)
    cx, cy = W // 2, int(H * 0.40)
    zipper_line(img, cy + 60, 1.8)
    icon_with_shadow(img, 920, cx, cy)
    return img


def main():
    os.makedirs(OUT, exist_ok=True)
    for name, fn in (("poster_2x3_1440x2160.png", poster), ("box_1x1_2160x2160.png", box),
                     ("superhero_16x9_3840x2160.png", superhero)):
        im = fn().convert("RGB")
        path = os.path.join(OUT, name)
        im.save(path, optimize=True)
        print(name, im.size, f"{os.path.getsize(path) / 1e6:.1f}MB")


if __name__ == "__main__":
    main()

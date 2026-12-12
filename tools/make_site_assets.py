"""홈페이지 그림 만들기 — 앱 아이콘(assets/app_1024.png)과 화면 캡처(tools/screens.py 결과)로 website/ 아래 그림을 채운다.

    python tools/screens.py ko <캡처 폴더>   (en·ja·zh도)
    python tools/make_site_assets.py <캡처 폴더>

만드는 것: favicon.ico · favicon-32.png · apple-touch-icon.png · assets/img/icon-64·256.png ·
assets/img/og-image.png(1200×630) · assets/img/{archive,safety,compress}[-en|-ja|-zh].png
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "website"
IMG = WEB / "assets" / "img"
PAPER, INK, MUTED, ACCENT, LINE = (250, 248, 242), (31, 36, 33), (108, 113, 109), (47, 107, 79), (226, 224, 216)


def icon(size: int) -> Image.Image:
    ico = ROOT / "assets" / "app.ico"
    if size <= 48:                       # 작은 크기는 단순한 그림이 든 ico에서 꺼낸다
        im = Image.open(ico)
        best = max((s for s in im.info.get("sizes", []) if s[0] >= size), default=None, key=lambda s: -s[0])
        if best:
            im.size = best
            return im.convert("RGBA").resize((size, size), Image.LANCZOS)
    return Image.open(ROOT / "assets" / "app_1024.png").convert("RGBA").resize((size, size), Image.LANCZOS)


def font(size: int, bold=False):
    for n in (("malgunbd.ttf" if bold else "malgun.ttf"), "segoeui.ttf"):
        try:
            return ImageFont.truetype(n, size)
        except OSError:
            pass
    return ImageFont.load_default()


def og_image(archive_ko: Path | None):
    W, H = 1200, 630
    im = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(im)
    ic = icon(128)
    im.paste(ic, (80, 96), ic)
    d.text((80, 260), "집사 Zipsa", font=font(64, True), fill=INK)
    d.text((80, 350), "광고 없는 무료 압축 프로그램", font=font(34), fill=INK)
    d.text((80, 410), "ZIP · 7Z · RAR 한 프로그램으로", font=font(24), fill=MUTED)
    d.text((80, 446), "풀기 전 안심 검사 · 보낼 곳에 맞춰 나누기", font=font(24), fill=MUTED)
    d.line((80, 520, 520, 520), fill=LINE, width=2)
    d.text((80, 540), "Windows 10 · 11 · 오픈소스(GPL-3.0)", font=font(22), fill=MUTED)
    if archive_ko and archive_ko.is_file():
        shot = Image.open(archive_ko).convert("RGB")
        w = 600
        shot = shot.resize((w, int(shot.height * w / shot.width)), Image.LANCZOS)
        x, y = 560, 90
        d.rectangle((x - 1, y - 1, x + shot.width, y + shot.height), outline=LINE)
        im.paste(shot.crop((0, 0, shot.width, min(shot.height, H - y))), (x, y))
    im.save(IMG / "og-image.png", optimize=True)


def main():
    shots = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    IMG.mkdir(parents=True, exist_ok=True)
    icon(32).save(WEB / "favicon-32.png")
    icon(180).save(WEB / "apple-touch-icon.png")
    icon(64).save(IMG / "icon-64.png")
    icon(256).save(IMG / "icon-256.png")
    Image.open(ROOT / "assets" / "app.ico").save(WEB / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
    if shots:
        for name in ("archive", "safety", "compress"):
            for lang in ("ko", "en", "ja", "zh"):
                src = shots / f"{name}-{lang}.png"
                if src.is_file():
                    dst = IMG / (f"{name}.png" if lang == "ko" else f"{name}-{lang}.png")
                    Image.open(src).save(dst, optimize=True)
    og_image(shots / "archive-ko.png" if shots else None)
    print("ok", sorted(p.name for p in IMG.iterdir()))


if __name__ == "__main__":
    main()

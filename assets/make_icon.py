"""집사(Zipsa) 아이콘 만들기:  python assets/make_icon.py

상징: 지퍼가 달린 꾸러미(압축 파일) — 집사 녹색 바탕, 종이색 꾸러미, 가운데 지퍼와 손잡이.
위쪽에서 벌어진 지퍼가 집사의 연미복 깃처럼 보이게 했다(이름 "집사"와 연결).
1024px로 그려 줄이고, 40px 이하는 지퍼 이빨을 빼고 굵은 선과 손잡이만 남긴 단순한 그림을 쓴다.
결과: app.ico(16~256px), app.png(256), app_small.png(32), app_1024.png, icon_preview.png(밝은·어두운 바탕 미리보기)
"""
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
GREEN = (47, 107, 79, 255)        # #2F6B4F
GREEN_DARK = (31, 74, 54, 255)
PAPER = (246, 243, 234, 255)      # #F6F3EA
INK = (31, 36, 33, 255)           # #1F2421
BRASS = (201, 162, 77, 255)       # 지퍼 손잡이
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def draw(size: int, simple: bool) -> Image.Image:
    S = 1024
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pad = 40 if not simple else 24
    d.rounded_rectangle([pad, pad, S - pad, S - pad], radius=210 if not simple else 190, fill=GREEN)
    # 꾸러미
    bx0, by0, bx1, by1 = (232, 300, 792, 812) if not simple else (200, 270, 824, 846)
    d.rounded_rectangle([bx0, by0 + 18, bx1, by1 + 18], radius=70, fill=GREEN_DARK)       # 아래 그림자 한 겹
    d.rounded_rectangle([bx0, by0, bx1, by1], radius=70, fill=PAPER)
    cx = S // 2
    if simple:
        d.rectangle([cx - 46, by0, cx + 46, by1], fill=INK)
        # 손잡이
        d.rounded_rectangle([cx - 84, by0 - 120, cx + 84, by0 + 150], radius=56, fill=BRASS)
        d.rounded_rectangle([cx - 30, by0 - 60, cx + 30, by0 + 20], radius=22, fill=GREEN_DARK)
    else:
        # 지퍼 이빨
        d.rectangle([cx - 14, by0, cx + 14, by1], fill=INK)
        tooth_h, gap = 24, 14
        y = by0 + 150
        left = True
        while y + tooth_h < by1 - 20:
            if left:
                d.rounded_rectangle([cx - 62, y, cx + 6, y + tooth_h], radius=8, fill=INK)
            else:
                d.rounded_rectangle([cx - 6, y, cx + 62, y + tooth_h], radius=8, fill=INK)
            left = not left
            y += tooth_h + gap
        # 열린 위쪽: 이빨이 양쪽으로 벌어짐
        d.polygon([(cx - 14, by0), (cx - 92, by0), (cx - 14, by0 + 150)], fill=INK)
        d.polygon([(cx + 14, by0), (cx + 92, by0), (cx + 14, by0 + 150)], fill=INK)
        # 손잡이(슬라이더 + 당김 고리)
        d.rounded_rectangle([cx - 70, by0 + 110, cx + 70, by0 + 210], radius=30, fill=BRASS)
        d.rounded_rectangle([cx - 40, by0 + 190, cx + 40, by0 + 330], radius=36, fill=BRASS)
        d.rounded_rectangle([cx - 15, by0 + 236, cx + 15, by0 + 296], radius=14, fill=PAPER)
        # 꾸러미 묶음 끈(가로 가는 선)
        d.rectangle([bx0, by0 + 70, cx - 100, by0 + 84], fill=(222, 216, 199, 255))
        d.rectangle([cx + 100, by0 + 70, bx1, by0 + 84], fill=(222, 216, 199, 255))
    return im.resize((size, size), Image.LANCZOS)


def main():
    frames = {s: draw(s, simple=s <= 40) for s in SIZES}
    big = draw(1024, simple=False)
    frames[256].save(HERE / "app.png")
    frames[32].save(HERE / "app_small.png")
    big.save(HERE / "app_1024.png")
    frames[256].save(HERE / "app.ico", format="ICO", sizes=[(s, s) for s in SIZES],
                     append_images=[frames[s] for s in SIZES if s != 256])
    # 미리보기: 모든 크기를 밝은·어두운 바탕에
    w = sum(SIZES) + 24 * (len(SIZES) + 1)
    prev = Image.new("RGBA", (w, 2 * (256 + 48)), (250, 248, 242, 255))
    ImageDraw.Draw(prev).rectangle([0, 256 + 48, w, 2 * (256 + 48)], fill=(32, 34, 33, 255))
    for row in range(2):
        x = 24
        for s in SIZES:
            prev.alpha_composite(frames[s], (x, row * (256 + 48) + 24 + (256 - s)))
            x += s + 24
    prev.convert("RGB").save(HERE / "icon_preview.png")
    print("icons written")


if __name__ == "__main__":
    main()

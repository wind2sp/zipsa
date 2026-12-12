"""집사(Zipsa) 아이콘 만들기:  python assets/make_icon.py

상징 두 개: 압축 꾸러미(하는 일)와 나비넥타이(집사). 나비넥타이 매듭이 지퍼 손잡이를 겸한다.
색 세 가지: 집사 녹색 바탕 · 종이색 꾸러미 · 먹색 지퍼와 나비넥타이. 그림자·그라데이션·놋쇠색 없음.
48px 이상은 뚜껑 이음선과 맞물린 지퍼 이빨까지, 40px 이하는 이빨 대신 굵은 막대 하나와 더 큰 나비넥타이.
16·20px은 단순한 그림을 256px로 그려 줄인 뒤 살짝 선명하게 한다.
결과: app.ico(16~256px), app.png(256), app_small.png(32), app_1024.png, icon_preview.png
      (밝은·어두운 바탕에 모든 크기 + 16/24/32px 4배 확대 줄)
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
GREEN = (47, 107, 79, 255)        # #2F6B4F
PAPER = (246, 243, 234, 255)      # #F6F3EA
INK = (31, 36, 33, 255)           # #1F2421
SEAM = (220, 214, 196, 255)       # #DCD6C4 (큰 그림의 뚜껑 이음선)
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
S = 1024
SS = 2                            # 2배로 그려 줄이면 모서리가 매끈하다


def _sc(v):
    if isinstance(v, (list, tuple)):
        return [_sc(x) for x in v]
    return v * SS


def _rr(d, box, r, fill):
    d.rounded_rectangle(_sc(list(box)), radius=r * SS, fill=fill)


def _poly(d, pts, fill):
    d.polygon([(x * SS, y * SS) for x, y in pts], fill=fill)


def draw_large() -> Image.Image:
    im = Image.new("RGBA", (S * SS, S * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    _rr(d, (64, 64, 960, 960), 200, GREEN)
    _rr(d, (216, 236, 808, 852), 60, PAPER)                     # 꾸러미
    d.rectangle(_sc([216, 372, 808, 388]), fill=SEAM)           # 뚜껑 이음선
    for k in range(6):                                          # 맞물린 지퍼 이빨
        _rr(d, (466, 560 + k * 44, 516, 560 + k * 44 + 22), 6, INK)
        _rr(d, (508, 582 + k * 44, 558, 582 + k * 44 + 22), 6, INK)
    _rr(d, (488, 800, 536, 820), 6, INK)                        # 아래 멈춤쇠
    _rr(d, (490, 440, 534, 548), 22, INK)                       # 손잡이(매듭에 매달림)
    _rr(d, (503, 494, 521, 532), 9, PAPER)                      # 손잡이 구멍
    _poly(d, [(492, 384), (340, 300), (330, 312), (330, 456), (340, 468)], INK)   # 나비넥타이 왼쪽
    _poly(d, [(532, 384), (684, 300), (694, 312), (694, 456), (684, 468)], INK)   # 오른쪽
    _rr(d, (474, 342, 550, 426), 20, INK)                       # 매듭
    return im.resize((S, S), Image.LANCZOS)


def draw_small() -> Image.Image:
    im = Image.new("RGBA", (S * SS, S * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    _rr(d, (24, 24, 1000, 1000), 190, GREEN)
    _rr(d, (168, 216, 856, 880), 72, PAPER)
    d.rectangle(_sc([476, 470, 548, 880]), fill=INK)            # 지퍼 = 굵은 막대 하나
    _poly(d, [(484, 380), (268, 268), (268, 492)], INK)
    _poly(d, [(540, 380), (756, 268), (756, 492)], INK)
    _rr(d, (452, 320, 572, 440), 28, INK)
    return im.resize((S, S), Image.LANCZOS)


def frame(size: int, large: Image.Image, small: Image.Image) -> Image.Image:
    if size > 40:
        return large.resize((size, size), Image.LANCZOS)
    if size <= 20:
        mid = small.resize((256, 256), Image.LANCZOS).resize((size, size), Image.LANCZOS)
        return mid.filter(ImageFilter.UnsharpMask(radius=0.6, percent=80, threshold=0))
    return small.resize((size, size), Image.LANCZOS)


def main():
    large, small = draw_large(), draw_small()
    frames = {s: frame(s, large, small) for s in SIZES}
    frames[256].save(HERE / "app.png")
    frames[32].save(HERE / "app_small.png")
    large.save(HERE / "app_1024.png")
    frames[256].save(HERE / "app.ico", format="ICO", sizes=[(s, s) for s in SIZES],
                     append_images=[frames[s] for s in SIZES if s != 256])
    # 미리보기: 1:1 크기를 밝은·어두운 바탕에, 그 아래 16/24/32px을 4배로 (화소가 보이게)
    gap = 24
    w = sum(SIZES) + gap * (len(SIZES) + 1)
    row_h = 256 + 2 * gap
    zoom = (16, 24, 32)
    zoom_h = 32 * 4 + 2 * gap
    prev = Image.new("RGBA", (w, 2 * row_h + 2 * zoom_h), (250, 248, 242, 255))
    dd = ImageDraw.Draw(prev)
    dd.rectangle([0, row_h, w, 2 * row_h], fill=(32, 34, 33, 255))
    dd.rectangle([0, 2 * row_h + zoom_h, w, 2 * row_h + 2 * zoom_h], fill=(32, 34, 33, 255))
    for row in range(2):
        x = gap
        for s in SIZES:
            prev.alpha_composite(frames[s], (x, row * row_h + gap + (256 - s)))
            x += s + gap
    for row in range(2):
        x = gap
        for s in zoom:
            big = frames[s].resize((s * 4, s * 4), Image.NEAREST)
            prev.alpha_composite(big, (x, 2 * row_h + row * zoom_h + gap + (128 - s * 4)))
            x += s * 4 + gap
    prev.convert("RGB").save(HERE / "icon_preview.png")
    print("icons written")


if __name__ == "__main__":
    main()

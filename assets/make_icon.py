"""집사(Zipsa) 아이콘 만들기:  python assets/make_icon.py

상징: 연미복을 입은 집사의 가슴 — 녹색 연미복(바탕), 하얀 셔츠, 검은 나비넥타이.
셔츠 단추 자리가 지퍼여서 '압축'과 '집사' 두 가지가 한눈에 보인다.
- 큰 그림(48px 이상): 셔츠 깃·나비넥타이·지퍼 이빨·놋쇠 손잡이.
- 작은 그림(40px 이하): 지퍼 이빨을 빼고 나비넥타이와 V자 셔츠, 굵은 지퍼 한 줄만. 픽셀에 맞춰 크게 그린다.
모두 크게 그려 줄여서 경계가 매끄럽다(그라데이션·그림자 없음, 단색 면).
결과: app.ico(16~256px), app.png(256), app_small.png(64, 창 안 이름 옆에 작게 씀), app_1024.png,
      icon_preview.png(모든 크기를 밝은·어두운 바탕에 늘어놓은 미리보기)
"""
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
GREEN = (47, 107, 79, 255)        # #2F6B4F 집사 녹색(연미복)
LAPEL = (30, 72, 52, 255)         # #1E4834 깃(한 단계 어두운 녹색)
PAPER = (248, 245, 237, 255)      # #F8F5ED 셔츠
INK = (28, 32, 30, 255)           # #1C201E 나비넥타이·지퍼
BRASS = (201, 162, 74, 255)       # #C9A24A 지퍼 손잡이
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
S = 1024


def _layer() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im)


def _bow(d: ImageDraw.ImageDraw, cy: int, half_w: int, half_h: int, knot: int):
    """나비넥타이: 양쪽 날개(바깥이 넓은 사다리꼴) + 가운데 매듭."""
    cx = S // 2
    inner = knot // 2 + 6
    d.polygon([(cx - inner, cy - knot // 3), (cx - half_w, cy - half_h), (cx - half_w + 26, cy),
               (cx - half_w, cy + half_h), (cx - inner, cy + knot // 3)], fill=INK)
    d.polygon([(cx + inner, cy - knot // 3), (cx + half_w, cy - half_h), (cx + half_w - 26, cy),
               (cx + half_w, cy + half_h), (cx + inner, cy + knot // 3)], fill=INK)
    d.rounded_rectangle([cx - knot // 2, cy - knot // 2, cx + knot // 2, cy + knot // 2], radius=knot // 4, fill=INK)


def draw(simple: bool) -> Image.Image:
    """1024px 그림 한 장."""
    cx = S // 2
    pad, radius = (40, 224) if not simple else (16, 200)
    # 바탕(둥근 네모) 모양 마스크: 그 밖으로 나간 셔츠·깃은 잘린다
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle([pad, pad, S - 1 - pad, S - 1 - pad], radius=radius, fill=255)
    im, d = _layer()
    d.rectangle([0, 0, S, S], fill=GREEN)
    if simple:
        # 깃과 셔츠: 넓고 얕은 V(작은 크기에서도 하얀 셔츠가 보이게)
        d.polygon([(150, 0), (874, 0), (512, 960)], fill=LAPEL)
        d.polygon([(250, 0), (774, 0), (512, 840)], fill=PAPER)
        # 놋쇠 지퍼 손잡이 하나(작은 크기에서는 이빨 대신 금색 점 하나가 '지퍼'를 말한다)
        d.rounded_rectangle([cx - 66, 470, cx + 66, 640], radius=40, fill=BRASS)
        _bow(d, 290, 300, 150, 140)
    else:
        d.polygon([(250, 0), (774, 0), (512, 1010)], fill=LAPEL)
        d.polygon([(330, 0), (694, 0), (512, 930)], fill=PAPER)
        # 깃 안쪽 접힌 선(아주 가는 한 줄): 깃이 겹쳐진 느낌
        d.line([(330, 0), (512, 930)], fill=(214, 207, 190, 255), width=6)
        d.line([(694, 0), (512, 930)], fill=(214, 207, 190, 255), width=6)
        # 지퍼: 손잡이 위는 살짝 벌어지고(두 줄), 아래는 맞물린 이빨이 한 줄로 닫혀 있다
        th, gap = 20, 12
        y = 360
        while y + th < 440:                       # 벌어진 위쪽: 왼쪽·오른쪽 줄이 따로
            off = int((440 - y) * 0.35)
            d.rounded_rectangle([cx - 40 - off, y, cx - 8 - off, y + th], radius=6, fill=INK)
            d.rounded_rectangle([cx + 8 + off, y + th // 2, cx + 40 + off, y + th // 2 + th], radius=6, fill=INK)
            y += th + gap
        y, left = 500, True
        while y + th < 812:                       # 닫힌 아래쪽: 엇갈려 맞물림
            if left:
                d.rounded_rectangle([cx - 40, y, cx + 6, y + th], radius=6, fill=INK)
            else:
                d.rounded_rectangle([cx - 6, y, cx + 40, y + th], radius=6, fill=INK)
            left = not left
            y += th // 2 + 4
        d.rounded_rectangle([cx - 30, 812, cx + 30, 836], radius=8, fill=INK)     # 아래 멈춤쇠
        # 놋쇠 손잡이(슬라이더 + 당김 고리)
        d.rounded_rectangle([cx - 58, 420, cx + 58, 500], radius=22, fill=BRASS)
        d.rounded_rectangle([cx - 34, 486, cx + 34, 618], radius=30, fill=BRASS)
        d.rounded_rectangle([cx - 12, 530, cx + 12, 584], radius=12, fill=GREEN)
        _bow(d, 250, 214, 112, 104)
    out = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    out.paste(im, (0, 0), mask)
    return out


def render(size: int) -> Image.Image:
    simple = size <= 40
    big = draw(simple)
    if simple:
        # 작은 크기: 먼저 size*8로 줄인 뒤 BOX로 한 번 더 줄여 픽셀 경계를 또렷하게
        return big.resize((size * 8, size * 8), Image.LANCZOS).resize((size, size), Image.BOX)
    return big.resize((size, size), Image.LANCZOS)


def main():
    frames = {s: render(s) for s in SIZES}
    frames[256].save(HERE / "app.png")
    render(64).save(HERE / "app_small.png")
    draw(False).save(HERE / "app_1024.png")
    frames[256].save(HERE / "app.ico", format="ICO", sizes=[(s, s) for s in SIZES],
                     append_images=[frames[s] for s in SIZES if s != 256])
    # 미리보기: 모든 크기를 밝은·어두운 바탕에 (실제 크기)
    w = sum(SIZES) + 24 * (len(SIZES) + 1)
    prev = Image.new("RGBA", (w, 2 * (256 + 48)), (250, 248, 242, 255))
    ImageDraw.Draw(prev).rectangle([0, 256 + 48, w, 2 * (256 + 48)], fill=(32, 34, 33, 255))
    for row in range(2):
        x = 24
        for s in SIZES:
            prev.alpha_composite(frames[s], (x, row * (256 + 48) + 24 + (256 - s)))
            x += s + 24
    prev.convert("RGB").save(HERE / "icon_preview.png")
    # 작은 크기 확대 미리보기(픽셀이 어떻게 찍히는지 확인용, 저장소에는 넣지 않음)
    zoom = Image.new("RGBA", (4 * (16 + 20 + 24 + 32) * 6 // 4 + 120, 32 * 6 + 40), (250, 248, 242, 255))
    x = 20
    for s in (16, 20, 24, 32):
        zoom.alpha_composite(frames[s].resize((s * 6, s * 6), Image.NEAREST), (x, 20))
        x += s * 6 + 20
    zoom.convert("RGB").save(HERE.parent / "build" / "icon_small_zoom.png") if (HERE.parent / "build").is_dir() else None
    print("icons written")


if __name__ == "__main__":
    main()

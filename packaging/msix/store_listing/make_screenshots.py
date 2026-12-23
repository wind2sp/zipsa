r"""Store 스크린샷 만들기 (1920x1080, 언어마다 4장).

    python packaging\msix\store_listing\make_screenshots.py            # ko en ja zh 모두
    python packaging\msix\store_listing\make_screenshots.py ko         # 한 언어만

tools/screens.py(README·홈페이지 캡처와 같은 예시 압축 파일)를 1.25배 크기로 돌려 창을 찍고,
1920x1080 바탕 가운데에 앉힌다. 대화 상자(안심 검사·압축하기)는 압축 파일 창 위에 얹어 실제로 뜬 모습처럼 보이게 한다.
글자는 넣지 않는다(설명은 Store의 스크린샷 설명 칸에). 예시 파일은 모두 지어낸 것이고, 경로의 사용자 이름은 지운다.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
W, H = 1920, 1080
SCALE = "1.25"                     # 창 1040x760 → 1300x950
BACKDROP = (233, 230, 221)         # 앱 종이색(#FAF8F2)보다 한 단 어두운 바탕
FRAME = (207, 204, 194)            # theme.LINE_STRONG
SHADE = (31, 36, 33)               # theme.INK


def capture(lang: str, dest: Path) -> None:
    # 화면에 창을 띄우지 않는다(offscreen). 이때 Qt는 글꼴 폴더를 직접 읽어야 글자가 나온다.
    # 설정은 일회용 폴더에: 이 PC의 '최근에 연 압축 파일'이 찍히지 않고, 실제 설정에 예시 파일이 남지 않게.
    profile = dest / "profile"
    env = dict(os.environ, QT_SCALE_FACTOR=SCALE, QT_QPA_PLATFORM="offscreen",
               QT_QPA_FONTDIR=os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"),
               APPDATA=str(profile / "Roaming"), LOCALAPPDATA=str(profile / "Local"))
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "screens.py"), lang, str(dest)],
                       env=env, capture_output=True, text=True, creationflags=NOWIN, timeout=180)
    if r.returncode != 0:
        sys.exit(f"screens.py {lang} failed:\n{r.stdout}\n{r.stderr}")


def framed(img: Image.Image) -> Image.Image:
    """1px 테두리 + 짧은 평면 그늘(아래로 6px, 살짝 흐림)."""
    img = img.convert("RGBA")
    w, h = img.size
    pad = 24
    out = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    sh = Image.new("RGBA", out.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rectangle([pad, pad + 6, pad + w - 1, pad + h + 5], fill=SHADE + (40,))
    out.alpha_composite(sh.filter(ImageFilter.GaussianBlur(6)))
    out.alpha_composite(img, (pad, pad))
    ImageDraw.Draw(out).rectangle([pad - 1, pad - 1, pad + w, pad + h], outline=FRAME + (255,))
    return out


def place(canvas: Image.Image, layer: Image.Image, cx: int, cy: int) -> None:
    canvas.alpha_composite(layer, (cx - layer.width // 2, cy - layer.height // 2))


def compose(lang: str, src: Path, out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    home, archive = (Image.open(src / f"{n}-{lang}.png") for n in ("home", "archive"))
    safety, compress = (Image.open(src / f"{n}-{lang}.png") for n in ("safety", "compress"))
    files = []

    def save(img: Image.Image, name: str):
        p = out / name
        img.convert("RGB").save(p, optimize=True)
        files.append(p)

    def window(img):
        c = Image.new("RGBA", (W, H), BACKDROP + (255,))
        place(c, framed(img), W // 2, H // 2)
        return c

    def with_dialog(base, dialog):
        c = window(base)
        dim = Image.new("RGBA", (W, H), SHADE + (46,))        # 뒤 창을 조금 어둡게: 대화 상자가 앞에 뜬 모습
        c.alpha_composite(dim)
        place(c, framed(dialog), W // 2, H // 2 + 10)
        return c

    save(window(archive), "1-archive.png")
    save(with_dialog(archive, safety), "2-safety.png")
    save(with_dialog(home, compress), "3-compress.png")
    save(window(home), "4-home.png")
    return files


def main() -> None:
    langs = sys.argv[1:] or ["ko", "en", "ja", "zh"]
    for lang in langs:
        with tempfile.TemporaryDirectory() as d:
            capture(lang, Path(d))
            for p in compose(lang, Path(d), HERE / "screenshots" / lang):
                print(p.relative_to(ROOT), Image.open(p).size)


if __name__ == "__main__":
    main()

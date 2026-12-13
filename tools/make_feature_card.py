"""집사 기능 그림 모음 이미지(1600×1000) — 회사 홈페이지 카드·블로그 글용.

홈페이지 빌드 결과(website/<lang>/index.html)의 '집사가 하는 일' 9칸 그림과 제목을 그대로 가져와
3×3 격자로 그린다. 그림을 고치면 홈페이지를 빌드한 뒤 이 스크립트만 다시 돌리면 된다.

  python tools/make_feature_card.py     → website/assets/img/features-{ko,en,ja,zh}.png/.webp (블로그용, 9칸+제목)
                                          + features-card.png/.webp (회사 홈페이지 카드용 16:9, 그림 6개만, 글자 없음)
"""
import re, html, pathlib
from playwright.sync_api import sync_playwright
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[1]
WEB = ROOT / "website"
OUT = WEB / "assets/img"
CSS = (WEB / "assets/css/site.css").read_text(encoding="utf-8")
FONT = {"ko": '"Pretendard","Malgun Gothic",sans-serif', "en": '"Segoe UI",system-ui,sans-serif',
        "ja": '"Yu Gothic UI","Meiryo",sans-serif', "zh": '"Microsoft YaHei UI","Microsoft YaHei",sans-serif'}
HEAD = {"ko": "집사가 하는 일", "en": "What Zipsa does", "ja": "Zipsaができること", "zh": "Zipsa 能做什么"}


def parts(lang):
    f = WEB / ("index.html" if lang == "ko" else f"{lang}/index.html")
    t = f.read_text(encoding="utf-8")
    dl = re.search(r'<dl class="feats">(.*?)</dl>', t, re.S).group(1)
    items = re.findall(r'<span class="pic">(<svg.*?</svg>)</span><dt>(.*?)</dt>', dl, re.S)
    assert len(items) == 9, (lang, len(items))
    return items


def page(lang):
    cells = "".join(f'<div class="c"><span class="pic">{svg}</span><b>{h}</b></div>' for svg, h in parts(lang))
    return f"""<!doctype html><html lang="{lang}"><meta charset="utf-8"><style>{CSS}
html,body{{margin:0;width:1600px;height:1000px;background:var(--band);overflow:hidden}}
.wrapc{{position:absolute;inset:0;padding:64px 72px 64px;font-family:{FONT[lang]};color:var(--text)}}
.top{{display:flex;align-items:center;gap:16px;margin-bottom:34px}}
.top img{{width:52px;height:52px}} .top span{{font-size:34px;font-weight:800;letter-spacing:-.3px}}
.top em{{margin-left:auto;font-style:normal;font-size:22px;color:var(--muted)}}
.g{{display:grid;grid-template-columns:repeat(3,1fr);border-top:1.5px solid var(--line);border-left:1.5px solid var(--line);background:var(--card)}}
.c{{display:flex;flex-direction:column;align-items:center;justify-content:center;height:260px;border-right:1.5px solid var(--line);border-bottom:1.5px solid var(--line)}}
.c .pic{{display:block;height:auto;margin:0;background:none;border:0}} .c .pic svg{{width:252px;height:168px;fill:none;stroke-linecap:round;stroke-linejoin:round}}
.c b{{font-size:27px;font-weight:700;margin-top:12px;letter-spacing:-.2px}}
</style><div class="wrapc"><div class="top"><img src="file:///{(OUT / 'icon-256.png').as_posix()}"><span>{HEAD[lang]}</span>
<em>gdra.mycafe24.com/zipsa</em></div><div class="g">{cells}</div></div></html>"""


CARD = ("safe", "send", "password", "smart", "menu", "noads")  # 회사 카드 points 순서


def card_page():
    t = (WEB / "index.html").read_text(encoding="utf-8")
    dl = re.search(r'<dl class="feats">(.*?)</dl>', t, re.S).group(1)
    order = ["safe", "names", "send", "estimate", "password", "menu", "smart", "verify", "noads"]
    pics = dict(zip(order, re.findall(r'<span class="pic">(<svg.*?</svg>)</span>', dl, re.S)))
    cells = "".join(f'<div class="c"><span class="pic">{pics[k]}</span></div>' for k in CARD)
    return f"""<!doctype html><html lang="ko"><meta charset="utf-8"><style>{CSS}
html,body{{margin:0;width:1600px;height:900px;background:var(--band);overflow:hidden}}
.g{{position:absolute;inset:70px 90px;display:grid;grid-template-columns:repeat(3,1fr);grid-template-rows:repeat(2,1fr);gap:28px}}
.c{{display:flex;align-items:center;justify-content:center;background:var(--card);border:2px solid var(--line);border-radius:6px}}
.c .pic{{display:block;margin:0;background:none;border:0}}
.c .pic svg{{width:360px;height:240px;fill:none;stroke-linecap:round;stroke-linejoin:round}}
</style><div class="g">{cells}</div></html>"""


def main():
    tmp = ROOT / "build" / "feature_card"
    tmp.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge", headless=True)
        pg = b.new_page(viewport={"width": 1600, "height": 1000}, device_scale_factor=1, color_scheme="light")
        for lang in ("ko", "en", "ja", "zh"):
            h = tmp / f"{lang}.html"
            h.write_text(page(lang), encoding="utf-8")
            pg.goto(h.as_uri())
            pg.wait_for_timeout(300)
            png = OUT / f"features-{lang}.png"
            pg.screenshot(path=str(png))
            Image.open(png).save(OUT / f"features-{lang}.webp", quality=90, method=6)
            print(png)
        h = tmp / "card.html"
        h.write_text(card_page(), encoding="utf-8")
        pg.set_viewport_size({"width": 1600, "height": 900})
        pg.goto(h.as_uri()); pg.wait_for_timeout(300)
        png = OUT / "features-card.png"
        pg.screenshot(path=str(png))
        Image.open(png).save(OUT / "features-card.webp", quality=90, method=6)
        print(png)
        b.close()


if __name__ == "__main__":
    main()

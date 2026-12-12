"""회사 홈페이지 슬라이더 등에 쓰는 대표 이미지(1600×1000, 16:10) 만들기.

    python tools/make_promo.py            → website/assets/img/promo.png · promo.webp

예시 압축 파일(업무 자료 여러 개 + 문서로 위장한 실행 파일)을 만들어 2배 선명도로 화면을 캡처하고,
집사 초록 바탕 위에 압축 파일 화면 창과 안심 검사 창을 겹쳐 놓는다.
장식(그라데이션·빛번짐·그림자)은 쓰지 않고 가는 테두리로만 나눈다.
"""
from __future__ import annotations

import os
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "website" / "assets" / "img" / "promo.png"
GREEN, EDGE, PAPER, INK, MUTED, LINE = (47, 107, 79), (30, 72, 52), (250, 248, 242), (31, 36, 33), (108, 113, 109), (226, 224, 216)

NOTES = ("2026 하반기 신제품 회의\n\n참석: 기획·디자인·영업\n\n1. 출시 일정 — 10월 둘째 주\n2. 가격 정책 확정\n"
         "3. 매장 진열 시안 검토\n4. 다음 회의: 금요일 오후 2시\n\n결정 사항\n- 시안 B로 진행\n- 사진 촬영은 다음 주\n")


def sample(d: Path) -> Path:
    arc = d / "2026 신제품 자료.zip"
    files = {
        "신제품 자료/회의록.txt": NOTES.encode("utf-8"),
        "신제품 자료/견적서_2026.pdf": os.urandom(182_000),
        "신제품 자료/가격표.xlsx": os.urandom(46_000),
        "신제품 자료/발표자료.pptx": os.urandom(2_400_000),
        "신제품 자료/사진/매장 진열 시안 A.jpg": os.urandom(1_350_000),
        "신제품 자료/사진/매장 진열 시안 B.jpg": os.urandom(1_420_000),
        "신제품 자료/사진/제품 정면.jpg": os.urandom(980_000),
        "신제품 자료/계약서_확인.pdf.exe": b"MZ" + os.urandom(64_000),
        "신제품 자료/사진 보기.vbs": b"' script",
    }
    with zipfile.ZipFile(arc, "w", zipfile.ZIP_DEFLATED) as z:
        for n, data in files.items():
            z.writestr(n, data)
    return arc


def capture(out: Path):
    os.environ["QT_SCALE_FACTOR"] = "2"
    os.environ["APPDATA"] = tempfile.mkdtemp()           # 실제 설정(최근 파일 등)을 쓰지 않게
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtWidgets import QApplication
    qapp = QApplication(sys.argv[:1])
    from zipsa_app import common, engine, i18n
    common.CONFIG_DIR = Path(os.environ["APPDATA"]) / "Zipsa"
    from zipsa_app.app import ZipsaApp
    from zipsa_app.ui import theme
    from zipsa_app.ui.widgets import SafetyDialog
    theme.apply(qapp)
    app = ZipsaApp(qapp)
    i18n.set_lang("ko")
    app.updates.timer.stop()
    arc = sample(Path(tempfile.mkdtemp()))
    w = app.main_window()
    w.resize(1040, 700)

    def step1():
        w.show_reader(engine.open_archive(arc))
        w.tree.expandAll()
        w.dest.setText(r"D:\받은 파일\2026 신제품 자료")
        items = w.tree.findItems("회의록.txt", Qt.MatchRecursive)
        if items:
            w.tree.setCurrentItem(items[0])
        QTimer.singleShot(400, step2)

    def step2():
        qapp.processEvents()
        w.grab().save(str(out / "main.png"))
        d = SafetyDialog(w, arc, w.findings)
        d.show()
        QTimer.singleShot(400, lambda: (d.grab().save(str(out / "safety.png")), d.close(), qapp.quit()))

    QTimer.singleShot(400, step1)
    qapp.exec()


def compose(shots: Path):
    from PIL import Image, ImageDraw, ImageFont

    def font(size):
        for n in ("malgun.ttf", "segoeui.ttf"):
            try:
                return ImageFont.truetype(n, size)
            except OSError:
                pass
        return ImageFont.load_default()

    def rounded(im, r):
        m = Image.new("L", im.size, 0)
        ImageDraw.Draw(m).rounded_rectangle((0, 0, im.width - 1, im.height - 1), r, fill=255)
        o = im.convert("RGBA")
        o.putalpha(m)
        return o

    def window(shot, width, title, bar=46):
        s = shot.convert("RGB").resize((width, int(shot.height * width / shot.width)), Image.LANCZOS)
        w = Image.new("RGB", (width, s.height + bar), PAPER)
        d = ImageDraw.Draw(w)
        ic = Image.open(ROOT / "assets" / "app_1024.png").convert("RGBA").resize((24, 24), Image.LANCZOS)
        w.paste(ic, (16, (bar - 24) // 2), ic)
        d.text((50, bar // 2), title, font=font(17), fill=INK, anchor="lm")
        cy, c = bar // 2, MUTED                                # 창 단추: 선으로 그림 (최소화·최대화·닫기)
        x = width - 150
        d.line((x - 7, cy, x + 7, cy), fill=c, width=2)
        x += 50
        d.rectangle((x - 7, cy - 7, x + 7, cy + 7), outline=c, width=2)
        x += 50
        d.line((x - 7, cy - 7, x + 7, cy + 7), fill=c, width=2)
        d.line((x - 7, cy + 7, x + 7, cy - 7), fill=c, width=2)
        d.line((0, bar - 1, width, bar - 1), fill=LINE)
        w.paste(s, (0, bar))
        return w

    W, H = 1600, 1000
    canvas = Image.new("RGB", (W, H), GREEN)
    d = ImageDraw.Draw(canvas)
    main_win = rounded(window(Image.open(shots / "main.png"), 1180, "2026 신제품 자료.zip · 집사 Zipsa"), 14)
    x, y = 90, 90
    d.rounded_rectangle((x - 2, y - 2, x + main_win.width + 1, y + main_win.height + 1), 16, outline=EDGE, width=2)
    canvas.paste(main_win, (x, y), main_win)
    safety = Image.open(shots / "safety.png").convert("RGB")
    sw = 640
    safety = rounded(safety.resize((sw, int(safety.height * sw / safety.width)), Image.LANCZOS), 12)
    sx, sy = W - sw - 70, H - safety.height - 80
    d.rounded_rectangle((sx - 2, sy - 2, sx + sw + 1, sy + safety.height + 1), 14, outline=EDGE, width=2)
    canvas.paste(safety, (sx, sy), safety)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(OUT, optimize=True)
    canvas.save(OUT.with_suffix(".webp"), quality=88, method=6)
    print("wrote", OUT, "and .webp")


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--compose":
        compose(Path(sys.argv[2]))
        return
    shots = Path(tempfile.mkdtemp())
    import subprocess
    subprocess.run([sys.executable, __file__, "--capture", str(shots)], check=True,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    compose(shots)


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--capture":
        capture(Path(sys.argv[2]))
    else:
        main()

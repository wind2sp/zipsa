"""화면 캡처 (README·홈페이지·점검용):  python tools/screens.py [ko|en|ja|zh] [출력 폴더]

예시 압축 파일(한글 이름·옛 CP949 이름·위험 파일 포함)을 만들어 처음 화면, 압축 파일 화면, 안심 검사 창, 압축하기 창을 PNG로 저장한다.
"""
from __future__ import annotations

import os
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def sample(d: Path) -> tuple[Path, Path]:
    src = d / "2026 상반기 보고서"
    (src / "사진").mkdir(parents=True)
    (src / "회의록.txt").write_text("2026년 상반기 회의록\n\n1. 매출 정리\n2. 다음 분기 계획\n" * 40, "utf-8")
    (src / "매출표.csv").write_text("월,매출\n1월,120\n2월,135\n" * 400, "utf-8")
    (src / "사진" / "현장.bin").write_bytes(os.urandom(900_000))
    (src / "발표자료.pptx").write_bytes(os.urandom(400_000))
    arc = d / "견적서_최종.zip"
    orig = zipfile.ZipInfo._encodeFilenameFlags
    zipfile.ZipInfo._encodeFilenameFlags = lambda self: (self.filename.encode("cp437"), self.flag_bits & ~0x800)
    try:
        with zipfile.ZipFile(arc, "w", zipfile.ZIP_DEFLATED) as z:
            for n, data in (("견적서/견적서_2026.pdf", os.urandom(80_000)), ("견적서/안내문.txt", "견적 안내\n".encode() * 50),
                            ("견적서/견적서_확인.pdf.exe", b"MZ" + os.urandom(30_000)), ("견적서/설치.js", b"//")):
                z.writestr(n.encode("cp949").decode("cp437"), data)
    finally:
        zipfile.ZipInfo._encodeFilenameFlags = orig
    return src, arc


def main():
    lang = sys.argv[1] if len(sys.argv) > 1 else "ko"
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "docs" / "screens"
    out.mkdir(parents=True, exist_ok=True)
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    qapp = QApplication(sys.argv[:1])
    from zipsa_app import i18n
    from zipsa_app.app import ZipsaApp
    from zipsa_app.ui import theme
    theme.apply(qapp)
    app = ZipsaApp(qapp)
    i18n.set_lang(lang)
    app.updates.timer.stop()
    tmp = Path(tempfile.mkdtemp())
    src, arc = sample(tmp)
    w = app.main_window()
    w.resize(1040, 760)

    import re as _re
    from PySide6.QtWidgets import QLabel, QLineEdit
    personal = _re.compile(r"[A-Za-z]:\\Users\\[^\\]+(\\AppData\\Local\\Temp\\[^\\]+)?", _re.I)

    def scrub(widget):
        """캡처에 개인 사용자 폴더(C:\\Users\\<이름>\\…)가 찍히지 않게 경로를 예시 경로로 바꾼다."""
        for wd in [widget, *widget.findChildren(QLabel), *widget.findChildren(QLineEdit)]:
            if isinstance(wd, (QLabel, QLineEdit)):
                t = getattr(wd, "_full", None) or wd.text()
                if t and personal.search(t):
                    wd.setText(personal.sub(lambda m: r"D:\받은 파일", t))
            if wd.toolTip() and personal.search(wd.toolTip()):
                wd.setToolTip("")

    def shot(widget, name):
        qapp.processEvents()
        scrub(widget)
        qapp.processEvents()
        widget.grab().save(str(out / f"{name}-{lang}.png"))

    def step1():
        shot(w, "home")
        from zipsa_app import engine
        r = engine.open_archive(arc)
        w.show_reader(r)
        items = w.tree.findItems("안내문.txt", __import__("PySide6.QtCore").QtCore.Qt.MatchRecursive)
        if items:
            w.tree.setCurrentItem(items[0])
        QTimer.singleShot(300, step2)

    def step2():
        shot(w, "archive")
        from zipsa_app import safety
        from zipsa_app.ui.widgets import SafetyDialog
        d = SafetyDialog(w, arc, w.findings)
        d.show()
        QTimer.singleShot(300, lambda: (shot(d, "safety"), d.close(), step3()))

    def step3():
        from zipsa_app.ui.compress_dialog import CompressDialog
        d = CompressDialog([str(src)], app.cfg, w)
        d.group.button(1).click()
        d.show()
        QTimer.singleShot(1500, lambda: (shot(d, "compress"), d.close(), qapp.quit()))

    QTimer.singleShot(400, step1)
    qapp.exec()
    print("saved to", out)


if __name__ == "__main__":
    main()

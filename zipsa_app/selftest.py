"""자체 점검 (--selftest): 빌드 끝과 자동 업데이트(받은 새 exe)에서 돌린다. 0 = 통과."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import traceback
import zipfile
from pathlib import Path


def run() -> int:
    ok = True
    log = []

    def step(name, fn):
        nonlocal ok
        try:
            fn()
            log.append(f"ok   {name}")
        except Exception:
            ok = False
            log.append(f"FAIL {name}\n{traceback.format_exc()}")

    from . import engine, names, safety
    from .common import resource

    def assets():
        for n in ("app.ico", "app.png", "app_small.png"):
            assert resource("assets", n).is_file(), n
        for n in ("ko", "en", "ja", "zh"):
            assert resource("zipsa_app", "locales", f"{n}.json").is_file(), n

    def locales():
        keys = None
        for n in ("ko", "en", "ja", "zh"):
            d = json.loads(resource("zipsa_app", "locales", f"{n}.json").read_text("utf-8"))
            if keys is None:
                keys = set(d)
            assert set(d) == keys, (n, set(d) ^ keys)

    def roundtrip():
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            src = d / "자료"
            src.mkdir()
            (src / "한글.txt").write_text("집사 " * 3000, "utf-8")
            (src / "b.bin").write_bytes(os.urandom(50_000))
            for fmt, method, pw in (("zip", "deflate", ""), ("zip", "zstd", ""), ("zip", "deflate", "pw"),
                                    ("7z", "", "pw"), ("tar.xz", "", ""), ("tar.zst", "", "")):
                outs = engine.create([src], d / f"t-{fmt}-{method}-{pw}.{fmt}",
                                     engine.CreateOptions(fmt, method, 5, password=pw))
                assert not engine.verify(outs, pw or None), fmt
                base = engine.extract_all(outs[0], d / f"x-{fmt}-{method}-{pw}", pw or None)
                assert (base / "자료" / "한글.txt").read_text("utf-8") == "집사 " * 3000

    def hangul():
        raw = "한글.txt".encode("cp949").decode("cp437")
        assert names.fix_zip_name(raw, False)[0] == "한글.txt"

    def safety_check():
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "e.zip"
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("invoice.pdf.exe", b"MZ")
            with engine.open_archive(p) as r:
                assert safety.summary(safety.analyze(r.entries, r.archive_size)) == "danger"

    def gui():
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication(sys.argv[:1])
        from .ui import theme
        theme.apply(app)                             # 스타일시트 + 아이콘 PNG(체크·화살표) 만들기까지
        assert app.styleSheet() and "QMenu" in app.styleSheet()
        from .ui import icons
        for n in icons.NAMES:                        # 화면 아이콘이 모두 그려지는지
            assert not icons.pixmap(n, theme.INK2, 16).isNull(), n
        from .ui.widgets import app_icon
        assert not app_icon().isNull()

    def rar():
        """RAR 도우미가 들어 있고(빌드한 exe) 한글 이름 RAR을 읽고 풀 수 있는지."""
        from .rar4_store import make_rar4
        helper = engine.rar_helper()
        if getattr(sys, "frozen", False) or sys.platform == "win32":
            assert helper, "bin/zipsa-rar.exe missing"
        if not helper:
            return
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "t.rar"
            p.write_bytes(make_rar4({"자료/한글.txt": "집사".encode()}, ["자료"]))
            r = engine.open_archive(p)
            assert isinstance(r, engine.RarReader), type(r)
            _, pairs = engine.plan_extract(r, Path(d) / "out", mode="here")
            r.extract(pairs)
            assert (Path(d) / "out" / "자료" / "한글.txt").read_bytes() == "집사".encode()

    step("assets", assets)
    step("locales", locales)
    step("roundtrip", roundtrip)
    step("hangul", hangul)
    step("safety", safety_check)
    step("rar", rar)
    if "--no-gui" not in sys.argv:
        step("gui", gui)
    try:
        from .common import LOCAL_DIR
        LOCAL_DIR.mkdir(parents=True, exist_ok=True)
        (LOCAL_DIR / "selftest.log").write_text("\n".join(log), "utf-8")
    except OSError:
        pass
    return 0 if ok else 1

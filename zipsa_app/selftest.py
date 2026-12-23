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
        if sys.platform == "win32" and getattr(sys, "frozen", False):     # 탐색기에 등록하는 아이콘
            from . import shell
            assert shell.icon_path().endswith(".ico"), shell.icon_path()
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

    def store_detection():
        """Store(MSIX) 패키지 실행 감지: 패키지 폴더(WindowsApps) 밖에서 돌면 반드시 False."""
        from . import store
        r = store.detect_packaged()
        assert isinstance(r, bool) and r == store.IS_PACKAGED, (r, store.IS_PACKAGED)
        exe = Path(sys.executable)
        in_package_dir = "\\WindowsApps\\" in str(exe) or (exe.parent.parent / "AppxManifest.xml").is_file()
        if not in_package_dir:
            assert r is False, "unpackaged run detected as packaged"
        log.append(f"     packaged={r} {store.aumid()}")
        if r:
            assert store.aumid().endswith("!" + store.APP_ID), store.aumid()
            if getattr(sys, "frozen", False):        # Windows 11 오른쪽 클릭 메뉴 DLL이 패키지에 들어 있는지
                assert (exe.parent / "ZipsaShell.dll").is_file(), "ZipsaShell.dll missing from package"

    def update_cleanup():
        """업데이트 청소: 지난번에 남은 파일은 지우고, 이번에 켠 뒤 받은 설치 파일은 남긴다."""
        import tempfile
        import time
        from . import updater
        saved = updater.UPDATE_DIR
        with tempfile.TemporaryDirectory() as td:
            updater.UPDATE_DIR = Path(td)
            try:
                old, new = Path(td) / "Zipsa-old-setup.exe", Path(td) / "Zipsa-new-setup.exe"
                started = time.time()
                for p, t in ((old, started - 60), (new, started + 5)):
                    p.write_bytes(b"x")
                    os.utime(p, (t, t))
                updater.cleanup(started)
                assert not old.exists(), "leftover update file kept"
                assert new.exists(), "freshly downloaded update file deleted"
            finally:
                updater.UPDATE_DIR = saved

    def store_mode():
        """Store판: GitHub 자동 업데이트를 끄고, HKCU 탐색기 메뉴·연결 프로그램 등록을 하지 않는다."""
        from . import shell, store, updater
        saved = store.IS_PACKAGED
        saved_fns = {n: getattr(shell, n) for n in ("_set", "_delete_tree", "_delete_value")}

        def no_registry(*_a, **_k):
            raise AssertionError("registry written in Store mode")
        store.IS_PACKAGED = True
        try:
            for n in saved_fns:
                setattr(shell, n, no_registry)
            assert updater.supported() is False, "auto-update on in Store mode"
            shell.register()
            shell.unregister()
            assert shell.is_registered() is False
            assert shell.sync_install_record() is False
            if "--no-gui" not in sys.argv:
                os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
                from PySide6.QtCore import QObject
                from PySide6.QtWidgets import QApplication
                QApplication.instance() or QApplication(sys.argv[:1])
                from .ui.update_ui import UpdateController
                host = QObject()
                host.cfg = {"update_check": True}
                uc = UpdateController(host)
                assert uc.enabled is False and not uc.timer_started(), "update checks scheduled in Store mode"
                uc.check(manual=True)
                assert uc._busy is False, "update check ran in Store mode"
        finally:
            store.IS_PACKAGED = saved
            for n, fn in saved_fns.items():
                setattr(shell, n, fn)

    step("assets", assets)
    step("locales", locales)
    step("roundtrip", roundtrip)
    step("hangul", hangul)
    step("safety", safety_check)
    step("rar", rar)
    step("store detection", store_detection)
    step("update cleanup", update_cleanup)
    step("store mode", store_mode)
    if "--no-gui" not in sys.argv:
        step("gui", gui)
    try:
        from .common import LOCAL_DIR
        LOCAL_DIR.mkdir(parents=True, exist_ok=True)
        (LOCAL_DIR / "selftest.log").write_text("\n".join(log), "utf-8")
    except OSError:
        pass
    return 0 if ok else 1

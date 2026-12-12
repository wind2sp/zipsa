"""엔진 시험:  python -m pytest tests  (또는 python tests/test_engine.py)"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unicodedata
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from zipsa_app import engine, names, safety  # noqa: E402


def make_tree(base: Path) -> Path:
    src = base / "자료"
    (src / "하위 폴더").mkdir(parents=True)
    (src / "보고서.txt").write_text("안녕하세요 " * 5000, "utf-8")
    (src / "하위 폴더" / "data.csv").write_text("a,b,c\n" * 20000, "utf-8")
    (src / "random.bin").write_bytes(os.urandom(300_000))
    (src / ".DS_Store").write_bytes(b"junk")
    (src / "Thumbs.db").write_bytes(b"junk")
    return src


def roundtrip(fmt, method="deflate", password="", encrypt_names=False):
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        src = make_tree(d)
        opts = engine.CreateOptions(fmt, method, 6, password=password, encrypt_names=encrypt_names)
        outs = engine.create([src], d / f"out.{fmt}", opts)
        assert len(outs) == 1 and outs[0].is_file(), outs
        if password:
            try:
                engine.open_archive(outs[0]).close() if encrypt_names else None
                r = engine.open_archive(outs[0])
                assert r.needs_password
                r.close()
            except engine.PasswordRequired:
                assert encrypt_names
            try:
                r = engine.open_archive(outs[0], "wrong-pass")
                assert not r.check_password()
                r.close()
            except engine.WrongPassword:
                assert encrypt_names           # 이름까지 암호화하면 여는 순간 틀린 암호를 안다
        with engine.open_archive(outs[0], password or None) as r:
            got = {e.name for e in r.entries if not e.is_dir}
            assert "자료/보고서.txt" in got and "자료/하위 폴더/data.csv" in got, got
            assert not any(".DS_Store" in n or "Thumbs.db" in n for n in got), got
            base, pairs = engine.plan_extract(r, d / "x")
            assert base == d / "x"                       # 최상위 폴더가 하나 → 그대로
            r.extract(pairs)
        assert (d / "x" / "자료" / "보고서.txt").read_text("utf-8") == "안녕하세요 " * 5000
        assert (d / "x" / "자료" / "random.bin").read_bytes() == (src / "random.bin").read_bytes()


def test_formats():
    for fmt in engine.CREATE_FORMATS:
        roundtrip(fmt)
    roundtrip("zip", "zstd")
    roundtrip("zip", "store")


def test_passwords():
    roundtrip("zip", password="비밀번호123")
    roundtrip("7z", password="secret")
    roundtrip("7z", password="secret", encrypt_names=True)


def test_cp949_and_nfd_names():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        p = d / "old.zip"
        orig = zipfile.ZipInfo._encodeFilenameFlags
        zipfile.ZipInfo._encodeFilenameFlags = lambda self: (self.filename.encode("cp437"), self.flag_bits & ~0x800)   # 옛 압축 프로그램처럼 UTF-8 표시 없이
        try:
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("견적서/한글 파일.txt".encode("cp949").decode("cp437"), b"x")
        finally:
            zipfile.ZipInfo._encodeFilenameFlags = orig
        mac = d / "mac.zip"
        with zipfile.ZipFile(mac, "w") as z:
            z.writestr(unicodedata.normalize("NFD", "맥에서/한글.txt"), b"y")
        with engine.open_archive(p) as r:
            assert r.entries[0].name == "견적서/한글 파일.txt", r.entries[0].name
            assert r.name_encoding() == "cp949"
        with engine.open_archive(mac) as r:
            assert r.entries[0].name == "맥에서/한글.txt"
            assert r.nfd_fixed() == 1


def test_split_and_independent():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        src = d / "big"
        src.mkdir()
        for i in range(6):
            (src / f"f{i}.bin").write_bytes(os.urandom(400_000))
        outs = engine.create([src], d / "vol.zip", engine.CreateOptions("zip", "store", 0, split_bytes=1_000_000))
        assert len(outs) == 3 and outs[0].name == "vol.zip.001", outs
        with engine.open_archive(outs[0]) as r:
            assert len([e for e in r.entries if not e.is_dir]) == 6
            _, pairs = engine.plan_extract(r, d / "v")
            r.extract(pairs)
        assert (d / "v" / "big" / "f5.bin").read_bytes() == (src / "f5.bin").read_bytes()
        outs = engine.create([src], d / "mail.zip", engine.CreateOptions("zip", "deflate", 6, split_bytes=1_000_000,
                                                                         independent=True))
        assert len(outs) >= 3 and all(o.suffix == ".zip" for o in outs), outs
        assert all(o.stat().st_size <= 1_000_000 for o in outs)
        for o in outs:
            with zipfile.ZipFile(o) as z:
                assert z.testzip() is None


def test_zip_slip_and_safety():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        p = d / "evil.zip"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("../../escape.txt", b"bad")
            z.writestr("견적서.pdf.exe", b"MZ")
            z.writestr("run.js", b"x")
            z.writestr("ok.txt", b"ok")
            z.writestr("con.txt", b"reserved")
        with engine.open_archive(p) as r:
            f = safety.analyze(r.entries, r.archive_size)
            codes = {x.code for x in f}
            assert {"traversal", "double_ext", "exec"} <= codes, codes
            assert safety.summary(f) == "danger"
            _, pairs = engine.plan_extract(r, d / "out", mode="folder")
            r.extract(pairs)
        assert not (d / "escape.txt").exists() and not (d.parent / "escape.txt").exists()
        assert (d / "out" / "evil" / "escape.txt").exists()          # 안쪽으로만 풀림
        assert (d / "out" / "evil" / "_con.txt").exists()


def _acp_has_hangul() -> bool:
    import ctypes
    cp = ctypes.windll.kernel32.GetACP() if os.name == "nt" else 65001
    try:
        "한글".encode(f"cp{cp}")
        return True
    except (LookupError, UnicodeEncodeError):
        return False


def test_estimate_and_libarchive():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        src = make_tree(d)
        files = engine.collect([src])
        est = engine.estimate(files, engine.CreateOptions("zip", "deflate", 6))
        outs = engine.create([src], d / "e.zip", engine.CreateOptions("zip", "deflate", 6))
        real = outs[0].stat().st_size
        assert 0.6 * real < est.est_size < 1.6 * real, (est.est_size, real)
        if engine.bsdtar() and _acp_has_hangul():   # tar.exe는 이름을 시스템 코드 페이지로 바꿔 읽음(영문 Windows에선 한글 불가)
            r = engine.LibarchiveReader(outs[0])
            assert any(e.name == "자료/보고서.txt" for e in r.entries), [e.name for e in r.entries]
            _, pairs = engine.plan_extract(r, d / "la")
            r.extract(pairs)
            r.close()
            assert (d / "la" / "자료" / "보고서.txt").is_file()
        import ctypes
        print("  archiveint.dll:", engine.ArchiveintReader.available(), "| ANSI code page:",
              ctypes.windll.kernel32.GetACP() if os.name == "nt" else "-")
        if engine.ArchiveintReader.available():      # 내장 DLL: 시스템 언어와 상관없이 한글 이름
            for fmt, method in (("zip", "deflate"), ("7z", "lzma2"), ("tar.xz", "")):
                arc = engine.create([src], d / f"ai.{fmt}", engine.CreateOptions(fmt, method or "deflate", 6))[0]
                r = engine.ArchiveintReader(arc)
                assert any(e.name == "자료/보고서.txt" for e in r.entries), (fmt, [e.name for e in r.entries])
                e = next(e for e in r.entries if e.name == "자료/보고서.txt")
                with r.open_entry(e) as f:
                    first = f.read()
                assert first == (src / "보고서.txt").read_bytes(), fmt
                out_dir = d / f"ai-{fmt.replace('.', '-')}"
                _, pairs = engine.plan_extract(r, out_dir, mode="here")
                r.extract(pairs)
                assert (out_dir / "자료" / "보고서.txt").read_bytes() == first, fmt
            assert isinstance(engine.libarchive_reader(outs[0]), engine.ArchiveintReader)
            # 이름을 바이트로만 적는 형식(ISO Rock Ridge): 한국어 Windows에서 만든 CP949 이름을 판별해야 한다
            iso_src = d / "iso"
            (iso_src / "자료").mkdir(parents=True)
            (iso_src / "자료" / "한글 문서.txt").write_bytes(b"iso")
            iso = d / "t.iso"
            mk = subprocess.run([engine.bsdtar(), "--format", "iso9660", "-cf", str(iso), "자료"], cwd=iso_src,
                                capture_output=True)
            if mk.returncode == 0 and _acp_has_hangul():
                r = engine.open_archive(iso)
                assert isinstance(r, engine.ArchiveintReader)
                assert "자료/한글 문서.txt" in [e.name for e in r.entries], [e.name for e in r.entries]
                e = next(e for e in r.entries if e.name == "자료/한글 문서.txt")
                assert r.read_bytes(e) == b"iso"
        import gzip
        g = d / "notes.txt.gz"
        g.write_bytes(gzip.compress(b"hello"))
        out = engine.extract_all(g, d / "g")
        assert (out / "notes.txt").read_bytes() == b"hello"


def test_rar_helper():
    """RAR 도우미(zipsa-rar.exe, rardecode): 목록·한글 이름·미리 보기·풀기·체크섬 오류."""
    if not engine.rar_helper():
        print("  zipsa-rar helper not built — skipped")
        return
    from zipsa_app.rar4_store import make_rar4
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        p = d / "t.rar"
        p.write_bytes(make_rar4({"자료/한글 문서.txt": "안녕 rar".encode(), "日本語.txt": b"jp" * 1000}, ["자료"]))
        r = engine.open_archive(p)
        assert isinstance(r, engine.RarReader), type(r)
        assert [e.name for e in r.entries] == ["자료", "자료/한글 문서.txt", "日本語.txt"], [e.name for e in r.entries]
        assert r.read_bytes(r.entries[1]) == "안녕 rar".encode()
        _, pairs = engine.plan_extract(r, d / "out", mode="here")
        got = []
        written = r.extract(pairs, progress=lambda done, total, name: got.append(done))
        assert len(written) == 2 and got, (written, got)
        assert (d / "out" / "자료" / "한글 문서.txt").read_bytes() == "안녕 rar".encode()
        assert (d / "out" / "日本語.txt").read_bytes() == b"jp" * 1000
        assert not list((d / "out").rglob("*.zipsa-part"))
        bad = bytearray(p.read_bytes())          # 내용 한 바이트를 바꾸면 체크섬 오류로 알려야 한다
        i = bad.index("안녕 rar".encode())
        bad[i] ^= 0xFF
        (d / "bad.rar").write_bytes(bytes(bad))
        r2 = engine.open_archive(d / "bad.rar")
        _, pairs = engine.plan_extract(r2, d / "out2", mode="here")
        try:
            r2.extract(pairs)
            raise AssertionError("checksum error not reported")
        except engine.ArchiveError as e:
            assert "checksum" in str(e), e
        assert not list((d / "out2").rglob("*.zipsa-part"))


def test_rar_passwords():
    """WinRAR 7로 만든 암호 RAR5(tests/data): 내용 암호·이름 암호·한글 비밀번호·나눠진 RAR(part2부터 열기)."""
    if not engine.rar_helper():
        print("  zipsa-rar helper not built — skipped")
        return
    data = Path(__file__).parent / "data"
    big = "집사 RAR 시험 " * 4000
    for name, pw in (("pw_data.rar", "abc123"), ("pw_head.rar", "abc123"),
                     ("pw_korean.rar", "집사테스트1!"), ("pw_split.part2.rar", "abc123")):
        p = data / name
        try:                                     # 비밀번호 없이: 이름 암호는 바로 묻고, 내용 암호는 목록은 보인다
            r = engine.open_archive(p)
            assert r.needs_password and name != "pw_head.rar", name
        except engine.PasswordRequired:
            assert name == "pw_head.rar", name
        try:                                     # 틀린 비밀번호
            r = engine.open_archive(p, "wrong")
            assert not r.check_password(), name
        except engine.WrongPassword:
            pass
        r = engine.open_archive(p, pw)           # 맞는 비밀번호
        assert r.check_password() and r.test() == [], name
        files = sorted(e.name for e in r.entries if not e.is_dir)
        assert files == sorted(["자료/한글.txt", "자료/큰파일.txt", "자료/하위/日本語.txt"]), (name, files)
        with tempfile.TemporaryDirectory() as d:
            _, pairs = engine.plan_extract(r, Path(d), mode="here")
            r.extract(pairs)
            assert (Path(d) / "자료" / "한글.txt").read_text("utf-8") == "안녕 집사", name
            assert (Path(d) / "자료" / "하위" / "日本語.txt").read_text("utf-8") == "こんにちは", name
            assert (Path(d) / "자료" / "큰파일.txt").read_text("utf-8") == big, name
        try:
            engine.verify([p], "wrong")
            raise AssertionError("verify accepted a wrong password: " + name)
        except (engine.WrongPassword, engine.PasswordRequired):
            pass


def test_qa_regressions():
    """형식 검수(tools/qa_formats.py·qa_edge.py)에서 찾아 고친 것들."""
    import io, tarfile, gzip, zipfile
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        # 1) 이름 인코딩을 안 적는 ustar TAR에 CP949 바이트 이름(한국어 Windows tar.exe가 이렇게 만든다)
        p = d / "cp949.tar"
        raw = "자료/보고서.txt".encode("cp949")
        with open(p, "wb") as f:
            ti = tarfile.TarInfo(raw.decode("utf-8", "surrogateescape"))
            ti.size = 2
            tf = tarfile.open(fileobj=f, mode="w", format=tarfile.USTAR_FORMAT, encoding="utf-8",
                              errors="surrogateescape")
            tf.addfile(ti, io.BytesIO(b"ok"))
            tf.close()
        r = engine.open_archive(p)
        assert [e.name for e in r.entries] == ["자료/보고서.txt"], [e.name for e in r.entries]
        _, pairs = engine.plan_extract(r, d / "x1", mode="here")
        r.extract(pairs)
        r.close()
        assert (d / "x1" / "자료" / "보고서.txt").read_bytes() == b"ok"
        # 2) 0바이트 파일은 알아들을 수 있는 오류
        (d / "empty.zip").write_bytes(b"")
        try:
            engine.open_archive(d / "empty.zip")
            raise AssertionError("empty file opened")
        except engine.ArchiveError as e:
            assert "empty" in str(e)
        # 3) 압축된 TAR 중간 손상은 검사에서 찾고, 잘린 파일은 ArchiveError
        src = d / "src"
        src.mkdir()
        (src / "a.bin").write_bytes(os.urandom(300_000))
        (src / "b.txt").write_bytes(b"zipsa " * 50000)
        tgz = engine.create([src], d / "t.tar.gz", engine.CreateOptions("tar.gz", "deflate", 6))[0]
        b = bytearray(tgz.read_bytes())
        for i in range(len(b) // 2, len(b) // 2 + 64):
            b[i] ^= 0x5A
        (d / "flip.tar.gz").write_bytes(bytes(b))
        assert engine.verify([d / "flip.tar.gz"]), "damaged tar.gz passed verify"
        assert not engine.verify([tgz])
        (d / "cut.tar.gz").write_bytes(tgz.read_bytes()[: len(b) * 6 // 10])
        try:
            engine.extract_all(d / "cut.tar.gz", d / "x3", mode="here")
            raise AssertionError("truncated tar.gz extracted")
        except engine.ArchiveError:
            pass
        assert not list((d / "x3").rglob("*.zipsa-part")) if (d / "x3").exists() else True
        # 4) 빈 폴더에 풀 때(빠른 길)와 이미 있는 폴더에 풀 때(겹침 확인) 모두 같은 이름 두 개를 지킨다
        z = d / "dup.zip"
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            with zipfile.ZipFile(z, "w") as zf:
                zf.writestr("x/dup.txt", b"1")
                zf.writestr("x/dup.txt", b"2")
                zf.writestr("x/Dup.TXT", b"3")
        for dest in (d / "new-folder", d):
            r = engine.open_archive(z)
            _, pairs = engine.plan_extract(r, dest, mode="here")
            w = r.extract(pairs)
            r.close()
            assert len(w) == 3 and len({str(x).lower() for x in w}) == 3, w
        # 5) 7z 빠른 쓰기에도 위험한 이름은 py7zr 검사로 넘어간다
        assert engine._safe_arcname("자료/a.txt")
        assert not engine._safe_arcname("../a.txt") and not engine._safe_arcname("C:/a") \
            and not engine._safe_arcname("/a")


def test_installer_unregister_matches_shell():
    """제거 프로그램(zipsa.nsi)이 지우는 확장자와 앱(shell.py)이 등록하는 확장자가 같아야 메뉴가 남지 않는다.
    제거 프로그램은 실행 중 확인 때 exe를 지우면 안 된다(그 exe로 --unregister-shell을 부른다)."""
    import re
    from zipsa_app import shell
    nsi = (Path(__file__).resolve().parents[1] / "packaging" / "installer" / "zipsa.nsi").read_text("utf-8")
    exts = set(re.findall(r'!insertmacro ZipsaUnregExt "(\.[^"]+)"', nsi))
    assert exts == set(shell.ARCHIVE_EXTS), (set(shell.ARCHIVE_EXTS) ^ exts)
    body = nsi.split("Function un.EnsureNotRunning", 1)[1].split("FunctionEnd", 1)[0]
    assert "Delete " not in body, "un.EnsureNotRunning must not delete the exe"
    sec = nsi.split('Section "Uninstall"', 1)[1]
    assert sec.index("--unregister-shell") < sec.index('Delete "$INSTDIR\\${EXE}"')


def test_single_instance_lock():
    from zipsa_app import app
    if sys.platform == "win32":
        assert app.become_primary() is True
        r = subprocess.run([sys.executable, "-c", "from zipsa_app import app; print(app.become_primary())"],
                           cwd=str(Path(__file__).resolve().parents[1]), capture_output=True, text=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        assert r.stdout.strip() == "False", r.stdout + r.stderr


def test_windows_show_without_errors():
    """창·대화상자를 실제로 띄워 이벤트 처리 중 예외(예: 제목 표시줄 색 필터)가 없는지."""
    import subprocess
    code = r"""
import sys, os, tempfile, pathlib
os.environ["APPDATA"] = tempfile.mkdtemp()
errs = []
sys.excepthook = lambda *a: errs.append(a[1])
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer
app = QApplication([])
from zipsa_app import common
common.CONFIG_DIR = pathlib.Path(os.environ["APPDATA"]) / "Zipsa"
from zipsa_app.ui import theme; theme.apply(app)
from zipsa_app import app as za
a = za.ZipsaApp(app)
w = a.main_window(); w.show()
a.cfg["recent"] = [sys.argv[1]]; w.show_home()
w.open_archive(sys.argv[1])
QTimer.singleShot(300, lambda: a.compress_dialog([sys.argv[1]], w))
def done():
    print("ERRS", len(errs), [repr(e) for e in errs][:3], flush=True)
    os._exit(0)                       # 뒤처리 스레드와 상관없이 결과만 보고 끝냄
QTimer.singleShot(1500, done)
app.exec()
"""
    with tempfile.TemporaryDirectory() as d:
        z = Path(d) / "t.zip"
        import zipfile
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("가.txt", "x")
        out = subprocess.run([sys.executable, "-c", code, str(z)], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", cwd=ROOT, timeout=60)
    assert "ERRS 0 " in out.stdout, out.stdout + out.stderr


def test_folder_mode_unwraps_single_folder():
    """이름 폴더로 풀 때, 안이 폴더 하나로 싸여 있으면 겹치지 않게 내용만 넣는다."""
    def tree(p: Path):
        return sorted(str(x.relative_to(p)).replace("\\", "/") for x in p.rglob("*"))
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        cases = {
            "받은자료.zip": {"받은자료/계약서.txt": "a", "받은자료/첨부/사진.txt": "b"},   # 같은 이름 폴더
            "보고.zip": {"2026 보고서/본문.txt": "a", "2026 보고서/표/1.csv": "b"},     # 다른 이름 폴더
            "여럿.zip": {"a.txt": "a", "폴더/b.txt": "b"},                              # 맨 위가 여럿
            "하나.zip": {"문서.txt": "a"},                                              # 파일 하나
        }
        for zname, files in cases.items():
            z = d / zname
            with zipfile.ZipFile(z, "w") as zf:
                for n, t in files.items():
                    zf.writestr(n, t)
        out = {}
        for mode in ("folder", "smart", "here"):
            for zname in cases:
                dest = d / mode / zname
                dest.mkdir(parents=True)
                engine.extract_all(d / zname, dest, mode=mode)
                out[mode, zname] = tree(dest)
        assert out["folder", "받은자료.zip"] == ["받은자료", "받은자료/계약서.txt", "받은자료/첨부", "받은자료/첨부/사진.txt"]
        assert out["folder", "보고.zip"] == ["보고", "보고/본문.txt", "보고/표", "보고/표/1.csv"]
        assert out["folder", "여럿.zip"] == ["여럿", "여럿/a.txt", "여럿/폴더", "여럿/폴더/b.txt"]
        assert out["folder", "하나.zip"] == ["하나", "하나/문서.txt"]
        # 똑똑하게: 폴더 하나면 그 폴더 그대로, 여럿이면 이름 폴더 (바뀌지 않음)
        assert out["smart", "보고.zip"][0] == "2026 보고서"
        assert out["smart", "여럿.zip"][0] == "여럿"
        # 그대로: 껍데기 폴더도 그대로 둠 (바뀌지 않음)
        assert out["here", "받은자료.zip"][0] == "받은자료" and "받은자료/첨부/사진.txt" in out["here", "받은자료.zip"]


def test_extract_verbs_modes():
    """탐색기 풀기 메뉴: 여기에(설정 따름)·그대로(here)·이름 폴더(folder). 메뉴 등록 목록과 명령 처리가 맞는지."""
    code = r"""
import sys, os, tempfile, pathlib
os.environ["APPDATA"] = tempfile.mkdtemp()
from PySide6.QtWidgets import QApplication
app = QApplication([])
from zipsa_app import common
common.CONFIG_DIR = pathlib.Path(os.environ["APPDATA"]) / "Zipsa"
from zipsa_app import app as za
a = za.ZipsaApp(app)
got = []
a.extract_flow = lambda path, dest, mode, *x, **k: got.append(mode)
for v in ("--extract-here", "--extract-exact", "--extract-folder"):
    a.handle([v, "C:/x/t.zip"])
print("MODES", ",".join(got), flush=True)
os._exit(0)
"""
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         encoding="utf-8", errors="replace", cwd=ROOT, timeout=60)
    assert "MODES smart,here,folder" in out.stdout, out.stdout + out.stderr
    src = (ROOT / "zipsa_app" / "shell.py").read_text("utf-8")
    assert "--extract-exact" in src and '_delete_tree(root, base + "\\\\shell")' in src


if __name__ == "__main__":
    for n, fn in list(globals().items()):
        if n.startswith("test_"):
            fn()
            print("ok", n)

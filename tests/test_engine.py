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


if __name__ == "__main__":
    for n, fn in list(globals().items()):
        if n.startswith("test_"):
            fn()
            print("ok", n)

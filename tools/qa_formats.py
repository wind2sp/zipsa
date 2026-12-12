r"""형식 검수: 다른 도구(WinRAR · Windows tar.exe · PowerShell · .NET · makecab · Python)로 만든 압축 파일을
집사로 열기 → 목록 → 미리 보기 → 풀기 → 원본과 바이트 비교 → 검사(verify) 까지 해 보고 표로 보여 준다.
그다음 집사가 만든 파일을 다른 도구(tar.exe·.NET·WinRAR)로 열어 본다.

    python tools/qa_formats.py [작업 폴더]

없는 도구는 건너뛰고 '건너뜀'으로 적는다. 결과 표는 표준 출력으로."""
from __future__ import annotations

import gzip
import bz2
import lzma
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from zipsa_app import engine  # noqa: E402
from compression import zstd  # noqa: E402

NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
TAR = r"C:\Windows\System32\tar.exe"
RAR = r"C:\Program Files\WinRAR\Rar.exe"
WINRAR = r"C:\Program Files\WinRAR\WinRAR.exe"
PWSH = shutil.which("pwsh") or shutil.which("powershell")

FILES = {
    "자료/보고서 최종.txt": ("집사 형식 검수 문서입니다. " * 40000).encode("utf-8"),
    "자료/사진/風景.bin": os.urandom(300_000),
    "자료/빈 파일.txt": b"",
    "자료/깊은/a/b/c/d/e/f/g/h/깊은 파일.txt": "깊은 곳".encode("utf-8"),
    "자료/emoji 😀.txt": b"emoji",
    "자료/Ünïcödé.txt": "accents".encode("utf-8"),
    "자료/README": b"no extension",
}
EMPTY_DIR = "자료/빈 폴더"
# Windows tar.exe·makecab은 이모지처럼 시스템 코드 페이지에 없는 이름에서 멈추거나 못 넣는다(Windows 도구의 한계)
FILES_ANSI = {n: d for n, d in FILES.items() if "😀" not in n and "Ü" not in n}
PREVIEW = "자료/보고서 최종.txt"


def make_tree(base: Path, files: dict | None = None) -> Path:
    for n, data in (files or FILES).items():
        p = base.joinpath(*n.split("/"))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    base.joinpath(*EMPTY_DIR.split("/")).mkdir(parents=True, exist_ok=True)
    return base


def run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, creationflags=NOWIN, timeout=600)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).decode("utf-8", "replace").strip()[:200] or f"exit {r.returncode}")


def ps(script: str, cwd: Path):
    run([PWSH, "-NoProfile", "-NonInteractive", "-Command", script], cwd=cwd)


# ------------------------------------------------------------------ 다른 도구로 만들기
def makers(src: Path, src_ansi: Path, out: Path):
    """(이름, 만드는 함수) — 함수는 만든 파일 경로를 돌려준다. src 안에 '자료' 폴더가 있다."""
    def tar(fmt_args, name):
        def f():
            p = out / name
            run([TAR, *fmt_args, "-cf", str(p), "자료"], cwd=src_ansi)
            return p
        return f

    def rar(args, name):
        def f():
            p = out / name
            run([RAR, "a", "-idq", *args, str(p), "자료"], cwd=src)
            if p.exists():
                return p
            return sorted(out.glob(name.replace(".rar", ".part*1.rar")))[0]   # part1 또는 part01
        return f

    def py_zip_cp949():
        p = out / "zip-cp949-old.zip"            # 옛 알집·한국어 Windows처럼 UTF-8 표시 없이 CP949 이름
        orig = zipfile.ZipInfo._encodeFilenameFlags
        zipfile.ZipInfo._encodeFilenameFlags = lambda self: (self.filename.encode("cp437"), self.flag_bits & ~0x800)
        try:
            with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
                for n, data in FILES.items():
                    try:
                        z.writestr(n.encode("cp949").decode("cp437"), data)
                    except UnicodeEncodeError:
                        pass                 # CP949에 없는 글자(이모지 등)는 옛 도구도 못 넣는다
        finally:
            zipfile.ZipInfo._encodeFilenameFlags = orig
        return p

    def ps_compress():
        p = out / "zip-powershell.zip"
        ps(f"Compress-Archive -Path '자료' -DestinationPath '{p}' -Force", src)
        return p

    def dotnet_zip():
        p = out / "zip-dotnet.zip"
        ps(f"Add-Type -AssemblyName System.IO.Compression.FileSystem; "
           f"[IO.Compression.ZipFile]::CreateFromDirectory('{src / '자료'}', '{p}', 'Optimal', $true)", src)
        return p

    def winrar_zip():
        p = out / "zip-winrar.zip"
        run([WINRAR, "a", "-afzip", "-ibck", "-r", "-ep1", str(p), str(src / "자료")], cwd=src)
        return p

    def cab():
        p = out / "cab-makecab.cab"
        ddf = out / "cab.ddf"
        win = lambda x: str(x).replace("/", "\\")
        lines = [".OPTION EXPLICIT", f".Set CabinetNameTemplate={p.name}", f".Set DiskDirectoryTemplate={win(out)}",
                 ".Set Cabinet=on", ".Set Compress=on", ".Set CompressionType=MSZIP", ".Set MaxDiskSize=0",
                 ".Set UniqueFiles=OFF"]
        for n, data in FILES_ANSI.items():
            if data:                           # makecab은 빈 파일을 넣지 않는다
                lines.append(f'"{win(src_ansi / n)}" "{win(n)}"')
        import locale
        ddf.write_bytes(("\r\n".join(lines) + "\r\n").encode(locale.getencoding(), "replace"))
        run(["makecab", "/F", str(ddf)], cwd=out)
        return p

    def single(name, opener):
        def f():
            p = out / name
            with opener(p, "wb") as w:
                w.write(FILES[PREVIEW])
            return p
        return f

    have_tar = Path(TAR).is_file()
    have_rar = Path(RAR).is_file()
    yield "ZIP · tar.exe", tar(["--format", "zip"], "zip-tar.zip") if have_tar else None
    yield "ZIP · PowerShell Compress-Archive", ps_compress if PWSH else None
    yield "ZIP · .NET ZipFile", dotnet_zip if PWSH else None
    yield "ZIP · WinRAR", winrar_zip if Path(WINRAR).is_file() else None
    yield "ZIP · 옛 CP949 이름", py_zip_cp949
    yield "7z · tar.exe", tar(["--format", "7zip"], "7z-tar.7z") if have_tar else None
    yield "RAR5 · WinRAR 기본", rar(["-ma5"], "rar5.rar") if have_rar else None
    yield "RAR5 · 솔리드 최고", rar(["-ma5", "-s", "-m5"], "rar5-solid.rar") if have_rar else None
    yield "RAR5 · 저장만(-m0)", rar(["-ma5", "-m0"], "rar5-store.rar") if have_rar else None
    yield "RAR5 · 복구 레코드", rar(["-ma5", "-rr5%"], "rar5-rr.rar") if have_rar else None
    yield "RAR5 · 나눠짐 100KB", rar(["-ma5", "-v100k"], "rar5-vol.rar") if have_rar else None
    yield "RAR5 · 이름 암호", rar(["-ma5", "-hpqa-pass"], "rar5-hp.rar") if have_rar else None
    yield "TAR (pax)", tar(["--format", "pax"], "t-pax.tar") if have_tar else None
    yield "TAR (ustar)", tar(["--format", "ustar"], "t-ustar.tar") if have_tar else None
    yield "TAR.GZ", tar(["-z"], "t.tar.gz") if have_tar else None
    yield "TAR.BZ2", tar(["-j"], "t.tar.bz2") if have_tar else None
    yield "TAR.XZ", tar(["-J"], "t.tar.xz") if have_tar else None
    yield "TAR.ZST", tar(["--zstd"], "t.tar.zst") if have_tar else None
    yield "TGZ 확장자", tar(["-z"], "t.tgz") if have_tar else None
    yield "CPIO", tar(["--format", "cpio"], "t.cpio") if have_tar else None
    yield "ISO (Joliet)", tar(["--format", "iso9660", "--options", "iso9660:joliet"], "t.iso") if have_tar else None
    yield "XAR", tar(["--format", "xar"], "t.xar") if have_tar else None
    yield "CAB · makecab", cab
    yield "GZ 파일 하나", single("보고서.txt.gz", gzip.open)
    yield "BZ2 파일 하나", single("보고서.txt.bz2", bz2.open)
    yield "XZ 파일 하나", single("보고서.txt.xz", lzma.open)
    yield "ZST 파일 하나", single("보고서.txt.zst", zstd.open)


# ------------------------------------------------------------------ 집사로 열어 보기
def _cp949_ok(n: str) -> bool:
    try:
        n.encode("cp949")
        return True
    except UnicodeEncodeError:
        return False


ANSI_LABELS = ("tar.exe", "TAR", "TGZ", "CPIO", "ISO", "XAR", "CAB")


def check(path: Path, password: str | None = None, files: dict | None = None) -> dict:
    files = files or FILES
    t0 = time.time()
    res = {"reader": "", "list": "", "preview": "", "extract": "", "verify": "", "note": []}
    r = engine.open_archive(path, password)
    res["reader"] = type(r).__name__
    names = {e.name for e in r.entries if not e.is_dir}
    single = len(r.entries) == 1 and isinstance(r, engine.SingleReader)
    expect = {n for n in files if "cp949" not in path.name or _cp949_ok(n)}
    if single:
        res["list"] = "ok"
    else:
        missing = expect - names
        extra = names - expect
        cab_empty = path.suffix == ".cab" and missing == {"자료/빈 파일.txt"}
        res["list"] = "ok" if not missing and not extra else ("ok*" if cab_empty else f"빠짐 {sorted(missing)[:3]} 더 {sorted(extra)[:3]}")
        if cab_empty:
            res["note"].append("makecab이 빈 파일을 안 넣음")
        if not any(e.is_dir and e.name == EMPTY_DIR for e in r.entries):
            res["note"].append("빈 폴더 없음(형식/도구 한계)")
    pe = next((e for e in r.entries if not e.is_dir and (single or e.name == PREVIEW)), None)
    if pe is not None:
        res["preview"] = "ok" if r.read_bytes(pe, 4096) == FILES[PREVIEW][:4096] else "다름"
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        _, pairs = engine.plan_extract(r, d, mode="here")
        r.extract(pairs)
        bad = []
        if single:
            got = next(d.iterdir())
            if got.read_bytes() != FILES[PREVIEW]:
                bad.append(got.name)
        else:
            for n, data in files.items():
                if n not in names:
                    continue
                p = d.joinpath(*n.split("/"))
                if not p.is_file() or p.read_bytes() != data:
                    bad.append(n)
        res["extract"] = "ok" if not bad else f"다름 {bad[:3]}"
        leftovers = [x.name for x in d.rglob("*.zipsa-part")]
        if leftovers:
            res["note"].append(f"임시 파일 남음 {leftovers[:2]}")
    if hasattr(r, "close"):
        r.close()
    v = engine.verify([path], password)
    res["verify"] = "ok" if not v else f"문제 {v[:1]}"
    res["time"] = f"{time.time() - t0:.1f}s"
    return res


# ------------------------------------------------------------------ 집사가 만든 것을 다른 도구로
def reverse_checks(src: Path, src_ansi: Path, out: Path):
    rows = []
    rows += _reverse(src_ansi, out, "ansi-", FILES_ANSI, tools=("tar.exe",))
    rows += _reverse(src, out, "", FILES, tools=(".NET", "WinRAR"))
    return rows


def _reverse(src: Path, out: Path, prefix: str, files: dict, tools):
    rows = []
    for fmt, method, pw in (("zip", "deflate", ""), ("zip", "zstd", ""), ("zip", "deflate", "qa-pass"),
                            ("7z", "lzma2", ""), ("7z", "lzma2", "qa-pass"), ("tar.gz", "deflate", ""),
                            ("tar.xz", "deflate", ""), ("tar.zst", "deflate", "")):
        name = f"{prefix}zipsa-{fmt}-{method}{'-pw' if pw else ''}.{fmt}"
        opts = engine.CreateOptions(fmt, method, 6, password=pw or None)
        arc = engine.create([src / "자료"], out / name, opts)[0]
        results = []
        # Windows tar.exe (libarchive)
        if "tar.exe" in tools and Path(TAR).is_file():
            with tempfile.TemporaryDirectory() as d:
                r = subprocess.run([TAR, "-xf", str(arc), "-C", d], capture_output=True, creationflags=NOWIN,
                                   input=(pw + "\n").encode() if pw else None)
                ok = r.returncode == 0 and _same(Path(d), files)
                results.append(("tar.exe", "ok" if ok else "못 엶" if r.returncode else "내용 다름"))
        # .NET ZipFile (ZIP, 비밀번호 없는 것만)
        if ".NET" in tools and fmt == "zip" and not pw and PWSH:
            with tempfile.TemporaryDirectory() as d:
                try:
                    ps(f"Add-Type -AssemblyName System.IO.Compression.FileSystem; "
                       f"[IO.Compression.ZipFile]::ExtractToDirectory('{arc}', '{d}')", out)
                    results.append((".NET", "ok" if _same(Path(d), files) else "내용 다름"))
                except RuntimeError as e:
                    results.append((".NET", "못 엶" + (" (Zstandard 미지원)" if method == "zstd" else f": {e}"[:60])))
        # WinRAR (ZIP·7z·TAR 계열을 풀 수 있다)
        if "WinRAR" in tools and Path(WINRAR).is_file():
            with tempfile.TemporaryDirectory() as d:
                args = [WINRAR, "x", "-ibck", "-inul", "-y"] + ([f"-p{pw}"] if pw else ["-p-"]) + [str(arc), d + "\\"]
                r = subprocess.run(args, capture_output=True, creationflags=NOWIN, timeout=600)
                ok = _same(Path(d), files)
                results.append(("WinRAR", "ok" if ok else f"못 엶/다름 (exit {r.returncode})"))
        rows.append((name, results))
    return rows


def _same(d: Path, files: dict) -> bool:
    for n, data in files.items():
        p = d.joinpath(*n.split("/"))
        if not p.is_file() or p.read_bytes() != data:
            return False
    return True


def main() -> int:
    work = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="zipsa-qa-"))
    src, out = work / "src", work / time.strftime("out-%H%M%S")
    shutil.rmtree(work / "src", ignore_errors=True)
    shutil.rmtree(work / "out", ignore_errors=True)
    make_tree(src)
    src_ansi = work / "src_ansi"
    shutil.rmtree(src_ansi, ignore_errors=True)
    make_tree(src_ansi, FILES_ANSI)
    out.mkdir(parents=True)
    print(f"작업 폴더: {work}\n")
    print("| 형식 · 만든 도구 | 읽은 방법 | 목록 | 미리 보기 | 풀기·비교 | 검사 | 시간 | 참고 |")
    print("|---|---|---|---|---|---|---|---|")
    fails = 0
    for label, maker in makers(src, src_ansi, out):
        if maker is None:
            print(f"| {label} | 건너뜀(도구 없음) | | | | | | |")
            continue
        try:
            p = maker()
        except Exception as e:
            print(f"| {label} | 만들기 실패: {str(e)[:80]} | | | | | | |")
            continue
        pw = "qa-pass" if "hp" in p.name else None
        try:
            r = check(p, pw, FILES_ANSI if any(k in label for k in ANSI_LABELS) else FILES)
            ok = all(r[k].startswith("ok") for k in ("list", "preview", "extract", "verify"))
            fails += not ok
            print(f"| {label} | {r['reader']} | {r['list']} | {r['preview']} | {r['extract']} | {r['verify']} | "
                  f"{r['time']} | {'; '.join(r['note'])} |")
        except Exception as e:
            fails += 1
            print(f"| {label} | 오류 {type(e).__name__}: {str(e)[:100]} | | | | | | |")
    print("\n집사가 만든 파일을 다른 도구로 풀기\n")
    print("| 집사가 만든 파일 | 결과 |")
    print("|---|---|")
    for name, results in reverse_checks(src, src_ansi, out):
        print(f"| {name} | {' · '.join(f'{t}: {s}' for t, s in results)} |")
    print(f"\n문제 {fails}건")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())

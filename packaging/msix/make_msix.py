"""Microsoft Store용 MSIX 만들기 (Windows 전용).

먼저:   python build.py                 → dist\\Zipsa\\ (zip 빌드와 같은 앱 폴더)
그다음: python packaging\\msix\\make_msix.py [--name ... --publisher ... --publisher-display-name ...]
결과:   dist\\Zipsa-<버전>.msix         (서명하지 않음. Store에 올리면 Microsoft가 서명한다)

- 패키지 이름·게시자는 store_identity.json(또는 명령줄)에서 가져온다. 값은 Partner Center › 제품 관리 › 제품 ID.
- 버전은 zipsa_app.__version__ + ".0" (Store는 네 자리, 마지막은 0이어야 함).
- 아이콘(Assets\\*.png)은 assets/make_icon.py의 그림으로 만든다. 40px 이하는 픽셀을 맞춘 단순한 작은 그림.
- Windows 11 새 오른쪽 클릭 메뉴용 Zipsa\\ZipsaShell.dll을 shellext\\zipsa_shell.cpp에서 MSVC로 빌드해 넣는다.
- 필요: Windows 10/11 SDK의 makeappx.exe·makepri.exe (C:\\Program Files (x86)\\Windows Kits\\10\\bin\\<버전>\\x64),
        Visual Studio 2022(Build Tools)의 C++ 데스크톱 개발 도구(vcvars64.bat).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import string
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)   # 콘솔 창을 띄우지 않는다
APP_DIR = ROOT / "dist" / "Zipsa"
WORK = ROOT / "build" / "msix"
LAYOUT = WORK / "layout"
PRI_STAGE = WORK / "pri"
SHELL_BUILD = WORK / "shellext"
LEGAL = ("LICENSE", "NOTICE", "THIRD_PARTY_NOTICES.md")
MAX_TESTED = "10.0.26100.0"
SCALES = (100, 125, 150, 200, 400)
TARGET_SIZES = (16, 24, 32, 48, 256)
LANGS = {"ko-KR": "ko", "en-US": "en", "ja-JP": "ja", "zh-CN": "zh"}
# 매니페스트와 shellext/zipsa_shell.cpp의 __declspec(uuid(...))가 같아야 한다
CLSID_EXTRACT = "3c8c2bcc-abfb-4a38-ae50-6bd200653739"
CLSID_COMPRESS = "0a341a65-b88c-467d-a4a5-980c3609e1d6"
SHELL_STRINGS = ("compress_menu", "quick_zip", "compress_dialog", "smallest", "extract_menu", "extract_here",
                 "extract_exact", "extract_folder", "open", "check")

# 시작 메뉴·설정에 보이는 설명 (언어별). 이름은 store_identity.json의 DisplayName (Partner Center에서 예약한 이름)
DESCRIPTIONS = {
    "ko-KR": "광고 없는 무료 압축 프로그램",
    "en-US": "A free archiver with no ads",
    "ja-JP": "広告のない無料の圧縮ソフト",
    "zh-CN": "无广告的免费压缩软件",
}


def fail(msg: str) -> None:
    print("make_msix: " + msg, file=sys.stderr)
    sys.exit(1)


def _text(b: bytes) -> str:      # makepri는 UTF-16, makeappx·cl은 콘솔 코드 페이지로 쓴다
    if b.count(b"\0") > len(b) // 4:
        return b.decode("utf-16-le", "replace")
    return b.decode("mbcs" if sys.platform == "win32" else "utf-8", "replace")


def run(cmd, what: str, **kw) -> None:
    r = subprocess.run(cmd, capture_output=True, creationflags=NOWIN, **kw)
    if r.returncode != 0:
        print(_text(r.stdout)[-6000:], _text(r.stderr)[-3000:], sep="\n", file=sys.stderr)
        fail(f"{what} failed (exit {r.returncode})")


# ------------------------------------------------------------------ SDK·컴파일러
def sdk_tool(name: str) -> Path:
    base = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Windows Kits" / "10" / "bin"

    def ver(p: Path):
        return tuple(int(x) for x in re.findall(r"\d+", p.parent.parent.name))
    found = sorted(base.glob(rf"10.*\x64\{name}"), key=ver, reverse=True)
    if not found:
        fail(f"{name} not found under {base}\\<version>\\x64.\n"
             "  Install the Windows 10/11 SDK (Visual Studio Installer › Individual components › Windows SDK,\n"
             "  or https://developer.microsoft.com/windows/downloads/windows-sdk/) and run again.")
    return found[0]


def vcvars() -> Path:
    pf86 = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
    vswhere = pf86 / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
    if vswhere.is_file():
        r = subprocess.run([str(vswhere), "-latest", "-products", "*", "-requires",
                            "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"],
                           capture_output=True, text=True, creationflags=NOWIN)
        for line in r.stdout.splitlines():
            p = Path(line.strip()) / "VC" / "Auxiliary" / "Build" / "vcvars64.bat"
            if p.is_file():
                return p
    for root in (pf86, Path(os.environ.get("ProgramFiles", r"C:\Program Files"))):
        for p in sorted((root / "Microsoft Visual Studio").glob(r"20*\*\VC\Auxiliary\Build\vcvars64.bat"), reverse=True):
            return p
    fail("vcvars64.bat not found. Install Visual Studio 2022 Build Tools with 'Desktop development with C++'.")


# ------------------------------------------------------------------ 식별 정보
def identity(args) -> dict:
    ident = json.loads((HERE / "store_identity.json").read_text("utf-8"))
    for key, val in (("Name", args.name), ("Publisher", args.publisher),
                     ("PublisherDisplayName", args.publisher_display_name)):
        if val:
            ident[key] = val
    if not re.fullmatch(r"[-.A-Za-z0-9]{3,50}", ident["Name"]):
        fail(f"Identity Name {ident['Name']!r}: 3–50 letters, digits, '-' or '.'")
    if not ident["Publisher"].startswith("CN="):
        fail(f"Publisher {ident['Publisher']!r} must be a distinguished name such as CN=...")
    names = ident.get("DisplayName") or {}
    if isinstance(names, str):
        names = {lang: names for lang in LANGS}
    ident["DisplayName"] = {lang: names.get(lang) or names.get("en-US") or "Zipsa" for lang in LANGS}
    return ident


def package_version() -> str:
    sys.path.insert(0, str(ROOT))
    from zipsa_app import __version__
    nums = [int(x) for x in __version__.split(".")][:3]
    nums += [0] * (3 - len(nums))
    return ".".join(str(n) for n in nums) + ".0"


def locale(code: str) -> dict:
    return json.loads((ROOT / "zipsa_app" / "locales" / f"{code}.json").read_text("utf-8"))


def archive_exts() -> tuple[str, ...]:
    sys.path.insert(0, str(ROOT))
    from zipsa_app.shell import ARCHIVE_EXTS
    return ARCHIVE_EXTS


# ------------------------------------------------------------------ 아이콘
def icon_painter():
    """assets/make_icon.py와 같은 크기별 그림: 128px+ 큰 그림, 41–127px 중간 그림, 40px 이하 픽셀 그림."""
    sys.path.insert(0, str(ROOT / "assets"))
    import make_icon as mi
    big = Image.open(ROOT / "assets" / "app_1024.png").convert("RGBA")
    mid = mi.draw("mid", mid_tag=mi.MID_TAG)
    pixel_sizes = (16, 20, 24, 32, 40)
    cache: dict[int, Image.Image] = {}

    def icon(n: int) -> Image.Image:
        if n not in cache:
            if n <= 40:
                cache[n] = mi.draw_px(min(pixel_sizes, key=lambda s: (abs(s - n), -s))).resize((n, n), Image.LANCZOS) \
                    if n not in pixel_sizes else mi.draw_px(n)
            elif n < 128:
                cache[n] = mid.resize((n, n), Image.LANCZOS)
            else:
                cache[n] = big.resize((n, n), Image.LANCZOS)
        return cache[n]
    return icon


def on_canvas(icon, w: int, h: int, frac: float) -> Image.Image:
    """투명한 w×h 바탕 가운데에 높이(짧은 변)의 frac만큼 아이콘을 놓는다."""
    n = max(1, round(min(w, h) * frac))
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    canvas.alpha_composite(icon(n), ((w - n) // 2, (h - n) // 2))
    return canvas


def make_assets(dest: Path) -> int:
    dest.mkdir(parents=True, exist_ok=True)
    icon = icon_painter()
    count = 0

    def save(img: Image.Image, name: str):
        nonlocal count
        img.save(dest / name, optimize=True)
        count += 1
    for s in SCALES:
        k = s / 100
        q = f".scale-{s}.png"
        save(icon(round(44 * k)), "Square44x44Logo" + q)                       # 시작 메뉴 목록·작업 표시줄
        save(on_canvas(icon, round(71 * k), round(71 * k), 0.72), "Square71x71Logo" + q)       # 작은 타일
        save(on_canvas(icon, round(150 * k), round(150 * k), 0.66), "Square150x150Logo" + q)   # 중간 타일
        save(on_canvas(icon, round(310 * k), round(150 * k), 0.66), "Wide310x150Logo" + q)     # 넓은 타일
        save(on_canvas(icon, round(310 * k), round(310 * k), 0.6), "Square310x310Logo" + q)    # 큰 타일
        save(icon(round(50 * k)), "StoreLogo" + q)                             # 패키지 로고
        save(on_canvas(icon, round(620 * k), round(300 * k), 0.5), "SplashScreen" + q)
    for t in TARGET_SIZES:                                                     # 작업 표시줄·탐색기 (바탕판 없이)
        img = icon(t)
        save(img, f"Square44x44Logo.targetsize-{t}.png")
        save(img, f"Square44x44Logo.targetsize-{t}_altform-unplated.png")
        save(img, f"Square44x44Logo.targetsize-{t}_altform-lightunplated.png")
    return count


def write_resw(stage: Path, ident: dict) -> None:
    for lang, code in LANGS.items():
        d = stage / "Strings" / lang
        d.mkdir(parents=True, exist_ok=True)
        rows = {"AppDisplayName": ident["DisplayName"][lang], "AppDescription": DESCRIPTIONS[lang],
                "FileTypeArchive": locale(code)["shell.progid"]}
        (d / "Resources.resw").write_text(
            '<?xml version="1.0" encoding="utf-8"?>\n<root>\n'
            '  <resheader name="resmimetype"><value>text/microsoft-resx</value></resheader>\n'
            '  <resheader name="version"><value>2.0</value></resheader>\n'
            '  <resheader name="reader"><value>System.Resources.ResXResourceReader, System.Windows.Forms, '
            'Version=4.0.0.0, Culture=neutral, PublicKeyToken=b77a5c561934e089</value></resheader>\n'
            '  <resheader name="writer"><value>System.Resources.ResXResourceWriter, System.Windows.Forms, '
            'Version=4.0.0.0, Culture=neutral, PublicKeyToken=b77a5c561934e089</value></resheader>\n'
            + "".join(f'  <data name="{k}" xml:space="preserve"><value>{escape(v)}</value></data>\n'
                      for k, v in rows.items())
            + '</root>\n', "utf-8")


# ------------------------------------------------------------------ 오른쪽 클릭 메뉴 DLL
def _c_string(s: str) -> str:
    return 'L"' + "".join(c if c.isascii() and c.isprintable() and c not in '"\\' else f"\\x{ord(c):04x}\" L\""
                          for c in s) + '"'


def build_shell_dll(dest: Path) -> Path:
    """shellext/zipsa_shell.cpp → ZipsaShell.dll (x64, CRT 정적 링크: VC++ 재배포 패키지가 필요 없음)."""
    SHELL_BUILD.mkdir(parents=True, exist_ok=True)
    rows = []
    for code in LANGS.values():
        t = locale(code)
        rows.append("    {" + ", ".join(_c_string(t["shell." + k]) for k in SHELL_STRINGS) + "},")
    exts = ", ".join(_c_string(e) for e in archive_exts())
    (SHELL_BUILD / "strings.inc").write_text(
        "// make_msix.py가 zipsa_app/locales/*.json의 shell.*와 shell.ARCHIVE_EXTS로 만든 파일. 고치지 마세요.\n"
        "const wchar_t* const kStrings[NLANG][NSTR] = {\n" + "\n".join(rows) + "\n};\n"
        f"const wchar_t* const kArchiveExts[] = {{{exts}, nullptr}};\n", "utf-8")
    src = HERE / "shellext" / "zipsa_shell.cpp"
    for line, uuid in (("ExtractMenu", CLSID_EXTRACT), ("CompressMenu", CLSID_COMPRESS)):
        if not re.search(rf'uuid\("{uuid}"\)\)\s+{line}\b', src.read_text("utf-8")):
            fail(f"{line} CLSID in {src.name} does not match make_msix.py ({uuid})")
    out = SHELL_BUILD / "ZipsaShell.dll"
    bat = SHELL_BUILD / "build_shell.bat"          # 경로에 빈칸이 있어 명령줄 대신 배치 파일로 부른다
    bat.write_text("@echo off\r\n"
                   f'call "{vcvars()}" >nul || exit /b 1\r\n'
                   f'cl /nologo /LD /EHsc /O2 /MT /std:c++17 /W3 /utf-8 /DUNICODE /D_UNICODE /I "{SHELL_BUILD}" '
                   f'"{src}" /Fe"{out}" /link /DEF:"{HERE / "shellext" / "zipsa_shell.def"}" runtimeobject.lib\r\n',
                   "mbcs")
    run(["cmd.exe", "/d", "/c", str(bat)], "C++ build of ZipsaShell.dll", cwd=SHELL_BUILD)
    shutil.copy2(out, dest / "ZipsaShell.dll")
    return out


# ------------------------------------------------------------------ 만들기
def main() -> None:
    if sys.platform != "win32":
        fail("MSIX packages are built on Windows only")
    ap = argparse.ArgumentParser(description="Build dist\\Zipsa-<version>.msix from dist\\Zipsa\\")
    ap.add_argument("--name", help="Package/Identity/Name from Partner Center")
    ap.add_argument("--publisher", help="Package/Identity/Publisher from Partner Center (CN=...)")
    ap.add_argument("--publisher-display-name", help="Package/Properties/PublisherDisplayName")
    args = ap.parse_args()

    exe = APP_DIR / "Zipsa.exe"
    if not exe.is_file():
        fail(f"{exe} not found. Run 'python build.py' first.")
    makeappx, makepri = sdk_tool("makeappx.exe"), sdk_tool("makepri.exe")
    ident = identity(args)
    version = package_version()
    placeholder = "TODO" in ident["Name"] or "TODO" in ident["Publisher"]

    if WORK.exists():
        shutil.rmtree(WORK)
    LAYOUT.mkdir(parents=True)

    # 1) 앱 파일: layout\Zipsa\  (zip과 같은 내용 — 라이선스 파일 포함) + 오른쪽 클릭 메뉴 DLL
    shutil.copytree(APP_DIR, LAYOUT / "Zipsa")
    for n in LEGAL:
        if not (LAYOUT / "Zipsa" / n).is_file():
            shutil.copy2(ROOT / n, LAYOUT / "Zipsa" / n)
    if not (LAYOUT / "Zipsa" / "licenses").is_dir():
        shutil.copytree(ROOT / "licenses", LAYOUT / "Zipsa" / "licenses")
    build_shell_dll(LAYOUT / "Zipsa")

    # 2) 매니페스트
    types = "\n".join(f"              <uap:FileType>{e}</uap:FileType>" for e in archive_exts())
    tpl = string.Template((HERE / "AppxManifest.template.xml").read_text("utf-8"))
    manifest = tpl.substitute(NAME=escape(ident["Name"]), PUBLISHER=escape(ident["Publisher"], {'"': "&quot;"}),
                              PUBLISHER_DISPLAY_NAME=escape(ident["PublisherDisplayName"]),
                              VERSION=version, MAX_TESTED=MAX_TESTED, ARCHIVE_TYPES=types,
                              CLSID_EXTRACT=CLSID_EXTRACT, CLSID_COMPRESS=CLSID_COMPRESS)
    (LAYOUT / "AppxManifest.xml").write_text(manifest, "utf-8")

    # 3) 아이콘과 언어별 이름 → resources.pri  (앱 파일 수천 개를 색인하지 않도록 따로 모아서 만든다)
    PRI_STAGE.mkdir(parents=True)
    n_assets = make_assets(PRI_STAGE / "Assets")
    write_resw(PRI_STAGE, ident)
    cfg = WORK / "priconfig.xml"
    run([str(makepri), "createconfig", "/cf", str(cfg), "/dq", "ko-KR", "/pv", "10.0.0", "/o"], "makepri createconfig")
    # 번들(.msixbundle)용 언어·배율별 분할을 끈다: .msix 하나에 모든 언어·배율이 든 resources.pri 하나
    cfg.write_text(re.sub(r"\s*<packaging>.*?</packaging>", "", cfg.read_text("utf-8"), flags=re.S), "utf-8")
    run([str(makepri), "new", "/pr", str(PRI_STAGE), "/cf", str(cfg), "/in", ident["Name"],
         "/of", str(PRI_STAGE / "resources.pri"), "/o"], "makepri new")
    shutil.copytree(PRI_STAGE / "Assets", LAYOUT / "Assets")
    shutil.copy2(PRI_STAGE / "resources.pri", LAYOUT / "resources.pri")

    # 4) 묶기
    out = ROOT / "dist" / f"Zipsa-{version.rsplit('.', 1)[0]}.msix"
    run([str(makeappx), "pack", "/d", str(LAYOUT), "/p", str(out), "/o"], "makeappx pack")
    print(f"msix {out} {out.stat().st_size / 1e6:.1f}MB  version {version}  assets {n_assets}  "
          f"identity {ident['Name']} / {ident['Publisher']}")
    print(f"  names {ident['DisplayName']}")
    print(f"  makeappx: {makeappx}")
    if placeholder:
        print("  NOTE: placeholder identity (store_identity.json). Fill in the values from Partner Center "
              "before uploading.")


if __name__ == "__main__":
    main()

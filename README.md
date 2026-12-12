<p align="center"><img src="assets/app.png" width="96" alt="Zipsa icon"></p>

<h1 align="center">Zipsa (집사)</h1>

<p align="center">
A free, open-source archiver for Windows. No ads. Korean, Japanese and Chinese file names come out readable,
and risky files are flagged before you extract them.
</p>

<p align="center">
<a href="https://github.com/wind2sp/zipsa/releases/latest">Download</a> ·
<a href="https://gdra.mycafe24.com/zipsa/">Website</a> ·
<a href="#한국어">한국어</a> ·
<a href="LICENSE">GPL-3.0</a> ·
<a href="CODE_SIGNING_POLICY.md">Code signing policy</a>
</p>

<p align="center"><img src="docs/screens/archive-en.png" width="760" alt="Zipsa showing an archive with fixed file names and a safety warning"></p>

## Why Zipsa

- **No ads, no bundled offers, no nag screens.** It runs quietly, and it is the same program for home and work use.
- **Readable names.** ZIP files made on Korean, Japanese or Chinese Windows often show broken names (`¸Ó¸®¸».txt`).
  Zipsa detects the original code page (CP949, Shift_JIS, GBK) and shows the real names. It also joins macOS split
  Hangul and Japanese characters (NFD) back together.
- **Look before you extract.** Before anything is written to disk, Zipsa checks the archive for:
  - double extensions (`invoice.pdf.exe`) and executables hidden inside
  - path tricks (Zip Slip, `..\`), invisible characters in names
  - zip bombs, Office macros, disk images, archives nested inside archives
  - free disk space

  You can extract everything except the risky files with one click.
- **Ready to send.** Pick what the archive is for, and Zipsa picks the settings:

  | Preset | What it does |
  |---|---|
  | Standard | ZIP, opens on any PC |
  | Mail | Splits into independent ZIPs of 18 MB; each opens on its own |
  | Messenger | Independent ZIPs of 300 MB |
  | USB stick | Split volumes of 4 GB for FAT32 |
  | Smallest | 7z, maximum level |
  | Fastest | ZIP, quick level |

  An estimate of the final size and time appears before you start, and the archive is test-read after it is made.

## Formats

| | Create | Open / extract |
|---|---|---|
| ZIP (incl. AES-256 password, Zstandard) | ✓ | ✓ |
| 7z (incl. AES-256, hidden names) | ✓ | ✓ |
| TAR, TAR.GZ, TAR.BZ2, TAR.XZ, TAR.ZST | ✓ | ✓ |
| GZ, BZ2, XZ, ZST (single file) | | ✓ |
| RAR 2.x–5, incl. solid, split (`part1.rar`) and password-protected (via the bundled [rardecode](https://github.com/nwaples/rardecode) helper) | | ✓ |
| ISO, CAB, LZH, ARJ, CPIO and more (via Windows' built-in libarchive) | | ✓ |
| Split volumes (`.001`, `.zip.001`) | ✓ | ✓ |


## Everyday use

- **Right-click menu** in Explorer: *Compress to ZIP*, *Compress…*, *Compress to 7z*, *Extract here*, *Extract to folder*, *Check safety*.
  Selecting many files sends them to one window, not dozens.
- **Smart extract:** a single top folder is extracted as is; loose files go into a new folder, so your Downloads stay clean.
- **Preview** images and text inside an archive without extracting.
- **Automatic updates** from GitHub Releases, with release notes shown before anything is installed.
- **Languages:** 한국어, English, 日本語, 中文.
- **Command line:**

  ```
  Zipsa x archive.zip -o D:\out      extract
  Zipsa a out.7z folder -p secret    create
  Zipsa l archive.rar                list
  Zipsa t archive.zip                test
  Zipsa check archive.zip            safety check (exit code 2 = danger, 1 = warning)
  ```

## Install

Download `Zipsa-win64-setup.exe` from [Releases](https://github.com/wind2sp/zipsa/releases/latest) and run it.
No administrator rights are needed. A portable `Zipsa-win64.zip` is also available.
Windows 10 and 11, 64-bit.

## Build from source

```
python -m pip install -r requirements.txt
cd rarhelper && go build -o ../bin/zipsa-rar.exe . && cd ..   # RAR helper (Go 1.26+)
python zipsa_main.py              # run
python tests/test_engine.py       # tests
python build.py                   # build dist/Zipsa (PyInstaller) and run --selftest
python packaging/installer/make_installer.py   # build the installer (NSIS)
```

Python 3.14 or newer (for `compression.zstd`) and Go 1.26 or newer (for the RAR helper).

## Contributing

Bug reports, translations and broken-name samples are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).
Translations live in `zipsa_app/locales/*.json`. For security problems, see [SECURITY.md](SECURITY.md).

## Code signing policy

Releases are being prepared for free code signing by [SignPath.io](https://about.signpath.io), with a certificate by
[SignPath Foundation](https://signpath.org). Who builds, reviews and approves signed releases is described in
[CODE_SIGNING_POLICY.md](CODE_SIGNING_POLICY.md).

## License

GPL-3.0-or-later. © 2026 NINEROW partners Co., Ltd. and Zipsa contributors.
Third-party components and their licenses are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

---

## 한국어

**집사**는 광고 없는 무료 오픈소스 압축 프로그램이에요.

- **광고·끼워팔기 없음.** 집에서도 회사에서도 똑같이 무료예요.
- **한글 이름 깨짐 복구.** 다른 PC나 Mac에서 만든 압축 파일의 깨진 한글 이름(`¸Ó¸®¸».txt`)을 원래 이름으로 보여 줘요.
- **풀기 전에 안전 검사.** 이중 확장자(`견적서.pdf.exe`), 숨은 실행 파일, 경로 공격, 압축 폭탄, 매크로 문서를 미리 알려 주고,
  위험한 파일만 빼고 풀 수 있어요.
- **보내기 좋게 압축.** 메일(18MB씩 따로 열리는 ZIP), 메신저, USB, 가장 작게, 가장 빠르게 중에서 고르면 설정은 집사가 맞춰요.
- **다양한 형식.** ZIP·7z(AES-256 비밀번호)·TAR 계열을 만들고, 솔리드·암호 RAR을 포함한 RAR과 ISO·CAB 등도 열어요.
- **우클릭 메뉴**, 똑똑하게 풀기(폴더 하나면 그대로, 낱개 파일이면 새 폴더에), 미리 보기, 자동 업데이트.

[내려받기](https://github.com/wind2sp/zipsa/releases/latest) · [홈페이지](https://gdra.mycafe24.com/zipsa/) · 문의 wind2sp@9rowpar.com

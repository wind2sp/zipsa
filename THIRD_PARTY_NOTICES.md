# Third-party notices

## Zipsa

Copyright (C) 2026 NINEROW partners Co., Ltd. (나인로우파트너스(주)) and Zipsa contributors · wind2sp@9rowpar.com

Zipsa is free software under the GNU General Public License, version 3 or later. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
Everything in `zipsa_app/`, `zipsa_main.py`, `rarhelper/`, `assets/`, `website/`, `tools/` and `tests/` was written for Zipsa, except the parts listed below.
The auto-update module and the installer script are adapted from Hushpad (github.com/wind2sp/hushpad, GPL-3.0-or-later, same copyright holder); the installer UI goes back to the Tauri 2.1.0 NSIS template (Apache-2.0 OR MIT, Copyright (c) 2017 - Present Tauri Programme within The Commons Conservancy).

The source code for each release is the Git tag of the same name (for example `v0.1.0`) at https://github.com/wind2sp/zipsa.

## Components distributed in the release builds

The Windows builds bundle the components below, unmodified. Full license texts are in the `licenses/` folder of each build and of this repository.

| Component | Version | License | License text | Source |
| --- | --- | --- | --- | --- |
| Qt for Python: PySide6, shiboken6 | 6.12.0 | LGPL-3.0-only | `licenses/LGPL-3.0.txt` + `LICENSE` | https://code.qt.io/cgit/pyside/pyside-setup.git (tag v6.12.0) |
| Qt libraries (Core, Gui, Widgets, Network) and plugins (platforms, styles, image formats) | 6.12.0 | LGPL-3.0-only | `licenses/LGPL-3.0.txt` | https://download.qt.io/official_releases/qt/6.12/6.12.0/ |
| Third-party code inside Qt (FreeType, libjpeg-turbo, libpng, zlib, PCRE2, HarfBuzz and others) | as shipped in Qt 6.12.0 | FreeType, IJG, libpng, zlib, BSD, MIT and similar | `licenses/Qt-third-party.txt` | Qt source above |
| py7zr | 1.1.4 | LGPL-2.1-or-later | `licenses/py7zr-LGPL-2.1.txt` | https://github.com/miurahr/py7zr |
| pyppmd, pybcj, inflate64, multivolumefile (py7zr codecs) | 1.3.3, 1.0.8, 1.0.4, 0.2.3 | LGPL-2.1-or-later | `licenses/*-LGPL-2.1.txt` | https://github.com/miurahr |
| pyzipper (AES ZIP) | 0.4.0 | MIT | `licenses/pyzipper-MIT.txt` | https://github.com/danifus/pyzipper |
| pycryptodomex | 3.24.2 | BSD-2-Clause and Public Domain | `licenses/pycryptodomex-LICENSE.rst` | https://github.com/Legrandin/pycryptodome |
| Brotli | 1.2.1 | MIT | `licenses/brotli-MIT.txt` | https://github.com/google/brotli |
| texttable | 1.7.5 | MIT | `licenses/texttable-MIT.txt` | https://github.com/foutaise/texttable |
| psutil | 7.2.2 | BSD-3-Clause | `licenses/psutil-BSD-3-Clause.txt` | https://github.com/giampaolo/psutil |
| Python runtime (with zlib, bzip2, liblzma, zstd, OpenSSL, libffi and others) | 3.14 | PSF-2.0 and the licenses in the file | `licenses/Python-PSF-2.0.txt`, `licenses/Python-incorporated-software.txt`, `licenses/zstd-BSD-3-Clause.txt`, `licenses/libffi-MIT.txt`, `licenses/Apache-2.0.txt` | https://www.python.org/downloads/source/ |
| rardecode (RAR reader inside `bin/zipsa-rar.exe`) | 2.4.6 | BSD-2-Clause | `licenses/rardecode-BSD-2-Clause.txt` | https://github.com/nwaples/rardecode |
| Go runtime and standard library (inside `bin/zipsa-rar.exe`) | 1.26.2 | BSD-3-Clause | `licenses/Go-BSD-3-Clause.txt` | https://go.dev/dl/ |
| PyInstaller bootloader | 6.19.0 | GPL-2.0-or-later with the bootloader exception | `licenses/PyInstaller-COPYING.txt` | https://github.com/pyinstaller/pyinstaller |
| Microsoft Visual C++ runtime / Universal C Runtime | 14.x / 10.0 | Microsoft redistribution terms | — | https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist |

Not distributed: Pillow (build time only, draws the icons). RAR is read with the bundled `zipsa-rar.exe` (rardecode). Formats such as ISO and CAB are read with libarchive (`archiveint.dll` or `tar.exe`), which is part of Windows 10/11 and is not shipped with Zipsa.

### LGPL: replacing the libraries

Qt, PySide6/shiboken6 and the py7zr family are shipped as separate files (shared libraries and Python packages in `_internal/`) that you may replace with your own modified builds of the same version. The complete corresponding source code is available at the links above; on request we also send it on a physical medium for no more than the cost of distribution (wind2sp@9rowpar.com, valid for three years from each release).

"""경로·설정·작은 도우미."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

APP_ID = "NINEROW.Zipsa"           # 작업 표시줄 묶음·알림 이름
HOMEPAGE = "https://gdra.mycafe24.com/zipsa/"
REPO = "https://github.com/wind2sp/zipsa"
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)

if sys.platform == "win32":
    LOCAL_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Zipsa"
    CONFIG_DIR = Path(os.environ.get("APPDATA", Path.home())) / "Zipsa"
else:
    LOCAL_DIR = Path.home() / ".cache" / "zipsa"
    CONFIG_DIR = Path.home() / ".config" / "zipsa"


def resource(*parts: str) -> Path:
    """빌드한 exe 안(_internal) 또는 소스 폴더의 자원 파일."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    return base.joinpath(*parts)


DEFAULTS = {
    "lang": "",                 # 비면 시스템 언어
    "update_check": True,
    "skip_version": "",
    "extract_mode": "smart",    # smart · folder · here
    "conflict": "rename",       # rename · overwrite · skip
    "skip_junk": True,
    "open_after": True,         # 다 풀면 폴더 열기
    "verify_after": True,       # 압축한 뒤 다시 열어 검사
    "preset": "standard",
    "level": "normal",
    "recent": [],               # 최근에 연 압축 파일(처음 화면)
}


class Config(dict):
    def __init__(self, path: Path | None = None):
        super().__init__(DEFAULTS)
        self.path = path or CONFIG_DIR / "settings.json"
        try:
            data = json.loads(self.path.read_text("utf-8"))
            if isinstance(data, dict):
                self.update({k: v for k, v in data.items() if k in DEFAULTS})
        except (OSError, ValueError):
            pass

    def save(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(dict(self), ensure_ascii=False, indent=2), "utf-8")
            os.replace(tmp, self.path)
        except OSError:
            pass


def human_size(n: int | float) -> str:
    if n is None or n < 0:
        return "-"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def open_folder(path: Path, select: Path | None = None):
    try:
        if sys.platform == "win32":
            if select is not None and select.exists():
                subprocess.Popen(["explorer.exe", "/select,", str(select)], creationflags=NOWIN)
            else:
                os.startfile(str(path))          # noqa: S606 — 사용자 폴더 열기
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except OSError:
        pass

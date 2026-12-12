"""파일 이름 다루기 — 한글 깨짐(CP949·자소 분리)과 Windows에서 쓸 수 없는 이름.

압축 파일 안의 이름은 만든 OS마다 다르게 적힌다.
- 한국어 Windows의 오래된 압축 프로그램: CP949 바이트, UTF-8 표시(0x800) 없음 → zipfile은 CP437로 읽어 "¼­·ù" 같은 글자가 된다.
- macOS: UTF-8이지만 한글을 자소로 나눈 NFD("ㅎㅏㄴ") → Windows 탐색기에서 글자가 떨어져 보이고 검색도 안 된다.
여기서는 원래 바이트를 되살려 UTF-8 → CP949 → Shift_JIS → GBK 순서로 맞는 것을 찾고, 마지막에 NFC로 합친다.
"""
from __future__ import annotations

import re
import unicodedata

FALLBACK_ENCODINGS = ("utf-8", "cp949", "shift_jis", "gbk")
_WIN_BAD = re.compile(r'[<>:"|?*\x00-\x1f]')
_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}

# 압축할 때 빼고, 풀 때 건너뛰는 OS 찌꺼기 파일
JUNK_NAMES = {".ds_store", "thumbs.db", "desktop.ini", "ehthumbs.db", ".spotlight-v100", ".trashes", ".fseventsd"}


def nfc(name: str) -> str:
    return unicodedata.normalize("NFC", name)


def was_nfd(name: str) -> bool:
    return unicodedata.normalize("NFC", name) != name


def decode_bytes(raw: bytes, preferred: str | None = None) -> tuple[str, str]:
    """바이트 이름을 글자로. (이름, 쓴 인코딩)을 돌려준다."""
    order = ((preferred,) if preferred else ()) + FALLBACK_ENCODINGS
    for enc in order:
        try:
            return raw.decode(enc), enc
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("cp437", errors="replace"), "cp437"


def fix_zip_name(name: str, utf8_flag: bool, preferred: str | None = None) -> tuple[str, str]:
    """zipfile이 준 이름을 바로잡는다. (고친 이름, 판별한 인코딩)."""
    if utf8_flag:
        return nfc(name), "utf-8"
    try:
        raw = name.encode("cp437")
    except UnicodeEncodeError:
        return nfc(name), "utf-8"
    if raw.isascii():
        return name, "ascii"
    fixed, enc = decode_bytes(raw, preferred)
    return nfc(fixed), enc


def is_junk(name: str) -> bool:
    parts = [p for p in name.replace("\\", "/").split("/") if p]
    if not parts:
        return False
    if "__MACOSX" in parts[:-1] or parts[0] == "__MACOSX":
        return True
    base = parts[-1]
    return base.lower() in JUNK_NAMES or base.startswith("._")


def safe_parts(name: str) -> list[str]:
    """압축 파일 안 경로를 Windows에 안전한 폴더·파일 이름 목록으로. 폴더 밖으로 나가는 부분(.., 드라이브, /)은 버린다."""
    name = nfc(name.replace("\\", "/"))
    out = []
    for p in name.split("/"):
        if p in ("", ".", ".."):
            continue
        if len(p) >= 2 and p[1] == ":":            # C:  같은 드라이브 이름
            p = p.replace(":", "_")
        p = _WIN_BAD.sub("_", p).rstrip(" .")
        if not p:
            p = "_"
        if p.split(".")[0].upper() in _RESERVED:
            p = "_" + p
        out.append(p[:240])
    return out


def unique_path(path):
    """같은 이름이 있으면 '이름 (2).확장자'처럼 비어 있는 이름을 찾는다."""
    from pathlib import Path
    path = Path(path)
    if not path.exists():
        return path
    stem, suf = (path.stem, path.suffix) if path.is_file() or path.suffix else (path.name, "")
    i = 2
    while True:
        cand = path.with_name(f"{stem} ({i}){suf}")
        if not cand.exists():
            return cand
        i += 1

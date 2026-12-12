"""안심 풀기 — 풀기 전에 압축 파일 안의 위험 신호를 찾는다.

파일 내용을 실행하거나 백신처럼 검사하지 않는다. 이름·크기·압축률·암호 같은 목록 정보만 본다.
수준: danger(풀지 않기를 권함) · warn(확인 필요) · info(알아 두면 좋음).
"""
from __future__ import annotations

import shutil
from dataclasses import dataclass

EXEC_EXT = {
    "exe", "scr", "com", "pif", "bat", "cmd", "js", "jse", "vbs", "vbe", "wsf", "wsh", "hta", "ps1", "psm1",
    "lnk", "msi", "msp", "jar", "cpl", "reg", "dll", "sys", "inf", "scf", "url", "chm", "appx", "msix",
    "application", "gadget", "vb", "ws", "sct", "xll", "iqy", "slk", "one",
}
DISK_IMAGE_EXT = {"iso", "img", "vhd", "vhdx"}              # 안에 든 파일의 '인터넷에서 받음' 표시가 사라지는 형식
MACRO_EXT = {"docm", "xlsm", "pptm", "dotm", "xltm", "xlam", "ppam", "potm"}
DOC_EXT = {
    "pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "hwp", "hwpx", "txt", "rtf", "jpg", "jpeg", "png",
    "gif", "bmp", "mp3", "mp4", "avi", "mov", "zip", "csv", "html", "htm",
}
ARCHIVE_EXT = {"zip", "7z", "rar", "tar", "gz", "tgz", "xz", "bz2", "zst", "cab", "alz", "egg"}
INVISIBLE = {"‮", "‭", "​", "‎", "‏", "⁦", "⁧", "⁨", "⁩"}

BOMB_RATIO = 100            # 전체가 이보다 많이 부풀면서
BOMB_MIN_BYTES = 1 << 30    # 1GB를 넘으면 압축 폭탄 의심
ENTRY_RATIO = 1000
MANY_FILES = 100_000


@dataclass
class Finding:
    level: str      # danger · warn · info
    code: str       # 문구 키 (i18n: safety.<code>)
    name: str = ""  # 해당 파일 (없으면 압축 파일 전체)
    detail: str = ""


def _exts(name: str) -> list[str]:
    base = name.replace("\\", "/").rsplit("/", 1)[-1].lower()
    return [p.strip() for p in base.split(".")[1:]]


def risky_names(findings: list[Finding]) -> set[str]:
    return {f.name for f in findings if f.name and f.level in ("danger", "warn") and f.code != "nested"}


def analyze(entries, archive_size: int = 0, dest_dir=None) -> list[Finding]:
    """entries: engine.Entry 목록. 결과는 위험한 것부터."""
    out: list[Finding] = []
    total = 0
    files = 0
    for e in entries:
        if e.is_dir:
            continue
        files += 1
        total += max(e.size, 0)
        raw = e.raw_name or e.name
        name = e.name
        exts = _exts(name)
        last = exts[-1] if exts else ""

        if raw.startswith(("/", "\\")) or (len(raw) > 1 and raw[1] == ":") or ".." in raw.replace("\\", "/").split("/"):
            out.append(Finding("danger", "traversal", name, raw))
        if any(ch in INVISIBLE for ch in name):
            out.append(Finding("danger", "invisible", name))
        if last in EXEC_EXT:
            base = name.rsplit("/", 1)[-1]
            if len(exts) >= 2 and exts[-2] in DOC_EXT:
                out.append(Finding("danger", "double_ext", name))
            elif "     " in base:
                out.append(Finding("danger", "padded_ext", name))
            elif e.encrypted:
                out.append(Finding("danger", "encrypted_exec", name))
            else:
                out.append(Finding("warn", "exec", name))
        elif last in MACRO_EXT:
            out.append(Finding("warn", "macro", name))
        elif last in DISK_IMAGE_EXT:
            out.append(Finding("warn", "disk_image", name))
        elif last in ARCHIVE_EXT:
            out.append(Finding("info", "nested", name))
        if e.csize > 0 and e.size > 10 << 20 and e.size / e.csize > ENTRY_RATIO:
            out.append(Finding("warn", "entry_ratio", name, f"{e.size / e.csize:.0f}"))

    if archive_size and total > BOMB_MIN_BYTES and total / max(archive_size, 1) > BOMB_RATIO:
        out.append(Finding("danger", "bomb", "", f"{total / max(archive_size, 1):.0f}"))
    if files > MANY_FILES:
        out.append(Finding("warn", "many_files", "", str(files)))
    if dest_dir is not None:
        try:
            free = shutil.disk_usage(dest_dir).free
            if total > free:
                out.append(Finding("warn", "disk_space", "", str(total - free)))
        except OSError:
            pass
    order = {"danger": 0, "warn": 1, "info": 2}
    out.sort(key=lambda f: order[f.level])
    return out


def summary(findings: list[Finding]) -> str:
    """'danger' · 'warn' · 'ok' (info만 있으면 ok)."""
    levels = {f.level for f in findings}
    return "danger" if "danger" in levels else "warn" if "warn" in levels else "ok"

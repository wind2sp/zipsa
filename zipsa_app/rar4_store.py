"""시험용 RAR4 파일 만들기 (압축 없이 저장 방식, UTF-8 이름). WinRAR 없이 RAR 읽기를 시험하려고 쓴다.
형식: RAR 4.x technote — 표지 · 보관 머리글(0x73) · 파일 머리글(0x74, 방식 0x30=저장) · 끝 머리글(0x7b)."""
import struct
import zlib


def _block(head_type: int, flags: int, body: bytes) -> bytes:
    size = 7 + len(body)
    rest = struct.pack("<BHH", head_type, flags, size) + body
    crc = zlib.crc32(rest) & 0xFFFF
    return struct.pack("<H", crc) + rest


def make_rar4(files: dict[str, bytes], dirs: list[str] = ()) -> bytes:
    out = b"Rar!\x1a\x07\x00"
    out += _block(0x73, 0, b"\x00" * 6)
    dos_time = (2026 - 1980) << 25 | 12 << 21 | 13 << 16
    for d in dirs:
        name = d.replace("/", "\\").encode("utf-8")
        flags = 0x8000 | 0x0200 | 0x00E0        # 긴 블록 · 유니코드 이름 · 폴더
        body = struct.pack("<IIBIIBBHI", 0, 0, 2, 0, dos_time, 20, 0x30, len(name), 0x10) + name
        out += _block(0x74, flags, body)
    for n, data in files.items():
        name = n.replace("/", "\\").encode("utf-8")
        flags = 0x8000 | 0x0200
        body = struct.pack("<IIBIIBBHI", len(data), len(data), 2, zlib.crc32(data), dos_time, 20, 0x30,
                           len(name), 0x20) + name
        out += _block(0x74, flags, body) + data
    out += _block(0x7B, 0x4000, b"")
    return out

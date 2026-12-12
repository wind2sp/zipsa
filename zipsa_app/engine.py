"""압축 엔진 — 형식 판별, 목록, 풀기, 만들기, 나누기, 결과 미리 보기.

읽기: ZIP(일반·AES·Zstandard) · 7Z · TAR(.gz .xz .bz2 .zst) · 단일 압축(.gz .xz .bz2 .zst)
      · 그 밖(RAR·ISO·CAB·LZH·ARJ…)은 Windows 내장 tar.exe(libarchive)
만들기: ZIP(Deflate·Zstandard·저장, AES-256) · 7Z(LZMA2, AES-256) · TAR 계열
나눈 파일(.001 .002 …)은 하나로 이어 붙인 것처럼 읽는다.
"""
from __future__ import annotations

import bz2
import gzip
import io
import json
import lzma
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable

from . import names

try:
    from compression import zstd           # Python 3.14+
except ImportError:                         # pragma: no cover
    zstd = None

NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
CHUNK = 1 << 20
CREATE_FORMATS = ("zip", "7z", "tar", "tar.gz", "tar.xz", "tar.bz2", "tar.zst")
READ_SUFFIXES = (".zip", ".7z", ".rar", ".tar", ".gz", ".tgz", ".xz", ".txz", ".bz2", ".tbz2", ".zst", ".tzst",
                 ".iso", ".cab", ".lzh", ".lha", ".arj", ".xar", ".cpio", ".001", ".jar", ".apk", ".whl")

Progress = Callable[[int, int, str], None]


class ArchiveError(Exception):
    pass


class PasswordRequired(ArchiveError):
    pass


class WrongPassword(ArchiveError):
    pass


class Cancelled(ArchiveError):
    pass


@dataclass(eq=False)
class Entry:
    name: str                   # 보여 줄 이름(고친 이름, '/' 구분)
    size: int = 0               # 풀었을 때 크기 (-1 = 모름)
    csize: int = 0              # 압축된 크기 (0 = 모름)
    is_dir: bool = False
    mtime: float | None = None
    encrypted: bool = False
    raw_name: str = ""          # 압축 파일에 적힌 원래 이름(검사·내부 참조용)
    encoding: str = ""          # 이름을 판별한 인코딩 (cp949 → 한국어 Windows에서 만든 것)
    ref: object = None          # 형식별 내부 참조


# ---------------------------------------------------------------- 나눈 파일 읽기
class MultiVolume(io.RawIOBase):
    """name.001, name.002 … 를 하나의 파일처럼 읽는 스트림 (zipfile·py7zr·tarfile에 그대로 넘김)."""

    def __init__(self, parts: list[Path]):
        self.parts = parts
        self.sizes = [p.stat().st_size for p in parts]
        self.starts = [sum(self.sizes[:i]) for i in range(len(parts))]
        self.total = sum(self.sizes)
        self.pos = 0
        self._fh: dict[int, object] = {}

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else self.pos + off if whence == 1 else self.total + off
        return self.pos

    def _f(self, i):
        if i not in self._fh:
            self._fh[i] = open(self.parts[i], "rb")
        return self._fh[i]

    def readinto(self, b):
        want = len(b)
        got = 0
        while got < want and self.pos < self.total:
            i = max(j for j, s in enumerate(self.starts) if s <= self.pos)
            f = self._f(i)
            f.seek(self.pos - self.starts[i])
            n = f.readinto(memoryview(b)[got:got + min(want - got, self.sizes[i] - (self.pos - self.starts[i]))])
            if not n:
                break
            got += n
            self.pos += n
        return got

    def close(self):
        for f in self._fh.values():
            f.close()
        self._fh.clear()
        super().close()


def volume_parts(path: Path) -> list[Path] | None:
    """'x.zip.001'이면 이어지는 조각 목록. 아니면 None."""
    m = re.match(r"^(.*)\.(\d{3})$", path.name)
    if not m:
        return None
    base, width = m.group(1), len(m.group(2))
    parts = []
    i = 1
    while True:
        p = path.with_name(f"{base}.{i:0{width}d}")
        if not p.is_file():
            break
        parts.append(p)
        i += 1
    return parts or None


def _source(path: Path):
    parts = volume_parts(path)
    if parts:
        return io.BufferedReader(MultiVolume(parts), CHUNK), sum(p.stat().st_size for p in parts)
    return open(path, "rb"), path.stat().st_size


# ---------------------------------------------------------------- 형식 판별
def sniff(path: Path) -> str:
    f, _ = _source(path)
    with f:
        head = f.read(300)
        f.seek(0x8001)
        iso = f.read(5)
    if head.startswith((b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")):
        return "zip"
    if head.startswith(b"7z\xbc\xaf\x27\x1c"):
        return "7z"
    if len(head) > 262 and head[257:262] == b"ustar":
        return "tar"
    if head.startswith((b"\x1f\x8b", b"BZh", b"\xfd7zXZ\x00", b"\x28\xb5\x2f\xfd")):
        return "compressed"
    if head.startswith(b"Rar!\x1a\x07"):
        return "rar"
    if iso == b"CD001":
        return "iso"
    if head.startswith(b"MSCF"):
        return "cab"
    if b"PK\x03\x04" in head[:300]:            # 앞에 자동 풀림(sfx) 코드가 붙은 zip일 수 있음
        return "zip"
    return "other"


def open_archive(path: str | Path, password: str | None = None) -> "Reader":
    path = Path(path)
    if not path.is_file():
        raise ArchiveError(f"not found: {path}")
    if path.stat().st_size == 0:
        raise ArchiveError("the file is empty (0 bytes)")
    kind = sniff(path)
    if kind == "zip":
        return ZipReader(path, password)
    if kind == "7z":
        return SevenZipReader(path, password)
    if kind in ("tar", "compressed"):
        try:
            return TarReader(path)
        except tarfile.TarError:
            if kind == "compressed":
                return SingleReader(path)
            raise
    if kind == "rar" and rar_helper():
        m = re.match(r"(?i)^(.*)\.part(\d+)\.rar$", path.name)
        if m and int(m.group(2)) > 1:   # part2.rar를 열어도 첫 조각부터 읽는다
            first = path.with_name(f"{m.group(1)}.part{1:0{len(m.group(2))}d}.rar")
            if first.is_file():
                path = first
        return RarReader(path, password)
    return libarchive_reader(path, password)


# ---------------------------------------------------------------- 읽기 공통
class Reader:
    kind = ""

    def __init__(self, path: Path):
        self.path = path
        self.entries: list[Entry] = []
        self.archive_size = 0
        self.password: str | None = None

    @property
    def needs_password(self) -> bool:
        return any(e.encrypted for e in self.entries)

    @property
    def total_size(self) -> int:
        return sum(max(e.size, 0) for e in self.entries if not e.is_dir)

    def check_password(self) -> bool:
        """형식별로 덮어쓴다. 기본은 확인할 방법이 없으면 맞다고 본다(풀 때 틀리면 그때 알린다)."""
        return True

    def name_encoding(self) -> str:
        encs = {e.encoding for e in self.entries if e.encoding not in ("", "ascii", "utf-8")}
        return sorted(encs)[0] if encs else ""

    def nfd_fixed(self) -> int:
        return sum(1 for e in self.entries if e.raw_name and names.was_nfd(e.raw_name))

    def open_entry(self, e: Entry):
        raise NotImplementedError

    def read_bytes(self, e: Entry, limit: int = 8 << 20) -> bytes:
        with self.open_entry(e) as f:
            return f.read(limit)

    def extract(self, pairs: list[tuple[Entry, Path]], progress: Progress | None = None,
                cancel: Callable[[], bool] | None = None, conflict: str = "rename") -> list[Path]:
        total = sum(max(e.size, 0) for e, _ in pairs if not e.is_dir)
        done = 0
        written = []
        plan = _TargetPlan(pairs, conflict)
        for e, target in pairs:
            if cancel and cancel():
                raise Cancelled()
            if e.is_dir:
                plan.ensure_dir(target)
                continue
            final, replace = plan.claim(target)
            if final is None:
                done += max(e.size, 0)
                continue
            # 새 파일은 바로 쓰고(실패하면 지움), 이미 있는 파일을 덮어쓸 때만 임시 파일 → 바꿔치기
            out_path = final.with_name(final.name + ".zipsa-part") if replace else final
            try:
                with self.open_entry(e) as src, open(out_path, "wb") as out:
                    while True:
                        if cancel and cancel():
                            raise Cancelled()
                        b = src.read(CHUNK)
                        if not b:
                            break
                        out.write(b)
                        done += len(b)
                        if progress:
                            progress(done, total, e.name)
                if replace:
                    os.replace(out_path, final)
            except BaseException as ex:
                out_path.unlink(missing_ok=True)
                if isinstance(ex, (EOFError, zlib.error, lzma.LZMAError, tarfile.TarError)):
                    raise ArchiveError(f"damaged archive: {e.name}: {ex}") from ex
                raise
            _set_mtime(final, e.mtime)
            written.append(final)
        return written

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class _TargetPlan:
    """풀 곳 정하기를 빠르게: 만든 폴더를 기억하고, 새로 만든 폴더 안이면 디스크에 매번 묻지 않는다.
    (Windows에서 파일마다 exists·mkdir를 부르면 파일 2만 개에 수십 초가 걸린다)"""

    def __init__(self, pairs, conflict: str):
        self.conflict = conflict
        self.dirs: set[str] = set()
        self.seen: set[str] = set()
        files = [str(t) for e, t in pairs if not e.is_dir]
        try:
            common = Path(os.path.commonpath(files)) if files else None
        except ValueError:
            common = None
        self.fresh = common is not None and not common.exists()   # 아직 없는 폴더에 푼다 → 겹칠 것은 이번에 쓴 것뿐

    def ensure_dir(self, d: Path):
        k = os.path.normcase(str(d))
        if k not in self.dirs:
            d.mkdir(parents=True, exist_ok=True)
            p = d
            while os.path.normcase(str(p)) not in self.dirs and p != p.parent:
                self.dirs.add(os.path.normcase(str(p)))
                p = p.parent

    def claim(self, target: Path) -> tuple[Path | None, bool]:
        """(쓸 경로 또는 None=건너뜀, 이미 있는 파일을 바꿔치기하는지)."""
        self.ensure_dir(target.parent)
        k = os.path.normcase(str(target))
        if self.fresh and k not in self.seen:
            final, replace = target, False
        else:
            existed = target.exists()
            final = _resolve_conflict(target, self.conflict)
            replace = existed and final == target
        if final is not None:
            self.seen.add(os.path.normcase(str(final)))
        return final, replace


def _resolve_conflict(target: Path, policy: str) -> Path | None:
    if not target.exists():
        return target
    if policy == "overwrite":
        return target
    if policy == "skip":
        return None
    return names.unique_path(target)


def _set_mtime(p: Path, mtime):
    if mtime:
        try:
            os.utime(p, (mtime, mtime))
        except (OSError, OverflowError, ValueError):
            pass


# ---------------------------------------------------------------- ZIP
class ZipReader(Reader):
    kind = "zip"

    def __init__(self, path: Path, password: str | None = None, name_encoding: str | None = None):
        super().__init__(path)
        self.password = password
        self._f, self.archive_size = _source(path)
        try:
            self.zf = zipfile.ZipFile(self._f)
        except (zipfile.BadZipFile, UnicodeDecodeError) as e:   # UTF-8 표시가 붙었는데 이름이 UTF-8이 아닌 망가진 zip
            self._f.close()
            raise ArchiveError(f"broken zip: {e}") from e
        self.aes = any(i.compress_type == 99 for i in self.zf.infolist())
        if self.aes:
            import pyzipper
            self.zf.close()
            self._f.seek(0)
            self.zf = pyzipper.AESZipFile(self._f)
        for i in self.zf.infolist():
            fixed, enc = names.fix_zip_name(i.filename, bool(i.flag_bits & 0x800), name_encoding)
            try:
                mt = time.mktime(i.date_time + (0, 0, -1))
            except (OverflowError, ValueError):
                mt = None
            self.entries.append(Entry(fixed.rstrip("/") if i.is_dir() else fixed, i.file_size, i.compress_size,
                                      i.is_dir(), mt, bool(i.flag_bits & 0x1), i.filename, enc, i))

    def open_entry(self, e: Entry):
        try:
            pwd = self.password.encode("utf-8") if (e.encrypted and self.password) else None
            if e.encrypted and not pwd:
                raise PasswordRequired()
            return self.zf.open(e.ref, "r", pwd=pwd)
        except RuntimeError as ex:
            msg = str(ex).lower()
            if "password" in msg or "encrypted" in msg:
                raise (WrongPassword() if self.password else PasswordRequired()) from ex
            raise ArchiveError(str(ex)) from ex
        except NotImplementedError as ex:
            raise ArchiveError(f"unsupported method: {ex}") from ex

    def check_password(self) -> bool:
        enc = [e for e in self.entries if e.encrypted and not e.is_dir]
        if not enc:
            return True
        e = min(enc, key=lambda x: x.size)
        try:
            with self.open_entry(e) as f:
                while f.read(CHUNK):
                    pass
            return True
        except (WrongPassword, PasswordRequired, zipfile.BadZipFile):
            return False
        except ArchiveError:
            return False

    def test(self, progress=None, cancel=None) -> list[str]:
        """모든 파일을 끝까지 읽어 CRC를 확인한다. 깨진 파일 이름 목록."""
        bad = []
        total = self.total_size
        done = 0
        for e in self.entries:
            if e.is_dir:
                continue
            try:
                with self.open_entry(e) as f:
                    while True:
                        if cancel and cancel():
                            raise Cancelled()
                        b = f.read(CHUNK)
                        if not b:
                            break
                        done += len(b)
                        if progress:
                            progress(done, total, e.name)
            except (zipfile.BadZipFile, ArchiveError, zlib.error, EOFError, OSError) as ex:
                if isinstance(ex, Cancelled):
                    raise
                bad.append(e.name)
        return bad

    def close(self):
        try:
            self.zf.close()
        finally:
            self._f.close()


# ---------------------------------------------------------------- 7Z
class SevenZipReader(Reader):
    kind = "7z"

    def __init__(self, path: Path, password: str | None = None):
        import py7zr
        super().__init__(path)
        self.password = password
        self._py7zr = py7zr
        self._f, self.archive_size = _source(path)
        try:
            self.z = py7zr.SevenZipFile(self._f, "r", password=password)
        except py7zr.exceptions.PasswordRequired as ex:
            self._f.close()
            raise PasswordRequired() from ex
        except (py7zr.exceptions.Bad7zFile, lzma.LZMAError) as ex:
            self._f.close()
            raise (WrongPassword() if password else ArchiveError(str(ex))) from ex
        except Exception as ex:          # 머리말 암호를 틀리면 여러 종류의 오류가 난다
            self._f.close()
            if password:
                raise WrongPassword() from ex
            raise ArchiveError(str(ex)) from ex
        enc = self.z.needs_password()
        for fi in self.z.list():
            mt = fi.creationtime.timestamp() if getattr(fi, "creationtime", None) else None
            nm = names.nfc(fi.filename.replace("\\", "/"))
            self.entries.append(Entry(nm, fi.uncompressed if not fi.is_directory else 0,
                                      0, fi.is_directory, mt, enc and not fi.is_directory, fi.filename, "utf-8", fi))
        if self.entries:                  # 7z는 덩어리(solid)로 압축해 파일별 크기가 없다 → 비율로 나눔
            tot = sum(e.size for e in self.entries) or 1
            for e in self.entries:
                e.csize = int(self.archive_size * e.size / tot)

    def _reopen(self):
        self.z.close()
        self._f.seek(0)
        self.z = self._py7zr.SevenZipFile(self._f, "r", password=self.password)

    def open_entry(self, e: Entry):
        if e.encrypted and not self.password:
            raise PasswordRequired()
        tmp = Path(tempfile.mkdtemp(prefix="zipsa-7z-"))
        try:
            self._reopen()
            self.z.extract(path=tmp, targets=[e.raw_name])
            data = (tmp / e.raw_name).read_bytes()
        except Exception as ex:
            raise (WrongPassword() if self.password else ArchiveError(str(ex))) from ex
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        return io.BytesIO(data)

    def check_password(self) -> bool:
        if not self.needs_password:
            return True
        files = [e for e in self.entries if not e.is_dir]
        if not files:
            return True
        try:
            self.open_entry(min(files, key=lambda x: x.size))
            return True
        except ArchiveError:
            return False

    def extract(self, pairs, progress=None, cancel=None, conflict="rename"):
        if any(e.encrypted for e, _ in pairs) and not self.password:
            raise PasswordRequired()
        root = pairs[0][1].parent if pairs else Path(".")
        staging = Path(tempfile.mkdtemp(prefix=".zipsa-", dir=_staging_base(pairs)))
        total = sum(max(e.size, 0) for e, _ in pairs if not e.is_dir)
        state = {"done": 0, "cur": ""}
        cb = _SevenCallback(self._py7zr, state, total, progress, cancel)
        try:
            self._reopen()
            targets = [e.raw_name for e, _ in pairs]
            try:
                self.z.extract(path=staging, targets=targets, callback=cb)
            except Cancelled:
                raise
            except Exception as ex:
                if cancel and cancel():
                    raise Cancelled() from ex
                raise (WrongPassword() if self.password else ArchiveError(str(ex))) from ex
            return _move_staged(staging, pairs, conflict)
        finally:
            shutil.rmtree(staging, ignore_errors=True)
        del root

    def close(self):
        try:
            self.z.close()
        finally:
            self._f.close()


def _make_seven_callback_class(py7zr):
    from py7zr.callbacks import ExtractCallback

    class _CB(ExtractCallback):
        def __init__(self, state, total, progress, cancel):
            self.state, self.total, self.progress, self.cancel = state, total, progress, cancel

        def report_start_preparation(self):
            pass

        def report_start(self, processing_file_path, processing_bytes):
            self.state["cur"] = str(processing_file_path)

        def report_update(self, decompressed_bytes):
            if self.cancel and self.cancel():
                raise Cancelled()
            try:
                self.state["done"] += int(decompressed_bytes)
            except (TypeError, ValueError):
                pass
            if self.progress:
                self.progress(min(self.state["done"], self.total), self.total, self.state["cur"])

        def report_end(self, processing_file_path, wrote_bytes):
            if self.cancel and self.cancel():
                raise Cancelled()

        def report_postprocess(self):
            pass

        def report_warning(self, message):
            pass

    return _CB


_SEVEN_CB = None


def _SevenCallback(py7zr, state, total, progress, cancel):
    global _SEVEN_CB
    if _SEVEN_CB is None:
        _SEVEN_CB = _make_seven_callback_class(py7zr)
    return _SEVEN_CB(state, total, progress, cancel)


def _staging_base(pairs) -> str:
    """임시로 풀 곳: 목적지와 같은 드라이브(옮기기가 이름 바꾸기로 끝나게)."""
    for _, t in pairs:
        p = t.parent
        while not p.exists() and p != p.parent:
            p = p.parent
        return str(p)
    return tempfile.gettempdir()


def _move_staged(staging: Path, pairs, conflict) -> list[Path]:
    written = []
    for e, target in pairs:
        src = staging / e.raw_name.replace("\\", "/")
        if e.is_dir:
            target.mkdir(parents=True, exist_ok=True)
            continue
        if not src.is_file():
            continue
        t = _resolve_conflict(target, conflict)
        if t is None:
            continue
        t.parent.mkdir(parents=True, exist_ok=True)
        if t.exists():
            t.unlink()
        shutil.move(str(src), str(t))
        _set_mtime(t, e.mtime)
        written.append(t)
    return written


# ---------------------------------------------------------------- TAR
class TarReader(Reader):
    kind = "tar"

    def __init__(self, path: Path):
        super().__init__(path)
        self._f, self.archive_size = _source(path)
        try:
            self.tf = tarfile.open(fileobj=self._f, mode="r:*")
            members = self.tf.getmembers()
        except (EOFError, zlib.error, lzma.LZMAError, OSError) as e:
            self._f.close()
            raise ArchiveError(f"damaged archive: {e}") from e
        except Exception:
            self._f.close()
            raise
        for m in members:
            if not (m.isfile() or m.isdir()):
                continue                # 링크·장치 파일은 풀지 않는다
            raw = m.name
            enc = "utf-8"
            if any("\udc80" <= c <= "\udcff" for c in raw):
                # ustar·옛 GNU tar는 이름 인코딩을 적지 않는다: 한국어 Windows tar.exe는 CP949 바이트로 넣는다
                nm, enc = names.decode_bytes(raw.encode("utf-8", "surrogateescape"))
            else:
                nm = raw
            nm = names.nfc(nm)
            self.entries.append(Entry(nm.rstrip("/"), m.size if m.isfile() else 0, 0, m.isdir(), m.mtime,
                                      False, raw, enc, m))
        tot = sum(e.size for e in self.entries) or 1
        for e in self.entries:
            e.csize = int(self.archive_size * e.size / tot)

    def test(self, progress=None, cancel=None) -> list[str]:
        """압축된 TAR(gz·bz2·xz·zst)는 압축 흐름을 끝까지 풀어 체크섬(CRC·xxHash)을 확인한다.
        (항목만 읽으면 흐름 끝의 체크섬까지 가지 않아 중간 손상을 놓친다)"""
        self._f.seek(0)
        head = self._f.read(6)
        self._f.seek(0)
        opener = (gzip.open if head.startswith(b"\x1f\x8b") else bz2.open if head.startswith(b"BZh")
                  else lzma.open if head.startswith(b"\xfd7zXZ") else
                  (zstd.open if zstd and head.startswith(b"\x28\xb5\x2f\xfd") else None))
        if opener is None:
            return []                           # 압축 안 한 TAR: 머리글 체크섬은 열 때 확인했다
        done = 0
        try:
            with opener(self._f, "rb") as z:
                while True:
                    if cancel and cancel():
                        raise Cancelled()
                    b = z.read(CHUNK)
                    if not b:
                        break
                    done += len(b)
                    if progress:
                        progress(done, max(self.total_size, done), "")
        except Cancelled:
            raise
        except Exception as e:                  # noqa: BLE001 — CRC 오류·잘림 등
            return [f"{self.path.name}: {e}"]
        finally:
            self._f.seek(0)
        return []

    def open_entry(self, e: Entry):
        f = self.tf.extractfile(e.ref)
        if f is None:
            raise ArchiveError("not a regular file")
        return f

    def close(self):
        try:
            self.tf.close()
        finally:
            self._f.close()


class SingleReader(Reader):
    """tar가 아닌 .gz/.bz2/.xz/.zst 하나짜리 압축 파일."""
    kind = "single"

    def __init__(self, path: Path):
        super().__init__(path)
        self.archive_size = path.stat().st_size
        with open(path, "rb") as f:
            head = f.read(6)
        self.opener = (gzip.open if head.startswith(b"\x1f\x8b") else bz2.open if head.startswith(b"BZh")
                       else lzma.open if head.startswith(b"\xfd7zXZ") else (zstd.open if zstd else None))
        if self.opener is None:
            raise ArchiveError("zstd is not available")
        stem = path.stem if path.suffix.lower() in (".gz", ".bz2", ".xz", ".zst") else path.name + ".out"
        self.entries.append(Entry(stem, -1, self.archive_size, False, path.stat().st_mtime, False, stem, "utf-8"))

    def open_entry(self, e: Entry):
        return self.opener(self.path, "rb")


# ---------------------------------------------------------------- 그 밖 (Windows tar.exe = libarchive)
def bsdtar() -> str | None:
    if sys.platform == "win32":
        p = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "tar.exe"
        return str(p) if p.is_file() else None
    return shutil.which("bsdtar")


_LS = re.compile(rb"^([\-dlbcps][\-rwxsStT]{9})\s+\d+\s+\S+\s+\S+\s+(\d+)\s+\S+\s+\d+\s+[\d:]+\s(.*)$")


class LibarchiveReader(Reader):
    kind = "libarchive"

    def __init__(self, path: Path):
        super().__init__(path)
        self.tar = bsdtar()
        if not self.tar:
            raise ArchiveError("this format needs Windows 10 (1803) or later")
        if volume_parts(path):
            raise ArchiveError("split archives of this format are not supported")
        self.archive_size = path.stat().st_size
        r = subprocess.run([self.tar, "-tvf", str(path)], capture_output=True, creationflags=NOWIN, timeout=600)
        if r.returncode != 0:
            err = r.stderr.decode("utf-8", "replace").strip()
            if "passphrase" in err.lower() or "encrypt" in err.lower():
                raise PasswordRequired()
            raise ArchiveError(err or "unsupported archive")
        for line in r.stdout.splitlines():
            m = _LS.match(line.rstrip(b"\r"))
            if not m:
                continue
            perm, size, raw = m.group(1), int(m.group(2)), m.group(3)
            if perm[:1] not in (b"-", b"d"):
                continue
            nm, enc = names.decode_bytes(raw)
            nm = names.nfc(nm)
            self.entries.append(Entry(nm.rstrip("/"), size, 0, perm[:1] == b"d", None, False, nm, enc))
        tot = sum(e.size for e in self.entries) or 1
        for e in self.entries:
            e.csize = int(self.archive_size * e.size / tot)
        self._staged: Path | None = None

    def _stage_all(self, cancel=None) -> Path:
        if self._staged and self._staged.is_dir():
            return self._staged
        tmp = Path(tempfile.mkdtemp(prefix="zipsa-la-"))
        p = subprocess.Popen([self.tar, "-xf", str(self.path), "-C", str(tmp)], creationflags=NOWIN,
                             stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        while p.poll() is None:
            if cancel and cancel():
                p.kill()
                shutil.rmtree(tmp, ignore_errors=True)
                raise Cancelled()
            time.sleep(0.1)
        if p.returncode != 0:
            err = (p.stderr.read() if p.stderr else b"").decode("utf-8", "replace")
            shutil.rmtree(tmp, ignore_errors=True)
            raise ArchiveError(err.strip() or "extract failed")
        self._staged = tmp
        return tmp

    def open_entry(self, e: Entry):
        return open(self._stage_all() / e.raw_name, "rb")

    def extract(self, pairs, progress=None, cancel=None, conflict="rename"):
        """tar.exe로 임시 폴더에 모두 푼 뒤, 고른 파일만 안전한 이름으로 옮긴다.
        (tar.exe가 보여 주는 이름은 시스템 코드 페이지라 바뀔 수 있으므로 실제로 풀린 파일 이름을 기준으로 맞춘다)"""
        if not pairs:
            return []
        total = sum(max(e.size, 0) for e, _ in pairs if not e.is_dir)
        if progress:
            progress(0, total, "")
        staged = self._stage_all(cancel)
        e0, t0 = pairs[0]
        base = t0
        for _ in names.safe_parts(e0.name):
            base = base.parent
        wanted = {names.nfc(e.name) for e, _ in pairs}
        everything = len(wanted) >= len([e for e in self.entries if not names.is_junk(e.name)])
        out = []
        done = 0
        for src in sorted(staged.rglob("*")):
            if cancel and cancel():
                raise Cancelled()
            rel = names.nfc(src.relative_to(staged).as_posix())
            if names.is_junk(rel) or not (everything or rel in wanted):
                continue
            parts = names.safe_parts(rel)
            if not parts:
                continue
            target = base.joinpath(*parts)
            if src.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            t = _resolve_conflict(target, conflict)
            if t is None:
                continue
            t.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, t)
            out.append(t)
            done += src.stat().st_size
            if progress:
                progress(min(done, total or done), total or done, rel)
        return out

    def close(self):
        if self._staged:
            shutil.rmtree(self._staged, ignore_errors=True)
            self._staged = None


# ---------------------------------------------------------------- 그 밖 (Windows 내장 libarchive DLL 직접 호출)
class _LA:
    r"""C:\Windows\System32\archiveint.dll (Windows 11에 들어 있는 libarchive)을 ctypes로 부른다.
    이름을 UTF-16(archive_entry_pathname_w)으로 받으므로 시스템 언어와 상관없이 한글·일본어 이름이 그대로 나온다.
    (tar.exe는 이름을 시스템 코드 페이지로 바꿔 출력해서 영문 Windows에선 한글 이름을 읽지 못한다)"""
    OK, EOF, WARN = 0, 1, -20
    IFMT, IFREG, IFDIR = 0o170000, 0o100000, 0o040000
    _lib = None
    _tried = False

    @classmethod
    def lib(cls):
        if cls._tried:
            return cls._lib
        cls._tried = True
        if sys.platform != "win32":
            return None
        import ctypes
        from ctypes import c_void_p, c_int, c_char_p, c_wchar_p, c_size_t, c_int64, c_uint, POINTER
        try:
            d = ctypes.WinDLL(str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "archiveint.dll"))
            sig = {
                "archive_read_new": (c_void_p, []),
                "archive_read_support_filter_all": (c_int, [c_void_p]),
                "archive_read_support_format_all": (c_int, [c_void_p]),
                "archive_read_add_passphrase": (c_int, [c_void_p, c_char_p]),
                "archive_read_open_filename_w": (c_int, [c_void_p, c_wchar_p, c_size_t]),
                "archive_read_next_header": (c_int, [c_void_p, POINTER(c_void_p)]),
                "archive_read_data": (ctypes.c_ssize_t, [c_void_p, c_void_p, c_size_t]),
                "archive_read_data_skip": (c_int, [c_void_p]),
                "archive_read_free": (c_int, [c_void_p]),
                "archive_error_string": (c_char_p, [c_void_p]),
                "archive_entry_pathname_w": (c_wchar_p, [c_void_p]),
                "archive_entry_pathname": (c_char_p, [c_void_p]),
                "archive_entry_size": (c_int64, [c_void_p]),
                "archive_entry_size_is_set": (c_int, [c_void_p]),
                "archive_entry_filetype": (c_uint, [c_void_p]),
                "archive_entry_mtime": (c_int64, [c_void_p]),
                "archive_entry_is_encrypted": (c_int, [c_void_p]),
            }
            for name, (res, args) in sig.items():
                f = getattr(d, name)
                f.restype, f.argtypes = res, args
            cls._lib = d
        except (OSError, AttributeError):
            cls._lib = None
        return cls._lib


class _LAHandle:
    """libarchive 읽기 핸들 하나(처음부터 차례로만 읽을 수 있다)."""

    def __init__(self, path: Path, password: str | None):
        import ctypes
        self.L = _LA.lib()
        self.a = self.L.archive_read_new()
        self.L.archive_read_support_filter_all(self.a)
        self.L.archive_read_support_format_all(self.a)
        if password:
            self.L.archive_read_add_passphrase(self.a, password.encode("utf-8"))
        if self.L.archive_read_open_filename_w(self.a, str(path), 1 << 16) != _LA.OK:
            err = self.error()
            self.close()
            raise ArchiveError(err or "unsupported archive")
        self._e = ctypes.c_void_p()

    def error(self) -> str:
        if not self.a:
            return ""
        b = self.L.archive_error_string(self.a)
        return b.decode("utf-8", "replace") if b else ""

    def next(self):
        """다음 항목: (이름, 원래 바이트 이름, 크기, 폴더인지, 수정 시각, 암호화) 또는 None."""
        import ctypes
        r = self.L.archive_read_next_header(self.a, ctypes.byref(self._e))
        if r == _LA.EOF:
            return None
        if r < _LA.WARN:
            err = self.error()
            if "passphrase" in err.lower() or "encrypt" in err.lower():
                raise PasswordRequired()
            raise ArchiveError(err or "broken archive")
        e = self._e
        name = self.L.archive_entry_pathname_w(e)
        raw = self.L.archive_entry_pathname(e)
        if raw is not None and not raw.isascii() and (name is None or name == raw.decode("latin-1")):
            # 형식이 이름을 바이트로만 적어 둔 경우(ISO Rock Ridge·cpio·옛 LZH 등): libarchive는 그 바이트를
            # 글자 하나씩 그대로 옮기므로(ÀÚ·á) 집사가 UTF-8·CP949·Shift_JIS·GBK를 직접 판별한다.
            name, _ = names.decode_bytes(raw)
        else:
            raw = None                          # RAR·Joliet처럼 진짜 유니코드 이름 → 그대로 쓴다
            if name is None:
                name = ""
        ft = self.L.archive_entry_filetype(e) & _LA.IFMT
        size = self.L.archive_entry_size(e) if self.L.archive_entry_size_is_set(e) else -1
        return (name, raw, size, ft == _LA.IFDIR, ft, float(self.L.archive_entry_mtime(e)) or None,
                bool(self.L.archive_entry_is_encrypted(e)))

    def read(self, n: int) -> bytes:
        import ctypes
        buf = ctypes.create_string_buffer(n)
        got = self.L.archive_read_data(self.a, buf, n)
        if got < 0:
            err = self.error()
            if "passphrase" in err.lower() or "decrypt" in err.lower() or "encrypt" in err.lower():
                raise WrongPassword()
            raise ArchiveError(err or "read failed")
        return buf.raw[:got]

    def close(self):
        if self.a:
            self.L.archive_read_free(self.a)
            self.a = None


class _LAStream(io.RawIOBase):
    """항목 하나의 내용을 읽는 스트림(미리 보기·두 번 눌러 열기용)."""

    def __init__(self, h: _LAHandle):
        self.h = h

    def readable(self):
        return True

    def readinto(self, b):
        data = self.h.read(min(len(b), CHUNK))
        b[:len(data)] = data
        return len(data)

    def close(self):
        if not self.closed:
            self.h.close()
        super().close()


class ArchiveintReader(Reader):
    """RAR·ISO·CAB·LZH 등 — Windows 내장 libarchive(archiveint.dll)로 읽는다."""
    kind = "libarchive"

    @staticmethod
    def available() -> bool:
        return _LA.lib() is not None

    def __init__(self, path: Path, password: str | None = None):
        super().__init__(path)
        if volume_parts(path):
            raise ArchiveError("split archives of this format are not supported")
        self.password = password
        self.archive_size = path.stat().st_size
        h = _LAHandle(path, password)
        try:
            i = 0
            while (it := h.next()) is not None:
                name, raw, size, is_dir, ft, mtime, enc = it
                if name.strip("/") in ("", ".", ".."):
                    pass
                elif is_dir or ft == _LA.IFREG:          # 링크·장치 파일은 풀지 않는다
                    nm = names.nfc(name).replace("\\", "/")
                    encoding = names.decode_bytes(raw)[1] if raw is not None else "utf-8"
                    self.entries.append(Entry(nm.rstrip("/"), size if not is_dir else 0, 0, is_dir, mtime,
                                              enc, name, encoding, i))
                i += 1
        finally:
            h.close()
        tot = sum(max(e.size, 0) for e in self.entries) or 1
        for e in self.entries:
            e.csize = int(self.archive_size * max(e.size, 0) / tot)

    def _seek(self, index: int) -> _LAHandle:
        h = _LAHandle(self.path, self.password)
        i = 0
        while (it := h.next()) is not None:
            if i == index:
                return h
            i += 1
        h.close()
        raise ArchiveError("entry not found")

    def open_entry(self, e: Entry):
        return io.BufferedReader(_LAStream(self._seek(e.ref)), CHUNK)

    def extract(self, pairs, progress=None, cancel=None, conflict="rename"):
        """한 번 훑으면서 고른 항목만 쓴다."""
        want = {e.ref: (e, t) for e, t in pairs}
        total = sum(max(e.size, 0) for e, _ in pairs if not e.is_dir)
        done = 0
        written = []
        if not want:
            return written
        plan = _TargetPlan(pairs, conflict)
        h = _LAHandle(self.path, self.password)
        try:
            i = 0
            while want and (it := h.next()) is not None:
                if cancel and cancel():
                    raise Cancelled()
                hit = want.pop(i, None)
                i += 1
                if hit is None:
                    continue
                e, target = hit
                if e.is_dir:
                    plan.ensure_dir(target)
                    continue
                t, replace = plan.claim(target)
                if t is None:
                    done += max(e.size, 0)
                    continue
                tmp = t.with_name(t.name + ".zipsa-part") if replace else t
                try:
                    with open(tmp, "wb") as out:
                        while True:
                            if cancel and cancel():
                                raise Cancelled()
                            b = h.read(CHUNK)
                            if not b:
                                break
                            out.write(b)
                            done += len(b)
                            if progress:
                                progress(done, total, e.name)
                    if replace:
                        os.replace(tmp, t)
                except BaseException:
                    tmp.unlink(missing_ok=True)
                    raise
                _set_mtime(t, e.mtime)
                written.append(t)
        finally:
            h.close()
        return written


def libarchive_reader(path: Path, password: str | None = None) -> Reader:
    """내장 DLL이 있으면(Windows 11) 그것으로, 없으면 tar.exe로."""
    if ArchiveintReader.available():
        return ArchiveintReader(path, password)
    return LibarchiveReader(path)


# ---------------------------------------------------------------- RAR (도우미 zipsa-rar.exe = rardecode, BSD-2)
def rar_helper() -> str | None:
    """빌드한 exe 안(_internal/bin) 또는 소스 폴더(bin/)의 zipsa-rar.exe."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    p = base / "bin" / ("zipsa-rar.exe" if sys.platform == "win32" else "zipsa-rar")
    return str(p) if p.is_file() else None


def _rar_error(code: int, err: str) -> Exception:
    if code == 2:
        return PasswordRequired()
    if code == 3:
        return WrongPassword()
    if code == 4:
        return ArchiveError("damaged archive (checksum error): " + err)
    return ArchiveError(err or "rar helper failed")


class RarReader(Reader):
    """RAR 1.5~5 (솔리드·나눠진 RAR·비밀번호 포함) — Windows 내장 라이브러리가 못 여는 솔리드 RAR4도 읽는다."""
    kind = "rar"

    def __init__(self, path: Path, password: str | None = None):
        super().__init__(path)
        self.helper = rar_helper()
        if not self.helper:
            raise ArchiveError("zipsa-rar helper is missing")
        self.password = password
        self.archive_size = sum(p.stat().st_size for p in (_rar_volumes(path) or [path]))
        out = self._run(["list", str(path)])
        for line in out.splitlines():
            if not line.strip():
                continue
            d = json.loads(line)
            raw = d["name"]
            nm = names.nfc(raw).replace("\\", "/").rstrip("/")
            if not nm or nm in (".", ".."):
                continue
            self.entries.append(Entry(nm, d["size"] if not d["dir"] else 0, 0, d["dir"],
                                      float(d["mtime"]) if d["mtime"] > 0 else None, d["enc"], raw, "utf-8", d["i"]))
        tot = sum(max(e.size, 0) for e in self.entries) or 1
        for e in self.entries:
            e.csize = int(self.archive_size * max(e.size, 0) / tot)

    def _error(self, code: int, err: str) -> Exception:
        # RAR4에는 비밀번호 확인 값이 없어서, 틀린 비밀번호는 머리글·내용 체크섬 오류로만 드러난다
        if self.password and code in (1, 4) and ("crc" in err.lower() or "checksum" in err.lower()):
            return WrongPassword()
        return _rar_error(code, err)

    def _run(self, args: list[str]) -> str:
        r = subprocess.run([self.helper, *args], input=(self.password or "").encode("utf-8"),
                           capture_output=True, creationflags=NOWIN, timeout=3600)
        if r.returncode != 0:
            raise self._error(r.returncode, r.stderr.decode("utf-8", "replace").strip())
        return r.stdout.decode("utf-8", "replace")

    def test(self, progress=None, cancel=None) -> list[str]:
        """모든 항목을 한 번에 끝까지 풀어 체크섬을 본다(솔리드도 처음부터 한 번만). 문제 목록(비면 정상)."""
        total = self.total_size
        p = subprocess.Popen([self.helper, "test", str(self.path)], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NOWIN)
        p.stdin.write((self.password or "").encode("utf-8"))
        p.stdin.close()
        for line in p.stdout:
            if cancel and cancel():
                p.kill()
                p.wait()
                raise Cancelled()
            kind, _, val = line.decode("ascii", "replace").strip().partition(" ")
            if kind == "p" and progress:
                progress(min(int(val), total or int(val)), total, "")
        err = p.stderr.read().decode("utf-8", "replace").strip()
        code = p.wait()
        if code == 0:
            return []
        ex = self._error(code, err)
        if isinstance(ex, (WrongPassword, PasswordRequired)):
            raise ex
        return [str(ex)]

    def check_password(self) -> bool:
        """암호 걸린 항목 중 가장 작은 것을 끝까지 풀어 본다(체크섬이 맞아야 맞는 비밀번호)."""
        enc = [e for e in self.entries if e.encrypted and not e.is_dir]
        if not enc:
            return True
        e = min(enc, key=lambda x: max(x.size, 0))
        try:
            self._run(["cat", str(self.path), str(e.ref)])
            return True
        except (WrongPassword, PasswordRequired):
            return False

    def open_entry(self, e: Entry):
        """미리 보기·두 번 눌러 열기: 도우미가 표준 출력으로 내보내는 내용을 읽는다."""
        p = subprocess.Popen([self.helper, "cat", str(self.path), str(e.ref)], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NOWIN)
        p.stdin.write((self.password or "").encode("utf-8"))
        p.stdin.close()
        return _ProcStream(p, self._error)

    def extract(self, pairs, progress=None, cancel=None, conflict="rename"):
        jobs, written = [], []
        total = sum(max(e.size, 0) for e, _ in pairs if not e.is_dir)
        plan = _TargetPlan(pairs, conflict)
        for e, target in pairs:
            if e.is_dir:
                plan.ensure_dir(target)
                continue
            t, _ = plan.claim(target)          # 도우미가 임시 파일 → 바꿔치기로 쓴다
            if t is not None:
                jobs.append((e, t))
        if not jobs:
            return written
        by_index = {e.ref: (e, t) for e, t in jobs}
        fd, job_file = tempfile.mkstemp(prefix="zipsa-rar-", suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump([{"i": e.ref, "path": str(t)} for e, t in jobs], f, ensure_ascii=False)
        p = subprocess.Popen([self.helper, "extract", str(self.path), job_file], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NOWIN)
        try:
            p.stdin.write((self.password or "").encode("utf-8"))
            p.stdin.close()
            name = ""
            for line in p.stdout:
                if cancel and cancel():
                    p.kill()
                    raise Cancelled()
                kind, _, val = line.decode("ascii", "replace").strip().partition(" ")
                if kind == "p" and progress:
                    progress(min(int(val), total or int(val)), total, name)
                elif kind == "f":
                    e, t = by_index[int(val)]
                    written.append(t)
                    name = e.name
            err = p.stderr.read().decode("utf-8", "replace").strip()
            code = p.wait()
            if code != 0:
                raise self._error(code, err)
        except BaseException:
            if p.poll() is None:
                p.kill()
                p.wait()
            for _, t in jobs:                       # 쓰다 만 파일 정리
                Path(str(t) + ".zipsa-part").unlink(missing_ok=True)
            raise
        finally:
            Path(job_file).unlink(missing_ok=True)
        return written


class _ProcStream(io.RawIOBase):
    def __init__(self, p: subprocess.Popen, on_error=_rar_error):
        self.p = p
        self.on_error = on_error

    def readable(self):
        return True

    def readinto(self, b):
        data = self.p.stdout.read(len(b))
        if not data:
            code = self.p.wait()
            if code != 0:
                raise self.on_error(code, self.p.stderr.read().decode("utf-8", "replace").strip())
            return 0
        b[:len(data)] = data
        return len(data)

    def close(self):
        if not self.closed and self.p.poll() is None:
            self.p.kill()
            self.p.wait()
        super().close()


def _rar_volumes(path: Path) -> list[Path]:
    """name.part1.rar, name.part2.rar … (RAR이 스스로 나눈 파일)."""
    m = re.match(r"(?i)^(.*)\.part(\d+)\.rar$", path.name)
    if not m:
        return []
    width = len(m.group(2))
    out, i = [], 1
    while (p := path.with_name(f"{m.group(1)}.part{i:0{width}d}.rar")).is_file():
        out.append(p)
        i += 1
    return out


# ---------------------------------------------------------------- 풀기 계획
def top_level(entries: Iterable[Entry]) -> set[str]:
    return {e.name.split("/", 1)[0] for e in entries if e.name}


def archive_stem(path: Path) -> str:
    n = path.name
    n = re.sub(r"\.\d{3}$", "", n)
    n = re.sub(r"\.part\d+$", "", n, flags=re.I)
    for suf in (".tar.gz", ".tar.xz", ".tar.bz2", ".tar.zst"):
        if n.lower().endswith(suf):
            return n[: -len(suf)]
    return n.rsplit(".", 1)[0] if "." in n else n + "_files"


def plan_extract(reader: Reader, dest_root: Path, mode: str = "smart", skip_junk: bool = True,
                 exclude: set[str] | None = None, only: list[Entry] | None = None) -> tuple[Path, list[tuple[Entry, Path]]]:
    """mode: smart(폴더가 하나면 그대로, 여럿이면 새 폴더) · folder(늘 새 폴더) · here(그대로).
    folder: 압축 파일 안이 폴더 하나로 싸여 있으면 그 껍데기 폴더는 빼고 내용만 새 폴더에 넣는다
    (받은자료.zip → 받은자료/받은자료/… 처럼 겹치지 않게)."""
    exclude = exclude or set()
    items = [e for e in (only if only is not None else reader.entries)
             if not (skip_junk and names.is_junk(e.name)) and e.name not in exclude]
    tops = top_level(items)
    strip = ""
    if mode == "folder" and only is None and len(tops) == 1:
        top = next(iter(tops))
        if any(e.name.startswith(top + "/") and e.name.rstrip("/") != top for e in items):
            strip = top + "/"
    if mode == "here":
        base = dest_root
    elif mode == "smart" and len(tops) == 1 and (
            any(e.is_dir and e.name == next(iter(tops)) for e in items)
            or any(e.name.startswith(next(iter(tops)) + "/") for e in items)
            or len(items) == 1):
        base = dest_root
    else:
        base = names.unique_path(dest_root / archive_stem(reader.path))
    pairs = []
    root = os.path.normcase(os.path.abspath(base))
    for e in items:
        name = e.name[len(strip):] if strip and e.name.startswith(strip) else e.name
        if strip and e.name.rstrip("/") == strip.rstrip("/"):
            continue                    # 빼낸 껍데기 폴더 자체
        parts = names.safe_parts(name)         # ..·드라이브·금지 문자는 여기서 이미 걸러진다
        if not parts:
            continue
        t = base.joinpath(*parts)
        ap = os.path.normcase(os.path.abspath(t))
        if ap != root and not ap.startswith(root.rstrip(os.sep) + os.sep):
            continue                    # 폴더 밖으로 나가는 경로는 풀지 않는다(한 번 더 확인)
        pairs.append((e, t))
    return base, pairs


def extract_all(path, dest_root=None, password=None, mode="smart", skip_junk=True, exclude=None,
                progress=None, cancel=None, conflict="rename") -> Path:
    path = Path(path)
    dest_root = Path(dest_root) if dest_root else path.parent
    with open_archive(path, password) as r:
        if r.needs_password and not r.password:
            raise PasswordRequired()
        base, pairs = plan_extract(r, dest_root, mode, skip_junk, exclude)
        base.mkdir(parents=True, exist_ok=True)
        r.extract(pairs, progress, cancel, conflict)
        return base


# ---------------------------------------------------------------- 만들기
@dataclass
class CreateOptions:
    fmt: str = "zip"              # CREATE_FORMATS
    method: str = "deflate"       # zip: deflate · zstd · store
    level: int = 6                # 0(저장)…9(가장 작게)
    password: str = ""
    encrypt_names: bool = False   # 7z: 파일 이름까지 암호화
    split_bytes: int = 0          # 0 = 나누지 않음
    independent: bool = False     # 나눌 때 각 조각을 따로 열리는 압축 파일로(메일용)
    skip_junk: bool = True
    threads: int = 0


@dataclass
class SourceFile:
    path: Path
    arcname: str
    size: int
    is_dir: bool = False
    mtime: float | None = None          # 폴더 목록에서 받은 값(파일마다 다시 묻지 않게)

    def get_mtime(self) -> float:
        if self.mtime is None:
            try:
                self.mtime = self.path.stat().st_mtime
            except OSError:
                self.mtime = time.time()
        return self.mtime


def collect(sources: Iterable[str | Path], skip_junk: bool = True) -> list[SourceFile]:
    """압축할 파일 목록. os.scandir가 주는 크기·시각을 그대로 써서(Windows는 목록에 들어 있음)
    파일마다 디스크에 다시 묻지 않는다."""
    out: list[SourceFile] = []

    def walk(d: Path, base: Path):
        try:
            with os.scandir(d) as it:
                ents = sorted(it, key=lambda x: x.name)
        except OSError:
            return
        subdirs = []
        for de in ents:
            p = Path(de.path)
            arc = names.nfc(p.relative_to(base).as_posix())
            try:
                if de.is_dir(follow_symlinks=False):
                    if skip_junk and names.is_junk(arc + "/x"):
                        continue
                    subdirs.append((p, arc, de))
                elif de.is_file():
                    if skip_junk and names.is_junk(arc):
                        continue
                    st = de.stat()
                    out.append(SourceFile(p, arc, st.st_size, False, st.st_mtime))
            except OSError:
                continue
        for p, arc, de in subdirs:
            try:
                mt = de.stat().st_mtime
            except OSError:
                mt = None
            out.append(SourceFile(p, arc, 0, True, mt))
            walk(p, base)

    for s in sources:
        s = Path(s)
        if s.is_dir():
            out.append(SourceFile(s, names.nfc(s.name), 0, True, s.stat().st_mtime))
            walk(s, s.parent)
        elif s.is_file():
            if skip_junk and names.is_junk(s.name):
                continue
            st = s.stat()
            out.append(SourceFile(s, names.nfc(s.name), st.st_size, False, st.st_mtime))
    return out


def zstd_level(level: int) -> int:
    return max(1, min(19, round(1 + (max(level, 1) - 1) * 18 / 8)))


def default_suffix(fmt: str) -> str:
    return "." + fmt


def create(sources, out_path, opts: CreateOptions, progress: Progress | None = None,
           cancel: Callable[[], bool] | None = None) -> list[Path]:
    """압축 파일을 만들고 만든 파일 목록을 돌려준다(나누면 여러 개)."""
    files = collect(sources, opts.skip_junk) if not (sources and isinstance(sources[0], SourceFile)) else list(sources)
    if not files:
        raise ArchiveError("nothing to compress")
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if opts.split_bytes and opts.independent and opts.fmt in ("zip", "7z"):
        return _create_independent(files, out_path, opts, progress, cancel)
    total = sum(f.size for f in files)
    tracker = _Tracker(total, progress, cancel)
    tmp = out_path.with_name(out_path.name + ".zipsa-part")
    try:
        _write_one(files, tmp, opts, tracker)
        final = names.unique_path(out_path)
        os.replace(tmp, final)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    if opts.split_bytes and final.stat().st_size > opts.split_bytes:
        return split_file(final, opts.split_bytes)
    return [final]


class _Tracker:
    def __init__(self, total, progress, cancel):
        self.total, self.progress, self.cancel = max(total, 1), progress, cancel
        self.done = 0

    def add(self, n, name=""):
        self.done += n
        if self.progress:
            self.progress(min(self.done, self.total), self.total, name)

    def check(self):
        if self.cancel and self.cancel():
            raise Cancelled()


class _ProgressFile(io.RawIOBase):
    def __init__(self, f, tracker: _Tracker, name: str):
        self.f, self.t, self.name = f, tracker, name

    def readable(self):
        return True

    def readinto(self, b):
        self.t.check()
        n = self.f.readinto(b)
        if n:
            self.t.add(n, self.name)
        return n

    def read(self, n=-1):
        self.t.check()
        b = self.f.read(n)
        if b:
            self.t.add(len(b), self.name)
        return b


class _ProgressBuffered(io.BufferedIOBase):
    """py7zr.writef는 BufferedIOBase(크기를 seek로 잼)만 받는다."""

    def __init__(self, f, tracker: _Tracker, name: str):
        self.f, self.t, self.name = f, tracker, name

    def readable(self):
        return True

    def seekable(self):
        return True

    def seek(self, off, whence=0):
        return self.f.seek(off, whence)

    def tell(self):
        return self.f.tell()

    def read(self, n=-1):
        self.t.check()
        b = self.f.read(n)
        if b:
            self.t.add(len(b), self.name)
        return b

    def read1(self, n=-1):
        return self.read(n)


def _safe_arcname(n: str) -> bool:
    parts = n.replace("\\", "/").split("/")
    return bool(n) and not n.startswith("/") and ":" not in n and ".." not in parts


def _zip_info(f: SourceFile, compress_type: int, level) -> zipfile.ZipInfo:
    t = time.localtime(max(f.get_mtime(), 315532800))[:6]          # ZIP 시각은 1980년부터
    zi = zipfile.ZipInfo(f.arcname + ("/" if f.is_dir else ""), t)
    if f.is_dir:
        zi.external_attr = (0o40755 << 16) | 0x10
        zi.compress_type = zipfile.ZIP_STORED
    else:
        zi.external_attr = 0o644 << 16
        zi.file_size = f.size
        zi.compress_type = compress_type
        if level is not None:
            zi.compress_level = level
    return zi


def _write_one(files: list[SourceFile], out: Path, opts: CreateOptions, t: _Tracker):
    fmt = opts.fmt
    if fmt == "zip":
        if opts.password:
            import pyzipper
            ct = zipfile.ZIP_STORED if opts.method == "store" or opts.level == 0 else zipfile.ZIP_DEFLATED
            with pyzipper.AESZipFile(out, "w", compression=ct, compresslevel=opts.level or None,
                                     encryption=pyzipper.WZ_AES, allowZip64=True) as z:
                z.setpassword(opts.password.encode("utf-8"))
                z.setencryption(pyzipper.WZ_AES, nbits=256)
                for f in files:
                    t.check()
                    if f.is_dir:
                        z.writestr(f.arcname + "/", b"")
                        continue
                    with open(f.path, "rb") as src:
                        data = src.read()          # pyzipper는 스트림 쓰기에서 AES를 지원하지 않는다
                    zi = z.zipinfo_cls(f.arcname, time.localtime(max(f.get_mtime(), 315532800))[:6])
                    zi.compress_type = ct
                    z.writestr(zi, data)
                    t.add(len(data), f.arcname)
            return
        if opts.method == "store" or opts.level == 0:
            ct, lv = zipfile.ZIP_STORED, None
        elif opts.method == "zstd" and hasattr(zipfile, "ZIP_ZSTANDARD"):
            ct, lv = zipfile.ZIP_ZSTANDARD, zstd_level(opts.level)
        else:
            ct, lv = zipfile.ZIP_DEFLATED, opts.level
        with zipfile.ZipFile(out, "w", ct, allowZip64=True) as z:
            for f in files:
                t.check()
                zi = _zip_info(f, ct, lv)
                if f.is_dir:
                    z.writestr(zi, b"")
                    continue
                bufsize = CHUNK if f.size >= CHUNK else f.size + 1     # 작은 파일에 1MB 버퍼를 잡지 않는다
                with open(f.path, "rb") as src, z.open(zi, "w", force_zip64=f.size > (1 << 31)) as dst:
                    while True:
                        t.check()
                        b = src.read(bufsize)
                        if not b:
                            break
                        dst.write(b)
                        t.add(len(b), f.arcname)
        return
    if fmt == "7z":
        import py7zr
        filters = [{"id": py7zr.FILTER_LZMA2, "preset": max(0, min(9, opts.level))}] if opts.level else \
                  [{"id": py7zr.FILTER_COPY}]
        if opts.password:
            filters.append({"id": py7zr.FILTER_CRYPTO_AES256_SHA256})
        with py7zr.SevenZipFile(out, "w", filters=filters, password=opts.password or None,
                                header_encryption=bool(opts.password and opts.encrypt_names)) as z:
            for f in files:
                t.check()
                if f.is_dir:
                    z.write(f.path, f.arcname)
                    continue
                with open(f.path, "rb") as src:
                    # py7zr의 writef는 이름마다 가짜 경로를 디스크에서 확인해(파일 2만 개에 30초 넘게) 느리다.
                    # 이름은 collect가 상대 경로로만 만들므로 여기서 글자로 확인하고 바로 쓴다.
                    w = getattr(z, "_writef", None) if _safe_arcname(f.arcname) else None
                    (w or z.writef)(_ProgressBuffered(src, t, f.arcname), f.arcname)
        return
    if fmt.startswith("tar"):
        mode = {"tar": "w", "tar.gz": "w:gz", "tar.xz": "w:xz", "tar.bz2": "w:bz2", "tar.zst": "w:zst"}[fmt]
        kw = {}
        if fmt in ("tar.gz", "tar.bz2"):
            kw["compresslevel"] = max(1, opts.level)
        elif fmt == "tar.xz":
            kw["preset"] = opts.level
        elif fmt == "tar.zst":
            kw["level"] = zstd_level(opts.level)
        with tarfile.open(out, mode, format=tarfile.PAX_FORMAT, **kw) as tf:
            for f in files:
                t.check()
                ti = tf.gettarinfo(str(f.path), f.arcname)
                if f.is_dir:
                    tf.addfile(ti)
                    continue
                with open(f.path, "rb") as src:
                    tf.addfile(ti, _ProgressFile(src, t, f.arcname))
        return
    raise ArchiveError(f"unknown format: {fmt}")


def _create_independent(files, out_path: Path, opts: CreateOptions, progress, cancel) -> list[Path]:
    """조각마다 따로 열리는 압축 파일로 나눈다: 이름.part1.zip, 이름.part2.zip …
    한 파일이 조각 크기보다 크면 그 조각만 .001 .002로 나눈다."""
    limit = opts.split_bytes
    groups: list[list[SourceFile]] = []
    cur: list[SourceFile] = []
    cur_size = 0
    for f in files:
        if f.is_dir:
            continue
        cost = f.size + 512 + len(f.arcname.encode()) * 2
        if cur and cur_size + cost > limit * 0.97:
            groups.append(cur)
            cur, cur_size = [], 0
        cur.append(f)
        cur_size += cost
    if cur:
        groups.append(cur)
    total = sum(f.size for f in files)
    t = _Tracker(total, progress, cancel)
    stem = out_path.name[: -len(out_path.suffix)] if out_path.suffix else out_path.name
    suffix = out_path.suffix or ".zip"
    outs: list[Path] = []
    single = len(groups) == 1
    for i, g in enumerate(groups, 1):
        target = out_path if single else out_path.with_name(f"{stem}.part{i}{suffix}")
        target = names.unique_path(target)
        tmp = target.with_name(target.name + ".zipsa-part")
        try:
            _write_one(g, tmp, opts, t)
            os.replace(tmp, target)
        except BaseException:
            tmp.unlink(missing_ok=True)
            for o in outs:
                o.unlink(missing_ok=True)
            raise
        if target.stat().st_size > limit:
            outs += split_file(target, limit)
        else:
            outs.append(target)
    return outs


def split_file(path: Path, size: int) -> list[Path]:
    """7-Zip과 같은 방식으로 나눈다: 이름.zip.001, 이름.zip.002 … (원본은 지움)"""
    outs = []
    with open(path, "rb") as f:
        i = 1
        while True:
            p = path.with_name(f"{path.name}.{i:03d}")
            written = 0
            with open(p, "wb") as o:
                while written < size:
                    b = f.read(min(CHUNK, size - written))
                    if not b:
                        break
                    o.write(b)
                    written += len(b)
            if written == 0:
                p.unlink()
                break
            outs.append(p)
            i += 1
    path.unlink()
    return outs


# ---------------------------------------------------------------- 압축 전 결과 미리 보기
ALREADY_COMPRESSED = {
    "jpg", "jpeg", "png", "gif", "webp", "heic", "avif", "mp3", "aac", "m4a", "ogg", "opus", "flac", "mp4", "mkv",
    "mov", "avi", "webm", "zip", "7z", "rar", "gz", "xz", "bz2", "zst", "docx", "xlsx", "pptx", "hwpx", "apk",
    "jar", "pdf", "woff2",
}


@dataclass
class Estimate:
    total: int
    est_size: int
    seconds: float
    compressed_share: float      # 이미 압축된 파일이 차지하는 비율(바이트)
    files: int
    sample_bytes: int = 0
    by_ext: dict = field(default_factory=dict)

    @property
    def ratio(self) -> float:
        return self.est_size / self.total if self.total else 1.0


def _codec(opts: CreateOptions):
    lv = opts.level
    if lv == 0 or (opts.fmt == "zip" and opts.method == "store") or opts.fmt == "tar":
        return None
    if opts.fmt in ("7z", "tar.xz"):
        return lambda b: lzma.compress(b, preset=lv)
    if opts.fmt == "tar.bz2":
        return lambda b: bz2.compress(b, max(1, lv))
    if (opts.fmt == "zip" and opts.method == "zstd" and not opts.password) or opts.fmt == "tar.zst":
        if zstd:
            zl = zstd_level(lv)
            return lambda b: zstd.compress(b, level=zl)
    return lambda b: zlib.compress(b, lv)


def estimate(files: list[SourceFile], opts: CreateOptions, budget: int = 12 << 20, chunk: int = 192 << 10) -> Estimate:
    regular = [f for f in files if not f.is_dir]
    total = sum(f.size for f in regular)
    comp_bytes = sum(f.size for f in regular if f.path.suffix.lower().lstrip(".") in ALREADY_COMPRESSED)
    codec = _codec(opts)
    overhead = sum(100 + 2 * len(f.arcname.encode()) for f in files)
    if codec is None or total == 0:
        return Estimate(total, total + overhead, total / (400 << 20), comp_bytes / total if total else 0, len(regular))
    ordered = sorted(regular, key=lambda f: -f.size)
    step = max(1, len(ordered) // max(1, budget // chunk))
    sample = ordered[::step][: max(1, budget // chunk)]
    ratios: dict[str, list[float]] = {}
    raw_n = comp_n = 0
    t0 = time.perf_counter()
    for f in sample:
        try:
            with open(f.path, "rb") as fh:
                if f.size > chunk * 2:
                    fh.seek(f.size // 2)
                b = fh.read(chunk)
        except OSError:
            continue
        if not b:
            continue
        c = len(codec(b))
        raw_n += len(b)
        comp_n += c
        ratios.setdefault(f.path.suffix.lower(), []).append(c / len(b))
    elapsed = max(time.perf_counter() - t0, 1e-4)
    overall = comp_n / raw_n if raw_n else 1.0
    est = 0
    for f in regular:
        r = ratios.get(f.path.suffix.lower())
        est += f.size * (sum(r) / len(r) if r else overall)
    speed = raw_n / elapsed if raw_n else 50 << 20
    return Estimate(total, int(min(est, total * 1.01)) + overhead, total / speed, comp_bytes / total if total else 0,
                    len(regular), raw_n, {k: sum(v) / len(v) for k, v in ratios.items()})


# ---------------------------------------------------------------- 보내기 맞춤 설정
MB = 1024 * 1024
PRESETS = {
    "standard": CreateOptions("zip", "deflate", 6),
    "mail": CreateOptions("zip", "deflate", 6, split_bytes=18 * MB, independent=True),   # 메일 첨부 25MB(인코딩 포함)
    "messenger": CreateOptions("zip", "deflate", 6, split_bytes=300 * MB, independent=True),
    "usb": CreateOptions("zip", "deflate", 5, split_bytes=4000 * MB),                  # FAT32 한 파일 4GB 제한
    "smallest": CreateOptions("7z", "", 9),
    "fastest": CreateOptions("zip", "deflate", 1),
}


def preset(name: str) -> CreateOptions:
    import copy
    return copy.deepcopy(PRESETS.get(name, PRESETS["standard"]))


# ---------------------------------------------------------------- 압축 단계 (숫자 대신 쓰임새로 고름)
LEVELS = {"store": 0, "fast": 1, "normal": 6, "small": 8, "max": 9}


def level_name(level: int) -> str:
    return min(LEVELS, key=lambda k: abs(LEVELS[k] - level))


# ---------------------------------------------------------------- 만든 뒤 검사
def verify(outs: list[Path], password: str | None = None, progress: Progress | None = None,
           cancel: Callable[[], bool] | None = None) -> list[str]:
    """만든 압축 파일을 다시 열어 끝까지 읽어 본다. 문제가 있는 파일 이름 목록(비면 정상)."""
    bad: list[str] = []
    firsts = [o for o in outs if not re.search(r"\.\d{3}$", o.name) or o.name.endswith(".001")]
    for o in firsts:
        try:
            with open_archive(o, password or None) as r:
                if isinstance(r, (ZipReader, RarReader, TarReader)):
                    bad += r.test(progress, cancel)
                elif isinstance(r, SevenZipReader):
                    r._reopen()
                    res = r.z.testzip()
                    if res:
                        bad.append(str(res))
                else:
                    total = r.total_size
                    done = 0
                    for e in r.entries:
                        if e.is_dir:
                            continue
                        with r.open_entry(e) as f:
                            while True:
                                if cancel and cancel():
                                    raise Cancelled()
                                b = f.read(CHUNK)
                                if not b:
                                    break
                                done += len(b)
                                if progress:
                                    progress(done, total, e.name)
        except (Cancelled, PasswordRequired, WrongPassword):
            raise                        # 비밀번호 문제는 부르는 쪽이 묻거나 알린다
        except Exception as ex:          # 열리지 않으면 그 압축 파일 전체가 문제
            bad.append(f"{o.name}: {ex}")
    return bad

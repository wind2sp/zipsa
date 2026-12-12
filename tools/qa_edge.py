r"""경계 상황 검수: 손상·잘린 파일, 엉뚱한 파일, 빈 압축 파일, 파일 아주 많음, 긴 경로, Windows 예약 이름,
대소문자만 다른 이름, 같은 이름 두 번, 이미 있는 파일과 겹칠 때.

    python tools/qa_edge.py [작업 폴더]

기대: 이상한 입력은 ArchiveError(사람이 읽을 수 있는 오류)로 끝나고, 멈추거나 쓰다 만 파일을 남기지 않는다."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from zipsa_app import engine  # noqa: E402

RAR = r"C:\Program Files\WinRAR\Rar.exe"
TAR = r"C:\Windows\System32\tar.exe"
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
rows: list[tuple[str, str, str]] = []
fails = 0


def record(case: str, ok: bool, detail: str):
    global fails
    fails += not ok
    rows.append((case, "ok" if ok else "문제", detail))


def with_timeout(fn, seconds=60):
    out = {}

    def run():
        try:
            out["v"] = fn()
        except BaseException as e:      # noqa: BLE001
            out["e"] = e
    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(seconds)
    if t.is_alive():
        raise TimeoutError(f"no answer in {seconds}s")
    if "e" in out:
        raise out["e"]
    return out.get("v")


def open_and_extract(p: Path, dest: Path, password=None):
    r = engine.open_archive(p, password)
    try:
        _, pairs = engine.plan_extract(r, dest, mode="here")
        return r, r.extract(pairs)
    finally:
        if hasattr(r, "close"):
            r.close()


def sample_archives(work: Path) -> dict[str, Path]:
    src = work / "src" / "자료"
    src.mkdir(parents=True, exist_ok=True)
    (src / "한글.txt").write_bytes(("집사 " * 50000).encode())
    (src / "rand.bin").write_bytes(os.urandom(400_000))
    out = {}
    out["zip"] = engine.create([src], work / "s.zip", engine.CreateOptions("zip", "deflate", 6))[0]
    out["7z"] = engine.create([src], work / "s.7z", engine.CreateOptions("7z", "lzma2", 6))[0]
    out["tar.gz"] = engine.create([src], work / "s.tar.gz", engine.CreateOptions("tar.gz", "deflate", 6))[0]
    if Path(RAR).is_file():
        p = work / "s.rar"
        subprocess.run([RAR, "a", "-idq", "-ma5", "-s", str(p), "자료"], cwd=work / "src", creationflags=NOWIN)
        out["rar"] = p
    if Path(TAR).is_file():
        p = work / "s.iso"
        subprocess.run([TAR, "--format", "iso9660", "-cf", str(p), "자료"], cwd=work / "src", creationflags=NOWIN)
        out["iso"] = p
    return out


def main() -> int:
    work = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="zipsa-edge-"))
    work = work / time.strftime("edge-%H%M%S")
    work.mkdir(parents=True)
    arcs = sample_archives(work)

    # 1) 잘린 파일 (앞 60%만)
    for kind, p in arcs.items():
        cut = work / f"cut.{p.name}"
        cut.write_bytes(p.read_bytes()[: int(p.stat().st_size * 0.6)])
        dest = work / f"x-cut-{kind}"
        try:
            with_timeout(lambda: open_and_extract(cut, dest))
            bad = engine.verify([cut])
            record(f"잘린 {kind}", bool(bad), "열렸지만 검사가 문제를 찾음" if bad else "문제를 못 찾음")
        except engine.ArchiveError as e:
            record(f"잘린 {kind}", True, f"ArchiveError: {str(e)[:70]}")
        except TimeoutError as e:
            record(f"잘린 {kind}", False, str(e))
        except Exception as e:           # noqa: BLE001
            record(f"잘린 {kind}", False, f"{type(e).__name__}: {str(e)[:70]}")
        left = list(dest.rglob("*.zipsa-part")) if dest.exists() else []
        if left:
            record(f"잘린 {kind} 임시 파일", False, f"{len(left)}개 남음")

    # 2) 중간 바이트 망가뜨림
    for kind, p in arcs.items():
        b = bytearray(p.read_bytes())
        for i in range(len(b) // 2, len(b) // 2 + 64):
            b[i] ^= 0x5A
        bad_p = work / f"flip.{p.name}"
        bad_p.write_bytes(bytes(b))
        try:
            v = with_timeout(lambda: engine.verify([bad_p]))
            if not v and kind == "iso":
                record(f"손상 {kind}", True, "찾을 수 없음 — ISO 형식에는 내용 체크섬이 없다(형식 한계)")
            else:
                record(f"손상 {kind}", bool(v), f"검사: {v[0][:70]}" if v else "검사가 손상을 못 찾음")
        except engine.ArchiveError as e:
            record(f"손상 {kind}", True, f"ArchiveError: {str(e)[:70]}")
        except Exception as e:           # noqa: BLE001
            record(f"손상 {kind}", False, f"{type(e).__name__}: {str(e)[:70]}")

    # 3) 엉뚱한 파일·빈 파일
    for name, data in (("garbage.zip", os.urandom(5000)), ("garbage.rar", b"Rar!\x1a\x07\x01\x00" + os.urandom(3000)),
                       ("garbage.7z", b"7z\xbc\xaf\x27\x1c" + os.urandom(3000)), ("empty.zip", b""),
                       ("text.zip", "그냥 글자 파일".encode())):
        p = work / name
        p.write_bytes(data)
        try:
            with_timeout(lambda: open_and_extract(p, work / f"x-{name}"))
            record(name, False, "오류 없이 열림")
        except engine.ArchiveError as e:
            record(name, True, f"ArchiveError: {str(e)[:70]}")
        except Exception as e:           # noqa: BLE001
            record(name, False, f"{type(e).__name__}: {str(e)[:70]}")

    # 4) 항목이 하나도 없는 ZIP
    p = work / "noentries.zip"
    zipfile.ZipFile(p, "w").close()
    try:
        r, w = open_and_extract(p, work / "x-noentries")
        record("항목 0개 ZIP", len(r.entries) == 0, f"항목 {len(r.entries)}개, 쓴 파일 {len(w)}개")
    except Exception as e:               # noqa: BLE001
        record("항목 0개 ZIP", False, f"{type(e).__name__}: {e}")

    # 5) 파일 20,000개
    many = work / "many" / "많은 파일"
    many.mkdir(parents=True)
    for i in range(20000):
        (many / f"f{i:05d}.txt").write_bytes(b"x" * (i % 100))
    t = time.time()
    arc = engine.create([many], work / "many.zip", engine.CreateOptions("zip", "deflate", 6))[0]
    t_create = time.time() - t
    t = time.time()
    r, w = open_and_extract(arc, work / "x-many")
    t_ext = time.time() - t
    record("파일 20,000개 ZIP", len(w) == 20000, f"만들기 {t_create:.1f}s · 열고 풀기 {t_ext:.1f}s · {len(w)}개")

    # 6) 긴 경로 (260자 넘음)
    deep = "/".join(["아주긴폴더이름" * 3] * 8) + "/끝.txt"
    p = work / "longpath.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr(deep, b"deep")
    dest = work / "x-long"
    try:
        r, w = open_and_extract(p, dest)
        ok = len(w) == 1 and w[0].read_bytes() == b"deep"
        record("긴 경로(약 %d자)" % len(str(dest / deep)), ok, "풀림" if ok else f"쓴 파일 {len(w)}")
    except Exception as e:               # noqa: BLE001
        record("긴 경로(약 %d자)" % len(str(dest / deep)), False, f"{type(e).__name__}: {str(e)[:90]}")

    # 7) Windows 예약·금지 이름, 대소문자만 다른 이름, 같은 이름 두 번
    p = work / "names.zip"
    with zipfile.ZipFile(p, "w") as z:
        for n in ("CON.txt", "aux", "nul.tar.gz", "a:b.txt", 'q"x?.txt', "끝 점.", "공백 끝 ", "Read.txt", "read.txt"):
            z.writestr(n, n.encode())
        z.writestr("dup.txt", b"first")
        z.writestr("dup.txt", b"second")
    import warnings
    warnings.simplefilter("ignore")
    dest = work / "x-names"
    try:
        r, w = open_and_extract(p, dest)
        got = sorted(x.name for x in dest.iterdir())
        record("예약·금지·대소문자·같은 이름", len(w) == 11, f"{len(w)}개 씀: {got}")
    except Exception as e:               # noqa: BLE001
        record("예약·금지·대소문자·같은 이름", False, f"{type(e).__name__}: {str(e)[:90]}")

    # 8) 이미 있는 파일과 겹칠 때: rename · skip · overwrite
    for policy, expect in (("rename", (b"old", b"new")), ("skip", (b"old", None)), ("overwrite", (b"new", None))):
        dest = work / f"x-conflict-{policy}"
        dest.mkdir()
        (dest / "a.txt").write_bytes(b"old")
        p = work / "conflict.zip"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("a.txt", b"new")
        r = engine.open_archive(p)
        _, pairs = engine.plan_extract(r, dest, mode="here")
        r.extract(pairs, conflict=policy)
        r.close()
        a = (dest / "a.txt").read_bytes()
        other = [x for x in dest.iterdir() if x.name != "a.txt"]
        b = other[0].read_bytes() if other else None
        record(f"겹침 {policy}", (a, b) == expect, f"a.txt={a!r} 다른 파일={[x.name for x in other]}")

    print("| 상황 | 결과 | 내용 |")
    print("|---|---|---|")
    for c, ok, d in rows:
        print(f"| {c} | {ok} | {d} |")
    print(f"\n문제 {fails}건 · 작업 폴더 {work}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())

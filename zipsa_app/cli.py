"""명령줄 도구.

  Zipsa.exe x  <압축 파일> [-o 풀 곳] [-p 암호] [--mode smart|folder|here] [--skip-risky]
  Zipsa.exe a  <만들 파일> <파일·폴더…> [--preset standard|mail|messenger|usb|smallest|fastest]
                [--format zip|7z|tar.gz|…] [--level store|fast|normal|small|max] [-p 암호] [--split 100M]
  Zipsa.exe l  <압축 파일> [-p 암호]          목록
  Zipsa.exe check <압축 파일> [--json]       안심 검사만 (위험 2, 주의 1, 문제 없음 0)
  Zipsa.exe t  <압축 파일> [-p 암호]          끝까지 읽어 손상 검사
개발할 때는  python zipsa_main.py x 파일.zip  처럼 쓴다.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, engine, safety
from .common import human_size

VERBS = ("x", "a", "l", "check", "t")


def attach_console():
    """창 모드 exe를 명령 프롬프트에서 실행했을 때 그 콘솔에 글을 쓴다."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return
    try:
        import ctypes
        if ctypes.windll.kernel32.AttachConsole(-1):
            sys.stdout = open("CONOUT$", "w", encoding="utf-8", errors="replace")
            sys.stderr = sys.stdout
            print()
    except Exception:
        pass


def _size(s: str) -> int:
    s = s.strip().upper()
    mult = {"K": 1 << 10, "M": 1 << 20, "G": 1 << 30}.get(s[-1:], 1)
    return int(float(s.rstrip("KMGB") or 0) * mult)


def _bar(done, total, name):
    if total:
        pct = done * 100 // total
        sys.stdout.write(f"\r{pct:3d}%  {name[-60:]:<60}")
        sys.stdout.flush()


def main(argv: list[str]) -> int:
    attach_console()
    ap = argparse.ArgumentParser(prog="zipsa", description=f"Zipsa {__version__} — archiver")
    sub = ap.add_subparsers(dest="cmd", required=True)
    x = sub.add_parser("x", help="extract")
    x.add_argument("archive")
    x.add_argument("-o", "--out")
    x.add_argument("-p", "--password")
    x.add_argument("--mode", default="smart", choices=("smart", "folder", "here"))
    x.add_argument("--skip-risky", action="store_true")
    a = sub.add_parser("a", help="create")
    a.add_argument("output")
    a.add_argument("sources", nargs="+")
    a.add_argument("--preset", default="standard", choices=tuple(engine.PRESETS))
    a.add_argument("--format", choices=engine.CREATE_FORMATS)
    a.add_argument("--method", choices=("deflate", "zstd", "store"))
    a.add_argument("--level", choices=tuple(engine.LEVELS))
    a.add_argument("-p", "--password")
    a.add_argument("--split")
    for n in ("l", "t"):
        s = sub.add_parser(n, help="list" if n == "l" else "test")
        s.add_argument("archive")
        s.add_argument("-p", "--password")
    c = sub.add_parser("check", help="safety check")
    c.add_argument("archive")
    c.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        return _run(args)
    except engine.PasswordRequired:
        print("password required (-p)", file=sys.stderr)
        return 3
    except engine.WrongPassword:
        print("wrong password", file=sys.stderr)
        return 3
    except (engine.ArchiveError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 4


def _run(args) -> int:
    if args.cmd == "x":
        with engine.open_archive(args.archive, args.password) as r:
            if r.needs_password and not args.password:
                raise engine.PasswordRequired()
            f = safety.analyze(r.entries, r.archive_size)
            excl = safety.risky_names(f) if args.skip_risky else set()
            base, pairs = engine.plan_extract(r, Path(args.out or Path(args.archive).parent), args.mode, True, excl)
            base.mkdir(parents=True, exist_ok=True)
            written = r.extract(pairs, _bar)
        print(f"\n{len(written)} files -> {base}")
        return 0
    if args.cmd == "a":
        o = engine.preset(args.preset)
        if args.format:
            o.fmt = args.format
        if args.method:
            o.method = args.method
        if args.level:
            o.level = engine.LEVELS[args.level]
        if args.password:
            o.password = args.password
        if args.split:
            o.split_bytes = _size(args.split)
        outs = engine.create(args.sources, args.output, o, _bar)
        bad = engine.verify(outs, o.password or None)
        print()
        for p in outs:
            print(f"{p}  {human_size(p.stat().st_size)}")
        if bad:
            print("verify failed:", *bad, sep="\n  ", file=sys.stderr)
            return 5
        return 0
    if args.cmd == "l":
        with engine.open_archive(args.archive, args.password) as r:
            for e in r.entries:
                print(f"{'D' if e.is_dir else ' '}{'*' if e.encrypted else ' '} {human_size(e.size):>10}  {e.name}")
            print(f"{len(r.entries)} entries, {human_size(r.total_size)}")
        return 0
    if args.cmd == "t":
        bad = engine.verify([Path(args.archive)], args.password)
        print("OK" if not bad else "\n".join(bad))
        return 0 if not bad else 5
    if args.cmd == "check":
        with engine.open_archive(args.archive) as r:
            f = safety.analyze(r.entries, r.archive_size)
        if args.json:
            print(json.dumps([vars(x) for x in f], ensure_ascii=False, indent=2))
        else:
            for x in f:
                print(f"[{x.level}] {x.code} {x.name} {x.detail}".rstrip())
            print(safety.summary(f))
        return {"danger": 2, "warn": 1}.get(safety.summary(f), 0)
    return 1

"""홈페이지 website/config.json 만들기 — GitHub 최신 릴리스의 version.json을 읽어 버전·날짜·파일 크기·SHA-256을 채운다.

    python tools/make_site_config.py            # 최신 릴리스 기준
    python tools/make_site_config.py --check    # 지금 config.json이 최신 릴리스와 같은지만 확인

새 버전을 배포한 뒤 이걸 돌리고 website/config.json 하나만 /www/zipsa/ 에 다시 올리면 된다.
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

REPO = "https://github.com/wind2sp/zipsa"
VERSION_URL = REPO + "/releases/latest/download/version.json"
OUT = Path(__file__).resolve().parents[1] / "website" / "config.json"
FILES = {"setup": "Zipsa-win64-setup.exe", "win": "Zipsa-win64.zip"}


def mb(n: int) -> str:
    return f"{n / 1024 / 1024:.1f} MB"


def build() -> dict:
    with urllib.request.urlopen(urllib.request.Request(VERSION_URL, headers={"User-Agent": "zipsa-site"}), timeout=30) as r:
        v = json.loads(r.read().decode("utf-8"))
    files = v.get("files") or {}
    downloads = {}
    for key, name in FILES.items():
        f = files.get(key) or {}
        downloads[key] = {
            "url": f"{REPO}/releases/latest/download/{name}",
            "fileName": name,
            "size": mb(f["size"]) if f.get("size") else "",
            "sha256": f.get("sha256", ""),
        }
    return {
        "version": v["version"],
        "releaseDate": v.get("date", ""),
        "public": True,
        "repoUrl": REPO,
        "releaseUrl": REPO + "/releases/latest",
        "copyright": "© 2026 NINEROW partners Co., Ltd. (나인로우파트너스(주)) and Zipsa contributors · wind2sp@9rowpar.com",
        "downloads": downloads,
    }


def main() -> int:
    cfg = build()
    text = json.dumps(cfg, ensure_ascii=False, indent=2) + "\n"
    if "--check" in sys.argv:
        same = OUT.is_file() and OUT.read_text("utf-8") == text
        print("same" if same else "differs")
        return 0 if same else 1
    OUT.write_text(text, "utf-8")
    print(f"wrote {OUT} · {cfg['version']} · {cfg['releaseDate']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

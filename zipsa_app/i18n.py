"""화면 문구 — locales/<언어>.json (ko 기준, en·ja·zh). 키는 네 파일이 모두 같아야 한다(selftest가 검사)."""
from __future__ import annotations

import json
import locale
import sys

from .common import resource

LANGS = {"ko": "한국어", "en": "English", "ja": "日本語", "zh": "简体中文"}
_cur = "en"
_tables: dict[str, dict] = {}


def _load(lang: str) -> dict:
    if lang not in _tables:
        try:
            _tables[lang] = json.loads(resource("zipsa_app", "locales", f"{lang}.json").read_text("utf-8"))
        except (OSError, ValueError):
            _tables[lang] = {}
    return _tables[lang]


def system_lang() -> str:
    code = ""
    if sys.platform == "win32":
        try:
            import ctypes
            lcid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            code = {0x12: "ko", 0x11: "ja", 0x04: "zh"}.get(lcid & 0x3FF, "en")
        except Exception:
            code = ""
    if not code:
        loc = (locale.getlocale()[0] or "").lower()
        code = next((k for k in LANGS if loc.startswith(k) or loc.startswith({"ko": "korean", "ja": "japanese",
                                                                               "zh": "chinese"}.get(k, "~"))), "en")
    return code


def set_lang(lang: str | None):
    global _cur
    _cur = lang if lang in LANGS else system_lang()


def current() -> str:
    return _cur


def tr(key: str, **kw) -> str:
    s = _load(_cur).get(key) or _load("en").get(key) or _load("ko").get(key) or key
    if kw:
        try:
            s = s.format(**kw)
        except (KeyError, IndexError, ValueError):
            pass
    return s

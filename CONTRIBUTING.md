# Contributing to Zipsa

Thank you for helping. Small, focused changes are the easiest to review.

## Ways to help

- **Broken names:** if an archive still shows garbled names, open an issue with the archive (or a copy with dummy files
  and the same names), and say which OS and program made it.
- **Translations:** edit `zipsa_app/locales/<lang>.json` (app) or `website/i18n/<lang>.json` (website).
  Keep every key that `ko.json` has; `python zipsa_main.py --selftest --no-gui` checks this.
  A new language needs an entry in `zipsa_app/i18n.py` (`LANGS`).
- **Bugs:** say what you did, what happened and what you expected. Attach `%LOCALAPPDATA%\Zipsa\selftest.log` if relevant.
- **Code:** open an issue first for larger changes.

## Development

```
python -m pip install -r requirements.txt
python tests/test_engine.py
python zipsa_main.py --selftest
```

- Python 3.14+, PySide6. The archive engine is `zipsa_app/engine.py`; the safety check is `zipsa_app/safety.py`;
  name repair is `zipsa_app/names.py`.
- Keep the UI calm: one accent color, thin lines, no decorative effects.
- New behaviour should come with a test in `tests/`.

By contributing you agree that your contribution is licensed under GPL-3.0-or-later.
Questions: wind2sp@9rowpar.com

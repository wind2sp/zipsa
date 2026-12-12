"""압축하기 창 — 쓰임새(보내기 맞춤)를 고르면 형식·단계·나누기가 정해지고, 압축 전에 예상 크기를 보여 준다."""
from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
                               QLineEdit, QRadioButton, QSpinBox, QVBoxLayout, QWidget)

from .. import engine
from ..common import human_size
from ..i18n import tr
from .widgets import _dur, app_icon, button, hline, label

PRESET_ORDER = ("standard", "mail", "messenger", "usb", "smallest", "fastest")
LEVEL_ORDER = ("store", "fast", "normal", "small", "max")


class _Bridge(QObject):
    estimated = Signal(object, int)


def default_output(paths: list[Path], fmt: str) -> Path:
    if len(paths) == 1:
        p = paths[0]
        stem = p.name if p.is_dir() else p.stem
        return p.parent / f"{stem}.{fmt}"
    parent = paths[0].parent
    return parent / f"{parent.name or 'archive'}.{fmt}"


class CompressDialog(QDialog):
    def __init__(self, paths: list[str], cfg, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.paths = [Path(p) for p in paths]
        self.setWindowTitle(tr("compress.title"))
        self.setWindowIcon(app_icon())
        self.setMinimumWidth(620)
        self.files = engine.collect(self.paths, cfg.get("skip_junk", True))
        self._est_gen = 0
        self.bridge = _Bridge()
        self.bridge.estimated.connect(self._on_estimate)
        self._user_named = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        body = QWidget()
        outer.addWidget(body, 1)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(24, 20, 24, 16)
        lay.setSpacing(12)
        n_files = len([f for f in self.files if not f.is_dir])
        total = sum(f.size for f in self.files)
        lay.addWidget(label(tr("compress.title"), "title"))
        names = ", ".join(p.name for p in self.paths[:3]) + (" …" if len(self.paths) > 3 else "")
        lay.addWidget(label(tr("compress.summary", names=names, n=n_files, size=human_size(total)), "muted", True))

        # 쓰임새
        lay.addWidget(label(tr("compress.purpose"), "h2"))
        grid = QGridLayout()
        grid.setSpacing(8)
        self.group = QButtonGroup(self)
        for i, key in enumerate(PRESET_ORDER):
            rb = QRadioButton(f"{tr('preset.' + key)}\n{tr('preset.' + key + '.desc')}")
            rb.setObjectName("preset")
            rb.setProperty("key", key)
            rb.setCursor(Qt.PointingHandCursor)
            self.group.addButton(rb, i)
            grid.addWidget(rb, i // 2, i % 2)
        lay.addLayout(grid)

        # 저장 위치
        row = QHBoxLayout()
        self.out = QLineEdit()
        self.out.textEdited.connect(lambda _t: setattr(self, "_user_named", True))
        row.addWidget(label(tr("compress.output")))
        row.addWidget(self.out, 1)
        row.addWidget(button(tr("common.change"), "", self._browse))
        lay.addLayout(row)

        # 자세히
        self.more_btn = button(tr("compress.more"), "flat", self._toggle_more)
        self.more_btn.setCheckable(True)
        lay.addWidget(self.more_btn, 0, Qt.AlignLeft)
        self.more = QWidget()
        g = QGridLayout(self.more)
        g.setContentsMargins(0, 0, 0, 0)
        g.setHorizontalSpacing(10)
        g.setVerticalSpacing(8)
        self.fmt = QComboBox()
        for f in engine.CREATE_FORMATS:
            self.fmt.addItem(f.upper().replace("TAR.", "TAR."), f)
        self.method = QComboBox()
        for m in ("deflate", "zstd", "store"):
            self.method.addItem(tr("method." + m), m)
        self.level = QComboBox()
        for lv in LEVEL_ORDER:
            self.level.addItem(tr("level." + lv), lv)
        self.split = QSpinBox()
        self.split.setRange(0, 1_000_000)
        self.split.setSuffix(" MB")
        self.split.setSpecialValueText(tr("compress.no_split"))
        self.independent = QCheckBox(tr("compress.independent"))
        self.pw = QLineEdit()
        self.pw.setEchoMode(QLineEdit.Password)
        self.pw.setPlaceholderText(tr("compress.pw_none"))
        self.pw2 = QLineEdit()
        self.pw2.setEchoMode(QLineEdit.Password)
        self.pw2.setPlaceholderText(tr("pw.confirm"))
        self.hide_names = QCheckBox(tr("compress.hide_names"))
        self.verify = QCheckBox(tr("compress.verify"))
        self.verify.setChecked(cfg.get("verify_after", True))
        self.junk = QCheckBox(tr("compress.skip_junk"))
        self.junk.setChecked(cfg.get("skip_junk", True))
        r = 0
        for text, w in ((tr("compress.format"), self.fmt), (tr("compress.method"), self.method),
                        (tr("compress.level"), self.level), (tr("compress.split"), self.split)):
            g.addWidget(label(text), r, 0)
            g.addWidget(w, r, 1)
            r += 1
        g.addWidget(self.independent, r, 1)
        r += 1
        g.addWidget(label(tr("compress.password")), r, 0)
        pwrow = QHBoxLayout()
        pwrow.addWidget(self.pw)
        pwrow.addWidget(self.pw2)
        g.addLayout(pwrow, r, 1)
        r += 1
        g.addWidget(self.hide_names, r, 1)
        r += 1
        g.addWidget(self.verify, r, 1)
        r += 1
        g.addWidget(self.junk, r, 1)
        g.setColumnStretch(1, 1)
        self.more.setVisible(False)
        lay.addWidget(self.more)

        lay.addWidget(hline())
        self.est = label(tr("compress.estimating"), "", True)
        self.est.setTextFormat(Qt.RichText)
        self.hint = label("", "muted", True)
        lay.addWidget(self.est)
        lay.addWidget(self.hint)
        self.err = label("", "", True)
        self.err.setStyleSheet("color:#B3261E;")
        lay.addWidget(self.err)

        footer = QFrame()                          # 아래 버튼 띠(Windows 11 대화상자처럼)
        footer.setObjectName("footer")
        row = QHBoxLayout(footer)
        row.setContentsMargins(24, 12, 24, 12)
        row.addStretch(1)
        row.addWidget(button(tr("common.cancel"), "", self.reject))
        self.go = button(tr("compress.go"), "primary", self._accept)
        self.go.setDefault(True)
        row.addWidget(self.go)
        outer.addWidget(footer)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(350)
        self._timer.timeout.connect(self._estimate)
        self.group.buttonClicked.connect(self._preset_clicked)
        for w in (self.fmt, self.method, self.level):
            w.currentIndexChanged.connect(self._changed)
        self.fmt.currentIndexChanged.connect(self._fmt_changed)
        self.split.valueChanged.connect(self._changed)
        self.pw.textChanged.connect(self._changed)
        self.independent.toggled.connect(self._changed)

        start = cfg.get("preset", "standard")
        idx = PRESET_ORDER.index(start) if start in PRESET_ORDER else 0
        self.group.button(idx).setChecked(True)
        self._apply_preset(PRESET_ORDER[idx])
        if not self.files:
            self.go.setEnabled(False)
            self.est.setText(tr("compress.empty"))

    # ------------------------------------------------------------ 쓰임새·설정
    def _preset_clicked(self, btn):
        self._apply_preset(btn.property("key"))

    def _apply_preset(self, key: str):
        o = engine.preset(key)
        self._set_combo(self.fmt, o.fmt)
        self._set_combo(self.method, o.method or "deflate")
        self._set_combo(self.level, engine.level_name(o.level))
        self.split.setValue(o.split_bytes // engine.MB)
        self.independent.setChecked(o.independent)
        self._fmt_changed()
        self._changed()

    @staticmethod
    def _set_combo(cb: QComboBox, data):
        i = cb.findData(data)
        if i >= 0:
            cb.blockSignals(True)
            cb.setCurrentIndex(i)
            cb.blockSignals(False)

    def _fmt_changed(self):
        fmt = self.fmt.currentData()
        is_zip = fmt == "zip"
        self.method.setEnabled(is_zip)
        can_pw = fmt in ("zip", "7z")
        self.pw.setEnabled(can_pw)
        self.pw2.setEnabled(can_pw)
        self.hide_names.setEnabled(fmt == "7z")
        self.independent.setEnabled(fmt in ("zip", "7z"))
        if not self._user_named:
            self.out.setText(str(default_output(self.paths, fmt)))
        else:
            p = Path(self.out.text())
            for suf in (".tar.gz", ".tar.xz", ".tar.bz2", ".tar.zst", ".zip", ".7z", ".tar"):
                if p.name.lower().endswith(suf):
                    p = p.with_name(p.name[: -len(suf)])
                    break
            self.out.setText(str(p.with_name(p.name + "." + fmt)))
        self._changed()

    def _toggle_more(self, on):
        self.more.setVisible(on)
        self.more_btn.setText(tr("compress.less") if on else tr("compress.more"))
        self.adjustSize()

    def _browse(self):
        fmt = self.fmt.currentData()
        p, _ = QFileDialog.getSaveFileName(self, tr("compress.output"), self.out.text(), f"*.{fmt}")
        if p:
            self._user_named = True
            self.out.setText(p)

    def options(self) -> engine.CreateOptions:
        return engine.CreateOptions(
            fmt=self.fmt.currentData(), method=self.method.currentData() if self.fmt.currentData() == "zip" else "",
            level=engine.LEVELS[self.level.currentData()], password=self.pw.text() if self.pw.isEnabled() else "",
            encrypt_names=self.hide_names.isChecked() and self.hide_names.isEnabled(),
            split_bytes=self.split.value() * engine.MB, independent=self.independent.isChecked()
            and self.independent.isEnabled(), skip_junk=self.junk.isChecked())

    # ------------------------------------------------------------ 결과 미리 보기
    def _changed(self, *_):
        o = self.options()
        notes = []
        if o.password and o.fmt == "zip" and self.method.currentData() == "zstd":
            notes.append(tr("compress.note_zstd_pw"))
        if o.fmt == "zip" and self.method.currentData() == "zstd" and not o.password:
            notes.append(tr("compress.note_zstd"))
        if o.split_bytes and not o.independent:
            notes.append(tr("compress.note_split"))
        if o.password and o.fmt == "zip":
            notes.append(tr("compress.note_aes"))
        self.hint.setText("\n".join(notes))
        self.hint.setVisible(bool(notes))
        self._timer.start()

    def _estimate(self):
        if not self.files:
            return
        self._est_gen += 1
        gen = self._est_gen
        opts = self.options()
        self.est.setText(tr("compress.estimating"))

        def work():
            try:
                est = engine.estimate(self.files, opts)
            except Exception:
                est = None
            self.bridge.estimated.emit(est, gen)
        threading.Thread(target=work, daemon=True).start()

    def _on_estimate(self, est, gen):
        if gen != self._est_gen or est is None:
            return
        o = self.options()
        pct = int(round(est.ratio * 100))
        txt = tr("compress.estimate", size=human_size(est.est_size), total=human_size(est.total), pct=pct,
                 time=_dur(est.seconds))
        if o.split_bytes and est.est_size > o.split_bytes:
            parts = -(-est.est_size // o.split_bytes)
            txt += "  ·  " + tr("compress.parts", n=parts)
        self.est.setText(f"<b>{txt}</b>")
        extra = []
        if est.compressed_share > 0.6 and o.level >= 6:
            extra.append(tr("compress.hint_already"))
        elif est.ratio > 0.95 and o.level > 0:
            extra.append(tr("compress.hint_no_gain"))
        if extra:
            cur = self.hint.text()
            self.hint.setText((cur + "\n" if cur else "") + "\n".join(extra))
            self.hint.setVisible(True)

    # ------------------------------------------------------------ 확인
    def _accept(self):
        o = self.options()
        if o.password and self.pw.text() != self.pw2.text():
            self.err.setText(tr("pw.mismatch"))
            return
        out = Path(self.out.text().strip())
        if not out.name or not out.parent.exists():
            self.err.setText(tr("compress.bad_output"))
            return
        self.cfg["preset"] = self.group.checkedButton().property("key")
        self.cfg["verify_after"] = self.verify.isChecked()
        self.cfg.save()
        self.result_options = o
        self.result_output = out
        self.result_files = engine.collect(self.paths, o.skip_junk)
        self.result_verify = self.verify.isChecked()
        self.accept()

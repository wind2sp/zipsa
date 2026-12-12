"""압축하기 창 — 쓰임새(보내기 맞춤)를 고르면 형식·단계·나누기가 정해지고, 압축 전에 예상 크기를 보여 준다."""
from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import QObject, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QGridLayout, QHBoxLayout,
                               QLineEdit, QListView, QRadioButton, QSpinBox, QVBoxLayout, QWidget)

from .. import engine
from ..common import human_size
from ..i18n import tr
from . import icons, theme
from .widgets import (_dur, app_icon, button, eye_action, field, folder_action, hline, label, long_path,
                      status_icon)

PRESET_ORDER = ("standard", "mail", "messenger", "usb", "smallest", "fastest")
LEVEL_ORDER = ("store", "fast", "normal", "small", "max")


class _Bridge(QObject):
    estimated = Signal(object, int)


class PresetOption(QRadioButton):
    """쓰임새 한 칸: 직접 그린 동그라미 + 제목 + 설명. QButtonGroup·화살표 키는 그대로."""

    def __init__(self, title: str, desc: str, parent=None):
        super().__init__(title, parent)
        self.title, self.desc = title, desc
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumWidth(280)
        self.setFixedHeight(58)
        self.setToolTip(desc)
        self.setAttribute(Qt.WA_Hover)

    def sizeHint(self):
        return QSize(280, 58)

    def hitButton(self, pos):                 # 칸 어디를 눌러도 고른다
        return self.rect().contains(pos)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on = self.isChecked()
        hover = self.underMouse()
        kbd = bool(self.property("kbd")) and self.hasFocus()
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        line = theme.ACCENT if (on or kbd) else (theme.LINE_HOVER if hover else theme.LINE_STRONG)
        width = 2 if kbd else 1
        if kbd:
            r = r.adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(QColor(line), width))
        p.setBrush(QColor(theme.ACCENT_SOFT if on else theme.SURFACE))
        p.drawRoundedRect(r, 6, 6)
        cy = self.height() / 2
        p.setPen(QPen(QColor(theme.ACCENT if on else theme.CHECK_LINE), 1.5 if on else 1.25))
        p.setBrush(QColor(theme.SURFACE))
        p.drawEllipse(QPointF(24, cy), 7.5, 7.5)
        if on:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(theme.ACCENT))
            p.drawEllipse(QPointF(24, cy), 3.5, 3.5)
        tx = 44
        tw = self.width() - tx - 12
        f = self.font()
        f.setPixelSize(13)
        f.setWeight(f.Weight.DemiBold)
        p.setFont(f)
        p.setPen(QColor(theme.INK))
        fm = p.fontMetrics()
        p.drawText(QRectF(tx, 10, tw, fm.height()), Qt.AlignLeft | Qt.AlignVCenter,
                   fm.elidedText(self.title, Qt.ElideRight, int(tw)))
        top2 = 10 + fm.height() + 2
        f.setPixelSize(12)
        f.setWeight(f.Weight.Normal)
        p.setFont(f)
        p.setPen(QColor(theme.MUTED))
        fm = p.fontMetrics()
        p.drawText(QRectF(tx, top2, tw, fm.height()), Qt.AlignLeft | Qt.AlignVCenter,
                   fm.elidedText(self.desc, Qt.ElideRight, int(tw)))
        p.end()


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

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(0)
        self.setMinimumWidth(640)
        n_files = len([f for f in self.files if not f.is_dir])
        total = sum(f.size for f in self.files)
        lay.addWidget(label(tr("compress.title"), "dlgtitle"))
        lay.addSpacing(4)
        names = ", ".join(p.name for p in self.paths[:3]) + (" …" if len(self.paths) > 3 else "")
        lay.addWidget(label(tr("compress.summary", names=names, n=n_files, size=human_size(total)), "caption", True))
        lay.addSpacing(20)

        # 쓰임새
        lay.addWidget(label(tr("compress.purpose"), "h3"))
        lay.addSpacing(8)
        grid = QGridLayout()
        grid.setSpacing(8)
        self.group = QButtonGroup(self)
        for i, key in enumerate(PRESET_ORDER):
            rb = PresetOption(tr("preset." + key), tr("preset." + key + ".desc"))
            rb.setProperty("key", key)
            self.group.addButton(rb, i)
            grid.addWidget(rb, i // 2, i % 2)
        lay.addLayout(grid)
        lay.addSpacing(16)

        # 저장 위치 — 왼쪽 글자 칸 너비를 맞춘다
        fm = self.fontMetrics()
        self._lw = max(72, max(fm.horizontalAdvance(tr(k)) for k in (
            "compress.output", "compress.format", "compress.method", "compress.level", "compress.split",
            "compress.password", "compress.est_label")) + 12)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.out = field()
        self.out.textEdited.connect(lambda _t: setattr(self, "_user_named", True))
        folder_action(self.out, self._browse, tr("common.change"))
        row.addWidget(self._lab(tr("compress.output")))
        row.addWidget(self.out, 1)
        lay.addLayout(row)
        lay.addSpacing(8)

        # 자세히
        self.more_btn = button(tr("compress.more"), "flat", self._toggle_more, icon="chevron-right", icon_px=12)
        self.more_btn.setCheckable(True)
        lay.addWidget(self.more_btn, 0, Qt.AlignLeft)
        self.more = QWidget()
        g = QGridLayout(self.more)
        g.setContentsMargins(0, 8, 0, 0)
        g.setHorizontalSpacing(8)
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
        for cb in (self.fmt, self.method, self.level):
            cb.setFixedHeight(34)
            cb.setMaximumWidth(240)
            cb.setView(QListView())
        self.split = QSpinBox()
        self.split.setFixedHeight(34)
        self.split.setFixedWidth(160)
        self.split.lineEdit().setTextMargins(8, 0, 0, 0)
        # (NoButtons는 QSS 테두리와 함께 쓰면 입력칸 너비가 1px이 되는 Qt 문제가 있어, 단추 너비만 0으로 — theme.py)
        self.split.setRange(0, 1_000_000)
        self.split.setSuffix(" MB")
        self.split.setSpecialValueText(tr("compress.no_split"))
        self.independent = QCheckBox(tr("compress.independent"))
        self.pw = field(tr("compress.pw_none"))
        self.pw.setEchoMode(QLineEdit.Password)
        self.pw2 = field(tr("pw.confirm"))
        self.pw2.setEchoMode(QLineEdit.Password)
        eye_action(self.pw, (self.pw2,))
        self.hide_names = QCheckBox(tr("compress.hide_names"))
        self.verify = QCheckBox(tr("compress.verify"))
        self.verify.setChecked(cfg.get("verify_after", True))
        self.junk = QCheckBox(tr("compress.skip_junk"))
        self.junk.setChecked(cfg.get("skip_junk", True))
        r = 0
        for text, w in ((tr("compress.format"), self.fmt), (tr("compress.method"), self.method),
                        (tr("compress.level"), self.level), (tr("compress.split"), self.split)):
            g.addWidget(self._lab(text), r, 0)
            g.addWidget(w, r, 1, Qt.AlignLeft)
            r += 1
        g.addWidget(self.independent, r, 1)
        r += 1
        g.addWidget(self._lab(tr("compress.password")), r, 0)
        pwrow = QHBoxLayout()
        pwrow.setSpacing(8)
        pwrow.addWidget(self.pw)
        pwrow.addWidget(self.pw2)
        g.addLayout(pwrow, r, 1)
        r += 1
        g.addWidget(self.hide_names, r, 1)
        r += 1
        g.addWidget(self.verify, r, 1)
        r += 1
        g.addWidget(self.junk, r, 1)
        g.setColumnMinimumWidth(0, self._lw)
        g.setColumnStretch(1, 1)
        self.more.setVisible(False)
        lay.addWidget(self.more)

        lay.addSpacing(16)
        lay.addWidget(hline())
        lay.addSpacing(12)
        er = QHBoxLayout()
        er.setSpacing(8)
        er.addWidget(self._lab(tr("compress.est_label")), 0, Qt.AlignVCenter)
        self.est_size = label("", "h2")
        self.est = label(tr("compress.estimating"), "caption", True)
        er.addWidget(self.est_size, 0, Qt.AlignVCenter)
        er.addWidget(self.est, 1, Qt.AlignVCenter)
        lay.addLayout(er)
        self.hint_row = QWidget()
        hr = QHBoxLayout(self.hint_row)
        hr.setContentsMargins(self._lw + 8, 4, 0, 0)
        hr.setSpacing(6)
        hr.addWidget(status_icon("info", theme.MUTED, 14), 0, Qt.AlignTop)
        self.hint = label("", "caption", True)
        hr.addWidget(self.hint, 1)
        lay.addWidget(self.hint_row)
        self.err_row = QWidget()
        erw = QHBoxLayout(self.err_row)
        erw.setContentsMargins(self._lw + 8, 4, 0, 0)
        erw.setSpacing(6)
        erw.addWidget(status_icon("danger", theme.DANGER, 14), 0, Qt.AlignTop)
        self.err = label("", "error", True)
        erw.addWidget(self.err, 1)
        lay.addWidget(self.err_row)
        self.err_row.hide()
        self.hint_row.hide()

        lay.addSpacing(20)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        cancel = button(tr("common.cancel"), "", self.reject)
        cancel.setMinimumWidth(88)
        row.addWidget(cancel)
        self.go = button(tr("compress.go"), "primary", self._accept)
        self.go.setMinimumWidth(104)
        self.go.setDefault(True)
        row.addWidget(self.go)
        lay.addLayout(row)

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
        self.adjustSize()

    def _lab(self, text: str):
        lb = label(text, "body2")
        lb.setFixedWidth(self._lw)
        return lb

    def _set_err(self, text: str):
        self.err.setText(text)
        self.err_row.setVisible(bool(text))

    def _set_hint(self, text: str):
        self.hint.setText(text)
        self.hint_row.setVisible(bool(text))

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
            self.out.setText(long_path(default_output(self.paths, fmt)))
        else:
            p = Path(self.out.text())
            for suf in (".tar.gz", ".tar.xz", ".tar.bz2", ".tar.zst", ".zip", ".7z", ".tar"):
                if p.name.lower().endswith(suf):
                    p = p.with_name(p.name[: -len(suf)])
                    break
            self.out.setText(str(p.with_name(p.name + "." + fmt)))
        self.out.setCursorPosition(len(self.out.text()))
        self.out.setToolTip(self.out.text())
        self._changed()

    def _toggle_more(self, on):
        self.more.setVisible(on)
        self.more_btn.setText(tr("compress.less") if on else tr("compress.more"))
        self.more_btn.setIcon(icons.icon("chevron-down" if on else "chevron-right", theme.INK2, 12))
        self.adjustSize()

    def _browse(self):
        fmt = self.fmt.currentData()
        p, _ = QFileDialog.getSaveFileName(self, tr("compress.output"), self.out.text(), f"*.{fmt}")
        if p:
            self._user_named = True
            self.out.setText(long_path(p))
            self.out.setCursorPosition(len(self.out.text()))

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
        self._set_hint("\n".join(notes))
        self._timer.start()

    def _estimate(self):
        if not self.files:
            return
        self._est_gen += 1
        gen = self._est_gen
        opts = self.options()
        self.est_size.setText("")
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
        rest = tr("compress.est_rest", total=human_size(est.total), pct=pct, time=_dur(est.seconds))
        if o.split_bytes and est.est_size > o.split_bytes:
            parts = -(-est.est_size // o.split_bytes)
            rest += "  ·  " + tr("compress.parts", n=parts)
        self.est_size.setText(tr("compress.est_size", size=human_size(est.est_size)))
        self.est.setText(rest)
        extra = []
        if est.compressed_share > 0.6 and o.level >= 6:
            extra.append(tr("compress.hint_already"))
        elif est.ratio > 0.95 and o.level > 0:
            extra.append(tr("compress.hint_no_gain"))
        if extra:
            cur = self.hint.text() if self.hint_row.isVisible() else ""
            self._set_hint((cur + "\n" if cur else "") + "\n".join(extra))

    # ------------------------------------------------------------ 확인
    def _accept(self):
        o = self.options()
        if o.password and self.pw.text() != self.pw2.text():
            self._set_err(tr("pw.mismatch"))
            return
        out = Path(self.out.text().strip())
        if not out.name or not out.parent.exists():
            self._set_err(tr("compress.bad_output"))
            return
        self.cfg["preset"] = self.group.checkedButton().property("key")
        self.cfg["verify_after"] = self.verify.isChecked()
        self.cfg.save()
        self.result_options = o
        self.result_output = out
        self.result_files = engine.collect(self.paths, o.skip_junk)
        self.result_verify = self.verify.isChecked()
        self.accept()

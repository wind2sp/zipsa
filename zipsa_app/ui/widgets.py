"""여러 화면이 함께 쓰는 것: 백그라운드 작업, 진행 창, 암호 창, 안심 검사 창, 놓기 영역."""
from __future__ import annotations

import time
import traceback
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QThread, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QCheckBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QProgressBar, QPushButton, QVBoxLayout, QWidget)

from .. import engine, safety
from ..common import human_size, resource
from ..i18n import tr
from . import theme


def app_icon() -> QIcon:
    ic = QIcon(str(resource("assets", "app.ico")))
    return ic if not ic.isNull() else QIcon(str(resource("assets", "app.png")))


def hline() -> QFrame:
    f = QFrame()
    f.setObjectName("line")
    return f


def button(text: str, kind: str = "", slot=None) -> QPushButton:
    b = QPushButton(text)
    if kind:
        b.setObjectName(kind)
    b.setCursor(Qt.PointingHandCursor)
    if slot:
        b.clicked.connect(slot)
    return b


def label(text: str, kind: str = "", wrap: bool = False) -> QLabel:
    lb = QLabel(text)
    if kind:
        lb.setObjectName(kind)
    lb.setWordWrap(wrap)
    return lb


def error_text(ex: BaseException) -> str:
    if isinstance(ex, engine.WrongPassword):
        return tr("err.wrong_password")
    if isinstance(ex, engine.PasswordRequired):
        return tr("err.password_required")
    if isinstance(ex, PermissionError):
        return tr("err.permission", path=getattr(ex, "filename", "") or "")
    if isinstance(ex, engine.ArchiveError) and "solid" in str(ex).lower() and "rar" in str(ex).lower():
        return tr("err.rar_solid")        # Windows 내장 libarchive는 솔리드 RAR4를 못 읽는다
    if isinstance(ex, OSError) and getattr(ex, "errno", 0) == 28:
        return tr("err.disk_full")
    return tr("err.generic", msg=str(ex) or type(ex).__name__)


# ------------------------------------------------------------------ 백그라운드 작업
class Job(QThread):
    progress = Signal(object, object, str)       # done, total, name (큰 수라 object)
    done = Signal(object)
    failed = Signal(object)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self.fn = fn
        self.cancelled = False

    def cancel(self):
        self.cancelled = True

    def run(self):
        last = [0.0]

        def prog(done, total, name=""):
            now = time.monotonic()
            if now - last[0] > 0.08 or done >= total:
                last[0] = now
                self.progress.emit(done, total, name)
        try:
            self.done.emit(self.fn(prog, lambda: self.cancelled))
        except BaseException as ex:          # noqa: BLE001 — 화면에 알리고 끝낸다
            if not isinstance(ex, (engine.ArchiveError, OSError)):
                traceback.print_exc()
            self.failed.emit(ex)


class ProgressDialog(QDialog):
    """진행 창: 막대 · 지금 파일 · 속도와 남은 시간 · 취소."""
    progressed = Signal(int)                     # 0~100 (트레이·작업 표시줄용)

    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowIcon(app_icon())
        self.setMinimumWidth(460)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.base_title = title
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(10)
        self.head = label(title, "h2")
        self.file = label("", "muted")
        self.file.setTextFormat(Qt.PlainText)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.detail = label("", "muted")
        row = QHBoxLayout()
        row.addWidget(self.detail, 1)
        self.cancel_btn = button(tr("common.cancel"))
        row.addWidget(self.cancel_btn)
        for w in (self.head, self.file, self.bar):
            lay.addWidget(w)
        lay.addLayout(row)
        self.t0 = time.monotonic()
        self.job: Job | None = None
        self.cancel_btn.clicked.connect(self._cancel)

    def attach(self, job: Job):
        self.job = job
        job.progress.connect(self.update_progress)
        self.t0 = time.monotonic()

    def _cancel(self):
        if self.job:
            self.job.cancel()
            self.cancel_btn.setEnabled(False)
            self.head.setText(tr("progress.cancelling"))

    def closeEvent(self, e):
        if self.job and self.job.isRunning():
            self._cancel()
            e.ignore()
            return
        super().closeEvent(e)

    def reject(self):
        if self.job and self.job.isRunning():
            self._cancel()
            return
        super().reject()

    def set_stage(self, text: str):
        self.head.setText(text)
        self.bar.setRange(0, 0)

    def update_progress(self, done, total, name):
        if total and total > 0:
            if self.bar.maximum() == 0:
                self.bar.setRange(0, 1000)
            frac = min(1.0, done / total)
            self.bar.setValue(int(frac * 1000))
            el = max(time.monotonic() - self.t0, 0.001)
            speed = done / el
            left = (total - done) / speed if speed > 0 else 0
            self.detail.setText(tr("progress.detail", done=human_size(done), total=human_size(total),
                                   speed=human_size(speed), left=_dur(left)))
            pct = int(frac * 100)
            self.setWindowTitle(f"{pct}% · {self.base_title}")
            self.progressed.emit(pct)
        if name:
            self.file.setText(_elide(name, 64))


def _elide(s: str, n: int) -> str:
    return s if len(s) <= n else "…" + s[-(n - 1):]


def _dur(sec: float) -> str:
    sec = int(sec + 0.5)
    if sec < 60:
        return tr("time.sec", n=max(sec, 1))
    if sec < 3600:
        return tr("time.min", n=(sec + 30) // 60)
    return tr("time.hour", h=sec // 3600, m=(sec % 3600) // 60)


# ------------------------------------------------------------------ 암호
class PasswordDialog(QDialog):
    def __init__(self, parent, title: str, message: str, confirm: bool = False, error: str = ""):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowIcon(app_icon())
        self.setMinimumWidth(400)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(10)
        lay.addWidget(label(message, "", True))
        self.pw = QLineEdit()
        self.pw.setEchoMode(QLineEdit.Password)
        self.pw.setPlaceholderText(tr("pw.placeholder"))
        lay.addWidget(self.pw)
        self.pw2 = None
        if confirm:
            self.pw2 = QLineEdit()
            self.pw2.setEchoMode(QLineEdit.Password)
            self.pw2.setPlaceholderText(tr("pw.confirm"))
            lay.addWidget(self.pw2)
        show = QCheckBox(tr("pw.show"))
        show.toggled.connect(self._show)
        lay.addWidget(show)
        self.err = label(error, "", True)
        self.err.setStyleSheet(f"color:{theme.DANGER};")
        self.err.setVisible(bool(error))
        lay.addWidget(self.err)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(button(tr("common.cancel"), "", self.reject))
        ok = button(tr("common.ok"), "primary", self._ok)
        ok.setDefault(True)
        row.addWidget(ok)
        lay.addLayout(row)

    def _show(self, on):
        mode = QLineEdit.Normal if on else QLineEdit.Password
        self.pw.setEchoMode(mode)
        if self.pw2:
            self.pw2.setEchoMode(mode)

    def _ok(self):
        if not self.pw.text():
            return
        if self.pw2 is not None and self.pw.text() != self.pw2.text():
            self.err.setText(tr("pw.mismatch"))
            self.err.setVisible(True)
            return
        self.accept()

    @property
    def value(self) -> str:
        return self.pw.text()


def ask_password(parent, archive_name: str, wrong: bool = False) -> str | None:
    d = PasswordDialog(parent, tr("pw.title"), tr("pw.ask", name=archive_name),
                       error=tr("err.wrong_password") if wrong else "")
    return d.value if d.exec() == QDialog.Accepted else None


# ------------------------------------------------------------------ 안심 검사
LEVEL_COLOR = {"danger": theme.DANGER, "warn": theme.WARN, "info": theme.MUTED}


def finding_text(f: safety.Finding) -> str:
    return tr(f"safety.{f.code}", name=f.name, detail=f.detail)


class SafetyDialog(QDialog):
    """풀기 전에 위험 신호를 보여 주고 어떻게 풀지 고르게 한다."""
    SKIP_RISKY, ALL, CANCEL = 1, 2, 0

    def __init__(self, parent, archive: Path, findings: list[safety.Finding], ask: bool = True):
        super().__init__(parent)
        self.choice = self.CANCEL
        self.setWindowTitle(tr("safety.title"))
        self.setWindowIcon(app_icon())
        self.setMinimumSize(560, 380)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(10)
        lvl = safety.summary(findings)
        lay.addWidget(label(tr(f"safety.head_{lvl}"), "h2", True))
        lay.addWidget(label(archive.name, "muted"))
        lst = QListWidget()
        for f in findings:
            it = QListWidgetItem(f"{tr('safety.level_' + f.level)}  ·  {finding_text(f)}")
            it.setToolTip(f.name)
            it.setForeground(_qcolor(LEVEL_COLOR[f.level]))
            lst.addItem(it)
        if not findings:
            lst.addItem(tr("safety.none"))
        lay.addWidget(lst, 1)
        lay.addWidget(label(tr("safety.disclaimer"), "muted", True))
        row = QHBoxLayout()
        if ask:
            row.addWidget(button(tr("common.cancel"), "", self.reject))
            row.addStretch(1)
            risky = safety.risky_names(findings)
            all_btn = button(tr("safety.extract_all"), "", lambda: self._pick(self.ALL))
            row.addWidget(all_btn)
            if risky:
                skip = button(tr("safety.extract_skip", n=len(risky)), "primary", lambda: self._pick(self.SKIP_RISKY))
                skip.setDefault(True)
                row.addWidget(skip)
            else:
                all_btn.setObjectName("primary")
        else:
            row.addStretch(1)
            row.addWidget(button(tr("common.close"), "primary", self.accept))
        lay.addLayout(row)

    def _pick(self, c):
        self.choice = c
        self.accept()


def _qcolor(hexstr: str):
    from PySide6.QtGui import QColor
    return QColor(hexstr)


# ------------------------------------------------------------------ 놓기 영역
class DropZone(QFrame):
    dropped = Signal(list)
    clicked = Signal()

    def __init__(self, icon_name: str, title: str, sub: str, parent=None):
        super().__init__(parent)
        self.setObjectName("drop")
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(150)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 22)
        lay.setSpacing(16)
        from . import icons, theme
        ic = QLabel()
        ic.setPixmap(icons.paint(icon_name, 30, theme.ACCENT))
        ic.setAlignment(Qt.AlignTop)
        lay.addWidget(ic, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(6)
        self.t = label(title, "h2")
        self.t.setStyleSheet("font-size:17px;")
        self.s = label(sub, "muted", True)
        col.addWidget(self.t)
        col.addWidget(self.s)
        col.addStretch(1)
        lay.addLayout(col, 1)

    def _hover(self, on: bool):
        self.setProperty("hover", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self._hover(True)

    def dragLeaveEvent(self, e):
        self._hover(False)

    def dropEvent(self, e):
        self._hover(False)
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.dropped.emit(paths)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()


class Spacer(QWidget):
    pass

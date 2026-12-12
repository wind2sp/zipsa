"""여러 화면이 함께 쓰는 것: 버튼·글자 도우미, 백그라운드 작업, 진행 창, 암호 창, 안심 검사 창, 알림 창, 메뉴, 놓기 카드."""
from __future__ import annotations

import sys
import time
import traceback
from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt, QThread, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QPainter, QPen
from PySide6.QtWidgets import (QApplication, QDialog, QFrame, QHBoxLayout, QLabel,
                               QLineEdit, QMenu, QProgressBar, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout,
                               QWidget)

from .. import engine, safety
from ..common import human_size, resource
from ..i18n import tr
from . import icons, theme


def app_icon() -> QIcon:
    ic = QIcon(str(resource("assets", "app.ico")))
    return ic if not ic.isNull() else QIcon(str(resource("assets", "app.png")))


# ------------------------------------------------------------------ 작은 도우미
def hline() -> QFrame:
    f = QFrame()
    f.setObjectName("line")
    return f


def vline() -> QFrame:
    f = QFrame()
    f.setObjectName("vline")
    return f


ICON_TONE = {"primary": theme.SURFACE, "link": theme.ACCENT, "badge": theme.ACCENT}


def button(text: str, kind: str = "", slot=None, icon: str | None = None, icon_px: int = 16,
           icon_color: str | None = None) -> QPushButton:
    """버튼 높이를 고정한다(초점 테두리가 바뀌어도 자리 그대로): 보통·주요 34, 납작 32, 아이콘 28, 배지 26."""
    b = QPushButton(text)
    if kind:
        b.setObjectName(kind)
    b.setCursor(Qt.PointingHandCursor)
    if kind == "icon":
        b.setFixedSize(theme.H_ICON, theme.H_ICON)
    elif kind == "badge":
        b.setFixedHeight(theme.H_BADGE)
    elif kind in ("flat", "link"):
        b.setFixedHeight(theme.H_FLAT)
    else:
        b.setFixedHeight(theme.H_BUTTON)
    if icon:
        b.setIcon(icons.icon(icon, icon_color or ICON_TONE.get(kind, theme.INK2), icon_px))
        b.setIconSize(QSize(icon_px, icon_px))
    if slot:
        b.clicked.connect(slot)
    return b


def label(text: str, kind: str = "", wrap: bool = False) -> QLabel:
    lb = QLabel(text)
    if kind:
        lb.setObjectName(kind)
    lb.setWordWrap(wrap)
    return lb


def field(placeholder: str = "") -> QLineEdit:
    e = QLineEdit()
    e.setFixedHeight(theme.H_BUTTON)
    if placeholder:
        e.setPlaceholderText(placeholder)
    return e


def status_icon(name: str, color: str, px: int = 16) -> QLabel:
    lb = QLabel()
    lb.setPixmap(icons.pixmap(name, color, px))
    lb.setFixedSize(px, px)
    lb.setAlignment(Qt.AlignCenter)
    return lb


def folder_action(edit: QLineEdit, slot, tip: str):
    """입력칸 오른쪽 안에 폴더 단추 — '바꾸기…' 버튼 대신."""
    a = edit.addAction(icons.icon("folder", theme.INK2, 16), QLineEdit.TrailingPosition)
    a.setToolTip(tip.rstrip("…").rstrip("."))
    a.triggered.connect(slot)
    return a


def eye_action(edit: QLineEdit, others: tuple = ()):
    """암호 보이기·감추기 — 체크 상자 대신 입력칸 안 눈 단추."""
    a = edit.addAction(icons.icon("eye", theme.INK2, 16), QLineEdit.TrailingPosition)
    a.setToolTip(tr("pw.show"))

    def toggle():
        show = edit.echoMode() == QLineEdit.Password
        for e in (edit, *others):
            e.setEchoMode(QLineEdit.Normal if show else QLineEdit.Password)
        a.setIcon(icons.icon("eye-off" if show else "eye", theme.INK2, 16))
        a.setToolTip(tr("pw.hide") if show else tr("pw.show"))
    a.triggered.connect(toggle)
    return a


def long_path(p: str | Path) -> str:
    """KYEONG~1 같은 8.3 짧은 이름을 긴 이름으로 (Windows)."""
    s = str(p)
    if sys.platform != "win32" or "~" not in s:
        return s
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(32768)
        n = ctypes.windll.kernel32.GetLongPathNameW(s, buf, 32768)
        if 0 < n < 32768:
            return buf.value
        pp = Path(s)                         # 아직 없는 파일(저장할 곳): 있는 폴더까지만 풀어서 이름을 붙인다
        if pp.parent != pp and str(pp.parent) != s:
            return str(Path(long_path(pp.parent)) / pp.name)
        return s
    except Exception:
        return s


def repolish(w: QWidget):
    w.style().unpolish(w)
    w.style().polish(w)
    w.update()


class ElideLabel(QLabel):
    """폭에 맞춰 가운데를 줄여 보여 주는 글자 (전체는 툴팁)."""

    def __init__(self, text: str = "", kind: str = "", mode=Qt.ElideMiddle, parent=None):
        super().__init__(parent)
        if kind:
            self.setObjectName(kind)
        self._full = text
        self._mode = mode
        self.setTextFormat(Qt.PlainText)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setMinimumWidth(40)
        self.setText(text)

    def setText(self, text: str):              # noqa: N802 — Qt 이름
        self._full = text or ""
        self.setToolTip(self._full if self._full else "")
        self._fit()

    def full_text(self) -> str:
        return self._full

    def _fit(self):
        w = max(self.width(), 40)
        super().setText(self.fontMetrics().elidedText(self._full, self._mode, w))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()

    def sizeHint(self):
        sh = super().sizeHint()
        return QSize(min(self.fontMetrics().horizontalAdvance(self._full) + 4, 2000), sh.height())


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


def _dialog_base(d: QDialog, title: str, width: int | None = None) -> QVBoxLayout:
    d.setWindowTitle(title)
    d.setWindowIcon(app_icon())
    d.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
    if width:
        d.setFixedWidth(width)
    lay = QVBoxLayout(d)
    lay.setContentsMargins(24, 20, 24, 20)
    lay.setSpacing(0)
    return lay


def _head(icon_name: str | None, color: str, title: str, kind: str = "dlgtitle") -> tuple[QHBoxLayout, QLabel]:
    row = QHBoxLayout()
    row.setSpacing(8)
    t = label(title, kind, True)
    if icon_name:
        ic = status_icon(icon_name, color, 20)
        col = QVBoxLayout()
        col.setContentsMargins(0, 3, 0, 0)
        col.addWidget(ic)
        col.addStretch(1)
        row.addLayout(col)
    row.addWidget(t, 1)
    return row, t


def _indented(w: QWidget, indent: int = 28) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setContentsMargins(indent, 0, 0, 0)
    row.addWidget(w, 1)
    return row


def _buttons(*widgets, left=()) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setSpacing(8)
    for w in left:
        row.addWidget(w)
    row.addStretch(1)
    for w in widgets:
        row.addWidget(w)
    return row


class ProgressDialog(QDialog):
    """진행 창: 제목·퍼센트 · 지금 파일 · 막대 · 속도와 남은 시간 · 취소."""
    progressed = Signal(int)                     # 0~100 (트레이·작업 표시줄용)

    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        lay = _dialog_base(self, title, 460)
        self.base_title = title
        top = QHBoxLayout()
        self.head = label(title, "h2", True)
        self.pct = label("", "h2")
        self.pct.setStyleSheet(f"color:{theme.INK2};")
        self.pct.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        top.addWidget(self.head, 1)
        top.addWidget(self.pct)
        lay.addLayout(top)
        lay.addSpacing(4)
        self.file = ElideLabel("", "caption")
        lay.addWidget(self.file)
        lay.addSpacing(12)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        lay.addWidget(self.bar)
        lay.addSpacing(12)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.detail = label("", "caption", True)
        row.addWidget(self.detail, 1)
        self.cancel_btn = button(tr("common.cancel"))
        row.addWidget(self.cancel_btn)
        lay.addLayout(row)
        self.t0 = time.monotonic()
        self.job: Job | None = None
        self.on_cancel = None                    # 업데이트 받기처럼 Job이 아닌 일
        self.cancel_btn.clicked.connect(self._cancel)

    def attach(self, job: Job):
        self.job = job
        job.progress.connect(self.update_progress)
        self.t0 = time.monotonic()

    def _cancel(self):
        if self.job or self.on_cancel:
            if self.job:
                self.job.cancel()
            if self.on_cancel:
                self.on_cancel()
            self.cancel_btn.setEnabled(False)
            self.head.setText(tr("progress.cancelling"))
            self.bar.setProperty("state", "cancel")
            repolish(self.bar)

    def _busy(self) -> bool:
        return bool((self.job and self.job.isRunning()) or self.on_cancel)

    def closeEvent(self, e):
        if self._busy():
            self._cancel()
            e.ignore()
            return
        super().closeEvent(e)

    def reject(self):
        if self._busy():
            self._cancel()
            return
        super().reject()

    def set_stage(self, text: str, cancellable: bool = True):
        self.head.setText(text)
        self.bar.setRange(0, 0)
        self.pct.setText("")
        self.cancel_btn.setVisible(cancellable)

    def update_progress(self, done, total, name=""):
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
            self.pct.setText(f"{pct}%")
            self.setWindowTitle(f"{pct}% · {self.base_title}")
            self.progressed.emit(pct)
        if name:
            self.file.setText(name)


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
    def __init__(self, parent, title: str, message: str, confirm: bool = False, error: str = "", name: str = ""):
        super().__init__(parent)
        lay = _dialog_base(self, title, 400)
        head, _t = _head("lock", theme.INK2, message)
        lay.addLayout(head)
        if name:
            lay.addSpacing(4)
            lay.addLayout(_indented(ElideLabel(name, "caption")))
        lay.addSpacing(16)
        self.pw = field(tr("pw.placeholder"))
        self.pw.setEchoMode(QLineEdit.Password)
        lay.addWidget(self.pw)
        self.pw2 = None
        if confirm:
            lay.addSpacing(8)
            self.pw2 = field(tr("pw.confirm"))
            self.pw2.setEchoMode(QLineEdit.Password)
            lay.addWidget(self.pw2)
        eye_action(self.pw, (self.pw2,) if self.pw2 else ())
        lay.addSpacing(6)
        er = QHBoxLayout()
        er.setSpacing(6)
        self.err_icon = status_icon("danger", theme.DANGER, 14)
        self.err = label(error, "error", True)
        er.addWidget(self.err_icon, 0, Qt.AlignTop)
        er.addWidget(self.err, 1)
        lay.addLayout(er)
        self._show_err(error)
        lay.addSpacing(20)
        cancel = button(tr("common.cancel"), "", self.reject)
        self.ok = button(tr("common.ok"), "primary", self._ok)
        self.ok.setDefault(True)
        self.ok.setEnabled(False)
        lay.addLayout(_buttons(cancel, self.ok))
        self.pw.textChanged.connect(self._edited)
        if self.pw2:
            self.pw2.textChanged.connect(self._edited)
        if error:
            self.pw.setProperty("error", True)

    def _show_err(self, text: str):
        self.err.setText(text)
        self.err.setVisible(bool(text))
        self.err_icon.setVisible(bool(text))

    def _edited(self, *_):
        self.ok.setEnabled(bool(self.pw.text()))
        if self.pw.property("error"):
            self.pw.setProperty("error", False)
            repolish(self.pw)
            self._show_err("")

    def _ok(self):
        if not self.pw.text():
            return
        if self.pw2 is not None and self.pw.text() != self.pw2.text():
            self._show_err(tr("pw.mismatch"))
            return
        self.accept()

    @property
    def value(self) -> str:
        return self.pw.text()


def ask_password(parent, archive_name: str, wrong: bool = False) -> str | None:
    d = PasswordDialog(parent, tr("pw.title"), tr("pw.head"), error=tr("err.wrong_password") if wrong else "",
                       name=archive_name)
    return d.value if d.exec() == QDialog.Accepted else None


# ------------------------------------------------------------------ 안심 검사
LEVEL_COLOR = {"danger": theme.DANGER, "warn": theme.WARN, "info": theme.MUTED}
LEVEL_ICON = {"danger": "danger", "warn": "warning", "info": "info"}
HEAD_ICON = {"danger": ("danger", theme.DANGER), "warn": ("warning", theme.WARN), "ok": ("check-circle", theme.ACCENT)}


def finding_text(f: safety.Finding) -> str:
    return tr(f"safety.{f.code}", name=f.name, detail=f.detail)


class SafetyDialog(QDialog):
    """풀기 전에 위험 신호를 보여 주고 어떻게 풀지 고르게 한다. 색은 등급 글자와 아이콘에만."""
    SKIP_RISKY, ALL, CANCEL = 1, 2, 0
    MAX_ROWS = 200

    def __init__(self, parent, archive: Path, findings: list[safety.Finding], ask: bool = True):
        super().__init__(parent)
        self.choice = self.CANCEL
        lay = _dialog_base(self, tr("safety.title"))
        self.setMinimumSize(560, 360)
        lvl = safety.summary(findings)
        ic, col = HEAD_ICON[lvl]
        head, _t = _head(ic, col, tr(f"safety.head_{lvl}"))
        lay.addLayout(head)
        lay.addSpacing(4)
        d = sum(1 for f in findings if f.level == "danger")
        w = sum(1 for f in findings if f.level == "warn")
        sub = archive.name + ("  ·  " + tr("safety.counts", d=d, w=w) if (d or w) else "")
        lay.addLayout(_indented(ElideLabel(sub, "caption", Qt.ElideMiddle)))
        lay.addSpacing(16)
        area = QScrollArea()
        area.setObjectName("box")
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        inner.setObjectName("rows")
        rl = QVBoxLayout(inner)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(0)
        lw = max((QApplication.fontMetrics().horizontalAdvance(tr("safety.level_" + k)) for k in LEVEL_COLOR),
                 default=30) + 30
        shown = findings[: self.MAX_ROWS]
        for i, f in enumerate(shown):
            if i:
                sep = QFrame()
                sep.setObjectName("rowline")
                rl.addWidget(sep)
            row = QWidget()
            h = QHBoxLayout(row)
            h.setContentsMargins(12, 10, 12, 10)
            h.setSpacing(8)
            lvlw = QWidget()
            lvlw.setFixedWidth(lw)
            lh = QHBoxLayout(lvlw)
            lh.setContentsMargins(0, 2, 0, 0)
            lh.setSpacing(6)
            lh.addWidget(status_icon(LEVEL_ICON[f.level], LEVEL_COLOR[f.level], 14), 0, Qt.AlignTop)
            lvl_txt = label(tr("safety.level_" + f.level))
            lvl_txt.setStyleSheet(f"color:{LEVEL_COLOR[f.level]}; font-size:12px; font-weight:600;")
            lh.addWidget(lvl_txt, 0, Qt.AlignTop)
            lh.addStretch(1)
            h.addWidget(lvlw, 0, Qt.AlignTop)
            txt = label(finding_text(f), "", True)
            txt.setTextFormat(Qt.PlainText)
            txt.setToolTip(f.name)
            h.addWidget(txt, 1)
            rl.addWidget(row)
        if not findings:
            empty = label(tr("safety.none"), "body2")
            empty.setContentsMargins(12, 10, 12, 10)
            rl.addWidget(empty)
        if len(findings) > len(shown):
            more = label(tr("safety.more", n=len(findings) - len(shown)), "caption")
            more.setContentsMargins(12, 8, 12, 8)
            rl.addWidget(more)
        rl.addStretch(1)
        area.setWidget(inner)
        lay.addWidget(area, 1)
        lay.addSpacing(12)
        disc = QHBoxLayout()
        disc.setSpacing(6)
        disc.addWidget(status_icon("info", theme.MUTED, 14), 0, Qt.AlignTop)
        disc.addWidget(label(tr("safety.disclaimer"), "caption", True), 1)
        lay.addLayout(disc)
        lay.addSpacing(16)
        if ask:
            cancel = button(tr("common.cancel"), "flat", self.reject)
            risky = safety.risky_names(findings)
            all_btn = button(tr("safety.extract_all"), "", lambda: self._pick(self.ALL))
            if risky:
                if lvl == "danger":
                    all_btn.setObjectName("danger")
                skip = button(tr("safety.extract_skip", n=len(risky)), "primary", lambda: self._pick(self.SKIP_RISKY))
                skip.setDefault(True)
                lay.addLayout(_buttons(all_btn, skip, left=(cancel,)))
            else:
                all_btn.setObjectName("primary")
                all_btn.setDefault(True)
                lay.addLayout(_buttons(all_btn, left=(cancel,)))
        else:
            close = button(tr("common.close"), "primary", self.accept)
            close.setDefault(True)
            lay.addLayout(_buttons(close))

    def _pick(self, c):
        self.choice = c
        self.accept()


def _qcolor(hexstr: str):
    return QColor(hexstr)


# ------------------------------------------------------------------ 알림 창 (QMessageBox 대신)
NOTICE_ICON = {"info": ("info", theme.INK2), "success": ("check-circle", theme.ACCENT),
               "warning": ("warning", theme.WARN), "error": ("danger", theme.DANGER)}


class NoticeDialog(QDialog):
    def __init__(self, parent, kind: str, text: str, title: str | None = None, buttons=None):
        super().__init__(parent)
        lay = _dialog_base(self, tr("app.brand"))
        self.setMinimumWidth(360)
        self.result_key = None
        row = QHBoxLayout()
        row.setSpacing(12)
        name, col = NOTICE_ICON.get(kind, NOTICE_ICON["info"])
        ic = status_icon(name, col, 20)
        icol = QVBoxLayout()
        icol.setContentsMargins(0, 1, 0, 0)
        icol.addWidget(ic)
        icol.addStretch(1)
        row.addLayout(icol)
        col_l = QVBoxLayout()
        col_l.setSpacing(4)
        if title:
            col_l.addWidget(label(title, "h3", True))
        body = label(text.replace("\n", "<br>") if "<" not in text else text, "", True)
        body.setTextFormat(Qt.RichText)
        body.setOpenExternalLinks(True)
        body.setTextInteractionFlags(Qt.TextBrowserInteraction)
        body.setMaximumWidth(440)
        body.setMinimumWidth(280)
        col_l.addWidget(body)
        row.addLayout(col_l, 1)
        lay.addLayout(row)
        lay.addSpacing(20)
        buttons = buttons or [("ok", tr("common.ok"))]
        btns = []
        for i, (key, text_b) in enumerate(buttons):
            last = i == len(buttons) - 1
            b = button(text_b, "primary" if last else "", lambda _c=False, k=key: self._pick(k))
            if last:
                b.setDefault(True)
            btns.append(b)
        lay.addLayout(_buttons(*btns))
        if kind == "error":
            QApplication.beep()

    def _pick(self, k):
        self.result_key = k
        self.accept()


def notice(parent, kind: str, text: str, title: str | None = None, buttons=None) -> str | None:
    """kind: info · success · warning · error. buttons: [(key, 글자), …] — 마지막이 주요 버튼."""
    d = NoticeDialog(parent, kind, text, title, buttons)
    d.exec()
    return d.result_key


class AboutDialog(QDialog):
    def __init__(self, parent, version: str, home: str, repo: str):
        super().__init__(parent)
        lay = _dialog_base(self, tr("menu.about"), 440)
        row = QHBoxLayout()
        row.setSpacing(16)
        logo = QLabel()
        from PySide6.QtGui import QPixmap
        pm = QPixmap(str(resource("assets", "app.png")))
        if not pm.isNull():
            logo.setPixmap(pm.scaled(48, 48, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        logo.setFixedSize(48, 48)
        lc = QVBoxLayout()
        lc.addWidget(logo)
        lc.addStretch(1)
        row.addLayout(lc)
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(label(tr("about.name"), "dlgtitle"))
        col.addSpacing(2)
        col.addWidget(label(tr("about.version", version=version), "caption"))
        col.addSpacing(12)
        col.addWidget(label(tr("about.tagline"), "body2", True))
        col.addSpacing(12)
        links = QHBoxLayout()
        links.setSpacing(4)
        for text, url in ((tr("menu.homepage"), home), ("GitHub", repo)):
            links.addWidget(button(text, "link", lambda _c=False, u=url: QDesktopServices.openUrl(QUrl(u))))
        links.addStretch(1)
        col.addLayout(links)
        col.addSpacing(12)
        col.addWidget(label(tr("about.legal"), "caption", True))
        row.addLayout(col, 1)
        lay.addLayout(row)
        lay.addSpacing(20)
        close = button(tr("common.close"), "primary", self.accept)
        close.setDefault(True)
        lay.addLayout(_buttons(close))


# ------------------------------------------------------------------ 메뉴 (OS 그림자·네모 없이)
class ZMenu(QMenu):
    def __init__(self, title: str = "", parent=None):
        super().__init__(title, parent)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowFlags(self.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setMinimumWidth(260)

    def sub(self, title: str) -> "ZMenu":
        m = ZMenu(title, self)
        self.addMenu(m)
        return m


# ------------------------------------------------------------------ 놓기 영역
class DropIcon(QWidget):
    """카드 왼쪽 위 그림: 상자에 넣는 화살표(압축) / 상자에서 꺼내는 화살표(풀기). 선 그림, 색은 카드 상태를 따른다."""
    SIZE = 52

    def __init__(self, kind: str, parent=None):
        super().__init__(parent)
        self.kind = kind                      # "compress" | "extract"
        self.state = "idle"
        self.setFixedSize(self.SIZE, self.SIZE)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def set_state(self, st: str):
        if st != self.state:
            self.state = st
            self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        st = self.state
        tile_bg = {"drag": theme.ACCENT, "bad": theme.WARN_SOFT}.get(st, theme.PAPER)
        tile_line = {"idle": theme.LINE, "bad": theme.WARN}.get(st, theme.ACCENT)
        ink = {"idle": theme.INK2, "drag": theme.SURFACE, "bad": theme.WARN}.get(st, theme.ACCENT)
        p.setPen(QPen(QColor(tile_line), 1))
        p.setBrush(QColor(tile_bg))
        p.drawRoundedRect(QRectF(0.5, 0.5, self.SIZE - 1, self.SIZE - 1), 9, 9)
        # 위 막대의 '압축하기' 아이콘과 같은 그림. 마우스를 올리면 화살표가 가는 방향으로 조금 움직인다.
        lift = 1.5 if st in ("hover", "pressed", "drag") else 0.0
        icons.paint(p, self.kind, QRectF(12, 12, 28, 28), ink, 1.75, lift=lift)
        p.end()


class DropZone(QFrame):
    """처음 화면의 큰 카드. 상태: idle · hover · pressed · drag(놓으면 됨) · bad(놓을 수 없음) + 키보드 초점 테두리.
    accepts(paths) -> bool 을 주면 끌어 온 파일이 맞는지 미리 보고, 맞지 않으면 놓지 못하게 한다."""
    dropped = Signal(list)
    clicked = Signal()

    def __init__(self, kind: str, title: str, sub: str, meta: str, pick: str, drop_text=None, bad_text: str = "",
                 accepts=None, steps: tuple[str, ...] = (), parent=None):
        super().__init__(parent)
        self.setObjectName("dropcard")
        self.kind = kind
        self.pick_text = pick
        self.drop_text = drop_text or (lambda n: "")
        self.bad_text = bad_text
        self.accepts = accepts
        self.state = "idle"
        self.pressed = False
        self.kbd_focus = False
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(title)
        self.setAccessibleDescription(sub)
        self.setMinimumHeight(260)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 26, 28, 24)
        lay.setSpacing(0)
        self.icon = DropIcon(kind)
        lay.addWidget(self.icon)
        lay.addSpacing(18)
        self.t = label(title, "title")
        self.s = label(sub, "muted", True)
        self.m = label(meta, "cardmeta", True)
        lay.addWidget(self.t)
        lay.addSpacing(6)
        lay.addWidget(self.s)
        lay.addSpacing(8)
        lay.addWidget(self.m)
        lay.addStretch(1)
        lay.addSpacing(18)
        self.step_labels = []
        if steps:                             # 무엇이 일어나는지: 1 놓기 ── 2 정하기 ── 3 끝
            row = QHBoxLayout()
            row.setSpacing(10)
            for i, text in enumerate(steps, 1):
                if i > 1:
                    sep = hline()
                    sep.setMinimumWidth(14)
                    row.addWidget(sep, 1, Qt.AlignVCenter)
                lb = QLabel(f"<span style='color:{theme.ACCENT}; font-weight:600'>{i}</span>&nbsp;&nbsp;{text}")
                lb.setObjectName("cardstep")
                lb.setAttribute(Qt.WA_TransparentForMouseEvents)
                self.step_labels.append(lb)
                row.addWidget(lb, 0)
            lay.addLayout(row)
            lay.addSpacing(14)
        self.slot = QLabel()
        self.slot.setObjectName("dropslot")
        self.slot.setAlignment(Qt.AlignCenter)
        self.slot.setMinimumHeight(50)
        self.slot.setWordWrap(True)
        lay.addWidget(self.slot)
        for w in (self.t, self.s, self.m, self.slot):
            w.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._apply()

    # -------------------------------------------------- 상태
    def _set(self, st: str):
        if st != self.state:
            self.state = st
            self._apply()

    def _resting(self) -> str:
        if self.pressed:
            return "pressed"
        return "hover" if self.underMouse() else "idle"

    def _apply(self, count: int = 0):
        st = self.state
        self.icon.set_state(st)
        if st == "drag":
            text, color, weight = self.drop_text(count), theme.ACCENT, 600
        elif st == "bad":
            text, color, weight = self.bad_text, theme.WARN, 600
        elif st in ("hover", "pressed") or (self.kbd_focus and self.hasFocus()):
            text, color, weight = self.pick_text + ("  ·  Enter" if st == "idle" else "  →"), theme.ACCENT, 600
        else:
            text, color, weight = tr("home.slot_idle"), theme.MUTED, 400
        self.slot.setText(text)
        self.slot.setStyleSheet(f"color:{color}; font-weight:{weight}; background:transparent;")
        self.update()

    # -------------------------------------------------- 그리기 (그림자 없이 선과 바탕색만)
    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        st = self.state
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        bg = {"pressed": theme.SUNK, "drag": theme.ACCENT_SOFT, "bad": theme.WARN_SOFT}.get(st, theme.SURFACE)
        line = {"idle": theme.LINE, "hover": theme.LINE_HOVER, "pressed": theme.ACCENT, "drag": theme.ACCENT,
                "bad": theme.WARN}[st]
        width = 2 if st in ("drag", "bad") or (self.kbd_focus and self.hasFocus()) else 1
        if self.kbd_focus and self.hasFocus() and st == "idle":
            line = theme.ACCENT
        p.setPen(QPen(QColor(line), width))
        p.setBrush(QColor(bg))
        p.drawRoundedRect(r, 10, 10)
        # 마우스를 올리면 아래쪽에 녹색 선 하나 — 그림자 대신 '떠오름'을 선으로
        if st in ("hover", "pressed"):
            p.save()
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(theme.ACCENT))
            p.setClipRect(QRectF(r.left(), r.bottom() - 3, r.width(), 3))
            p.drawRoundedRect(r, 10, 10)
            p.restore()
        # 놓는 자리: 평소엔 점선, 끌어 오면 실선
        g = QRectF(self.slot.geometry()).adjusted(0.5, 0.5, -0.5, -0.5)
        slot_line = {"drag": theme.ACCENT, "bad": theme.WARN, "hover": theme.ACCENT,
                     "pressed": theme.ACCENT}.get(st, theme.LINE_STRONG)
        pen = QPen(QColor(slot_line), 1.5 if st == "drag" else 1)
        if st not in ("drag", "bad"):
            pen.setStyle(Qt.DashLine)
            pen.setDashPattern([4, 3])
        p.setPen(pen)
        p.setBrush(QColor(theme.PAPER if st == "idle" else theme.SURFACE))
        p.drawRoundedRect(g, 7, 7)
        p.end()

    # -------------------------------------------------- 마우스
    def enterEvent(self, e):
        if self.state in ("idle", "hover", "pressed"):
            self._set(self._resting())
        super().enterEvent(e)

    def leaveEvent(self, e):
        if self.state in ("hover", "pressed"):
            self._set("idle")
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.pressed = True
            self.kbd_focus = False
            self._set("pressed")

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.pressed:
            self.pressed = False
            inside = self.rect().contains(e.position().toPoint())
            self._set("hover" if inside else "idle")
            if inside:
                self.clicked.emit()

    # -------------------------------------------------- 키보드: Tab으로 오면 초점 테두리, Enter·Space로 열기
    def focusInEvent(self, e):
        self.kbd_focus = e.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason, Qt.ShortcutFocusReason)
        self._apply()
        super().focusInEvent(e)

    def focusOutEvent(self, e):
        self.kbd_focus = False
        self._apply()
        super().focusOutEvent(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit()
            return
        super().keyPressEvent(e)

    # -------------------------------------------------- 끌어다 놓기
    @staticmethod
    def _paths(e) -> list[str]:
        return [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]

    def dragEnterEvent(self, e):
        if not e.mimeData().hasUrls():
            return
        paths = self._paths(e)
        e.acceptProposedAction()              # 놓을 수 없어도 받아 둬야 떠날 때 알림이 온다
        ok = bool(paths) and (self.accepts is None or self.accepts(paths))
        self.state = "drag" if ok else "bad"
        self._apply(len(paths))

    def dragMoveEvent(self, e):
        if self.state == "bad":
            e.ignore()                        # 금지 모양 커서
        else:
            e.acceptProposedAction()

    def dragLeaveEvent(self, e):
        self._set(self._resting())

    def dropEvent(self, e):
        ok = self.state == "drag"
        self.state = self._resting()
        self._apply()
        paths = self._paths(e)
        if ok and paths:
            e.acceptProposedAction()
            self.dropped.emit(paths)


class Spacer(QWidget):
    pass

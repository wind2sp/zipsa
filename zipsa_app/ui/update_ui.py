"""자동 업데이트 화면 쪽: 언제 확인할지, 묻는 창, 받는 동안 진행 표시. 실제 일은 updater.py.

- 켜고 3초 뒤 한 번(압축만 풀고 금방 닫는 일이 많아 일찍 확인), 그 뒤 6시간마다 날짜가 바뀌었으면 다시 확인 (설정 'update_check'로 끔).
- 켠 직후 찾았고 창이 보이면 바로 묻는다. 트레이에 있거나 나중에 찾았으면 알림만 띄우고 메뉴에서 설치.
- '이 버전 건너뛰기'를 고른 버전은 자동 확인에서 다시 묻지 않는다 (메뉴의 '업데이트 확인'은 언제나 묻는다).
"""
from __future__ import annotations

import threading
import time

from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel

from .. import __version__, i18n, store, updater
from ..i18n import tr
from . import icons, theme
from .widgets import ProgressDialog, _buttons, _dialog_base, _head, _indented, button, label, notice, status_icon


class _Bridge(QObject):
    checked = Signal(object, object)             # info|None, error|None
    progress = Signal(int, int)
    stage = Signal(str)
    finished = Signal(object, object)            # (kind, path)|None, error|None


class UpdateDialog(QDialog):
    NOW, LATER, SKIP = 1, 2, 3
    MAX_NOTES = 8

    def __init__(self, parent, info: dict):
        super().__init__(parent)
        self.choice = self.LATER
        lay = _dialog_base(self, tr("upd.title"), 440)
        important = bool(info.get("important"))
        head, _t = _head("update", theme.ACCENT, tr("upd.head", new=info["version"]))
        lay.addLayout(head)
        lay.addSpacing(4)
        cur = tr("upd.current", cur=__version__) + (f"  ·  {info['date']}" if info.get("date") else "")
        lay.addLayout(_indented(label(cur, "caption", True)))
        if important:
            lay.addSpacing(12)
            strip = QFrame()
            strip.setObjectName("notice_warn")
            sl = QHBoxLayout(strip)
            sl.setContentsMargins(12, 8, 12, 8)
            sl.setSpacing(8)
            sl.addWidget(status_icon("warning", theme.WARN, 16), 0, Qt.AlignTop)
            sl.addWidget(label(tr("upd.important"), "", True), 1)
            lay.addWidget(strip)
        notes = updater.notes_for(info, i18n.current())
        if notes:
            lay.addSpacing(16)
            lay.addWidget(label(tr("upd.notes"), "h3"))
            lay.addSpacing(6)
            for n in notes[: self.MAX_NOTES]:
                row = QHBoxLayout()
                row.setSpacing(8)
                dot = QLabel()
                dot.setPixmap(icons.dot_icon(theme.INK2, 16))
                dot.setFixedSize(16, 18)
                dot.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
                row.addWidget(dot, 0, Qt.AlignTop)
                t = label(n, "body2", True)
                t.setTextFormat(Qt.PlainText)
                row.addWidget(t, 1)
                lay.addLayout(row)
                lay.addSpacing(4)
            if len(notes) > self.MAX_NOTES:
                lay.addWidget(label("…", "caption"))
        lay.addSpacing(20)
        skip = button(tr("upd.skip"), "flat", lambda: self._pick(self.SKIP))
        skip.setVisible(not important)
        later = button(tr("upd.later"), "", lambda: self._pick(self.LATER))
        now = button(tr("upd.now"), "primary", lambda: self._pick(self.NOW))
        now.setDefault(True)
        lay.addLayout(_buttons(later, now, left=(skip,)))

    def _pick(self, c):
        self.choice = c
        self.accept()


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class UpdateController(QObject):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.cfg = win.cfg
        self.pending: dict | None = None        # 찾아 두었지만 아직 설치하지 않은 새 버전
        self._busy = False
        self._checking = False
        self._manual = False                    # 메뉴에서 누른 확인인가
        self._asking = False                    # 묻는 창이 떠 있는 동안 또 묻지 않기
        self._last_day = ""
        self.b = _Bridge()
        self.b.checked.connect(self._on_checked)
        self.b.progress.connect(self._on_progress)
        self.b.stage.connect(self._on_stage)
        self.b.finished.connect(self._on_finished)
        self._prog: ProgressDialog | None = None
        self._cancel = False
        self._first = True
        self.enabled = not store.IS_PACKAGED     # Store판은 Store가 업데이트한다: 확인도 메뉴도 없음
        if not self.enabled:
            return
        started = time.time()
        QTimer.singleShot(20000, lambda: updater.cleanup(started))
        QTimer.singleShot(3000, lambda: self.check(manual=False, first=True))
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._daily)
        self.timer.start(6 * 3600 * 1000)
        self._first = True

    def timer_started(self) -> bool:
        t = getattr(self, "timer", None)
        return bool(t and t.isActive())

    # ------------------------------------------------------------ 확인
    def _daily(self):
        if time.strftime("%Y-%m-%d") != self._last_day:
            self.check(manual=False)

    def check(self, manual: bool, first: bool = False):
        if manual and self._checking:           # 자동 확인이 도는 중에 눌렀으면 그 결과를 알려 준다
            self._manual = True
            return
        if self._busy or self._asking or not self.enabled:
            return
        if not manual and not self.cfg.get("update_check", True):
            return
        if first and self.pending:              # 켜자마자 메뉴에서 이미 확인했음
            return
        self._busy = self._checking = True
        self._manual = manual
        self._first = first
        self._last_day = time.strftime("%Y-%m-%d")

        def work():
            try:
                info, err = updater.fetch_info(), None
            except Exception as e:
                info, err = None, e
            self.b.checked.emit(info, err)
        threading.Thread(target=work, daemon=True).start()

    def _on_checked(self, info, err):
        self._busy = self._checking = False
        manual = self._manual
        if err is not None or info is None:
            if manual:
                notice(self.win.widget(), "warning", tr("upd.check_fail"))
            return
        if not updater.is_newer(info):
            if manual:
                notice(self.win.widget(), "success", tr("upd.latest", cur=__version__))
            return
        self.pending = info
        self.win.update_found(info["version"])
        if not manual and self.cfg.get("skip_version") == info["version"] and not info.get("important"):
            return
        if manual or info.get("important") or (self._first and self.win.isVisible()):
            self.ask(info)
        else:
            self.win._notify(tr("upd.notify", new=info["version"]))

    # ------------------------------------------------------------ 묻고 설치
    def ask(self, info: dict | None = None):
        info = info or self.pending
        if info is None:
            self.check(manual=True)
            return
        if self._asking or self._busy:
            return
        self.win.bring_to_front()
        d = UpdateDialog(self.win.widget(), info)
        self._asking = True
        try:
            d.exec()
        finally:
            self._asking = False
        if d.choice == UpdateDialog.SKIP:
            self.cfg["skip_version"] = info["version"]
            self.cfg.save()
        elif d.choice == UpdateDialog.NOW:
            self.install(info)

    def install(self, info: dict):
        kind = updater.file_kind()
        if not updater.has_file(info, kind):
            self._fail(tr("upd.fail", err="no file for this edition"))
            return
        target = updater.app_dir()
        if kind == "win" and not updater.can_replace(target):
            self._fail(tr("upd.readonly", path=str(target)))
            return
        self._busy = True
        self._cancel = False
        p = ProgressDialog(tr("upd.title"), self.win.widget())
        p.head.setText(tr("upd.downloading"))
        p.setWindowModality(Qt.WindowModal)
        p.on_cancel = self._on_cancel
        p.show()
        self._prog = p

        def work():
            try:
                z = updater.download(info, progress=lambda d, t: self.b.progress.emit(d, t),
                                     cancelled=lambda: self._cancel, kind=kind)
                if kind == "setup":                  # 설치판: 받은 설치 프로그램을 그대로 실행
                    self.b.finished.emit(("setup", z), None)
                    return
                self.b.stage.emit("verify")
                new_dir = updater.extract(z, info["version"])
                updater.selftest(new_dir)
                self.b.finished.emit(("win", new_dir), None)
            except Exception as e:
                self.b.finished.emit(None, e)
        threading.Thread(target=work, daemon=True).start()

    def _on_cancel(self):
        self._cancel = True

    def _on_progress(self, done, total):
        if self._prog and total:
            self._prog.update_progress(done, total)

    def _on_stage(self, stage):
        if self._prog and stage == "verify":
            self._prog.on_cancel = None             # 확인 단계는 멈출 수 없음
            self._prog.set_stage(tr("upd.verifying"), cancellable=False)

    def _on_finished(self, result, err):        # 안내를 띄우고 끝낼 때까지 _busy를 유지해 또 묻지 않는다
        if self._prog:
            self._prog.on_cancel = None
            self._prog.close()
            self._prog = None
        if err is not None:
            self._busy = False
            if str(err) == "cancelled":
                return
            self._fail(tr("upd.fail", err=str(err)))
            return
        notice(self.win.widget(), "success", tr("upd.restart"))
        try:
            self.win.save_all()
            self.win.save_state()
            kind, path = result
            if kind == "setup":
                updater.launch_setup(path)
            else:
                updater.launch_finish(path, updater.app_dir())
        except Exception as e:
            self._busy = False
            self._fail(tr("upd.fail", err=str(e)))
            return
        self.win.quit_app()

    def _fail(self, msg: str):
        k = notice(self.win.widget(), "error", msg,
                   buttons=[("page", tr("upd.open_page")), ("close", tr("common.close"))])
        if k == "page":
            QDesktopServices.openUrl(QUrl(updater.DOWNLOAD_PAGE))


"""앱 전체를 다루는 곳: 창, 트레이, 한 번만 켜기, 탐색기 메뉴 명령, 풀기·압축 작업 흐름, 자동 업데이트."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QTimer
from PySide6.QtGui import QAction
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QSystemTrayIcon, QWidget

from . import __version__, engine, i18n, safety
from .common import Config, open_folder
from .i18n import tr
from .ui.update_ui import UpdateController
from .ui.widgets import (Job, ProgressDialog, SafetyDialog, ZMenu, app_icon, ask_password, error_text, notice)

SERVER = "Zipsa-" + (os.environ.get("USERNAME") or os.environ.get("USER") or "user")
BATCH_VERBS = ("--compress-zip", "--compress-7z", "--compress-dialog")


_PRIMARY_MUTEX = None


def become_primary() -> bool:
    """이 프로세스가 '먼저 켜진 집사'가 되면 True. Windows 이름 있는 뮤텍스로 동시에 켜질 때의 경쟁을 막는다.
    (뮤텍스는 프로세스가 끝날 때 저절로 풀린다)"""
    global _PRIMARY_MUTEX
    if sys.platform != "win32":
        return True
    try:
        import ctypes
        k = ctypes.windll.kernel32
        k.CreateMutexW.restype = ctypes.c_void_p
        h = k.CreateMutexW(None, False, "Local\\Zipsa.Primary")
        already = k.GetLastError() == 183           # ERROR_ALREADY_EXISTS
        if not h:
            return True
        if already:
            k.CloseHandle(ctypes.c_void_p(h))
            return False
        _PRIMARY_MUTEX = h
        return True
    except Exception:
        return True


def send_to_running(argv: list[str]) -> bool:
    """이미 켜진 집사가 있으면 명령을 넘기고 True."""
    s = QLocalSocket()
    s.connectToServer(SERVER)
    if not s.waitForConnected(400):
        return False
    s.write(json.dumps({"argv": argv, "cwd": os.getcwd()}).encode("utf-8"))
    s.flush()
    s.waitForBytesWritten(1500)
    s.disconnectFromServer()
    return True


class ZipsaApp(QObject):
    def __init__(self, qapp: QApplication):
        super().__init__()
        self.qapp = qapp
        self.cfg = Config()
        i18n.set_lang(self.cfg.get("lang") or None)
        self.windows: list = []
        self.jobs: list = []
        self._batch: dict[str, list[str]] = {}
        self._batch_timer = QTimer(self)
        self._batch_timer.setSingleShot(True)
        self._batch_timer.setInterval(900)   # 파일 여럿을 고르면 거의 동시에 들어온다
        self._batch_timer.timeout.connect(self._run_batch)
        self._quit_timer = QTimer(self)
        self._quit_timer.setSingleShot(True)
        self._quit_timer.setInterval(800)
        self._quit_timer.timeout.connect(self._maybe_quit)
        self._hidden = QWidget()                 # 창 없이 실행될 때 대화상자의 부모
        self._hidden.setWindowIcon(app_icon())
        self.server = QLocalServer(self)
        QLocalServer.removeServer(SERVER)
        self.server.listen(SERVER)
        self.server.newConnection.connect(self._on_connection)
        self._make_tray()
        self.updates = UpdateController(self)

    # ------------------------------------------------------------ 트레이 (작업 표시줄 알림 영역)
    def _make_tray(self):
        self.tray = QSystemTrayIcon(app_icon(), self)
        self.tray.setToolTip(f"{tr('app.brand')} {__version__}")
        m = ZMenu()
        m.addAction(tr("tray.open"), lambda: self.main_window().bring_to_front())
        self.tray_update = QAction(tr("menu.check_update"), m)
        self.tray_update.triggered.connect(lambda: self.updates.ask() if self.updates.pending else
                                           self.updates.check(manual=True))
        m.addAction(self.tray_update)
        m.addAction(tr("menu.about"), lambda: self.main_window()._about())
        m.addSeparator()
        m.addAction(tr("tray.quit"), self.quit_app)
        self.tray.setContextMenu(m)
        self._tray_menu = m
        self.tray.activated.connect(lambda reason: self.main_window().bring_to_front()
                                    if reason == QSystemTrayIcon.Trigger else None)
        self.tray.show()

    def notify(self, title: str, msg: str):
        if QSystemTrayIcon.supportsMessages():
            self.tray.showMessage(title, msg, app_icon(), 5000)

    def _set_tray_progress(self, pct: int | None, title: str = ""):
        self.tray.setToolTip(f"{tr('app.brand')} {__version__}" if pct is None else f"{title} {pct}%")

    # ------------------------------------------------------------ 자동 업데이트가 쓰는 것
    def widget(self):
        for w in reversed(self.windows):
            if w.isVisible():
                return w
        return self._hidden

    def is_visible(self) -> bool:
        return any(w.isVisible() for w in self.windows)

    def isVisible(self) -> bool:                  # update_ui 호환
        return self.is_visible()

    def update_found(self, version: str):
        self.tray_update.setText(tr("upd.menu_install", new=version))
        for w in self.windows:
            w.set_update(version, bool((self.updates.pending or {}).get("important")))

    def _notify(self, msg: str):
        self.notify(tr("app.brand"), msg)

    def bring_to_front(self):
        self.main_window().bring_to_front()

    def save_all(self):
        self.cfg.save()

    def save_state(self):
        pass

    def quit_app(self):
        for j in self.jobs:
            j.cancel()
        self.tray.hide()
        self.qapp.quit()

    # ------------------------------------------------------------ 창
    def main_window(self, new: bool = False):
        from .ui.main_window import MainWindow
        if self.windows and not new:
            return self.windows[-1]
        w = MainWindow(self)
        self.windows.append(w)
        if self.updates.pending:
            self.update_found(self.updates.pending["version"])
        w.show()
        return w

    def window_closed(self, w):
        if w in self.windows:
            self.windows.remove(w)
        self._quit_timer.start()

    def _maybe_quit(self):
        busy = any(j.isRunning() for j in self.jobs)
        dialogs = [d for d in QApplication.topLevelWidgets() if d.isVisible() and d is not self._hidden]
        if not self.windows and not busy and not dialogs:
            self.quit_app()

    def set_language(self, code: str):
        self.cfg["lang"] = code
        self.cfg.save()
        i18n.set_lang(code)
        from . import shell
        if shell.is_registered():
            shell.register()                     # 탐색기 메뉴 문구도 새 언어로
        old = list(self.windows)
        for w in old:
            nw = self.main_window(new=True)
            if w.reader:
                nw.open_archive(w.reader.path)
            nw.move(w.pos())
            nw.resize(w.size())
            w.close()
        self._tray_menu.clear()
        self.tray.hide()
        self._make_tray()

    # ------------------------------------------------------------ 명령 받기
    def _on_connection(self):
        s = self.server.nextPendingConnection()
        if s is None:
            return
        buf = bytearray()

        def read():
            buf.extend(bytes(s.readAll()))

        def done():
            read()
            try:
                msg = json.loads(bytes(buf).decode("utf-8"))
                self.handle(msg.get("argv") or [])
            except ValueError:
                pass
            s.deleteLater()
        s.readyRead.connect(read)
        s.disconnected.connect(done)

    def handle(self, argv: list[str]):
        if not argv:
            self.main_window().bring_to_front()
            return
        verb, args = (argv[0], argv[1:]) if argv[0].startswith("--") else ("", argv)
        paths = [a for a in args if a and not a.startswith("--")]
        if verb in BATCH_VERBS:
            self._batch.setdefault(verb, []).extend(paths)
            self._batch_timer.start()
            return
        mode = self.cfg.get("extract_mode", "smart")
        if verb == "--extract-here":
            for p in paths:
                self.extract_flow(Path(p), Path(p).parent, mode)
        elif verb == "--extract-exact":                 # 폴더를 만들지 않고 그 자리에 그대로
            for p in paths:
                self.extract_flow(Path(p), Path(p).parent, "here")
        elif verb == "--extract-folder":
            for p in paths:
                self.extract_flow(Path(p), Path(p).parent, "folder")
        elif verb == "--check":
            for p in paths:
                self.main_window(new=bool(self.windows)).open_archive(p, show_safety=True)
        else:
            from .ui.main_window import is_archive
            arcs = [p for p in paths if is_archive(p)]
            others = [p for p in paths if p not in arcs]
            for p in arcs:
                w = self.main_window(new=bool(self.windows) and self.windows[-1].reader is not None)
                w.bring_to_front()
                w.open_archive(p)
            if others:
                self.compress_dialog(others)
            if not arcs and not others:
                self.main_window().bring_to_front()

    def _run_batch(self):
        batch, self._batch = self._batch, {}
        for verb, paths in batch.items():
            paths = list(dict.fromkeys(paths))
            if not paths:
                continue
            if verb == "--compress-dialog":
                self.compress_dialog(paths)
            else:
                from .ui.compress_dialog import default_output
                opts = engine.preset("smallest" if verb == "--compress-7z" else "standard")
                opts.skip_junk = self.cfg.get("skip_junk", True)
                out = default_output([Path(p) for p in paths], opts.fmt)
                self.compress_flow(paths, out, opts, self.cfg.get("verify_after", True))

    # ------------------------------------------------------------ 작업 실행
    def _run(self, title: str, fn, on_done, parent=None, stage: str = ""):
        dlg = ProgressDialog(title, parent)
        job = Job(fn)
        dlg.attach(job)
        if stage:
            dlg.set_stage(stage)
        dlg.progressed.connect(lambda pct: self._set_tray_progress(pct, title))
        self.jobs.append(job)

        def finish():
            if job in self.jobs:
                self.jobs.remove(job)
            self._set_tray_progress(None)
            dlg.job = None
            dlg.close()
            dlg.deleteLater()
            self._quit_timer.start()

        def ok(res):
            finish()
            on_done(res)

        def fail(ex):
            finish()
            if isinstance(ex, engine.Cancelled):
                return
            notice(parent or self.widget(), "error", error_text(ex))
        job.done.connect(ok)
        job.failed.connect(fail)
        dlg.show()
        job.start()
        return job

    def open_reader(self, path: Path, parent, on_ready, password: str | None = None, tries: int = 0):
        """압축 파일을 열고(암호가 필요하면 묻고) 준비된 Reader를 넘긴다."""
        def work(prog, cancel):
            r = engine.open_archive(path, password)
            if r.needs_password and password and not r.check_password():
                r.close()
                raise engine.WrongPassword()
            return r

        def done(r):
            if r.needs_password and not r.password:
                pw = ask_password(parent or self.widget(), path.name)
                if pw is None:
                    r.close()
                    self._quit_timer.start()
                    return
                r.close()
                self.open_reader(path, parent, on_ready, pw, tries)
                return
            on_ready(r)

        def fail_handler(ex):
            if isinstance(ex, (engine.PasswordRequired, engine.WrongPassword)) and tries < 5:
                pw = ask_password(parent or self.widget(), path.name, wrong=isinstance(ex, engine.WrongPassword))
                if pw is not None:
                    self.open_reader(path, parent, on_ready, pw, tries + 1)
                    return
                self._quit_timer.start()
                return
            notice(parent or self.widget(), "error", error_text(ex))
            self._quit_timer.start()

        dlg = ProgressDialog(tr("progress.opening"), parent)
        dlg.set_stage(tr("progress.opening_name", name=path.name))
        job = Job(work)
        dlg.attach(job)
        self.jobs.append(job)

        def end():
            if job in self.jobs:
                self.jobs.remove(job)
            dlg.job = None
            dlg.close()
            dlg.deleteLater()
        job.done.connect(lambda r: (end(), done(r)))
        job.failed.connect(lambda ex: (end(), fail_handler(ex)))
        QTimer.singleShot(300, lambda: dlg.show() if job.isRunning() else None)   # 금방 열리면 창을 띄우지 않음
        job.start()

    def extract_flow(self, path: Path, dest: Path, mode: str, only_names=None, exclude=None,
                     password: str | None = None, parent=None, ask_safety: bool = True):
        def with_reader(r: engine.Reader):
            excl = set(exclude or ())
            if ask_safety:
                findings = safety.analyze(r.entries, r.archive_size, dest)
                if safety.summary(findings) != "ok":
                    d = SafetyDialog(parent or self.widget(), path, findings)
                    d.exec()
                    if d.choice == SafetyDialog.CANCEL:
                        r.close()
                        self._quit_timer.start()
                        return
                    if d.choice == SafetyDialog.SKIP_RISKY:
                        excl |= safety.risky_names(findings)
            pw = r.password
            r.close()
            skip_junk = self.cfg.get("skip_junk", True)
            conflict = self.cfg.get("conflict", "rename")

            def work(prog, cancel):
                with engine.open_archive(path, pw) as rr:
                    only = [e for e in rr.entries if e.name in only_names or
                            any(e.name.startswith(n + "/") for n in only_names)] if only_names else None
                    base, pairs = engine.plan_extract(rr, dest, mode, skip_junk, excl, only)
                    base.mkdir(parents=True, exist_ok=True)
                    written = rr.extract(pairs, prog, cancel, conflict)
                    return base, written, len(excl)

            def done(res):
                base, written, skipped = res
                msg = tr("done.extract", n=len(written), path=str(base))
                if skipped:
                    msg += "\n" + tr("done.skipped", n=skipped)
                self.notify(tr("done.extract_title"), msg)
                if self.cfg.get("open_after", True):
                    open_folder(base, written[0] if len(written) == 1 else None)
            self._run(tr("progress.extracting", name=path.name), work, done, parent)

        if password:
            def work0(prog, cancel):
                return engine.open_archive(path, password)
            self._run(tr("progress.opening"), work0, with_reader, parent, stage=tr("progress.opening_name",
                                                                                   name=path.name))
        else:
            self.open_reader(path, parent, with_reader)

    def compress_dialog(self, paths: list[str], parent=None):
        from .ui.compress_dialog import CompressDialog
        d = CompressDialog(paths, self.cfg, parent)
        d.raise_()
        d.activateWindow()
        if d.exec() == CompressDialog.Accepted:
            self.compress_flow(d.result_files, d.result_output, d.result_options, d.result_verify, parent)
        else:
            self._quit_timer.start()

    def compress_flow(self, sources, out: Path, opts: engine.CreateOptions, verify: bool, parent=None):
        title = tr("progress.compressing", name=Path(out).name)
        holder = {}

        def work(prog, cancel):
            outs = engine.create(sources, out, opts, prog, cancel)
            holder["outs"] = outs
            bad = []
            if verify:
                prog(0, 1, tr("progress.verifying"))
                bad = engine.verify(outs, opts.password or None, prog, cancel)
            return outs, bad

        def done(res):
            outs, bad = res
            size = sum(o.stat().st_size for o in outs if o.exists())
            from .common import human_size
            if bad:
                notice(parent or self.widget(), "error", tr("done.verify_failed", files="\n".join(bad[:10])))
                return
            msg = tr("done.compress", n=len(outs), size=human_size(size), name=outs[0].name)
            if verify:
                msg += "\n" + tr("done.verified")
            self.notify(tr("done.compress_title"), msg)
            open_folder(outs[0].parent, outs[0])
        self._run(title, work, done, parent)


def run_gui(argv: list[str]) -> int:
    from . import store
    if sys.platform == "win32" and not store.IS_PACKAGED:   # 패키지 앱은 패키지의 앱 ID를 그대로 쓴다
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("NINEROW.Zipsa")
        except Exception:
            pass
    qapp = QApplication(sys.argv[:1])
    qapp.setApplicationName("Zipsa")
    qapp.setOrganizationName("NINEROW partners")
    qapp.setApplicationVersion(__version__)
    if send_to_running(argv):
        return 0
    if not become_primary():
        # 다른 집사가 막 켜지는 중(탐색기에서 파일 여럿을 골라 우클릭하면 파일마다 동시에 켜진다):
        # 그 집사가 받을 준비가 될 때까지 기다렸다가 넘긴다. 끝내 안 되면 직접 처리한다.
        import time
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if send_to_running(argv):
                return 0
            time.sleep(0.1)
    from .ui import theme
    theme.apply(qapp)
    qapp.setWindowIcon(app_icon())
    qapp.setQuitOnLastWindowClosed(False)
    try:
        from . import shell
        shell.sync_install_record()   # '설치된 앱' 목록의 버전을 실제 버전에 맞춤
        shell.sync_icon()             # 탐색기 메뉴가 지금 아이콘 파일을 가리키게
    except Exception:
        pass
    clean_open_temps()     # 하루 지난 열어 보기용 임시 폴더 정리(지금 열린 파일은 건드리지 않음)
    app = ZipsaApp(qapp)
    app.handle(argv)
    return qapp.exec()


def clean_open_temps(max_age: float = 86400) -> None:
    """두 번 눌러 연 파일의 임시 폴더(zipsa-open-*)를 지운다. 다른 앱이 아직 열고 있으면 다음에 지운다."""
    import shutil
    import tempfile
    import time
    now = time.time()
    for d in Path(tempfile.gettempdir()).glob("zipsa-open-*"):
        try:
            if d.is_dir() and now - d.stat().st_mtime >= max_age:
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass

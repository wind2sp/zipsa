"""집사 창 — 처음 화면(압축하기·풀기 놓기 영역)과 압축 파일 화면(목록·미리보기·안심 검사·풀기)."""
from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QPixmap
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox, QPlainTextEdit,
                               QSplitter, QStackedWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from .. import __version__, engine, i18n, safety, shell
from ..common import HOMEPAGE, REPO, human_size
from ..i18n import tr
from . import icons, theme
from .widgets import DropZone, SafetyDialog, app_icon, button, finding_text, hline, label

ARCHIVE_FILTER = "*" + " *".join(engine.READ_SUFFIXES)


def is_archive(p: str | Path) -> bool:
    p = Path(p)
    if not p.is_file():
        return False
    if p.name.lower().endswith(engine.READ_SUFFIXES):
        return True
    try:
        return engine.sniff(p) not in ("other",)
    except OSError:
        return False


class MainWindow(QMainWindow):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.cfg = app.cfg
        self.reader: engine.Reader | None = None
        self.findings: list[safety.Finding] = []
        self.setWindowTitle(tr("app.name"))
        self.setWindowIcon(app_icon())
        self.resize(980, 640)
        self.setAcceptDrops(True)

        root = QWidget()
        root.setObjectName("page")
        v = QVBoxLayout(root)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.addWidget(self._topbar())
        self.stack = QStackedWidget()
        self.home = self._home()
        self.view = self._archive_view()
        self.stack.addWidget(self.home)
        self.stack.addWidget(self.view)
        v.addWidget(self.stack, 1)
        self.setCentralWidget(root)

    # ------------------------------------------------------------ 위 막대
    def _topbar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("topbar")
        h = QHBoxLayout(bar)
        h.setContentsMargins(12, 6, 10, 6)
        h.setSpacing(2)
        h.addWidget(self._brand())
        sep = QFrame()
        sep.setObjectName("vline")
        sep.setFixedHeight(18)
        h.addSpacing(8)
        h.addWidget(sep)
        h.addSpacing(8)
        bc = button(tr("top.compress"), "flat", self.pick_compress)
        bc.setIcon(icons.icon("compress", 18))
        bo = button(tr("top.open"), "flat", self.pick_open)
        bo.setIcon(icons.icon("extract", 18))
        for b in (bc, bo):
            b.setIconSize(QSize(18, 18))
            h.addWidget(b)
        h.addStretch(1)
        self.update_btn = button("", "flat", lambda: self.app.updates.ask())
        self.update_btn.setStyleSheet(f"color:{theme.ACCENT}; font-weight:600;")
        self.update_btn.setVisible(False)
        h.addWidget(self.update_btn)
        more = button(tr("top.more"), "flat")
        more.setIcon(icons.icon("chev", 16))
        more.setIconSize(QSize(16, 16))
        more.setLayoutDirection(Qt.RightToLeft)          # 꺾쇠를 글자 오른쪽에
        more.clicked.connect(lambda: self._menu().exec(more.mapToGlobal(more.rect().bottomLeft())))
        h.addWidget(more)
        return bar

    def _brand(self) -> QWidget:
        """창 왼쪽 위 이름: 앱 아이콘 + '집사'(굵게) + 'Zipsa'(작게). 누르면 처음 화면."""
        f = QFrame()
        f.setObjectName("brand")
        f.setCursor(Qt.PointingHandCursor)
        f.setToolTip(tr("top.home"))
        h = QHBoxLayout(f)
        h.setContentsMargins(6, 4, 8, 4)
        h.setSpacing(8)
        ic = QLabel()
        ic.setPixmap(icons.wordmark_pixmap(22))
        h.addWidget(ic)
        name = label(tr("app.name"), "wordmark")
        h.addWidget(name)
        if tr("app.name") != "Zipsa":
            en = label("Zipsa", "wordmark_en")
            h.addWidget(en, 0, Qt.AlignBaseline)
        f.mouseReleaseEvent = lambda e: self.show_home() if e.button() == Qt.LeftButton else None
        return f

    def _menu(self) -> QMenu:
        m = QMenu(self)
        lang = m.addMenu(tr("menu.language"))
        for code, name in i18n.LANGS.items():
            a = lang.addAction(name)
            a.setCheckable(True)
            a.setChecked(i18n.current() == code)
            a.triggered.connect(lambda _c=False, c=code: self.app.set_language(c))
        m.addSeparator()
        ext = m.addMenu(tr("menu.extract_options"))
        for mode in ("smart", "folder", "here"):
            a = ext.addAction(tr("extract_mode." + mode))
            a.setCheckable(True)
            a.setChecked(self.cfg.get("extract_mode") == mode)
            a.triggered.connect(lambda _c=False, md=mode: self._set_cfg("extract_mode", md))
        ext.addSeparator()
        for mode in ("rename", "overwrite", "skip"):
            a = ext.addAction(tr("conflict." + mode))
            a.setCheckable(True)
            a.setChecked(self.cfg.get("conflict") == mode)
            a.triggered.connect(lambda _c=False, md=mode: self._set_cfg("conflict", md))
        ext.addSeparator()
        a = ext.addAction(tr("menu.open_after"))
        a.setCheckable(True)
        a.setChecked(self.cfg.get("open_after", True))
        a.triggered.connect(lambda c: self._set_cfg("open_after", c))
        a = ext.addAction(tr("menu.skip_junk"))
        a.setCheckable(True)
        a.setChecked(self.cfg.get("skip_junk", True))
        a.triggered.connect(lambda c: self._set_cfg("skip_junk", c))
        m.addSeparator()
        if shell.is_registered():
            m.addAction(tr("menu.shell_off"), self._shell_off)
        else:
            m.addAction(tr("menu.shell_on"), self._shell_on)
        m.addAction(tr("menu.default_apps"), shell.open_default_apps)
        m.addSeparator()
        m.addAction(tr("menu.check_update"), lambda: self.app.updates.check(manual=True))
        a = m.addAction(tr("menu.auto_update"))
        a.setCheckable(True)
        a.setChecked(self.cfg.get("update_check", True))
        a.triggered.connect(lambda c: self._set_cfg("update_check", c))
        m.addSeparator()
        m.addAction(tr("menu.homepage"), lambda: QDesktopServices.openUrl(QUrl(HOMEPAGE)))
        m.addAction(tr("menu.github"), lambda: QDesktopServices.openUrl(QUrl(REPO)))
        m.addAction(tr("menu.about"), self._about)
        return m

    def _set_cfg(self, k, v):
        self.cfg[k] = v
        self.cfg.save()

    def _shell_on(self):
        shell.register()
        QMessageBox.information(self, tr("app.name"), tr("menu.shell_done"))

    def _shell_off(self):
        shell.unregister()

    def _about(self):
        QMessageBox.about(self, tr("menu.about"), tr("about.text", version=__version__, home=HOMEPAGE, repo=REPO))

    # ------------------------------------------------------------ 처음 화면
    def _home(self) -> QWidget:
        outer = QWidget()
        ov = QHBoxLayout(outer)
        ov.setContentsMargins(0, 0, 0, 0)
        w = QWidget()
        w.setMaximumWidth(860)
        ov.addStretch(1)
        ov.addWidget(w, 100)
        ov.addStretch(1)
        v = QVBoxLayout(w)
        v.setContentsMargins(36, 30, 36, 24)
        v.setSpacing(0)
        v.addWidget(label(tr("home.head"), "hero"))
        v.addSpacing(6)
        v.addWidget(label(tr("home.sub"), "muted", True))
        v.addSpacing(18)
        row = QHBoxLayout()
        row.setSpacing(12)
        self.zone_c = DropZone("compress", tr("home.compress"), tr("home.compress_sub"))
        self.zone_x = DropZone("extract", tr("home.extract"), tr("home.extract_sub"))
        self.zone_c.dropped.connect(lambda p: self.app.compress_dialog(p, self))
        self.zone_c.clicked.connect(self.pick_compress)
        self.zone_x.dropped.connect(self._dropped_archives)
        self.zone_x.clicked.connect(self.pick_open)
        row.addWidget(self.zone_c, 1)
        row.addWidget(self.zone_x, 1)
        v.addLayout(row)
        # 최근에 연 압축 파일 (없으면 숨김)
        self.recent_head = label(tr("home.recent"), "section")
        self.recent = QListWidget()
        self.recent.setObjectName("recent")
        self.recent.setCursor(Qt.PointingHandCursor)
        self.recent.setIconSize(QSize(16, 16))
        self.recent.itemActivated.connect(lambda it: self.open_archive(it.data(Qt.UserRole)))
        self.recent.itemClicked.connect(lambda it: self.open_archive(it.data(Qt.UserRole)))
        v.addSpacing(26)
        v.addWidget(self.recent_head)
        v.addSpacing(8)
        v.addWidget(self.recent, 1)
        self.recent_spacer = QWidget()
        v.addWidget(self.recent_spacer, 1)
        # 장점 네 가지: 가는 선 위에 작은 글씨로
        v.addSpacing(16)
        v.addWidget(hline())
        v.addSpacing(14)
        feats = QHBoxLayout()
        feats.setSpacing(28)
        for k in ("feat.noads", "feat.formats", "feat.secure", "feat.send"):
            col = QVBoxLayout()
            col.setSpacing(4)
            col.addWidget(label(tr(k), "feat_t"))
            col.addWidget(label(tr(k + ".desc"), "feat_d", True))
            col.addStretch(1)
            feats.addLayout(col, 1)
        v.addLayout(feats)
        self._fill_recent()
        return outer

    def _fill_recent(self):
        items = [p for p in self.cfg.get("recent", []) if Path(p).is_file()][:6]
        self.recent.clear()
        for p in items:
            pp = Path(p)
            when = ""
            try:
                when = time.strftime("%Y-%m-%d %H:%M", time.localtime(pp.stat().st_mtime))
            except OSError:
                pass
            it = QListWidgetItem()
            it.setToolTip(str(pp))
            it.setData(Qt.UserRole, str(pp))
            it.setSizeHint(QSize(0, 38))
            row = QWidget()
            h = QHBoxLayout(row)
            h.setContentsMargins(6, 0, 6, 0)
            h.setSpacing(10)
            ic = QLabel()
            ic.setPixmap(icons.file_icon(pp.name).pixmap(16, 16))
            h.addWidget(ic)
            nm = QLabel(pp.name)
            nm.setTextFormat(Qt.PlainText)
            h.addWidget(nm)
            folder = QLabel()
            folder.setObjectName("muted")
            folder.setTextFormat(Qt.PlainText)
            folder.setText(folder.fontMetrics().elidedText(str(pp.parent), Qt.ElideMiddle, 420))
            h.addWidget(folder, 1)
            tm = QLabel(when)
            tm.setObjectName("muted")
            h.addWidget(tm)
            for lb in (ic, nm, folder, tm):
                lb.setAttribute(Qt.WA_TransparentForMouseEvents)
            self.recent.addItem(it)
            self.recent.setItemWidget(it, row)
        has = bool(items)
        self.recent_head.setVisible(has)
        self.recent.setVisible(has)
        self.recent_spacer.setVisible(not has)
        for z in (self.zone_c, self.zone_x):           # 최근 목록이 없으면 놓기 영역을 넉넉하게
            z.setMinimumHeight(150 if has else 250)
        if has:
            self.recent.setFixedHeight(min(len(items), 6) * 38 + 2)

    def _remember(self, path: Path):
        rec = [str(path)] + [p for p in self.cfg.get("recent", []) if os.path.normcase(p) != os.path.normcase(str(path))]
        self.cfg["recent"] = rec[:12]
        self.cfg.save()

    def _dropped_archives(self, paths):
        arcs = [p for p in paths if is_archive(p)]
        if not arcs:
            QMessageBox.information(self, tr("app.name"), tr("home.not_archive"))
            return
        if len(arcs) == 1:
            self.open_archive(arcs[0])
        else:
            for p in arcs:
                self.app.extract_flow(Path(p), Path(p).parent, self.cfg.get("extract_mode", "smart"), parent=self)

    def pick_open(self):
        p, _ = QFileDialog.getOpenFileName(self, tr("top.open"), "", f"{tr('filter.archives')} ({ARCHIVE_FILTER});;*")
        if p:
            self.open_archive(p)

    def pick_compress(self):
        ps, _ = QFileDialog.getOpenFileNames(self, tr("top.compress"))
        if ps:
            self.app.compress_dialog(ps, self)

    def show_home(self):
        self._close_reader()
        self._fill_recent()
        self.stack.setCurrentWidget(self.home)
        self.setWindowTitle(tr("app.name"))

    # ------------------------------------------------------------ 끌어다 놓기 (창 어디에나)
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if not paths:
            return
        if len(paths) == 1 and is_archive(paths[0]):
            self.open_archive(paths[0])
        else:
            self.app.compress_dialog(paths, self)

    # ------------------------------------------------------------ 압축 파일 화면
    def _archive_view(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(20, 16, 20, 0)
        v.setSpacing(10)
        self.a_title = label("", "title")
        self.a_title.setTextFormat(Qt.PlainText)
        self.a_meta = label("", "muted", True)
        self.a_names = label("", "", True)
        self.a_names.setStyleSheet(f"color:{theme.ACCENT};")
        v.addWidget(self.a_title)
        v.addWidget(self.a_meta)
        v.addWidget(self.a_names)
        self.safety_box = QFrame()
        sb = QHBoxLayout(self.safety_box)
        sb.setContentsMargins(12, 8, 8, 8)
        self.safety_text = label("", "", True)
        sb.addWidget(self.safety_text, 1)
        self.safety_more = button(tr("safety.details"), "flat", self._show_safety)
        sb.addWidget(self.safety_more)
        v.addWidget(self.safety_box)

        split = QSplitter()
        split.setHandleWidth(1)
        self.tree = QTreeWidget()
        self.tree.setObjectName("files")
        self.tree.setIconSize(QSize(16, 16))
        self.tree.setHeaderLabels([tr("col.name"), tr("col.size"), tr("col.packed"), tr("col.modified")])
        self.tree.setSelectionMode(QTreeWidget.ExtendedSelection)
        self.tree.setUniformRowHeights(True)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.header().setStretchLastSection(False)
        for c in (1, 2, 3):
            self.tree.header().setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.tree.itemSelectionChanged.connect(self._preview)
        self.tree.itemDoubleClicked.connect(self._open_item)
        split.addWidget(self.tree)
        pv = QWidget()
        pl = QVBoxLayout(pv)
        pl.setContentsMargins(8, 0, 0, 0)
        self.pv_name = label(tr("preview.pick"), "muted", True)
        self.pv_name.setTextFormat(Qt.PlainText)
        self.pv_img = QLabel()
        self.pv_img.setAlignment(Qt.AlignCenter)
        self.pv_text = QPlainTextEdit()
        self.pv_text.setReadOnly(True)
        pl.addWidget(self.pv_name)
        pl.addWidget(self.pv_img, 1)
        pl.addWidget(self.pv_text, 1)
        self.pv_img.hide()
        self.pv_text.hide()
        pl.addStretch(0)
        split.addWidget(pv)
        split.setSizes([640, 300])
        v.addWidget(split, 1)

        bottom = QFrame()
        bottom.setObjectName("bottombar")
        b = QHBoxLayout(bottom)
        b.setContentsMargins(0, 10, 0, 12)
        b.addWidget(label(tr("extract.to")))
        self.dest = QLineEdit()
        b.addWidget(self.dest, 1)
        b.addWidget(button(tr("common.change"), "", self._pick_dest))
        self.skip_risky = QCheckBox(tr("extract.skip_risky"))
        b.addWidget(self.skip_risky)
        self.btn_sel = button(tr("extract.selected"), "", lambda: self._extract(True))
        self.btn_all = button(tr("extract.all"), "primary", lambda: self._extract(False))
        b.addWidget(self.btn_sel)
        b.addWidget(self.btn_all)
        v.addWidget(bottom)
        return w

    def _close_reader(self):
        if self.reader:
            try:
                self.reader.close()
            except Exception:
                pass
            self.reader = None

    def open_archive(self, path, show_safety: bool = False):
        self.app.open_reader(Path(path), self, lambda r: self.show_reader(r, show_safety))

    def show_reader(self, r: engine.Reader, show_safety: bool = False):
        self._close_reader()
        self.reader = r
        p = r.path
        self._remember(p)
        self.stack.setCurrentWidget(self.view)
        self.setWindowTitle(f"{p.name} · {tr('app.name')}")
        self.a_title.setText(p.name)
        files = [e for e in r.entries if not e.is_dir]
        fmt = {"libarchive": p.suffix.lstrip(".").upper(), "single": p.suffix.lstrip(".").upper()}.get(r.kind,
                                                                                                         r.kind.upper())
        lock = "  ·  " + tr("archive.encrypted") if r.needs_password else ""
        self.a_meta.setText(tr("archive.meta", fmt=fmt, n=len(files), size=human_size(r.archive_size),
                               full=human_size(r.total_size)) + lock)
        notes = []
        enc = r.name_encoding()
        if enc == "cp949":
            notes.append(tr("archive.fixed_cp949"))
        elif enc:
            notes.append(tr("archive.fixed_other", enc=enc.upper()))
        if r.nfd_fixed():
            notes.append(tr("archive.fixed_nfd", n=r.nfd_fixed()))
        self.a_names.setText("  ·  ".join(notes))
        self.a_names.setVisible(bool(notes))
        self.findings = safety.analyze(r.entries, r.archive_size, p.parent)
        lvl = safety.summary(self.findings)
        self.safety_box.setObjectName(f"safety_{lvl}")
        self.safety_box.style().unpolish(self.safety_box)
        self.safety_box.style().polish(self.safety_box)
        counts = {k: sum(1 for f in self.findings if f.level == k) for k in ("danger", "warn")}
        self.safety_text.setText(tr(f"safety.bar_{lvl}", d=counts["danger"], w=counts["warn"]))
        self.safety_more.setVisible(bool(self.findings))
        risky = safety.risky_names(self.findings)
        self.skip_risky.setVisible(bool(risky))
        self.skip_risky.setChecked(lvl == "danger")
        self.dest.setText(str(p.parent))
        self._fill_tree(r, risky)
        if show_safety:
            self._show_safety()

    def _fill_tree(self, r, risky):
        self.tree.clear()
        nodes: dict[str, QTreeWidgetItem] = {}
        junk_on = self.cfg.get("skip_junk", True)

        def node(path: str) -> QTreeWidgetItem | None:
            if not path:
                return None
            if path in nodes:
                return nodes[path]
            parent, _, name = path.rpartition("/")
            it = QTreeWidgetItem([name, "", "", ""])
            it.setData(0, Qt.UserRole, None)
            it.setIcon(0, icons.file_icon(name, True))
            pn = node(parent)
            (pn.addChild(it) if pn else self.tree.addTopLevelItem(it))
            nodes[path] = it
            return it
        danger_color = _color(theme.DANGER)
        muted = _color(theme.MUTED)
        for e in sorted(r.entries, key=lambda x: (x.name.count("/"), x.name)):
            if e.is_dir:
                node(e.name)
                continue
            parent, _, name = e.name.rpartition("/")
            mt = time.strftime("%Y-%m-%d %H:%M", time.localtime(e.mtime)) if e.mtime else ""
            it = QTreeWidgetItem([name, human_size(e.size), human_size(e.csize) if e.csize else "-", mt])
            it.setData(0, Qt.UserRole, e)
            it.setIcon(0, icons.file_icon(name))
            for c in (1, 2, 3):
                it.setTextAlignment(c, Qt.AlignRight | Qt.AlignVCenter)
            if e.name in risky:
                it.setForeground(0, danger_color)
                it.setToolTip(0, "; ".join(finding_text(f) for f in self.findings if f.name == e.name))
            elif junk_on and engine.names.is_junk(e.name):
                it.setForeground(0, muted)
                it.setToolTip(0, tr("archive.junk"))
            pn = node(parent)
            (pn.addChild(it) if pn else self.tree.addTopLevelItem(it))
        if self.tree.topLevelItemCount() <= 3:
            self.tree.expandToDepth(0)

    def _show_safety(self):
        if self.reader:
            SafetyDialog(self, self.reader.path, self.findings, ask=False).exec()

    def _selected_entries(self) -> list[engine.Entry]:
        out = []

        def walk(it):
            e = it.data(0, Qt.UserRole)
            if e is not None:
                out.append(e)
            for i in range(it.childCount()):
                walk(it.child(i))
        for it in self.tree.selectedItems():
            walk(it)
        seen = set()
        return [e for e in out if not (id(e) in seen or seen.add(id(e)))]

    def _pick_dest(self):
        d = QFileDialog.getExistingDirectory(self, tr("extract.to"), self.dest.text())
        if d:
            self.dest.setText(d)

    def _extract(self, selected: bool):
        if not self.reader:
            return
        only = self._selected_entries() if selected else None
        if selected and not only:
            QMessageBox.information(self, tr("app.name"), tr("extract.pick_first"))
            return
        exclude = safety.risky_names(self.findings) if self.skip_risky.isChecked() else set()
        dest = Path(self.dest.text().strip() or self.reader.path.parent)
        self.app.extract_flow(self.reader.path, dest, self.cfg.get("extract_mode", "smart"),
                              only_names={e.name for e in only} if only else None, exclude=exclude,
                              password=self.reader.password, parent=self, ask_safety=False)

    # ------------------------------------------------------------ 미리 보기·바로 열기
    def _preview(self):
        items = self.tree.selectedItems()
        e = items[0].data(0, Qt.UserRole) if len(items) == 1 else None
        self.pv_img.hide()
        self.pv_text.hide()
        if e is None or not self.reader:
            self.pv_name.setText(tr("preview.pick"))
            return
        self.pv_name.setText(f"{e.name}\n{human_size(e.size)}")
        if e.size > 8 << 20 or (e.encrypted and not self.reader.password):
            return
        try:
            data = self.reader.read_bytes(e, 8 << 20)
        except Exception:
            return
        ext = Path(e.name).suffix.lower()
        if ext in (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".ico"):
            pm = QPixmap()
            if pm.loadFromData(data):
                self.pv_img.setPixmap(pm.scaled(self.pv_img.width() or 280, 360, Qt.KeepAspectRatio,
                                                Qt.SmoothTransformation))
                self.pv_img.show()
            return
        head = data[:200_000]
        if b"\x00" in head[:4000]:
            return
        for enc in ("utf-8", "cp949"):
            try:
                txt = head.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        else:
            return
        self.pv_text.setPlainText(txt)
        self.pv_text.show()

    def _open_item(self, item, _col):
        e = item.data(0, Qt.UserRole)
        if e is None or not self.reader:
            return
        if e.name in safety.risky_names(self.findings) or Path(e.name).suffix.lower().lstrip(".") in safety.EXEC_EXT:
            QMessageBox.warning(self, tr("app.name"), tr("preview.no_exec"))
            return
        try:
            tmp = Path(tempfile.mkdtemp(prefix="zipsa-open-"))
            target = tmp.joinpath(*engine.names.safe_parts(e.name))
            self.reader.extract([(e, target)])
            os.startfile(str(target))       # noqa: S606 — 사용자가 고른 문서를 기본 앱으로 연다
        except Exception as ex:
            from .widgets import error_text
            QMessageBox.warning(self, tr("app.name"), error_text(ex))

    def closeEvent(self, e):
        self._close_reader()
        super().closeEvent(e)
        self.app.window_closed(self)

    def bring_to_front(self):
        self.show()
        self.setWindowState(self.windowState() & ~Qt.WindowMinimized | Qt.WindowActive)
        self.raise_()
        self.activateWindow()


def _color(hexstr):
    from PySide6.QtGui import QBrush, QColor
    return QBrush(QColor(hexstr))


QAction  # (가져오기 정리 방지 — QMenu.addAction이 QAction을 돌려준다)

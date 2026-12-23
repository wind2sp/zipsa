"""집사 창 — 처음 화면(압축하기·풀기 놓기 영역)과 압축 파일 화면(목록·미리보기·안심 검사·풀기)."""
from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import QPoint, QSize, Qt, QUrl
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
                               QListWidget, QListWidgetItem, QMainWindow, QSizePolicy, QMenu, QPlainTextEdit, QSplitter, QStackedWidget, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from .. import __version__, engine, i18n, safety, shell, store
from ..common import HOMEPAGE, REPO, human_size
from ..i18n import tr
from . import icons, theme
from .widgets import (AboutDialog, DropZone, ElideLabel, SafetyDialog, ZMenu, app_icon, button, error_text, field,
                      finding_text, folder_action, hline, label, long_path, notice, repolish, status_icon, vline)


def _indent(w, px: int) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setContentsMargins(px, 0, 0, 0)
    row.addWidget(w, 1)
    return row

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
        self.setWindowTitle(tr("app.window_title"))
        self.setWindowIcon(app_icon())
        self.resize(980, 760 if self.cfg.get("recent") else 640)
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
        bar.setFixedHeight(52)
        h = QHBoxLayout(bar)
        h.setContentsMargins(20, 0, 16, 0)
        h.setSpacing(0)
        h.addWidget(button(tr("top.compress"), "flat", self.pick_compress, icon="compress"))
        h.addSpacing(4)
        h.addWidget(button(tr("top.open"), "flat", self.pick_open, icon="folder"))
        h.addStretch(1)
        self.update_btn = button("", "badge", lambda: self.app.updates.ask(), icon="update", icon_px=14)
        self.update_btn.setVisible(False)
        h.addWidget(self.update_btn)
        h.addSpacing(8)
        more = button(tr("top.more"), "flat", icon="chevron-down", icon_px=12)
        more.setLayoutDirection(Qt.RightToLeft)
        more.setCheckable(True)

        def open_menu():
            m = self._menu()
            more.setChecked(True)
            pos = more.mapToGlobal(more.rect().bottomRight()) - QPoint(m.sizeHint().width(), -4)
            m.exec(pos)
            more.setChecked(False)
        more.clicked.connect(open_menu)
        h.addWidget(more)
        return bar

    def set_update(self, version: str, important: bool):
        self.update_btn.setText(tr("upd.menu_install", new=version))
        self.update_btn.setProperty("important", bool(important))
        self.update_btn.setIcon(icons.icon("update", theme.WARN if important else theme.ACCENT, 14))
        repolish(self.update_btn)
        self.update_btn.setVisible(True)

    def _menu(self) -> QMenu:
        m = ZMenu("", self)
        lang = m.sub(tr("menu.language"))
        g = QActionGroup(lang)
        for code, name in i18n.LANGS.items():
            a = lang.addAction(name)
            a.setCheckable(True)
            a.setChecked(i18n.current() == code)
            g.addAction(a)
            a.triggered.connect(lambda _c=False, c=code: self.app.set_language(c))
        m.addSeparator()
        ext = m.sub(tr("menu.extract_options"))
        for key, modes in (("extract_mode", ("smart", "folder", "here")), ("conflict", ("rename", "overwrite", "skip"))):
            g = QActionGroup(ext)
            for mode in modes:
                a = ext.addAction(tr(("extract_mode." if key == "extract_mode" else "conflict.") + mode))
                a.setCheckable(True)
                a.setChecked(self.cfg.get(key) == mode)
                g.addAction(a)
                a.triggered.connect(lambda _c=False, k=key, md=mode: self._set_cfg(k, md))
            ext.addSeparator()
        for key, text, default in (("open_after", "menu.open_after", True), ("skip_junk", "menu.skip_junk", True)):
            a = ext.addAction(tr(text))
            a.setCheckable(True)
            a.setChecked(self.cfg.get(key, default))
            a.triggered.connect(lambda c, k=key: self._set_cfg(k, c))
        m.addSeparator()
        if not store.IS_PACKAGED:                # Store판은 패키지가 탐색기 메뉴를 등록한다
            if shell.is_registered():
                m.addAction(tr("menu.shell_off"), self._shell_off)
            else:
                m.addAction(tr("menu.shell_on"), self._shell_on)
        m.addAction(tr("menu.default_apps"), shell.open_default_apps)
        m.addSeparator()
        if getattr(self.app.updates, "enabled", True):     # Store판은 Store가 업데이트한다
            pend = getattr(self.app.updates, "pending", None)
            if pend:
                a = m.addAction(icons.icon("update", theme.ACCENT, 16), tr("upd.menu_install", new=pend["version"]))
                a.triggered.connect(lambda: self.app.updates.ask())
            else:
                m.addAction(tr("menu.check_update"), lambda: self.app.updates.check(manual=True))
            a = m.addAction(tr("menu.auto_update"))
            a.setCheckable(True)
            a.setChecked(self.cfg.get("update_check", True))
            a.triggered.connect(lambda c: self._set_cfg("update_check", c))
            m.addSeparator()
        m.addAction(tr("menu.homepage"), lambda: QDesktopServices.openUrl(QUrl(HOMEPAGE)))
        m.addAction(tr("menu.github"), lambda: QDesktopServices.openUrl(QUrl(REPO)))
        m.addAction(tr("menu.about") + "\t" + __version__, self._about)
        return m

    def _set_cfg(self, k, v):
        self.cfg[k] = v
        self.cfg.save()

    def _shell_on(self):
        shell.register()
        notice(self, "success", tr("menu.shell_done"))

    def _shell_off(self):
        shell.unregister()

    def _about(self):
        AboutDialog(self, __version__, HOMEPAGE, REPO).exec()

    # ------------------------------------------------------------ 처음 화면
    def _home(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(32, 28, 32, 24)
        v.setSpacing(0)
        v.addWidget(label(tr("home.head"), "title"))
        v.addSpacing(8)
        v.addWidget(label(tr("home.sub"), "body2", True))
        v.addSpacing(20)
        row = QHBoxLayout()
        row.setSpacing(16)
        self.zone_c = DropZone("compress", tr("home.compress"), tr("home.compress_sub"), tr("home.compress_meta"),
                               tr("home.compress_pick"), lambda n: tr("home.compress_drop", n=n),
                               steps=(tr("home.compress_step1"), tr("home.compress_step2"), tr("home.compress_step3")))
        self.zone_x = DropZone("extract", tr("home.extract"), tr("home.extract_sub"), tr("home.extract_meta"),
                               tr("home.extract_pick"),
                               lambda n: tr("home.extract_drop_one") if n == 1 else tr("home.extract_drop_many", n=n),
                               tr("home.extract_drop_bad"), accepts=lambda ps: any(is_archive(x) for x in ps[:50]),
                               steps=(tr("home.extract_step1"), tr("home.extract_step2"), tr("home.extract_step3")))
        self.zone_c.dropped.connect(lambda p: self.app.compress_dialog(p, self))
        self.zone_c.clicked.connect(self.pick_compress)
        self.zone_x.dropped.connect(self._dropped_archives)
        self.zone_x.clicked.connect(self.pick_open)
        row.addWidget(self.zone_c, 1)
        row.addWidget(self.zone_x, 1)
        v.addLayout(row, 1)
        # 최근에 연 압축 파일 — 있을 때만(없으면 카드가 그 자리를 쓴다)
        self.recent_box = QWidget()
        rb = QVBoxLayout(self.recent_box)
        rb.setContentsMargins(0, 20, 0, 0)
        rb.setSpacing(8)
        rb.addWidget(label(tr("home.recent"), "h3"))
        self.recent = QListWidget()
        self.recent.setObjectName("recent")
        self.recent.setFrameShape(QFrame.NoFrame)
        self.recent.setCursor(Qt.PointingHandCursor)
        self.recent.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.recent.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.recent.itemActivated.connect(lambda it: self.open_archive(it.data(Qt.UserRole)))
        self.recent.itemClicked.connect(lambda it: self.open_archive(it.data(Qt.UserRole)))
        rb.addWidget(self.recent)
        self.recent_box.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        v.addWidget(self.recent_box)
        v.addSpacing(20)
        v.addWidget(hline())
        v.addSpacing(16)
        feats = QHBoxLayout()
        feats.setSpacing(0)
        items = (("feat.noads", "no-popup"), ("feat.formats", "file"), ("feat.unnest", "folder"),
                 ("feat.secure", "lock"), ("feat.send", "envelope"))
        for i, (k, ic) in enumerate(items):
            if i:
                feats.addWidget(vline())
            col = QWidget()
            g = QGridLayout(col)
            g.setContentsMargins(0 if i == 0 else 20, 0, 0 if i == len(items) - 1 else 20, 0)
            g.setHorizontalSpacing(8)
            g.setVerticalSpacing(4)
            g.addWidget(status_icon(ic, theme.INK2, 20), 0, 0, Qt.AlignVCenter)
            g.addWidget(label(tr(k), "h3", True), 0, 1, Qt.AlignVCenter)
            g.addWidget(label(tr(k + ".desc"), "caption", True), 1, 1)
            g.setColumnStretch(1, 1)
            g.setRowStretch(2, 1)
            feats.addWidget(col, 1)
        v.addLayout(feats)
        self._fill_recent()
        return w

    RECENT_MAX = 3

    def _fill_recent(self):
        items = [p for p in self.cfg.get("recent", []) if Path(p).is_file()][:self.RECENT_MAX]
        self.recent.clear()
        for p in items:
            pp = Path(p)
            try:
                when = time.strftime("%Y-%m-%d %H:%M", time.localtime(pp.stat().st_mtime))
            except OSError:
                when = ""
            it = QListWidgetItem()
            it.setToolTip(long_path(str(pp)))
            it.setData(Qt.UserRole, str(pp))
            it.setSizeHint(QSize(0, 36))
            row = QWidget()
            h = QHBoxLayout(row)
            h.setContentsMargins(12, 0, 12, 0)
            h.setSpacing(10)
            h.addWidget(status_icon("file", theme.INK2, 16))
            nm = QLabel(pp.name)
            nm.setTextFormat(Qt.PlainText)
            h.addWidget(nm)
            folder = ElideLabel(long_path(str(pp.parent)), "caption")
            h.addWidget(folder, 1)
            tm = label(when, "caption")
            h.addWidget(tm)
            for lb in row.findChildren(QLabel):
                lb.setAttribute(Qt.WA_TransparentForMouseEvents)
            self.recent.addItem(it)
            self.recent.setItemWidget(it, row)
        self.recent_box.setVisible(bool(items))
        for z in (self.zone_c, self.zone_x):           # 목록이 있어도 카드 내용이 눌리지 않게
            z.setMinimumHeight(300 if items else 260)
        if items:
            self.recent.setFixedHeight(len(items) * 36 + 2)

    def _remember(self, path: Path):
        rec = [str(path)] + [p for p in self.cfg.get("recent", []) if os.path.normcase(p) != os.path.normcase(str(path))]
        self.cfg["recent"] = rec[:12]
        self.cfg.save()

    def _dropped_archives(self, paths):
        arcs = [p for p in paths if is_archive(p)]
        if not arcs:
            notice(self, "info", tr("home.not_archive"))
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
        self.stack.setCurrentWidget(self.home)
        self.setWindowTitle(tr("app.window_title"))
        self._fill_recent()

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
        outer = QVBoxLayout(w)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        body = QWidget()
        v = QVBoxLayout(body)
        v.setContentsMargins(24, 16, 24, 16)
        v.setSpacing(0)
        head = QHBoxLayout()
        head.setSpacing(8)
        back = button("", "icon", self.show_home, icon="chevron-left")
        back.setToolTip(tr("nav.home") + "  (Alt+←)")
        head.addWidget(back, 0, Qt.AlignVCenter)
        self.a_title = ElideLabel("", "title")
        head.addWidget(self.a_title, 1)
        v.addLayout(head)
        v.addSpacing(2)
        self.a_meta = label("", "caption", True)
        v.addLayout(_indent(self.a_meta, 36))
        names = QWidget()
        nl = QHBoxLayout(names)
        nl.setContentsMargins(36, 4, 0, 0)
        nl.setSpacing(6)
        nl.addWidget(status_icon("check-circle", theme.ACCENT, 14), 0, Qt.AlignTop)
        self.a_names = label("", "caption", True)
        self.a_names.setStyleSheet(f"color:{theme.INK2};")
        nl.addWidget(self.a_names, 1)
        self.a_names_row = names
        v.addWidget(names)
        v.addSpacing(12)
        self.safety_box = QFrame()
        sb = QHBoxLayout(self.safety_box)
        sb.setContentsMargins(12, 0, 6, 0)
        sb.setSpacing(8)
        self.safety_icon = QLabel()
        self.safety_icon.setFixedSize(16, 16)
        sb.addWidget(self.safety_icon)
        self.safety_text = label("", "", False)
        self.safety_text.setTextFormat(Qt.RichText)
        sb.addWidget(self.safety_text, 1)
        self.safety_more = button(tr("safety.details"), "link", self._show_safety, icon="chevron-right", icon_px=12)
        self.safety_more.setLayoutDirection(Qt.RightToLeft)
        sb.addWidget(self.safety_more)
        v.addWidget(self.safety_box)
        v.addSpacing(12)

        split = QSplitter()
        split.setHandleWidth(16)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([tr("col.name"), tr("col.size"), tr("col.packed"), tr("col.modified")])
        self.tree.setSelectionMode(QTreeWidget.ExtendedSelection)
        self.tree.setUniformRowHeights(True)
        self.tree.setIconSize(QSize(16, 16))
        self.tree.setIndentation(20)
        self.tree.setAllColumnsShowFocus(True)
        hdr = self.tree.header()
        hdr.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        hdr.setMinimumSectionSize(80)
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        hdr.setStretchLastSection(False)
        for c in (1, 2, 3):
            hdr.setSectionResizeMode(c, QHeaderView.ResizeToContents)
            self.tree.headerItem().setTextAlignment(c, Qt.AlignRight | Qt.AlignVCenter)
        self.tree.itemSelectionChanged.connect(self._preview)
        self.tree.itemDoubleClicked.connect(self._open_item)
        split.addWidget(self.tree)
        pv = QWidget()
        pl = QVBoxLayout(pv)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.setSpacing(0)
        self.pv_name = ElideLabel("", "h3")
        self.pv_meta = label("", "caption")
        self.pv_headw = QWidget()
        phl = QVBoxLayout(self.pv_headw)
        phl.setContentsMargins(0, 0, 0, 8)
        phl.setSpacing(2)
        phl.addWidget(self.pv_name)
        phl.addWidget(self.pv_meta)
        pl.addWidget(self.pv_headw)
        self.pv_img = QLabel()
        self.pv_img.setObjectName("imagebox")
        self.pv_img.setAlignment(Qt.AlignCenter)
        self.pv_img.setMinimumHeight(120)
        self.pv_text = QPlainTextEdit()
        self.pv_text.setObjectName("preview")
        self.pv_text.setReadOnly(True)
        self.pv_empty = QWidget()
        self.pv_empty.setObjectName("emptybox")
        self.pv_empty.setAttribute(Qt.WA_StyledBackground)
        el = QVBoxLayout(self.pv_empty)
        el.setContentsMargins(24, 24, 24, 24)
        el.addStretch(1)
        el.addWidget(status_icon("file", theme.FAINT, 32), 0, Qt.AlignHCenter)
        el.addSpacing(8)
        self.pv_empty_text = label(tr("preview.pick"), "caption", True)
        self.pv_empty_text.setAlignment(Qt.AlignHCenter)
        el.addWidget(self.pv_empty_text)
        el.addStretch(1)
        pl.addWidget(self.pv_img, 1)
        pl.addWidget(self.pv_text, 1)
        pl.addWidget(self.pv_empty, 1)
        self.pv_img.hide()
        self.pv_text.hide()
        self.pv_headw.hide()
        split.addWidget(pv)
        split.setStretchFactor(0, 2)
        split.setStretchFactor(1, 1)
        split.setSizes([640, 320])
        v.addWidget(split, 1)
        outer.addWidget(body, 1)

        bottom = QFrame()
        bottom.setObjectName("bottombar")
        bottom.setFixedHeight(60)
        b = QHBoxLayout(bottom)
        b.setContentsMargins(24, 12, 24, 12)
        b.setSpacing(8)
        b.addWidget(label(tr("extract.to"), "body2"))
        self.dest = field()
        self.dest.setMinimumWidth(240)
        folder_action(self.dest, self._pick_dest, tr("common.change"))
        b.addWidget(self.dest, 1)
        b.addSpacing(8)
        self.skip_risky = QCheckBox(tr("extract.skip_risky"))
        b.addWidget(self.skip_risky)
        b.addSpacing(8)
        self.btn_sel = button(tr("extract.selected"), "", lambda: self._extract(True))
        self.btn_sel.setEnabled(False)
        self.tree.itemSelectionChanged.connect(lambda: self.btn_sel.setEnabled(bool(self.tree.selectedItems())))
        self.btn_all = button(tr("extract.all"), "primary", lambda: self._extract(False))
        self.btn_all.setDefault(True)
        b.addWidget(self.btn_sel)
        b.addWidget(self.btn_all)
        outer.addWidget(bottom)
        QShortcut(QKeySequence("Alt+Left"), w, self.show_home)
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
        self.stack.setCurrentWidget(self.view)
        self.setWindowTitle(f"{p.name} · {tr('app.brand')}")
        self._remember(p)
        self.a_title.setText(p.name)
        self._preview_state("empty")
        self.pv_headw.hide()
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
        self.a_names_row.setVisible(bool(notes))
        self.findings = safety.analyze(r.entries, r.archive_size, p.parent)
        lvl = safety.summary(self.findings)
        self.safety_box.setObjectName(f"safety_{lvl}")
        self.safety_box.setFixedHeight(24 if lvl == "ok" else 40)
        self.safety_box.setContentsMargins(0, 0, 0, 0)
        self.safety_box.layout().setContentsMargins(0 if lvl == "ok" else 12, 0, 6, 0)
        repolish(self.safety_box)
        counts = {k: sum(1 for f in self.findings if f.level == k) for k in ("danger", "warn")}
        ic, col = {"danger": ("danger", theme.DANGER), "warn": ("warning", theme.WARN)}.get(lvl, ("check-circle", theme.ACCENT))
        self.safety_icon.setPixmap(icons.pixmap(ic, col, 16))
        key = "safety.bar_danger_only" if lvl == "danger" and not counts["warn"] else f"safety.bar_{lvl}"   # '확인할 파일 0개' 안 보이게
        self.safety_text.setText(tr(key, d=f"<b>{counts['danger']}</b>", w=f"<b>{counts['warn']}</b>"))
        self.safety_text.setStyleSheet(f"color:{theme.INK2 if lvl == 'ok' else theme.INK};")
        self.safety_more.setProperty("tone", {"danger": "danger", "warn": "warn"}.get(lvl, ""))
        self.safety_more.setIcon(icons.icon("chevron-right", {"danger": theme.DANGER, "warn": theme.WARN}.get(lvl, theme.ACCENT), 12))
        repolish(self.safety_more)
        self.safety_more.setVisible(bool(self.findings))
        risky = safety.risky_names(self.findings)
        self.skip_risky.setVisible(bool(risky))
        self.skip_risky.setChecked(lvl == "danger")
        self.dest.setText(long_path(p.parent))
        self.dest.setCursorPosition(0)
        self.dest.setToolTip(self.dest.text())
        self.btn_sel.setEnabled(False)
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
            it.setIcon(0, icons.icon("folder", theme.INK2, 16))
            pn = node(parent)
            (pn.addChild(it) if pn else self.tree.addTopLevelItem(it))
            nodes[path] = it
            return it
        danger_color = _color(theme.DANGER)
        warn_color = _color(theme.WARN)
        muted = _color(theme.MUTED)
        ink2 = _color(theme.INK2)
        level_of = {}
        for f in self.findings:
            if f.level in ("danger", "warn") and level_of.get(f.name) != "danger":
                level_of[f.name] = f.level
        for e in sorted(r.entries, key=lambda x: (x.name.count("/"), x.name)):
            if e.is_dir:
                node(e.name)
                continue
            parent, _, name = e.name.rpartition("/")
            mt = time.strftime("%Y-%m-%d %H:%M", time.localtime(e.mtime)) if e.mtime else ""
            it = QTreeWidgetItem([name, human_size(e.size), human_size(e.csize) if e.csize else "-", mt])
            it.setData(0, Qt.UserRole, e)
            for c in (1, 2, 3):
                it.setTextAlignment(c, Qt.AlignRight | Qt.AlignVCenter)
                it.setForeground(c, ink2)
            it.setIcon(0, icons.icon("file", theme.MUTED, 16))
            if e.name in risky:
                lv = level_of.get(e.name, "danger")
                it.setForeground(0, danger_color if lv == "danger" else warn_color)
                it.setIcon(0, icons.icon("file-alert", theme.DANGER if lv == "danger" else theme.WARN, 16))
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
            self.dest.setText(long_path(d))
            self.dest.setCursorPosition(0)
            self.dest.setToolTip(self.dest.text())

    def _extract(self, selected: bool):
        if not self.reader:
            return
        only = self._selected_entries() if selected else None
        if selected and not only:
            notice(self, "info", tr("extract.pick_first"))
            return
        exclude = safety.risky_names(self.findings) if self.skip_risky.isChecked() else set()
        dest = Path(self.dest.text().strip() or self.reader.path.parent)
        self.app.extract_flow(self.reader.path, dest, self.cfg.get("extract_mode", "smart"),
                              only_names={e.name for e in only} if only else None, exclude=exclude,
                              password=self.reader.password, parent=self, ask_safety=False)

    # ------------------------------------------------------------ 미리 보기·바로 열기
    def _preview_state(self, mode: str, reason: str = ""):
        self.pv_img.setVisible(mode == "image")
        self.pv_text.setVisible(mode == "text")
        self.pv_empty.setVisible(mode == "empty")
        if mode == "empty":
            self.pv_empty_text.setText(reason or tr("preview.pick"))

    def _preview(self):
        items = self.tree.selectedItems()
        e = items[0].data(0, Qt.UserRole) if len(items) == 1 else None
        if e is None or not self.reader:
            self.pv_headw.hide()
            self._preview_state("empty")
            return
        self.pv_headw.show()
        self.pv_name.setText(e.name.rpartition("/")[2])
        self.pv_name.setToolTip(e.name)
        self.pv_meta.setText(human_size(e.size))
        if e.encrypted and not self.reader.password:
            self._preview_state("empty", tr("preview.locked"))
            return
        if e.size > 8 << 20:
            self._preview_state("empty", tr("preview.too_big"))
            return
        try:
            data = self.reader.read_bytes(e, 8 << 20)
        except Exception:
            self._preview_state("empty", tr("preview.none"))
            return
        ext = Path(e.name).suffix.lower()
        if ext in (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".ico"):
            pm = QPixmap()
            if pm.loadFromData(data):
                box = self.pv_img.size()
                bw, bh = max(box.width() - 16, 120), max(box.height() - 16, 120)
                if pm.width() > bw or pm.height() > bh:
                    pm = pm.scaled(bw, bh, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                self.pv_img.setPixmap(pm)
                self._preview_state("image")
                return
            self._preview_state("empty", tr("preview.none"))
            return
        head = data[:200_000]
        if b"\x00" in head[:4000]:
            self._preview_state("empty", tr("preview.none"))
            return
        for enc in ("utf-8", "cp949"):
            try:
                txt = head.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        else:
            self._preview_state("empty", tr("preview.none"))
            return
        self.pv_text.setPlainText(txt)
        self._preview_state("text")

    def _open_item(self, item, _col):
        e = item.data(0, Qt.UserRole)
        if e is None or not self.reader:
            return
        if e.name in safety.risky_names(self.findings) or Path(e.name).suffix.lower().lstrip(".") in safety.EXEC_EXT:
            notice(self, "warning", tr("preview.no_exec"))
            return
        try:
            tmp = Path(tempfile.mkdtemp(prefix="zipsa-open-"))
            target = tmp.joinpath(*engine.names.safe_parts(e.name))
            self.reader.extract([(e, target)])
            os.startfile(str(target))       # noqa: S606 — 사용자가 고른 문서를 기본 앱으로 연다
        except Exception as ex:
            notice(self, "error", error_text(ex))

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

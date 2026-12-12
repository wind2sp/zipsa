"""선 아이콘(직접 그림)과 파일 종류 아이콘(Windows 시스템 아이콘).

- 선 아이콘: 24 기준 좌표, 선 굵기 1.75, 끝 둥글게. 색은 한 가지(보통 INK2, 강조할 때만 ACCENT).
- 파일 아이콘: 확장자마다 Windows 탐색기와 같은 작은 아이콘(SHGetFileInfo, 파일이 없어도 됨). 확장자별로 한 번만 만든다.
"""
from __future__ import annotations

import sys

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap

from . import theme


def _pen(color: str, scale: float) -> QPen:
    p = QPen(QColor(color))
    p.setWidthF(1.75 * scale)
    p.setCapStyle(Qt.RoundCap)
    p.setJoinStyle(Qt.RoundJoin)
    return p


def _box(p: QPainter, s: float):
    """열린 상자(아래 반쪽): 압축 파일."""
    path = QPainterPath()
    path.moveTo(4 * s, 11 * s)
    path.lineTo(4 * s, 19 * s)
    path.quadTo(4 * s, 20 * s, 5 * s, 20 * s)
    path.lineTo(19 * s, 20 * s)
    path.quadTo(20 * s, 20 * s, 20 * s, 19 * s)
    path.lineTo(20 * s, 11 * s)
    p.drawPath(path)
    p.drawLine(QPointF(9 * s, 14 * s), QPointF(15 * s, 14 * s))


def paint(name: str, size: int, color: str = theme.INK2, dpr: float = 2.0) -> QPixmap:
    px = QPixmap(int(size * dpr), int(size * dpr))
    px.fill(Qt.transparent)
    px.setDevicePixelRatio(dpr)
    p = QPainter(px)
    p.setRenderHint(QPainter.Antialiasing)
    s = size / 24
    p.setPen(_pen(color, s))
    p.setBrush(Qt.NoBrush)
    if name == "compress":                       # 상자로 들어가는 화살표
        _box(p, s)
        p.drawLine(QPointF(12 * s, 3 * s), QPointF(12 * s, 11 * s))
        p.drawPolyline([QPointF(8.5 * s, 7.5 * s), QPointF(12 * s, 11 * s), QPointF(15.5 * s, 7.5 * s)])
    elif name == "extract":                      # 상자에서 나오는 화살표
        _box(p, s)
        p.drawLine(QPointF(12 * s, 3 * s), QPointF(12 * s, 11 * s))
        p.drawPolyline([QPointF(8.5 * s, 6.5 * s), QPointF(12 * s, 3 * s), QPointF(15.5 * s, 6.5 * s)])
    elif name == "chev":                         # 아래 꺾쇠
        p.drawPolyline([QPointF(7 * s, 10 * s), QPointF(12 * s, 15 * s), QPointF(17 * s, 10 * s)])
    elif name == "more":                         # 점 세 개(가로)
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        for x in (6, 12, 18):
            p.drawEllipse(QPointF(x * s, 12 * s), 1.6 * s, 1.6 * s)
    elif name == "shield":
        path = QPainterPath()
        path.moveTo(12 * s, 3 * s)
        path.lineTo(19 * s, 6 * s)
        path.lineTo(19 * s, 11 * s)
        path.quadTo(19 * s, 17 * s, 12 * s, 21 * s)
        path.quadTo(5 * s, 17 * s, 5 * s, 11 * s)
        path.lineTo(5 * s, 6 * s)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "clock":
        p.drawEllipse(QRectF(4 * s, 4 * s, 16 * s, 16 * s))
        p.drawPolyline([QPointF(12 * s, 8 * s), QPointF(12 * s, 12 * s), QPointF(15 * s, 14 * s)])
    p.end()
    return px


def icon(name: str, size: int = 18, color: str = theme.INK2) -> QIcon:
    return QIcon(paint(name, size, color))


# ------------------------------------------------------------------ 파일 종류 아이콘
_cache: dict[str, QIcon] = {}


def file_icon(name: str, is_dir: bool = False) -> QIcon:
    ext = "<dir>" if is_dir else ("." + name.rsplit(".", 1)[-1].lower() if "." in name.rsplit("/", 1)[-1] else "")
    if ext in _cache:
        return _cache[ext]
    ic = _system_icon(ext, is_dir) if sys.platform == "win32" else QIcon()
    if ic.isNull():
        from PySide6.QtWidgets import QFileIconProvider
        prov = QFileIconProvider()
        ic = prov.icon(QFileIconProvider.Folder if is_dir else QFileIconProvider.File)
    _cache[ext] = ic
    return ic


def _system_icon(ext: str, is_dir: bool) -> QIcon:
    try:
        import ctypes
        from ctypes import wintypes as w

        class SHFILEINFOW(ctypes.Structure):
            _fields_ = [("hIcon", w.HICON), ("iIcon", ctypes.c_int), ("dwAttributes", w.DWORD),
                        ("szDisplayName", w.WCHAR * 260), ("szTypeName", w.WCHAR * 80)]
        SHGFI_ICON, SHGFI_SMALLICON, SHGFI_USEFILEATTRIBUTES = 0x100, 0x1, 0x10
        info = SHFILEINFOW()
        attrs = 0x10 if is_dir else 0x80                     # FILE_ATTRIBUTE_DIRECTORY / NORMAL
        target = "folder" if is_dir else ("file" + ext)
        shell32 = ctypes.windll.shell32
        shell32.SHGetFileInfoW.argtypes = [w.LPCWSTR, w.DWORD, ctypes.POINTER(SHFILEINFOW), w.UINT, w.UINT]
        shell32.SHGetFileInfoW.restype = ctypes.c_size_t
        out = QIcon()
        for flag in (SHGFI_SMALLICON, 0):                    # 16px과 32px(고해상도 화면용)
            if not shell32.SHGetFileInfoW(target, attrs, ctypes.byref(info), ctypes.sizeof(info),
                                          SHGFI_ICON | SHGFI_USEFILEATTRIBUTES | flag):
                continue
            if info.hIcon:
                img = QImage.fromHICON(info.hIcon)
                ctypes.windll.user32.DestroyIcon(info.hIcon)
                if not img.isNull():
                    out.addPixmap(QPixmap.fromImage(img))
        return out
    except Exception:
        return QIcon()


def wordmark_pixmap(size: int = 22) -> QPixmap:
    """창 안 이름 옆에 쓰는 앱 아이콘(64px 그림을 고해상도로 줄여 씀)."""
    from ..common import resource
    pm = QPixmap(str(resource("assets", "app_small.png")))
    if pm.isNull():
        return QPixmap()
    dpr = 2.0
    pm = pm.scaled(QSize(int(size * dpr), int(size * dpr)), Qt.KeepAspectRatio, Qt.SmoothTransformation)
    pm.setDevicePixelRatio(dpr)
    return pm

"""집사 화면 아이콘 — QPainter 선 그림 (QtSvg를 빌드에서 빼므로 SVG를 쓰지 않는다).

모든 아이콘은 24칸 격자 위의 선·점으로 정의하고, 그릴 크기에 맞춰 늘린다.
선 굵기는 '화면에서의 px'로 정한다(작게 그려도 선이 너무 가늘어지지 않게): 12~20px → 1.5, 24 → 1.75, 32 이상 → 2.
쓰는 곳: icon()으로 QIcon, pixmap()으로 QPixmap, paint()로 직접 그리기, png_url()로 QSS 이미지(체크·화살표).
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap

from . import theme


def _poly(*pts) -> QPainterPath:
    path = QPainterPath(QPointF(*pts[0]))
    for pt in pts[1:]:
        path.lineTo(QPointF(*pt))
    return path


def _closed(*pts) -> QPainterPath:
    path = _poly(*pts)
    path.closeSubpath()
    return path


def _rect(x, y, w, h, r=0.0) -> QPainterPath:
    path = QPainterPath()
    if r:
        path.addRoundedRect(QRectF(x, y, w, h), r, r)
    else:
        path.addRect(QRectF(x, y, w, h))
    return path


def _circle(cx, cy, r) -> QPainterPath:
    path = QPainterPath()
    path.addEllipse(QPointF(cx, cy), r, r)
    return path


def _line(x1, y1, x2, y2) -> QPainterPath:
    return _poly((x1, y1), (x2, y2))


# 각 아이콘: (선으로 그릴 경로들, 채울 점들)
def _box(arrow_in: bool, lift: float = 0.0):
    strokes = [_rect(3.5, 11, 17, 3), _rect(5, 14, 14, 7), _line(12, 16, 12, 16.6), _line(12, 18.4, 12, 19)]
    if arrow_in:
        strokes += [_line(12, 2.5 + lift, 12, 9 + lift), _poly((9, 6 + lift), (12, 9 + lift), (15, 6 + lift))]
    else:
        strokes += [_line(12, 9 - lift, 12, 2.5 - lift), _poly((9, 5.5 - lift), (12, 2.5 - lift), (15, 5.5 - lift))]
    return strokes, []


def _file():
    return [_closed((6, 3), (14, 3), (19, 8), (19, 21), (6, 21)), _poly((14, 3), (14, 8), (19, 8))]


def _shield():
    path = QPainterPath(QPointF(12, 3))
    path.lineTo(19.5, 6)
    path.lineTo(19.5, 11.5)
    path.cubicTo(19.5, 16, 16, 19.5, 12, 21)
    path.cubicTo(8, 19.5, 4.5, 16, 4.5, 11.5)
    path.lineTo(4.5, 6)
    path.closeSubpath()
    return path


def _eye():
    path = QPainterPath(QPointF(2.5, 12))
    path.quadTo(12, 3.5, 21.5, 12)
    path.quadTo(12, 20.5, 2.5, 12)
    return [path, _circle(12, 12, 3)]


def _lock():
    shackle = QPainterPath(QPointF(8, 10.5))
    shackle.lineTo(8, 7.5)
    shackle.arcTo(QRectF(8, 3.5, 8, 8), 180, -180)
    shackle.lineTo(16, 10.5)
    return [_rect(5, 10.5, 14, 10, 2), shackle, _line(12, 14.5, 12, 16.5)]


def _shape(name: str, lift: float = 0.0):
    """(strokes, dots) — dots = (cx, cy, r) 채운 점."""
    if name == "chevron-down":
        return [_poly((7, 9.5), (12, 14.5), (17, 9.5))], []
    if name == "chevron-up":
        return [_poly((7, 14.5), (12, 9.5), (17, 14.5))], []
    if name == "chevron-right":
        return [_poly((9.5, 7), (14.5, 12), (9.5, 17))], []
    if name == "chevron-left":
        return [_poly((14.5, 7), (9.5, 12), (14.5, 17))], []
    if name == "check":
        return [_poly((5, 12.5), (10, 17.5), (19, 7))], []
    if name == "dot":
        return [], [(12, 12, 6)]
    if name == "compress":
        return _box(True, lift)
    if name == "extract":
        return _box(False, lift)
    if name == "folder":
        return [_closed((3, 6.5), (9.5, 6.5), (11.5, 9), (21, 9), (21, 19), (3, 19))], []
    if name == "file":
        return _file(), []
    if name == "file-alert":
        return _file() + [_line(12.5, 11, 12.5, 15)], [(12.5, 17.75, 1.1)]
    if name == "info":
        return [_circle(12, 12, 9), _line(12, 11, 12, 16.5)], [(12, 7.75, 1.1)]
    if name == "check-circle":
        return [_circle(12, 12, 9), _poly((8, 12.5), (11, 15.5), (16.5, 9.5))], []
    if name == "warning":
        return [_closed((12, 3.5), (21.5, 20), (2.5, 20)), _line(12, 9.5, 12, 14)], [(12, 17, 1.1)]
    if name == "danger":
        octa = _closed((8.3, 3), (15.7, 3), (21, 8.3), (21, 15.7), (15.7, 21), (8.3, 21), (3, 15.7), (3, 8.3))
        return [octa, _line(12, 7.5, 12, 13)], [(12, 16.25, 1.1)]
    if name == "lock":
        return _lock(), []
    if name == "eye":
        return _eye(), []
    if name == "eye-off":
        return _eye() + [_line(4, 4, 20, 20)], []
    if name == "update":
        return [_line(12, 3.5, 12, 14.5), _poly((7.5, 10), (12, 14.5), (16.5, 10)), _line(5, 20, 19, 20)], []
    if name == "no-popup":
        return [_rect(3, 4.5, 18, 15, 2), _line(3, 8.5, 21, 8.5), _line(9.5, 11.5, 14.5, 16.5),
                _line(14.5, 11.5, 9.5, 16.5)], []
    if name == "glyph":
        return [_rect(3.5, 3.5, 17, 17, 3)], []
    if name == "shield-check":
        return [_shield(), _poly((8.75, 12), (11, 14.25), (15.5, 9.75))], []
    if name == "envelope":
        return [_rect(3, 5.5, 18, 13, 2), _poly((3.5, 6.5), (12, 13), (20.5, 6.5))], []
    raise KeyError(name)


NAMES = ("chevron-down", "chevron-up", "chevron-right", "chevron-left", "check", "dot", "compress", "extract",
         "folder", "file", "file-alert", "info", "check-circle", "warning", "danger", "lock", "eye", "eye-off",
         "update", "no-popup", "glyph", "shield-check", "envelope")


def _glyph_char() -> str:
    from ..i18n import current
    return {"ko": "가", "ja": "あ", "zh": "文"}.get(current(), "Aa")


def default_stroke(px: float) -> float:
    return 1.5 if px <= 20 else (1.75 if px < 32 else 2.0)


def paint(p: QPainter, name: str, rect: QRectF, color: str, stroke_px: float | None = None, lift: float = 0.0):
    """rect 안(정사각형으로 맞춤)에 아이콘을 그린다. lift: compress/extract 화살표를 격자 단위로 움직임."""
    side = min(rect.width(), rect.height())
    stroke_px = stroke_px or default_stroke(side)
    k = side / 24.0
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(rect.x() + (rect.width() - side) / 2, rect.y() + (rect.height() - side) / 2)
    p.scale(k, k)
    pen = QPen(QColor(color), stroke_px / k)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    strokes, dots = _shape(name, lift)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    for s in strokes:
        p.drawPath(s)
    if dots:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        for cx, cy, r in dots:
            p.drawEllipse(QPointF(cx, cy), r, r)
    if name == "glyph":
        f = QFont()
        f.setFamilies(list(theme.FONT_FAMILIES))
        f.setBold(True)
        f.setPixelSize(10)
        p.setFont(f)
        p.setPen(QColor(color))
        p.drawText(QRectF(3.5, 3.5, 17, 17), Qt.AlignCenter, _glyph_char())
    p.restore()


@lru_cache(maxsize=512)
def pixmap(name: str, color: str, px: int = 16, dpr: float = 2.0, stroke_px: float | None = None) -> QPixmap:
    pm = QPixmap(int(px * dpr), int(px * dpr))
    pm.fill(Qt.transparent)
    pm.setDevicePixelRatio(dpr)
    p = QPainter(pm)
    paint(p, name, QRectF(0, 0, px, px), color, stroke_px)
    p.end()
    return pm


@lru_cache(maxsize=256)
def icon(name: str, color: str = theme.INK2, px: int = 16) -> QIcon:
    ic = QIcon()
    for dpr in (1.0, 2.0):
        ic.addPixmap(pixmap(name, color, px, dpr), QIcon.Normal)
        ic.addPixmap(pixmap(name, theme.FAINT, px, dpr), QIcon.Disabled)
    return ic


def _ui_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    d = Path(base) / "Zipsa" / "ui"
    d.mkdir(parents=True, exist_ok=True)
    return d


def png_url(name: str, color: str, px: int, stroke_px: float | None = None) -> str:
    """QSS url()에 쓸 PNG 경로 (1배·2배, 한 번만 만든다)."""
    tag = f"{name}-{color.lstrip('#').lower()}-{px}" + (f"-s{stroke_px:g}" if stroke_px else "")
    d = _ui_dir()
    one, two = d / f"{tag}.png", d / f"{tag}@2x.png"
    if not (one.exists() and two.exists()):
        pixmap(name, color, px, 1.0, stroke_px).save(str(one))
        pixmap(name, color, px, 2.0, stroke_px).save(str(two))
    return one.as_posix()


def dot_icon(color: str, px: int = 16) -> QPixmap:
    """작은 네모 점(업데이트 노트 글머리표)."""
    pm = QPixmap(px * 2, px * 2)
    pm.fill(Qt.transparent)
    pm.setDevicePixelRatio(2)
    p = QPainter(pm)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawRect(QRectF(px / 2 - 2, px / 2 - 2, 4, 4))
    p.end()
    return pm


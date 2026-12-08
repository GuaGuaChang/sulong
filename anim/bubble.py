# -*- coding: utf-8 -*-
"""对话气泡:白底粉边圆角矩形 + 小尾巴,锚定在锚点上方;
带 bounds 约束时自动翻转/收拢(P0-3):窗口上缘放不下翻到锚点下方、
左右缘自动收进窗口,任何停靠位置气泡完整可见。
"""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetricsF, QPainter,
                           QPainterPath, QPen)

_TEXT_COLOR = QColor(92, 66, 82)
_EDGE_COLOR = QColor(233, 106, 139)
_FILL_COLOR = QColor(255, 255, 255, 242)


def _wrap_lines(p: QPainter, text: str, max_width: float):
    f = QFont("Microsoft YaHei", 10)
    f.setWeight(QFont.Weight.Medium)
    fm = QFontMetricsF(f)
    lines, cur = [], ""
    for ch in text:
        if fm.horizontalAdvance(cur + ch) > max_width - 28 and cur:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    lines.append(cur)
    return f, fm, lines


def bubble_rect(p: QPainter, anchor: QPointF, text: str,
                max_width: float = 300.0,
                bounds: QRectF = None) -> QRectF:
    """计算气泡所在矩形(不绘制)。anchor为气泡尾巴指向的点。
    bounds=窗口矩形时:上方放不下自动翻到锚点下方,水平收进窗口。"""
    f, fm, lines = _wrap_lines(p, text, max_width)
    tw = max(fm.horizontalAdvance(s) for s in lines)
    th = fm.height() * len(lines)
    w, h = tw + 26, th + 16
    x = anchor.x() - w * 0.42
    y = anchor.y() - h - 16
    if bounds is not None:
        if y < bounds.top() + 2:               # 上方放不下 -> 翻到下方
            y = anchor.y() + 16
        x = max(bounds.left() + 2, min(x, bounds.right() - w - 2))
    return QRectF(x, y, w, h)


def draw_bubble(p: QPainter, anchor: QPointF, text: str,
                alpha: float = 1.0, max_width: float = 300.0,
                bounds: QRectF = None) -> QRectF:
    """在anchor上方绘制气泡(放不下翻到下方),返回气泡矩形。"""
    rect = bubble_rect(p, anchor, text, max_width, bounds)
    below = rect.top() > anchor.y()            # 气泡已翻到锚点下方
    p.save()
    p.setOpacity(alpha)

    path = QPainterPath()
    path.addRoundedRect(rect, 10, 10)
    # 尾巴(指向anchor的小三角;气泡在下方时从顶边向下指)
    tail = QPainterPath()
    if below:
        tail.moveTo(anchor.x() - 7, rect.top())
        tail.lineTo(anchor.x(), anchor.y() + 3)
        tail.lineTo(anchor.x() + 7, rect.top())
    else:
        tail.moveTo(anchor.x() - 7, rect.bottom())
        tail.lineTo(anchor.x(), anchor.y() - 3)
        tail.lineTo(anchor.x() + 7, rect.bottom())
    tail.closeSubpath()

    p.setPen(QPen(_EDGE_COLOR, 1.6))
    p.setBrush(QBrush(_FILL_COLOR))
    p.drawPath(path.united(tail.simplified()))

    f, fm, lines = _wrap_lines(p, text, max_width)
    p.setFont(f)
    p.setPen(QPen(_TEXT_COLOR))
    y = rect.top() + 8
    for s in lines:
        p.drawText(QPointF(rect.left() + 13, y + fm.ascent()), s)
        y += fm.height()
    p.restore()
    return rect

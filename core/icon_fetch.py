# -*- coding: utf-8 -*-
"""抓取被吃文件的真实系统图标,并采样图标主色(给咀嚼碎屑用)"""
import random

from PySide6.QtCore import QFileInfo, QSize
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QFileIconProvider, QStyle

from PySide6.QtWidgets import QApplication

_provider = None
_app_style = None


def _ensure_provider():
    global _provider, _app_style
    if _provider is None:
        _provider = QFileIconProvider()
        _app_style = QApplication.style()
    return _provider


def file_icon(path: str, px: int = 44) -> QPixmap:
    """文件/文件夹的系统图标;抓不到时退回通用文档图标"""
    prov = _ensure_provider()
    icon = prov.icon(QFileInfo(path))
    pm = icon.pixmap(QSize(px, px))
    if pm.isNull():
        icon = _app_style.standardIcon(QStyle.StandardPixmap.SP_FileIcon)
        pm = icon.pixmap(QSize(px, px))
    return pm


def icon_colors(pm: QPixmap, n: int = 4) -> list:
    """随机采样图标中的几个像素色,咀嚼碎屑看起来像"啃图标"啃下来的"""
    img = pm.toImage()
    if img.isNull():
        return []
    colors = []
    w, h = img.width(), img.height()
    for _ in range(n * 6):
        if len(colors) >= n:
            break
        x, y = random.randrange(w), random.randrange(h)
        c = img.pixelColor(x, y)
        if c.alpha() > 200 and max(c.red(), c.green(), c.blue()) > 60:
            colors.append((c.red(), c.green(), c.blue()))
    return colors

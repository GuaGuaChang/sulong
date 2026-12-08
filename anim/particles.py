# -*- coding: utf-8 -*-
"""粒子系统:咀嚼碎屑 / 嗝的粉色雾气 / 小星星 / 爱心 / 闪光"""
import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QPainter, QPainterPath, QPen,
                           QPolygonF, QRadialGradient)

# 调色板(素龙系粉)
PINK = (246, 197, 206)
PINK_DEEP = (233, 106, 139)
CREAM = (255, 235, 210)
STAR_GOLD = (255, 205, 120)


def _star_polygon(cx: float, cy: float, r: float, points: int = 5) -> QPolygonF:
    pts = QPolygonF()
    for i in range(points * 2):
        ang = -math.pi / 2 + i * math.pi / points
        rad = r if i % 2 == 0 else r * 0.45
        pts.append(QPointF(cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    return pts


def _heart_path(cx: float, cy: float, r: float) -> QPainterPath:
    p = QPainterPath()
    p.moveTo(cx, cy + r)
    p.cubicTo(cx - 1.5 * r, cy - 0.3 * r, cx - 0.7 * r, cy - 1.2 * r, cx, cy - 0.35 * r)
    p.cubicTo(cx + 0.7 * r, cy - 1.2 * r, cx + 1.5 * r, cy - 0.3 * r, cx, cy + r)
    return p


class Particle:
    """kind: dot / crumb / star / heart / mist / plus"""
    __slots__ = ("x", "y", "vx", "vy", "age", "life", "size", "color",
                 "kind", "rot", "vrot", "grow")

    def __init__(self, x, y, vx, vy, life, size, color, kind, rot=0.0,
                 vrot=0.0, grow=0.0):
        self.x, self.y, self.vx, self.vy = x, y, vx, vy
        self.age, self.life = 0.0, life
        self.size, self.color, self.kind = size, color, kind
        self.rot, self.vrot, self.grow = rot, vrot, grow


class Particles:
    def __init__(self, scale: float = 1.0):
        self.items: list[Particle] = []
        self.scale = scale      # 随宠物尺寸缩放粒子大小(P0-4)

    # ---------- 生成 ----------
    def crumbs(self, pos: QPointF, colors: list, n=3):
        """咀嚼碎屑,取被吃图标采样色,像把文件"啃"下来一小口"""
        s = self.scale
        for _ in range(n):
            c = random.choice(colors) if colors else PINK_DEEP
            self.items.append(Particle(
                pos.x() + random.uniform(-4, 4), pos.y() + random.uniform(2, 8),
                random.uniform(-45, 45), random.uniform(20, 90),
                random.uniform(0.35, 0.6), random.uniform(2.0, 4.0) * s,
                c, "crumb", rot=random.uniform(0, 360), vrot=random.uniform(-400, 400)))

    def flight_trail(self, pos: QPointF):
        """文件飞行轨迹的粉色小光点"""
        self.items.append(Particle(
            pos.x() + random.uniform(-3, 3), pos.y() + random.uniform(-3, 3),
            random.uniform(-12, 12), random.uniform(-18, -4),
            0.28, random.uniform(1.6, 3.0) * self.scale, (*PINK_DEEP,), "dot"))

    def burp_mist(self, pos: QPointF, scale=1.0):
        """打嗝的粉色雾气团(从嘴部向上冒)"""
        s = self.scale * scale
        for i in range(5):
            ang = random.uniform(-0.6, 0.6)
            self.items.append(Particle(
                pos.x() + (i - 2) * 5 * s, pos.y() - 6,
                18 * s * math.sin(ang) + random.uniform(-8, 8),
                -(random.uniform(42, 72) * s),
                random.uniform(0.7, 1.0), random.uniform(11, 20) * s,
                (*PINK,), "mist", grow=random.uniform(18, 34) * s))

    def stars(self, pos: QPointF, n=2, scale=1.0):
        s = self.scale * scale
        for _ in range(n):
            self.items.append(Particle(
                pos.x() + random.uniform(-28, 28) * s, pos.y() + random.uniform(-12, 8),
                random.uniform(-16, 16), -random.uniform(28, 52),
                random.uniform(0.9, 1.2), random.uniform(6.5, 11) * s,
                (*STAR_GOLD,), "star", rot=random.uniform(0, 360), vrot=random.uniform(-90, 90)))

    def hearts(self, pos: QPointF, n=1):
        s = self.scale
        for _ in range(n):
            self.items.append(Particle(
                pos.x() + random.uniform(-16, 16) * s, pos.y() + random.uniform(-8, 8) * s,
                random.uniform(-16, 16), -random.uniform(26, 46),
                random.uniform(1.0, 1.6), random.uniform(9, 14) * s,
                (238, 116, 158), "heart"))

    def hover_sparkle(self, pos: QPointF):
        self.items.append(Particle(
            pos.x() + random.uniform(-22, 22) * self.scale,
            pos.y() + random.uniform(-18, 6) * self.scale,
            0, -random.uniform(6, 16), 0.5, random.uniform(2.5, 4.5) * self.scale,
            (*STAR_GOLD,), "plus", rot=45))

    # ---------- 更新 ----------
    def update(self, dt: float):
        alive = []
        for p in self.items:
            p.age += dt
            if p.age >= p.life:
                continue
            gravity = 0.0
            if p.kind == "crumb":
                gravity = 420.0
            elif p.kind == "star":
                gravity = -6.0
            elif p.kind == "heart":
                gravity = -10.0
            p.vy += gravity * dt
            p.x += p.vx * dt
            p.y += p.vy * dt
            p.rot += p.vrot * dt
            p.size += p.grow * dt
            alive.append(p)
        self.items = alive

    # ---------- 绘制 ----------
    def draw(self, p: QPainter):
        for pt in self.items:
            k = pt.age / pt.life
            alpha = int(255 * (1.0 - k * k))
            c = QColor(*pt.color, alpha)
            if pt.kind == "dot":
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QBrush(c))
                p.drawEllipse(QPointF(pt.x, pt.y), pt.size, pt.size)
            elif pt.kind == "crumb":
                p.save()
                p.translate(pt.x, pt.y)
                p.rotate(pt.rot)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QBrush(c))
                s = pt.size
                p.drawRect(QRectF(-s / 2, -s / 2, s, s))
                p.restore()
            elif pt.kind == "star":
                p.save()
                p.translate(pt.x, pt.y)
                p.rotate(pt.rot)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QBrush(c))
                p.drawPolygon(_star_polygon(0, 0, pt.size))
                p.restore()
            elif pt.kind == "heart":
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QBrush(c))
                p.drawPath(_heart_path(pt.x, pt.y, pt.size))
            elif pt.kind == "mist":
                g = QRadialGradient(pt.x, pt.y, max(pt.size, 1.0))
                g.setColorAt(0.0, c)
                g.setColorAt(1.0, QColor(pt.color[0], pt.color[1], pt.color[2], 0))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QBrush(g))
                p.drawEllipse(QPointF(pt.x, pt.y), pt.size, pt.size)
            elif pt.kind == "plus":
                p.save()
                p.translate(pt.x, pt.y)
                p.rotate(pt.rot)
                p.setPen(QPen(c, max(1.4, pt.size / 3)))
                s = pt.size
                p.drawLine(QPointF(-s, 0), QPointF(s, 0))
                p.drawLine(QPointF(0, -s), QPointF(0, s))
                p.restore()



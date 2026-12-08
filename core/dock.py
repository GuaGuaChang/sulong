# -*- coding: utf-8 -*-
"""边缘吸附状态机(ENG-1 从 pet_window 拆出,纯重构行为不变):
free=自由摆放 shown=贴边可见 peek=滑入边缘只露一条。
拖到屏幕左/右/上边缘自动贴齐;鼠标离开片刻滑入隐藏;贴近该边缘滑出;
拖着文件碰到露出窄条立即滑出迎接(bottom 不吸附,避免压任务栏)。

几何尺寸从窗口实例属性读取(win.box_w/margin_x/...),为 P0-4 尺寸缩放铺路。
"""
import sys

from PySide6.QtCore import (QAbstractAnimation, QEasingCurve,
                            QPropertyAnimation, QPoint, QRect, QPointF)

from core.performance import PHASE_NAP

if sys.platform == "win32":
    import ctypes
    import ctypes.wintypes as wt

# 边缘吸附参数(基于精灵盒在屏幕上的位置判定)
DOCK_SNAP_DIST = 36      # 释放时贴边距离阈值(px)
DOCK_PEEK = 14           # 藏起来后精灵露出屏幕的条宽(px)
DOCK_HIDE_DELAY = 1.1    # 鼠标离开多久后滑入隐藏(s)
DOCK_REVEAL_EDGE = 6     # 鼠标距停靠边多少px内触发滑出
DOCK_REVEAL_PAD = 110    # 滑出触发区沿边缘方向的扩展(px)
DOCK_PROBE_DT = 0.08     # 全局光标探测间隔(s)
DOCK_HIDE_MS, DOCK_SHOW_MS = 240, 220   # 滑入/滑出动画时长


class EdgeDock:
    """边缘吸附控制器。窗口持有本对象并在拖动/拖拽事件里喂状态。"""

    def __init__(self, win, enabled: bool):
        self.win = win
        self.enabled = enabled
        self.edge = None          # 'left' | 'right' | 'top'
        self.state = "free"
        self.home_pos = None      # 最近一次完全可见的位置(持久化用)
        self._anim = None
        self._out_t = 0.0
        self._probe_t = 0.0
        self.drag_active = False  # 有文件正拖在素龙上(dragEnter~drop/leave)

    # ================= 几何 =================
    def _k(self) -> float:
        """尺寸缩放系数:距离类阈值随精灵大小换算(P0-4)"""
        return getattr(self.win, "_scale", 1.0)

    def peek_px(self) -> int:
        return max(8, int(DOCK_PEEK * self._k()))

    def _box_ints(self):
        """取整后的盒子几何(所有贴边计算共用同一套取整,避免±1px错位)"""
        win = self.win
        mx = int(round(win.margin_x))
        bw = int(round(win.box_w))
        bh = int(round(win.box_h))
        box_top = int(round(win.win_h - win.margin_bottom - win.box_h))
        return mx, bw, bh, box_top

    def pet_box_screen(self) -> QRect:
        """精灵盒的屏幕坐标(判定贴边/鼠标是否在素龙身上)"""
        win = self.win
        mx, bw, bh, box_top = self._box_ints()
        g = win.frameGeometry()
        return QRect(g.x() + mx, g.y() + box_top, bw, bh)

    def target_pos(self, state: str) -> QPoint:
        """state: shown=贴边可见 peek=滑入边缘只露一条"""
        if self.edge == "bottom":
            return self._bottom_y(state)
        avail = self.win._avail_geometry()
        edge = self.edge
        mx, bw, bh, box_top = self._box_ints()
        y_clamp = max(avail.top(),
                      min(self.win.y(), avail.bottom() + 1 - int(round(self.win.win_h))))
        x_clamp = max(avail.left(),
                      min(self.win.x(), avail.right() + 1 - int(round(self.win.win_w))))
        if edge == "left":
            x = avail.left() - mx
            y = y_clamp
            if state == "peek":
                x -= bw - self.peek_px()
        elif edge == "right":
            x = avail.right() + 1 - mx - bw
            y = y_clamp
            if state == "peek":
                x += bw - self.peek_px()
        else:  # top
            x = x_clamp
            y = avail.top() - box_top
            if state == "peek":
                y -= bh - self.peek_px()
        return QPoint(x, y)

    def _bottom_y(self, state: str) -> QPoint:
        """底缘停靠:shown=精灵盒底缘贴任务栏上缘;peek=只露头顶一条"""
        avail = self.win._avail_geometry()
        mx, bw, bh, box_top = self._box_ints()
        x_clamp = max(avail.left(),
                      min(self.win.x(), avail.right() + 1 - int(round(self.win.win_w))))
        bottom_line = avail.bottom() + 1          # 任务栏上缘
        if state == "shown":
            y = bottom_line - box_top - bh
        else:
            y = bottom_line - self.peek_px() - box_top
        return QPoint(x_clamp, y)

    def clamped_home(self) -> QPoint:
        avail = self.win._avail_geometry()
        p = self.home_pos if self.home_pos is not None else self.win.pos()
        x = max(avail.left(),
                min(p.x(), avail.right() + 1 - int(round(self.win.win_w))))
        y = max(avail.top(),
                min(p.y(), avail.bottom() + 1 - int(round(self.win.win_h))))
        return QPoint(x, y)

    # ================= 动画 =================
    def animate(self, target: QPoint, ms: int):
        if self._anim is None:
            self._anim = QPropertyAnimation(self.win, b"pos", self.win)
            self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._anim.finished.connect(self.apply_z_order)
        self._anim.stop()
        self._anim.setDuration(ms)
        self._anim.setEndValue(target)
        # 底缘藏入:立即降到置顶层之下,滑入过程不盖任务栏;
        # 滑出方向不动z序,动画结束由 apply_z_order 回置顶
        if self.edge == "bottom" and self.state == "peek":
            self.win._set_not_topmost()
        self._anim.start()

    def apply_z_order(self):
        """按停靠状态校正z序:底缘peek藏入任务栏后,其余置顶"""
        if sys.platform != "win32":
            return
        if self.z_order_hidden:
            self.win._set_not_topmost()
        else:
            self.win._assert_topmost(force=True)

    @property
    def z_order_hidden(self) -> bool:
        return self.state == "peek" and self.edge == "bottom"

    def stop_animation(self):
        if self._anim is not None:
            self._anim.stop()

    def is_animating(self) -> bool:
        """滑入/滑出动画进行中(空闲降帧判定用)"""
        return (self._anim is not None
                and self._anim.state() == QAbstractAnimation.Running)

    def reset_linger(self):
        self._out_t = 0.0

    # ================= 事件入口 =================
    def after_drag(self):
        """拖动释放:决定贴边吸附还是自由摆放"""
        self._out_t = 0.0
        if not self.enabled:
            self.edge, self.state = None, "free"
            self.home_pos = QPoint(self.win.x(), self.win.y())
            return
        avail = self.win._avail_geometry()
        box = self.pet_box_screen()
        dl = box.left() - avail.left()          # 精灵盒左缘到左缘距离
        dr = avail.right() - box.right()        # 盒right是inclusive,恰为距离
        dt_ = box.top() - avail.top()
        db = avail.bottom() - box.bottom()      # 底缘:任务栏上缘方向
        best = min(dl, dr, dt_, db)
        if best >= int(DOCK_SNAP_DIST * self._k()):
            self.edge, self.state = None, "free"
            self.home_pos = QPoint(self.win.x(), self.win.y())
            return
        if best == dl:
            edge = "left"
        elif best == dr:
            edge = "right"
        elif best == dt_:
            edge = "top"
        else:
            edge = "bottom"
        self.edge = edge
        self.state = "shown"
        pos = self.target_pos("shown")
        self.home_pos = QPoint(pos)
        self.animate(pos, DOCK_SHOW_MS)

    def tick(self, dt: float):
        probing = False
        self._probe_t += dt
        if self._probe_t >= DOCK_PROBE_DT:
            self._probe_t = 0.0
            probing = True
        if self.state == "shown":
            self._out_t += dt     # 离开计时按真实时间累计
            if not probing:
                return
            cur = self.cursor_pos()
            if cur is None:
                return
            # 鼠标离开精灵周边 + 趴窝中 -> 延迟滑入边缘
            # 以精灵盒(看得见的素龙)为准,而不是大片透明留白
            pad = int(30 * self._k())
            zone = self.pet_box_screen().adjusted(-pad, -pad, pad, pad)
            if zone.contains(cur.toPoint()) or self.drag_active:
                self._out_t = 0.0
            elif self._out_t >= DOCK_HIDE_DELAY \
                    and self.win.phase == PHASE_NAP:
                self.state = "peek"
                self.animate(self.target_pos("peek"), DOCK_HIDE_MS)
                self.win._play_sound("slide")   # P1-6:贴边滑入(很轻)
        elif self.state == "peek":
            if not probing:
                return
            cur = self.cursor_pos()
            if cur is None:
                return
            # 鼠标贴近停靠边,或文件已碰到露出的窄条 -> 滑出迎接
            if self.drag_active or self.reveal_hit(cur):
                self.state = "shown"
                self.animate(self.target_pos("shown"), DOCK_SHOW_MS)
                self.win._play_sound("slide")   # P1-6:贴边滑出(很轻)

    def reveal_hit(self, cur: QPointF) -> bool:
        avail = self.win._avail_geometry()
        edge = self.edge
        shown = self.target_pos("shown")
        mx, bw, bh, box_top = self._box_ints()
        l, t = shown.x() + mx, shown.y() + box_top
        r, b = l + bw, t + bh
        pad = int(DOCK_REVEAL_PAD * self._k())
        c = cur.toPoint()
        if edge == "left":
            return c.x() - avail.left() <= DOCK_REVEAL_EDGE \
                and t - pad <= c.y() <= b + pad
        if edge == "right":
            return avail.right() - c.x() <= DOCK_REVEAL_EDGE \
                and t - pad <= c.y() <= b + pad
        if edge == "bottom":
            return avail.bottom() - c.y() <= DOCK_REVEAL_EDGE \
                and l - pad <= c.x() <= r + pad
        return c.y() - avail.top() <= DOCK_REVEAL_EDGE \
            and l - pad <= c.x() <= r + pad

    def cursor_pos(self):
        """全局光标位置(Qt逻辑坐标)。
        GetCursorPos返回物理像素,Qt窗口/屏幕几何是逻辑像素(DIP),
        缩放≠100%时必须除以devicePixelRatio,否则光标会被"放大"到
        错误位置:右半屏误判贴边滑出、左缘唤不出、悬停误判离开。"""
        if sys.platform != "win32":
            return None
        pt = wt.POINT()
        if not ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
            return None
        dpr = self.win.devicePixelRatioF() or 1.0
        return QPointF(pt.x / dpr, pt.y / dpr)

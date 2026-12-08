# -*- coding: utf-8 -*-
"""素龙主窗口:透明无边框、不抢焦点、可拖动挪位、接收外部文件拖入。

ENG-1 按职责拆分(行为不变):
- core/performance.py  演出状态机(本文件以 self._pf 委托,phase/perf 仍经
                       属性暴露,兼容 selftest/flowtest 的 win.phase 用法)
- core/dock.py         边缘吸附状态机(self._dock)
- core/tray_menu.py    托盘菜单(self._tray_menu)
- core/pet_window.py   本文件:窗口、绘制调度、事件入口、在场隐藏、Win32

附加行为:
- 边缘吸附:拖到屏幕左/右/上边缘自动贴齐;鼠标离开片刻滑入边缘只露一条,
  鼠标贴近该边缘(或拖着文件碰到窄条)再滑出(bottom不吸附,避免压任务栏)。
- 在场隐藏:其它程序全屏、或用户切到其它虚拟桌面时整体隐藏,
  回到桌面且无全屏时恢复(core/presence.py 提供检测)。
"""
import math
import sys
import time

from PySide6.QtCore import (QAbstractNativeEventFilter, QElapsedTimer, QPoint,
                           QRect, QPointF, QRectF, Qt, QTimer, Signal)
from PySide6.QtGui import (QBrush, QColor, QFont, QPainter, QPainterPath,
                           QPen, QPixmap, QRadialGradient)
from PySide6.QtWidgets import QApplication, QWidget

from anim import bubble, timeline as tl
from anim.particles import Particles
from anim.sprites import SpriteBank
from core import config as cfgmod
from core import presence
from core import texts as textsmod
from core.dock import (EdgeDock, DOCK_HIDE_DELAY, DOCK_PEEK, DOCK_PROBE_DT,
                       DOCK_REVEAL_EDGE, DOCK_REVEAL_PAD, DOCK_SNAP_DIST)
from core import food as food_mod
from core import sounds
from core.idle_actions import IdlePlayer
from core.performance import (CHEW_DUR, FLIGHT_DUR, MAX_SHOWN_ICONS,
                              Performance, PHASE_BURP, PHASE_CHEW,
                              PHASE_CHEAD, PHASE_DIGEST, PHASE_FLIGHT,
                              PHASE_HOVER, PHASE_NAP, PHASE_PAT, PHASE_ROLL,
                              PHASE_SHAKE, PHASE_SPIT, PHASE_SWALLOW,
                              PHASE_TICKLE, PHASE_WELCOME, XFADE)
from core.tray_menu import TrayMenu

# 供老导入路径继续使用(selftest/flowtest/microtest 从 pet_window 拿这些)
if sys.platform == "win32":
    import ctypes
    import ctypes.wintypes as wt

# 窗口几何(默认值,实例按 pet_height 等比缩放):
# 精灵盒 + 四周留白(留白给气泡/雾气/排队图标/飞行路径)
PET_BOX_W, PET_BOX_H = 280.0, 190.0
MARGIN_X, MARGIN_TOP, MARGIN_BOTTOM = 170.0, 130.0, 30.0
WIN_W = PET_BOX_W + MARGIN_X * 2                      # 620
WIN_H = PET_BOX_H + MARGIN_TOP + MARGIN_BOTTOM        # 350

PRESENCE_POLL = 0.4      # 全屏/虚拟桌面检测间隔(s)
ACTIVE_MS = 16           # 演出帧间隔(≈60fps)
IDLE_MS = 66             # 空闲帧间隔(≈15fps,P0-2 降帧省CPU)

# 问候(P1-7)
GREET_ABSENT_SECS = 2 * 3600   # 距上次交互超过2小时 -> 久别回归台词
WELCOME_SLIDE_MS = 0.55        # 欢迎演出从下沿滑入时长(s)
WELCOME_SLIDE_VISIBLE = 60.0   # 滑入起点露出的高度(px)

# 单击互动(P0-6)
CLICK_MAX_DIST = 8.0     # 按下到抬起位移阈值:小于它算"单击",否则是拖动
CLICK_COMBO_WINDOW = 2.5 # 连击计数窗口(s)
CLICK_COMBO_N = 5        # 连击触发特殊演出(打滚)的次数
# 台词(P1-4)全部迁入 core/texts.py 的 texts.json 内置默认


def _fit_rect(box: QRectF, pm_w: int, pm_h: int) -> QRectF:
    """精灵等比缩放放进盒子,底边居中对齐"""
    k = min(box.width() / pm_w, box.height() / pm_h)
    w, h = pm_w * k, pm_h * k
    cx = box.center().x()
    return QRectF(cx - w / 2, box.bottom() - h, w, h)


if sys.platform == "win32":
    class _MSG(ctypes.Structure):
        _fields_ = [("hwnd", ctypes.c_void_p), ("message", ctypes.c_uint),
                    ("wParam", ctypes.c_size_t), ("lParam", ctypes.c_ssize_t)]

    _WM_NCHITTEST = 0x0084

    class _PetHitTestFilter(QAbstractNativeEventFilter):
        """WM_NCHITTEST 点击穿透:只有精灵本体(按alpha)拦截鼠标,
        窗口的透明留白部分放行给底下的窗口/桌面,避免隐形死区"""

        def __init__(self, pet):
            super().__init__()
            self._pet = pet

        def nativeEventFilter(self, eventType, message):
            pet = self._pet
            try:
                if bytes(eventType) != b"windows_generic_MSG":
                    return False, 0
                msg = _MSG.from_address(int(message))
                hwnd = pet._hwnd_val
                if msg.message != _WM_NCHITTEST or not hwnd \
                        or msg.hwnd != hwnd:
                    return False, 0
                x = ctypes.c_short(msg.lParam & 0xFFFF).value
                y = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value
                pt = wt.POINT(x, y)
                if not ctypes.windll.user32.ScreenToClient(
                        hwnd, ctypes.byref(pt)):
                    return False, 0
                dpr = pet.devicePixelRatioF() or 1.0
                if pet._hit_sprite(pt.x / dpr, pt.y / dpr):
                    return False, 0        # 精灵本体:正常命中(HTCLIENT)
                return True, -1            # HTTRANSPARENT:鼠标穿透
            except Exception:
                return False, 0
else:
    class _PetHitTestFilter:  # 非Windows空实现
        def __init__(self, pet):
            pass


class PetWindow(QWidget):
    quit_requested = Signal()

    def __init__(self, enable_presence=True, enable_dock=True,
                 enable_idle=True, enable_greetings=True):
        super().__init__()
        self.cfg = cfgmod.load()
        self.texts = textsmod.load(self.cfg)   # P1-4 台词包(启动时读一次)
        self.sprites = SpriteBank(self.cfg["anchors"])

        # 窗口几何实例属性(pet_height/190 等比缩放;默认190 -> 与旧常量一致)
        self._apply_geometry_attrs()
        self.particles = Particles(self._scale)

        self.setWindowTitle("素龙")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                            | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAcceptDrops(True)
        self.setMouseTracking(False)
        self.setMinimumSize(int(self.win_w), int(self.win_h))
        self.resize(int(self.win_w), int(self.win_h))

        # 待机小动作池(P1-1:nap态微动作,须先于演出状态机创建)
        self.idle = IdlePlayer(self)
        self.idle.enabled = bool(enable_idle)

        # 首次欢迎 + 时段问候(P1-7;自动化测试默认停用,可单独打开)
        self.greetings_enabled = bool(enable_greetings)
        self._last_interact = float(self.cfg.get("last_seen") or time.time())
        self._greet_hour_override = None      # 测试注入时钟(0~23, None=真实)
        self._welcome_slide = None            # 欢迎滑入动画 {"y0","y1","t"}

        # 演出状态机(ENG-1 拆出)
        self._pf = Performance(self)
        self._zzz_t = 0.0
        self._flash, self._flash_t, self._flash_dur = "", -1.0, 0.0
        self._heart_t = 0.0
        self._topmost_t = 0.0

        # 窗口拖动
        self._drag_win_off = None

        # 边缘吸附状态机(ENG-1 拆出)
        self._dock = EdgeDock(self, bool(enable_dock
                                         and self.cfg.get("edge_dock", True)))

        # 在场隐藏(全屏/其它虚拟桌面)
        self._presence_enabled = bool(enable_presence
                                      and self.cfg.get("presence_hide", True))
        self._presence_hidden = False
        self._presence_t = 0.0

        # 隐身/会议模式(P1-9):手动隐身 + 自动隐身(演示/勿扰),
        # 与在场隐藏并列——任一为真即藏,全部解除才恢复;隐身不写入配置
        self._stealth = False
        self._auto_stealth = False
        self._auto_stealth_enabled = bool(self.cfg.get("auto_stealth", True))

        # 点击穿透(缓存窗口句柄和精灵alpha图)
        self._hwnd_val = None
        self._hit_images = {}

        # 单击互动(P0-6)
        self._press_local = None
        self._click_count = 0
        self._click_last = 0.0
        self._click_line = None

        self._place_window()
        self._clock = QElapsedTimer()
        self._clock.start()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(16)

        # 首次欢迎(P1-7):启动后1秒触发;测试模式由 main.py 停用
        if self.greetings_enabled:
            QTimer.singleShot(1000, lambda: self._on_appear(True))

        # 托盘(ENG-1 拆出)
        self._tray_menu = TrayMenu(self)

        # 安装原生命中测试过滤器(保持引用防GC)
        app = QApplication.instance()
        if app is not None:
            self._hit_filter = _PetHitTestFilter(self)
            app.installNativeEventFilter(self._hit_filter)

    # ================= 兼容属性(演出状态经 _pf 暴露) =================
    @property
    def phase(self) -> str:
        return self._pf.phase

    @phase.setter
    def phase(self, v):
        self._pf.phase = v

    @property
    def phase_t(self) -> float:
        return self._pf.phase_t

    @phase_t.setter
    def phase_t(self, v):
        self._pf.phase_t = v

    @property
    def perf(self):
        return self._pf.perf

    @perf.setter
    def perf(self, v):
        self._pf.perf = v

    @property
    def _xfade_from(self):
        return self._pf.xfade_from

    @_xfade_from.setter
    def _xfade_from(self, v):
        self._pf.xfade_from = v

    @property
    def _phase_idx(self):
        return self._pf._phase_idx

    # ================= 几何 =================
    def _avail_geometry(self) -> QRect:
        """素龙当前所在屏的可用区(P0-1 多显示器:吸附/位置按所在屏判定;
        QWidget.screen() 随窗口移动自动更新,混合DPI下其availableGeometry
        也是本屏逻辑坐标)"""
        return self.screen().availableGeometry()

    def _screen_by_name(self, name):
        """按名称找屏;找不到(拔掉该屏/换机器)返回None -> 回主屏"""
        if not name:
            return None
        from PySide6.QtGui import QGuiApplication
        for s in QGuiApplication.screens():
            if s.name() == name:
                return s
        return None

    def _apply_geometry_attrs(self):
        """按 pet_height 重算窗口几何实例属性(P0-4 尺寸调节)"""
        self._scale = float(self.cfg.get("pet_height", 190)) / 190.0
        self.box_w = PET_BOX_W * self._scale
        self.box_h = PET_BOX_H * self._scale
        self.margin_x = MARGIN_X * self._scale
        self.margin_top = MARGIN_TOP * self._scale
        self.margin_bottom = MARGIN_BOTTOM * self._scale
        self.win_w = self.box_w + self.margin_x * 2
        self.win_h = self.box_h + self.margin_top + self.margin_bottom

    def apply_size(self, pet_height: int):
        """托盘"大小"切换:即时重排,精灵盒中心保持原位,持久化"""
        old_box = self._pet_box()
        old_center = old_box.center()
        self.cfg["pet_height"] = int(pet_height)
        self._apply_geometry_attrs()
        self._hit_images.clear()          # alpha图按尺寸重建
        self.particles.scale = self._scale
        self.setMinimumSize(int(self.win_w), int(self.win_h))
        self.resize(int(self.win_w), int(self.win_h))
        # 新精灵盒中心对齐旧中心
        new_box = self._pet_box()
        delta = QPointF(old_center) - new_box.center()
        pos = QPointF(self.pos()) + delta
        self.move(int(pos.x()), int(pos.y()))
        self._dock.home_pos = QPoint(int(pos.x()), int(pos.y()))
        # 停靠中:按当前状态重新贴齐新尺寸的边缘位置
        if self._dock.enabled and self._dock.edge is not None:
            self._dock.stop_animation()
            target = self._dock.target_pos(self._dock.state)
            self._dock.home_pos = self._dock.target_pos("shown")
            self.move(target)
        self._save_position()

    def _place_window(self):
        """放置到记忆中的那块屏(P0-1);屏已拔掉/找不到则回主屏"""
        from PySide6.QtGui import QGuiApplication
        scr = self._screen_by_name(self.cfg.get("screen")) \
            or QGuiApplication.primaryScreen()
        avail = scr.availableGeometry()
        pos = self.cfg.get("position")
        if not pos:
            x = avail.right() - int(self.win_w) - 24
            y = avail.bottom() - int(self.win_h) - 8
        else:
            x, y = int(pos[0]), int(pos[1])
            x = max(avail.left(), min(x, avail.right() - int(self.win_w)))
            y = max(avail.top(), min(y, avail.bottom() - int(self.win_h)))
        self.move(x, y)
        self._dock.home_pos = QPoint(x, y)

    def _pet_box(self) -> QRectF:
        return QRectF(self.margin_x,
                      self.win_h - self.margin_bottom - self.box_h,
                      self.box_w, self.box_h)

    def _sprite_rect(self, name: str) -> QRectF:
        pm = self.sprites.pixmap(name)
        return _fit_rect(self._pet_box(), pm.width(), pm.height())

    def _sprite_motion(self) -> dict:
        """按阶段返回精灵变换: name/rot/sx/sy/y_off"""
        t = self.phase_t
        ph = self.phase
        if ph == PHASE_NAP:
            # P1-1 待机小动作进行中:微动作的变换取代趴窝呼吸
            idle_m = self.idle.motion()
            if idle_m is not None:
                return idle_m
            br = math.sin(2 * math.pi * t / 3.6)
            return {"name": "nap", "rot": 0.0, "sx": 1 - 0.01 * br,
                    "sy": 1 + 0.014 * br, "y": 0.0}
        if ph == PHASE_WELCOME:
            # P1-7 首次欢迎:举牌姿态,轻轻起伏
            bob = math.sin(2 * math.pi * 1.1 * t)
            return {"name": "welcome", "rot": 0.0,
                    "sx": 1.0, "sy": 1 + 0.012 * bob, "y": 0.0}
        if ph == PHASE_HOVER:
            u = tl.clamp01(t / 0.32)
            s = tl.lerp(0.84, 1.0, tl.ease_out_back(u))
            b = 0.022 * math.sin(2 * math.pi * 2.2 * t) if u >= 1 else 0.0
            return {"name": "cheer", "rot": 0.0, "sx": s,
                    "sy": s * (1 + b), "y": 0.0}
        if ph == PHASE_FLIGHT:
            u = tl.clamp01(t / FLIGHT_DUR)
            sq = tl.pulse(u, 1.0)
            return {"name": "eat_full", "rot": -3.0 - 2.0 * sq,
                    "sx": 1 + 0.03 * sq, "sy": 1 - 0.04 * sq, "y": 0.0}
        if ph == PHASE_CHEW:
            dur = self._pf.chew_dur_now()      # P1-8:该口时长按文件大小变化
            u = tl.clamp01(t / dur)
            sq = tl.pulse(u, 2.6)
            return {"name": "eat_full", "rot": 1.8 * math.sin(2 * math.pi * 2.6 * u),
                    "sx": 1 + 0.05 * sq, "sy": 1 - 0.07 * sq, "y": 0.0}
        if ph == PHASE_SWALLOW:
            u = tl.clamp01(t / 0.20)
            return {"name": "eat_full", "rot": 0.0, "sx": 1 + 0.04 * math.sin(math.pi * u),
                    "sy": 1 - 0.14 * math.sin(math.pi * u), "y": 0.0}
        if ph == PHASE_DIGEST:
            br = math.sin(2 * math.pi * t / 1.6)
            return {"name": "eat_full", "rot": 0.0, "sx": 1,
                    "sy": 1 + 0.02 * br, "y": 0.0}
        if ph == PHASE_PAT:
            return {"name": "pat", "rot": 2.0 * math.sin(2 * math.pi * 1.2 * t),
                    "sx": 1.0, "sy": 1.0, "y": 0.0}
        if ph == PHASE_BURP:
            u = tl.clamp01(t / 0.55)
            tilt = tl.ease_out_back(tl.clamp01(u / 0.3)) * -5.0
            if u > 0.7:
                tilt *= (1 - tl.clamp01((u - 0.7) / 0.3))
            tremble = 0.8 * math.sin(2 * math.pi * 18 * t)
            return {"name": "burp", "rot": tilt + tremble,
                    "sx": 1.0, "sy": 1.0, "y": 0.0}
        if ph == PHASE_SPIT:
            u = tl.clamp01(t / 0.55)
            return {"name": "eat_full", "rot": 6.0 * math.sin(2 * math.pi * 4 * u),
                    "sx": 1.0, "sy": 1 - 0.05 * tl.pulse(u, 1.0), "y": 0.0}
        if ph == PHASE_SHAKE:
            u = tl.clamp01(t / 0.35)
            return {"name": "eat_full", "rot": 8.0 * math.sin(2 * math.pi * 5 * u),
                    "sx": 1.0, "sy": 1.0, "y": 0.0}
        if ph == PHASE_CHEAD:
            # 摸头:舒服地小幅度点头摇摆
            nod = math.sin(2 * math.pi * 1.6 * t)
            return {"name": "pat", "rot": 1.5 * nod,
                    "sx": 1.0, "sy": 1.0 - 0.015 * nod, "y": 0.0}
        if ph == PHASE_TICKLE:
            # 挠痒痒:快速小幅抖动
            w = math.sin(2 * math.pi * 9 * t)
            return {"name": "nap", "rot": 3.0 * w,
                    "sx": 1.0 + 0.03 * w, "sy": 1.0 - 0.02 * w, "y": 0.0}
        if ph == PHASE_ROLL:
            # 打滚:绕脚底中点转一整圈,中段稍微压扁
            u = tl.clamp01(t / 0.85)
            e = tl.ease_in_out_quad(u)
            squash = 1.0 - 0.10 * math.sin(math.pi * u)
            return {"name": "cheer", "rot": 360.0 * e,
                    "sx": 1.0, "sy": squash, "y": 0.0}
        return {"name": "nap", "rot": 0.0, "sx": 1.0, "sy": 1.0, "y": 0.0}

    def _transformed_anchor(self, sprite_name: str, anchor_key: str,
                            motion: dict) -> QPointF:
        """把锚点比例坐标映射到窗口坐标(含旋转/缩放,枢轴=精灵盒底中点)"""
        pm = self.sprites.pixmap(sprite_name)
        fx, fy = self.sprites.anchor(sprite_name, anchor_key)
        rect = self._sprite_rect(sprite_name)
        pivot = QPointF(self._pet_box().center().x(), self._pet_box().bottom())
        lx = (fx - 0.5) * rect.width()
        ly = -(1 - fy) * rect.height()
        X = lx * motion["sx"]
        Y = ly * motion["sy"]
        r = math.radians(motion["rot"])
        cx, sx_ = math.cos(r), math.sin(r)
        return QPointF(pivot.x() + X * cx - Y * sx_,
                       pivot.y() + X * sx_ + Y * cx + motion.get("y", 0.0))

    def _anchor_now(self, key: str, motion: dict) -> QPointF:
        """语义锚点(头/嘴/肚) -> 当前精灵实际坐标。
        各精灵锚点命名不一(head/mouth/pat_point/face),按优先级回退,
        兜底eat_full。nap的face即头部(P0-6摸头判定用)。"""
        name = motion["name"]
        order = {"mouth": ["mouth", "pat_point"],
                 "head": ["head", "face", "mouth"],
                 "belly": ["pat_point", "belly", "mouth"]}[key]
        for sprite in (name, "eat_full"):
            for k in order:
                try:
                    return self._transformed_anchor(sprite, k, motion)
                except KeyError:
                    continue
        return self._pet_box().center()

    def _hit_sprite(self, lx: float, ly: float) -> bool:
        """窗口逻辑坐标(lx,ly)是否落在精灵本体上(留10px容差,按alpha判断)"""
        name = self._sprite_motion()["name"]
        rect = self._sprite_rect(name)
        if not rect.adjusted(-10.0, -10.0, 10.0, 10.0).contains(QPointF(lx, ly)):
            return False
        img = self._hit_images.get(name)
        if img is None:
            img = self.sprites.scaled(name, int(self.box_h)).toImage()
            self._hit_images[name] = img
        px = int((lx - rect.left()) / rect.width() * img.width())
        py = int((ly - rect.top()) / rect.height() * img.height())
        if not (0 <= px < img.width() and 0 <= py < img.height()):
            return False
        return img.pixelColor(px, py).alpha() > 40

    # ================= 主循环 =================
    def _idle_now(self) -> bool:
        """P0-2 空闲判定:趴窝且无粒子/气泡/滑入滑出动画 -> 可降帧;
        P1-1:待机小动作进行中也算非空闲(播放期间恢复16ms)"""
        return (self.phase == PHASE_NAP
                and not self.idle.active
                and not self.particles.items
                and self._flash_t < 0
                and not self._dock.is_animating())

    def _wake(self):
        """交互/演出入口:立即恢复全速帧率"""
        self._timer.setInterval(ACTIVE_MS)

    def _tick(self):
        dt = self._clock.restart() / 1000.0
        # 空闲帧间隔大,放宽dt钳制避免时间轴变慢
        dt = min(dt, self._timer.interval() / 1000.0 * 1.25)
        self._zzz_t += dt
        self._topmost_t += dt
        if self._topmost_t >= 3.0:
            self._topmost_t = 0.0
            if not self._presence_hidden:
                self._assert_topmost()
        # 在场检测 + 隐身轮询:全屏/虚拟桌面(P0-1)、手动/自动隐身(P1-9)
        if self._presence_enabled or self._auto_stealth_enabled \
                or self._stealth:
            self._presence_t += dt
            if self._presence_t >= PRESENCE_POLL:
                self._presence_t = 0.0
                self._presence_poll()
        # 欢迎滑入动画(P1-7):从底缘升到原位,期间吸附节拍让路
        if self._welcome_slide is not None:
            s = self._welcome_slide
            s["t"] += dt
            u = tl.clamp01(s["t"] / WELCOME_SLIDE_MS)
            y = tl.lerp(s["y0"], s["y1"], tl.ease_out_cubic(u))
            self.move(self.pos().x(), int(round(y)))
            if u >= 1.0:
                self._welcome_slide = None
        # 边缘吸附节拍
        if self._dock.enabled and self._dock.edge is not None \
                and self.isVisible() and not self._presence_hidden \
                and self._drag_win_off is None \
                and self._welcome_slide is None:
            self._dock.tick(dt)
        # 演出状态机(阶段推进/副作用/交叉淡入)
        self._pf.tick(dt)
        # 待机小动作池(P1-1):趴窝且无事发生时偶发播放微动作
        self.idle.tick(dt)

        # 气泡计时
        if self._flash_t >= 0:
            self._flash_t += dt
            if self._flash_t >= self._flash_dur:
                self._flash_t = -1.0

        self.particles.update(dt)
        self.update()
        # P0-2 空闲降帧:趴窝且无事发生时降到≈15fps,任何动静恢复16ms
        desired = IDLE_MS if self._idle_now() else ACTIVE_MS
        if self._timer.interval() != desired:
            self._timer.setInterval(desired)

    # ================= 首次欢迎 + 时段问候(P1-7) =================
    def _local_hour(self) -> int:
        """本地小时(0~23);测试可注入 _greet_hour_override"""
        if self._greet_hour_override is not None:
            return int(self._greet_hour_override) % 24
        return time.localtime().tm_hour

    @staticmethod
    def _greeting_key(hour: int) -> str:
        """时段 -> greeting 键:6~11早安/11~14午安/14~18下午/18~23晚上/其余深夜"""
        if 6 <= hour < 11:
            return "greeting_morning"
        if 11 <= hour < 14:
            return "greeting_noon"
        if 14 <= hour < 18:
            return "greeting_afternoon"
        if 18 <= hour < 23:
            return "greeting_evening"
        return "greeting_night"

    def _touch_interact(self):
        """记录最近交互时间(投喂/摸头/拖动),持久化供久别回归判定"""
        self._last_interact = time.time()
        self.cfg["last_seen"] = self._last_interact
        cfgmod.save(self.cfg)

    # ================= 音效(P1-6) =================
    def _sound_muted(self) -> bool:
        """自动静音:在场隐藏(全屏/其它桌面)与隐身(P1-9)中一律不发声"""
        return self._presence_hidden or self._stealth or self._auto_stealth

    def _play_sound(self, name: str):
        """播放音效:托盘开关关闭/静音/失败全部静默,不影响任何主流程"""
        if not self.cfg.get("sound", True):
            return
        if self._sound_muted():
            return
        sounds.play(name)

    def _play_welcome(self):
        """首次启动演出:标记welcomed -> welcome精灵两句台词 -> 底缘滑入"""
        self.cfg["welcomed"] = True
        cfgmod.save(self.cfg)
        self._pf.start_welcome()
        self._play_sound("welcome")
        # 从屏幕底缘滑入(已停靠时不滑,吸附定位自会安排);
        # 终点=当前位置(home_pos 不变)
        if not (self._dock.enabled and self._dock.edge is not None) \
                and not self._presence_hidden:
            avail = self._avail_geometry()
            y1 = float(self.pos().y())
            y0 = min(float(avail.bottom()) - WELCOME_SLIDE_VISIBLE,
                     y1 + avail.height())
            self._welcome_slide = {"y0": y0, "y1": y1, "t": 0.0}
            self.move(self.pos().x(), int(y0))

    def _on_appear(self, is_startup: bool):
        """"出现"时机(启动/从隐藏恢复):首次欢迎优先,其后久别回归,
        否则时段问候;每次出现最多一条,不打断演出与吸附"""
        if not self.greetings_enabled or not self.isVisible() \
                or self._presence_hidden:
            return
        if not self.cfg.get("welcomed", False):
            if self.phase == PHASE_NAP:
                self._play_welcome()
            return
        if self.phase != PHASE_NAP:
            return
        if time.time() - self._last_interact > GREET_ABSENT_SECS:
            self.flash(textsmod.pick(self.texts, "welcome_back"), 2.2)
            return
        self.flash(textsmod.pick(
            self.texts, self._greeting_key(self._local_hour())), 2.2)


    def dragEnterEvent(self, ev):
        if self._stealth or self._auto_stealth or self._presence_hidden:
            ev.ignore()      # P1-9:隐身期间不响应投喂(拖着文件也不出来)
            return
        if not ev.mimeData().hasUrls():
            ev.ignore()
            return
        self._wake()
        self._dock.drag_active = True   # 文件正拖在素龙上(包括藏在边缘的窄条)
        if self.phase == PHASE_NAP:
            ev.acceptProposedAction()
            self._enter_hover()         # 藏着时从窄条拖入:醒来并稍后滑出迎接
        elif self.phase == PHASE_HOVER:
            ev.acceptProposedAction()
        else:
            ev.ignore()   # 正在吃:系统显示"禁止"光标,先吃完再来

    def dragMoveEvent(self, ev):
        ev.acceptProposedAction()

    def dragLeaveEvent(self, ev):
        self._dock.drag_active = False
        if self.phase == PHASE_HOVER:
            self._enter_phase(PHASE_NAP, None)

    def dropEvent(self, ev):
        self._dock.drag_active = False
        paths = [u.toLocalFile() for u in ev.mimeData().urls() if u.isLocalFile()]
        if self.phase == PHASE_HOVER and paths:
            ev.acceptProposedAction()
            self._pf.start(paths, ev.position())
        else:
            ev.ignore()
            if self.phase == PHASE_HOVER:
                # 松手但没有可吃的本地文件(如从浏览器拖图):回趴窝,别卡在hover
                self._enter_phase(PHASE_NAP, None)
                self.flash(textsmod.pick(self.texts, "reject_nonlocal"))

    def _enter_hover(self):
        self._enter_phase(PHASE_HOVER, None)

    def _enter_phase(self, name, dur, idx=None):
        self._pf.enter_phase(name, dur, idx)

    # ================= 鼠标拖动/单击窗口 =================
    def mousePressEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton:
            self._wake()
            self._dock.stop_animation()
            self._dock.reset_linger()
            self._assert_topmost(force=True)   # 抓住素龙:立即回到置顶层
            self._welcome_slide = None         # 抓住即接管位置(P1-7)
            self._press_local = QPointF(ev.position())
            self._drag_win_off = ev.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, ev):
        if self._drag_win_off is not None:
            self.move(ev.globalPosition().toPoint() - self._drag_win_off)

    def mouseReleaseEvent(self, ev):
        if self._drag_win_off is not None:
            self._drag_win_off = None
            self._dock.after_drag()
            self._save_position()
            self._touch_interact()             # 拖动也算交互(P1-7久别判定)
            if self._press_local is not None:
                moved = (ev.position() - self._press_local).manhattanLength()
                self._press_local = None
                if moved < CLICK_MAX_DIST:
                    self._handle_click(ev.position())

    def _handle_click(self, pos: QPointF):
        """单击精灵本体(P0-6):头部->摸头;肚皮->挠痒痒;2.5s内连点5次->打滚。
        演出中/拖动中/藏在边缘时不响应,不受误触影响。
        连击计数中的点击(摸头/挠痒进行中)不要求命中测试——
        精灵已切换姿态,原点击点在新精灵上可能是透明像素。"""
        if self.phase not in (PHASE_NAP, PHASE_CHEAD, PHASE_TICKLE) \
                or self._dock.state == "peek":
            return
        if self.phase == PHASE_NAP and not self._hit_sprite(pos.x(), pos.y()):
            return
        now = time.monotonic()
        if now - self._click_last > CLICK_COMBO_WINDOW:
            self._click_count = 0
        self._click_last = now
        self._click_count += 1
        self._touch_interact()               # 摸头/挠痒/打滚算交互(P1-7)
        if self._click_count >= CLICK_COMBO_N:
            self._click_count = 0
            self._click_line = textsmod.pick(self.texts, "roll_combo")
            self._enter_phase(PHASE_ROLL, 0.85)
            return
        if self.phase != PHASE_NAP:
            return                 # 连点途中不重启演出,只累计连击数
        motion = self._sprite_motion()
        head = self._anchor_now("head", motion)
        belly = self._anchor_now("belly", motion)
        d_head = (QPointF(head) - pos).manhattanLength()
        d_belly = (QPointF(belly) - pos).manhattanLength()
        if d_head <= d_belly:
            self._click_line = textsmod.pick(self.texts, "head_pat")
            self._enter_phase(PHASE_CHEAD, 0.9)
        else:
            self._click_line = textsmod.pick(self.texts, "belly_tickle")
            self._enter_phase(PHASE_TICKLE, 0.6)

    def _save_position(self):
        """持久化"完全可见"的位置与所在屏(P0-1);藏在边缘/隐形中时
        不能把出屏坐标写进配置"""
        p = self._dock.home_pos if self._dock.home_pos is not None \
            else self.pos()
        self.cfg["position"] = [p.x(), p.y()]
        self.cfg["screen"] = self.screen().name()
        cfgmod.save(self.cfg)

    # ================= 绘制 =================
    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        try:
            self._paint_scene(p)
        except Exception:
            # 绘制异常绝不能外抛(会留活painter导致QBackingStore连环崩),
            # 静默吞掉并保底收尾
            import traceback
            traceback.print_exc()
        finally:
            p.end()

    def _paint_scene(self, p: QPainter):
        motion = self._sprite_motion()

        # 1. 排队中的图标(精灵身后)
        if self.phase in (PHASE_FLIGHT, PHASE_CHEW) and self.perf:
            self._draw_queue(p, motion)

        # 2. 精灵本体(含交叉淡入/嘴部补丁/肚子柔光)
        self._draw_sprite(p, motion)
        if self.phase == PHASE_PAT:
            # 柔光画在pat精灵的拍肚点(跟随摇摆变换)
            p.save()
            p.translate(QPointF(self._pet_box().center().x(),
                                self._pet_box().bottom()))
            p.rotate(motion["rot"])
            self._draw_belly_glow(p)
            p.restore()

        # 3. 飞行/吐回中的图标(精灵身前)
        if self.phase == PHASE_FLIGHT and self.perf:
            self._draw_flying_icon(p, motion)
        elif self.phase == PHASE_SPIT and self.perf:
            self._draw_spitting_icons(p, motion)

        # 4. 粒子
        self.particles.draw(p)

        # 5. 睡觉Zzz
        if self.phase == PHASE_NAP:
            self._draw_zzz(p, motion)

        # 6. 气泡
        self._draw_bubble(p, motion)

    def _draw_sprite(self, p: QPainter, motion: dict):
        name = motion["name"]
        rect = self._sprite_rect(name)

        # 交叉淡入:旧精灵以1-k透明度画在底下,新精灵以k画在上面
        xf = self._xfade_from
        k = None
        if xf is not None and xf["name"] != name:
            k = tl.clamp01(xf["t"] / XFADE)
            k = k * k * (3 - 2 * k)                     # smoothstep
            self._paint_one_sprite(p, xf["name"], motion, 1.0 - k)
        if k is None or k > 0.02:
            self._paint_one_sprite(p, name, motion, 1.0 if k is None else k)
            if name == "eat_full" and self.phase == PHASE_CHEW:
                # 咀嚼补丁随新精灵一起淡入
                self._draw_mouth_patch(p, rect, k if k is not None else 1.0)

    def _paint_one_sprite(self, p: QPainter, name: str, motion: dict, alpha: float):
        pm = self.sprites.scaled(name, int(self.box_h))
        rect = self._sprite_rect(name)
        pivot = QPointF(self._pet_box().center().x(), self._pet_box().bottom())
        p.save()
        if alpha < 0.999:
            p.setOpacity(alpha)
        p.translate(pivot)
        p.rotate(motion["rot"])
        p.scale(motion["sx"], motion["sy"])
        p.translate(0, motion.get("y", 0.0))
        p.drawPixmap(QPointF(-rect.width() / 2, -rect.height()), pm)
        p.restore()

    def _draw_mouth_patch(self, p: QPainter, rect: QRectF, alpha: float):
        """咀嚼时的"闭嘴"补丁:用身体粉色盖住张开的嘴,大小随咀嚼脉动"""
        lx0 = -rect.width() / 2
        ly0 = -rect.height()
        sq = tl.pulse(tl.clamp01(self.phase_t / self._pf.chew_dur_now()), 2.6)
        coverage = 0.30 + 0.70 * (1 - sq)   # sq峰=张嘴(补丁小) 峰谷=闭嘴(补丁大)
        fx, fy = self.sprites.anchor("eat_full", "mouth")
        cx, cy = lx0 + fx * rect.width(), ly0 + fy * rect.height()
        rx = 0.098 * rect.width() * coverage + 0.02 * rect.width()
        ry = (0.062 * rect.height()) * coverage + 0.008 * rect.height()
        r, g, b = self.sprites.mouth_patch_color()
        grad = QRadialGradient(cx, cy, max(rx, ry))
        grad.setColorAt(0.0, QColor(r, g, b, 255))
        grad.setColorAt(0.55, QColor(r, g, b, 245))
        grad.setColorAt(1.0, QColor(int(r * 0.86), int(g * 0.84), int(b * 0.9), 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(grad))
        p.drawEllipse(QPointF(cx, cy), rx, ry)
        # 闭嘴时的嘴缝线
        if coverage > 0.6:
            seam = QPainterPath()
            y_seam = cy + 0.012 * rect.height()
            x0, x1 = cx - rx * 0.85, cx + rx * 0.85
            seam.moveTo(x0, y_seam)
            seam.quadTo(cx, y_seam + 0.022 * rect.height(), x1, y_seam)
            p.setPen(QPen(QColor(150, 70, 95, 230), max(1.6, rect.width() * 0.008)))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(seam)

    def _draw_belly_glow(self, p: QPainter):
        """摸肚子:爪子拍肚位置的一圈呼吸柔光(配合pat精灵的拍肚姿态)"""
        try:
            fx, fy = self.sprites.anchor("pat", "pat_point")
        except KeyError:
            return
        rect = self._sprite_rect("pat")
        cx = -rect.width() / 2 + fx * rect.width()
        cy = -rect.height() + fy * rect.height()
        k = 0.5 + 0.5 * math.sin(2 * math.pi * 1.2 * self.phase_t)
        rad = 0.14 * rect.height() * (1 + 0.08 * k)
        grad = QRadialGradient(cx, cy, rad)
        # 白粉高光在浅色肚皮上要有对比:混一点暖粉让边缘可辨
        grad.setColorAt(0.0, QColor(255, 250, 252, int(150 * k + 50)))
        grad.setColorAt(0.55, QColor(255, 226, 236, int(120 * k + 40)))
        grad.setColorAt(1.0, QColor(255, 205, 222, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(grad))
        p.drawEllipse(QPointF(cx, cy), rad, rad * 0.9)

    def _draw_queue(self, p: QPainter, motion: dict):
        k_s = self._scale
        idx = self._phase_idx or 0
        mouth = self._anchor_now("mouth", motion)
        rest = self.perf["icons"][idx + 1:]
        for k, icon in enumerate(rest):
            bob = 3.5 * math.sin(2 * math.pi * 2.4 * (self.phase_t + k * 0.25))
            x = mouth.x() - 34 * k_s - k * 30 * k_s
            y = mouth.y() - 44 * k_s - k * 12 * k_s + bob
            self._draw_icon(p, icon, QPointF(x, y), int(30 * k_s))
        if self.perf["n_total"] > MAX_SHOWN_ICONS:
            k = len(rest)
            x = mouth.x() - 34 * k_s - k * 30 * k_s
            y = mouth.y() - 44 * k_s - k * 12 * k_s
            f = QFont("Microsoft YaHei", max(7, int(9 * k_s)))
            f.setWeight(QFont.Weight.Bold)
            p.setFont(f)
            p.setPen(QPen(QColor(120, 90, 110, 230)))
            p.drawText(QPointF(x - 8, y + 22),
                       f"+{self.perf['n_total'] - MAX_SHOWN_ICONS}")

    def _draw_flying_icon(self, p: QPainter, motion: dict):
        idx = self._phase_idx or 0
        icon = self.perf["icons"][idx]
        u = tl.clamp01(self.phase_t / FLIGHT_DUR)
        mouth = self._anchor_now("mouth", motion)
        start = self.perf["drop_pos"]
        # 弧顶不越过窗口上边(至少留16px)
        arc = tl.clamp(0.0, 64.0, min(start.y(), mouth.y()) - 16.0)
        x = tl.lerp(start.x(), mouth.x(), u)
        y = tl.lerp(start.y(), mouth.y(), u) - arc * 4 * u * (1 - u)
        scale = tl.lerp(1.0, 0.30, tl.ease_in_quad(u))
        rot = 20 * math.sin(2 * math.pi * 2.5 * u)
        self._draw_icon(p, icon, QPointF(x, y),
                        int(44 * scale * self._scale), rot)
        if u < 0.98:
            self.particles.flight_trail(QPointF(x, y))

    def _draw_spitting_icons(self, p: QPainter, motion: dict):
        mouth = self._anchor_now("mouth", motion)
        failed = self._pf.failed_paths()
        shown_paths = self.perf["paths"][:MAX_SHOWN_ICONS]
        delay = 0.0
        for i, icon in enumerate(self.perf["icons"]):
            path = shown_paths[i]
            if path not in failed:
                continue
            u = tl.clamp01((self.phase_t - delay) / 0.42)
            if u <= 0:
                continue
            start = self.perf["drop_pos"]
            x = tl.lerp(mouth.x(), start.x(), tl.ease_out_quad(u))
            y = tl.lerp(mouth.y(), start.y(), tl.ease_out_quad(u)) \
                - 40 * 4 * u * (1 - u)
            scale = tl.lerp(0.30, 1.0, tl.ease_out_quad(u))
            rot = -25 * math.sin(2 * math.pi * 3 * u)
            self._draw_icon(p, icon, QPointF(x, y),
                            int(44 * scale * self._scale), rot)
            delay += 0.05

    def _draw_icon(self, p: QPainter, icon: QPixmap, pos: QPointF,
                   px: int, rot: float = 0.0):
        if px <= 2:
            return
        pm = icon.scaled(px, px, Qt.AspectRatioMode.KeepAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)
        p.save()
        p.translate(pos)
        p.rotate(rot)
        p.drawPixmap(QPointF(-pm.width() / 2, -pm.height() / 2), pm)
        p.restore()

    def _draw_zzz(self, p: QPainter, motion: dict):
        k_s = self._scale
        zz = self.idle.zzz_scale()          # P1-1:zzz动作时忽大忽小
        fx, fy = self.sprites.anchor("nap", "face")
        rect = self._sprite_rect("nap")
        base = QPointF(rect.left() + fx * rect.width(),
                       rect.top() + fy * rect.height())
        for i, (cycle, size0, dx) in enumerate([(3.2, 18, 8), (3.2, 13, 22)]):
            k = ((self._zzz_t + i * 1.6) % cycle) / cycle
            alpha = math.sin(math.pi * k) * 0.95
            if alpha <= 0.02:
                continue
            f = QFont("Microsoft YaHei",
                      max(7, int(size0 * k_s * (0.75 + 0.55 * k) * zz)))
            f.setWeight(QFont.Weight.Bold)
            x = base.x() + dx * k_s + 16 * k_s * k
            y = base.y() - 18 * k_s - 30 * k_s * k
            p.save()
            p.setOpacity(alpha)
            p.setFont(f)
            # 深粉描边(4方向偏移)再画白字,保证任何壁纸上都清晰
            p.setPen(QPen(QColor(206, 96, 134)))
            for off in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                p.drawText(QPointF(x + off[0], y + off[1]), "Z")
            p.setPen(QPen(QColor(255, 255, 255)))
            p.drawText(QPointF(x, y), "Z")
            p.restore()

    def _chew_bubble_text(self):
        """P1-8 咀嚼气泡:嚼到>500MB的大文件说"好大一坨";第一口按本单
        多数类说类型台词;未知类回退通用(无类型台词,与1.1.0一致)"""
        if not self.perf:
            return None
        food = self.perf.get("food") or {}
        sizes = food.get("sizes") or []
        idx = self._phase_idx or 0
        if idx < len(sizes) and sizes[idx] > food_mod.BIG_BITE_BYTES:
            return textsmod.pick(self.texts, "big_bite")
        if (food.get("kind") or "unknown") != "unknown" and idx == 0:
            key = f"food_{food['kind']}"
            if self.texts.get(key):
                return textsmod.pick(self.texts, key)
        return None

    def _draw_bubble(self, p: QPainter, motion: dict):
        # 常驻气泡
        text = None
        ph = self.phase
        if ph == PHASE_HOVER:
            text = textsmod.pick(self.texts, "hover_prompt")
        elif ph == PHASE_FLIGHT:
            text = textsmod.pick(self.texts, "flight_word")
        elif ph == PHASE_CHEW:
            text = self._chew_bubble_text()
        elif ph == PHASE_DIGEST:
            text = textsmod.pick(self.texts, "chew_wait")
        elif ph == PHASE_PAT:
            text = textsmod.pick(self.texts, "pat_after")
        elif ph == PHASE_BURP:
            n = self.perf["n_total"] if self.perf else 1
            text = textsmod.pick(self.texts, "burp_lines", n=n)
        elif ph in (PHASE_SPIT, PHASE_SHAKE):
            text = self._error_text()
        elif ph == PHASE_CHEAD:
            text = self._click_line or textsmod.pick(self.texts, "head_pat")
        elif ph == PHASE_TICKLE:
            text = self._click_line or textsmod.pick(self.texts, "belly_tickle")
        elif ph == PHASE_ROLL:
            text = self._click_line or textsmod.pick(self.texts, "roll_combo")
        elif ph == PHASE_WELCOME:
            stage = self._pf.welcome_stage()
            key = "welcome_line1" if stage <= 0 else "welcome_line2"
            text = textsmod.pick(self.texts, key)
        if text:
            anchor = self._bubble_anchor(motion)
            alpha = 1.0
            if ph == PHASE_BURP:
                u = self.phase_t / 0.55
                alpha = tl.clamp01(u / 0.2) * (1 - tl.clamp01((u - 0.8) / 0.2))
            bubble.draw_bubble(p, anchor, text, alpha=alpha,
                               bounds=QRectF(0, 0, self.win_w, self.win_h))
        # 闪现气泡(忙碌提示等)
        if self._flash_t >= 0:
            anchor = self._bubble_anchor(motion)
            alpha = tl.clamp01(self._flash_t / 0.15) * \
                (1 - tl.clamp01((self._flash_t - self._flash_dur + 0.2) / 0.2))
            bubble.draw_bubble(p, anchor, self._flash, alpha=alpha,
                               bounds=QRectF(0, 0, self.win_w, self.win_h))

    def _error_text(self) -> str:
        res = (self.perf or {}).get("result") or []
        fails = [r for r in res if not r["ok"]]
        total = len(self.perf["paths"]) if self.perf else 0
        if not fails:
            return textsmod.pick(self.texts, "error_none")
        first = fails[0]["err"].strip().splitlines()[-1][:36] if fails[0]["err"] else "未知原因"
        if len(fails) == total:
            return textsmod.pick(self.texts, "error_all", reason=first)
        return textsmod.pick(self.texts, "error_some", n=len(fails),
                             reason=first)

    def _bubble_anchor(self, motion: dict) -> QPointF:
        if motion["name"] == "nap":
            fx, fy = self.sprites.anchor("nap", "face")
            rect = self._sprite_rect("nap")
            return QPointF(rect.left() + fx * rect.width(),
                           rect.top() + fy * rect.height() * 0.2)
        head = self._anchor_now("head", motion)
        return QPointF(head.x() + 6, head.y() - 8)

    # ================= 闪现气泡 =================
    def flash(self, text: str, secs: float = 1.6):
        self._flash = text
        self._flash_t = 0.0
        self._flash_dur = secs

    # ================= 在场隐藏 + 隐身(P0-1/P1-9) =================
    def _presence_poll(self):
        """统一轮询:任一隐藏标志为真即藏,全部解除才恢复(restore 入口
        不会被另一方误触发)。手动隐身期间暂停全部检测;自动隐身期间
        暂停全屏检测、但继续轮询演示/勿扰信号以便感知解除。"""
        if not self._hwnd_val:
            return
        if not self._stealth:
            busy = self.phase != PHASE_NAP or self._drag_win_off is not None
            if self._presence_enabled and not self._auto_stealth:
                try:
                    hidden, _why = presence.should_hide(self._hwnd_val)
                except Exception:
                    hidden = False
                # 演出/拖动中不打断,回趴窝后下一轮再隐(P0-1 原语义)
                self._presence_hidden = bool(hidden) if not busy \
                    else self._presence_hidden and hidden
            if self._auto_stealth_enabled:
                auto = presence.presentation_active()
                self._auto_stealth = bool(auto) if not busy \
                    else self._auto_stealth and auto
            else:
                self._auto_stealth = False
        self._apply_visibility()
        self._tray_menu.update_tooltip()

    def _apply_visibility(self):
        """统一可见性入口(P1-9):手动隐身/自动隐身/在场隐藏任一为真即藏,
        全部解除才恢复;恢复时按吸附状态原位回归"""
        want_hidden = self._stealth or self._auto_stealth \
            or self._presence_hidden
        if want_hidden and self.isVisible():
            self._dock.stop_animation()
            self._dock.reset_linger()
            self.hide()
        elif not want_hidden and not self.isVisible():
            if self._dock.enabled and self._dock.edge is not None \
                    and self._dock.state == "peek":
                self.move(self._dock.target_pos("peek"))
            else:
                self.move(self._dock.clamped_home())
            self._dock.reset_linger()
            self.show()
            self._dock.apply_z_order()
            self._on_appear(False)   # 恢复可见=一次"出现":欢迎/问候(P1-7)

    def toggle_stealth(self) -> bool:
        """P1-9 手动隐身/恢复(托盘左键或菜单),不写入配置,重启恢复可见"""
        self._stealth = not self._stealth
        self._apply_visibility()
        self._tray_menu.update_tooltip()
        return self._stealth

    # ================= 测试钩子 =================
    def simulate_hover(self):
        self._wake()
        if self.phase == PHASE_NAP:
            self._enter_hover()

    def simulate_drop(self, paths, pos=None, force_fail=False):
        self._wake()
        if pos is None:
            pos = QPointF(self.win_w / 2, self.box_h / 2)
        self._pf.start(list(paths), QPointF(pos), force_fail)

    def grab_frame(self, path):
        return self.grab().save(path)

    # ================= Win32 =================
    def showEvent(self, ev):
        super().showEvent(ev)
        if not getattr(self, "_win32_done", False):
            self._win32_done = True
            self._apply_win32_exstyle()
            self._assert_topmost()
        if self._hwnd_val is None and sys.platform == "win32":
            self._hwnd_val = int(self.winId())

    def _apply_win32_exstyle(self):
        """不抢焦点:WS_EX_NOACTIVATE"""
        if sys.platform != "win32":
            return
        try:
            import ctypes
            hwnd = int(self.winId())
            GWL_EXSTYLE, WS_EX_NOACTIVATE = -20, 0x08000000
            user32 = ctypes.windll.user32
            style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE,
                                  style | WS_EX_NOACTIVATE)
        except Exception:
            pass

    def _assert_topmost(self, force=False):
        """重申置顶:其他置顶窗口(如宿主应用)可能压到素龙上面,定期夺回最顶。
        底缘peek(藏在任务栏后)时跳过——除非force(用户正在交互)"""
        dock = getattr(self, "_dock", None)
        if dock is not None and dock.z_order_hidden and not force:
            return
        if sys.platform != "win32":
            return
        try:
            import ctypes
            hwnd = int(self.winId())
            HWND_TOPMOST = ctypes.c_void_p(-1)
            SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE = 0x1, 0x2, 0x10
            ctypes.windll.user32.SetWindowPos(
                hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)
        except Exception:
            pass

    def _set_not_topmost(self):
        """降到置顶层之下(底缘peek时滑入任务栏后面,不遮挡任务栏)"""
        if sys.platform != "win32":
            return
        try:
            import ctypes
            hwnd = int(self.winId())
            HWND_NOTOPMOST = ctypes.c_void_p(-2)
            SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE = 0x1, 0x2, 0x10
            ctypes.windll.user32.SetWindowPos(
                hwnd, HWND_NOTOPMOST, 0, 0, 0, 0,
                SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)
        except Exception:
            pass

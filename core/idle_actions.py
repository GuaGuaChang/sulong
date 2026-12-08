# -*- coding: utf-8 -*-
"""待机小动作池(P1-1):nap 态每隔 15~40s 随机播放一个零素材微动作,
让"趴着睡觉"有生命感。全部动作用变换实现(缩放/旋转/位移),不打断
吸附节奏与在场隐藏——只在"完全可见的趴窝"状态下运行,任何演出/拖动/
投喂悬停立即中止,回到趴窝后重新计时。

动作清单(权重可配):
  breath  深呼吸(缩放脉动,幅度~1.5%)
  zzz     Zzz 气泡忽大忽小(只调 Zzz 字号节奏)
  wiggle  耳朵/尾巴小角度摆动(整体小角度旋转)
  stretch 伸懒腰(先压扁再拉长)+ 一次气泡呓语
  toast   加餐啃吐司(切换到 eat_toast 精灵,复用已画好未加载的素材)

时间相关逻辑不依赖真实时钟:窗口每帧调 tick(dt) 喂入真实 dt,测试可以
用任意小步长快进。随机源用独立的 random.Random,测试可注入种子。
"""
import math
import random

from anim import timeline as tl
from core import texts as texts_mod

# 各动作时长(s)与幅度——演出类参数,与 CHEW_DUR/FLIGHT_DUR 同级常量
ACTION_DUR = {
    "breath": 2.6, "zzz": 2.8, "wiggle": 1.9, "stretch": 2.6, "toast": 2.2,
}
STRETCH_MURMUR_AT = 0.42      # 伸懒腰呓语在动作进度该比例时触发一次
TOAST_SPRITE = "eat_toast"    # 加餐动作使用的精灵(assets/dragon/eat_toast.png)

# 动作出现顺序记录的起始标记(测试钩子用):player.action_log


class IdlePlayer:
    """nap 态微动作调度器。窗口每帧调用 tick(dt)。"""

    def __init__(self, win):
        self.win = win
        self.rng = random.Random()
        self.enabled = True
        self.next_in = 0.0        # 距下次小动作的倒计时(s)
        self.current = None       # {"name","t"}
        self.action_log = []      # 已播放动作名(测试观察用)
        self._murmur_fired = False
        self._arm()

    # ---------- 配置 ----------
    def _params(self) -> dict:
        cfg = self.win.cfg.get("idle_actions") or {}
        d = cfg if isinstance(cfg, dict) else {}
        return {
            "enabled": d.get("enabled", True),
            "interval_min": float(d.get("interval_min", 15.0)),
            "interval_max": float(d.get("interval_max", 40.0)),
            "weights": d.get("weights") or {
                "breath": 3.0, "zzz": 3.0, "wiggle": 3.0,
                "stretch": 1.2, "toast": 1.0},
        }

    def _arm(self):
        """按配置掷出下次播放倒计时;interval 非法(下限>上限/≤0)时钳制。"""
        p = self._params()
        lo = max(0.5, min(p["interval_min"], p["interval_max"]))
        hi = max(lo, p["interval_max"])
        self.next_in = self.rng.uniform(lo, hi)

    # ---------- 状态 ----------
    @property
    def active(self) -> bool:
        return self.current is not None

    def _eligible(self) -> bool:
        """只在"完全可见的趴窝"播放:演出中/拖动中/拖着文件悬停/
        在场隐藏/贴边藏起(peek)/滑入滑出动画中一律不播。"""
        w = self.win
        if not self.enabled or not self._params()["enabled"]:
            return False
        if w.phase != "nap":
            return False
        if not w.isVisible() or w._presence_hidden:
            return False
        if w._drag_win_off is not None or w._dock.drag_active:
            return False
        dock = w._dock
        if dock.enabled and (dock.state == "peek" or dock.is_animating()):
            return False
        return True

    # ---------- 主循环 ----------
    def tick(self, dt: float):
        if not self._eligible():
            if self.current:
                self._end_action()
            return
        if self.current is None:
            self.next_in -= dt
            if self.next_in <= 0:
                self._start_action(self._pick())
            return
        self.current["t"] += dt
        name = self.current["name"]
        u = self.current["t"] / ACTION_DUR[name]
        # 伸懒腰呓语:进度到点冒一次气泡(P1-4:台词走 texts.json 的
        # idle_murmur 键,自定义台词包可改)
        if name == "stretch" and not self._murmur_fired \
                and u >= STRETCH_MURMUR_AT:
            self._murmur_fired = True
            lines = getattr(self.win, "texts", {}).get("idle_murmur") or []
            if lines:
                self.win.flash(texts_mod.fmt(self.rng.choice(lines)), 1.6)
        if u >= 1.0:
            self._end_action()

    # ---------- 选动作 ----------
    def _pick(self) -> str:
        weights = self._params()["weights"]
        items = [(k, float(v)) for k, v in (weights or {}).items()
                 if k in ACTION_DUR and float(v) > 0]
        if not items:                    # 配置坏掉时回退内置清单
            items = [("breath", 1.0), ("zzz", 1.0), ("wiggle", 1.0)]
        total = sum(v for _, v in items)
        x = self.rng.uniform(0, total)
        for k, v in items:
            x -= v
            if x <= 0:
                return k
        return items[-1][0]

    # ---------- 起止 ----------
    def _start_action(self, name: str):
        self.current = {"name": name, "t": 0.0}
        self._murmur_fired = False
        self.action_log.append(name)
        if name == "toast":
            # 精灵切换:借演出状态机的交叉淡入记录旧姿态
            m = self.win._sprite_motion()
            self.win._pf.xfade_from = {"name": m["name"], "t": 0.0}

    def _end_action(self):
        if self.current and self.current["name"] == "toast":
            self.win._pf.xfade_from = {"name": TOAST_SPRITE, "t": 0.0}
        self.current = None
        self._arm()

    def abort(self):
        """强制中止(演出/交互入口可调);下一次倒计时重新掷。"""
        if self.current:
            self._end_action()
        else:
            self._arm()

    # ---------- 绘制接口 ----------
    def motion(self):
        """动作进行中返回精灵变换 dict(name/rot/sx/sy/y),否则 None。
        所有变换带一点基础呼吸,让动作衔接更自然。"""
        if not self.current:
            return None
        name = self.current["name"]
        u = tl.clamp01(self.current["t"] / ACTION_DUR[name])
        env = math.sin(math.pi * u)                     # 平滑进出包络
        br = math.sin(2 * math.pi * u * 1.5)
        base_sx = 1 - 0.006 * br
        base_sy = 1 + 0.009 * br
        m = {"name": "nap", "rot": 0.0, "sx": base_sx, "sy": base_sy, "y": 0.0}
        if name == "breath":
            # 深呼吸:一次半的呼吸循环,幅度略大于趴窝呼吸
            s = math.sin(2 * math.pi * u * 1.5) * env
            m["sx"] = 1 - 0.010 * s
            m["sy"] = 1 + 0.015 * s
        elif name == "wiggle":
            # 耳朵/尾巴小角度摆动:整体小角度旋转
            m["rot"] = 2.2 * math.sin(2 * math.pi * u * 3) * env
        elif name == "stretch":
            # 伸懒腰:先压扁再拉长再收回
            if u < 0.35:
                k = tl.ease_in_out_quad(u / 0.35)
                m["sy"] = 1 - 0.08 * k
                m["sx"] = 1 + 0.05 * k
            elif u < 0.75:
                k = tl.ease_in_out_quad((u - 0.35) / 0.40)
                m["sy"] = (1 - 0.08) + (0.08 + 0.08) * k
                m["sx"] = (1 + 0.05) - (0.05 + 0.03) * k
            else:
                k = tl.ease_in_out_quad((u - 0.75) / 0.25)
                m["sy"] = 1.08 - 0.08 * k
                m["sx"] = 0.97 + 0.03 * k
            m["y"] = -4.0 * env
        elif name == "toast":
            # 加餐:切到啃吐司精灵,轻轻颠两下
            m["name"] = TOAST_SPRITE
            m["y"] = (-2.0 - 1.5 * math.sin(2 * math.pi * u * 2.5)) * env
            m["sy"] = base_sy * (1 + 0.010 * math.sin(2 * math.pi * u * 5))
        return m

    def zzz_scale(self) -> float:
        """Zzz 气泡节奏因子(1.0 = 默认节奏);zzz 动作时忽大忽小。"""
        if self.current and self.current["name"] == "zzz":
            u = tl.clamp01(self.current["t"] / ACTION_DUR["zzz"])
            env = math.sin(math.pi * u)
            return 1.0 + 0.45 * math.sin(2 * math.pi * u * 2) * env
        return 1.0

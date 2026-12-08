# -*- coding: utf-8 -*-
"""演出状态机(ENG-1 从 pet_window 拆出,纯重构行为不变):
nap -> hover -> flight/chew -> swallow -> (digest_wait) -> pat -> burp -> nap
删除失败时: swallow -> spit(吐回) -> shake(摇头)。

Performance 持有窗口反引用:锚点换算/粒子/气泡仍在窗口侧,
本模块只负责"阶段"的推进、副作用与收尾。
"""
import math
import os

from PySide6.QtCore import QPointF, QTimer

from anim import timeline as tl
from core import sounds
from core import texts as textsmod
from core.deleter import TrashWorker, drive_is_fixed
from core.food import chew_duration, profile as food_profile
from core.icon_fetch import file_icon, icon_colors

PHASE_NAP = "nap"
PHASE_HOVER = "hover"
PHASE_FLIGHT = "flight"
PHASE_CHEW = "chew"
PHASE_SWALLOW = "swallow"
PHASE_DIGEST = "digest_wait"
PHASE_PAT = "pat"
PHASE_BURP = "burp"
PHASE_SPIT = "spit"
PHASE_SHAKE = "shake"
# 单击互动(P0-6)
PHASE_CHEAD = "click_head"   # 摸头:复用pat精灵+爱心
PHASE_TICKLE = "tickle"      # 挠痒痒:身体抖动
PHASE_ROLL = "roll"          # 连击彩蛋:打滚+星星
# 首次欢迎(P1-7):举"欢迎光临"牌,两句话两个子相
PHASE_WELCOME = "welcome"

WELCOME_L1_DUR = 2.8         # 第一句("我是素龙~…")时长
WELCOME_L2_DUR = 2.2         # 第二句("点我的头可以摸摸~")时长

MAX_SHOWN_ICONS = 5
FLIGHT_DUR, CHEW_DUR = 0.24, 0.38
XFADE = 0.18          # 精灵切换交叉淡入时长(自然过渡)


class Performance:
    """演出状态机控制器。窗口通过属性 phase/phase_t/perf 对外暴露状态。"""

    def __init__(self, win):
        self.win = win
        self.phase = PHASE_NAP
        self.phase_t = 0.0
        self._phase_dur = None
        self._phase_idx = None
        self._seq = []           # 后续阶段 [{"name","dur","idx"}]
        self._phase_fired = {}
        self.xfade_from = None   # 交叉淡入的旧精灵 {"name","t"}
        self._prev_chew_sq = 0.0

        # 演出数据 dict: icons/paths/colors/drop_pos/result...
        self.perf = None
        self._trash = None

    # ================= 主循环钩子(原 _tick 的演出部分) =================
    def tick(self, dt: float):
        self.phase_t += dt
        if self.xfade_from is not None:
            self.xfade_from["t"] += dt
            if self.xfade_from["t"] >= XFADE:
                self.xfade_from = None
        self._side_effects(dt)
        if self._phase_dur is not None and self.phase_t >= self._phase_dur:
            if self._seq:
                nxt = self._seq.pop(0)
                self.enter_phase(nxt["name"], nxt["dur"], nxt.get("idx"))
            else:
                self.enter_phase(PHASE_NAP, None)

    def enter_phase(self, name: str, dur, idx=None):
        if name != self.phase:
            # 精灵切换:记录旧精灵做交叉淡入淡出
            motion = self.win._sprite_motion()
            self.xfade_from = {"name": motion["name"], "t": 0.0}
        self.phase = name
        self.phase_t = 0.0
        self._phase_fired = {}
        self._phase_dur = dur
        self._phase_idx = idx

    def _fire_once(self, key: str) -> bool:
        if self._phase_fired.get(key):
            return False
        self._phase_fired[key] = True
        return True

    # ================= 阶段副作用(原 _phase_side_effects) =================
    def _side_effects(self, dt):
        win = self.win
        ph = self.phase
        if ph == PHASE_HOVER and self.phase_t > 0.4:
            # 期待的小闪光,每0.45s一颗
            if self.phase_t % 0.45 < dt:
                m = win._sprite_motion()
                head = win._anchor_now("head", m)
                win.particles.hover_sparkle(QPointF(head.x(), head.y() + 26))
        elif ph == PHASE_CHEW:
            m = win._sprite_motion()
            mouth = win._anchor_now("mouth", m)
            dur = self.chew_dur_now()
            sq = tl.pulse(tl.clamp01(self.phase_t / dur), 2.6)
            if self._prev_chew_sq > 0.92 >= sq and self.phase_t > 0.04:
                colors = self.perf["colors"][self._phase_idx] if self.perf else []
                win.particles.crumbs(mouth, colors, n=3)
                win._play_sound("chew")      # P1-6:每口"咔嚓"
            self._prev_chew_sq = sq
        elif ph == PHASE_PAT:
            m = win._sprite_motion()
            belly = win._anchor_now("belly", m)
            if self._fire_once("heart_first"):
                win.particles.hearts(belly, n=2)
            win._heart_t += dt
            if win._heart_t >= 0.18:
                win._heart_t = 0.0
                win.particles.hearts(belly, n=1)
        elif ph == PHASE_BURP:
            if self._fire_once("burp_fx"):
                m = win._sprite_motion()
                mouth = win._anchor_now("mouth", m)
                n = len(self.perf["paths"]) if self.perf else 1
                scale = 1.0 + 0.18 * max(0, n - 1)
                scale = min(scale, 1.7)
                win.particles.burp_mist(mouth, scale)
                win.particles.stars(mouth, n=2 + min(3, n // 2), scale=scale)
                win._play_sound("burp")      # P1-6:打嗝
        elif ph == PHASE_SWALLOW:
            if self._fire_once("check_result"):
                win._play_sound("swallow")   # P1-6:吞咽
                self._resolve_result_at_swallow()
        elif ph == PHASE_CHEAD:
            # 摸头:爱心从头顶飘出
            if self._fire_once("purr_fx"):
                win._play_sound("purr")      # P1-6:摸头呼噜
            if self.phase_t % 0.3 < dt:
                m = win._sprite_motion()
                head = win._anchor_now("head", m)
                win.particles.hearts(QPointF(head.x(), head.y() + 20), n=1)
        elif ph == PHASE_TICKLE:
            # 挠痒痒(P0-6演出)+音效(P1-6)
            if self._fire_once("tickle_fx"):
                win._play_sound("tickle")
        elif ph == PHASE_ROLL:
            # 打滚彩蛋:入场撒一把星星
            if self._fire_once("roll_stars"):
                win.particles.stars(QPointF(win._anchor_now("belly",
                                                            win._sprite_motion())), n=5)
                win._play_sound("roll")      # P1-6:打滚彩蛋

    def _resolve_result_at_swallow(self):
        """吞咽前看删除结果:成功->摸肚子打嗝;失败->吐回;没回来->先嚼着等"""
        if self.perf is None:
            self._seq = [{"name": PHASE_PAT, "dur": 0.55},
                         {"name": PHASE_BURP, "dur": 0.55}]
            return
        if self.perf["result"] is None:
            self._seq = [{"name": PHASE_DIGEST, "dur": None}]
        elif self.failed_paths():
            self._seq = [{"name": PHASE_SPIT, "dur": 0.55},
                         {"name": PHASE_SHAKE, "dur": 0.35}]
        else:
            self._seq = [{"name": PHASE_PAT, "dur": 0.55},
                         {"name": PHASE_BURP, "dur": 0.55}]

    def failed_paths(self) -> set:
        res = (self.perf or {}).get("result") or []
        return {r["path"] for r in res if not r["ok"]}

    def chew_dur_now(self) -> float:
        """当前正在嚼的这一口的时长(P1-8 按画像变化;无演出时用通用值)"""
        if self.perf and self._phase_idx is not None:
            durs = self.perf.get("chew_durs")
            if durs and 0 <= self._phase_idx < len(durs):
                return durs[self._phase_idx]
        return CHEW_DUR

    def on_trash_result(self, results: list):
        if self.perf is not None:
            self.perf["result"] = results
        if self.phase == PHASE_DIGEST:
            if self.failed_paths():
                self._seq = [{"name": PHASE_SPIT, "dur": 0.55},
                             {"name": PHASE_SHAKE, "dur": 0.35}]
            else:
                self._seq = [{"name": PHASE_PAT, "dur": 0.55},
                             {"name": PHASE_BURP, "dur": 0.55}]
            self.enter_phase(PHASE_DIGEST, 0.25)  # 收尾一下再继续
        elif self.phase == PHASE_SWALLOW:
            # 竞态:结果恰好在吞咽期间到达(吞咽首帧已检查过一次)——
            # 直接更新后续序列,吞咽结束自然接上,否则会卡死在digest
            if self.failed_paths():
                self._seq = [{"name": PHASE_SPIT, "dur": 0.55},
                             {"name": PHASE_SHAKE, "dur": 0.35}]
            else:
                self._seq = [{"name": PHASE_PAT, "dur": 0.55},
                             {"name": PHASE_BURP, "dur": 0.55}]

    # ================= 首次欢迎演出(P1-7) =================
    def start_welcome(self):
        """首次启动演出:welcome精灵两句台词,播完回趴窝。"""
        self._seq = [{"name": PHASE_WELCOME, "dur": WELCOME_L2_DUR}]
        self.enter_phase(PHASE_WELCOME, WELCOME_L1_DUR)

    def welcome_stage(self) -> int:
        """当前在第几句(0=第一句,1=第二句;-1=不在欢迎演出)"""
        if self.phase != PHASE_WELCOME:
            return -1
        return 0 if self._seq else 1

    # ================= 拖入演出入口(原 _start_performance) =================
    def start(self, paths: list, drop_pos: QPointF, force_fail=False):
        # QUrl.toLocalFile()给的是正斜杠路径;加\\?\前缀后Windows只认反斜杠,
        # send2trash会报"找不到文件" -> 统一normpath成反斜杠
        paths = [os.path.normpath(p) for p in paths if p]
        if not paths:
            return
        self.win._touch_interact()   # 投喂算交互(P1-7 久别判定)
        sounds.stop_all()            # P1-6:新投喂打断演出时清掉尾音
        # 安全闸:U盘/网络盘可能没有回收站,send2trash会真删——整单拒收
        if not force_fail and any(not drive_is_fixed(p) for p in paths):
            self.enter_phase(PHASE_NAP, None)
            self.win.flash(textsmod.pick(self.win.texts, "reject_usb"))
            return
        icons = [file_icon(p) for p in paths]
        shown = icons[:MAX_SHOWN_ICONS]
        colors = [icon_colors(ic) for ic in shown]
        # P1-8 食料画像:类型/大小/逐口咀嚼时长
        prof = food_profile(paths, self.win.cfg)
        chew_durs = [chew_duration(s, CHEW_DUR) for s in prof["sizes"]]
        self.perf = {
            "paths": paths,
            "icons": shown,
            "colors": colors,
            "n_total": len(paths),
            "drop_pos": QPointF(drop_pos),
            "result": None,
            "force_fail": force_fail,
            "food": prof,
            "chew_durs": chew_durs,
        }
        if force_fail:
            fake = [{"path": p, "ok": False, "err": "文件被占用啦 (测试)"} for p in paths]
            QTimer.singleShot(120, lambda: self.on_trash_result(fake))
        else:
            self._trash = TrashWorker(paths)
            self._trash.finished.connect(self.on_trash_result)
            self._trash.start()

        seq = []
        for i in range(len(shown)):
            seq.append({"name": PHASE_FLIGHT, "dur": FLIGHT_DUR, "idx": i})
            # P1-8:咀嚼时长按该口文件大小变化(大文件多嚼,小文件快嚼)
            seq.append({"name": PHASE_CHEW, "dur": chew_durs[i], "idx": i})
        seq.append({"name": PHASE_SWALLOW, "dur": 0.20})
        first = seq.pop(0)     # 第一项作为当前阶段,避免首飞播两遍
        self._seq = seq
        self.enter_phase(first["name"], first["dur"], first.get("idx"))

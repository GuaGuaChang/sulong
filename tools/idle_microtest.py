# -*- coding: utf-8 -*-
"""微测试:P1-1 待机小动作池(offscreen平台)
调度/时长/幅度由 tick(dt) 直接驱动,时钟可注入,不靠真实等待:
  1. 调度:倒计时归零才起动作;起动作后倒计时重掷
  2. 模拟5分钟:至少3种不同微动作,次数在间隔上限/下限推得范围内
  3. 各动作:幅度在界内;toast 切精灵;stretch 呓语恰一次;zzz 调 Zzz 节奏
  4. 打断:演出(hover)立即中止;回趴窝后重新计时再播
  5. 抑制:在场隐藏/贴边藏起(peek)时不播
  6. fps联动:动作进行中 _idle_now()==False(16ms),结束回 True
  7. 配置边界:缺键回退默认/interval 非法钳制/权重空回退/呓语空不冒泡/
     enabled=False 全停
"""
import io
import os
import sys
import tempfile
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication

from core.idle_actions import ACTION_DUR, STRETCH_MURMUR_AT
from core.pet_window import ACTIVE_MS, IDLE_MS, PetWindow, PHASE_NAP

app = QApplication.instance() or QApplication(sys.argv)
SEED = 20261208
fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


def fresh_win(idle_enabled=True):
    w = PetWindow(enable_presence=False, enable_dock=False,
                  enable_idle=idle_enabled, enable_greetings=False)
    w.show()
    app.processEvents()
    w.idle.rng.seed(SEED)
    return w


def drive(player, seconds, dt=1 / 30.0):
    """直接快进驱动 idle.tick(dt)(phase=nap,窗口可见)"""
    for _ in range(int(round(seconds / dt))):
        player.tick(dt)


# ---- 1. 调度:倒计时归零才起动作 ----
win = fresh_win()
p = win.idle
p.next_in = 1.0
drive(p, 0.9)
check("倒计时未归零不起动作", not p.active and p.action_log == [])
drive(p, 0.5)
check("倒计时归零起动作", p.active and p.action_log)
p.abort()          # 结束动作 -> 重掷倒计时(播放中不重掷,结束才重掷)
check("动作结束后倒计时已重掷", p.next_in >= 0.5 and not p.active)

# ---- 2. 模拟5分钟:至少3种不同微动作 ----
win2 = fresh_win()
p2 = win2.idle
p2.action_log.clear()
drive(p2, 300.0)
kinds = set(p2.action_log)
# 间隔15~40s -> 300s内期望 8~21 次(边界放宽到 5~25)
check(f"5分钟内动作次数在范围内({len(p2.action_log)}次)",
      5 <= len(p2.action_log) <= 25)
check(f"5分钟内至少3种不同微动作({sorted(kinds)})", len(kinds) >= 3)
# 截止时刻可能恰好落在动作播放中:再驱动几秒让最后一个动作自然播完
for _ in range(int(round(6.0 * 30))):
    if not p2.active:
        break
    p2.tick(1 / 30.0)
check("模拟结束仍回趴窝(状态不残留)", win2.phase == PHASE_NAP
      and not p2.active)

# ---- 3. 各动作幅度/精灵/呓语/Zzz ----
for name in ("breath", "wiggle", "stretch", "toast", "zzz"):
    w3 = fresh_win()
    p3 = w3.idle
    p3._start_action(name)
    ok_bounds = True
    saw_zzz = saw_toast = False
    steps = int(round(ACTION_DUR[name] * 30))
    for _ in range(steps):
        p3.tick(1 / 30.0)
        m = w3._sprite_motion()
        if not (-3.0 <= m["rot"] <= 3.0 and 0.80 <= m["sx"] <= 1.20
                and 0.80 <= m["sy"] <= 1.20 and -8.0 <= m["y"] <= 2.0):
            ok_bounds = False
        saw_zzz = saw_zzz or abs(w3.idle.zzz_scale() - 1.0) > 0.05
        saw_toast = saw_toast or m["name"] == "eat_toast"
    check(f"[{name}] 动作期间幅度在界内", ok_bounds)
    check(f"[{name}] 动作播完回趴窝(无残留)", not p3.active
          and w3._sprite_motion()["name"] == "nap")
    if name == "toast":
        check("[toast] 切换到啃吐司精灵", saw_toast)
    if name == "zzz":
        check("[zzz] Zzz节奏被调制", saw_zzz)

# stretch 呓语恰一次(挂计数钩子)
w3c = fresh_win()
calls = []
orig_flash = w3c.flash
w3c.flash = lambda text, secs=1.6: (calls.append(text), orig_flash(text, secs))
w3c.idle._start_action("stretch")
drive(w3c.idle, ACTION_DUR["stretch"] + 0.1)
check("[stretch] 呓语恰好冒一次", len(calls) == 1 and calls[0])

# toast 渲染冒烟:中途抓帧不崩
w3b = fresh_win()
w3b.idle._start_action("toast")
w3b.idle.tick(0.3)
app.processEvents()
tmp = Path(tempfile.mkdtemp()) / "toast_frame.png"
check("[toast] 中途抓帧渲染不崩", w3b.grab_frame(str(tmp)) and tmp.exists())

# ---- 4. 打断:演出立即中止,回趴窝后重新计时 ----
w4 = fresh_win()
p4 = w4.idle
p4._start_action("stretch")
w4.simulate_hover()
app.processEvents()
p4.tick(1 / 30.0)
check("演出(hover)中动作立即中止", not p4.active)
w4._enter_phase(PHASE_NAP, None)
app.processEvents()
p4.next_in = 0.2
drive(p4, 0.5)
check("回趴窝后按新倒计时再播", p4.active)

# ---- 5. 抑制:在场隐藏/贴边藏起不播 ----
w5 = fresh_win()
p5 = w5.idle
w5._presence_hidden = True
p5.next_in = 0.01
drive(p5, 3.0)
check("在场隐藏时不播", p5.action_log == [] and not p5.active)
w5._presence_hidden = False
w5._dock.enabled = True
w5._dock.state = "peek"
drive(p5, 3.0)
check("贴边藏起(peek)时不播", p5.action_log == [] and not p5.active)
w5._dock.state = "free"
p5.next_in = 0.01
drive(p5, 0.5)
check("恢复可见后恢复播放", p5.active or p5.action_log)

# ---- 6. fps联动 ----
w6 = fresh_win()
p6 = w6.idle
w6._timer.setInterval(IDLE_MS)
check("趴窝空闲态判空闲", w6._idle_now())
p6._start_action("breath")
check("小动作进行中判非空闲", not w6._idle_now())
w6._tick()
check("小动作进行中定时器恢复16ms", w6._timer.interval() == ACTIVE_MS)
p6.abort()
check("动作结束回空闲判定", w6._idle_now())

# ---- 7. 配置边界 ----
w7 = fresh_win()
w7.cfg["idle_actions"] = {"enabled": True, "interval_min": 60.0,
                          "interval_max": 10.0, "weights": {},
                          "murmur_lines": []}
w7.idle._arm()
check("interval非法(下限>上限)钳制不炸", 0.5 <= w7.idle.next_in < 10 ** 6)
w7.idle.next_in = 0.01
picked = set()
for _ in range(40):
    picked.add(w7.idle._pick())
check("weights空对象回退默认5种", picked == {"breath", "zzz", "wiggle",
                                      "stretch", "toast"})
w7.cfg["idle_actions"] = {"enabled": True, "weights": {"foo": 1.0}}
picked2 = set()
for _ in range(40):
    picked2.add(w7.idle._pick())
check("权重全是未知键回退内置清单", picked2.issubset({"breath", "zzz", "wiggle"})
      and picked2)
w7.texts["idle_murmur"] = []
w7.idle._start_action("stretch")
drive(w7.idle, ACTION_DUR["stretch"] + 0.1)
check("呓语清单为空不冒泡不炸", w7.idle.current is None
      and w7._sprite_motion()["name"] == "nap")
# 呓语台词走 texts.json(P1-4):自定义键生效
w7.texts["idle_murmur"] = ["测试呓语一句"]
calls7 = []
w7.flash = lambda text, secs=1.6: calls7.append(text)
w7.idle._start_action("stretch")
drive(w7.idle, ACTION_DUR["stretch"] + 0.1)
check("呓语取自texts.json键", calls7 == ["测试呓语一句"])
w7.cfg["idle_actions"] = {"enabled": False}
w7.idle.abort()
w7.idle.action_log.clear()
w7.idle.next_in = 0.01
drive(w7.idle, 3.0)
check("enabled=False全停", w7.idle.action_log == [] and not w7.idle.active)

# 缺 idle_actions 键回退默认
w8 = fresh_win()
del w8.cfg["idle_actions"]
check("缺配置键回退默认(可调度)", w8.idle._params()["enabled"] is True
      and w8.idle._params()["interval_min"] == 15.0)

print()
print("[idle_microtest] %s" % ("ALL PASS" if not fails else f"{len(fails)} FAIL"))
sys.exit(0 if not fails else 1)

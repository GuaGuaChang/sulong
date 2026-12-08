# -*- coding: utf-8 -*-
"""微测试:P0-2 空闲降帧(offscreen平台)
1. nap空闲态自动降到 IDLE_MS(≈15fps);投喂/拖入立即恢复 ACTIVE_MS(16ms);
2. CPU对比:同为趴窝,强制16ms 与 自适应66ms 的进程CPU时间率,
   降帧后应显著更低(验收:nap态CPU明显下降、交互无迟滞)。
"""
import io
import os
import sys
import tempfile
import time
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from core.pet_window import ACTIVE_MS, IDLE_MS, PetWindow, PHASE_NAP

app = QApplication.instance() or QApplication(sys.argv)
win = PetWindow(enable_presence=False, enable_dock=True,
                  enable_greetings=False)
win.show()
app.processEvents()
fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


def settle_idle(seconds):
    """让窗口静置到空闲态(粒子清空、回到nap)"""
    t0 = time.time()
    while time.time() - t0 < seconds:
        app.processEvents()
        time.sleep(0.01)
        if win.phase == PHASE_NAP and not win.particles.items:
            pass


def cpu_rate(seconds):
    t0 = time.process_time()
    w0 = time.perf_counter()
    while time.perf_counter() - w0 < seconds:
        app.processEvents()
        time.sleep(0.005)
    return (time.process_time() - t0) / (time.perf_counter() - w0)


# ---- 1. 空闲自动降帧 ----
settle_idle(1.5)
check("空闲态自动降帧到IDLE_MS", win._timer.interval() == IDLE_MS)

# ---- 2. 交互立即恢复16ms ----
win.simulate_hover()
check("交互立即恢复ACTIVE_MS", win._timer.interval() == ACTIVE_MS)
# 拖离回睡,再静置降帧
from PySide6.QtCore import QPointF
from PySide6.QtGui import QDragLeaveEvent
from core import sounds as _snd
_snd.set_backend(lambda p: None, lambda: None)   # 测试静音
app.sendEvent(win, QDragLeaveEvent())
settle_idle(1.0)
check("演出结束回到空闲降帧", win._timer.interval() == IDLE_MS)

# ---- 3. CPU前后对比(趴窝态):A/B交替3轮取和,抗后台负载噪声 ----
base_sum = idle_sum = 0.0
for i in range(3):
    win._idle_now = lambda: False          # 强制全速16ms(模拟旧行为)
    win._timer.setInterval(ACTIVE_MS)
    settle_idle(0.3)
    base_sum += cpu_rate(1.0)
    del win._idle_now                      # 恢复自适应空闲
    settle_idle(0.5)
    idle_sum += cpu_rate(1.0)
base, idle = base_sum / 3, idle_sum / 3
print(f"CPU占用率(3轮均值): 全速16ms基线 {base*100:.2f}%  ->  "
      f"空闲降帧66ms {idle*100:.2f}%")
check("降帧后CPU显著下降(降幅>50%)", idle < base * 0.5)

# ---- 4. 投喂链路无迟滞(降帧态下投喂立刻响应) ----
tmp = Path(tempfile.mkdtemp(prefix="sulong_fps_"))
feed = tmp / "t.txt"
feed.write_text("x", encoding="utf-8")
settle_idle(0.5)
t0 = time.perf_counter()
win.simulate_drop([str(feed)])
check("降帧态投喂立即进入演出", win.phase != PHASE_NAP
      and win._timer.interval() == ACTIVE_MS)
t0 = time.perf_counter()
while time.perf_counter() - t0 < 8.0 and win.phase != PHASE_NAP:
    app.processEvents()
    time.sleep(0.005)
check("投喂演出完成回趴窝", win.phase == PHASE_NAP)
check("文件进回收站", not feed.exists())
# 等嗝雾等残余粒子自然消亡(寿命最长~1.2s)后再验证重新降帧
t0 = time.perf_counter()
while time.perf_counter() - t0 < 3.0 and win._timer.interval() != IDLE_MS:
    app.processEvents()
    time.sleep(0.01)
check("演出完重新降帧", win._timer.interval() == IDLE_MS)
try:
    tmp.rmdir()
except OSError:
    pass

print()
print("[fps_microtest] %s" % ("ALL PASS" if not fails else f"{len(fails)} FAIL"))
sys.exit(0 if not fails else 1)

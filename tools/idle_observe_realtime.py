# -*- coding: utf-8 -*-
"""P1-1 功能观察:真实时钟跑5分钟,统计真实定时器驱动下的小动作种类。
验收要求:5分钟内至少3种不同微动作;截图留证 assets/report/idle_observation/
(一次性功能验收脚本,不进回归套件;回归用 tools/idle_microtest.py 的注入时钟)
"""
import io
import os
import sys
import time
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication

from core.pet_window import PetWindow, PHASE_NAP

app = QApplication.instance() or QApplication(sys.argv)
win = PetWindow(enable_presence=False, enable_dock=False,
                  enable_idle=True, enable_greetings=False)
win.show()
app.processEvents()

outdir = Path(__file__).resolve().parent.parent / "assets" / "report" \
    / "idle_observation"
outdir.mkdir(parents=True, exist_ok=True)

DURATION = 300.0
t0 = time.perf_counter()
seen_at = 0
shots = 0
pending_shot = None
while time.perf_counter() - t0 < DURATION:
    app.processEvents()
    time.sleep(0.01)
    log = win.idle.action_log
    if len(log) > seen_at:
        seen_at = len(log)
        print(f"[{time.perf_counter()-t0:6.1f}s] 动作#{seen_at}: {log[-1]}")
        pending_shot = (log[-1], 0.5)   # 动作中段截图
    if pending_shot is not None:
        pending_shot = (pending_shot[0], pending_shot[1] - 0.01)
        if pending_shot[1] <= 0 and win.idle.active:
            shots += 1
            f = outdir / f"action_{pending_shot[0]}_{shots}.png"
            win.grab_frame(str(f))
            pending_shot = None

kinds = set(win.idle.action_log)
print()
print(f"5分钟真实观察: 共{len(win.idle.action_log)}次, "
      f"种类={sorted(kinds)}, 截图{shots}张")
ok = len(kinds) >= 3 and win.phase == PHASE_NAP
print("[idle_observe_realtime] %s" % ("PASS" if ok else "FAIL"))
sys.exit(0 if ok else 1)

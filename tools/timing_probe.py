# -*- coding: utf-8 -*-
"""临时诊断:量测演出链各阶段的实际墙钟耗时(对照期望值)"""
import io
import os
import sys
import tempfile
import time
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from core.pet_window import PetWindow

app = QApplication(sys.argv)
win = PetWindow(enable_presence=False, enable_dock=False,
                  enable_greetings=False)
win.show()
app.processEvents()

tmp = Path(tempfile.mkdtemp(prefix="sulong_timing_"))
f = tmp / "t.txt"
f.write_text("x", encoding="utf-8")

EXPECT = {"hover": None, "flight": 0.24, "chew": 0.38, "swallow": 0.20,
          "pat": 0.55, "burp": 0.55, "nap": None}

t0 = time.perf_counter()
marks = {}
last = {"phase": win.phase}


def poll():
    now = time.perf_counter() - t0
    ph = win.phase
    if ph != last["phase"]:
        marks[ph] = now
        print(f"{ph:>8} @ {now:.3f}s")
        last["phase"] = ph
    if ph == "nap" and "nap" in marks and now - marks["nap"] > 0.6:
        app.quit()


win.simulate_drop([str(f)], None)
print(f"   drop @ 0.000s")
timer = QTimer()
timer.timeout.connect(poll)
timer.start(5)
app.exec()

expect_cum = {"flight": 0.0, "chew": 0.24, "swallow": 0.62, "pat": 0.82,
              "burp": 1.37, "nap": 1.92}
print()
for ph, t in marks.items():
    if ph in expect_cum:
        print(f"{ph:>8} 实际 {t:.3f} vs 期望≈{expect_cum[ph]:.3f}  偏差 {t - expect_cum[ph]:+.3f}")

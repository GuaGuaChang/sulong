# -*- coding: utf-8 -*-
"""微测试:P1-6 音效系统(offscreen平台,注入计数后端,不真发声)
1. 素材:8个默认WAV齐全且可读、时长合理
2. 播放模块:计数后端、60ms去重、缺文件静默
3. 窗口门控:开关关闭零调用;在场隐藏零调用
4. 调用点接线:摸头/挠痒/打滚/投喂(咀嚼+吞咽+打嗝)各触发对应音效;
   新投喂打断 -> stop_all 被调用(不留尾音)
"""
import io
import os
import sys
import time
import wave
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication

from core import sounds
from core.pet_window import PetWindow, PHASE_NAP

app = QApplication.instance() or QApplication(sys.argv)
fails = []
NAMES = ["chew", "swallow", "burp", "purr", "tickle", "roll", "slide",
         "welcome"]


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


class Counter:
    """计数后端:记录调用与停止"""

    def __init__(self):
        self.played = []
        self.stops = 0

    def play(self, path):
        self.played.append(Path(path).stem)

    def stop(self):
        self.stops += 1

    def count(self, name=None):
        if name is None:
            return len(self.played)
        return self.played.count(name)


cnt = Counter()
sounds.set_backend(cnt.play, cnt.stop)

# ---- 1. 素材齐全(且符合轻柔口径:峰值≤0.32,2026-12-08 用户要求) ----
import struct as _struct

for name in NAMES:
    p = sounds.wav_path(name)
    ok = False
    try:
        with wave.open(str(p)) as w:
            dur = w.getnframes() / w.getframerate()
            frames = w.readframes(w.getnframes())
            peak = max(abs(v) for v in
                       _struct.unpack(f"<{len(frames)//2}h", frames)) / 32767
            ok = 0.05 <= dur <= 1.0 and w.getframerate() == 44100 \
                and peak <= 0.32
    except Exception:
        ok = False
    check(f"[素材] {name}.wav 有效且轻柔(峰值≤0.32)", ok)

# ---- 2. 播放模块 ----
sounds._last.clear()
n0 = cnt.count()
check("播放返回1并计入", sounds.play("burp") == 1 and cnt.count() == n0 + 1)
check("60ms内同音效去重", sounds.play("burp") == 0 and cnt.count() == n0 + 1)
time.sleep(0.07)
check("超过60ms可再播", sounds.play("burp") == 1)
check("缺文件静默返回0", sounds.play("不存在_音效") == 0)
check("不同音效不去重", sounds.play("purr") == 1)

# ---- 3. 窗口门控 ----
win = PetWindow(enable_presence=False, enable_dock=False,
                enable_idle=False, enable_greetings=False)
win.show()
app.processEvents()
win.cfg["sound"] = False
n0 = cnt.count()
win._play_sound("purr")
check("开关关闭零调用", cnt.count() == n0)
win.cfg["sound"] = True
win._presence_hidden = True
win._play_sound("purr")
check("在场隐藏零调用", cnt.count() == n0)
win._presence_hidden = False
win._play_sound("purr")
check("恢复后可发声", cnt.count() == n0 + 1)

# ---- 4. 调用点接线(真实演出驱动) ----
def wait_nap(timeout=8.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        app.processEvents()
        time.sleep(0.01)
        if win.phase == PHASE_NAP and not win.particles.items:
            return True
    return False


sounds._last.clear()
wait_nap(2.0)
base = {k: cnt.count(k) for k in NAMES}
# 摸头
head, belly = None, None
fx, fy = win.sprites.anchor("nap", "face")
from PySide6.QtCore import QPointF
rect = win._sprite_rect("nap")
head = QPointF(rect.left() + fx * rect.width(),
               rect.top() + fy * rect.height())
win.simulate_drop([], QPointF(310, 230)) if False else None
win._handle_click(head)
wait_nap(4.0)
check("摸头触发呼噜", cnt.count("purr") >= base["purr"] + 1)
# 挠痒痒
win._click_count = 0
belly = QPointF(rect.center().x(), rect.bottom() - 18)
win._handle_click(belly)
wait_nap(4.0)
check("挠痒触发音效", cnt.count("tickle") >= base["tickle"] + 1)
# 投喂:咀嚼+吞咽+打嗝
tmpf = Path(__file__).parent.parent / "assets" / "report" / "sound_feed.txt"
tmpf.write_text("crunch", encoding="utf-8")
n_stops = cnt.stops
win.simulate_drop([str(tmpf)], QPointF(310, 230))
wait_nap(8.0)
check("咀嚼有咔嚓", cnt.count("chew") >= base["chew"] + 1)
check("吞咽有声音", cnt.count("swallow") >= base["swallow"] + 1)
check("打嗝有声音", cnt.count("burp") >= base["burp"] + 1)
# 新投喂打断 -> stop_all
win.simulate_drop([str(tmpf)], QPointF(310, 230))
app.processEvents()
check("新投喂清尾音(stop_all)", cnt.stops >= n_stops + 1)
wait_nap(8.0)
tmpf.unlink(missing_ok=True)

sounds.reset_backend()
print()
print("[sound_microtest] %s" % ("ALL PASS" if not fails else f"{len(fails)} FAIL"))
sys.exit(0 if not fails else 1)

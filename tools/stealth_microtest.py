# -*- coding: utf-8 -*-
"""微测试:P1-9 隐身/会议模式(offscreen平台)
1. 手动隐身:toggle -> 窗口隐藏;再toggle -> 原位恢复,位置/吸附状态正确
2. 隐身期间:拖文件(dragEnter合成)不唤出;音效静音门生效
3. 自动隐身:presentation_active 打桩 True -> poll 隐藏;解除 -> 恢复
4. 叠加不卡死:隐身×在场隐藏、自动隐身×在场隐藏,任意顺序解除均正确恢复
5. 状态不写入配置;托盘 tooltip 标明"隐身中"
6. 隐身期间暂停在场检测(presentation_active/should_hide 不再被调)
"""
import io
import os
import sys
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QMimeData, QPointF, QUrl, Qt
from PySide6.QtGui import QDragEnterEvent
from PySide6.QtWidgets import QApplication

from core import presence
from core import sounds as snd
from core.pet_window import PetWindow, PHASE_NAP

app = QApplication.instance() or QApplication(sys.argv)
fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


def fresh_win(dock=True):
    w = PetWindow(enable_presence=False, enable_dock=dock,
                  enable_idle=False, enable_greetings=False)
    w.show()
    app.processEvents()
    return w


def synth_enter(win, pos=None):
    md = QMimeData()
    md.setUrls([QUrl.fromLocalFile(r"C:\nonexist\x.txt")])
    ev = QDragEnterEvent(pos or QPointF(310, 230), Qt.DropAction.CopyAction,
                         md, Qt.MouseButton.LeftButton,
                         Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(win, ev)


# ---- 1. 手动隐身/恢复 ----
snd.set_backend(lambda p: None, lambda: None)   # 全程静音
win = fresh_win()
pos0 = (win.pos().x(), win.pos().y())
check("初始可见且未隐身", win.isVisible() and not win._stealth)
win.toggle_stealth()
app.processEvents()
check("toggle后隐身:窗口隐藏+标志置位", not win.isVisible() and win._stealth)
check("隐身不在配置里(不持久化)", "stealth" not in win.cfg
      and not win.cfg.get("stealth", False))
check("托盘tooltip标明隐身中", "隐身中" in win._tray_menu._tray.toolTip())
sndcnt = {"n": 0}
snd.set_backend(lambda p: sndcnt.__setitem__("n", sndcnt["n"] + 1),
                lambda: None)
win._play_sound("purr")
check("隐身期间音效静音(零调用)", sndcnt["n"] == 0)
# 拖文件靠近也不唤出
win._dock.enabled = True
win._dock.edge = None
synth_enter(win)
app.processEvents()
check("隐身期间拖文件不唤出", not win.isVisible()
      and win.phase == PHASE_NAP)
win.toggle_stealth()
app.processEvents()
check("再toggle恢复可见", win.isVisible() and not win._stealth)
check("恢复后位置回到原位",
      (win.pos().x(), win.pos().y()) == pos0)
check("托盘tooltip恢复常规", "隐身中" not in win._tray_menu._tray.toolTip())

# ---- 2. 自动隐身(演示/勿扰打桩) ----
win2 = fresh_win(dock=False)
real_pa = presence.presentation_active
pos1 = (win2.pos().x(), win2.pos().y())
try:
    presence.presentation_active = lambda: True
    win2._presence_poll()
    app.processEvents()
    check("演示模式->自动隐身", not win2.isVisible() and win2._auto_stealth)
    check("自动隐身tooltip标明", "隐身中" in win2._tray_menu._tray.toolTip())
    presence.presentation_active = lambda: False
    win2._presence_poll()
    app.processEvents()
    check("解除演示->自动恢复", win2.isVisible() and not win2._auto_stealth)
    check("自动隐身恢复位置正确", (win2.pos().x(), win2.pos().y()) == pos1)
finally:
    presence.presentation_active = real_pa

# ---- 3. 叠加不卡死(任意顺序解除) ----
# 3a. 手动隐身 + 在场隐藏:先解除隐身 -> 仍藏(在场);再清在场 -> 恢复
win3 = fresh_win(dock=False)
win3._presence_enabled = True
calls = {"n": 0}


def fake_should_hide(hwnd):
    calls["n"] += 1
    return (calls["n"] % 2 == 1, "stub")   # 第一次True第二次False


real_sh = presence.should_hide
try:
    presence.should_hide = fake_should_hide
    win3._presence_poll()                  # 在场隐藏生效
    win3.toggle_stealth()                  # 再叠手动隐身
    app.processEvents()
    check("隐身×在场叠加:隐藏", not win3.isVisible())
    win3.toggle_stealth()                  # 先解除隐身 -> 仍应在场隐藏
    app.processEvents()
    check("先解除隐身仍藏(在场未解除)", not win3.isVisible())
    win3._presence_poll()                  # 在场解除 -> 恢复
    app.processEvents()
    check("再清在场 -> 恢复可见", win3.isVisible())
finally:
    presence.should_hide = real_sh

# 3b. 自动隐身 + 在场隐藏:先清在场 -> 仍藏(自动);再解除自动 -> 恢复
win4 = fresh_win(dock=False)
win4._presence_enabled = True
seq = {"stage": 0}


def fake_sh2(hwnd):
    return (seq["stage"] == 0, "stub")


def fake_pa():
    return seq["stage"] == 1     # stage1=仅演示/勿扰;stage2=全部解除


try:
    presence.should_hide = fake_sh2
    presence.presentation_active = fake_pa
    win4._presence_poll()                  # stage0:在场隐藏
    check("先在场隐藏", not win4.isVisible())
    seq["stage"] = 1                       # 在场解除、演示开始
    win4._presence_poll()                  # 清在场、置自动
    check("叠加自动隐身仍藏", not win4.isVisible() and win4._auto_stealth)
    seq["stage"] = 2                       # 全部解除
    win4._presence_poll()
    app.processEvents()
    check("全部解除 -> 恢复可见", win4.isVisible() and not win4._auto_stealth)
finally:
    presence.should_hide = real_sh
    presence.presentation_active = real_pa

# ---- 4. 隐身期间暂停在场检测 ----
win5 = fresh_win(dock=False)
win5._presence_enabled = True
probe = {"n": 0}


def probe_sh(hwnd):
    probe["n"] += 1
    return (False, "stub")


try:
    presence.should_hide = probe_sh
    win5._presence_poll()
    n0 = probe["n"]
    win5.toggle_stealth()
    win5._presence_poll()
    win5._presence_poll()
    check("隐身期间不调在场检测", probe["n"] == n0)
    win5.toggle_stealth()
    win5._presence_poll()
    check("解除后恢复在场检测", probe["n"] > n0)
finally:
    presence.should_hide = real_sh
win5.toggle_stealth()   # 清理:恢复可见
snd.reset_backend()

print()
print("[stealth_microtest] %s" % ("ALL PASS" if not fails else f"{len(fails)} FAIL"))
sys.exit(0 if not fails else 1)

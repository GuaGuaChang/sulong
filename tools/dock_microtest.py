# -*- coding: utf-8 -*-
"""微测试:边缘吸附几何数学 + 状态机全链路(offscreen平台,假光标注入,
不动真实鼠标,不弹真窗口)。整条链路由真实16ms定时器按真实时间驱动,
与真机行为一致。ENG-1 拆分后走 core.dock.EdgeDock 新API。

链路覆盖(用户操作逻辑):
  1. 贴边吸附(shown) -> 鼠标在素龙上保持 -> 鼠标离开1.1s -> 滑入隐藏(peek)
  2. peek -> 鼠标贴停靠边 -> 滑出(shown);贴边但纵向远离 -> 不滑出
  3. peek -> 拖文件碰到露出窄条(dragEnter) -> 滑出+醒来(hover)
     -> 松手(drop) -> 吃完回趴窝(nap) -> 鼠标离开 -> 再藏回(peek) 全闭环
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

from PySide6.QtCore import QMimeData, QPoint, QPointF, QUrl, Qt
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QApplication

from core.pet_window import (MARGIN_X, PET_BOX_W, PET_BOX_H, WIN_H, WIN_W,
                             MARGIN_BOTTOM, DOCK_PEEK, DOCK_HIDE_DELAY,
                             PetWindow, PHASE_HOVER, PHASE_NAP)

from core import sounds as _snd
_snd.set_backend(lambda p: None, lambda: None)   # 测试静音

app = QApplication.instance() or QApplication(sys.argv)
win = PetWindow(enable_presence=False, enable_dock=True,
                  enable_greetings=False)
win.show()
app.processEvents()
dock = win._dock
fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


avail = win._avail_geometry()
FAKE = {"pos": QPointF(-999, -999)}
dock.cursor_pos = lambda: QPointF(FAKE["pos"])     # 假光标注入


def step(seconds, tag=""):
    """真实时间驱动:让16ms主定时器自然运转(演出/吸附共用同一时间轴)"""
    t0 = time.time()
    i = 0
    while time.time() - t0 < seconds:
        app.processEvents()
        time.sleep(0.01)
        i += 1
        if tag and i % 100 == 0:
            print(f"  [{tag}] state={dock.state} "
                  f"out_t={dock._out_t:.2f} phase={win.phase}")


# ================= 几何数学 =================
for edge in ("left", "right", "top"):
    win.move(QPoint(300, 200))
    dock.edge = edge
    shown = dock.target_pos("shown")
    win.move(shown)
    box = dock.pet_box_screen()
    if edge == "left":
        check("left shown 精灵盒左缘贴屏幕左缘", box.left() == avail.left())
        win.move(dock.target_pos("peek"))
        box2 = dock.pet_box_screen()
        check(f"left peek 只露{DOCK_PEEK}px",
              box2.right() + 1 - avail.left() == DOCK_PEEK)
    elif edge == "right":
        check("right shown 精灵盒右缘贴屏幕右缘",
              box.right() + 1 == avail.right() + 1)
        win.move(dock.target_pos("peek"))
        box2 = dock.pet_box_screen()
        check(f"right peek 只露{DOCK_PEEK}px",
              avail.right() + 1 - box2.left() == DOCK_PEEK)
    else:
        check("top shown 精灵盒上缘贴屏幕上缘", box.top() == avail.top())
        win.move(dock.target_pos("peek"))
        box2 = dock.pet_box_screen()
        check(f"top peek 只露{DOCK_PEEK}px",
              box2.bottom() + 1 - avail.top() == DOCK_PEEK)

win.move(QPoint(avail.left() - MARGIN_X + 20, 300))
dock.after_drag()
check("释放近左缘 -> 吸附left", dock.edge == "left"
      and dock.state == "shown")
win.move(QPoint(avail.right() + 1 - (MARGIN_X + PET_BOX_W) - 20, 300))
dock.after_drag()
check("释放近右缘 -> 吸附right", dock.edge == "right"
      and dock.state == "shown")
cx = avail.center().x() - int(WIN_W) // 2
win.move(QPoint(cx, avail.top() - (WIN_H - MARGIN_BOTTOM - PET_BOX_H) + 20))
dock.after_drag()
check("释放近上缘 -> 吸附top", dock.edge == "top"
      and dock.state == "shown")
fx, fy = avail.center().x() - int(WIN_W) // 2, avail.center().y() - int(WIN_H) // 2
win.move(QPoint(fx, fy))
dock.after_drag()
check("释放远离边缘 -> 自由摆放", dock.edge is None
      and dock.state == "free" and dock.home_pos == QPoint(fx, fy))

# ================= 链路1:吸附 -> 保持 -> 鼠标离开 -> 自动藏 =================
win.move(QPoint(avail.right() + 1 - (MARGIN_X + PET_BOX_W) - 10, 300))
dock.after_drag()
check("链路: 右缘吸附 shown", dock.state == "shown")
shown = dock.target_pos("shown")
win.move(shown)
pet_box = dock.pet_box_screen()

FAKE["pos"] = QPointF(pet_box.center())          # 鼠标在素龙身上
step(1.2, "hold")
check("链路: 鼠标在素龙上 -> 保持shown", dock.state == "shown")

FAKE["pos"] = QPointF(avail.center())            # 鼠标离开到屏幕中央
step(DOCK_HIDE_DELAY + 0.6, "away")
check("链路: 鼠标离开1.1s -> 自动藏(peek)", dock.state == "peek")

# ================= 链路2:peek -> 鼠标贴边 -> 滑出;纵向远处不滑出 =================
mid_y = (pet_box.top() + pet_box.bottom()) // 2
FAKE["pos"] = QPointF(avail.right() - 40, mid_y)  # 靠近但离边40px
step(0.4, "near40")
check("链路: 离边40px -> 不滑出", dock.state == "peek")
FAKE["pos"] = QPointF(avail.right() - 2, mid_y)   # 贴边(逻辑坐标)
step(0.4, "edge")
check("链路: 贴边6px内 -> 滑出(shown)", dock.state == "shown")
FAKE["pos"] = QPointF(avail.right() - 2, avail.top() + 2)  # 贴边但纵向远处
step(DOCK_HIDE_DELAY + 0.6, "far")
check("链路: 贴边但纵向远 -> 仍会藏回", dock.state == "peek")

# ================= 链路3:拖文件碰到窄条 -> 滑出+醒来 -> 松手吃 -> 再藏 =================
tmp = Path(tempfile.mkdtemp(prefix="sulong_dock_"))
feed = tmp / "窄条投喂.txt"
feed.write_text("dock chain test", encoding="utf-8")

FAKE["pos"] = QPointF(avail.right() - 2, mid_y)   # 文件光标贴在窄条上
md = QMimeData()
md.setUrls([QUrl.fromLocalFile(str(feed))])
enter_ev = QDragEnterEvent(QPointF(175, 100), Qt.DropAction.CopyAction, md,
                           Qt.MouseButton.LeftButton,
                           Qt.KeyboardModifier.NoModifier)
app.sendEvent(win, enter_ev)
check("链路: 窄条dragEnter -> 醒来hover", win.phase == PHASE_HOVER)
check("链路: dragEnter -> 拖拽标记生效", dock.drag_active is True)
check("链路: 窄条dragEnter -> 接受投喂", enter_ev.isAccepted())

step(0.4, "reveal2")
check("链路: 拖文件碰到 -> 素龙滑出(shown)", dock.state == "shown")

FAKE["pos"] = QPointF(avail.center())
drop_ev = QDropEvent(QPointF(200, 100), Qt.DropAction.CopyAction, md,
                     Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
app.sendEvent(win, drop_ev)
check("链路: 松手 -> 拖拽标记清除", dock.drag_active is False)
check("链路: 松手 -> 开始演出(离开nap)", win.phase != PHASE_NAP)

step(8.0, "perf")   # 飞行+咀嚼+吞咽+等回收站结果+拍肚+打嗝 -> nap
check("链路: 演出结束回趴窝", win.phase == PHASE_NAP)
check("链路: 文件已进回收站", not feed.exists())
FAKE["pos"] = QPointF(avail.center())
step(DOCK_HIDE_DELAY + 0.6, "rehide")
check("链路: 吃完鼠标离开 -> 再藏回(peek) 闭环", dock.state == "peek")

# ================= 链路4:底缘吸附(P0-3) =================
dock.edge = "bottom"
dock.state = "shown"
win.move(dock.target_pos("shown"))
box_b = dock.pet_box_screen()
check("底缘 shown 精灵盒底缘贴任务栏上缘",
      box_b.bottom() + 1 == avail.bottom() + 1)
win.move(dock.target_pos("peek"))
box_bp = dock.pet_box_screen()
check("底缘 peek 只露头顶条", box_bp.top() == avail.bottom() + 1 - dock.peek_px())
dock.state = "peek"
check("底缘 peek z序应隐藏(任务栏后)", dock.z_order_hidden is True)
dock.state = "shown"
check("底缘 shown z序恢复置顶", dock.z_order_hidden is False)

# 释放吸附判定(底缘)
dock.edge = None
dock.state = "free"
win.move(QPoint(avail.center().x() - int(WIN_W) // 2,
                avail.bottom() + 1 - (WIN_H - MARGIN_BOTTOM) + 10))
dock.after_drag()
check("底缘 释放近下缘 -> 吸附bottom", dock.edge == "bottom"
      and dock.state == "shown")

# 滑出触发区(底缘)
win.move(dock.target_pos("shown"))
box_b = dock.pet_box_screen()
mid_x = (box_b.left() + box_b.right()) // 2
check("底缘 贴边6px -> 触发滑出",
      dock.reveal_hit(QPointF(mid_x, avail.bottom() - 2)))
check("底缘 横向远处 -> 不触发",
      not dock.reveal_hit(QPointF(avail.left() + 2, avail.bottom() - 2)))

# _assert_topmost 底缘peek守卫(窗口侧据此跳过置顶重申)
dock.state = "peek"
check("置顶守卫:底缘peek标记生效", dock.z_order_hidden is True)

# ================= 清理 =================
dock.edge = None
dock.state = "free"
dock.stop_animation()
del dock.cursor_pos
try:
    tmp.rmdir()
except OSError:
    pass

print()
print("[dock_microtest] %s" % ("ALL PASS" if not fails else f"{len(fails)} FAIL"))
sys.exit(0 if not fails else 1)

# -*- coding: utf-8 -*-
"""微测试:P0-3 气泡自动翻转(offscreen平台)
四缘停靠锚点 + 长短文案:气泡矩形必须完整落在窗口bounds内;
窗口上缘锚点必须翻转到锚点下方;左右缘水平收拢。
"""
import io
import os
import sys
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

from anim.bubble import bubble_rect

app = QApplication.instance() or QApplication(sys.argv)

img = QImage(620, 350, QImage.Format.Format_ARGB32)
p = QPainter(img)          # 仅用于字体度量
bounds = QRectF(0, 0, 620, 350)
fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


TEXTS = ["松手喂给素龙~",
         "嗝~ 5个文件进回收站啦,可反悔哦,这条特别长用来测试折行",
         "啊呜!"]

# 各停靠边的典型锚点(近似 _bubble_anchor 的输出范围)
ANCHORS = {
    "窗口顶部(nap头在上缘)": QPointF(440, 30),
    "顶部停靠(头顶贴上缘)": QPointF(200, 40),
    "左缘停靠(头在左侧)": QPointF(20, 180),
    "右缘停靠(头在右侧)": QPointF(600, 180),
    "底部停靠(头在下缘)": QPointF(310, 320),
    "屏幕中央": QPointF(310, 120),
}

for label, anchor in ANCHORS.items():
    for text in TEXTS:
        r = bubble_rect(p, anchor, text, 300.0, bounds)
        inside = (r.left() >= bounds.left() + 1
                  and r.top() >= bounds.top() + 1
                  and r.right() <= bounds.right() - 1
                  and r.bottom() <= bounds.bottom() - 1)
        check(f"[{label}] '{text[:8]}…' 气泡完整在窗口内", inside)
        flipped = r.top() > anchor.y()
        # 无约束矩形是否越出上缘 -> 应当翻转
        free = bubble_rect(p, anchor, text, 300.0, None)
        clips_top = free.top() < bounds.top() + 2
        check(f"[{label}] '{text[:8]}…' 翻转判定正确",
              flipped == clips_top)
p.end()

print()
print("[bubble_microtest] %s" % ("ALL PASS" if not fails else f"{len(fails)} FAIL"))
sys.exit(0 if not fails else 1)

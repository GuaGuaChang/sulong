# -*- coding: utf-8 -*-
"""微测试:P1-8 因料而食 —— 食料画像分类与节奏
1. 扩展名分类:图片/音视频/代码/压缩包/空文件/文件夹/未知
2. 混合批次取数量最多的一类;并列按需求文档列举顺序
3. 大小节奏:>500MB 多嚼2下(×2.4);<10KB 缩短(×0.6);文件夹用通用
4. config food_types 按类整表覆盖
(大文件体积用 getsize 打桩模拟,不真造500MB文件)
"""
import io
import os
import sys
import tempfile
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import food as food_mod

fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


def make(tmp, name, content=b"x"):
    p = tmp / name
    if content is None:
        p.mkdir()
    else:
        p.write_bytes(content)
    return str(p)


tmp = Path(tempfile.mkdtemp(prefix="sulong_food_"))

# ---- 1. 单类型分类 ----
cases = [
    ("小图.png", b"\x89PNG", "image"),
    ("照片.jpg", b"\xff\xd8", "image"),
    ("动图.webp", b"RIFF", "image"),
    ("歌曲.mp3", b"ID3", "media"),
    ("电影.mkv", b"\x1a45", "media"),
    ("脚本.py", b"print(1)", "code"),
    ("数据.json", b"{}", "code"),
    ("说明.md", b"# hi", "code"),
    ("打包.zip", b"PK", "archive"),
    ("安装.exe", b"MZ", "archive"),
    ("系统.msi", b"\xd0cf", "archive"),
    ("未知.xyz", b"???", "unknown"),
    ("无扩展名", b"???", "unknown"),
]
for name, content, kind in cases:
    prof = food_mod.profile([make(tmp, name, content)])
    check(f"[{name}] -> {kind}", prof["kind"] == kind)

# 空文件与文件夹
prof = food_mod.profile([make(tmp, "空文件.txt", b"")])
check("0字节文件 -> empty", prof["kind"] == "empty")
prof = food_mod.profile([make(tmp, "文件夹", None)])
check("文件夹 -> folder", prof["kind"] == "folder")
check("文件夹 size=-1", prof["sizes"] == [-1])

# ---- 2. 混合批次取多数;并列按列举顺序 ----
prof = food_mod.profile([make(tmp, "a.png"), make(tmp, "b.png"),
                         make(tmp, "c.mp3")])
check("混合批次取多数类(image)", prof["kind"] == "image")
prof = food_mod.profile([make(tmp, "a.mp3"), make(tmp, "b.mp3"),
                         make(tmp, "c.png"), make(tmp, "d.png")])
check("2:2并列按列举顺序取image", prof["kind"] == "image")
prof = food_mod.profile([make(tmp, "a.mp3"), make(tmp, "b.mp3"),
                         make(tmp, "c.py")])
check("media多数", prof["kind"] == "media")
prof = food_mod.profile([make(tmp, "套餐夹", None), make(tmp, "套餐夹2", None),
                         make(tmp, "e.png")])
check("folder多数", prof["kind"] == "folder")
prof = food_mod.profile([make(tmp, "空1.txt", b""), make(tmp, "空2.py", b""),
                         make(tmp, "f.png")])
check("empty多数(空文件优先于扩展名)", prof["kind"] == "empty")

# ---- 3. 大小节奏 ----
BASE = 0.38
check(">500MB 多嚼2下(×2.4)",
      abs(food_mod.chew_duration(600 * 1024 * 1024, BASE) - BASE * 2.4) < 1e-9)
check("<10KB 缩短咀嚼(×0.6)",
      abs(food_mod.chew_duration(100, BASE) - BASE * 0.6) < 1e-9)
check("普通大小用通用时长",
      abs(food_mod.chew_duration(5 * 1024 * 1024, BASE) - BASE) < 1e-9)
check("文件夹/未知(-1)用通用时长",
      abs(food_mod.chew_duration(-1, BASE) - BASE) < 1e-9)
check("0字节按<10KB缩短",
      abs(food_mod.chew_duration(0, BASE) - BASE * 0.6) < 1e-9)

# getsize 打桩模拟超大文件(不真造500MB文件)
real_getsize = os.path.getsize
try:
    os.path.getsize = lambda p: 600 * 1024 * 1024
    prof = food_mod.profile([make(tmp, "大块头.bin")])  # bin不在表里=unknown
    check("含>500MB单文件 has_big", prof["has_big"] is True)
finally:
    os.path.getsize = real_getsize
prof = food_mod.profile([make(tmp, "普通.png", b"\x89PNG")])
check("普通文件 has_big=False", prof["has_big"] is False)

# ---- 4. config food_types 按类整表覆盖 ----
prof = food_mod.profile([make(tmp, "怪扩展.gao")],
                        {"food_types": {"image": ["gao"]}})
check("config自定义扩展名归image", prof["kind"] == "image")
prof = food_mod.profile([make(tmp, "怪扩展.gao")],
                        {"food_types": {"垃圾键": ["gao"]}})
check("config覆盖后原类型键沿用默认",
      prof["kind"] == "unknown")

print()
print("[food_microtest] %s" % ("ALL PASS" if not fails else f"{len(fails)} FAIL"))
sys.exit(0 if not fails else 1)

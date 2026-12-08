# -*- coding: utf-8 -*-
"""微测试:P0-5 打包分发 —— 在子进程里模拟 PyInstaller frozen 环境,
验证 config/素材/测试输出/自启命令/stdout兜底 的 frozen 分支。
(本机 Device Guard 策略禁止运行未签名 exe,真实 exe 链路按需求文档
在"干净 Windows 机器"上验收;此测试守护全部 frozen 代码路径。)
"""
import io
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
fails = []

# 子进程脚本:伪造 frozen 环境后逐项断言
CHILD = r'''
import sys
from pathlib import Path

sys.frozen = True
sys._MEIPASS = r"%BUNDLE%"
sys.executable = r"%EXE%"
sys.path.insert(0, r"%ROOT%")
sys.path.insert(0, r"%MEIPASS%")   # 打包后 core/anim 在 _MEIPASS 下

results = []

def check(name, cond):
    results.append(("PASS " if cond else "FAIL ") + name)

from core import config as cfgmod
check("config.ROOT=exe目录", cfgmod.ROOT == Path(r"%EXE%").parent)
check("config.CONFIG_PATH在exe旁", cfgmod.CONFIG_PATH == Path(r"%EXE%").parent / "config.json")
cfgmod.save({"position": [12, 34]})
check("config可写exe旁", (Path(r"%EXE%").parent / "config.json").exists())
check("config读写往返", cfgmod.load()["position"] == [12, 34])

from anim import sprites as spr
check("sprites.DRAGON_DIR在_MEIPASS", spr.DRAGON_DIR == Path(r"%BUNDLE%") / "assets" / "dragon")
from core import sounds as snd
check("音效目录在_MEIPASS", snd.SOUND_DIR == Path(r"%BUNDLE%") / "assets" / "sounds")
import wave as _wave
with _wave.open(str(snd.wav_path("chew"))) as _w:
    check("音效chew.wav从包可读", _w.getnframes() > 0)
from core import presence  # noqa: F401  确认各模块在frozen分支下可导入
from core import selftest as st
from core import flowtest as ft
check("selftest输出目录在exe旁", str(st.OUT).startswith(r"%EXE%".rsplit("\\", 1)[0]))
check("flowtest输出目录在exe旁", str(ft.OUT).startswith(r"%EXE%".rsplit("\\", 1)[0]))

from core.autostart import autostart_command
cmd = autostart_command()
check("自启命令指向exe", "素龙.exe" in cmd and "python" not in cmd.lower())

# SpriteBank 从伪造包加载全部精灵(QPixmap需要先有QApplication)
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
_ = QApplication([])
from anim.sprites import SpriteBank
bank = SpriteBank(cfgmod.load()["anchors"], dragon_dir=spr.DRAGON_DIR)
for name in ("nap", "eat_full", "cheer", "pat", "burp"):
    pm = bank.pixmap(name)
    check(f"精灵{name}从包加载", pm.width() > 0 and pm.height() > 0)

sys.stdout.write("\n".join(results))
'''

tmp = Path(tempfile.mkdtemp(prefix="sulong_frozen_"))
fake_dist = tmp / "dist"
fake_dist.mkdir()
(fake_dist / "素龙.exe").write_bytes(b"MZ fake")
fake_bundle = tmp / "_MEIPASS"
(fake_bundle / "assets").mkdir(parents=True)
shutil.copytree(ROOT / "assets" / "dragon", fake_bundle / "assets" / "dragon")
shutil.copytree(ROOT / "assets" / "sounds", fake_bundle / "assets" / "sounds")
# 打包形态下 core/anim 是 _MEIPASS 里的字节码/源码——直接把包目录塞进去
shutil.copytree(ROOT / "core", fake_bundle / "core",
                ignore=shutil.ignore_patterns("__pycache__"))
shutil.copytree(ROOT / "anim", fake_bundle / "anim",
                ignore=shutil.ignore_patterns("__pycache__"))
shutil.copytree(ROOT / "tools", fake_bundle / "tools",
                ignore=shutil.ignore_patterns("__pycache__"))

script = (CHILD
          .replace("%BUNDLE%", str(fake_bundle))
          .replace("%EXE%", str(fake_dist / "素龙.exe"))
          .replace("%ROOT%", str(ROOT))
          .replace("%MEIPASS%", str(fake_bundle)))
script_path = tmp / "child_test.py"
script_path.write_text(script, encoding="utf-8")

# _MEIPASS 里的 selftest/flowtest 引用 config 的 ROOT(=fake_dist)
r = subprocess.run([sys.executable, "-X", "utf8", str(script_path)],
                   capture_output=True, text=True, encoding="utf-8")
out = (r.stdout or "") + (r.stderr or "")
printed = 0
for line in out.splitlines():
    if line.startswith(("PASS", "FAIL")):
        print(line)
        printed += 1
        if line.startswith("FAIL"):
            fails.append(line)
if r.returncode != 0 or printed == 0:
    print("FAIL 子进程异常退出(code=%s), 输出尾部:" % r.returncode)
    print(out[-600:])
    fails.append("child crashed")

# stdout 兜底(单独子进程:import main 前把 stdout 抹成 None;
# print结果会被兜底黑洞吞掉——正好证明生效——故用退出码断言)
guard = (
    "import sys\n"
    "sys.frozen = True\n"
    "sys.stdout = None\n"
    "sys.stderr = None\n"
    f"sys.path.insert(0, r'{ROOT}')\n"
    "import main\n"
    "assert isinstance(sys.stdout, main._NullIO), 'stdout guard failed'\n"
    "assert isinstance(sys.stderr, main._NullIO), 'stderr guard failed'\n"
    "print('this must not crash')\n"
    "sys.exit(0)\n"
)
gpath = tmp / "guard_test.py"
gpath.write_text(guard, encoding="utf-8")
r2 = subprocess.run([sys.executable, "-X", "utf8", str(gpath)],
                    capture_output=True, text=True, encoding="utf-8")
if r2.returncode == 0:
    print("PASS stdout/stderr兜底(print不抛异常)")
else:
    print("FAIL stdout/stderr兜底")
    print((r2.stderr or "")[-400:])
    fails.append("stdout guard")

shutil.rmtree(tmp, ignore_errors=True)
print()
print("[frozen_microtest] %s" % ("ALL PASS" if not fails else f"{len(fails)} FAIL"))
sys.exit(0 if not fails else 1)

# -*- coding: utf-8 -*-
"""微测试:P1-4 台词包 texts.json 加载与回退
1. 无自定义包:全部内置默认
2. 自定义包覆盖部分键:覆盖键生效,其余回退默认(删掉一半键也正常)
3. 坏 JSON/缺失文件:整包回退默认,不抛异常
4. config texts_file 可指定别的台词包文件名
5. pick 随机取句 + {n}/{reason} 占位符;缺失键回退内置默认
6. PetWindow 启动时加载一次(改包重启生效)
"""
import io
import json
import os
import sys
import tempfile
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication

from core import config as cfgmod
from core import texts as textsmod
from core.pet_window import PetWindow

app = QApplication.instance() or QApplication(sys.argv)
fails = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


# ---- 1. 无自定义包:内置默认 ----
t = textsmod.load({})
check("无自定义包 -> 全部内置默认", t == textsmod.DEFAULTS)

# ---- 2. 自定义包覆盖部分键(其余回退默认) ----
tmp = Path(tempfile.mkdtemp(prefix="sulong_texts_"))
pack = tmp / "texts.json"
pack.write_text(json.dumps({
    "head_pat": ["自定义摸头~"],
    "burp_lines": ["嗝~ 自定义{n}个"],
}, ensure_ascii=False), encoding="utf-8")
real_root = cfgmod.ROOT
cfgmod.ROOT = tmp                     # loader 从 ROOT 旁读
try:
    t2 = textsmod.load({})
    check("覆盖键生效", t2["head_pat"] == ["自定义摸头~"]
          and t2["burp_lines"] == ["嗝~ 自定义{n}个"])
    check("未覆盖键回退默认", t2["belly_tickle"] == textsmod.DEFAULTS["belly_tickle"]
          and t2["hover_prompt"] == textsmod.DEFAULTS["hover_prompt"])

    # ---- 3. 坏 JSON / 缺失文件回退 ----
    pack.write_text("{坏掉的json!!", encoding="utf-8")
    t3 = textsmod.load({})
    check("坏JSON整包回退默认", t3 == textsmod.DEFAULTS)
    t3b = textsmod.load({"texts_file": "不存在_台词包.json"})
    check("缺失文件回退默认", t3b == textsmod.DEFAULTS)

    # ---- 4. texts_file 指定别的文件名 ----
    other = tmp / "梗话包.json"
    other.write_text(json.dumps({"hover_prompt": ["喂我喂我!"]},
                                ensure_ascii=False), encoding="utf-8")
    t4 = textsmod.load({"texts_file": "梗话包.json"})
    check("texts_file可换台词包文件", t4["hover_prompt"] == ["喂我喂我!"]
          and t4["head_pat"] == textsmod.DEFAULTS["head_pat"])

    # ---- 5. pick / fmt ----
    line = textsmod.pick(t2, "burp_lines", n=3)
    check("pick取自定义句并替换{n}", line == "嗝~ 自定义3个")
    line2 = textsmod.pick(t4, "error_some", n=2, reason="文件被占用")
    check("error_some替换{n}和{reason}",
          line2 == textsmod.fmt(textsmod.DEFAULTS["error_some"][0],
                                n=2, reason="文件被占用"))
    check("pick缺失键回退内置默认", textsmod.pick(
        {"没有这个键": ["x"]}, "head_pat") in textsmod.DEFAULTS["head_pat"])

    # ---- 6. PetWindow 启动加载一次(重启生效) ----
    pack.write_text(json.dumps({"head_pat": ["重启后的新台词~"]},
                               ensure_ascii=False), encoding="utf-8")
    win = PetWindow(enable_presence=False, enable_dock=False,
                    enable_idle=False, enable_greetings=False)
    check("PetWindow启动时加载台词包", win.texts["head_pat"] == ["重启后的新台词~"])
finally:
    cfgmod.ROOT = real_root

print()
print("[texts_microtest] %s" % ("ALL PASS" if not fails else f"{len(fails)} FAIL"))
sys.exit(0 if not fails else 1)

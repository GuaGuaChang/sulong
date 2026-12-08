# -*- coding: utf-8 -*-
"""配置读写:位置/大小/锚点/自启动"""
import json
import sys
from pathlib import Path

if getattr(sys, "frozen", False):
    # PyInstaller onefile:__file__指向临时解包目录(_MEIPASS),退出即删,
    # 配置必须写在exe旁边(便携式);素材从 _MEIPASS 读
    ROOT = Path(sys.executable).resolve().parent
    BUNDLE = Path(sys._MEIPASS)                    # noqa: SLF001
else:
    ROOT = Path(__file__).resolve().parent.parent
    BUNDLE = ROOT
CONFIG_PATH = ROOT / "config.json"

DEFAULTS = {
    "pet_height": 190,          # 素龙精灵显示高度(px),窗口按比例生成
    "position": None,          # 窗口左上角 [x, y];None = 主屏右下角
    "autostart": False,
    "edge_dock": True,         # 拖到屏幕左/右/上边缘自动吸附,鼠标离开滑入隐藏
    "presence_hide": True,     # 其它程序全屏或切到其它虚拟桌面时隐藏素龙
    "sound": True,             # 音效开关(P1-6,托盘可切换;隐身/在场隐藏自动静音)
    "auto_stealth": True,      # 演示模式/勿扰时自动隐身(P1-9,托盘可关闭;
                               # 手动隐身状态不持久化,重启恢复可见)
    # 待机小动作池(P1-1):nap态每15~40s随机播一个微动作;
    # 呓语台词在 texts.json 的 idle_murmur 键(P1-4)
    "idle_actions": {
        "enabled": True,
        "interval_min": 15.0,   # 两次小动作最小间隔(s)
        "interval_max": 40.0,   # 两次小动作最大间隔(s)
        "weights": {"breath": 3.0, "zzz": 3.0, "wiggle": 3.0,
                    "stretch": 1.2, "toast": 1.0},
    },
    # 台词包(P1-4):exe/项目根旁边的 JSON 文件名,缺失键回退内置默认
    "texts_file": "texts.json",
    # 锚点为"图像宽高比例"坐标,校准图见 assets/report/anchor_calibration.png
    # pat: 原图784x991,清理后755x991(左移29) -> 头顶(430,95)->(401,95)
    #   拍肚点(385,700)->(356,700) => fx=0.4715, fy=0.706
    # burp: 原图987x913,清理后723x913(左移264) -> 头顶(390,40)->(126,40)
    #   嗝出口(660,435)->(396,435) => fx=0.5477, fy=0.476
    # cheer: 原图878x898,清理后751x898(左移127) -> 头顶(330,10)->(203,10)
    #   嘴中心(530,430)->(403,430) => fx=0.5366, fy=0.479
    "anchors": {
        "eat_full": {"mouth": [0.721, 0.489], "belly": [0.523, 0.75], "head": [0.53, 0.055]},
        "nap": {"face": [0.75, 0.45]},
        "pat": {"head": [401 / 755, 95 / 991], "pat_point": [356 / 755, 700 / 991]},
        "burp": {"head": [126 / 723 + 0.09, 40 / 913], "mouth": [396 / 723 + 0.05, 435 / 913]},
        "cheer": {"head": [203 / 751, 10 / 898], "mouth": [403 / 751, 430 / 898]},
        # welcome(P1-7):举牌姿态,头顶在眼上方(眼约在图 0.56,0.38 处)
        "welcome": {"head": [0.55, 0.14]},
    },
    # 首次欢迎(P1-7):welcomed=False 时启动/恢复可见播放一次欢迎演出;
    # last_seen=最近一次交互(投喂/摸头/拖动)的时间戳,久别回归判定用
    "welcomed": False,
    "last_seen": None,
}


def _merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load() -> dict:
    cfg = {}
    if CONFIG_PATH.exists():
        try:
            cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            cfg = {}
    return _merge(DEFAULTS, cfg)


def save(cfg: dict):
    try:
        CONFIG_PATH.write_text(
            json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass

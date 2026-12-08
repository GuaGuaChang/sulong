# -*- coding: utf-8 -*-
"""音效系统(P1-6):winsound 异步播放 assets/sounds/<name>.wav,零新依赖。
默认素材由 tools/make_sounds.py 程序合成(无版权、不联网),目录里的
同名 .wav 可直接替换成外部素材。播放失败静默忽略,绝不影响删除主流程。

开关与静音由窗口侧判定(cfg["sound"] / 在场隐藏 / P1-9隐身),本模块只
负责:60ms 去重、异步播放、清尾音。测试可注入后端(set_backend)把真实
winsound 换成计数器,对"调用点"做计数断言(测试听不到声音,断言调用)。
"""
import time
from pathlib import Path

from core import config as cfgmod

SOUND_DIR = cfgmod.BUNDLE / "assets" / "sounds"
DEDUP_SECS = 0.06          # 同一音效 60ms 内不重叠播放

_last = {}                 # name -> 最近一次播放的 monotonic 时间
_backend = None            # None = 真实 winsound;测试可注入计数器
_stop_backend = None


def wav_path(name: str) -> Path:
    return SOUND_DIR / f"{name}.wav"


def set_backend(play_fn=None, stop_fn=None):
    """注入测试后端;play_fn(path)->None,stop_fn()->None"""
    global _backend, _stop_backend
    _backend, _stop_backend = play_fn, stop_fn


def reset_backend():
    set_backend(None, None)


def stop_all():
    """清掉正在播的尾音(演出被新投喂打断时不留尾音);失败静默"""
    try:
        if _stop_backend is not None:
            _stop_backend()
            return
        import winsound
        winsound.PlaySound(None, winsound.SND_PURGE)
    except Exception:
        pass


def play(name: str) -> int:
    """异步播放音效,返回实际播放次数(0/1,计数断言用);任何失败静默"""
    try:
        p = wav_path(name)
        if not p.exists():
            return 0
        now = time.monotonic()
        if now - _last.get(name, 0.0) < DEDUP_SECS:
            return 0
        _last[name] = now
        if _backend is not None:
            _backend(str(p))
            return 1
        import winsound
        winsound.PlaySound(str(p), winsound.SND_FILENAME
                           | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        return 1
    except Exception:
        return 0

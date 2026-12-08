# -*- coding: utf-8 -*-
"""P1-6 音效素材生成:程序合成 8 个默认 WAV 到 assets/sounds/
(噪声脉冲/正弦扫频,无版权风险、不联网;用户可直接替换同名文件)。
用法: python tools/make_sounds.py
"""
import math
import random
import struct
import wave
from pathlib import Path

SR = 44100
OUT = Path(__file__).resolve().parent.parent / "assets" / "sounds"


def write_wav(name: str, samples: list):
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{name}.wav"
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        frames = bytearray()
        for s in samples:
            v = max(-32767, min(32767, int(s * 32767)))
            frames += struct.pack("<h", v)
        w.writeframes(bytes(frames))
    print(f"[sounds] {path.name}: {len(samples)/SR:.2f}s")


def t(dur):
    return [i / SR for i in range(int(SR * dur))]


def env(i, n, attack=0.008, release=0.4):
    """起音/收尾包络(比例收尾)"""
    a = int(SR * attack)
    r = int(n * release)
    if i < a:
        return i / max(1, a)
    if i > n - r:
        return max(0.0, (n - i) / max(1, r))
    return 1.0


def burst(dur, vol=0.5, decay=18.0, seed=1):
    """噪声脉冲(咔嚓/沙沙):指数衰减的白噪声"""
    rng = random.Random(seed)
    return [rng.uniform(-1, 1) * vol * math.exp(-decay * x) *
            env(i, len(t(dur)))
            for i, x in enumerate(t(dur))]


def tone(freq, dur, vol=0.4, sweep_to=None, decay=0.0, seed=0):
    """正弦(可扫频/指数衰减)"""
    out = []
    for i, x in enumerate(t(dur)):
        f = freq if sweep_to is None else freq + (sweep_to - freq) * x / dur
        s = math.sin(2 * math.pi * f * x)
        if decay:
            s *= math.exp(-decay * x)
        out.append(s * vol * env(i, len(t(dur))))
    return out


def mix(*parts):
    """按顺序拼接"""
    out = []
    for p in parts:
        out += list(p)
    return out


def lowpass(samples, cutoff=1200.0):
    """一阶低通(去刺耳高频,让声音变软)"""
    alpha = (2 * math.pi * cutoff) / (2 * math.pi * cutoff + SR)
    out, y = [], 0.0
    for x in samples:
        y += alpha * (x - y)
        out.append(y)
    return out


def soft_noise(dur, vol=0.3, decay=18.0, cutoff=1200.0, seed=1,
               thump=None):
    """轻柔的"噗"声:低通噪声 + 可选低频衬底(圆润不刺耳)"""
    rng = random.Random(seed)
    n = int(SR * dur)
    raw = [rng.uniform(-1, 1) * vol * math.exp(-decay * i / SR) *
           env(i, n, 0.004, 0.4)
           for i in range(n)]
    if thump:
        f, tv = thump
        raw = [a + tv * math.sin(2 * math.pi * f * i / SR) *
               math.exp(-10 * i / SR) * env(i, n, 0.004, 0.4)
               for i, a in enumerate(raw)]
    return lowpass(raw, cutoff)


def overlay(*parts):
    """同长叠加"""
    n = max(len(p) for p in parts)
    return [sum(p[i] if i < len(p) else 0.0 for p in parts) / len(parts)
            for i in range(n)]


def main():
    # 咀嚼:两下轻柔的"噗噗"(低通噪声+低频衬底,2026-12-08 按用户反馈调软,
    # 原噪声脉冲版太刺耳)
    write_wav("chew", mix(soft_noise(0.07, 0.30, 20, 900, seed=3,
                                     thump=(150, 0.16)),
                          [0.0] * int(SR * 0.07),
                          soft_noise(0.065, 0.26, 22, 850, seed=7,
                                     thump=(140, 0.14))))
    # 吞咽:圆润下滑"咕嘟"(降音量+低通,更轻柔)
    write_wav("swallow", lowpass(tone(300, 0.17, 0.34, sweep_to=110,
                                      decay=5), 800))
    # 打嗝:低频摆动下滑(低通+降音量,保留俏皮感但不炸耳)
    samples = []
    for i, x in enumerate(t(0.32)):
        f = 90 - 36 * x / 0.32 + 11 * math.sin(2 * math.pi * 24 * x)
        samples.append(math.sin(2 * math.pi * f * x) * 0.30 *
                       env(i, len(t(0.32)), 0.006, 0.35))
    write_wav("burp", lowpass(samples, 600))
    # 摸头呼噜:低频+颤幅
    purr = [math.sin(2 * math.pi * 52 * x) *
            (0.6 + 0.4 * math.sin(2 * math.pi * 24 * x)) * 0.32 *
            env(i, len(t(0.36)), 0.02, 0.3)
            for i, x in enumerate(t(0.36))]
    write_wav("purr", purr)
    # 挠痒痒:三声轻快"咯咯"
    write_wav("tickle", mix(tone(620, 0.05, 0.4, decay=10),
                            tone(780, 0.05, 0.42, decay=10),
                            tone(980, 0.06, 0.44, decay=9)))
    # 打滚彩蛋:上行琶音+闪光
    write_wav("roll", mix(tone(523, 0.09, 0.4, decay=4),
                          tone(659, 0.09, 0.42, decay=4),
                          tone(784, 0.09, 0.44, decay=4),
                          overlay(tone(1046, 0.16, 0.42, decay=5),
                                  burst(0.16, 0.10, 30, seed=11))))
    # 贴边滑入/滑出:很轻的一声"咻"
    whoosh = []
    n = len(t(0.18))
    rng = random.Random(21)
    for i, x in enumerate(t(0.18)):
        k = math.sin(math.pi * x / 0.18)
        hp = rng.uniform(-1, 1) - (rng.uniform(-1, 1) if i > 0 else 0)
        whoosh.append(hp * 0.16 * k)
    write_wav("slide", whoosh)
    # 首次欢迎:两音门铃
    write_wav("welcome", mix(tone(523, 0.12, 0.4, decay=3),
                             overlay(tone(659, 0.3, 0.42, decay=2.5),
                                     tone(1046, 0.3, 0.12, decay=4))))
    print("[sounds] 全部完成 ->", OUT)


if __name__ == "__main__":
    main()

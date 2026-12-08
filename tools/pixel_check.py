# -*- coding: utf-8 -*-
"""像素级验证特效是否真的渲染出来了"""
import sys, io
from pathlib import Path
import numpy as np
from PIL import Image

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

ST = Path(r"C:\Users\阿澈\.zcode\workspace\draft-25f984b6-ebdb-4048-8f02-c29fb55bfac8\sulong-munch\assets\report\selftest")

def load(name):
    im = Image.open(ST / f"{name}.png").convert("RGBA")
    return im, np.asarray(im).astype(int)

def report(name, mask, label):
    ys, xs = np.where(mask)
    if len(xs) == 0:
        print(f"  {name} [{label}]: 0 px")
    else:
        print(f"  {name} [{label}]: {len(xs)} px, bbox=({xs.min()},{ys.min()})-({xs.max()},{ys.max()})")

for fn, tests in [
    ("01_nap", [
        ("白色Z字", lambda a: (a[...,0]>225)&(a[...,1]>225)&(a[...,2]>225)&(a[...,3]>120)),
        ("粉色Z字", lambda a: (a[...,0]>180)&(a[...,1]>90)&(a[...,1]<170)&(a[...,2]>110)&(a[...,2]<190)&(a[...,3]>120)),
    ]),
    ("06_pat", [
        ("爱心亮粉", lambda a: (a[...,0]>200)&(a[...,1]>80)&(a[...,1]<175)&(a[...,2]>100)&(a[...,2]<190)&(a[...,3]>120)),
        ("肚子柔光", lambda a: (a[...,0]>245)&(a[...,1]>245)&(a[...,2]>245)&(a[...,3]>25)&(a[...,3]<200)),
    ]),
    ("07_burp_mist", [
        ("雾气粉色", lambda a: (a[...,0]>235)&(a[...,1]>170)&(a[...,1]<235)&(a[...,2]>185)&(a[...,2]<245)&(a[...,3]>40)&(a[...,3]<250)),
        ("金色星星", lambda a: (a[...,0]>225)&(a[...,1]>150)&(a[...,1]<215)&(a[...,2]<150)&(a[...,3]>150)),
    ]),
    ("04_chew_mid", [
        ("嘴缝深色", lambda a: (a[...,0]>120)&(a[...,0]<200)&(a[...,1]>50)&(a[...,1]<110)&(a[...,2]>70)&(a[...,2]<130)&(a[...,3]>180)),
    ]),
]:
    im, arr = load(fn)
    print(f"{fn}  size={im.size}")
    for label, f in tests:
        report(fn, f(arr), label)

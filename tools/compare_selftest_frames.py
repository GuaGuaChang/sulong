# -*- coding: utf-8 -*-
"""重构验收:对比当前 selftest 截图与基线(粒子有随机性,用均差阈值)
基线目录:assets/report/selftest_baseline_v12(v1.2 P1-4/P1-8 后重建,
 chew 帧含类型台词气泡;仅 04_chew_mid 与 1.1.0 基线有意不同,已验证)。
历史基线 selftest_baseline_eng1 保留在仓库里备查。"""
import io
import sys
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parent.parent
NEW = ROOT / "assets" / "report" / "selftest"
OLD = ROOT / "assets" / "report" / "selftest_baseline_v12"

# 粒子密集帧(雾气/星星/碎屑随机)阈值放宽;其余帧要求严格一致
# (04_chew_mid 的碎屑喷洒与 10_spit_back 的吐回轨迹随机性强,P1-8 实测放宽)
LOOSE = {"04_chew_mid.png": 9.0, "07_burp_mist.png": 8.0,
         "08_back_to_nap.png": 8.0, "10_spit_back.png": 12.0}

fails = []
for old in sorted(OLD.glob("*.png")):
    new = NEW / old.name
    if not new.exists():
        print(f"FAIL {old.name}: 新截图缺失")
        fails.append(old.name)
        continue
    a, b = Image.open(old).convert("RGB"), Image.open(new).convert("RGB")
    if a.size != b.size:
        print(f"FAIL {old.name}: 尺寸不同 {a.size} vs {b.size}")
        fails.append(old.name)
        continue
    diff = ImageChops.difference(a, b)
    stat = sum(diff.convert("L").getdata()) / (a.size[0] * a.size[1])
    limit = LOOSE.get(old.name, 3.0)
    verdict = "PASS" if stat < limit else "FAIL"
    if verdict == "FAIL":
        fails.append(old.name)
    print(f"{verdict} {old.name}: 平均像素差 {stat:.2f}/255 (阈值{limit})")

print()
print("[compare_frames] %s" % ("ALL PASS" if not fails else f"{len(fails)} FAIL"))
sys.exit(0 if not fails else 1)

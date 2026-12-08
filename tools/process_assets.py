# -*- coding: utf-8 -*-
"""
素龙素材处理:黑底截图 -> 干净透明PNG
原理:
1. 近黑像素中,只把与画面边缘连通的区域(真背景)抠掉 -> 保留眼睛/嘴的内部黑色
2. 高斯羽化边缘 + 反混合(背景为纯黑, observed = true*coverage, 除回原色)
3. 连通域过滤:剔除画面顶部/底部条带内的小白点(UI页码/关闭按钮)
4. 裁剪到主体bbox并保存
"""
import sys, io, json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

RAW = Path(r"C:\Users\阿澈\Desktop\罗曼城")
ROOT = Path(__file__).resolve().parent.parent
DRAGON = ROOT / "assets" / "dragon"
REPORT = ROOT / "assets" / "report"
DRAGON.mkdir(parents=True, exist_ok=True)
REPORT.mkdir(parents=True, exist_ok=True)

STRUCT8 = np.ones((3, 3), dtype=int)

def clean(img_path: Path):
    im = Image.open(img_path).convert("RGB")
    arr = np.asarray(im).astype(np.float32)
    H, W = arr.shape[:2]

    # 1. 近黑掩膜(任一通道都不亮 => 黑/近黑)
    near_black = arr.max(axis=2) < 22

    # 2. 只保留与边缘连通的黑色区域作为背景
    lbl, _ = ndimage.label(near_black, structure=STRUCT8)
    border_labels = np.unique(np.concatenate([
        lbl[0, :], lbl[-1, :], lbl[:, 0], lbl[:, -1]
    ]))
    border_labels = border_labels[border_labels != 0]
    bg = np.isin(lbl, border_labels)
    print(f"  背景(边缘连通黑区): {bg.sum()} px ({bg.sum()/(H*W):.1%})")

    # 3. alpha: 背景透0,其余不透255,再高斯羽化出软边
    alpha = np.where(bg, 0.0, 1.0).astype(np.float32)
    alpha_soft = ndimage.gaussian_filter(alpha, sigma=0.8)

    # 4. 反混合: 边缘半透明像素 observed = true*coverage -> 除回真色
    rgb_out = arr.copy()
    edge_band = (alpha_soft > 0.05) & (alpha_soft < 0.995)
    a_safe = np.clip(alpha_soft, 0.05, 1.0)
    blended = np.clip(arr / a_safe[..., None], 0, 255)
    rgb_out[edge_band] = blended[edge_band]

    # 5. 连通域过滤:剔除顶部12%/底部6%条带内的小组件(UI)
    solid = alpha_soft > 0.5
    comps, n = ndimage.label(solid, structure=STRUCT8)
    keep_mask = solid.copy()
    dropped = []
    for i in range(1, n + 1):
        ys, xs = np.where(comps == i)
        area = len(ys)
        y0, y1 = ys.min(), ys.max()
        if area < 40000 and (y1 < H * 0.12 or y0 > H * 0.94):
            keep_mask[comps == i] = False
            dropped.append((area, (xs.min(), y0, xs.max(), y1)))
    print(f"  连通域: 共{n}个, 剔除UI小件 {len(dropped)} 个: {dropped}")

    # 只保留主体区域(把被剔除区域的alpha也清零)
    alpha_final = alpha_soft * keep_mask

    out = np.dstack([rgb_out, alpha_final * 255]).astype(np.uint8)
    img_out = Image.fromarray(out, "RGBA")

    # 6. 裁剪到主体bbox(留8px边)
    bbox = alpha_final.__array__().__class__  # placeholder to keep numpy ref
    ys, xs = np.where(alpha_final > 0.5)
    if len(ys) == 0:
        print("  !! 没找到主体"); return None
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    pad = 8
    x0, y0 = max(0, x0 - pad), max(0, y0 - pad)
    x1, y1 = min(W - 1, x1 + pad), min(H - 1, y1 + pad)
    img_out = img_out.crop((x0, y0, x1 + 1, y1 + 1))
    print(f"  主体bbox: ({x0},{y0})-({x1},{y1})  裁后尺寸: {img_out.size}")
    return img_out

ROLE = {
    "微信图片_20261129205634_19_41": "eat_full",    # 2/7 全身张嘴
    "微信图片_20261129205635_20_41": "eat_half",    # 3/7 半身啃叶
    "微信图片_20261129205636_21_41": "eat_toast",   # 4/7 捧吐司
    "微信图片_20261129205638_22_41": "welcome",     # 5/7 欢迎光临
    "微信图片_20261129205639_23_41": "nap",          # 6/7 抱枕睡觉
}

processed = {}
processed_paths = {}
for p in sorted(RAW.glob("*.png")):
    print("=" * 60)
    print("处理:", p.name, "->", ROLE.get(p.stem, p.stem))
    res = clean(p)
    if res is None:
        continue
    name = ROLE.get(p.stem, p.stem)
    out_path = DRAGON / f"{name}.png"
    res.save(out_path)
    processed[name] = res
    processed_paths[name] = out_path
    print("  已保存:", out_path)

# 7. 拼接预览大图(棋盘格底,标注角色名)供人工检查
names = list(processed)
if names:
    TH = 420
    thumbs = []
    for name in names:
        im = processed[name].copy()
        im.thumbnail((TH * 2, TH))
        thumbs.append((name, im))
    cols = len(thumbs)
    cw = max(t[1].width for t in thumbs) + 24
    ch = TH + 56
    sheet = Image.new("RGB", (cols * cw, ch), (255, 255, 255))
    # 棋盘格
    d = ImageDraw.Draw(sheet)
    step = 16
    for y in range(0, ch, step):
        for x in range(0, cols * cw, step):
            if (x // step + y // step) % 2 == 0:
                d.rectangle([x, y, x + step - 1, y + step - 1], fill=(228, 228, 228))
    for i, (name, im) in enumerate(thumbs):
        x = i * cw + 12
        sheet.paste(im, (x, 36), im)
        d.text((x, 8), f"{name}  {im.width}x{im.height}", fill=(20, 20, 20))
    prev_path = REPORT / "preview_contact_sheet.png"
    sheet.save(prev_path)
    print("=" * 60)
    print("预览大图:", prev_path)
    print(json.dumps({k: str(v) for k, v in processed_paths.items()},
                     ensure_ascii=False, indent=2))

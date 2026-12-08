# -*- coding: utf-8 -*-
"""食料画像(P1-8 因料而食):按扩展名给文件分类、按大小定咀嚼节奏。
分类表可用 config["food_types"] 覆盖(按类整表替换,未给的类沿用默认);
未知扩展名回退通用行为(与 1.1.0 一致)。"""
import os
from pathlib import Path

# 默认扩展名分类表(config food_types 可按类覆盖)
DEFAULT_FOOD_TYPES = {
    "image": ["png", "jpg", "jpeg", "gif", "webp", "svg", "bmp", "ico",
              "tif", "tiff", "heic", "avif"],
    "media": ["mp3", "wav", "flac", "ogg", "m4a", "aac", "mp4", "mkv",
              "mov", "avi", "webm", "flv", "wmv"],
    "code": ["py", "js", "ts", "jsx", "json", "txt", "md", "html", "css",
             "xml", "yml", "yaml", "c", "h", "cpp", "hpp", "java", "cs",
             "go", "rs", "rb", "php", "sql", "sh", "bat", "ps1", "ini",
             "toml", "conf", "log", "csv"],
    "archive": ["zip", "rar", "7z", "exe", "msi", "gz", "bz2", "xz",
                "tar", "iso", "apk", "dmg"],
}

# 混合批次取"数量最多"的一类;数量并列时按此顺序取先者(需求文档列举顺序)
KIND_PRIORITY = ["image", "media", "code", "archive", "empty", "folder",
                 "unknown"]

# 节奏阈值(可按需调整;500MB=多嚼2下,10KB=缩短咀嚼)
BIG_BITE_BYTES = 500 * 1024 * 1024
SMALL_BITE_BYTES = 10 * 1024
CHEW_BIG_MULT = 2.4      # >500MB:约多嚼2下
CHEW_SMALL_MULT = 0.6    # <10KB:缩短咀嚼


def merged_table(cfg: dict) -> dict:
    """默认分类表 + config 覆盖(按类整表替换)"""
    table = {k: list(v) for k, v in DEFAULT_FOOD_TYPES.items()}
    override = (cfg or {}).get("food_types") or {}
    if isinstance(override, dict):
        for k, v in override.items():
            if isinstance(v, list):
                table[k] = [str(x).lower() for x in v]
    return table


def _ext_kind(path: str, table: dict) -> str:
    p = Path(path)
    if p.is_dir():
        return "folder"
    ext = p.suffix.lower().lstrip(".")
    if not ext:
        return "unknown"
    for kind, exts in table.items():
        if ext in exts:
            return kind
    return "unknown"


def profile(paths: list, cfg: dict = None) -> dict:
    """本单食料画像:kind=多数类 / n=数量 / sizes=逐个字节(-1=文件夹/
    取不到)/ has_big=是否含>500MB的单文件。0字节文件归类为 empty。"""
    table = merged_table(cfg)
    kinds, sizes = [], []
    for p in paths:
        try:
            if Path(p).is_dir():
                kinds.append("folder")
                sizes.append(-1)
                continue
            kinds.append(_ext_kind(p, table))
            sizes.append(os.path.getsize(p))
        except OSError:
            kinds.append("unknown")
            sizes.append(-1)
    for i, s in enumerate(sizes):
        if s == 0 and kinds[i] != "folder":
            kinds[i] = "empty"
    counts = {}
    for k in kinds:
        counts[k] = counts.get(k, 0) + 1
    kind, best = "unknown", 0
    for k in KIND_PRIORITY:
        if counts.get(k, 0) > best:
            kind, best = k, counts[k]
    return {
        "kind": kind,
        "n": len(paths),
        "sizes": sizes,
        "has_big": any(s > BIG_BITE_BYTES for s in sizes),
    }


def chew_duration(size: int, base: float) -> float:
    """按文件大小给这一口的咀嚼时长;base=通用咀嚼时长。
    size=-1(文件夹/取不到)用通用时长;>500MB 多嚼2下;<10KB 缩短。"""
    if size is None or size < 0:
        return base
    if size > BIG_BITE_BYTES:
        return base * CHEW_BIG_MULT
    if size < SMALL_BITE_BYTES:
        return base * CHEW_SMALL_MULT
    return base

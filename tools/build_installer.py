# -*- coding: utf-8 -*-
"""生成标准安装包:dist/素龙_安装包_LS-x.y.z.exe(Inno Setup 向导式安装)
前置:
  1. 先运行 tools/build_exe.py 生成 dist/素龙.exe
  2. 本机需安装 Inno Setup 6(官网 https://jrsoftware.org/isinfo.php,
     或 winget install JRSoftware.InnoSetup)
流程:按 core/version.py 生成 tools/installer/version.iss(版本单一来源),
然后调用 ISCC 编译 tools/installer/sulong.iss。
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.version import VERSION, VERSION_TAG  # noqa: E402

ISCC_CANDIDATES = [
    Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
    Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
    Path(r"C:\Program Files (x86)\Inno Setup 5\ISCC.exe"),
]

VERSION_ISS = """; 本文件由 tools/build_installer.py 按 core/version.py 自动生成,勿手改。
#define MyAppVer "{ver}"
#define MyAppVerTag "{tag}"
"""


def write_version_iss():
    out = ROOT / "tools" / "installer" / "version.iss"
    out.write_text(VERSION_ISS.format(ver=VERSION, tag=VERSION_TAG),
                   encoding="utf-8")


def find_iscc() -> Path:
    hit = [p for p in ISCC_CANDIDATES if p.exists()]
    if hit:
        return hit[0]
    raise SystemExit(
        "未找到 ISCC.exe(Inno Setup 6 编译器)。\n"
        "安装方式任选:\n"
        "  winget install JRSoftware.InnoSetup\n"
        "  或官网下载 https://jrsoftware.org/isdl.php\n"
        "装好后重新运行本脚本。")


def main():
    exe = ROOT / "dist" / "素龙.exe"
    if not exe.exists():
        raise SystemExit("dist/素龙.exe 不存在,请先运行 tools/build_exe.py")
    iscc = find_iscc()
    write_version_iss()
    print("[installer]", iscc)
    r = subprocess.run([str(iscc), str(ROOT / "tools" / "installer" / "sulong.iss")],
                       cwd=ROOT)
    if r.returncode != 0:
        sys.exit(f"[installer] Inno Setup 编译失败, exit={r.returncode}")
    out = ROOT / "dist" / f"素龙_安装包_{VERSION_TAG}.exe"
    print(f"[installer] 完成: {out} ({out.stat().st_size/1024/1024:.1f} MB)")


if __name__ == "__main__":
    main()

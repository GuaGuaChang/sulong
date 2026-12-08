# -*- coding: utf-8 -*-
"""P0-5 打包分发:PyInstaller --noconsole --onefile 打包素龙.exe
产物: dist/素龙.exe (同时保留 dist/SulongMunch.exe 原名)
用法: python tools/build_exe.py          # 完整构建
      python tools/build_exe.py --clean  # 先清 build/dist 缓存

版本号单一来源是 core/version.py:构建前自动按它重写 tools/exe_version.txt
(PyInstaller 的版本资源),产物命名一律带版本标签(见 发布规范.md)。
"""
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.version import VERSION, VERSION_TAG, APP_NAME  # noqa: E402

NAME = "SulongMunch"
DIST = ROOT / "dist"

VERSION_FILE_TEMPLATE = """# UTF-8
#
# 本文件由 tools/build_exe.py 按 core/version.py 自动生成,勿手改。
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=({v1}, {v2}, {v3}, 0),
    prodvers=({v1}, {v2}, {v3}, 0),
    mask=0x3F,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0),
  ),
  kids=[
    StringFileInfo(
      [
        StringTable(
          "080404b0",
          [
            StringStruct("CompanyName", "罗曼城"),
            StringStruct("FileDescription", "{desc}"),
            StringStruct("FileVersion", "{ver} ({tag})"),
            StringStruct("InternalName", "{name}"),
            StringStruct("LegalCopyright", "© 2026 罗曼城"),
            StringStruct("OriginalFilename", "素龙.exe"),
            StringStruct("ProductName", "{app}"),
            StringStruct("ProductVersion", "{tag}"),
          ],
        )
      ]
    ),
    VarFileInfo([VarStruct("Translation", [2052, 1200])]),
  ],
)
"""


def write_version_file():
    parts = [int(x) for x in VERSION.split(".")]
    while len(parts) < 3:
        parts.append(0)
    txt = VERSION_FILE_TEMPLATE.format(
        v1=parts[0], v2=parts[1], v3=parts[2],
        desc=f"{APP_NAME} —— 吃文件的桌宠",
        ver=VERSION, tag=VERSION_TAG, name=NAME, app=APP_NAME)
    (ROOT / "tools" / "exe_version.txt").write_text(txt, encoding="utf-8")


def main():
    clean = "--clean" in sys.argv
    if clean:
        for d in (ROOT / "build", DIST, ROOT / f"{NAME}.spec"):
            if d.is_dir():
                shutil.rmtree(d, ignore_errors=True)
            elif d.exists():
                d.unlink()

    # 版本资源按单一来源重写
    write_version_file()

    # 图标缺失时先生成
    ico = ROOT / "assets" / "app.ico"
    if not ico.exists():
        subprocess.run([sys.executable, str(ROOT / "tools" / "make_ico.py")],
                       check=True)

    t0 = time.time()
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconsole", "--onefile", "--clean", "--noconfirm",
        "--name", NAME,
        "--icon", str(ico),
        "--version-file", str(ROOT / "tools" / "exe_version.txt"),
        # 素材打进包(frozen 时从 _MEIPASS 读取);report是测试产物不打包
        "--add-data", f"{ROOT / 'assets' / 'dragon'};assets/dragon",
        str(ROOT / "main.py"),
    ]
    print("[build]", " ".join(str(c) for c in cmd[:14]), "...")
    r = subprocess.run([str(c) for c in cmd], cwd=ROOT)
    if r.returncode != 0:
        sys.exit(f"[build] PyInstaller 失败, exit={r.returncode}")

    exe = DIST / f"{NAME}.exe"
    target = DIST / "素龙.exe"
    if exe.exists():
        shutil.copy2(exe, target)
    secs = time.time() - t0
    size_mb = target.stat().st_size / 1024 / 1024 if target.exists() else -1
    print(f"[build] 完成: {target} ({VERSION_TAG})")
    print(f"[build] 耗时 {secs:.1f}s, 体积 {size_mb:.1f} MB")


if __name__ == "__main__":
    main()

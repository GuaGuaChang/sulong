# -*- coding: utf-8 -*-
"""P0-5 打包分发 + ENG-5 瘦身:PyInstaller --noconsole --onefile 打包素龙.exe
产物: dist/素龙.exe (同时保留 dist/SulongMunch.exe 原名)
用法: python tools/build_exe.py             # 完整构建(全部排除组生效)
      python tools/build_exe.py --clean     # 先清 build/dist 缓存
      python tools/build_exe.py --groups 3  # 只启用排除组 1~3(ENG-5 逐组回归用)

版本号单一来源是 core/version.py:构建前自动按它重写 tools/exe_version.txt
(PyInstaller 的版本资源),产物命名一律带版本标签(见 发布规范.md)。

ENG-5 排除组(需求文档 v1.2):逐组排除、每排一组跑一次 exe 回归,便于把
问题定位到组。默认全部启用;--groups N 只启用第 1~N 组(增量回归用)。
  G1 numpy(含 OpenBLAS)    主程序未用,打包时被连带收入
  G2 软件 OpenGL 兜底       opengl32sw.dll + Qt6OpenGL,纯控件绘制不依赖
  G3 Qml/Quick/Pdf/虚拟键盘  程序只用了 Widgets
  G4 Pillow                嘴部取色已改 QImage(sprites.py),主程序不再依赖
  G5 Qt 全语种翻译(.qm)     程序没有用到标准对话框
  G6 OpenSSL(TLS 后端)     QtNetwork 只用 QLocalSocket,不需要 TLS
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
SPEC_PATH = ROOT / f"{NAME}.spec"

# ENG-5 排除组定义:
#   excludes —— Analysis 的模块排除(pyinstaller 顺带不收其依赖)
#   ban      —— 二进制/数据按路径小写子串匹配(DLL、插件)
#   suffix   —— 按路径小写后缀匹配(如 .qm 翻译)
EXCLUDE_GROUPS = {
    1: {"label": "numpy(含OpenBLAS)", "excludes": ["numpy"], "ban": []},
    2: {"label": "软件OpenGL兜底(opengl32sw+Qt6OpenGL)", "excludes": [],
        "ban": ["opengl32sw", "qt6opengl"]},
    3: {"label": "Qml/Quick/Pdf/虚拟键盘", "excludes": [],
        "ban": ["qt6qml", "qt6quick", "qt6pdf", "qt6virtualkeyboard",
                "virtualkeyboardplugin", "qtuiotouchplugin", "qmltooling",
                "imageformats/qpdf"]},
    4: {"label": "Pillow", "excludes": ["PIL"], "ban": []},
    5: {"label": "Qt全语种翻译(.qm)", "excludes": [], "ban": [],
        "suffix": [".qm"]},
    6: {"label": "OpenSSL TLS后端", "excludes": [],
        "ban": ["libcrypto-3", "libssl-3", "qopensslbackend"]},
}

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


def make_spec(enabled: int) -> None:
    """按启用的排除组数生成 spec(含二进制过滤)。"""
    excludes, ban, suffix = [], [], []
    for g in sorted(EXCLUDE_GROUPS):
        if g > enabled:
            continue
        cfg = EXCLUDE_GROUPS[g]
        excludes += cfg["excludes"]
        ban += cfg["ban"]
        suffix += cfg.get("suffix", [])
    # spec 是 Python 源码,路径一律用正斜杠,避免 \U 等转义陷阱
    entry = (ROOT / "main.py").as_posix()
    dragon = (ROOT / "assets" / "dragon").as_posix()
    sounds = (ROOT / "assets" / "sounds").as_posix()
    verfile = (ROOT / "tools" / "exe_version.txt").as_posix()
    ico = (ROOT / "assets" / "app.ico").as_posix()
    spec = f'''# -*- mode: python ; coding: utf-8 -*-
# 本文件由 tools/build_exe.py 自动生成(ENG-5 分组排除),勿手改。
a = Analysis(
    ['{entry}'],
    pathex=[],
    binaries=[],
    datas=[('{dragon}', 'assets/dragon'),
           ('{sounds}', 'assets/sounds')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={{}},
    runtime_hooks=[],
    excludes={excludes!r},
    noarchive=False,
    optimize=0,
)

# —— ENG-5 排除过滤:按启用的组过滤二进制与数据(dest 路径统一小写比较) ——
_BAN_SUBSTR = {ban!r}
_BAN_SUFFIX = {suffix!r}


def _keep(entry):
    dest = entry[0].replace(chr(92), '/').lower()
    if any(dest.endswith(s) for s in _BAN_SUFFIX):
        return False
    return not any(s in dest for s in _BAN_SUBSTR)


a.binaries = [b for b in a.binaries if _keep(b)]
a.datas = [d for d in a.datas if _keep(d)]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='{NAME}',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    version='{verfile}',
    icon=['{ico}'],
)
'''
    SPEC_PATH.write_text(spec, encoding="utf-8")


def main():
    clean = "--clean" in sys.argv
    enabled = len(EXCLUDE_GROUPS)
    if "--groups" in sys.argv:
        enabled = int(sys.argv[sys.argv.index("--groups") + 1])

    if clean:
        for d in (ROOT / "build", DIST, SPEC_PATH):
            if d.is_dir():
                shutil.rmtree(d, ignore_errors=True)
            elif d.exists():
                d.unlink()

    # 版本资源按单一来源重写
    write_version_file()

    # 图标缺失时先生成;音效素材缺失时先生成(P1-6)
    ico = ROOT / "assets" / "app.ico"
    if not ico.exists():
        subprocess.run([sys.executable, str(ROOT / "tools" / "make_ico.py")],
                       check=True)
    if not (ROOT / "assets" / "sounds" / "chew.wav").exists():
        subprocess.run([sys.executable, str(ROOT / "tools" / "make_sounds.py")],
                       check=True)

    labels = " + ".join(EXCLUDE_GROUPS[g]["label"].split("(")[0]
                        for g in sorted(EXCLUDE_GROUPS) if g <= enabled)
    print(f"[build] 排除组({enabled}/{len(EXCLUDE_GROUPS)}): {labels or '无'}")

    make_spec(enabled)

    t0 = time.time()
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
           str(SPEC_PATH.name)]
    print("[build]", " ".join(cmd))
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

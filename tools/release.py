# -*- coding: utf-8 -*-
"""一键发布:重建exe → 质量门(selftest+flowtest)→ 生成zip → 复制到桌面 → 恢复素龙
用法:
  python tools/release.py           # 按 core/version.py 当前版本发布
  python tools/release.py 1.2.0     # 先把版本改为 1.2.0(LS-1.2.0)再发布
约定与命名见 发布规范.md;质量门不过则不出包(退出码非0,桌面无新包)。
"""
import ctypes
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
ENV = {**os.environ, "PYTHONUTF8": "1"}
DIST = ROOT / "dist"


def sh(*cmd, capture=True):
    return subprocess.run([str(c) for c in cmd], cwd=str(ROOT),
                          capture_output=capture, text=True,
                          encoding="utf-8", errors="replace", env=ENV)


def kill_pets():
    """只结束素龙自身进程(ENG-5):素龙.exe 按映像名;pythonw.exe 按命令行
    匹配本项目 main.py 精确结束,不再误杀本机其它 pythonw 程序。"""
    subprocess.run(["taskkill", "/IM", "素龙.exe", "/F"], capture_output=True)
    pattern = f"*{ROOT}*main.py*"
    ps = ("Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe'\" | "
          f"Where-Object {{ $_.CommandLine -like '{pattern}' }} | "
          "Select-Object -ExpandProperty ProcessId")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                       capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    for pid in re.findall(r"\d+", r.stdout or ""):
        subprocess.run(["taskkill", "/PID", pid, "/F"], capture_output=True)


def set_version(v: str):
    if not re.fullmatch(r"\d+\.\d+\.\d+", v):
        raise SystemExit(f"版本号格式应为 x.y.z,收到: {v}")
    vp = ROOT / "core" / "version.py"
    s = vp.read_text(encoding="utf-8")
    s = re.sub(r'VERSION = "[^"]+"', f'VERSION = "{v}"', s)
    s = re.sub(r'VERSION_TAG = "[^"]+"', f'VERSION_TAG = "LS-{v}"', s)
    vp.write_text(s, encoding="utf-8")


def desktop_dir() -> Path:
    """真实桌面路径(Win32 SHGetKnownFolderPath,原生Unicode无编码坑;
    中文用户名/OneDrive重定向都能正确解析)。失败回退 ~/Desktop。"""
    try:
        class GUID(ctypes.Structure):
            _fields_ = [("D1", ctypes.c_ulong), ("D2", ctypes.c_ushort),
                        ("D3", ctypes.c_ushort),
                        ("D4", ctypes.c_ubyte * 8)]
        g = GUID(0xB4BFCC3A, 0xDB2C, 0x424C,
                 (0xB0, 0x29, 0x7F, 0xE9, 0x9A, 0x87, 0xC6, 0x41))
        buf = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(
                ctypes.byref(g), 0, None, ctypes.byref(buf)) == 0 and buf.value:
            return Path(buf.value)
    except Exception:
        pass
    return Path.home() / "Desktop"


def restart_pet():
    pyw = Path(sys.executable).with_name("pythonw.exe")
    if not pyw.exists():
        pyw = Path(sys.executable)
    # 绝对路径启动(ENG-5):kill_pets 按命令行里的项目路径精确匹配,
    # 相对路径会让重启后的素龙无法被识别
    subprocess.Popen([str(pyw), str(ROOT / "main.py")], cwd=str(ROOT),
                     creationflags=0x00000008)   # DETACHED_PROCESS


def print_tail(text: str, n: int = 6):
    lines = [l for l in (text or "").splitlines() if l.strip()]
    for l in lines[-n:]:
        print("    " + l)


def main():
    if len(sys.argv) > 1:
        set_version(sys.argv[1])
    from core.version import VERSION_TAG   # set_version 之后才导入,拿最新值
    print(f"[release] 版本: {VERSION_TAG}")

    print("[1/7] 结束运行中的素龙(测试需要独占单实例)...")
    kill_pets()

    print("[2/7] 重建 exe(约1~2.5分钟)...")
    r = sh(sys.executable, "tools/build_exe.py", capture=False)
    if r.returncode != 0:
        restart_pet()
        sys.exit("[release] FAIL: build_exe 失败")

    print("[3/7] 质量门 selftest...")
    r = sh(sys.executable, "main.py", "--selftest")
    st_ok = (r.returncode == 0 and "[PASS]" in (r.stdout or "")
             and "[FAIL]" not in (r.stdout or ""))
    print_tail(r.stdout)
    if not st_ok:
        print_tail(r.stderr, 10)
        restart_pet()
        sys.exit("[release] FAIL: selftest 质量门未过,不出包")

    print("[4/7] 质量门 flowtest(12用例,约1分钟)...")
    r = sh(sys.executable, "main.py", "--flowtest")
    ft_out = r.stdout or ""
    ft_ok = (r.returncode == 0 and "[FAIL]" not in ft_out
             and "PASS" in ft_out)
    print_tail(ft_out, 4)
    if not ft_ok:
        print_tail(r.stderr, 10)
        restart_pet()
        sys.exit("[release] FAIL: flowtest 质量门未过,不出包")

    print("[5/7] 生成 zip 安装包...")
    r = sh(sys.executable, "tools/build_zip.py", capture=False)
    if r.returncode != 0:
        restart_pet()
        sys.exit("[release] FAIL: build_zip 失败")
    zips = sorted(DIST.glob("素龙_安装包_*.zip"),
                  key=lambda p: p.stat().st_mtime, reverse=True)
    if not zips:
        restart_pet()
        sys.exit("[release] FAIL: dist 下没有生成 zip")
    zip_path = zips[0]

    print("[6/7] 复制到桌面...")
    desk = desktop_dir()
    dest = desk / zip_path.name
    shutil.copy2(zip_path, dest)

    print("[7/7] 重启源码模式素龙...")
    restart_pet()
    time.sleep(1.0)

    mb = dest.stat().st_size / 1024 / 1024
    print()
    print("=" * 46)
    print(f"[release] 完成 {VERSION_TAG}")
    print(f"[release] 桌面: {dest}")
    print(f"[release] 体积: {mb:.1f} MB")
    print("[release] 质量门: selftest PASS / flowtest 12用例 PASS")


if __name__ == "__main__":
    main()

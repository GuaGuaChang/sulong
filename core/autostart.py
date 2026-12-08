# -*- coding: utf-8 -*-
"""开机自启:HKCU Run 注册表项(无需管理员权限)"""
import sys
import winreg
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_NAME = "SulongMunch"


def autostart_command() -> str:
    """返回自启命令行:打包后是exe,源码运行是pythonw+脚本"""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    main_py = Path(__file__).resolve().parent.parent / "main.py"
    py = Path(sys.executable)
    pyw = py.with_name("pythonw.exe")
    interpreter = pyw if pyw.exists() else py
    return f'"{interpreter}" "{main_py}"'


def autostart_is_on() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, APP_NAME)
            return True
    except OSError:
        return False


def autostart_set(on: bool, command: str) -> bool:
    """设置/删除自启,返回是否成功"""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                            winreg.KEY_SET_VALUE) as k:
            if on:
                winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, command)
            else:
                try:
                    winreg.DeleteValue(k, APP_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False

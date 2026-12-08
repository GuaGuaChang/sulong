# -*- coding: utf-8 -*-
"""诊断素龙进程的窗口:句柄/可见性/矩形/扩展样式"""
import sys, io, ctypes
import ctypes.wintypes as wt

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

user32 = ctypes.windll.user32
PID = int(sys.argv[1])
found = []


@ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
def cb(hwnd, lparam):
    p = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
    if p.value == PID:
        r = wt.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        ex = user32.GetWindowLongW(hwnd, -20) & 0xFFFFFFFF
        found.append({
            "hwnd": hex(hwnd),
            "visible": bool(user32.IsWindowVisible(hwnd)),
            "rect": (r.left, r.top, r.right, r.bottom),
            "exstyle": hex(ex),
            "topmost": bool(ex & 0x8),
            "noactivate": bool(ex & 0x08000000),
            "layered": bool(ex & 0x80000),
            "toolwin": bool(ex & 0x80),
        })
    return True


user32.EnumWindows(cb, 0)
print(f"PID {PID} 的顶层窗口: {len(found)} 个")
for w in found:
    print(" ", w)

# 我这个诊断进程看到的桌面坐标系
SM_CXSCREEN, SM_CYSCREEN = 0, 1
print("本进程看到的屏幕:", user32.GetSystemMetrics(SM_CXSCREEN), "x",
      user32.GetSystemMetrics(SM_CYSCREEN))
desk = user32.GetDesktopWindow()
r = wt.RECT()
user32.GetWindowRect(desk, ctypes.byref(r))
print("桌面窗口矩形:", (r.left, r.top, r.right, r.bottom))
for w in found:
    if w["visible"]:
        dpi = user32.GetDpiForWindow(int(w["hwnd"], 16))
        print("可见窗口的DPI:", dpi, "=>", w["hwnd"])

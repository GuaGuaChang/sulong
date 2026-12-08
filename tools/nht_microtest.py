# -*- coding: utf-8 -*-
"""微测试:验证 PySide6 nativeEventFilter 能否返回 (handled, result) 元组
用于 WM_NCHITTEST 点击穿透方案的前置验证
"""
import ctypes
import ctypes.wintypes as wt
import sys, io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

from PySide6.QtCore import QAbstractNativeEventFilter, QPoint, Qt
from PySide6.QtWidgets import QApplication, QWidget


class _MSG(ctypes.Structure):
    _fields_ = [("hwnd", ctypes.c_void_p), ("message", ctypes.c_uint),
                ("wParam", ctypes.c_size_t), ("lParam", ctypes.c_ssize_t)]


WM_NCHITTEST = 0x0084
seen = []
errors = []


class Filter(QAbstractNativeEventFilter):
    def nativeEventFilter(self, eventType, message):
        try:
            if bytes(eventType) != b"windows_generic_MSG":
                return False, 0
            msg = _MSG.from_address(int(message))
            if msg.message == WM_NCHITTEST:
                seen.append(msg.hwnd)
                return True, -1   # HTTRANSPARENT
        except Exception as e:
            errors.append(repr(e))
            return False, 0
        return False, 0


app = QApplication(sys.argv)
w = QWidget()
w.setWindowFlags(Qt.FramelessWindowHint)
w.resize(200, 200)
w.move(100, 100)
w.show()
app.processEvents()

f = Filter()
app.installNativeEventFilter(f)
app.processEvents()

hwnd = int(w.winId())
g = w.frameGeometry()  # 逻辑坐标
dpr = w.devicePixelRatioF()
# 窗口中心点的物理屏幕坐标
gx = (g.center().x()) * dpr
gy = (g.center().y()) * dpr
lparam = (int(gy) << 16) | (int(gx) & 0xFFFF)

user32 = ctypes.windll.user32
user32.SendMessageTimeoutW.restype = ctypes.c_ssize_t
user32.SendMessageTimeoutW.argtypes = [ctypes.c_void_p, ctypes.c_uint,
                                       ctypes.c_size_t, ctypes.c_ssize_t,
                                       ctypes.c_uint, ctypes.c_uint,
                                       ctypes.POINTER(ctypes.c_ssize_t)]
res_buf = ctypes.c_ssize_t()
ok = user32.SendMessageTimeoutW(hwnd, WM_NCHITTEST, 0, lparam, 0x0002, 1000,
                                 ctypes.byref(res_buf))
print("SendMessageTimeout ok=", bool(ok), " result=", res_buf.value)
print("过滤器看到的NCHITTEST次数:", len(seen), " 异常:", errors[:3])
verdict = "SUPPORTED: 元组返回值有效" if (ok and res.value == -1 and not errors) else \
          ("PARTIAL: 有异常" if errors else "UNSUPPORTED")
print("结论:", verdict)
sys.exit(0)

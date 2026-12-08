# -*- coding: utf-8 -*-
"""桌面"在场"检测(win32):素龙此刻是否应该躲起来。

三个信号,任一命中即隐藏:
1. 全屏窗口  : 素龙所在显示器上存在"无边框、可见、铺满整屏"的顶层窗口
               (游戏/视频/F11等)。普通最大化窗口带标题栏且只占工作区,
               不会被误判。
2. 其它桌面  : 用文档化COM接口 IVirtualDesktopManager 查询素龙窗口是否
               在当前虚拟桌面。查询失败返回 None(不确定,不据此隐藏)。
3. 自身cloak : DWM把窗口标记为"对shell不可见"(通常是用户切到了其它
               虚拟桌面),此时无论COM查询结果如何都应隐藏。

所有函数在非Windows平台返回"不隐藏",且绝不出异常(内部兜底)。
"""
import ctypes
import sys
from ctypes import wintypes

if sys.platform == "win32":
    user32 = ctypes.windll.user32
    ole32 = ctypes.windll.ole32
    dwmapi = ctypes.windll.dwmapi

    GWL_STYLE = -16
    GWL_EXSTYLE = -20
    WS_CAPTION = 0x00C00000            # 带标题栏 = 普通窗口
    WS_EX_TOOLWINDOW = 0x00000080      # 小工具窗不参与全屏判定
    MONITOR_DEFAULTTONEAREST = 2
    DWMWA_CLOAKED = 14
    CLSCTX_ALL = 23

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD),
                    ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT),
                    ("dwFlags", wintypes.DWORD)]

    _WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL,
                                      wintypes.HWND, wintypes.LPARAM)

    # 这些是"桌面本体/系统面板",铺满整屏也不算"程序全屏"
    _SHELL_EXCLUDE = {"Progman", "WorkerW", "Shell_TrayWnd",
                      "Shell_SecondaryTrayWnd", "Windows.UI.Core.CoreWindow"}

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", ctypes.c_ulong),
                    ("Data2", ctypes.c_ushort),
                    ("Data3", ctypes.c_ushort),
                    ("Data4", ctypes.c_ubyte * 8)]

    def _guid(s: str):
        g = GUID()
        hr = ole32.CLSIDFromString(ctypes.c_wchar_p(s), ctypes.byref(g))
        if hr != 0:
            raise OSError(f"CLSIDFromString failed: {hr:#x}")
        return g

    # IVirtualDesktopManager(文档化接口,Win10+)。
    # 新版Windows(2026 26300+实测)把实现类的CLSID换成了新GUID,老系统仍是
    # 经典GUID,两个都试。
    _CLSIDS_VDM = [_guid("{AA509086-5CA9-4C25-8F95-589D3C07B48A}"),
                   _guid("{AA509086-5CA1-4DDF-9117-6D7C99AF02AE}")]
    _IID_IVDM = _guid("{A5CD92FF-29BE-454C-8D04-D82879FB3F1B}")
    _vdm = None            # 接口指针(进程内缓存)
    _vdm_tried = False     # 创建失败也只试一次,避免每0.4s重试


def _get_class_name(hwnd) -> str:
    buf = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(wintypes.HWND(hwnd), buf, 64)
    return buf.value


def _is_cloaked(hwnd) -> bool:
    """DWM是否把该窗口标记为cloak(对shell不可见:其它桌面/UWP挂起等)"""
    v = wintypes.DWORD(0)
    if dwmapi.DwmGetWindowAttribute(wintypes.HWND(hwnd), DWMWA_CLOAKED,
                                    ctypes.byref(v), ctypes.sizeof(v)) != 0:
        return False
    return v.value != 0


def monitor_rect_of(hwnd):
    """hwnd所在显示器的整屏矩形(left, top, right, bottom);失败返回None"""
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(MONITORINFO)
    hmon = user32.MonitorFromWindow(wintypes.HWND(hwnd),
                                    MONITOR_DEFAULTTONEAREST)
    if not hmon or not user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
        return None
    rc = mi.rcMonitor
    return rc.left, rc.top, rc.right, rc.bottom


def fullscreen_hwnd(pet_hwnd, monitor=None):
    """是否存在铺满(pet所在)显示器的无边框全屏窗口;有返回hwnd,无返回None"""
    if sys.platform != "win32":
        return None
    rect = monitor or monitor_rect_of(pet_hwnd)
    if rect is None:
        return None
    ml, mt, mr, mb = rect
    tol = 2                     # 全屏窗口允许2px越界误差
    hit = []

    def cb(hwnd, lparam):
        try:
            if hwnd == pet_hwnd or not user32.IsWindowVisible(hwnd) \
                    or user32.IsIconic(hwnd) or _is_cloaked(hwnd):
                return True
            if _get_class_name(hwnd) in _SHELL_EXCLUDE:
                return True     # 桌面本体/任务栏不算"程序"
            if user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOOLWINDOW:
                return True
            if user32.GetWindowLongW(hwnd, GWL_STYLE) & WS_CAPTION:
                return True     # 带标题栏:普通窗口(最大化也只占工作区)
            r = wintypes.RECT()
            if not user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(r)):
                return True
            if (r.left <= ml + tol and r.top <= mt + tol
                    and r.right >= mr - tol and r.bottom >= mb - tol):
                hit.append(hwnd)
                return False    # 找到了,提前结束枚举
        except Exception:
            pass
        return True

    proc = _WNDENUMPROC(cb)
    user32.EnumWindows(proc, 0)
    return hit[0] if hit else None


def _virtual_desktop_manager():
    """懒创建并缓存 IVirtualDesktopManager 指针;失败返回None"""
    global _vdm, _vdm_tried
    if _vdm_tried:
        return _vdm
    _vdm_tried = True
    try:
        # 纯python进程可能没初始化COM;Qt应用里通常已OleInitialize(STA),
        # 这里S_OK/S_FALSE都无妨,已初始化成MTA时这调用失败也不影响后续
        ole32.CoInitializeEx(None, 2)
        for clsid in _CLSIDS_VDM:
            pp = ctypes.c_void_p()
            hr = ole32.CoCreateInstance(ctypes.byref(clsid), None, CLSCTX_ALL,
                                        ctypes.byref(_IID_IVDM),
                                        ctypes.byref(pp))
            if hr == 0 and pp:
                _vdm = pp
                break
    except Exception:
        _vdm = None
    return _vdm


def on_other_desktop(hwnd):
    """素龙窗口是否不在当前虚拟桌面。
    True=不在(该隐藏);False=在;None=查询失败(不确定,不据此隐藏)"""
    if sys.platform != "win32":
        return None
    mgr = _virtual_desktop_manager()
    if not mgr or not hwnd:
        return None
    try:
        pv = ctypes.cast(mgr, ctypes.POINTER(ctypes.c_void_p))
        vt = ctypes.cast(pv.contents, ctypes.POINTER(ctypes.c_void_p))
        proto = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p,
                                   wintypes.HWND,
                                   ctypes.POINTER(wintypes.BOOL))
        fn = proto(vt[3])                    # vtable[3] = IsWindowOnCurrentVirtualDesktop
        out = wintypes.BOOL(False)
        hr = fn(mgr, wintypes.HWND(hwnd), ctypes.byref(out))
        if hr == 0:
            return not out.value
    except Exception:
        pass
    return None


def self_cloaked(hwnd) -> bool:
    """素龙自己是否被DWM cloak(用户切到其它桌面时shell可能直接隐掉它)"""
    if sys.platform != "win32" or not hwnd:
        return False
    try:
        return _is_cloaked(hwnd)
    except Exception:
        return False


def should_hide(pet_hwnd):
    """综合判定。返回(是否隐藏, 原因标签,逗号分隔)。永不抛异常。"""
    if sys.platform != "win32" or not pet_hwnd:
        return (False, "")
    reasons = []
    try:
        if fullscreen_hwnd(pet_hwnd) is not None:
            reasons.append("fullscreen")
        if on_other_desktop(pet_hwnd) is True:
            reasons.append("other_desktop")
        if self_cloaked(pet_hwnd):
            reasons.append("cloaked")
    except Exception:
        pass
    return (bool(reasons), ",".join(reasons))


# ============================================================
# P1-9 自动隐身信号:演示模式 / 勿扰静默(SHQueryUserNotificationState)
# ============================================================

def presentation_active() -> bool:
    """系统处于"演示模式"(PowerPoint/WPS 放映)或系统静默时段(勿扰类)
    时为 True。SHQueryUserNotificationState,失败一律 False(绝不误伤)。
    映射(2026-12-08 开发机口径):QUNS_PRESENTATION_MODE(4)=放映,
    QUNS_QUIET_TIME(6)=系统静默;专注助手各机器映射不同,未覆盖的值由
    全屏/cloak 信号兜底。"""
    if sys.platform != "win32":
        return False
    try:
        shell32 = ctypes.windll.shell32
        state = ctypes.c_int()
        if shell32.SHQueryUserNotificationState(
                ctypes.byref(state)) != 0:
            return False
        QUNS_PRESENTATION_MODE, QUNS_QUIET_TIME = 4, 6
        return state.value in (QUNS_PRESENTATION_MODE, QUNS_QUIET_TIME)
    except Exception:
        return False

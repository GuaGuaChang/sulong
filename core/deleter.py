# -*- coding: utf-8 -*-
"""后台线程执行回收站删除(send2trash),结果通过Qt信号回到主线程。
drive_is_fixed:拦截U盘/网络盘(那类盘没有回收站,send2trash会真删)"""
import ctypes
import ntpath
import sys
import threading

from PySide6.QtCore import QObject, Signal
from send2trash import send2trash

DRIVE_FIXED = 3


def drive_is_fixed(path: str) -> bool:
    """路径是否在本地固定盘(C:/D:...)上。
    U盘/网络盘/光驱通常没有回收站,send2trash在那类盘上会直接删除,
    违背"只进回收站"的承诺 -> 上层整单拒收。"""
    if sys.platform != "win32":
        return True
    drive = ntpath.splitdrive(str(path))[0]
    if not drive:
        return False          # 相对路径,拿不准来源 -> 不吃
    if drive.startswith("\\\\"):
        return False          # UNC 网络路径(\\server\share)
    root = drive if drive.endswith("\\") else drive + "\\"
    try:
        return ctypes.windll.kernel32.GetDriveTypeW(root) == DRIVE_FIXED
    except Exception:
        return False


class TrashWorker(QObject):
    """逐个send2trash;结束发 finished(list[dict])。ok字段=该文件是否成功进回收站"""

    finished = Signal(list)

    def __init__(self, paths: list):
        super().__init__()
        self.paths = [str(p) for p in paths]

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        results = []
        for p in self.paths:
            try:
                send2trash(p)
                results.append({"path": p, "ok": True, "err": ""})
            except Exception as e:  # 文件被占用/无权限等
                results.append({"path": p, "ok": False, "err": str(e)})
        self.finished.emit(results)

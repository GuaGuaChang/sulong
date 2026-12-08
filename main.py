# -*- coding: utf-8 -*-
"""罗曼城·素龙 桌宠入口
用法: 双击 启动素龙.bat 或: pythonw main.py   (日常运行,无黑窗)
      python main.py --selftest               (自动化测试)
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


class _NullIO:
    """--noconsole 打包后 sys.stdout/stderr 可能为 None,print 会抛异常
    卡死退出流程;兜底成黑洞。"""

    def write(self, *_a):
        pass

    def flush(self):
        pass


if getattr(sys, "frozen", False):
    if sys.stdout is None:
        sys.stdout = _NullIO()
    if sys.stderr is None:
        sys.stderr = _NullIO()

from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

INSTANCE_KEY = "sulong-munch-pet"


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    # 单实例保护:已在运行则静默退出,双击两次不会出现两条龙
    probe = QLocalSocket()
    probe.connectToServer(INSTANCE_KEY)
    if probe.waitForConnected(300):
        sys.exit(0)
    QLocalServer.removeServer(INSTANCE_KEY)
    server = QLocalServer()          # 持有引用直到程序退出
    if not server.listen(INSTANCE_KEY):
        sys.exit(0)

    from core.pet_window import PetWindow
    test_mode = "--selftest" in sys.argv or "--flowtest" in sys.argv
    if test_mode:
        # 测试静音(P1-6 验收口径:测试听不到声音,断言调用;真实试听在
        # exe 人工验收做)
        from core import sounds
        sounds.set_backend(lambda p: None, lambda: None)
    # 自动化测试模式下停用吸附/在场隐藏/待机小动作/欢迎问候,避免窗口自己
    # 挪动、微动作或欢迎演出干扰截图与阶段判定(测试可单独重新打开)
    win = PetWindow(enable_presence=not test_mode, enable_dock=not test_mode,
                    enable_idle=not test_mode,
                    enable_greetings=not test_mode)
    win.show()
    win.quit_requested.connect(app.quit)
    # 任何退出路径(测试驱动quit/托盘退出/系统关机)都持久化位置
    app.aboutToQuit.connect(win._save_position)

    if "--flowtest" in sys.argv:
        from core.flowtest import FlowTestDriver
        driver = FlowTestDriver(win)     # 必须持有引用,否则定时器随对象被GC
        driver.run()
    elif "--selftest" in sys.argv:
        from core.selftest import SelfTestDriver
        driver = SelfTestDriver(win)
        driver.run()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()

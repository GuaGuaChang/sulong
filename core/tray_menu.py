# -*- coding: utf-8 -*-
"""托盘菜单(ENG-1 从 pet_window 拆出,纯重构行为不变):
重置位置 / 贴边吸附开关 / 全屏隐藏开关 / 开机自启 / 退出。
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from anim.sprites import SpriteBank  # noqa: F401  确保素材模块可用
from core import config as cfgmod
from core import texts
from core.autostart import autostart_command, autostart_is_on, autostart_set
from core.version import APP_NAME, VERSION_TAG


class TrayMenu:
    """托盘图标与菜单。窗口持有本对象;行为直接作用在窗口/吸附/在场模块上。"""

    def __init__(self, win):
        self.win = win
        icon_pm = win.sprites.scaled("nap", 64)
        icon_pm = icon_pm.scaled(48, 48, Qt.AspectRatioMode.KeepAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)
        self._tray = QSystemTrayIcon(QIcon(icon_pm), win)
        # 悬停提示体现版本号(发布规范:产物与运行态都要可识别版本)
        self._tray.setToolTip(f"{APP_NAME} {VERSION_TAG}")

        menu = QMenu()
        act_reset = menu.addAction("重置位置(右下角)")
        act_reset.triggered.connect(self._reset_pos)

        act_dock = menu.addAction("贴边自动吸附隐藏")
        act_dock.setCheckable(True)
        act_dock.setChecked(win._dock.enabled)
        act_dock.triggered.connect(self._toggle_dock)

        act_presence = menu.addAction("全屏/切换桌面时隐藏")
        act_presence.setCheckable(True)
        act_presence.setChecked(win._presence_enabled)
        act_presence.triggered.connect(self._toggle_presence)

        # 隐身/会议模式(P1-9):左键单击托盘也可切换
        act_stealth = menu.addAction("隐身(开会/投屏时用)")
        act_stealth.setCheckable(True)
        act_stealth.setChecked(win._stealth)
        act_stealth.triggered.connect(self._toggle_stealth)
        self._act_stealth = act_stealth

        act_auto = menu.addAction("演示/勿扰时自动隐身")
        act_auto.setCheckable(True)
        act_auto.setChecked(bool(win.cfg.get("auto_stealth", True)))
        act_auto.triggered.connect(self._toggle_auto_stealth)
        self._act_auto = act_auto

        size_menu = menu.addMenu("大小")
        self._size_actions = {}
        for label, h in (("小(75%)", 142), ("中(100%)", 190), ("大(125%)", 238)):
            act = size_menu.addAction(label)
            act.setCheckable(True)
            act.setChecked(int(win.cfg.get("pet_height", 190)) == h)
            act.triggered.connect(lambda _=False, hh=h: self._set_size(hh))
            self._size_actions[h] = act

        act_autostart = menu.addAction("开机自启")
        act_autostart.setCheckable(True)
        act_autostart.setChecked(autostart_is_on())
        act_autostart.triggered.connect(self._toggle_autostart)

        act_sound = menu.addAction("音效")
        act_sound.setCheckable(True)
        act_sound.setChecked(bool(win.cfg.get("sound", True)))
        act_sound.triggered.connect(self._toggle_sound)

        menu.addSeparator()
        act_quit = menu.addAction("退出")
        act_quit.triggered.connect(self._quit)

        self._tray.setContextMenu(menu)
        # P1-9:托盘左键单击 = 隐身/恢复切换
        self._tray.activated.connect(self._on_tray_activated)
        self._tray.show()

    def _on_tray_activated(self, reason):
        from PySide6.QtWidgets import QSystemTrayIcon
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._toggle_stealth()

    # ================= 行为 =================
    def _reset_pos(self):
        win = self.win
        win._dock.edge, win._dock.state = None, "free"
        win._dock.stop_animation()
        win.cfg["position"] = None
        win._place_window()
        win._dock.apply_z_order()
        win._save_position()
        win.flash(texts.pick(win.texts, "tray_reset"))

    def _toggle_dock(self, checked):
        win = self.win
        win._dock.enabled = checked
        win.cfg["edge_dock"] = checked
        cfgmod.save(win.cfg)
        if not checked and win._dock.edge is not None:
            # 已停靠的素龙回到完全可见位置
            win._dock.edge, win._dock.state = None, "free"
            win._dock.stop_animation()
            win.move(win._dock.clamped_home())
            win._dock.apply_z_order()
            win._save_position()
        win.flash(texts.pick(
            win.texts, "tray_dock_on" if checked else "tray_dock_off"))

    def _toggle_presence(self, checked):
        win = self.win
        win._presence_enabled = checked
        win.cfg["presence_hide"] = checked
        cfgmod.save(win.cfg)
        if not checked and win._presence_hidden:
            win._presence_hidden = False
            win._apply_visibility()
        win.flash(texts.pick(
            win.texts, "tray_presence_on" if checked else "tray_presence_off"))

    # ================= 隐身/会议模式(P1-9) =================
    def _toggle_stealth(self):
        now_hidden = self.win.toggle_stealth()
        self._act_stealth.setChecked(now_hidden)

    def _toggle_auto_stealth(self, checked):
        win = self.win
        win.cfg["auto_stealth"] = bool(checked)
        win._auto_stealth_enabled = bool(checked)
        cfgmod.save(win.cfg)
        if not checked:
            win._auto_stealth = False
            win._apply_visibility()
        self.update_tooltip()

    def update_tooltip(self):
        """托盘悬停提示(P1-9):隐身中标明状态,避免忘记恢复"""
        tip = f"{APP_NAME} {VERSION_TAG}"
        if self.win._stealth:
            tip += "(隐身中,左键点我恢复)"
        elif self.win._auto_stealth:
            tip += "(隐身中:演示/勿扰)"
        self._tray.setToolTip(tip)

    def _set_size(self, h):
        win = self.win
        win.apply_size(h)
        for hh, act in self._size_actions.items():
            act.setChecked(hh == int(h))
        key = ("tray_size_small" if h < 190 else
               ("tray_size_same" if h == 190 else "tray_size_large"))
        win.flash(texts.pick(win.texts, key))

    def _toggle_autostart(self, checked):
        win = self.win
        ok = autostart_set(checked, autostart_command())
        win.cfg["autostart"] = checked
        cfgmod.save(win.cfg)
        win.flash(texts.pick(
            win.texts, "tray_autostart_on" if checked else "tray_autostart_off"))
        if not ok:
            win.flash(texts.pick(win.texts, "tray_autostart_fail"))

    def _toggle_sound(self, checked):
        win = self.win
        win.cfg["sound"] = bool(checked)
        cfgmod.save(win.cfg)
        win.flash(texts.pick(
            win.texts, "tray_sound_on" if checked else "tray_sound_off"))

    def _quit(self):
        self.win._save_position()
        self.win.quit_requested.emit()

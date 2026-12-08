# -*- coding: utf-8 -*-
"""全链路测试(用户视角):合成真实Qt拖拽事件,不走 simulate_* 测试后门。
用例:
  T1 拖入悬停->素龙醒来;拖离->回睡
  T2 单文件拖入->张嘴吃->嚼->嗝->文件进回收站
  T3 多文件+文件夹(3项)全部吃掉
  T4 真实锁定文件(句柄占用)->send2trash真实失败->吐回,文件无损
  T5 拖浏览器图片(非本地URL)->提示"只吃本地文件",不卡死
  T6 拖U盘/不存在盘的路径->整单拒收(防真删)
  T7 点击穿透:窗口留白处穿透(HTTRANSPARENT),精灵本体可点(HTCLIENT)
  T8 回收站用户视角核对(COM枚举,原位置含本次标记)
  T9 单击头部->摸头演出->回趴窝(P0-6)
  T10 按住拖动(位移>8px)不触发摸头,窗口位置生效
  T11 2.5s内连点5次->打滚彩蛋->回趴窝
  T12 因料而食:喂图片->类型=image+咀嚼气泡为图片台词(P1-8)
  T13 因料而食:喂0字节文件->类型=empty(P1-8)
  T14 首次欢迎:welcome演出恰一次+滑入+回趴窝,再次出现不重播(P1-7)
  T15 时段问候:注入时钟5时段各出对应台词;久别/非久别分别出/不出回归台词(P1-7)
  T16 音效调用点:投喂触发咀嚼/吞咽/打嗝音效(计数后端断言,P1-6)
  T17 隐身/恢复:toggle隐藏->拖文件不唤出->静音->恢复原位;自动隐身打桩(P1-9)
报告: assets/report/flowtest/report.json + 截图
"""
import ctypes
import json
import subprocess
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import (QEvent, QMimeData, QPoint, QPointF, QTimer, QUrl,
                            Qt)
from PySide6.QtGui import (QDragEnterEvent, QDragLeaveEvent, QDropEvent,
                           QMouseEvent)
from PySide6.QtWidgets import QApplication

from core import config as cfgmod
from core import presence, sounds
from core.pet_window import (PHASE_CHEAD, PHASE_CHEW, PHASE_NAP, PHASE_ROLL,
                             PHASE_WELCOME)

# 源码模式=项目根;打包模式=exe旁边(_MEIPASS会被清掉,不能写)
ROOT = cfgmod.ROOT
OUT = ROOT / "assets" / "report" / "flowtest"
OUT.mkdir(parents=True, exist_ok=True)


def synth_enter(win, urls, pos):
    md = QMimeData()
    md.setUrls(urls)
    ev = QDragEnterEvent(pos, Qt.DropAction.CopyAction, md,
                         Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(win, ev)


def synth_drop(win, urls, pos):
    md = QMimeData()
    md.setUrls(urls)
    ev = QDropEvent(pos, Qt.DropAction.CopyAction, md,
                    Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(win, ev)


def synth_leave(win):
    QApplication.sendEvent(win, QDragLeaveEvent())


def synth_click(win, pos):
    """合成真实鼠标单击(按下+抬起,同点)"""
    press = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(pos),
                        Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                        Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(win, press)
    release = QMouseEvent(QEvent.Type.MouseButtonRelease, QPointF(pos),
                          Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton,
                          Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(win, release)


def synth_drag(win, pos_from, pos_to):
    """合成真实鼠标拖动(按下->移动->抬起,位移>单击阈值)"""
    press = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(pos_from),
                        Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                        Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(win, press)
    tl = win.frameGeometry().topLeft()
    g_to = QPointF(tl.x() + pos_to.x(), tl.y() + pos_to.y())
    move = QMouseEvent(QEvent.Type.MouseMove, QPointF(pos_to), g_to,
                       Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton,
                       Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(win, move)
    release = QMouseEvent(QEvent.Type.MouseButtonRelease, QPointF(pos_to),
                          g_to, Qt.MouseButton.LeftButton,
                          Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(win, release)


def nap_click_points(win):
    """nap精灵上的两个可点击点:头部(face锚点)与肚皮(下缘中央)"""
    fx, fy = win.sprites.anchor("nap", "face")
    rect = win._sprite_rect("nap")
    head = QPointF(rect.left() + fx * rect.width(),
                   rect.top() + fy * rect.height())
    belly = QPointF(rect.center().x(), rect.bottom() - 18)
    return head, belly


class FlowTestDriver:
    def __init__(self, win):
        self.win = win
        self.results = []
        self.report = {"cases": {}, "screenshots": []}
        self.tmp = Path(tempfile.mkdtemp(prefix="sulong_flow_"))
        self.stamp = self.tmp.name                 # 回收站原位置的唯一标记
        self.expected_recycled = []                # 应出现在回收站的文件名
        self._locked_handle = None
        self._done = False

    # ---------- 工具 ----------
    def record(self, tid, ok, detail=""):
        self.results.append((tid, bool(ok), detail))
        self.report["cases"][tid] = {"ok": bool(ok), "detail": detail}
        print(f"[{'PASS' if ok else 'FAIL'}] {tid} | {detail}", flush=True)

    def _after(self, secs, fn):
        def guarded():
            try:
                fn()
            except Exception:
                import traceback
                tb = traceback.format_exc()
                print("[EXCEPTION]\n" + tb, flush=True)
                self.record(f"异常@{getattr(fn, '__name__', '?')}", False,
                            tb.strip().splitlines()[-1][:150])
                self._abort()
        QTimer.singleShot(int(secs * 1000), guarded)

    def _grab(self, name):
        self.win.grab_frame(str(OUT / f"{name}.png"))
        self.report["screenshots"].append(name)

    def _wait_phase(self, phase, timeout, cb):
        t0 = time.time()

        def check():
            if self._done:
                return
            if self.win.phase == phase:
                cb(True)
            elif time.time() - t0 > timeout:
                cb(False)
            else:
                self._after(0.06, check)
        self._after(0.06, check)

    def _abort(self):
        """异常/超时兜底:把已完成的用例落盘并退出,绝不无声卡死"""
        if self._done:
            return
        pending = [tid for tid, ok, _ in self.results if not ok]
        print(f"[flowtest] 中止。未通过: {pending or '(无,但用例没跑完)'}", flush=True)
        self._write_report_and_quit()

    # ---------- 主流程 ----------
    def run(self):
        self._after(0.8, self.t1)
        # 全局兜底:160秒还没跑完就强制收割(点击/类型分发/欢迎问候/音效)
        QTimer.singleShot(160_000, self._abort)

    # T1: 悬停唤醒 / 拖离回睡
    def t1(self):
        f = self.tmp / "喂龙饼干.txt"
        f.write_text("nom", encoding="utf-8")
        self.f_single = f
        urls = [QUrl.fromLocalFile(str(f))]
        was_nap = self.win.phase == PHASE_NAP
        synth_enter(self.win, urls, QPointF(310, 230))
        woke = self.win.phase == "hover"
        self._grab("01_hover_wake")
        synth_leave(self.win)
        slept = self.win.phase == PHASE_NAP
        self.record("T1 悬停唤醒/拖离回睡", was_nap and woke and slept,
                    f"nap={was_nap} hover={woke} leave->nap={slept}")
        self._after(0.3, self.t2)

    # T2: 单文件全链路
    def t2(self):
        urls = [QUrl.fromLocalFile(str(self.f_single))]
        synth_enter(self.win, urls, QPointF(310, 230))
        synth_drop(self.win, urls, QPointF(310, 230))
        self._after(1.2, lambda: self._grab("02_chewing"))
        self._after(2.2, lambda: self._grab("03_burp"))
        self._wait_phase(PHASE_NAP, 12.0, self._t2_done)

    def _t2_done(self, reached):
        gone = not self.f_single.exists()
        res = (self.win.perf or {}).get("result") or []
        ok_all = all(r["ok"] for r in res) and res
        err = ";".join(r["err"][:60] for r in res if not r["ok"])[:120]
        self.expected_recycled.append(self.f_single.name)
        self.record("T2 单文件:吃掉并进回收站", reached and gone and ok_all,
                    f"回趴窝={reached} 原位置消失={gone} 结果ok={ok_all} err={err}")
        self._after(0.3, self.t3)

    # T3: 多文件 + 文件夹
    def t3(self):
        fa = self.tmp / "多文件A.txt"
        fa.write_text("a", encoding="utf-8")
        fb = self.tmp / "多文件B.pdf"
        fb.write_bytes(b"%PDF-1.4 fake")
        d = self.tmp / "素龙套餐文件夹"
        d.mkdir()
        (d / "夹里的小饼干.png").write_bytes(b"\x89PNG fake")
        self.multi = [fa, fb, d]
        urls = [QUrl.fromLocalFile(str(p)) for p in self.multi]
        synth_enter(self.win, urls, QPointF(310, 230))
        synth_drop(self.win, urls, QPointF(310, 230))
        self._after(1.5, lambda: self._grab("04_multi_queue"))
        self._wait_phase(PHASE_NAP, 15.0, self._t3_done)

    def _t3_done(self, reached):
        all_gone = all(not p.exists() for p in self.multi)
        res = (self.win.perf or {}).get("result") or []
        ok_all = len(res) == 3 and all(r["ok"] for r in res)
        self.expected_recycled += [p.name for p in self.multi]
        self.record("T3 多文件+文件夹(3项)", reached and all_gone and ok_all,
                    f"回趴窝={reached} 全部消失={all_gone} 结果={ok_all}")
        self._after(0.3, self.t4)

    # T4: 真实锁定文件 -> 真实失败 -> 吐回
    def t4(self):
        fl = self.tmp / "被锁住的饼干.docx"
        fl.write_text("locked", encoding="utf-8")
        self.locked_path = fl
        self._locked_handle = open(fl, "r")      # 占用句柄,send2trash会真失败
        urls = [QUrl.fromLocalFile(str(fl))]
        synth_enter(self.win, urls, QPointF(310, 230))
        synth_drop(self.win, urls, QPointF(310, 230))
        self._after(1.4, lambda: self._grab("05_spit_back"))
        self._wait_phase(PHASE_NAP, 12.0, self._t4_done)

    def _t4_done(self, reached):
        intact = self.locked_path.exists()
        res = (self.win.perf or {}).get("result") or []
        failed = [r for r in res if not r["ok"]]
        self.record("T4 文件被占用:真实失败并吐回",
                    reached and intact and len(failed) == 1,
                    f"回趴窝={reached} 文件原地无损={intact} 失败数={len(failed)}")
        try:
            self._locked_handle.close()
            self.locked_path.unlink()
        except OSError:
            pass
        self._after(0.3, self.t5)

    # T5: 非本地URL(浏览器拖图)
    def t5(self):
        url = QUrl("https://example.com/cat.png")
        synth_enter(self.win, [url], QPointF(310, 230))
        in_hover = self.win.phase == "hover"
        synth_drop(self.win, [url], QPointF(310, 230))
        back_nap = self.win.phase == PHASE_NAP
        hinted = "只吃本地" in (self.win._flash or "")
        self.record("T5 非本地URL:提示不卡死", in_hover and back_nap and hinted,
                    f"hover={in_hover} 松手回趴窝={back_nap} 提示={hinted}")
        self._after(0.4, self.t6)

    # T6: U盘/不存在盘路径拒收
    def t6(self):
        qpath = "Q:\\sulong_flow\\假U盘文件.txt"
        urls = [QUrl.fromLocalFile(qpath)]
        synth_enter(self.win, urls, QPointF(310, 230))
        synth_drop(self.win, urls, QPointF(310, 230))
        refused = self.win.phase == PHASE_NAP
        hinted = "U盘" in (self.win._flash or "")
        untouched = not Path(qpath).exists()
        self.record("T6 U盘路径:整单拒收防真删",
                    refused and hinted and untouched,
                    f"拒收回趴窝={refused} 提示={hinted}")
        self._after(0.4, self.t7)

    # T7: 点击穿透
    def t7(self):
        hwnd = self.win._hwnd_val
        dpr = self.win.devicePixelRatioF()
        tl = self.win.frameGeometry().topLeft()    # 逻辑全局坐标

        def probe(lox, loy):
            px = int((tl.x() + lox) * dpr)
            py = int((tl.y() + loy) * dpr)
            lparam = (py << 16) | (px & 0xFFFF)
            u32 = ctypes.windll.user32
            u32.SendMessageTimeoutW.restype = ctypes.c_ssize_t
            u32.SendMessageTimeoutW.argtypes = [
                ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t,
                ctypes.c_uint, ctypes.c_uint, ctypes.POINTER(ctypes.c_ssize_t)]
            res = ctypes.c_ssize_t()
            ok = u32.SendMessageTimeoutW(hwnd, 0x0084, 0, lparam, 2, 3000,
                                          ctypes.byref(res))
            return res.value if ok else None

        trans = probe(30, 30)        # 窗口左上留白 -> 期望 HTTRANSPARENT(-1)
        # 本体命中点从精灵锚点动态取(nap的脸/肚皮,实测必为不透明像素),
        # 不再硬编码坐标——硬编码点可能落在精灵透明区,曾导致本用例假失败
        head, belly = nap_click_points(self.win)
        body = None
        for cand in [(head.x(), head.y()), (belly.x(), belly.y()),
                     (270, 221), (310, 280)]:
            v = probe(*cand)         # 精灵本体 -> 期望 HTCLIENT(1)
            if v == 1:
                body = 1
                break
        self.record("T7 点击穿透:留白穿/本体可点",
                    trans == -1 and body == 1,
                    f"留白命中值={trans} 本体命中值={body}")
        self._after(0.3, self.t9)

    # T9: 单击头部 -> 摸头演出 -> 回趴窝
    def t9(self):
        self._wait_phase(PHASE_NAP, 8, self._t9_go)

    def _t9_go(self, ok):
        if not ok:
            self.record("T9 单击摸头", False, "没有回到趴窝,无法开始")
            self._after(0.3, self.t10)
            return
        head, _belly = nap_click_points(self.win)
        synth_click(self.win, head)
        hit = self.win.phase == PHASE_CHEAD
        self._grab("06_click_head")
        self._wait_phase(PHASE_NAP, 4, lambda ok2: self._t9_done(ok and hit and ok2))

    def _t9_done(self, ok):
        self.record("T9 单击摸头", ok, f"点击头部->摸头演出->回趴窝={ok}")
        self._after(0.4, self.t10)

    # T10: 按住拖动(位移>8px)不触发摸头
    def t10(self):
        was_nap = self.win.phase == PHASE_NAP
        pos0 = QPoint(self.win.x(), self.win.y())
        synth_drag(self.win, QPointF(310, 260), QPointF(335, 285))
        moved = (self.win.x(), self.win.y()) != (pos0.x(), pos0.y())
        no_click = self.win.phase == PHASE_NAP
        self.record("T10 按住拖动不触发摸头", was_nap and moved and no_click,
                    f"拖动位移生效={moved} 无摸头演出={no_click}")
        # 拖回原位并把记忆位置还原,避免污染后续用例与配置
        self.win.move(pos0)
        self.win._dock.home_pos = pos0
        self.win._save_position()
        self._after(0.4, self.t11)

    # T11: 2.5s内连点5次 -> 打滚彩蛋
    def t11(self):
        self._click_seq = 0
        self._t11_click()

    def _t11_click(self):
        head, _belly = nap_click_points(self.win)
        synth_click(self.win, head)
        self._click_seq += 1
        if self._click_seq < 5:
            self._after(0.35, self._t11_click)
        else:
            self._wait_phase(PHASE_ROLL, 3, self._t11_done)

    def _t11_done(self, reached):
        self.record("T11 连点5次打滚彩蛋", reached, f"连点5次->打滚演出={reached}")
        self._wait_phase(PHASE_NAP, 5, self._t11_final)

    def _t11_final(self, reached):
        self.record("T11b 打滚后回趴窝", reached, f"回趴窝={reached}")
        self._after(0.3, self.t12)

    # T12/T13: 因料而食类型分发(P1-8)
    def t12(self):
        self._wait_phase(PHASE_NAP, 8, self._t12_go)

    def _t12_go(self, ok):
        if not ok:
            self.record("T12 因料而食(图片)", False, "没有回到趴窝,无法开始")
            self._after(0.3, self.t13)
            return
        img = self.tmp / "喂龙的小图.png"
        img.write_bytes(b"\x89PNG fake data")
        urls = [QUrl.fromLocalFile(str(img))]
        synth_enter(self.win, urls, QPointF(310, 230))
        synth_drop(self.win, urls, QPointF(310, 230))
        self._wait_phase(PHASE_CHEW, 5, self._t12_check)

    def _t12_check(self, reached):
        food = (self.win._pf.perf or {}).get("food") or {}
        line = self.win._chew_bubble_text() or ""
        ok = reached and food.get("kind") == "image" \
            and line in self.win.texts.get("food_image", [])
        self.record("T12 因料而食(图片)", ok,
                    f"到咀嚼={reached} 类型={food.get('kind')} 台词={line}")
        self.expected_recycled.append("喂龙的小图.png")
        self._wait_phase(PHASE_NAP, 10, self._t12_nap)

    def _t12_nap(self, reached):
        gone = not (self.tmp / "喂龙的小图.png").exists()
        self.record("T12b 图片吃掉进回收站", reached and gone,
                    f"回趴窝={reached} 原位置消失={gone}")
        self._after(0.3, self.t13)

    def t13(self):
        empty = self.tmp / "空的饼干.txt"
        empty.write_text("", encoding="utf-8")
        urls = [QUrl.fromLocalFile(str(empty))]
        synth_enter(self.win, urls, QPointF(310, 230))
        synth_drop(self.win, urls, QPointF(310, 230))
        self._wait_phase(PHASE_CHEW, 5, self._t13_check)

    def _t13_check(self, reached):
        food = (self.win._pf.perf or {}).get("food") or {}
        line = self.win._chew_bubble_text() or ""
        ok = reached and food.get("kind") == "empty" \
            and line in self.win.texts.get("food_empty", [])
        self.record("T13 因料而食(空文件)", ok,
                    f"到咀嚼={reached} 类型={food.get('kind')} 台词={line}")
        self.expected_recycled.append("空的饼干.txt")
        self._wait_phase(PHASE_NAP, 10, self._t13_nap)

    def _t13_nap(self, reached):
        gone = not (self.tmp / "空的饼干.txt").exists()
        self.record("T13b 空文件吃掉进回收站", reached and gone,
                    f"回趴窝={reached} 原位置消失={gone}")
        self._after(0.3, self.t14)

    # T14: 首次欢迎演出(测试模式默认停用问候,这里单独打开覆盖)
    def t14(self):
        win = self.win
        self._greetings_was = win.greetings_enabled
        self._welcomed_was = win.cfg.get("welcomed", False)
        self._last_seen_was = win.cfg.get("last_seen")
        win.greetings_enabled = True
        win.cfg["welcomed"] = False          # 模拟首次启动(只改内存)
        self._wait_phase(PHASE_NAP, 10, self._t14_go)

    def _t14_go(self, ok):
        if not ok:
            self.record("T14 首次欢迎", False, "没有回到趴窝,无法开始")
            self._after(0.3, self.t15)
            return
        win = self.win
        pos0 = (win.pos().x(), win.pos().y())
        win._on_appear(True)
        playing = win.phase == PHASE_WELCOME \
            and win._sprite_motion()["name"] == "welcome"
        slide = win._welcome_slide is not None
        self._after(0.9, lambda: self._grab("07_welcome"))   # 演出中段抓帧
        self._wait_phase(PHASE_NAP, 10,
                         lambda ok2: self._t14_done(ok2 and playing and slide,
                                                    pos0))

    def _t14_done(self, ok, pos0):
        win = self.win
        once_flag = win.cfg.get("welcomed", False) is True
        # 再次出现:不应重播(标记已写)
        win._on_appear(True)
        not_again = win.phase == PHASE_NAP
        back_pos = (win.pos().x(), win.pos().y()) == pos0
        self.record("T14 首次欢迎恰一次", ok and once_flag and not_again
                    and back_pos,
                    f"演出与滑入={ok} 标记写入={once_flag} "
                    f"不重播={not_again} 回到原位={back_pos}")
        self._after(0.3, self.t15)

    # T15: 时段问候(注入时钟)+ 久别回归
    def t15(self):
        win = self.win
        win.cfg["welcomed"] = True            # 跳过欢迎,直接测问候
        self._greet_checks = [("greeting_morning", 9),
                              ("greeting_noon", 12),
                              ("greeting_afternoon", 15),
                              ("greeting_evening", 20),
                              ("greeting_night", 2)]
        self._last_seen_was_restored = False
        self._t15_next()

    def _t15_next(self):
        if not self._greet_checks:
            self._t15_absent()
            return
        key, hour = self._greet_checks.pop(0)
        win = self.win
        win._greet_hour_override = hour
        win._last_interact = __import__("time").time()   # 非久别
        win._on_appear(False)
        got = win._flash or ""
        expect = win.texts.get(key, [""])[0]
        self.record(f"T15 [{key}] @{hour}时", got == expect,
                    f"气泡={got}")
        self._after(0.15, self._t15_next)

    def _t15_absent(self):
        win = self.win
        win._greet_hour_override = 9
        # 久别:距上次交互>2小时 -> 只出"你回来啦",不叠时段问候
        win._last_interact = __import__("time").time() - 7201
        win._on_appear(False)
        got = win._flash or ""
        absent_ok = got in win.texts.get("welcome_back", [""])
        # 非久别:同一时钟出的是时段问候而非回归台词
        win._last_interact = __import__("time").time()
        win._on_appear(False)
        got2 = win._flash or ""
        normal_ok = got2 in win.texts.get("greeting_morning", [""]) \
            and got2 not in win.texts.get("welcome_back", [""])
        self.record("T15b 久别/非久别", absent_ok and normal_ok,
                    f"久别气泡={got} 非久别气泡={got2}")
        self._t15_cleanup()

    def _t15_cleanup(self):
        win = self.win
        win._greet_hour_override = None
        win.greetings_enabled = self._greetings_was
        win.cfg["welcomed"] = self._welcomed_was
        if self._last_seen_was is not None:
            win.cfg["last_seen"] = self._last_seen_was
        self._after(0.3, self.t16)

    # T16: 音效调用点计数(P1-6;计数后端不真发声)
    def t16(self):
        self._snd_plays = []
        self._snd_stops = [0]
        sounds.set_backend(
            lambda p: self._snd_plays.append(Path(p).stem),
            lambda: self._snd_stops.__setitem__(0, self._snd_stops[0] + 1))
        f = self.tmp / "响亮的饼干.wav"
        f.write_text("nom", encoding="utf-8")
        urls = [QUrl.fromLocalFile(str(f))]
        synth_enter(self.win, urls, QPointF(310, 230))
        synth_drop(self.win, urls, QPointF(310, 230))
        self._wait_phase(PHASE_NAP, 10, self._t16_done)

    def _t16_done(self, reached):
        plays = self._snd_plays
        ok = (reached and plays.count("chew") >= 1
              and plays.count("swallow") >= 1 and plays.count("burp") >= 1)
        self.record("T16 音效调用点(计数断言)", ok,
                    f"回趴窝={reached} chew={plays.count('chew')} "
                    f"swallow={plays.count('swallow')} burp={plays.count('burp')}")
        self.expected_recycled.append("响亮的饼干.wav")
        sounds.reset_backend()
        self._after(0.3, self.t17)

    # T17: 隐身/恢复(P1-9)
    def t17(self):
        win = self.win
        self._t17_pos = (win.pos().x(), win.pos().y())
        win._presence_enabled = False        # 测试模式本就停用,显式确认
        win.toggle_stealth()
        hidden = not win.isVisible() and win._stealth
        # 拖文件靠近:不唤出(隐身中不响应投喂)
        md_urls = [QUrl.fromLocalFile(str(self.tmp / "隐身时不吃的饼干.txt"))]
        synth_enter(win, md_urls, QPointF(310, 230))
        still_hidden = not win.isVisible() and win.phase == PHASE_NAP
        QApplication.sendEvent(win, QDragLeaveEvent())
        # 隐身期间音效静音
        self._snd_plays = []
        sounds.set_backend(lambda p: self._snd_plays.append(p), lambda: None)
        win._play_sound("purr")
        silent = len(self._snd_plays) == 0
        sounds.reset_backend()
        win.toggle_stealth()
        restored = win.isVisible() \
            and (win.pos().x(), win.pos().y()) == self._t17_pos
        # 自动隐身(演示/勿扰打桩):poll 隐藏 -> 解除 poll 恢复
        real_pa = presence.presentation_active
        try:
            presence.presentation_active = lambda: True
            win._presence_poll()
            auto_hidden = not win.isVisible() and win._auto_stealth
            presence.presentation_active = lambda: False
            win._presence_poll()
            auto_restored = win.isVisible() and not win._auto_stealth
        finally:
            presence.presentation_active = real_pa
        ok = hidden and still_hidden and silent and restored \
            and auto_hidden and auto_restored
        self.record("T17 隐身/恢复", ok,
                    f"隐身={hidden} 拖文件不唤出={still_hidden} 静音={silent} "
                    f"恢复原位={restored} 自动隐身={auto_hidden} "
                    f"自动恢复={auto_restored}")
        self.finish()

    # T8: 回收站用户视角核对(COM枚举原位置)
    def finish(self):
        if self._done:
            return
        self._done = True
        ps = (
            "$sh=New-Object -ComObject Shell.Application;"
            "$rb=$sh.NameSpace(0xA);$r=@();"
            "foreach($i in $rb.Items()){$o='';"
            "foreach($k in 1..8){$o+=$rb.GetDetailsOf($i,$k)+'|'};"
            f"if($o -like '*{self.stamp}*'){{$r+=[PSCustomObject]@{{n=$i.Name;o=$o}}}}}};"
            "if($r.Count -eq 0){Write-Output '[]'}else{$r|ConvertTo-Json -Compress}"
        )
        names = None
        try:
            out = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                                  capture_output=True, timeout=90,
                                  # 中文系统控制台是GBK,别用utf-8解码
                                  encoding="gbk", errors="replace").stdout.strip()
            items = json.loads(out) if out else []
            if isinstance(items, dict):
                items = [items]
            names = sorted(i.get("n", "") for i in items)
        except Exception as e:
            self.record("T8 回收站枚举", False, f"枚举失败: {e}")
            names = None

        if names is not None:
            # COM的$i.Name按系统设置可能隐藏扩展名("喂龙饼干" vs "喂龙饼干.txt"),
            # 显示名或stem任一匹配即算在
            missing = [n for n in self.expected_recycled
                       if n not in names and Path(n).stem not in names]
            self.record("T8 回收站可见(用户视角)", not missing,
                        f"期望{len(self.expected_recycled)}项,实际{len(names)}项,"
                        f"缺:{missing if missing else '无'}")

        self.report["trash_items_found"] = names
        self._write_report_and_quit()

    def _write_report_and_quit(self):
        self._done = True
        (OUT / "report.json").write_text(
            json.dumps(self.report, ensure_ascii=False, indent=2),
            encoding="utf-8")
        passed = sum(1 for _, ok, _ in self.results if ok)
        print(f"\n[flowtest] {passed}/{len(self.results)} PASS | 报告: {OUT / 'report.json'}",
              flush=True)
        self.win.quit_requested.emit()

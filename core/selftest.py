# -*- coding: utf-8 -*-
"""自动化测试驱动:用测试钩子直接驱动演出,逐阶段截图,验证文件确实进回收站。
成功路径(真实send2trash) + 失败路径(force_fail模拟文件被占用)。
截图输出: assets/report/selftest/*.png
"""
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import QPointF, QTimer

from core import config as cfgmod
from core.pet_window import (FLIGHT_DUR, CHEW_DUR, PHASE_BURP, PHASE_CHEW,
                             PHASE_FLIGHT, PHASE_HOVER, PHASE_NAP,
                             PHASE_PAT, PHASE_SPIT, PHASE_SWALLOW, WIN_W,
                             PET_BOX_H)

# 源码模式=项目根;打包模式=exe旁边(_MEIPASS会被清掉,不能写)
ROOT = cfgmod.ROOT
OUT = ROOT / "assets" / "report" / "selftest"
OUT.mkdir(parents=True, exist_ok=True)


class SelfTestDriver:
    def __init__(self, win):
        self.win = win
        self.log = []
        self._stage = 0

    # ---------- 工具 ----------
    def _grab(self, name):
        path = OUT / f"{name}.png"
        ok = self.win.grab_frame(str(path))
        self.log.append(f"[grab] {name} -> ok={ok}")
        # 截图窗口只有前景可见内容,透明区域是棋盘/黑,没关系,重点看精灵与特效

    def _after(self, secs, fn):
        QTimer.singleShot(int(secs * 1000), fn)

    def _wait_phase(self, phase, timeout=10.0, on_reach=None, on_fail=None):
        """轮询直到窗口进入指定阶段"""
        t0 = time.time()

        def check():
            if self.win.phase == phase:
                if on_reach:
                    on_reach()
                return
            if time.time() - t0 > timeout:
                self.log.append(f"[TIMEOUT] 等待阶段 {phase} 超时, 当前: {self.win.phase}")
                if on_fail:
                    on_fail()
                else:
                    self._finish()
                return
            QTimer.singleShot(50, check)
        QTimer.singleShot(50, check)

    # ---------- 测试主流程 ----------
    def run(self):
        self.log.append("[selftest] start")
        self._after(0.5, self._stage_nap)

    def _stage_nap(self):
        self._grab("01_nap")
        self.win.simulate_hover()
        self._after(0.45, self._stage_hover)

    def _stage_hover(self):
        assert_msg = f"期望 hover, 实际 {self.win.phase}"
        self.log.append(f"[check] hover: {self.win.phase} {assert_msg}")
        self._grab("02_hover_wake")
        # 让期待闪光先出来一颗
        self._after(0.6, self._stage_drop)

    def _stage_drop(self):
        # 建测试文件:1个txt + 1个文件夹
        tmp = Path(tempfile.mkdtemp(prefix="sulong_test_"))
        f_txt = tmp / "素龙的测试文件.txt"
        f_txt.write_text("罗曼城测试", encoding="utf-8")
        f_dir = tmp / "素龙的测试文件夹"
        f_dir.mkdir()
        (f_dir / "小饼干.png").write_bytes(b"\x89PNG fake data")
        (f_dir / "小饼干2.txt").write_text("crumbs", encoding="utf-8")
        self.paths = [str(f_txt), str(f_dir)]
        self._drop_pos = QPointF(140, 90)
        self.win.simulate_drop(self.paths, self._drop_pos)
        self._after(FLIGHT_DUR * 0.45, self._stage_flight)
        self._record = {"tmp": tmp}

    def _stage_flight(self):
        self._grab("03_flight")
        # P1-8:咀嚼时长按画像变化,截图时刻按第一口的实际时长取中点
        durs = (self.win._pf.perf or {}).get("chew_durs") or [CHEW_DUR]
        self._wait_phase(PHASE_CHEW, timeout=2,
                         on_reach=lambda: self._after(durs[0] * 0.5, self._stage_chew),
                         on_fail=self._stage_finish)

    def _stage_chew(self):
        self._grab("04_chew_mid")
        self._wait_phase(PHASE_SWALLOW, timeout=3,
                         on_reach=lambda: self._after(0.10, self._stage_swallow),
                         on_fail=self._stage_finish)

    def _stage_swallow(self):
        self._grab("05_swallow")
        self._wait_phase(PHASE_PAT, timeout=3,
                         on_reach=lambda: self._after(0.28, self._stage_pat),
                         on_fail=self._stage_finish)

    def _stage_pat(self):
        self._grab("06_pat")
        self._wait_phase(PHASE_BURP, timeout=3,
                         on_reach=lambda: self._after(0.15, self._stage_burp),
                         on_fail=self._stage_finish)

    def _stage_burp(self):
        self._grab("07_burp_mist")
        # 0.20s: 08帧抓在打嗝相位中段(相位余量200ms),系统负载抖动
        # 不再跨过burp->nap边界(曾导致回归对比偶发整帧差异)
        self._after(0.20, self._stage_verify_success)

    def _stage_verify_success(self):
        gone = [p for p in self.paths if not Path(p).exists()]
        result = self.win.perf["result"] or []
        ok_all = all(r["ok"] for r in result) if result else False
        self.log.append(f"[verify] 文件已从原位置消失: {len(gone)}/{len(self.paths)}")
        self.log.append(f"[verify] send2trash结果: {result}")
        if len(gone) == len(self.paths) and ok_all:
            self.log.append("[PASS] 成功路径: 文件全部进回收站, 原位置消失")
        else:
            self.log.append("[FAIL] 成功路径: 文件未全部进回收站!")
        self._grab("08_back_to_nap")
        self._after(1.2, self._stage_error_test)

    def _stage_error_test(self):
        if self.win.phase != PHASE_NAP:
            self._wait_phase(PHASE_NAP, timeout=6,
                             on_reach=self._stage_error_test,
                             on_fail=self._stage_finish)
            return
        # 失败路径:force_fail 模拟"文件被占用"
        tmp = Path(tempfile.mkdtemp(prefix="sulong_err_"))
        f_locked = tmp / "被占用的文件.docx"
        f_locked.write_text("locked", encoding="utf-8")
        self.err_path = str(f_locked)
        self.win.simulate_drop([self.err_path], QPointF(140, 90), force_fail=True)
        durs = (self.win._pf.perf or {}).get("chew_durs") or [CHEW_DUR]
        self._after(FLIGHT_DUR + durs[0] * 0.5, self._stage_err_chew)

    def _stage_err_chew(self):
        self._grab("09_err_chew")
        self._wait_phase(PHASE_SPIT, timeout=4,
                         on_reach=lambda: self._after(0.25, self._stage_spit),
                         on_fail=self._stage_finish)

    def _stage_spit(self):
        self._grab("10_spit_back")
        self._after(0.8, self._stage_verify_error)

    def _stage_verify_error(self):
        still = Path(self.err_path).exists()
        if still:
            self.log.append("[PASS] 失败路径: 文件原地无损, 已被吐回")
        else:
            self.log.append("[FAIL] 失败路径: 文件消失了?! force_fail不该删除")
        self._stage_finish()

    def _stage_finish(self):
        self._grab("11_final_nap")
        # 输出日志
        log_path = OUT / "selftest_log.txt"
        log_path.write_text("\n".join(self.log) + "\n", encoding="utf-8")
        print("\n".join(self.log))
        print(f"[selftest] 日志: {log_path}")
        print("[selftest] 截图目录:", OUT)
        self.win.quit_requested.emit()

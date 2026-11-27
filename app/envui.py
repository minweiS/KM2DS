# -*- coding: utf-8 -*-
"""环境检查清单 / 首次使用向导 / 下载进度对话框。

放在单独文件里，gui.py 只负责把回调接上，免得主界面文件继续膨胀。
所有文字走 i18n；所有网络与磁盘操作都在后台线程，界面只做轮询刷新。
"""

import os
import threading
import time

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import (
    QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QMessageBox, QProgressBar,
    QPushButton, QVBoxLayout,
)

import envcheck
import i18n
import paths
import upstream

COL_OK = "#5ED4B2"
COL_BAD = "#F5C84B"
COL_BUSY = "#BB96F3"


def _btn(text_key, cb, primary=False):
    b = QPushButton(i18n.tr(text_key))
    b.setCursor(Qt.PointingHandCursor)
    if primary:
        b.setObjectName("primary")
    b.clicked.connect(cb)
    return b


class JobDialog(QDialog):
    """跑一个后台任务（下载/解包/校验），显示进度，可取消。

    task(progress, stop_event) -> (ok: bool, msg: str)
    progress(done, total) 由任务线程调用；界面用 QTimer 轮询，不跨线程碰控件。
    """

    def __init__(self, parent, title_key, task, on_done=None):
        super().__init__(parent)
        self.task = task
        self.on_done = on_done
        self._stop = threading.Event()
        self._state = {"done": 0, "total": 0, "ok": None, "msg": "", "finished": False}
        self.setWindowTitle(i18n.tr(title_key))
        self.setMinimumWidth(460)
        self.setStyleSheet(_parent_qss(parent))
        lay = QVBoxLayout(self)
        self.lbl = QLabel(i18n.tr("job.working"))
        self.lbl.setWordWrap(True)
        lay.addWidget(self.lbl)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        lay.addWidget(self.bar)
        row = QHBoxLayout()
        row.addStretch(1)
        self.btn_cancel = _btn("job.cancel", self._cancel)
        row.addWidget(self.btn_cancel)
        lay.addLayout(row)

        self._t = threading.Thread(target=self._run, daemon=True)
        self._t.start()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll)
        self._timer.start(120)

    def _run(self):
        def progress(done, total):
            self._state["done"] = done
            self._state["total"] = total

        try:
            ok, msg = self.task(progress, self._stop)
        except Exception as e:
            ok, msg = False, "%s: %s" % (type(e).__name__, e)
        self._state.update(ok=bool(ok), msg=str(msg or ""), finished=True)

    def _poll(self):
        st = self._state
        total = st["total"] or 0
        if total:
            self.bar.setValue(int(min(100, max(0, st["done"] * 100 / total)))
                              if not st["finished"] else (100 if st["ok"] else self.bar.value()))
            self.lbl.setText(i18n.tr("job.progress",
                                     done=_size(st["done"]), total=_size(total)))
        if not st["finished"]:
            return
        self._timer.stop()
        self.btn_cancel.setEnabled(False)
        if st["ok"]:
            self.lbl.setText(st["msg"] or i18n.tr("job.done"))
            self.bar.setValue(100)
            if self.on_done:
                self.on_done(True, st["msg"])
            QTimer.singleShot(700, self.accept)
        else:
            self.lbl.setText(st["msg"] or i18n.tr("job.fail"))
            self.bar.setValue(0)
            if self.on_done:
                self.on_done(False, st["msg"])

    def _cancel(self):
        self._stop.set()
        self.lbl.setText(i18n.tr("job.cancelling"))
        self.btn_cancel.setEnabled(False)

    def closeEvent(self, e):
        self._stop.set()
        super().closeEvent(e)


class Job:
    """轻量后台任务包装：不弹窗的场合（例如静默装驱动）也用它。"""

    def __init__(self, task):
        self.state = {"ok": None, "msg": "", "finished": False}
        self._stop = threading.Event()
        self._task = task
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:
            ok, msg = self._task(lambda *a: None, self._stop)
        except Exception as e:
            ok, msg = False, "%s: %s" % (type(e).__name__, e)
        self.state.update(ok=bool(ok), msg=str(msg or ""), finished=True)


def _size(n):
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return ("%.0f %s" % (n, unit)) if unit == "B" else ("%.1f %s" % (n, unit))
        n /= 1024.0
    return "%.1f GB" % n


def _parent_qss(parent):
    return parent.styleSheet() if parent is not None else ""


# ---------------- 四项检查清单 ----------------
class Checklist(QFrame):
    """概览页顶部：四项检查 + 实时状态 + 对应按钮。

    `actions` 是 {item_id: [(text_key, callable, primary), ...]}，由 Main 提供。
    """

    def __init__(self, actions, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.actions = actions
        self.results = []
        self._rows = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(6)
        self.lbl_title = QLabel(i18n.tr("chk.title"))
        self.lbl_title.setObjectName("cardTitle")
        lay.addWidget(self.lbl_title)
        self.lbl_sub = QLabel(i18n.tr("chk.sub"))
        self.lbl_sub.setObjectName("cardDetail")
        self.lbl_sub.setWordWrap(True)
        lay.addWidget(self.lbl_sub)

        for key in envcheck.ITEMS:
            box = QVBoxLayout()
            box.setSpacing(2)
            row = QHBoxLayout()
            row.setSpacing(10)
            dot = QLabel("○")
            dot.setFixedWidth(16)
            name = QLabel(i18n.tr("chk.item." + key))
            name.setMinimumWidth(260)
            state = QLabel(i18n.tr("chk.unknown"))
            state.setMinimumWidth(90)
            state.setStyleSheet("color:rgba(247,244,250,150);")
            row.addWidget(dot)
            row.addWidget(name)
            row.addWidget(state)
            row.addStretch(1)
            btns = []
            for text_key, cb, primary in self.actions.get(key, []):
                b = _btn(text_key, cb, primary)
                row.addWidget(b)
                btns.append((b, text_key))
            box.addLayout(row)
            # 不通过的原因直接写在下一行，不用悬停也能看到
            detail = QLabel("")
            detail.setObjectName("cardDetail")
            detail.setWordWrap(True)
            detail.setContentsMargins(26, 0, 0, 0)
            detail.setStyleSheet("color:%s; font-size:12px;" % COL_BAD)
            detail.hide()
            box.addWidget(detail)
            lay.addLayout(box)
            self._rows[key] = (dot, name, state, btns, detail)
        self.lbl_hint = QLabel("")
        self.lbl_hint.setObjectName("cardDetail")
        self.lbl_hint.setWordWrap(True)
        lay.addWidget(self.lbl_hint)

    def set_results(self, results):
        self.results = results
        by = {r["id"]: r for r in results}
        for key, (dot, name, state, btns, detail) in self._rows.items():
            r = by.get(key)
            if not r:
                continue
            if r["ok"]:
                dot.setText("●")
                dot.setStyleSheet("color:%s;" % COL_OK)
                state.setText(i18n.tr("chk.pass"))
                state.setStyleSheet("color:%s; font-weight:bold;" % COL_OK)
            else:
                dot.setText("○")
                dot.setStyleSheet("color:%s;" % COL_BAD)
                state.setText(i18n.tr("chk.fail"))
                state.setStyleSheet("color:%s; font-weight:bold;" % COL_BAD)
            # 真实说明（不是通用 tip）才写在行下：通过但有说明的情况也要显示，
            # 例如"同名服务指向别的目录"。没说明时只留悬停的通用提示。
            note = upstream.text(r.get("detail") or "")
            hint = note
            tip_key = "chk.item." + key + ".tip"
            if not hint and tip_key in i18n.ZH:
                hint = i18n.tr(tip_key)
            name.setToolTip(hint)
            detail.setText(note)
            detail.setVisible(bool(note))
            detail.setStyleSheet("color:%s; font-size:12px;"
                                 % (COL_OK if r["ok"] else COL_BAD))
        bad = envcheck.first_bad(results)
        if bad is None:
            self.lbl_hint.setText(i18n.tr("chk.all.ok"))
            self.lbl_hint.setStyleSheet("color:%s;" % COL_OK)
        else:
            self.lbl_hint.setText(i18n.tr("chk.next", item=i18n.tr("chk.item." + bad)))
            self.lbl_hint.setStyleSheet("color:rgba(247,244,250,160);")

    def retranslate(self):
        self.lbl_title.setText(i18n.tr("chk.title"))
        self.lbl_sub.setText(i18n.tr("chk.sub"))
        for key, (dot, name, state, btns, _detail) in self._rows.items():
            name.setText(i18n.tr("chk.item." + key))
            for b, tk in btns:
                b.setText(i18n.tr(tk))
        if self.results:
            self.set_results(self.results)


# ---------------- 首次使用向导 ----------------
WELCOME_MARK = "welcome-done"      # runtime/ 下的标记文件：存在就不再自动弹向导


def welcome_done():
    return os.path.exists(os.path.join(paths.runtime_dir(), WELCOME_MARK))


def mark_welcome_done():
    try:
        os.makedirs(paths.runtime_dir(), exist_ok=True)
        with open(os.path.join(paths.runtime_dir(), WELCOME_MARK), "w", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S"))
    except Exception:
        pass


class Wizard(QDialog):
    """四步向导：管理员 → 驱动 → 服务程序 → 服务在跑。步骤条实时刷新。"""

    def __init__(self, parent, checklist_state, refresh_cb, repair_cb=None):
        super().__init__(parent)
        self.setWindowTitle(i18n.tr("wiz.title"))
        self.setMinimumWidth(720)
        self.setStyleSheet(_parent_qss(parent))
        self.refresh_cb = refresh_cb
        lay = QVBoxLayout(self)
        self.lbl_intro = QLabel(i18n.tr("wiz.intro"))
        self.lbl_intro.setWordWrap(True)
        lay.addWidget(self.lbl_intro)
        self.lbl_step = QLabel(i18n.tr("wiz.step", n=1, total=len(envcheck.ITEMS)))
        self.lbl_step.setObjectName("cardTitle")
        lay.addWidget(self.lbl_step)
        self.checklist = Checklist(checklist_state.actions, self)
        lay.addWidget(self.checklist)
        self.lbl_state = QLabel("")
        self.lbl_state.setWordWrap(True)
        lay.addWidget(self.lbl_state)
        row = QHBoxLayout()
        row.addStretch(1)
        self.btn_repair = QPushButton(i18n.tr("wiz.repair"))
        self.btn_repair.setObjectName("primary")
        if repair_cb:
            self.btn_repair.clicked.connect(repair_cb)
        else:
            self.btn_repair.setEnabled(False)
        row.addWidget(self.btn_repair)
        self.btn_next = QPushButton(i18n.tr("wiz.next"))
        self.btn_next.clicked.connect(self._next)
        row.addWidget(self.btn_next)
        self.btn_close = QPushButton(i18n.tr("wiz.close"))
        self.btn_close.clicked.connect(self._close)
        row.addWidget(self.btn_close)
        lay.addLayout(row)
        self._t = QTimer(self)
        self._t.timeout.connect(self.refresh)
        self._t.start(1500)
        self.refresh()

    def refresh(self):
        results = self.refresh_cb() or []
        self.checklist.set_results(results)
        bad = envcheck.first_bad(results)
        if bad is None:
            self.lbl_step.setText(i18n.tr("chk.all.ok"))
            self.lbl_state.setText(i18n.tr("wiz.all.ok"))
            self.btn_next.setText(i18n.tr("wiz.finish"))
        else:
            n = envcheck.ITEMS.index(bad) + 1
            self.lbl_step.setText(i18n.tr("wiz.step", n=n, total=len(envcheck.ITEMS)))
            self.lbl_state.setText(i18n.tr("wiz.hint." + bad))
            self.btn_next.setText(i18n.tr("wiz.next"))

    def _next(self):
        results = self.checklist.results
        if envcheck.all_ok(results):
            mark_welcome_done()
            self.accept()
        else:
            self.refresh()

    def _close(self):
        # 「稍后」也是答复：关掉就记住，别再每次启动弹一次。
        # 想重看：概览页有「打开向导」按钮，随时能开。
        mark_welcome_done()
        self.reject()

    def closeEvent(self, e):
        # 点窗口右上角的 X 等同于「稍后」
        mark_welcome_done()
        super().closeEvent(e)


# ---------------- 具体安装动作 ----------------
def pick_local_file(parent, caption_key, filter_key):
    path, _ = QFileDialog.getOpenFileName(parent, i18n.tr(caption_key), "",
                                         i18n.tr(filter_key))
    return path or ""


def install_viiper_zip_dialog(parent):
    """选一个本地 zip/exe，返回"跑一次就完事"的 task（自动识别 zip 或 exe）。

    只返回 task，不在这里启动：调用方包一层 JobDialog（内部只跑一次）。
    旧实现返回 Job(task)，Job 在构造时就起了线程，调用方又拿 job._task 包了一层
    JobDialog，于是同一个文件被安装两遍（8/8 复现，还偶发 WinError 32）。
    """
    path = pick_local_file(parent, "up.local.caption", "up.local.filter.viiper")
    if not path:
        return None
    lower = path.lower()
    if lower.endswith(".zip"):
        task = lambda progress, stop: upstream.install_from_zip(path, paths.bin_dir())
    elif lower.endswith(".exe"):
        task = lambda progress, stop: upstream.install_from_exe(path, paths.bin_dir())
    else:
        QMessageBox.warning(parent, i18n.tr("up.local.bad.title"),
                            i18n.tr("up.local.bad.text"))
        return None
    return task


def download_viiper_task(progress, stop):
    """下载 → 校验 → 解包 → 原子落盘。失败时保留 .part 便于排查。"""
    paths.ensure_dirs()
    part = os.path.join(paths.bin_dir(), upstream.VIIPER_INNER + ".part")
    ok, info = upstream.download(upstream.viiper_url(), part,
                                 on_chunk=progress, should_stop=stop.is_set,
                                 expected_size=upstream.VIIPER_ZIP_SIZE,
                                 expected_sha256=upstream.VIIPER_SHA256)
    if not ok:
        if info == "cancelled":
            try:
                os.remove(part)
            except Exception:
                pass
            return False, i18n.tr("up.dl.cancelled")
        key = {"timeout": "up.dl.timeout", "ssl": "up.dl.ssl"}.get(info, "up.dl.fail")
        return False, i18n.tr(key, err=info)
    ok, msg = upstream.install_from_zip(part, paths.bin_dir())
    if not ok:
        try:
            os.remove(part)
        except Exception:
            pass
        return False, i18n.tr("up.verify.fail.part", err=msg)
    try:
        os.remove(part)
    except Exception:
        pass
    return True, msg


def download_usbip_task(progress, stop):
    """下载 usbip-win2 安装包 → 校验哈希，返回本地路径（实际安装由 service 模块做）。"""
    paths.ensure_dirs()
    part = os.path.join(paths.runtime_dir(), upstream.USBIP_ASSET + ".part")
    ok, info = upstream.download(upstream.usbip_url(), part,
                                 on_chunk=progress, should_stop=stop.is_set,
                                 expected_size=upstream.USBIP_SIZE,
                                 expected_sha256=upstream.USBIP_SHA256)
    if not ok:
        key = {"cancelled": "up.dl.cancelled", "timeout": "up.dl.timeout",
               "ssl": "up.dl.ssl"}.get(info, "up.dl.fail")
        return False, i18n.tr(key, err=info)
    good, msg = upstream.install_usbip(part)
    if not good:
        try:
            os.remove(part)
        except Exception:
            pass
        return False, i18n.tr("up.verify.fail.part", err=msg)
    final = os.path.join(paths.runtime_dir(), upstream.USBIP_ASSET)
    try:
        os.replace(part, final)
    except Exception as e:
        return False, i18n.tr("drv.install.fail", err=e)
    return True, final


def open_page(url):
    try:
        os.startfile(url)     # noqa: 打开默认浏览器（固定 tag 的下载页）
        return True
    except Exception:
        return False

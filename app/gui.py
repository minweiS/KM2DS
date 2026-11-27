#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
KM2DS 控制台（GUI）
键盘鼠标 -> 虚拟 DualSense 的图形前端：状态、启停、键位、参数。

运行：pythonw gui.py   （用带 PyQt5 的解释器，例如 Anaconda）

文字：全部走 app/i18n.py 的 tr(key)，zh / en 两张表；右上角可即时切换，不需要重启。
"""

import ctypes
from ctypes import wintypes
import json
import os
import re
import socket
import subprocess
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:      # 被别的脚本用 importlib 从文件路径加载时，包也要能导入
    sys.path.insert(0, _HERE)

import envcheck        # 四项环境检查（判定逻辑可注入，测试不碰真机）
import envui           # 检查清单 / 首次向导 / 下载进度框
import i18n
import paths           # 可写目录 / 只读资源分开算（打包后 exe 旁边不可写就退到用户目录）
import service         # 计划任务注册 / 防火墙 / 驱动安装（不再用写死本机路径的 XML）
import upstream        # 上游固定版本 + 哈希校验 + 下载

# 默认值/滑杆范围来自 schema（与 km2ds 运行时同一份来源）；界面文字在 i18n
from km2ds_core import config as km2ds_config   # 出厂配置生成（首次启动）
from km2ds_core.schema import SCHEMA, slider_defaults, slider_specs

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QFrame, QLabel, QPushButton,
    QVBoxLayout, QHBoxLayout, QGridLayout, QStackedWidget, QTableWidget,
    QTableWidgetItem, QHeaderView, QDialog, QSlider, QCheckBox, QPlainTextEdit,
    QButtonGroup, QMessageBox, QAbstractItemView, QSizePolicy,
    QScrollArea, QComboBox, QLineEdit,
)

HERE = paths.resource_root()        # 只读资源根：源码运行时 app/，打包后 _MEIPASS
BASE = paths.data_root()            # 可写根：程序目录；不可写时 %LOCALAPPDATA%\\KM2DS
RUNTIME = paths.runtime_dir()
CFG_PATH = paths.config_path()
BIN_DIR = paths.bin_dir()
KB_PID = os.path.join(RUNTIME, "km2ds.pid")
KB_STOP = os.path.join(RUNTIME, "km2ds.stop")
HUD_PID = os.path.join(RUNTIME, "overlay.pid")
HUD_STOP = os.path.join(RUNTIME, "overlay.stop")
HUD_JSON = os.path.join(RUNTIME, "overlay.json")
KB_LOG = os.path.join(RUNTIME, "km2ds.log")
KB_STATE = os.path.join(RUNTIME, "km2ds_state.json")   # km2ds 写的当前模式（kb/键盘/真实手柄）

# 子进程一律隐藏窗口：GUI 由 pythonw 启动、没有控制台，否则 pnputil/schtasks 会闪黑框抢焦点
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def backend_cmd(name, args=()):
    """拉起后端进程的命令：单入口分派（打包后是 exe 自己带参数，源码运行时是 xxx.py）。"""
    args = list(args)
    if paths.is_frozen():
        return [sys.executable, "--" + name] + args
    script = {"km2ds": "km2ds.py", "overlay": "overlay.py"}.get(name, name + ".py")
    return [gui_python(), os.path.join(HERE, script)] + args


def overlay_cmd(args=()):
    """图层在源码运行时用 pythonw（不弹控制台）；打包后 exe 本身就没有控制台。"""
    if paths.is_frozen():
        return backend_cmd("overlay", args)
    return [find_pythonw(), os.path.join(HERE, "overlay.py")] + list(args)


def read_pad_mode():
    """读 km2ds 的状态文件 → "ds"（真实手柄）/ "gamepad" / "keyboard" / ""（读不到）。"""
    try:
        with open(KB_STATE, "r", encoding="utf-8") as f:
            m = json.load(f).get("mode")
        return m if m in ("ds", "gamepad", "keyboard") else ""
    except Exception:
        return ""


def gui_python():
    """本 GUI 自己的解释器；pythonw 没有 stdout，跑 --selftest 要换成同目录的 python.exe。"""
    exe = sys.executable or "python"
    folder = os.path.dirname(exe)
    cand = os.path.join(folder, "python.exe") if folder else ""
    return cand if cand and os.path.isfile(cand) else exe


def tail_log(path=KB_LOG, limit=6000):
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - limit))
            return f.read().decode("utf-8", "replace")
    except Exception:
        return ""


CREATE_NEW_CONSOLE = 0x00000010

# ---------------- 键名 ----------------
VK_NAME = {}
for _c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789":
    VK_NAME[ord(_c)] = _c
VK_NAME.update({
    0x08: "Backspace", 0x09: "Tab", 0x0D: "Enter", 0x10: "Shift", 0x11: "Ctrl",
    0x12: "Alt", 0x1B: "Esc", 0x20: "Space", 0x25: "Left", 0x26: "Up",
    0x27: "Right", 0x28: "Down", 0x14: "CapsLock", 0x91: "ScrollLock",
    0x13: "Pause", 0x2D: "Insert", 0x2E: "Delete", 0x24: "Home", 0x23: "End",
    0x21: "PageUp", 0x22: "PageDown", 0x01: "MouseLeft", 0x02: "MouseRight",
    0x04: "MouseMiddle", 0x05: "Mouse4", 0x06: "Mouse5",
    0xBC: ",", 0xBE: ".", 0xBF: "/", 0xBA: ";", 0xDE: "'",
    0xDB: "[", 0xDD: "]", 0xDC: "\\", 0xBD: "-", 0xBB: "=", 0xC0: "`",
    0x2C: "PrintScreen", 0x5B: "Win", 0x5D: "Apps",
    0x60: "Num0", 0x61: "Num1", 0x62: "Num2", 0x63: "Num3", 0x64: "Num4",
    0x65: "Num5", 0x66: "Num6", 0x67: "Num7", 0x68: "Num8", 0x69: "Num9",
    0x6A: "NumMul", 0x6B: "NumAdd", 0x6D: "NumSub", 0x6E: "NumDot", 0x6F: "NumDiv",
    0xB0: "MediaNext", 0xB1: "MediaPrev", 0xB2: "MediaStop", 0xB3: "MediaPlay",
    0xAD: "VolumeMute", 0xAE: "VolumeDown", 0xAF: "VolumeUp",
})
for _i in range(1, 13):
    VK_NAME[0x6F + _i] = "F%d" % _i

NORMALIZE = {0xA0: 0x10, 0xA1: 0x10, 0xA2: 0x11, 0xA3: 0x11, 0xA4: 0x12, 0xA5: 0x12,
             0x5C: 0x5B}

# 键位页 / 图层共用的手柄按键顺序
FACE = [
    ("square", "#ff9ad5"),
    ("cross", "#7fb2ff"),
    ("circle", "#ff8a8a"),
    ("triangle", "#7ee0b0"),
    ("l1", "#cfd6e4"),
    ("r1", "#cfd6e4"),
    ("l3", "#cfd6e4"),
    ("r3", "#cfd6e4"),
    ("options", "#cfd6e4"),
    ("create", "#cfd6e4"),
    ("ps", "#cfd6e4"),
    ("touchpad", "#cfd6e4"),
]

HUD = None


def label_of(key):
    """物理键名 → 界面短名（表在 i18n，zh/en 各一套）。"""
    return i18n.key_label(key)


def face_of(btn):
    return i18n.face_label(btn)


def slot_text(slot):
    return i18n.slot_label(slot)


def as_bool(v, default=True):
    """config 里可能写成字符串（"false"），bool("false") 是 True —— 必须按语义解析。"""
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return bool(v)
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "yes", "on", "y")
    return default


def current_toggle_label():
    """当前配置里的切换键（提示文字别写死 ScrollLock，用户改过就会误导）。"""
    try:
        with open(CFG_PATH, "r", encoding="utf-8") as f:
            return label_of(json.load(f).get("toggle_key", SCHEMA["toggle_key"]["default"]))
    except Exception:
        return label_of(SCHEMA["toggle_key"]["default"])


def find_conflicts(cfg, toggle=None, mute=None):
    """全量键位冲突检查：bindings / sticks / dpad / triggers / 切换键 / 静音键 一起看。

    只查 bindings 内部是不够的 —— 同一个键被绑给 ✕ 又绑给"左摇杆上"、两个方向共用一个键，
    在串流里都会一按两动。
    """
    owners = []

    def add(key, where):
        key = str(key or "").strip()
        if key:
            owners.append((key.lower(), key, where))

    for k, act in (cfg.get("bindings") or {}).items():
        add(k, face_of(act))
    for slot, k in (cfg.get("sticks") or {}).items():
        add(k, slot_text(slot) if i18n.has("slot.%s" % slot)
            else i18n.tr("cfl.stick", slot=slot))
    for d, k in (cfg.get("dpad") or {}).items():
        add(k, slot_text(d) if i18n.has("slot.%s" % d)
            else i18n.tr("cfl.dpad", slot=d))
    for t, k in (cfg.get("triggers") or {}).items():
        add(k, slot_text(t) if i18n.has("slot.%s" % t)
            else i18n.tr("cfl.trig", slot=t))
    add(toggle, i18n.tr("cfl.toggle"))
    add(mute, i18n.tr("cfl.mute"))
    # 第 4 步的模式键也算占用：按下时会被吞掉，撞了 bindings 一样是一按两动
    add(cfg.get("touchpad_key"), i18n.tr("cfl.touchpad"))
    add(cfg.get("r2_half_key"), i18n.tr("cfl.r2half"))
    add(cfg.get("l2_half_key"), i18n.tr("cfl.l2half"))

    seen, dup = {}, []
    for low, raw, where in owners:
        if low in seen and seen[low][1] != where:
            dup.append(i18n.tr("cfl.dup", key=raw, a=seen[low][1], b=where))
        else:
            seen.setdefault(low, (raw, where))
    return dup


def safe_float(v, default=0.0):
    """配置里写成 "abc" / None 也不能让槽函数抛异常 —— PyQt5 ≥5.5 槽内未捕获异常会直接
    qFatal 结束进程（表现为"一点设置页 GUI 就没了"）。"""
    try:
        return float(v)
    except (TypeError, ValueError):
        return float(default)


def dump_json_atomic(path, data):
    """先写临时文件再替换：overlay / km2ds 可能正好在读，别让它们读到半截 JSON。"""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def pid_alive(pid):
    if not pid:
        return False
    k32 = ctypes.windll.kernel32
    # 句柄是 64 位指针：不声明 restype 会被截成 32 位 int，遇到大句柄值就误判进程已死
    k32.OpenProcess.restype = ctypes.c_void_p
    k32.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_bool, ctypes.c_ulong]
    k32.WaitForSingleObject.restype = ctypes.c_ulong
    k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    k32.CloseHandle.restype = ctypes.c_bool
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    h = k32.OpenProcess(0x00100000, False, int(pid))
    if not h:
        return False
    try:
        return k32.WaitForSingleObject(h, 0) == 0x102  # WAIT_TIMEOUT
    finally:
        k32.CloseHandle(h)


def read_pid(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return int(f.read().strip())
    except Exception:
        return 0


def service_up(port=3242):
    try:
        s = socket.create_connection(("127.0.0.1", port), timeout=0.6)
        s.close()
        return True
    except OSError:
        return False


def backup_config():
    """每次保存配置前留一份带时间戳的备份，误操作可找回。

    单槽覆盖的问题：连点两次保存，第一份（真正想找回的那份）就被第二次覆盖了。
    这里保留最近 10 份，外加一个固定名 config.backup.json 方便新手直接找到。
    """
    try:
        import glob
        import shutil
        import time as _t
        os.makedirs(RUNTIME, exist_ok=True)
        if not os.path.exists(CFG_PATH):
            return
        stamp = _t.strftime("%Y%m%d-%H%M%S")
        dst = os.path.join(RUNTIME, "config.backup-%s.json" % stamp)
        shutil.copyfile(CFG_PATH, dst)
        shutil.copyfile(CFG_PATH, os.path.join(RUNTIME, "config.backup.json"))
        old = sorted(glob.glob(os.path.join(RUNTIME, "config.backup-2*.json")))
        for p in old[:-10]:
            try:
                os.remove(p)
            except Exception:
                pass
    except Exception:
        pass


def find_pythonw():
    cands = []
    py = sys.executable
    if py:
        cands.append(os.path.join(os.path.dirname(py), "pythonw.exe"))
    la = os.environ.get("LOCALAPPDATA", "")
    if la:
        cands.append(os.path.join(la, "Programs", "Python", "Python313", "pythonw.exe"))
    cands.append(r"C:\ProgramData\anaconda3\pythonw.exe")
    for c in cands:
        if os.path.exists(c):
            return c
    return "pythonw.exe"


def _is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


# ---------------- 弹窗（按钮文字也走 i18n，避免英文界面冒出中文/英文混搭）----------------

def _msg(parent, icon, title, text, buttons=("ok",)):
    box = QMessageBox(parent)
    box.setIcon(icon)
    box.setWindowTitle(title)
    box.setText(text)
    mapping = {
        "ok": (QMessageBox.Ok, "dlg.btn.ok"),
        "cancel": (QMessageBox.Cancel, "dlg.btn.cancel"),
        "yes": (QMessageBox.Yes, "dlg.btn.yes"),
        "no": (QMessageBox.No, "dlg.btn.no"),
        "save": (QMessageBox.Save, "dlg.btn.save"),
        "discard": (QMessageBox.Discard, "dlg.btn.discard"),
    }
    for b in buttons:
        btn = box.addButton(mapping[b][0])
        btn.setText(i18n.tr(mapping[b][1]))
    box.exec_()
    clicked = box.clickedButton()
    for b in buttons:
        if clicked is not None and clicked == box.button(mapping[b][0]):
            return b
    return buttons[0]


def msg_info(parent, title, text):
    return _msg(parent, QMessageBox.Information, title, text, ("ok",))


def msg_warn(parent, title, text):
    return _msg(parent, QMessageBox.Warning, title, text, ("ok",))


def msg_ask(parent, title, text, buttons, default):
    """buttons: 语义列表（yes/no/save/discard/cancel）；返回值同 buttons 里的字符串。"""
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Question)
    box.setWindowTitle(title)
    box.setText(text)
    mapping = {
        "yes": (QMessageBox.Yes, "dlg.btn.yes"),
        "no": (QMessageBox.No, "dlg.btn.no"),
        "save": (QMessageBox.Save, "dlg.btn.save"),
        "discard": (QMessageBox.Discard, "dlg.btn.discard"),
        "cancel": (QMessageBox.Cancel, "dlg.btn.cancel"),
    }
    made = {}
    for b in buttons:
        btn = box.addButton(mapping[b][0])
        btn.setText(i18n.tr(mapping[b][1]))
        made[b] = btn
        if b == default:
            box.setDefaultButton(btn)
    box.exec_()
    clicked = box.clickedButton()
    for b, btn in made.items():
        if clicked is btn:
            return b
    return default


# ---------------- 样式 ----------------
_QSS = """
QWidget { background:#100E1D; color:#F7F4FC; font-family:"__FONT__"; font-size:14px; }
QLabel { background:transparent; }

QFrame#card { background:#161425; border:1px solid rgba(224,214,255,23); border-radius:14px; }
QFrame#side { background:#12101F; border-right:1px solid rgba(224,214,255,16); }

QLabel#h1 { font-size:24px; font-weight:bold; color:#F7F4FC; }
QLabel#sub { color:rgba(247,244,250,150); font-size:13px; }
QLabel#cardTitle { color:rgba(247,244,250,160); font-size:13px; }
QLabel#cardState { font-size:20px; font-weight:bold; }
QLabel#cardDetail { color:rgba(247,244,250,125); font-size:12px; }

QPushButton { background:#1C192C; border:1px solid rgba(224,214,255,32);
              border-radius:10px; padding:6px 14px; color:#E9E4F3; }
QPushButton:hover { background:#262238; border:1px solid rgba(224,214,255,60); }
QPushButton:pressed { background:#1A1729; }

QPushButton#primary { border:none; color:#2A0B1E; font-weight:bold;
    background:qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #F0B17B, stop:0.55 #EF6FA3, stop:1 #BB96F3); }
QPushButton#primary:hover { background:qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #F7C08F, stop:0.55 #F584B3, stop:1 #C9A9FA); }

QPushButton#rowbtn { padding:0; font-size:13px; border-radius:8px;
                     background:#1C192C; border:1px solid rgba(224,214,255,45); }
QPushButton#rowbtn:hover { background:rgba(242,135,167,40); border:1px solid rgba(242,135,167,120); }
QPushButton#danger { background:rgba(255,93,93,22); border:1px solid rgba(255,93,93,70);
                     color:#FF9C9C; }
QPushButton#danger:hover { background:rgba(255,93,93,40); }

QPushButton#nav { text-align:left; padding:10px 16px; border:none; border-radius:10px;
                  background:transparent; color:rgba(247,244,250,150); }
QPushButton#nav:hover { background:#1A1729; }
QPushButton#nav:checked { background:rgba(242,135,167,30); color:#F7F4FC; font-weight:bold; }

QTableWidget { background:#161425; border:1px solid rgba(224,214,255,20);
               border-radius:12px; gridline-color:rgba(224,214,255,16);
               selection-background-color:rgba(242,135,167,40); }
QHeaderView::section { background:#1C192C; color:rgba(247,244,250,140); border:none;
                       padding:8px; font-size:13px; }
QTableWidget::item { padding:4px; }

QSlider::groove:horizontal { height:4px; background:rgba(224,214,255,30); border-radius:2px; }
QSlider::sub-page:horizontal { border-radius:2px;
    background:qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F0B17B, stop:1 #EF6FA3); }
QSlider::handle:horizontal { background:#F7F4FC; width:14px; margin:-6px 0; border-radius:7px; }

QCheckBox { spacing:8px; }
QCheckBox::indicator { width:16px; height:16px; border-radius:5px;
                       border:1px solid rgba(224,214,255,50); background:#1C192C; }
QCheckBox::indicator:checked { background:#EF6FA3; border:1px solid #EF6FA3; }

QComboBox { background:#1C192C; border:1px solid rgba(224,214,255,40);
            border-radius:10px; padding:7px 12px; color:#F7F4FC; min-width:120px; }
QComboBox:hover { border:1px solid rgba(242,135,167,120); }
QComboBox::drop-down { border:none; width:26px; }
QComboBox QAbstractItemView { background:#1C192C; border:1px solid rgba(224,214,255,40);
                              selection-background-color:rgba(242,135,167,60);
                              color:#F7F4FC; padding:4px; outline:none; }
QLineEdit { background:#1C192C; border:1px solid rgba(224,214,255,40);
            border-radius:10px; padding:7px 12px; color:#F7F4FC;
            selection-background-color:rgba(242,135,167,90); }
QLineEdit:focus { border:1px solid rgba(242,135,167,150); }
QPlainTextEdit { background:#0F0D1A; border:1px solid rgba(224,214,255,20);
                 border-radius:10px; color:#A79FBE;
                 font-family:"Consolas","__FONT__"; font-size:12px; }
QScrollBar:vertical { background:transparent; width:12px; margin:2px; }
QScrollBar::handle:vertical { background:rgba(224,214,255,55); border-radius:5px; min-height:36px; }
QScrollBar::handle:vertical:hover { background:rgba(242,135,167,120); }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
"""


def qss_text():
    return _QSS.replace("__FONT__", i18n.font_family())


QSS = qss_text()   # 兼容旧的引用（启动时按当前语言取一次）


_k32 = ctypes.WinDLL("kernel32")
_u32 = ctypes.WinDLL("user32", use_last_error=True)
_k32.GetModuleHandleW.restype = ctypes.c_void_p
_k32.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
_u32.SetWindowsHookExW.restype = ctypes.c_void_p
_u32.SetWindowsHookExW.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD]
_u32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
_u32.CallNextHookEx.restype = ctypes.c_ssize_t
_u32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]


class _KBD(ctypes.Structure):
    _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD),
                ("flags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class _MS(ctypes.Structure):
    _fields_ = [("pt", wintypes.POINT), ("mouseData", wintypes.DWORD),
                ("flags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


_HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)


class KeyCapture:
    """低级钩子抓下一个按键：Alt/Win/多媒体键/鼠标侧键都能拿到，且不泄漏给系统。"""

    def __init__(self):
        self.vk = None
        self._kb = _HOOKPROC(self._on_kb)
        self._ms = _HOOKPROC(self._on_ms)
        self._hooks = []

    def start(self):
        hmod = _k32.GetModuleHandleW(None)
        self._hooks = [
            _u32.SetWindowsHookExW(13, self._kb, hmod, 0),   # WH_KEYBOARD_LL
            _u32.SetWindowsHookExW(14, self._ms, hmod, 0),   # WH_MOUSE_LL
        ]

    def stop(self):
        for h in self._hooks:
            if h:
                _u32.UnhookWindowsHookEx(h)
        self._hooks = []

    def _on_kb(self, code, w, l):
        if code == 0 and w in (0x100, 0x104) and self.vk is None:
            kb = ctypes.cast(l, ctypes.POINTER(_KBD)).contents
            vk = NORMALIZE.get(kb.vkCode, kb.vkCode)
            self.vk = -1 if vk == 0x1B else vk
            return 1
        return _u32.CallNextHookEx(None, code, w, l)

    def _on_ms(self, code, w, l):
        if code == 0 and self.vk is None:
            if w in (0x201, 0x204, 0x207):
                self.vk = {0x201: 0x01, 0x204: 0x02, 0x207: 0x04}[w]
                return 1
            if w == 0x20B:                      # XBUTTON
                ms = ctypes.cast(l, ctypes.POINTER(_MS)).contents
                self.vk = 0x05 if (ms.mouseData >> 16) == 1 else 0x06
                return 1
        return _u32.CallNextHookEx(None, code, w, l)


class KeyDialog(QDialog):
    """按下一个键，返回它的 VK 名字（Alt/Win/媒体键/鼠标侧键都支持）。"""
    TITLE_KEY = "keys.dlg.title"

    def __init__(self, parent, title=None, title_key=None):
        super().__init__(parent)
        self.title_key = title_key or self.TITLE_KEY
        self._custom_title = title
        self.setWindowTitle(title or i18n.tr(self.title_key))
        self.setFixedSize(360, 150)
        self.setStyleSheet(qss_text())
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        lay = QVBoxLayout(self)
        self.tip = QLabel(i18n.tr("keys.dlg.tip"))
        self.tip.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.tip)
        self.result_name = None
        self.cap = KeyCapture()
        self.cap.start()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._poll)
        self.timer.start(40)
        self.finished.connect(self._cleanup)

    def _poll(self):
        v = self.cap.vk
        if v is None:
            return
        if v == -1:
            self.cap.vk = None
            self.reject()
            return
        name = VK_NAME.get(v)
        if not name:
            self.tip.setText(i18n.tr("keys.dlg.unsupported", vk=v))
            self.cap.vk = None
            return
        self.result_name = name
        self.accept()

    def _cleanup(self):
        try:
            self.timer.stop()
        except Exception:
            pass
        self.cap.stop()


class Card(QFrame):
    def __init__(self, title_key):
        super().__init__()
        self.setObjectName("card")
        self.setMinimumHeight(140)
        self.title_key = title_key
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        self.title = QLabel(i18n.tr(title_key))
        self.title.setObjectName("cardTitle")
        self.state = QLabel(i18n.tr("state.checking"))
        self.state.setObjectName("cardState")
        self.detail = QLabel("")
        self.detail.setObjectName("cardDetail")
        lay.addWidget(self.title)
        lay.addWidget(self.state)
        lay.addWidget(self.detail)
        lay.addStretch(1)
        self.row = QHBoxLayout()
        self.row.setSpacing(8)
        lay.addLayout(self.row)
        self._buttons = []

    def add_button(self, text_key, cb, primary=False, danger=False):
        b = QPushButton(i18n.tr(text_key))
        b.setCursor(Qt.PointingHandCursor)
        if primary:
            b.setObjectName("primary")
        if danger:
            b.setObjectName("danger")
        b.clicked.connect(cb)
        self.row.addWidget(b)
        self._buttons.append((b, text_key))
        return b

    def set(self, state, color, detail):
        self.state.setText(state)
        self.state.setStyleSheet("color:%s;" % color)
        self.detail.setText(detail)

    def retranslate(self):
        self.title.setText(i18n.tr(self.title_key))
        for b, key in self._buttons:
            b.setText(i18n.tr(key))


class Overview(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)

        self.checklist = envui.Checklist(app.check_actions())
        lay.addWidget(self.checklist)

        grid = QHBoxLayout()
        grid.setSpacing(14)
        self.c_svc = Card("ov.card.service")
        self.c_pad = Card("ov.card.pad")
        self.c_hud = Card("ov.card.hud")
        for c in (self.c_svc, self.c_pad, self.c_hud):
            grid.addWidget(c)
        lay.addLayout(grid)

        self.c_svc.add_button("btn.restart", app.start_service, primary=True)
        self.c_svc.add_button("btn.stop", app.stop_service, danger=True)
        self.c_pad.add_button("btn.start", app.start_pad, primary=True)
        self.c_pad.add_button("btn.stop", app.stop_pad, danger=True)
        self.c_hud.add_button("btn.show", app.start_hud, primary=True)
        self.c_hud.add_button("btn.close", app.stop_hud, danger=True)

        self.tip = QLabel(i18n.tr("ov.tip.basic", toggle=current_toggle_label()))
        self.tip.setObjectName("sub")
        self.tip.setWordWrap(True)
        lay.addWidget(self.tip)

        box = QFrame()
        box.setObjectName("card")
        bl = QVBoxLayout(box)
        bl.setContentsMargins(18, 14, 18, 14)
        self.cfg_title = QLabel(i18n.tr("ov.cfg.title"))
        self.cfg_title.setObjectName("cardTitle")
        self.cfgText = QLabel("")
        self.cfgText.setObjectName("cardDetail")
        self.cfgText.setWordWrap(True)
        self.cfgText.setStyleSheet("font-size:13px; line-height:150%;")
        bl.addWidget(self.cfg_title)
        bl.addWidget(self.cfgText)

        row = QHBoxLayout()
        row.setSpacing(10)
        self.btn_wizard = QPushButton(i18n.tr("btn.wizard"))
        self.btn_wizard.clicked.connect(app.open_wizard)
        row.addWidget(self.btn_wizard)
        self.btn_selftest = QPushButton(i18n.tr("btn.selftest"))
        self.btn_selftest.setObjectName("primary")
        self.btn_selftest.clicked.connect(app.run_selftest)
        row.addWidget(self.btn_selftest)
        self.selftest_hint = QLabel(i18n.tr("ov.selftest.hint"))
        self.selftest_hint.setObjectName("sub")
        self.selftest_hint.setWordWrap(True)
        row.addWidget(self.selftest_hint, 1)
        bl.addLayout(row)
        lay.addWidget(box)
        lay.addStretch(1)

    def retranslate(self):
        self.checklist.retranslate()
        for c in (self.c_svc, self.c_pad, self.c_hud):
            c.retranslate()
        self.cfg_title.setText(i18n.tr("ov.cfg.title"))
        self.btn_wizard.setText(i18n.tr("btn.wizard"))
        self.btn_selftest.setText(i18n.tr("btn.selftest"))
        self.selftest_hint.setText(i18n.tr("ov.selftest.hint"))
        self.refresh_cfg()

    def refresh_cfg(self):
        try:
            with open(CFG_PATH, "r", encoding="utf-8") as f:
                c = json.load(f)
        except Exception:
            self.cfgText.setText(i18n.tr("ov.cfg.fail"))
            return
        alpha = ""
        try:
            with open(HUD_JSON, "r", encoding="utf-8") as f:
                alpha = i18n.tr("ov.cfg.alpha",
                                a=int(round(float(json.load(f).get("alpha", 0.88)) * 100)))
        except Exception:
            pass
        self.cfgText.setToolTip(i18n.tr("ov.cfg.tip.path", path=CFG_PATH))
        self.cfgText.setText(i18n.tr(
            "ov.cfg.line",
            toggle=label_of(c.get("toggle_key", SCHEMA["toggle_key"]["default"])),
            mute=label_of(c.get("mute_key", SCHEMA["mute_key"]["default"])),
            device=i18n.device_label(c.get("device_type", SCHEMA["device_type"]["default"])),
            n=len(c.get("bindings", {}) or {}),
            alpha=alpha,
            path=""))
        if getattr(self, "tip", None) is not None:
            tog = label_of(c.get("toggle_key", SCHEMA["toggle_key"]["default"]))
            mute = label_of(c.get("mute_key", SCHEMA["mute_key"]["default"]))
            self.tip.setText(i18n.tr("ov.tip.full", toggle=tog, mute=mute))

    def refresh(self, svc, pad, hud, checks=None):
        self.refresh_cfg()
        if checks:
            self.checklist.set_results(checks)
        self.c_svc.set(i18n.tr("state.running") if svc else i18n.tr("state.stopped"),
                       "#5ED4B2" if svc else "#7A7391",
                       i18n.tr("ov.svc.detail.up") if svc else i18n.tr("ov.svc.detail.down"))
        mode = read_pad_mode()
        if not pad:
            self.c_pad.set(i18n.tr("state.stopped"), "#7A7391", i18n.tr("ov.pad.detail.none"))
        elif mode == "ds":
            self.c_pad.set(i18n.tr("state.real_pad"), "#7fb2ff", i18n.tr("ov.pad.detail.ds"))
        elif mode == "keyboard":
            self.c_pad.set(i18n.tr("state.keyboard"), "#F5C84B", i18n.tr("ov.pad.detail.keyboard"))
        elif mode == "gamepad":
            self.c_pad.set(i18n.tr("state.virtual_pad"), "#5ED4B2",
                           i18n.tr("ov.pad.detail.gamepad", pid=pad))
        else:
            self.c_pad.set(i18n.tr("state.running"), "#5ED4B2",
                           i18n.tr("ov.pad.detail.running", pid=pad))
        self.c_hud.set(i18n.tr("state.running") if hud else i18n.tr("state.stopped"),
                       "#5ED4B2" if hud else "#7A7391",
                       i18n.tr("ov.hud.detail.on", pid=hud) if hud
                       else i18n.tr("ov.hud.detail.off"))


class KeysPage(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.cfg = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)

        head = QHBoxLayout()
        self.title = QLabel(i18n.tr("keys.title"))
        self.title.setObjectName("h1")
        head.addWidget(self.title)
        head.addStretch(1)
        self.btn_save = QPushButton(i18n.tr("keys.save"))
        self.btn_save.setObjectName("primary")
        self.btn_save.clicked.connect(self.save)
        head.addWidget(self.btn_save)
        lay.addLayout(head)

        self.hint = QLabel(i18n.tr("keys.hint"))
        self.hint.setObjectName("sub")
        lay.addWidget(self.hint)
        self.dirty = 0
        self.load_failed = ""
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels([i18n.tr("keys.th.button"),
                                              i18n.tr("keys.th.key"),
                                              i18n.tr("keys.th.action")])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.Fixed)
        hh.setSectionResizeMode(2, QHeaderView.Fixed)
        self.table.setColumnWidth(1, 140)
        self.table.verticalHeader().setDefaultSectionSize(40)
        self.table.setColumnWidth(2, 120)
        lay.addWidget(self.table, 1)

        self.reload()

    def rows(self):
        """(手柄按键文字, (分组, 槽位))；文字随语言变，所以放在调用时算。"""
        out = [(face_of(name), ("bind", name)) for name, _c in FACE]
        out += [(slot_text("l2"), ("trig", "l2")), (slot_text("r2"), ("trig", "r2"))]
        out += [(slot_text("left_up"), ("stick", "left_up")),
                (slot_text("left_down"), ("stick", "left_down")),
                (slot_text("left_left"), ("stick", "left_left")),
                (slot_text("left_right"), ("stick", "left_right"))]
        out += [(slot_text("up"), ("dpad", "up")), (slot_text("down"), ("dpad", "down")),
                (slot_text("left"), ("dpad", "left")), (slot_text("right"), ("dpad", "right"))]
        return out

    def reload(self):
        """从 config.json 重新读键位并把表格刷成当前语言。

        行控件复用（行数固定、顺序固定）：换语言只改文字不重建按钮，否则旧按钮会作为
        QTableWidget 的子控件残留一阵（删了但还没被销毁）。
        """
        self.load_failed = ""
        try:
            with open(CFG_PATH, "r", encoding="utf-8") as f:
                self.cfg = json.load(f)
        except Exception as e:
            self.cfg = {}
            self.load_failed = i18n.tr("keys.load.fail", err=e)
        if not isinstance(self.cfg, dict):
            self.cfg = {}
            if not self.load_failed:
                self.load_failed = i18n.tr("keys.load.notobj")

        rows = self.rows()
        self.table.setHorizontalHeaderLabels([i18n.tr("keys.th.button"),
                                              i18n.tr("keys.th.key"),
                                              i18n.tr("keys.th.action")])
        if self.table.rowCount() != len(rows):
            self.table.setRowCount(len(rows))
            for r, (_name, (group, key)) in enumerate(rows):
                self.table.setItem(r, 0, QTableWidgetItem(""))
                self.table.setItem(r, 1, QTableWidgetItem(""))
                btn = QPushButton("")
                btn.setObjectName("rowbtn")
                btn.setFixedSize(76, 30)
                btn.setCursor(Qt.PointingHandCursor)
                btn.clicked.connect(lambda _, g=group, k=key, row=r: self.rebind(g, k, row))
                self.table.setCellWidget(r, 2, btn)

        for r, (name, (group, key)) in enumerate(rows):
            self.table.item(r, 0).setText(name)
            if group == "bind":
                inv = {v: k for k, v in (self.cfg.get("bindings") or {}).items()}
                val = inv.get(key, "")
            else:
                table = {"trig": "triggers", "stick": "sticks", "dpad": "dpad"}[group]
                val = (self.cfg.get(table, {}) or {}).get(key, "")
            self.table.item(r, 1).setText(label_of(val))
            self.table.cellWidget(r, 2).setText(i18n.tr("keys.btn.rebind"))
        self.table.resizeRowsToContents()
        self.dirty = 0
        self.hint.setText(i18n.tr("keys.hint"))
        self.hint.setStyleSheet("")
        if self.load_failed:
            self.app.log(i18n.tr("keys.log.loadfail", err=self.load_failed))

    def retranslate(self):
        """换语言：表头和按钮重画；改到一半的改动已经在上层确认过（保存或放弃）。"""
        self.title.setText(i18n.tr("keys.title"))
        self.btn_save.setText(i18n.tr("keys.save"))
        self.reload()

    def rebind(self, group, key, row):
        dlg = KeyDialog(self)
        if dlg.exec_() != QDialog.Accepted or not dlg.result_name:
            return
        new = dlg.result_name
        if group == "bind":
            section, prev = "bindings", dict(self.cfg.get("bindings") or {})
            b = self.cfg.setdefault("bindings", {})
            other = b.get(new)
            if other and other != key:
                # 一键两用会让两个动作同时触发，必须显式确认
                if msg_ask(self, i18n.tr("dlg.conflict.title"),
                           i18n.tr("keys.dlg.conflict.gone", new=label_of(new),
                                   other=face_of(other), target=face_of(key)),
                           ("yes", "no"), "no") != "yes":
                    return
                b.pop(new, None)
            for old in [k for k, v in b.items() if v == key]:
                del b[old]
            b[new] = key
            old_val = ({v: k for k, v in prev.items()}.get(key, ""))
        else:
            table = {"trig": "triggers", "stick": "sticks", "dpad": "dpad"}[group]
            section, prev = table, dict(self.cfg.get(table) or {})
            self.cfg.setdefault(table, {})[key] = new
            old_val = prev.get(key, "")

        # 跨组冲突（✕ 与"左摇杆上"共用一键、两个方向共用一键…）：只查 bindings 内部是不够的
        dups = find_conflicts(self.cfg, self.cfg.get("toggle_key"), self.cfg.get("mute_key"))
        if dups:
            if msg_ask(self, i18n.tr("dlg.conflict.title"),
                       i18n.tr("keys.dlg.conflict.dup", list="\n".join(dups)),
                       ("yes", "no"), "yes") != "yes":
                # 只回退这一次改键，别把本页其它未保存的改动一起丢掉
                self.cfg[section] = prev
                self.table.item(row, 1).setText(label_of(old_val))
                self.app.log(i18n.tr("keys.log.dropped"))
                return
            self.app.log(i18n.tr("keys.log.dups", list="；".join(dups)))

        self.table.item(row, 1).setText(label_of(new))
        self.dirty += 1
        self.hint.setText(i18n.tr("keys.hint.dirty", n=self.dirty))
        self.hint.setStyleSheet("color:#F5C84B; font-size:13px;")
        self.app.log(i18n.tr("keys.log.rebind", key=key, new=new))

    def save(self):
        """返回 True/False（切页守卫据此决定是否留在原页）。"""
        if getattr(self, "load_failed", ""):
            msg_warn(self, i18n.tr("keys.warn.title"), i18n.tr("keys.warn.text", err=self.load_failed))
            return False
        dups = find_conflicts(self.cfg, self.cfg.get("toggle_key"), self.cfg.get("mute_key"))
        if dups:
            msg_warn(self, i18n.tr("dlg.conflict.title"),
                     i18n.tr("dlg.conflict.text") + "\n".join(dups))
            return False
        try:
            backup_config()
            self.cfg["_说明"] = i18n.config_note()
            dump_json_atomic(CFG_PATH, self.cfg)
            self.dirty = 0
            self.hint.setText(i18n.tr("keys.hint"))
            self.hint.setStyleSheet("")
            self.app.log(i18n.tr("keys.log.saved"))
            msg_info(self, i18n.tr("dlg.saved.title"), i18n.tr("keys.info.saved"))
            return True
        except Exception as e:
            msg_warn(self, i18n.tr("dlg.savefail.title"), str(e))
            return False


class SettingsPage(QWidget):
    """把 config.json / overlay.json 里能改的参数都摆出来。

    中文界面只放"看得懂的说法"；技术名词（键名、枚举值、端口、路径、程序名）
    统一收进折叠的「高级」区，不挡路但查得到。
    """

    # 缺键时界面显示的值：直接取 schema（= km2ds Runtime 的默认值），不再手抄一份
    _DEFAULTS = slider_defaults()

    @staticmethod
    def slider_rows(group=None):
        """设置页滑杆行的实际参数（schema 换算成整数滑杆刻度），label 取当前语言。

        __init__ 与 tests/test_schema.py 共用这一份，避免"测试里写的范围"和"界面真正的范围"又分家。
        group="feel" 是原有手感项，"exp" 是鼠标高级项，None 表示全部。
        """
        rows = []
        for key, label_key, lo, hi, step, dec in slider_specs(group):
            scale = 10 ** dec
            rows.append({
                "key": key, "label": i18n.tr(label_key), "label_key": label_key,
                "lo": int(round(lo * scale)), "hi": int(round(hi * scale)),
                "scale": scale,
                "step": int(round(step * scale)) or 1,
                "decimals": dec,
            })
        return rows

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.cfg = {}
        self.hud = {}
        self.toggle_name = SCHEMA["toggle_key"]["default"]
        self.mute_name = SCHEMA["mute_key"]["default"]
        self.sliders = {}
        self.dirty = False
        self._adv_open = False
        self._loading = True
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 1, 0)
        self._lay.setSpacing(12)
        self._build()
        self.reload()          # 首屏就把真实配置读进来（不然下拉框停在默认项，看着像配置丢了）

    # ---------- 布局 ----------
    def _build(self):
        head = QHBoxLayout()
        head.addStretch(1)
        self.btn_save = QPushButton(i18n.tr("set.save"))
        self.btn_save.setObjectName("primary")
        self.btn_save.clicked.connect(self.save)
        head.addWidget(self.btn_save)
        self._lay.addLayout(head)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setStyleSheet("QScrollArea{background:transparent;border:none;}")
        inner = QWidget()
        inner.setStyleSheet("background:transparent;")
        box = QVBoxLayout(inner)
        box.setContentsMargins(0, 0, 8, 0)
        box.setSpacing(14)
        self._inner = inner
        self._box = box
        self._lay.addWidget(self._scroll, 1)
        self.sliders = {}

        self._build_behavior()
        self._build_feel()

        # 「高级」折叠区：默认收起，点开才显示旧功能与内部名称
        self.btn_adv = QPushButton(i18n.tr("set.adv.btn"))
        self.btn_adv.setCheckable(True)
        self.btn_adv.setCursor(Qt.PointingHandCursor)
        self.btn_adv.toggled.connect(self._toggle_adv)
        box.addWidget(self.btn_adv)
        self.adv_wrap = QWidget()
        self.adv_wrap.setStyleSheet("background:transparent;")
        adv = QVBoxLayout(self.adv_wrap)
        adv.setContentsMargins(0, 0, 0, 0)
        adv.setSpacing(14)
        box.addWidget(self.adv_wrap)

        self._build_old(adv)
        self._build_mouse(adv)
        self._build_info(adv)

        self._build_hud()

        box.addStretch(1)
        self._scroll.setWidget(inner)
        self.adv_wrap.setVisible(self._adv_open)
        self.btn_adv.setChecked(self._adv_open)
        self._style_adv_btn()

        # 未保存标记：切页时 Main 会问一句，不让改动静默丢
        for key, (sl, _lab, _sc, _f) in self.sliders.items():
            if key != "hud_alpha":        # 透明度是拖动即写盘的，不算未保存
                sl.valueChanged.connect(self._touch)
        self.cmb_hz.editTextChanged.connect(self._touch)
        self.cmb_device.currentIndexChanged.connect(self._touch)
        self.cmb_minput.currentIndexChanged.connect(self._touch)
        self.cmb_mmode.currentIndexChanged.connect(self._touch)
        self.chk_inv_y.toggled.connect(self._touch)
        self.ed_focus.textChanged.connect(self._touch)
        self.chk_active.toggled.connect(self._touch)
        self.chk_cursor.toggled.connect(self._touch)
        self.chk_hold.toggled.connect(self._touch)

    def _toggle_adv(self, on):
        self._adv_open = bool(on)
        self.adv_wrap.setVisible(self._adv_open)
        self.btn_adv.setText(i18n.tr("set.adv.hide" if self._adv_open else "set.adv.btn"))
        self._style_adv_btn()

    def _style_adv_btn(self):
        self.btn_adv.setStyleSheet(
            "text-align:left; padding:8px 12px; border:1px dashed rgba(224,214,255,45);"
            " background:transparent; color:rgba(247,244,250,150);")

    def _build_behavior(self):
        beh = self._card("set.card.behavior")
        g = QGridLayout()
        g.setHorizontalSpacing(18)
        g.setVerticalSpacing(12)
        g.setColumnStretch(1, 0)
        g.setColumnStretch(3, 1)

        self.btn_toggle = QPushButton(label_of(self.toggle_name))
        self.btn_toggle.setMinimumWidth(150)
        self.btn_toggle.setCursor(Qt.PointingHandCursor)
        self.btn_toggle.setToolTip(i18n.tr("adv.set.tip.toggle"))
        self.btn_toggle.clicked.connect(self.pick_toggle)

        self.btn_mute = QPushButton(label_of(self.mute_name))
        self.btn_mute.setMinimumWidth(150)
        self.btn_mute.setCursor(Qt.PointingHandCursor)
        self.btn_mute.setToolTip(i18n.tr("adv.set.tip.mute"))
        self.btn_mute.clicked.connect(self.pick_mute)

        self.cmb_device = QComboBox()
        for dev in ("dualsense", "dualsenseedge"):
            self.cmb_device.addItem(i18n.device_label(dev), dev)
        self.cmb_device.setToolTip(i18n.tr("set.tip.device"))
        self._pair(g, 0, "set.lbl.toggle", self.btn_toggle,
                   "set.lbl.device", self.cmb_device)
        # 设备名比别的下拉框长（英文 "PS5 Edge controller (DualSense Edge)"），
        # _pair 的 220px 上限会把它截成 "PS5 controller (DualSe"，这里按内容放宽
        self.cmb_device.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.cmb_device.setMinimumContentsLength(28)
        self.cmb_device.setMaximumWidth(360)

        self.cmb_hz = QComboBox()
        self.cmb_hz.setEditable(True)
        self.cmb_hz.addItems(["60", "125", "250", "500", "1000"])
        self.cmb_hz.setToolTip(i18n.tr("set.tip.hz"))
        self._pair(g, 1, "set.lbl.mute", self.btn_mute, "set.lbl.hz", self.cmb_hz)

        self.ed_focus = QLineEdit()
        self.ed_focus.setPlaceholderText(i18n.tr("set.placeholder.focus"))
        self.ed_focus.setToolTip(i18n.tr("set.tip.focus"))
        self._label(g, 2, 0, "set.lbl.focus")
        g.addWidget(self.ed_focus, 2, 1, 1, 3)

        self.chk_active = QCheckBox(i18n.tr("set.chk.active"))
        self.chk_cursor = QCheckBox(i18n.tr("set.chk.cursor"))
        self.chk_active.setToolTip(i18n.tr("adv.set.chk.active"))
        self.chk_cursor.setToolTip(i18n.tr("adv.set.chk.cursor"))
        g.addWidget(self.chk_active, 3, 0, 1, 4)
        g.addWidget(self.chk_cursor, 4, 0, 1, 4)
        beh.layout().addLayout(g)
        self._box.addWidget(beh)

    def _build_old(self, box):
        old = self._card("set.card.old")
        self.chk_hold = QCheckBox(i18n.tr("set.chk.hold"))
        self.chk_hold.setToolTip(i18n.tr("adv.set.chk.hold"))
        old.layout().addWidget(self.chk_hold)
        box.addWidget(old)

    def _build_feel(self):
        feel = self._card("set.card.feel")
        g2 = QGridLayout()
        g2.setHorizontalSpacing(18)
        g2.setVerticalSpacing(12)
        g2.setColumnStretch(1, 1)
        for i, spec in enumerate(self.slider_rows("feel")):
            self._slider_row(g2, i, spec["label"], spec["key"], spec["lo"], spec["hi"],
                             spec["scale"], spec["step"], spec["decimals"])
        feel.layout().addLayout(g2)
        self._box.addWidget(feel)

    def _build_mouse(self, box):
        # 默认值全部 = 旧行为（cursor + position），不选这一块就跟以前一模一样
        mm = self._card("set.card.mouse")
        g4 = QGridLayout()
        g4.setHorizontalSpacing(18)
        g4.setVerticalSpacing(12)
        g4.setColumnStretch(1, 1)
        self.cmb_minput = QComboBox()
        for v in ("cursor", "raw"):
            self.cmb_minput.addItem(i18n.tr("set.val.minput.%s" % v), v)
        self.cmb_minput.setMaximumWidth(220)
        self.cmb_minput.setToolTip(i18n.tr("adv.set.tip.minput"))
        self.cmb_mmode = QComboBox()
        for v in ("position", "velocity"):
            self.cmb_mmode.addItem(i18n.tr("set.val.mmode.%s" % v), v)
        self.cmb_mmode.setMaximumWidth(220)
        self.cmb_mmode.setToolTip(i18n.tr("adv.set.tip.mmode"))
        self._pair(g4, 0, "set.lbl.minput", self.cmb_minput,
                   "set.lbl.mmode", self.cmb_mmode)
        self.chk_inv_y = QCheckBox(i18n.tr("set.chk.invy"))
        self.chk_inv_y.setToolTip(i18n.tr("adv.set.chk.invy"))
        g4.addWidget(self.chk_inv_y, 1, 0, 1, 3)
        for i, spec in enumerate(self.slider_rows("exp")):
            self._slider_row(g4, i + 2, spec["label"], spec["key"],
                             spec["lo"], spec["hi"], spec["scale"], spec["step"],
                             spec["decimals"])
        n_exp = len(self.slider_rows("exp"))
        tip = QLabel(i18n.tr("adv.set.exp.tip"))
        tip.setObjectName("sub")
        tip.setWordWrap(True)
        g4.addWidget(tip, 2 + n_exp, 0, 1, 3)
        mm.layout().addLayout(g4)
        box.addWidget(mm)

    def _build_info(self, box):
        paths.ensure_dirs()
        where = QLabel(i18n.tr("adv.set.info.paths", path=BASE))
        where.setObjectName("cardDetail")
        where.setWordWrap(True)
        where.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.lbl_paths = where
        info = self._card("adv.set.info.title")
        body = QLabel(i18n.tr("adv.set.info.body"))
        body.setObjectName("cardDetail")
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextSelectableByMouse)
        body.setStyleSheet("font-size:12px; line-height:150%;")
        info.layout().addWidget(where)
        info.layout().addWidget(body)
        box.addWidget(info)

    def _build_hud(self):
        hud = self._card("set.card.hud")
        g3 = QGridLayout()
        g3.setHorizontalSpacing(18)
        g3.setVerticalSpacing(12)
        g3.setColumnStretch(1, 1)
        self._slider_row(g3, 0, i18n.tr("set.hud.alpha"), "hud_alpha", 30, 100, 100)
        self.sliders["hud_alpha"][0].valueChanged.connect(self._alpha_live)
        self.sliders["hud_alpha"][0].sliderReleased.connect(self._alpha_commit)
        btn_reset = QPushButton(i18n.tr("set.btn.resetpos"))
        btn_reset.setCursor(Qt.PointingHandCursor)
        btn_reset.clicked.connect(self.reset_hud_pos)
        g3.addWidget(btn_reset, 1, 1)
        tip = QLabel(i18n.tr("set.hud.tip"))
        tip.setObjectName("sub")
        g3.addWidget(tip, 2, 0, 1, 3)
        hud.layout().addLayout(g3)
        self._box.addWidget(hud)

    def _touch(self, *_):
        if getattr(self, "_loading", True):
            return
        self.dirty = True

    # ---------- 布局辅助 ----------
    def _card(self, title_key):
        f = QFrame()
        f.setObjectName("card")
        v = QVBoxLayout(f)
        v.setContentsMargins(18, 14, 18, 16)
        v.setSpacing(10)
        lab = QLabel(i18n.tr(title_key))
        lab.setObjectName("cardTitle")
        v.addWidget(lab)
        return f

    def _label(self, grid, r, c, text_key):
        lab = QLabel(i18n.tr(text_key))
        lab.setMinimumWidth(110)
        grid.addWidget(lab, r, c)
        return lab

    def _pair(self, grid, r, key1, w1, key2, w2):
        a = self._label(grid, r, 0, key1)
        b = self._label(grid, r, 2, key2)
        w1.setMaximumWidth(220)
        w2.setMaximumWidth(320)
        grid.addWidget(w1, r, 1)
        grid.addWidget(w2, r, 3)
        return a, b

    def _slider_row(self, grid, r, text, key, lo, hi, scale, step=1, dec=None):
        lab = QLabel(text)
        lab.setMinimumWidth(300)
        sl = QSlider(Qt.Horizontal)
        sl.setRange(lo, hi)
        sl.setSingleStep(step)
        sl.setPageStep(step * 10)
        val = QLabel("0")
        val.setFixedWidth(70)
        val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        if dec is None:
            dec = 1 if scale == 10 else 2
        fmt = "%%.%df" % dec
        sl.valueChanged.connect(lambda v, f=fmt, lb=val, s=scale: lb.setText(f % (v / s)))
        grid.addWidget(lab, r, 0)
        grid.addWidget(sl, r, 1)
        grid.addWidget(val, r, 2)
        self.sliders[key] = (sl, val, scale, fmt)

    def retranslate(self):
        """换语言：整页重建（值从 config/overlay 重新读，未保存改动由上层先处理掉）。"""
        while self._lay.count():
            item = self._lay.takeAt(0)
            w = item.widget()
            if w is not None:
                # 先摘出控件树再 deleteLater：deleteLater 要等事件循环才真正销毁，
                # 这期间旧控件还挂在树上（重画后会被当成"还在显示"的控件）。
                w.setParent(None)
                w.deleteLater()
            lay = item.layout()
            if lay is not None:
                self._clear_layout(lay)
        self._loading = True
        self._build()
        self.reload()

    @staticmethod
    def _clear_layout(lay):
        while lay.count():
            item = lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
            sub = item.layout()
            if sub is not None:
                SettingsPage._clear_layout(sub)

    # ---------- 读取 ----------
    def reload(self):
        self.load_failed = ""
        try:
            with open(CFG_PATH, "r", encoding="utf-8") as f:
                self.cfg = json.load(f)
        except Exception as e:
            self.cfg = {}
            self.load_failed = i18n.tr("keys.load.fail", err=e)
        if not isinstance(self.cfg, dict):
            self.cfg = {}
            if not self.load_failed:
                self.load_failed = i18n.tr("keys.load.notobj")
        try:
            with open(HUD_JSON, "r", encoding="utf-8") as f:
                self.hud = json.load(f)
        except Exception:
            self.hud = {}

        self.toggle_name = self.cfg.get("toggle_key", SCHEMA["toggle_key"]["default"])
        self.btn_toggle.setText(label_of(self.toggle_name))
        self.mute_name = self.cfg.get("mute_key", SCHEMA["mute_key"]["default"])
        self.btn_mute.setText(label_of(self.mute_name))

        dev = self.cfg.get("device_type", SCHEMA["device_type"]["default"])
        idx = self.cmb_device.findData(dev)
        if idx < 0:
            # 配置里是别的类型（dualsense_full 之类）时别让它被下拉框悄悄改成第一项
            self.cmb_device.addItem(i18n.device_label(dev), dev)
            idx = self.cmb_device.count() - 1
        self.cmb_device.setCurrentIndex(idx)

        hz = str(self.cfg.get("send_hz", SCHEMA["send_hz"]["default"]))
        self.cmb_hz.setEditText(hz)

        self.ed_focus.setText(", ".join(self.cfg.get("focus_processes") or []))
        # 缺键时的兜底跟 schema 走，别在这里另写一份默认值
        self.chk_active.setChecked(as_bool(self.cfg.get("start_active"), SCHEMA["start_active"]["default"]))
        self.chk_cursor.setChecked(as_bool(self.cfg.get("hide_cursor"), SCHEMA["hide_cursor"]["default"]))
        self.chk_hold.setChecked(as_bool(self.cfg.get("exclusive_hold"),
                                        SCHEMA["exclusive_hold"]["default"]))
        mi = str(self.cfg.get("mouse_input", SCHEMA["mouse_input"]["default"]) or "").strip().lower()
        idx = self.cmb_minput.findData(mi)
        self.cmb_minput.setCurrentIndex(idx if idx >= 0 else 0)
        mm_ = str(self.cfg.get("mouse_mode", SCHEMA["mouse_mode"]["default"]) or "").strip().lower()
        idx = self.cmb_mmode.findData(mm_)
        self.cmb_mmode.setCurrentIndex(idx if idx >= 0 else 0)
        self.chk_inv_y.setChecked(as_bool(self.cfg.get("invert_y"), SCHEMA["invert_y"]["default"]))

        self._loading = True
        self._orig = {}
        for key, (sl, lab, scale, fmt) in self.sliders.items():
            if key == "hud_alpha":
                val = safe_float(self.hud.get("alpha"), 0.88)
            else:
                # 缺键时用与 km2ds 运行时一致的默认值，别显示成 0（会在界面上误导成"已拉到最低"）
                val = safe_float(self.cfg.get(key), self._DEFAULTS.get(key, 0))
            val = min(max(val, sl.minimum() / scale), sl.maximum() / scale)
            sl.setValue(int(round(val * scale)))
            lab.setText(fmt % val)
            self._orig[key] = round(sl.value() / scale, 2)
        self._loading = False
        self.dirty = False
        if self.load_failed:
            self.app.log(i18n.tr("set.log.loadfail", err=self.load_failed))

    # ---------- 操作 ----------
    def pick_toggle(self):
        dlg = KeyDialog(self, title_key="set.dlg.pick_toggle")
        if dlg.exec_() == QDialog.Accepted and dlg.result_name:
            self.toggle_name = dlg.result_name
            self.btn_toggle.setText(label_of(dlg.result_name))
            self.dirty = True
            self.app.log(i18n.tr("set.log.key_changed", key=label_of(dlg.result_name)))

    def pick_mute(self):
        dlg = KeyDialog(self, title_key="set.dlg.pick_mute")
        if dlg.exec_() == QDialog.Accepted and dlg.result_name:
            self.mute_name = dlg.result_name
            self.btn_mute.setText(label_of(dlg.result_name))
            self.dirty = True
            self.app.log(i18n.tr("set.log.key_changed", key=label_of(dlg.result_name)))

    def _alpha_live(self, v):
        if getattr(self, "_loading", True):
            return
        # 拖动过程中只记住值，不落盘：overlay 每秒自读一次，够实时；一个 tick 一次写盘会
        # 和 overlay 自己写的 x/y 抢文件，而且会把图层位置改回设置页打开时的旧快照。
        self._pending_alpha = round(safe_float(v / 100.0, 0.88), 2)
        self.dirty = True

    def _write_alpha(self, alpha):
        cur = {}
        try:
            with open(HUD_JSON, "r", encoding="utf-8") as f:
                cur = json.load(f) or {}
        except Exception:
            cur = {}
        cur["alpha"] = round(float(alpha), 2)
        cur.setdefault("x", 200)
        cur.setdefault("y", 200)
        dump_json_atomic(HUD_JSON, cur)
        self.hud = cur

    def _alpha_commit(self):
        if getattr(self, "_loading", True):
            return
        a = getattr(self, "_pending_alpha", None)
        if a is None:
            a = round(self.sliders["hud_alpha"][0].value() / 100.0, 2)
        try:
            self._write_alpha(a)
        except Exception as e:
            self.app.log(i18n.tr("set.log.hudalp_writefail", err=e))

    def reset_hud_pos(self):
        cur = {}
        try:
            with open(HUD_JSON, "r", encoding="utf-8") as f:
                cur = json.load(f) or {}
        except Exception:
            cur = dict(self.hud or {})
        cur["x"], cur["y"] = 200, 200
        cur.setdefault("alpha", 0.88)
        try:
            dump_json_atomic(HUD_JSON, cur)
            self.hud = cur
        except Exception as e:
            self.app.log(i18n.tr("set.log.hudalp_writefail", err=e))
            return
        self.app.log(i18n.tr("set.log.hud_reset"))

    def _binding_conflicts(self):
        """全量冲突：键位页 + 摇杆/十字键/扳机 + 切换键/静音键 一起查。"""
        return find_conflicts(self.cfg, self.toggle_name, self.mute_name)

    def save(self):
        """返回 True/False：失败时调用方（切页守卫）必须放弃切页，否则改动会被静默丢掉。"""
        if getattr(self, "load_failed", ""):
            msg_warn(self, i18n.tr("keys.warn.title"), i18n.tr("keys.warn.text", err=self.load_failed))
            return False

        for key, (sl, lab, scale, fmt) in self.sliders.items():
            v = round(sl.value() / scale, 2)
            if key == "hud_alpha":
                continue                     # 透明度只进 overlay.json，不进 config
            if SCHEMA.get(key, {}).get("kind") == "int":
                v = int(round(v))
            if v != self._orig.get(key):
                self.cfg[key] = v

        self.cfg["toggle_key"] = self.toggle_name
        self.cfg["mute_key"] = self.mute_name
        self.cfg["device_type"] = self.cmb_device.currentData() or self.cmb_device.currentText()
        try:
            hz = int(self.cmb_hz.currentText().strip())
            hz = min(1000, max(30, hz))
        except Exception:
            hz = int(self.cfg.get("send_hz", SCHEMA["send_hz"]["default"]) or SCHEMA["send_hz"]["default"])
            msg_warn(self, i18n.tr("set.warn.hz.title"), i18n.tr("set.warn.hz.text", hz=hz))
        self.cfg["send_hz"] = hz
        self.cfg["start_active"] = self.chk_active.isChecked()
        self.cfg["hide_cursor"] = self.chk_cursor.isChecked()
        self.cfg["exclusive_hold"] = self.chk_hold.isChecked()
        self.cfg["mouse_input"] = self.cmb_minput.currentData() or self.cmb_minput.currentText()
        self.cfg["mouse_mode"] = self.cmb_mmode.currentData() or self.cmb_mmode.currentText()
        self.cfg["invert_y"] = self.chk_inv_y.isChecked()
        raw = self.ed_focus.text().replace("，", ",").strip()
        self.cfg["focus_processes"] = [x.strip() for x in raw.split(",") if x.strip()]

        conflicts = self._binding_conflicts()
        if conflicts:
            msg_warn(self, i18n.tr("dlg.conflict.title"),
                     i18n.tr("dlg.conflict.text") + "\n".join(conflicts))
            return False

        backup_config()
        try:
            self.cfg["_说明"] = i18n.config_note()
            dump_json_atomic(CFG_PATH, self.cfg)
            # 先重读 overlay.json 再合并 alpha：图层位置可能已经被拖动改过，不能用旧快照覆盖
            cur = {}
            try:
                with open(HUD_JSON, "r", encoding="utf-8") as f:
                    cur = json.load(f) or {}
            except Exception:
                cur = dict(self.hud or {})
            cur["alpha"] = round(self.sliders["hud_alpha"][0].value() / 100.0, 2)
            cur.setdefault("x", 200)
            cur.setdefault("y", 200)
            dump_json_atomic(HUD_JSON, cur)
            self.hud = cur
            self._orig = {k: round(sl.value() / scale, 2)
                          for k, (sl, _l, scale, _f) in self.sliders.items()}
            self.dirty = False
            self.app.log(i18n.tr("set.log.saved"))
            msg_info(self, i18n.tr("dlg.saved.title"), i18n.tr("set.info.saved.text"))
            return True
        except Exception as e:
            msg_warn(self, i18n.tr("dlg.savefail.title"), str(e))
            return False


class Main(QMainWindow):
    def __init__(self):
        super().__init__()
        # 第一次打开（或配置被删）：先生成一份出厂配置，后面各页才读得到、才能保存
        km2ds_config.ensure_config(CFG_PATH)
        i18n.init(CFG_PATH)
        self.setWindowTitle(i18n.tr("app.title"))
        self.resize(1060, 860)
        self.setStyleSheet(qss_text())
        self._pending_logs = []      # 日志框还没建好时先攒着（页面初始化会报警告）
        self._admin = _is_admin()
        self._degraded = not self._admin
        self._quitting = False
        self._wizard = None
        self._build_ui()
        self.retranslate_own()
        self.pages.currentChanged.connect(self._on_page_changed)
        self._cur_page = 0
        self._switching = False
        self.refresh()

    def _build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # 侧栏
        side = QFrame()
        side.setObjectName("side")
        side.setFixedWidth(210)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(14, 20, 14, 16)
        brand = QLabel(i18n.tr("app.brand"))
        brand.setObjectName("h1")
        self.lbl_tagline = QLabel(i18n.tr("app.tagline"))
        self.lbl_tagline.setObjectName("sub")
        self.lbl_tagline.setWordWrap(True)
        sl.addWidget(brand)
        sl.addWidget(self.lbl_tagline)
        sl.addSpacing(18)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.pages = QStackedWidget()
        self.page_overview = Overview(self)
        self.page_keys = KeysPage(self)
        self.page_settings = SettingsPage(self)
        self.nav_buttons = []
        for i, (name_key, page) in enumerate((("nav.overview", self.page_overview),
                                             ("nav.keys", self.page_keys),
                                             ("nav.settings", self.page_settings))):
            b = QPushButton(i18n.tr(name_key))
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _, idx=i: self.pages.setCurrentIndex(idx))
            self.nav_group.addButton(b, i)
            sl.addWidget(b)
            self.nav_buttons.append((b, name_key))
            self.pages.addWidget(page)
        self.nav_group.button(0).setChecked(True)

        sl.addStretch(1)
        self.lbl_side_hint = QLabel(i18n.tr("side.hint"))
        self.lbl_side_hint.setObjectName("sub")
        self.lbl_side_hint.setWordWrap(True)
        sl.addWidget(self.lbl_side_hint)

        # 主区
        main = QWidget()
        ml = QVBoxLayout(main)
        ml.setContentsMargins(20, 18, 20, 14)
        ml.setSpacing(12)

        top = QHBoxLayout()
        self.lbl_title = QLabel(i18n.tr("top.title"))
        self.lbl_title.setObjectName("h1")
        top.addWidget(self.lbl_title)
        top.addStretch(1)
        self.btn_lang = QPushButton("")
        self.btn_lang.setCursor(Qt.PointingHandCursor)
        self.btn_lang.clicked.connect(self.toggle_lang)
        top.addWidget(self.btn_lang)
        self.btn_all = QPushButton(i18n.tr("top.start_all"))
        self.btn_all.setObjectName("primary")
        self.btn_all.clicked.connect(self.start_all)
        self.btn_stop = QPushButton(i18n.tr("top.stop_all"))
        self.btn_stop.setObjectName("danger")
        self.btn_stop.clicked.connect(self.stop_all)
        top.addWidget(self.btn_all)
        top.addWidget(self.btn_stop)
        ml.addLayout(top)

        ml.addWidget(self.pages, 1)

        self.lbl_log_title = QLabel(i18n.tr("log.title"))
        self.lbl_log_title.setObjectName("cardDetail")
        ml.addWidget(self.lbl_log_title)
        self.logbox = QPlainTextEdit()
        self.logbox.setReadOnly(True)
        self.logbox.setFixedHeight(84)
        ml.addWidget(self.logbox)

        outer.addWidget(side)
        outer.addWidget(main, 1)

        for _msg in self._pending_logs:
            self.log(_msg)
        self._pending_logs = []

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(1500)
        self._probe_cache = {}
        self.log(paths.describe())
        self.log(i18n.tr("adv.log.ready", toggle=current_toggle_label()))
        self._boot()

    # ---------- 启动顺序 ----------
    def _boot(self):
        """先问权限，有了答复再开向导——两个窗口别同时叠出来。

        原来的写法是 200ms 弹「以管理员重启」、400ms 弹向导，模态窗口一叠
        用户根本不知道先看哪个。现在串起来：权限问完（同意重启就直接退出）
        再考虑向导。
        """
        if not self._admin and os.environ.get("KM2DS_NO_ADMIN_PROMPT") != "1":
            QTimer.singleShot(200, self._boot_admin_first)
        else:
            self._boot_wizard()

    def _boot_admin_first(self):
        self.ask_admin()
        if getattr(self, "_quitting", False):
            return
        self._boot_wizard()

    def _boot_wizard(self):
        # 首次使用（没有欢迎标记）自动弹向导；装过或点过「稍后」就不再打扰
        if envui.welcome_done() or os.environ.get("KM2DS_NO_WIZARD") == "1":
            return
        QTimer.singleShot(120, self.open_wizard)

    # ---------- 环境检查 ----------
    def _probe(self, key, fn, ttl=12.0):
        """探测结果缓存：pnputil / 哈希都不便宜，没必要每 1.5 秒重跑一次。"""
        now = time.time()
        hit = self._probe_cache.get(key)
        if hit and now - hit[0] < ttl:
            return hit[1]
        val = fn()
        self._probe_cache[key] = (now, val)
        return val

    def check_results(self, force=False):
        """四项检查（真实探测，带缓存）。测试/demo 可以注入 probes 走 envcheck.evaluate。"""
        if force:
            self._probe_cache = {}
        probes = {
            "admin": lambda: self._probe("admin", envcheck.probe_admin),
            "driver": lambda: self._probe("driver", envcheck.probe_driver),
            "viiper": lambda: self._probe("viiper", envcheck.probe_viiper, 5.0),
            "service": lambda: envcheck.probe_service(),      # 只是连一下端口，实时查
        }
        res = envcheck.evaluate(probes)
        reg = self.registered_dir()
        here = paths.data_root()
        if reg and os.path.normcase(reg) != os.path.normcase(here):
            for r in res:
                if r["id"] == "service":
                    r["detail"] = i18n.tr("svc.task.stale", path=reg)
        return res

    def check_actions(self):
        """四项检查各自的按钮（文字 key，回调，是否主按钮）。"""
        return {
            "admin": [("chk.btn.admin", self.ask_admin, False)],
            "driver": [("chk.btn.driver", self.act_driver, True),
                        ("chk.btn.driver.local", self.act_driver_local, False)],
            "viiper": [("chk.btn.viiper", self.act_viiper, True),
                       ("chk.btn.viiper.local", self.act_viiper_local, False),
                       ("chk.btn.viiper.page", self.act_viiper_page, False)],
            "service": [("chk.btn.service", self.start_service, True),
                        ("wiz.repair", self.repair_all, False)],
        }

    def act_recheck(self):
        self.refresh()
        self.log(i18n.tr("chk.btn.recheck"))

    def act_viiper_page(self):
        if not envui.open_page(upstream.viiper_page()):
            self.log(i18n.tr("up.dl.fail", err=upstream.viiper_page()))

    def act_viiper(self):
        """下载 → 校验 → 解包落盘，全程后台线程，可取消。"""
        dlg = envui.JobDialog(self, "up.dl.title", envui.download_viiper_task,
                              on_done=self._after_viiper)
        dlg.exec_()

    def _after_viiper(self, ok, msg):
        if ok:
            self.log(i18n.tr("up.ok") + " " + upstream.text(msg))
        else:
            self.log(msg)
        self.refresh()

    def act_viiper_local(self):
        """选本地文件 → 校验 → 落盘。task 只交给 JobDialog 跑一次。"""
        task = envui.install_viiper_zip_dialog(self)
        if task is None:
            return
        dlg = envui.JobDialog(self, "up.dl.title", task,
                              on_done=self._after_viiper)
        dlg.exec_()

    def act_driver(self):
        """装驱动：下载 + 哈希校验，然后和注册服务一起在一次 UAC 里完成。"""
        if not self._admin:
            msg_warn(self, i18n.tr("admin.restart.title"), i18n.tr("drv.needadmin"))
            return

        def task(progress, stop):
            return envui.download_usbip_task(progress, stop)

        dlg = envui.JobDialog(self, "drv.dl.title", task, on_done=self._after_driver)
        dlg.exec_()

    def act_driver_local(self):
        """驱动的本地安装：选 exe → 按固定哈希校验 → 与注册服务一起进一次 UAC。

        下载超时的提示里就让人"用浏览器下好再本地安装"，所以驱动必须有这个入口。
        """
        if not self._admin:
            msg_warn(self, i18n.tr("admin.restart.title"), i18n.tr("drv.needadmin"))
            return
        path = envui.pick_local_file(self, "drv.local.caption", "drv.local.filter")
        if not path:
            return
        ok, msg = upstream.install_usbip(path)
        if not ok:
            self.log(i18n.tr("drv.install.fail", err=msg))
            msg_warn(self, i18n.tr("drv.dl.title"), i18n.tr("drv.install.fail", err=msg))
            return
        self.log(i18n.tr("drv.local.ok"))
        self.repair_all(driver_exe=path)

    def _after_driver(self, ok, msg):
        exe = os.path.join(RUNTIME, upstream.USBIP_ASSET)
        if not ok or not os.path.exists(exe):
            if not ok:
                self.log(i18n.tr("drv.install.fail", err=msg))
            return
        # 一次 UAC：注册/启动服务 + 防火墙 + 跑驱动安装器
        self.repair_all(driver_exe=exe)

    def ask_admin(self):
        """不是管理员时弹一次说明并整体提权重启；拒绝则把不可用的功能标出来。"""
        if self._admin:
            return
        ans = msg_ask(self, i18n.tr("admin.restart.title"), i18n.tr("admin.restart.text"),
                      ("yes", "cancel"), "yes")
        if ans != "yes":
            self._set_degraded()
            return
        if not self.relaunch_as_admin():
            self._set_degraded()

    def relaunch_as_admin(self):
        """整程序以管理员重启（一次 UAC），成功返回 True 并准备退出。"""
        try:
            if paths.is_frozen():
                lp_file, params = sys.executable, ""
            else:
                lp_file = find_pythonw()
                params = subprocess.list2cmdline([os.path.join(HERE, "gui.py")])
            ret = ctypes.windll.shell32.ShellExecuteW(None, "runas", lp_file, params, HERE, 1)
            if ret > 32:
                self._quitting = True
                QApplication.quit()
                return True
            self.log(i18n.tr("admin.restart.fail", code=ret))
            return False
        except Exception as e:
            self.log(i18n.tr("admin.restart.fail", code=-1))
            return False

    def _set_degraded(self):
        """用户拒绝提权：界面上把需要管理员的功能标成不可用，别让人点了才知道。"""
        self._degraded = True
        self.page_overview.checklist.lbl_hint.setText(i18n.tr("admin.restart.text"))
        self.page_overview.checklist.lbl_hint.setStyleSheet("color:#F5C84B;")

    def open_wizard(self):
        """首次使用向导：四项检查 + 一键修复（修复在下一步接上）。"""
        if getattr(self, "_wizard", None) is not None:
            self._wizard.raise_()
            return
        wiz = envui.Wizard(self, self.page_overview.checklist,
                           refresh_cb=self.check_results,
                           repair_cb=self.repair_all)
        self._wizard = wiz
        try:
            wiz.exec_()
        finally:
            self._wizard = None
            self.refresh()

    def repair_all(self, driver_exe=None):
        """一键修复：一个提权子进程做完注册服务 + 启动 + 防火墙（可选装驱动）。

        只有一次 UAC；界面不阻塞——轮询结果文件，拿到就刷新并提示。
        """
        result = os.path.join(RUNTIME, "repair-result.json")
        try:
            if os.path.exists(result):
                os.remove(result)
        except Exception:
            pass
        params = {"install_dir": paths.data_root(), "log_file": service.log_path(),
                  "driver_exe": driver_exe or "", "lang": i18n.get_lang()}
        params_path = os.path.join(RUNTIME, "repair-params.json")
        try:
            os.makedirs(RUNTIME, exist_ok=True)
            with open(params_path, "w", encoding="utf-8") as f:
                json.dump(params, f, ensure_ascii=False)
        except Exception as e:
            self.log(i18n.tr("svc.repair.partial", list=str(e)))
            return False

        if paths.is_frozen():
            cmd = [sys.executable, "--repair", "--params", params_path,
                   "--result", result]
        else:
            cmd = [gui_python(), os.path.join(HERE, "entry.py"), "--repair",
                   "--params", params_path, "--result", result]
        try:
            ret = ctypes.windll.shell32.ShellExecuteW(
                None, "runas", cmd[0], subprocess.list2cmdline(cmd[1:]), HERE, 0)
        except Exception:
            ret = -1
        if ret <= 32:
            self.log(i18n.tr("svc.repair.uacfail", code=ret))
            return False
        self.log(i18n.tr("svc.repair.working"))
        self._wait_repair(result, deadline=time.time() + 120)
        return True

    def _wait_repair(self, result_path, deadline):
        """轮询提权子进程写的结果文件（不阻塞界面）。"""
        if os.path.exists(result_path):
            data = service.read_result(result_path) or {}
            self._after_repair(data)
            return
        if time.time() > deadline:
            self.log(i18n.tr("svc.repair.partial", list=i18n.tr("job.fail")))
            return
        QTimer.singleShot(700, lambda: self._wait_repair(result_path, deadline))

    def _after_repair(self, data):
        steps = data.get("steps") or []
        bad = [s for s in steps if s.get("ok") is False]
        todo = [s for s in steps if s.get("ok") is None]
        if data.get("ok"):
            self.log(i18n.tr("svc.repair.done"))
            if todo:
                text = i18n.tr("svc.repair.pending")
                for s in todo:
                    text += "\n" + (s.get("detail") or "")
                msg_info(self, i18n.tr("svc.repair.title"), text)
                self.log(text)
            else:
                msg_info(self, i18n.tr("svc.repair.title"), i18n.tr("svc.repair.done"))
        else:
            lines = ["%s: %s" % (s.get("name"), (s.get("detail") or "")) for s in bad]
            self.log(i18n.tr("svc.repair.partial", list="\n".join(lines)))
            msg_warn(self, i18n.tr("svc.repair.title"),
                     i18n.tr("svc.repair.partial", list="\n".join(lines)))
        if data.get("need_reboot"):
            msg_info(self, i18n.tr("drv.dl.title"), i18n.tr("drv.done.needreboot"))
        self._task_cache = None
        self.refresh()

    # ---------- 语言 ----------
    def retranslate_own(self):
        self.setWindowTitle(i18n.tr("app.title"))
        self.setStyleSheet(qss_text())
        self.lbl_tagline.setText(i18n.tr("app.tagline"))
        for b, key in self.nav_buttons:
            b.setText(i18n.tr(key))
        self.lbl_side_hint.setText(i18n.tr("side.hint"))
        self.lbl_title.setText(i18n.tr("top.title"))
        self.btn_all.setText(i18n.tr("top.start_all"))
        self.btn_stop.setText(i18n.tr("top.stop_all"))
        self.lbl_log_title.setText(i18n.tr("log.title"))
        self.btn_lang.setText(i18n.tr("lang.to_en" if i18n.get_lang() == "zh"
                                      else "lang.to_zh"))

    def toggle_lang(self):
        target = "en" if i18n.get_lang() == "zh" else "zh"
        self.set_language(target)

    def set_language(self, lang):
        """切换界面语言：先过未保存改动守卫，再重画全部页面（不用重启）。"""
        if lang == i18n.get_lang():
            return
        if not self._guard_dirty(self._cur_page):
            return                      # 用户在弹窗里点了取消：什么都不动
        i18n.set_lang(lang)
        self._persist_lang(lang)
        self.retranslate()
        self.log(i18n.tr("adv.log.ready", toggle=current_toggle_label()))

    def retranslate(self):
        self.retranslate_own()
        self.page_overview.retranslate()
        self.page_keys.retranslate()
        self.page_settings.retranslate()
        self.refresh()

    def _persist_lang(self, lang):
        """把语言写进 config.json（键名不翻译，"_说明" 按新语言重写）。"""
        try:
            with open(CFG_PATH, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            if not isinstance(cfg, dict):
                cfg = {}
        except Exception:
            cfg = {}
        cfg["lang"] = lang
        cfg["_说明"] = i18n.config_note()
        try:
            backup_config()
            dump_json_atomic(CFG_PATH, cfg)
        except Exception as e:
            self.log("[!] %s" % e)

    # ---------- 日志 ----------
    def log(self, msg):
        if getattr(self, "logbox", None) is None:
            self._pending_logs.append(msg)
            return
        self.logbox.appendPlainText(time.strftime("%H:%M:%S  ") + msg)

    # ---------- 状态 ----------
    def refresh(self):
        svc = service_up()
        pad = read_pid(KB_PID)
        if pad and not pid_alive(pad):
            pad = 0
        hud = read_pid(HUD_PID)
        if hud and not pid_alive(hud):
            hud = 0
        self.page_overview.refresh(svc, pad, hud, self.check_results())

    # ---------- 自检 ----------
    def run_selftest(self):
        """后台跑 km2ds --selftest：临时建一个虚拟手柄、回读 HID，结束自动回收。"""
        from PyQt5.QtCore import QProcess
        proc = getattr(self, "_selftest_proc", None)
        if proc is not None and proc.state() != QProcess.NotRunning:
            self.log(i18n.tr("log.selftest.running"))
            return
        p = QProcess(self)
        p.setProcessChannelMode(QProcess.MergedChannels)
        buf = []
        p.readyReadStandardOutput.connect(
            lambda: buf.append(bytes(p.readAllStandardOutput()).decode("utf-8", "replace")))
        self._selftest_proc = p

        def done(code, _status):
            text = "".join(buf)
            if "[selftest]" not in text:      # pythonw 场景：输出全在 runtime\km2ds.log 里
                text = tail_log()
            m = re.search(r"report\[5\.\.8\]=([0-9A-Fa-f ]+)", text)
            ok = "[selftest] PASS" in text
            self.log(i18n.tr("log.selftest.result",
                             status=i18n.tr("status.pass" if ok else "status.fail"),
                             report=m.group(1).strip() if m else i18n.tr("hud.none")))
            lines = [l.strip() for l in text.splitlines() if l.strip()]
            tail = lines[-6:] if not ok else [l for l in lines if l.startswith("[selftest]")][-3:]
            for ln in tail:
                self.log(i18n.tr("log.selftest.tail", line=ln))
            if not ok and not lines:
                self.log(i18n.tr("adv.log.selftest.noout", code=code))
            self._selftest_proc = None

        p.finished.connect(done)
        cmd = backend_cmd("km2ds", ["--selftest"])
        p.start(cmd[0], cmd[1:])
        self.log(i18n.tr("log.selftest.start"))

    # ---------- 服务 ----------
    def _cmd(self, args, timeout=15):
        """跑一条系统命令，返回 (returncode, 输出)。

        必须带 CREATE_NO_WINDOW：GUI 是 pythonw 起的，没有控制台，子进程（pnputil /
        schtasks / netsh）每跑一次都会新开一个黑窗口并抢焦点。
        """
        try:
            r = subprocess.run(args, capture_output=True, timeout=timeout, text=True,
                               errors="replace", creationflags=NO_WINDOW)
            return r.returncode, ((r.stdout or "") + (r.stderr or "")).strip()
        except Exception as e:
            return -1, str(e)

    def registered_dir(self, force=False):
        """已注册任务指向的目录（没注册返回空串）。缓存 30 秒：schtasks 有点慢。"""
        now = time.time()
        hit = getattr(self, "_task_cache", None)
        if hit and not force and now - hit[0] < 30:
            return hit[1]
        xml = service.query_task_xml()
        path = service.installed_dir_from_xml(xml)
        self._task_cache = (now, path)
        return path

    def start_service(self):
        if not self._admin:
            msg_warn(self, i18n.tr("admin.restart.title"), i18n.tr("admin.restart.text"))
            return
        reg = self.registered_dir(force=True)
        here = paths.data_root()
        if not reg or os.path.normcase(reg) != os.path.normcase(here):
            # 没注册 or 指向别处（搬家/换机器）：不硬启一个不存在的任务，直接修复
            if reg:
                self.log(i18n.tr("svc.task.stale", path=reg))
            self.repair_all()
            return
        self.log(i18n.tr("adv.log.svc.restart"))
        service.end_task()
        self._cmd(["taskkill", "/im", "viiper.exe", "/f"])
        time.sleep(0.8)
        rc, out = service.run_task()
        if rc != 0:
            self.log(i18n.tr("adv.log.svc.start_fail", out=out))
        else:
            self.log(i18n.tr("adv.log.svc.start_ok"))
        QTimer.singleShot(2500, self.refresh)

    def stop_service(self):
        if not self._admin:
            msg_warn(self, i18n.tr("admin.restart.title"), i18n.tr("admin.restart.text"))
            return
        self.log(i18n.tr("adv.log.svc.stop"))
        rc1, out1 = service.end_task()
        rc2, out2 = self._cmd(["taskkill", "/im", "viiper.exe", "/f"])
        if rc1 != 0 and rc2 != 0:
            self.log(i18n.tr("adv.log.svc.stop_fail", out=out2 or out1))
        else:
            self.log(i18n.tr("adv.log.svc.stopped"))
        QTimer.singleShot(800, self.refresh)

    # ---------- 手柄 ----------
    def start_pad(self):
        pid = read_pid(KB_PID)
        if pid and pid_alive(pid):
            self.log(i18n.tr("adv.log.pad.already", pid=pid))
            return
        self.log(i18n.tr("adv.log.pad.starting"))
        # 上次残留的停止信号会让新进程 0.2 秒内自己退出
        try:
            if os.path.exists(KB_STOP):
                os.remove(KB_STOP)
        except Exception:
            pass
        try:
            cmd = backend_cmd("km2ds")
            if not _is_admin():
                # 提权启动（拉起服务需要管理员），弹一次 UAC。源码运行时是
                # "解释器 + 脚本"，打包后是 "exe 自己 + --km2ds"。
                params = subprocess.list2cmdline(cmd[1:])
                ret = ctypes.windll.shell32.ShellExecuteW(
                    None, "runas", cmd[0], params, HERE, 1)
                if ret <= 32:
                    self.log(i18n.tr("adv.log.pad.elevfail", code=ret))
                    subprocess.Popen(backend_cmd("km2ds", ["--no-admin"]), cwd=HERE,
                                     creationflags=CREATE_NEW_CONSOLE)
            else:
                subprocess.Popen(cmd, cwd=HERE, creationflags=CREATE_NEW_CONSOLE)
        except Exception as e:
            self.log(i18n.tr("log.pad.fail", err=e))
        QTimer.singleShot(2000, self.refresh)

    def _clean_runtime(self):
        for p in (KB_PID, KB_STOP):
            try:
                if os.path.exists(p):
                    os.remove(p)
            except Exception:
                pass

    def stop_pad(self):
        pid = read_pid(KB_PID)
        if not pid or not pid_alive(pid):
            self.log(i18n.tr("log.pad.notrunning"))
            self._clean_runtime()
            QTimer.singleShot(600, self.refresh)
            return
        # 先写停止信号让 km2ds 自己走 finally（恢复光标、删 pid）。
        # 兜底才强杀，而且绝不能带 /t —— 那会把光标守护进程一起杀掉，桌面就没指针了。
        try:
            with open(KB_STOP, "w", encoding="utf-8"):
                pass
        except Exception as e:
            self.log(i18n.tr("log.pad.stopsig_fail", err=e))
        for _ in range(20):
            if not pid_alive(pid):
                break
            time.sleep(0.1)
        if pid_alive(pid):
            self.log(i18n.tr("log.pad.kill"))
            self._cmd(["taskkill", "/pid", str(pid), "/f"], timeout=10)
        else:
            self.log(i18n.tr("adv.log.pad.stopped", pid=pid))
        self._clean_runtime()
        QTimer.singleShot(600, self.refresh)

    # ---------- 图层 ----------
    def start_hud(self):
        pid = read_pid(HUD_PID)
        if pid and pid_alive(pid):
            self.log(i18n.tr("adv.log.hud.already", pid=pid))
            return
        try:
            if os.path.exists(HUD_STOP):
                os.remove(HUD_STOP)
        except Exception:
            pass
        self.log(i18n.tr("log.hud.starting"))
        try:
            subprocess.Popen(overlay_cmd(), cwd=HERE)
        except Exception as e:
            self.log(i18n.tr("log.hud.fail", err=e))
        QTimer.singleShot(1500, self.refresh)

    def stop_hud(self):
        pid = read_pid(HUD_PID)
        if not pid or not pid_alive(pid):
            self.log(i18n.tr("log.hud.notrunning"))
            self._clean_hud()
            QTimer.singleShot(600, self.refresh)
            return
        try:
            with open(HUD_STOP, "w", encoding="utf-8"):
                pass
            self.log(i18n.tr("log.hud.closing"))
        except Exception as e:
            self.log(i18n.tr("log.hud.close_fail", err=e))
        QTimer.singleShot(1200, self.refresh)

    def _clean_hud(self):
        for p in (HUD_STOP, HUD_PID):
            try:
                if os.path.exists(p):
                    os.remove(p)
            except Exception:
                pass

    # ---------- 批量 ----------
    def start_all(self):
        if not service_up():
            self.start_service()
        self.start_pad()
        self.start_hud()

    def stop_all(self):
        self.stop_pad()
        self.stop_hud()
        self.stop_service()

    # ---------- 切页守卫 ----------
    def _dirty_page(self, prev):
        """返回 (页面, 改动处数)；没有未保存改动返回 (None, 0)。"""
        if prev == 1 and self.page_keys.dirty > 0:
            return self.page_keys, self.page_keys.dirty
        if prev == 2 and getattr(self.page_settings, "dirty", False):
            return self.page_settings, 0
        return None, 0

    def _guard_dirty(self, prev):
        """离开（或重画）一个有未保存改动的页面前，先让用户决策。返回 False = 留在原处。"""
        page, cnt = self._dirty_page(prev)
        if page is None:
            return True
        what = i18n.tr("dlg.unsaved.keys", n=cnt) if cnt else i18n.tr("dlg.unsaved.settings")
        ans = msg_ask(self, i18n.tr("dlg.unsaved.title"),
                      i18n.tr("dlg.unsaved.text", what=what),
                      ("save", "discard", "cancel"), "save")
        if ans == "cancel":
            return False
        if ans == "save":
            return page.save() is not False     # 保存失败（校验不过/写盘异常）→ 留在原处
        # discard：显式放弃，重新从磁盘读
        page.reload()
        return True

    def _on_page_changed(self, idx):
        if getattr(self, "_switching", False):
            return
        prev = getattr(self, "_cur_page", 0)
        if not self._guard_dirty(prev):
            self._switching = True
            self.pages.setCurrentIndex(prev)
            self.nav_group.button(prev).setChecked(True)
            self._switching = False
            return
        self._cur_page = idx
        # 每次切到键位/设置页都重新从文件读，避免用旧缓存覆盖新配置
        if idx == 1:
            self.page_keys.reload()
        elif idx == 2:
            self.page_settings.reload()

    def show_page(self, idx):
        self.pages.setCurrentIndex(idx)
        self.nav_group.button(idx).setChecked(True)

    def closeEvent(self, e):
        self.timer.stop()
        super().closeEvent(e)


def dark_title_bar(win):
    try:
        hwnd = int(win.winId())
        for attr in (20, 19):   # Win10 1809+ / 更早
            v = ctypes.c_int(1)
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, attr, ctypes.byref(v), ctypes.sizeof(v)) == 0:
                break
    except Exception:
        pass


def main(argv=None):
    """单入口：`程序 --km2ds …` / `--overlay …` / `--selftest …` 分派到后端，否则开控制台。

    打包后只有这一个 exe，靠参数区分角色；源码运行时行为与以前一致（python xxx.py）。
    """
    argv = list(sys.argv if argv is None else argv)
    rest = [a for a in argv[1:] if a not in ("--km2ds", "--overlay", "--selftest")]
    if "--km2ds" in argv:
        import km2ds
        return km2ds.main(rest)
    if "--overlay" in argv:
        import overlay
        return overlay.main(rest)
    if "--selftest" in argv:
        import km2ds
        return km2ds.main(["--selftest"] + rest)
    paths.ensure_dirs()
    # 只让 Qt 自己处理缩放；额外调 SetProcessDpiAwareness 会和 Qt 的缩放叠加成 2 倍
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(argv)
    app.setFont(QFont(i18n.font_family(), 10))
    w = Main()
    page = None
    if "--page" in argv:
        try:
            page = argv[argv.index("--page") + 1]
        except IndexError:
            page = None
    if page in ("keys", "1"):
        w.show_page(1)
    elif page in ("settings", "2"):
        w.show_page(2)
    w.show()
    dark_title_bar(w)
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())

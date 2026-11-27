# -*- coding: utf-8 -*-
"""隐藏鼠标指针 + 看门狗（父进程消失后恢复系统光标）。"""
import ctypes
import os
import subprocess
import sys

from .config import ENTRY, watchdog_cmd
from .win32 import user32, kernel32

# ============================ 隐藏鼠标 ============================

class CursorHider:
    """把系统「普通选择」光标换成全透明光标，屏幕上看不到箭头。
    切回键鼠模式、Ctrl+C、异常退出时都会恢复。"""

    OCR_NORMAL = 32512
    SPI_SETCURSORS = 0x0057
    SPIF_SENDCHANGE = 0x02

    def __init__(self):
        self.hidden = False

    def hide(self):
        if self.hidden:
            return True
        try:
            transparent_and = (ctypes.c_ubyte * 128)(*([0xFF] * 128))   # 全透明
            empty_xor = (ctypes.c_ubyte * 128)()
            h = user32.CreateCursor(None, 0, 0, 32, 32, transparent_and, empty_xor)
            if not h:
                return False
            if user32.SetSystemCursor(ctypes.c_void_p(h), self.OCR_NORMAL):
                # 成功时系统接管该句柄，不能自己 Destroy
                self.hidden = True
                _spawn_watchdog()
                return True
            user32.DestroyCursor(ctypes.c_void_p(h))
        except Exception:
            pass
        return False

    def restore(self):
        if not self.hidden:
            return
        try:
            user32.SystemParametersInfoW(self.SPI_SETCURSORS, 0, None, self.SPIF_SENDCHANGE)
        except Exception:
            pass
        self.hidden = False


CURSOR = CursorHider()
_WATCHDOG = {"proc": None}


def _spawn_watchdog():
    """派一个隐藏的小守护进程：本进程一旦消失（包括被任务管理器强杀），
    它立刻把系统光标恢复，避免留下"没有箭头"的桌面。"""
    if _WATCHDOG["proc"] is not None:
        return
    try:
        import subprocess
        _WATCHDOG["proc"] = subprocess.Popen(
            watchdog_cmd(os.getpid()),
            creationflags=0x08000000,          # CREATE_NO_WINDOW
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        _WATCHDOG["proc"] = None


def _stop_watchdog():
    """正常退出时先收掉守护进程：否则它会在父进程消失后再无条件恢复一次系统光标，
    把用户自己改过的光标设置也覆盖掉。"""
    p = _WATCHDOG.get("proc")
    if p is None:
        return
    _WATCHDOG["proc"] = None
    try:
        p.terminate()
        p.wait(timeout=1.5)
    except Exception:
        try:
            p.kill()
        except Exception:
            pass


def watchdog(pid):
    """等父进程结束，然后恢复系统光标。"""
    h = kernel32.OpenProcess(0x00100000, False, pid)   # SYNCHRONIZE
    if h:
        kernel32.WaitForSingleObject(h, 0xFFFFFFFF)
        kernel32.CloseHandle(h)
    user32.SystemParametersInfoW(0x0057, 0, None, 0x02)
    return 0

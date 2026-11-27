# -*- coding: utf-8 -*-
"""Win32 基础设施：DLL 声明、DPI、屏幕中心、单实例、前台进程、日志、UAC。"""
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes

from .config import BASE, RUNTIME, ENTRY

# ============================ Win32 ============================
user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
user32.GetCursorPos.restype = wintypes.BOOL
user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
user32.SetCursorPos.restype = wintypes.BOOL
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetSystemMetrics.restype = ctypes.c_int
user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.CallNextHookEx.restype = ctypes.c_ssize_t
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD]
user32.SetWindowsHookExW.restype = ctypes.c_void_p
user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
user32.UnhookWindowsHookEx.restype = wintypes.BOOL
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), ctypes.c_void_p, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = ctypes.c_int
user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.GetForegroundWindow.restype = ctypes.c_void_p
user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD

kernel32.GetModuleHandleW.restype = ctypes.c_void_p
kernel32.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
kernel32.OpenProcess.restype = ctypes.c_void_p
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.QueryFullProcessImageNameW.argtypes = [ctypes.c_void_p, wintypes.DWORD,
                                                ctypes.c_wchar_p, ctypes.POINTER(wintypes.DWORD)]
kernel32.CloseHandle.argtypes = [ctypes.c_void_p]

user32.CreateCursor.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
user32.CreateCursor.restype = ctypes.c_void_p
user32.DestroyCursor.argtypes = [ctypes.c_void_p]
user32.SetSystemCursor.argtypes = [ctypes.c_void_p, wintypes.DWORD]
user32.SetSystemCursor.restype = wintypes.BOOL
user32.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]
user32.SystemParametersInfoW.restype = wintypes.BOOL
kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, wintypes.DWORD]
kernel32.WaitForSingleObject.restype = wintypes.DWORD

WH_KEYBOARD_LL, WH_MOUSE_LL = 13, 14
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x100, 0x101, 0x104, 0x105
WM_LBUTTONDOWN, WM_LBUTTONUP = 0x201, 0x202
WM_RBUTTONDOWN, WM_RBUTTONUP = 0x204, 0x205
WM_MBUTTONDOWN, WM_MBUTTONUP = 0x207, 0x208
WM_XBUTTONDOWN, WM_XBUTTONUP = 0x20B, 0x20C
WM_QUIT = 0x12
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
MONITOR_DEFAULTTONEAREST = 2
MDT_EFFECTIVE_DPI = 0
ERROR_ALREADY_EXISTS = 183


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


def _set_dpi_aware():
    """必须在任何 GetCursorPos / SetCursorPos 之前调用。

    不调用的话进程是 DPI-unaware：坐标被系统按缩放比例虚拟化，
    鼠标位移会随 125% / 150% 缩水，多屏时中心点也会算错。
    """
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)   # per-monitor v2
        return True
    except Exception:
        pass
    try:
        user32.SetProcessDPIAware()
        return True
    except Exception:
        return False


def monitor_center():
    """返回 (中心 x, 中心 y, 该屏 DPI)。取前台窗口所在屏幕 —— 游戏可能在副屏。"""
    user32.MonitorFromWindow.restype = ctypes.c_void_p
    user32.MonitorFromWindow.argtypes = [ctypes.c_void_p, wintypes.DWORD]
    user32.MonitorFromPoint.restype = ctypes.c_void_p
    user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
    user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_MONITORINFO)]
    user32.GetMonitorInfoW.restype = wintypes.BOOL

    hwnd = user32.GetForegroundWindow()
    hmon = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST) if hwnd else None
    if not hmon:
        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        hmon = user32.MonitorFromPoint(pt, MONITOR_DEFAULTTONEAREST)
    mi = _MONITORINFO()
    mi.cbSize = ctypes.sizeof(_MONITORINFO)
    if not hmon or not user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
        return (user32.GetSystemMetrics(0) // 2, user32.GetSystemMetrics(1) // 2, 96)
    cx = (mi.rcMonitor.left + mi.rcMonitor.right) // 2
    cy = (mi.rcMonitor.top + mi.rcMonitor.bottom) // 2
    dpi = 96
    try:
        dx, dy = wintypes.DWORD(0), wintypes.DWORD(0)
        if ctypes.windll.shcore.GetDpiForMonitor(ctypes.c_void_p(hmon), MDT_EFFECTIVE_DPI,
                                                ctypes.byref(dx), ctypes.byref(dy)) == 0:
            dpi = dx.value or 96
    except Exception:
        pass
    return cx, cy, dpi


_INSTANCE_HANDLE = None


def virtual_screen():
    """整个虚拟桌面 (x0, y0, w, h)：多屏、负坐标都算进来。触摸板归一化要用。"""
    try:
        x0 = user32.GetSystemMetrics(76)   # SM_XVIRTUALSCREEN
        y0 = user32.GetSystemMetrics(77)   # SM_YVIRTUALSCREEN
        w = user32.GetSystemMetrics(78)    # SM_CXVIRTUALSCREEN
        h = user32.GetSystemMetrics(79)    # SM_CYVIRTUALSCREEN
        if w > 0 and h > 0:
            return x0, y0, w, h
    except Exception:
        pass
    return 0, 0, user32.GetSystemMetrics(0) or 1920, user32.GetSystemMetrics(1) or 1080


def _acquire_single_instance():
    """同一会话只允许一个喂数据进程，否则会出现两条 bus / 两个虚拟手柄。"""
    global _INSTANCE_HANDLE
    try:
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, ctypes.c_wchar_p]
        h = kernel32.CreateMutexW(None, False, "Local\\KM2DS-km2ds-single")
        if not h:
            return True
        if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
            kernel32.CloseHandle(ctypes.c_void_p(h))
            return False
        _INSTANCE_HANDLE = h
        return True
    except Exception:
        return True


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD),
                ("flags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", wintypes.POINT), ("mouseData", wintypes.DWORD),
                ("flags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)


def foreground_process():
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ""
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return ""
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value).lower()
    finally:
        kernel32.CloseHandle(h)
    return ""

def _is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _rotate_log(path, max_bytes=1024 * 1024, keep=3):
    """日志超过 max_bytes 就滚动：.1 最新，最多保留 keep 份（.1 .2 .3）。

    返回是否真的滚动了。任何异常都吞掉——日志问题不该影响喂数据。
    """
    try:
        if not os.path.isfile(path) or os.path.getsize(path) < max_bytes:
            return False
        for i in range(keep, 0, -1):
            dst = "%s.%d" % (path, i)
            src = path if i == 1 else "%s.%d" % (path, i - 1)
            if i == keep and os.path.isfile(dst):
                os.remove(dst)
            if os.path.isfile(src):
                os.replace(src, dst)
        return True
    except Exception:
        return False


def _setup_log():
    """pythonw 无控制台，print 看不到；重定向到 runtime/km2ds.log 方便排查。"""
    try:
        path = os.path.join(RUNTIME, "km2ds.log")
        _rotate_log(path)
        logf = open(path, "a", encoding="utf-8", buffering=1)

        class _Tee:
            def __init__(self, *fs):
                self.fs = fs

            def write(self, s):
                for f in self.fs:
                    try:
                        f.write(s)
                    except Exception:
                        pass

            def flush(self):
                for f in self.fs:
                    try:
                        f.flush()
                    except Exception:
                        pass

        sys.stdout = _Tee(sys.stdout, logf)
        sys.stderr = _Tee(sys.stderr, logf)
    except Exception:
        pass


def _relaunch_as_admin():
    """用 UAC 提权重启自己；成功返回 True（本实例应退出）。

    lpParameters 只放脚本路径 + 原有参数，解释器走 lpFile —— 早先把它塞进参数里，
    提权后会把 pythonw 当成脚本执行，起不来。
    """
    try:
        if getattr(sys, "frozen", False):
            # 打包后 exe 自己就是入口：lpFile=exe，参数只放业务参数
            params = subprocess.list2cmdline(sys.argv[1:])
        else:
            params = subprocess.list2cmdline([ENTRY] + sys.argv[1:])
        ret = ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, params, BASE, 1)
        return ret > 32
    except Exception:
        return False

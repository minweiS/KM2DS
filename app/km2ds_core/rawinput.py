# -*- coding: utf-8 -*-
"""Raw Input 采集（第 3 步，实验性）。

和光标差分完全不同的一条路：不读光标位置、不动光标、不隐藏光标，
靠一个 message-only 窗口 + RIDEV_INPUTSINK 收 WM_INPUT，直接从设备取相对位移。
"""
import ctypes
import threading
import time
from ctypes import wintypes

from .win32 import user32, kernel32

WM_INPUT = 0x00FF
WM_QUIT = 0x0012
RIDEV_INPUTSINK = 0x00000100
RID_INPUT = 0x10000003
RIM_TYPEMOUSE = 0
MOUSE_MOVE_RELATIVE = 0

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_void_p, wintypes.UINT,
                             wintypes.WPARAM, wintypes.LPARAM)


class RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [("usUsagePage", wintypes.USHORT), ("usUsage", wintypes.USHORT),
                ("dwFlags", wintypes.DWORD), ("hwndTarget", ctypes.c_void_p)]


def parse_mouse_report(raw, dz=0):
    """从 GetRawInputData 拿到的字节里取 (dx, dy)；不是相对位移的鼠标报文返回 None。

    布局（本机 x64 实测：dwSize = 48 = 24 字节 header + 24 字节 RAWMOUSE）：
        RAWINPUTHEADER: dwType(4) dwSize(4) hDevice(ptr) wParam(ptr)   -> 24 字节
        RAWMOUSE:       usFlags(2) usButtonFlags(2) usButtonData(2)   -> 0..5
                        (union 的 ULONG 占 4 字节，pshpack1 下 ulRawButtons 紧跟其后，
                         但实测 lLastX 落在 body[12]，与 MSVC 默认对齐一致)
                        ulRawButtons(4) @6   lLastX(4) @12   lLastY(4) @16
                        ulExtraInformation(4) @20
    实证：注入 (+7, -3) 的相对移动后，body = 00 00 00 00 00 00 00 00 00 00 00 00 07 00 00 00
    FD FF FF FF 00 00 00 00，即 body[12:16]=7、body[16:20]=-3。改动偏移前先跑
    `--mouse-probe` 的注入自测（它会对 SendInput 注入做 drain 断言）。
    """
    if not raw or len(raw) < 8:
        return None
    dw_type = int.from_bytes(raw[0:4], "little")
    if dw_type != RIM_TYPEMOUSE:
        return None
    hdr = 24 if ctypes.sizeof(ctypes.c_void_p) == 8 else 16
    body = raw[hdr:]
    if len(body) < 20:
        return None
    us_flags = int.from_bytes(body[0:2], "little")
    if us_flags & 0x01:                 # MOUSE_MOVE_ABSOLUTE（数位板/远程桌面）：不要
        return None
    dx = int.from_bytes(body[12:16], "little", signed=True)
    dy = int.from_bytes(body[16:20], "little", signed=True)
    if dz:
        if abs(dx) <= dz:
            dx = 0
        if abs(dy) <= dz:
            dy = 0
    if dx == 0 and dy == 0:
        return None
    return dx, dy


class RawInputCapture:
    """把鼠标的相对位移累计到内存里，主循环按需取走。

    - start() 起一个带消息循环的线程，注册 Raw Input；
    - drain() 返回 (dx, dy, 事件数) 并清零；
    - dz 过滤：|dx|、|dy| 分别 ≤ dz 的分量丢弃（治"手上没动但报 1px"）。
    """

    CLASS_NAME = "Km2dsRawInput"

    def __init__(self, dz=0):
        self.lock = threading.Lock()
        self.dx = 0
        self.dy = 0
        self.count = 0
        self.dz = int(dz or 0)
        self.hwnd = None
        self.tid = 0
        self.ok = False
        self.running = False
        self.last_raw = b""
        self._thread = None
        self._wndproc = WNDPROC(self._proc)
        self._proc_ptr = ctypes.cast(self._wndproc, ctypes.c_void_p)

    # ---------- 采集 ----------
    def _proc(self, hwnd, msg, wparam, lparam):
        if msg == WM_INPUT:
            try:
                self._read_input(lparam)
            except Exception:
                pass
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _read_input(self, lparam):
        hraw = ctypes.c_void_p(lparam)
        size = wintypes.DWORD(0)
        if user32.GetRawInputData(hraw, RID_INPUT, None, ctypes.byref(size),
                                  ctypes.sizeof(RAWINPUTHEADER)) != 0 or not size.value:
            return
        buf = ctypes.create_string_buffer(size.value)
        if user32.GetRawInputData(hraw, RID_INPUT, buf, ctypes.byref(size),
                                  ctypes.sizeof(RAWINPUTHEADER)) != size.value:
            return
        raw = buf.raw
        self.last_raw = raw            # 诊断用：--mouse-probe 会打印原始字节核对偏移
        hit = parse_mouse_report(raw, self.dz)
        if not hit:
            return
        dx, dy = hit
        with self.lock:
            self.dx += dx
            self.dy += dy
            self.count += 1


    # ---------- 生命周期 ----------
    def start(self):
        """等注册真的完成（self.ok），而不是只等窗口句柄出现。"""
        if self.running:
            return self.ok
        self._thread = threading.Thread(target=self._run, daemon=True, name="rawinput")
        self._thread.start()
        for _ in range(20):
            time.sleep(0.05)
            if self.ok or not self._thread.is_alive():
                break
        return self.ok

    def _run(self):
        self.tid = kernel32.GetCurrentThreadId()
        hinst = kernel32.GetModuleHandleW(None)
        try:
            user32.RegisterClassW.restype = ctypes.c_ushort
            user32.RegisterClassW.argtypes = [ctypes.c_void_p]
            user32.CreateWindowExW.restype = ctypes.c_void_p
            user32.CreateWindowExW.argtypes = [
                wintypes.DWORD, ctypes.c_wchar_p, ctypes.c_wchar_p, wintypes.DWORD,
                ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
            user32.RegisterRawInputDevices.restype = wintypes.BOOL
            user32.RegisterRawInputDevices.argtypes = [ctypes.c_void_p, wintypes.UINT,
                                                       wintypes.UINT]
            user32.GetRawInputData.restype = wintypes.UINT
            user32.GetRawInputData.argtypes = [ctypes.c_void_p, wintypes.UINT,
                                               ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD),
                                               wintypes.UINT]
            user32.DefWindowProcW.restype = LRESULT
            user32.DefWindowProcW.argtypes = [ctypes.c_void_p, wintypes.UINT,
                                             wintypes.WPARAM, wintypes.LPARAM]
            user32.DestroyWindow.argtypes = [ctypes.c_void_p]

            wc = WNDCLASSW()
            wc.style = 0
            wc.lpfnWndProc = self._proc_ptr
            wc.hInstance = hinst
            wc.lpszClassName = self.CLASS_NAME
            if not user32.RegisterClassW(ctypes.byref(wc)):
                # 已注册（上一个实例没注销干净）不算失败
                if ctypes.get_last_error() not in (0, 1410):
                    print("[!] Raw Input 注册窗口类失败(%d)" % ctypes.get_last_error())
                    return
            HWND_MESSAGE = ctypes.c_void_p(-3)
            self.hwnd = user32.CreateWindowExW(0, self.CLASS_NAME, "km2ds-rawinput", 0,
                                               0, 0, 0, 0, HWND_MESSAGE, None, hinst, None)
            if not self.hwnd:
                print("[!] Raw Input 建窗口失败(%d)" % ctypes.get_last_error())
                return
            rid = RAWINPUTDEVICE(0x01, 0x02, RIDEV_INPUTSINK, self.hwnd)   # generic desktop/mouse
            if not user32.RegisterRawInputDevices(ctypes.byref(rid), 1, ctypes.sizeof(RAWINPUTDEVICE)):
                print("[!] RegisterRawInputDevices 失败(%d)" % ctypes.get_last_error())
                return
            self.ok = True
            self.running = True
            msg = wintypes.MSG()
            while self.running and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            self.running = False
            self.ok = False
            if self.hwnd:
                try:
                    user32.DestroyWindow(self.hwnd)
                except Exception:
                    pass
                self.hwnd = None

    def stop(self):
        self.running = False
        if self.tid:
            user32.PostThreadMessageW(self.tid, WM_QUIT, 0, 0)
        t = self._thread
        if t and t.is_alive():
            t.join(timeout=0.6)
        self._thread = None
        with self.lock:
            self.dx = self.dy = 0
            self.count = 0

    def drain(self):
        with self.lock:
            out = (self.dx, self.dy, self.count)
            self.dx = self.dy = 0
            self.count = 0
        return out

    def set_dz(self, dz):
        self.dz = max(0, int(dz or 0))


class RAWINPUTHEADER(ctypes.Structure):
    _fields_ = [("dwType", wintypes.DWORD), ("dwSize", wintypes.DWORD),
                ("hDevice", ctypes.c_void_p), ("wParam", wintypes.WPARAM)]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", ctypes.c_void_p),
                ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                ("hInstance", ctypes.c_void_p), ("hIcon", ctypes.c_void_p),
                ("hCursor", ctypes.c_void_p), ("hbrBackground", ctypes.c_void_p),
                ("lpszMenuName", ctypes.c_wchar_p), ("lpszClassName", ctypes.c_wchar_p)]

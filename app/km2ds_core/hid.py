# -*- coding: utf-8 -*-
"""真实 DualSense：HID 接口枚举、独占、回读报文。

虚拟手柄靠"父设备 InstanceId 里的 USB 序列号"排除（见 _real_hid_paths 的四象限）。
"""
import ctypes
import json
import threading
import time
from ctypes import wintypes

from .win32 import kernel32

# ============================ 真实 DualSense 设备独占 ============================
# Pause 切到真实手柄时释放独占，切回虚拟手柄时独占真实手柄，逼串流客户端读不到真实手柄。
# 关键点：枚举必须把「虚拟手柄」排除（靠父设备 InstanceId 里的 USB 序列号区分），
# 否则会把自己正在喂的设备一起锁死 —— Veyra / 游戏随后打不开它，键鼠就"没反应"。


class _SP_DEVINFO_DATA(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_ulong), ("ClassGuid", ctypes.c_ubyte * 16),
                ("DevInst", ctypes.c_ulong), ("Reserved", ctypes.c_void_p)]


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort),
                ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_ubyte * 8)]


class _DID(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_ulong), ("InterfaceClassGuid", _GUID),
                ("Flags", ctypes.c_ulong), ("Reserved", ctypes.c_void_p)]


_HID_GUID = (0x4D1E55B2, 0xF16F, 0x11CF, (0x88, 0xCB, 0x00, 0x11, 0x11, 0x00, 0x00, 0x30))
_DS_PIDS = ("pid_0ce6", "pid_0df2")     # DualSense / DualSense Edge
_DIGCF_PRESENT = 0x02
_DIGCF_DEVICEINTERFACE = 0x10


def _virtual_serials():
    """当前 VIIPER 里所有设备（可能不止一个）的 serial_number 集合。"""
    from .server_api import api          # 延迟导入：viiper 模块级依赖本模块的独占函数
    out = set()
    try:
        for bus in json.loads(api("bus/list")).get("buses", []):
            for dev in json.loads(api("bus/%d/list" % int(bus))).get("devices", []):
                sn = ((dev.get("deviceSpecific") or {}).get("serial_number") or "").strip()
                if sn:
                    out.add(sn.lower())
    except Exception:
        pass
    return out


# 真实手柄独占句柄（全局，用于释放）
_DS_HOLD_HANDLES = []
_HOLD_LOCK = threading.Lock()


_CFGMGR = ctypes.WinDLL("CfgMgr32", use_last_error=True)
_CFGMGR.CM_Get_Parent.argtypes = [ctypes.POINTER(ctypes.c_ulong), ctypes.c_ulong, ctypes.c_ulong]
_CFGMGR.CM_Get_Device_IDW.argtypes = [ctypes.c_ulong, ctypes.c_wchar_p, ctypes.c_ulong, ctypes.c_ulong]


def _devinst_id(devinst):
    buf = ctypes.create_unicode_buffer(512)
    if _CFGMGR.CM_Get_Device_IDW(devinst, buf, 512, 0) != 0:
        return ""
    return buf.value


def _parent_devinst(devinst):
    parent = ctypes.c_ulong(0)
    if _CFGMGR.CM_Get_Parent(ctypes.byref(parent), devinst, 0) != 0 or not parent.value:
        return 0
    return parent.value


def _is_usb_root_id(devid):
    """`USB\\VID_054C&PID_0CE6\\<序列号>` 这种形态：真正的 USB 设备节点，带序列号。

    注意要排除 `...&MI_03\\3&3325A880&0&0003` 这种接口节点——它同样以 `usb\\vid_` 开头，
    但那是 PnP 生成的实例路径，不带序列号。
    """
    low = devid.lower()
    return (low.startswith("usb\\vid_") and "&pid_" in low
            and "&mi_" not in low and low.count("\\") >= 2)


def _norm_serial(s):
    """序列号统一成"去空白 + 小写"。

    VIIPER `add` 返回的是小写（`e55701gtd1190a500`），而设备节点/父链里取到的是大写；
    直接比较会"明明是同一只却匹配不上"——之前 `hid_read_report` 就是这样，传大写序列号
    永远返回 None，`wait_hid_ready` 的真读分支从没生效过。所有比较都必须过这一层。
    """
    return str(s or "").strip().lower()


def _serial_ok(dev_serial, want):
    """serial 过滤的唯一入口：两边都归一化后再比，传大写/带空白也能命中。"""
    return _norm_serial(dev_serial) == _norm_serial(want)


def _usb_root(devinst, hops=6):
    """沿父链向上找 USB 复合设备节点，返回 (序列号, 节点 ID, 节点 devinst, 是否有 USB 祖先)。

    为什么要爬链：HID 接口的直接父设备是 `USB\\VID_054C&PID_0CE6&MI_03\\3&3325A880&0&0003`
    这种由 PnP 生成的 id，里面**不含**序列号，只有再往上到复合设备那层才带。
    节点 ID 就是 `USB\\VID_054C&PID_0CE6\\<序列号>` 这种形态，可以直接喂给 pnputil。

    蓝牙接入的手柄没有 USB 祖先（挂在 BTHENUM 下），这时 has_usb=False、node_id=""。
    两种情况必须分开：虚拟手柄一定在 USB 下，所以"无 USB 祖先"能证明它是真手柄。
    """
    cur = devinst
    has_usb = False
    for _ in range(hops):
        cur = _parent_devinst(cur)
        if not cur:
            return "", "", 0, has_usb
        devid = _devinst_id(cur)
        if not devid:
            continue
        low = devid.lower()
        if low.startswith("usb\\vid_"):
            has_usb = True
            if _is_usb_root_id(devid):
                return devid.rsplit("\\", 1)[-1], devid, cur, True
            # USB 下的接口节点（...&MI_03\3&...）：继续往上爬到复合设备才有序列号
    return "", "", 0, has_usb


def _usb_info(devinst, hops=6):
    """兼容旧调用：(序列号, 是否有 USB 祖先)。"""
    sn, _node_id, _node, has_usb = _usb_root(devinst, hops)
    return sn, has_usb


def _usb_serial_of(devinst, hops=6):
    """兼容旧调用：只要序列号。"""
    return _usb_info(devinst, hops)[0]


def _hid_nodes():
    """枚举 DualSense 系 HID 接口 → [{"path","serial","has_usb","devinst","node_id"}]。

    node_id 是该接口所属 **USB 复合设备** 的实例 ID（`USB\\VID_054C&PID_0CE6\\<序列号>`），
    蓝牙接入时为 ""。switch.py 只认这一条来源，不做 VID/PID 批量枚举。
    """
    setupapi = ctypes.WinDLL("setupapi", use_last_error=True)
    setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
    setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_void_p,
                                              ctypes.c_ulong]
    setupapi.SetupDiEnumDeviceInterfaces.restype = ctypes.c_bool
    setupapi.SetupDiEnumDeviceInterfaces.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                                     ctypes.c_ulong, ctypes.c_void_p]
    setupapi.SetupDiGetDeviceInterfaceDetailW.restype = ctypes.c_bool
    setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                                          ctypes.c_void_p, ctypes.c_ulong,
                                                          ctypes.POINTER(ctypes.c_ulong),
                                                          ctypes.c_void_p]
    setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
    setupapi.SetupDiGetDeviceRegistryPropertyW.restype = ctypes.c_bool
    setupapi.SetupDiGetDeviceRegistryPropertyW.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p,
        ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong)]
    SPDRP_HARDWAREID = 0x0D

    guid = _GUID(_HID_GUID[0], _HID_GUID[1], _HID_GUID[2], (ctypes.c_ubyte * 8)(*_HID_GUID[3]))
    h = setupapi.SetupDiGetClassDevsW(ctypes.byref(guid), None, None,
                                      _DIGCF_PRESENT | _DIGCF_DEVICEINTERFACE)
    if not h:
        return []
    out, idx = [], 0
    try:
        while True:
            did = _DID()
            did.cbSize = ctypes.sizeof(_DID)
            if not setupapi.SetupDiEnumDeviceInterfaces(h, None, ctypes.byref(guid), idx,
                                                        ctypes.byref(did)):
                break
            idx += 1
            need = ctypes.c_ulong(0)
            setupapi.SetupDiGetDeviceInterfaceDetailW(h, ctypes.byref(did), None, 0,
                                                      ctypes.byref(need), None)
            if not need.value:
                continue
            buf = ctypes.create_string_buffer(need.value)
            ctypes.cast(buf, ctypes.POINTER(ctypes.c_ulong))[0] = (
                8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6)
            info = _SP_DEVINFO_DATA()
            info.cbSize = ctypes.sizeof(_SP_DEVINFO_DATA)
            if not setupapi.SetupDiGetDeviceInterfaceDetailW(h, ctypes.byref(did), buf, need.value,
                                                             None, ctypes.byref(info)):
                continue
            path = ctypes.wstring_at(ctypes.addressof(buf) + 4)
            low = path.lower()
            # 蓝牙接入的真实手柄在设备路径里没有 vid_054c，只能看硬件 ID（HID\VID_054C&PID_0CE6…）
            hw = ""
            hbuf = ctypes.create_unicode_buffer(2048)
            if setupapi.SetupDiGetDeviceRegistryPropertyW(h, ctypes.byref(info), SPDRP_HARDWAREID,
                                                          None, ctypes.cast(hbuf, ctypes.c_void_p),
                                                          ctypes.sizeof(hbuf), None):
                hw = hbuf.value.replace("\x00", " ").lower()
            look = hw or low
            if "vid_054c" in look and any(p in look for p in _DS_PIDS):
                sn, node_id, node, has_usb = _usb_root(info.DevInst)
                out.append({"path": path, "serial": sn, "has_usb": has_usb,
                            "devinst": node, "node_id": node_id})
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(h)
    return out


def _hid_interfaces():
    """兼容旧调用：[(path, 所属 USB 设备的序列号, 是否有 USB 祖先)]。"""
    return [(n["path"], n["serial"], n["has_usb"]) for n in _hid_nodes()]


def _real_hid_paths(virtual_serials):
    """只保留真实手柄的 HID 接口；虚拟手柄按"所属 USB 设备序列号"精确排除。

    判定规则（虚拟手柄一定挂在 USB 下，这是硬前提）：
    - 序列号对上虚拟设备  → 排除；
    - 有序列号、对不上      → 真实，锁；
    - **没有 USB 祖先**      → 只可能是蓝牙接入的真手柄，锁；
    - 有 USB 祖先但没有序列号 → 无法证明真假，fail-closed 不锁（锁错虚拟设备代价太大）。
    """
    serials = virtual_serials or set()
    if isinstance(serials, str):
        serials = {serials.strip().lower()} if serials.strip() else set()
    real, skipped, unknown = [], 0, 0
    for path, dev_serial, has_usb in _hid_interfaces():
        got = (dev_serial or "").strip().lower()
        if got:
            if got in serials:
                skipped += 1
                continue
            real.append(path)
            continue
        if has_usb:
            unknown += 1
            continue
        real.append(path)          # 蓝牙真手柄：没有 USB 祖先，虚拟设备不可能是它
    return real, skipped, unknown



def set_real_ds_hold(hold):
    """独占/释放真实 DualSense 的 HID 接口（不触发 PnP，不干扰 VIIPER）。

    拿不到虚拟序列号时直接放弃独占：宁可真实手柄继续可读，也绝不能误锁虚拟设备。
    """
    global _DS_HOLD_HANDLES
    kernel32_ = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32_.CreateFileW.restype = ctypes.c_void_p
    kernel32_.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_ulong, ctypes.c_ulong,
                                      ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong,
                                      ctypes.c_void_p]
    kernel32_.CloseHandle.argtypes = [ctypes.c_void_p]
    INVALID = ctypes.c_void_p(-1).value
    GENERIC_READ, OPEN_EXISTING = 0x80000000, 3

    with _HOLD_LOCK:
        for hd in _DS_HOLD_HANDLES:
            try:
                kernel32_.CloseHandle(ctypes.c_void_p(hd))
            except Exception:
                pass
        _DS_HOLD_HANDLES = []
        if not hold:
            return True, "已释放真实手柄独占"

        serials = _virtual_serials()
        if not serials:
            return False, "拿不到虚拟手柄序列号，放弃独占（避免把虚拟手柄一起锁死）"
        paths, skipped, unknown = _real_hid_paths(serials)
        if not paths:
            # 这一支只表示"枚举里没有真手柄"；打不开是下面 got==0 那一支
            extra = ("（另有 %d 个接口有 USB 祖先但取不到序列号，按安全策略跳过）" % unknown) if unknown else ""
            return False, "没找到可独占的真实手柄（枚举里只有虚拟手柄或没接手柄）" + extra
        got = 0
        for p in paths:
            hd = kernel32_.CreateFileW(p, GENERIC_READ, 0, None, OPEN_EXISTING, 0, None)
            if hd and hd != INVALID:
                _DS_HOLD_HANDLES.append(hd)
                got += 1
        if got:
            return True, ("已独占真实手柄 %d/%d 个 HID 接口（跳过虚拟手柄 %d 个、无法识别 %d 个）"
                          % (got, len(paths), skipped, unknown))
        return False, "独占失败：找到 %d 个真实接口但都打不开（Veyra / 串流客户端已占用）" % len(paths)


def hid_read_report(timeout=4.0, serial=""):
    """枚举虚拟手柄的 HID 接口并读一份输入报文。

    serial 给定时按"所属 USB 设备序列号"精确锁定，不会读到真手柄那份。
    """
    DWORD, WORD = wintypes.DWORD, wintypes.WORD
    DIGCF_PRESENT, DIGCF_DEVICEINTERFACE = 0x02, 0x10
    GENERIC_READ, FILE_SHARE_READ, FILE_SHARE_WRITE, OPEN_EXISTING = 0x80000000, 1, 2, 3
    INVALID_HANDLE = ctypes.c_void_p(-1).value

    setupapi = ctypes.WinDLL("setupapi", use_last_error=True)

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", DWORD), ("Data2", WORD), ("Data3", WORD),
                    ("Data4", ctypes.c_ubyte * 8)]

    class DID(ctypes.Structure):
        _fields_ = [("cbSize", DWORD), ("InterfaceClassGuid", GUID),
                    ("Flags", DWORD), ("Reserved", ctypes.c_void_p)]

    guid = GUID(0x4D1E55B2, 0xF16F, 0x11CF,
                (ctypes.c_ubyte * 8)(0x88, 0xCB, 0, 0x11, 0x11, 0, 0, 0x30))
    setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
    setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(GUID), ctypes.c_void_p,
                                             ctypes.c_void_p, DWORD]
    setupapi.SetupDiEnumDeviceInterfaces.restype = wintypes.BOOL
    setupapi.SetupDiEnumDeviceInterfaces.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                                     ctypes.POINTER(GUID), DWORD,
                                                     ctypes.POINTER(DID)]
    setupapi.SetupDiGetDeviceInterfaceDetailW.restype = wintypes.BOOL
    setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [ctypes.c_void_p, ctypes.POINTER(DID),
                                                          ctypes.c_void_p, DWORD,
                                                          ctypes.POINTER(DWORD), ctypes.c_void_p]
    setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]

    class SP_DEVINFO(ctypes.Structure):
        _fields_ = [("cbSize", DWORD), ("ClassGuid", GUID), ("DevInst", DWORD),
                    ("Reserved", ctypes.c_void_p)]

    h = setupapi.SetupDiGetClassDevsW(ctypes.byref(guid), None, None,
                                      DIGCF_PRESENT | DIGCF_DEVICEINTERFACE)
    if not h or h == INVALID_HANDLE:
        return None

    kernel32.CreateFileW.restype = ctypes.c_void_p
    kernel32.CreateFileW.argtypes = [ctypes.c_wchar_p, wintypes.DWORD, wintypes.DWORD,
                                     ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
    kernel32.ReadFile.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD,
                                  ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]

    paths, i = [], 0
    while True:
        did = DID()
        did.cbSize = ctypes.sizeof(DID)
        if not setupapi.SetupDiEnumDeviceInterfaces(h, None, ctypes.byref(guid), i, ctypes.byref(did)):
            break
        need = DWORD(0)
        setupapi.SetupDiGetDeviceInterfaceDetailW(h, ctypes.byref(did), None, 0,
                                                  ctypes.byref(need), None)
        buf = ctypes.create_string_buffer(need.value)
        ctypes.cast(buf, ctypes.POINTER(DWORD))[0] = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
        info = SP_DEVINFO()
        info.cbSize = ctypes.sizeof(SP_DEVINFO)
        if setupapi.SetupDiGetDeviceInterfaceDetailW(h, ctypes.byref(did), buf, need.value, None,
                                                     ctypes.byref(info)):
            p = ctypes.wstring_at(ctypes.addressof(buf) + 4)
            low = p.lower()
            if "vid_054c" in low and any(x in low for x in _DS_PIDS):
                if serial:
                    # 两边都要归一化：调用方可能传大写（自检 / 启动校准 / 外部脚本），
                    # 设备节点里取到的也是大写，而 VIIPER add 返回小写。
                    if _serial_ok(_usb_serial_of(info.DevInst), serial):
                        paths.append(p)
                else:
                    paths.append(p)
        i += 1
    setupapi.SetupDiDestroyDeviceInfoList(ctypes.c_void_p(h))

    result = {}
    for p in paths:
        handle = kernel32.CreateFileW(p, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, None,
                                      OPEN_EXISTING, 0, None)
        if not handle or handle == INVALID_HANDLE:
            continue

        def _read(hd=handle):
            data = ctypes.create_string_buffer(128)
            n = DWORD(0)
            if kernel32.ReadFile(ctypes.c_void_p(hd), data, 128, ctypes.byref(n), None):
                result["buf"] = data.raw[:n.value]

        th = threading.Thread(target=_read, daemon=True)
        th.start()
        th.join(timeout)
        kernel32.CloseHandle(ctypes.c_void_p(handle))
        if "buf" in result:
            return result["buf"]
    return None

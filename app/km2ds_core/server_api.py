# -*- coding: utf-8 -*-
"""VIIPER 管理 API、bus 记账、设备会话与独占调度。"""
import json
import socket
import subprocess
import threading
import time

from .config import BUS_PATH
from .win32 import _is_admin
from .hid import set_real_ds_hold

API_HOST, API_PORT = "127.0.0.1", 3242

# 打包版没有控制台：任何 subprocess 都要带这个，否则会闪一个黑窗口（与 switch.py 一致）
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)

# ============================ VIIPER 管理 API ============================

def api(cmd, timeout=5.0):
    """一条命令一个连接，命令以 \\0 结尾（管理 API 不支持同连接连发）。"""
    s = socket.create_connection((API_HOST, API_PORT), timeout=timeout)
    try:
        s.sendall(cmd.encode() + b"\0")
        buf = b""
        s.settimeout(timeout)
        while b"\0" not in buf:
            chunk = s.recv(65536)
            if not chunk:
                break
            buf += chunk
    finally:
        s.close()
    return buf.replace(b"\0", b"").decode(errors="replace").strip()

def _ping(timeout=1.5):
    try:
        return "VIIPER" in api("ping", timeout=timeout)
    except OSError:
        return False


def ensure_server():
    if _ping():
        return True
    print("[!] VIIPER 服务没在跑，尝试用计划任务拉起...")
    try:
        r = subprocess.run(["schtasks", "/run", "/tn", "VIIPER Server"],
                           capture_output=True, timeout=15, text=True,
                           creationflags=_NO_WINDOW)
    except Exception as e:
        print("[!] 调用 schtasks 失败(%s)" % e)
        print("[!] 请以管理员身份运行 KM2DS.bat 选 [5] 重启服务")
        return False
    if r.returncode != 0:
        detail = ((r.stdout or "") + (r.stderr or "")).strip() or "未知原因"
        print("[!] schtasks /run 失败(%d)：%s" % (r.returncode, detail))
        print("[!] %s。可用管理员运行 KM2DS.bat 选 [5]，或直接启动 bin\\viiper.exe server"
              % ("需要管理员权限" if not _is_admin() else "检查计划任务 VIIPER Server"))
        return False
    for _ in range(15):
        time.sleep(1)
        if _ping():
            return True
    print("[!] 服务 15 秒内没就绪，检查计划任务 VIIPER Server 或 bin\\viiper.exe 是否被拦截")
    return False

# ============================ 设备会话 ============================

def _load_buses():
    try:
        with open(BUS_PATH, "r", encoding="utf-8") as f:
            v = json.load(f)
        return [int(x) for x in v if str(x).lstrip("-").isdigit()]
    except Exception:
        return []


def _save_buses(ids):
    try:
        with open(BUS_PATH, "w", encoding="utf-8") as f:
            json.dump(sorted(set(int(i) for i in ids)), f)
    except Exception:
        pass


def _record_bus(bus_id):
    ids = _load_buses()
    if bus_id not in ids:
        ids.append(int(bus_id))
        _save_buses(ids)


def _forget_bus(bus_id):
    _save_buses([i for i in _load_buses() if int(i) != int(bus_id)])


class PadSession:
    """一条设备流。断线先试原设备重连，不行就重建 bus + device。

    VIIPER 在设备流断开后会把设备回收（所以每次启动都拿到 bus=1），
    光重连 socket 没用，必须能重建。
    """

    def __init__(self, device_type="dualsense"):
        self.sock = None
        self.bus_id = None
        self.dev_id = None
        self.serial = ""
        self.device_type = device_type
        self._stop = False
        self._dead = False

    def _create_device(self, attempts=2):
        """建 bus + device。刚删过 bus 又马上 create 时，VIIPER 偶发返回
        `bus N not found`（内部状态还没落定），重建一次即可，别把启动直接判死。"""
        last = ""
        for i in range(max(1, attempts)):
            bus = api("bus/create")
            try:
                self.bus_id = json.loads(bus)["busId"]
            except Exception:
                raise RuntimeError("bus/create 失败: %s" % bus)
            _record_bus(self.bus_id)
            add = api('bus/%d/add {"type":"%s"}' % (self.bus_id, self.device_type))
            try:
                info = json.loads(add)
                self.dev_id = info["devId"]
                self.serial = ((info.get("deviceSpecific") or {}).get("serial_number") or "").strip()
                return
            except Exception:
                last = add
                try:
                    api("bus/remove %d" % self.bus_id)
                except Exception:
                    pass
                _forget_bus(self.bus_id)
                self.bus_id = self.dev_id = None
                time.sleep(0.3)
        raise RuntimeError("设备创建失败: %s" % last)

    def _open_stream(self):
        s = socket.create_connection((API_HOST, API_PORT), timeout=5)
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        s.sendall(("bus/%d/%s\0" % (self.bus_id, self.dev_id)).encode())
        self._dead = False
        self.sock = s
        threading.Thread(target=self._drain, args=(s,), daemon=True).start()

    def _drain(self, sock):
        """持续读走反馈报文（震动/LED），不读会堵住 TCP 收缓冲。

        瞬时错误不退出（退出了没人重启，久了会把接收窗口堵死）：
        只有 _stop、socket 已被换掉、或对端真的关了才结束。
        """
        while not self._stop:
            if sock is not self.sock:
                return
            try:
                if not sock.recv(4096):
                    if sock is self.sock:
                        self._dead = True      # 对端关闭：sendall 可能还会"成功"几帧，必须标记
                    return
            except OSError:
                if self._stop or sock is not self.sock:
                    return
                time.sleep(0.05)

    def open(self):
        if not ensure_server():
            raise RuntimeError("VIIPER 服务起不来，先运行 KM2DS.bat 选 [5] 重启服务")
        self._purge_empty_buses()
        self._create_device()
        self._open_stream()     # 设备创建后 5 秒内必须连上，否则被回收
        return self

    @staticmethod
    def _purge_empty_buses():
        """只清理**本进程以前建过、现在已空**的 bus。

        VIIPER 是共享服务，别的客户端（或刚 bus/create 还没 add 的进程）的空 bus
        不能碰 —— 所以这里只认 runtime/km2ds_buses.json 里自己记过账的编号。
        """
        for b in _load_buses():
            try:
                devs = json.loads(api("bus/%d/list" % int(b), timeout=2)).get("devices") or []
                if not devs:
                    api("bus/remove %d" % int(b), timeout=2)
                    _forget_bus(b)
                # 还有设备：可能上次异常退出留下的，留着编号，等它空了再清
            except Exception:
                # API 瞬时不可达（服务刚重启等）：保留记账，下次再清，别把自己的账删了
                pass

    def send(self, payload):
        for _ in range(2):
            if self._dead or self.sock is None:
                # 对端已经 EOF：sendall 可能还能"成功"几帧，这段报文进黑洞，直接重连
                if not self._reconnect():
                    break
                continue
            try:
                self.sock.sendall(payload)
                return
            except OSError:
                pass
            if not self._reconnect():
                break
        raise OSError("连接断开且重连失败")

    def _device_alive(self):
        """设备是否还在 VIIPER 里。

        为什么必须查：设备被回收后，VIIPER 仍然接受 `bus/1/1` 这样的流握手，
        光看 socket 连上了会误判"重连成功"，实际上虚拟手柄已经不存在了。
        """
        try:
            data = json.loads(api("bus/%d/list" % int(self.bus_id), timeout=2))
            return str(self.dev_id) in [str(d.get("devId")) for d in data.get("devices", [])]
        except Exception:
            return False

    def _reconnect(self):
        old, self.sock = self.sock, None
        try:
            if old:
                old.close()
        except Exception:
            pass
        # 1) 服务没重启、设备还在：直接重连同一条流（连上后还要确认设备真在）
        if self.bus_id is not None and self.dev_id is not None:
            try:
                self._open_stream()
                if self._device_alive():
                    print("[i] 设备流已重连 bus=%s dev=%s" % (self.bus_id, self.dev_id))
                    return True
                print("[!] 设备已被回收（流握手被接受但 bus 里没这个设备），准备重建")
                try:
                    self.sock.close()
                except Exception:
                    pass
                self.sock = None
            except Exception as e:
                print("[!] 原设备重连失败：%s" % e)
        # 2) 设备已被回收 / 服务刚重启：先确保服务在，再重建 bus + device
        if not ensure_server():
            print("[!] 重建失败：VIIPER 服务没起来")
            return False
        try:
            self._create_device()
            self._open_stream()
            print("[i] 虚拟手柄已重建 bus=%s dev=%s" % (self.bus_id, self.dev_id))
            return True
        except Exception as e:
            print("[!] 重建设备失败：%s" % e)
            return False

    def close(self):
        self._stop = True
        try:
            if self.sock:
                self.sock.close()
        except Exception:
            pass
        try:
            if self.bus_id is not None and self.dev_id is not None:
                api("bus/%s/remove %s" % (self.bus_id, self.dev_id), timeout=2)
            if self.bus_id is not None:
                api("bus/remove %s" % self.bus_id, timeout=2)
        except Exception:
            pass
        if self.bus_id is not None:
            _forget_bus(self.bus_id)

# 独占/释放串行化：启动时的"独占"和用户按 Pause 的"释放"抢顺序，会留下
# "说好在真实手柄模式、实际握着独占句柄"的状态。锁 + 持有后再核对目标模式。
_HOLD_APPLY_LOCK = threading.Lock()


def apply_ds_hold(cap, use_ds):
    """按目标模式独占/释放真实手柄；枚举期间模式又变了就以最新状态为准立即回滚。

    返回 (ok, msg)。调用方只负责打印。
    """
    with _HOLD_APPLY_LOCK:
        ok, msg = set_real_ds_hold(not use_ds)
        with cap.lock:
            current = cap.use_ds
        if ok and current != use_ds:
            set_real_ds_hold(not current)
            return True, ("独占状态已被后续切换覆盖，已按当前模式重新同步（%s）"
                          % ("真实手柄" if current else "虚拟手柄"))
        return ok, msg


def apply_ds_hold_retry(cap, use_ds, tries=1, delay=1.5):
    """apply_ds_hold 的重试包装：启动瞬间 API 抖动会让 _virtual_serials() 返回空，
    一次失败就永久放弃的话，用户得按两次 Pause 才能恢复独占。

    返回 (ok, msg, attempts)。用户中途又切了模式（cap.use_ds 变了）就不再重试。
    """
    msg, attempts = "", 0
    for i in range(max(1, tries)):
        attempts = i + 1
        ok, msg = apply_ds_hold(cap, use_ds)
        if ok:
            return True, msg, attempts
        with cap.lock:
            stale = cap.use_ds != use_ds
        if stale or i == tries - 1:
            return False, msg, attempts
        time.sleep(delay)
    return False, msg, attempts

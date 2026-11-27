# -*- coding: utf-8 -*-
"""Pause 真切换：让虚拟手柄"消失 / 出现"，逼串流客户端换手柄。

为什么不再用"独占真实手柄"：SDL 对每只在线 DualSense 都持有读写句柄，
CreateFile(share=0) 抢不过来；而 Veyra / Remote Play 只在**当前手柄消失**
时才重新选设备。所以唯一可靠的语义是把设备真的下线再上线：

    Pause → 真实手柄：清空按住的键 → session.close()（走 bus/N/remove，瞬间生效）
    Pause → 键鼠：重建虚拟手柄 → 等 HID 可读 → 物理手柄 pnputil 禁用/启用

设备定位（复用 hid.py 的父链爬取，不做 VID/PID 批量枚举、不硬编码实例 ID）：
    - 虚拟手柄：序列号在 `_virtual_serials()` 集合里 → 排除；
    - 物理手柄：序列号非空、不在集合里，节点 ID = `USB\\VID_054C&PID_0CE6\\<序列号>`；
    - 蓝牙接入（无 USB 祖先）或取不到序列号 → 不操作，只给明确提示。
"""
import json
import os
import subprocess
import threading
import time

from .config import PAD_DISABLE_PATH
from . import hid
from .win32 import _is_admin

# 全路径：本机 PATH 里常常没有 pnputil，别靠 shell 解析
PNPUTIL = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "pnputil.exe")
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
_OK_CODES = (0, 3010)              # 3010 = 需要重启才完全生效，不当失败处理

# 禁用→启用之间等多久：太短串流端还没察觉到"手柄消失"，太长又白等
REPLUG_WAIT_S = 1.5
HID_READY_TIMEOUT_S = 6.0          # 实测虚拟手柄 0.2~5.4 秒出现，留一点余量

# 只用于**校验**已经爬出来的节点形态（枚举来源是 HID 接口的父链，不做批量扫描）
_PAD_NODE_PREFIXES = ("usb\\vid_054c&pid_0ce6\\", "usb\\vid_054c&pid_0df2\\")
SERIAL_NODE_HINT = r"USB\VID_054C&PID_0CE6\<序列号>"


def _ok(rc):
    return rc in _OK_CODES


def _first_line(text, limit=160):
    line = (text or "").strip().splitlines()
    s = line[0].strip() if line else ""
    return s[:limit]


def _decode_console(raw):
    """pnputil 按控制台代码页输出（中文系统是 GBK），不能硬按 utf-8 解。"""
    for enc in ("utf-8", "gbk", "cp936"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", "replace")


def _run_pnputil(args, timeout=20):
    """跑一条 pnputil 命令，返回 (退出码, 输出)。不抛异常，失败交给调用方判断。"""
    exe = PNPUTIL if os.path.exists(PNPUTIL) else "pnputil"
    try:
        r = subprocess.run([exe] + [str(a) for a in args], capture_output=True,
                           timeout=timeout, creationflags=_NO_WINDOW)
    except Exception as e:
        return -1, str(e)
    raw = (r.stdout or b"") + (r.stderr or b"")
    return r.returncode, _decode_console(raw).strip()


def is_pad_node(devid):
    """`USB\\VID_054C&PID_0CE6\\<实例段>` 形态（也认 Edge 的 PID_0DF2）。

    复合设备节点只有两段反斜杠；接口节点是 `USB\\VID_054C&PID_0CE6&MI_03\\3&...`
    （中间段带 `&MI_`），会被前缀挡掉。
    最后一段不一定是手柄真实序列号：手柄不报序列号时 Windows 会合成
    `5&2CF64626&0&3` 这种实例段（本机实测就是它），所以这里**不能**排除 "&"。
    """
    low = (devid or "").strip().lower()
    if not any(low.startswith(p) for p in _PAD_NODE_PREFIXES):
        return False
    parts = low.split("\\")
    if len(parts) != 3:                 # USB\VID_xxx&PID_xxx\<实例段>，多一段就是别的节点
        return False
    return bool(parts[-1])


# ============================ 物理手柄节点 ============================

def physical_pads(virtual_serials=None, nodes=None):
    """枚举可下线的物理手柄 USB 节点，返回 (pads, notes)。

    pads  = [{"serial", "node_id", "devinst"}]，可直接交给 pnputil；
    notes = 不能操作的原因（蓝牙 / 取不到序列号 / 节点形态不认识），供日志原样打印。
    """
    nodes = hid._hid_nodes() if nodes is None else nodes
    if virtual_serials is None:
        virtual_serials = hid._virtual_serials()
    if isinstance(virtual_serials, str):
        virt = {hid._norm_serial(virtual_serials)} - {""}
    else:
        virt = {hid._norm_serial(s) for s in (virtual_serials or [])} - {""}

    # fail-closed：拿不到虚拟序列号（API 查询失败被吞 / 还没有虚拟设备）时，
    # 枚举里每一只 DualSense 都可能就是"我们自己"，绝不能拿去禁用。
    if not virt:
        return [], ["拿不到虚拟手柄序列号（API 查询失败或还没有虚拟设备），跳过下线"]

    pads, seen, notes = [], set(), []

    def _note(msg):
        if msg not in notes:
            notes.append(msg)

    for n in nodes:
        sn = str(n.get("serial") or "").strip()
        node = str(n.get("node_id") or "").strip()
        if not node:
            if not n.get("has_usb"):
                _note("检测到蓝牙接入的物理手柄：没有 USB 节点，无法用 pnputil 下线")
            else:
                _note("物理手柄有 USB 祖先但取不到序列号，无法定位节点，按安全策略不操作")
            continue
        if not is_pad_node(node):
            _note("USB 节点形态不认识（%s），不操作" % node)
            continue
        if not sn:
            _note("USB 节点 %s 取不到序列号，不操作" % node)
            continue
        if hid._norm_serial(sn) in virt:
            continue                      # 虚拟手柄：绝不碰
        key = node.lower()
        if key in seen:
            continue                      # 同一只手柄的多个 HID 接口 → 只下线一次
        seen.add(key)
        pads.append({"serial": sn, "node_id": node, "devinst": n.get("devinst")})

    if not pads and not notes:
        notes.append("没找到物理手柄的 USB 节点（没接手柄，或枚举里只有虚拟手柄）")
    return pads, notes


# ============================ 下线 / 上线 ============================

def _load_stash(path=PAD_DISABLE_PATH):
    try:
        with open(path, "r", encoding="utf-8") as f:
            v = json.load(f)
        return [str(x) for x in (v.get("nodes") or [])]
    except Exception:
        return []


def _write_stash(nodes, path=PAD_DISABLE_PATH):
    """下线**之前**写盘：进程被强杀也能在下次启动时把设备恢复回来。"""
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"nodes": list(nodes), "ts": time.time()}, f, ensure_ascii=False)
        os.replace(tmp, path)
    except Exception:
        pass


def _clear_stash(path=PAD_DISABLE_PATH):
    try:
        os.remove(path)
    except Exception:
        pass


def enable_leftovers(runner=_run_pnputil, log=print, path=PAD_DISABLE_PATH):
    """上次异常退出留下的禁用节点：先启用（只在形态校验通过时动手）。返回启用个数。"""
    ids = _load_stash(path)
    if not ids:
        return 0
    good = [i for i in ids if is_pad_node(i)]
    if len(good) != len(ids):
        log("[!] 待恢复列表里有 %d 个节点形态不认识，已跳过" % (len(ids) - len(good)))
    done, left = 0, []
    for node in good:
        rc, out = runner(["/enable-device", node])
        if _ok(rc):
            done += 1
        else:
            left.append(node)
            log("[!] 启用上次遗留的节点 %s 失败（%s）：%s" % (node, rc, _first_line(out)))
    if good:
        log("[i] 上次退出时有 %d 个物理手柄没恢复，已启用 %d 个" % (len(good), done))
    if left:
        _write_stash(left, path)          # 还有没恢复的，保留记录下次再试
    else:
        _clear_stash(path)
    return done


def replug(pads, wait_s=REPLUG_WAIT_S, runner=_run_pnputil, log=print, sleep=time.sleep,
           stash=_write_stash, unstash=_clear_stash):
    """物理手柄整体下线 → 等 wait_s → 整体上线，返回 (ok, msg)。

    必须整体一起下/一起上：只下线其中一只时，串流端可能立刻换到另一只真手柄。
    try/finally 保证**一定**执行上线 —— 这个函数抛异常也不能把手柄留在禁用状态。
    """
    ids = [p["node_id"] for p in pads]
    if not ids:
        return True, "没有需要刷新的物理手柄"
    off, bad_off = [], []
    stash(ids)
    try:
        for node in ids:
            rc, out = runner(["/disable-device", node])
            if _ok(rc):
                off.append(node)
            else:
                bad_off.append(node)
                log("[!] 下线 %s 失败（%s）：%s" % (node, rc, _first_line(out)))
        if off and wait_s > 0:
            sleep(wait_s)
        return (not bad_off and len(off) == len(ids)), (
            "物理手柄已下线 %d/%d 个并重新上线" % (len(off), len(ids)) if not bad_off
            else "有 %d 个物理手柄没能下线" % len(bad_off))
    finally:
        left = []
        for node in off:
            rc, out = runner(["/enable-device", node])
            if not _ok(rc):
                left.append(node)
                log("[!] 上线 %s 失败（%s）：%s（保留恢复记录，下次启动会再试）"
                    % (node, rc, _first_line(out)))
        if left:
            stash(left)
        else:
            unstash()


# ============================ HID 就绪轮询 ============================

def wait_hid_ready(serial, timeout=HID_READY_TIMEOUT_S, read=None, present=None,
                   clock=time.monotonic, log=print, interval=0.05):
    """循环等虚拟手柄的 HID 可读（实测 0.2~5.4 秒，所以不能固定 sleep 一次）。

    返回 (ok, 已等秒数)。判定顺序：
      1) 真读到一份输入报文 → 就绪；
      2) 读被串流端占用（打不开）但接口已经出现在枚举里 → 也按就绪处理，
         否则会因为"客户端先占住了"而永远等不到。
    """
    read = read or (lambda sn, t: bool(hid.hid_read_report(timeout=t, serial=sn)))
    present = present or (lambda sn: any(
        hid._serial_ok(n.get("serial"), sn) for n in hid._hid_nodes()))
    serial = (serial or "").strip()
    start = clock()
    deadline = start + max(0.05, float(timeout))
    while True:
        left = deadline - clock()
        per = min(0.8, max(0.05, left))
        try:
            if serial and read(serial, per):
                return True, clock() - start
        except Exception:
            pass
        try:
            if serial and present(serial):
                log("[i] 虚拟手柄接口已出现（读取被客户端占用，按已就绪处理）")
                return True, clock() - start
        except Exception:
            pass
        if clock() >= deadline or left <= 0:
            return False, clock() - start
        if interval > 0:
            time.sleep(min(interval, max(0.0, deadline - clock())))


# ============================ 切换控制器 ============================

class PadSwitcher:
    """Pause = 真切换。state: "kb"（虚拟手柄在跑） / "ds"（虚拟手柄已下线）。

    一条铁律：`self.session` 是**唯一**的设备流真身，主循环每帧读它；
    它为 None 就不许 send（切到真实手柄期间虚拟手柄已经不存在了）。
    """

    def __init__(self, cap, session=None, device_type="dualsense", log=print,
                 mode="kb", on_mode=None, is_admin=None, open_session=None,
                 wait_ready=None, pads_of=None, replug_fn=None,
                 wait_s=REPLUG_WAIT_S, hid_timeout=HID_READY_TIMEOUT_S,
                 hold=None, leftovers=None):
        self.cap = cap
        self.session = session
        self.device_type = device_type
        self.mode = mode
        self._log = log
        self._on_mode = on_mode
        self._is_admin = is_admin or _is_admin
        self._open_session = open_session          # () -> PadSession
        self._wait_ready = wait_ready or wait_hid_ready
        self._pads_of = pads_of or physical_pads
        self._replug = replug_fn or replug
        self._wait_s = wait_s
        self._hid_timeout = hid_timeout
        self._hold = hold                      # 旧"独占"方案，默认关闭
        self._leftovers = leftovers or enable_leftovers   # 恢复上次遗留的禁用节点
        self._lock = threading.Lock()          # 切换原子性：抢不到 = 忽略这次按键

    # ---------- 对外 ----------
    @property
    def is_ds(self):
        return self.mode == "ds"

    def toggle(self):
        """主循环调用一次 = 切一次。切真实手柄是同步的（几十毫秒），
        切回键鼠要重建 + 轮询 + 禁用启用，必须放后台线程。"""
        if not self._lock.acquire(blocking=False):
            self._log("[切换] 上一次切换还没结束，忽略这次按键")
            return False, "busy"
        if self.mode == "kb":
            try:
                return self._to_ds()
            finally:
                self._lock.release()
        threading.Thread(target=self._kb_job, daemon=True, name="pad-switch").start()
        return True, "switching"

    def startup(self, block=False):
        """启动校准：管理员把物理手柄下线再上线一次（让串流端落在虚拟手柄上）。

        非管理员只警告。默认后台跑，避免多等 2~7 秒才装钩子。
        """
        if block:
            self._startup_job()
        else:
            threading.Thread(target=self._startup_job, daemon=True,
                             name="pad-startup").start()

    def shutdown(self):
        """退出：把虚拟手柄关掉（客户端会回到真实手柄），并尽量释放独占。

        退出时如果还留着"已下线待恢复"的记录（上次上线失败 / 切换中途被强杀），
        有管理员权限就顺手把它们启用回来。
        """
        if self._is_admin() and _load_stash():
            try:
                self._leftovers(log=self._log)
            except Exception:
                pass
        s, self.session = self.session, None
        if s is not None:
            try:
                s.close()
            except Exception:
                pass
        if self._hold:
            try:
                self._hold(False)
            except Exception:
                pass
        self.mode = "kb"
        try:
            self.cap.use_ds = False
        except Exception:
            pass

    # ---------- 内部 ----------
    def _write_mode(self):
        if self._on_mode:
            try:
                self._on_mode()
            except Exception:
                pass

    def _to_ds(self):
        """切真实手柄：清计数 → 关虚拟手柄（bus/N/remove 瞬间生效）→ 状态 ds。"""
        n = 0
        try:
            n = self.cap.clear_held()
        except Exception:
            pass
        s, self.session = self.session, None       # 先摘掉：主循环下一帧就不会再 send
        self.mode = "ds"
        self.cap.use_ds = True
        if s is not None:
            try:
                s.close()
            except Exception as e:
                self._log("[!] 关闭虚拟手柄时出错：%s" % e)
        if self._hold:                             # 独占会把真手柄锁死，切过去前必须放开
            try:
                self._hold(False)
            except Exception:
                pass
        self._write_mode()
        self._log("[切换] 已切到真实手柄：虚拟手柄已下线，等串流端接管（约 0.2~0.5 秒）"
                  + ("｜已清空 %d 个按键计数" % n if n else ""))
        return True, "ds"

    def _kb_job(self):
        try:
            self._to_kb()
        finally:
            self._lock.release()

    def _physical(self, serial=None):
        """枚举可下线的物理手柄，并把当前会话的序列号并入排除集合。

        为什么要并入：`_virtual_serials()` 走的是 API，服务抖动/刚重建设备时会返回空；
        这时光靠"空集合"只会 fail-closed 什么都不做，而把已知的会话序列号带上，
        既不会误伤自己，也不会因为 API 抖动把整只虚拟手柄禁掉。
        """
        virt = set()
        try:
            virt = set(hid._virtual_serials())
        except Exception:
            virt = set()
        sn = str(serial or "").strip().lower()
        if sn:
            virt.add(sn)
        return self._pads_of(virt)

    def _to_kb(self):
        if not self._is_admin():
            self._log("[!] 切回键鼠需要管理员权限，请从 GUI 或 KM2DS.bat 启动（当前保持真实手柄）")
            return False, "nonadmin"
        # 上一次切换中途异常退出可能留下"已禁用"的手柄：先恢复，否则下面枚举不到它
        try:
            self._leftovers(log=self._log)
        except Exception:
            pass
        self._log("[切换] 正在重建虚拟手柄…")
        try:
            new = self._open_session()
        except Exception as e:
            self._log("[!] 重建虚拟手柄失败：%s（当前保持真实手柄）" % e)
            return False, "open-failed"

        ok, left = True, False
        try:
            ready, waited = self._wait_ready(new.serial, self._hid_timeout)
            if not ready:
                raise RuntimeError("虚拟手柄 %.1f 秒内 HID 不可读" % waited)
            self._log("[i] 虚拟手柄已就绪（等 %.1f 秒）bus=%s dev=%s"
                      % (waited, new.bus_id, new.dev_id))
            pads, notes = self._physical(new.serial)
            for note in notes:
                self._log("[!] " + note)
            if pads:
                self._log("[切换] 下线物理手柄 %d 个：%s"
                          % (len(pads), ", ".join(p["serial"] for p in pads)))
                ok2, msg = self._replug(pads, self._wait_s)
                self._log(("[i] " if ok2 else "[!] ") + msg)
                ok = ok2
            else:
                ok = False
                self._log("[!] 没有可下线的物理手柄节点，串流端可能仍停在真实手柄上")
        except Exception as e:
            self._log("[!] 切回键鼠失败：%s（当前保持真实手柄）" % e)
            try:
                new.close()
            except Exception:
                pass
            left = True
            ok = False

        if left:
            return False, "kb-failed"

        self.session = new
        self.mode = "kb"
        self.cap.use_ds = False
        # 切换键（ScrollLock）全程没被动过：grab 保持原值，切回来就是切换前的键鼠/手柄态
        if self._hold:
            try:
                self._hold(True)
            except Exception:
                pass
        self._write_mode()
        self._log("[切换] 已切回键鼠（虚拟手柄 bus=%s dev=%s%s）"
                  % (new.bus_id, new.dev_id, "，但物理手柄没下线成功" if not ok else ""))
        return ok, "kb"

    def _startup_job(self):
        if not self._is_admin():
            left = _load_stash()
            self._log("[!] 非管理员：无法下线真实手柄，Veyra 可能停在真实手柄上"
                      "（要让它落在虚拟手柄，请从 GUI 或 KM2DS.bat 启动）")
            if left:
                self._log("[!] 另有 %d 个物理手柄处于禁用状态（上次异常退出），"
                          "需要管理员权限启用：pnputil /enable-device \"%s\""
                          % (len(left), left[0]))
            return False, "nonadmin"
        if not self._lock.acquire(blocking=False):
            self._log("[i] 正在切换中，跳过启动校准")
            return False, "busy"
        try:
            self._leftovers(log=self._log)
            sn = getattr(self.session, "serial", "")
            ready, waited = self._wait_ready(sn, self._hid_timeout)
            if not ready:
                self._log("[!] 虚拟手柄 %.1f 秒内 HID 不可读，跳过启动校准" % waited)
                return False, "no-hid"
            pads, notes = self._physical(sn)
            for note in notes:             # 都是"没做 + 为什么"，按警告级写
                self._log("[!] " + note)
            if not pads:
                return True, "no-pad"
            self._log("[i] 启动校准：刷新物理手柄 %d 个，让串流端落在虚拟手柄上" % len(pads))
            ok, msg = self._replug(pads, self._wait_s)
            self._log(("[i] " if ok else "[!] ") + msg)
            return ok, "startup"
        except Exception as e:
            # 启动校准跑在后台线程里，异常不能只丢给 threading 的 stderr：
            # GUI 启动是 pythonw，stderr 根本没人看，用户界面会一片安静。
            self._log("[!] 启动校准异常：%s: %s（已在后台线程里捕获，键鼠功能不受影响）"
                      % (type(e).__name__, e))
            return False, "error"
        finally:
            if self._hold:                 # 旧独占方案（默认关闭）在这里补上
                try:
                    self._hold(True)
                except Exception:
                    pass
            self._lock.release()

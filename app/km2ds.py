#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
km2ds.py - 键鼠 -> VIIPER 虚拟 DualSense(PS5 手柄)

VIIPER 负责"造出一个真的 DualSense"，本脚本是喂数据端(feeder)：
抓键鼠 -> 打包 35 字节 InputState -> 通过设备流按 125Hz 推进虚拟手柄。

实现按职责拆到 km2ds_core/ 包里（config / capture / win32 / hid / viiper /
state / cursor / runtime / mouse），本文件只留入口、主循环、自检和 CLI；
拆分前的所有公开名字仍从这里再导出，外部 `import km2ds` 的写法不受影响。

默认启动即接管键鼠（手柄模式）。按切换键(默认 ScrollLock)释放，
键鼠立刻回到正常使用；再按一次重新接管。切换有提示音 + 控制台提示。

用法:
    python km2ds.py                 启动（默认接管）
    python km2ds.py --selftest      自检：建手柄、发固定状态、回读 HID 校验
    python km2ds.py --duration 10   跑 10 秒退出
    python km2ds.py --config x.json 指定配置文件
"""

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:      # 被 spec_from_file_location 之类加载时，包也要能导入
    sys.path.insert(0, _HERE)

import argparse
import atexit
import ctypes
import json
import threading
import time
from ctypes import wintypes

from km2ds_core.config import (BASE, BUS_PATH, BUTTON_BITS, CONFIG_PATH, DEFAULT_CONFIG,
                               ENTRY, HERE, MAPPING_KEYS, PID_PATH, RUNTIME, STATE_PATH,
                               STOP_PATH, cfg_bool, cfg_int, cfg_num, deep_merge,
                               load_config)
from km2ds_core.capture import (NORMALIZE_VK, VK, InputCapture, _swallow_set, vk_of)
from km2ds_core.rawinput import RawInputCapture       # 实验性：Raw Input 采集
from km2ds_core.win32 import (ERROR_ALREADY_EXISTS, HOOKPROC, KBDLLHOOKSTRUCT,
                              MDT_EFFECTIVE_DPI, MONITOR_DEFAULTTONEAREST,
                              MSLLHOOKSTRUCT, PROCESS_QUERY_LIMITED_INFORMATION,
                              WH_KEYBOARD_LL, WH_MOUSE_LL, WM_KEYDOWN, WM_KEYUP,
                              WM_LBUTTONDOWN, WM_LBUTTONUP, WM_MBUTTONDOWN,
                              WM_MBUTTONUP, WM_QUIT, WM_RBUTTONDOWN, WM_RBUTTONUP,
                              WM_SYSKEYDOWN, WM_SYSKEYUP, WM_XBUTTONDOWN,
                              WM_XBUTTONUP, _acquire_single_instance, _is_admin,
                              _relaunch_as_admin, _set_dpi_aware, _setup_log,
                              foreground_process, kernel32, monitor_center, user32,
                              virtual_screen)
from km2ds_core.hid import (_devinst_id, _hid_interfaces, _is_usb_root_id,
                            _parent_devinst, _real_hid_paths, _usb_info,
                            _usb_serial_of, _virtual_serials, hid_read_report,
                            set_real_ds_hold)
from km2ds_core.server_api import (API_HOST, API_PORT, PadSession, _forget_bus,
                               _load_buses, _ping, _record_bus, _save_buses, api,
                               apply_ds_hold, apply_ds_hold_retry, ensure_server)
from km2ds_core.state import (announce, build_state, clamp_i8, clear_state, cue,
                              on_ds, trigger_target, write_state)
from km2ds_core.switch import PadSwitcher, physical_pads
from km2ds_core.cursor import (CURSOR, CursorHider, _spawn_watchdog,
                               _stop_watchdog, watchdog)
from km2ds_core.runtime import Runtime
from km2ds_core import mouse

# 旧名字：拆分前叫 _hid_read_report，保留别名，测试与文档不用改
_hid_read_report = hid_read_report


# ============================ 主循环 ============================

def run(duration=0, selftest=False, config_path=CONFIG_PATH, debug=False):
    _t_start = time.time()
    os.makedirs(RUNTIME, exist_ok=True)
    _set_dpi_aware()          # 必须在第一次 Get/SetCursorPos 之前
    _setup_log()
    if not selftest and not _acquire_single_instance():
        print("[!] 已经有一个 km2ds 在跑（同一会话只允许一个），本实例退出")
        return 3
    # 停止信号：只有"明显早于本进程启动"的才算残留（上次被强杀留下的）。
    # 否则一律保留并立刻生效 —— GUI 可能在拉起 km2ds 的同一瞬间就点了停止，
    # 那一份必须被尊重，不能被新进程自己删掉。
    try:
        if os.path.exists(STOP_PATH) and os.path.getmtime(STOP_PATH) < _t_start - 10:
            os.remove(STOP_PATH)
    except Exception:
        pass
    try:
        if os.path.exists(PID_PATH):
            old_pid = int(open(PID_PATH, encoding="utf-8").read().strip() or 0)
            h = kernel32.OpenProcess(0x00100000, False, old_pid) if old_pid else None
            if h:
                kernel32.CloseHandle(h)
            else:
                os.remove(PID_PATH)
    except Exception:
        pass
    cfg, created, err = load_config(config_path)
    if created:
        print("[i] 已生成默认配置 %s" % config_path)
    if err:
        print("[!] config.json 语法错误(%s)，本次用默认配置" % err)

    rt = Runtime(cfg)
    cap = InputCapture(cfg)
    raw = RawInputCapture()            # 仅 mouse_input=raw 时启动（实验性）
    vel = mouse.VelocityMapper()       # 仅 mouse_mode=velocity 时使用（实验性）

    def _sync_mouse():
        """把 rt 的鼠标开关同步到采集/映射对象；热重载也走这里。"""
        want_raw = rt.mouse_input == "raw"
        if want_raw and not raw.running:
            if raw.start():
                print("[i] Raw Input 已启用（不读光标、不动光标、不隐藏光标）")
            else:
                print("[!] Raw Input 启动失败，本次仍用光标差分")
        elif not want_raw and raw.running:
            raw.stop()
            print("[i] 已切回光标差分（光标会重新锁中心）")
        raw.set_dz(rt.mouse_dz)
        vel.configure(tau_s=rt.tau_ms / 1000.0, full_speed=rt.full_speed,
                      curve=rt.curve, sens=rt.sens,
                      anti_deadzone=rt.anti_deadzone, invert_y=rt.invert_y)

    def _mode():
        if cap.use_ds:
            return "ds"
        return "gamepad" if cap.grab else "keyboard"

    def _announce(grab):
        announce(grab)
        write_state(_mode())

    def _on_ds():
        """Pause：真切换（虚拟手柄下线/上线），不再尝试独占真实手柄。

        切到真实手柄是同步的（关掉设备流只要几十毫秒，顺便避免和主循环 send 打架）；
        切回键鼠要重建 + 轮询 + 禁用启用，由 PadSwitcher 放后台线程。
        """
        ok, msg = switcher.toggle()
        write_state(_mode())
        return ok, msg

    # 先等虚拟手柄就绪，再装钩子：ensure_server 最长要 15 秒，钩子先装会吞掉这段时间的按键
    try:
        session = PadSession(cfg.get("device_type", "dualsense")).open()
    except RuntimeError as e:
        print("[x] " + str(e))
        return 2
    except OSError as e:
        print("[x] 连接 VIIPER 失败（%s），检查服务是否在跑" % e)
        return 2
    print("[+] 虚拟手柄已就绪 bus=%s dev=%s" % (session.bus_id, session.dev_id))

    # 自检不装全局钩子（否则和正在跑的 km2ds 会两套钩子一起吞键），也不落任何运行时文件
    if selftest:
        return _selftest(session, cap)

    # Pause = 真切换：让虚拟手柄下线/上线，逼 Veyra / Remote Play 换手柄。
    # 旧"独占真实手柄"方案只在 exclusive_hold=true 时启用（串流客户端面前它必然抢不到）。
    switcher = PadSwitcher(
        cap, session,
        device_type=cfg.get("device_type", "dualsense"),
        log=print,
        on_mode=lambda: write_state(_mode()),
        open_session=lambda: PadSession(cfg.get("device_type", "dualsense")).open(),
        pads_of=lambda virt=None: physical_pads(virt),
        hold=set_real_ds_hold if getattr(rt, "exclusive_hold", False) else None,
    )

    if not cap.start():
        print("[!] 钩子不可用，键鼠仍可用但按键会同时传给系统")
    if rt.focus_list:
        print("[i] 仅在 %s 位于前台时接管" % ", ".join(rt.focus_list))
    print("[i] 虚拟手柄切换键 %s ｜ 真实手柄切换键 %s ｜ Ctrl+C 退出"
          % (rt.toggle_name, rt.mute_name))
    print("[i] 配置 %s  —— 改完保存自动生效，不用重启" % config_path)
    rt.report()

    _sync_mouse()
    write_state(_mode())
    try:
        with open(PID_PATH, "w", encoding="utf-8") as f:
            f.write(str(os.getpid()))
    except Exception:
        pass

    # 启动校准：管理员把物理手柄下线→上线一次，保证串流端落在虚拟手柄上；
    # 非管理员只警告。放后台跑，别为它多等几秒才装钩子。
    switcher.startup()

    if cap.active:
        if raw.running:
            print("[!] 已接管键鼠（Raw Input 模式：光标不动也不隐藏），按 %s 可释放。"
                  % rt.toggle_name)
        else:
            print("[!] 已接管键鼠，按 %s 可释放。接管期间光标锁在屏幕中心是正常的。"
                  % rt.toggle_name)
        cue(True)

    neutral = build_state(0, 0, 0, 0, 0, 0, 0, 0)
    lx = ly = rx = ry = r2 = l2 = 0.0
    t_end = time.time() + duration if duration else None
    last_focus_check = 0.0
    last_cfg_check = 0.0
    last_stop_check = 0.0
    last_center_check = 0.0
    last_reconcile = 0.0
    act_prev = False
    tp_prev = False              # 上一帧是否按住触摸板键
    touch_tracking = 0           # 触摸 tracking 字节（移动时递增）
    last_touch = (0, 0)
    next_t = time.perf_counter()
    cursor_applied = False
    last_sig = rt.signature()
    last_dbg = 0.0
    last_dbg_sig = None
    last_state = 0.0
    try:
        last_mtime = os.path.getmtime(config_path)
    except OSError:
        last_mtime = 0.0
    last_bad_mtime = None

    atexit.register(CURSOR.restore)

    try:
        while t_end is None or time.time() < t_end:
            now = time.monotonic()

            # —— 停止信号：GUI / 菜单写信号文件，本进程走 finally 正常退出（能恢复光标）——
            if now - last_stop_check > 0.2:
                last_stop_check = now
                if os.path.exists(STOP_PATH):
                    print("[i] 收到停止信号，退出")
                    break

            # —— 钩子线程只投递事件，打印 / 写状态文件都在这里做 ——
            for kind, val in cap.drain_events():
                if kind == "toggle":
                    _announce(val)
                else:
                    _on_ds()

            # —— 配置热重载：文件一改，1 秒内生效 ——
            if now - last_cfg_check > 1.0:
                last_cfg_check = now
                try:
                    mtime = os.path.getmtime(config_path)
                except OSError:
                    mtime = last_mtime
                if mtime != last_mtime and mtime != last_bad_mtime:
                    # last_mtime 只在解析成功后推进：_说明 是"写了一半"时也能在写完后重试
                    new_cfg, _, err2 = load_config(config_path, keep=rt.cfg)
                    if err2:
                        last_bad_mtime = mtime
                        print("[!] config.json 解析失败：%s（沿用当前配置，改动写完后会再读）" % err2)
                    else:
                        last_mtime = mtime
                        last_bad_mtime = None
                        sig = json.dumps(new_cfg, sort_keys=True, ensure_ascii=False)
                        if sig != last_sig:
                            rt.apply(new_cfg)
                            cap.reload(new_cfg)
                            _sync_mouse()
                            last_sig = sig
                            print("[i] 配置已重新加载")
                            rt.report()

            period = rt.period
            if rt.focus_list and now - last_focus_check > 0.2:
                last_focus_check = now
                ok = foreground_process() in rt.focus_list
                if ok != cap.focus_ok:
                    cap.focus_ok = ok
                    if cap.grab:
                        print("[焦点] " + ("已进入目标窗口，接管中" if ok else "已离开目标窗口，自动放行"))

            act = cap.active
            if act and not act_prev:
                if raw.running:
                    # raw 模式不碰光标：进来时丢掉积压事件，避免把启动前的位移当成一次甩镜
                    raw.drain()
                    vel.reset()
                else:
                    # 刚进入手柄态：光标可能停在任意位置（键盘呼出、alt-tab 回来…），
                    # 不先归中就会把整屏位移当成一次甩镜。第一帧一律归中并丢弃差分。
                    cx, cy, dpi = monitor_center()
                    cap.set_center(cx, cy, dpi)
                    cap.recenter()
            if act_prev and not act:
                # 离开手柄态：不再吞键了，之前靠钩子攒的计数一律作废（否则会残留"按住"）
                held = cap.clear_held()
                if held:
                    print("[i] 已放行键鼠，清空 %d 个按键计数" % held)
            act_prev = act
            # —— 触摸板模式（touchpad_key 按住）：右摇杆让位给触摸板 ——
            tp_held = bool(rt.touchpad_vk) and act and bool(cap.down(rt.touchpad_vk))
            if tp_held and not tp_prev:
                rx = ry = 0.0            # 切进来时右摇杆立刻回中，别带着旧值
                vel.reset()
                touch_tracking = 0
            tp_prev = tp_held
            if now - last_reconcile > 1.0:
                last_reconcile = now
                cap.reconcile()
            if now - last_state > 3.0:
                last_state = now
                write_state(_mode())
            # raw 模式不动光标，也就没有"隐藏光标"这回事
            # 触摸板模式要看得到光标（不然不知道点在哪），所以不隐藏
            want_hide = act and rt.hide_cursor and not raw.running and not tp_held
            if want_hide != cursor_applied:
                cursor_applied = want_hide
                if want_hide:
                    if not CURSOR.hide():
                        print("[!] 隐藏光标失败，改用锁定光标位置")
                else:
                    CURSOR.restore()

            # Pause 切到真实手柄期间虚拟手柄已经不存在：不再 send、不跑映射。
            # 放这么靠后是为了停止信号 / 配置热重载 / 按键自愈 / 光标恢复照常生效。
            live = switcher.session
            if live is None:
                raw.drain()
                vel.reset()
                lx = ly = rx = ry = 0.0
                r2 = l2 = 0.0
                time.sleep(period)
                next_t = time.perf_counter()
                continue

            if not act:
                raw.drain()          # 放行期间丢掉积压，免得一进来就甩一帧
                vel.reset()
                try:
                    live.send(neutral)
                except Exception as e:
                    print("[!] 连接断开(%s)，虚拟手柄已失效，正在退出" % e)
                    return 0
                lx = ly = rx = ry = 0.0
                r2 = l2 = 0.0
                time.sleep(period)
                next_t = time.perf_counter()
                continue

            # —— 目标屏幕中心（游戏在副屏 / 不同缩放时都要重算；raw 模式不做）——
            if not raw.running and now - last_center_check > 0.5:
                last_center_check = now
                cx, cy, dpi = monitor_center()
                cap.set_center(cx, cy, dpi)

            touch1 = None
            if tp_held:
                # 触摸板模式：读真实光标位置归一化到触摸板量程；左键 = 按下触摸点
                raw.drain()                  # 不用位移，别让积压留到松手后
                touch1, last_touch, touch_tracking = mouse.touch_sample(
                    cap.cursor_pos(), virtual_screen(), cap.down(0x01),
                    last_touch, touch_tracking)
                rx = ry = 0.0
            else:
                if raw.running:
                    dx, dy, _n = raw.drain()
                else:
                    dx, dy = cap.mouse_delta()
                if rt.mouse_mode == "velocity":
                    if dx or dy:
                        vel.feed(dx, dy, now)
                    rx, ry = vel.output(now)
                else:
                    rx, ry = mouse.cursor_stick(dx, dy, cap.div, rt.curve, rt.sens,
                                                rt.smooth, rx, ry)

            ax = (1 if cap.down(rt.lstick.get("left_right", 0)) else 0) - (1 if cap.down(rt.lstick.get("left_left", 0)) else 0)
            ay = (1 if cap.down(rt.lstick.get("left_down", 0)) else 0) - (1 if cap.down(rt.lstick.get("left_up", 0)) else 0)
            if ax and ay:
                ax *= 0.7071
                ay *= 0.7071
            if abs(ax) < rt.deadzone:
                ax = 0.0
            if abs(ay) < rt.deadzone:
                ay = 0.0
            lx += (ax - lx) * rt.stick_smooth
            ly += (ay - ly) * rt.stick_smooth

            buttons = 0
            for v, bit in rt.bind:
                if cap.down(v):
                    buttons |= bit

            dpad = 0
            for v, bit in rt.dpad_keys:
                if cap.down(v):
                    dpad |= bit

            # 触摸板模式下鼠标左键是"按下触摸点"，不再扣扳机（否则点触摸板会同时开枪）
            trig_r2 = cap.down(rt.trig_r2) if not tp_held else False
            trig_l2 = cap.down(rt.trig_l2) if not tp_held else False
            r2_target = trigger_target(trig_r2,
                                       rt.r2_half_vk and cap.down(rt.r2_half_vk))
            l2_target = trigger_target(trig_l2,
                                       rt.l2_half_vk and cap.down(rt.l2_half_vk))
            r2 += (r2_target - r2) * rt.trig_smooth
            l2 += (l2_target - l2) * rt.trig_smooth
            if r2 > 0.5:
                buttons |= BUTTON_BITS["r2"]
            if l2 > 0.5:
                buttons |= BUTTON_BITS["l2"]

            if debug and now - last_dbg > 0.15:
                last_dbg = now
                sig = (buttons, dpad, int(l2 * 255) // 24, int(r2 * 255) // 24)
                if sig != last_dbg_sig:
                    last_dbg_sig = sig
                    keys = " ".join(sorted("%02X" % v for v in list(cap.pressed)))
                    print("[dbg] buttons=0x%08X  L3=%d R3=%d  dpad=0x%X  L2=%3d R2=%3d  keys=[%s]"
                          % (buttons, 1 if buttons & 0x4000 else 0, 1 if buttons & 0x8000 else 0,
                             dpad, int(l2 * 255), int(r2 * 255), keys))

            try:
                live.send(build_state(clamp_i8(lx * 127), clamp_i8(ly * 127),
                                      clamp_i8(rx * 127), clamp_i8(ry * 127),
                                      buttons, dpad, int(l2 * 255), int(r2 * 255),
                                      touch1=touch1))
            except Exception as e:
                print("[!] 连接断开(%s)，虚拟手柄已失效，正在退出" % e)
                return 0

            next_t += period
            delay = next_t - time.perf_counter()
            if delay > 0:
                time.sleep(delay)
            else:
                next_t = time.perf_counter()
    except KeyboardInterrupt:
        print("\n[i] 退出")
    finally:
        _stop_watchdog()
        raw.stop()
        CURSOR.restore()
        clear_state()
        for _p in (PID_PATH, STOP_PATH):
            try:
                if os.path.exists(_p):
                    os.remove(_p)
            except Exception:
                pass
        try:
            if switcher.session is not None:
                switcher.session.send(neutral)
        except Exception:
            pass
        cap.stop()
        # 关掉的是"当前真正在跑的那个"：切到真实手柄时它已经被关过了，session 为 None
        switcher.shutdown()

# ============================ 自检：回读 HID ============================

def _selftest(session, cap):
    cap.grab = True
    cap.focus_ok = True
    state_on = build_state(-80, 0, 0, 0, 0x00000020, 0, 0, 0)   # ✕ + 左摇杆左推
    frame = {"state": state_on}
    stop = False

    def pump():
        while not stop:
            session.send(frame["state"])
            time.sleep(1 / 125)

    threading.Thread(target=pump, daemon=True).start()
    time.sleep(1.2)
    # USBIP 把设备挂到系统上要一点时间，接口没出现就多等几轮，别一上来就判 FAIL
    serial = (getattr(session, "serial", "") or "").strip().lower()
    t_wait, tries, report = time.time(), 0, None
    while time.time() - t_wait < 12.0:
        tries += 1
        report = _hid_read_report(timeout=2.0, serial=serial)
        if report:
            break
        time.sleep(0.4)
    waited = time.time() - t_wait
    stop = True
    ok = False
    if report:
        lx = report[1] if len(report) > 1 else -1
        btn0 = report[8] if len(report) > 8 else 0
        print("[selftest] HID %d 字节 LX=%d(期望48) report[8]=0x%02X(期望含0x20)"
              % (len(report), lx, btn0))
        # 多出的位要能定位：把这一段和报头一起打出来（VIIPER 的 HID 映射和 InputState 不是逐字节对应）
        tail = " ".join("%02X" % b for b in report[5:9]) if len(report) > 8 else "—"
        print("[selftest] report[5..8]=%s  raw[0:4]=%s" % (tail, " ".join("%02X" % b for b in report[:4])))
        ok = abs(lx - 48) <= 6 and (btn0 & 0x20) != 0

        # —— 触摸帧：只要求"报文能发出去、HID 有数据"，具体字节映射需实机确认 ——
        frame["state"] = build_state(-80, 0, 0, 0, 0x00000020, 0, 0, 0,
                                     touch1=(960, 540, True, 1))
        time.sleep(0.5)
        rep2 = _hid_read_report(timeout=2.0, serial=serial)
        if rep2:
            lo = " ".join("%02X" % b for b in rep2[9:23]) if len(rep2) > 22 else "—"
            hi = " ".join("%02X" % b for b in rep2[32:46]) if len(rep2) > 45 else "—"
            print("[selftest] 触摸帧 HID %d 字节 report[9..22]=%s" % (len(rep2), lo))
            print("[selftest] 触摸帧 report[32..45]=%s" % hi)
            print("[selftest] 触摸字节与 InputState 不是逐字节对应，实际触点位置/是否生效待实机验证")
        else:
            print("[selftest] 触摸帧已发出，但没回读到 HID 报文（不影响本次结果）")
    else:
        print("[selftest] 读不到 HID 报文（已等 %.1fs / 尝试 %d 次）；add 返回序列号=%r"
              % (waited, tries, serial))
        try:
            for p, sn, has_usb in _hid_interfaces():
                print("[selftest]   接口 %s… serial=%r usb_ancestor=%s"
                      % (p.split("hid#", 1)[-1][:24], sn, has_usb))
        except Exception as e:
            print("[selftest]   枚举接口失败：%s" % e)
    cap.stop()
    session.close()
    print("[selftest] " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


# ============================ Raw Input 采集自测 ============================

def _inject_selftest(raw, times=5, step_x=7, step_y=-3):
    """用注入的相对移动核对采集链路（注入也会产生 WM_INPUT，不需要人动鼠标）。

    返回 (ok, msg)。环境把鼠标当绝对坐标设备（部分远程桌面/数位板）时返回 (None, 说明)，
    不算失败——那是环境限制，不是解析错。
    """
    try:
        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        sx = user32.GetSystemMetrics(0)
        sy = user32.GetSystemMetrics(1)
    except Exception as e:
        return None, "取屏幕/光标失败：%s" % e
    dx = step_x if pt.x < sx - 200 else -step_x      # 别撞到屏幕边缘（贴边会被系统截断）
    dy = step_y if pt.y > 200 else -step_y
    raw.set_dz(0)
    raw.drain()
    try:
        for _ in range(times):
            user32.mouse_event(0x0001, dx, dy, 0, 0)   # MOUSEEVENTF_MOVE，相对移动
            time.sleep(0.02)
        time.sleep(0.15)
        got_x, got_y, n = raw.drain()
    finally:
        try:
            user32.SetCursorPos(pt.x, pt.y)            # 把光标放回去
        except Exception:
            pass
    want_x, want_y = times * dx, times * dy
    if n == 0:
        return None, "注入 %d 次后一个事件都没收到（环境可能把鼠标报成绝对坐标，或 raw 未注册）" % times
    if (got_x, got_y) == (want_x, want_y):
        return True, "注入 %d×(%+d,%+d) → drain=(%d,%d)，与期望一致" % (times, dx, dy, got_x, got_y)
    return False, ("注入 %d×(%+d,%+d) → drain=(%d,%d)，期望 (%d,%d)；"
                   "先怀疑 RAWMOUSE 偏移（见 rawinput.parse_mouse_report）"
                   % (times, dx, dy, got_x, got_y, want_x, want_y))


def mouse_probe(seconds=5.0, dz=0):
    """打印 Raw Input 采集链路是否通：事件数 / 位移量 / 事件率。

    只验证"能收到原始 dx/dy"，不验证手感 —— 手感必须实机确认（见 docs/PENDING-VERIFY.md）。
    不需要 VIIPER 服务，也不需要管理员权限。
    """
    _set_dpi_aware()
    raw = RawInputCapture(dz=dz)
    if not raw.start():
        print("[probe] Raw Input 启动失败，采集链路不通")
        return 1
    print("[probe] 采集 %.0f 秒（dz=%d），现在请移动鼠标…" % (seconds, dz))
    inj_ok, inj_msg = _inject_selftest(raw)
    print("[probe] 注入自测：%s%s"
          % ({True: "PASS", False: "FAIL", None: "SKIP"}[inj_ok], "  " + inj_msg if inj_msg else ""))
    raw.set_dz(dz)
    t0 = time.monotonic()
    last = t0
    sum_dx = sum_dy = events = 0
    per_sec = []
    try:
        while True:
            now = time.monotonic()
            if now - t0 >= seconds:
                break
            time.sleep(0.05)
            dx, dy, n = raw.drain()
            sum_dx += dx
            sum_dy += dy
            events += n
            if now - last >= 0.5:
                rate = events / (now - t0)
                print("[probe] t=%.1fs 事件=%d 累计 dx=%d dy=%d (%.0f 事件/s)"
                      % (now - t0, events, sum_dx, sum_dy, rate))
                last = now
                per_sec.append(rate)
    finally:
        raw.stop()
    dur = time.monotonic() - t0
    print("[probe] 结束：%.1fs 内 %d 个事件，dx=%d dy=%d，平均 %.1f 事件/s"
          % (dur, events, sum_dx, sum_dy, events / dur if dur else 0))
    if inj_ok is False:
        print("[probe] FAIL（注入自测没过：采集/解析链路有问题，不是手感问题）")
        return 1
    if not events:
        print("[probe] 注册成功，但这 %.0f 秒内没有物理鼠标动作（远程/无人操作时正常）。"
              % dur)
        print("[probe] 采集链路已建立；有没有 dx/dy 需要真的动一下鼠标再看。")
        return 0
    print("[probe] PASS（只证明采集链路通；手感/速度映射仍需实机验证）")
    return 0


def main(argv=None):
    """命令行入口（源码：python km2ds.py …；打包：程序 --km2ds …）。返回退出码。"""
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true", help="建手柄并发固定状态，回读 HID 校验")
    ap.add_argument("--duration", type=float, default=0, help="运行秒数，0=一直跑")
    ap.add_argument("--config", default=CONFIG_PATH, help="配置文件路径")
    ap.add_argument("--restore-cursor", action="store_true", help="恢复系统鼠标指针后退出")
    ap.add_argument("--watchdog", type=int, default=0, help=argparse.SUPPRESS)
    ap.add_argument("--debug", action="store_true", help="打印按键位与当前按下的键，排查映射问题")
    ap.add_argument("--no-admin", action="store_true", help="不自动提权（服务没在跑时无法自动拉起）")
    ap.add_argument("--mouse-probe", type=float, default=0, metavar="秒",
                    help="只测 Raw Input 采集链路（例如 5），不建手柄、不需要管理员")
    args = ap.parse_args(argv)
    if args.watchdog:
        return watchdog(args.watchdog)
    if args.mouse_probe:
        try:
            dz = int(json.load(open(args.config, encoding="utf-8")).get("mouse_dz", 0) or 0)
        except Exception:
            dz = 0
        return mouse_probe(args.mouse_probe, dz)
    if args.restore_cursor:
        CURSOR.hidden = True
        CURSOR.restore()
        print("鼠标指针已恢复")
        return 0
    if not args.no_admin and not args.selftest and not _is_admin():
        print("[i] 需要管理员权限（拉起 VIIPER 服务），正在提权（会弹一次 UAC）...")
        if _relaunch_as_admin():
            return 0
        print("[!] 提权被取消或失败，以普通权限继续；服务没在跑时无法自动拉起")
    return run(duration=args.duration, selftest=args.selftest,
               config_path=args.config, debug=args.debug) or 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

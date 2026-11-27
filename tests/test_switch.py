# -*- coding: utf-8 -*-
"""Pause 真切换：节点定位、pnputil 下线/上线、HID 就绪轮询、切换器状态机。

全部用伪造的节点/命令执行器，绝不碰真实设备、不跑 pnputil。
"""
import pytest

from km2ds_core import switch


# ============================ 节点定位 ============================

@pytest.mark.parametrize("devid,expected", [
    (r"USB\VID_054C&PID_0CE6\E55701GTD1190A501", True),
    (r"usb\vid_054c&pid_0ce6\abcdef012345", True),
    (r"USB\VID_054C&PID_0DF2\SERIAL123", True),          # DualSense Edge
    # 手柄不报序列号时 Windows 合成的实例段（本机实测就是这一种）
    (r"USB\VID_054C&PID_0CE6\5&2CF64626&0&3", True),
    (r"USB\VID_054C&PID_0CE6&MI_03\3&3325A880&0&0003", False),
    (r"HID\VID_054C&PID_0CE6&MI_03\7&1A2B3C4D&0&0000", False),
    (r"USB\VID_054C&PID_0CE6\E55701GTD1190A501\x", False),
    (r"USB\VID_1234&PID_0CE6\E55701GTD1190A501", False),  # 别的厂商
    (r"USB\VID_054C&PID_0CE6", False),
    ("", False),
])
def test_is_pad_node(devid, expected):
    assert switch.is_pad_node(devid) is expected


def _node(serial, node_id, has_usb=True):
    return {"path": "/%s" % serial, "serial": serial, "node_id": node_id,
            "devinst": 1, "has_usb": has_usb}


@pytest.mark.parametrize("dev, want, expected", [
    ("E55701GTD1190A500", "e55701gtd1190a500", True),   # 设备里是大写、调用方传小写
    ("e55701gtd1190a500", "E55701GTD1190A500", True),   # 反过来
    ("  E55701GTD1190A500 ", "e55701gtd1190a500", True),  # 带空白
    ("E55701GTD1190A500", "E55701GTD1190A501", False),
    ("", "E55701GTD1190A500", False),
    (None, "", True),                                   # 都没序列号
])
def test_serial_ok_normalizes_both_sides(dev, want, expected):
    from km2ds_core import hid

    assert hid._serial_ok(dev, want) is expected


def test_physical_pads_excludes_virtual_and_dedupes():
    nodes = [
        _node("", "", has_usb=False),                                   # 蓝牙
        _node("", "", has_usb=True),                                    # USB 但取不到序列号
        _node("E55701GTD1190A501", r"USB\VID_054C&PID_0CE6\E55701GTD1190A501"),  # 虚拟
        _node("REAL01", r"USB\VID_054C&PID_0CE6\REAL01"),
        _node("REAL01", r"USB\VID_054C&PID_0CE6\REAL01"),              # 同手柄多接口
        _node("WEIRD", "NOT-A-USB"),                                   # 形态不认识
    ]
    pads, notes = switch.physical_pads({"e55701gtd1190a501"}, nodes=nodes)
    assert [p["serial"] for p in pads] == ["REAL01"]
    assert pads[0]["node_id"] == r"USB\VID_054C&PID_0CE6\REAL01"
    assert any("蓝牙" in n for n in notes)
    assert any("取不到序列号" in n for n in notes)
    assert any("形态不认识" in n for n in notes)


def test_physical_pads_accepts_str_and_handles_empty():
    pads, notes = switch.physical_pads("VIRT", nodes=[_node("VIRT", r"USB\VID_054C&PID_0CE6\VIRT")])
    assert pads == [] and "没找到物理手柄" in notes[0]


def test_physical_pads_fail_closed_without_virtual_serials():
    """拿不到虚拟序列号时，枚举里每只 DualSense 都可能是自己：一只都不许下线。"""
    nodes = [
        _node("E55701GTD1190A500", r"USB\VID_054C&PID_0CE6\E55701GTD1190A500"),
        _node("5&2CF64626&0&3", r"USB\VID_054C&PID_0CE6\5&2CF64626&0&3"),
    ]
    for empty in (set(), [], ""):
        pads, notes = switch.physical_pads(empty, nodes=nodes)
        assert pads == []
        assert any("拿不到虚拟手柄序列号" in n for n in notes)


# ============================ pnputil 下线/上线 ============================

class _Runner:
    """记录调用顺序，并按脚本返回退出码（可按命令或"命令+节点"失败）。"""

    def __init__(self, fails=(), fail_nodes=()):
        self.calls = []
        self.fails = set(fails)
        self.fail_nodes = set(fail_nodes)

    def __call__(self, args, timeout=20):
        self.calls.append(list(args))
        if args[0] in self.fails or (args[0], args[1]) in self.fail_nodes:
            return 1, "Access is denied"
        return 0, "ok"


def test_replug_disables_all_then_waits_then_enables(tmp_path, monkeypatch):
    pads = [{"serial": "A", "node_id": r"USB\VID_054C&PID_0CE6\A"},
            {"serial": "B", "node_id": r"USB\VID_054C&PID_0CE6\B"}]
    runner = _Runner()
    slept = []
    stash_path = str(tmp_path / "disabled.json")
    logs = []
    ok, msg = switch.replug(pads, 1.5, runner=runner, log=logs.append,
                            sleep=slept.append,
                            stash=lambda ids: switch._write_stash(ids, stash_path),
                            unstash=lambda: switch._clear_stash(stash_path))
    assert ok and "2/2" in msg
    assert [c[0] for c in runner.calls] == ["/disable-device", "/disable-device",
                                            "/enable-device", "/enable-device"]
    assert slept == [1.5]
    # 上线顺序可以不同，但必须两只都启用
    assert {c[1] for c in runner.calls if c[0] == "/enable-device"} == {
        r"USB\VID_054C&PID_0CE6\A", r"USB\VID_054C&PID_0CE6\B"}
    assert not switch._load_stash(stash_path)          # 成功恢复后不留记录


def test_replug_enables_the_ones_it_actually_disabled(tmp_path):
    pads = [{"serial": "A", "node_id": r"USB\VID_054C&PID_0CE6\A"},
            {"serial": "B", "node_id": r"USB\VID_054C&PID_0CE6\B"}]
    runner = _Runner(fail_nodes=[("/disable-device", r"USB\VID_054C&PID_0CE6\B")])
    logs = []
    stash_path = str(tmp_path / "d.json")
    ok, msg = switch.replug(pads, 0, runner=runner, log=logs.append, sleep=lambda s: None,
                            stash=lambda ids: switch._write_stash(ids, stash_path),
                            unstash=lambda: switch._clear_stash(stash_path))
    assert not ok and "没能下线" in msg
    assert ["/enable-device", r"USB\VID_054C&PID_0CE6\A"] in runner.calls
    assert ["/enable-device", r"USB\VID_054C&PID_0CE6\B"] not in runner.calls
    assert any("下线" in line for line in logs)


def test_replug_enables_even_if_sleep_raises(tmp_path):
    pads = [{"serial": "A", "node_id": r"USB\VID_054C&PID_0CE6\A"}]
    runner = _Runner()

    def boom(_):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        switch.replug(pads, 1.5, runner=runner, log=lambda *_: None, sleep=boom,
                      stash=lambda ids: None, unstash=lambda: None)
    assert ["/enable-device", r"USB\VID_054C&PID_0CE6\A"] in runner.calls


def test_replug_keeps_stash_when_enable_fails(tmp_path):
    pads = [{"serial": "A", "node_id": r"USB\VID_054C&PID_0CE6\A"}]
    runner = _Runner(fails=("/enable-device",))
    stash_path = str(tmp_path / "disabled.json")
    switch.replug(pads, 0, runner=runner, log=lambda *_: None, sleep=lambda s: None,
                  stash=lambda ids: switch._write_stash(ids, stash_path),
                  unstash=lambda: switch._clear_stash(stash_path))
    assert switch._load_stash(stash_path) == [r"USB\VID_054C&PID_0CE6\A"]


def test_enable_leftovers_filters_and_clears(tmp_path):
    path = str(tmp_path / "left.json")
    switch._write_stash([r"USB\VID_054C&PID_0CE6\A", "garbage"], path)
    runner = _Runner()
    logs = []
    n = switch.enable_leftovers(runner=runner, log=logs.append, path=path)
    assert n == 1
    assert runner.calls == [["/enable-device", r"USB\VID_054C&PID_0CE6\A"]]
    assert any("形态不认识" in line for line in logs)
    assert switch._load_stash(path) == []


def test_enable_leftovers_noop_when_missing(tmp_path):
    runner = _Runner()
    assert switch.enable_leftovers(runner=runner, log=lambda *_: None,
                                   path=str(tmp_path / "none.json")) == 0
    assert runner.calls == []


def test_enable_leftovers_keeps_record_when_enable_fails(tmp_path):
    path = str(tmp_path / "left.json")
    switch._write_stash([r"USB\VID_054C&PID_0CE6\A"], path)
    runner = _Runner(fails=("/enable-device",))
    n = switch.enable_leftovers(runner=runner, log=lambda *_: None, path=path)
    assert n == 0
    assert switch._load_stash(path) == [r"USB\VID_054C&PID_0CE6\A"]


# ============================ HID 就绪轮询 ============================

class _FakeClock:
    def __init__(self, step=0.1):
        self.t = 0.0
        self.step = step

    def __call__(self):
        self.t += self.step
        return self.t


def test_wait_hid_ready_succeeds_before_deadline():
    clock = _FakeClock()

    def read(_sn, _t):
        return clock.t > 1.0            # 1 秒后才可读

    ok, waited = switch.wait_hid_ready("SN", 6.0, read=read,
                                       present=lambda sn: False, clock=clock,
                                       log=lambda *_: None, interval=0)
    assert ok and waited <= 1.2


def test_wait_hid_ready_timeout():
    clock = _FakeClock()
    ok, waited = switch.wait_hid_ready("SN", 2.0, read=lambda sn, t: False,
                                       present=lambda sn: False, clock=clock,
                                       log=lambda *_: None, interval=0)
    assert not ok and waited >= 2.0


def test_wait_hid_ready_accepts_present_when_read_blocked():
    logs = []
    ok, _ = switch.wait_hid_ready("SN", 3.0, read=lambda sn, t: False,
                                  present=lambda sn: True, clock=_FakeClock(),
                                  log=logs.append, interval=0)
    assert ok and any("已出现" in line for line in logs)


# ============================ 切换器 ============================

class _FakeCap:
    def __init__(self, grab=True):
        self.use_ds = False
        self.grab = grab
        self.cleared = 0

    def clear_held(self):
        self.cleared += 1
        return 2


class _FakeSession:
    def __init__(self, serial="VIRT-NEW"):
        self.serial = serial
        self.bus_id = 7
        self.dev_id = "1"
        self.closed = 0
        self.sent = []

    def close(self):
        self.closed += 1

    def send(self, payload):
        self.sent.append(payload)


def _switcher(cap=None, session=None, admin=True, **kw):
    logs = []
    cap = cap or _FakeCap()
    sw = switch.PadSwitcher(cap, session, log=logs.append, is_admin=lambda: admin,
                            leftovers=lambda **_: 0, **kw)
    sw.logs = logs
    return sw


def test_to_ds_closes_session_and_marks_state():
    cap = _FakeCap()
    sess = _FakeSession("VIRT")
    modes = []
    sw = _switcher(cap, sess, on_mode=lambda: modes.append("x"))
    ok, msg = sw.toggle()
    assert ok and msg == "ds"
    assert sess.closed == 1
    assert sw.session is None and sw.mode == "ds" and cap.use_ds is True
    assert cap.cleared == 1 and modes == ["x"]


def test_to_kb_requires_admin():
    cap = _FakeCap()
    sw = _switcher(cap, None, admin=False)
    sw.mode = "ds"
    called = []
    sw._open_session = lambda: called.append(1)
    ok, msg = sw._to_kb()
    assert not ok and msg == "nonadmin"
    assert called == [] and sw.mode == "ds"
    assert any("管理员权限" in line for line in sw.logs)


def test_to_kb_full_path_rebuilds_and_replugs():
    cap = _FakeCap()
    sw = _switcher(cap, None)
    sw.mode = "ds"
    new = _FakeSession("VIRT-NEW")
    replugged = []
    seen_exclude = []
    sw._open_session = lambda: new
    sw._wait_ready = lambda sn, t: (True, 0.6)
    sw._pads_of = lambda virt: (seen_exclude.append(virt) or
                                ([{"serial": "REAL", "node_id": r"USB\VID_054C&PID_0CE6\REAL"}], []))
    sw._replug = lambda pads, wait: (replugged.append((pads, wait)) or (True, "ok"))
    ok, msg = sw._to_kb()
    assert ok and msg == "kb"
    assert sw.session is new and sw.mode == "kb" and cap.use_ds is False
    assert replugged and replugged[0][1] == sw._wait_s
    # 新会话的序列号必须被并入排除集合（API 抖动时也不能误伤自己）
    assert seen_exclude and "virt-new" in seen_exclude[0]


def test_physical_merges_session_serial_when_api_returns_nothing(monkeypatch):
    from km2ds_core import hid

    monkeypatch.setattr(hid, "_virtual_serials", lambda: set())
    sw = _switcher(_FakeCap(), None)
    got = []
    sw._pads_of = lambda virt: (got.append(virt) or ([], []))
    pads, _notes = sw._physical("E55701GTD1190A500")
    assert pads == []
    assert got == [{"e55701gtd1190a500"}]
    # 空集合 + 没有会话序列号 → 仍然 fail-closed（由 physical_pads 兜底）
    got.clear()
    sw._physical("")
    assert got == [set()]


def test_to_kb_rolls_back_when_hid_never_appears():
    cap = _FakeCap()
    sw = _switcher(cap, None)
    sw.mode = "ds"
    new = _FakeSession()
    sw._open_session = lambda: new
    sw._wait_ready = lambda sn, t: (False, 6.0)
    sw._pads_of = lambda virt: (_ for _ in ()).throw(AssertionError("不该走到下线"))
    ok, msg = sw._to_kb()
    assert not ok and msg == "kb-failed"
    assert new.closed == 1
    assert sw.session is None and sw.mode == "ds"


def test_to_kb_reports_bluetooth_without_touching_anything():
    cap = _FakeCap()
    sw = _switcher(cap, None)
    sw.mode = "ds"
    new = _FakeSession()
    sw._open_session = lambda: new
    sw._wait_ready = lambda sn, t: (True, 0.3)
    sw._pads_of = lambda virt: ([], ["检测到蓝牙接入的物理手柄：没有 USB 节点"])
    sw._replug = lambda pads, wait: (_ for _ in ()).throw(AssertionError("不该下线"))
    ok, msg = sw._to_kb()
    assert not ok and msg == "kb"
    assert sw.session is new and sw.mode == "kb"     # 虚拟手柄已重建，键鼠可用
    assert any("蓝牙" in line for line in sw.logs)


def test_toggle_ignored_while_busy():
    sw = _switcher(_FakeCap(), _FakeSession())
    sw._lock.acquire()                # 模拟"正在切换"
    try:
        ok, msg = sw.toggle()
    finally:
        sw._lock.release()
    assert not ok and msg == "busy"
    assert any("忽略" in line for line in sw.logs)


def test_startup_warns_without_admin():
    sw = _switcher(_FakeCap(), _FakeSession(), admin=False)
    ok, msg = sw._startup_job()
    assert not ok and msg == "nonadmin"
    assert any("Veyra 可能停在真实手柄上" in line for line in sw.logs)


def test_km2ds_style_pads_of_forwards_exclusion_set(monkeypatch):
    """不注入 pads_of：用 km2ds.py 里同样的构造方式，防止两个文件的签名再对不上。

    km2ds 里是 `pads_of=lambda virt=None: physical_pads(virt)`；早先写成
    `pads_of=lambda: physical_pads()`，既会 TypeError，又把会话序列号丢掉了。
    """
    got = []

    def fake_physical(virtual_serials=None, nodes=None):
        got.append(virtual_serials)
        return [], []

    monkeypatch.setattr(switch, "physical_pads", fake_physical)
    monkeypatch.setattr(switch.hid, "_virtual_serials", lambda: {"api-virt"})
    sw = switch.PadSwitcher(
        _FakeCap(), _FakeSession("SESS"),
        log=lambda *_: None, is_admin=lambda: True,
        leftovers=lambda **_: 0,
        pads_of=lambda virt=None: switch.physical_pads(virt),   # 与 km2ds.py 一致
    )
    sw._physical("E55701GTD1190A500")
    assert got and isinstance(got[0], set)
    assert "e55701gtd1190a500" in got[0]                        # 会话序列号没被丢
    assert "api-virt" in got[0]                                 # API 返回的也还在


def test_old_zero_arg_pads_of_would_break(monkeypatch):
    """反向保护：零参数版 lambda 传给 _physical 会 TypeError（说明本测试能抓到回归）。"""

    def fake_physical(virtual_serials=None, nodes=None):
        return [], []

    monkeypatch.setattr(switch, "physical_pads", fake_physical)
    sw = switch.PadSwitcher(
        _FakeCap(), _FakeSession("SESS"),
        log=lambda *_: None, is_admin=lambda: True,
        leftovers=lambda **_: 0,
        pads_of=lambda: switch.physical_pads(),
    )
    with pytest.raises(TypeError):
        sw._physical("SESS")


def test_startup_job_logs_instead_of_raising():
    """启动校准跑在后台线程里（GUI 用 pythonw，stderr 没人看）：异常必须落到日志。"""
    sw = _switcher(_FakeCap(), _FakeSession("VIRT"), admin=True)
    sw._leftovers = lambda **_: (_ for _ in ()).throw(RuntimeError("boom"))
    ok, msg = sw._startup_job()
    assert not ok and msg == "error"
    assert any("启动校准异常" in line and "boom" in line for line in sw.logs)
    assert sw._lock.locked() is False            # 锁必须放掉，否则之后 Pause 全被吞


def test_startup_job_handles_error_from_physical():
    sw = _switcher(_FakeCap(), _FakeSession("VIRT"), admin=True)
    sw._wait_ready = lambda sn, t: (True, 0.1)
    sw._physical = lambda sn: (_ for _ in ()).throw(OSError("api down"))
    ok, msg = sw._startup_job()
    assert not ok and msg == "error"
    assert any("启动校准异常" in line and "api down" in line for line in sw.logs)


def test_startup_admin_replugs_after_hid_ready():
    sw = _switcher(_FakeCap(), _FakeSession("VIRT"))
    sw._wait_ready = lambda sn, t: (True, 0.5)
    sw._pads_of = lambda virt: ([{"serial": "REAL", "node_id": r"USB\VID_054C&PID_0CE6\REAL"}], [])
    calls = []
    sw._replug = lambda pads, wait: (calls.append(pads) or (True, "ok"))
    ok, msg = sw._startup_job()
    assert ok and msg == "startup" and calls
    assert sw._lock.locked() is False


def test_shutdown_closes_and_resets():
    cap = _FakeCap()
    sess = _FakeSession()
    sw = _switcher(cap, sess)
    sw.mode = "ds"
    sw.shutdown()
    assert sess.closed == 1 and sw.session is None
    assert sw.mode == "kb" and cap.use_ds is False


# ============================ 状态文件 ============================

def test_write_state_carries_ds_flag(tmp_path, monkeypatch):
    import json

    from km2ds_core import state

    p = str(tmp_path / "km2ds_state.json")
    monkeypatch.setattr(state, "STATE_PATH", p)
    state.write_state("ds")
    data = json.load(open(p, encoding="utf-8"))
    assert data["mode"] == "ds" and data["ds"] is True
    state.write_state("keyboard")
    data = json.load(open(p, encoding="utf-8"))
    assert data["mode"] == "keyboard" and data["ds"] is False


def test_gui_reads_pad_mode(tmp_path, monkeypatch):
    pytest.importorskip("PyQt5")
    import json

    import gui

    p = str(tmp_path / "km2ds_state.json")
    monkeypatch.setattr(gui, "KB_STATE", p)
    assert gui.read_pad_mode() == ""
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"mode": "ds", "ds": True}, f)
    assert gui.read_pad_mode() == "ds"
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"mode": "nonsense"}, f)
    assert gui.read_pad_mode() == ""






# -*- coding: utf-8 -*-
"""真实手柄识别：_is_usb_root_id 与 _real_hid_paths 的四象限判定表。

这里只喂伪造的 (path, serial, has_usb) 列表，绝不碰真实设备。
"""
import pytest

from km2ds_core import hid


@pytest.mark.parametrize("devid,expected", [
    # 复合设备节点：带序列号，是真正的 USB 设备节点
    (r"USB\VID_054C&PID_0CE6\E55701GTD1190A501", True),
    (r"USB\VID_054C&PID_0DF2\SERIAL123", True),
    # 接口节点：PnP 生成的实例路径，不带序列号
    (r"USB\VID_054C&PID_0CE6&MI_03\3&3325A880&0&0003", False),
    # HID 节点 / 蓝牙节点
    (r"HID\VID_054C&PID_0CE6&MI_03\7&1A2B3C4D&0&0000", False),
    (r"BTHENUM\{00001124-0000-1000-8000-00805F9B34FB}_VID&0002054C\7&2C1F2E3D&0", False),
    # 层级不够（只有一段）
    (r"USB\VID_054C&PID_0CE6", False),
    ("", False),
])
def test_is_usb_root_id(devid, expected):
    assert hid._is_usb_root_id(devid) is expected


def _fake_interfaces(monkeypatch, rows):
    monkeypatch.setattr(hid, "_hid_interfaces", lambda: list(rows))


def test_real_hid_paths_four_quadrants(monkeypatch):
    rows = [
        ("/bt-real", "", False),        # 无 USB 祖先 -> 只可能是蓝牙真手柄 -> 锁
        ("/usb-unknown", "", True),     # 有 USB 祖先但没有序列号 -> 证明不了 -> 跳过
        ("/usb-virtual", "VIRT", True), # 序列号对上虚拟手柄 -> 排除
        ("/usb-real", "REAL", True),    # 有序列号且对不上 -> 锁
    ]
    _fake_interfaces(monkeypatch, rows)
    real, skipped, unknown = hid._real_hid_paths({"virt"})
    assert real == ["/bt-real", "/usb-real"]
    assert skipped == 1 and unknown == 1


def test_real_hid_paths_empty_virtual_serials_is_fail_closed(monkeypatch):
    """拿不到虚拟序列号时不能"全都锁"：有 USB 祖先又无序列号的仍按安全策略跳过。"""
    _fake_interfaces(monkeypatch, [("/a", "", True), ("/b", "", False), ("/c", "X", True)])
    real, skipped, unknown = hid._real_hid_paths(set())
    assert real == ["/b", "/c"] and skipped == 0 and unknown == 1


def test_real_hid_paths_accepts_str_and_normalizes_case(monkeypatch):
    _fake_interfaces(monkeypatch, [("/v", " E55701GTD1190A501 ", True)])
    real, skipped, _ = hid._real_hid_paths("e55701gtd1190a501")
    assert real == [] and skipped == 1


def test_real_hid_paths_tolerates_none(monkeypatch):
    _fake_interfaces(monkeypatch, [("/v", "X", True)])
    real, _, _ = hid._real_hid_paths(None)
    assert real == ["/v"]


class _Resp:
    def __init__(self, payload):
        self.payload = payload


def test_virtual_serials_collects_all_buses(monkeypatch):
    from km2ds_core import server_api as V

    def fake_api(cmd, *a, **kw):
        if cmd == "bus/list":
            return '{"buses":[1,2]}'
        if cmd in ("bus/1/list", "bus/2/list"):
            n = cmd.split("/")[1]
            return '{"devices":[{"deviceSpecific":{"serial_number":"SN%s"}}]}' % n
        return "{}"

    monkeypatch.setattr(V, "api", fake_api)
    assert hid._virtual_serials() == {"sn1", "sn2"}


def test_virtual_serials_swallows_api_failure(monkeypatch):
    from km2ds_core import server_api as V

    def boom(*a, **kw):
        raise OSError("down")

    monkeypatch.setattr(V, "api", boom)
    assert hid._virtual_serials() == set()

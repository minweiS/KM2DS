# -*- coding: utf-8 -*-
"""Raw Input 报文解析（纯字节，不碰真实设备）。"""
import struct

from km2ds_core import rawinput


def _report(dx, dy, flags=0, dw_type=0):
    """伪造一份 GetRawInputData 输出的字节（x64：24 字节 header + 24 字节 RAWMOUSE）。

    偏移按本机实测：body[0:2] usFlags、[2:4] usButtonFlags、[4:6] usButtonData、
    union 的 ULONG 占 4 字节（[6:10] ulRawButtons）、lLastX@12、lLastY@16、extra@20。
    """
    ptr = struct.calcsize("P")
    hdr = struct.pack("<II", dw_type, 48) + b"\x00" * (ptr * 2)
    body = (struct.pack("<HHH", flags, 0, 0) + b"\x00\x00"
            + struct.pack("<I", 0) + struct.pack("<ii", dx, dy) + struct.pack("<I", 0))
    assert len(body) == 24
    return hdr + body


# 本机实测样本：注册 Raw Input 后用注入的相对移动 (+7, -3) 抓到的原始报文
# （dwSize=0x30=48；body 里 07 00 00 00 在偏移 12、FD FF FF FF 在偏移 16）
REAL_X64_SAMPLE = bytes.fromhex(
    "00 00 00 00 30 00 00 00 00 00 00 00 00 00 00 00"
    "01 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00"
    "00 00 00 00 07 00 00 00 FD FF FF FF 00 00 00 00")


def test_parse_real_x64_sample_from_injected_move():
    """真实报文可解析：这条用例是"偏移改错"的最后一道闸。"""
    assert len(REAL_X64_SAMPLE) == 48
    assert rawinput.parse_mouse_report(REAL_X64_SAMPLE) == (7, -3)


def test_packed_22_byte_layout_would_be_garbage():
    """假如 RAWMOUSE 真是 pshpack1 的 22 字节布局（lLastX@10），同一份位移会解析成垃圾。

    这条用例把"哪种布局是对的"钉在实测样本上，而不是靠注释争论。
    """
    ptr = struct.calcsize("P")
    hdr = struct.pack("<II", 0, 24 + 22) + b"\x00" * (ptr * 2)
    body = struct.pack("<HHH", 0, 0, 0) + struct.pack("<I", 0) \
        + struct.pack("<ii", 7, -3) + struct.pack("<I", 0)
    assert len(body) == 22
    assert rawinput.parse_mouse_report(hdr + body) != (7, -3)


def test_parse_relative_mouse_delta():
    assert rawinput.parse_mouse_report(_report(17, -9)) == (17, -9)


def test_parse_ignores_non_mouse_report():
    assert rawinput.parse_mouse_report(_report(5, 5, dw_type=1)) is None    # 键盘


def test_parse_ignores_absolute_coordinates():
    # MOUSE_MOVE_ABSOLUTE：远程桌面/数位板会给绝对坐标，直接当位移会疯
    assert rawinput.parse_mouse_report(_report(5, 5, flags=0x01)) is None


def test_parse_rejects_short_buffer():
    assert rawinput.parse_mouse_report(b"") is None
    assert rawinput.parse_mouse_report(_report(1, 1)[:-10]) is None


def test_parse_dz_filters_small_components():
    assert rawinput.parse_mouse_report(_report(1, 0), dz=1) is None
    assert rawinput.parse_mouse_report(_report(1, 40), dz=1) == (0, 40)
    assert rawinput.parse_mouse_report(_report(-3, 2), dz=2) == (-3, 0)


def test_parse_zero_delta_is_none():
    assert rawinput.parse_mouse_report(_report(0, 0)) is None


def test_capture_drain_accumulates_and_clears():
    """drain() 必须累计后清零（主循环每帧取一次，不能重复消费）。"""
    cap = rawinput.RawInputCapture(dz=0)
    with cap.lock:
        cap.dx, cap.dy, cap.count = 10, -4, 2
    assert cap.drain() == (10, -4, 2)
    assert cap.drain() == (0, 0, 0)

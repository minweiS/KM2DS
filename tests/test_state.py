# -*- coding: utf-8 -*-
"""InputState 打包与 clamp_i8：字节布局一旦错了，HID 侧表现就是"手柄乱按"。"""
import struct

from km2ds_core import state as S


def test_build_state_is_35_bytes():
    assert len(S.build_state(0, 0, 0, 0, 0, 0, 0, 0)) == 35


def test_build_state_field_layout():
    b = S.build_state(0x30, 0xD0, 0x11, 0xEE, 0x00000020, 0x04, 200, 100)
    assert b[0] == 0x30 and b[1] == 0xD0 and b[2] == 0x11 and b[3] == 0xEE   # LX LY RX RY
    assert struct.unpack_from("<I", b, 4)[0] == 0x20                          # buttons @4
    assert b[8] == 0x04                                                      # dpad @8
    assert b[9] == 200 and b[10] == 100                                      # L2 @9, R2 @10
    # 加速度：X/Y=0，Z=-8192（平放 1g）
    assert struct.unpack_from("<h", b, 29)[0] == 0
    assert struct.unpack_from("<h", b, 31)[0] == 0
    assert struct.unpack_from("<h", b, 33)[0] == -8192


def test_build_state_wraps_out_of_range_axis():
    # 轴是 u8 取低 8 位：-128 -> 0x80，-1 -> 0xFF
    b = S.build_state(-128, -1, 127, 128, 0, 0, 0, 0)
    assert b[0] == 0x80 and b[1] == 0xFF and b[2] == 0x7F and b[3] == 0x80


def test_build_state_buttons_are_little_endian():
    b = S.build_state(0, 0, 0, 0, 0x00010000, 0, 0, 0)
    assert b[4:8] == bytes((0x00, 0x00, 0x01, 0x00))


def test_build_state_touch_and_gyro_area_is_zeroed():
    b = S.build_state(0, 0, 0, 0, 0, 0, 0, 0)
    assert b[11:29] == b"\x00" * 18


def test_clamp_i8_bounds():
    assert S.clamp_i8(-200) == -128
    assert S.clamp_i8(-128) == -128
    assert S.clamp_i8(-127.4) == -127
    assert S.clamp_i8(0) == 0
    assert S.clamp_i8(127.5) == 127
    assert S.clamp_i8(127) == 127
    assert S.clamp_i8(200) == 127


def test_clamp_i8_rounds_half_away_from_zero_like_round():
    assert S.clamp_i8(0.49) == 0
    assert S.clamp_i8(0.51) == 1
    assert S.clamp_i8(-0.51) == -1

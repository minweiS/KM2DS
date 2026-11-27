# -*- coding: utf-8 -*-
"""第 4 步：触摸板字段布局、坐标归一化、扳机半按（都是纯逻辑）。"""
import struct

import pytest

from km2ds_core import mouse, state as S


def _touch1(b):
    x, y = struct.unpack_from("<HH", b, 11)
    return x, y, b[15], b[16]


def test_touch_point_layout_matches_viiper_state_go():
    """对齐上游 device/dualsense/state.go：touch1 X@11 Y@13 active@15 tracking@16。"""
    b = S.build_state(0, 0, 0, 0, 0, 0, 0, 0, touch1=(960, 540, True, 7))
    assert _touch1(b) == (960, 540, 1, 7)
    # touch2 在 17..22，未给就是全 0
    assert struct.unpack_from("<HH", b, 17) == (0, 0)
    assert b[21] == 0 and b[22] == 0


def test_touch_inactive_is_zero_active_flag():
    b = S.build_state(0, 0, 0, 0, 0, 0, 0, 0, touch1=(100, 200, False, 3))
    assert _touch1(b) == (100, 200, 0, 3)


def test_touch_two_points_independent():
    b = S.build_state(0, 0, 0, 0, 0, 0, 0, 0,
                      touch1=(10, 20, True, 1), touch2=(1900, 1000, True, 2))
    assert _touch1(b) == (10, 20, 1, 1)
    assert struct.unpack_from("<HH", b, 17) == (1900, 1000)
    assert b[21] == 1 and b[22] == 2


def test_touch_values_do_not_disturb_sticks_buttons_or_accel():
    b = S.build_state(0x30, 0xD0, 0x11, 0xEE, 0x20, 4, 200, 100, touch1=(1919, 1079, True, 9))
    assert b[0] == 0x30 and b[3] == 0xEE
    assert struct.unpack_from("<I", b, 4)[0] == 0x20
    assert b[9] == 200 and b[10] == 100
    assert struct.unpack_from("<h", b, 33)[0] == -8192


def test_build_state_without_touch_keeps_old_bytes():
    """不带触摸参数的调用（旧代码路径、selftest、测试）必须与拆分前完全一致。"""
    assert S.build_state(0, 0, 0, 0, 0, 0, 0, 0)[11:29] == b"\x00" * 18


@pytest.mark.parametrize("cx,cy,screen,expected", [
    (0, 0, (0, 0, 1920, 1080), (0, 0)),
    (1920, 1080, (0, 0, 1920, 1080), (1920, 1080)),
    (960, 540, (0, 0, 1920, 1080), (960, 540)),
    (-5, -5, (0, 0, 1920, 1080), (0, 0)),              # 界外截断
    (2000, 1200, (0, 0, 1920, 1080), (1920, 1080)),
    (100, 100, (-100, -50, 1000, 500), (384, 324)),     # 虚拟桌面可以有负起点
])
def test_cursor_to_touch_normalization(cx, cy, screen, expected):
    assert mouse.cursor_to_touch(cx, cy, screen) == expected


def test_cursor_to_touch_bad_screen_is_safe():
    assert mouse.cursor_to_touch(10, 10, (0, 0, 0, 0)) == (0, 0)


def test_touch_tracking_increments_only_when_moving():
    assert mouse.touch_tracking_next(0, False) == 0
    assert mouse.touch_tracking_next(0, True) == 1
    assert mouse.touch_tracking_next(5, True) == 6
    assert mouse.touch_tracking_next(127, True) == 1      # 循环，避免溢出 u8
    assert mouse.touch_tracking_next(127, False) == 127


def test_touch_sample_follows_cursor_and_button():
    screen = (0, 0, 1920, 1080)
    t1, last, tr = mouse.touch_sample((960, 540), screen, True, (0, 0), 0)
    assert t1 == (960, 540, True, 1) and last == (960, 540) and tr == 1
    # 不动 -> tracking 不变
    t1, last, tr = mouse.touch_sample((960, 540), screen, True, last, tr)
    assert t1 == (960, 540, True, 1)
    # 动了 -> tracking +1
    t1, last, tr = mouse.touch_sample((1200, 700), screen, True, last, tr)
    assert t1 == (1200, 700, True, 2)
    # 左键松开 -> active=False
    t1, last, tr = mouse.touch_sample((1200, 700), screen, False, last, tr)
    assert t1[2] is False


def test_touch_sample_without_cursor_returns_none():
    t1, last, tr = mouse.touch_sample(None, (0, 0, 1920, 1080), True, (5, 5), 3)
    assert t1 is None and last == (5, 5) and tr == 3


@pytest.mark.parametrize("full,half,expected", [
    (False, False, 0.0),
    (True, False, 1.0),
    (False, True, 0.5),
    (True, True, 1.0),        # 全按优先
])
def test_trigger_target(full, half, expected):
    assert S.trigger_target(full, half) == expected

# -*- coding: utf-8 -*-
"""鼠标 -> 右摇杆的纯函数：默认路径的数学关系必须与拆分前逐行等价。"""
import math

from km2ds_core import mouse


def _legacy(dx, dy, div, curve, sens, smooth, rx, ry):
    """拆分前 km2ds.run() 里的原始算式（逐行抄下来当基准）。"""
    tx = max(-1.0, min(1.0, dx / div))
    ty = max(-1.0, min(1.0, dy / div))
    if curve != 1.0:
        tx = (1 if tx > 0 else -1) * abs(tx) ** curve
        ty = (1 if ty > 0 else -1) * abs(ty) ** curve
    k = sens / 100.0
    rx += (max(-1.0, min(1.0, tx * k)) - rx) * smooth
    ry += (max(-1.0, min(1.0, ty * k)) - ry) * smooth
    return rx, ry


def test_zero_delta_does_not_move_stick():
    assert mouse.cursor_stick(0, 0, 60.0, 1.0, 100.0, 0.35, 0.0, 0.0) == (0.0, 0.0)


def test_matches_legacy_formula_on_a_sequence():
    """一串随机位移 + 不同参数，新函数必须和旧算式完全相同（含平滑的路径依赖）。"""
    seq = [(3, -2), (0, 0), (17, 40), (-60, 5), (200, 200), (-3, 1), (1, 0)]
    for curve in (1.0, 1.4, 2.0, 0.7):
        for sens in (100.0, 200.0, 500.0, 50.0):
            for smooth in (0.02, 0.35, 0.6, 1.0):
                rx = ry = 0.0
                for dx, dy in seq:
                    prev = (rx, ry)
                    rx, ry = mouse.cursor_stick(dx, dy, 60.0, curve, sens, smooth, rx, ry)
                    lrx, lry = _legacy(dx, dy, 60.0, curve, sens, smooth, *prev)
                    assert math.isclose(rx, lrx, abs_tol=1e-12)
                    assert math.isclose(ry, lry, abs_tol=1e-12)


def test_default_sens_is_one_x():
    """默认值 100 必须是 1 倍：走满 60 像素才到满舵，不能"一碰就打死"。"""
    assert mouse.SENS_BASE == 100.0
    assert mouse.cursor_stick(30, -30, 60.0, 1.0, 100.0, 1.0, 0.0, 0.0) == (0.5, -0.5)
    assert math.isclose(mouse.cursor_stick(4, 0, 60.0, 1.0, 100.0, 1.0, 0.0, 0.0)[0], 4 / 60)


def test_saturation_and_sens_scaling():
    # 位移超过 div 的部分被截断 -> 最多到 1.0（smooth=1.0 时一步到位）
    assert mouse.cursor_stick(1000, 1000, 60.0, 1.0, 100.0, 1.0, 0.0, 0.0) == (1.0, 1.0)
    # sens=500 -> k=5：20 像素就打满
    assert mouse.cursor_stick(20, -20, 60.0, 1.0, 500.0, 1.0, 0.0, 0.0) == (1.0, -1.0)


def test_smooth_zero_keeps_previous_value():
    assert mouse.cursor_stick(50, 50, 60.0, 1.0, 100.0, 0.0, 0.5, -0.5) == (0.5, -0.5)


def test_apply_curve_preserves_sign_and_skips_identity():
    assert mouse.apply_curve(1.0, 1.0) == 1.0
    assert mouse.apply_curve(0.0, 2.0) == 0.0
    assert math.isclose(mouse.apply_curve(-0.5, 2.0), -0.25)
    assert math.isclose(mouse.apply_curve(0.25, 0.5), 0.5)


def test_div_zero_is_not_a_crash():
    assert mouse.cursor_stick(5, 5, 0.0, 1.0, 100.0, 0.5, 0.0, 0.0) == (0.0, 0.0)

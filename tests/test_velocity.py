# -*- coding: utf-8 -*-
"""velocity 映射：固定输入序列下的输出范围、归零时间、与 send_hz 解耦。"""
import math

from km2ds_core import mouse


def _feed_stream(mapper, px_per_s, event_hz, seconds, t0=0.0):
    """按固定速度、固定事件率喂一段。返回最后事件时间。"""
    dt = 1.0 / event_hz
    px_per_event = px_per_s * dt
    t = t0
    n = int(seconds * event_hz)
    for _ in range(n):
        t += dt
        mapper.feed(px_per_event, 0.0, t)
    return t


def test_constant_speed_converges_and_stays_in_range():
    m = mouse.VelocityMapper(tau_s=0.025, full_speed=2000.0, curve=1.0, sens=100.0)
    t = _feed_stream(m, 2000.0, 125, 0.5)
    out = m.output(t)
    assert 0 <= out[0] <= 1.0
    # 2000 px/s == full_speed，sens 1x -> 应接近满舵
    assert out[0] > 0.9
    assert out[1] == 0.0


def test_output_is_independent_of_send_hz():
    """同样的物理动作，不同读取频率下输出必须一致（读取本身不改状态）。"""
    a = mouse.VelocityMapper()
    b = mouse.VelocityMapper()
    t = _feed_stream(a, 1500.0, 125, 0.4)
    _feed_stream(b, 1500.0, 125, 0.4)
    oa = a.output(t)
    ob = b.output(t)
    assert math.isclose(oa[0], ob[0], abs_tol=0.02)
    # 连续读 20 次也不该改变速度估计（output 不写状态，除非超时归零）
    for _ in range(20):
        assert math.isclose(a.output(t)[0], oa[0], abs_tol=1e-9)


def test_zero_within_60ms_after_stop():
    m = mouse.VelocityMapper(tau_s=0.025)
    t = _feed_stream(m, 3000.0, 125, 0.3)
    assert m.output(t)[0] > 0.5
    assert m.output(t + 0.010)[0] > 0.0        # 10ms 时还在动
    # 停手后 60ms 内必须精确归零（不是"接近 0"）
    assert m.output(t + 0.060)[0] == 0.0


def test_zero_clears_last_event_so_restart_is_immediate():
    """停手归零后再动，第一个事件就要有输出（不能再等 3~4 帧）。"""
    m = mouse.VelocityMapper(tau_s=0.025, full_speed=2000.0)
    t = _feed_stream(m, 3000.0, 125, 0.3)
    assert m.output(t)[0] > 0.5
    assert m.output(t + 0.2) == (0.0, 0.0)      # 归零，内部必须清掉 last_event
    assert m._last_event is None
    t2 = t + 0.2 + 0.008
    m.feed(40, 0, t2)
    assert m.output(t2)[0] > 0.05                # 第一帧就出来，不是 0


def test_decay_is_gradual_not_cliff():
    """事件停止后按 exp(-Δ/τ) 衰减，zero_after 只做兜底归零。"""
    m = mouse.VelocityMapper(tau_s=0.025, zero_after=0.05)
    t = _feed_stream(m, 1200.0, 125, 0.3)
    s0 = m.speed(t)[0]
    s1 = m.speed(t + 0.020)[0]
    s2 = m.speed(t + 0.040)[0]
    assert s0 > 0
    assert 0 < s2 < s1 < s0                      # 单调下降，不是"保持 50ms 再突然 0"
    o0, o1, o2 = m.output(t)[0], m.output(t + 0.020)[0], m.output(t + 0.040)[0]
    assert 0 < o2 < o1 <= o0
    assert m.output(t + 0.055) == (0.0, 0.0)     # 兜底归零仍满足 60ms


def test_steady_motion_is_not_extra_attenuated():
    """连续移动时（帧间间隔 ≈ 事件间隔）不应被衰减打折。"""
    m = mouse.VelocityMapper(tau_s=0.025)
    t = _feed_stream(m, 2000.0, 125, 0.3)
    for _ in range(5):
        t += 0.008
        m.feed(16.0, 0, t)
        out = m.output(t)[0]
    assert out > 0.85


def test_single_impulse_decays():
    m = mouse.VelocityMapper(tau_s=0.01)
    m.feed(40, 0, 1.0)
    assert m.output(1.0)[0] > 0
    assert m.output(1.06) == (0.0, 0.0)


def test_static_input_has_zero_output():
    m = mouse.VelocityMapper()
    for i in range(50):
        m.feed(0, 0, i * 0.008)
    assert m.output(0.5) == (0.0, 0.0)


def test_reset_clears_state():
    m = mouse.VelocityMapper()
    _feed_stream(m, 3000.0, 125, 0.2)
    m.reset()
    assert m.output(0.2) == (0.0, 0.0)


def test_direction_and_invert_y():
    m = mouse.VelocityMapper(tau_s=0.01, full_speed=1000.0)
    for i in range(20):
        m.feed(-10, 10, i * 0.008)
    out = m.output(0.16)
    assert out[0] < 0 and out[1] > 0
    m.configure(invert_y=True)
    assert m.output(0.16)[1] < 0


def test_velocity_to_output_saturation_and_curve():
    assert mouse.velocity_to_output(1e6, 0, 2000, 1.0, 100.0) == (1.0, 0.0)
    # 曲线只改幅值大小，不改方向符号
    assert mouse.velocity_to_output(-1000, 0, 2000, 2.0, 100.0)[0] < 0


def test_velocity_to_output_sens_scales_magnitude():
    lo = mouse.velocity_to_output(500, 0, 2000, 1.0, 100.0)[0]
    hi = mouse.velocity_to_output(500, 0, 2000, 1.0, 200.0)[0]
    assert hi > lo                      # 100 = 1 倍，200 = 2 倍


def test_velocity_to_output_anti_deadzone_lifts_small_output():
    """anti_deadzone 是"抬高下限"（绕过游戏死区），不是"抹掉小幅输出"。"""
    small = mouse.velocity_to_output(100, 0, 2000, 1.0, 100.0)
    lifted = mouse.velocity_to_output(100, 0, 2000, 1.0, 100.0, anti_deadzone=0.2)
    assert 0 < small[0] < 0.2
    assert lifted[0] == 0.2 and lifted[1] == 0.0
    # 本来就高于阈值的输出不受影响
    assert mouse.velocity_to_output(1500, 0, 2000, 1.0, 100.0, anti_deadzone=0.2) == \
        mouse.velocity_to_output(1500, 0, 2000, 1.0, 100.0)
    # 速度为 0 时仍然是 0（不会凭空产生输入）
    assert mouse.velocity_to_output(0, 0, 2000, 1.0, 100.0, anti_deadzone=0.2) == (0.0, 0.0)


def test_velocity_to_output_zero_speed_is_safe():
    assert mouse.velocity_to_output(0, 0, 2000, 1.0, 100.0) == (0.0, 0.0)
    assert mouse.velocity_to_output(10, 0, 0, 1.0, 100.0) == (0.0, 0.0)

# -*- coding: utf-8 -*-
"""鼠标位移 -> 右摇杆：纯函数，不碰任何 Win32 状态，方便单测。

默认仍是"光标差分 + 一阶平滑"（与拆分前逐行等价），
新增的 raw / velocity 路径同样只能从这里出结果，主循环不重复实现映射。
"""
import math


def apply_curve(v, curve):
    """摇杆曲线：|v|^curve 保号。curve==1.0 时原样返回（和旧代码一样跳过）。"""
    if curve == 1.0 or v == 0.0:
        return v
    return (1.0 if v > 0 else -1.0) * abs(v) ** curve


# 灵敏度基准：config 里的 mouse_sens 除以它才是真正的倍率。100 = 1x（不放大）。
# 这个数必须和 schema 的默认值、界面标签「100 为基准」、docs/CONFIG.md 说的是同一个。
SENS_BASE = 100.0


def cursor_stick(dx, dy, div, curve, sens, smooth, rx, ry):
    """光标差分 -> 右摇杆（旧逻辑，逐行搬过来的）。

    div 是"多少虚拟像素算满舵"，sens 是倍率（100 = 1x，与界面标签一致），smooth 是一阶平滑系数。
    返回 (rx, ry)，都在 [-1, 1]。
    """
    tx = max(-1.0, min(1.0, dx / div)) if div else 0.0
    ty = max(-1.0, min(1.0, dy / div)) if div else 0.0
    tx = apply_curve(tx, curve)
    ty = apply_curve(ty, curve)
    k = sens / SENS_BASE
    rx += (max(-1.0, min(1.0, tx * k)) - rx) * smooth
    ry += (max(-1.0, min(1.0, ty * k)) - ry) * smooth
    return rx, ry


# ============================ velocity 模式（第 3 步）============================
# 思路：把"每帧位移"换成"每秒位移"。平滑用时间常数 τ，按事件间隔算系数
# a = 1 - exp(-dt/τ)，所以和 send_hz 无关；停手后靠"多久没事件"硬归零，
# 保证 60ms 内精确输出 0（不能只靠 EMA 自然衰减，永远到不了 0）。


def velocity_to_output(vx, vy, full_speed, curve, sens, anti_deadzone=0.0, invert_y=False):
    """速度向量(px/s) -> 摇杆输出[-1,1]。

    映射链：|v|/full_speed -> 曲线 -> 灵敏度倍率(sens/100) -> 按方向拆成 x/y。
    anti_deadzone 是"输出下限"：非零输出被抬到至少这个幅值，用来绕过游戏自带的
    小死区（默认 0 = 不抬高，保持旧行为）。注意它**不是**死区——不会把小幅输出抹成 0。
    """
    speed = (vx * vx + vy * vy) ** 0.5
    if speed <= 0.0 or full_speed <= 0.0:
        return 0.0, 0.0
    norm = min(1.0, speed / float(full_speed))
    mag = apply_curve(norm, curve) * (sens / SENS_BASE)
    mag = max(-1.0, min(1.0, mag))
    if mag <= 0.0:
        return 0.0, 0.0
    if anti_deadzone > 0.0:
        mag = min(1.0, max(mag, anti_deadzone))
    ox = vx / speed * mag
    oy = vy / speed * mag
    if invert_y:
        oy = -oy
    return ox, oy


def cursor_to_touch(cx, cy, screen, max_x=1920, max_y=1080):
    """屏幕坐标 -> DualSense 触摸板坐标（归一化后乘触摸板量程，越界截断）。

    screen = (x0, y0, w, h) 是虚拟桌面（多屏时用整个虚拟屏，负数起点也要支持）。
    """
    x0, y0, w, h = screen
    if w <= 0 or h <= 0:
        return 0, 0
    nx = (cx - x0) / float(w)
    ny = (cy - y0) / float(h)
    nx = max(0.0, min(1.0, nx))
    ny = max(0.0, min(1.0, ny))
    return int(round(nx * max_x)), int(round(ny * max_y))


def touch_tracking_next(prev, moved):
    """触摸 tracking 字节：移动时递增（1..127 循环），没动就保持。"""
    if not moved:
        return prev
    return 1 if prev >= 127 else prev + 1


def touch_sample(cursor_pos, screen, pressed, last_pos, tracking):
    """触摸板模式的一帧：光标位置 -> (touch1 元组, 新的 last_pos, 新 tracking)。

    touch1 = (x, y, active, tracking)；光标读不到时返回 None（这一帧不带触摸）。
    """
    if not cursor_pos:
        return None, last_pos, tracking
    tx, ty = cursor_to_touch(cursor_pos[0], cursor_pos[1], screen)
    moved = (tx, ty) != last_pos
    tracking = touch_tracking_next(tracking, moved)
    return (tx, ty, bool(pressed), tracking), (tx, ty), tracking


class VelocityMapper:
    """把 (dx, dy, 时间戳) 喂成速度，并按需输出摇杆值。

    - feed() 在收到位移时调用；内部按"距上次事件的时间"做 EMA，所以 125Hz/500Hz 输出
      频率算出来的速度一致；
    - output() 每帧取当前速度：事件停止后按 exp(-Δ/τ) 自然衰减（Δ 从"估计的事件间隔"
      之后开始算，避免正常帧间也被衰减），超过 zero_after 秒硬归零（兜底）。
    """

    def __init__(self, tau_s=0.025, full_speed=2000.0, curve=1.0, sens=100.0,
                 anti_deadzone=0.0, invert_y=False, zero_after=0.05):
        self.configure(tau_s, full_speed, curve, sens, anti_deadzone, invert_y, zero_after)
        self.reset()

    def configure(self, tau_s=None, full_speed=None, curve=None, sens=None,
                  anti_deadzone=None, invert_y=None, zero_after=None):
        if tau_s is not None:
            self.tau = max(0.001, float(tau_s))
        if full_speed is not None:
            self.full_speed = max(1.0, float(full_speed))
        if curve is not None:
            self.curve = float(curve)
        if sens is not None:
            self.sens = float(sens)
        if anti_deadzone is not None:
            self.anti_deadzone = float(anti_deadzone)
        if invert_y is not None:
            self.invert_y = bool(invert_y)
        if zero_after is not None:
            self.zero_after = max(0.0, float(zero_after))

    def reset(self):
        self._vx = 0.0
        self._vy = 0.0
        self._last_event = None
        self._gap = 0.008            # 估计的事件间隔（8ms ≈ 125Hz 鼠标）

    def feed(self, dx, dy, now):
        if dx == 0 and dy == 0:
            return
        if self._last_event is None:
            # 空闲后的第一个事件：没有可靠的 dt，用 τ 作跨度，直接采信（不清 EMA）
            a = 1.0
            dt = 0.0
        else:
            dt = max(0.0, now - self._last_event)
            a = 1.0 - math.exp(-dt / self.tau) if dt > 0 else 1.0
        # 瞬时速度：这一小段位移 / 这一小段时间（dt 为 0 时按 τ 折算，避免除零放大）
        span = dt if dt > 1e-6 else self.tau
        inst_x = dx / span
        inst_y = dy / span
        self._vx += (inst_x - self._vx) * a
        self._vy += (inst_y - self._vy) * a
        self._last_event = now
        if dt > 0:
            # 跟踪事件间隔：衰减从"正常帧间"之后再开始，连续移动时不被额外打折
            self._gap += (dt - self._gap) * 0.35
            self._gap = max(0.001, min(0.05, self._gap))

    def speed(self, now):
        """当前平滑速度（px/s）：停手按 τ 衰减，超过 zero_after 秒精确归零。"""
        if self._last_event is None:
            return 0.0, 0.0
        dt = max(0.0, now - self._last_event)
        if dt > self.zero_after:
            # 归零必须同时清掉 last_event，否则下次起步要用整段空闲时间算 dt，
            # 瞬时速度 ≈ 0 且 a ≈ 1，前几帧会被吞掉。
            self.reset()
            return 0.0, 0.0
        idle = max(0.0, dt - self._gap * 1.5)
        decay = math.exp(-idle / self.tau)
        return self._vx * decay, self._vy * decay

    def output(self, now):
        vx, vy = self.speed(now)
        return velocity_to_output(vx, vy, self.full_speed, self.curve, self.sens,
                                  self.anti_deadzone, self.invert_y)

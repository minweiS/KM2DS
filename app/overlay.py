#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
overlay.py - 桌面置顶图层：显示 DualSense 图案 + 当前键位映射

特点：无边框、背景全透明、可拖动（不抢焦点）、跟随 config.json 实时刷新。

数据来源：
  config.json          键位配置（改了自动重绘）
  km2ds_state.json     km2ds.py 写的当前模式（手柄/键鼠）

用法：
  由 gui.py 的「显示图层」启动，或运行 km2ds.ps1 菜单 [3]
  关闭用 gui.py 的「关闭图层」，或运行 km2ds.ps1 菜单 [4]
  （早期版本的 启动图层.bat / 调整图层位置.bat / 关闭图层.bat 已随 GUI 一起移除）
  可选参数 --click-through  鼠标点击穿透（此时无法拖动）
调节：overlay.json 里 alpha 控制整体透明度（0.2~1.0，默认 0.88）
"""

import ctypes
import json
import os
import sys
import time
import tkinter as tk

_HERE_APP = os.path.dirname(os.path.abspath(__file__))
if _HERE_APP not in sys.path:
    sys.path.insert(0, _HERE_APP)
import i18n          # noqa: E402  界面文字单一来源（zh / en）

import paths          # noqa: E402  可写目录 / 只读资源分开算

HERE = paths.resource_root()        # 只读资源根
BASE = paths.data_root()            # 可写根（exe 旁边不可写时退到 %LOCALAPPDATA%\\KM2DS）
RUNTIME = paths.runtime_dir()
CFG_PATH = paths.config_path()
STATE_PATH = os.path.join(RUNTIME, "km2ds_state.json")
POS_PATH = os.path.join(RUNTIME, "overlay.json")
STOP_PATH = os.path.join(RUNTIME, "overlay.stop")
PID_PATH = os.path.join(RUNTIME, "overlay.pid")

W, H = 700, 400
KEY_COLOR = "#010203"          # 透明色键，这个颜色的像素完全透明

C_TEXT = "#e8eefc"
C_DIM = "#8b98b8"
C_EDGE = "#7f92c4"
C_FILL = "#101a2e"
C_GREEN = "#57e08a"
C_AMBER = "#ffc45c"

FACE_COLOR = {
    "square": "#ff9ad5",
    "cross": "#7fb2ff",
    "circle": "#ff8a8a",
    "triangle": "#7ee0b0",
}

i18n_init = None


def label_of(key):
    """键名短标签（与主界面同一张表；图层上用的是更短的一套）。"""
    return i18n.hud_key_label(key)


def read_cfg():
    try:
        with open(CFG_PATH, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        return cfg if isinstance(cfg, dict) else {}
    except Exception:
        return {}


def read_state():
    try:
        with open(STATE_PATH, "r", encoding="utf-8") as f:
            st = json.load(f)
        if time.time() - float(st.get("ts", 0)) > 8:
            return None
        return st
    except Exception:
        return None


def read_opts():
    opt = {"x": 40, "y": 60, "alpha": 0.88}
    try:
        with open(POS_PATH, "r", encoding="utf-8") as f:
            opt.update(json.load(f))
    except Exception:
        pass
    return int(opt.get("x", 40)), int(opt.get("y", 60)), float(opt.get("alpha", 0.88))


def save_opts(x, y, alpha):
    try:
        # 拖动只更新位置；alpha 以文件里最新值为准，避免把 GUI 刚改的透明度冲掉
        if os.path.exists(POS_PATH):
            with open(POS_PATH, "r", encoding="utf-8") as f:
                alpha = json.load(f).get("alpha", alpha)
        with open(POS_PATH, "w", encoding="utf-8") as f:
            json.dump({"x": int(x), "y": int(y), "alpha": round(float(alpha), 3)}, f)
    except Exception:
        pass


def apply_style(win, click_through=False):
    """置顶 + 不抢焦点 + 透明色键；可选点击穿透。"""
    GWL_EXSTYLE = -20
    WS_EX_LAYERED = 0x80000
    WS_EX_TRANSPARENT = 0x20
    WS_EX_NOACTIVATE = 0x08000000
    WS_EX_TOOLWINDOW = 0x00000080
    GA_ROOT = 2
    try:
        hwnd = ctypes.windll.user32.GetAncestor(win.winfo_id(), GA_ROOT)
        ex = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        ex |= WS_EX_LAYERED | WS_EX_TOOLWINDOW
        if not os.environ.get("OVERLAY_ACTIVATABLE"):
            ex |= WS_EX_NOACTIVATE
        ex = (ex | WS_EX_TRANSPARENT) if click_through else (ex & ~WS_EX_TRANSPARENT)
        ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex)
    except Exception:
        pass


class Overlay:
    def __init__(self, click_through=False):
        self.click_through = click_through
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass

        x, y, self.alpha = read_opts()

        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.configure(bg=KEY_COLOR)
        try:
            self.root.attributes("-transparentcolor", KEY_COLOR)
        except Exception:
            pass
        self.root.attributes("-alpha", self.alpha)
        self.root.geometry("%dx%d+%d+%d" % (W, H, x, y))

        self.c = tk.Canvas(self.root, width=W, height=H, bg=KEY_COLOR,
                           highlightthickness=0, bd=0)
        self.c.pack(fill="both", expand=True)

        self.cfg = {}
        self.cfg_mtime = 0
        self.state = None
        i18n.init(CFG_PATH)          # 语言跟 config.json 的 "lang" 走，缺省跟随系统

        # 默认可拖动（不抢焦点）；--click-through 时穿透，不能拖
        if not click_through:
            self.root.bind_all("<ButtonPress-1>", self._drag_start, add="+")
            self.root.bind_all("<B1-Motion>", self._drag_move, add="+")
            self.root.bind_all("<ButtonRelease-1>", self._drag_end, add="+")
        self.root.after(100, lambda: apply_style(self.root, click_through))
        self.root.after(160, lambda: apply_style(self.root, click_through))

        try:
            with open(PID_PATH, "w", encoding="utf-8") as f:
                f.write(str(os.getpid()))
        except Exception:
            pass
        import atexit
        atexit.register(self._cleanup_pid)
        self._tick()

    def _cleanup_pid(self):
        try:
            if os.path.exists(PID_PATH):
                os.remove(PID_PATH)
        except Exception:
            pass

    # ---------- 拖动 ----------
    def _drag_start(self, e):
        self._dx, self._dy = e.x, e.y
        if os.environ.get("OVERLAY_DEBUG"):
            try:
                with open(os.path.join(HERE, "overlay.debug"), "a", encoding="utf-8") as f:
                    f.write("down %d %d\n" % (e.x, e.y))
            except Exception:
                pass

    def _drag_move(self, e):
        self.root.geometry("+%d+%d" % (e.x_root - self._dx, e.y_root - self._dy))

    def _drag_end(self, e):
        save_opts(self.root.winfo_x(), self.root.winfo_y(), self.alpha)
        if os.environ.get("OVERLAY_DEBUG"):
            try:
                with open(os.path.join(HERE, "overlay.debug"), "a", encoding="utf-8") as f:
                    f.write("up %d %d -> %d %d\n" % (e.x, e.y, self.root.winfo_x(), self.root.winfo_y()))
            except Exception:
                pass

    def quit(self):
        try:
            if os.path.exists(STOP_PATH):
                os.remove(STOP_PATH)
        except Exception:
            pass
        self._cleanup_pid()
        self.root.destroy()

    # ---------- 定时刷新 ----------
    def _tick(self):
        if os.path.exists(STOP_PATH):
            self.quit()
            return
        # 透明度实时生效：GUI 拖动滑条写 overlay.json，这里 1 秒内跟着变
        try:
            with open(POS_PATH, "r", encoding="utf-8") as f:
                na = float(json.load(f).get("alpha", self.alpha))
        except Exception:
            na = self.alpha
        if abs(na - self.alpha) > 0.005:
            self.alpha = na
            try:
                self.root.attributes("-alpha", self.alpha)
            except Exception:
                pass
        try:
            mt = os.path.getmtime(CFG_PATH)
        except OSError:
            mt = 0
        if mt != self.cfg_mtime:
            self.cfg_mtime = mt
            self.cfg = read_cfg()
            lang = i18n.normalize(self.cfg.get("lang"))
            if lang and lang != i18n.get_lang():
                i18n.set_lang(lang)      # GUI 里切了语言，图层跟着变（不用重启）
            self.safe_draw()
        st = read_state()
        if (st or None) != (self.state or None):
            self.state = st
            self.safe_draw()
        self.root.after(700, self._tick)

    # ---------- 绘制辅助 ----------
    def text(self, x, y, s, fill=C_TEXT, fs=9, bold=True, anchor="center"):
        f = (i18n.font_family(), fs, "bold" if bold else "normal")
        self.c.create_text(x + 1, y + 1, text=s, fill="#000000", font=f, anchor=anchor)
        self.c.create_text(x, y, text=s, fill=fill, font=f, anchor=anchor)

    def round_rect(self, x1, y1, x2, y2, r, **kw):
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r,
               x2, y2, x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r,
               x1, y1 + r, x1, y1]
        return self.c.create_polygon(pts, smooth=True, **kw)

    def pill(self, cx, cy, w, h, text, fs=9):
        self.round_rect(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, min(w, h) / 2,
                        fill=C_FILL, outline=C_EDGE, width=1)
        self.text(cx, cy, text, fs=fs)

    def face_symbol(self, cx, cy, name, color):
        s = 8
        if name == "triangle":
            self.c.create_polygon(cx, cy - s, cx - s, cy + 6, cx + s, cy + 6,
                                  fill=color, outline=color)
        elif name == "square":
            self.c.create_rectangle(cx - s, cy - s, cx + s, cy + s,
                                    outline=color, width=2)
        elif name == "circle":
            self.c.create_oval(cx - s, cy - s, cx + s, cy + s,
                               outline=color, width=2)
        else:  # cross
            self.c.create_line(cx - s, cy - s, cx + s, cy + s, fill=color, width=2)
            self.c.create_line(cx - s, cy + s, cx + s, cy - s, fill=color, width=2)

    def node(self, cx, cy, r, text, outline, fill=C_FILL, tint=None, fs=9):
        self.c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=fill, outline=outline, width=2)
        self.text(cx, cy, text, fill=tint or C_TEXT, fs=fs)

    # ---------- 主绘制 ----------
    def draw(self):
        c = self.c
        c.delete("all")
        cfg = self.cfg or {}
        bind = cfg.get("bindings", {}) or {}
        trig = cfg.get("triggers", {}) or {}
        sticks = cfg.get("sticks", {}) or {}
        dpad = cfg.get("dpad", {}) or {}
        by_btn = {str(v): k for k, v in bind.items()}

        # 底板：圆角深色面板，四角保持透明，文字才有对比度
        self.round_rect(4, 4, W - 4, H - 4, 18, fill="#0b111e", outline="")

        # 拖动把手（透明色键区域点不到，得有一小块实色区域才能拖）
        self.round_rect(16, 10, 100, 36, 13, fill="#101a2e", outline="#26324d", width=1)
        self.text(58, 23, i18n.tr("hud.drag"), fill=C_DIM, fs=9, bold=False)

        # 顶部状态
        st = self.state
        if st:
            m = st.get("mode")
            if m == "ds":
                txt, col = i18n.tr("hud.status.real"), "#7fb2ff"
            elif m == "gamepad":
                txt, col = i18n.tr("hud.status.gamepad"), C_GREEN
            else:
                txt, col = i18n.tr("hud.status.keyboard"), C_AMBER
        else:
            txt, col = i18n.tr("hud.status.off"), C_DIM
        self.text(W / 2, 23, txt, fill=col, fs=9)
        self.text(W - 26, 23, i18n.tr("hud.switch", key=label_of(cfg.get("toggle_key", "ScrollLock"))),
                  fill=C_DIM, fs=8, bold=False, anchor="e")
        if not os.path.exists(CFG_PATH):
            self.text(W / 2, 56, i18n.tr("hud.warn.nocfg"), fill="#FF5D5D", fs=10)
        elif not cfg:
            self.text(W / 2, 56, i18n.tr("hud.warn.badcfg"), fill="#F5C84B", fs=10)

        # 手柄轮廓：外层深色描边 + 内层亮一点的主体，制造厚度
        body = [138, 176, 170, 130, 236, 118, 350, 114, 464, 118, 530, 130, 562, 176,
                592, 218, 594, 268, 566, 334, 540, 388, 506, 398, 476, 348, 452, 308,
                412, 290, 288, 290, 248, 308, 224, 348, 194, 398, 160, 388, 134, 334,
                106, 268, 108, 218]
        c.create_polygon(body, smooth=True, fill="#131b2c", outline=C_EDGE, width=2)
        inner = [150, 182, 182, 140, 244, 130, 350, 126, 456, 130, 518, 140, 550, 182,
                 576, 220, 578, 262, 552, 322, 526, 372, 500, 380, 474, 336, 452, 302,
                 410, 285, 290, 285, 248, 302, 226, 336, 200, 380, 174, 372, 148, 322,
                 122, 262, 124, 220]
        c.create_polygon(inner, smooth=True, fill="#1a2336", outline="")

        # 触控板
        self.round_rect(310, 138, 390, 194, 9, fill="#0f1726", outline="#54658f", width=1)
        c.create_line(350, 148, 350, 186, fill="#2c3a5e", width=1)
        self.text(350, 168, label_of(by_btn.get("touchpad")), fs=13)

        # 肩键
        self.pill(158, 90, 78, 22, label_of(trig.get("l2")))
        self.pill(542, 90, 78, 22, label_of(trig.get("r2")))
        self.pill(158, 124, 78, 22, label_of(by_btn.get("l1")))
        self.pill(542, 124, 78, 22, label_of(by_btn.get("r1")))

        # 十字键
        dx, dy = 222, 196
        c.create_polygon(dx - 10, dy - 34, dx + 10, dy - 34, dx + 10, dy - 10,
                         dx + 34, dy - 10, dx + 34, dy + 10, dx + 10, dy + 10,
                         dx + 10, dy + 34, dx - 10, dy + 34, dx - 10, dy + 10,
                         dx - 34, dy + 10, dx - 34, dy - 10, dx - 10, dy - 10,
                         fill="", outline=C_EDGE, width=1)
        self.text(dx, dy - 52, label_of(dpad.get("up")), fs=9)
        self.text(dx, dy + 52, label_of(dpad.get("down")), fs=9)
        self.text(dx - 54, dy, label_of(dpad.get("left")), fs=9)
        self.text(dx + 54, dy, label_of(dpad.get("right")), fs=9)

        # 面键：圆内手绘图案符号，键位字母放在圆外
        fx, fy = 478, 196
        for name, ox, oy in (("triangle", 0, -32), ("square", -32, 0),
                             ("circle", 32, 0), ("cross", 0, 32)):
            key = by_btn.get(name)
            col = FACE_COLOR[name] if key else C_DIM
            cx, cy = fx + ox, fy + oy
            self.c.create_oval(cx - 16, cy - 16, cx + 16, cy + 16,
                               fill="#0b111e" if key else C_FILL, outline=col, width=2)
            self.face_symbol(cx, cy, name, col if key else C_DIM)
            # 键位字母：沿菱形方向外扩，紧贴圆边
            lx = cx + (31 if ox > 0 else (-31 if ox < 0 else 0))
            ly = cy + (31 if oy > 0 else (-31 if oy < 0 else 0))
            self.text(lx, ly, label_of(key), fill=C_TEXT, fs=9)

        # 摇杆
        for cx, cy, names in ((288, 262, ("left_up", "left_down", "left_left", "left_right")),
                              (412, 262, None)):
            c.create_oval(cx - 31, cy - 31, cx + 31, cy + 31, fill="#0b1322", outline=C_EDGE, width=2)
            c.create_oval(cx - 20, cy - 20, cx + 20, cy + 20, fill="#243352", outline="#3a4a78", width=1)
            c.create_oval(cx - 7, cy - 15, cx + 7, cy - 3, fill="#31456c", outline="")
            if names:
                vals = [sticks.get(n) for n in names]
                txt = ("%s%s%s%s" % (label_of(vals[0]), label_of(vals[2]),
                                     label_of(vals[1]), label_of(vals[3]))
                       if any(vals) else "—")
            else:
                txt = i18n.tr("hud.mouse")
            self.text(cx, cy + 48, txt, fs=10)
            sub = (label_of(by_btn.get("l3")) if names else label_of(by_btn.get("r3")))
            self.text(cx, cy + 70, "%s %s" % ("L3" if names else "R3", sub),
                      fill=C_DIM, fs=8, bold=False)

        # PS / Create / Options
        self.node(350, 226, 13, label_of(by_btn.get("ps")), outline=C_EDGE)
        self.text(292, 152, label_of(by_btn.get("create")), fs=8, anchor="e")
        self.text(408, 152, label_of(by_btn.get("options")), fs=8, anchor="w")


    def safe_draw(self):
        try:
            self.draw()
        except Exception as e:
            try:
                self.c.delete("all")
                self.c.create_text(20, 60, anchor="w", text=i18n.tr("hud.drawfail", err=e),
                                   fill="#ff8080", font=(i18n.font_family(), 9))
            except Exception:
                pass

    def run(self):
        self.root.mainloop()


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    os.makedirs(RUNTIME, exist_ok=True)
    if os.path.exists(STOP_PATH):
        try:
            os.remove(STOP_PATH)
        except Exception:
            pass
    Overlay(click_through="--click-through" in argv).run()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

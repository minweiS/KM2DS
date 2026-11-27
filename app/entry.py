#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""单入口：一个程序干三种活（打包后只有这一个 exe，靠参数区分角色）。

    程序                → 控制台（PyQt5 界面）
    程序 --km2ds  …     → 键鼠转手柄后端（等价于 python km2ds.py …）
    程序 --overlay …    → 屏幕键位提示（tkinter 透明图层）
    程序 --selftest     → 一键检测（等价于 python km2ds.py --selftest）

为什么单独一个文件：控制台导入 PyQt5 很重，后端/图层不该被它拖累；
打包（PyInstaller）也以本文件为入口，`sys.frozen` 为真时路径会自动算可写目录。
"""

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)


def main(argv=None):
    argv = list(sys.argv if argv is None else argv)
    rest = [a for a in argv[1:] if a not in ("--km2ds", "--overlay", "--selftest")]

    if "--km2ds" in argv:
        import km2ds
        return km2ds.main(rest)
    if "--overlay" in argv:
        import overlay
        return overlay.main(rest)
    if "--selftest" in argv:
        import km2ds
        return km2ds.main(["--selftest"] + rest)
    if "--watchdog" in argv:
        # 光标守护（km2ds 的后台小进程）：显式分派，绝不落到 GUI 去多开一个窗口
        import km2ds
        return km2ds.main(["--watchdog"] + [a for a in rest if a != "--watchdog"])
    if "--repair" in argv:
        # 提权子进程：一次 UAC 做完注册服务/启动/防火墙/装驱动（见 elevator.py）
        import elevator
        return elevator.main(rest)

    import gui
    return gui.main(argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv))

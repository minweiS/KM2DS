# -*- coding: utf-8 -*-
"""pytest 公共配置：把 app/ 加进 sys.path，GUI 走 offscreen，不碰真实设备与用户配置。"""
import os
import sys

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app")
if APP not in sys.path:
    sys.path.insert(0, APP)

# GUI 测试无头运行：没有 DISPLAY 时 PyQt5 默认会直接 abort
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# 界面默认语言固定成中文：测试断言的是中文界面（英文断言另有 test_i18n 里的用例）
os.environ.setdefault("KM2DS_LANG", "zh")

# 测试里不弹向导、不尝试提权重启（会卡在 UAC / 触发真弹窗）
os.environ.setdefault("KM2DS_NO_WIZARD", "1")
os.environ.setdefault("KM2DS_NO_ADMIN_PROMPT", "1")

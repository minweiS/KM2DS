# -*- coding: utf-8 -*-
"""键鼠 -> 虚拟 DualSense 的后端模块包（上游 VIIPER 负责"造出手柄"，这里负责"把手柄数据喂进去"）。

拆分自 app/km2ds.py（2026-11-24 重构），对外行为与拆分前一致；
入口仍是 app/km2ds.py。模块划分：

    config.py   路径常量 / DEFAULT_CONFIG / 容错读取（cfg_num 等）
    capture.py  VK 表 + 低级键鼠钩子 InputCapture
    win32.py    Win32 常量与 API、DPI、单实例、前台进程、日志、UAC
    hid.py      真实 DualSense 枚举与独占、HID 回读
    switch.py   虚拟/真实手柄切换、Pause 处理
    server_api.py  上游 VIIPER 管理 API、bus 记账、PadSession、独占调度
    rawinput.py Raw Input 鼠标读取（实验性）
    state.py    35 字节 InputState、提示音、状态文件
    cursor.py   隐藏光标与看门狗
    runtime.py  config.json -> 运行时字段
    mouse.py    鼠标位移 -> 右摇杆的纯函数
"""

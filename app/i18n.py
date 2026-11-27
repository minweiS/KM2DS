# -*- coding: utf-8 -*-
"""界面文字的单一来源：所有可见文字都走 `tr(key)`，zh / en 两张表。

约定
----
- 只放**界面文字**：窗口标题、控件、提示、弹窗、日志、图层文字。
  后端（km2ds / 抓键 / 协议）打印的中文不在这里，界面上用「运行日志」标题说明原文照录。
- 键名用语义路径（`nav.keys`、`set.card.feel`），不写「中文 → 中文」这种映射，改措辞只动表。
- `adv.` 开头的键是**高级信息 / 原文诊断**：允许出现技术名词（服务名、端口、键名、枚举值）。
  中文界面去术语的测试会跳过这一段；其余键一律不许出现内部名词。
- 占位符写成 `%(name)s`，两张表必须一致；`tr("k", n=1)` 按 `%` 格式化。

语言选择
--------
`config.json` 的 `"lang"`（`zh` / `en`）优先；没有就跟随系统显示语言。
`set_lang()` 之后各页调 `retranslate()` 即时换文字，不用重启。
"""

import ctypes
import json
import os

LANGS = ("zh", "en")

# ============================ 中文表 ============================
ZH = {

    # ---- 通用 / 窗口 ----
    "app.title": "KM2DS 控制台",
    "app.tagline": "键鼠 → PS5 手柄",
    "adv.path.where": "数据位置：%(path)s（%(where)s）",
    "app.brand": "KM2DS",
    "nav.overview": "概览",
    "nav.keys": "键位对照",
    "nav.settings": "设置",
    "side.hint": "Ctrl+C 只停后台程序\n关掉本窗口，手柄会继续跑",
    "top.title": "控制台",
    "top.start_all": "全部启动",
    "top.stop_all": "全部停止",
    "lang.to_en": "English",
    "lang.to_zh": "中文",
    "log.title": "运行日志（诊断用，原文）",

    # ---- 弹窗按钮 ----
    "dlg.btn.ok": "确定",
    "dlg.btn.cancel": "取消",
    "dlg.btn.yes": "是",
    "dlg.btn.no": "否",
    "dlg.btn.save": "保存",
    "dlg.btn.discard": "不保存",

    # ---- 键名（键盘 / 鼠标，界面短名）----
    "key.0": "0",
    "key.Backspace": "退格",
    "key.Enter": "回车",
    "key.Space": "空格",
    "key.Shift": "Shift",
    "key.Ctrl": "Ctrl",
    "key.Alt": "Alt",
    "key.Tab": "Tab",
    "key.Esc": "Esc",
    "key.ScrollLock": "ScrLk",
    "key.MouseLeft": "鼠标左",
    "key.MouseRight": "鼠标右",
    "key.MouseMiddle": "鼠标中",
    "key.Mouse4": "鼠标4",
    "key.Mouse5": "鼠标5",
    "key.Up": "↑",
    "key.Down": "↓",
    "key.Left": "←",
    "key.Right": "→",
    "key.PrintScreen": "PrtSc",
    "key.Win": "Win",
    "key.Apps": "菜单键",
    "key.MediaNext": "下一曲",
    "key.MediaPrev": "上一曲",
    "key.MediaStop": "停止",
    "key.MediaPlay": "播放/暂停",
    "key.VolumeMute": "静音",
    "key.VolumeDown": "音量-",
    "key.VolumeUp": "音量+",
    "key.NumMul": "小键盘 *",
    "key.NumAdd": "小键盘 +",
    "key.NumSub": "小键盘 -",
    "key.NumDot": "小键盘 .",
    "key.NumDiv": "小键盘 /",

    # ---- 图层上的短名（只放与主界面不同的项）----
    "hud_key.MouseLeft": "左键",
    "hud_key.MouseRight": "右键",
    "hud_key.MouseMiddle": "中键",
    "hud_key.Mouse4": "M4",
    "hud_key.Mouse5": "M5",
    "hud_key.Apps": "菜单",
    "hud_key.MediaNext": "下曲",
    "hud_key.MediaPrev": "上曲",
    "hud_key.MediaPlay": "播放",
    "hud_key.VolumeDown": "音-",
    "hud_key.VolumeUp": "音+",
    "hud_key.CapsLock": "Caps",
    "hud_key.Insert": "Ins",
    "hud_key.Delete": "Del",
    "hud_key.PageUp": "PgUp",
    "hud_key.PageDown": "PgDn",

    # ---- 手柄按键 ----
    "face.square": "□ 方块",
    "face.cross": "✕ 叉",
    "face.circle": "○ 圆圈",
    "face.triangle": "△ 三角",
    "face.l1": "L1",
    "face.r1": "R1",
    "face.l3": "L3 左摇杆按下",
    "face.r3": "R3 右摇杆按下",
    "face.options": "Options",
    "face.create": "Create",
    "face.ps": "PS 键",
    "face.touchpad": "触摸板按下",

    # ---- 摇杆 / 十字键 / 扳机 ----
    "slot.left_up": "左摇杆 上",
    "slot.left_down": "左摇杆 下",
    "slot.left_left": "左摇杆 左",
    "slot.left_right": "左摇杆 右",
    "slot.rt": "右摇杆",
    "slot.up": "十字键 上",
    "slot.down": "十字键 下",
    "slot.left": "十字键 左",
    "slot.right": "十字键 右",
    "slot.l2": "L2 扳机",
    "slot.r2": "R2 扳机",

    # ---- 手柄型号 ----
    "device.dualsense": "PS5 手柄（DualSense）",
    "device.dualsenseedge": "PS5 精英手柄（DualSense Edge）",

    # ---- 概览 ----
    "ov.card.service": "虚拟手柄驱动服务",
    "ov.card.pad": "键鼠转手柄",
    "ov.card.hud": "屏幕键位提示",
    "state.checking": "检测中…",
    "state.running": "运行中",
    "state.stopped": "未运行",
    "state.real_pad": "真实手柄",
    "state.keyboard": "键鼠",
    "state.virtual_pad": "虚拟手柄",
    "btn.restart": "启动 / 重启",
    "btn.start": "启动",
    "btn.stop": "停止",
    "btn.show": "显示提示",
    "btn.close": "关闭提示",
    "ov.svc.detail.up": "已连接，可以开始用了",
    "ov.svc.detail.down": "没有运行。点「启动 / 重启」试着拉起来（需要管理员权限）",
    "ov.pad.detail.none": "还没启动。点「启动」",
    "ov.pad.detail.ds": "已交给真实手柄。想回来用键鼠，按切换键切回",
    "ov.pad.detail.keyboard": "运行中，键鼠正常使用",
    "ov.pad.detail.gamepad": "运行中，键鼠正在控制手柄",
    "ov.pad.detail.running": "运行中",
    "ov.hud.detail.on": "正在屏幕上显示键位",
    "ov.hud.detail.off": "没有显示。点「显示提示」",
    "ov.tip.basic": "三步就能用：\n① 点右上角「全部启动」\n② 点下面「显示提示」，屏幕上会列出每个手柄按键用的是哪个键\n③ 进游戏后，按 %(toggle)s 在「键鼠控制」和「虚拟手柄」之间切换\n\n被映射的键在「虚拟手柄」状态下会被吞掉，想打字先按 %(toggle)s 放行。",
    "ov.tip.full": "三步就能用：\n① 点右上角「全部启动」\n② 点下面「显示提示」，屏幕上会列出每个手柄按键用的是哪个键\n③ 进游戏后：按 %(toggle)s 在「键鼠控制」和「虚拟手柄」之间切换；想换成真实手柄，按 %(mute)s（串流端会重新连一次设备）\n\n被映射的键在「虚拟手柄」状态下会被吞掉，想打字先按 %(toggle)s 放行。",
    "ov.cfg.title": "当前设置",
    "ov.cfg.line": "切换键 %(toggle)s ｜ 换真实手柄 %(mute)s ｜ 手柄型号 %(device)s ｜ 已绑 %(n)d 个键%(alpha)s",
    "ov.cfg.fail": "读不到设置文件，可能被删掉或者格式坏了",
    "ov.cfg.tip.path": "配置文件：%(path)s",
    "ov.cfg.alpha": " ｜ 提示层透明度 %(a)d%%",
    "btn.wizard": "打开向导",
    "btn.selftest": "一键检测",
    "ov.selftest.hint": "临时建一个虚拟手柄再读回来，几秒钟；结果写在下面的日志里",

    # ---- 屏幕键位提示页 ----
    "keys.title": "键位对照",
    "keys.save": "保存",
    "keys.hint": "点右边的「改」再按下你想用的键；改完点「保存」，正在运行的程序会立刻用上新键位。",
    "keys.hint.dirty": "● 还有 %(n)d 处没保存，点右上角「保存」",
    "keys.th.button": "手柄按键",
    "keys.th.key": "现在绑的键",
    "keys.th.action": "操作",
    "keys.btn.rebind": "改",
    "keys.load.fail": "设置文件读不出来：%(err)s",
    "keys.load.notobj": "设置文件的内容不对（顶层不是一组设置），先按空设置显示",
    "keys.log.loadfail": "[!] %(err)s（读不出来的时候不允许保存，免得把键位写没）",
    "keys.dlg.title": "按下你要用的键",
    "keys.dlg.conflict.gone": "%(new)s 已经绑给「%(other)s」。如果改给「%(target)s」，原来那个键就空出来了，继续吗？",
    "keys.dlg.conflict.dup": "改完之后出现重复占用：\n\n%(list)s\n\n仍要保留这个改法吗？",
    "keys.log.dropped": "已放弃这次改键（其它未保存改动保留）",
    "keys.log.dups": "[!] 存在键位冲突（保存时会被拦下）：%(list)s",
    "keys.log.rebind": "改键：%(key)s → %(new)s（记得保存）",
    "keys.log.saved": "键位已保存，后端会在 1 秒内自动加载",
    "keys.warn.title": "设置没读进来，先别保存",
    "keys.warn.text": "上次读设置失败（%(err)s）。现在保存会把键位写成空的。\n先把设置文件修好（或用备份目录里的备份恢复）再保存。",
    "dlg.conflict.title": "键位重复",
    "dlg.conflict.text": "这些键被重复用到了，先改掉再保存：\n\n",
    "dlg.saved.title": "已保存",
    "keys.info.saved": "已保存，正在运行的程序会自动用上新键位。",
    "dlg.savefail.title": "保存失败",
    "cfl.stick": "摇杆 %(slot)s",
    "cfl.dpad": "十字键 %(slot)s",
    "cfl.trig": "扳机 %(slot)s",
    "cfl.toggle": "切换键",
    "cfl.mute": "静音键",
    "cfl.touchpad": "触摸板模式键",
    "cfl.r2half": "R2 半按键",
    "cfl.l2half": "L2 半按键",
    "cfl.dup": "%(key)s（%(a)s / %(b)s）",

    # ---- 设置页 ----
    "set.save": "保存",
    "set.card.behavior": "基本",
    "set.card.feel": "手感",
    "set.card.mouse": "鼠标转视角",
    "set.card.hud": "屏幕键位提示的外观",
    "set.card.old": "高级（旧功能，不建议开启）",
    "set.lbl.toggle": "切换键（虚拟手柄 / 键鼠）",
    "set.lbl.mute": "切换键（真实手柄 / 虚拟手柄）",
    "set.lbl.device": "手柄型号",
    "set.lbl.hz": "发送速率（次/秒）",
    "set.lbl.focus": "只在指定程序里生效",
    "set.placeholder.focus": "留空 = 所有程序；例：chiaki-ng.exe, game.exe",
    "set.tip.focus": "只有这些程序在前面时才接管键鼠，切到桌面就自动放行",
    "set.tip.device": "换型号后要重开一次手柄才生效",
    "set.tip.hz": "每秒向手柄发送多少次，30–1000；保存后马上生效",
    "set.chk.active": "启动后立即用键鼠控制（重启手柄后生效）",
    "set.chk.cursor": "控制手柄时隐藏鼠标指针（马上生效）",
    "set.chk.hold": "启动时抢占真实手柄（旧做法，多数串流软件下无效）",
    "set.lbl.minput": "鼠标数据来源",
    "set.lbl.mmode": "怎么转成摇杆",
    "set.chk.invy": "上下反转",
    "set.exp.suffix": "（高级）",
    "set.hud.alpha": "提示层透明度",
    "set.btn.resetpos": "把提示层挪回左上角",
    "set.hud.tip": "透明度拖动就生效；位置下次点「显示提示」时生效。",
    "set.adv.btn": "▸ 高级（旧功能与内部信息）",
    "set.adv.hide": "▾ 收起高级信息",
    "adv.set.info.title": "内部名称（查文档、报问题时用）",
    "adv.set.info.body": "驱动服务：Windows 计划任务「VIIPER Server」\n后端程序：km2ds.py（点「一键检测」等于跑 km2ds --selftest）\n设置文件：config.json；提示层的位置和透明度在 overlay.json\n端口：USBIP 3241 ｜ 管理 API 3242\n配置键名：toggle_key / mute_key / start_active / hide_cursor / exclusive_hold / device_type / send_hz / mouse_input / mouse_mode\n可选值：cursor / raw ｜ position / velocity ｜ dualsense / dualsenseedge ｜ Raw Input",
    "set.log.loadfail": "[!] %(err)s（读不出来的时候不允许保存）",
    "set.dlg.pick_toggle": "按下新的切换键",
    "set.dlg.pick_mute": "按下新的「真实手柄 / 虚拟手柄」切换键",
    "set.log.key_changed": "切换键改成 %(key)s 了（记得保存）",
    "set.log.hudalp_writefail": "[!] 写位置失败：%(err)s",
    "set.log.hud_reset": "提示层位置已重置（下次「显示提示」生效）",
    "set.warn.hz.title": "发送速率不对",
    "set.warn.hz.text": "保留原来的值 %(hz)d（范围 30–1000）",
    "set.log.saved": "设置已保存（键位、手感、发送速率马上生效；换型号、启动后立即控制要重开手柄）",
    "set.info.saved.text": "已保存。\n\n马上生效：键位、灵敏度 / 曲线 / 平滑 / 死区、发送速率、隐藏鼠标指针、切换键、只在指定程序里生效\n重开手柄：手柄型号、启动后立即用键鼠控制\n重开提示层：透明度、位置",

    # ---- 配置项标签（schema 的 label_key = cfg.<键名>）----
    "cfg._说明": "说明文字（程序不读）",
    "cfg.toggle_key": "切换键（虚拟手柄 / 键鼠）",
    "cfg.mute_key": "切换键（真实手柄 / 虚拟手柄）",
    "cfg.start_active": "启动后立即用键鼠控制",
    "cfg.exclusive_hold": "启动时抢占真实手柄（旧做法）",
    "cfg.device_type": "手柄型号",
    "cfg.send_hz": "发送速率（次/秒）",
    "cfg.deadzone": "摇杆死区",
    "cfg.mouse_sens": "鼠标灵敏度（100 为基准，越大越容易推满）",
    "cfg.mouse_smooth": "平滑（越大越跟手，1.0 不过滤）",
    "cfg.mouse_curve": "曲线（1.0 直线，>1 小幅度更精细）",
    "cfg.stick_smooth": "摇杆渐压（越大越硬）",
    "cfg.trigger_smooth": "扳机渐压（越大越硬）",
    "cfg.mouse_input": "鼠标数据来源",
    "cfg.mouse_mode": "怎么转成摇杆",
    "cfg.mouse_tau_ms": "反应延迟（毫秒，越大越平滑越迟钝）",
    "cfg.mouse_full_speed": "推满摇杆所需速度（像素/秒）",
    "cfg.anti_deadzone": "最小输出（抬高小幅输出，绕过游戏死区）",
    "cfg.invert_y": "上下反转（按速度映射时有效）",
    "cfg.mouse_dz": "抖动过滤（小于此值的移动丢掉）",
    "cfg.hide_cursor": "控制手柄时隐藏鼠标指针",
    "cfg.focus_processes": "只在下列程序里生效（留空 = 所有程序）",
    "cfg.touchpad_key": "触摸板键（按住时鼠标控制触摸板，左键 = 点按）",
    "cfg.r2_half_key": "R2 半按（按住时右扳机输出 50%）",
    "cfg.l2_half_key": "L2 半按（按住时左扳机输出 50%）",
    "cfg.bindings": "按键映射",
    "cfg.sticks": "左摇杆",
    "cfg.dpad": "十字键",
    "cfg.triggers": "扳机",

    # ---- 高级信息（允许技术名词：原文诊断、路径、端口、键名）----
    # ---- 环境检查 / 向导 / 下载（第 4-5 步）----
    "chk.title": "环境检查",
    "chk.sub": "四项都通过就能直接开工；没过的点右边按钮，程序会告诉你下一步做什么。",
    "chk.pass": "通过",
    "chk.fail": "未通过",
    "chk.unknown": "待检查",
    "chk.all.ok": "四项全部通过，点右上角「全部启动」开始。",
    "chk.next": "下一步：%(item)s",
    "chk.item.admin": "管理员权限",
    "chk.item.driver": "手柄驱动",
    "chk.item.driver.tip": "上游叫 usbip-win2（vadimgrn/usbip-win2）。装好后 Windows 才认得虚拟手柄。",
    "chk.item.viiper": "虚拟手柄服务程序",
    "chk.item.service": "驱动服务在运行",
    "chk.btn.admin": "以管理员重启",
    "chk.btn.driver": "安装驱动",
    "chk.btn.driver.local": "本地安装",
    "chk.btn.viiper": "下载",
    "chk.btn.viiper.local": "本地安装",
    "chk.btn.viiper.page": "下载页",
    "chk.btn.service": "启动",
    "chk.btn.recheck": "重新检查",
    "chk.detail.admin": "没有管理员权限：启停服务、安装驱动会失败。",
    "chk.detail.driver": "手柄驱动没装：虚拟手柄不会被系统识别。",
    "chk.detail.viiper": "服务程序还没下载：没有它就没有手柄。",
    "chk.detail.service": "驱动服务没在跑：点「启动」把它拉起来。",
    "job.working": "正在处理…",
    "job.progress": "已下载 %(done)s / %(total)s",
    "job.cancel": "取消",
    "job.cancelling": "正在取消…",
    "job.done": "完成",
    "job.fail": "失败",
    "wiz.title": "首次使用向导",
    "wiz.intro": "按顺序把这四项弄好，之后就不用再管；随时可以从概览页的「环境检查」重看。",
    "wiz.step": "第 %(n)d 步 / 共 %(total)d 步",
    "wiz.hint.admin": "先拿管理员权限：点「以管理员重启」，程序会自己重启一次。",
    "wiz.hint.driver": "装手柄驱动（usbip-win2）。装完要重启电脑，重启后回到这一步继续。",
    "wiz.hint.viiper": "下载虚拟手柄服务程序；没网就点「下载页」用浏览器下，再选「本地安装」。",
    "wiz.hint.service": "点「启动」把驱动服务拉起来，这一项通过后就能用了。",
    "wiz.all.ok": "全部就绪，可以进游戏了。",
    "wiz.repair": "一键修复",
    "wiz.next": "下一步",
    "wiz.finish": "完成",
    "wiz.close": "稍后",
    # ---- 错误/状态（上游与服务层只返回错误码，文案在这里）----
    "err.size": "文件大小不对：实际 %(got)d 字节，应为 %(want)d 字节（可能没下完）",
    "err.read": "读不了这个文件：%(err)s",
    "err.hash": "内容校验没通过：期望 %(want)s…，实际 %(got)s…",
    "err.inner": "安装包里没有 %(name)s，这不是完整的安装包。",
    "err.zip": "安装包打不开：%(err)s",
    "err.exe_hash": "解出来的 %(name)s 校验没通过：期望 %(want)s…，实际 %(got)s…",
    "err.write": "写文件失败：%(err)s",
    "err.copy": "复制失败：%(err)s",
    "err.driver_hash": "驱动安装包校验没通过：期望 %(want)s…，实际 %(got)s…",
    "err.present.size": "文件大小不对（可能没下完），重新下载一次即可。",
    "err.present.hash": "文件被改动过（哈希不匹配），删掉后重新下载。",
    "err.present.missing": "还没下载",
    "err.present.read": "文件读不了：%(err)s",
    "err.ok.zip": "已安装 %(name)s（许可证 licenses.txt 已一并放到 bin）",
    "err.ok.exe": "已安装 %(name)s",
    "err.drv.query": "查不到驱动信息：需要管理员权限，或者系统里没有 pnputil。",
    "err.drv.missing": "没有找到手柄驱动（虚拟手柄需要它，点「安装驱动」）。",
    "err.svc.noresp": "驱动服务没有响应（没启动或端口被占用）。",
    "err.noprobe": "这一项没有可用的检测方法。",
    "err.admin.need": "切换真实手柄、装驱动、改服务都需要管理员权限；点「以管理员重启」再授权一次即可。",
    "err.unknown": "出错了（代码 %(code)s）。把这句话发给我们，就能查到具体原因。",
    "up.dl.title": "下载虚拟手柄服务程序",
    "up.dl.working": "正在下载…",
    "up.dl.cancelled": "已取消下载。",
    "up.dl.fail": "下载失败：%(err)s。网络不通就点「下载页」用浏览器下，再选「本地安装」。",
    "up.dl.timeout": "连不上 GitHub（网络超时）。点「下载页」用浏览器下好，再用「本地安装」选那个文件即可。",
    "up.dl.ssl": "这个 Python 环境的系统证书不全，校验不了 GitHub 的 HTTPS。点「下载页」用浏览器下，再用「本地安装」选文件（不绕过证书校验）。",
    "up.verify.fail": "校验没通过：%(err)s（文件不完整或被改过）",
    "up.verify.fail.part": "校验没通过：%(err)s（下载的半截文件已删掉，重新下一次）",
    "up.ok": "已装好。",
    "up.local.caption": "选择下载好的文件",
    "up.local.filter.viiper": "安装包 (*.zip *.exe)",
    "up.local.bad.title": "文件类型不认识",
    "up.local.bad.text": "请选 zip 或 exe。",
    "drv.dl.title": "下载手柄驱动",
    "drv.downloading": "正在下载驱动安装包…",
    "drv.done.needreboot": "驱动装好了，需要重启电脑；重启后从第 ② 步继续。",
    "drv.install.fail": "驱动安装失败：%(err)s",
    "drv.needadmin": "安装驱动需要管理员权限，请先点「以管理员重启」。",
    "drv.local.caption": "选择驱动安装包（USBip 的 .exe）",
    "drv.local.filter": "驱动安装包 (*.exe)",
    "drv.local.ok": "驱动安装包校验通过，正在交给安装程序。",
    "admin.restart.title": "需要管理员权限",
    "admin.restart.text": "切换回键鼠、启停驱动服务、安装驱动都要管理员权限。点「以管理员重启」继续；取消的话这些功能会显示为不可用。",
    "admin.restart.btn": "以管理员重启",
    "admin.restart.fail": "提权重启失败（错误码 %(code)d），继续以普通权限运行。",
    "svc.repair.title": "一键修复",
    "svc.repair.working": "正在注册服务并配置防火墙…",
    "svc.repair.done": "修复完成：驱动服务已注册并启动。",
    "svc.repair.pending": "服务已就绪。还有一步需要你在它的窗口里完成：",
    "drv.installer.open": "安装程序已打开，请在它的窗口里完成安装（装完它自己会提示是否重启）。",
    "svc.repair.partial": "部分步骤没成功：%(list)s",
    "svc.repair.uacfail": "提权被拒绝或失败（错误码 %(code)d），没有做任何改动。",
    "svc.task.name": "虚拟手柄驱动服务",
    "svc.task.stale": "发现同名的旧服务指向别的目录（%(path)s），点「一键修复」改成当前位置。",
    "svc.log.registered": "服务已注册到当前目录",
    "svc.log.fw": "防火墙规则已配置（仅本机 127.0.0.1）",
    "svc.log.fw.skip": "防火墙规则已存在，跳过",

    "adv.set.tip.toggle": "config.json 里的 toggle_key（虚拟手柄 / 键鼠 切换）",
    "adv.set.tip.mute": "config.json 里的 mute_key（真实手柄 / 虚拟手柄 切换）",
    "set.val.minput.cursor": "跟随鼠标光标（旧方式）",
    "set.val.minput.raw": "直接读鼠标（不碰光标，推荐）",
    "set.val.mmode.position": "按移动的距离",
    "set.val.mmode.velocity": "按移动的速度",
    "adv.path.portable": "程序所在目录，可写",
    "adv.path.localappdata": "程序目录不可写，已改用本机用户目录",
    "adv.set.info.paths": "数据位置：%(path)s",
    "adv.set.tip.device": "device_type：dualsense / dualsenseedge，改完要重开 km2ds",
    "adv.set.tip.hz": "send_hz，每秒推送次数，30–1000；保存后立即生效",
    "adv.set.chk.active": "start_active（重开 km2ds 生效）",
    "adv.set.chk.cursor": "hide_cursor（即时生效）",
    "adv.set.chk.hold": "exclusive_hold（旧方案，串流客户端下通常无效；重开 km2ds 生效）",
    "adv.set.tip.minput": "mouse_input：cursor = 光标差分（旧逻辑，会锁光标/可隐藏）；raw = Raw Input（不读光标、不动光标、不隐藏光标）",
    "adv.set.tip.mmode": "mouse_mode：position = 按位移映射（旧逻辑）；velocity = 按速度映射（px/s → 摇杆，停手 60 ms 内归零）",
    "adv.set.chk.invy": "invert_y，仅 mouse_mode=velocity 时有效",
    "adv.set.exp.tip": "只有把 mouse_input / mouse_mode 改成 raw / velocity 才会变手感；保持 cursor + position 时与旧版本完全一致。",
    "adv.ov.svc.detail.up": "USBIP 端口 3241 ｜ 管理 API 端口 3242",
    "adv.ov.svc.detail.down": "计划任务「VIIPER Server」未运行（需要管理员）",
    "adv.ov.pad.detail.gamepad": "键鼠接管中 · PID %(pid)d",
    "adv.ov.hud.detail.on": "PID %(pid)d",
    "adv.keys.load.fail": "config.json 读取失败：%(err)s",
    "adv.keys.log.loadfail": "[!] %(err)s（读取失败期间保存会被拒绝）",
    "adv.log.selftest.noout": "    （子进程无输出，退出码 %(code)s；换 python.exe 也失败时看 runtime\\km2ds.log）",
    "adv.log.pad.already": "手柄已经在运行（PID %(pid)d）",
    "adv.log.pad.starting": "正在启动键鼠转手柄…",
    "adv.log.pad.elevfail": "提权失败(错误 %(code)d)，改为普通启动（不再二次弹 UAC；服务没在跑时无法自动拉起）",
    "adv.log.pad.stopped": "已停止手柄（PID %(pid)d）",
    "adv.log.hud.already": "键位提示已经在显示（进程 %(pid)d），不重复开",
    "adv.log.svc.restart": "重启 VIIPER 服务…",
    "adv.log.svc.start_fail": "启动失败：%(out)s（该任务以管理员身份运行，需要以管理员启动本控制台）",
    "adv.log.svc.start_ok": "已下发启动指令，等待 API 3242 就绪",
    "adv.log.svc.stop": "停止 VIIPER 服务…",
    "adv.log.svc.stop_fail": "停止失败：%(out)s（需要以管理员身份运行本控制台）",
    "adv.log.svc.stopped": "VIIPER 服务已停止",
    "adv.log.ready": "就绪。建议顺序：① 全部启动 ② 显示提示 ③ 游戏里按 %(toggle)s 切换",

    # ---- 其它日志 / 弹窗 ----
    "log.selftest.running": "检测已经在跑，等它结束",
    "log.selftest.result": "一键检测 %(status)s ｜ 回读状态 %(report)s",
    "log.selftest.tail": "    %(line)s",
    "log.selftest.start": "开始一键检测（临时建一个虚拟手柄，几秒）…",
    "status.pass": "通过",
    "status.fail": "未通过",
    "log.pad.notrunning": "键鼠转手柄没在运行",
    "log.pad.fail": "启动失败：%(err)s（详情看下面的日志）",
    "log.pad.stopsig_fail": "停止请求发不出去：%(err)s",
    "log.pad.kill": "没响应停止请求，强制结束（鼠标指针会自动恢复）",
    "log.hud.starting": "正在显示屏幕键位提示…",
    "log.hud.fail": "显示失败：%(err)s",
    "log.hud.notrunning": "屏幕键位提示没在运行",
    "log.hud.closing": "正在关闭屏幕键位提示…",
    "log.hud.close_fail": "关闭失败：%(err)s",
    "dlg.unsaved.title": "有未保存的改动",
    "dlg.unsaved.text": "%(what)s，切换页面会丢失。要现在保存吗？",
    "dlg.unsaved.keys": "键位有 %(n)d 处改动还没保存",
    "dlg.unsaved.settings": "设置页有改动还没保存",
    "keys.dlg.unsupported": "这个键暂时不支持（错误码 0x%(vk)02X），换一个\n按 Esc 取消",
    "keys.dlg.tip": "直接按下想用的键\n（Alt / Win / 媒体键 / 鼠标侧键都认；按 Esc 取消）",

    # ---- 提示层（overlay）----
    "hud.drag": "拖动",
    "hud.status.real": "● 当前：真实手柄",
    "hud.status.gamepad": "● 当前：虚拟手柄·手柄模式",
    "hud.status.keyboard": "● 当前：虚拟手柄·键鼠模式",
    "hud.status.off": "○ 键鼠转手柄未启动",
    "hud.switch": "切换 %(key)s",
    "hud.warn.nocfg": "⚠ 读不到设置，键位不会更新",
    "hud.warn.badcfg": "⚠ 设置格式不对，沿用上一次的",
    "hud.mouse": "鼠标",
    "hud.drawfail": "提示层画不出来：%(err)s",
    "hud.none": "—",
}

# ============================ 英文表 ============================
EN = {

    # ---- 通用 / 窗口 ----
    "app.title": "KM2DS Console",
    "app.tagline": "Keyboard → PS5\ncontroller",
    "app.brand": "KM2DS",
    "nav.overview": "Overview",
    "nav.keys": "Key mapping",
    "nav.settings": "Settings",
    "side.hint": "Ctrl+C stops the backend\nClosing this window keeps the controller running",
    "top.title": "Console",
    "top.start_all": "Start all",
    "top.stop_all": "Stop all",
    "lang.to_en": "English",
    "lang.to_zh": "中文",
    "log.title": "Run log (diagnostic, raw)",

    # ---- 弹窗按钮 ----
    "dlg.btn.ok": "OK",
    "dlg.btn.cancel": "Cancel",
    "dlg.btn.yes": "Yes",
    "dlg.btn.no": "No",
    "dlg.btn.save": "Save",
    "dlg.btn.discard": "Don't save",

    # ---- 键名（键盘 / 鼠标，界面短名）----
    "key.0": "0",
    "key.Backspace": "Backspace",
    "key.Enter": "Enter",
    "key.Space": "Space",
    "key.Shift": "Shift",
    "key.Ctrl": "Ctrl",
    "key.Alt": "Alt",
    "key.Tab": "Tab",
    "key.Esc": "Esc",
    "key.ScrollLock": "ScrLk",
    "key.MouseLeft": "Mouse L",
    "key.MouseRight": "Mouse R",
    "key.MouseMiddle": "Mouse M",
    "key.Mouse4": "Mouse 4",
    "key.Mouse5": "Mouse 5",
    "key.Up": "↑",
    "key.Down": "↓",
    "key.Left": "←",
    "key.Right": "→",
    "key.PrintScreen": "PrtSc",
    "key.Win": "Win",
    "key.Apps": "Menu",
    "key.MediaNext": "Next",
    "key.MediaPrev": "Prev",
    "key.MediaStop": "Stop",
    "key.MediaPlay": "Play/Pause",
    "key.VolumeMute": "Mute",
    "key.VolumeDown": "Vol-",
    "key.VolumeUp": "Vol+",
    "key.NumMul": "Num *",
    "key.NumAdd": "Num +",
    "key.NumSub": "Num -",
    "key.NumDot": "Num .",
    "key.NumDiv": "Num /",

    # ---- 图层上的短名（只放与主界面不同的项）----
    "hud_key.MouseLeft": "LMB",
    "hud_key.MouseRight": "RMB",
    "hud_key.MouseMiddle": "MMB",
    "hud_key.Mouse4": "M4",
    "hud_key.Mouse5": "M5",
    "hud_key.Apps": "Menu",
    "hud_key.MediaNext": "Next",
    "hud_key.MediaPrev": "Prev",
    "hud_key.MediaPlay": "Play",
    "hud_key.VolumeDown": "Vol-",
    "hud_key.VolumeUp": "Vol+",
    "hud_key.CapsLock": "Caps",
    "hud_key.Insert": "Ins",
    "hud_key.Delete": "Del",
    "hud_key.PageUp": "PgUp",
    "hud_key.PageDown": "PgDn",

    # ---- 手柄按键 ----
    "face.square": "□ Square",
    "face.cross": "✕ Cross",
    "face.circle": "○ Circle",
    "face.triangle": "△ Triangle",
    "face.l1": "L1",
    "face.r1": "R1",
    "face.l3": "L3 Left stick press",
    "face.r3": "R3 Right stick press",
    "face.options": "Options",
    "face.create": "Create",
    "face.ps": "PS",
    "face.touchpad": "Touchpad press",

    # ---- 摇杆 / 十字键 / 扳机 ----
    "slot.left_up": "Left stick up",
    "slot.left_down": "Left stick down",
    "slot.left_left": "Left stick left",
    "slot.left_right": "Left stick right",
    "slot.rt": "Right stick",
    "slot.up": "D-pad up",
    "slot.down": "D-pad down",
    "slot.left": "D-pad left",
    "slot.right": "D-pad right",
    "slot.l2": "L2 trigger",
    "slot.r2": "R2 trigger",

    # ---- 手柄型号 ----
    "device.dualsense": "PS5 (DualSense)",
    "device.dualsenseedge": "PS5 Edge (DualSense Edge)",

    # ---- 概览 ----
    "ov.card.service": "Virtual controller service",
    "ov.card.pad": "Keyboard → controller",
    "ov.card.hud": "On-screen key hints",
    "state.checking": "Checking…",
    "state.running": "Running",
    "state.stopped": "Not running",
    "state.real_pad": "Real controller",
    "state.keyboard": "Keyboard",
    "state.virtual_pad": "Virtual pad",
    "btn.restart": "Start / restart",
    "btn.start": "Start",
    "btn.stop": "Stop",
    "btn.show": "Show hints",
    "btn.close": "Hide hints",
    "ov.svc.detail.up": "Connected — ready to use",
    "ov.svc.detail.down": "Not running. Try “Start / restart” (needs admin).",
    "ov.pad.detail.none": "Not started yet — press “Start”",
    "ov.pad.detail.ds": "Handed over to the real controller. Press the toggle key to come back.",
    "ov.pad.detail.keyboard": "Running — keyboard works normally",
    "ov.pad.detail.gamepad": "Running — the keyboard is driving the controller",
    "ov.pad.detail.running": "Running",
    "ov.hud.detail.on": "Showing key hints on screen",
    "ov.hud.detail.off": "Hidden — press “Show hints”",
    "ov.tip.basic": "Three steps:\n① Press “Start all” at the top right\n② Press “Show hints” below — the keys behind each controller button appear on screen\n③ In game, press %(toggle)s to switch between keyboard control and the virtual controller\n\nMapped keys are swallowed while the virtual controller is active — press %(toggle)s to type.",
    "ov.tip.full": "Three steps:\n① Press “Start all” at the top right\n② Press “Show hints” below — the keys behind each controller button appear on screen\n③ In game: press %(toggle)s to switch between keyboard control and the virtual controller; press %(mute)s to hand control to the real controller (the streaming client reconnects the device)\n\nMapped keys are swallowed while the virtual controller is active — press %(toggle)s to type.",
    "ov.cfg.title": "Current settings",
    "ov.cfg.line": "Toggle %(toggle)s | Real controller %(mute)s | Controller %(device)s | %(n)d keys bound%(alpha)s",
    "ov.cfg.fail": "Can't read the settings file — deleted or malformed?",
    "ov.cfg.tip.path": "Settings file: %(path)s",
    "ov.cfg.alpha": " | hint opacity %(a)d%%",
    "btn.wizard": "Open wizard",
    "btn.selftest": "Run a check",
    "ov.selftest.hint": "Creates a temporary virtual controller and reads it back — a few seconds; the result shows in the log below",

    # ---- 屏幕键位提示页 ----
    "keys.title": "Key mapping",
    "keys.save": "Save",
    "keys.hint": "Press “Change”, then press the key you want, then press “Save” — the running controller picks it up immediately.",
    "keys.hint.dirty": "● %(n)d unsaved changes — press “Save” at the top right",
    "keys.th.button": "Controller button",
    "keys.th.key": "Current key",
    "keys.th.action": "Action",
    "keys.btn.rebind": "Change",
    "keys.load.fail": "Can't read the settings file: %(err)s",
    "keys.load.notobj": "The settings file has the wrong shape (top level isn't an object); showing an empty config",
    "keys.log.loadfail": "[!] %(err)s (saving is blocked while it can't be read, so bindings aren't wiped)",
    "keys.dlg.title": "Press the key you want",
    "keys.dlg.conflict.gone": "%(new)s is already bound to “%(other)s”. Binding it to “%(target)s” leaves that one without a key. Continue?",
    "keys.dlg.conflict.dup": "This creates duplicate keys:\n\n%(list)s\n\nKeep this change?",
    "keys.log.dropped": "Change discarded (other unsaved edits kept)",
    "keys.log.dups": "[!] Key conflicts (save will be blocked): %(list)s",
    "keys.log.rebind": "Rebind: %(key)s → %(new)s (remember to save)",
    "keys.log.saved": "Bindings saved; the backend reloads within a second",
    "keys.warn.title": "Settings not loaded — don't save yet",
    "keys.warn.text": "Reading the settings failed last time (%(err)s). Saving now would write an empty binding table.\nFix the settings file (or restore a backup from the backup folder) and save again.",
    "dlg.conflict.title": "Duplicate keys",
    "dlg.conflict.text": "These keys are used more than once; fix them before saving:\n\n",
    "dlg.saved.title": "Saved",
    "keys.info.saved": "Saved. The running controller picks it up automatically.",
    "dlg.savefail.title": "Save failed",
    "cfl.stick": "stick %(slot)s",
    "cfl.dpad": "D-pad %(slot)s",
    "cfl.trig": "trigger %(slot)s",
    "cfl.toggle": "toggle key",
    "cfl.mute": "mute key",
    "cfl.touchpad": "touchpad mode key",
    "cfl.r2half": "R2 half-press key",
    "cfl.l2half": "L2 half-press key",
    "cfl.dup": "%(key)s (%(a)s / %(b)s)",

    # ---- 设置页 ----
    "set.save": "Save",
    "set.card.behavior": "Basic",
    "set.card.feel": "Feel",
    "set.card.mouse": "Mouse → camera",
    "set.card.hud": "On-screen hints: look",
    "set.card.old": "Advanced (old options, not recommended)",
    "set.lbl.toggle": "Toggle (virtual controller / keyboard)",
    "set.lbl.mute": "Toggle (real controller / virtual)",
    "set.lbl.device": "Controller model",
    "set.lbl.hz": "Send rate (per second)",
    "set.lbl.focus": "Only in these programs",
    "set.placeholder.focus": "Empty = every program; e.g. chiaki-ng.exe, game.exe",
    "set.tip.focus": "Capture keys only while one of these is in front; the desktop passes through automatically",
    "set.tip.device": "Takes effect after restarting the controller",
    "set.tip.hz": "How many updates per second, 30–1000; applies right after saving",
    "set.chk.active": "Use the keyboard right after starting (after a controller restart)",
    "set.chk.cursor": "Hide the pointer while controlling the controller (immediate)",
    "set.chk.hold": "Grab the real controller on start (old approach, usually useless with streaming software)",
    "set.lbl.minput": "Mouse data source",
    "set.lbl.mmode": "How it drives the stick",
    "set.chk.invy": "Invert vertical",
    "set.exp.suffix": " (advanced)",
    "set.hud.alpha": "Hint overlay opacity",
    "set.btn.resetpos": "Move the hints back to the corner",
    "set.hud.tip": "Opacity applies while dragging; the position applies next time you press “Show hints”.",
    "set.adv.btn": "▸ Advanced (old options & internal info)",
    "set.adv.hide": "▾ Hide advanced",
    "adv.set.info.title": "Internal names (for docs and bug reports)",
    "adv.set.info.body": "Driver service: Windows scheduled task “VIIPER Server”\nBackend: km2ds.py (“Run a check” runs km2ds --selftest)\nSettings: config.json; hint position and opacity live in overlay.json\nPorts: USBIP 3241 | management API 3242\nConfig keys: toggle_key / mute_key / start_active / hide_cursor / exclusive_hold / device_type / send_hz / mouse_input / mouse_mode\nValues: cursor / raw | position / velocity | dualsense / dualsenseedge | Raw Input",
    "set.log.loadfail": "[!] %(err)s (saving is blocked while it can't be read)",
    "set.dlg.pick_toggle": "Press the new toggle key",
    "set.dlg.pick_mute": "Press the new real/virtual controller toggle key",
    "set.log.key_changed": "Toggle key changed to %(key)s (remember to save)",
    "set.log.hudalp_writefail": "[!] Failed to write the position: %(err)s",
    "set.log.hud_reset": "Hint position reset (applies next time you show them)",
    "set.warn.hz.title": "Invalid send rate",
    "set.warn.hz.text": "Kept the previous value %(hz)d (range 30–1000)",
    "set.log.saved": "Settings saved (bindings, feel and send rate apply immediately; model and use-keyboard-on-start need a controller restart)",
    "set.info.saved.text": "Saved.\n\nImmediate: bindings, sensitivity / curve / smoothing / deadzone, send rate, hidden pointer, toggle keys, per-program capture\nRestart the controller: model, use-keyboard-on-start\nRestart the hints: opacity, position",

    # ---- 配置项标签（schema 的 label_key = cfg.<键名>）----
    "cfg._说明": "Note (not read by the program)",
    "cfg.toggle_key": "Toggle key (virtual controller / keyboard)",
    "cfg.mute_key": "Toggle key (real / virtual controller)",
    "cfg.start_active": "Use the keyboard right after starting",
    "cfg.exclusive_hold": "Grab the real controller on start (old)",
    "cfg.device_type": "Controller model",
    "cfg.send_hz": "Send rate (per second)",
    "cfg.deadzone": "Stick deadzone",
    "cfg.mouse_sens": "Mouse sensitivity (100 = baseline, higher fills the stick sooner)",
    "cfg.mouse_smooth": "Smoothing (higher follows better, 1.0 = no filtering)",
    "cfg.mouse_curve": "Curve (1.0 linear, >1 finer at small movements)",
    "cfg.stick_smooth": "Stick ramp (higher = stiffer)",
    "cfg.trigger_smooth": "Trigger ramp (higher = stiffer)",
    "cfg.mouse_input": "Mouse data source",
    "cfg.mouse_mode": "How it drives the stick",
    "cfg.mouse_tau_ms": "Response delay (ms; higher = smoother but laggier)",
    "cfg.mouse_full_speed": "Speed that fills the stick (pixels/second)",
    "cfg.anti_deadzone": "Minimum output (raises small moves past in-game deadzones)",
    "cfg.invert_y": "Invert vertical (speed mapping only)",
    "cfg.mouse_dz": "Jitter filter (moves smaller than this are dropped)",
    "cfg.hide_cursor": "Hide the pointer while controlling the controller",
    "cfg.focus_processes": "Only in these programs (empty = all programs)",
    "cfg.touchpad_key": "Touchpad key (mouse drives the touchpad while held; left click = tap)",
    "cfg.r2_half_key": "R2 half-press (right trigger at 50% while held)",
    "cfg.l2_half_key": "L2 half-press (left trigger at 50% while held)",
    "cfg.bindings": "Button bindings",
    "cfg.sticks": "Left stick",
    "cfg.dpad": "D-pad",
    "cfg.triggers": "Triggers",

    # ---- 高级信息（允许技术名词：原文诊断、路径、端口、键名）----
    # ---- env check / setup wizard / download (steps 4-5) ----
    "chk.title": "Environment check",
    "chk.sub": "All four must pass before you can work. Press the button on the right for the next step.",
    "chk.pass": "Pass",
    "chk.fail": "Not done",
    "chk.unknown": "Checking",
    "chk.all.ok": "All four passed — press “Start all” at the top right.",
    "chk.next": "Next: %(item)s",
    "chk.item.admin": "Administrator rights",
    "chk.item.driver": "Controller driver",
    "chk.item.driver.tip": "Upstream is usbip-win2 (vadimgrn/usbip-win2). Windows needs it to recognise the virtual controller.",
    "chk.item.viiper": "Virtual controller service program",
    "chk.item.service": "Driver service running",
    "chk.btn.admin": "Restart as admin",
    "chk.btn.driver": "Install driver",
    "chk.btn.driver.local": "From file",
    "chk.btn.viiper": "Download",
    "chk.btn.viiper.local": "From file",
    "chk.btn.viiper.page": "Download page",
    "chk.btn.service": "Start",
    "chk.btn.recheck": "Check again",
    "chk.detail.admin": "No administrator rights: starting the service and installing the driver will fail.",
    "chk.detail.driver": "Driver missing: Windows won't see the virtual controller.",
    "chk.detail.viiper": "Service program not downloaded yet: no program, no controller.",
    "chk.detail.service": "The driver service isn't running — press “Start”.",
    "job.working": "Working…",
    "job.progress": "Downloaded %(done)s / %(total)s",
    "job.cancel": "Cancel",
    "job.cancelling": "Cancelling…",
    "job.done": "Done",
    "job.fail": "Failed",
    "wiz.title": "First-run setup",
    "wiz.intro": "Do these four once, in order. You can reopen them from “Environment check”.",
    "wiz.step": "Step %(n)d of %(total)d",
    "wiz.hint.admin": "Get administrator rights first: press “Restart as admin” and the program restarts once.",
    "wiz.hint.driver": "Install the controller driver (usbip-win2). A reboot is required; setup continues at this step afterwards.",
    "wiz.hint.viiper": "Download the virtual controller service. No network? Use “Download page”, then “From file”.",
    "wiz.hint.service": "Press “Start” to bring the driver service up; then you're good to go.",
    "wiz.all.ok": "Everything is ready.",
    "wiz.repair": "Fix everything",
    "wiz.next": "Next",
    "wiz.finish": "Finish",
    "wiz.close": "Later",
    # ---- errors / states (upstream & service return codes only) ----
    "err.size": "Wrong size: %(got)d bytes, expected %(want)d (download may be incomplete).",
    "err.read": "Can't read that file: %(err)s",
    "err.hash": "Checksum mismatch: expected %(want)s…, got %(got)s…",
    "err.inner": "The archive has no %(name)s — it isn't the official package.",
    "err.zip": "Can't open the archive: %(err)s",
    "err.exe_hash": "The %(name)s inside failed its checksum: expected %(want)s…, got %(got)s…",
    "err.write": "Can't write the file: %(err)s",
    "err.copy": "Can't copy the file: %(err)s",
    "err.driver_hash": "Driver installer checksum mismatch: expected %(want)s…, got %(got)s…",
    "err.present.size": "Wrong size (download may be incomplete) — download it again.",
    "err.present.hash": "The file was modified (checksum mismatch) — delete and download again.",
    "err.present.missing": "Not downloaded yet",
    "err.present.read": "Can't read the file: %(err)s",
    "err.ok.zip": "%(name)s installed (licenses.txt copied to bin as well)",
    "err.ok.exe": "%(name)s installed",
    "err.drv.query": "Can't query drivers: needs administrator rights, or pnputil is missing.",
    "err.drv.missing": "Controller driver not found (the virtual controller needs it — press “Install driver”).",
    "err.svc.noresp": "The driver service isn't responding (not started, or the port is taken).",
    "err.noprobe": "No probe available for this item.",
    "err.admin.need": "Switching to the real controller, installing the driver and fixing the service all need administrator rights — use “Restart as administrator”.",
    "err.unknown": "Something went wrong (code %(code)s). Send us this line and we can look it up.",
    "up.dl.title": "Download the virtual controller service",
    "up.dl.working": "Downloading…",
    "up.dl.cancelled": "Download cancelled.",
    "up.dl.fail": "Download failed: %(err)s. No network? Use “Download page”, then “From file”.",
    "up.dl.timeout": "Can't reach GitHub (network timeout). Use “Download page” in a browser, then “From file” to pick what you downloaded.",
    "up.dl.ssl": "This Python's system certificate store is incomplete, so GitHub's HTTPS can't be verified. Use “Download page” in a browser, then “From file” (we never skip certificate checks).",
    "up.verify.fail": "Verification failed: %(err)s (incomplete or modified file)",
    "up.verify.fail.part": "Verification failed: %(err)s (the partial download was deleted — download it again)",
    "up.ok": "Installed.",
    "up.local.caption": "Choose the downloaded file",
    "up.local.filter.viiper": "Packages (*.zip *.exe)",
    "up.local.bad.title": "Unsupported file",
    "up.local.bad.text": "Pick a .zip or .exe.",
    "drv.dl.title": "Download the controller driver",
    "drv.downloading": "Downloading the driver installer…",
    "drv.done.needreboot": "Driver installed — reboot the PC; setup continues at step ②.",
    "drv.install.fail": "Driver install failed: %(err)s",
    "drv.needadmin": "Installing the driver needs administrator rights — press “Restart as admin”.",
    "drv.local.caption": "Pick the driver installer (.exe from USBip)",
    "drv.local.filter": "Driver installer (*.exe)",
    "drv.local.ok": "Installer verified — handing it to the setup program.",
    "admin.restart.title": "Administrator rights needed",
    "admin.restart.text": "Switching back to the keyboard, starting/stopping the driver service and installing the driver all need administrator rights. Press “Restart as admin”; otherwise those features stay disabled.",
    "admin.restart.btn": "Restart as admin",
    "admin.restart.fail": "Elevated restart failed (code %(code)d); continuing without admin.",
    "svc.repair.title": "Fix everything",
    "svc.repair.working": "Registering the service and configuring the firewall…",
    "svc.repair.done": "Done: the driver service is registered and started.",
    "svc.repair.pending": "The service is ready. One step is still waiting for you in its own window:",
    "drv.installer.open": "The installer is open — please finish in its window (it will ask about rebooting itself).",
    "svc.repair.partial": "Some steps failed: %(list)s",
    "svc.repair.uacfail": "Elevation was denied or failed (code %(code)d); nothing was changed.",
    "svc.task.name": "virtual controller driver service",
    "svc.task.stale": "A service with the same name points elsewhere (%(path)s); press “Fix everything” to repoint it.",
    "svc.log.registered": "Service registered for this folder",
    "svc.log.fw": "Firewall rules configured (127.0.0.1 only)",
    "svc.log.fw.skip": "Firewall rules already exist, skipped",
    "adv.set.tip.toggle": "toggle_key in config.json (switches virtual controller / keyboard)",
    "adv.set.tip.mute": "mute_key in config.json (switches real / virtual controller)",
    "set.val.minput.cursor": "Follow the cursor (old way)",
    "set.val.minput.raw": "Read the mouse directly (moves nothing, recommended)",
    "set.val.mmode.position": "By distance moved",
    "set.val.mmode.velocity": "By speed of movement",
    "adv.path.portable": "program folder (writable)",
    "adv.path.where": "Data location: %(path)s (%(where)s)",
    "adv.path.localappdata": "program folder not writable, using the user folder",
    "adv.set.info.paths": "Data location: %(path)s",
    "adv.set.tip.device": "device_type: dualsense / dualsenseedge — restart km2ds to apply",
    "adv.set.tip.hz": "send_hz, reports per second, 30–1000; applies immediately after saving",
    "adv.set.chk.active": "start_active (takes effect after restarting km2ds)",
    "adv.set.chk.cursor": "hide_cursor (immediate)",
    "adv.set.chk.hold": "exclusive_hold (old approach, usually ineffective with streaming clients; after restarting km2ds)",
    "adv.set.tip.minput": "mouse_input: cursor = cursor delta (old logic, locks/hides the cursor); raw = Raw Input (doesn't read, move or hide the cursor)",
    "adv.set.tip.mmode": "mouse_mode: position = map by displacement (old logic); velocity = map by speed (px/s → stick, zeroed within 60 ms of stopping)",
    "adv.set.chk.invy": "invert_y, only effective with mouse_mode=velocity",
    "adv.set.exp.tip": "Only changing mouse_input / mouse_mode to raw / velocity changes the feel; with cursor + position it is identical to older versions.",
    "adv.ov.svc.detail.up": "USBIP port 3241 | management API port 3242",
    "adv.ov.svc.detail.down": "Scheduled task “VIIPER Server” is not running (needs admin)",
    "adv.ov.pad.detail.gamepad": "Keyboard captured · PID %(pid)d",
    "adv.ov.hud.detail.on": "PID %(pid)d",
    "adv.keys.load.fail": "Failed to read config.json: %(err)s",
    "adv.keys.log.loadfail": "[!] %(err)s (saving is refused while the config can't be read)",
    "adv.log.selftest.noout": "    (no output from the child process, exit code %(code)s; check runtime\\km2ds.log if python.exe fails too)",
    "adv.log.pad.already": "Controller already running (PID %(pid)d)",
    "adv.log.pad.starting": "Starting keyboard-to-controller…",
    "adv.log.pad.elevfail": "Elevation failed (error %(code)d); starting unelevated instead (no second UAC prompt; the service can't be started without admin)",
    "adv.log.pad.stopped": "Controller stopped (PID %(pid)d)",
    "adv.log.hud.already": "The hints are already on screen (process %(pid)d); not starting another",
    "adv.log.svc.restart": "Restarting the VIIPER service…",
    "adv.log.svc.start_fail": "Start failed: %(out)s (that task runs as admin — start this console as admin)",
    "adv.log.svc.start_ok": "Start command sent; waiting for API 3242",
    "adv.log.svc.stop": "Stopping the VIIPER service…",
    "adv.log.svc.stop_fail": "Stop failed: %(out)s (needs this console to run as admin)",
    "adv.log.svc.stopped": "VIIPER service stopped",
    "adv.log.ready": "Ready. Suggested order: ① Start all ② Show hints ③ press %(toggle)s in game to switch",

    # ---- 其它日志 / 弹窗 ----
    "log.selftest.running": "A check is already running; wait for it",
    "log.selftest.result": "Check %(status)s | read-back %(report)s",
    "log.selftest.tail": "    %(line)s",
    "log.selftest.start": "Running a check (creates a temporary virtual controller, a few seconds)…",
    "status.pass": "passed",
    "status.fail": "failed",
    "log.pad.notrunning": "Keyboard-to-controller isn't running",
    "log.pad.fail": "Start failed: %(err)s (see the log below)",
    "log.pad.stopsig_fail": "Can't send the stop request: %(err)s",
    "log.pad.kill": "Didn't stop on request; ending it (the pointer restores itself)",
    "log.hud.starting": "Showing the key hints…",
    "log.hud.fail": "Failed to show them: %(err)s",
    "log.hud.notrunning": "The key hints aren't running",
    "log.hud.closing": "Closing the key hints…",
    "log.hud.close_fail": "Failed to close them: %(err)s",
    "dlg.unsaved.title": "Unsaved changes",
    "dlg.unsaved.text": "%(what)s. Switching pages would lose them. Save now?",
    "dlg.unsaved.keys": "%(n)d binding changes are unsaved",
    "dlg.unsaved.settings": "The settings page has unsaved changes",
    "keys.dlg.unsupported": "That key isn't supported (code 0x%(vk)02X); try another\nPress Esc to cancel",
    "keys.dlg.tip": "Just press the key\n(Alt / Win / media keys / mouse side buttons all work; Esc cancels)",

    # ---- 提示层（overlay）----
    "hud.drag": "Drag",
    "hud.status.real": "● Now: real controller",
    "hud.status.gamepad": "● Now: virtual pad · controller mode",
    "hud.status.keyboard": "● Now: virtual pad · keyboard mode",
    "hud.status.off": "○ Keyboard-to-controller is off",
    "hud.switch": "Switch %(key)s",
    "hud.warn.nocfg": "⚠ Settings not found; keys won't update",
    "hud.warn.badcfg": "⚠ Settings failed to parse; keeping the last good ones",
    "hud.mouse": "Mouse",
    "hud.drawfail": "Overlay draw error: %(err)s",
    "hud.none": "—",
}

_TABLES = {"zh": ZH, "en": EN}
_current = None


# ============================ 语言选择 ============================

def system_lang():
    """系统显示语言 → "zh" / "en"。取不到就当英文（英文是保底，不会出现乱码）。"""
    try:
        langid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        if (int(langid) & 0x3FF) == 0x04:        # LANG_CHINESE
            return "zh"
        return "en"
    except Exception:
        pass
    for env in ("LC_ALL", "LC_MESSAGES", "LANG"):
        v = os.environ.get(env, "")
        if v[:2].lower() == "zh":
            return "zh"
        if v[:2].lower() == "en":
            return "en"
    return "en"


def normalize(lang):
    lang = str(lang or "").strip().lower()
    return lang if lang in LANGS else ""


def set_lang(lang):
    """切换语言；非法值按系统语言处理。返回实际生效的语言。"""
    global _current
    _current = normalize(lang) or system_lang()
    return _current


def get_lang():
    return _current or system_lang()


def lang_from_config(path=None):
    """读 config.json 的 "lang"；没有/读不到返回 ""。"""
    try:
        if path is None:
            path = config_path()
        with open(path, "r", encoding="utf-8") as f:
            return normalize(json.load(f).get("lang"))
    except Exception:
        return ""


def init(path=None):
    """启动时调用：环境变量 KM2DS_LANG（测试/调试用）> config 里的 lang > 系统语言。"""
    forced = normalize(os.environ.get("KM2DS_LANG"))
    return set_lang(forced or lang_from_config(path) or system_lang())


# ============================ 查表 ============================

def tr(_key, **kw):
    """取当前语言的文字；两张表都没有就返回 _key 本身（便于测试发现漏键）。

    第一个参数故意叫 _key 而不是 key：文案里要用 %(key)s 表示"物理键名"（tr("cfl.dup", key=...)），
    参数名撞上会 TypeError。
    """
    table = _TABLES.get(get_lang(), EN)
    s = table.get(_key)
    if s is None:
        s = ZH.get(_key)
    if s is None:
        s = _key
    if kw:
        try:
            return s % kw
        except (KeyError, TypeError, ValueError):
            return s
    return s


def has(key):
    return key in ZH or key in EN


def keys():
    return sorted(set(ZH) | set(EN))


def table(lang=None):
    return _TABLES.get(normalize(lang) or get_lang(), EN)


# ============================ 语义小工具 ============================

def key_label(name):
    """物理键名 → 界面短名。只在表里有对应项时替换，其余原样（字母数字直接显示）。"""
    if not name:
        return tr("hud.none")
    name = str(name)
    if name.startswith("Num") and len(name) == 4 and name[3].isdigit():
        return name[3]
    if name.startswith("F") and name[1:].isdigit():
        return name
    if len(name) == 1:
        return name
    s = table().get("key.%s" % name)
    return s if s is not None else name


def hud_key_label(name):
    """图层上的键名：比主界面更短（两者原本就不完全一样，保持原样）。"""
    if not name:
        return tr("hud.none")
    name = str(name)
    for prefix in ("hud_key.%s", "key.%s"):
        s = table().get(prefix % name)
        if s is not None:
            return s
    if name.startswith("Num") and len(name) == 4 and name[3].isdigit():
        return name[3]
    return name


def face_label(btn):
    s = table().get("face.%s" % btn)
    return s if s is not None else str(btn)


def slot_label(slot, kind="slot"):
    s = table().get("slot.%s" % slot)
    return s if s is not None else str(slot)


def device_label(dev):
    s = table().get("device.%s" % dev)
    return s if s is not None else str(dev)


def cfg_label(key):
    """schema 里的语义 key（cfg.<key>）→ 当前语言。"""
    s = table().get("cfg.%s" % key)
    return s if s is not None else str(key)


def font_family(lang=None):
    """中文用雅黑（Win10+ 自带），英文用 Segoe UI。"""
    return "Microsoft YaHei UI" if (normalize(lang) or get_lang()) == "zh" else "Segoe UI"


def config_note(lang=None):
    """config.json 的 "_说明"：按语言生成，键名不翻译。"""
    if (normalize(lang) or get_lang()) == "zh":
        return ("改完保存 1 秒内自动生效，不用重启（device_type 与 start_active 需重开 km2ds）。"
                "键名对照表见 docs/CONFIG.md。")
    return ("Changes apply within a second, no restart needed (device_type and start_active "
            "need a km2ds restart). See docs/CONFIG.md for every key.")


def config_path():
    """config.json 的位置（和其他模块一样由 paths 决定，避免各自算一份）。"""
    try:
        import paths
        return paths.config_path()
    except Exception:
        here = os.path.dirname(os.path.abspath(__file__))
        return os.path.join(os.path.dirname(here), "config", "config.json")

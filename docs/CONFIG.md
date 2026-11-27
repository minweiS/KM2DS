# 配置说明（config.json）

仓库里带一份出厂默认值的 `config\config.json`；打包版没有这个文件，**第一次运行时自动生成**。你改过的值就是你的个人配置，和别人的互不影响。

- 能在界面里改的（键位、手感、语言）优先用界面，改完点「保存」立刻生效。
- 直接改这个文件也可以：保存后 1 秒内自动生效，不用重启。
- 出厂默认值只有一份，写在 `app\km2ds_core\schema.py`。文件里缺哪个键，就用那个键的出厂值。

## 一、字段总表

| 键 | 出厂值 | 范围 | 立即生效 | 说明 |
|---|---|---|---|---|
| `toggle_key` | `ScrollLock` | 任意键名 | 是 | 键鼠「接管 / 不接管」切换键 |
| `mute_key` | `Pause` | 任意键名 | 是 | 键鼠 ⇄ **真实手柄**切换键（切回键鼠需要管理员权限；真手柄要 USB 连接） |
| `start_active` | `false` | `true` / `false` | 否 | 启动后是否立刻接管键鼠。`false` = 启动后先不接管，按一下切换键才开始 |
| `exclusive_hold` | `false` | `true` / `false` | 否 | 启动时尝试独占真实手柄的 HID（旧方案，串流客户端下通常抢不到，不建议开） |
| `device_type` | `dualsense` | `dualsense` | 否 | 虚拟设备类型，目前只有这一种 |
| `send_hz` | `500` | 30 – 1000 | 是 | 发送速率（次/秒）。越高越跟手，CPU 占用越大 |
| `deadzone` | `0.0` | 0.0 – 0.95 | 是 | 左摇杆死区：小于这个幅度的推杆当作回中 |
| `mouse_sens` | `100.0` | 0.5 – 500.0 | 是 | 鼠标灵敏度。**`100` 表示不放大**：鼠标移动 60 像素，右摇杆推到满。越大越灵敏 |
| `mouse_smooth` | `0.6` | 0.02 – 1.0 | 是 | 平滑。越大越跟手，`1.0` 表示不过滤 |
| `mouse_curve` | `1.0` | 0.5 – 3.0 | 是 | 曲线。大于 1 时小幅移动更精细，小于 1 更快推满 |
| `stick_smooth` | `0.45` | 0.02 – 1.0 | 是 | 左摇杆渐压速度，越大越硬 |
| `trigger_smooth` | `0.55` | 0.02 – 1.0 | 是 | 扳机渐压速度，越大越硬 |
| `hide_cursor` | `true` | `true` / `false` | 是 | 接管时隐藏鼠标指针 |
| `focus_processes` | `[]` | 进程名列表 | 是 | 只在这些程序位于前台时接管；留空 = 所有程序 |
| `bindings` | 见「二」 | `"键名": "按钮名"` | 是 | 按键映射，**整体替换**（不是和出厂值合并） |
| `sticks` | `W A S D` | 四个槽位 | 是 | 左摇杆 |
| `dpad` | `I J K L` | 四个槽位 | 是 | 十字键 |
| `triggers` | 鼠标左键 / 右键 | `r2` / `l2` | 是 | 扳机对应的键 |
| `_说明` | — | — | — | 程序不读，给人看的备注 |

> 改过灵敏度口径的老用户注意：2026-11-27 之前 `mouse_sens` 是「5 = 不放大」，之后改成「100 = 不放大」。旧值乘以 20 就是新值（例如旧值 14.6 → 292）。

## 二、实验性开关（界面上标着「高级」）

| 键 | 出厂值 | 含义 | 想关就改回 |
|---|---|---|---|
| `mouse_input` | `cursor` | `cursor` = 锁住光标、取位置差；`raw` = Raw Input 直接读鼠标，不动也不隐藏光标 | `cursor` |
| `mouse_mode` | `position` | `position` = 位移直接映射；`velocity` = 先算出速度（px/s），除以 `mouse_full_speed`，再过曲线 | `position` |
| `mouse_tau_ms` | `25` | velocity 模式的平滑时间常数，调小更跟手、调大更稳 | `25` |
| `mouse_full_speed` | `2000` | velocity 模式下推满摇杆所需的速度（px/s） | `2000` |
| `anti_deadzone` | `0.0` | 输出下限：非零输出至少抬到这个幅度，用来绕过游戏自带的小死区。`0` = 不抬高 | `0.0` |
| `invert_y` | `false` | velocity 模式下垂直反转 | `false` |
| `mouse_dz` | `0` | Raw Input 抖动过滤：位移不超过这个像素数就丢弃 | `0` |
| `touchpad_key` | `""` | 按住这个键时，鼠标改控触摸板：光标位置写进触摸字段，鼠标左键 = 触摸按下 | `""` |
| `r2_half_key` | `""` | 按住时 R2 输出 50%（全按优先） | `""` |
| `l2_half_key` | `""` | 按住时 L2 输出 50%（全按优先） | `""` |

## 三、键名对照表

### 3.1 可以填在 `bindings` / `sticks` / `dpad` / `triggers` / 各 `*_key` 里的键盘键名

字母 `A`–`Z`、数字 `0`–`9`、`F1`–`F12`，以及：

```
Backspace  Tab  Enter  Esc  Space  Shift  Ctrl  Alt  Win  Apps  CapsLock
Up  Down  Left  Right  Home  End  PageUp  PageDown  Insert  Delete
PrintScreen  ScrollLock  Pause
Num0 Num1 Num2 Num3 Num4 Num5 Num6 Num7 Num8 Num9 NumAdd NumSub NumMul NumDiv NumDot
MediaNext MediaPrev MediaStop MediaPlay  VolumeMute VolumeDown VolumeUp
MouseLeft MouseRight MouseMiddle Mouse4 Mouse5
,  .  /  ;  '  [  ]  \  -  =  `
```

- 修饰键左右不分：左 Shift 与右 Shift 都是 `Shift`（低级钩子给的是 `0xA0/0xA1`，内部归一化到 `0x10`）。
- `Fn` 在硬件层处理，系统根本收不到，绑不了；组合键不支持，只认单键。

### 3.2 `bindings` 里可填的按钮名

```
square  cross  circle  triangle      △ ✕ ○ □
l1  r1  l2  r2  l3  r3
create  options  ps  touchpad  mute
```

`mute` 是虚拟手柄上的静音键，不是「切真实手柄」那个键；后者是 `mute_key`（Pause 默认切真实手柄/键鼠，会真正让设备下线再上线，切回键鼠需要管理员权限）。

### 3.3 摇杆 / 十字键的槽位名

`sticks`：`left_up` `left_down` `left_left` `left_right`
`dpad`：`up` `down` `left` `right`
`triggers`：`r2` `l2`

## 四、示例

出厂键位（程序第一次运行生成的就是这一份）：

```json
{
  "bindings": {
    "Q": "l1", "E": "r1", "Shift": "l3", "C": "r3", "P": "ps",
    "R": "square", "PrintScreen": "create", "Space": "cross",
    "1": "options", "F": "triangle", "Ctrl": "circle", "M": "touchpad"
  },
  "sticks":  { "left_up": "W", "left_left": "A", "left_down": "S", "left_right": "D" },
  "dpad":    { "up": "I", "left": "J", "down": "K", "right": "L" },
  "triggers": { "r2": "MouseLeft", "l2": "MouseRight" }
}
```

只想改一个键，也要把 `bindings` 整段写全（它是整体替换的）。

## 五、合并与容错规则

- 普通字段：文件缺键就用 schema 默认值补。
- **映射表（`bindings` / `sticks` / `dpad` / `triggers`）整体替换**：文件里给了就完全用它，不会把你删掉的键从默认值里补回来。
- 类型容错：`"125"`、`"true"`、`null` 都能读；数字型的字符串会转数字，布尔型的字符串按真假解析，非法值回落默认 + warning。
- 数值超出范围会钳到边界，不报错。
- JSON 写坏不会崩：沿用上一次成功解析的配置，并在日志里提示解析失败（不会反复重试刷屏）。
- 每次 GUI 保存前把旧配置备份到 `runtime\config.backup-<时间戳>.json`（留最近 10 份，另有 `config.backup.json`）。

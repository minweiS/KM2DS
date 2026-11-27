# 架构与实现细节

面向要改代码的人。只讲"为什么这么写"，不重复 `README.md` 的用法。

---

## 1. 进程模型

几个进程互相不认识，靠文件契约协作。

```
viiper.exe   ← 计划任务 "VIIPER Server" 常驻（登录后 10 秒启动，隐藏窗口）
   ▲ :3241 USBIP   :3242 管理 API / 设备流
   │
km2ds.py     ← 用户启动，连 3242 拿一条设备流
光标守护小进程 ← km2ds 启动，只盯着光标有没有被游戏藏起来
overlay.py   ← 用户启动，只读文件
gui.py       ← 用户启动，发指令
提权子进程     ← 一键修复时由界面拉起，一次 UAC 做完注册服务 / 装驱动 / 防火墙
```

**为什么要文件而不是 IPC**：这些程序可能是不同的解释器（界面用带 PyQt5 的 Python，图层用带 tkinter 的 pythonw），进程间最稳的契约就是磁盘上的小文件。代价是 0.7–1.5 秒的刷新延迟，够用。

### 文件契约

源码在 `app/`，配置在 `config/`，二进制在 `bin/`，运行时文件在 `runtime/`；根目录只有入口 `KM2DS.bat` 和文档。

| 文件 | 写方 | 读方 | 内容 |
|---|---|---|---|
| `config/config.json` | GUI、人手 | km2ds、overlay、GUI | 全部配置 |
| `runtime/km2ds_state.json` | km2ds（启动 + 切模式 + 每 3 秒） | overlay | `{mode, ts, pid}`；tmp + `os.replace` 原子写，避免 overlay 读到半截 JSON 闪一下"未运行" |
| `runtime/km2ds.pid` | km2ds | GUI、ps1 | 进程号 |
| `runtime/overlay.pid` | overlay | GUI | 进程号 |
| `runtime/overlay.stop` | GUI、ps1 | overlay | 存在即退出（信号文件） |
| `runtime/km2ds.stop` | GUI、ps1 | km2ds | 存在即退出（信号文件，走完整 finally 恢复光标） |
| `runtime/overlay.json` | overlay | overlay、GUI | `{x, y, alpha}`；任何一方写之前都先重读，只改自己的键 |
| `runtime/km2ds_buses.json` | km2ds | km2ds | 本进程建过的 bus 编号（只清理自己留下的空 bus，VIIPER 是共享服务） |
| `runtime/config.backup-<时间戳>.json` | GUI | — | 保存前快照（保留最近 10 份，另有固定名 `config.backup.json`） |

`overlay.stop` / `km2ds.stop` 都是"信号文件"：写它不需要知道对方 PID，删它由被叫方负责（退出时清掉），所以不会误杀别的进程。停止 km2ds 必须先走信号文件（它会恢复光标、删 pid、关设备流），只有超时没响应才退化为强杀主进程，**绝不能杀进程树**——那会连光标守护进程一起杀掉，桌面就没指针了。启动前清残留信号只看 mtime：**只有比本次启动早 10 秒以上的才算残留**，刚写下的（GUI 拉起瞬间又点了停止）必须保留并立刻生效，不能被新进程自己删掉。

---

## 2. 设备流协议

### 建流时序

```
km2ds                          viiper
  │  bus/create            →   {"busId":1}
  │  bus/1/add {"type":"dualsense"}  →  {"devId":"1"}
  │  TCP connect :3242
  │  "bus/1/1\0"           →   握手，之后这条连接就是纯二进制流
  │  ← 47 字节 OutputState（震动/LED，随时可能来）
  │  → 35 字节 InputState（我们按 125Hz 推）
```

两个坑：

1. **管理 API 一条命令一个连接**，命令以 `\0` 结尾，不能在同一连接连发。
2. **设备创建后 5 秒内必须连上流**，否则被回收（服务端硬编码的超时，`bin\viiper.exe --help` 里没有可调参数）。所以 `add` 完立刻 connect，中间不做别的。

第三个坑（2026-11-24 实测）：**设备被回收后，VIIPER 仍然接受 `bus/1/1` 的流握手**，socket 连得上但设备根本不存在。所以断线重连不能只看"连上了"，必须回查 `bus/<id>/list` 里还有没有这个 `devId`；没有就重建设备。另外空 bus 会残留（bus 编号一直涨），`open()` 里顺手把它们清掉。

### InputState（35 字节，小端）

| 偏移 | 长度 | 字段 | 说明 |
|---|---|---|---|
| 0 | 1 | `LX` | 左摇杆 X，int8，-128…127 |
| 1 | 1 | `LY` | 左摇杆 Y，负 = 上 |
| 2 | 1 | `RX` | 右摇杆 X |
| 3 | 1 | `RY` | 右摇杆 Y |
| 4 | 4 | `buttons` | uint32 位域 |
| 8 | 1 | `dpad` | 位掩码 |
| 9 | 1 | `L2` | 0…255 |
| 10 | 1 | `R2` | 0…255 |
| 11–22 | 12 | 触摸 1/2 | `X(u16) Y(u16) active(u8) tracking(u8)` ×2 |
| 23–28 | 6 | 陀螺仪 | int16 ×3 |
| 29–34 | 6 | 加速度计 | int16 ×3，平放时 Z = -8192 |

按钮位：

```
□ 0x00000010   ✕ 0x00000020   ○ 0x00000040   △ 0x00000080
L1 0x00000100  R1 0x00000200  L2 0x00000400  R2 0x00000800
Create 0x00001000  Options 0x00002000  L3 0x00004000  R3 0x00008000
PS 0x00010000      触摸板 0x00020000    静音 0x00040000
```

十字键是**位掩码**（上 1 / 下 2 / 左 4 / 右 8），不是 hat 值。

### 反馈（47 字节）

`OutputState`：`flags0/1`、`rumbleSmall/Large`、音量、`TriggerRight[11]`、`TriggerLeft[11]`、时间戳、LED 等。
当前实现**只读不解析**——必须持续读走，否则 TCP 收缓冲会堵。

---

## 3. 输入采集

### 键盘用钩子，鼠标移动用差分

这是本项目最容易写错的地方。

- 键盘：`WH_KEYBOARD_LL`，能拿到每一个键，并且可以 `return 1` 吞掉（不泄漏给游戏）。同时维护 `pressed` 集合。
- 鼠标**移动**：不能靠钩子。低级鼠标钩子返回的 `pt` 是"光标将会到达的位置"，一旦你吞掉事件，光标不移动，下一次 `pt` 和上次相同 → 位移恒为 0。
  所以改成每帧 `GetCursorPos()` 取当前位置、减去屏幕中心得到位移，再 `SetCursorPos(center)` 归位。
- 鼠标**按键**：走 `WH_MOUSE_LL`，可吞。

### 修饰键必须归一化

钩子给的虚拟键码是**左右分明**的：

```
0xA0/0xA1 → 0x10 (Shift)    0xA2/0xA3 → 0x11 (Ctrl)
0xA4/0xA5 → 0x12 (Alt)      0x5C      → 0x5B (Win)
```

配置里写的是 `Shift`（0x10）。不做归一化，`Shift` 永远匹配不上——这正是"Shift 绑 L3 没反应"的根因。

### 摇杆与扳机的平滑

```
lx += (target - lx) * stick_smooth     # 0.45，约 4 帧到位
r2 += (target - r2) * trigger_smooth   # 0.55
```

键盘是 0/1 数字量，直接发会有"打方向"的顿感；插值之后接近推杆。鼠标轴另有一套：先按 `dx/60` 归一化，再过 `mouse_curve` 幂函数，最后 `mouse_smooth` 低通。

---

## 4. 模式切换

状态是三个布尔值的与：

```python
active = grab and focus_ok and not use_ds
# grab      : 用户按 ScrollLock 的意图
# focus_ok  : 前台白名单是否命中（focus_processes 为空时恒 True）
# use_ds    : 当前用真实手柄（此时虚拟手柄不该抢键鼠）
```

`active` 变化时做三件事：

1. 光标：`want_hide = active and hide_cursor`，与当前状态比对后开关
2. 报文：`active` 为假时持续发中位帧（**必须发**，否则手柄停在最后的按下状态）
3. 提示音：上行双音 / 下行双音

切换键的处理在钩子里：按下时翻转 `grab`，并且**把这个键自己也吞掉**（否则 ScrollLock 会真的锁滚动）。

---

## 5. 光标隐藏

`ShowCursor(FALSE)` 对后台进程无效——显示计数器是调用线程私有的，我们没有窗口、不持有光标，调用它返回的计数根本不变。

所以用 `SetSystemCursor`：造一张 32×32 全透明的光标（AND 掩码全 1 = 全透明），替换 `OCR_NORMAL`。恢复用 `SystemParametersInfo(SPI_SETCURSORS)`，从注册表重新加载系统光标，不写注册表。

**风险**：这是全局替换，进程被强杀会留下"没有箭头"的桌面。四层兜底：

| 层 | 时机 |
|---|---|
| `finally` | 正常退出、Ctrl+C |
| `atexit` | 解释器正常结束 |
| 守护进程 | 隐藏光标时派生 `--watchdog <pid>`，用 `OpenProcess(SYNCHRONIZE)` + `WaitForSingleObject(INFINITE)` 等父进程死，**强杀也能恢复** |
| `--restore-cursor` | 手动兜底（GUI 菜单第 8 项） |

守护进程用 `CREATE_NO_WINDOW`，不可见，父进程一消失就恢复并自行退出。

---

## 6. 配置热重载

主循环每秒比对 `config.json` 的 `mtime`，变了就：

```
load_config(keep=旧配置)  →  解析失败就沿用旧值并打印错误
    ↓
Runtime.apply(new)        →  重新解析 bind / 摇杆 / 扳机 / 灵敏度
    ↓
cap.reload(new)           →  切换键、吞键集合同步更新
```

**映射表整体替换**，不做深合并。深合并的后果是：你删掉 `"J": "square"`，默认值又把它补回来 → "改了键位没生效"。

`Runtime` 把 `config.json` 的字段摊平成运行时属性（`bind`、`lstick`、`dpad_keys`、`trig_r2`…），主循环每次迭代读属性，所以重载不需要重启任何线程。

所有数值字段（含 `send_hz`、`mouse_sens`、`deadzone`、`trigger_smooth`、`mouse_curve`）都是**即时生效**的：`send_hz` 只在主循环里用来算 `period`，改完下一次迭代就换节奏。只有两个字段例外——`device_type` 决定建哪种设备、`start_active` 决定启动时的初始 `grab`，它们在建流/启动时就消费掉了，改完必须重开 km2ds。

数值字段全部经过容错转换（`cfg_num` / `cfg_int` / `cfg_bool`）：写了非法值（`"x"`、`"125"` 字符串、`"false"`）不会崩主循环，会打印 warning 并采用默认值或钳制到合法区间。

---

## 7. 桌面 HUD

`tkinter` 里没有"真透明窗口"，用两层：

| 手段 | 效果 |
|---|---|
| `-transparentcolor #010203` | 该颜色像素**完全透明且鼠标穿透** |
| `-alpha 0.88` | 其余像素整体半透明 |
| 圆角深色底板 | 让文字压在实底上，否则白字在亮背景上糊成一片 |
| `WS_EX_NOACTIVATE` | 拖它不抢焦点，游戏不会被切到后台 |
| `WS_EX_TOOLWINDOW` | 不出现在 Alt+Tab / 任务栏 |

因为透明区域点击会穿透，**必须**留一块实色区域当"拖动把手"（左上角那个小胶囊），否则窗口点不到、拖不动。

键位标注从 `bindings` **反查**：

```python
inv = {按钮名: 键名 for 键名, 按钮名 in bindings.items()}
```

`bindings` 的原始方向是"键盘键 → 按钮名"，直接 `get(按钮名)` 会全部落空。

---

## 8. 图形界面

`PyQt5`，无边框自绘标题栏没做（用系统标题栏 + `DwmSetWindowAttribute` 深色化）。

三页各自独立读 `config.json`；保存时**只写用户真正改过的字段**（滑杆用 `_orig` 记原始值比对），不再把没动过的精度/区间统一四舍五入改写。键位页/设置页都有未保存标记，切页时会问「保存 / 丢弃 / 取消」，不会静默丢改动。**改键用低级钩子**而不是 Qt 的 `keyPressEvent`：

- Qt 收不到"纯 Alt"（被 Windows 当成菜单激活前缀），`nativeVirtualKey()` 返回 0
- 钩子能拿到 0xA4/0xA5、Win、多媒体键、鼠标侧键，还能顺手吞掉，不触发系统行为

捕获流程：`KeyDialog` 起钩子 → 40 ms 轮询 `cap.vk` → 命中就 `accept()`，`finished` 信号里一定 `unhook`（**漏了会把键盘锁死**）。

---

## 9. 启动链路

```
双击 KM2DS.bat
   ├─ 有 PyQt5？ → pythonw app\gui.py
   └─ 没有        → 用 -ExecutionPolicy Bypass 调 app\km2ds.ps1
                        └─ 菜单：启动手柄 / 图层 / 服务 / 改配置 / 恢复鼠标
```

三条硬约束：

1. `.bat` 只能是 **ASCII**（中文会因代码页被拆成乱码命令）
2. `.ps1` 必须是 **UTF-8 带 BOM**（PS 5.1 没有 BOM 就按 936 解码）
3. `.ps1` 不能双击（执行策略默认 Restricted），必须由 bat 带 `Bypass` 调起

服务自启走计划任务，动作用 `powershell -WindowStyle Hidden -Command Start-Process viiper.exe -WindowStyle Hidden`：

- 直接跑 exe：无控制台 → 进 GUI 模式去建托盘 → 计划任务里失败退出
- 用 `cmd /c`：有控制台，但窗口可见，被误关就停服
- 现在这版：窗口不可见，进程仍有控制台，两个毛病都没有

### 权限与单实例

启动 VIIPER 服务（计划任务以管理员身份运行）需要提权，所以 `km2ds.py` 在**非管理员**且没传 `--no-admin` 时会自己弹一次 UAC 重新拉起自己（`ShellExecuteW runas` + `list2cmdline` 传参，`cwd` 固定在项目根）；UAC 被拒就打印提示并继续以普通权限运行，只是拉不起服务。GUI/ps1 启动 km2ds 时也先提权，避免连弹两次 UAC。

`--no-admin` 的含义是"我就是不想提权，服务已经手动起好了"，不是"别管服务"。

单实例：命名互斥体 `Local\VIIPER-km2ds-single`。第二个实例检测到 `ERROR_ALREADY_EXISTS` 直接退出并返回 3，避免两个 km2ds 抢同一份 HID 钩子和同一个 TCP 设备流。

### 真实手柄：真切换（Pause）

`Pause`（`mute_key`）的语义是**让手柄"消失 / 出现"**，而不是抢独占。原因很直接：
Veyra / Remote Play 等串流客户端是「单手柄」模型，SDK（SDL/HIDAPI）对每只在线 DualSense
都持有读写句柄，`CreateFile(share=0)` 抢不过来；而客户端只在**当前手柄消失**时才会重新选设备。
所以可靠的做法只能是让设备真的下线：

```
Pause → 真实手柄（同步，几十毫秒）
    清空按住的键（cap.clear_held）
    session.close()          → bus/<N>/remove + bus/remove，虚拟手柄瞬间从系统里消失
    KB_MODE = ds             → 主循环检测到 session is None，不再 send，只保留钩子与状态
    客户端在 0.2~0.5 秒内打开物理手柄

Pause → 键鼠（后台线程，2~7 秒）
    非管理员 → 直接拒绝并提示"请从 GUI 或 KM2DS.bat 启动"，状态保持不变
    PadSession().open()      → 重建 bus + device + 设备流
    wait_hid_ready(serial)   → 轮询 hid_read_report（每次 ≤0.8 s，总超时 6 s）
                               实测 0.2~5.4 秒；读被客户端占用但接口已出现 → 也算就绪
    physical_pads()          → 物理手柄 USB 复合节点（序列号不在虚拟集合里）
    pnputil /disable-device  → 全部下线（先写 runtime/km2ds_pad_disable.json）
    sleep(1.5)               → 客户端察觉"手柄消失"，改开已经存在的虚拟手柄
    pnputil /enable-device   → try/finally 保证上线，成功才清恢复记录
```

要点：

- **整体下线、整体上线**，不是逐个来：只下线其中一只时，客户端可能立刻换到另一只真手柄。
- **定位不做 VID/PID 批量枚举**：只认 `hid.py` 沿父链爬到的 USB 复合节点
  （`USB\VID_054C&PID_0CE6\<实例段>`，也认 Edge 的 `PID_0DF2`）。实例段不一定是真实序列号——
  手柄不报序列号时 Windows 会合成 `5&2CF64626&0&3`（本机实测就是它），所以不能排除 `&`。
- **蓝牙接入（无 USB 祖先）或取不到序列号 → 不操作**，只打印明确提示（那种手柄没有 USB 节点可下线）。
- **异常退出兜底**：下线前把节点写进 `runtime\km2ds_pad_disable.json`，下次启动（管理员）先启用它们。
- **加锁**：`PadSwitcher._lock` 非阻塞抢占，切换进行中再按 Pause 直接忽略（并打日志）。
- **启动校准**：管理员在虚拟手柄就绪后同样做一次"下线→上线"，保证客户端落在虚拟手柄上；
  非管理员明确警告"Veyra 可能停在真实手柄上"。
- 旧"独占真实手柄 HID"（下面这一节）只在 `exclusive_hold=true` 时保留，默认关闭。

### 真实手柄独占（旧方案，默认关闭）

让串流客户端读虚拟手柄，就得让真实 DualSense "让位"。已排除的做法：`DIF_PROPERTYCHANGE` 禁用设备会触发 USB 重新枚举，连坐重置 USBIP 虚拟设备（见 TROUBLESHOOTING 方案 A）。用户实测（2026-11-27）：`pnputil /disable-device` + `/enable-device` **不会**连坐虚拟手柄，这是上面真切换能用的前提。

现在的实现是**只独占真实手柄的 HID 接口**，并且必须把虚拟手柄排除掉，否则会把自家虚拟设备一起锁死（症状是串流里键鼠完全没反应）：

```
HID GUID 枚举所有 HID 接口（按硬件 ID 认 DualSense，蓝牙接入路径里没有 vid_ 也能找到）
    ↓
沿父链向上，记录"是否有 USB 祖先"，并爬到 `USB\VID_054C&PID_0CE6\<序列号>` 这层拿序列号
（HID 的直接父节点是 `...&MI_03\3&...` 这种 PnP 生成 id，不含序列号，必须再往上一级）
    ↓
序列号 == 任一虚拟设备序列号？        → 跳过（自家的虚拟设备）
有序列号、对不上                        → 真实手柄，锁
**没有 USB 祖先**（蓝牙接入）          → 真实手柄，锁
有 USB 祖先但拿不到序列号              → 无法证明真假，不锁（fail-closed）
    ↓
剩下的 CreateFile(GENERIC_READ, share=0)
    ↓
拿不到虚拟序列号（虚拟设备还没建）→ 整个放弃，返回 False，宁可不禁用也不锁错
```

独占/释放还做了串行化（`apply_ds_hold`，**仅旧方案**）：枚举 + 两次 API 调用要一两秒，这期间用户按 Pause 切走，持有成功后必须再核对 `cap.use_ds`，不一致就立刻回滚——否则会出现"处于真实手柄模式却握着独占句柄"。

实测（2026-11-24）：虚拟手柄流连上后，`_hid_interfaces()` 的序列号字段正确取到虚拟序列号，`_real_hid_paths()` 返回 `(0 个真实, 1 个已跳过)`；伪造四条接口验证判定：无序列号+无 USB 祖先（蓝牙）与有序列号但对不上都会被锁，有 USB 祖先无序列号被跳过。没有真实手柄接入时 `set_real_ds_hold(True)` 安全返回 `(False, '没找到可独占的真实手柄（枚举里只有虚拟手柄或没接手柄）')`；"找到接口但打不开"是另一条文案（`独占失败：… 都打不开（Veyra / 串流客户端已占用）`），两种情况不再混在一句话里。

---

## 10. 调试与自检

```bat
:: 端到端自检：发 LX=-80 + ✕，用 HID API 回读报文
python app\km2ds.py --selftest
:: 期望：LX=48（±6）且 report[8] 含 0x20（✕）→ PASS（报文长度以实际输出为准）
:: 注：report[8] 还会带 0x08 等位，是 VIIPER 自身的 HID 映射差异，未逐位定位（不影响使用）
::     report[7] 随每次采样变化（像帧计数/时间戳），不是按键位，别拿它判断按键

:: 实时按键位
python app\km2ds.py --debug
:: [dbg] buttons=0x0000C000  L3=1 R3=1  dpad=0x0  keys=[10 43]

:: 查设备
curl 127.0.0.1:3242 → bus/list
```

`--debug` 是排查"游戏不认这个组合键"的第一手段：先确认报文里两位是不是同时为 1，再怀疑游戏。

---

## 11. 故障排查

| 现象 | 先查什么 |
|---|---|
| 设备管理器没有 DualSense | VIIPER 服务在不在（3241 监听）；`bus/create` 是否成功 |
| 手柄在，但按键没反应 | 是不是键鼠模式（看 HUD 状态灯）；`--debug` 有没有 buttons 变化 |
| 某个键永远不生效 | 修饰键？看 `NORMALIZE_VK`；键名在 `VK` 表里吗 |
| 改了配置没变化 | 控制台有没有"配置已重新加载"；JSON 语法对不对 |
| 光标不见了 | `KM2DS.bat` → 按 8；或注销 |
| 串流里没有自适应扳机 | chiaki-ng 控制器类型是不是选了 Xbox |
| GUI 打不开 | `python -c "import PyQt5"` 成不成功 |

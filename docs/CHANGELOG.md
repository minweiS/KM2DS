# 变更记录

按时间倒序，每条写"改了什么、为什么改"。

## 2026-11-27 · 发布前整改：改名 KM2DS、灵敏度口径、出厂配置、文档重写

**改名**：产品名由 VIIPER 改为 **KM2DS**（keyboard + mouse to DualSense），避免和上游同名。
程序名、启动脚本、Python 包与模块、环境变量、互斥体、窗口标题全部跟着改：
`kb2ds.py → km2ds.py`，`viiper_kbd/ → km2ds_core/`，`viiper_kbd/viiper.py → server_api.py`，
`VIIPER.bat → KM2DS.bat`，`VIIPER.ps1 → km2ds.ps1`，`viiper.spec → km2ds.spec`，打包产物为 `KM2DS.exe`。
上游相关的名字保持不变：`bin\viiper.exe`、计划任务 `VIIPER Server`、防火墙规则名、上游日志目录。

**修的问题**
- **鼠标灵敏度默认值实际是 20 倍**：代码按「5 = 不放大」换算，默认值却是 100。现在统一为「100 = 不放大」，
  范围放宽到 0.5–500。旧配置的值乘以 20 即为新值。
- **打包版第一次打开报"读不到设置文件"**：打包不带走配置文件，界面却直接读它，键位页和设置页都不能保存。
  现在界面启动时发现没有配置文件就按出厂默认值生成一份。
- **源码版和打包版的出厂配置不一致**：以前源码版用仓库里的一份 `config.json`，打包版用代码里的默认值，
  两边的启动行为、发送速率、死区、键位都不同。现在出厂配置只有 `schema.py` 一份，两边一致。
- 仓库里的 `config/config.json` 改为程序生成的那份出厂默认值，个人调值改在本机即可。
- `KM2DS.bat cli …` 的参数以前传丢了。

**工程**
- 许可证由 MIT 改为 **GPL-3.0**：打包出来的程序含有 GPL-3.0 的界面库 PyQt5，整体按 GPL-3.0 发布。
- 新增 `requirements.txt`；`.gitignore` 补上 `dist/`、`build/`、`.pytest_cache/`。
- 单测增至 321 项，新增：灵敏度基准与默认值一致、首次启动自动生成配置、出厂键位可用。

**文档**：README、快速上手、配置说明、常见问题按"第一次接触的人"重写；新增英文简介 `README.en.md`；
待验证清单更新第 5、7 项的实测结论；第三方声明补充 PyQt5 的 GPL-3.0 说明。

## 2026-11-27 · 控制台易用性：中英文切换 / 中文说人话 / 上游组件自助下载

**背景**：发布的是打包程序，使用者不了解这个项目；界面上原先满屏内部名词（km2ds、config.json、USBIP 3241），
换机器后计划任务 XML 里写死的旧目录/旧用户必然失效，`bin\viiper.exe` 与驱动也不随包分发。

**改了什么**
- 新增 `app/i18n.py`：中英文两张表（键集一致）、`tr()` 统一入口；`schema.py` 只留 `label_key`，
  `config.json` 的 `_说明` 按语言生成。右上角常驻「中文 / English」，切换即时生效（各页 `retranslate()`），
  字体按语言选（zh `Microsoft YaHei UI` / en `Segoe UI`）。语言存 `config.json` 的 `lang`，缺省跟随系统。
- 中文措辞重写：可见文字里不再出现 km2ds / config.json / PID / 3241·3242 / 计划任务 / `--selftest` /
  `start_active` 等键名、`cursor·raw·position·velocity·dualsenseedge`、Raw Input、τ、alpha；
  这些挪进 tooltip 或折叠的「高级（旧功能与内部信息）」。`自检`→`一键检测`、`键位图层`→`屏幕键位提示`、
  日志框→`运行日志（诊断用，原文）`、概览三步提示重写（两个切换键分开讲）、错误提示统一成「发生了什么 + 怎么解决」。
- 新增 `app/paths.py`：资源目录（冻结取 `sys._MEIPASS`）与可写目录分离；程序目录不可写时退到
  `%LOCALAPPDATA%\\KM2DS`，界面显示实际位置。`entry.py` 单入口分派 `--km2ds/--overlay/--selftest/--repair`，
  不再"猜哪个 python 能 import PyQt5"；`packaging/km2ds.spec` + `build.ps1` 打单 exe。
- 新增 `app/upstream.py`：上游固定为 `DualSenseClient/VIIPER v1.0.1`（归档只读），直链 + 字节数 + SHA256
  写死，**运行时不查最新版本、不依赖 GitHub API**；urllib 走系统代理，`.part` 落盘、可取消、先比大小再算哈希，
  zip 校验后原子改名，`licenses.txt` 一并进 `bin\`。驱动同理固定 `USBip-0.9.8.1-x64.exe`。
  网络不通给两条退路：「打开下载页」「从本地文件安装」（同样校验）。
- 新增 `app/envcheck.py` + `app/envui.py`：概览页顶部四项检查（管理员 / 驱动 / 服务程序 / 服务在跑），
  实时状态 + 对应按钮；首次启动弹向导（`runtime\welcome-done` 标记，之后不再自动弹）；
  下载与检测都在后台线程，进度/取消/完成回主线程刷新。非管理员启动时整体提权重启一次，拒绝则标出受限功能。
- 新增 `app/service.py` + `app/elevator.py`：计划任务按「当前目录 + 当前用户」现场生成（登录触发、隐藏、
  忽略新实例、`%APPDATA%\VIIPER\viiper.log`），发现同名任务指向别处会提示并修复；两条仅回环的防火墙规则；
  整个修复合成**一次 UAC**（提权子进程 + 结果文件回传），失败逐条列出不会卡住界面。
- 测试：`tests/test_i18n.py` 12 条 + 新增 key 覆盖表（代码里每个 key 必须在表里、表里不留死键）、
  `tests/test_envcheck_wording.py`（禁用词清单、注入式四项判定）、`tests/test_upstream_service.py`
  （哈希对/错、zip 安装、下载进度与取消、任务 XML 无本机路径、防火墙仅回环）。
- 文档：README / QUICKSTART 安装改成「下载程序 → 一键修复 → 启动」，THIRD-PARTY-NOTICES 补固定地址与哈希表，
  并注明同名的 `Alia5/VIIPER` 不是本项目上游。

**回归**：3.13 `201 passed / 5 skipped`；Anaconda 3.11（含 GUI 用例）`224 passed`；`--selftest` PASS。

## 2026-11-27 · Pause 改成"真实手柄 ⇄ 键鼠"真切换

**背景**：Veyra / Remote Play 是「单手柄」模型，只在**当前手柄消失**时才换设备；旧的"独占真实手柄 HID"抢不过 SDL（它对每只在线 DualSense 都有读写句柄），所以那个方向必然失败。

**改了什么**
- 新增 `app/km2ds_core/switch.py`：
  - `physical_pads()`：用 `hid._hid_nodes()`（HID 接口 → 父链 USB 复合节点）定位物理手柄，序列号在虚拟集合里的排除；蓝牙接入 / 取不到序列号 / 节点形态不认识 → 不操作并给明确提示。**不做 VID/PID 批量枚举**。
  - `replug()`：`pnputil /disable-device` 整体下线 → 等 1.5 秒 → `pnputil /enable-device` 整体上线，`try/finally` 保证上线；下线前把节点写进 `runtime\km2ds_pad_disable.json`，异常退出下次启动会先恢复。
  - `wait_hid_ready()`：循环轮询 HID 可读（每次 ≤0.8 s、总超时 6 s），"读被客户端占用但接口已出现"也按就绪处理。
  - `PadSwitcher`：非阻塞锁 + `toggle()`；切真实手柄同步（关设备流），切回键鼠走后台线程。
- `hid.py`：`_usb_info` 拆成 `_usb_root`（返回序列号 + 节点 ID + devinst），新增 `_hid_nodes()`；`_usb_info` / `_hid_interfaces()` 保留为兼容包装。
- `km2ds.py`：`_on_ds` 走 `switcher.toggle()`；主循环改用 `switcher.session`（为 None = 已切真实手柄，不 send、不跑映射）；启动时 `switcher.startup()` 做一次管理员校准，退出走 `switcher.shutdown()`。
- `capture.py`：Pause 的钩子回调只投递"请求切换"，不再自己改 `use_ds`（切回键鼠可能失败，钩子线程里改会留下假状态）。
- 配置新增 `exclusive_hold`（默认 false）：旧独占方案降级为可选，GUI 设置页有对应勾选框。
- 状态文件增加 `"ds"` 布尔；GUI 概览卡片显示「真实手柄 / 键鼠 / 虚拟手柄」；overlay 原有 `ds` 分支保持不变。
- 文案：`mute_key` 从"静音键（切真实手柄）"统一改为"切换键（真实手柄 / 键鼠）"。
- 单测 `tests/test_switch.py`（36 条）：节点形态、四象限排除、下线/上线顺序与 finally、恢复记录、HID 轮询、切换器状态机（非管理员 / 重建失败 / 蓝牙 / busy / 启动校准 / 退出）、序列号归一化、空集合 fail-closed。
- 实机只读验证：本机 `physical_pads()` 正确枚举出物理手柄节点 `USB\VID_054C&PID_0CE6\5&2CF64626&0&3`（手柄不报序列号时 Windows 合成的实例段，带 `&` 也算物理手柄），`pnputil /enum-devices` 命令形态与输出编码（GBK）已核对。**管理员下的禁用/启用与 Veyra 换手柄仍待实机验收**，见 `PENDING-VERIFY.md` 第 5 项。

**复审修复（同日补）**
- `hid_read_report` 的序列号过滤统一走 `_serial_ok()`（两边 `strip().lower()`）。此前设备节点给的是大写 `E55701GTD1190A500`、VIIPER `add` 返回小写 `e55701gtd1190a500`，传大写序列号时恒返回 `None` → `wait_hid_ready` 的真读分支从未生效，一直走"接口已出现"兜底，日志"读取被客户端占用"是误报。
- `physical_pads()` 改为 fail-closed：`virtual_serials` 为空（API 查询失败被吞 / 还没有虚拟设备）时一只都不下线，直接返回空并提示"拿不到虚拟手柄序列号…"。原来的空集合会让虚拟手柄自己的节点 `USB\VID_054C&PID_0CE6\E55701GTD1190A500` 落进 `pnputil` 禁用名单。`PadSwitcher._physical()` 另外把当前会话的 `serial` 并入排除集合（`_to_kb` 用新会话、启动校准用当前会话），API 抖动时不至于连自己都认不出。
- `km2ds.py` 构造 `PadSwitcher` 时的 `pads_of` 改为 `lambda virt=None: physical_pads(virt)`。原写法 `lambda: physical_pads()` 既会 TypeError，又把 `_physical()` 传进来的排除集合整个丢掉（等于白白浪费 fail-closed 和会话序列号）。新增一条"不注入 pads_of、按 km2ds 同样方式构造"的用例，专门盯这两个文件的签名别再对不上。
- `PadSwitcher._startup_job()` 整体补 `except Exception`：启动校准在后台线程里跑，GUI 走 `pythonw` 时 stderr 没人看，异常只会变成一段没人见到的堆栈。现在统一写 `[!] 启动校准异常：类型: 消息` 并返回 `"error"`，锁照常释放。


## 2026-11-25 · P1：手柄态按住键约 1 秒被清零

**现象**：手柄态按住 W 走路不到 1 秒就停；默认 R2 = 鼠标左键，按住一秒断。

**根因**：`reconcile()` 每秒用 `GetAsyncKeyState` 核对"键是不是还按着"。但被低级钩子吞掉的键根本不会进入系统按键状态表，`GetAsyncKeyState` 恒为 0 → 正常按住被当成"卡住"清掉。`GetAsyncKeyState` 的低位（0x0001）只表示"自上次调用以来按过"，不代表当前按下，不能拿来兜底。

**修法**
- `reconcile()` 只核对**当前没有被吞**的键（`self.active and vk in self.swallow_vks` 的直接跳过），被吞的键只信钩子自己的计数。
- 新增 `InputCapture.clear_held()`：`act` 由真变假的瞬间清空全部按下计数与 auto-repeat 集合（离开手柄态后不再吞键，计数以系统状态为准）。
- 单测覆盖：被吞的键连跑 3 次 reconcile 仍保持、没被吞的卡住键仍会被清、键鼠态下被吞键照样核对、鼠标左键（R2 默认）同样保持。
- 端到端复现脚本（注入 W 按下 → 3 秒内每秒 reconcile）：修复后 `down(W)` 一直为 True，`GetAsyncKeyState(W)=0x0000` 正好证明"系统表里查不到"。

## 2026-11-24 · 复审修复（工程化之后）

**结论先行：RAWMOUSE 偏移那条是误报。** 实测（注册 Raw Input 后 `SendInput` 注入 +7/−3）拿到的原始报文是 48 字节（`dwSize=0x30`），`body[12:16]=7`、`body[16:20]=-3`，`drain()` 精确得到 (7,−3)；按所谓 pshpack1 的 22 字节布局去读反而会得到 0xFFFD0000。原偏移 12/16 是对的，测试夹具也是按这个布局打包的。为了以后不再靠注释争论，把实测报文固化成单测样本，并给 `--mouse-probe` 加了注入自测（偏移一改错就 FAIL）。

**真问题（已修）**
- GUI「自检」在 pythonw 下永远 FAIL：`sys.executable` 是 pythonw，没有 stdout。改成优先用同目录 `python.exe`，取不到输出时回落到读 `runtime\km2ds.log` 尾部。
- velocity 停手归零没清 `last_event`：再次起步的 dt 是整段空闲时间，瞬时速度≈0 且 a≈1，前几帧被吞。归零时一并 reset。
- velocity 停手是"保持 50 ms 再硬切 0"：改成事件停止后按 `exp(-Δ/τ)` 衰减（Δ 从估计的事件间隔之后算，连续移动不被额外打折），`zero_after` 只做兜底。
- `anti_deadzone` 方向错了：原来把小幅输出抹成 0（那是死区），本意是抬高小幅输出以绕过游戏内死区。改成 `mag = max(mag, adz)`，标签改为「输出下限」。
- `RawInputCapture.start()` 等的是 `hwnd` 不是注册是否成功：改成等 `ok`，避免"打印启动失败但下一刻 running=True"。
- `--selftest` 会先装全局钩子再进自检分支：手柄跑着时点自检会出现两套钩子一起吞键。改成自检分支在 `cap.start()` 之前返回。
- 触摸板模式下鼠标左键仍按 `triggers.r2` 扣扳机：该模式下屏蔽左右扳机的物理键（只保留 `r2_half_key`/`l2_half_key`）。
- 删掉残留的 `app\runtime\`（被 `.gitignore` 的 `runtime/` 规则挡着没进库，是拆包时路径算错留下的）。

## 2026-11-24 · 工程化重构（无实机条件下完成）

这轮的目标是"不碰手柄也能验证的部分"：拆文件、补单测、配置单一来源、把新输入方式挂在默认关闭的开关后面。

**重构（行为不变）**
- `km2ds.py` 从约 1900 行拆成 `app\km2ds_core\` 包：`config` / `capture` / `win32` / `hid` / `viiper` / `state` / `cursor` / `runtime` / `mouse` / `schema` / `rawinput`；入口只剩 `run()`、`--selftest`、CLI，并把旧符号全部再导出，所以 `import km2ds as k`、`python app\km2ds.py ...` 的调用方式一个没变。
- 配置 schema 单一来源：默认值 / 范围 / 步进 / 中文标签 / 是否热重载全部写在 `schema.py`；`Runtime` 与 GUI 设置页都从它生成，删掉三处手写重复。
- `.gitattributes` 归一化行尾（`*.ps1`/`*.bat` CRLF，`*.py`/`*.md` LF），一次提交后不再每次提交都报 CRLF 警告。

**新增（全部默认关闭，默认行为 = 旧行为）**
- 鼠标 `mouse_input = cursor | raw`、`mouse_mode = position | velocity`，以及 `mouse_tau_ms` / `mouse_full_speed` / `anti_deadzone` / `invert_y` / `mouse_dz`。
- 触摸板模式 `touchpad_key`、扳机半按 `r2_half_key` / `l2_half_key`。
- `--mouse-probe <秒>`：只验证 Raw Input 采集链路，不建手柄、不需要管理员。
- `--selftest` 增加"触摸帧"回读，打印 `report[9..22]` 与 `report[32..45]`。
- GUI 概览页「自检」按钮：后台跑 `--selftest`，把 PASS/FAIL 与 `report[5..8]` 打进日志框。
- 日志滚动：`runtime\km2ds.log` 超过 1 MB 切成 `.1`，最多留 3 份。
- `KM2DS.bat` 改为逐个候选解释器真的 `import PyQt5` 再决定开 GUI，还是退回命令行菜单。

**测试**
- 新建 `tests\`，`python -m pytest tests -q` 全绿（纯函数为主，不碰真实设备）；GUI 用例在无 PyQt5 的解释器上自动 skip。

**文档**
- README 拆分：安装/使用进 `QUICKSTART.md`，字段与键名对照进 `CONFIG.md`，待实机确认项进 `PENDING-VERIFY.md`，本文件收历史修复。
- README 安装步骤补防火墙命令：3241/3242 只放行本机回环（或仅专用网络），管理 API 不对公网开放。

## 2026-11-24 · 稳定性修复（四轮，共 25 + 14 + 10 + 5 项）

**全量修复（25 项）**：优雅停止信号 `km2ds.stop`（不再杀进程树、不再丢鼠标指针）；独占按父设备排除虚拟手柄；鼠标侧键 `WM_XBUTTON`；DPI 感知 + 前台显示器中心；auto-repeat 防翻转；配置类型容错（`cfg_int/cfg_num/cfg_bool`）；单实例互斥；断流重建设备 + drain 线程自恢复；修饰键计数；钩子回调不做事；GUI 停止/重启检查返回码与切页保存保护；ps1 优雅停止与去重；bat 引号；config `_说明`；计划任务备份 XML 路径与编码；文档同步。

**复审后补修（14 项）**：空 bus 只清自己记录的编号（`runtime\km2ds_buses.json`）；重连重建前先 `ensure_server()`；停止信号按 mtime 判定残留；热重载只在解析成功后推进 mtime；进入手柄态首帧归中光标；摇杆缺槽位 `.get` 兜底；先开设备流再装钩子；`open()` 同时捕获 `OSError`；事件入队与状态切换同锁；每秒用物理键态自愈漏掉的 KEYUP；独占对"爬不到序列号"的接口 fail-closed；GUI 读配置失败禁止保存、非数字配置 `safe_float`；透明度落盘改为重读后只改 alpha；保存失败不切页并返回 bool；改键冲突显式确认；备份改时间戳多槽；UAC 取消后普通启动带 `--no-admin`；自检等 HID 接口出现并按序列号精确匹配；蓝牙手柄按硬件 ID 识别；文档数字修正。

**第三轮补修（10 项）**：蓝牙真手柄可被独占（无 USB 祖先 + 硬件 ID 命中即认定为真；USB 但爬不到序列号仍 fail-closed）；独占/释放走 `apply_ds_hold` 串行化 + 持有后核对模式；`_drain` EOF 置 `_dead`、`send()` 先查再发；键位冲突校验覆盖 sticks/dpad/triggers/切换键/静音键；`write_state` 原子写；删除死代码 `_virtual_serial`；空 bus 清理在 API 不可达时不再删自己的账；自检补打 `report[5..8]`；GUI 概览提示与 ps1 启动提示的切换键改为读配置；`pid_alive` 补 `argtypes/restype`。

**第四轮补修（5 项）**：自检等待延长到 12 秒并记录尝试次数/耗时，FAIL 时打印 add 序列号与当前枚举到的接口（连跑 5 次均 PASS，约 1.6 s）；`bus/create` 后紧跟 `add` 偶发 `bus N not found` 时自动重建一次；启动独占加两次重试；键位页冲突选"否"只回退本次改键；独占失败文案拆开（枚举没找到 vs 找到但打不开/被占用）。

## 2026-11-23 · 三态输入切换与真实手柄独占

- 三态状态机：`grab` 管虚拟手柄两态、`use_ds` 管真实手柄，`active = grab and focus_ok and not use_ds`。
- 首次实现"禁用真实手柄"（`DIF_PROPERTYCHANGE`），后证实会连坐重置 USBIP 虚拟设备，废弃。
- 改用独占真实手柄 HID（`CreateFile dwShareMode=0`），按父设备 InstanceId 排除自家虚拟设备。
- 设备流断开自动重连。
- 排查全过程见 [TROUBLESHOOTING.md](TROUBLESHOOTING.md)。

# KM2DS：用键盘鼠标玩 PS5

把电脑上的键盘和鼠标变成一台**真正的 DualSense 手柄**。Windows 设备管理器里能看到 `VID_054C & PID_0CE6`，游戏里显示 ✕ ○ □ △ 的按键提示，而不是"识别成一个 Xbox 手柄"。

典型用法：PS5 开 Remote Play，电脑上用串流客户端连上 PS5，再开 KM2DS，就能用键鼠玩 GTA6 这类没有键鼠支持的游戏。串流客户端只在 **Veyra** 上测试过（PS Remote Play 官方客户端、chiaki-ng 没有测过，见[已知限制](#已知限制)）。

> **和 VIIPER 的关系**：造出虚拟手柄的是上游开源项目 [VIIPER](https://github.com/DualSenseClient/VIIPER)（GPL-3.0，已归档）。KM2DS 是它的键鼠前端，负责把键鼠输入翻译成 DualSense 报文喂给 VIIPER，外加一套装环境、改键、调手感的图形界面。本项目不是 VIIPER 本体，也不修改它。

## 功能

- **真 DualSense**：全部按键、双摇杆、模拟扳机、触摸板、PS 键都有映射。
- **真实手柄一键切换**：按 `Pause` 在"键鼠"和"插在电脑上的真实手柄"之间切换，串流不断线。振动、自适应扳机、手柄喇叭这些只有真手柄才有的东西，切过去照常工作。
- **中文 / English 界面**，右上角一键切换。
- **首次使用向导**：检查环境、下载并校验组件、装驱动、启动服务，按提示点下一步即可。
- **屏幕键位提示**：桌面上悬浮一个手柄轮廓，显示当前键位和模式。
- **改键即时生效**，不用重启。

## 系统要求

- Windows 10 / 11，64 位
- 管理员权限（装驱动、注册服务、切换真实手柄都需要）
- 首次配置需要联网下载两个组件，共约 31 MB；没有网络时可以在别的机器上下载后"本地安装"（见[快速上手](docs/QUICKSTART.md)）

## 快速开始

需要 Python 3.11 和 PyQt5（目前发布的是源码包，还没有打包成单个 exe）。

1. 从 [Releases](https://github.com/minweiS/KM2DS/releases) 下载 `KM2DS-v1.0.0.zip`，解压到一个固定目录（不要放在临时文件夹或桌面）。
2. 装好 Python 3.11 后，在这个目录里打开命令行，运行 `pip install -r requirements.txt`（用 Anaconda 的话已经自带 PyQt5，可以跳过）。
3. 双击 `KM2DS.bat`。界面会提示需要管理员权限，同意后会以管理员身份重新打开。
4. 首次会弹出**使用向导**，依次完成四步：管理员权限 → 下载服务程序 → 安装手柄驱动 → 启动驱动服务。装完驱动要重启一次电脑，重启后再打开向导会从停下的那一步继续。
5. 在概览页点「启动 / 重启」，再打开串流客户端连上 PS5。
6. 进游戏后按 `ScrollLock`，键鼠开始接管。再按一次，键鼠回到电脑上正常使用。

解压出来如果找不到 `KM2DS.bat`，说明多套了一层文件夹，进到 `KM2DS` 那一层。遇到问题看[常见问题](docs/TROUBLESHOOTING.md)和[快速上手](docs/QUICKSTART.md)。

## 默认键位

| 手柄 | 键鼠 | 手柄 | 键鼠 |
|---|---|---|---|
| 左摇杆 | `W` `A` `S` `D` | 十字键 | `I` `J` `K` `L` |
| 右摇杆 | 移动鼠标 | ✕ / ○ / □ / △ | `Space` / `Ctrl` / `R` / `F` |
| L2 / R2 | 鼠标右键 / 鼠标左键 | L1 / R1 | `Q` / `E` |
| L3 / R3 | `Shift` / `C` | PS / 触摸板 | `P` / `M` |
| Create / Options | `PrintScreen` / `1` | | |

另外两个功能键：`ScrollLock` 切换"键鼠接管 / 不接管"，`Pause` 切换"键鼠 / 真实手柄"。

默认键位和手感参数是**按 GTA6 的使用习惯设的**，玩别的游戏建议按自己的习惯改一改。所有键都能在「键位对照」页改，手感在「设置」页改。

## 调手感

打开「设置」页，最常改的是这几项：

- **鼠标灵敏度**：`100` 表示不放大。鼠标动 60 像素摇杆推到满；觉得太慢就调大，太快就调小。
- **鼠标平滑**：越大越跟手，`1.0` 表示不过滤。
- **鼠标曲线**：大于 1 时小幅移动更精细，适合瞄准。
- **发送速率**：默认每秒 500 次，越高越跟手，CPU 占用也越大。

所有配置项的含义见[配置说明](docs/CONFIG.md)。

## 从源码运行

想改代码或者用最新版，可以克隆仓库。需要 Python 3.11（开发时使用的版本）和 PyQt5。

```
git clone https://github.com/minweiS/KM2DS.git KM2DS
cd KM2DS
pip install -r requirements.txt
KM2DS.bat
```

`KM2DS.bat` 会找一个装了 PyQt5 的 Python 来打开界面；找不到就退回命令行菜单。也可以直接运行 `python app\gui.py`。

## 目录结构

```
KM2DS.bat            双击打开界面
app/
  entry.py           统一入口：一个程序按参数分派到界面 / 后端 / 图层 / 自检
  gui.py             主界面（PyQt5）
  overlay.py         屏幕键位提示（tkinter）
  km2ds.py           键鼠转手柄后端
  km2ds_core/        后端模块：报文、键鼠钩子、鼠标映射、手柄切换……
  i18n.py            中英文界面文字
  envcheck.py 等     环境检查、首次向导、组件下载、服务注册、提权
config/config.json   个人配置：仓库里带一份出厂默认值，改过之后就是你自己的设置
bin/                 上游 viiper.exe，由程序下载校验后放进来
runtime/             运行时的 pid、状态、日志
packaging/           PyInstaller 打包脚本
tests/               单元测试
docs/                其余文档
```

程序放在不可写的目录时，`config/`、`bin/`、`runtime/` 会改放到 `%LOCALAPPDATA%\KM2DS\`。

## 工作原理

```
键鼠 ──钩子──▶ km2ds.py ──35 字节 DualSense 报文──▶ viiper.exe（本机 127.0.0.1:3242）
                                                    │ USBIP（127.0.0.1:3241）
                                                    ▼
                                          Windows 设备管理器里出现一台 DualSense
```

`viiper.exe` 由一个开机自启的计划任务（名为 `VIIPER Server`，隐藏窗口）常驻，只监听本机回环地址。它和 usbip-win2 驱动都不随本项目分发，首次使用时从上游的固定地址下载，核对字节数和 SHA256 后才会使用。

细节见[架构说明](docs/ARCHITECTURE.md)。

## 常见问题

见[常见问题](docs/TROUBLESHOOTING.md)。最常用的两条：

- 鼠标指针不见了：运行 `KM2DS.bat cli`，选 `[8]` 恢复鼠标指针。
- 日志在 `runtime\km2ds.log`，界面「概览」页也能直接看。

## 已知限制

- 只在 **Veyra（Veyra-NRVideo）串流 PS5** 上实测过，游戏主要试的是 GTA6。PS Remote Play 官方客户端、chiaki-ng 理论上可用，但没有测试过，欢迎反馈。
- 只支持 DualSense（PS5 手柄）这一种设备类型。
- `Pause` 切换真实手柄只支持 **USB 连接电脑**的手柄；蓝牙连接的手柄切回去后，串流客户端可能仍停在真手柄上。
- 灵敏度、平滑这些手感参数没有在大量游戏里验证过，欢迎反馈。完整的未验证清单见[待实机验证清单](docs/PENDING-VERIFY.md)。

## 开发

```
pip install -r requirements.txt
python -m pytest tests -q          # 单元测试，不碰真实设备
python app\entry.py --selftest     # 端到端自检：发一组输入，用 HID 回读核对
```

打包成单个 exe（需要 PyInstaller）：

```
pip install pyinstaller PyQt5
powershell -ExecutionPolicy Bypass -File packaging\build.ps1     # 产物在 dist\KM2DS.exe
```

## 和其它方案的区别

| 方案 | 为什么不够用 |
|---|---|
| Steam Input | 方向反了：它把"手柄"翻译成"键鼠"，没有"键鼠 → 手柄"；输出也只是 Xbox 手柄 |
| ViGEmBus + UCR | 已归档停更，输出以 Xbox 360 为主 |
| Tigershard/KB2DS | 同类思路，面向 Linux；本项目面向 Windows，并带串流时的真实手柄切换和图形界面 |
| Win2DS5、Xmouse 等 | 同为 Windows 下的键鼠转手柄工具，实现方式各不相同，本项目没有逐一比较过 |

KM2DS 的差异点：Windows；输出的是完整 DualSense 设备；串流时可用 `Pause` 在键鼠和真实手柄之间切换；自带中英文图形界面和自动装环境。

## 许可

本项目以 [GPL-3.0](LICENSE.md) 发布：可以自由使用、修改和分发；分发时（包括分发打包后的 `KM2DS.exe`）要附上许可证并提供对应源码。

另外两点：

- 界面库 PyQt5 也是 GPL-3.0，和本项目一致。
- 上游 VIIPER（GPL-3.0）和 usbip-win2 驱动不随仓库和发布包分发，由使用者在自己的机器上下载。详见[第三方组件声明](docs/THIRD-PARTY-NOTICES.md)。

## 致谢

- [DualSenseClient/VIIPER](https://github.com/DualSenseClient/VIIPER)：虚拟 USB 设备服务端，本项目依赖它。
- [vadimgrn/usbip-win2](https://github.com/vadimgrn/usbip-win2)：USBIP 虚拟主机控制器驱动。

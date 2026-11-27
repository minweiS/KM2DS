# -*- coding: utf-8 -*-
"""配置层：路径常量、默认配置、容错读取。"""
import json
import os
import sys

from .schema import cfg_defaults

_APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # app/（本文件在 app/km2ds_core/）
if _APP not in sys.path:
    sys.path.insert(0, _APP)
import paths                                  # noqa: E402  可写目录 / 只读资源分开算

HERE = _APP                                   # 源码目录（资源从这里取）
BASE = paths.data_root()                      # 可写根：程序目录，不可写时 %LOCALAPPDATA%\\KM2DS
RUNTIME = paths.runtime_dir()                 # pid / 状态文件都放这里
CONFIG_PATH = paths.config_path()
STATE_PATH = os.path.join(RUNTIME, "km2ds_state.json")   # 给 overlay.py 读当前模式
PID_PATH = os.path.join(RUNTIME, "km2ds.pid")            # 给 bat / GUI 停止用
STOP_PATH = os.path.join(RUNTIME, "km2ds.stop")          # 信号文件：存在即优雅退出（能恢复光标）
BUS_PATH = os.path.join(RUNTIME, "km2ds_buses.json")     # 本进程建过的 bus 编号，退出/清理时用
PAD_DISABLE_PATH = os.path.join(RUNTIME, "km2ds_pad_disable.json")  # 已下线待恢复的物理手柄节点

# 入口：源码运行时是脚本；打包后是 exe 自己（带参数重新分派，见 app/entry.py）
ENTRY = (sys.executable if paths.is_frozen() else os.path.join(HERE, "km2ds.py"))


def watchdog_cmd(pid):
    """光标守护进程的命令行。

    打包后 ENTRY 就是 exe 自己，若照旧写 [sys.executable, ENTRY, "--watchdog", pid]
    实际变成 `KM2DS.exe KM2DS.exe --watchdog 1234`，而 entry.py 没有 --watchdog 分派，
    最终落到 GUI —— 于是"多开一个窗口"，且 km2ds 崩了鼠标箭头也回不来。
    """
    args = ["--watchdog", str(int(pid))]
    if paths.is_frozen():
        return [sys.executable, "--km2ds"] + args
    return [sys.executable, ENTRY] + args

# ============================ 默认配置 ============================
# 默认值只写在 km2ds_core/schema.py 一处，DEFAULT_CONFIG 由它生成（见 docs/CONFIG.md）
DEFAULT_CONFIG = cfg_defaults()


BUTTON_BITS = {
    "square": 0x00000010, "cross": 0x00000020, "circle": 0x00000040, "triangle": 0x00000080,
    "l1": 0x00000100, "r1": 0x00000200, "l2": 0x00000400, "r2": 0x00000800,
    "create": 0x00001000, "options": 0x00002000, "l3": 0x00004000, "r3": 0x00008000,
    "ps": 0x00010000, "touchpad": 0x00020000, "mute": 0x00040000,
}

# ============================ 配置读写 ============================
MAPPING_KEYS = ("bindings", "sticks", "dpad", "triggers")


def deep_merge(base, over):
    """顶层字段做合并，映射表(bindings/sticks/dpad/triggers)整体替换——
    否则用户删掉的键会被默认值补回来，改了看起来像没生效。"""
    out = dict(base)
    for k, v in (over or {}).items():
        if k in MAPPING_KEYS:
            out[k] = dict(v) if isinstance(v, dict) else {}
        elif isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def ensure_config(path=CONFIG_PATH):
    """配置文件不存在就按出厂默认值生成一份；返回是否新建。

    打包版不带配置文件，第一次打开界面时还没有它——以前界面会直接报"读不到设置文件"，
    键位页/设置页都不能保存。出厂默认值只有 schema 这一份，所以生成的和缺键时补的完全一致。
    """
    if os.path.exists(path):
        return False
    try:
        cfg, created, _err = load_config(path)
        if not created:
            return False
        import i18n                              # 延迟导入：配置层平时不依赖界面文字
        note = i18n.config_note()
        if note:                                 # 给第一次打开这个文件的人留一句说明
            cfg["_说明"] = note
            with open(path, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return created


def load_config(path=CONFIG_PATH, keep=None):
    """返回 (配置, 是否新建, 错误信息)。解析失败时沿用 keep（热重载时不打断运行）。"""
    if not os.path.exists(path):
        try:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(DEFAULT_CONFIG, f, ensure_ascii=False, indent=2)
        except Exception as e:
            return json.loads(json.dumps(DEFAULT_CONFIG)), False, str(e)
        return json.loads(json.dumps(DEFAULT_CONFIG)), True, None
    try:
        with open(path, "r", encoding="utf-8") as f:
            user = json.load(f)
    except Exception as e:
        return (keep if keep is not None else json.loads(json.dumps(DEFAULT_CONFIG))), False, str(e)
    return deep_merge(DEFAULT_CONFIG, user), False, None


# 配置值一律走这里转换：json 里写成 "125" / "false" 也能接受，绝不让热重载抛异常
def cfg_bool(value, default=True):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on", "y")
    return default


def cfg_num(cfg, key, default, lo=None, hi=None):
    try:
        v = float(cfg.get(key, default))
    except (TypeError, ValueError):
        v = float(default)
    if lo is not None and v < lo:
        v = lo
    if hi is not None and v > hi:
        v = hi
    return v


def cfg_int(cfg, key, default, lo=None, hi=None):
    v = int(round(cfg_num(cfg, key, default, lo, hi)))
    return v

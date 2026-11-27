# -*- coding: utf-8 -*-
"""目录规划：把"只读资源"和"可写数据"分开算，源码运行与打包（PyInstaller）都适用。

为什么分开
----------
- 源码运行：代码在 `app/`，数据（config/、runtime/、bin/）在仓库根，二者是同一个父目录。
- 打包后：exe 所在目录可能不可写（Program Files、只读盘、别人电脑的公共目录），
  这时 config/、runtime/、bin/ 一起退到 `%LOCALAPPDATA%\\\\KM2DS\\`，
  界面上会显示实际位置（设置页 → 高级信息），不至于"配置写哪去了都不知道"。
- 只读资源（i18n 表格、schema 之类）在冻结环境里由 `sys._MEIPASS` 提供，
  不往那里写任何东西。

所有路径都按需计算（不缓存死），测试可以直接改 `%LOCALAPPDATA%` 或 `sys.frozen`。
"""

import os
import sys

APP_NAME = "KM2DS"


def is_frozen():
    """打包后为 True（PyInstaller 会把 sys.frozen 置 True）。"""
    return bool(getattr(sys, "frozen", False))


def program_dir():
    """exe 所在目录（打包后）/ 仓库根目录（源码运行时：app/ 的上一级）。"""
    if is_frozen():
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def resource_root():
    """只读资源根：打包后是 PyInstaller 的临时解包目录，源码运行时是 app/。"""
    if is_frozen():
        return getattr(sys, "_MEIPASS", program_dir())
    return os.path.dirname(os.path.abspath(__file__))


def resource(*parts):
    """拼一个只读资源路径（数据文件、图标、schema 之类）。"""
    return os.path.join(resource_root(), *parts)


_DATA_ROOT = None


def _writable(folder):
    """真的去写一个临时文件判断：只查 os.access 在 Windows 上会给出乐观答案。"""
    try:
        os.makedirs(folder, exist_ok=True)
        probe = os.path.join(folder, ".write-test-%d" % os.getpid())
        with open(probe, "w", encoding="utf-8") as f:
            f.write("ok")
        os.remove(probe)
        return True
    except Exception:
        return False


def reset_cache():
    """清掉 data_root 的进程内缓存（测试用；正常运行不需要）。"""
    global _DATA_ROOT
    _DATA_ROOT = None


def local_appdata():
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, APP_NAME)


def data_root():
    """可写根目录：优先 exe 旁边；不可写就用 %LOCALAPPDATA%\\\\KM2DS。

    结果在进程内只算一次：探测要真的写一个文件，界面每 1.5 秒刷新一次
    就会写一次，没必要。目录权限在运行期不会变，缓存是安全的。
    """
    global _DATA_ROOT
    if _DATA_ROOT:
        return _DATA_ROOT
    prog = program_dir()
    if _writable(prog):
        _DATA_ROOT = prog
        return prog
    fallback = local_appdata()
    os.makedirs(fallback, exist_ok=True)
    _DATA_ROOT = fallback
    return fallback


def is_portable():
    """数据是不是就放在程序目录（False = 用了 %LOCALAPPDATA% 兜底）。"""
    return os.path.abspath(data_root()) == os.path.abspath(program_dir())


def config_dir():
    return os.path.join(data_root(), "config")


def runtime_dir():
    return os.path.join(data_root(), "runtime")


def bin_dir():
    return os.path.join(data_root(), "bin")


def config_path():
    return os.path.join(config_dir(), "config.json")


def runtime(*parts):
    return os.path.join(runtime_dir(), *parts)


def binary(name):
    """bin/ 下的可执行文件（例如 viiper.exe）。"""
    return os.path.join(bin_dir(), name)


def ensure_dirs():
    """启动时把可写目录建出来，返回实际使用的位置（界面要显示）。"""
    for d in (config_dir(), runtime_dir(), bin_dir()):
        os.makedirs(d, exist_ok=True)
    return {"root": data_root(), "config": config_dir(), "runtime": runtime_dir(),
            "bin": bin_dir(), "portable": is_portable()}


def describe():
    """给界面/日志用的一行位置说明。"""
    try:
        import i18n
        where = i18n.tr("adv.path.portable" if is_portable() else "adv.path.localappdata")
        return i18n.tr("adv.path.where", path=data_root(), where=where)
    except Exception:
        where = "程序目录" if is_portable() else "本机用户目录（程序目录不可写）"
        return "数据位置：%s（%s）" % (data_root(), where)

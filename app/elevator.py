# -*- coding: utf-8 -*-
"""提权子进程：一个 UAC 把"注册服务 + 启动 + 防火墙 +（可选）装驱动"全做完。

界面（gui.repair_all）先用 ShellExecuteW(runas) 拉起本进程，参数是
`--repair --params <json> --result <json>`；本进程跑完把结果写进 result 文件，
界面轮询文件拿结果——不靠管道/窗口消息，简单可靠，也不会一步一个 UAC。
"""

import json
import os
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)


def _log(msg):
    """提权进程没有控制台，出错别静默：写一行到 runtime 的 repair.log，再给 stderr。"""
    line = "%s [repair] %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg)
    try:
        import paths
        d = paths.runtime_dir()
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "repair.log"), "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass
    try:
        sys.stderr.write(line + "\n")
    except Exception:
        pass


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    params_path, result_path = "", ""
    if "--params" in argv:
        params_path = argv[argv.index("--params") + 1]
    if "--result" in argv:
        result_path = argv[argv.index("--result") + 1]
    if not params_path or not result_path:
        print("usage: --repair --params <json> --result <json>")
        return 2

    import service
    import i18n

    try:
        with open(params_path, "r", encoding="utf-8") as f:
            params = json.load(f)
    except Exception as e:
        service.write_result(result_path, {"ok": False, "steps": [
            {"name": "params", "ok": False, "detail": str(e)}], "need_reboot": False})
        return 1

    # 先读到 params 才能知道界面语言；放在读文件之前只会 NameError 再被吞掉，
    # 结果提权进程永远用默认语言输出。
    try:
        i18n.set_lang(params.get("lang") or i18n.get_lang())
    except Exception as e:
        _log("set_lang failed: %s: %s" % (type(e).__name__, e))

    data = service.repair(
        install_dir=params.get("install_dir") or os.getcwd(),
        log_file=params.get("log_file"),
        driver_exe=params.get("driver_exe"),
    )
    service.write_result(result_path, data)
    return 0 if data.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

# -*- coding: utf-8 -*-
"""四项环境检查：管理员 / 驱动 / 服务程序 / 驱动服务在跑。

设计要点：判定逻辑与探测函数分开——`evaluate(probes)` 只吃注入进来的探测器，
测试可以喂假探测器（不碰真机、不弹 UAC、不查 pnputil）。
"""

import ctypes
import os
import socket
import subprocess

import upstream

# 顺序即界面顺序：先权限（后面几步都依赖它），再驱动，再程序，最后是否在跑
ITEMS = ("admin", "driver", "viiper", "service")


NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _run(cmd, timeout=20):
    """跑外部探测命令；一律隐藏窗口，否则 pythonw 下会闪黑框。"""
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout, text=True,
                          errors="replace", creationflags=NO_WINDOW)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except Exception as e:
        return -1, str(e)


def probe_admin():
    """当前进程有没有管理员权限。

    没权限时给一句原因（和其他检查项一样走 detail 显示），界面直接写在那一行
    下面，不用只靠底部「下一步」提示。
    """
    try:
        ok = bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        ok = False
    return ok, ("" if ok else upstream.Err("admin.need"))


def probe_driver():
    """usbip-win2 驱动装没装：pnputil 里找 usbip2_filter（Provider=USBIP-WIN2）。"""
    rc, out = _run(["pnputil", "/enum-drivers"])
    text = out.lower()
    if rc == 0 and "usbip2_filter" in text and "usbip-win2" in text:
        return True, ""
    if rc != 0:
        return False, upstream.Err("drv.query")
    return False, upstream.Err("drv.missing")


def probe_viiper(bin_dir=None):
    """bin\\viiper.exe 在不在、哈希对不对。"""
    bin_dir = bin_dir or None
    if bin_dir is None:
        import paths
        bin_dir = paths.bin_dir()
    ok, why = upstream.viiper_present(bin_dir)
    return ok, "" if ok else why


def probe_service(port=3242):
    """驱动服务在不在跑：连一下管理端口。"""
    try:
        s = socket.create_connection(("127.0.0.1", int(port)), timeout=0.8)
        s.close()
        return True, ""
    except OSError:
        return False, upstream.Err("svc.noresp")


DEFAULT_PROBES = {
    "admin": probe_admin,
    "driver": probe_driver,
    "viiper": probe_viiper,
    "service": probe_service,
}


def evaluate(probes=None):
    """跑四项检查，返回 [{id, ok, detail}]（顺序固定，便于界面与测试对齐）。

    探测器抛异常一律算"未通过"，并把异常写进 detail —— 界面不能因为一个探测崩掉。
    """
    probes = dict(DEFAULT_PROBES if probes is None else probes)
    out = []
    for key in ITEMS:
        fn = probes.get(key)
        if fn is None:
            out.append({"id": key, "ok": False, "detail": upstream.Err("noprobe")})
            continue
        try:
            ok, detail = fn()
            out.append({"id": key, "ok": bool(ok), "detail": "" if ok else (detail or "")})
        except Exception as e:
            out.append({"id": key, "ok": False, "detail": "%s: %s" % (type(e).__name__, e)})
    return out


def all_ok(results):
    return all(r["ok"] for r in results)


def first_bad(results):
    """第一个没过的那项（向导从这一步继续）。全过返回 None。"""
    for r in results:
        if not r["ok"]:
            return r["id"]
    return None


def need_restart_hint(results):
    """驱动装完必须重启：驱动过了但服务没跑，仍然要提示重启。"""
    by = {r["id"]: r["ok"] for r in results}
    return bool(by.get("driver")) and not bool(by.get("service"))

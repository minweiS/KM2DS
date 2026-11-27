# -*- coding: utf-8 -*-
"""驱动服务：用代码注册计划任务（不再依赖写死本机路径的 XML）+ 防火墙 + 驱动安装。

为什么不再用 `_setup\\VIIPER-Server-task-backup.xml`
------------------------------------------------------
那份 XML 写死了旧的安装盘符与目录、旧的计算机名\\用户名、某个用户的 AppData 路径和
SID，换机器/搬目录就失效。这里所有路径都按"当前安装目录 + 当前用户"现算：
- 执行：`bin\\viiper.exe server --log.file <%APPDATA%\\VIIPER\\viiper.log>`（隐藏窗口启动）
- 触发：登录后 10 秒，`InteractiveToken`（不写 UserId，谁登录就用谁的身份）
- 隐藏、忽略多实例、不限执行时长，与旧任务等价

提权：这些操作都要管理员。`repair()` 设计成由**一个提权子进程**一次做完
（注册/启动任务 + 防火墙 + 可选装驱动），结果写 JSON 回传给界面，
避免一步一个 UAC。
"""

import json
import os
import subprocess
import tempfile
import xml.sax.saxutils as sax

TASK_NAME = "VIIPER Server"
FIREWALL_RULES = (("VIIPER API 3242 (localhost)", 3242),
                  ("VIIPER USBIP 3241 (localhost)", 3241))

LOG_SUBPATH = os.path.join("VIIPER", "viiper.log")


def log_path(appdata=None):
    """日志路径：%APPDATA%\\VIIPER\\viiper.log（不写死某个用户的绝对路径）。"""
    base = appdata or os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, LOG_SUBPATH)


def _exe_path(install_dir):
    return os.path.join(install_dir, "bin", "viiper.exe")


def _ps(s):
    """放进 PowerShell 单引号字符串里：单引号本身要写成两个。"""
    return "'" + str(s).replace("'", "''") + "'"


def task_command(install_dir, log_file):
    """旧任务是"powershell 隐藏窗口启动"，这里保持等价但路径现算。

    路径统一用 PowerShell 单引号包起来：外层只有一个 -Command "…"，不会出现
    "…\"…\"…" 这种嵌套双引号——装到带空格的目录（例如中文路径）时才不会散架。
    """
    exe = _exe_path(install_dir)
    inner = ('Start-Process -FilePath %s -ArgumentList %s,%s,%s '
             '-WorkingDirectory %s -WindowStyle Hidden'
             % (_ps(exe), _ps("server"), _ps("--log.file"), _ps(log_file),
                _ps(install_dir)))
    return "powershell.exe", '-NoProfile -WindowStyle Hidden -Command "%s"' % inner


def task_xml(install_dir, log_file=None):
    """生成计划任务 XML。只含当前机器上算出来的路径，没有写死的盘符/用户名/SID。"""
    log_file = log_file or log_path()
    cmd, args = task_command(install_dir, log_file)
    return """<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>VIIPER virtual controller service (started at logon, hidden)</Description>
  </RegistrationInfo>
  <Triggers>
    <LogonTrigger>
      <Enabled>true</Enabled>
      <Delay>PT10S</Delay>
    </LogonTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <IdleSettings>
      <StopOnIdleEnd>false</StopOnIdleEnd>
      <RestartOnIdle>false</RestartOnIdle>
    </IdleSettings>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>true</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>7</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>%s</Command>
      <Arguments>%s</Arguments>
    </Exec>
  </Actions>
</Task>
""" % (sax.escape(cmd), sax.escape(args))


NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _run(cmd, timeout=30):
    """schtasks / netsh / pnputil 一律隐藏窗口：提权子进程与 GUI 下都不该闪黑框。"""
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout, text=True,
                           errors="replace", creationflags=NO_WINDOW)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except Exception as e:
        return -1, str(e)


def query_task_xml():
    rc, out = _run(["schtasks", "/query", "/tn", TASK_NAME, "/xml"])
    return out if rc == 0 else ""


def installed_dir_from_xml(xml_text):
    """从任务 XML 里抠出它指向的安装目录（用于发现"指向别处"的旧任务）。"""
    if not xml_text:
        return ""
    text = xml_text.replace("&quot;", '"').replace("&apos;", "'")
    marker = "-WorkingDirectory "
    if marker not in text:
        return ""
    tail = text.split(marker, 1)[1].lstrip()
    if tail.startswith("'"):
        # PowerShell 单引号串：内部的 ' 写成两个 ''，要按转义扫，不能见 ' 就断
        out, i = [], 1
        while i < len(tail):
            ch = tail[i]
            if ch == "'":
                if tail[i + 1:i + 2] == "'":
                    out.append("'")
                    i += 2
                    continue
                break
            out.append(ch)
            i += 1
        return "".join(out).strip()
    if tail.startswith('"'):
        return tail[1:].split('"', 1)[0].strip()
    # 没引号的写法（老任务）：取到下一个空格为止
    return tail.split(" ", 1)[0].strip()


def register_task(install_dir, log_file=None):
    """写临时 XML → schtasks /Create /XML /F。返回 (ok, 输出)。"""
    xml = task_xml(install_dir, log_file)
    fd, path = tempfile.mkstemp(suffix=".xml", prefix="viiper-task-")
    try:
        with os.fdopen(fd, "w", encoding="utf-16", newline="\n") as f:
            f.write(xml)
        rc, out = _run(["schtasks", "/Create", "/XML", path, "/TN", TASK_NAME, "/F"])
        return rc == 0, out
    finally:
        try:
            os.remove(path)
        except Exception:
            pass


def run_task():
    return _run(["schtasks", "/run", "/tn", TASK_NAME])


def end_task():
    return _run(["schtasks", "/end", "/tn", TASK_NAME])


def rule_exists(name):
    rc, _ = _run(["netsh", "advfirewall", "firewall", "show", "rule", "name=" + name])
    return rc == 0


def ensure_firewall(probe=None):
    """两条仅回环的入站规则；已存在就跳过。返回 (ok, [说明...])。"""
    probe = probe or rule_exists
    msgs, ok = [], True
    for name, port in FIREWALL_RULES:
        if probe(name):
            msgs.append("skip:" + name)
            continue
        rc, out = _run(["netsh", "advfirewall", "firewall", "add", "rule",
                        "name=" + name, "dir=in", "action=allow", "protocol=TCP",
                        "localport=%d" % port, "remoteip=127.0.0.1", "profile=any"])
        if rc != 0:
            ok = False
            msgs.append("fail:%s:%s" % (name, out.strip()[:120]))
        else:
            msgs.append("add:" + name)
    return ok, msgs


def _tr(key):
    """界面文案（提权子进程里已经按界面语言初始化过 i18n）。"""
    try:
        import i18n
        return i18n.tr(key)
    except Exception:
        return key


def launch_installer(exe_path):
    """跑上游驱动安装器（它自己会要一次 UAC）。不等待——装完提示重启即可。"""
    try:
        os.startfile(exe_path)
        return True, "installer started"
    except Exception as e:
        return False, str(e)


def repair(install_dir, log_file=None, driver_exe=None):
    """提权子进程里跑的一整套：注册服务 → 启动 → 防火墙 →（可选）装驱动。

    返回 dict：{ok, steps:[{name, ok, detail}], need_reboot}
    """
    steps = []

    ok, out = register_task(install_dir, log_file)
    steps.append({"name": "register", "ok": ok, "detail": out.strip()})
    if ok:
        rc, out2 = run_task()
        steps.append({"name": "start", "ok": rc == 0, "detail": out2.strip()})

    fw_ok, fw_msgs = ensure_firewall()
    steps.append({"name": "firewall", "ok": fw_ok, "detail": "; ".join(fw_msgs)})

    pending = []
    if driver_exe and os.path.exists(driver_exe):
        drv_ok, drv_msg = launch_installer(driver_exe)
        import upstream
        if drv_ok:
            # 安装器只是被拉起来了，装没装完、要不要重启由它自己的窗口决定。
            # 这一步既不是成功也不是失败，标成"待用户在安装器里完成"。
            steps.append({"name": "driver", "ok": None,
                          "detail": _tr("drv.installer.open")})
            pending.append("driver")
        else:
            steps.append({"name": "driver", "ok": False,
                          "detail": str(upstream.text(drv_msg))})

    # ok 只看真正的失败项；待完成的步骤不算失败，也不再据此报"需要重启"
    return {"ok": not any(s.get("ok") is False for s in steps),
            "steps": steps, "need_reboot": False, "pending": pending}


def write_result(path, data):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False


def read_result(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None

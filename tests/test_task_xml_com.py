# -*- coding: utf-8 -*-
"""任务 XML 必须能被计划任务 COM 接受（只解析，不注册）。"""
import io
import os
import re
import subprocess
import sys
import tempfile

import pytest

import service


PS = "powershell.exe"


def _parse_with_com(xml_path):
    """Schedule.Service → NewTask(0).XmlText = 文件内容。返回 (returncode, out, err)。

    只创建内存任务对象再赋值，从不调用 RegisterTask*，所以不会在系统里留下任何任务。
    """
    script = (
        "$ErrorActionPreference='Stop';"
        "$svc = New-Object -ComObject Schedule.Service;"
        "$svc.Connect();"
        "$t = $svc.NewTask(0);"
        "$t.XmlText = (Get-Content -Raw -Encoding Unicode -LiteralPath '%s');"
        "$n = @($t.Definition.Actions).Count;"
        "Write-Output ('PARSED ' + $t.Name + ' ACTIONS=' + $n)" % xml_path
    )
    r = subprocess.run([PS, "-NoProfile", "-NonInteractive", "-Command", script],
                       capture_output=True, text=True, errors="replace", timeout=60,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return r.returncode, r.stdout, r.stderr


@pytest.mark.skipif(os.name != "nt", reason="计划任务 COM 只在 Windows 上")
def test_task_xml_is_accepted_by_task_scheduler_com():
    xml = service.task_xml(r"D:\Some Folder\KM2DS 中文", r"C:\Users\x\AppData\Roaming\VIIPER\viiper.log")
    fd, path = tempfile.mkstemp(suffix=".xml")
    os.close(fd)
    try:
        # 声明是 UTF-16，就必须真的按 UTF-16 存，否则 COM 会直接拒绝
        with io.open(path, "w", encoding="utf-16") as f:
            f.write(xml)
        code, out, err = _parse_with_com(path)
        assert code == 0, err
        assert "PARSED" in out
        # 真的是一个"启动程序"动作，不是被解析器悄悄丢掉
        assert "ACTIONS=1" in out, out
    finally:
        os.unlink(path)


@pytest.mark.skipif(os.name != "nt", reason="计划任务 COM 只在 Windows 上")
def test_task_xml_with_plain_ascii_path_also_parses():
    xml = service.task_xml(r"C:\KM2DS", r"C:\Users\x\AppData\Roaming\VIIPER\viiper.log")
    fd, path = tempfile.mkstemp(suffix=".xml")
    os.close(fd)
    try:
        with io.open(path, "w", encoding="utf-16") as f:
            f.write(xml)
        code, out, err = _parse_with_com(path)
        assert code == 0, err
        assert "ACTIONS=1" in out, out
    finally:
        os.unlink(path)


def test_task_xml_uses_exec_not_execute():
    xml = service.task_xml(r"C:\KM2DS", r"C:\Users\x\AppData\Roaming\VIIPER\viiper.log")
    assert "<Exec>" in xml and "</Exec>" in xml
    assert "<Execute>" not in xml


@pytest.mark.skipif(os.name != "nt", reason="计划任务 COM 只在 Windows 上")
def test_execute_spelling_is_rejected_by_com():
    """反证：同样的 XML 把 <Exec> 写成 <Execute>，COM 必须报 (38,7):Execute:。

    这条不测产品代码，测的是上面那条测试真的能发现问题（不是永远绿）。
    """
    xml = service.task_xml(r"C:\KM2DS", r"C:\Users\x\AppData\Roaming\VIIPER\viiper.log")
    bad = xml.replace("<Exec>", "<Execute>").replace("</Exec>", "</Execute>")
    fd, path = tempfile.mkstemp(suffix=".xml")
    os.close(fd)
    try:
        with io.open(path, "w", encoding="utf-16") as f:
            f.write(bad)
        code, out, err = _parse_with_com(path)
    finally:
        os.unlink(path)
    assert code != 0
    text = out + err
    assert "Execute" in text, text[-200:]
    assert re.search(r"\(\d+,\d+\)", text), text[-200:]   # COM 会指出出错的行列

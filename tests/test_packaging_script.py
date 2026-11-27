# -*- coding: utf-8 -*-
"""打包脚本不能写死某台机器的解释器路径（这里只做静态检查，不跑打包）。"""

import io
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PS1 = os.path.join(HERE, "packaging", "build.ps1")


def _text():
    with io.open(PS1, encoding="utf-8") as f:
        return f.read()


def test_no_hardcoded_interpreter_path():
    s = _text()
    low = s.lower()
    assert "anaconda" not in low
    assert "programdata" not in low
    # 不该出现任何盘符开头的绝对 exe 路径
    assert "c:\\" not in low and "g:\\" not in low


def test_candidates_come_from_env_and_path():
    s = _text()
    assert "$env:PYTHON" in s
    assert '"python"' in s
    assert "Get-Command py" in s


def test_checks_exit_code_and_fails_loudly():
    s = _text()
    assert "$LASTEXITCODE" in s
    assert "throw" in s


def test_script_is_valid_powershell():
    """用 pwsh 的解析器过一遍语法（只解析，不执行）。"""
    import shutil
    import subprocess

    pwsh = shutil.which("pwsh") or shutil.which("powershell")
    if not pwsh:
        return
    code = ("$e=$null;$t=$null;"
            "[void][System.Management.Automation.Language.Parser]::ParseFile(%r,[ref]$t,[ref]$e);"
            "if($e){$e|%%{$_.Message};exit 1}else{'PARSE OK'}" % PS1)
    out = subprocess.run([pwsh, "-NoProfile", "-Command", code],
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "PARSE OK" in out.stdout

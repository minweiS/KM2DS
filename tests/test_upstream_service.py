# -*- coding: utf-8 -*-
"""上游组件：哈希校验对/错两条路径、zip 安装、下载进度与取消、计划任务参数。"""
import hashlib
import io
import os
import zipfile

import pytest

import service
import upstream


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def test_verify_file_ok_and_bad(tmp_path):
    f = tmp_path / "a.bin"
    data = b"hello viiper"
    f.write_bytes(data)
    ok, actual = upstream.verify_file(str(f), _sha(data))
    assert ok and actual == _sha(data)
    # 大小/内容对不上都不通过
    ok, actual = upstream.verify_file(str(f), "0" * 64)
    assert not ok and actual == _sha(data)
    # 文件不存在：返回 False，不抛异常
    ok, actual = upstream.verify_file(str(tmp_path / "missing.bin"), _sha(data))
    assert not ok


def _make_zip(tmp_path, exe_bytes, lic=b"GPL text"):
    zp = tmp_path / "viiper-windows-amd64.zip"
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("viiper.exe", exe_bytes)
        z.writestr("licenses.txt", lic)
    return zp


def test_install_from_zip_ok(tmp_path, monkeypatch):
    exe = b"fake-viiper-binary" * 100
    zp = _make_zip(tmp_path, exe)
    monkeypatch.setattr(upstream, "VIIPER_SHA256", _sha(zp.read_bytes()))
    monkeypatch.setattr(upstream, "VIIPER_ZIP_SIZE", zp.stat().st_size)
    monkeypatch.setattr(upstream, "VIIPER_EXE_SHA256", _sha(exe))
    monkeypatch.setattr(upstream, "VIIPER_EXE_SIZE", len(exe))
    bin_dir = tmp_path / "bin"
    ok, msg = upstream.install_from_zip(str(zp), str(bin_dir))
    assert ok, msg
    assert (bin_dir / "viiper.exe").read_bytes() == exe
    # 许可证必须一起落地（GPL 要求随附）
    assert (bin_dir / "licenses.txt").exists()


def test_install_from_zip_rejects_bad_zip_hash(tmp_path, monkeypatch):
    exe = b"another-binary"
    zp = _make_zip(tmp_path, exe)
    monkeypatch.setattr(upstream, "VIIPER_SHA256", "0" * 64)
    monkeypatch.setattr(upstream, "VIIPER_ZIP_SIZE", 0)
    bin_dir = tmp_path / "bin"
    ok, msg = upstream.install_from_zip(str(zp), str(bin_dir))
    assert not ok and msg.code in ("hash", "exe_hash")
    assert not (bin_dir / "viiper.exe").exists()


def test_install_from_zip_rejects_bad_exe_hash(tmp_path, monkeypatch):
    exe = b"tampered-binary"
    zp = _make_zip(tmp_path, exe)
    monkeypatch.setattr(upstream, "VIIPER_SHA256", _sha(zp.read_bytes()))
    monkeypatch.setattr(upstream, "VIIPER_ZIP_SIZE", zp.stat().st_size)
    monkeypatch.setattr(upstream, "VIIPER_EXE_SHA256", "0" * 64)
    bin_dir = tmp_path / "bin"
    ok, msg = upstream.install_from_zip(str(zp), str(bin_dir))
    assert not ok and msg.code in ("hash", "exe_hash")
    assert not (bin_dir / "viiper.exe").exists()


def test_install_from_exe_paths(tmp_path, monkeypatch):
    src = tmp_path / "viiper-download.exe"
    src.write_bytes(b"local-exe")
    monkeypatch.setattr(upstream, "VIIPER_EXE_SHA256", _sha(b"local-exe"))
    monkeypatch.setattr(upstream, "VIIPER_EXE_SIZE", len(b"local-exe"))
    bin_dir = tmp_path / "bin"
    ok, _msg = upstream.install_from_exe(str(src), str(bin_dir))
    assert ok and (bin_dir / "viiper.exe").read_bytes() == b"local-exe"

    monkeypatch.setattr(upstream, "VIIPER_EXE_SHA256", "0" * 64)
    ok, msg = upstream.install_from_exe(str(src), str(tmp_path / "bin2"))
    assert not ok and msg.code == "hash"


def test_viiper_present_size_and_hash(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    exe = bin_dir / "viiper.exe"
    exe.write_bytes(b"x" * 10)
    monkeypatch.setattr(upstream, "VIIPER_EXE_SIZE", 10)
    monkeypatch.setattr(upstream, "VIIPER_EXE_SHA256", _sha(b"x" * 10))
    assert upstream.viiper_present(str(bin_dir))[0] is True

    exe.write_bytes(b"y" * 10)
    ok, why = upstream.viiper_present(str(bin_dir))
    assert ok is False and why.code in ("present.hash", "present.size")
    exe.unlink()
    ok, why = upstream.viiper_present(str(bin_dir))
    assert not ok and why.code == "present.missing"


def test_download_reports_progress_and_can_be_cancelled(tmp_path):
    """用 file:// URL 当"网络"：验证进度回调与取消逻辑，不依赖外网。"""
    src = tmp_path / "src.bin"
    src.write_bytes(b"z" * (upstream.CHUNK + 100))
    part = tmp_path / "out.part"
    seen = []
    ok, total = upstream.download(src.as_uri(), str(part),
                                  on_chunk=lambda d, t: seen.append((d, t)))
    assert ok and total == src.stat().st_size
    assert part.read_bytes() == src.read_bytes()
    assert seen and seen[-1][0] == total

    # 取消：should_stop 立刻为真 → 返回 False + "cancelled"
    ok, msg = upstream.download(src.as_uri(), str(tmp_path / "out2.part"),
                                should_stop=lambda: True)
    assert not ok and msg == "cancelled"


def test_task_xml_has_no_machine_specific_paths():
    """计划任务参数必须按传入的安装目录现算，不能残留本机信息。"""
    xml = service.task_xml(r"D:\Some Folder\KM2DS 中文", r"C:\Users\someone\AppData\Roaming\VIIPER\viiper.log")
    for bad in ("G:\\AI\\KM2DS", "DESKTOP-", "S-1-5-21", "\\admin\\"):
        assert bad not in xml
    assert "D:\\Some Folder\\KM2DS 中文\\bin\\viiper.exe" in xml
    assert "viiper.log" in xml
    assert "<Hidden>true</Hidden>" in xml
    assert "<MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>" in xml
    assert "<LogonType>InteractiveToken</LogonType>" in xml


def test_installed_dir_from_xml_roundtrip():
    for d in (r"C:\plain\KM2DS", r"D:\Some Folder\KM2DS 中文", r"C:\O'Brien\KM2DS"):
        xml = service.task_xml(d, r"C:\Users\x\AppData\Roaming\VIIPER\viiper.log")
        assert service.installed_dir_from_xml(xml) == d
    assert service.installed_dir_from_xml("") == ""
    assert service.installed_dir_from_xml("<Task/>") == ""


def test_firewall_rules_skip_when_existing(monkeypatch):
    calls = []
    monkeypatch.setattr(service, "_run", lambda *a, **k: calls.append(a) or (0, ""))
    ok, msgs = service.ensure_firewall(probe=lambda name: True)
    assert ok and len(msgs) == len(service.FIREWALL_RULES)
    assert all(m.startswith("skip:") for m in msgs)
    assert calls == []          # 已存在就不该再调 netsh


def test_firewall_rules_add_loopback_only(monkeypatch):
    calls = []

    def fake_run(cmd, timeout=30):
        calls.append(cmd)
        return 0, ""

    monkeypatch.setattr(service, "_run", fake_run)
    ok, msgs = service.ensure_firewall(probe=lambda name: False)
    assert ok and all(m.startswith("add:") for m in msgs)
    for cmd in calls:
        assert "remoteip=127.0.0.1" in cmd
        assert "dir=in" in cmd and "action=allow" in cmd


def test_log_path_uses_appdata():
    assert service.log_path(r"C:\Users\x\AppData\Roaming").endswith(
        os.path.join("VIIPER", "viiper.log"))   # 上游服务自己的日志，目录名跟着上游走


def test_pinned_upstream_constants():
    """固定的就是用户核实过的那一套：直链、字节数、哈希，且不依赖 API。"""
    assert upstream.viiper_url() == (
        "https://github.com/DualSenseClient/VIIPER/releases/download/v1.0.1/"
        "viiper-windows-amd64.zip")
    assert upstream.usbip_url() == (
        "https://github.com/vadimgrn/usbip-win2/releases/download/v.0.9.8.1/"
        "USBip-0.9.8.1-x64.exe")
    assert upstream.VIIPER_ZIP_SIZE == 4956699
    assert upstream.USBIP_SIZE == 26083632
    assert upstream.VIIPER_SHA256 == (
        "18152fba65225a99c6932ae4afcf38889a6b4bd7e753d96b13c7f503e494d0be")
    assert upstream.VIIPER_EXE_SHA256 == (
        "dc02fdc07747b09b6b1d36943939ceb51883abc5ff6ff66adfa69d7f7a0a9aab")
    assert upstream.USBIP_SHA256 == (
        "38cad6d4432b52d5bb9409d9ad03b72fdffc4ada4cd3a48fbeca1a2752a8518a")
    assert not hasattr(upstream, "api_url")      # 运行时不查"最新版"
    # 仓库里不该出现"按 API 取最新版"的写法
    src = io.open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                               "app", "upstream.py"), encoding="utf-8").read()
    assert "api.github.com" not in src
    assert "releases/latest" not in src


def test_local_file_install_is_real_and_hash_checked():
    """本机 _setup 里的正版安装包应当能直接通过校验（退路必须真的可用）。"""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    zp = os.path.join(here, "_setup", upstream.VIIPER_ASSET)
    if not os.path.exists(zp):
        pytest.skip("本机没有 _setup 安装包，跳过（发布环境不该带它）")
    ok, actual = upstream.verify_file(zp, upstream.VIIPER_SHA256, upstream.VIIPER_ZIP_SIZE)
    assert ok and actual == upstream.VIIPER_SHA256

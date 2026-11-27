# -*- coding: utf-8 -*-
"""上游组件：固定版本 + 固定文件名 + 官方哈希，下载/校验/安装都在这里。

为什么全部钉死
--------------
发布包不带 `bin\\viiper.exe` 与 usbip-win2 安装包（GPL 与体积，见 README 第三节与
THIRD-PARTY-NOTICES），使用者第一次运行才下载。这里坚持"固定 tag + 固定 asset 名 +
固定 SHA256"：不跟着 latest 飘，避免上游改协议后本项目静默失效。
Alia5/VIIPER 是**另一个同名但无关**的仓库（另一套实现，资产是单文件
`viiper-windows-amd64.exe`），不是本项目上游的新仓库，也不是本项目的替代品；
它与本项目使用的 35 字节 DualSense 报文是否兼容未经验证，所以这里仍只钉
DualSenseClient/VIIPER v1.0.1。

已核实的上游信息（2026-11-27，GitHub Releases API 的 asset digest 与本地文件一致）：
- DualSenseClient/VIIPER v1.0.1 → viiper-windows-amd64.zip
  sha256 18152fba65225a99c6932ae4afcf38889a6b4bd7e753d96b13c7f503e494d0be
  解出的 viiper.exe sha256 DC02FDC0…A0A9AAB、大小 11,643,392，同包还有 licenses.txt
- vadimgrn/usbip-win2 v.0.9.8.1 → USBip-0.9.8.1-x64.exe
  sha256 38cad6d4432b52d5bb9409d9ad03b72fdffc4ada4cd3a48fbeca1a2752a8518a
"""

import hashlib
import io
import os
import shutil
import socket
import time
import urllib.error
import urllib.request
import zipfile

# ---------------- 固定上游版本 ----------------
# 刻意写死 tag + asset 名 + 字节数 + SHA256：DualSenseClient/VIIPER 已归档只读，不会再发新版，
# 固定直链既不依赖 GitHub API，也不会因为上游"最新版"变化而悄悄换掉我们在用的二进制。
# 校验次序：先比字节数（便宜），再算 sha256（zip 整体 → 解出的 exe 再单独校验一次）。
VIIPER_REPO = "DualSenseClient/VIIPER"
VIIPER_TAG = "v1.0.1"
VIIPER_ASSET = "viiper-windows-amd64.zip"
VIIPER_SHA256 = "18152fba65225a99c6932ae4afcf38889a6b4bd7e753d96b13c7f503e494d0be"
VIIPER_EXE_SHA256 = "dc02fdc07747b09b6b1d36943939ceb51883abc5ff6ff66adfa69d7f7a0a9aab"
VIIPER_EXE_SIZE = 11643392
VIIPER_ZIP_SIZE = 4956699          # 下载包的字节数，先比大小再算哈希（失败得快）
VIIPER_INNER = "viiper.exe"          # zip 内的可执行文件名
VIIPER_LICENSES = "licenses.txt"     # 必须一起放进 bin/（GPL 要求随附许可证）

USBIP_REPO = "vadimgrn/usbip-win2"
USBIP_TAG = "v.0.9.8.1"
USBIP_ASSET = "USBip-0.9.8.1-x64.exe"
USBIP_SHA256 = "38cad6d4432b52d5bb9409d9ad03b72fdffc4ada4cd3a48fbeca1a2752a8518a"
USBIP_SIZE = 26083632

CHUNK = 1024 * 256
RETRIES = 3                 # 断线重试次数（含第一次）
RETRY_DELAY = 1.0           # 重试间隔（秒），失败一次等一会儿再续


# ---------------- URL ----------------
def asset_url(repo, tag, asset):
    return "https://github.com/%s/releases/download/%s/%s" % (repo, tag, asset)


def page_url(repo, tag):
    return "https://github.com/%s/releases/tag/%s" % (repo, tag)


def viiper_url():
    return asset_url(VIIPER_REPO, VIIPER_TAG, VIIPER_ASSET)


def viiper_page():
    return page_url(VIIPER_REPO, VIIPER_TAG)


def usbip_url():
    return asset_url(USBIP_REPO, USBIP_TAG, USBIP_ASSET)


def usbip_page():
    return page_url(USBIP_REPO, USBIP_TAG)


# ---------------- 错误码 ----------------
class Err:
    """带参数的"待翻译"错误：界面显示时按当前语言取 err.* 的文案。

    上游/服务层的说明以前是写死中文，英语界面会中英混排；现在一律返回这种对象，
    str() 时才翻译，所以同一份代码在中英文界面都对。
    """

    def __init__(self, code, **kw):
        self.code = code
        self.kw = kw

    def __str__(self):
        key = "err." + self.code
        try:
            import i18n
            s = i18n.tr(key, **self.kw)
            if s == key:        # 表里没有这条：别把内部键名露给用户
                return i18n.tr("err.unknown", code=self.code)
            return s
        except Exception:
            return "err.%s" % self.code

    __repr__ = __str__


def text(x):
    """Err / 普通字符串统一成给人看的一句话（未知对象原样返回）。"""
    return str(x) if isinstance(x, Err) else x


# ---------------- 哈希 ----------------
def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(CHUNK), b""):
            h.update(block)
    return h.hexdigest()


def verify_file(path, expect_sha256, expect_size=None):
    """返回 (是否通过, 实际哈希 或 Err)。大小/内容对不上都不通过。"""
    try:
        if expect_size:
            got_size = os.path.getsize(path)
            if got_size != expect_size:
                return False, Err("size", got=got_size, want=expect_size)
        actual = sha256_file(path)
    except Exception as e:
        return False, Err("read", err=e)
    return actual.lower() == str(expect_sha256).lower(), actual


# ---------------- 下载 ----------------
def open_url(url, timeout=15, offset=0):
    """走系统代理的 urllib 请求（Windows 会读注册表里的代理设置）。

    offset > 0 时带 Range 头，做断点续传。
    """
    headers = {
        "User-Agent": "KM2DS/1.1",
        "Accept": "application/vnd.github+json",
    }
    if offset:
        headers["Range"] = "bytes=%d-" % int(offset)
    req = urllib.request.Request(url, headers=headers)
    return urllib.request.urlopen(req, timeout=timeout)


def _download_once(url, part_path, on_chunk, should_stop, timeout):
    """一次尝试（能续传就续传）。成功返回 (已下总字节, 总大小)；失败抛异常。"""
    have = os.path.getsize(part_path) if os.path.exists(part_path) else 0
    if have:
        try:
            resp = open_url(url, timeout=timeout, offset=have)
        except urllib.error.HTTPError as e:
            # .part 已经不小于服务器上的文件时，Range: bytes=N- 会得到 416。
            # 只重来一次：丢掉 .part 从 0 下，免得每次都卡在同一个半截文件上。
            if getattr(e, "code", None) != 416:
                raise
            try:
                os.remove(part_path)
            except OSError:
                pass
            have = 0
            resp = open_url(url, timeout=timeout, offset=0)
    else:
        resp = open_url(url, timeout=timeout, offset=0)
    try:
        status = getattr(resp, "status", 200) or 200
        if have and status != 206:
            # 服务器没给 206（不支持 Range）：从头下，丢掉半截文件
            have = 0
        remaining = int(resp.headers.get("Content-Length") or 0)
        total = have + remaining if remaining else 0
        mode = "ab" if have else "wb"
        done = have
        with open(part_path, mode) as out:
            if on_chunk:
                on_chunk(done, total)
            while True:
                if should_stop and should_stop():
                    raise _Cancelled()
                block = resp.read(CHUNK)
                if not block:
                    break
                out.write(block)
                done += len(block)
                if on_chunk:
                    on_chunk(done, total)
        return done, total
    finally:
        try:
            resp.close()
        except Exception:
            pass


def _classify(e):
    txt = str(e)
    if isinstance(e, (TimeoutError, socket.timeout)) or "timed out" in txt.lower():
        return "timeout"
    # 证书链校验失败（常见于自带 OpenSSL 证书库的发行版）：不绕过校验，交给"下载页/本地安装"
    if "CERTIFICATE_VERIFY_FAILED" in txt or "certificate verify failed" in txt:
        return "ssl"
    return "%s: %s" % (type(e).__name__, e)


def download(url, part_path, on_chunk=None, should_stop=None, timeout=20,
             retries=None, retry_delay=None, expected_size=None, expected_sha256=None):
    """下载到 `.part`，最多重试 retries 次；每次重试都从已下到的位置续传。

    expected_size / expected_sha256 给了就用来判"`.part` 已经是完整文件"：
    这时不必再发请求（带 Range 只会拿到 416），直接按哈希校验，过了就返回成功
    （改名由调用方做），没过就删掉重下。

    进度回调 on_chunk(done, total)；should_stop() 为真时立即中止（不重试）。
    成功返回 (True, 总字节)；失败返回 (False, 原因码/说明)。失败时 `.part` 保留，
    下次续传还能接上；真正落盘改名由调用方在校验通过后做。
    """
    retries = RETRIES if retries is None else max(1, int(retries))
    retry_delay = RETRY_DELAY if retry_delay is None else max(0.0, float(retry_delay))
    try:
        os.makedirs(os.path.dirname(os.path.abspath(part_path)), exist_ok=True)
    except Exception as e:
        return False, _classify(e)

    if expected_size and os.path.exists(part_path):
        try:
            have = os.path.getsize(part_path)
        except OSError:
            have = 0
        if have >= int(expected_size):
            if expected_sha256:
                good, _actual = verify_file(part_path, expected_sha256, expected_size)
                if good:
                    # 上一次已经下完了，只是没走到改名那一步
                    if on_chunk:
                        try:
                            on_chunk(have, have)
                        except Exception:
                            pass
                    return True, have
            # 大小够但内容不对（或被改过）：留着只会继续撞 416，删掉重下
            try:
                os.remove(part_path)
            except OSError:
                pass

    last = "unknown"
    for attempt in range(1, retries + 1):
        try:
            done, _total = _download_once(url, part_path, on_chunk, should_stop, timeout)
            return True, done
        except _Cancelled:
            return False, "cancelled"
        except Exception as e:
            last = _classify(e)
            if attempt >= retries:
                break
            if retry_delay and not (should_stop and should_stop()):
                time.sleep(retry_delay)
    return False, last


class _Cancelled(Exception):
    pass


# ---------------- 安装 ----------------
def _write_bytes(path, data):
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def install_from_zip(zip_path, bin_dir):
    """校验 zip 哈希 → 取出 viiper.exe 与 licenses.txt → 校验 exe 哈希 → 落盘。

    返回 (ok, 说明)。任一步失败都不留下半成品。
    """
    ok, actual = verify_file(zip_path, VIIPER_SHA256, VIIPER_ZIP_SIZE)
    if not ok:
        if isinstance(actual, Err):
            return False, actual
        return False, Err("hash", want=VIIPER_SHA256[:12], got=str(actual)[:12])
    try:
        with zipfile.ZipFile(zip_path) as z:
            names = {n.lower(): n for n in z.namelist()}
            exe_name = names.get(VIIPER_INNER)
            lic_name = names.get(VIIPER_LICENSES)
            if not exe_name:
                return False, Err("inner", name=VIIPER_INNER)
            exe_data = z.read(exe_name)
    except Exception as e:
        return False, Err("zip", err=e)

    got = hashlib.sha256(exe_data).hexdigest()
    if got.lower() != VIIPER_EXE_SHA256:
        return False, Err("exe_hash", name=VIIPER_INNER,
                          want=VIIPER_EXE_SHA256[:12], got=got[:12])

    try:
        os.makedirs(bin_dir, exist_ok=True)
        _write_bytes(os.path.join(bin_dir, VIIPER_INNER), exe_data)
        if lic_name:
            with zipfile.ZipFile(zip_path) as z:
                _write_bytes(os.path.join(bin_dir, VIIPER_LICENSES), z.read(lic_name))
    except Exception as e:
        return False, Err("write", err=e)
    return True, Err("ok.zip", name=VIIPER_INNER)


def install_from_exe(exe_path, bin_dir):
    """从本地挑的 exe 安装（同样按官方 exe 哈希校验）。"""
    ok, actual = verify_file(exe_path, VIIPER_EXE_SHA256, VIIPER_EXE_SIZE)
    if not ok:
        if isinstance(actual, Err):
            return False, actual
        return False, Err("hash", want=VIIPER_EXE_SHA256[:12], got=str(actual)[:12])
    try:
        os.makedirs(bin_dir, exist_ok=True)
        shutil.copyfile(exe_path, os.path.join(bin_dir, VIIPER_INNER))
    except Exception as e:
        return False, Err("copy", err=e)
    return True, Err("ok.exe", name=VIIPER_INNER)


def install_usbip(local_exe, dest_dir=None):
    """usbip-win2 是自带安装器的 exe：校验通过后落到临时目录，由调用方静默安装。"""
    ok, actual = verify_file(local_exe, USBIP_SHA256, USBIP_SIZE)
    if not ok:
        if isinstance(actual, Err):
            return False, actual
        return False, Err("driver_hash", want=USBIP_SHA256[:12], got=str(actual)[:12])
    return True, local_exe


def viiper_present(bin_dir):
    """bin 里有没有可用的 viiper.exe（先看大小，再算哈希；哈希不对就当没有）。"""
    exe = os.path.join(bin_dir, VIIPER_INNER)
    try:
        if os.path.getsize(exe) != VIIPER_EXE_SIZE:
            return False, Err("present.size")
        ok, _ = verify_file(exe, VIIPER_EXE_SHA256, VIIPER_EXE_SIZE)
        return (True, "") if ok else (False, Err("present.hash"))
    except FileNotFoundError:
        return False, Err("present.missing")
    except Exception as e:
        return False, Err("present.read", err=e)


def copy_stream(src_bytes, dest):
    """把内存里的字节写到目标（测试与本地安装复用）。"""
    buf = io.BytesIO(src_bytes)
    with open(dest, "wb") as f:
        shutil.copyfileobj(buf, f)

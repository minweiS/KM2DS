# -*- coding: utf-8 -*-
"""下载重试与断点续传（用假的响应对象，不联网）。"""
import hashlib
import io
import os
import urllib.error

import pytest

import upstream


class FakeResp:
    def __init__(self, body, status=200, length=None):
        self._b = io.BytesIO(body)
        self.status = status
        self.headers = {"Content-Length": str(len(body) if length is None else length)}
        self.closed = False

    def read(self, n=-1):
        return self._b.read(n)

    def close(self):
        self.closed = True


def test_retries_then_succeeds(monkeypatch, tmp_path, capsys):
    part = tmp_path / "x.part"
    calls = {"n": 0, "offsets": []}

    def fake_open(url, timeout=15, offset=0):
        calls["n"] += 1
        calls["offsets"].append(offset)
        if calls["n"] < 3:
            raise TimeoutError("timed out")
        return FakeResp(b"y" * 500)

    monkeypatch.setattr(upstream, "open_url", fake_open)
    ok, total = upstream.download("http://x/y", str(part), retry_delay=0)
    assert ok and total == 500
    assert calls["n"] == 3
    assert part.read_bytes() == b"y" * 500


def test_gives_up_after_retries(monkeypatch, tmp_path):
    calls = {"n": 0}

    def fake_open(url, timeout=15, offset=0):
        calls["n"] += 1
        raise TimeoutError("timed out")

    monkeypatch.setattr(upstream, "open_url", fake_open)
    ok, info = upstream.download("http://x/y", str(tmp_path / "x.part"), retry_delay=0)
    assert not ok and info == "timeout"
    assert calls["n"] == upstream.RETRIES


def test_resume_uses_range_and_appends(monkeypatch, tmp_path):
    part = tmp_path / "x.part"
    part.write_bytes(b"a" * 100)
    seen = {}

    def fake_open(url, timeout=15, offset=0):
        seen["offset"] = offset
        return FakeResp(b"b" * 200, status=206)

    monkeypatch.setattr(upstream, "open_url", fake_open)
    ok, total = upstream.download("http://x/y", str(part), retry_delay=0)
    assert ok and total == 300
    assert seen["offset"] == 100
    assert part.read_bytes() == b"a" * 100 + b"b" * 200


def test_server_ignoring_range_restarts_from_zero(monkeypatch, tmp_path):
    part = tmp_path / "x.part"
    part.write_bytes(b"old" * 50)
    seen = {}

    def fake_open(url, timeout=15, offset=0):
        seen["offset"] = offset
        return FakeResp(b"c" * 300, status=200)

    monkeypatch.setattr(upstream, "open_url", fake_open)
    ok, total = upstream.download("http://x/y", str(part), retry_delay=0)
    assert ok and total == 300
    assert part.read_bytes() == b"c" * 300      # 半截文件被丢掉重下


def test_cancel_stops_immediately_without_retry(monkeypatch, tmp_path):
    calls = {"n": 0}

    def fake_open(url, timeout=15, offset=0):
        calls["n"] += 1
        return FakeResp(b"z" * 1000)

    monkeypatch.setattr(upstream, "open_url", fake_open)
    ok, info = upstream.download("http://x/y", str(tmp_path / "x.part"),
                                should_stop=lambda: True, retry_delay=0)
    assert not ok and info == "cancelled"
    assert calls["n"] == 1


def test_progress_reports_total_across_attempts(monkeypatch, tmp_path):
    part = tmp_path / "x.part"
    part.write_bytes(b"a" * 100)
    events = []

    def fake_open(url, timeout=15, offset=0):
        return FakeResp(b"b" * 400, status=206)

    monkeypatch.setattr(upstream, "open_url", fake_open)
    ok, total = upstream.download("http://x/y", str(part),
                                  on_chunk=lambda d, t: events.append((d, t)),
                                  retry_delay=0)
    assert ok and total == 500
    assert events[0] == (100, 500) and events[-1][0] == 500


def _sha(data):
    return hashlib.sha256(data).hexdigest()


class _NoNetwork:
    """任何请求都算失败——用来证明"完整 .part"根本没联网。"""

    def __call__(self, url, timeout=15, offset=0):
        raise AssertionError("完整 .part 不该再发下载请求（offset=%d）" % offset)


def test_complete_part_with_good_hash_skips_network(monkeypatch, tmp_path):
    body = b"full-body" * 40
    part = tmp_path / "x.part"
    part.write_bytes(body)
    monkeypatch.setattr(upstream, "open_url", _NoNetwork())
    events = []
    ok, total = upstream.download("http://x/y", str(part),
                                  on_chunk=lambda d, t: events.append((d, t)),
                                  retry_delay=0,
                                  expected_size=len(body), expected_sha256=_sha(body))
    assert ok and total == len(body)
    assert part.read_bytes() == body
    assert events == [(len(body), len(body))]


def test_complete_part_with_bad_hash_is_dropped_and_redownloaded(monkeypatch, tmp_path):
    body = b"good" * 100
    part = tmp_path / "x.part"
    part.write_bytes(b"evil" * 100)          # 大小一样，内容不对
    calls = {"n": 0, "offsets": []}

    def fake_open(url, timeout=15, offset=0):
        calls["n"] += 1
        calls["offsets"].append(offset)
        return FakeResp(body)

    monkeypatch.setattr(upstream, "open_url", fake_open)
    ok, total = upstream.download("http://x/y", str(part), retry_delay=0,
                                  expected_size=len(body), expected_sha256=_sha(body))
    assert ok and total == len(body)
    assert calls["offsets"] == [0]           # 没有拿旧文件去撞 Range
    assert part.read_bytes() == body


def test_half_part_still_resumes(monkeypatch, tmp_path):
    full = b"a" * 100 + b"b" * 300
    part = tmp_path / "x.part"
    part.write_bytes(full[:100])
    seen = {}

    def fake_open(url, timeout=15, offset=0):
        seen["offset"] = offset
        return FakeResp(full[100:], status=206)

    monkeypatch.setattr(upstream, "open_url", fake_open)
    ok, total = upstream.download("http://x/y", str(part), retry_delay=0,
                                  expected_size=len(full), expected_sha256=_sha(full))
    assert ok and total == len(full)
    assert seen["offset"] == 100
    assert part.read_bytes() == full


def test_416_drops_part_and_restarts_once(monkeypatch, tmp_path):
    body = b"c" * 300
    part = tmp_path / "x.part"
    part.write_bytes(b"too-long-prefix")
    seen = []

    def fake_open(url, timeout=15, offset=0):
        seen.append(offset)
        if offset:
            raise urllib.error.HTTPError(url, 416, "Range Not Satisfiable", {}, None)
        return FakeResp(body)

    monkeypatch.setattr(upstream, "open_url", fake_open)
    ok, total = upstream.download("http://x/y", str(part), retry_delay=0)
    assert ok and total == len(body)
    assert seen == [len(b"too-long-prefix"), 0]      # 撞一次 416，然后从头来
    assert part.read_bytes() == body


def test_416_from_zero_is_not_retried_forever(monkeypatch, tmp_path):
    part = tmp_path / "x.part"
    part.write_bytes(b"x" * 10)
    seen = []

    def fake_open(url, timeout=15, offset=0):
        seen.append(offset)
        raise urllib.error.HTTPError(url, 416, "Range Not Satisfiable", {}, None)

    monkeypatch.setattr(upstream, "open_url", fake_open)
    ok, info = upstream.download("http://x/y", str(part), retry_delay=0,
                                 retries=2)
    assert not ok
    # 第 1 次尝试：原 offset → 416 → 删掉 .part 从 0 再来 → 又 416；
    # 第 2 次尝试 .part 已经没了，只剩一次 0 的请求。总共 3 次，不会死循环。
    assert seen == [10, 0, 0], seen

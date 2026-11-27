# -*- coding: utf-8 -*-
"""data_root() 不能在每次调用时都写探测文件（GUI 1.5 秒刷新一次）。"""

import os

import paths


def test_probe_runs_once_per_process(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "program_dir", lambda: str(tmp_path))
    monkeypatch.setattr(paths, "reset_cache", paths.reset_cache)
    paths.reset_cache()

    probes = []

    def fake_writable(folder):
        probes.append(folder)
        # 真写一次，确认不残留
        p = os.path.join(folder, ".write-test-probe")
        with open(p, "w", encoding="utf-8") as f:
            f.write("ok")
        os.remove(p)
        return True

    monkeypatch.setattr(paths, "_writable", fake_writable)
    for _ in range(20):
        assert paths.data_root() == str(tmp_path)
    assert len(probes) == 1, "20 次刷新只该探测一次，实际 %d 次" % len(probes)
    assert not [n for n in os.listdir(str(tmp_path)) if n.startswith(".write-test")]


def test_fallback_is_cached_too(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "program_dir", lambda: os.path.join(str(tmp_path), "ro"))
    monkeypatch.setattr(paths, "local_appdata", lambda: os.path.join(str(tmp_path), "la"))
    monkeypatch.setattr(paths, "_writable", lambda folder: False)
    paths.reset_cache()
    first = paths.data_root()
    second = paths.data_root()
    assert first == second == os.path.join(str(tmp_path), "la")
    assert os.path.isdir(first)


def test_cache_can_be_reset(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "program_dir", lambda: str(tmp_path))
    monkeypatch.setattr(paths, "_writable", lambda folder: False)
    monkeypatch.setattr(paths, "local_appdata", lambda: os.path.join(str(tmp_path), "la"))
    paths.reset_cache()
    assert paths.data_root() == os.path.join(str(tmp_path), "la")
    monkeypatch.setattr(paths, "_writable", lambda folder: True)
    paths.reset_cache()
    assert paths.data_root() == str(tmp_path)

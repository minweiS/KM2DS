# -*- coding: utf-8 -*-
"""km2ds.log 滚动：超过 1MB 切 .1，最多留 3 份。"""

import os

from km2ds_core import win32 as W


def _touch(path, size):
    with open(path, "wb") as f:
        f.write(b"x" * size)


def test_no_rotate_below_limit(tmp_path):
    p = str(tmp_path / "km2ds.log")
    _touch(p, 100)
    assert W._rotate_log(p, max_bytes=1024, keep=3) is False
    assert os.path.getsize(p) == 100


def test_rotate_moves_to_dot1(tmp_path):
    p = str(tmp_path / "km2ds.log")
    _touch(p, 2000)
    assert W._rotate_log(p, max_bytes=1024, keep=3) is True
    assert not os.path.exists(p)                  # 新文件由调用方重新创建
    assert os.path.getsize(p + ".1") == 2000


def test_rotate_keeps_only_three(tmp_path):
    p = str(tmp_path / "km2ds.log")
    for i in (1, 2, 3):
        _touch(p + ".%d" % i, 10 * i)
    _touch(p, 5000)
    assert W._rotate_log(p, max_bytes=1024, keep=3) is True
    assert os.path.getsize(p + ".1") == 5000
    assert os.path.getsize(p + ".2") == 10          # 原 .1
    assert os.path.getsize(p + ".3") == 20          # 原 .2
    assert not os.path.exists(p + ".4")             # 原 .3 被丢弃


def test_rotate_ignores_missing_file(tmp_path):
    assert W._rotate_log(str(tmp_path / "nope.log"), max_bytes=1, keep=3) is False

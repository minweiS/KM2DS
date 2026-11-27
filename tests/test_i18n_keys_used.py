# -*- coding: utf-8 -*-
"""代码里出现的每个 tr key 都必须真的在表里（防止拼错 key 后在界面上露出 key 本身）。"""
import io
import os
import re

import i18n

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app")
PAT = re.compile(r'tr\(\s*"([A-Za-z0-9_.]+)"')


def _sources():
    for root, _dirs, files in os.walk(APP):
        for f in files:
            if f.endswith(".py"):
                yield os.path.join(root, f)


def test_all_static_keys_exist():
    missing = []
    for path in _sources():
        txt = io.open(path, encoding="utf-8").read()
        for m in PAT.finditer(txt):
            key = m.group(1)
            if key.endswith(".") or key in ("", "k"):
                continue          # 动态拼接的前缀，如 "chk.item." + key
            if key not in i18n.ZH:
                line = txt[:m.start()].count("\n") + 1
                missing.append("%s:%d %s" % (os.path.basename(path), line, key))
    assert not missing, missing


def test_every_key_is_used_somewhere():
    """反向：表里不该长期留着没人用的死键（hud_key./key. 由动态拼接取名）。"""
    used = set()
    for path in _sources():
        txt = io.open(path, encoding="utf-8").read()
        used |= set(re.findall(r'"([A-Za-z0-9_]+\.[A-Za-z0-9_.]+)"', txt))
    orphan = []
    for key in i18n.ZH:
        if key.startswith(("hud_key.", "key.", "cfg._")):
            continue
        if key not in used:
            orphan.append(key)
    assert not orphan, orphan

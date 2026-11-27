# -*- coding: utf-8 -*-
"""i18n 表自身的完整性：漏键、空串、英文表混进中文，都算 bug。"""
import re

import pytest

import i18n

CJK = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\u3000-\u303f\uff01-\uff60]")


def test_both_tables_have_the_same_keys():
    zh, en = set(i18n.ZH), set(i18n.EN)
    assert zh == en, "只在一张表里的键：%s" % sorted(zh ^ en)


def test_every_string_is_non_empty():
    for name, tbl in (("zh", i18n.ZH), ("en", i18n.EN)):
        for k, v in tbl.items():
            assert isinstance(v, str) and v.strip(), "%s/%s 是空的" % (name, k)


def test_english_table_has_no_chinese():
    # 「中文」是语言切换按钮自己的名字，两种界面下都要显示中文，唯一豁免
    for k, v in i18n.EN.items():
        if k == "lang.to_zh":
            continue
        assert not CJK.search(v), "英文表里还有中文：%s = %r" % (k, v)


def test_placeholders_match_between_languages():
    """两张表的占位符必须一致，否则 % 格式化一半成功一半炸。"""
    for k in i18n.ZH:
        zh, en = i18n.ZH[k], i18n.EN[k]
        assert set(re.findall(r"%\((\w+)\)", zh)) == set(re.findall(r"%\((\w+)\)", en)), k


def test_tr_uses_current_language_and_formats():
    old = i18n.get_lang()
    try:
        i18n.set_lang("zh")
        assert i18n.tr("nav.overview") == "概览"
        i18n.set_lang("en")
        assert i18n.tr("nav.overview") == "Overview"
        assert i18n.tr("dlg.unsaved.keys", n=3).startswith("3 binding")
    finally:
        i18n.set_lang(old)


def test_unknown_key_falls_back_to_itself():
    assert i18n.tr("no.such.key") == "no.such.key"


def test_font_family_follows_language():
    old = i18n.get_lang()
    try:
        i18n.set_lang("zh")
        assert i18n.font_family() == "Microsoft YaHei UI"
        i18n.set_lang("en")
        assert i18n.font_family() == "Segoe UI"
    finally:
        i18n.set_lang(old)


def test_key_label_uses_short_names_and_falls_back():
    old = i18n.get_lang()
    try:
        i18n.set_lang("zh")
        assert i18n.key_label("Backspace") == "退格"
        assert i18n.key_label("Space") == "空格"
        assert i18n.key_label("MouseLeft") == "鼠标左"
        assert i18n.key_label("W") == "W"          # 字母原样
        assert i18n.key_label("Num7") == "7"
        assert i18n.key_label("F5") == "F5"
        assert i18n.key_label("") == "—"
        assert i18n.key_label("VK_0x99") == "VK_0x99"   # 表里没有就原样，不吞信息
        i18n.set_lang("en")
        assert i18n.key_label("Space") == "Space"
        assert i18n.key_label("MouseLeft") == "Mouse L"
        # 图层用更短的名字
        assert i18n.hud_key_label("MouseLeft") == "LMB"
    finally:
        i18n.set_lang(old)


def test_face_slot_device_labels():
    old = i18n.get_lang()
    try:
        i18n.set_lang("zh")
        assert i18n.face_label("cross") == "✕ 叉"
        assert i18n.slot_label("left_up") == "左摇杆 上"
        assert i18n.device_label("dualsense") == "PS5 手柄（DualSense）"
        i18n.set_lang("en")
        assert i18n.face_label("cross") == "✕ Cross"
        assert i18n.slot_label("up") == "D-pad up"
        assert i18n.device_label("dualsenseedge") == "PS5 Edge (DualSense Edge)"
        assert i18n.device_label("unknown") == "unknown"
    finally:
        i18n.set_lang(old)


def test_config_note_follows_language():
    old = i18n.get_lang()
    try:
        i18n.set_lang("zh")
        assert "km2ds" in i18n.config_note()
        i18n.set_lang("en")
        assert "km2ds" in i18n.config_note()
        assert config_note_is_english()
    finally:
        i18n.set_lang(old)


def config_note_is_english():
    return not CJK.search(i18n.config_note())


def test_normalize_and_lang_from_config(tmp_path):
    assert i18n.normalize("ZH") == "zh"
    assert i18n.normalize("en") == "en"
    assert i18n.normalize("fr") == ""
    p = tmp_path / "config.json"
    p.write_text('{"lang": "en"}', encoding="utf-8")
    assert i18n.lang_from_config(str(p)) == "en"
    assert i18n.lang_from_config(str(tmp_path / "missing.json")) == ""


def test_schema_labels_all_have_translations():
    """schema 里每个 label_key 都必须在 zh/en 两张表里有字，否则界面会出现裸 key。"""
    from km2ds_core import schema as SC

    for key, e in SC.SCHEMA.items():
        lk = e.get("label_key")
        assert lk, key
        assert lk in i18n.ZH, lk
        assert lk in i18n.EN, lk

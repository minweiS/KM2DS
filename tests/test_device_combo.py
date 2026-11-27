# -*- coding: utf-8 -*-
"""英文界面下手柄型号不能被下拉框截断。"""

import os

import pytest

pytest.importorskip("PyQt5")

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication, QComboBox  # noqa: E402,F401

import gui  # noqa: E402
import i18n  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _page(app):
    page = gui.SettingsPage(None)
    return page


def test_device_combo_wide_enough_for_english(app):
    old = i18n.get_lang()
    i18n.set_lang("en")
    try:
        page = _page(app)
        cmb = page.cmb_device
        longest = max(cmb.itemText(i) for i in range(cmb.count()))
        # 老代码在 _pair 里给第一列硬压 220px，26 个字符的英文标签会被截成
        # "PS5 controller (DualSe"；现在按内容放宽
        assert cmb.maximumWidth() > 220, cmb.maximumWidth()
        assert cmb.maximumWidth() >= 340
        assert cmb.minimumContentsLength() >= len(longest), (
            cmb.minimumContentsLength(), len(longest))
        assert cmb.sizeAdjustPolicy() == QComboBox.AdjustToContents
    finally:
        i18n.set_lang(old)


def test_device_labels_short_enough(app):
    old = i18n.get_lang()
    i18n.set_lang("en")
    try:
        for dev in ("dualsense", "dualsenseedge"):
            label = i18n.device_label(dev)
            assert len(label) <= 26, label       # 220px 时代被截断的 "PS5 Edge controller (...)"
            assert "DualSense" in label
    finally:
        i18n.set_lang(old)


def test_device_combo_still_shows_configured_value(app):
    page = _page(app)
    assert page.cmb_device.count() >= 2
    data = [page.cmb_device.itemData(i) for i in range(page.cmb_device.count())]
    assert "dualsense" in data

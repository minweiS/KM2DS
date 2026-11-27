# -*- coding: utf-8 -*-
"""检查项不通过的原因要直接显示在界面上，不能只藏在悬停提示里。"""

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PyQt5")

from PyQt5.QtWidgets import QApplication, QLabel, QWidget  # noqa: E402

import envcheck  # noqa: E402
import envui  # noqa: E402
import upstream  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _build():
    host = QWidget()
    chk = envui.Checklist({}, host)
    chk.show()
    return host, chk


def test_reason_shown_inline_when_failed(app):
    host, chk = _build()
    chk.set_results([
        {"id": "admin", "ok": True, "detail": ""},
        {"id": "driver", "ok": False, "detail": upstream.Err("drv.missing")},
        {"id": "viiper", "ok": True, "detail": ""},
        {"id": "service", "ok": False, "detail": upstream.Err("svc.noresp")},
    ])
    for key in ("driver", "service"):
        detail = chk._rows[key][4]
        assert isinstance(detail, QLabel)
        assert detail.isVisibleTo(chk)
        assert detail.text(), key
        # 原因同时仍在悬停提示里（老习惯不丢）
        assert chk._rows[key][1].toolTip() == detail.text()
    for key in ("admin", "viiper"):
        assert chk._rows[key][4].isVisibleTo(chk) is False
        assert chk._rows[key][4].text() == ""


def test_reason_cleared_after_fixed(app):
    host, chk = _build()
    chk.set_results([{"id": k, "ok": False, "detail": upstream.Err("drv.missing")}
                     for k in envcheck.ITEMS])
    chk.set_results([{"id": k, "ok": True, "detail": ""} for k in envcheck.ITEMS])
    for key in envcheck.ITEMS:
        assert chk._rows[key][4].text() == ""
        assert chk._rows[key][4].isVisibleTo(chk) is False


def test_english_reason_has_no_chinese(app):
    import i18n
    i18n.set_lang("en")
    try:
        host, chk = _build()
        chk.set_results([{"id": k, "ok": False, "detail": upstream.Err("present.missing")}
                         for k in envcheck.ITEMS])
        for key in envcheck.ITEMS:
            txt = chk._rows[key][4].text()
            assert txt and not any("\u4e00" <= c <= "\u9fff" for c in txt)
    finally:
        i18n.set_lang("zh")


def test_pass_with_note_is_shown_too(app):
    """ok=True 但有真实说明（同名服务指向别的目录）也要写在行下，颜色区分通过。"""
    host, chk = _build()
    chk.set_results([
        {"id": "admin", "ok": True, "detail": ""},
        {"id": "driver", "ok": True, "detail": ""},
        {"id": "viiper", "ok": True, "detail": ""},
        {"id": "service", "ok": True, "detail": "同名任务指向 D:\\old"},
    ])
    detail = chk._rows["service"][4]
    assert detail.isVisibleTo(chk)
    assert "D:" in detail.text() and "同名" in detail.text()
    assert "color:%s" % envui.COL_OK in detail.styleSheet()
    import i18n
    if "chk.item.driver.tip" in i18n.ZH:          # 通用提示仍留在悬停里
        assert chk._rows["driver"][1].toolTip()
    for key in ("admin", "driver", "viiper"):
        assert chk._rows[key][4].isVisibleTo(chk) is False
        assert chk._rows[key][4].text() == ""


def test_fail_note_uses_fail_colour(app):
    host, chk = _build()
    chk.set_results([{"id": k, "ok": (k != "driver"),
                      "detail": ("驱动没装" if k == "driver" else "")}
                     for k in envcheck.ITEMS])
    detail = chk._rows["driver"][4]
    assert "color:%s" % envui.COL_BAD in detail.styleSheet()

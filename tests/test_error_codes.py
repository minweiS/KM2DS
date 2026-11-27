# -*- coding: utf-8 -*-
"""上游/检查层只返回错误码，文案在 i18n —— 英文界面里不能再冒出写死的中文。

覆盖：
1. Err 的文案在两种语言下都不串（en 里没有汉字，zh 里有）；
2. envcheck 的三个探测函数失败时返回 Err（而不是中文串）；
3. 没有探测函数时 evaluate 返回 Err。
"""

import json
import re

import pytest

import envcheck
import i18n
import upstream


CJK = re.compile(r"[\u4e00-\u9fff]")


def _text(code, lang, **kw):
    i18n.set_lang(lang)
    try:
        return str(upstream.Err(code, **kw))
    finally:
        i18n.set_lang("zh")


@pytest.mark.parametrize("code,kw", [
    ("present.missing", {}),
    ("present.size", {}),
    ("present.hash", {}),
    ("size", {"got": 2, "want": 4956699}),
    ("hash", {"got": "0" * 8, "want": "1" * 8}),
    ("inner", {"name": "viiper.exe"}),
    ("exe_hash", {"name": "viiper.exe", "got": "0" * 8, "want": "1" * 8}),
    ("write", {"err": "WinError 32"}),
    ("driver_hash", {"got": "0" * 8, "want": "1" * 8}),
    ("drv.query", {}),
    ("drv.missing", {}),
    ("svc.noresp", {}),
    ("noprobe", {}),
])
def test_error_text_follows_language(code, kw):
    en = _text(code, "en", **kw)
    assert not CJK.search(en), en
    zh = _text(code, "zh", **kw)
    assert CJK.search(zh), zh
    assert en != zh


def test_unknown_code_does_not_crash():
    i18n.set_lang("en")
    try:
        msg = str(upstream.Err("nope.nothing", extra=1))
        assert "nope.nothing" in msg
    finally:
        i18n.set_lang("zh")


def test_probe_driver_returns_codes(monkeypatch):
    monkeypatch.setattr(envcheck, "_run", lambda cmd, **kw: (1, "access denied"))
    ok, why = envcheck.probe_driver()
    assert ok is False and why.code == "drv.query"

    monkeypatch.setattr(envcheck, "_run", lambda cmd, **kw: (0, "some other driver"))
    ok, why = envcheck.probe_driver()
    assert ok is False and why.code == "drv.missing"


def test_probe_service_returns_code(monkeypatch):
    def boom(addr, timeout=0.8):
        raise OSError("refused")

    monkeypatch.setattr(envcheck.socket, "create_connection", boom)
    ok, why = envcheck.probe_service()
    assert ok is False and why.code == "svc.noresp"


def test_evaluate_missing_probe_returns_code():
    out = envcheck.evaluate({"admin": envcheck.probe_admin})
    admin = [r for r in out if r["id"] == "admin"][0]
    for key in ("driver", "viiper", "service"):
        row = [r for r in out if r["id"] == key][0]
        assert row["ok"] is False
        assert row["detail"].code == "noprobe"


def test_elevator_applies_language_from_params(tmp_path, monkeypatch):
    """提权子进程必须按界面语言输出：先读 params 再 set_lang。

    原来的顺序是 set_lang(params...) 在 json.load 之前 → NameError 被 except 吞掉，
    界面切英文后子进程仍然输出中文。
    """
    import elevator
    import service

    seen = {}

    def fake_repair(install_dir, log_file=None, driver_exe=None):
        seen["lang"] = i18n.get_lang()
        return {"ok": True,
                "steps": [{"name": "x", "ok": True, "detail": i18n.tr("svc.repair.done")}],
                "need_reboot": False, "pending": []}

    monkeypatch.setattr(service, "repair", fake_repair)
    params = tmp_path / "params.json"
    result = tmp_path / "result.json"
    params.write_text(json.dumps({"lang": "en", "install_dir": str(tmp_path)}),
                      encoding="utf-8")

    old = i18n.get_lang()
    try:
        rc = elevator.main(["--repair", "--params", str(params), "--result", str(result)])
        data = json.loads(result.read_text(encoding="utf-8"))
        assert rc == 0
        assert seen["lang"] == "en"
        detail = data["steps"][0]["detail"]
        assert "Done" in detail and not CJK.search(detail), detail
    finally:
        i18n.set_lang(old)


def test_elevator_bad_params_still_writes_result(tmp_path):
    import elevator

    params = tmp_path / "params.json"
    result = tmp_path / "result.json"
    params.write_text("{not json", encoding="utf-8")
    rc = elevator.main(["--repair", "--params", str(params), "--result", str(result)])
    data = json.loads(result.read_text(encoding="utf-8"))
    assert rc == 1
    assert data["steps"][0]["name"] == "params"


def test_unknown_code_gets_friendly_fallback():
    """表里没有的 err.* 不能原样显示内部键名。"""
    for lang in ("zh", "en"):
        i18n.set_lang(lang)
        try:
            msg = str(upstream.Err("nope.nothing", x=1))
            assert "nope.nothing" in msg          # 代码本身保留，便于排查
            assert "err." not in msg              # 但不露出键名前缀
            if lang == "en":
                assert not CJK.search(msg), msg
            else:
                assert CJK.search(msg), msg
        finally:
            i18n.set_lang("zh")

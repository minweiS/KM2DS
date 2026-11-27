# -*- coding: utf-8 -*-
"""四项检查的判定逻辑（注入探测器，不碰真机）与中文措辞的"去术语"约束。"""
import re

import envcheck
import i18n

# 中文界面里不允许出现的内部名词（只查"给人看"的那部分；adv.* 是折叠的高级信息）
BANNED = ["km2ds", "config.json", "overlay.json", "PID", "USBIP 3241", "API 3242",
          "计划任务 VIIPER Server", "--selftest", "start_active", "hide_cursor",
          "exclusive_hold", "device_type", "cursor", "raw", "position", "velocity",
          "Raw Input", "τ", "alpha", "dualsense"]

# 这些分组是"允许专业名词"的地方：产品名、物理键名、手柄按键、折叠的高级信息
ALLOW_PREFIX = ("adv.", "hud_key.", "key.", "face.", "device.", "app.title", "app.brand",
                "lang.to_zh", "lang.to_en", "chk.item.")


def _visible_zh(key, text):
    # 占位符里的英文参数名不算可见文字
    return re.sub(r"%\([a-z_]+\)(?:\.\d+)?[sdf%]*", "", text)


def test_zh_plain_wording_has_no_jargon():
    bad = []
    for key, text in i18n.ZH.items():
        if key.startswith(ALLOW_PREFIX):
            continue
        vis = _visible_zh(key, text)
        for word in BANNED:
            if word.lower() in vis.lower():
                bad.append((key, word))
    assert not bad, "中文界面残留内部名词：%s" % bad[:8]


def test_en_table_has_no_untranslated_stubs():
    """英文表里不该出现"直接抄中文键"或空串（lang.to_zh 是语言按钮本身，豁免）。"""
    for key, text in i18n.EN.items():
        assert text.strip(), key
        if key == "lang.to_zh":
            continue
        assert text != key, key


def _probes(**flags):
    def mk(ok, detail=""):
        return lambda: (ok, detail)

    return {"admin": mk(flags.get("admin", True)),
            "driver": mk(flags.get("driver", True)),
            "viiper": mk(flags.get("viiper", True)),
            "service": mk(flags.get("service", True))}


def test_evaluate_all_pass():
    res = envcheck.evaluate(_probes())
    assert [r["id"] for r in res] == list(envcheck.ITEMS)
    assert envcheck.all_ok(res)
    assert envcheck.first_bad(res) is None


def test_evaluate_single_fail_points_to_it():
    res = envcheck.evaluate(_probes(driver=False))
    assert [r["ok"] for r in res] == [True, False, True, True]
    assert envcheck.first_bad(res) == "driver"


def test_evaluate_order_prefers_admin_first():
    res = envcheck.evaluate(_probes(admin=False, driver=False, viiper=False, service=False))
    assert envcheck.first_bad(res) == "admin"


def test_evaluate_swallows_probe_exceptions():
    def boom():
        raise RuntimeError("pnputil 挂了")

    res = envcheck.evaluate({"admin": boom, "driver": lambda: (True, ""),
                             "viiper": lambda: (True, ""), "service": lambda: (True, "")})
    assert res[0]["ok"] is False and "pnputil" in res[0]["detail"]
    assert envcheck.first_bad(res) == "admin"


def test_evaluate_missing_probe_is_failure():
    res = envcheck.evaluate({"admin": lambda: (True, "")})
    assert [r["ok"] for r in res] == [True, False, False, False]


def test_need_restart_hint():
    assert envcheck.need_restart_hint(envcheck.evaluate(_probes(service=False))) is True
    assert envcheck.need_restart_hint(envcheck.evaluate(_probes())) is False


def test_probe_service_is_false_on_closed_port():
    """连一个肯定没人监听的端口：用来验证探测函数本身不抛异常。"""
    ok, detail = envcheck.probe_service(port=1)
    assert ok is False


def test_probe_admin_gives_reason_when_not_admin(monkeypatch):
    """"管理员权限"未通过时要带原因，界面才能写在那一行下面。"""
    monkeypatch.setattr(envcheck.ctypes, "windll", type("W", (), {
        "shell32": type("S", (), {"IsUserAnAdmin": staticmethod(lambda: 0)})}), raising=False)
    i18n.set_lang("zh")
    ok, detail = envcheck.probe_admin()
    assert ok is False
    assert detail.code == "admin.need"
    assert "管理员" in str(detail)


def test_probe_admin_ok_has_no_detail(monkeypatch):
    monkeypatch.setattr(envcheck.ctypes, "windll", type("W", (), {
        "shell32": type("S", (), {"IsUserAnAdmin": staticmethod(lambda: 1)})}), raising=False)
    assert envcheck.probe_admin() == (True, "")


def test_admin_reason_follows_language(monkeypatch):
    monkeypatch.setattr(envcheck.ctypes, "windll", type("W", (), {
        "shell32": type("S", (), {"IsUserAnAdmin": staticmethod(lambda: 0)})}), raising=False)
    i18n.set_lang("en")
    try:
        ok, detail = envcheck.probe_admin()
        assert not ok and "administrator" in str(detail).lower()
        assert not re.search(r"[\u4e00-\u9fff]", str(detail))
    finally:
        i18n.set_lang("zh")

# -*- coding: utf-8 -*-
"""报错文字不能被截断成误导；本地安装失败不能说"临时文件已删除"。"""

import i18n
import upstream


def _zh():
    i18n.set_lang("zh")


def test_size_message_keeps_full_numbers():
    _zh()
    msg = str(upstream.Err("size", got=2, want=4956699))
    assert "2" in msg and "4956699" in msg
    # 旧写法 str(actual)[:12] 会把期望值砍成 "49"，这里必须完整
    assert "49 " not in msg and "(2 != 49" not in msg
    assert len(msg) > 20


def test_hash_message_shows_short_prefix_but_not_broken():
    _zh()
    got = "a" * 64
    msg = str(upstream.Err("hash", got=got[:12], want="b" * 12))
    assert got[:12] in msg and "…" in msg
    assert got not in msg          # 只留 12 位，不塞 64 位糊屏


def test_local_install_fail_does_not_claim_temp_removed(tmp_path):
    _zh()
    src = tmp_path / "viiper.exe"
    src.write_bytes(b"short")      # 大小对不上
    ok, msg = upstream.install_from_exe(str(src), str(tmp_path / "bin"))
    text = str(msg)
    assert not ok
    assert "已删" not in text and "removed" not in text
    assert src.exists()            # 用户选的文件不能动


def test_verify_fail_keys_differ():
    _zh()
    plain = i18n.tr("up.verify.fail", err="x")
    part = i18n.tr("up.verify.fail.part", err="x")
    assert plain != part
    assert "已删" not in plain and "已删" in part

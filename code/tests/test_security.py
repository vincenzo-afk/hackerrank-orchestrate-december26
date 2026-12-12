"""Security: SQLite identifier quoting, data_root containment (traversal, symlinks, globs), archive member names."""
from __future__ import annotations

import os
import re
import shutil
import sqlite3
import zipfile

import pytest

from agent.config import ConfigError, load_config
from agent.ingest.base import SourceError, quote_ident, read_bytes, safe_member
from agent.ingest.sqlite_source import read_sqlite

EVIL = 'a"; drop table victim; --'


def _db(tmp_path, table=EVIL):
    p = tmp_path / "x.sqlite"
    con = sqlite3.connect(p)
    con.execute(f"create table {quote_ident(table)} (id text, {quote_ident('o\"rd')} text)")
    con.execute("create table victim (v text)")
    con.execute(f"insert into {quote_ident(table)} values ('1', 'b'), ('2', 'a')")
    con.commit()
    con.close()
    return p


def test_quote_ident_escapes_and_refuses_nul():
    assert quote_ident('a"b') == '"a""b"'
    for bad in ("", "a\x00b", None):
        with pytest.raises(SourceError):
            quote_ident(bad)


def test_sqlite_hostile_table_name_is_read_not_executed(tmp_path):
    p = _db(tmp_path)
    rows = read_sqlite(str(p), EVIL)
    assert [r["id"] for r in rows] == ["1", "2"]
    rows = read_sqlite(str(p), EVIL, {"order_by": 'o"rd'})
    assert [r["id"] for r in rows] == ["2", "1"]
    con = sqlite3.connect(p)
    assert con.execute("select count(*) from sqlite_master where name='victim'").fetchone()[0] == 1
    con.close()


def test_sqlite_unknown_table_and_injected_order_by_refused(tmp_path):
    p = _db(tmp_path)
    with pytest.raises(SourceError, match="not found"):
        read_sqlite(str(p), 'victim"; --')
    with pytest.raises(SourceError):
        read_sqlite(str(p), EVIL, {"order_by": 'id"; drop table victim; --'})


def _cfg_copy(synth_cfg_path, tmp_path):
    d = tmp_path / "ds"
    shutil.copytree(synth_cfg_path.parent, d)
    return d / synth_cfg_path.name


def _set_path(cfg_file, entity, new):
    text = cfg_file.read_text(encoding="utf-8")
    pat = re.compile(rf"(\[entities\.{entity}\][^\[]*?\npath\s*=\s*)\"[^\"]*\"", re.S)
    assert pat.search(text), "fixture layout changed"
    cfg_file.write_text(pat.sub(lambda m: m.group(1) + '"' + new + '"', text, count=1), encoding="utf-8")


def test_traversal_outside_data_root_refused(synth_cfg_path, tmp_path):
    cfg_file = _cfg_copy(synth_cfg_path, tmp_path)
    (tmp_path / "secret.csv").write_text("x\n1\n", encoding="utf-8")
    for target in ("../secret.csv", (tmp_path / "secret.csv").as_posix()):
        _set_path(cfg_file, "ad", target)
        with pytest.raises(ConfigError, match="outside data_root"):
            load_config(cfg_file)


def test_glob_escape_refused(synth_cfg_path, tmp_path):
    cfg_file = _cfg_copy(synth_cfg_path, tmp_path)
    _set_path(cfg_file, "ad", "../../*")
    with pytest.raises(ConfigError, match="outside data_root"):
        load_config(cfg_file)


def test_symlink_escape_refused(synth_cfg_path, tmp_path):
    cfg_file = _cfg_copy(synth_cfg_path, tmp_path)
    outside = tmp_path / "outside.csv"
    outside.write_text("x\n1\n", encoding="utf-8")
    link = cfg_file.parent / "link.csv"
    try:
        os.symlink(outside, link)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not permitted on this platform/account")
    _set_path(cfg_file, "ad", "link.csv")
    with pytest.raises(ConfigError, match="symlink escape"):
        load_config(cfg_file)


def test_reference_style_paths_inside_root_still_load(synth_cfg_path, tmp_path):
    assert load_config(_cfg_copy(synth_cfg_path, tmp_path)).entities


@pytest.mark.parametrize("name,ok", [("a.csv", True), ("dir/a.csv", True), ("../a.csv", False),
                                     ("/etc/passwd", False), ("C:/x.csv", False), ("a/../../b", False),
                                     ("..\\a.csv", False), ("", False)])
def test_safe_member(name, ok):
    assert safe_member(name) is ok


def test_zip_member_traversal_refused(tmp_path):
    z = tmp_path / "a.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("../evil.csv", "x\n1\n")
    with pytest.raises(SourceError, match="refused"):
        read_bytes(str(z), {"compression": "zip", "member": "../evil.csv"})


def test_package_verify_flags_unsafe_members(tmp_path):
    from tools.package import verify
    z = tmp_path / "code.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("../escape.txt", "x")
        zf.writestr("/abs.txt", "x")
    probs = verify(z, 0)
    assert any("unsafe member name ../escape.txt" in p for p in probs)
    assert any("unsafe member name /abs.txt" in p for p in probs)

import json
import sqlite3

import pytest

from agent.ingest import SourceError, read_source
from agent.ingest.base import require_file
from agent.ingest.csv_source import read_csv
from agent.ingest.http_source import OfflineError, read_http
from agent.ingest.json_source import read_json, rows_from_json
from agent.ingest.markdown_source import read_markdown_dir
from agent.ingest.sqlite_source import read_sqlite


def test_require_file(tmp_path):
    with pytest.raises(SourceError):
        require_file(str(tmp_path / "x"))


def test_read_csv_empty_cells_none(tmp_path):
    p = tmp_path / "a.csv"
    p.write_text("a,b\n1,\n", encoding="utf-8")
    assert read_csv(str(p)) == [{"a": "1", "b": None}]


def test_read_csv_extra_fields_fail(tmp_path):
    p = tmp_path / "a.csv"
    p.write_text("a\n1,2\n", encoding="utf-8")
    with pytest.raises(SourceError):
        read_csv(str(p))


def test_read_sqlite(tmp_path):
    p = tmp_path / "d.db"
    con = sqlite3.connect(p)
    con.execute("create table t (x)")
    con.execute("insert into t values (5)")
    con.commit()
    con.close()
    assert read_sqlite(str(p)) == [{"x": 5}]
    with pytest.raises(SourceError):
        read_sqlite(str(p), table="missing")


def test_rows_from_json_shapes():
    assert rows_from_json([{"a": 1}], None, "x") == [{"a": 1}]
    assert rows_from_json({"rows": [{"a": 1}]}, None, "x") == [{"a": 1}]
    with pytest.raises(SourceError):
        rows_from_json({"a": 1}, None, "x")


def test_read_json(tmp_path):
    p = tmp_path / "a.json"
    p.write_text(json.dumps({"t": [{"a": 1}]}), encoding="utf-8")
    assert read_json(str(p), table="t") == [{"a": 1}]


def test_read_http_offline_only(tmp_path):
    (tmp_path / "x.json").write_text("[{\"a\": 1}]", encoding="utf-8")
    assert read_http("offline://x", options={"fixtures_dir": str(tmp_path)}) == [{"a": 1}]
    with pytest.raises(OfflineError):
        read_http("https://example.com/x")


def test_read_markdown_dir(tmp_path):
    (tmp_path / "b.md").write_text("hi", encoding="utf-8")
    assert read_markdown_dir(str(tmp_path)) == [{"file": "b.md", "text": "hi"}]


def test_read_source_unknown_kind():
    with pytest.raises(SourceError):
        read_source("parquet", "x")

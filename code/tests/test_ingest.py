import json
import sqlite3

import pytest

from agent.ingest import REGISTRY, SourceError, read_source, register
from agent.ingest.base import require_file, require_option
from agent.ingest.csv_source import read_csv
from agent.ingest.http_source import OfflineError, read_http
from agent.ingest.json_source import read_json, rows_from_json
from agent.ingest.markdown_source import read_markdown_dir
from agent.ingest.ndjson_source import read_ndjson
from agent.ingest.parquet_source import read_parquet
from agent.ingest.sqlite_source import read_sqlite

CSV = {"delimiter": ",", "quotechar": '"', "encoding": "utf-8"}


def test_require_file(tmp_path):
    with pytest.raises(SourceError):
        require_file(str(tmp_path / "x"))


def test_require_option_names_missing_key():
    with pytest.raises(SourceError, match="delimiter"):
        require_option({}, "delimiter", "csv")


def test_registry_lists_every_adapter():
    assert {"csv", "sqlite", "json", "ndjson", "parquet", "http", "markdown_dir"} <= set(REGISTRY)


def test_register_rejects_duplicates():
    with pytest.raises(SourceError, match="twice"):
        register("csv")(lambda *a, **k: [])


def test_read_csv_empty_cells_none(tmp_path):
    p = tmp_path / "a.csv"
    p.write_text("a,b\n1,\n", encoding="utf-8")
    assert read_csv(str(p), options=CSV) == [{"a": "1", "b": None}]


def test_read_csv_semicolon_crlf(tmp_path):
    p = tmp_path / "a.csv"
    p.write_bytes(b"a;b\r\n'x;y';2\r\n")
    assert read_csv(str(p), options=CSV | {"delimiter": ";", "quotechar": "'"}) == [{"a": "x;y", "b": "2"}]


def test_read_csv_requires_options(tmp_path):
    p = tmp_path / "a.csv"
    p.write_text("a\n1\n", encoding="utf-8")
    with pytest.raises(SourceError, match="missing config"):
        read_csv(str(p), options={})


def test_read_csv_extra_fields_fail(tmp_path):
    p = tmp_path / "a.csv"
    p.write_text("a\n1,2\n", encoding="utf-8")
    with pytest.raises(SourceError):
        read_csv(str(p), options=CSV)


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
    assert rows_from_json({"rows": [{"a": 1}]}, "rows", "x") == [{"a": 1}]
    with pytest.raises(SourceError):
        rows_from_json({"rows": [{"a": 1}]}, None, "x")
    with pytest.raises(SourceError):
        rows_from_json([1], None, "x")


def test_read_json(tmp_path):
    p = tmp_path / "a.json"
    p.write_text(json.dumps({"t": [{"a": 1}]}), encoding="utf-8")
    assert read_json(str(p), table="t") == [{"a": 1}]


def test_read_ndjson(tmp_path):
    p = tmp_path / "a.ndjson"
    p.write_text('{"a": 1}\n\n{"a": 2}\n', encoding="utf-8")
    assert read_ndjson(str(p)) == [{"a": 1}, {"a": 2}]
    p.write_text("[1]\n", encoding="utf-8")
    with pytest.raises(SourceError, match="expected an object"):
        read_ndjson(str(p))


def test_read_parquet_fake_file(tmp_path):
    pa = pytest.importorskip("pyarrow")
    import pyarrow.parquet as pq
    p = tmp_path / "fake.parquet"
    pq.write_table(pa.table({"adId": ["a1", "a2"], "spendCents": [6500, 0]}), p)
    assert read_parquet(str(p)) == [{"adId": "a1", "spendCents": 6500}, {"adId": "a2", "spendCents": 0}]


def test_read_http_offline_only(tmp_path):
    (tmp_path / "x.json").write_text("[{\"a\": 1}]", encoding="utf-8")
    assert read_http("offline://x", options={"fixtures_dir": str(tmp_path)}) == [{"a": 1}]
    with pytest.raises(OfflineError):
        read_http("https://example.com/x")


def test_read_markdown_dir(tmp_path):
    (tmp_path / "b.md").write_text("hi", encoding="utf-8")
    assert read_markdown_dir(str(tmp_path), options={"glob": "*.md"}) == [{"file": "b.md", "text": "hi"}]


def test_read_source_unknown_kind():
    with pytest.raises(SourceError, match="unsupported source kind 'xml'"):
        read_source("xml", "x")

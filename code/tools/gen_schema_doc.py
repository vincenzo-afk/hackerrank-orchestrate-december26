"""Generate docs/SCHEMA.md from config/schema.json (the single source of truth).

``python -m tools.gen_schema_doc [--check]`` — with --check, exit 1 if the doc is stale.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent import schema  # noqa: E402

DOC = Path(__file__).resolve().parents[2] / "docs" / "SCHEMA.md"


def render() -> str:
    """Markdown for every entity, field type, unit family, enum and config section."""
    s = schema.load_schema()
    out = ["# Input schema and config contract", "",
           "Generated from `code/config/schema.json` by `python -m tools.gen_schema_doc`. Do not edit by hand; "
           "if this file and the code disagree, the schema wins.", "", s["description"], "",
           f"Schema version: **{s['schema_version']}** (configs must declare `schema_version = {s['schema_version']}`).", "",
           "## Entities", "",
           "Every field is bound in config at the location shown under *Binding*, or listed in "
           "`entities.<entity>.absent` when optional. *On empty* says what an empty cell means; every invalid "
           "value stops the run in the startup check with file, row, column, value and the expected format.", ""]
    for name in schema.entity_names():
        spec = schema.entity_spec(name)
        out += [f"### `{name}`", "", f"Required entity: **{spec['required']}**; may be empty: "
                f"**{spec.get('allow_empty', False)}**.", "",
                "| Field | Type | Unit family | Required | Nullable | Unique | References | Range | Allowed values / format "
                "| On empty | Default | Binding | Notes |",
                "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        for f in schema.fields(name):
            raw = spec["fields"][f.name]
            rng = " ".join(x for x in [f">= {f.min:g}" if f.min is not None else "",
                                       f"<= {f.max:g}" if f.max is not None else ""] if x)
            allowed = ("words in `[vocab." + f.vocab + "]` → " + ", ".join(f"`{m}`" for m in s["enums"].get(
                f.vocab if f.vocab in s["enums"] else "", {}))) if f.vocab else \
                (f"metric names in `[metrics]` of kind {list(f.kinds)}" if f.kinds else
                 {"date": "`[dates].formats`", "bool": "`[vocab.boolean]` words", "operator": "`[vocab.operators]` words",
                  "cap": "number or `[caps.text_patterns]`"}.get(f.type, "units: `entities.<e>.units`" if f.unit_type
                                                                 else ""))
            out.append(f"| `{f.name}` | {f.type} | {f.unit_type or ''} | {f.required} | {f.nullable} | {f.unique} | "
                       f"{f.references or ''} | {rng} | {allowed} | {raw.get('on_null', '')} | {raw.get('default', '')} | "
                       f"`{raw.get('binding', '')}` | {raw.get('note', '')} |")
        out.append("")
    out += ["## Field types", "", "| Type | Unit family | Meaning |", "| --- | --- | --- |"]
    out += [f"| `{k}` | {v['unit_type'] or ''} | {v['description']} |" for k, v in s["field_types"].items()]
    out += ["", "## Units", "", "| Family | Internal unit | Accepted units (factor to internal) |", "| --- | --- | --- |"]
    out += [f"| {k} | {v['internal']} | " + ", ".join(f"`{u}` ×{f:g}" for u, f in v["factors"].items()) + " |"
            for k, v in s["unit_types"].items()]
    out += ["", "## Cross-field rules", "", "| Entity | Rule | Why |", "| --- | --- | --- |"]
    out += [f"| {r['entity']} | {r['rule']} | {r['why']} |" for r in s["cross_field_rules"]]
    out += ["", "## Missing values and text clean-up", "", s["missing_values"]["note"], "", s["text_cleanup"]["note"]]
    out += ["", "## Entity options", "", "Declared per entity under `[entities.<entity>]`. An unknown option "
            "stops at config load.", "", "| Option | Meaning |", "| --- | --- |"]
    out += [f"| `{k}` | {v} |" for k, v in s["entity_options"].items()]
    out += ["", "## Internal enums", ""]
    for k, v in s["enums"].items():
        out += [f"- **{k}**: " + "; ".join(f"`{m}` — {d}" for m, d in v.items())]
    out += ["", "## Config sections", "", "| Path | Type | Required | Note |", "| --- | --- | --- | --- |"]
    out += [f"| `{k}` | {v['type']} | {v['required']} | {v.get('note', '')} |" for k, v in s["config_sections"].items()]
    out += ["", "## Output contract", "", f"Column roles: {', '.join(f'`{r}`' for r in s['output']['roles'])}.", "",
            f"Internal keys mapped by `[output.keys]`: {', '.join(f'`{k}`' for k in s['output']['keys'])}.", "",
            f"Money keys: {', '.join(f'`{k}`' for k in s['output']['money_keys'])}. "
            f"Rate keys: {', '.join(f'`{k}`' for k in s['output']['rate_keys'])}.", "", s["output"]["note"], ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    """Write (or check) docs/SCHEMA.md."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    text = render()
    if a.check:
        return 0 if DOC.is_file() and DOC.read_text(encoding="utf-8") == text else 1
    DOC.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {DOC}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

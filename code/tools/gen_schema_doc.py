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
           "if this file and the code disagree, the schema wins.", "", s["description"], "", "## Entities", ""]
    for name in schema.entity_names():
        spec = schema.entity_spec(name)
        out += [f"### `{name}`", "", f"Required entity: **{spec['required']}**; may be empty: "
                f"**{spec.get('allow_empty', False)}**.", "",
                "| Field | Type | Unit family | Required | Nullable | Unique | References | Notes |",
                "| --- | --- | --- | --- | --- | --- | --- | --- |"]
        for f in schema.fields(name):
            raw = spec["fields"][f.name]
            extra = ", ".join(x for x in [f"vocab `{f.vocab}`" if f.vocab else "",
                                          f"kinds {list(f.kinds)}" if f.kinds else "",
                                          f"min {f.min}" if f.min is not None else "", raw.get("note", "")] if x)
            out.append(f"| `{f.name}` | {f.type} | {f.unit_type or ''} | {f.required} | {f.nullable} | {f.unique} | "
                       f"{f.references or ''} | {extra} |")
        out.append("")
    out += ["## Field types", "", "| Type | Unit family | Meaning |", "| --- | --- | --- |"]
    out += [f"| `{k}` | {v['unit_type'] or ''} | {v['description']} |" for k, v in s["field_types"].items()]
    out += ["", "## Units", "", "| Family | Internal unit | Accepted units (factor to internal) |", "| --- | --- | --- |"]
    out += [f"| {k} | {v['internal']} | " + ", ".join(f"`{u}` ×{f:g}" for u, f in v["factors"].items()) + " |"
            for k, v in s["unit_types"].items()]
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

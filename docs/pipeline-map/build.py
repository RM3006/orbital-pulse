"""Build a pipeline map page from map.json.

The page is one self-contained HTML file: renderer.html with the map's content, the header
texts and the fonts written into it. The map is checked first; any problem is listed and
nothing is written.

Usage:
    python build.py MAP_JSON OUTPUT_HTML

Only the Python standard library is needed.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
KINDS = {"step", "decision", "data", "source", "end"}
LANES = {"above", "trunk", "below", "outside"}
EDGE_KINDS = {"run", "data", "call"}
ID = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def _is_text(value: Any) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _is_text_list(value: Any) -> bool:
    return isinstance(value, list) and all(_is_text(v) for v in value)


def _is_pad(value: Any) -> bool:
    if isinstance(value, int | float):
        return True
    return (
        isinstance(value, list)
        and len(value) == 3
        and all(isinstance(v, int | float) for v in value)
    )


def validate(m: dict[str, Any]) -> list[str]:
    """Return every problem found in a map, as readable sentences."""
    errors: list[str] = []
    for key in ("title", "subtitle", "checked"):
        if not _is_text(m.get(key)):
            errors.append(f"'{key}' must be a non-empty text")
    try:
        date.fromisoformat(str(m.get("checked")))
    except ValueError:
        errors.append("'checked' must be a date written YYYY-MM-DD")

    views = m.get("views", [])
    view_ids: set[str] = set()
    if views:
        if not isinstance(views, list) or len(views) < 2:
            errors.append("'views' needs at least two entries: the full map first, then one path")
        else:
            for i, v in enumerate(views):
                if not (isinstance(v, dict) and _is_text(v.get("id")) and _is_text(v.get("label"))):
                    errors.append(f"view {i + 1} needs an 'id' and a 'label'")
                    continue
                if not isinstance(v.get("note", ""), str):
                    errors.append(f"view '{v['id']}': 'note' must be text")
                if v["id"] in view_ids:
                    errors.append(f"view id '{v['id']}' is used twice")
                if i:
                    view_ids.add(v["id"])

    def check_show(where: str, value: Any) -> None:
        if value is None or value == "all":
            return
        if not isinstance(value, list) or any(v not in view_ids for v in value):
            errors.append(
                f"{where}: 'showIn' must be \"all\" or a list of view ids {sorted(view_ids)}"
            )

    nodes = m.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        return [*errors, "'nodes' must be a non-empty list"]
    by_id: dict[str, dict[str, Any]] = {}
    for i, n in enumerate(nodes):
        nid = n.get("id") if isinstance(n, dict) else None
        if not (isinstance(nid, str) and ID.match(nid)):
            errors.append(
                f"node {i + 1}: 'id' must start with a letter and use letters, digits, _ or -"
            )
            continue
        if nid in by_id:
            errors.append(f"node id '{nid}' is used twice")
        by_id[nid] = n
    for nid, n in by_id.items():
        where = f"node '{nid}'"
        kind = n.get("kind")
        if kind not in KINDS:
            errors.append(f"{where}: 'kind' must be one of {sorted(KINDS)}")
        if n.get("lane") not in LANES:
            errors.append(f"{where}: 'lane' must be one of {sorted(LANES)}")
        if not _is_text(n.get("name")) or not _is_text(n.get("tool")):
            errors.append(f"{where}: needs a 'name' and a 'tool'")
        if not (isinstance(n.get("col"), int) and n["col"] >= 1):
            errors.append(f"{where}: 'col' must be a whole number from 1")
        if "span" in n and not (isinstance(n["span"], int) and n["span"] >= 1):
            errors.append(f"{where}: 'span' must be a whole number from 1")
        if kind in {"step", "decision"} and not _is_text(n.get("num")):
            errors.append(f'{where}: a {kind} needs a \'num\' such as "7" or "A1"')
        if kind == "end" and n.get("outcome") not in {"ok", "fail"}:
            errors.append(f'{where}: an end needs \'outcome\' "ok" or "fail"')
        same = n.get("sameAs")
        if same is not None:
            target = by_id.get(same)
            if target is None or target.get("sameAs") is not None or target.get("kind") != kind:
                errors.append(f"{where}: 'sameAs' must name another box of the same kind")
        here = n.get("here")
        if here is not None and not (
            isinstance(here, dict) and _is_text(here.get("lead")) and _is_text(here.get("text"))
        ):
            errors.append(f"{where}: 'here' needs a 'lead' and a 'text'")
        check_show(where, n.get("showIn"))

    primary = [n for n in by_id.values() if n.get("sameAs") is None]
    rows = [n.get("phoneRow") for n in primary]
    if any(r is not None for r in rows):
        if any(not (isinstance(r, int) and r >= 1) for r in rows):
            errors.append(
                "'phoneRow': give every box a row from 1 (repeated boxes excepted), or none"
            )
        elif len(set(rows)) != len(rows):
            errors.append("'phoneRow': two boxes share a row")
    nums = [n["num"] for n in primary if _is_text(n.get("num"))]
    for num in sorted({x for x in nums if nums.count(x) > 1}):
        errors.append(f"number '{num}' is used by two boxes")

    for i, e in enumerate(m.get("edges", [])):
        where = f"edge {i + 1} ({e.get('from')} -> {e.get('to')})"
        if e.get("from") not in by_id or e.get("to") not in by_id:
            errors.append(f"{where}: 'from' and 'to' must name boxes")
        if e.get("kind") not in EDGE_KINDS:
            errors.append(f"{where}: 'kind' must be one of {sorted(EDGE_KINDS)}")
        if e.get("shortcut") and (e.get("kind") != "run" or not _is_text(e.get("label"))):
            errors.append(f"{where}: a shortcut is a 'run' line with a 'label'")
        route = e.get("route")
        if route is not None and not (
            isinstance(route, dict)
            and isinstance(route.get("depth"), int | float)
            and isinstance(route.get("shift", 0), int | float)
        ):
            errors.append(f"{where}: 'route' needs a number 'depth' and an optional number 'shift'")
        check_show(where, e.get("showIn"))

    for i, g in enumerate(m.get("groups", [])):
        where = f"group {i + 1} ('{g.get('label')}')"
        if not _is_text(g.get("label")):
            errors.append(f"{where}: needs a 'label'")
        if not isinstance(g.get("nodes"), list) or any(x not in by_id for x in g["nodes"]):
            errors.append(f"{where}: 'nodes' must list box ids")
        if g.get("only") not in {None, "wide", "phone"}:
            errors.append(f'{where}: \'only\' must be "wide" or "phone"')
        pad = g.get("pad", {})
        if not isinstance(pad, dict) or any(
            not _is_pad(pad[k]) for k in pad if k in ("wide", "phone")
        ):
            errors.append(f"{where}: 'pad' values must be a number or [horizontal, top, bottom]")
        check_show(where, g.get("showIn"))

    early = m.get("earlyEnd")
    if early is not None and early.get("to") not in by_id:
        errors.append("'earlyEnd.to' must name a box")
    if any(n.get("canEndEarly") for n in by_id.values()) and early is None:
        errors.append(
            "boxes have 'canEndEarly' but there is no 'earlyEnd' to say where the run goes"
        )

    fixed = (m.get("layout") or {}).get("fixedColumns", {})
    for col, width in fixed.items():
        if not (col.isdigit() and isinstance(width, str) and re.match(r"^\d+(px|rem)$", width)):
            errors.append(
                f"layout.fixedColumns: '{col}': '{width}' should be like \"19\": \"70px\""
            )

    details = m.get("details", {})
    for nid, n in by_id.items():
        if n.get("sameAs") is not None:
            continue
        d = details.get(nid)
        where = f"details '{nid}'"
        if not isinstance(d, dict):
            errors.append(f"{where}: missing")
            continue
        for key in ("heading", "what"):
            if not _is_text(d.get(key)):
                errors.append(f"{where}: '{key}' must be a non-empty text")
        for key in ("tools", "facts", "files"):
            if not _is_text_list(d.get(key)):
                errors.append(f"{where}: '{key}' must be a list of texts")
        if "fails" in d and not _is_text(d["fails"]):
            errors.append(f"{where}: 'fails' must be a non-empty text")
    for nid in details:
        if nid not in by_id or by_id[nid].get("sameAs") is not None:
            errors.append(
                f"details '{nid}': no box with that id (repeated boxes share their original's)"
            )
    return errors


def stamp(iso: str) -> str:
    day = date.fromisoformat(iso)
    return f"{day.day} {MONTHS[day.month - 1]} {day.year}"


def build(m: dict[str, Any]) -> str:
    page = (HERE / "renderer.html").read_text(encoding="utf-8")
    fonts = (HERE / "fonts.css").read_text(encoding="utf-8")
    data = json.dumps(m, ensure_ascii=False, separators=(",", ":"))
    data = data.replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    texts = {
        "{{TITLE}}": m["title"],
        "{{DESCRIPTION}}": m.get("description") or m["subtitle"],
        "{{EYEBROW}}": m.get("eyebrow", ""),
        "{{SUBTITLE}}": m["subtitle"],
        "{{CHECKED}}": stamp(m["checked"]),
        "{{LEGEND_DATA}}": (m.get("legend") or {}).get("data", "Data"),
    }
    for mark in [*texts, "/*MAP*/", "/*FONTS*/"]:
        if mark not in page:
            raise SystemExit(f"renderer.html has no {mark}; is it the kit's renderer?")
    for mark, text in texts.items():
        page = page.replace(mark, html.escape(text))
    page = page.replace("/*MAP*/", data, 1)
    return page.replace("/*FONTS*/", '<style id="fonts">\n' + fonts + "</style>", 1)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a pipeline map page from map.json.")
    parser.add_argument("map_json", type=Path)
    parser.add_argument("output_html", type=Path)
    args = parser.parse_args()
    try:
        m = json.loads(args.map_json.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Cannot read {args.map_json}: {exc}", file=sys.stderr)
        return 1
    problems = validate(m)
    if problems:
        print(
            f"{args.map_json} has {len(problems)} problem(s); nothing was written:", file=sys.stderr
        )
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1
    page = build(m)
    args.output_html.write_text(page, encoding="utf-8", newline="\n")
    size = round(len(page.encode("utf-8")) / 1024)
    lines = len(m.get("edges", []))
    print(f"Wrote {args.output_html} ({size} KB): {len(m['nodes'])} boxes, {lines} lines")
    return 0


if __name__ == "__main__":
    sys.exit(main())

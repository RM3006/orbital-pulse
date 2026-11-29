"""Keep the Markdown documentation consistent with the code it describes."""

import argparse
import re
from collections.abc import Iterator
from pathlib import Path

from launch_atlas.cli import parser

ROOT = Path(__file__).parents[1]
OPERATIONS = ROOT / "docs/operations.md"
MARKDOWN = sorted(
    path
    for pattern in (
        "*.md",
        "docs/*.md",
        "models/**/*.md",
        "tests/fixtures/*.md",
        ".claude/**/*.md",
    )
    for path in ROOT.glob(pattern)
)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _lines(text: str, *, fenced: bool) -> Iterator[tuple[int, str]]:
    """Yield numbered lines from inside or outside fenced code blocks."""
    inside = False
    for number, line in enumerate(text.splitlines(), start=1):
        if line.lstrip().startswith("```"):
            inside = not inside
        elif inside is fenced:
            yield number, line


def _commands() -> dict[str, argparse.ArgumentParser]:
    action = next(a for a in parser()._actions if isinstance(a, argparse._SubParsersAction))
    return dict(action.choices)


def _slug(heading: str) -> str:
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def test_operations_guide_covers_every_cli_command() -> None:
    guide = _read(OPERATIONS)
    missing = [
        name for name in _commands() if not re.search(rf"-m launch_atlas {name}(?![\w-])", guide)
    ]
    assert missing == []


def test_operations_guide_covers_every_script_and_action() -> None:
    guide = _read(OPERATIONS)
    missing = [
        script.name
        for script in sorted((ROOT / "scripts").iterdir())
        if script.suffix in {".py", ".ps1"} and script.name not in guide
    ]
    for script in sorted((ROOT / "scripts").glob("*.ps1")):
        allowed = re.search(r"\[ValidateSet\(([^)]*)\)\]", _read(script))
        assert allowed is not None, script.name
        for action in re.findall(r"'(\w+)'", allowed.group(1)):
            if not re.search(rf"{re.escape(script.name)} -Action {action}\b", guide):
                missing.append(f"{script.name} -Action {action}")
    assert missing == []


def test_documented_cli_commands_and_flags_exist() -> None:
    commands = _commands()
    problems = []
    for path in MARKDOWN:
        for number, line in _lines(_read(path), fenced=True):
            match = re.search(r"-m launch_atlas ([a-z][a-z-]*)(.*)", line)
            if match is None:
                continue
            name, rest = match.groups()
            where = f"{path.relative_to(ROOT).as_posix()}:{number}"
            if name not in commands:
                problems.append(f"{where} unknown command {name}")
                continue
            known = {flag for a in commands[name]._actions for flag in a.option_strings}
            for flag in re.findall(r"(?<!\S)--[a-z][a-z-]*", rest.split("#")[0]):
                if flag not in known:
                    problems.append(f"{where} {name} has no flag {flag}")
    assert problems == []


def test_relative_markdown_links_and_anchors_resolve() -> None:
    broken = []
    for path in MARKDOWN:
        for number, line in _lines(_read(path), fenced=False):
            for target in re.findall(r"\]\(([^)\s]+)\)", line):
                if target.startswith(("http://", "https://", "mailto:")):
                    continue
                file_part, _, anchor = target.partition("#")
                destination = path.parent / file_part if file_part else path
                headings = (
                    {_slug(h) for h in re.findall(r"^#{1,6} +(.*)$", _read(destination), re.M)}
                    if anchor and destination.is_file()
                    else set()
                )
                if not destination.exists() or (anchor and anchor not in headings):
                    broken.append(f"{path.relative_to(ROOT).as_posix()}:{number} {target}")
    assert broken == []


def test_markdown_table_rows_stay_attached_to_a_header() -> None:
    orphans = []
    for path in MARKDOWN:
        rows = dict(_lines(_read(path), fenced=False))
        in_table = False
        for number, line in rows.items():
            if not line.startswith("|"):
                in_table = False
            elif not in_table:
                if re.match(r"^\|[\s:|-]+\|$", rows.get(number + 1, "")):
                    in_table = True
                else:
                    orphans.append(f"{path.relative_to(ROOT).as_posix()}:{number}")
    assert orphans == []

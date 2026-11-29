#!/usr/bin/env bash
# Claude Code PostToolUse hook: lint and format-check a Python file after Claude edits it.
# It only reports. It never rewrites the file.
# Exit 0: nothing to report. Exit 2: Ruff output goes back to Claude. Exit 1: check skipped.

root="${CLAUDE_PROJECT_DIR:-$(pwd)}"

if [ -x "$root/.venv/Scripts/python.exe" ]; then
  python="$root/.venv/Scripts/python.exe"
  ruff="$root/.venv/Scripts/ruff.exe"
else
  python="$root/.venv/bin/python"
  ruff="$root/.venv/bin/ruff"
fi

if [ ! -x "$python" ] || [ ! -x "$ruff" ]; then
  echo "Ruff check skipped: run 'uv sync --locked --group warehouse --group app' first." >&2
  exit 1
fi

# Read the hook input and keep the edited path only if it is a Python file inside the project.
file="$("$python" -I -c '
import json, os, sys
path = (json.load(sys.stdin).get("tool_input") or {}).get("file_path") or ""
root = os.path.normcase(os.path.realpath(sys.argv[1])) + os.sep
if path.endswith(".py") and os.path.normcase(os.path.realpath(path)).startswith(root):
    print(path)
' "$root")" || { echo "Ruff check skipped: could not read the hook input." >&2; exit 1; }
file="${file%$'\r'}"

if [ -z "$file" ] || [ ! -f "$file" ]; then
  exit 0
fi

cd "$root" || exit 1
lint="$("$ruff" check --force-exclude "$file" 2>&1)"
lint_status=$?
layout="$("$ruff" format --check --force-exclude "$file" 2>&1)"
layout_status=$?

if [ "$lint_status" -eq 0 ] && [ "$layout_status" -eq 0 ]; then
  exit 0
fi

{
  echo "Ruff found problems in $file"
  [ "$lint_status" -ne 0 ] && echo "$lint"
  if [ "$layout_status" -ne 0 ]; then
    echo "$layout"
    echo "To format: uv run --no-sync ruff format <file>"
  fi
} >&2
exit 2

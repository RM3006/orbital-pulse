"""Keep personal details out of the public repository, without naming anyone here."""

import re
import subprocess
from pathlib import Path

import pytest
from launch_atlas.config import Settings

ROOT = Path(__file__).parents[1]
USER_AGENT = "SpaceLaunchAtlas/0.1 (local research)"
PERSONAL_MAIL = re.compile(
    r"[\w.+-]+@(?:gmail|googlemail|outlook|hotmail|live|yahoo|icloud|proton|protonmail)"
    r"\.[a-z]{2,}",
    re.IGNORECASE,
)


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_default_user_agent_identifies_only_the_application(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("LL2_USER_AGENT", raising=False)
    assert Settings().user_agent == USER_AGENT
    assert Settings.from_env().user_agent == USER_AGENT
    assert f"LL2_USER_AGENT={USER_AGENT}" in _read(".env.example").splitlines()


def test_probe_script_and_licence_name_only_the_project() -> None:
    probe_agent = '"User-Agent": "SpaceLaunchAtlas/0.1 (local research bootstrap)"'
    assert probe_agent in _read("scripts/verify_source.py")
    assert "Copyright (c) 2026 Space Launch Atlas contributors" in _read("LICENSE").splitlines()


def test_project_files_hold_no_personal_mail_address() -> None:
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        check=True,
    ).stdout.decode("utf-8")
    found = []
    for name in filter(None, listed.split("\0")):
        path = ROOT / name
        if path.is_file() and PERSONAL_MAIL.search(path.read_text("utf-8", errors="ignore")):
            found.append(name)
    assert found == []

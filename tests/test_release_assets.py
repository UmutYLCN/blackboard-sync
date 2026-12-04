"""Release notes of this version, and the release workflow carries no Google Calendar leftovers."""
from pathlib import Path

from blackboard_sync import __version__

ROOT = Path(__file__).resolve().parents[1]


def test_this_version_has_release_notes_that_mention_the_calendar_removal():
    notes = (ROOT / "docs/releases" / f"{__version__}.md").read_text(encoding="utf-8")
    assert "Google Calendar" in notes and "removed" in notes
    assert "Setup.exe" not in notes


def test_workflows_need_no_google_calendar_client():
    for name in ("release.yml", "store.yml"):
        assert "GOOGLE" not in (ROOT / ".github/workflows" / name).read_text(encoding="utf-8")

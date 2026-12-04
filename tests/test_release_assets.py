"""A v* tag publishes the macOS .dmg and the Windows Setup.exe under the names the website resolves."""
import re
from pathlib import Path

from blackboard_sync import __version__

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")


def job(name: str) -> str:
    """The text of one top-level job of release.yml."""
    start = re.search(rf"^  {re.escape(name)}:\n", WORKFLOW, re.M)
    assert start, f"no {name} job"
    rest = WORKFLOW[start.end():]
    end = re.search(r"^  [a-z][\w-]*:\n", rest, re.M)
    return rest[: end.start()] if end else rest


def test_the_release_job_waits_for_both_installers_and_publishes_them():
    release = job("release")
    assert "needs: [dmg, windows, macos-sign]" in release
    assert "name: setup" in release
    assert "sha256sum Blackboard-Sync-*.dmg Blackboard-Sync-*-Setup.exe > SHA256SUMS.txt" in release
    assert 'FILES="dist/Blackboard-Sync-*.dmg dist/Blackboard-Sync-*-Setup.exe dist/SHA256SUMS.txt"' in release


def test_the_windows_job_builds_the_inno_installer_not_an_msix():
    windows = job("windows")
    assert "./scripts/build-windows.ps1" in windows and "./scripts/smoke-test-windows.ps1" in windows
    assert "msix" not in windows.lower()
    assert "name: setup" in windows and "path: dist/Blackboard-Sync-*-Setup.exe" in windows
    assert "GOOGLE" not in WORKFLOW


def test_the_installer_is_named_the_way_the_worker_and_the_site_expect():
    script = (ROOT / "packaging/installer.iss").read_text(encoding="utf-8")
    assert "OutputBaseFilename=Blackboard-Sync-{#AppVersion}-Setup" in script
    worker = (ROOT / "site/worker/index.js").read_text(encoding="utf-8")
    assert re.search(r"windows:\s*\[[^\]]*-Setup", worker)
    assert (ROOT / "scripts/build-windows.ps1").is_file() and (ROOT / "scripts/smoke-test-windows.ps1").is_file()


def test_this_version_has_release_notes_that_mention_the_calendar_removal():
    notes = (ROOT / "docs/releases" / f"{__version__}.md").read_text(encoding="utf-8")
    assert "Google Calendar" in notes and "removed" in notes

"""Mac App Store packaging: the identifiers signed from a provisioning profile, and the
rejected string kept out of the bundled standard library. No real signing is done.
"""

from __future__ import annotations

import importlib.util
import os
import plistlib
import shutil
import subprocess
import sys
import urllib.parse
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
APP_ID = "com.blackboardsyncapp.mac"
TEAM = "TEAM123456"


def compliance():
    path = ROOT / "packaging" / "mas_compliance.py"
    spec = importlib.util.spec_from_file_location("mas_compliance", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_urllib_parse_loses_the_rejected_scheme_and_still_works():
    module = compliance()
    source = Path(urllib.parse.__file__).read_text(encoding="utf-8")
    patched = module.compliant_source(source)
    assert "itms-services" not in patched
    namespace: dict = {"__name__": "patched_parse"}
    exec(compile(patched, "parse.py", "exec"), namespace)
    assert namespace["urlparse"]("https://example.edu/a?b=1").netloc == "example.edu"
    assert "wss" in namespace["uses_netloc"]


def test_a_rejected_string_the_patch_cannot_remove_stops_the_build():
    with pytest.raises(ValueError):
        compliance().compliant_source('SCHEME = "itms-services"\n')


def test_patch_replaces_the_code_pyinstaller_collects():
    module = compliance()
    pure = [("urllib.parse", urllib.parse.__file__, "PYMODULE")]
    cache: dict = {}
    module.patch_code_cache(pure, cache)
    assert "itms-services" not in repr(cache["urllib.parse"].co_consts)
    with pytest.raises(ValueError):
        module.patch_code_cache(pure, None)
    with pytest.raises(ValueError):
        module.patch_code_cache([], {})
    spec_text = (ROOT / "packaging" / "blackboard_sync_mas.spec").read_text(encoding="utf-8")
    assert spec_text.index("patch_code_cache(a.pure") < spec_text.index("PYZ(a.pure)")


def _bundle(path: Path, bundle_id: str) -> None:
    (path / "Contents" / "MacOS").mkdir(parents=True)
    info = {"CFBundleIdentifier": bundle_id, "CFBundleExecutable": "main"}
    (path / "Contents" / "Info.plist").write_bytes(plistlib.dumps(info))


def _profile(path: Path, bundle_id: str) -> Path:
    entitlements = {
        "com.apple.application-identifier": f"{TEAM}.{bundle_id}",
        "com.apple.developer.team-identifier": TEAM,
    }
    path.write_bytes(plistlib.dumps({"Entitlements": entitlements}))
    return path


def _sign(tmp_path: Path, identity: str, app_profile_id: str = APP_ID):
    """Run sign-mas.sh with stand-ins that record the entitlements each bundle is signed with."""
    app = tmp_path / "Test.app"
    appex = app / "Contents" / "PlugIns" / "Ext.appex"
    _bundle(app, APP_ID)
    _bundle(appex, f"{APP_ID}.SafariExtension")
    tools, signed = tmp_path / "tools", tmp_path / "signed"
    tools.mkdir()
    signed.mkdir()
    stubs = {
        # "security cms -D -i PROFILE": the fake profile is already a plain plist.
        "security": 'cat "$4"',
        "codesign": (
            'ent=""; while [ $# -gt 1 ]; do [ "$1" = --entitlements ] && ent="$2"; shift; done\n'
            f'[ -z "$ent" ] || cp "$ent" "{signed}/$(basename "$1").plist"'
        ),
    }
    for name, body in stubs.items():
        tool = tools / name
        tool.write_text(f"#!/bin/sh\n{body}\n")
        tool.chmod(0o755)
    result = subprocess.run(
        [
            shutil.which("sh"), str(ROOT / "scripts" / "sign-mas.sh"), str(app),
            "--app-identity", identity,
            "--provisioning-profile", str(_profile(tmp_path / "app.provisionprofile", app_profile_id)),
            "--extension-provisioning-profile",
            str(_profile(tmp_path / "ext.provisionprofile", f"{APP_ID}.SafariExtension")),
        ],
        env={**os.environ, "PATH": f"{tools}{os.pathsep}{os.environ['PATH']}"},
        capture_output=True,
        text=True,
    )
    entitlements = {p.stem: plistlib.loads(p.read_bytes()) for p in signed.glob("*.plist")}
    return result, entitlements


macos_only = pytest.mark.skipif(sys.platform != "darwin", reason="needs macOS PlistBuddy and xattr")


@macos_only
def test_distribution_signature_carries_the_profiles_identifiers(tmp_path):
    result, entitlements = _sign(tmp_path, "Apple Distribution: Test")
    assert result.returncode == 0, result.stderr
    for name, bundle_id in (("Test.app", APP_ID), ("Ext.appex", f"{APP_ID}.SafariExtension")):
        assert entitlements[name]["com.apple.application-identifier"] == f"{TEAM}.{bundle_id}"
        assert entitlements[name]["com.apple.developer.team-identifier"] == TEAM
        assert entitlements[name]["com.apple.security.app-sandbox"] is True
    assert entitlements["Test.app"]["com.apple.security.network.client"] is True


@macos_only
def test_ad_hoc_signature_claims_no_identifiers(tmp_path):
    result, entitlements = _sign(tmp_path, "-")
    assert result.returncode == 0, result.stderr
    assert "com.apple.application-identifier" not in entitlements["Test.app"]
    assert "com.apple.application-identifier" not in entitlements["Ext.appex"]


@macos_only
def test_a_profile_for_another_bundle_id_stops_signing(tmp_path):
    result, entitlements = _sign(tmp_path, "Apple Distribution: Test", app_profile_id="com.example.other")
    assert result.returncode != 0
    assert "com.example.other" in result.stderr
    assert "Test.app" not in entitlements

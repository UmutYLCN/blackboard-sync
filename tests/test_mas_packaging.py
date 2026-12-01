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
    (path / "Contents" / "MacOS" / path.stem).write_text("not a Mach-O file\n")
    info = {"CFBundleIdentifier": bundle_id, "CFBundleExecutable": path.stem}
    (path / "Contents" / "Info.plist").write_bytes(plistlib.dumps(info))


def _profile(path: Path, bundle_id: str) -> Path:
    entitlements = {
        "com.apple.application-identifier": f"{TEAM}.{bundle_id}",
        "com.apple.developer.team-identifier": TEAM,
    }
    path.write_bytes(plistlib.dumps({"Entitlements": entitlements}))
    return path


def _sign(
    tmp_path: Path,
    identity: str,
    app_profile_id: str = APP_ID,
    quarantined: tuple[str, ...] = (),
    appex_executable: str | None = None,
):
    """Run sign-mas.sh with stand-ins that record the entitlements each bundle is signed with.

    Profiles named in `quarantined` ("app", "ext") carry com.apple.quarantine, as a profile
    downloaded from the developer portal does.
    """
    app = tmp_path / "Test.app"
    appex = app / "Contents" / "PlugIns" / "Ext.appex"
    _bundle(app, APP_ID)
    _bundle(appex, f"{APP_ID}.SafariExtension")
    if appex_executable is not None:
        info_path = appex / "Contents" / "Info.plist"
        info = plistlib.loads(info_path.read_bytes())
        info["CFBundleExecutable"] = appex_executable
        info_path.write_bytes(plistlib.dumps(info))
    profiles = {
        "app": _profile(tmp_path / "app.provisionprofile", app_profile_id),
        "ext": _profile(tmp_path / "ext.provisionprofile", f"{APP_ID}.SafariExtension"),
    }
    for key in quarantined:
        subprocess.run(
            ["xattr", "-w", "com.apple.quarantine", "0081;5f5e1000;Safari;", str(profiles[key])],
            check=True,
        )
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
            "--provisioning-profile", str(profiles["app"]),
            "--extension-provisioning-profile", str(profiles["ext"]),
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


@macos_only
@pytest.mark.parametrize("quarantined", [("ext",), ("app",), ("app", "ext")])
def test_no_file_in_the_signed_bundle_keeps_the_quarantine_attribute(tmp_path, quarantined):
    result, _ = _sign(tmp_path, "Apple Distribution: Test", quarantined=quarantined)
    assert result.returncode == 0, result.stderr
    app = tmp_path / "Test.app"
    profiles = [app / "Contents" / "embedded.provisionprofile",
                app / "Contents" / "PlugIns" / "Ext.appex" / "Contents" / "embedded.provisionprofile"]
    assert all(profile.is_file() for profile in profiles)
    listing = subprocess.run(["xattr", "-lr", str(app)], capture_output=True, text=True).stdout
    assert "com.apple.quarantine" not in listing


@macos_only
def test_a_bundle_executable_that_is_not_the_bundle_name_stops_signing(tmp_path):
    result, entitlements = _sign(
        tmp_path, "Apple Distribution: Test", appex_executable="BlackboardSyncExtension"
    )
    assert result.returncode != 0
    assert "CFBundleExecutable" in result.stderr
    assert entitlements == {}


def _build_extension(tmp_path: Path):
    """Run build-safari-extension.sh with stand-ins for the compiler and image tools."""
    app = tmp_path / "Blackboard Sync.app"
    (app / "Contents" / "MacOS").mkdir(parents=True)
    info = {
        "CFBundleIdentifier": APP_ID,
        "CFBundleExecutable": "Blackboard Sync",
        "CFBundleShortVersionString": "2.0.0",
        "CFBundleVersion": "1",
        "LSMinimumSystemVersion": "13.0",
    }
    (app / "Contents" / "Info.plist").write_bytes(plistlib.dumps(info))
    (app / "Contents" / "MacOS" / "Blackboard Sync").write_text("main\n")
    tools, calls = tmp_path / "tools", tmp_path / "swiftc-calls"
    tools.mkdir()
    stubs = {
        # swiftc ... -module-name M ... -o OUT: record the arguments, write OUT.
        "swiftc": (
            f'printf "%s\\n" "$*" >> "{calls}"\n'
            'while [ $# -gt 0 ]; do [ "$1" = -o ] && out="$2"; shift; done\n'
            'echo slice > "$out"'
        ),
        "lipo": (
            '[ "$1" = -archs ] && { echo arm64; exit 0; }\n'
            'while [ $# -gt 0 ]; do [ "$1" = -output ] && out="$2"; shift; done\n'
            'echo binary > "$out"'
        ),
        "sips": 'while [ $# -gt 0 ]; do [ "$1" = --out ] && out="$2"; shift; done\necho png > "$out"',
    }
    for name, body in stubs.items():
        tool = tools / name
        tool.write_text(f"#!/bin/sh\n{body}\n")
        tool.chmod(0o755)
    result = subprocess.run(
        [shutil.which("sh"), str(ROOT / "scripts" / "build-safari-extension.sh"), str(app)],
        env={**os.environ, "PATH": f"{tools}{os.pathsep}{os.environ['PATH']}"},
        capture_output=True,
        text=True,
    )
    return result, app, calls


@macos_only
def test_extension_executable_is_named_after_its_bundle_directory(tmp_path):
    result, app, calls = _build_extension(tmp_path)
    assert result.returncode == 0, result.stderr
    appexes = list((app / "Contents" / "PlugIns").glob("*.appex"))
    assert [a.name for a in appexes] == ["Blackboard Sync Extension.appex"]
    info = plistlib.loads((appexes[0] / "Contents" / "Info.plist").read_bytes())
    # App Store validation (90362): CFBundleExecutable is the directory name minus ".appex".
    assert info["CFBundleExecutable"] == appexes[0].stem
    assert (appexes[0] / "Contents" / "MacOS" / info["CFBundleExecutable"]).is_file()
    assert [p.name for p in (appexes[0] / "Contents" / "MacOS").iterdir()] == [appexes[0].stem]


@macos_only
def test_extension_module_name_stays_an_identifier_and_the_handler_class_resolves(tmp_path):
    result, app, calls = _build_extension(tmp_path)
    assert result.returncode == 0, result.stderr
    arguments = calls.read_text().split()
    module = arguments[arguments.index("-module-name") + 1]
    assert module.isidentifier()
    info = plistlib.loads(
        (app / "Contents" / "PlugIns" / "Blackboard Sync Extension.appex" / "Contents" / "Info.plist").read_bytes()
    )
    principal = info["NSExtension"]["NSExtensionPrincipalClass"]
    # An @objc(Name) class is found by Name whatever the module is called.
    source = (ROOT / "packaging" / "safari-extension" / "SafariWebExtensionHandler.swift").read_text()
    assert f"@objc({principal})" in source

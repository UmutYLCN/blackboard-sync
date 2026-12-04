#!/usr/bin/env python3
"""Point site/releases.json's macOS entry at a newly published GitHub release.

Used by .github/workflows/release-manifest.yml. Standard library only.

    update-releases-manifest.py --manifest site/releases.json --release release.json

``release.json`` is the GitHub release object (``gh release view --json
tagName,publishedAt,isPrerelease,isDraft,url,assets``, or the REST API shape). The manifest
changes only when the release is public, carries a ``.dmg`` asset, is newer than the manifest's
current .dmg, and macOS is still distributed as a .dmg (a store entry is never overwritten).
Prints ``updated <version>`` or ``unchanged: <reason>``; exits 0 in both cases.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

APP = "blackboard-sync"
DOWNLOAD_PREFIX = "https://github.com/UmutYLCN/blackboard-sync/releases/download/"
PAGE_PREFIX = "https://github.com/UmutYLCN/blackboard-sync/releases/"
VERSION = re.compile(r"v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})")


def parse_version(text: str) -> tuple[int, int, int] | None:
    match = VERSION.fullmatch(text or "")
    return tuple(int(part) for part in match.groups()) if match else None


def update(manifest: dict, release: dict) -> tuple[bool, str]:
    """Apply ``release`` to ``manifest`` in place; returns (changed, message)."""
    if release.get("isDraft") or release.get("draft") or release.get("isPrerelease") or release.get("prerelease"):
        return False, "draft or pre-release"
    tag = release.get("tagName") or release.get("tag_name") or ""
    version = parse_version(tag)
    if version is None:
        return False, f"tag {tag!r} is not vX.Y.Z"
    assets = release.get("assets") or []
    dmgs = [
        a for a in assets
        if isinstance(a, dict) and str(a.get("name", "")).lower().endswith(".dmg")
        and str(a.get("url") or a.get("browser_download_url") or "").startswith(DOWNLOAD_PREFIX)
    ]
    if not dmgs:
        return False, "no .dmg asset"
    macos = manifest.setdefault("apps", {}).setdefault(APP, {}).get("macos") or {}
    if macos.get("distribution") not in (None, "dmg"):
        return False, f"macOS is distributed as {macos.get('distribution')}, not a .dmg"
    current = parse_version(macos.get("version") or "")
    if current is not None and version <= current:
        return False, f"{tag} is not newer than {macos.get('version')}"
    asset = dmgs[0]
    text_version = ".".join(map(str, version))
    published = str(release.get("publishedAt") or release.get("published_at") or "")[:10]
    page = str(release.get("url") or release.get("html_url") or "")
    manifest["apps"][APP]["macos"] = {
        "distribution": "dmg",
        "version": text_version,
        "url": asset.get("url") or asset.get("browser_download_url"),
        "page": page if page.startswith(PAGE_PREFIX) else f"{PAGE_PREFIX}tag/v{text_version}",
        "date": published if re.fullmatch(r"\d{4}-\d{2}-\d{2}", published) else None,
    }
    return True, text_version


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--release", type=Path, required=True)
    args = parser.parse_args(argv)
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    release = json.loads(args.release.read_text(encoding="utf-8"))
    changed, message = update(manifest, release)
    if not changed:
        print(f"unchanged: {message}")
        return 0
    args.manifest.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"updated {message}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

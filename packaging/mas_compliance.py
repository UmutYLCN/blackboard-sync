"""Build-only: keep the string App Review rejects out of the Mac App Store build.

CPython's ``urllib.parse`` lists the ``itms-services`` URL scheme, and Apple has
rejected apps that ship it (Python 3.13 added ``--with-app-store-compliance`` for
this, python/cpython#120522). The app never parses such an address.
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterable, MutableMapping

REJECTED = "itms-services"
MODULE = "urllib.parse"


def compliant_source(source: str) -> str:
    """``urllib.parse``'s source without the rejected scheme; fails if it stays in."""
    patched = source.replace(f", '{REJECTED}'", "")
    if REJECTED in patched:
        raise ValueError(f"{MODULE} still contains {REJECTED!r}; update packaging/mas_compliance.py.")
    return patched


def patch_code_cache(pure: Iterable[tuple[str, str, str]], code_cache: MutableMapping | None) -> None:
    """Swap the compiled ``urllib.parse`` that PyInstaller's ``PYZ(pure)`` will collect."""
    if code_cache is None:
        raise ValueError("PyInstaller has no code cache to patch (was the build run with optimization?).")
    path = next((src for name, src, _ in pure if name == MODULE), None)
    if path is None:
        raise ValueError(f"{MODULE} is not among the modules PyInstaller collects.")
    source = compliant_source(Path(path).read_text(encoding="utf-8"))
    code_cache[MODULE] = compile(source, path, "exec", dont_inherit=True, optimize=0)

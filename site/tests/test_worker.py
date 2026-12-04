"""Unit tests for the Cloudflare Worker: download links, releases manifest, update checks, stats page."""
import subprocess
from pathlib import Path

import pytest

TESTS = Path(__file__).parent


@pytest.mark.parametrize("script", sorted(TESTS.glob("*.test.js")), ids=lambda path: path.name)
def test_worker_scripts(script):
    result = subprocess.run(
        ["node", "--test", str(script)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"Worker tests failed:\n{result.stdout}\n{result.stderr}"

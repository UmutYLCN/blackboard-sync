"""The Mac App Store build's AI helper script: what it starts, where, and what it refuses.

The script runs for real under zsh, with a fake ``open`` that records its arguments, a fake
login shell and fake tools; ``NSUserUnixTask`` itself is not involved.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from blackboard_sync import ai_launcher, mas_ai_helper

pytestmark = pytest.mark.skipif(shutil.which("zsh") is None, reason="the helper is a zsh script")


@pytest.fixture
def helper(tmp_path):
    record = tmp_path / "open-args"
    fake_open = tmp_path / "fake-open"
    # One argument per line; the .command file's text after the arguments.
    fake_open.write_text(f"""#!/bin/sh
: > {record}
for a in "$@"; do printf '%s\\n' "$a" >> {record}; done
for a in "$@"; do case "$a" in *.command) cat "$a" > {record}.command;; esac; done
[ -z "$FAIL_OPEN" ] || {{ echo "LSOpen failed -10814" >&2; exit 1; }}
""")
    fake_open.chmod(0o755)
    script = tmp_path / "helper.sh"
    script.write_text(mas_ai_helper.script_text(str(fake_open)))
    script.chmod(0o755)
    home = tmp_path / "home"
    (home / ".local" / "bin").mkdir(parents=True)
    shell = tmp_path / "login-shell"  # answers ``-lic "command -v ..."`` from FAKE_PATH only
    shell.write_text('#!/bin/sh\nPATH="$FAKE_PATH" ; eval "$2"\n')
    shell.chmod(0o755)
    tmp = tmp_path / "tmp"
    tmp.mkdir()

    def run(*args, **env):
        environment = {"HOME": str(home), "SHELL": str(shell), "PATH": "/usr/bin:/bin", "TMPDIR": str(tmp),
                       "FAKE_PATH": str(tmp_path / "nowhere"), **env}
        out = subprocess.run([str(script), *args], capture_output=True, text=True, env=environment, timeout=30)
        return mas_ai_helper.parse_run(out.stdout)

    def opened():
        return record.read_text().splitlines(), (Path(f"{record}.command").read_text()
                                                  if Path(f"{record}.command").exists() else "")

    run.home, run.opened, run.tmp = home, opened, tmp
    return run


def _tool(folder: Path, name: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    program = folder / name
    program.write_text('#!/bin/sh\necho "ran $0 [$*] in $(pwd)"\n[ -z "$1" ] || exit 7\n')
    program.chmod(0o755)
    return program


def test_check_and_tools_list_what_the_login_shell_and_install_folders_have(helper, tmp_path):
    assert helper("check").status == "ready"
    claude = _tool(helper.home / ".local" / "bin", "claude")
    codex = _tool(tmp_path / "shell-bin", "codex")  # only on the login shell's PATH
    _tool(helper.home / ".nvm" / "versions" / "node" / "v9.0.0" / "bin", "gemini")
    newest = _tool(helper.home / ".nvm" / "versions" / "node" / "v22.1.0" / "bin", "gemini")
    run = helper("tools", FAKE_PATH=str(tmp_path / "shell-bin"))
    assert run.status == "listed"
    assert mas_ai_helper.parse_tools(run) == {"claude": claude, "codex": codex, "gemini": newest}


@pytest.mark.parametrize("terminal, expected", [
    ("terminal", ["-b", "com.apple.Terminal", "<script>"]),
    ("iterm2", ["-b", "com.googlecode.iterm2", "<script>"]),
    ("kitty", ["-nb", "net.kovidgoyal.kitty", "--args", "--directory", "<folder>", "/bin/zsh", "-ilc", "<exec>"]),
    ("ghostty", ["-nb", "com.mitchellh.ghostty", "--args", "--working-directory=<folder>", "-e", "/bin/zsh", "-ilc",
                 "<exec>"]),
    ("wezterm", ["-nb", "com.github.wez.wezterm", "--args", "start", "--cwd", "<folder>", "--", "/bin/zsh", "-ilc",
                 "<exec>"]),
    ("alacritty", ["-nb", "org.alacritty", "--args", "--working-directory", "<folder>", "-e", "/bin/zsh", "-ilc",
                   "<exec>"]),
])
def test_open_starts_the_tool_in_the_folder_in_each_terminal(helper, tmp_path, terminal, expected):
    _tool(helper.home / ".local" / "bin", "claude")
    folder = tmp_path / "University" / "2026-2027 Güz 'x' $HOME `id`"
    folder.mkdir(parents=True)
    assert helper("open", terminal, str(folder), "claude", "0", "notice").status == "opened"
    args, command = helper.opened()
    script = next(arg for arg in args if arg.endswith(".command")) if "<script>" in expected else ""
    if not script:
        script = args[-1].removeprefix("exec ").strip("'")
    shown = [arg.replace(str(folder), "<folder>") for arg in args]
    shown = ["<script>" if arg == script else "<exec>" if arg.startswith("exec ") else arg for arg in shown]
    assert shown == expected
    assert Path(script).parent.parent == helper.tmp


def test_the_command_file_goes_to_the_folder_and_resumes_with_a_fallback(helper, tmp_path):
    claude = _tool(helper.home / ".local" / "bin", "claude")
    folder = tmp_path / "Term 'with' quotes"
    folder.mkdir()
    assert helper("open", "terminal", str(folder), "claude", "1", "No 'earlier' session").status == "opened"
    _args, command = helper.opened()
    run = subprocess.run(["/bin/zsh", "-f", "-c", command], capture_output=True, text=True, timeout=30)
    resumed, notice, fresh = run.stdout.splitlines()
    assert resumed == f"ran {claude} [--continue] in {folder}"
    assert notice == "No 'earlier' session"
    assert fresh == f"ran {claude} [] in {folder}"
    script_dir = next(line for line in command.splitlines() if line.startswith("rm -rf"))
    assert "bbsync-ai." in script_dir  # it removes itself

    codex = _tool(helper.home / ".local" / "bin", "codex")
    helper("open", "terminal", str(folder), "codex", "1", "x")
    assert f"{shlex_quote(codex)} 'resume' '--last'" in helper.opened()[1]
    helper("open", "terminal", str(folder), "codex", "0", "x")
    assert helper.opened()[1].splitlines()[-1].startswith(f"exec {shlex_quote(codex)}")


def shlex_quote(path: Path) -> str:
    return f"'{path}'"


def test_open_refuses_what_is_not_on_its_list(helper, tmp_path):
    _tool(helper.home / ".local" / "bin", "claude")
    assert helper("open", "warp", str(tmp_path), "claude", "0", "x").status == "refused"
    assert helper("open", "terminal", str(tmp_path), "rm", "0", "x").status == "refused"
    assert helper("open", "terminal", str(tmp_path), "claude; id", "0", "x").status == "refused"
    assert helper("open", "terminal", str(tmp_path / "gone"), "claude", "0", "x").status == "no-folder"
    assert helper("rm", "-rf", "/").status == "refused"
    missing = helper("open", "terminal", str(tmp_path), "gemini", "0", "x")
    assert (missing.status, missing.detail) == ("missing", "gemini")
    failed = helper("open", "terminal", str(tmp_path), "claude", "0", "x", FAIL_OPEN="1")
    assert failed.status == "failed" and "LSOpen failed -10814" in failed.detail
    assert list(helper.tmp.iterdir()) == []  # the failed launch's script is gone


def test_the_script_knows_every_tool_and_terminal():
    text = mas_ai_helper.script_text()
    assert text.startswith("#!/bin/zsh -f\n# Blackboard Sync AI launcher helper, version ")
    for key, tool in ai_launcher.TOOLS.items():
        assert f"{key}) resume_args=({' '.join(tool.resume)});" in text
    assert set(mas_ai_helper.TERMINAL_BUNDLES) == set(ai_launcher.MACOS_AI_TERMINALS)
    assert mas_ai_helper.script_text() == text  # the same text each time: it is how an old one is found


def test_install_only_into_the_scripts_folder_and_state(tmp_path):
    scripts = tmp_path / "Application Scripts" / "io.example"
    scripts.mkdir(parents=True)
    helper = mas_ai_helper.Helper(scripts)
    assert helper.state() is mas_ai_helper.State.MISSING
    assert helper.install(tmp_path) != ""
    assert not (tmp_path / mas_ai_helper.HELPER_NAME).exists()
    assert helper.install(scripts) == ""
    installed = scripts / mas_ai_helper.HELPER_NAME
    assert installed.read_text() == mas_ai_helper.script_text() and os.access(installed, os.X_OK)
    assert helper.state() is mas_ai_helper.State.READY
    installed.write_text(installed.read_text().replace("version", "version 0"))  # an older app's
    assert helper.state() is mas_ai_helper.State.MISSING
    assert helper.install(scripts) == "" and helper.state() is mas_ai_helper.State.READY
    assert sorted(path.name for path in scripts.iterdir()) == [mas_ai_helper.HELPER_NAME]


def test_the_permission_panel_stays_on_the_scripts_folder(tmp_path, monkeypatch):
    nsurl = SimpleNamespace(fileURLWithPath_isDirectory_=lambda path, _is_dir: path)
    monkeypatch.setitem(sys.modules, "Foundation", SimpleNamespace(NSURL=nsurl))
    shown: list[str] = []
    panel = SimpleNamespace(setDirectoryURL_=shown.append)
    for url in (None, SimpleNamespace(path=lambda: str(tmp_path))):
        mas_ai_helper._keep_in_folder(panel, url, tmp_path)
    assert shown == []
    mas_ai_helper._keep_in_folder(panel, SimpleNamespace(path=lambda: str(tmp_path.parent)), tmp_path)
    assert shown == [str(tmp_path)]


def test_parse_run():
    assert mas_ai_helper.parse_run("noise\nbbsync-ai failed open went wrong\n") == mas_ai_helper.Run(
        "failed", "open went wrong", ("noise", "bbsync-ai failed open went wrong"))
    assert mas_ai_helper.parse_run("").error

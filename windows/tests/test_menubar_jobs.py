import io
import json
import os
import plistlib
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from blackboard_sync import runtime
from blackboard_sync.config import Config
from blackboard_sync.menubar import app, jobs, launchagent
from blackboard_sync.menubar.model import Icon
from blackboard_sync.settings import Settings, save_settings

from .conftest import assert_owner_only

NOW = datetime(2026, 10, 3, 12, 0, tzinfo=timezone.utc)
# Absolute on every OS ("/Users/..." has no drive letter on Windows).
SETTINGS = Settings(base_url="https://bb.example.edu", dest=Path(os.path.abspath("/Users/student/University")))


def fake_runner(returncode=0, stdout="", stderr="", raises=None):
    calls = []

    def run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        if raises:
            raise raises
        return subprocess.CompletedProcess(cmd, returncode, stdout, stderr)

    run.calls = calls
    return run


def test_sync_runs_the_cli_json_mode():
    runner = fake_runner(stdout=json.dumps({"status": "ok", "courses": []}))
    result = jobs.run_sync("sync", SETTINGS, runner=runner, now=lambda: NOW)
    cmd, kwargs = runner.calls[0]
    assert cmd == [
        sys.executable, "-m", "blackboard_sync",
        "--base-url", "https://bb.example.edu", "sync", "--json", "--dest", str(SETTINGS.dest),
        "--confirm-first",
    ]
    assert kwargs["capture_output"] and kwargs["stdin"] == subprocess.DEVNULL
    assert result.status == "ok" and result.finished_at == NOW


def test_sync_respects_cli_exit_codes():
    assert jobs.run_sync("sync", SETTINGS, fake_runner(returncode=3), lambda: NOW).status == "login_required"
    assert jobs.run_sync("sync", SETTINGS, fake_runner(returncode=4), lambda: NOW).status == "locked"


def test_hung_sync_becomes_an_error():
    runner = fake_runner(raises=subprocess.TimeoutExpired("x", 1))
    assert jobs.run_sync("sync", SETTINGS, runner=runner, now=lambda: NOW).status == "error"


def test_login_result():
    runner = fake_runner(returncode=0)
    assert jobs.run_login(SETTINGS, runner) == (True, "")
    assert runner.calls[0][0][-3:] == ["--base-url", "https://bb.example.edu", "login"]
    assert jobs.run_login(SETTINGS, fake_runner(returncode=1, stderr="Error: The browser did not start.\n")) == (
        False,
        "Error: The browser did not start.",
    )


def test_login_method_is_the_browser_or_the_app_window(tmp_path, monkeypatch):
    from blackboard_sync import login as login_mod

    monkeypatch.setattr(login_mod, "APP_DIRS", [tmp_path])
    assert jobs.login_method(platform="darwin") == "inapp"
    (tmp_path / "Vivaldi.app").mkdir()
    assert jobs.login_method(platform="darwin") == "Vivaldi"


def test_model_is_restored_from_last_run_and_saved_state(tmp_path):
    config = Config(data_dir=tmp_path / "data", dest=tmp_path / "University")
    config.ensure_data_dir()
    folder = "2026-2027 Güz/CSE303 Algorithm Analysis"
    config.last_run_file.write_text(
        json.dumps(
            {
                "status": "login_required",
                "finished_at": "2026-10-03T11:00:00+00:00",
                "courses": [],
            }
        )
    )
    model = jobs.load_model(config, NOW, autostart=False)
    assert model.icon() == Icon.EXPIRED and model.recent == []

    # First start after a terminal sync: its new files seed "Recent downloads".
    config.last_run_file.write_text(
        json.dumps(
            {
                "status": "ok",
                "finished_at": "2026-10-03T11:00:00+00:00",
                "courses": [{"code": "CSE303", "folder": folder, "new_files": [f"{folder}/a.pdf"]}],
            }
        )
    )
    model = jobs.load_model(config, NOW, autostart=True)
    assert [r.path for r in model.recent] == [f"{folder}/a.pdf"]
    assert model.autostart is True

    model.login_prompted = True
    jobs.save_model(config, model)
    assert_owner_only(jobs.menubar_state_file(config))
    restored = jobs.load_model(config, NOW, autostart=False)
    assert restored.login_prompted is True
    assert [r.path for r in restored.recent] == [f"{folder}/a.pdf"]


def test_legacy_google_calendar_state_is_ignored(tmp_path):
    config = Config(data_dir=tmp_path / "data", dest=tmp_path / "University")
    config.ensure_data_dir()
    state_file = jobs.menubar_state_file(config)
    original = json.dumps({
        "login_prompted": True,
        "calendar": {"connected": True, "last_sync": "2026-10-18T12:05:00+00:00", "last_error": None,
                     "needs_reconnect": False},
        "calendar_busy": "sync",
        "paused": True,
    }).encode("utf-8")
    state_file.write_bytes(original)
    leftovers = [config.data_dir / name for name in (
        "google-calendar.json", "google-calendar-events.json", "google-calendar-target.json", "google-token.json",
    )]
    for path in leftovers:
        path.write_bytes(b"{not json")
    model = jobs.load_model(config, NOW, autostart=False)
    assert model.login_prompted is True and model.paused is True
    assert not hasattr(model, "calendar") and not hasattr(model, "calendar_busy")
    assert state_file.read_bytes() == original
    assert all(path.read_bytes() == b"{not json" for path in leftovers)


def test_dry_run_summary_is_ignored(tmp_path):
    config = Config(data_dir=tmp_path)
    config.last_run_file.write_text(json.dumps({"status": "ok", "dry_run": True}))
    assert jobs.load_last_run(config) is None


def test_only_one_app_instance(tmp_path):
    config = Config(data_dir=tmp_path)
    first = jobs.single_instance(config)
    assert first is not None
    assert jobs.single_instance(config) is None
    first.close()
    assert jobs.single_instance(config) is not None


def test_launch_agent_install_and_remove(tmp_path):
    agents = tmp_path / "LaunchAgents"
    assert not launchagent.is_installed(agents)
    path = launchagent.install(tmp_path / "menubar.log", agents_dir=agents, python="/repo/.venv/bin/python")
    assert launchagent.is_installed(agents)
    plist = plistlib.loads(path.read_bytes())
    assert plist["Label"] == launchagent.LABEL
    assert plist["AssociatedBundleIdentifiers"] == ["io.github.umutylcn.blackboard-sync"]
    # Started at login the app stays in the menu bar: no window.
    assert plist["ProgramArguments"] == ["/repo/.venv/bin/python", "-m", "blackboard_sync.menubar", "--background"]
    assert plist["RunAtLoad"] is True
    assert plist["KeepAlive"] == {"SuccessfulExit": False}
    assert launchagent.remove(agents) is True
    assert not launchagent.is_installed(agents)
    assert launchagent.remove(agents) is False


def test_launch_agent_keeps_custom_settings():
    plist = launchagent.build_plist(
        ["/py"], Path("/log"), env={"BBSYNC_DEST": "/University", "HOME": "/Users/x"}
    )
    assert plist["EnvironmentVariables"] == {"BBSYNC_DEST": "/University"}
    assert "EnvironmentVariables" not in launchagent.build_plist(["/py"], Path("/log"), env={})


def test_frozen_app_reinvokes_its_own_executable(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", "/Applications/Blackboard Sync.app/Contents/MacOS/Blackboard Sync")
    exe = sys.executable
    assert jobs.cli_command("sync", "--json") == [exe, "sync", "--json"]
    assert runtime.menubar_command() == [exe]
    plist = launchagent.build_plist(runtime.menubar_command(), Path("/log"), env={})
    assert plist["ProgramArguments"] == [exe]
    assert plist["AssociatedBundleIdentifiers"] == ["io.github.umutylcn.blackboard-sync"]


def test_frozen_login_item_starts_the_app_in_the_background(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", "/Applications/Blackboard Sync.app/Contents/MacOS/Blackboard Sync")
    path = launchagent.install(tmp_path / "menubar.log", agents_dir=tmp_path / "LaunchAgents")
    assert plistlib.loads(path.read_bytes())["ProgramArguments"] == [sys.executable, "--background"]


def start_menubar(monkeypatch, config, agents, argv=(), running=False):
    """Run the real startup path without AppKit or a GUI event loop.

    Returns whether the app was told to open its main window (None: it did not
    start, another copy runs) and the window requests sent to that copy.
    """
    monkeypatch.setattr(app.Config, "from_env", lambda: config)
    monkeypatch.setattr(app.jobs, "single_instance",
                        lambda config: None if running else SimpleNamespace(close=lambda: None))
    monkeypatch.setattr(app.launchagent, "is_installed", lambda: launchagent.plist_path(agents).is_file())
    install = launchagent.install
    monkeypatch.setattr(app.launchagent, "install", lambda log_file: install(log_file, agents_dir=agents))
    monkeypatch.setitem(sys.modules, "AppKit", SimpleNamespace(
        NSApplication=SimpleNamespace(sharedApplication=lambda: SimpleNamespace(
            setActivationPolicy_=lambda policy: None)),
        NSApplicationActivationPolicyAccessory=1,
    ))
    shown, requests = [], []
    monkeypatch.setattr(app, "build_app", lambda config, show_window=False: shown.append(show_window) or
                        SimpleNamespace(settings=SETTINGS, run=lambda: None))
    monkeypatch.setattr(app, "request_window", requests.append)
    assert app.main(list(argv)) == 0
    return (shown[0] if shown else None), requests


def test_launch_agent_startup_upgrades_old_plist(tmp_path, monkeypatch):
    config = Config(data_dir=tmp_path / "data")
    agents = tmp_path / "LaunchAgents"
    path = launchagent.install(jobs.log_file(config), agents_dir=agents)
    old = plistlib.loads(path.read_bytes())
    # Written by an older version: no bundle association and no --background,
    # so the next login would open the main window.
    del old["AssociatedBundleIdentifiers"]
    old["ProgramArguments"] = old["ProgramArguments"][:-1]
    path.write_bytes(plistlib.dumps(old))

    start_menubar(monkeypatch, config, agents)

    expected = launchagent.build_plist([*runtime.menubar_command(), "--background"], jobs.log_file(config))
    assert plistlib.loads(path.read_bytes()) == expected
    assert expected["ProgramArguments"][-1] == "--background"
    assert path.is_file()
    assert not path.with_suffix(".plist.tmp").exists()


def test_launch_agent_startup_leaves_identical_plist_alone(tmp_path, monkeypatch):
    config = Config(data_dir=tmp_path / "data")
    agents = tmp_path / "LaunchAgents"
    path = launchagent.install(jobs.log_file(config), agents_dir=agents)
    before = path.stat()

    def unexpected_replace(*args):
        raise AssertionError("An identical plist must not be replaced")

    monkeypatch.setattr(launchagent.os, "replace", unexpected_replace)
    start_menubar(monkeypatch, config, agents)

    assert path.stat().st_mtime_ns == before.st_mtime_ns


def test_launch_agent_startup_keeps_autostart_off(tmp_path, monkeypatch):
    config = Config(data_dir=tmp_path / "data")
    agents = tmp_path / "LaunchAgents"

    start_menubar(monkeypatch, config, agents)

    assert not launchagent.plist_path(agents).exists()
    assert not agents.exists()


def test_opening_the_app_shows_the_main_window_but_login_start_stays_quiet(tmp_path, monkeypatch):
    config = Config(data_dir=tmp_path / "data")
    agents = tmp_path / "LaunchAgents"
    # The very first launch always shows it, even from a login item.
    assert start_menubar(monkeypatch, config, agents, ["--background"]) == (True, [])
    save_settings(config.data_dir, SETTINGS)
    # Applications, Launchpad, Finder or a terminal: the window.
    assert start_menubar(monkeypatch, config, agents) == (True, [])
    # At login: the menu bar icon only.
    assert start_menubar(monkeypatch, config, agents, ["--background"]) == (False, [])


def test_a_second_start_asks_the_running_copy_to_show_its_window(tmp_path, monkeypatch):
    config = Config(data_dir=tmp_path / "data")
    agents = tmp_path / "LaunchAgents"
    assert start_menubar(monkeypatch, config, agents, running=True) == (None, [config])
    # A second start at login (say, a stale login item) stays quiet.
    assert start_menubar(monkeypatch, config, agents, ["--background"], running=True) == (None, [])


def test_saved_settings_decide_what_the_app_syncs(tmp_path):
    config = Config(base_url="https://env.example.edu", data_dir=tmp_path / "data", dest=tmp_path / "University")
    assert jobs.saved_settings(config) is None
    assert jobs.effective_settings(config) == Settings("https://env.example.edu", tmp_path / "University")
    assert jobs.load_model(config, NOW, autostart=False).configured is False

    save_settings(config.data_dir, SETTINGS)
    assert jobs.effective_settings(config) == SETTINGS
    model = jobs.load_model(config, NOW, autostart=False)
    assert model.configured is True and model.dest == SETTINGS.dest


def test_packaged_app_runs_cli_when_the_school_comes_first(monkeypatch):
    import importlib.util

    path = Path(__file__).parent.parent / "packaging" / "app_entry.py"
    spec = importlib.util.spec_from_file_location("app_entry", path)
    app_entry = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(app_entry)
    called = []
    monkeypatch.setattr("blackboard_sync.cli.main", lambda args: called.append(("cli", args)) or 0)
    monkeypatch.setattr("blackboard_sync.menubar.app.main", lambda args: called.append(("menubar", args)) or 0)
    for args in (["--base-url", "https://bb.example.edu", "login"], ["--base-url=https://x.edu", "sync"], ["sync"], ["notebooklm", "status"]):
        monkeypatch.setattr(sys, "argv", ["Blackboard Sync", *args])
        app_entry.main()
    monkeypatch.setattr("blackboard_sync.windows.startup.run", lambda args: called.append(("tray", args)) or 0)
    monkeypatch.setattr(sys, "argv", ["Blackboard Sync", "--detach"])
    monkeypatch.setattr(sys, "platform", "darwin")
    app_entry.main()
    monkeypatch.setattr(sys, "platform", "win32")
    app_entry.main()
    assert [kind for kind, _ in called] == ["cli", "cli", "cli", "cli", "menubar", "tray"]


def test_session_evidence_and_logout_preserve_files(config):
    from blackboard_sync.session import save_session
    config.ensure_data_dir()
    config.dest.mkdir(parents=True, exist_ok=True)
    downloaded = config.dest / "lecture.pdf"
    downloaded.write_bytes(b"downloaded")
    config.state_file.write_text('{"keep": true}')
    save_session(config.session_file, config.base_url,
                 [{"name": "auth", "value": "test", "domain": "blackboard.example.edu"}],
                 {"id": "1", "userName": "ada", "name": {"given": "Ada", "family": "Student"}})
    model = jobs.load_model(config, NOW, False)
    assert model.menu(NOW).entries[0].title == "✓ Ada Student · not synced yet"
    jobs.logout(config)
    jobs.refresh_session(config, model, jobs.effective_settings(config))
    assert model.menu(NOW).entries[0].action == "login"
    assert not config.session_file.exists()
    assert downloaded.read_bytes() == b"downloaded"
    assert config.state_file.read_text() == '{"keep": true}'
    jobs.logout(config)  # already removed


def test_courses_and_expiry_survive_restart_after_error(config):
    from blackboard_sync.menubar.model import CourseChange, RunOutcome
    model = jobs.load_model(config, NOW, False)
    model.courses = [CourseChange("CSE303", "course", {"new_files": 2}, [])]
    model.finish_sync(RunOutcome("login_required", finished_at=NOW), NOW)
    model.finish_sync(RunOutcome("error", finished_at=NOW), NOW)
    jobs.save_model(config, model)
    restored = jobs.load_model(config, NOW, False)
    assert restored.courses == model.courses
    assert restored.menu(NOW).entries[0].warning


def test_unexpected_exception_in_a_sync_worker_still_clears_busy(monkeypatch):
    from blackboard_sync.menubar.model import AppModel

    def boom(*args, **kwargs):
        raise ValueError("unexpected")

    monkeypatch.setattr(jobs, "run_sync", boom)
    model = AppModel(SETTINGS.dest, NOW)
    assert model.begin("sync")
    outcome = jobs.run_sync_guarded("sync", SETTINGS)
    assert outcome.status == "error" and "unexpected" in outcome.message
    model.finish_sync(outcome, NOW)
    assert model.busy is None
    assert model.begin("sync")  # the next job can start


def test_unexpected_exception_in_a_login_worker_still_clears_busy(monkeypatch):
    from blackboard_sync.menubar.model import AppModel

    def boom(*args, **kwargs):
        raise ValueError("unexpected")

    monkeypatch.setattr(jobs, "run_login", boom)
    model = AppModel(SETTINGS.dest, NOW)
    assert model.begin("login")
    ok, message = jobs.run_login_guarded(SETTINGS)
    assert not ok and "unexpected" in message
    model.finish_login(ok, message, NOW)
    assert model.busy is None


# -- the NotebookLM child -------------------------------------------------------------------------
class FakeChild:
    def __init__(self, lines, returncode=0):
        self.stdout = iter(lines)
        self.returncode = returncode
        self.terminated = False
        self.killed = False

    def poll(self):
        return None

    def wait(self):
        return self.returncode

    def terminate(self):
        self.terminated = True

    def kill(self):
        self.killed = True


def notebooklm_config(tmp_path):
    from blackboard_sync.notebooklm import store

    config = Config(dest=tmp_path / "dest", data_dir=tmp_path / "data")
    config.notebooklm_dir.mkdir(parents=True)
    store.session_file(config).write_text("{}")
    return config


def test_notebooklm_child_arguments():
    settings = Settings(base_url="https://bb.example.edu", dest=Path("/tmp/dest"))
    assert jobs.notebooklm_arguments("connect", settings) == ["notebooklm", "login"]
    assert jobs.notebooklm_arguments("sync", settings) == ["notebooklm", "sync", "--dest", str(settings.dest)]
    assert jobs.notebooklm_arguments("sync", settings, auto=True)[-1] == "--auto"


def test_the_log_reaches_its_file_when_started_outside_the_login_item(tmp_path, monkeypatch):
    import logging

    config = notebooklm_config(tmp_path)
    root = logging.getLogger()
    before = list(root.handlers)
    monkeypatch.setattr(jobs.sys, "stderr", io.StringIO())  # no file behind it, as in the Finder
    try:
        jobs.log_to_file(config)
        added = [handler for handler in root.handlers if handler not in before]
        assert len(added) == 1 and Path(added[0].baseFilename) == jobs.log_file(config)
    finally:
        for handler in root.handlers[:]:
            if handler not in before:
                root.removeHandler(handler)
                handler.close()


def test_the_login_item_does_not_log_each_line_twice(tmp_path, monkeypatch):
    import logging

    config = notebooklm_config(tmp_path)
    config.ensure_data_dir()
    root = logging.getLogger()
    before = list(root.handlers)
    with open(jobs.log_file(config), "a") as out:
        monkeypatch.setattr(jobs.sys, "stderr", out)
        jobs.log_to_file(config)
    assert root.handlers == before


def test_a_failed_connect_reports_how_it_ended(tmp_path):
    config = notebooklm_config(tmp_path)
    lines = ['{"event": "result", "connected": false, "outcome": "timeout", "message": "Out of time."}\n']

    status = jobs.run_notebooklm(config, "connect", Settings(base_url="https://b.edu", dest=Path("/d")),
                                 popen=lambda *a, **k: FakeChild(lines), child=jobs.NotebookLMChild())

    assert status.outcome == "timeout" and status.error and status.message == "Out of time."


def test_a_connect_that_worked_reports_it(tmp_path):
    config = notebooklm_config(tmp_path)
    lines = ['{"event": "sign_in", "step": "verify"}\n', '{"event": "result", "outcome": "connected", "message": ""}\n']

    status = jobs.run_notebooklm(config, "connect", Settings(base_url="https://b.edu", dest=Path("/d")),
                                 popen=lambda *a, **k: FakeChild(lines), child=jobs.NotebookLMChild())

    assert status.outcome == "connected" and not status.error


def test_a_connect_child_that_died_is_an_outcome_too(tmp_path):
    config = notebooklm_config(tmp_path)

    status = jobs.run_notebooklm(config, "connect", Settings(base_url="https://b.edu", dest=Path("/d")),
                                 popen=lambda *a, **k: FakeChild(["Traceback: boom\n"]), child=jobs.NotebookLMChild())

    assert status.outcome == "error" and status.error and "boom" in status.message


def test_run_notebooklm_passes_events_on_and_reads_the_saved_result(tmp_path):
    from blackboard_sync.notebooklm import store

    config = notebooklm_config(tmp_path)
    store.save_last_run(config, {"status": "ok", "added": 2})
    events = []
    calls = []
    lines = ['{"event": "planning"}\n', 'warning from the library\n',
             '{"event": "progress", "done": 1, "total": 2, "course": "C"}\n',
             '{"event": "result", "status": "ok"}\n']

    def popen(command, **options):
        calls.append((command, options))
        return FakeChild(lines)

    status = jobs.run_notebooklm(config, "sync", Settings(base_url="https://b.edu", dest=Path("/d")), auto=True,
                                 on_event=events.append, popen=popen, child=jobs.NotebookLMChild())

    assert [event["event"] for event in events] == ["planning", "progress"]
    assert status.added == 2 and status.connected and not status.error
    assert calls[0][1]["stderr"] == subprocess.STDOUT  # one pipe: a chatty child can never fill the other
    assert calls[0][0][-1] == "--auto"


def test_a_child_that_dies_shows_on_the_card_with_what_it_said_last(tmp_path):
    config = notebooklm_config(tmp_path)
    status = jobs.run_notebooklm(config, "connect", Settings(base_url="https://b.edu", dest=Path("/d")),
                                 popen=lambda *a, **k: FakeChild(["NotebookLM needs Chrome\n"], 1),
                                 child=jobs.NotebookLMChild())
    assert status.error and status.message == "NotebookLM needs Chrome"


def test_a_child_that_dies_silently_shows_its_exit_status(tmp_path):
    config = notebooklm_config(tmp_path)
    status = jobs.run_notebooklm(config, "sync", Settings(base_url="https://b.edu", dest=Path("/d")),
                                 popen=lambda *a, **k: FakeChild([], 9), child=jobs.NotebookLMChild())
    assert status.error and "9" in status.message


def test_stopping_a_notebooklm_run_is_not_an_error(tmp_path):
    config = notebooklm_config(tmp_path)
    child = jobs.NotebookLMChild()
    assert not child.stop()

    def lines():
        assert child.stop()
        yield from ()

    fake = FakeChild([])
    fake.stdout = lines()
    status = jobs.run_notebooklm(config, "sync", Settings(base_url="https://b.edu", dest=Path("/d")),
                                 popen=lambda *a, **k: fake, child=child)
    assert fake.terminated and not status.error


def test_a_notebooklm_job_that_cannot_start_still_reports_back(tmp_path, monkeypatch):
    config = notebooklm_config(tmp_path)

    def broken(*_args, **_kwargs):
        raise OSError("no such program")

    monkeypatch.setattr(jobs, "run_notebooklm", broken)
    status = jobs.run_notebooklm_guarded(config, "sync", Settings(base_url="https://b.edu", dest=Path("/d")))
    assert status.error and status.message == "no such program"


def test_load_model_restores_the_notebooklm_connection(tmp_path):
    config = notebooklm_config(tmp_path)
    model = jobs.load_model(config, datetime(2026, 11, 6, tzinfo=timezone.utc), False)
    assert model.notebooklm.connected and model.notebooklm_busy is None

"""The Mac App Store build's guided Gemini Notebook setup: its steps in order, each one checked by
itself, the short waits that say what is missing, and what the window and Settings show."""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from blackboard_sync.config import Config
from blackboard_sync.menubar import main_window_model as main, settings_form
from blackboard_sync.menubar.model import AppModel
from blackboard_sync.notebooklm import runner, safari, safari_setup as setup, store

NOW = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)


def config(tmp_path: Path) -> Config:
    cfg = Config(base_url="https://bb.example.edu", dest=tmp_path / "Docs", data_dir=tmp_path / "data")
    cfg.ensure_data_dir()
    cfg.notebooklm_dir.mkdir(parents=True, exist_ok=True)
    return cfg


class Page(threading.Thread):
    """The extension's script on notebook.google.com: says it is there, then answers with ``handlers``."""

    def __init__(self, bridge: safari.Bridge, handlers: dict, page: str = "p1", version: str = safari.PROTOCOL):
        super().__init__(daemon=True)
        self.bridge, self.handlers, self.page, self.version = bridge, handlers, page, version

    def request(self, path: str, body: dict | None = None) -> bytes:
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(f"http://127.0.0.1:{self.bridge.port}{path}", data=data,
                                     headers={safari.HEADER: self.bridge.token, safari.PAGE_HEADER: self.page,
                                              safari.VERSION_HEADER: self.version},
                                     method="GET" if data is None else "POST")
        with urllib.request.urlopen(req, timeout=5) as response:
            return response.read()

    def run(self) -> None:
        self.request("/log", {"event": "page", "detail": "started"})  # as content.js does on load
        while True:
            try:
                work = json.loads(self.request("/next"))
            except (urllib.error.URLError, ConnectionError, OSError):
                return
            if work["op"] == "bye":
                return
            if work["op"] == "idle":
                continue
            try:
                reply = {"id": work["id"], "ok": True, "value": self.handlers[work["op"]](work["args"])}
            except safari.BridgeError as exc:
                reply = {"id": work["id"], "ok": False, "error": {"kind": exc.kind, "message": str(exc)}}
            self.request("/result", reply)


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def make(tmp_path, **kw) -> tuple[setup.SafariSetup, list[setup.SetupState]]:
    seen: list[setup.SetupState] = []
    kw.setdefault("bridge_factory", lambda: safari.Bridge(long_poll=0.2))
    kw.setdefault("test_build", False)
    kw.setdefault("hello_seconds", 1.0)
    kw.setdefault("connect_seconds", 2.0)
    return setup.SafariSetup(config(tmp_path), seen.append, **kw), seen


def tick_until(engine: setup.SafariSetup, done, seconds: float = 10.0) -> None:
    end = time.monotonic() + seconds
    while not done(engine.state):
        assert time.monotonic() < end, f"stuck at {engine.state}"
        engine.tick()
        time.sleep(0.05)


def test_setup_goes_through_the_four_steps_in_order_and_ticks_each_off_by_itself(tmp_path):
    extension = {"state": safari.DISABLED}
    shown, opened = [], []
    signed_in = threading.Event()

    def hello(_args):
        if not signed_in.is_set():
            raise safari.BridgeError("login", "not signed in to Google in this browser")
        return {"origin": "https://notebook.google.com"}

    def opener(url, background):
        opened.append(url)
        assert background is False and url == engine.bridge.address()
        Page(engine.bridge, {"hello": hello, "list_notebooks": lambda _a: []}).start()
        return True

    engine, seen = make(tmp_path, state=lambda: extension["state"], show_settings=lambda: shown.append(1) or True,
                        opener=opener)
    engine.tick()
    assert engine.state.step == setup.STEP_EXTENSION and not opened  # no page before the extension is on
    engine.act(setup.ACT_SETTINGS)
    engine.tick()
    assert shown == [1]
    extension["state"] = safari.ENABLED  # the student ticked it in Safari Settings
    tick_until(engine, lambda s: s.step == setup.STEP_GOOGLE)  # the page opened by itself and answered
    assert len(opened) == 1
    signed_in.set()
    tick_until(engine, lambda s: s.done)
    steps = [state.step for state in seen]
    assert [step for i, step in enumerate(steps) if i == 0 or steps[i - 1] != step] == [
        setup.STEP_EXTENSION, setup.STEP_ACCESS, setup.STEP_GOOGLE, setup.STEP_CONNECT, setup.DONE]
    assert store.status(engine.config).connected
    marker = json.loads(store.safari_file(engine.config).read_text(encoding="utf-8"))
    assert marker.keys() == {"connected_at", "setup"}  # when, and that the guided setup finished: no secret


def test_each_step_says_what_is_missing_after_a_short_wait_instead_of_spinning(tmp_path):
    clock = Clock()
    engine, _ = make(tmp_path, state=lambda: safari.DISABLED, clock=clock)
    engine.tick()
    view = main.safari_setup_view(engine.state)
    step = view.steps[0]
    assert (step.status, step.detail, step.note, step.button) == (
        main.SETUP_CURRENT, main.T_SETUP_EXTENSION_HOW, main.T_SETUP_WAITING, main.T_SETUP_OPEN_SETTINGS)
    assert [s.status for s in view.steps[1:]] == [main.SETUP_PENDING] * 3
    clock.now = setup.STUCK_SECONDS[setup.STEP_EXTENSION] + 1
    engine.tick()
    step = main.safari_setup_view(engine.state).steps[0]
    assert engine.state.stuck and step.warning and step.note == main.T_SETUP_EXTENSION_STUCK
    assert step.status == main.SETUP_ATTENTION and step.action == setup.ACT_SETTINGS

    # Safari opens but the page never speaks: Safari has not let the extension run there.
    clock = Clock()
    opened = []
    engine, _ = make(tmp_path / "b", state=lambda: safari.ENABLED, clock=clock,
                     opener=lambda url, background: opened.append(url) or True)
    engine.tick()
    assert engine.state.step == setup.STEP_ACCESS and len(opened) == 1
    clock.now = setup.STUCK_SECONDS[setup.STEP_ACCESS] + 1
    engine.tick()
    view = main.safari_setup_view(engine.state)
    assert view.steps[0].status == main.SETUP_DONE
    access = view.steps[1]
    assert access.note == main.T_SETUP_ACCESS_STUCK and access.warning
    assert (access.button, access.action) == (main.T_SETUP_OPEN_PAGE, setup.ACT_PAGE)
    engine.act(setup.ACT_PAGE)  # open it again: the wait starts over
    engine.tick()
    assert len(opened) == 2 and not engine.state.stuck
    engine.bridge.stop()


def test_the_unsigned_extension_hint_is_only_for_test_builds(tmp_path):
    test_build, _ = make(tmp_path, state=lambda: safari.MISSING, test_build=True)
    test_build.tick()
    step = main.safari_setup_view(test_build.state).steps[0]
    assert step.detail == main.T_SETUP_EXTENSION_TEST_BUILD and step.button == main.T_SETUP_OPEN_SAFARI
    # Safari's Extensions pane is empty until unsigned extensions are allowed: the button opens Safari only.
    assert step.action == setup.ACT_SAFARI
    store_build, _ = make(tmp_path / "b", state=lambda: safari.MISSING, test_build=False)
    store_build.tick()
    shown = main.safari_setup_view(store_build.state)
    assert shown.steps[0].detail == main.T_SETUP_EXTENSION_MISSING
    assert not any("unsigned" in (s.detail + s.note) for s in shown.steps)
    disabled, _ = make(tmp_path / "c", state=lambda: safari.DISABLED, test_build=True)
    disabled.tick()  # listed but off: the test build needs no developer hint either
    assert main.safari_setup_view(disabled.state).steps[0].detail == main.T_SETUP_EXTENSION_HOW


def test_settings_button_falls_back_to_opening_safari(tmp_path):
    opened = []
    engine, _ = make(tmp_path, state=lambda: safari.MISSING, show_settings=lambda: False,
                     opener=lambda url, background: opened.append(url) or True)
    engine.act(setup.ACT_SETTINGS)
    engine.tick()
    assert opened == [""]  # Safari itself, no page


def test_safari_that_does_not_open_and_a_failed_connect_offer_try_again(tmp_path):
    engine, _ = make(tmp_path, state=lambda: safari.ENABLED, opener=lambda url, background: False)
    engine.tick()
    step = main.safari_setup_view(engine.state).steps[1]
    assert step.note == setup.T_NO_SAFARI and (step.button, step.action) == (main.T_SETUP_TRY_AGAIN, setup.ACT_RETRY)

    lists = {"n": 0}

    def list_notebooks(_args):
        lists["n"] += 1
        if lists["n"] == 1:
            raise safari.BridgeError("transient", "rpc failed")
        return []

    def opener(url, background):
        Page(engine2.bridge, {"hello": lambda _a: {}, "list_notebooks": list_notebooks}).start()
        return True

    engine2, _ = make(tmp_path / "b", state=lambda: safari.ENABLED, opener=opener)
    tick_until(engine2, lambda s: bool(s.failed))
    step = main.safari_setup_view(engine2.state).steps[3]
    assert engine2.state.step == setup.STEP_CONNECT and step.note == setup.T_CONNECT_FAILED
    assert step.action == setup.ACT_RETRY and not store.status(engine2.config).connected
    engine2.act(setup.ACT_RETRY)
    tick_until(engine2, lambda s: s.done)
    assert store.status(engine2.config).connected


def test_turning_the_extension_off_goes_back_to_the_first_step(tmp_path):
    extension = {"state": safari.ENABLED}
    engine, _ = make(tmp_path, state=lambda: extension["state"], opener=lambda url, background: True)
    engine.tick()
    assert engine.state.step == setup.STEP_ACCESS
    extension["state"] = safari.DISABLED
    engine.tick()
    assert engine.state.step == setup.STEP_EXTENSION
    engine.bridge.stop()


def test_the_window_closes_the_setup_and_its_bridge(tmp_path):
    engine, _ = make(tmp_path, state=lambda: safari.ENABLED, opener=lambda url, background: True, poll=0.05)
    engine.start()
    end = time.monotonic() + 5
    while engine.bridge is None or not engine.bridge.port:
        assert time.monotonic() < end
        time.sleep(0.02)
    engine.cancel()
    engine._thread.join(5)
    assert not engine._thread.is_alive() and engine.bridge.port == 0  # the server is shut


def test_done_view_offers_the_first_run_and_every_step_is_ticked():
    view = main.safari_setup_view(setup.SetupState(step=setup.DONE))
    assert view.done and view.title == main.T_SETUP_READY and view.close == main.T_SETUP_DONE
    assert view.sync == main.T_NOTEBOOKLM_SYNC
    assert [s.status for s in view.steps] == [main.SETUP_DONE] * 4
    assert [s.number for s in view.steps] == [1, 2, 3, 4]


def test_card_and_settings_lead_to_the_one_setup(tmp_path, monkeypatch):
    monkeypatch.setenv("BBSYNC_DISTRIBUTION", "mas")
    model = AppModel(dest=tmp_path / "Docs", now=NOW, configured=True)
    card = main.notebooklm_card(model, NOW)
    assert (card.action, card.action_title) == ("notebooklm_connect", main.T_NOTEBOOKLM_SAFARI_SET_UP)
    model.notebooklm_setup = True
    card = main.notebooklm_card(model, NOW)
    assert card.detail == main.T_NOTEBOOKLM_SAFARI_SETTING_UP and card.enabled
    assert card.action_title == main.T_NOTEBOOKLM_SAFARI_SHOW_SETUP and not card.running

    status = SimpleNamespace(notebooklm_connected=False, notebooklm_busy=False)
    row = settings_form.notebooklm_status_state(status)
    assert (row.title, row.button) == (settings_form.T_NOTEBOOKLM_NOT_SET_UP, settings_form.T_NOTEBOOKLM_SET_UP)
    assert settings_form.notebooklm_status_action(status) == "notebooklm_connect"
    status = SimpleNamespace(notebooklm_connected=True, notebooklm_busy=False)
    row = settings_form.notebooklm_status_state(status)
    assert (row.title, row.button) == (settings_form.T_NOTEBOOKLM_CONNECTED,
                                       settings_form.T_NOTEBOOKLM_DISCONNECT_BUTTON)
    assert settings_form.notebooklm_status_action(status) == "notebooklm_disconnect"
    rows = next(s for s in settings_form.settings_sections(notebooklm=True, mas=True)
                if s.key == settings_form.SECTION_NOTEBOOKLM).rows
    assert [(r.key, r.detail) for r in rows] == [("notebooklm_status", "")]  # one line, no filler


def test_the_test_build_button_opens_only_safari(tmp_path):
    opened = []
    engine, _ = make(tmp_path, state=lambda: safari.MISSING, test_build=True,
                     show_settings=lambda: pytest.fail("the Extensions pane is empty here"),
                     opener=lambda url, background: opened.append(url) or True)
    engine.act(setup.ACT_SAFARI)
    engine.tick()
    assert opened == [""]


def test_never_set_up_is_a_calm_invitation_and_no_run_tries_it(tmp_path, monkeypatch):
    """The captain's test: a mark from an earlier test build and a failed run's last-run.json made
    the card warn "Safari did not answer" before this setup was ever done."""
    monkeypatch.setenv("BBSYNC_DISTRIBUTION", "mas")
    cfg = config(tmp_path)
    store.safari_file(cfg).write_text(json.dumps({"connected_at": "2026-11-28T10:46:47+00:00"}), encoding="utf-8")
    store.save_last_run(cfg, {"status": "login_required", "message": safari.T_NO_ANSWER,
                              "finished_at": "2026-11-28T19:06:42+00:00", "added": 0, "failed": 0})
    assert not store.is_connected(cfg)
    model = AppModel(dest=tmp_path / "Docs", now=NOW, configured=True)
    model.notebooklm = store.status(cfg)
    card = main.notebooklm_card(model, NOW)
    assert card.kind == main.NOTEBOOKLM_OFF and not card.warning
    assert (card.detail, card.secondary, card.notice) == (main.T_NOTEBOOKLM_SAFARI_INTRO, "", "")
    assert card.action_title == main.T_NOTEBOOKLM_SAFARI_SET_UP

    before = store.last_run_file(cfg).read_bytes()
    result = runner.run(cfg, opener=lambda *_a, **_k: pytest.fail("a run must not try a setup never done"))
    assert result.status == "login_required" and not result.worked
    assert store.last_run_file(cfg).read_bytes() == before  # nothing new to warn about


def test_a_finished_setup_that_broke_later_warns_with_its_whole_message(tmp_path, monkeypatch):
    monkeypatch.setenv("BBSYNC_DISTRIBUTION", "mas")
    cfg = config(tmp_path)
    safari.mark_connected(cfg)
    store.save_last_run(cfg, {"status": "login_required", "message": safari.T_NO_ANSWER})
    model = AppModel(dest=tmp_path / "Docs", now=NOW, configured=True)
    model.notebooklm = store.status(cfg)
    card = main.notebooklm_card(model, NOW)
    assert card.warning and card.detail == safari.T_NO_ANSWER  # the AppKit card wraps it, uncut
    assert (card.action, card.action_title) == ("notebooklm_connect", main.T_NOTEBOOKLM_SAFARI_SETUP)


def test_safari_that_cannot_say_never_blocks_step_one_the_page_proves_it(tmp_path):
    """The captain's ad-hoc build: every state query failed over XPC (NSCocoaErrorDomain 4097)
    while the extension was ticked, and step 1 never moved."""
    opened = []

    def opener(url, background):
        opened.append(url)
        Page(engine.bridge, {"hello": lambda _a: {}, "list_notebooks": lambda _a: []}).start()
        return True

    engine, seen = make(tmp_path, state=lambda: safari.UNKNOWN, opener=opener, test_build=True)
    engine.tick()  # no claim either way: the page opens at once, so the extension can show it is on
    assert engine.state.step == setup.STEP_EXTENSION and len(opened) == 1
    step = main.safari_setup_view(engine.state).steps[0]
    assert step.detail.startswith(main.T_SETUP_EXTENSION_UNKNOWN) and main.T_SETUP_EXTENSION_UNSIGNED_TIP in step.detail
    assert (step.button, step.action) == (main.T_SETUP_CONTINUE, setup.ACT_CONTINUE)
    assert (step.button2, step.action2) == (main.T_SETUP_OPEN_SETTINGS, setup.ACT_SETTINGS)
    assert not step.warning and "not listed" not in step.note
    tick_until(engine, lambda s: s.done)
    assert len(opened) == 1 and seen[-1].confirmed
    assert store.status(engine.config).connected


def test_continue_moves_on_when_safari_cannot_say_and_the_page_is_slow(tmp_path):
    engine, _ = make(tmp_path, state=lambda: safari.UNKNOWN, opener=lambda url, background: True)
    engine.tick()
    assert engine.state.step == setup.STEP_EXTENSION
    engine.act(setup.ACT_CONTINUE)
    engine.tick()
    assert engine.state.step == setup.STEP_ACCESS and engine.state.confirmed
    engine.bridge.stop()


def test_only_safaris_own_no_extension_error_means_not_listed():
    class Error:
        def __init__(self, domain, code):
            self._domain, self._code = domain, code

        def domain(self):
            return self._domain

        def code(self):
            return self._code

    assert safari.state_from_error(Error("SFErrorDomain", 1)) == safari.MISSING
    assert safari.state_from_error(Error("NSCocoaErrorDomain", 4097)) == safari.UNKNOWN
    assert safari.state_from_error("not an NSError") == safari.UNKNOWN


def test_two_copies_of_the_extension_never_add_a_file_twice(tmp_path):
    """Safari listed the extension twice (two test builds side by side): both pages serve the bridge,
    each request goes to one of them, and an older version is turned away."""
    import asyncio

    bridge = safari.Bridge(long_poll=0.2)
    bridge.start()
    added: list[str] = []
    lock = threading.Lock()

    def add(page):
        def handler(args):
            with lock:
                added.append(f"{page}:{args['n']}")
            return args["n"]
        return handler

    pages = [Page(bridge, {"add_file": add(name)}, page=name) for name in ("a", "b")]
    old = Page(bridge, {}, page="old", version="")  # an older test build's extension: no version
    for page in pages:
        page.start()
    with pytest.raises(urllib.error.HTTPError) as refused:  # turned away before it can take work
        old.request("/next")
    assert refused.value.code == 409

    async def go():
        return await asyncio.gather(*(bridge.call("add_file", {"n": n}, timeout=10) for n in range(12)))

    assert sorted(asyncio.run(go())) == list(range(12))
    assert sorted(int(entry.split(":")[1]) for entry in added) == list(range(12))  # each exactly once
    bridge.stop()

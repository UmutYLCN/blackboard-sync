"""The Mac App Store build's Gemini Notebook setup: four steps in order, each one checked by itself.

1. ``STEP_EXTENSION``: Safari has the extension turned on. ``safari.extension_state`` is asked
   every second, but it is never the only evidence: an ad-hoc build's query fails over XPC
   (``UNKNOWN``). Then the notebook page opens at once, and the extension reaching the bridge from
   it proves step 1 (and 2); the student can also say it is on with Continue. A test build's
   unsigned extension is not listed until Safari allows unsigned extensions (``MISSING``).
2. ``STEP_ACCESS``: Safari lets the extension run on notebook.google.com. Safari tells no app
   which sites an extension may use, so this is seen indirectly: once allowed, the extension's
   script starts with the page and its first word reaches the bridge (``Bridge.reached``).
3. ``STEP_GOOGLE``: someone is signed in to Google in Safari: the page's ``hello`` works instead
   of failing with "login".
4. ``STEP_CONNECT``: the page lists the student's notebooks; the app is marked connected.

Every step that waits on the student has a short wait (``STUCK_SECONDS``): past it, ``stuck`` asks
the window to say what is still missing and to offer the step's button again. Nothing waits in
silence. The window (``menubar/safari_setup_window.py``) shows ``SafariSetup.state`` and forwards
its buttons; all Safari calls happen on this module's own thread.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from collections import deque
from dataclasses import dataclass, replace
from typing import Callable

from blackboard_sync.i18n import tr
from blackboard_sync.notebooklm import safari, store

log = logging.getLogger(__name__)

STEP_EXTENSION, STEP_ACCESS, STEP_GOOGLE, STEP_CONNECT, DONE = "extension", "access", "google", "connect", "done"
STEPS = (STEP_EXTENSION, STEP_ACCESS, STEP_GOOGLE, STEP_CONNECT)
# How long a step waits for the student before it says what is still missing.
STUCK_SECONDS = {STEP_EXTENSION: 40.0, STEP_ACCESS: 20.0, STEP_GOOGLE: 120.0, STEP_CONNECT: 0.0}
POLL_SECONDS = 1.0
HELLO_SECONDS = 4.0  # one ask of the page; a page that is there answers at once
SIGNED_OUT_PAUSE = 3.0  # signed out: the page asks Google each time, so not every second
HEARD_SECONDS = 25.0  # a page asks for work every 20 s: quieter than this, it is not on the notebook site
CONNECT_SECONDS = 60.0

# The window's buttons (``SafariSetup.act``).
ACT_SETTINGS, ACT_SAFARI, ACT_CONTINUE, ACT_PAGE, ACT_RETRY = "settings", "safari", "continue", "page", "retry"

T_CONNECT_FAILED = tr("Gemini Notebook did not open with your Google account. Try again.")
T_NO_SAFARI = tr("Could not open Safari.")


@dataclass(frozen=True)
class SetupState:
    step: str = STEP_EXTENSION  # the step being worked on, or DONE
    extension: str = safari.UNKNOWN  # what Safari last said about the extension
    page_opened: bool = False  # notebook.google.com was opened for this setup
    stuck: bool = False  # the step waited past ``STUCK_SECONDS``: say what is missing
    confirmed: bool = False  # the extension is on by evidence (the page reached the bridge) or by Continue
    failed: str = ""  # why the step stopped; its button tries again
    test_build: bool = False  # no App Store receipt: Safari hides the unsigned extension by default

    @property
    def done(self) -> bool:
        return self.step == DONE


class SafariSetup:
    """One setup, from the card's button until its window closes. ``on_change`` hears each new state
    on this object's thread; ``act`` and ``cancel`` may be called from any thread."""

    def __init__(self, config, on_change: Callable[[SetupState], None] = lambda state: None, *,
                 state: Callable[[], str] = safari.extension_state,
                 show_settings: Callable[[], bool] = safari.open_extension_settings,
                 opener: Callable[..., bool] = safari.open_page,
                 bridge_factory: Callable[[], safari.Bridge] = safari.Bridge,
                 clock: Callable[[], float] = time.monotonic, test_build: bool | None = None,
                 poll: float = POLL_SECONDS, hello_seconds: float = HELLO_SECONDS,
                 connect_seconds: float = CONNECT_SECONDS):
        self.config = config
        self.on_change = on_change
        self._extension_state, self._show_settings, self._opener = state, show_settings, opener
        self._bridge_factory = bridge_factory
        self._clock, self._poll = clock, poll
        self._hello_seconds, self._connect_seconds = hello_seconds, connect_seconds
        self.bridge: safari.Bridge | None = None
        self.state = SetupState(test_build=safari.is_test_build() if test_build is None else test_build)
        self._since = clock()  # when the current step started waiting
        self._hello_after = 0.0  # signed out: when to ask the page again
        self._actions: deque[str] = deque()
        self._wake = threading.Event()
        self._cancelled = threading.Event()
        self._thread: threading.Thread | None = None

    # -- the window's side ---------------------------------------------------------------------
    def start(self) -> None:
        self._thread = threading.Thread(target=self.run, name="safari-setup", daemon=True)
        self._thread.start()

    def act(self, action: str) -> None:
        """A button: one of the ``ACT_*`` values; carried out on the setup's thread."""
        self._actions.append(action)
        self._wake.set()

    def cancel(self) -> None:
        self._cancelled.set()
        self._wake.set()

    # -- the setup's thread --------------------------------------------------------------------
    def run(self) -> None:
        try:
            while not self._cancelled.is_set() and not self.state.done:
                self.tick()
                if self.state.done:
                    break
                self._wake.wait(self._poll)
                self._wake.clear()
        except Exception:
            log.exception("Gemini Notebook setup failed")
            self._set(failed=T_CONNECT_FAILED, stuck=True)
        finally:
            if self.bridge is not None:
                self.bridge.stop(close_tab=self.state.done)

    def tick(self) -> None:
        """Do what was asked, look at where Safari is, and move to the first step not done yet."""
        while self._actions:
            self._do(self._actions.popleft())
        extension = self._extension_state()
        bridge = self.bridge
        if bridge is not None and bridge.reached.is_set():
            heard = time.monotonic() - bridge.last_seen <= HEARD_SECONDS
            if heard and not self.state.confirmed:
                self._set(confirmed=True)  # its script runs on the page: the extension is on, whatever the API says
        else:
            heard = False
        if extension in (safari.DISABLED, safari.MISSING) and not heard:
            self._set(step=STEP_EXTENSION, extension=extension, confirmed=False)
            return
        if extension != safari.ENABLED and not self.state.confirmed:
            # Safari cannot say (UNKNOWN): open the page now, so the extension can show it is on.
            self._set(step=STEP_EXTENSION, extension=extension)
            if not self.state.page_opened:
                self._open_page()
            return
        if not self.state.page_opened:
            self._set(step=STEP_ACCESS, extension=extension)
            self._open_page()  # the next step starts by itself: Safari opens on the notebook page
            return
        if bridge is None or not bridge.reached.is_set():
            self._set(step=STEP_ACCESS, extension=extension)
            return
        if self.state.failed and self.state.step == STEP_CONNECT:
            self._set(extension=extension)
            return  # waits for "Try again"
        if time.monotonic() - bridge.last_seen > HEARD_SECONDS:
            # The page is away (most likely on Google's sign-in pages) or its tab is closed.
            self._set(step=STEP_GOOGLE if self.state.step in (STEP_GOOGLE, STEP_CONNECT) else STEP_ACCESS,
                      extension=extension)
            return
        if self._clock() < self._hello_after:
            self._set()
            return
        try:
            asyncio.run(bridge.call("hello", timeout=self._hello_seconds))
        except safari.BridgeError as exc:
            if exc.kind == "login":
                self._hello_after = self._clock() + SIGNED_OUT_PAUSE
                self._set(step=STEP_GOOGLE, extension=extension)
            else:
                log.warning("the page could not say hello: %s", exc)
                self._set()
            return
        except (asyncio.TimeoutError, safari.BridgeLost, safari.BridgeDropped):
            self._set()  # the page is reloading or on its way back; the next tick asks again
            return
        self._set(step=STEP_CONNECT, extension=extension)
        try:
            asyncio.run(bridge.call("list_notebooks", timeout=self._connect_seconds))
        except (safari.BridgeError, safari.BridgeLost, safari.BridgeDropped, asyncio.TimeoutError) as exc:
            log.warning("setup could not list the notebooks: %s", exc)
            self._set(failed=T_CONNECT_FAILED, stuck=True)
            return
        safari.mark_connected(self.config)
        store.mark_connected(self.config)
        log.info("Gemini Notebook set up through Safari")
        self._set(step=DONE)

    def _do(self, action: str) -> None:
        if action == ACT_SETTINGS:
            if not self._show_settings():  # Safari could not show its Settings: at least bring Safari up
                self._opener("", background=False)
        elif action == ACT_SAFARI:
            self._opener("", background=False)
        elif action == ACT_CONTINUE:  # the student says the extension is ticked
            self._set(confirmed=True)
        elif action == ACT_PAGE:
            self._open_page()
        elif action == ACT_RETRY:
            self._set(failed="", stuck=False, restart=True)
            if self.state.step in (STEP_ACCESS, STEP_GOOGLE):
                self._open_page()

    def _open_page(self) -> None:
        if self.bridge is None:
            self.bridge = self._bridge_factory()
            self.bridge.start()
        if self._opener(self.bridge.address(), background=False):
            self._set(page_opened=True, failed="", stuck=False, restart=True)
        else:
            self._set(page_opened=True, failed=T_NO_SAFARI, stuck=True)

    def _set(self, restart: bool = False, **changes) -> None:
        """Take on ``changes``; a new step (or ``restart``) starts its wait again, and the wait's end
        marks it stuck. Tells ``on_change`` only when something the window shows has changed."""
        old = self.state
        new = replace(old, **changes)
        now = self._clock()
        if new.step != old.step or restart:
            self._since = now
            if "stuck" not in changes:
                new = replace(new, stuck=False)
            if "failed" not in changes and new.step != old.step:
                new = replace(new, failed="")
        limit = STUCK_SECONDS.get(new.step, 0.0)
        if limit and not new.stuck and now - self._since >= limit:
            new = replace(new, stuck=True)
        self.state = new
        if new != old:
            self.on_change(new)

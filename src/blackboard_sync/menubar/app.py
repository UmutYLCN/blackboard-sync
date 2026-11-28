"""The menu bar GUI: a thin rumps layer that draws ``AppModel`` and forwards events.

Decisions (when to sync, what the menu and the main window say, which
notification to post) live in ``model.py`` and ``main_window_model.py``; this
module only owns threads, AppKit objects and ``open``.
"""

from __future__ import annotations

import argparse
import functools
import logging
import subprocess
import sys
import threading
import webbrowser
from dataclasses import replace
from pathlib import Path

from blackboard_sync import (
    ai_launcher,
    announcements,
    courses,
    deadlines,
    demo,
    licensing,
    macos_bookmarks,
    min_version,
    runtime,
    session_refresh,
    signout,
    term_confirm,
    uninstall,
    update_macos,
    updater,
)
from blackboard_sync.config import Config
from blackboard_sync.errors import BlackboardSyncError
from blackboard_sync.i18n import tr
from blackboard_sync.menubar import jobs, launchagent, settings_form
from blackboard_sync.menubar.main_window_model import (
    AI_COPY_ACTION,
    AI_HELPER_ACTION,
    AI_OPEN_PREFIX,
    DEMO_ACTION,
    GENERAL,
    OVERVIEW,
    REQUIRED_UPDATE_ACTION,
    notebooklm_progress,
    shows_window_at_launch,
)
from blackboard_sync.menubar.model import (
    MOVE_JOB,
    NOTEBOOKLM_CONNECT,
    NOTEBOOKLM_SYNC,
    CALENDAR_NOTICE_SECONDS,
    SESSION_JOB,
    AppModel,
    Icon,
    MenuModel,
    Notification,
    T_UPDATE_WAIT,
    RunOutcome,
    open_target,
)
from blackboard_sync.notebooklm import store as notebooklm_store
from blackboard_sync.settings import AI_CLAUDE, Settings, SettingsError, normalize_dest, save_settings
from blackboard_sync.system import sync_root
from blackboard_sync.updater import CheckResult, Release, UpdateError

log = logging.getLogger("blackboard_sync.menubar")

TICK_SECONDS = 30
# SF Symbols per state; idle uses the logo below, with this symbol as a fallback.
# Expired and error are tinted so they stand out.
SYMBOLS = {
    Icon.IDLE: ("graduationcap", None),
    Icon.SYNCING: ("arrow.triangle.2.circlepath", None),
    Icon.EXPIRED: ("person.crop.circle.badge.exclamationmark", "systemRedColor"),
    Icon.ERROR: ("exclamationmark.triangle", "systemOrangeColor"),
    Icon.PAUSED: ("pause.circle", None),
}
FALLBACK_TITLES = {Icon.IDLE: "BB", Icon.SYNCING: "BB ↻", Icon.EXPIRED: "BB ⛔", Icon.ERROR: "BB ⚠", Icon.PAUSED: "BB ⏸"}
DESCRIPTIONS = {
    Icon.IDLE: "Blackboard Sync",
    Icon.SYNCING: tr("Blackboard Sync: syncing"),
    Icon.EXPIRED: tr("Blackboard Sync: session expired"),
    Icon.ERROR: tr("Blackboard Sync: error"),
    Icon.PAUSED: tr("Blackboard Sync: paused"),
}
T_UPDATE_READY = tr("Blackboard Sync {version} downloaded")
# The manual update, where the app cannot replace itself (``update_macos.ManualUpdate``).
T_UPDATE_STEPS = (
    tr("In the window that opened, drag “Blackboard Sync” onto the “Applications” folder "
    "and choose “Replace” to put it in place of the old version. Quit Blackboard Sync "
    "first, then open the app again from the Applications folder. Your settings and "
    "downloaded course files are kept.")
)


def forget_menu_items(menu) -> None:
    """Drop the callback registry entries of every item in ``menu`` (submenus too).

    rumps 0.4.0 keeps each item, its NSMenuItem and callback in a class-level dict
    that ``Menu.clear()`` never prunes, so every rebuild would leak the old menu.
    """
    from rumps.rumps import NSApp

    registry = NSApp._ns_to_py_and_callback
    stack = list(menu.values())
    while stack:
        item = stack.pop()
        registry.pop(item._menuitem, None)
        if getattr(item, "_menu", None) is not None:
            stack.extend(item.values())


def symbol_image(icon: Icon):
    from AppKit import NSColor, NSImage, NSImageSymbolConfiguration

    if icon == Icon.IDLE:
        # PyInstaller places bundled data under _MEIPASS; source runs use the repo.
        root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[3]))
        assets = root / "assets" / "menubar"
        image = NSImage.alloc().initWithContentsOfFile_(str(assets / "idle.png"))
        if image is not None and image.isValid():
            retina = NSImage.alloc().initWithContentsOfFile_(str(assets / "idle@2x.png"))
            if retina is not None and retina.isValid():
                for representation in retina.representations():
                    representation.setSize_((18, 18))
                    image.addRepresentation_(representation)
            image.setSize_((18, 18))
            image.setAccessibilityDescription_(DESCRIPTIONS[icon])
            image.setTemplate_(True)  # follows the light/dark menu bar
            return image

    name, color = SYMBOLS[icon]
    image = NSImage.imageWithSystemSymbolName_accessibilityDescription_(name, DESCRIPTIONS[icon])
    if image is None:
        return None
    if color:
        config = NSImageSymbolConfiguration.configurationWithPaletteColors_([getattr(NSColor, color)()])
        image = image.imageWithSymbolConfiguration_(config)
        image.setTemplate_(False)
    else:
        image.setTemplate_(True)  # follows the light/dark menu bar
    return image


# A second start of the app (from a terminal, or another copy of it) asks the
# running copy with the same data folder to show its main window.
SHOW_WINDOW = "io.github.umutylcn.blackboard-sync.show-window"


def request_window(config: Config) -> None:
    from Foundation import NSDistributedNotificationCenter

    NSDistributedNotificationCenter.defaultCenter().postNotificationName_object_userInfo_deliverImmediately_(
        SHOW_WINDOW, str(config.data_dir), None, True
    )


def set_dock_icon(visible: bool) -> None:
    """Regular (Dock icon, app menu) while the main window is open; a menu bar accessory otherwise."""
    from AppKit import (
        NSApplication,
        NSApplicationActivationPolicyAccessory,
        NSApplicationActivationPolicyRegular,
    )

    policy = NSApplicationActivationPolicyRegular if visible else NSApplicationActivationPolicyAccessory
    application = NSApplication.sharedApplication()
    if application.activationPolicy() != policy and not application.setActivationPolicy_(policy):
        log.warning("could not switch the Dock icon %s", "on" if visible else "off")


def app_icon_image():
    """The app's icon for the Dock and the window; a source run would show Python's."""
    from AppKit import NSImage

    if runtime.is_frozen():
        return None  # the bundle's own icon
    path = Path(__file__).resolve().parents[3] / "assets" / "icon" / "app.icns"
    image = NSImage.alloc().initWithContentsOfFile_(str(path))
    return image if image is not None and image.isValid() else None


def install_reopen_handler(callback) -> None:
    """Call ``callback`` when the running app is opened again (Finder, Launchpad, the Dock).

    rumps owns the application delegate; the reopen method is added to its class
    so the status item, notification and wake handling stay rumps' own.
    """
    import objc
    from rumps.rumps import NSApp as Delegate

    def reopen(self, _app, _visible):
        callback()
        return False  # handled: AppKit must not do its own reopen

    objc.classAddMethods(Delegate, [objc.selector(
        reopen, selector=b"applicationShouldHandleReopen:hasVisibleWindows:", signature=b"Z@:@Z",
    )])


def build_main_menu():
    """The app menu, Düzen and Pencere: the menu bar while the main window is open.

    The menu bar icon's own menu is separate and unchanged.
    """
    from AppKit import NSEventModifierFlagCommand, NSEventModifierFlagOption, NSEventModifierFlagShift, NSMenu, NSMenuItem

    def menu(title, items):
        submenu = NSMenu.alloc().initWithTitle_(title)
        for entry in items:
            if entry is None:
                submenu.addItem_(NSMenuItem.separatorItem())
                continue
            text, action, key, *flags = entry
            item = submenu.addItemWithTitle_action_keyEquivalent_(text, action, key)
            if flags:
                item.setKeyEquivalentModifierMask_(flags[0])
        holder = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, None, "")
        holder.setSubmenu_(submenu)
        return holder, submenu

    main = NSMenu.alloc().initWithTitle_("")
    app_item, _ = menu("Blackboard Sync", [
        (tr("Hide Blackboard Sync"), "hide:", "h"),
        (tr("Hide Others"), "hideOtherApplications:", "h", NSEventModifierFlagCommand | NSEventModifierFlagOption),
        (tr("Show All"), "unhideAllApplications:", ""),
        None,
        (tr("Quit Blackboard Sync"), "terminate:", "q"),
    ])
    edit_item, _ = menu(tr("Edit"), [
        (tr("Undo"), "undo:", "z"),
        (tr("Redo"), "redo:", "z", NSEventModifierFlagCommand | NSEventModifierFlagShift),
        None,
        (tr("Cut"), "cut:", "x"),
        (tr("Copy"), "copy:", "c"),
        (tr("Paste"), "paste:", "v"),
        (tr("Select All"), "selectAll:", "a"),
    ])
    window_item, window_menu = menu(tr("Window"), [
        (tr("Minimize"), "performMiniaturize:", "m"),
        (tr("Close"), "performClose:", "w"),
    ])
    for item in (app_item, edit_item, window_item):
        main.addItem_(item)
    return main, window_menu


def open_path(path: Path) -> None:
    subprocess.Popen(["open", str(path)], stdin=subprocess.DEVNULL)


def open_url(url: str) -> None:
    subprocess.Popen(["open", url], stdin=subprocess.DEVNULL)


@functools.cache
def _receivers():
    """The Objective-C classes that forward to the app (defined once per process)."""
    from AppKit import NSObject

    class MenuDelegate(NSObject):
        def menuNeedsUpdate_(self, menu):
            self.owner.refresh()

    class WindowRequests(NSObject):
        def showWindow_(self, _notification):
            self.owner.show_window()

    return MenuDelegate, WindowRequests


def build_app(config: Config, show_window: bool = False, min_version_checker=None):
    import rumps
    from AppKit import NSApplication, NSColor, NSAttributedString, NSForegroundColorAttributeName
    from Foundation import NSDistributedNotificationCenter

    MenuDelegate, WindowRequests = _receivers()

    from PyObjCTools import AppHelper

    class MenuBarApp(rumps.App):
        def __init__(self):
            super().__init__("Blackboard Sync", title=FALLBACK_TITLES[Icon.IDLE], quit_button=None)
            self.config = config
            self.settings = jobs.effective_settings(config)
            self.model = jobs.load_model(config, jobs.utcnow(), launchagent.is_installed())
            self._drawn: MenuModel | None = None
            self._drawn_icon: Icon | None = None
            self._menu_delegate = MenuDelegate.alloc().init()
            self._menu_delegate.owner = self
            self.menu._menu.setDelegate_(self._menu_delegate)
            self._window = None  # the main window, built when first shown
            self._uninstalling = False
            self._ai_detecting = False  # ``detect_ai_tools`` is looking
            self._min_version_checker = min_version_checker or min_version.default_checker()
            self._min_version_timer = rumps.Timer(self._first_min_version_check, 1)
            self._min_version_timer.start()
            # The menu item and Home's AI card need to know which tools and terminals are here.
            self._ai_timer = rumps.Timer(self._first_ai_detection, 1)
            self._ai_timer.start()
            self._login_after_job = False  # asked for while another job was running
            self._safari_setup = None  # the Mac App Store build's Gemini Notebook setup, while its window is open
            self._safari_setup_window = None
            self._timer = rumps.Timer(self.tick, TICK_SECONDS)
            self._timer.start()
            # Notifications need the running app: say how the update it quit for went.
            self._installed_timer = rumps.Timer(self._report_installed, 1)
            self._installed_timer.start()
            if show_window:
                # Opened by the student (or set up for the first time): show the
                # main window once the app is running.
                self._first_run_timer = rumps.Timer(self._first_run, 1)
                self._first_run_timer.start()
            rumps.events.on_notification.register(self.notification_clicked)
            rumps.events.on_wake.register(self.tick)
            install_reopen_handler(self.show_window)
            self._requests = WindowRequests.alloc().init()
            self._requests.owner = self
            NSDistributedNotificationCenter.defaultCenter().addObserver_selector_name_object_(
                self._requests, "showWindow:", SHOW_WINDOW, str(config.data_dir))
            application = NSApplication.sharedApplication()
            main_menu, window_menu = build_main_menu()
            application.setMainMenu_(main_menu)
            application.setWindowsMenu_(window_menu)
            icon = app_icon_image()
            if icon is not None:
                application.setApplicationIconImage_(icon)

        # -- events ------------------------------------------------------
        def tick(self, _sender=None) -> None:
            if self._uninstalling:
                return
            now = jobs.utcnow()
            if self.model.min_version_due(now):
                self.start_min_version_check()
            self.start_next()
            self.start_session_check()
            if updater.enabled() and self.model.update_due(now):
                self.start_update_check(manual=False)
            self.remind()
            self.refresh()

        def remind(self) -> None:
            """Notify about due dates 24 hours and 1 hour away (not while a window question is open)."""
            notes = jobs.check_reminders(self.config, self.model, jobs.utcnow())
            for note in notes:
                self.notify(note)
            if notes:
                self._save()  # what was shown must not be shown again after a restart

        def start_next(self) -> None:
            """A job a folder change asked for goes first, then the scheduled sync."""
            now = jobs.utcnow()
            jobs.refresh_session(self.config, self.model, self.settings)  # a queued sync waits for it
            job = self.model.pending_job(now)
            if job == MOVE_JOB:
                self.start_move()
            elif job is not None:
                self.start_sync(job=job)
            elif self.model.due(now):
                self.start_sync()

        def start_sync(self, _sender=None, job: str = "sync") -> None:
            if self.model.update_required or self.model.license_expired(jobs.utcnow()):
                return
            if licensing.is_mas():
                if not self.model.configured or macos_bookmarks.activate_saved_bookmark(self.config.data_dir) is None:
                    log.info("sync skipped: download folder not chosen yet")
                    self.show_window(OVERVIEW)
                    return
            if not self.model.begin(job):
                return
            log.info("%s started", job)
            self.refresh()
            threading.Thread(target=self._sync_worker, args=(job, self.settings,
                                                              self.model.session_care.may_refresh(jobs.utcnow())),
                             daemon=True).start()

        def _sync_worker(self, job: str, settings, may_refresh: bool = False) -> None:
            outcome, refresh = jobs.run_sync_refreshing(job, settings, may_refresh,
                                                        wanted=lambda: not self.model.paused)
            AppHelper.callAfter(self._sync_done, outcome, refresh)

        def start_session_check(self) -> None:
            """Between syncs: keep the session alive, and replace it if it is gone or about to go."""
            now = jobs.utcnow()
            if not self.model.session_check_due(now) or not self.model.begin(SESSION_JOB):
                return
            threading.Thread(target=self._session_worker,
                             args=(self.settings, self.model.session_care.may_refresh(now)), daemon=True).start()

        def _session_worker(self, settings, may_refresh: bool) -> None:
            check = jobs.run_session_check(self.config, settings, may_refresh)
            AppHelper.callAfter(self._session_done, check)

        def _session_done(self, check: jobs.SessionCheck) -> None:
            if check.status != session_refresh.ALIVE:
                log.info("keep-alive: %s", check.status)
            self._log_refresh(check.refresh)
            for note in self.model.finish_session_check(check.status, check.refresh, jobs.utcnow()):
                self.notify(note)
            self._save()
            if self._login_after_job:
                self._login_after_job = False
                self.start_login()
                return
            self.tick()

        def _log_refresh(self, refresh) -> None:
            if refresh is None:
                return
            if refresh.ok:
                log.info("session refreshed automatically (%.1f s)", refresh.seconds)
            else:
                log.warning("automatic re-sign-in failed: %s", refresh.reason)

        def start_calendar(self, action="sync", **options):
            if self.model.calendar_busy:
                if action == "connect" and self.model.calendar_busy == "connect":
                    self._calendar_cancel.set()
                return
            if action == "sync" and self.model.paused:
                return
            self.model.calendar_busy = action
            self._calendar_cancel = threading.Event()
            self.refresh()
            def worker():
                result = jobs.run_calendar_guarded(self.config, action, cancel=self._calendar_cancel, **options)
                AppHelper.callAfter(self._calendar_done, result)
            threading.Thread(target=worker, daemon=True).start()

        def _calendar_done(self, result):
            self.model.finish_calendar(result)
            self._save()
            self.refresh()
            if result.notice:  # draw the card again once the notice has run out
                timer = threading.Timer(CALENDAR_NOTICE_SECONDS + 0.5, lambda: AppHelper.callAfter(self.refresh))
                timer.daemon = True
                timer.start()

        def disconnect_calendar(self):
            from blackboard_sync.menubar.main_window import ask_calendar_disconnect
            choice = ask_calendar_disconnect()
            if choice is not None:
                self.start_calendar("disconnect", delete_calendar=choice)

        def start_notebooklm(self, action: str = NOTEBOOKLM_SYNC, auto: bool = False) -> None:
            """Run beside the Blackboard jobs; whatever happens shows only on Home's card."""
            if self._safari_setup is not None:  # the setup's page holds Safari: finish that first
                self.open_safari_setup()
                return
            if licensing.is_mas() and action == NOTEBOOKLM_SYNC and not notebooklm_store.is_connected(self.config):
                self.open_safari_setup()  # never set up: no run may try it, it could only fail
                return
            if not self.model.begin_notebooklm(action):
                return
            log.info("NotebookLM %s started", action)
            self.refresh()
            threading.Thread(target=self._notebooklm_worker, args=(action, auto, self.settings), daemon=True).start()

        def _notebooklm_worker(self, action: str, auto: bool, settings) -> None:
            status = jobs.run_notebooklm_guarded(
                self.config, action, settings, auto,
                on_event=lambda event: AppHelper.callAfter(self._notebooklm_event, event))
            AppHelper.callAfter(self._notebooklm_done, action, status)

        def _notebooklm_event(self, event: dict) -> None:
            self.model.notebooklm_progress = notebooklm_progress(event)
            self.refresh()

        def _notebooklm_done(self, action: str, status) -> None:
            result = status.outcome or ("login required" if status.needs_login else "error" if status.error else "ok")
            log.info("NotebookLM %s finished: %s %s", action, result, status.message if status.error else "")
            if self.model.finish_notebooklm(status):
                self.start_notebooklm(auto=action != NOTEBOOKLM_CONNECT)
            self.refresh()

        def disconnect_notebooklm(self) -> None:
            from blackboard_sync.menubar.main_window import ask_notebooklm_disconnect

            if self.model.notebooklm_busy is not None or not ask_notebooklm_disconnect():
                return
            problems = notebooklm_store.disconnect(self.config)
            self.model.notebooklm = notebooklm_store.status(self.config)
            if problems:
                log.warning("could not delete the NotebookLM session data: %s", problems)
                self.model.notebooklm = replace(self.model.notebooklm, error=True,
                                                message=signout.LOCKED_WARNING)
            self.refresh()

        def _sync_done(self, outcome: RunOutcome, refresh=None) -> None:
            log.info("sync finished: %s %s", outcome.status, outcome.message)
            self._log_refresh(refresh)
            if refresh is not None:
                self.model.record_refresh(refresh, jobs.utcnow())
            for note in self.model.finish_sync(outcome, jobs.utcnow()):
                self.notify(note)
            if jobs.calendar_after_sync(self.config, self.model, outcome):
                self.model.calendar_busy = None
                self.start_calendar()
            if self.model.wants_notebooklm(outcome, self.settings.notebooklm_auto):
                self.start_notebooklm(auto=True)
            jobs.refresh_hidden_folders(self.config, self.model)  # the sync may have found new courses
            self._save()
            if self._login_after_job:
                self._login_after_job = False
                self.start_login()
            self.refresh()
            if outcome.status == "confirm" and outcome.confirm:
                AppHelper.callAfter(self._ask_first_courses, outcome.confirm)

        def _ask_first_courses(self, card: dict) -> None:
            """The first sync at this school found no clear term: the student confirms the courses first.

            Confirm saves the choice (``term_confirm.confirm``) and syncs; Not now saves nothing,
            so the next sync asks again.
            """
            if (self._uninstalling or self.model.busy is not None
                    or card.get("school") != term_confirm.school_of(self.settings.base_url)):
                return  # the school changed or another job started meanwhile; the next sync asks again
            from blackboard_sync.menubar.main_window import ask_first_courses

            ticked = ask_first_courses(card)
            if ticked is None:
                log.info("The first courses were not confirmed; the next sync asks again")
                return
            try:
                term_confirm.confirm(self.config, card, ticked)
            except OSError as exc:
                log.warning("Could not save the confirmed courses: %s", exc)
                return
            self.model.note = ""
            self.start_sync()

        def start_move(self) -> None:
            old, new = self.model.move_from, self.model.dest
            if old is None or not self.model.begin(MOVE_JOB):
                return
            log.info("moving the files from %s to %s", old, new)
            self.refresh()
            threading.Thread(target=self._move_worker, args=(old, new), daemon=True).start()

        def _move_worker(self, old: Path, new: Path) -> None:
            result = jobs.run_move_guarded(self.config, old, new)
            AppHelper.callAfter(self._move_done, result)

        def _move_done(self, result) -> None:
            log.info("move finished: %s, %d moved, %d kept", result.status, result.moved, len(result.kept))
            if result.status == "ok" and licensing.is_mas():
                macos_bookmarks.release_except(self.settings.dest)
            for note in self.model.finish_move(result.status, result.moved, len(result.kept), result.message):
                self.notify(note)
            self._save()
            # No tick here: a move that found the folders locked waits for the timer.
            if self._login_after_job:
                self._login_after_job = False
                self.start_login()
            self.refresh()

        def start_login(self, _sender=None) -> None:
            if self.model.busy == SESSION_JOB:  # over in seconds, and it may use the browser profile
                self._login_after_job = True
                return
            if not self.model.begin("login"):
                return
            self.model.login_method = jobs.login_method()
            log.info("login started (%s, %s)", self.settings.base_url, self.model.login_method)
            self.refresh()
            threading.Thread(target=self._login_worker, args=(self.settings,), daemon=True).start()

        def _login_worker(self, settings) -> None:
            ok, message = jobs.run_login_guarded(settings)
            AppHelper.callAfter(self._login_done, ok, message)

        def _login_done(self, ok: bool, message: str) -> None:
            log.info("login finished: ok=%s %s", ok, message)
            self.model.finish_login(ok, message, jobs.utcnow())
            if self._login_after_job:  # the school changed during this sign-in
                self._login_after_job = False
                self.start_login()
                return
            self.tick()  # a successful sign-in makes a sync due right away

        # -- updates -----------------------------------------------------
        def _first_min_version_check(self, timer) -> None:
            timer.stop()
            self.start_min_version_check()

        def start_min_version_check(self) -> None:
            if self.model.min_version_checking:
                return
            self.model.min_version_checking = True
            threading.Thread(target=self._min_version_worker, daemon=True).start()

        def _min_version_worker(self) -> None:
            try:
                result = self._min_version_checker.check()
            except Exception:
                log.exception("min-version check failed")
                result = min_version.MinVersionResult("unknown")
            AppHelper.callAfter(self._min_version_checked, result)

        def _min_version_checked(self, result: min_version.MinVersionResult) -> None:
            log.info("min-version check: %s %s", result.status, result.minimum)
            self._apply_min_version(result)

        def _apply_min_version(self, result: min_version.MinVersionResult) -> None:
            became_blocked, unlocked = self.model.apply_min_version(result, jobs.utcnow())
            if became_blocked:
                if self.model.calendar_busy == "sync":
                    self._calendar_cancel.set()
                if self.model.notebooklm_busy == NOTEBOOKLM_SYNC:
                    jobs.notebooklm_child.stop()
                if self.model.busy == "sync":
                    jobs.stop_sync()
                if (not result.dmg_retired and updater.enabled()
                        and self.model.updates.available is None and self.model.updates.busy is None):
                    self.start_update_check(manual=False)
            elif unlocked and self.model.configured and self.model.account()[0] is not None and not self.model.paused:
                self.start_next()
            self.refresh()

        def start_update_check(self, _sender=None, manual: bool = True) -> None:
            if not self.model.updates.begin("check"):
                return
            self.refresh()
            threading.Thread(target=self._update_check_worker, args=(manual,), daemon=True).start()

        def _update_check_worker(self, manual: bool) -> None:
            try:
                result = updater.check()
            except Exception:  # check() handles network errors; never leave the row stuck
                log.exception("update check failed")
                result = CheckResult("unknown")
            try:
                min_result = self._min_version_checker.check(force=manual)
            except Exception:
                log.exception("min-version check failed")
                min_result = min_version.MinVersionResult("unknown")
            AppHelper.callAfter(self._update_checked, result, manual, min_result)

        def _update_checked(self, result: CheckResult, manual: bool,
                            min_result: min_version.MinVersionResult | None = None) -> None:
            log.info("update check: %s %s", result.status, result.release.version if result.release else "")
            for note in self.model.updates.finish_check(result, jobs.utcnow(), manual):
                self.notify(note)
            if min_result is not None:
                self._apply_min_version(min_result)
            self._save()
            self.refresh()

        def start_required_update(self, _sender=None) -> None:
            self.model.min_version_notice = ""
            if self.model.min_version.dmg_retired:
                target_url = self.model.min_version.mas_url or min_version.MAC_APP_STORE_URL
                if not min_version.open_mac_app_store(url=target_url, opener=open_url):
                    self.model.min_version_notice = tr("Could not open the Mac App Store.")
                self.refresh()
                return
            if licensing.is_mas():
                if not min_version.open_mac_app_store(url=updater.store_update_url(), opener=open_url):
                    self.model.min_version_notice = tr("Could not install the update.")
                self.refresh()
                return
            if self.model.updates.busy is not None or self.model.min_version_updating:
                return
            if self.model.busy is not None:
                self.model.min_version_notice = T_UPDATE_WAIT
                self.notify(Notification(tr("The update cannot be installed now"), T_UPDATE_WAIT, {}))
                self.refresh()
                return
            if self.model.updates.available is not None:
                self.start_update()
                return
            self.model.min_version_updating = True
            self.refresh()
            threading.Thread(target=self._required_update_check_worker, daemon=True).start()

        def _required_update_check_worker(self) -> None:
            try:
                result = updater.check()
            except Exception:
                log.exception("update check for required update failed")
                result = CheckResult("unknown")
            AppHelper.callAfter(self._required_update_checked, result)

        def _required_update_checked(self, result: CheckResult) -> None:
            self.model.min_version_updating = False
            if result.release is not None:
                self.model.updates.available = result.release
                self.model.updates.checked_at = jobs.utcnow()
                self._save()
                self.start_update()
                return
            open_url(updater.RELEASES_URL)
            self.refresh()

        def start_update(self, _sender=None) -> None:
            release = self.model.updates.available
            if release is None:
                self.start_update_check()
                return
            if not runtime.is_frozen():
                # Run from a checkout: there is no app bundle to replace.
                open_url(release.page_url)
                return
            if self.model.updates.busy is not None:
                return
            if self.model.busy is not None:
                # The app quits to install; a running sync or move would be cut off.
                self.notify(Notification(tr("The update cannot be installed now"), T_UPDATE_WAIT, {}))
                return
            if not self.model.updates.begin("download"):
                return
            self.refresh()
            threading.Thread(target=self._update_worker, args=(release,), daemon=True).start()

        def _update_worker(self, release: Release) -> None:
            path, manual, error = None, "", ""
            try:
                try:
                    target = update_macos.find_target(uninstall.app_bundle())
                except update_macos.ManualUpdate as exc:
                    manual = str(exc)
                    log.info("updating by hand: %s", manual)
                    path = updater.download(release, updater.download_dir())
                else:
                    update_macos.install(release, target, self.config.lock_file, jobs.log_file(self.config))
            except UpdateError as exc:
                error = str(exc)
            except OSError as exc:
                error = tr("Could not save the update: {error}").format(error=exc.strerror or exc)
            except Exception:  # keep the menu usable whatever went wrong
                log.exception("update failed")
                error = tr("Could not install the update.")
            AppHelper.callAfter(self._update_finished, release, path, manual, error)

        def _update_finished(self, release: Release, path: Path | None, manual: str, error: str) -> None:
            log.info("update: %s %s %s", path, manual, error)
            for note in self.model.updates.finish_download(error):
                self.notify(note)
            if error:
                if self.model.update_required:
                    self.model.min_version_notice = error
                self.refresh()
                return
            if path is None:
                # Staged and verified; the helper swaps the app in once this process exits.
                self.model.updates.installing = release.version
                self._save()
                self.quit()
                return
            self.refresh()
            updater.open_disk_image(path)
            if rumps.alert(T_UPDATE_READY.format(version=release.version), f"{manual}\n\n{T_UPDATE_STEPS}",
                           ok=tr("Quit Blackboard Sync"), cancel=tr("Later")) == 1:
                self.quit()

        def _report_installed(self, timer) -> None:
            timer.stop()
            notes = self.model.updates.finish_install()
            for note in notes:
                self.notify(note)
            if notes:
                self._save()

        def open_school_folder(self, _sender=None) -> None:
            if self.model.root.is_dir():
                open_path(self.model.root)
            else:
                self.model.note = tr("The {folder} folder does not exist yet; sync first.").format(
                    folder=self.model.root.name or self.model.root)
                self.refresh()

        def reveal_file(self, rel_path: str) -> None:
            """The "⋮" of a file row: show it selected in Finder (its folder when the file is gone)."""
            target = open_target(self.model.root, rel_path)
            if target is None:
                self.model.note = tr("File not found.")
                self.refresh()
            elif target.is_file():
                subprocess.Popen(["open", "-R", str(target)], stdin=subprocess.DEVNULL)
            else:
                open_path(target)

        def open_recent(self, rel_path: str) -> None:
            target = open_target(self.model.root, rel_path)
            if target is None:
                self.model.note = tr("File not found.")
                self.refresh()
            else:
                open_path(target)
                if target.is_file():
                    for item in self.model.recent:
                        if item.path == rel_path:
                            self.model.recent_seen.opened(item)
                    self._save()
                    self.refresh()

        def open_deadline(self, target: str) -> None:
            if target.startswith(self.config.base_url.rstrip("/") + "/"):
                if not demo.is_demo_url(self.config.base_url):
                    webbrowser.open(target)
            else:
                self.open_recent(target)

        def open_announcement(self, row) -> None:
            target = announcements.open_target(row, self.model.root)
            if isinstance(target, Path):
                open_path(target)
            elif target and not demo.is_demo_url(target):
                open_url(target)

        def toggle_autostart(self, _sender=None) -> None:
            try:
                if launchagent.is_installed():
                    launchagent.remove()
                else:
                    launchagent.install(jobs.log_file(self.config))
            except OSError as exc:
                log.warning("could not change the login item: %s", exc)
                self.model.note = tr("Could not change the start-at-login setting.")
            self.refresh()

        def _first_run(self, timer) -> None:
            timer.stop()
            self.show_window()

        def _first_ai_detection(self, timer) -> None:
            timer.stop()
            self.detect_ai_tools()

        def open_settings(self, _sender=None) -> None:
            """"Ayarlar…" in the menu: the main window on Genel."""
            self.show_window(GENERAL)

        def form_values(self) -> settings_form.FormValues:
            """What the Genel form shows when nothing is edited: the saved settings."""
            saved = jobs.saved_settings(self.config)
            has_bm = macos_bookmarks.has_bookmark(self.config.data_dir) if licensing.is_mas() else None
            return settings_form.initial_values(
                saved, self.settings, launchagent.is_installed(), has_folder_bookmark=has_bm
            )

        @property
        def window_open(self) -> bool:
            return self._window is not None and self._window.state.open

        def show_window(self, section: str | None = None) -> None:
            """Open the main window (or bring it forward); the Dock icon comes with it."""
            if self._uninstalling:
                return
            # AppKit assigns a window its Space role when it is created. A
            # window built as an accessory can join another app's full-screen
            # Space even after the app switches to regular activation policy.
            set_dock_icon(True)
            if self._window is None:
                from blackboard_sync.menubar.main_window import MainWindow

                self._window = MainWindow(
                    self.form_values(),
                    self.window_status(),
                    on_submit=self.settings_submitted,
                    on_action=self.window_action,
                    on_close=self._window_closed,
                    on_values=self.form_values,
                    on_open=self.open_recent,
                    on_reveal=self.reveal_file,
                    on_deadlines=self.deadline_page,
                    on_deadline=self.open_deadline,
                    on_announcements=lambda: announcements.load_rows(self.config),
                    on_open_announcement=self.open_announcement,
                    on_courses=lambda: courses.load_rows(self.config),
                    on_course_toggle=self.course_toggled,
                    on_section=self.section_shown,
                    recent_seen=self.model.recent_seen,
                    on_seen=self._save,
                )
            log.info("showing the main window")
            self._window.show(section)
            self.detect_ai_tools()
            self.refresh()

        def section_shown(self, section: str) -> None:
            if section in (OVERVIEW, GENERAL):
                self.detect_ai_tools()  # Home's AI card lists the tools; Settings lists the terminals
            self.refresh()

        def detect_ai_tools(self) -> None:
            """Look for the AI tools and terminals again in the background (a login shell may take a moment)."""
            if self._ai_detecting:
                return
            self._ai_detecting = True

            def work() -> None:
                try:
                    ai_launcher.DETECTOR.refresh()
                    ai_launcher.TERMINAL_DETECTOR.refresh()
                except Exception:  # never lose the flag; the card keeps what it knew
                    log.exception("Looking for the AI tools failed")
                AppHelper.callAfter(self._ai_detected)
            threading.Thread(target=work, daemon=True).start()

        def _ai_detected(self) -> None:
            self._ai_detecting = False
            self.model.finish_ai_detection(ai_launcher.DETECTOR.installed(),
                                           ai_launcher.TERMINAL_DETECTOR.installed())
            self.refresh()

        def open_ai_install(self) -> None:
            tool = ((self.model.ai_result.tool if self.model.ai_result is not None else None)
                    or ai_launcher.TOOLS.get(self.model.ai_cli) or ai_launcher.TOOLS[AI_CLAUDE])
            open_url(tool.install_url)

        def start_ai_launch(self, key: str | None = None, from_menu: bool = False) -> None:
            """Open the term folder with ``key`` (the menu item: the tool used last) in the chosen terminal."""
            if self.model.ai_launching:
                return
            if key is None:
                tool = ai_launcher.preferred_tool(self.model.ai_cli, self.model.ai_installed)
                if tool is None:
                    return
                key = tool.key
            self.model.ai_launching = True
            self.model.ai_result = None
            self.refresh()
            settings = self.settings
            launch_config = replace(self.config, dest=settings.dest)

            def work() -> None:
                result = jobs.run_ai_launch_guarded(key, settings.ai_resume, launch_config, settings.ai_terminal)
                AppHelper.callAfter(self._ai_launched, result, from_menu)

            threading.Thread(target=work, daemon=True).start()

        def _ai_launched(self, result: ai_launcher.LaunchResult, from_menu: bool = False) -> None:
            self.model.finish_ai_launch(result)
            # The launch looked again first.
            installed = ai_launcher.DETECTOR.installed()
            if installed is not None:
                self.model.ai_installed = installed
            terminals = ai_launcher.TERMINAL_DETECTOR.installed()
            if terminals is not None:
                self.model.ai_terminals = terminals
            if result.ok and result.tool is not None:
                self.settings = replace(self.settings, ai_cli=result.tool.key)
                jobs.save_ai_choice(self.config, self.settings)
            if (result.failure == ai_launcher.Failure.TERMINAL_FAILED
                    and result.folder is not None and result.folder.is_dir()):
                open_path(result.folder)
            self.refresh()
            if not from_menu and result.copied_command and result.folder is not None and licensing.is_mas():
                ai_launcher.open_mas_terminal(result.folder, self.settings.ai_terminal)
            if from_menu and not result.ok:
                self.show_window(OVERVIEW)

        def install_ai_helper(self) -> None:
            """The AI card's one-time setup in the Mac App Store build, then the tool that was clicked."""
            from blackboard_sync import mas_ai_helper

            result = self.model.ai_result
            tool = result.tool if result is not None else None
            try:
                error = mas_ai_helper.choose_and_install()
            except Exception as exc:
                log.exception("Installing the AI helper failed")
                error = str(exc)
            if error is None:  # cancelled: the card keeps asking
                return
            if error:
                self.model.ai_result = ai_launcher.LaunchResult(ai_launcher.Failure.HELPER_MISSING, tool,
                                                                error=error)
                self.refresh()
                return
            log.info("AI helper installed")
            self.model.ai_result = None
            if tool is not None:
                self.start_ai_launch(tool.key)  # checks the helper and starts the tool
            self.detect_ai_tools()  # the helper can tell which tools are installed now

        def copy_ai_command(self) -> None:
            """The last resort in the Mac App Store build: copy the command and open the folder in the terminal."""
            result = self.model.ai_result
            tool = (result.tool if result is not None else None) or ai_launcher.TOOLS.get(self.model.ai_cli)
            if tool is None or self.model.ai_launching:
                return
            config = replace(self.config, dest=self.settings.dest)
            self._ai_launched(ai_launcher.copy_command(tool.key, config, resume=self.settings.ai_resume))

        def course_toggled(self, course_id: str, enabled: bool) -> None:
            """A Dersler checkbox: save the choice; a course ticked again syncs right away."""
            try:
                courses.set_enabled(self.config, course_id, enabled)
            except OSError as exc:
                log.warning("Could not save the course choice: %s", exc)
                self.model.note = tr("Could not save the course choice: {error}").format(error=exc.strerror or exc)
            jobs.refresh_hidden_folders(self.config, self.model)
            if enabled and not self._uninstalling and self.model.account()[0] is not None:
                self.start_sync()  # does nothing while another job runs
            self.refresh()

        def window_action(self, action: str) -> None:
            """A button in the main window that acts right away instead of saving."""
            if action.startswith(AI_OPEN_PREFIX):
                self.start_ai_launch(action.removeprefix(AI_OPEN_PREFIX))
                return
            {
                "calendar_connect": lambda: self.start_calendar("connect"),
                "calendar_sync": self.start_calendar, "calendar_disconnect": self.disconnect_calendar,
                "sync": self.start_sync, "folder": self.open_school_folder, "login": self.start_login,
                "logout": self.logout,
                "check_updates": self.start_update_check, "update": self.start_update,
                REQUIRED_UPDATE_ACTION: self.start_required_update,
                "uninstall": self.start_uninstall, "pause": self.toggle_pause,
                "notebooklm_connect": self.connect_notebooklm,
                "notebooklm_sync": self.start_notebooklm, "notebooklm_disconnect": self.disconnect_notebooklm,
                "notebooklm_open": self.open_notebooklm,
                "ai_detect": self.detect_ai_tools,
                "ai_install": self.open_ai_install,
                AI_HELPER_ACTION: self.install_ai_helper,
                AI_COPY_ACTION: self.copy_ai_command,
                DEMO_ACTION: self.start_demo,
            }[action]()

        def open_notebooklm(self) -> None:
            """Gemini Notebook in the browser; in Safari for the Mac App Store build, which works through it."""
            if licensing.is_mas():
                from blackboard_sync.notebooklm import safari

                threading.Thread(target=safari.open_page, args=(notebooklm_store.APP_URL,), daemon=True).start()
            else:
                open_url(notebooklm_store.APP_URL)

        def connect_notebooklm(self) -> None:
            """The card's or Settings' Connect: the browser sign-in, or the Mac App Store build's guided setup."""
            if licensing.is_mas():
                self.open_safari_setup()
            else:
                self.start_notebooklm(NOTEBOOKLM_CONNECT)

        def open_safari_setup(self) -> None:
            """The guided Safari setup's window; brought to the front if it is already open."""
            from blackboard_sync.menubar.main_window_model import safari_setup_view
            from blackboard_sync.menubar.safari_setup_window import SafariSetupWindow
            from blackboard_sync.notebooklm.safari_setup import SafariSetup

            if self.model.notebooklm_busy is not None:
                return
            if self._safari_setup is None:
                setup = SafariSetup(self.config,
                                    on_change=lambda state: AppHelper.callAfter(self._safari_setup_changed, setup, state))
                self._safari_setup = setup
                self._safari_setup_window = SafariSetupWindow(self._safari_setup_action, self._safari_setup_closed)
                self.model.notebooklm_setup = True
                log.info("Gemini Notebook setup opened")
                setup.start()
            self._safari_setup_window.show(safari_setup_view(self._safari_setup.state))
            self.refresh()

        def _safari_setup_changed(self, setup, state) -> None:
            from blackboard_sync.menubar.main_window_model import safari_setup_view

            if setup is not self._safari_setup:
                return  # its window was closed in the meantime
            log.info("Gemini Notebook setup: %s%s%s", state.step, " (stuck)" if state.stuck else "",
                     f" extension {state.extension}" if state.step == "extension" else "")
            self._safari_setup_window.update(safari_setup_view(state))
            if state.done:
                self.model.notebooklm = notebooklm_store.status(self.config)
                self._safari_setup_window.show(safari_setup_view(state))  # back in front: it is finished
                self.refresh()

        def _safari_setup_action(self, action: str) -> None:
            if self._safari_setup is None:
                return
            if action == "sync":
                self._safari_setup_window.close()
                self.start_notebooklm()
                return
            self._safari_setup.act(action)

        def _safari_setup_closed(self) -> None:
            setup, self._safari_setup = self._safari_setup, None
            self._safari_setup_window = None
            self.model.notebooklm_setup = False
            if setup is not None:
                log.info("Gemini Notebook setup closed at %s", setup.state.step)
                setup.cancel()
            self.refresh()

        def start_demo(self) -> None:
            """Enter built-in offline Demo Mode after an explicit folder selection."""
            if self.model.busy is not None or self.model.update_required:
                return
            mas = licensing.is_mas()
            picked_url = None
            raw_dest = str(self._window.dest_field.stringValue()).strip() if self._window is not None else ""
            if mas and not raw_dest:
                if self._window is None or not self._window.choose_folder():
                    return
                raw_dest = str(self._window.dest_field.stringValue()).strip()
            try:
                dest = normalize_dest(raw_dest) if raw_dest else self.settings.dest
            except SettingsError as exc:
                if self._window is not None:
                    self._window.show_error(str(exc))
                return
            if self._window is not None:
                picked_url = self._window.picked_folder_url(dest)
            if mas:
                try:
                    dest = macos_bookmarks.save_bookmark(self.config.data_dir, dest, nsurl=picked_url)
                    macos_bookmarks.release_except(dest)
                except OSError as exc:
                    log.warning("could not save folder bookmark for demo mode: %s", exc)
                    if self._window is not None:
                        self._window.show_error(
                            tr("Choose the folder using “Choose…” so macOS grants access to it.")
                        )
                    return
            demo_settings = Settings(
                base_url=demo.DEMO_BASE_URL,
                dest=dest,
                check_updates=self.settings.check_updates,
                sync_interval_minutes=self.settings.sync_interval_minutes,
                language=self.settings.language,
                theme=self.settings.theme,
                auto_relogin=self.settings.auto_relogin,
                notebooklm_auto=self.settings.notebooklm_auto,
                ai_cli=self.settings.ai_cli,
                ai_resume=self.settings.ai_resume,
                ai_terminal=self.settings.ai_terminal,
            )
            try:
                save_settings(self.config.data_dir, demo_settings)
                demo.save_demo_session(self.config)
            except OSError as exc:
                log.warning("could not initialize demo mode: %s", exc)
                if self._window is not None:
                    self._window.show_error(tr("Could not save the settings: {error}").format(error=exc.strerror or exc))
                return
            self.config.base_url = demo.DEMO_BASE_URL
            self.config.dest = dest
            self.settings = demo_settings
            self.model.apply_settings(
                dest,
                school_changed=True,
                check_updates=demo_settings.check_updates,
                sync_interval_minutes=demo_settings.sync_interval_minutes,
                auto_relogin=demo_settings.auto_relogin,
                ai_resume=demo_settings.ai_resume,
                ai_terminal=demo_settings.ai_terminal,
            )
            self.model.note = ""
            jobs.refresh_session(self.config, self.model, self.settings)
            jobs.refresh_ai_term(self.config, self.model)
            if self._window is not None:
                self._window.set_values(self.form_values())
            self._save()
            self.refresh()
            self.start_sync()

        def _window_closed(self) -> None:
            """Only the window went: the menu bar icon, timers and jobs go on; the Dock icon leaves."""
            log.info("main window closed; the app keeps running in the menu bar")
            set_dock_icon(False)

        def settings_submitted(self, values: settings_form.FormValues, login: bool) -> tuple[str, str] | None:
            """Save the Genel form; returns (error, field) to show, None once saved."""
            try:
                submission = settings_form.submit(values, self.settings)
            except SettingsError as exc:
                return str(exc), exc.field
            choice = None
            mas = licensing.is_mas()
            picked_url = (
                self._window.picked_folder_url(submission.settings.dest) if self._window is not None else None
            )
            if mas:
                need_new_bookmark = submission.dest_changed or not macos_bookmarks.has_bookmark(self.config.data_dir)
                if need_new_bookmark and picked_url is None and not macos_bookmarks.is_active(submission.settings.dest):
                    return tr("Choose the folder using “Choose…” so macOS grants access to it."), "dest"
            files = jobs.synced_file_count(self.config, self.settings.dest) if submission.dest_changed else 0
            if files:
                # A running sync still writes into the old folder.
                if self.model.busy is not None:
                    return settings_form.T_BUSY, "dest"
                choice = self.ask_dest_choice(self.settings.dest, submission.settings.dest, files)
                if choice is None:
                    return settings_form.T_DEST_NOT_CHANGED, "dest"
            if mas and (submission.dest_changed or picked_url is not None or not macos_bookmarks.has_bookmark(self.config.data_dir)):
                try:
                    resolved_dest = macos_bookmarks.save_bookmark(
                        self.config.data_dir, submission.settings.dest, nsurl=picked_url
                    )
                    submission = replace(submission, settings=replace(submission.settings, dest=resolved_dest))
                    if choice != settings_form.DEST_MOVE:
                        macos_bookmarks.release_except(resolved_dest)
                except OSError as exc:
                    log.warning("could not save security-scoped bookmark: %s", exc)
                    return tr("Choose the folder using “Choose…” so macOS grants access to it."), "dest"
            try:
                save_settings(self.config.data_dir, submission.settings)
            except OSError as exc:
                log.warning("could not save the settings: %s", exc)
                return tr("Could not save the settings: {error}").format(error=exc.strerror or exc), "dest"
            self.config.base_url = submission.settings.base_url
            self.config.dest = submission.settings.dest
            log.info(
                "settings saved: %s, dest %s", submission.settings.base_url, submission.settings.dest
            )
            self.settings = submission.settings
            self.model.apply_settings(
                submission.settings.dest,
                submission.school_changed,
                submission.settings.check_updates,
                submission.settings.sync_interval_minutes,
                dest_choice=choice,
                auto_relogin=submission.settings.auto_relogin,
                ai_resume=submission.settings.ai_resume,
                ai_terminal=submission.settings.ai_terminal,
            )
            jobs.refresh_ai_term(self.config, self.model)
            if submission.autostart != launchagent.is_installed():
                self.toggle_autostart()
            self._save()
            self.start_next()  # a move goes before signing in to a new school
            if submission.needs_login(login):
                if self.model.busy is None:
                    self.start_login()
                elif self.model.busy != "login" or submission.school_changed:
                    self._login_after_job = True
            self.refresh()
            if submission.language_changed:
                # After the window has taken the saved values back.
                AppHelper.callAfter(self.offer_language_restart)
            return None

        def offer_language_restart(self) -> None:
            """The language is read when the app starts: offer to start again in the new one now."""
            if rumps.alert(settings_form.T_LANGUAGE_RESTART_TITLE, settings_form.T_LANGUAGE_RESTART,
                           ok=settings_form.T_RESTART_NOW, cancel=settings_form.T_LATER) == 1:
                self.restart()

        def restart(self) -> None:
            """Start a new copy that takes over once this one has quit, then quit."""
            try:
                jobs.relaunch(self.config)
            except OSError as exc:
                log.warning("could not restart: %s", exc)
                self.model.note = tr("Could not restart Blackboard Sync; quit it and open it again.")
                self.refresh()
                return
            self.quit()

        def ask_dest_choice(self, old: Path, new: Path, files: int) -> str | None:
            from blackboard_sync.menubar.main_window import ask_dest_choice

            return ask_dest_choice(old, new, files)

        def notification_clicked(self, notification) -> None:
            if self._uninstalling:
                return
            data = notification.data if isinstance(notification.data, dict) else {}
            if data.get("action") == "login":
                self.start_login()
            elif data.get("action") == "update":
                self.start_update()
            elif data.get("deadline"):
                self.open_deadline(data["deadline"])
            elif data.get("open"):
                path = Path(data["open"])
                open_path(path if path.exists() else self.model.root)

        def start_uninstall(self, _sender=None) -> None:
            from blackboard_sync.menubar.main_window import ask_uninstall

            if self.model.busy or self.model.updates.busy or self.model.calendar_busy or self.model.notebooklm_busy:
                rumps.alert("Blackboard Sync", uninstall.BUSY)
                return
            self._uninstalling = True  # modal dialogs also run timers/wake events
            self._timer.stop()
            choice = ask_uninstall(sync_root(self.settings.dest))
            if choice is None:
                self._uninstalling = False
                self._timer.start()
                return
            if self.window_open:
                self._window.close()
            try:
                self.config.dest = self.settings.dest
                warnings = uninstall.uninstall(
                    self.config, choice, before_cleanup=self._prepare_uninstall,
                    owns_app_lock=True, app_cleanup=lambda: [],
                )
            except (BlackboardSyncError, OSError) as exc:
                rumps.alert("Blackboard Sync", str(exc))
                self._uninstalling = False
                self._timer.start()
                return
            if warnings:
                rumps.alert("Blackboard Sync", "\n\n".join(warnings))
            warnings = uninstall.remove_app()
            if warnings:
                rumps.alert("Blackboard Sync", "\n\n".join(warnings))
            self.quit()

        def _prepare_uninstall(self) -> None:
            lock = getattr(self, "_lifetime_lock", None)
            if lock is not None:
                lock.close()
            uninstall.close_file_logs()

        def quit(self, _sender=None) -> None:
            jobs.notebooklm_child.stop()  # safe at any moment; the next run goes on from there
            rumps.quit_application()

        # -- drawing -----------------------------------------------------
        def toggle_pause(self, _sender=None) -> None:
            """Duraklat / Devam et: pausing also ends a sync that is running right now."""
            if self.model.paused:
                self.model.resume(jobs.utcnow())
                log.info("sync resumed")
                self._save()
                self.tick()
                return
            self.model.pause()
            if self.model.calendar_busy == "sync":
                self._calendar_cancel.set()
            if self.model.notebooklm_busy == NOTEBOOKLM_SYNC:
                jobs.notebooklm_child.stop()
            log.info("sync paused")
            if self.model.busy == "sync":
                jobs.stop_sync()  # the worker reports "paused" and frees the job slot
            self._save()
            self.refresh()

        def notify(self, note: Notification) -> None:
            try:
                rumps.notification(note.title, None, note.message, data=note.data)
            except RuntimeError:
                if licensing.is_mas():
                    log.debug("Notification unavailable in sandbox: %s", note.title)
                    return
                # No notification center for this Python (see README); a plain
                # notification still tells the student, without click action.
                script = "display notification %s with title %s" % (
                    _applescript_str(note.message),
                    _applescript_str(note.title),
                )
                subprocess.Popen(["osascript", "-e", script], stdin=subprocess.DEVNULL)

        def deadline_page(self):
            return deadlines.load_calendar(self.config, self.settings.dest)

        def window_status(self):
            """What the main window draws; Home's greeting line counts the saved due dates."""
            return jobs.window_status(self.config, self.model, jobs.utcnow(), self.settings.dest)

        def refresh(self) -> None:
            jobs.refresh_session(self.config, self.model, self.settings)
            self.model.autostart = launchagent.is_installed()
            self._draw_icon(self.model.icon())
            if self.window_open:
                self._window.update_status(self.window_status())
            menu = self.model.menu(jobs.utcnow())
            if menu == self._drawn:
                return
            self._drawn = menu
            forget_menu_items(self.menu)
            self.menu.clear()
            def render(entry):
                if not entry.title:
                    return rumps.separator
                actions = {
                    "sync": self.start_sync, "login": self.start_login,
                    "folder": self.open_school_folder, "settings": self.open_settings,
                    "quit": self.quit, "open": lambda _s: self.open_recent(entry.value),
                    "update": self.start_update, REQUIRED_UPDATE_ACTION: self.start_required_update,
                    "pause": self.toggle_pause,
                    "ai_open": lambda _s: self.start_ai_launch(from_menu=True),
                }
                item = rumps.MenuItem(entry.title, callback=actions.get(entry.action) if entry.enabled else None)
                item.state = int(entry.checked)
                if entry.warning:
                    item._menuitem.setAttributedTitle_(NSAttributedString.alloc().initWithString_attributes_(
                        entry.title, {NSForegroundColorAttributeName: NSColor.systemRedColor()}
                    ))
                for child in entry.children:
                    item.add(render(child))
                return item
            self.menu.update([render(entry) for entry in menu.entries])

        def logout(self, _sender=None) -> None:
            if self.model.busy is not None:
                return
            if rumps.alert(tr("Sign out?"),
                           tr("All sign-in data is removed; you will need to enter your school details "
                              "again to sign in. Your downloaded files are kept."),
                           ok=tr("Sign out"), cancel=tr("Cancel")) != 1:
                return
            was_demo = demo.is_demo_url(self.settings.base_url)
            try:
                warnings = jobs.logout(self.config)
                if warnings:
                    self.model.note = warnings[0]
            except OSError:
                self.model.note = tr("Could not sign out.")
            if was_demo:
                for path in (
                    self.config.state_file,
                    self.config.last_run_file,
                    self.config.courses_file,
                    jobs.menubar_state_file(self.config),
                ):
                    path.unlink(missing_ok=True)
                if licensing.is_mas():
                    self.config.settings_file.unlink(missing_ok=True)
                    self.model.configured = False
                self.model.last = None
                self.model.recent.clear()
                self.model.courses.clear()
                self.model.activity_log.clear()
                self.model.note = ""
                if self._window is not None:
                    self._window.set_values(self.form_values())
            self.refresh()

        def _draw_icon(self, icon: Icon) -> None:
            status_item = getattr(getattr(self, "_nsapp", None), "nsstatusitem", None)
            if status_item is None or icon == self._drawn_icon:
                return
            self._drawn_icon = icon
            image = symbol_image(icon)
            if image is None:
                status_item.setImage_(None)
                status_item.setTitle_(FALLBACK_TITLES[icon])
            else:
                status_item.setTitle_("")
                status_item.setImage_(image)

        def _save(self) -> None:
            try:
                jobs.save_model(self.config, self.model)
            except OSError as exc:
                log.warning("could not save menu bar state: %s", exc)

    return MenuBarApp()


def _applescript_str(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="blackboard-sync-menubar",
        description="Menu bar app that syncs Blackboard every hour and notifies about new files.",
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--detach", action="store_true", help="start in the background and return")
    # The login item starts the app quietly: menu bar icon only, no window.
    group.add_argument("--background", action="store_true", help="start without opening the main window")
    group.add_argument("--enable-autostart", action="store_true", help="start the app at every login")
    group.add_argument("--disable-autostart", action="store_true", help="stop starting the app at login")
    # A copy started by ``restart`` (a new language): it waits for the old one to quit.
    parser.add_argument(jobs.RESTARTING, action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    config = Config.from_env()

    if args.enable_autostart:
        print(f"Installed {launchagent.install(jobs.log_file(config))}; the app now starts at login.")
        return 0
    if args.disable_autostart:
        removed = launchagent.remove()
        print("Removed the login item." if removed else "The login item was not installed.")
        return 0
    if args.detach:
        return jobs.detach(config)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    jobs.log_to_file(config)
    lock = jobs.wait_for_instance(config) if args.restarting else jobs.single_instance(config)
    if lock is None:
        print("The Blackboard Sync menu bar app is already running.", file=sys.stderr)
        if not args.background:
            log.info("already running; asking it to show its window")
            request_window(config)
        return 0
    # Refresh older login items (now started with --background) without enabling
    # autostart or restarting launchd; no-op in MAS builds (SMAppService).
    try:
        launchagent.refresh_if_installed(jobs.log_file(config))
    except OSError as exc:
        log.warning("could not refresh the login item: %s", exc)
    from AppKit import NSApplication, NSApplicationActivationPolicyAccessory

    # A menu bar app: no Dock icon, no app menu until the main window opens.
    NSApplication.sharedApplication().setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    quiet_launch = args.background or launchagent.launched_as_login_item()
    show_window = shows_window_at_launch(quiet_launch, jobs.is_configured(config))
    app = build_app(config, show_window=show_window)
    app._lifetime_lock = lock
    log.info("menu bar app started (dest %s, window %s)", app.settings.dest, show_window)
    app.run()
    lock.close()
    return 0

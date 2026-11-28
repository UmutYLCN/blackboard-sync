"""Everything the menu bar app decides, kept free of any GUI code.

The GUI layer (``app.py``) only forwards events here (a timer tick, a finished
sync or sign-in, a click) and draws what this module returns: the icon state,
the menu model and the notifications to post. That keeps scheduling, session
expiry handling and all user-facing text testable without a GUI session.

User-facing strings go through ``i18n.tr``: English, or Turkish when the
student chose it in Settings.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from pathlib import Path
from typing import Callable

from blackboard_sync import __version__, ai_launcher, licensing, term_confirm
from blackboard_sync.errors import EXIT_LOCKED, EXIT_LOGIN_REQUIRED, EXIT_OK
from blackboard_sync.i18n import ntr, tr
from blackboard_sync.inapp import INAPP
from blackboard_sync.licensing import LicenseKind, LicenseState
from blackboard_sync.min_version import MinVersionResult
from blackboard_sync.report import UNAVAILABLE_STATUSES
from blackboard_sync.session_refresh import EXPIRED, REFRESHED, RefreshResult, SessionCare
from blackboard_sync.settings import DEFAULT_SYNC_INTERVAL_MINUTES, Settings, normalize_sync_interval
from blackboard_sync.system import sync_root
from blackboard_sync.updater import CheckResult, Release, is_newer

# The default interval; the student picks another one in the settings window.
SYNC_INTERVAL = timedelta(minutes=DEFAULT_SYNC_INTERVAL_MINUTES)
FIRST_SYNC_DELAY = timedelta(seconds=30)
# After a network error or while another sync holds the lock, try again sooner
# than the regular schedule (e.g. right after waking up the network may be down);
# never later than the interval itself.
RETRY_DELAY = timedelta(minutes=10)
RECENT_LIMIT = 10
# Looking for a new app version: once a day, not right at start-up, and after
# a failed check (offline, rate limited) again an hour later.
UPDATE_INTERVAL = timedelta(days=1)
UPDATE_FIRST_DELAY = timedelta(minutes=2)
UPDATE_RETRY_DELAY = timedelta(hours=1)
# Store trial and offline-grace re-checks; full licenses listen to OfflineLicensesChanged instead.
LICENSE_CHECK_INTERVAL = timedelta(minutes=30)
LICENSE_RETRY_INTERVAL = timedelta(minutes=15)

# (report key, label after one, label after more): "1 new file", "2 new files".
CHANGE_LABELS = (
    ("new_files", tr("new file"), tr("new files")),
    ("updated_files", tr("updated file"), tr("updated files")),
    ("new_notes", tr("new note"), tr("new notes")),
    ("updated_notes", tr("updated note"), tr("updated notes")),
    ("new_announcements", tr("new announcement"), tr("new announcements")),
    ("updated_announcements", tr("updated announcement"), tr("updated announcements")),
    ("skipped_large_files", tr("large file not downloaded"), tr("large files not downloaded")),
)
# Report key -> what happened, for Sync activity (the same words the window shows).
ENTRY_KINDS = {
    "new_files": "new_file",
    "updated_files": "updated_file",
    "new_notes": "new_note",
    "updated_notes": "updated_note",
    "new_announcements": "new_announcement",
    "updated_announcements": "updated_announcement",
}
ENTRY_LABELS = {
    "new_file": tr("Successfully downloaded"),
    "updated_file": tr("Updated"),
    "new_note": tr("Note saved"),
    "updated_note": tr("Note updated"),
    "new_announcement": tr("Announcement saved"),
    "updated_announcement": tr("Announcement updated"),
}
ACTIVITY_LIMIT = 300
CALENDAR_NOTICE_SECONDS = 12  # how long the "Connect did not finish" message stays on the calendar card

# What "Recent downloads" lists: things that appeared or changed locally.
RECENT_KEYS = ("new_files", "updated_files", "new_notes", "new_announcements")

STATUS_BY_EXIT = {EXIT_OK: "ok", EXIT_LOGIN_REQUIRED: "login_required", EXIT_LOCKED: "locked"}

# Menu text
T_SYNC_NOW = tr("Sync now")
T_SYNCING = tr("Syncing…")
T_LOGIN = tr("Sign in")
T_LOGGING_IN = tr("Waiting for sign-in…")
T_LOGOUT = tr("Sign out")
T_EXPIRED = tr("⚠ Session expired — Sign in")
T_RECENT = tr("Recent downloads")
T_RECENT_EMPTY = tr("Nothing new yet")
T_PAUSE = tr("Pause syncing")
T_RESUME = tr("Resume syncing")
T_PAUSED = tr("Paused")
T_SETTINGS = tr("Settings…")
T_QUIT = tr("Quit")
T_AUTO_SYNC_OFF = tr("automatic sync off")
T_CHECK_NOW = tr("Check now")
T_CHECKING_UPDATES = tr("Checking for updates…")
T_DOWNLOADING_UPDATE = tr("Downloading update…")
T_UPDATE_WAIT = tr("Wait for the running job to finish before updating, then try again.")


def open_folder_title(root: Path) -> str:
    """The menu item that opens the folder the files are in, named after it: "Open University folder"."""
    return tr("Open {folder} folder").format(folder=root.name or root)


# Update actions of the menu row and the settings window. "check_updates"
# checks right away; "update" downloads the release in
# ``AppModel.updates.available`` and installs it (macOS: swap the app in and
# restart it, or open the .dmg where it cannot; Windows: run the silent
# installer and quit).
UPDATE_ACTIONS = ("check_updates", "update")
REQUIRED_UPDATE_ACTION = "required_update"


# Sync and discovery jobs. Every "sync" mirrors Blackboard: files that were
# deleted or broke are downloaded again (``sync.Syncer.present``).
SYNC_JOBS = ("sync",)
# Moves the downloaded files into a new destination folder (``relocate.py``); with
# ``move_from`` equal to ``dest`` it only moves the files of an older version
# from the chosen folder into its University folder (``relocate.migrate_to_root``).
MOVE_JOB = "move"
# A look at the session between syncs (``session_refresh``). Takes the job slot so no
# sync reads the session while it is replaced, and is otherwise invisible.
SESSION_JOB = "session"

# The things the NotebookLM slot runs (``AppModel.notebooklm_busy``).
NOTEBOOKLM_CONNECT, NOTEBOOKLM_SYNC = "connect", "sync"

# What happens to the downloaded files when the destination folder changes:
# move them over, or download them again into the new folder (the old one is
# left alone; a sync fills the new folder as soon as the student is signed in).
DEST_MOVE, DEST_REFETCH = "move", "refetch"


def sync_arguments(job: str, settings: Settings) -> list[str]:
    """CLI arguments for a sync job with the settings from the settings window."""
    return ["--base-url", settings.base_url, "sync", "--json", "--dest", str(settings.dest), "--confirm-first"]


def login_arguments(settings: Settings) -> list[str]:
    """CLI arguments for signing in to the school from the settings window."""
    return ["--base-url", settings.base_url, "login"]


class Icon(str, Enum):
    IDLE = "idle"
    SYNCING = "syncing"
    EXPIRED = "expired"
    ERROR = "error"
    PAUSED = "paused"


@dataclass
class CourseChange:
    code: str
    folder: str  # relative to the University folder (``AppModel.root``)
    counts: dict[str, int]
    recent_paths: list[str]  # relative to the University folder
    name: str = ""

    @property
    def changes(self) -> int:
        return sum(self.counts.values())


@dataclass(frozen=True)
class FailedFile:
    """One file download that failed during a sync run."""

    course: str
    name: str
    status: int | None = None  # HTTP status when Blackboard answered, else None (network/OS error)
    link: str = ""

    @property
    def unavailable(self) -> bool:
        return self.status in UNAVAILABLE_STATUSES


@dataclass
class RunOutcome:
    """The result of one ``blackboard-sync sync --json`` run."""

    status: str  # ok | login_required | locked | error | confirm
    message: str = ""
    finished_at: datetime | None = None
    dest: str = ""
    courses: list[CourseChange] = field(default_factory=list)
    warning_count: int = 0
    unreadable_courses: int = 0  # courses whose content could not be read at all
    failed_files: list[FailedFile] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)  # non-file warnings
    unstable_network: bool = False
    # The sync first moved files of an older version into the University folder.
    moved_into_root: int = 0
    left_outside_root: int = 0  # ...and these could not be moved
    # Every file, note and announcement the run brought: (course code, path, kind) with a kind of ENTRY_KINDS.
    entries: list[tuple[str, str, str]] = field(default_factory=list)
    # Status ``confirm``: the card to show before the first download at a school (``term_confirm``).
    confirm: dict | None = None

    @property
    def changed(self) -> list[CourseChange]:
        return [c for c in self.courses if c.changes]

    @property
    def found_nothing(self) -> bool:
        """The sync found no course at all on Blackboard (its message says so); unticked courses do not count."""
        return self.status == "ok" and not self.courses and bool(self.message)

    @classmethod
    def from_report(cls, data: dict) -> "RunOutcome":
        courses = []
        entries: list[tuple[str, str, str]] = []
        failed_files: list[FailedFile] = []
        warnings: list[str] = [str(w) for w in data.get("warnings") or [] if w]
        for c in data.get("courses") or []:
            counts = {
                key: (int(c.get(key) or 0) if key == "skipped_large_files" else len(c.get(key) or []))
                for key, _one, _many in CHANGE_LABELS
            }
            recent = [p for key in RECENT_KEYS for p in c.get(key) or []]
            code = c.get("code") or c.get("name") or "?"
            entries.extend((code, p, kind) for key, kind in ENTRY_KINDS.items() for p in c.get(key) or [])
            course_failed = []
            for entry in c.get("failed_files") or []:
                if isinstance(entry, dict) and entry.get("name"):
                    status = entry.get("status")
                    course_failed.append(FailedFile(
                        course=code,
                        name=str(entry["name"]),
                        status=status if isinstance(status, int) and not isinstance(status, bool) else None,
                        link=str(entry.get("link") or ""),
                    ))
            failed_files.extend(course_failed)
            if not c.get("content_error") and not course_failed:
                warnings.extend(str(w) for w in c.get("warnings") or [] if w)
            courses.append(
                CourseChange(
                    name=c.get("name") or "",
                    code=code,
                    folder=c.get("folder") or "",
                    counts=counts,
                    recent_paths=recent,
                )
            )
        return cls(
            status=data.get("status") or "error",
            message=data.get("message") or "",
            finished_at=parse_iso(data.get("finished_at")),
            dest=data.get("dest") or "",
            courses=courses,
            warning_count=len(data.get("warnings") or []) + sum(
                len(c.get("warnings") or []) for c in data.get("courses") or []),
            unreadable_courses=sum(1 for c in data.get("courses") or [] if c.get("content_error")),
            failed_files=failed_files,
            warnings=warnings,
            unstable_network=bool(data.get("unstable_network")),
            moved_into_root=data.get("moved_into_root") or 0,
            left_outside_root=len(data.get("left_outside_root") or []),
            entries=entries,
            confirm=data.get("confirm") if isinstance(data.get("confirm"), dict) else None,
        )


def sync_interval(minutes: int) -> timedelta | None:
    """The scheduling interval for a setting value; None for 0 (only by hand)."""
    minutes = normalize_sync_interval(minutes)
    return timedelta(minutes=minutes) if minutes else None


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def parse_sync_output(stdout: str, returncode: int, stderr: str, now: datetime) -> RunOutcome:
    """Turn the output of ``sync --json`` into a RunOutcome.

    The JSON summary is authoritative; the exit code is the fallback when the
    process died before printing it (e.g. a crash or a missing install).
    """
    try:
        data = json.loads(stdout)
    except ValueError:
        data = None
    if isinstance(data, dict) and data.get("status"):
        outcome = RunOutcome.from_report(data)
    else:
        lines = [line for line in (stderr or "").strip().splitlines() if line.strip()]
        outcome = RunOutcome(
            status=STATUS_BY_EXIT.get(returncode, "error"),
            message=lines[-1] if lines else f"blackboard-sync exited with status {returncode}",
        )
    if outcome.finished_at is None:
        outcome.finished_at = now
    return outcome


def course_line(course: CourseChange) -> str:
    """e.g. "CSE303: 2 new files, 1 new announcement"."""
    return f"{course.code}: {counts_text(course.counts)}"


def counts_text(counts: dict[str, int]) -> str:
    parts = [f"{counts[key]} {one if counts[key] == 1 else many}"
             for key, one, many in CHANGE_LABELS if counts.get(key)]
    return ", ".join(parts) if parts else tr("nothing new")


def format_time(when: datetime, now: datetime) -> str:
    """Local clock time; with the day when it was not today."""
    local, local_now = when.astimezone(), now.astimezone()
    if local.date() == local_now.date():
        return local.strftime("%H:%M")
    if local.date() == (local_now - timedelta(days=1)).date():
        return tr("yesterday {time}").format(time=local.strftime("%H:%M"))
    return local.strftime("%d.%m %H:%M")


@dataclass
class MenuEntry:
    title: str = ""  # empty means separator
    action: str | None = None
    value: str = ""
    enabled: bool = True
    checked: bool = False
    warning: bool = False
    children: list["MenuEntry"] = field(default_factory=list)


def capitalize(text: str) -> str:
    return text[:1].upper() + text[1:]


def shorten(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


@dataclass
class Notification:
    title: str
    message: str
    data: dict  # passed back on click: {"open": path} or {"action": "login"}


def changes_notification(outcome: RunOutcome, dest: Path) -> Notification | None:
    """One notification per run with new items; None when nothing is new.

    Clicking it opens the course folder, or the folder that contains all the
    changed courses (normally the term folder) when several courses changed.
    """
    changed = outcome.changed
    if outcome.status != "ok" or not changed:
        return None
    folders = [str(dest / c.folder) for c in changed]
    target = folders[0] if len(folders) == 1 else os.path.commonpath(folders)
    return Notification(
        title=tr("Blackboard: new content"),
        message="\n".join(course_line(c) for c in changed),
        data={"open": target},
    )


def no_courses_notification(outcome: RunOutcome, dest: Path) -> Notification:
    """The sync found no course at all, so the current term could not be determined (said once, not every run)."""
    return Notification(title=tr("Blackboard: no courses found"), message=outcome.message, data={"open": str(dest)})


def update_notification(release: Release) -> Notification:
    return Notification(
        title=tr("Blackboard Sync {version} is ready — Update").format(version=release.version),
        message=tr("Click to download the new version."),
        data={"action": "update"},
    )


def login_waiting_line(method: str) -> str:
    """The status line while signing in, naming where: a browser or the app's window."""
    if method == INAPP:
        return tr("Waiting for you to sign in in the window that opened…")
    if method:
        return tr("Waiting for you to sign in in {browser}…").format(browser=method)
    return tr("Waiting for you to sign in in the browser…")


def files(count: int) -> str:
    """ "1 file", "12 files"."""
    return ntr("{n} file", "{n} files", count).format(n=count)


def warnings_text(count: int) -> str:
    return ntr("{n} warning", "{n} warnings", count).format(n=count)


def move_summary(moved: int, kept: int) -> str:
    """ "12 files moved to the new folder." plus what stayed behind, if anything."""
    text = tr("{files} moved to the new folder.").format(files=files(moved)) if moved else tr("No files were moved.")
    if kept:
        text += " " + tr("{files} could not be moved and stayed in the old folder.").format(files=files(kept))
    return text


def root_move_summary(moved: int, kept: int, root: Path) -> str:
    """ "12 files moved to the University folder." plus what stayed behind, if anything."""
    name = root.name or str(root)
    text = (tr("{files} moved to the {folder} folder.").format(files=files(moved), folder=name) if moved
            else tr("No files were moved."))
    if kept:
        text += " " + tr("{files} could not be moved and stayed where they were.").format(files=files(kept))
    return text


def login_notification() -> Notification:
    return Notification(
        title=tr("Blackboard session expired"),
        message=tr("Choose “Sign in” in the menu to get new files."),
        data={"action": "login"},
    )


@dataclass
class UpdateState:
    """When to look for a new app version and what was found.

    ``checked_at``, ``notified`` and ``available`` are saved in menubar.json so
    a restart neither checks again before a day has passed nor repeats the
    notification for a version the student was already told about.
    ``installing`` is the version the macOS app quit to swap in; the app it
    restarts reads it back to tell whether the swap took effect.
    """

    checked_at: datetime | None = None  # last check that got an answer
    notified: str = ""  # the version a notification was posted for
    available: Release | None = None
    not_before: datetime | None = None  # start-up delay or retry after a failed check
    busy: str | None = None  # "check" | "download" (until the app quits to install)
    installing: str = ""

    def due(self, now: datetime, enabled: bool) -> bool:
        if not enabled or self.busy is not None:
            return False
        if self.not_before is not None and now < self.not_before:
            return False
        # A check time in the future means the clock was changed: check anyway.
        return self.checked_at is None or not self.checked_at <= now < self.checked_at + UPDATE_INTERVAL

    def begin(self, job: str) -> bool:
        if self.busy is not None or (job == "download" and self.available is None):
            return False
        self.busy = job
        return True

    def finish_check(self, result: CheckResult, now: datetime, manual: bool) -> list[Notification]:
        """Record a check; scheduled checks notify once per version, manual ones always answer."""
        self.busy = None
        if result.status == "unknown":
            self.not_before = now + UPDATE_RETRY_DELAY
            if manual:
                return [Notification(
                    tr("Could not check for updates"),
                    tr("Check your internet connection and try again later."),
                    {},
                )]
            return []
        self.checked_at = now
        self.not_before = None
        self.available = result.release
        release = result.release
        if release is not None and (manual or release.version != self.notified):
            self.notified = release.version
            return [update_notification(release)]
        if manual and release is None:
            return [Notification(tr("Blackboard Sync is up to date"),
                                 tr("You have the latest version ({version}).").format(version=__version__), {})]
        return []

    def finish_download(self, error: str = "") -> list[Notification]:
        self.busy = None
        if error:
            return [Notification(tr("Could not install the update"), error, {})]
        return []

    def finish_install(self, current: str = __version__) -> list[Notification]:
        """After the restart that followed an in-place update: did it take effect?"""
        version, self.installing = self.installing, ""
        if not version:
            return []
        if version == current:
            return [Notification(
                tr("Blackboard Sync was updated to {version}").format(version=version),
                tr("Your settings and downloaded course files were kept."),
                {},
            )]
        return [Notification(
            tr("Could not install the update"),
            tr("Blackboard Sync {version} could not be put in place; version {current} is still in use.").format(
                version=version, current=current),
            {},
        )]

    def menu_entry(self) -> MenuEntry | None:
        """The menu row, only while a new version is waiting or downloading."""
        if self.busy == "download":
            return MenuEntry(T_DOWNLOADING_UPDATE, enabled=False)
        if self.available is not None:
            return MenuEntry(tr("Update available: {version} — Update").format(version=self.available.version), "update")
        return None

    def saved_state(self) -> dict:
        return {
            "checked_at": self.checked_at.isoformat() if self.checked_at else None,
            "notified": self.notified,
            "available": self.available.to_dict() if self.available else None,
            "installing": self.installing,
        }

    @classmethod
    def load(cls, data: dict | None, now: datetime, current: str = __version__) -> "UpdateState":
        data = data if isinstance(data, dict) else {}
        available = None
        try:
            if data.get("available"):
                available = Release.from_dict(data["available"])
        except (TypeError, ValueError):
            available = None
        if available is not None and not is_newer(available.version, current):
            available = None  # already installed
        notified = data.get("notified")
        installing = data.get("installing")
        return cls(
            checked_at=parse_iso(data.get("checked_at")),
            notified=notified if isinstance(notified, str) else "",
            installing=installing if isinstance(installing, str) else "",
            available=available,
            not_before=now + UPDATE_FIRST_DELAY,
        )


@dataclass
class RecentItem:
    path: str  # relative to the University folder
    course: str
    at: str  # ISO timestamp

    @property
    def label(self) -> str:
        return shorten(f"{self.course} · {Path(self.path).name}", 60)


@dataclass
class ActivityItem:
    """One line of Sync activity: something a sync brought, newest first."""

    path: str  # relative to the University folder
    course: str
    at: str  # ISO timestamp
    kind: str  # a value of ENTRY_KINDS
    size: int | None = None  # bytes, when the file was there to measure

    @property
    def label(self) -> str:
        return ENTRY_LABELS.get(self.kind, ENTRY_LABELS["new_file"])


def file_size(path: Path) -> int | None:
    try:
        return path.stat().st_size if path.is_file() else None
    except OSError:
        return None


class RecentSeen:
    """Unread download versions, with badges frozen for one overview visit.

    Per-row markers keep downloads below the fold unread. A new download of
    the same path has a new timestamp, so it becomes unread again.
    """

    def __init__(self, saved=None, clock: Callable[[], float] = time.monotonic):
        self.seen = {path: at for path, at in (saved.items() if isinstance(saved, dict) else [])
                     if isinstance(path, str) and isinstance(at, str) and parse_iso(at)}
        self.clock = clock
        self.snapshot: dict[str, str] | None = None
        self.started: dict[tuple[str, str], float] = {}
        self.last_sample: float | None = None

    def show(self) -> None:
        if self.snapshot is None:
            self.snapshot = dict(self.seen)
            self.reset_exposure()

    def hide(self) -> None:
        self.snapshot = None
        self.reset_exposure()

    def reset_exposure(self) -> None:
        self.started.clear()
        self.last_sample = None

    def is_new(self, path: str, at: str, now: datetime) -> bool:
        when = parse_iso(at)
        markers = self.seen if self.snapshot is None else self.snapshot
        return bool(when and timedelta(0) <= now - when <= timedelta(days=7)
                    and markers.get(path) != at)

    def observe(self, visible: list[tuple[str, str]], active: bool) -> bool:
        """Sample on-screen rows every 250 ms; return whether storage changed.

        Focus loss, scrolling away, and a stalled timer (including sleep) break
        continuous exposure. Seeing a row persists it without changing this
        visit's snapshot, so its badge remains until the list is shown again.
        """
        if not active or self.snapshot is None:
            self.reset_exposure()
            return False
        now = self.clock()
        if self.last_sample is not None and now - self.last_sample > 1:
            self.started.clear()
        self.last_sample = now
        keys = set(visible)
        self.started = {key: start for key, start in self.started.items() if key in keys}
        changed = False
        for path, at in keys:
            if self.seen.get(path) == at:
                continue
            start = self.started.setdefault((path, at), now)
            if now - start >= 3:
                self.seen[path] = at
                changed = True
        return changed

    def opened(self, item: RecentItem) -> bool:
        changed = self.seen.get(item.path) != item.at
        self.seen[item.path] = item.at
        if self.snapshot is not None:
            self.snapshot[item.path] = item.at
        return changed

    def saved_state(self, recent: list[RecentItem]) -> dict[str, str]:
        # The list is capped at ten rows; don't accumulate old markers forever.
        return {item.path: item.at for item in recent if self.seen.get(item.path) == item.at}


@dataclass
class MenuModel:
    status_lines: list[str]  # the two lines at the top (plus a transient note)
    sync_title: str
    sync_enabled: bool
    recent: list[tuple[str, str]]  # (label, path relative to the University folder)
    entries: list[MenuEntry] = field(default_factory=list)


def unique_labels(entries: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Menu items are keyed by their text, so equal names get " (2)", " (3)"."""
    seen: dict[str, int] = {}
    result = []
    for label, value in entries:
        seen[label] = seen.get(label, 0) + 1
        result.append((label if seen[label] == 1 else f"{label} ({seen[label]})", value))
    return result


def open_target(root: Path, rel_path: str, exists: Callable[[Path], bool] = Path.exists) -> Path | None:
    """What "Son indirilenler" opens: the file, else the nearest existing folder."""
    path = root / rel_path
    while True:
        if exists(path):
            return path
        if path == root or root not in path.parents:
            return None
        path = path.parent


class AppModel:
    """State machine behind the menu bar app.

    Only one job (a sync or a sign-in) runs at a time; the scheduler never
    starts a sync while one is busy, and the CLI's lock file covers syncs that
    were started elsewhere (exit status 4, retried later). Until the settings
    window has been saved once (``configured``), nothing is synced on a
    schedule.
    """

    def __init__(
        self,
        dest: Path,
        now: datetime,
        last: RunOutcome | None = None,
        recent: list[RecentItem] | None = None,
        login_prompted: bool = False,
        autostart: bool = False,
        configured: bool = True,
        session: dict | None = None,
        session_expired: bool = False,
        courses: list[CourseChange] | None = None,
        check_updates: bool = True,
        updates: UpdateState | None = None,
        sync_interval_minutes: int = DEFAULT_SYNC_INTERVAL_MINUTES,
        recent_seen: RecentSeen | None = None,
        auto_relogin: bool = True,
        ai_cli: str = "",
        ai_resume: bool = True,
        ai_terminal: str = "",
        license_state: LicenseState | None = None,
        min_version_state: MinVersionResult | None = None,
    ):
        self.dest = dest  # the folder the student chose; the files are in ``root``
        self.session = session
        self.session_expired = session_expired
        self.auth_failed_at = (last.finished_at or now) if last and last.status == "login_required" else None
        self.courses = courses if courses is not None else list(last.courses if last else [])
        self.configured = configured
        self.last = last
        self.recent = list(recent or [])
        self.recent_seen = recent_seen or RecentSeen()
        self.course_colors: dict[str, int] = {}
        self.course_colors_dirty = False
        # The folders of the courses unticked in Dersler; their files stay out of view.
        self.hidden_folders: tuple[str, ...] = ()
        self.login_prompted = login_prompted
        self.autostart = autostart
        from blackboard_sync.gcal import CalendarStatus
        self.calendar = CalendarStatus()
        self.calendar_busy: str | None = None
        self.calendar_notice = ""  # why the last Connect did not finish; shown for a moment, never stored
        self.calendar_notice_until = 0.0  # ``time.monotonic()`` when it goes away
        from blackboard_sync.notebooklm.store import NotebookLMStatus
        self.notebooklm = NotebookLMStatus()
        # Beside the job slot, like the calendar: uploads take minutes and must never hold up a sync.
        self.notebooklm_busy: str | None = None  # NOTEBOOKLM_CONNECT | NOTEBOOKLM_SYNC
        self.notebooklm_progress = None  # main_window_model.NotebookLMProgress of the running job
        self.notebooklm_again = False  # a sync finished during a run: look again once it ends
        self.notebooklm_setup = False  # the Mac App Store build's setup window is open
        # The AI tools found on this computer (``ai_launcher.Detector.installed``); None: not looked for yet.
        self.ai_installed: frozenset[str] | None = None
        self.ai_terminals: frozenset[str] | None = None  # the same for ``ai_launcher.TERMINAL_DETECTOR``
        self.ai_cli = ai_cli  # the tool used last
        self.ai_resume = ai_resume
        self.ai_terminal = ai_terminal  # the chosen terminal; "" the system's own
        self.ai_term = ""  # current term folder name ("2026-2027 Güz"), or root.name before the first sync
        self.ai_launching = False
        self.ai_result: ai_launcher.LaunchResult | None = None
        self.busy: str | None = None  # "sync" | "login" | "move" | ...
        # A job asked for by a destination change, started as soon as the slot is free:
        # MOVE_JOB (from ``move_from``) or "sync" (download into the new folder).
        self.pending: str | None = None
        self.move_from: Path | None = None
        # Teslim tarihi hatırlatmaları already shown (``deadlines.due_reminders``) and when they were last looked for.
        self.reminders_sent: dict[str, dict] = {}
        self.paused = False  # Duraklat: nothing syncs by itself, a running sync was stopped
        self.activity_log: list[ActivityItem] = []  # Sync activity, newest first (ACTIVITY_LIMIT)
        self.reminders_checked_at: datetime | None = None
        self.login_method = ""  # while signing in: a browser's name, INAPP, or "" if unknown
        self.note = ""  # a transient extra line (lock held, sign-in failed, ...)
        self.sync_interval = sync_interval(sync_interval_minutes)  # None: only by hand
        self.next_run_at = self.schedule(now, FIRST_SYNC_DELAY)
        self.check_updates = check_updates  # the "Check for updates automatically" setting
        # A sync at start-up looks at the session anyway, so the first keep-alive counts from there.
        self.session_care = SessionCare(enabled=auto_relogin, checked_at=now)
        self.updates = updates or UpdateState(not_before=now + UPDATE_FIRST_DELAY)
        self.license: LicenseState = license_state or LicenseState(LicenseKind.FULL)
        self.license_busy: str | None = None  # "buy" | "restore"
        self.license_checking = False
        self.license_checked_at: datetime | None = None
        self.license_notice = ""
        self.min_version: MinVersionResult = min_version_state or MinVersionResult("unknown")
        self.min_version_checking = False
        self.min_version_checked_at: datetime | None = None
        self.min_version_not_before: datetime | None = now + UPDATE_FIRST_DELAY
        self.min_version_updating = False
        self.min_version_notice = ""

    # -- state ----------------------------------------------------------
    @property
    def root(self) -> Path:
        """The University folder in ``dest`` that holds the term folders."""
        return sync_root(self.dest)

    @property
    def migrating(self) -> bool:
        """The queued or running move only brings an older version's files into ``root``."""
        return self.move_from is not None and self.move_from == self.dest

    @property
    def health(self) -> str:
        return self.last.status if self.last else "ok"

    def icon(self) -> Icon:
        if self.busy in SYNC_JOBS or self.busy == MOVE_JOB:
            return Icon.SYNCING
        if self.update_required or self.license_expired():
            return Icon.PAUSED
        if self.health == "login_required":
            return Icon.EXPIRED
        if self.health == "error":
            return Icon.ERROR
        if self.paused:
            return Icon.PAUSED
        return Icon.IDLE

    @property
    def update_required(self) -> bool:
        """True when ``min-version.json`` reports that this version is no longer allowed."""
        return self.min_version.required

    def min_version_due(self, now: datetime) -> bool:
        """Whether the periodic minimum-version check is due."""
        if self.min_version_checking or self.min_version_updating:
            return False
        if self.min_version_not_before is not None and now < self.min_version_not_before:
            return False
        if self.min_version_checked_at is None:
            return True
        return not (self.min_version_checked_at <= now < self.min_version_checked_at + UPDATE_INTERVAL)

    def apply_min_version(self, result: MinVersionResult, now: datetime) -> tuple[bool, bool]:
        """Record ``result`` from ``min_version``; returns ``(became_blocked, unlocked)``."""
        was_required = self.update_required
        self.min_version = result
        self.min_version_checking = False
        if result.status == "unknown":
            self.min_version_not_before = now + UPDATE_RETRY_DELAY
        else:
            self.min_version_checked_at = now
            self.min_version_not_before = None
        now_required = self.update_required
        if not now_required:
            self.min_version_notice = ""
        unlocked = was_required and not now_required
        if unlocked:
            self.next_run_at = self.schedule(now, timedelta(0))
        return (not was_required and now_required), unlocked

    def license_expired(self, now: datetime | None = None) -> bool:
        """True when a Store trial has ended and no full license is active."""
        return self.license.is_expired(now)

    def license_check_due(self, now: datetime, managed: bool = False) -> bool:
        """Whether the app should ask the Store provider how the license stands now."""
        if not managed or self.license_checking or self.license_busy is not None:
            return False
        if self.license_checked_at is None:
            return True
        if (self.license.kind == LicenseKind.TRIAL and self.license.expires_at is not None
                and now >= self.license.expires_at and self.license_checked_at < self.license.expires_at):
            return True
        if self.license.kind == LicenseKind.FULL:
            return False
        interval = LICENSE_RETRY_INTERVAL if self.license.kind == LicenseKind.UNKNOWN else LICENSE_CHECK_INTERVAL
        return not (self.license_checked_at <= now < self.license_checked_at + interval)

    def apply_license(self, state: LicenseState, now: datetime, *, notice: str = "") -> bool:
        """Record ``state`` from the Store; True when syncing was unlocked from an expired trial."""
        was_expired = self.license_expired(now)
        self.license = state
        self.license_checked_at = now
        self.license_checking = False
        self.license_notice = notice
        unlocked = was_expired and not self.license_expired(now)
        if unlocked:
            self.next_run_at = self.schedule(now, timedelta(0))
        return unlocked

    # -- scheduling -----------------------------------------------------
    @property
    def retry_delay(self) -> timedelta | None:
        """Wait before trying again after an error; None when syncing is by hand only."""
        return None if self.sync_interval is None else min(RETRY_DELAY, self.sync_interval)

    def schedule(self, now: datetime, delay: timedelta | None) -> datetime | None:
        """The next automatic run; None (never) in manual mode."""
        return None if self.sync_interval is None or delay is None else now + delay

    def finish_calendar(self, status, clock: Callable[[], float] = time.monotonic) -> None:
        """Take the result of a calendar job; its notice (a Connect that did not finish) is short-lived."""
        from dataclasses import replace
        self.calendar_busy = None
        self.calendar = replace(status, notice=None)
        self.calendar_notice = status.notice or ""
        self.calendar_notice_until = clock() + CALENDAR_NOTICE_SECONDS

    def current_calendar_notice(self, clock: Callable[[], float] = time.monotonic) -> str:
        return self.calendar_notice if self.calendar_notice and clock() < self.calendar_notice_until else ""

    def pause(self) -> None:
        """Duraklat: no scheduled sync until ``resume``. (The app also stops a running one.)"""
        self.paused = True

    def resume(self, now: datetime) -> None:
        """Devam et: syncing goes on, and one runs right away unless sync is by hand only."""
        self.paused = False
        self.note = ""
        self.next_run_at = self.schedule(now, timedelta(0))

    def due(self, now: datetime) -> bool:
        return (
            self.configured
            and not self.paused
            and not self.update_required
            and not self.license_expired(now)
            and self.busy is None
            and self.next_run_at is not None
            and now >= self.next_run_at
        )

    def session_check_due(self, now: datetime) -> bool:
        """Time for the keep-alive: only signed in, not paused, and with the slot free."""
        return (
            self.configured
            and not self.paused
            and not self.update_required
            and not self.license_expired(now)
            and self.busy is None
            and self.pending is None
            and self.updates.busy != "download"
            and self.account()[0] is not None
            and self.session_care.keep_alive_due(now)
        )

    def update_due(self, now: datetime) -> bool:
        """Time for the daily look for a new app version (never while it is switched off)."""
        return self.updates.due(now, self.check_updates)

    def pending_job(self, now: datetime | None = None) -> str | None:
        """The job a destination change asked for, if it can start now.

        It goes before any scheduled sync. A sync waits until the student is
        signed in (it would only fail otherwise); a move needs no session.
        """
        if not self.configured or self.busy is not None or self.pending is None:
            return None
        if self.pending == "sync" and (
            self.session is None or self.paused or self.update_required or self.license_expired(now)
        ):
            return None
        return self.pending

    def begin(self, job: str) -> bool:
        """Claim the single job slot; False when something is already running.

        Nothing starts while an update downloads: it may end with the app quitting.
        """
        if self.busy is not None or self.updates.busy == "download":
            return False
        self.busy = job
        if job == self.pending:
            self.pending = None
        return True

    def begin_notebooklm(self, action: str) -> bool:
        """Claim the NotebookLM slot; False while it runs, or for a sync while paused."""
        if self.notebooklm_busy is not None or (action == NOTEBOOKLM_SYNC and self.paused):
            return False
        self.notebooklm_busy, self.notebooklm_progress = action, None
        return True

    def wants_notebooklm(self, outcome: RunOutcome, enabled: bool) -> bool:
        """Whether a finished Blackboard sync should be followed by a NotebookLM run.

        A run that is going on when the sync ends cannot see its new files: it looks once more.
        Never in the Mac App Store build: a run there opens Safari, so only the student starts one.
        """
        if licensing.is_mas() or outcome.status != "ok" or self.paused or not enabled:
            return False
        if not self.notebooklm.connected or self.notebooklm.needs_login:
            return False
        if self.notebooklm_busy == NOTEBOOKLM_SYNC:
            self.notebooklm_again = True
            return False
        return self.notebooklm_busy is None

    def finish_notebooklm(self, status) -> bool:
        """The job ended; ``status`` is how it went. True: start a run, because a sync brought files
        in the meantime (``wants_notebooklm``) or the student has just connected."""
        connected = self.notebooklm_busy == NOTEBOOKLM_CONNECT and not status.error
        again, self.notebooklm_again = self.notebooklm_again, False
        self.notebooklm_busy, self.notebooklm_progress, self.notebooklm = None, None, status
        return (again or connected) and not self.paused and status.connected and not status.needs_login

    def record_refresh(self, result: RefreshResult, now: datetime) -> None:
        """A background sign-in ended. It worked: the session problem is over, and a later one tells again."""
        self.session_care.record(result, now)
        if result.ok:
            self.auth_failed_at = None
            self.session_expired = False
            self.login_prompted = False

    def finish_session_check(self, status: str, refresh: RefreshResult | None, now: datetime) -> list[Notification]:
        """The look between syncs ended. A session that is gone for good asks for "Sign in"."""
        self.busy = None
        self.session_care.checked_at = now
        if refresh is not None:
            self.record_refresh(refresh, now)
        if status != EXPIRED or (refresh is not None and refresh.reason == REFRESHED):
            return []
        self.auth_failed_at = now
        if self.login_prompted:
            return []
        self.login_prompted = True
        return [login_notification()]

    def finish_sync(self, outcome: RunOutcome, now: datetime) -> list[Notification]:
        notes = self._finish_sync(outcome, now)
        return [*self.root_move_notifications(outcome.moved_into_root, outcome.left_outside_root), *notes]

    def root_move_notifications(self, moved: int, kept: int) -> list[Notification]:
        """Files of an older version were moved from the chosen folder into the University folder."""
        if not moved and not kept:
            return []
        summary = root_move_summary(moved, kept, self.root)
        if kept and not self.note:
            self.note = shorten(summary, 80)
        title = (tr("Files moved to the {folder} folder").format(folder=self.root.name or self.root) if not kept
                 else tr("Some files could not be moved"))
        return [Notification(title, summary, {"open": str(self.root)})]

    def _finish_sync(self, outcome: RunOutcome, now: datetime) -> list[Notification]:
        self.busy = None
        self.note = ""
        notes: list[Notification] = []
        if outcome.status == "paused":
            # Duraklat stopped the run: nothing it had not finished counts, and the schedule waits.
            return notes
        if outcome.status == "locked":
            # Another sync (e.g. from the terminal) is running; keep what we
            # knew and look again soon.
            self.note = tr("Another sync is running; trying again shortly.")
            self.next_run_at = self.schedule(now, self.retry_delay)
            return notes
        if outcome.status == "confirm":
            # The session works; nothing was downloaded. The app shows the card (``term_confirm``);
            # until the student confirms, every sync asks again.
            self.login_prompted = False
            self.session_expired = False
            self.auth_failed_at = None
            self.session_care.checked_at = now
            self.note = term_confirm.T_WAITING
            self.next_run_at = self.schedule(now, self.sync_interval)
            return notes
        previous, self.last = self.last, outcome
        if outcome.status == "ok":
            self.login_prompted = False
            self.session_expired = False
            self.auth_failed_at = None
            self.session_care.checked_at = now  # a sync keeps the session alive as well
            self.courses = outcome.courses
            self.remember(outcome)
            if self.ai_result is not None and self.ai_result.failure == ai_launcher.Failure.FOLDER_MISSING:
                self.ai_result = None
            self.next_run_at = self.schedule(now, self.sync_interval)
            notification = changes_notification(outcome, self.root)
            if notification:
                notes.append(notification)
            if outcome.found_nothing and not (previous is not None and previous.found_nothing):
                notes.append(no_courses_notification(outcome, self.root))
        elif outcome.status == "login_required":
            self.auth_failed_at = outcome.finished_at or now
            self.next_run_at = self.schedule(now, self.sync_interval)
            if not self.login_prompted:
                self.login_prompted = True
                notes.append(login_notification())
        else:
            self.next_run_at = self.schedule(now, self.retry_delay)
        return notes

    def finish_move(self, status: str, moved: int, kept: int, message: str = "") -> list[Notification]:
        """The files were moved from ``move_from`` to ``dest`` (``relocate.MoveResult``)."""
        self.busy = None
        migrating = self.migrating
        if status == "locked":
            # A sync from the terminal holds the folders; move once it is done,
            # still before any sync into the new folder.
            self.pending = MOVE_JOB
            self.note = tr("Another sync is running; the files will be moved shortly.")
            return []
        self.move_from = None
        if status != "ok":
            self.note = shorten(tr("Could not move the files: {error}").format(error=message), 80)
            return []
        if migrating:
            self.note = ""
            return self.root_move_notifications(moved, kept)
        summary = move_summary(moved, kept)
        self.note = shorten(summary, 80) if kept else ""
        if not moved and not kept:
            return []
        return [Notification(tr("Files moved") if not kept else tr("Some files could not be moved"),
                             summary, {"open": str(self.root)})]

    def finish_login(self, ok: bool, message: str, now: datetime) -> None:
        self.busy = None
        self.login_method = ""
        if ok:
            self.auth_failed_at = None
            self.session_expired = False
            self.note = ""
            self.next_run_at = self.schedule(now, timedelta(0))  # fetch what was missed right away
        else:
            self.note = shorten(tr("Sign-in did not finish: {error}").format(error=message), 80)

    def apply_settings(
        self,
        dest: Path,
        school_changed: bool,
        check_updates: bool | None = None,
        sync_interval_minutes: int | None = None,
        now: datetime | None = None,
        dest_choice: str | None = None,
        auto_relogin: bool | None = None,
        ai_resume: bool | None = None,
        ai_terminal: str | None = None,
    ) -> None:
        """The settings window was saved.

        A new sync interval moves the next run (see ``reschedule``).

        A new folder gets what the student chose for the files already
        downloaded (``dest_choice``, None when there were none): DEST_MOVE
        queues moving them over, so "Son indirilenler" stays valid; DEST_REFETCH
        queues a sync that downloads them again. Without a move the recent list
        (paths in the old folder) starts over. A new school makes the last
        result and the old session meaningless: the student has to sign in again.
        """
        self.configured = True
        if check_updates is not None:
            self.check_updates = check_updates
        if auto_relogin is not None:
            if auto_relogin and not self.session_care.enabled:
                self.session_care.failed_at = None  # switched on again: it may try right away
            self.session_care.enabled = auto_relogin
        if sync_interval_minutes is not None:
            interval = sync_interval(sync_interval_minutes)
            if interval != self.sync_interval:
                self.sync_interval = interval
                self.reschedule(now or datetime.now(timezone.utc))
        if ai_resume is not None:
            self.ai_resume = ai_resume
        if ai_terminal is not None:
            if ai_terminal != self.ai_terminal:
                self.ai_terminal = ai_terminal
                if self.ai_result is not None and self.ai_result.failure == ai_launcher.Failure.TERMINAL_FAILED:
                    self.ai_result = None
        if sync_root(dest) != self.root:
            self.pending, self.move_from = None, None
            self.ai_result = None
            self.ai_term = ""
            if dest_choice == DEST_MOVE:
                self.pending, self.move_from = MOVE_JOB, self.dest
            else:
                self.courses = []
                self.recent = []
                self.recent_seen.seen.clear()
                if self.recent_seen.snapshot is not None:
                    self.recent_seen.snapshot.clear()
                self.recent_seen.reset_exposure()
                if dest_choice == DEST_REFETCH:
                    self.pending = "sync"
        self.dest = dest
        if school_changed:
            self.session = None
            self.auth_failed_at = None
            self.courses = []
            self.last = None
            self.login_prompted = False
            self.note = tr("Sign in for the new school.")

    def reschedule(self, now: datetime) -> None:
        """Recompute the next run after the interval changed.

        It counts from the end of the last sync (after an error: the shorter
        retry delay). A run that would already be overdue starts 30 seconds
        from now instead of immediately, so saving the window never fires a
        sync at once.
        """
        if self.sync_interval is None:
            self.next_run_at = None
            return
        if self.last is None or self.last.finished_at is None:
            self.next_run_at = now + FIRST_SYNC_DELAY
            return
        delay = self.retry_delay if self.last.status == "error" else self.sync_interval
        next_run = self.last.finished_at + delay
        self.next_run_at = next_run if next_run > now else now + FIRST_SYNC_DELAY

    def visible_recent(self) -> list[RecentItem]:
        """Son indirilenler without the files of the courses unticked in Dersler."""
        return [item for item in self.recent
                if not any(item.path == folder or item.path.startswith(folder + "/") for folder in self.hidden_folders)]

    def remember(self, outcome: RunOutcome) -> None:
        at = (outcome.finished_at or datetime.now(timezone.utc)).isoformat(timespec="seconds")
        fresh = [
            RecentItem(path=p, course=c.code, at=at)
            for c in outcome.courses
            for p in c.recent_paths
        ]
        seen = {item.path for item in fresh}
        self.recent = (fresh + [r for r in self.recent if r.path not in seen])[:RECENT_LIMIT]
        self.record_activity(outcome, at)

    def record_activity(self, outcome: RunOutcome, at: str, size_of=file_size) -> None:
        """Add what a run brought to Sync activity (newest first, the oldest fall off)."""
        added = [ActivityItem(path, course, at, kind, size_of(self.root / path))
                 for course, path, kind in outcome.entries]
        self.activity_log = (added + self.activity_log)[:ACTIVITY_LIMIT]

    def visible_activity(self) -> list[ActivityItem]:
        """Sync activity without the files of the courses unticked in Dersler."""
        return [item for item in self.activity_log
                if not any(item.path == folder or item.path.startswith(folder + "/")
                           for folder in self.hidden_folders)]


    # -- presentation ---------------------------------------------------
    def account(self) -> tuple[str | None, bool]:
        """(signed-in name, session expired); the name is None when not signed in."""
        expired = self.session_expired
        if self.auth_failed_at:
            saved_at = (self.session or {}).get("saved_at", 0)
            expired = expired or saved_at <= self.auth_failed_at.timestamp()
        if not self.session or expired:
            return None, expired
        user = self.session.get("user") or {}
        return shorten(user.get("displayName") or user.get("userName") or user.get("id") or "Blackboard", 50), False

    def headline(self, now: datetime) -> str:
        """When the last sync ran and how it went: "synced at 14:05".

        The clock time (not "17 min ago") keeps the text, and so the menu, unchanged
        until something really happens; a relative label rebuilt the menu every minute.
        """
        if self.last is None:
            return tr("not synced yet")
        when = format_time(self.last.finished_at or now, now)
        if self.last.status == "ok":
            return tr("synced at {time}").format(time=when)
        if self.last.status == "login_required":
            return tr("tried at {time}").format(time=when)
        return tr("tried at {time} · error").format(time=when)

    def activity(self, now: datetime | None = None) -> str:
        """What is going on instead of the usual schedule ("" when nothing special)."""
        if self.busy == "sync":
            return tr("Checking for new content…")
        if self.busy == "login":
            return login_waiting_line(self.login_method)
        if self.busy == MOVE_JOB:
            if self.migrating:
                return tr("Moving files to the {folder} folder…").format(folder=self.root.name or self.root)
            return tr("Moving files to the new folder…")
        if not self.configured:
            return tr("Choose “{settings}” to finish setting up").format(settings=T_SETTINGS)
        if self.min_version.dmg_retired:
            return tr("Blackboard Sync moved to the Mac App Store")
        if self.update_required:
            return tr("Update required")
        if self.license_expired(now):
            return tr("Free trial ended")
        if self.paused:
            return T_PAUSED
        return ""

    def detail(self, now: datetime) -> list[str]:
        """What the last sync brought and when the next one runs."""
        parts = []
        if self.last is not None and self.last.found_nothing:
            parts.append(tr("no courses found"))
        elif self.last is not None and self.last.status == "ok":
            totals: dict[str, int] = {}
            for course in self.last.courses:
                for key, count in course.counts.items():
                    totals[key] = totals.get(key, 0) + count
            parts.append(counts_text(totals))
        elif self.last is not None and self.last.status == "error" and self.last.message:
            parts.append(shorten(self.last.message, 50))
        # Overdue: a fixed word, since the current clock time would change the menu every minute.
        if self.next_run_at is None:
            parts.append(T_AUTO_SYNC_OFF)
        else:
            parts.append(tr("next: {time}").format(
                time=format_time(self.next_run_at, now) if self.next_run_at > now else tr("soon")))
        return parts

    def status_lines(self, now: datetime) -> list[str]:
        """The disabled lines at the top of the menu.

        Signed in, the first line names the student and the last sync and the
        second says what it brought; otherwise the first row is the clickable
        sign-in item and a single line sums up the rest.
        """
        name, _expired = self.account()
        activity = self.activity(now)
        if name is not None:
            lines = [f"✓ {name} · {self.headline(now)}", activity or capitalize(" · ".join(self.detail(now)))]
        elif activity:
            lines = [activity]
        else:
            lines = [capitalize(" · ".join([self.headline(now), *self.detail(now)]))]
        if self.note:
            lines.append(self.note)
        return lines

    def finish_ai_detection(self, installed: frozenset[str] | None, terminals: frozenset[str] | None) -> None:
        """What the last search found; a tool that is back clears "not installed"."""
        self.ai_installed, self.ai_terminals = installed, terminals
        result = self.ai_result
        if (result is not None and result.failure == ai_launcher.Failure.CLI_MISSING and result.tool is not None
                and installed is not None and result.tool.key in installed):
            self.ai_result = None

    def finish_ai_launch(self, result: ai_launcher.LaunchResult) -> None:
        self.ai_launching = False
        self.ai_result = result if (not result.ok or result.copied_command) else None
        if result.ok and result.tool is not None:
            self.ai_cli = result.tool.key

    def current_ai_term(self) -> str:
        """Current term folder's name for the AI card and menu item; the University folder before the first sync."""
        if self.ai_term:
            return self.ai_term
        if self.courses:
            entries = {str(index): {"folder": course.folder} for index, course in enumerate(self.courses)}
            return ai_launcher.term_folder(self.root, entries).name or str(self.root)
        return self.root.name or str(self.root)

    def menu(self, now: datetime) -> MenuModel:
        expired_license = self.license_expired(now)
        blocked = expired_license or self.update_required
        mas = licensing.is_mas()
        menu = MenuModel(
            status_lines=self.status_lines(now),
            sync_title=T_SYNCING if self.busy == "sync" else T_SYNC_NOW,
            sync_enabled=self.busy is None and not self.paused and not blocked and (not mas or self.configured),
            recent=unique_labels([(f"{(parse_iso(item.at) or now).astimezone():%d.%m %H:%M} · {item.label}", item.path)
                                  for item in self.visible_recent()]),
        )
        name, expired = self.account()
        if name is None:
            title = T_LOGGING_IN if self.busy == "login" else T_EXPIRED if expired else T_LOGIN
            top = [MenuEntry(title, "login", enabled=self.busy is None and (not mas or self.configured), warning=expired)]
        else:
            top = []
        course_items = []
        for course in self.courses:
            label = course.name if course.name.startswith(course.code) else f"{course.code} {course.name}".strip()
            count = sum(course.counts.get(key, 0) for key in ("new_files", "new_notes", "new_announcements"))
            if count:
                label += " " + tr("({n} new)").format(n=count)
            course_items.append((label, course.folder))
        if self.min_version.dmg_retired:
            update = MenuEntry(
                tr("Open Mac App Store"),
                REQUIRED_UPDATE_ACTION,
                enabled=True,
                warning=True,
            )
        elif self.update_required:
            busy_updating = self.min_version_updating or self.updates.busy == "download"
            update = MenuEntry(
                T_DOWNLOADING_UPDATE if self.updates.busy == "download"
                else tr("Updating…") if self.min_version_updating
                else tr("Update required — Update"),
                REQUIRED_UPDATE_ACTION,
                enabled=not busy_updating,
                warning=not busy_updating,
            )
        else:
            update = None if mas else self.updates.menu_entry()
        sync = MenuEntry(menu.sync_title, "sync", enabled=menu.sync_enabled)
        pause = MenuEntry(T_RESUME if self.paused else T_PAUSE, "pause", enabled=self.configured and not blocked)
        status = [MenuEntry(line, enabled=False) for line in menu.status_lines]
        # Nothing syncs by itself in manual mode, so the button comes first.
        head = ([*top, sync, pause, *status, MenuEntry()] if self.sync_interval is None
                else [*top, *status, MenuEntry(), sync, pause])
        ai_tool = ai_launcher.preferred_tool(self.ai_cli, self.ai_installed)
        if ai_tool is not None and (not mas or self.configured):
            ai_label = (
                tr("Copy {name} command for {term}").format(name=ai_tool.name, term=self.current_ai_term())
                if mas
                else tr("Open {name} in {term}").format(name=ai_tool.name, term=self.current_ai_term())
            )
            ai_entry = [MenuEntry(ai_label, "ai_open", enabled=not self.ai_launching)]
        else:
            ai_entry = []
        menu.entries = [
            *head,
            MenuEntry(tr("Courses"), children=[MenuEntry(label, "open", value=path) for label, path in unique_labels(course_items)] or [MenuEntry(tr("No courses yet"), enabled=False)]),
            MenuEntry(T_RECENT, children=[MenuEntry(label, "open", value=path) for label, path in menu.recent] or [MenuEntry(T_RECENT_EMPTY, enabled=False)]),
            MenuEntry(open_folder_title(self.root), "folder"),
            *ai_entry,
            MenuEntry(),
            *([update] if update else []),
            MenuEntry(T_SETTINGS, "settings"),
            MenuEntry(T_QUIT, "quit"),
        ]
        return menu

    # -- persistence ----------------------------------------------------
    def saved_state(self) -> dict:
        return {
            "auth_failed_at": self.auth_failed_at.isoformat() if self.auth_failed_at else None,
            "courses": [vars(course) for course in self.courses],
            "login_prompted": self.login_prompted,
            "recent": [vars(item) for item in self.recent],
            "recent_seen": self.recent_seen.saved_state(self.recent),
            "course_colors": dict(self.course_colors),
            "updates": self.updates.saved_state(),
            "pending": self.saved_pending(),
            "calendar": {key: value for key, value in vars(self.calendar).items() if key != "notice"},
            "reminders": self.reminders_sent,
            "paused": self.paused,
            "activity": [vars(item) for item in self.activity_log],
        }

    def saved_pending(self) -> dict | None:
        """The job a folder change asked for, so a restart does not forget it.

        A move that is running counts as pending until it is done: if the app quits in the
        middle, the next start moves what is left (moving is safe to repeat).
        """
        job = MOVE_JOB if self.busy == MOVE_JOB else self.pending
        if job is None:
            return None
        return {"job": job, "move_from": str(self.move_from) if self.move_from is not None else None}

    def restore_pending(self, data: object) -> None:
        """Take back what ``saved_pending`` wrote; anything unreadable is ignored."""
        if self.pending is not None or not isinstance(data, dict):
            return
        job, move_from = data.get("job"), data.get("move_from")
        if job == MOVE_JOB and isinstance(move_from, str) and move_from:
            self.pending, self.move_from = MOVE_JOB, Path(move_from)
        elif job == "sync":
            self.pending = "sync"


def load_activity(data: object) -> list[ActivityItem]:
    """The Sync activity a restart keeps; entries that do not read are dropped."""
    items = []
    for item in data if isinstance(data, list) else []:
        try:
            size = item.get("size")
            items.append(ActivityItem(path=str(item["path"]), course=str(item.get("course") or ""), at=str(item["at"]),
                                      kind=str(item["kind"]), size=size if isinstance(size, int) else None))
        except (KeyError, TypeError, AttributeError):
            continue
    return items[:ACTIVITY_LIMIT]


def load_saved_state(data: dict | None) -> tuple[list[RecentItem], bool]:
    data = data or {}
    recent = []
    for item in data.get("recent") or []:
        try:
            recent.append(RecentItem(path=item["path"], course=item["course"], at=item["at"]))
        except (KeyError, TypeError):
            continue
    return recent[:RECENT_LIMIT], bool(data.get("login_prompted"))

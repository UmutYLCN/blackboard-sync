"""What the settings show and what saving them means, without any GUI code.

The settings live in the main window (``main_window_model``). Its Settings page
is one scrolling page of sections, each a card of rows (``SECTIONS``, in the order of
``SECTION_ORDER``): Account (school address and, where the window has no account popover,
who is signed in with sign in or out), Sync
(sync interval, start at login, automatic re-sign-in, language), Folder (destination), Updates (automatic checks, check now, version) and, last, a Danger
zone (uninstall). Calendar connection actions sit between Sync and Folder, and so does AI assistant (which
terminal opens and whether the AI tool continues its last session, ``ai_launcher``). Dersler (``courses.py``) picks the courses that sync. The GUI layers (``main_window.py`` on macOS,
``windows/main_window.py``) only draw ``FormValues`` and ``WindowStatus`` and
report which button was pressed.

User-facing strings go through ``i18n.tr``: the window is read by the student.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

from blackboard_sync import __version__, ai_launcher, demo, licensing, macos_bookmarks, uninstall, updater
from blackboard_sync.gcal import CalendarStatus
from blackboard_sync.deadlines import parse_due
from blackboard_sync.i18n import DEFAULT_LANGUAGE, LANGUAGES, language_name, normalize_language, ntr, tr
from blackboard_sync.menubar.model import (
    DEST_MOVE,
    DEST_REFETCH,
    T_CHECK_NOW,
    T_LOGGING_IN,
    T_LOGIN,
    T_LOGOUT,
    AppModel,
    login_waiting_line,
)
from blackboard_sync.settings import (
    SYNC_INTERVAL_CHOICES,
    THEME_DARK,
    THEME_LIGHT,
    THEME_SYSTEM,
    Settings,
    display_path,
    normalize_ai_terminal,
    normalize_base_url,
    normalize_dest,
    normalize_sync_interval,
)
from blackboard_sync.system import sync_root

T_INTERVAL_LABEL = tr("Automatic sync")
# (minutes, menu text); 0 means only by hand. Order is the order in the window.
INTERVAL_OPTIONS = (
    (30, tr("Every 30 minutes")),
    (60, tr("Every hour")),
    (180, tr("Every 3 hours")),
    (0, tr("Only manually")),
)
assert tuple(minutes for minutes, _ in INTERVAL_OPTIONS) == SYNC_INTERVAL_CHOICES


def interval_title(minutes: int) -> str:
    return dict(INTERVAL_OPTIONS)[normalize_sync_interval(minutes)]


T_LANGUAGE_LABEL = tr("Language")
# Each language is named in itself, so a student can find theirs whatever the app is showing.
LANGUAGE_OPTIONS = LANGUAGES
T_LANGUAGE_RESTART_TITLE = tr("Restart Blackboard Sync to change the language?")
T_LANGUAGE_RESTART = tr("The new language is used once the app starts again.")
T_RESTART_NOW = tr("Restart now")
T_LATER = tr("Later")


def language_title(code: str) -> str:
    return language_name(code)


def language_code(title: str) -> str:
    return next((code for code, name in LANGUAGE_OPTIONS if name == title), LANGUAGE_OPTIONS[0][0])


T_SECTION_ACCOUNT = tr("Account")
T_SECTION_FOLDER = tr("Folder")
T_SECTION_GENERAL = tr("Sync")
T_SECTION_UPDATES = tr("Updates")
T_URL_LABEL = tr("Your school's Blackboard address")
T_URL_PLACEHOLDER = tr("School name or https://blackboard.school.edu")
T_URL_HINT = tr("If you change the address you need to sign in again for the new school.")
T_DEST_LABEL = tr("Folder to save files in")
# Under the folder field: what ``system.sync_root`` does with the chosen folder.
T_DEST_ROOT_NOTE = tr("Files are saved in the University folder inside the folder you choose.")
T_DEST_CHANGE_NOTE = tr("If you change the folder you can move the downloaded files to the new one or "
                        "download them again.")
T_DEST_HINT = T_DEST_ROOT_NOTE + " " + T_DEST_CHANGE_NOTE
T_UNINSTALL = uninstall.BUTTON_TITLE
T_AUTOSTART = tr("Start when the computer starts")
T_CHECK_UPDATES = tr("Check for updates automatically")
T_AUTO_RELOGIN = tr("Automatic re-sign-in")
T_AUTO_RELOGIN_DETAIL = tr("Keeps your session alive and signs in again in the background when your school "
                           "allows it. Your password is never stored.")
T_CHOOSE_FOLDER = tr("Choose…")
T_CHOOSE_FOLDER_PROMPT = tr("Use this folder")
T_CHOOSE_FOLDER_MESSAGE = tr("Choose the folder to save your course files in.")
T_SAVE = tr("Save")
T_CANCEL = tr("Cancel")
T_BUSY = tr("Wait for the running job to finish first.")
T_DEST_NOT_CHANGED = tr("The folder was not changed.")

# Asked when the folder changes and the old one holds downloaded files.
T_DEST_CHANGE_TITLE = tr("What should happen to the downloaded files?")
T_MOVE = tr("Move")
T_REDOWNLOAD = tr("Download again")
# (choice, button); the first one is the default.
DEST_CHOICES = ((DEST_MOVE, T_MOVE), (DEST_REFETCH, T_REDOWNLOAD))


# The window never grows past the screen: what does not fit scrolls inside it,
# above the Vazgeç/Kaydet bar. Heights include the title bar.
SCREEN_MARGIN = 40  # kept free between the window and the Dock, menu bar or taskbar
MIN_WINDOW_HEIGHT = 400  # the smallest height it opens with, on a tiny screen


def window_height(content: float, chrome: float, available: float) -> int:
    """The main window's fixed height: everything when it fits on the screen.

    ``content`` is what the window's views need, ``chrome`` what the window
    adds around them (title bar, borders) and ``available`` the screen height
    left by the menu bar and Dock (the work area above the taskbar on Windows).
    """
    return int(min(content + chrome, max(available - SCREEN_MARGIN, MIN_WINDOW_HEIGHT)))


# -- the Settings page: sections of rows -----------------------------------------------------------
# A row is a title and a secondary description on the left and its control on the right. The
# controls of rows with a ``field`` edit that ``FormValues`` field (saved with Save, dropped with
# Cancel); the others act at once (a button).
SECTION_ACCOUNT, SECTION_SYNC, SECTION_CALENDAR, SECTION_FOLDER = "account", "sync", "calendar", "folder"
SECTION_UPDATES, SECTION_DANGER = "updates", "danger"
SECTION_APPEARANCE = "appearance"  # the Windows WebView2 window only (``settings_sections(appearance=True)``)
SECTION_NOTEBOOKLM = "notebooklm"  # only where the app has it (``settings_sections(notebooklm=True)``)
SECTION_AI = "ai"
# Top to bottom; Calendar actions are immediate, outside the saved form.
SECTION_ORDER = (SECTION_ACCOUNT, SECTION_SYNC, SECTION_APPEARANCE, SECTION_CALENDAR, SECTION_NOTEBOOKLM,
                 SECTION_AI, SECTION_FOLDER, SECTION_UPDATES, SECTION_DANGER)

CONTROL_FIELD, CONTROL_POPUP, CONTROL_SWITCH, CONTROL_BUTTON = "field", "popup", "switch", "button"

T_SECTION_DANGER = tr("Danger zone")
T_INTERVAL_DETAIL = tr("How often Blackboard is checked for new files.")
T_AUTOSTART_DETAIL = tr("Keeps syncing in the background after you sign in to the computer.")
T_CHECK_UPDATES_DETAIL = tr("Looks for a new version once a day.")
T_UNINSTALL_LABEL = tr("Uninstall Blackboard Sync")
T_SECTION_APPEARANCE = tr("Appearance")
T_NOTEBOOKLM_AUTO = tr("Add new files to Gemini Notebook after each sync")
T_NOTEBOOKLM_DISCONNECT = tr("Disconnect Gemini Notebook")
# Mac App Store build only: one row says whether Gemini Notebook is set up (through the app's Safari
# extension) and carries the one button that applies: Set up (the guided setup) or Disconnect.
T_NOTEBOOKLM_CONNECTED = tr("Connected through Safari")
T_NOTEBOOKLM_NOT_SET_UP = tr("Not set up")
T_NOTEBOOKLM_SET_UP = tr("Set up…")
T_NOTEBOOKLM_DISCONNECT_BUTTON = tr("Disconnect")
T_THEME_LABEL = tr("Theme")
T_THEME_DETAIL = tr("System follows the light or dark mode chosen in Windows.")
# (value, menu text); applies at once, outside the Save/Cancel form.
THEME_OPTIONS = ((THEME_SYSTEM, tr("System")), (THEME_LIGHT, tr("Light")), (THEME_DARK, tr("Dark")))

# Settings → AI assistant (``ai_launcher``).
T_SECTION_AI = tr("AI assistant")
T_AI_TERMINAL = tr("Terminal")
T_AI_TERMINAL_DETAIL = tr("The terminal app that opens for AI tools.")
T_AI_RESUME = tr("Continue my last session in this folder")
T_AI_RESUME_DETAIL = tr("When it is off, a new session starts every time.")
T_AI_FOOTER = tr("The app only opens a terminal in your course folder. The AI tool runs with your own account "
                 "and its own rules.")
T_AI_MAS_FOOTER = tr("The first time you click a tool on Home, the app asks you to install its small helper, "
                     "which opens the terminal for it.")


def ai_terminal_choices(installed: frozenset[str] | None, chosen: str = "") -> tuple[tuple[str, str], ...]:
    """(key, name) for the Settings → Terminal popup: detected terminals, plus fallback if chosen is gone."""
    if not installed:
        return ()
    used = ai_launcher.resolve_terminal(chosen, installed)
    return tuple((key, terminal.name) for key, terminal in ai_launcher.TERMINALS.items()
                 if key in installed or key == used)


def ai_terminal_state(installed: frozenset[str] | None, chosen: str) -> RowState:
    """Live state of Settings → Terminal: disabled until detected, with a fallback note if chosen is gone."""
    if installed is None:
        return RowState(enabled=False)
    used = ai_launcher.resolve_terminal(chosen, installed)
    selected = ai_launcher.TERMINALS.get(chosen)
    detail = None
    if selected is not None and selected.key != used:
        detail = tr("{name} wasn't found. Using {default} instead.").format(
            name=selected.name, default=ai_launcher.TERMINALS[used].name)
    return RowState(detail=detail, enabled=bool(installed))
@dataclass(frozen=True)
class SettingRow:
    key: str
    title: str  # "" when the row's state supplies it (``row_states``)
    detail: str = ""
    control: str = CONTROL_BUTTON
    field: str = ""  # the ``FormValues`` field the control edits; "" for a control that acts at once
    button: str = ""  # a button's title; beside a field or popup it is a second control ("Choose…")
    placeholder: str = ""
    destructive: bool = False


@dataclass(frozen=True)
class SettingsSection:
    key: str
    title: str
    rows: tuple[SettingRow, ...]
    footer: str = ""  # small text under the card
    danger: bool = False


SECTIONS = {section.key: section for section in (
    SettingsSection(SECTION_ACCOUNT, T_SECTION_ACCOUNT, (
        SettingRow("base_url", T_URL_LABEL, T_URL_HINT, CONTROL_FIELD, field="base_url",
                   placeholder=T_URL_PLACEHOLDER),
        SettingRow("account", "", control=CONTROL_BUTTON),  # "Signed in as …" and Sign in / Sign out
    )),
    SettingsSection(SECTION_SYNC, T_SECTION_GENERAL, (
        SettingRow("interval", T_INTERVAL_LABEL, T_INTERVAL_DETAIL, CONTROL_POPUP, field="sync_interval_minutes"),
        SettingRow("autostart", T_AUTOSTART, T_AUTOSTART_DETAIL, CONTROL_SWITCH, field="autostart"),
        SettingRow("auto_relogin", T_AUTO_RELOGIN, T_AUTO_RELOGIN_DETAIL, CONTROL_SWITCH, field="auto_relogin"),
        SettingRow("language", T_LANGUAGE_LABEL, T_LANGUAGE_RESTART, CONTROL_POPUP, field="language"),
    )),
    SettingsSection(SECTION_APPEARANCE, T_SECTION_APPEARANCE, (
        SettingRow("theme", T_THEME_LABEL, T_THEME_DETAIL, CONTROL_POPUP),
    )),
    SettingsSection(SECTION_CALENDAR, tr("Google Calendar"), (
        SettingRow("google_calendar", "", detail=" ", button=tr("Connect Google Calendar")),
        SettingRow("google_calendar_sync", tr("Sync calendar now"), button=tr("Sync calendar now")),
        SettingRow("google_calendar_disconnect", tr("Disconnect Google Calendar"), button=tr("Disconnect")),
    ), footer=tr("Sends deadlines to a dedicated Blackboard Deadlines calendar. Your other calendars stay private.")),
    SettingsSection(SECTION_NOTEBOOKLM, "Gemini Notebook", (
        SettingRow("notebooklm_auto", T_NOTEBOOKLM_AUTO, control=CONTROL_SWITCH, field="notebooklm_auto"),
        SettingRow("notebooklm_status", "", control=CONTROL_BUTTON, button=T_NOTEBOOKLM_SET_UP),
        SettingRow("notebooklm_disconnect", T_NOTEBOOKLM_DISCONNECT, tr("Files in Gemini Notebook stay there."),
                   CONTROL_BUTTON, button=T_NOTEBOOKLM_DISCONNECT_BUTTON),
    ), footer=tr("Unofficial connection: it may stop working if Google changes Gemini Notebook.")),
    SettingsSection(SECTION_AI, T_SECTION_AI, (
        SettingRow("ai_terminal", T_AI_TERMINAL, T_AI_TERMINAL_DETAIL, CONTROL_POPUP, field="ai_terminal"),
        SettingRow("ai_resume", T_AI_RESUME, T_AI_RESUME_DETAIL, CONTROL_SWITCH, field="ai_resume"),
    ), footer=T_AI_FOOTER),
    SettingsSection(SECTION_FOLDER, T_SECTION_FOLDER, (
        SettingRow("dest", T_DEST_LABEL, T_DEST_ROOT_NOTE, CONTROL_FIELD, field="dest", button=T_CHOOSE_FOLDER),
    ), footer=T_DEST_CHANGE_NOTE),
    SettingsSection(SECTION_UPDATES, T_SECTION_UPDATES, (
        SettingRow("check_updates", T_CHECK_UPDATES, T_CHECK_UPDATES_DETAIL, CONTROL_SWITCH, field="check_updates"),
        SettingRow("update", "", control=CONTROL_BUTTON, button=T_CHECK_NOW),  # the version and Check now / Update
    )),
    SettingsSection(SECTION_DANGER, T_SECTION_DANGER, (
        SettingRow("uninstall", T_UNINSTALL_LABEL, uninstall.MESSAGE, CONTROL_BUTTON, button=T_UNINSTALL,
                   destructive=True),
    ), danger=True),
)}


MAS_HIDDEN_SECTIONS = (SECTION_DANGER,)
# A Safari run is only ever the student's (no "after each sync"); the status row carries Disconnect.
MAS_HIDDEN_ROWS = ("check_updates", "notebooklm_auto", "notebooklm_disconnect")
MAS_ONLY_ROWS = ("notebooklm_status",)


def settings_sections(appearance: bool = False, notebooklm: bool = False,
                      auto_relogin: bool = False, *, mas: bool = False,
                      account_row: bool = True) -> tuple[SettingsSection, ...]:
    """The sections the page shows, in order.

    Appearance only where the window can change its theme, NotebookLM only where the app
    has it, the "Automatic re-sign-in" row only where the app does that. Mac App Store
    (``mas``) builds omit sections managed by the Store or disallowed in App Sandbox, and only
    they show Gemini Notebook as one status row (``MAS_ONLY_ROWS``). The macOS window has no
    ``account_row``: signing in and out is in the popover of its profile icon.
    """
    sections = tuple(SECTIONS[key] for key in SECTION_ORDER
                     if key in SECTIONS and (appearance or key != SECTION_APPEARANCE)
                     and (notebooklm or key != SECTION_NOTEBOOKLM)
                     and not (mas and key in MAS_HIDDEN_SECTIONS))
    result: list[SettingsSection] = []
    for section in sections:
        rows = section.rows
        footer = section.footer
        if not account_row:
            rows = tuple(row for row in rows if row.key != "account")
        if not auto_relogin:
            rows = tuple(row for row in rows if row.key != "auto_relogin")
        if mas and section.key == SECTION_AI:
            footer = f"{footer} {T_AI_MAS_FOOTER}"
        rows = tuple(row for row in rows if row.key not in (MAS_HIDDEN_ROWS if mas else MAS_ONLY_ROWS))
        if mas and section.key == SECTION_UPDATES:
            rows = tuple(replace(row, button="") if row.key == "update" else row for row in rows)
            footer = f"{updater.MAS_STORE_UPDATES} {uninstall.MAS_STORE_REMOVAL}"
        result.append(replace(section, rows=rows, footer=footer))
    return tuple(result)


@dataclass(frozen=True)
class RowState:
    """What changes in a row while the app runs; ``None`` keeps the definition's text."""

    title: str | None = None
    detail: str | None = None
    button: str | None = None
    enabled: bool = True
    warning: bool = False  # the title in the warning color


def row_states(status: "WindowStatus") -> dict[str, RowState]:
    """The live part of the rows (who is signed in, the update button, uninstall)."""
    calendar = calendar_presentation(status.calendar, status.calendar_busy, status.calendar_paused,
                                      status.calendar_notice)
    mas = licensing.is_mas()
    update_row = (
        RowState(title=status.version, button="", enabled=False)
        if mas
        else RowState(title=status.version, button=status.update_title, enabled=status.update_enabled)
    )
    return {
        "google_calendar": RowState(title=calendar.title, detail=calendar.detail, button=calendar.button,
                                     enabled=calendar.enabled, warning=calendar.warning),
        "google_calendar_sync": RowState(button=calendar.sync_button, enabled=calendar.sync_enabled),
        "google_calendar_disconnect": RowState(enabled=calendar.disconnect_enabled),
        "account": RowState(title=status.account, button=status.account_title, enabled=status.account_enabled,
                            warning=status.account_warning),
        "update": update_row,
        "uninstall": RowState(enabled=status.uninstall_enabled),
        "ai_terminal": ai_terminal_state(status.ai_terminals, status.ai_terminal),
    }


def notebooklm_disconnect_state(status: "WindowStatus") -> RowState:
    """Kept apart from ``row_states``, for the windows that have these rows."""
    return RowState(enabled=status.notebooklm_connected and not status.notebooklm_busy)


def notebooklm_status_state(status: "WindowStatus") -> RowState:
    """The Mac App Store build's one Gemini Notebook row: connected or not, and the button that applies."""
    if status.notebooklm_connected:
        return RowState(title=T_NOTEBOOKLM_CONNECTED, button=T_NOTEBOOKLM_DISCONNECT_BUTTON,
                        enabled=not status.notebooklm_busy)
    return RowState(title=T_NOTEBOOKLM_NOT_SET_UP, button=T_NOTEBOOKLM_SET_UP, enabled=not status.notebooklm_busy)


def notebooklm_status_action(status: "WindowStatus") -> str:
    """The window action of the status row's button."""
    return "notebooklm_disconnect" if status.notebooklm_connected else "notebooklm_connect"


@dataclass(frozen=True)
class CalendarPresentation:
    """One stable card: status, explanation, and only the relevant actions."""
    title: str
    detail: str
    button: str
    enabled: bool = True
    warning: bool = False
    show_connect: bool = True
    show_sync: bool = False
    show_disconnect: bool = False
    sync_button: str = ""
    sync_enabled: bool = False
    disconnect_enabled: bool = False


def calendar_presentation(status: CalendarStatus, busy: str | None = None,
                          paused: bool = False, notice: str = "") -> CalendarPresentation:
    """The Google Calendar card.

    The error card is for a calendar that was connected (a failed sync, access taken back by
    Google). A connect that was cancelled or timed out is no error: the card says "Not connected"
    and ``notice`` (short-lived, never stored) replaces its explanation for a moment.
    """
    shown = _calendar_card(status, busy, paused)
    return replace(shown, detail=notice) if notice and not busy else shown


def _calendar_card(status: CalendarStatus, busy: str | None, paused: bool) -> CalendarPresentation:
    reconnect = status.needs_reconnect or (status.connected and bool(status.last_error))
    connect = not status.connected or reconnect or busy == "connect"
    controls = dict(show_connect=connect, show_sync=status.connected and not connect,
                    show_disconnect=status.connected,
                    sync_button=tr("Syncing…") if busy == "sync" else tr("Sync calendar now"),
                    sync_enabled=status.connected and not reconnect and not busy and not paused,
                    disconnect_enabled=status.connected and not busy)
    if busy:
        return CalendarPresentation(tr("Google Calendar operation in progress…"),
                                    tr("You can cancel while authorization is waiting in the browser.")
                                    if busy == "connect" else tr("Please wait for the calendar operation to finish."),
                                    tr("Cancel"), busy == "connect", **controls)
    if reconnect:
        return CalendarPresentation(tr("Google Calendar needs to be reconnected") if status.needs_reconnect
                                    else tr("Google Calendar error"), status.last_error or "",
                                    tr("Reconnect"), warning=True, **controls)
    if status.connected:
        instant = parse_due(status.last_sync)
        when = instant.astimezone().strftime("%Y-%m-%d %H:%M") if instant else None
        return CalendarPresentation(tr("Connected"),
                                    tr("Last calendar sync: {time}").format(time=when)
                                    if when else tr("Calendar has not synced yet."),
                                    "", False, **controls)
    return CalendarPresentation(tr("Not connected"),
                                tr("Connect to see Blackboard deadlines in Google Calendar."),
                                tr("Connect Google Calendar"), **controls)


def dest_change_message(old: Path, new: Path, files: int) -> str:
    """The question under ``T_DEST_CHANGE_TITLE``; ``files`` were synced into ``old``.

    ``old`` and ``new`` are the chosen folders; the text names their University folders.
    """
    old, new = sync_root(old), sync_root(new)
    held = ntr("“{folder}” holds {n} file downloaded from Blackboard.",
               "“{folder}” holds {n} files downloaded from Blackboard.", files)
    return (
        held.format(folder=display_path(old), n=files) + "\n\n"
        + tr("{move}: the files are moved to “{folder}”, not downloaded again. "
             "Files you added yourself stay in the old folder.").format(move=T_MOVE, folder=display_path(new))
        + "\n"
        + tr("{redownload}: the files are downloaded again into the new folder; the old folder is not touched."
             ).format(redownload=T_REDOWNLOAD)
    )


@dataclass
class FormValues:
    """The window's inputs, as text the student can edit."""

    base_url: str
    dest: str
    autostart: bool
    check_updates: bool = True
    sync_interval_minutes: int = 60  # 0: only by hand
    language: str = DEFAULT_LANGUAGE
    auto_relogin: bool = True
    notebooklm_auto: bool = True
    ai_terminal: str = ""
    ai_resume: bool = True


@dataclass(frozen=True)
class Submission:
    """Validated settings plus what the app has to do after saving them."""

    settings: Settings
    autostart: bool
    school_changed: bool  # the old session belongs to another host: sign in again
    # Future syncs go to another University folder; see ``DEST_CHOICES``. Choosing
    # ``~/X/University`` instead of ``~/X`` (or back) changes nothing.
    dest_changed: bool
    interval_changed: bool = False  # the next automatic run is recomputed
    language_changed: bool = False  # the app offers to restart in the new language

    def needs_login(self, login_pressed: bool) -> bool:
        return login_pressed or self.school_changed


@dataclass(frozen=True)
class WindowStatus:
    """The live part of the window: who is signed in and which buttons work now.

    Buttons that need the app's single job slot (sign in, sign out, uninstall) are disabled while a sync or a sign-in runs.
    """

    account: str
    account_warning: bool
    account_title: str
    account_action: str  # "login" (saves the form first) | "logout"
    account_enabled: bool
    version: str
    update_title: str
    update_action: str  # "check_updates" | "update"
    update_enabled: bool
    uninstall_enabled: bool = False
    calendar: CalendarStatus = CalendarStatus()
    calendar_busy: str | None = None
    calendar_paused: bool = False
    calendar_notice: str = ""
    notebooklm_connected: bool = False
    notebooklm_busy: bool = False
    ai_terminals: frozenset[str] | None = None
    ai_terminal: str = ""


def window_status(model: AppModel) -> WindowStatus:
    idle = model.busy is None
    name, expired = model.account()
    if model.busy == "login":
        account, title, action = login_waiting_line(model.login_method), T_LOGGING_IN, "login"
    elif name is not None:
        account, title, action = tr("Signed in as {name}").format(name=name), T_LOGOUT, "logout"
    elif expired:
        account, title, action = tr("Your session expired; sign in again."), T_LOGIN, "login"
    else:
        account, title, action = tr("Not signed in yet."), T_LOGIN, "login"
    updates = model.updates
    if updates.busy == "check":
        update_title, update_action = tr("Checking…"), "check_updates"
    elif updates.busy == "download":
        update_title, update_action = tr("Downloading…"), "update"
    elif updates.available is not None:
        update_title, update_action = tr("Update to {version}").format(version=updates.available.version), "update"
    else:
        update_title, update_action = T_CHECK_NOW, "check_updates"
    return WindowStatus(
        calendar=model.calendar, calendar_busy=model.calendar_busy, calendar_paused=model.paused,
        calendar_notice=model.current_calendar_notice(),
        notebooklm_connected=model.notebooklm.connected, notebooklm_busy=model.notebooklm_busy is not None,
        ai_terminals=model.ai_terminals, ai_terminal=model.ai_terminal,
        account=account,
        account_warning=expired and model.busy != "login",
        account_title=title,
        account_action=action,
        account_enabled=idle,
        version=tr("Version {version}").format(version=__version__),
        update_title=update_title,
        update_action=update_action,
        update_enabled=updates.busy is None,
        uninstall_enabled=(idle and updates.busy is None and model.calendar_busy is None
                           and model.notebooklm_busy is None),
    )


def initial_values(
    saved: Settings | None,
    current: Settings,
    autostart: bool,
    *,
    mas: bool | None = None,
    has_folder_bookmark: bool | None = None,
) -> FormValues:
    """Prefill the window with the saved settings, else what the app uses now.

    On the first launch of a direct/Windows build "Start when the computer starts"
    is ticked. On the first launch of the Mac App Store (``mas``) build, both the
    school and the download folder start empty so the student chooses them explicitly
    (via ``NSOpenPanel`` for the folder), and start-at-login is opt-in per App Store
    Review Guideline 2.4.5(iii).
    """
    is_mas = licensing.is_mas() if mas is None else mas
    shown = saved or current
    if is_mas and saved is None:
        base_url = ""
        dest = ""
        default_autostart = autostart
    elif is_mas:
        base_url = demo.DEMO_SCHOOL_LABEL if demo.is_demo_url(shown.base_url) else shown.base_url
        dest = "" if has_folder_bookmark is False else display_path(shown.dest)
        default_autostart = autostart
    else:
        base_url = shown.base_url
        dest = display_path(shown.dest)
        default_autostart = autostart or saved is None
    return FormValues(
        base_url=base_url,
        dest=dest,
        autostart=default_autostart,
        check_updates=shown.check_updates,
        sync_interval_minutes=shown.sync_interval_minutes,
        language=shown.language,
        auto_relogin=shown.auto_relogin,
        notebooklm_auto=shown.notebooklm_auto,
        ai_terminal=shown.ai_terminal,
        ai_resume=shown.ai_resume,
    )


def submit(values: FormValues, current: Settings) -> Submission:
    """Validate the inputs; raises ``SettingsError`` with a message for the student.

    ``current`` is what the app syncs with right now (the saved settings, or
    the defaults before the first save).
    """
    settings = Settings(
        base_url=normalize_base_url(values.base_url),
        dest=normalize_dest(values.dest),
        check_updates=values.check_updates,
        sync_interval_minutes=normalize_sync_interval(values.sync_interval_minutes),
        language=normalize_language(values.language),
        theme=current.theme,  # chosen apart from the form (``Settings.theme``)
        auto_relogin=values.auto_relogin,
        notebooklm_auto=values.notebooklm_auto,
        ai_cli=current.ai_cli,  # chosen on Home's AI card
        ai_resume=values.ai_resume,
        ai_terminal=normalize_ai_terminal(values.ai_terminal),
    )
    return Submission(
        settings=settings,
        autostart=values.autostart,
        school_changed=settings.base_url != current.base_url.rstrip("/"),
        dest_changed=sync_root(settings.dest) != sync_root(current.dest),
        interval_changed=settings.sync_interval_minutes != current.sync_interval_minutes,
        language_changed=settings.language != current.language,
    )


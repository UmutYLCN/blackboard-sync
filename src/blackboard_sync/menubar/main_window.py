"""The main window (AppKit), laid out like Google Drive's: Başlangıç / Home, Sync activity, Announcements,
Dersler, Takvim and Ayarlar.

What the window shows and means lives in ``main_window_model.py`` (sections,
Home, the unsaved-changes bar) and ``settings_form.py`` (the Ayarlar
form, validation, what a changed school or folder implies); this module only
lays out controls, runs the folder picker and reports clicks. The sync
illustration is drawn by ``sync_scene_view.py``.
"""

from __future__ import annotations

import os
import sys
from functools import lru_cache, wraps
from math import ceil
from pathlib import Path
from typing import Callable

import objc
from AppKit import (
    NSAlert,
    NSAlertFirstButtonReturn,
    NSAnimationContext,
    NSAppearanceNameAqua,
    NSAppearanceNameDarkAqua,
    NSApp,
    NSAttributedString,
    NSBackingStoreBuffered,
    NSBezierPath,
    NSBox,
    NSBoxCustom,
    NSBoxSeparator,
    NSButton,
    NSColor,
    NSComboBox,
    NSControlSizeSmall,
    NSEventModifierFlagCommand,
    NSEventModifierFlagDeviceIndependentFlagsMask,
    NSEventTypeKeyDown,
    NSFont,
    NSFontAttributeName,
    NSFontWeightSemibold,
    NSForegroundColorAttributeName,
    NSImage,
    NSImageScaleProportionallyUpOrDown,
    NSImageSymbolConfiguration,
    NSImageView,
    NSLineBreakByTruncatingTail,
    NSLineBreakByWordWrapping,
    NSMenu,
    NSMenuItem,
    NSModalResponseOK,
    NSMutableParagraphStyle,
    NSNoTitle,
    NSOpenPanel,
    NSParagraphStyleAttributeName,
    NSPopover,
    NSPopoverBehaviorTransient,
    NSPopUpButton,
    NSProgressIndicator,
    NSProgressIndicatorStyleBar,
    NSScreen,
    NSBezelBorder,
    NSScrollView,
    NSSwitch,
    NSTextAlignmentCenter,
    NSTextAlignmentRight,
    NSTextField,
    NSView,
    NSViewController,
    NSViewHeightSizable,
    NSViewMinYMargin,
    NSViewWidthSizable,
    NSVisualEffectBlendingModeBehindWindow,
    NSVisualEffectMaterialSidebar,
    NSVisualEffectStateFollowsWindowActiveState,
    NSVisualEffectView,
    NSWindow,
    NSWindowStyleMaskClosable,
    NSWindowStyleMaskMiniaturizable,
    NSWindowStyleMaskTitled,
    NSWorkspace,
)
from Foundation import NSURL, NSMakeRect, NSMaxYEdge, NSObject, NSTimer, NSRunLoop, NSRunLoopCommonModes

from blackboard_sync import ai_launcher, courses, deadlines, licensing, schools, term_confirm
from blackboard_sync.menubar.main_window_model import (
    ACTIVITY,
    AI_ATTENTION,
    AI_COPIED,
    AI_SETUP,
    AI_LAUNCHING,
    AI_OFF,
    AI_OPEN_PREFIX,
    AI_READY,
    COURSES,
    CALENDAR,
    COURSE_PALETTE,
    DEMO_ACTION,
    GENERAL,
    HOME_DEADLINE_ROWS,
    HOME_ANNOUNCEMENT_ROWS,
    HOME_RECENT_ROWS,
    NAV_SECTIONS,
    OVERVIEW,
    REQUIRED_UPDATE_ACTION,
    START_STEPS,
    STATE_ATTENTION,
    STATE_ERROR,
    STATE_PAUSED,
    STATE_SYNCED,
    T_ACTIVITY_EMPTY,
    T_AI_TITLE,
    T_CHOOSE_FOLDER_PLACEHOLDER,
    T_HOME_CALENDAR,
    T_HOME_ANNOUNCEMENTS,
    T_NAME,
    T_NAV_ACTIVITY,
    T_NAV_GENERAL,
    T_NEW,
    T_NOTEBOOKLM,
    T_NOTEBOOKLM_OPEN,
    T_NO_DEADLINES,
    T_OPEN_CALENDAR,
    T_OPEN_FILE,
    T_SHOW_IN_FOLDER,
    T_SIZE,
    T_STATUS,
    T_TRY_DEMO,
    T_VIEW_ALL,
    T_NAV_COURSES,
    T_OPEN_FOLDER,
    T_UPDATE_INTRO,
    T_START_FORM,
    T_START_INTRO,
    T_START_TITLE,
    T_UNSAVED,
    T_WINDOW_TITLE,
    MainStatus,
    RecentRow,
    WindowState,
    course_color_index,
    course_detail,
    course_name_without_code,
    course_title,
    has_changes,
    home_recent_rows,
    recent_count,
    reopen_hint,
)
from blackboard_sync.menubar.model import T_RECENT_EMPTY
from blackboard_sync.i18n import is_rtl, tr
from blackboard_sync import announcements
from blackboard_sync.menubar.main_window_model import ANNOUNCEMENTS
from blackboard_sync.menubar.settings_form import (
    DEST_CHOICES,
    CONTROL_BUTTON,
    CONTROL_FIELD,
    CONTROL_POPUP,
    CONTROL_SWITCH,
    INTERVAL_OPTIONS,
    LANGUAGE_OPTIONS,
    T_AUTOSTART,
    T_CANCEL,
    T_CHOOSE_FOLDER,
    T_CHOOSE_FOLDER_MESSAGE,
    T_CHOOSE_FOLDER_PROMPT,
    T_DEST_CHANGE_TITLE,
    T_DEST_LABEL,
    T_DEST_ROOT_NOTE,
    T_SAVE,
    T_SECTION_ACCOUNT,
    T_URL_LABEL,
    T_URL_PLACEHOLDER,
    FormValues,
    RowState,
    ai_terminal_choices,
    dest_change_message,
    interval_title,
    language_code,
    language_title,
    notebooklm_disconnect_state,
    notebooklm_status_action,
    notebooklm_status_state,
    row_states,
    calendar_presentation,
    settings_sections,
    window_height,
)
from blackboard_sync.menubar.sync_scene_view import SyncSceneView, reduce_motion
from blackboard_sync.menubar.school_picker import SchoolPicker
from blackboard_sync.menubar import rtl_layout
from blackboard_sync.menubar.presentation import configure_main_window, present_main_window
from blackboard_sync.settings import AI_CLIS, AI_CODEX, display_path
from blackboard_sync.system import real_user_home

# The window keeps its width; only the height follows the screen and the student.
WIDTH = 960
SIDEBAR = 210
PAGE = WIDTH - SIDEBAR
PAD = 28
INNER = PAGE - 2 * PAD
HEIGHT = 660  # the content height it opens with when the screen has room
HEADER = 76  # a section's title row; the rest of the section scrolls below it
HOME_SUBTITLE_SHIFT = 18  # Home's header has a second line (the due dates) when there is one
BAR = 60  # Genel's Vazgeç/Kaydet bar
GAP = 16
COLUMN = (INNER - GAP) // 2
FIELD_HEIGHT = 24
BUTTON_HEIGHT = 32
ROW_HEIGHT = 52
# Settings: a section's title, a card of rows, an optional note; a row is a title with its
# description on the left and the control on the right.
SETTINGS_PAD = 18  # inside a card, left and right
ROW_PAD = 14  # above and below a row's text
ROW_MIN = 56
SECTION_GAP = 26
CONTROL_GAP = 16  # between a row's text and its control
FIELD_WIDTH, FIELD_WITH_BUTTON = 300, 230
POPUP_WIDTH = {"interval": 190, "language": 160, "ai_terminal": 190}
SCENE_HEIGHT = 84  # the small illustration in Home's status card while a sync runs
UPDATE_BANNER_HEIGHT = 86
# Home: the left column holds the status card and the last files, the right one notifications and due dates.
LEFT_W = 420
RIGHT_W = INNER - LEFT_W - GAP
SCENE_SMALL = (72, 44)  # the illustration in place of the state symbol while a sync runs
NOTEBOOKLM_TEXT_X = 64  # the NotebookLM card's text lines up with the status card's
NOTEBOOKLM_BASE = 88  # its height before the first layout
NOTEBOOKLM_LINE = 20  # height of each visible text or progress line
NOTEBOOKLM_WARNING_LINES = 3  # a warning's text wraps instead of being cut off
NOTEBOOKLM_FADE = 0.3  # seconds the card takes from one state to the next
ICON_SIZE = 28  # the state symbol beside "Up to date", like Drive's cloud
PILL_H = 36  # Drive's rounded "View all" buttons
AI_TOOL_SIZE, AI_LOGO_SIZE = 44, 24  # the AI card's square buttons and the logos on them
HOME_ROW = 54  # a notification or due-date row on Home
CTRL = 36  # the round buttons at the top right
CTRL_Y = 20
# A button whose title changes with the app's state ("Check now" / "Update to …")
# keeps one width so the row does not jump.
ACTION_WIDTH = 160
ACCOUNT_POPOVER_WIDTH = 260  # the profile icon's popover
ACCOUNT_POPOVER_PAD = 16
CALENDAR_ROW = 64  # the Google Calendar card: one row, with room for a second line of detail
NAV_SYMBOLS = {OVERVIEW: "house", ACTIVITY: "arrow.triangle.2.circlepath", ANNOUNCEMENTS: "megaphone",
               COURSES: "books.vertical", CALENDAR: "calendar"}
# The logo beside the name, without the app icon's background; the frozen app carries it in its bundle.
LOGO = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[3])) / "assets" / "icon" / "logo.png"
# Home's state symbol and its tint.
STATE_SYMBOLS = {
    STATE_SYNCED: ("checkmark.icloud", "systemGreenColor"),
    STATE_PAUSED: ("pause.circle", "secondaryLabelColor"),
    STATE_ATTENTION: ("person.crop.circle.badge.exclamationmark", "systemOrangeColor"),
    STATE_ERROR: ("exclamationmark.icloud", "systemOrangeColor"),
}

# The NotebookLM card's symbol and its tint.
# The AI study session card's symbol and its tint.
AI_SYMBOLS = {
    AI_OFF: ("terminal", "secondaryLabelColor"),
    AI_READY: ("terminal.fill", "controlAccentColor"),
    AI_LAUNCHING: ("terminal.fill", "controlAccentColor"),
    AI_ATTENTION: ("exclamationmark.triangle", "systemOrangeColor"),
    AI_COPIED: ("checkmark.circle.fill", "systemGreenColor"),
    AI_SETUP: ("wrench.and.screwdriver", "controlAccentColor"),
}

# Text fields get Cmd+V and friends from the main menu; while it is not there
# (the app is a menu bar accessory) the window forwards them itself.
EDIT_KEYS = {"x": "cut:", "c": "copy:", "v": "paste:", "a": "selectAll:", "z": "undo:"}

# Called with (values, login pressed); returns (error, field) to show, or None once saved.
SubmitHandler = Callable[[FormValues, bool], "tuple[str, str] | None"]
# Called with "sync", "folder", "login", "logout", "check_updates", "update" or "uninstall".
ActionHandler = Callable[[str], None]


# Arabic reads right to left: after each layout the window is mirrored (rtl_layout).
RIGHT_TO_LEFT = is_rtl()


def _mirrored(method):
    """``method`` lays views out from the left; mirror them afterwards for a right-to-left language."""
    @wraps(method)
    def run(self, *args, **kwargs):
        result = method(self, *args, **kwargs)
        self._mirror()
        return result
    return run


class _FlippedView(NSView):
    def isFlipped(self):
        return True


class _PillButton(NSButton):
    """Drive's rounded button: a capsule ``PILL_H`` high with a bold 13 pt title.

    ``fill`` and ``ink`` are system palette colors, resolved each time the button draws, so they
    follow the light and dark appearance. It fades like a system button when it is disabled.
    """

    def drawRect_(self, rect):
        bounds = self.bounds()
        radius = bounds.size.height / 2
        capsule = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(bounds, radius, radius)
        self.fill.setFill()
        capsule.fill()
        if self.isHighlighted():  # while it is pressed
            NSColor.labelColor().colorWithAlphaComponent_(0.1).setFill()
            capsule.fill()
        objc.super(_PillButton, self).drawRect_(rect)

    def setTitle_(self, title):
        objc.super(_PillButton, self).setTitle_(title)
        style = NSMutableParagraphStyle.alloc().init()
        style.setAlignment_(NSTextAlignmentCenter)
        ink = getattr(self, "ink", None) or NSColor.labelColor()
        self.setAttributedTitle_(NSAttributedString.alloc().initWithString_attributes_(title, {
            NSFontAttributeName: NSFont.boldSystemFontOfSize_(13),
            NSForegroundColorAttributeName: ink,
            NSParagraphStyleAttributeName: style,
        }))

    def setEnabled_(self, flag):
        objc.super(_PillButton, self).setEnabled_(flag)
        self.setAlphaValue_(1.0 if flag else 0.45)


def _pill_width(button) -> float:
    """What a ``_PillButton`` needs for its title: the text and 20 pt of padding on each side."""
    return button.attributedTitle().size().width + 40


def _pill_view(title: str, target, action: str, x: float, y: float, neutral: bool = False,
               filled: bool = False):
    """A ``_PillButton`` at (x, y). Tinted with the accent color like Drive's "View all"; ``neutral``
    (gray) is for the status card's own button ("Sync now", "Sign in"); ``filled`` is a primary CTA."""
    button = _PillButton.alloc().initWithFrame_(NSMakeRect(x, y, 100, PILL_H))
    button.setBordered_(False)
    button.setTarget_(target)
    button.setAction_(action)
    if filled:
        button.ink, button.fill = NSColor.whiteColor(), NSColor.controlAccentColor()
    elif neutral:
        button.ink, button.fill = NSColor.labelColor(), NSColor.labelColor().colorWithAlphaComponent_(0.1)
    else:
        button.ink, button.fill = (NSColor.controlAccentColor(),
                                   NSColor.controlAccentColor().colorWithAlphaComponent_(0.22))
    button.setTitle_(title)
    button.setFrameSize_((_pill_width(button), PILL_H))
    return button


class _LogoButton(NSButton):
    """A square button with an AI tool's logo; the tool used last has an accent border."""

    def drawRect_(self, rect):
        size = self.bounds().size
        shape = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
            NSMakeRect(1, 1, size.width - 2, size.height - 2), 10, 10)
        NSColor.labelColor().colorWithAlphaComponent_(0.16 if self.isHighlighted() else 0.07).setFill()
        shape.fill()
        if getattr(self, "current", False):
            NSColor.controlAccentColor().setStroke()
            shape.setLineWidth_(1.5)
            shape.stroke()
        objc.super(_LogoButton, self).drawRect_(rect)

    def setEnabled_(self, flag):
        objc.super(_LogoButton, self).setEnabled_(flag)
        self.setAlphaValue_(1.0 if flag else 0.45)


def _logo_button(key: str, target, tag: int):
    button = _LogoButton.alloc().initWithFrame_(NSMakeRect(0, 0, AI_TOOL_SIZE, AI_TOOL_SIZE))
    button.setBordered_(False)
    button.setTarget_(target)
    button.setAction_("aiTool:")
    button.setTag_(tag)
    image = NSImage.alloc().initWithContentsOfFile_(str(ai_launcher.logo_path(key)))
    if image is None:  # a broken installation: the tool's first letter still names the button
        button.setTitle_(ai_launcher.TOOLS[key].name[0])
        return button
    image.setSize_((AI_LOGO_SIZE, AI_LOGO_SIZE))
    button.setTitle_("")
    button.setImage_(image)
    button.setImagePosition_(1)  # NSImageOnly
    if key == AI_CODEX:  # OpenAI's mark is black on light and white on dark
        image.setTemplate_(True)
        button.setContentTintColor_(NSColor.textColor())
    return button


class _AvatarButton(NSButton):
    """The click and keyboard target over the profile icon; the icon itself is drawn under it."""

    def drawFocusRingMask(self):
        NSBezierPath.bezierPathWithOvalInRect_(self.bounds()).fill()

    def focusRingMaskBounds(self):
        return self.bounds()


class _EditableWindow(NSWindow):
    school_picker = None  # while its list is open, Return and Escape belong to it

    def performKeyEquivalent_(self, event):
        picker = self.school_picker
        if picker is not None and picker.is_open() and event.type() == NSEventTypeKeyDown:
            key = event.charactersIgnoringModifiers()
            if key in ("\r", "\x03"):  # Return and Enter pick; the default button waits
                picker.choose()
                return True
            if key == "\x1b":
                picker.hide()
                return True
        flags = event.modifierFlags() & NSEventModifierFlagDeviceIndependentFlagsMask
        if event.type() == NSEventTypeKeyDown and flags == NSEventModifierFlagCommand:
            action = EDIT_KEYS.get(event.charactersIgnoringModifiers())
            responder = self.firstResponder()
            if action and responder is not None and responder.tryToPerform_with_(action, self):
                return True
        return objc.super(_EditableWindow, self).performKeyEquivalent_(event)


class _Target(NSObject):
    """Receives clicks, text edits and the window-closed notice for ``MainWindow``."""

    def nav_(self, sender):
        self.owner.select(NAV_SECTIONS[int(sender.tag())])

    def pause_(self, _sender):
        self.owner.on_action("pause")

    def gear_(self, _sender):
        self.owner.select(GENERAL)

    def homeAction_(self, _sender):
        self.owner.on_action(self.owner.status.home.action)

    def notebooklm_(self, _sender):
        self.owner.on_action(self.owner.status.notebooklm.action)

    def notebooklmOpen_(self, _sender):
        self.owner.on_action("notebooklm_open")

    def notebooklmDisconnect_(self, _sender):
        self.owner.on_action("notebooklm_disconnect")

    def notebooklmStatus_(self, _sender):
        self.owner.on_action(notebooklm_status_action(self.owner.status.form))

    def aiTool_(self, sender):
        self.owner.on_action(AI_OPEN_PREFIX + AI_CLIS[int(sender.tag())])

    def aiAction_(self, _sender):
        if self.owner.status.ai.action:
            self.owner.on_action(self.owner.status.ai.action)

    def aiSecondary_(self, _sender):
        if self.owner.status.ai.secondary_action:
            self.owner.on_action(self.owner.status.ai.secondary_action)

    def windowDidResize_(self, _notification):
        self.owner.reflow_overview()

    def showActivity_(self, _sender):
        self.owner.select(ACTIVITY)

    def showAnnouncements_(self, _sender):
        self.owner.select(ANNOUNCEMENTS)

    def openHomeAnnouncement_(self, sender):
        rows = self.owner.home_announcements
        index = int(sender.tag())
        if 0 <= index < len(rows):
            self.owner.on_open_announcement(rows[index])

    def googleCalendar_(self, _sender):
        self.owner.on_action("calendar_connect")

    def googleCalendarSync_(self, _sender):
        self.owner.on_action("calendar_sync")

    def googleCalendarDisconnect_(self, _sender):
        self.owner.on_action("calendar_disconnect")

    def showCalendar_(self, _sender):
        self.owner.select(CALENDAR)

    def openHomeDeadline_(self, sender):
        self.owner.on_deadline(self.owner.home_deadline_targets[int(sender.tag())])

    def recentMenu_(self, sender):
        rows = self.owner.status.recent
        index = int(sender.tag())
        if 0 <= index < len(rows):
            self.owner.show_file_menu(sender, rows[index].path)

    def activityMenu_(self, sender):
        rows = self.owner.status.activity
        index = int(sender.tag())
        if 0 <= index < len(rows):
            self.owner.show_file_menu(sender, rows[index].path)

    def menuOpen_(self, item):
        self.owner.on_open(str(item.representedObject()))

    def menuReveal_(self, item):
        self.owner.on_reveal(str(item.representedObject()))

    def openActivity_(self, sender):
        rows = self.owner.status.activity
        index = int(sender.tag())
        if 0 <= index < len(rows):
            self.owner.on_open(rows[index].path)

    def openDeadline_(self, sender):
        self.owner.on_deadline(self.owner.deadline_targets[int(sender.tag())])

    def sync_(self, _sender):
        self.owner.on_action("sync")

    def folder_(self, _sender):
        self.owner.on_action("folder")

    def login_(self, _sender):
        self.owner.on_action("login")

    def openRecent_(self, sender):
        rows = self.owner.status.recent
        index = int(sender.tag())
        if index < len(rows):
            self.owner.on_open(rows[index].path)

    def recentTick_(self, _timer):
        self.owner.observe_recent()

    def windowDidResignKey_(self, _notification):
        if self.owner.recent_seen is not None:
            self.owner.recent_seen.reset_exposure()

    def windowDidMiniaturize_(self, _notification):
        if self.owner.recent_seen is not None:
            self.owner.recent_seen.hide()

    def windowDidDeminiaturize_(self, _notification):
        self.owner._show_section()
        self.owner.on_section(self.owner.section)

    def start_(self, _sender):
        self.owner.submit(login=self.owner.status.start_login)

    def tryDemo_(self, _sender):
        self.owner.try_demo()

    def openAnnouncement_(self, sender):
        rows = self.owner._drawn_announcements or ()
        index = int(sender.tag())
        if 0 <= index < len(rows):
            self.owner.on_open_announcement(rows[index])

    def avatar_(self, _sender):
        self.owner.toggle_account_popover()

    def account_(self, _sender):
        self.owner.account_popover_pressed()

    def changed_(self, sender):
        self.owner.changed(sender)

    def controlTextDidChange_(self, notification):
        field = notification.object()
        self.owner.changed(field)
        if isinstance(field, NSComboBox):
            self.owner.school_picker.show(field)

    def controlTextDidEndEditing_(self, notification):
        if notification.object() is self.owner.school_picker.field:
            self.owner.school_picker.hide()

    def control_textView_doCommandBySelector_(self, control, _view, selector):
        picker = self.owner.school_picker
        if control is not picker.field:
            return False
        command = str(selector)
        if command in ("moveDown:", "moveUp:"):
            picker.move(1 if command == "moveDown:" else -1)
        elif command == "insertNewline:":
            picker.choose()
        elif command == "cancelOperation:":
            picker.hide()
        else:
            return False
        return True

    def comboBoxWillPopUp_(self, _notification):
        self.owner.school_picker.hide()  # the arrow's own list of every school takes its place

    def comboBoxSelectionDidChange_(self, notification):
        box = notification.object()
        box.setStringValue_(box.objectValueOfSelectedItem())  # the box still holds the old text at this point
        self.owner.changed(box)

    def courseToggled_(self, sender):
        self.owner.toggle_course(self.owner.course_ids[int(sender.tag())], bool(sender.state()))

    def update_(self, _sender):
        self.owner.on_action(self.owner.status.form.update_action)

    def requiredUpdate_(self, _sender):
        self.owner.on_action(REQUIRED_UPDATE_ACTION)

    def uninstall_(self, _sender):
        self.owner.on_action("uninstall")

    def save_(self, _sender):
        self.owner.submit(login=False)

    def cancel_(self, _sender):
        self.owner.discard()

    def chooseFolder_(self, sender):
        self.owner.choose_folder(sender)

    def windowWillClose_(self, _notification):
        self.owner.closed()


def _school_box(placeholder: str):
    """The school address field: the arrow lists every known school, typing lists the matching ones
    (``SchoolPicker``)."""
    box = NSComboBox.alloc().initWithFrame_(NSMakeRect(0, 0, FIELD_WIDTH, FIELD_HEIGHT))
    box.addItemsWithObjectValues_(schools.suggestions())
    box.setNumberOfVisibleItems_(10)
    box.setCompletes_(False)  # completing the first name that starts alike would fight the typing
    box.setPlaceholderString_(placeholder)
    return box


def _label(text: str, size: float | None = None, bold: bool = False, secondary: bool = False):
    field = NSTextField.labelWithString_(text)
    size = size or NSFont.systemFontSize()
    field.setFont_(NSFont.boldSystemFontOfSize_(size) if bold else NSFont.systemFontOfSize_(size))
    if secondary:
        field.setTextColor_(NSColor.secondaryLabelColor())
    field.setLineBreakMode_(NSLineBreakByTruncatingTail)
    return field


def _wrapping(text: str, width: float, size: float | None = None, secondary: bool = False,
              bold: bool = False):
    """A multi-line label and the height it needs at ``width``."""
    field = NSTextField.wrappingLabelWithString_(text)
    font = NSFont.boldSystemFontOfSize_ if bold else NSFont.systemFontOfSize_
    field.setFont_(font(size or NSFont.systemFontSize()))
    if secondary:
        field.setTextColor_(NSColor.secondaryLabelColor())
    field.setPreferredMaxLayoutWidth_(width)
    return field, field.fittingSize().height


def _symbol_image(name: str, size: float):
    """An SF Symbol at ``size`` points (None when the system has no such symbol)."""
    image = NSImage.imageWithSystemSymbolName_accessibilityDescription_(name, None)
    if image is None:
        return None
    config = NSImageSymbolConfiguration.configurationWithPointSize_weight_scale_(size, 4, 2)
    return image.imageWithSymbolConfiguration_(config) or image


def _small() -> float:
    return NSFont.smallSystemFontSize()


def _card(frame, warning: bool = False):
    """A rounded box whose content view is flipped (y grows downwards)."""
    box = NSBox.alloc().initWithFrame_(frame)
    box.setBoxType_(NSBoxCustom)
    box.setTitlePosition_(NSNoTitle)
    box.setCornerRadius_(10)
    box.setBorderWidth_(1)
    box.setContentViewMargins_((0, 0))
    _tone(box, warning)
    box.setContentView_(_FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, frame.size.width, frame.size.height)))
    return box


def _tone(box, warning: bool) -> None:
    if warning:
        box.setFillColor_(NSColor.systemOrangeColor().colorWithAlphaComponent_(0.12))
        box.setBorderColor_(NSColor.systemOrangeColor().colorWithAlphaComponent_(0.45))
    else:
        box.setFillColor_(NSColor.controlBackgroundColor())
        box.setBorderColor_(NSColor.separatorColor())


def _danger_tone(box) -> None:
    """The Danger zone's card: a faint red fill and border, in the system's own red."""
    box.setFillColor_(NSColor.systemRedColor().colorWithAlphaComponent_(0.06))
    box.setBorderColor_(NSColor.systemRedColor().colorWithAlphaComponent_(0.4))


def _hairline(x: float, y: float, width: float):
    line = NSBox.alloc().initWithFrame_(NSMakeRect(x, y, width, 1))
    line.setBoxType_(NSBoxSeparator)
    return line


class _SettingsRow:
    """The views of one Settings row, so the app's state can reach them by the row's key."""

    def __init__(self, title, detail, control):
        self.title, self.detail, self.control = title, detail, control


# Which attributes of the window hold a row's control, its title and its description.
ROW_ATTRIBUTES = {
    "base_url": ("url_field", None, None),
    "google_calendar": (None, None, None),
    "google_calendar_sync": (None, None, None),
    "google_calendar_disconnect": (None, None, None),
    "interval": ("interval_popup", None, None),
    "autostart": ("autostart", None, None),
    "auto_relogin": ("auto_relogin", None, None),
    "language": ("language_popup", None, None),
    "dest": ("dest_field", None, None),
    "notebooklm_auto": ("notebooklm_switch", None, None),
    "notebooklm_disconnect": (None, None, None),
    "notebooklm_status": (None, None, None),
    "ai_terminal": ("terminal_popup", None, None),
    "ai_resume": ("ai_resume_switch", None, None),
    "check_updates": ("check_updates", None, None),
    "update": ("update_button", "version_label", None),
    "uninstall": ("uninstall_button", None, None),
}
# A button of a row that acts at once, and the buttons whose title changes keep one width.
ROW_ACTIONS = {"google_calendar": "googleCalendar:", "google_calendar_sync": "googleCalendarSync:",
               "google_calendar_disconnect": "googleCalendarDisconnect:", "update": "update:", "uninstall": "uninstall:",
               "notebooklm_disconnect": "notebooklmDisconnect:", "notebooklm_status": "notebooklmStatus:"}
ROW_BUTTON_WIDTH = {"update": ACTION_WIDTH, "notebooklm_status": ACTION_WIDTH}
# Rows whose description changes while the app runs keep room for two lines.
LIVE_DETAIL_LINES = {"ai_terminal": 2}


def _pill(frame, color):
    """A filled rounded shape (a badge, the avatar, a step number)."""
    box = NSBox.alloc().initWithFrame_(frame)
    box.setBoxType_(NSBoxCustom)
    box.setTitlePosition_(NSNoTitle)
    box.setBorderWidth_(0)
    box.setCornerRadius_(frame.size.height / 2)
    box.setFillColor_(color)
    box.setContentViewMargins_((0, 0))
    return box


def _centered(text: str, frame, size: float, bold: bool = False, font=None):
    field = _label(text, size, bold=bold)
    if font is not None:
        field.setFont_(font)
    field.setAlignment_(NSTextAlignmentCenter)
    height = field.fittingSize().height
    field.setFrame_(NSMakeRect(0, (frame.size.height - height) / 2, frame.size.width, height))
    return field


@lru_cache(maxsize=len(COURSE_PALETTE))
def _course_badge_colors(index: int):
    def srgb(hex_color):
        channels = bytes.fromhex(hex_color[1:])
        return NSColor.colorWithSRGBRed_green_blue_alpha_(*(channel / 255 for channel in channels), 1)

    def dynamic(light, dark):
        def color_for_appearance(appearance):
            match = appearance.bestMatchFromAppearancesWithNames_([NSAppearanceNameAqua, NSAppearanceNameDarkAqua])
            return dark if match == NSAppearanceNameDarkAqua else light

        return NSColor.colorWithName_dynamicProvider_(None, color_for_appearance)

    light, dark = COURSE_PALETTE[index]
    return tuple(dynamic(srgb(day), srgb(night)) for day, night in zip(light, dark))


def _course_detail(parent, x, y, width, detail, code, when, color, course_title: str = ""):
    """Draw Home's metadata line with a course badge, optional truncated course title, and timestamp."""
    height = 18
    if not (code and color is not None):
        line = _label(detail, _small(), secondary=True)
        line.setFrame_(NSMakeRect(x, y + 2, width, 15))
        line.setToolTip_(detail)
        parent.addSubview_(line)
        return
    font = NSFont.systemFontOfSize_weight_(11, NSFontWeightSemibold)
    text_size = NSAttributedString.alloc().initWithString_attributes_(code, {NSFontAttributeName: font}).size()
    has_trailing = bool(course_title or when)
    badge_width = min(ceil(text_size.width) + 12, width * 0.65 if has_trailing else width)
    fill, ink = _course_badge_colors(color)
    badge = _pill(NSMakeRect(x, y, badge_width, height), fill)
    badge.setCornerRadius_(6)
    badge.setToolTip_(detail)
    label = _centered(code, NSMakeRect(0, 0, badge_width, height), 11, font=font)
    label.setTextColor_(ink)
    badge.contentView().addSubview_(label)
    parent.addSubview_(badge)
    if not has_trailing:
        return
    x += badge_width + 6
    width = max(0.0, width - badge_width - 6)
    if course_title and when:
        combined = _label(f"{course_title} · {when}", _small(), secondary=True)
        combined.setToolTip_(detail)
        if ceil(combined.fittingSize().width) <= width:
            combined.setFrame_(NSMakeRect(x, y + 2, width, 15))
            parent.addSubview_(combined)
            return
        when_field = _label(f"· {when}", _small(), secondary=True)
        when_field.setToolTip_(detail)
        suffix_width = min(ceil(when_field.fittingSize().width), max(0.0, width - 24))
        title_width = max(0.0, width - suffix_width)
        if title_width > 0:
            title_field = _label(course_title, _small(), secondary=True)
            title_field.setFrame_(NSMakeRect(x, y + 2, title_width, 15))
            title_field.setToolTip_(detail)
            parent.addSubview_(title_field)
        if suffix_width > 0:
            when_field.setFrame_(NSMakeRect(x + title_width, y + 2, suffix_width, 15))
            parent.addSubview_(when_field)
        return
    line = _label(course_title or when, _small(), secondary=True)
    line.setFrame_(NSMakeRect(x, y + 2, width, 15))
    line.setToolTip_(detail)
    parent.addSubview_(line)


def _primary(button) -> None:
    button.setBezelColor_(NSColor.controlAccentColor())


def _scroll(frame, document_height: float):
    """A vertical scroll view with a flipped document view of the scroll view's width."""
    scroll = NSScrollView.alloc().initWithFrame_(frame)
    scroll.setHasVerticalScroller_(True)
    scroll.setAutohidesScrollers_(True)
    scroll.setDrawsBackground_(False)
    scroll.setAutoresizingMask_(NSViewHeightSizable)
    document = _FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, frame.size.width, document_height))
    scroll.setDocumentView_(document)
    return scroll, document


def file_icon(name: str):
    return NSWorkspace.sharedWorkspace().iconForFileType_(Path(name).suffix[1:] or "txt")


class MainWindow:
    def __init__(
        self,
        values: FormValues,
        status: MainStatus,
        on_submit: SubmitHandler,
        on_action: ActionHandler,
        on_close: Callable[[], None],
        on_values: Callable[[], FormValues] | None = None,
        on_open: Callable[[str], None] = lambda path: None,
        on_courses=lambda: (),
        on_course_toggle: Callable[[str, bool], None] = lambda course_id, enabled: None,
        on_section: Callable[[str], None] = lambda section: None,
        reopen_where: str = tr("Applications or Launchpad"),
        on_deadlines=deadlines.DeadlinePage,
        on_deadline: Callable[[str], None] = lambda target: None,
        recent_seen=None,
        on_seen=lambda: None,
        on_announcements=lambda: (),
        on_open_announcement=lambda row: None,
        on_reveal: Callable[[str], None] = lambda path: None,
    ):
        self.on_submit, self.on_action, self.on_close = on_submit, on_action, on_close
        self.on_section = on_section
        self.on_deadlines, self.on_deadline = on_deadlines, on_deadline
        self._drawn_deadlines = None
        self._drawn_deadline_colors = None
        self.deadline_targets = []
        self.home_deadline_targets = []
        self.home_announcements = ()
        self._drawn_home = None
        self._drawn_activity = None
        self.recent_seen, self.on_seen = recent_seen, on_seen
        self._recent_timer = None
        self.on_values = on_values or (lambda: self.saved)
        self.on_open = on_open
        self.on_reveal = on_reveal
        self.on_courses, self.on_course_toggle = on_courses, on_course_toggle
        self.on_announcements, self.on_open_announcement = on_announcements, on_open_announcement
        self.state = WindowState()
        self.status = status
        self.saved = values
        self.error = ""
        self._terminal_choices: tuple[tuple[str, str], ...] = ()
        self._terminal_dirty = False
        self._picked_folders: dict[str, object] = {}
        # Optional Settings controls omitted in Mac App Store (mas) builds.
        self.check_updates = None
        self.notebooklm_switch = None
        self.terminal_popup = None
        self.ai_resume_switch = None
        self.uninstall_button = None
        self._drawn_recent = None
        self._drawn_announcements = None
        self._drawn_announcement_colors = None
        self._drawn_courses = None
        self.course_ids: list[str] = []
        self.target = _Target.alloc().init()
        self.target.owner = self
        self.school_picker = SchoolPicker(self.changed)
        self.window = _EditableWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, WIDTH, HEIGHT),
            NSWindowStyleMaskTitled | NSWindowStyleMaskClosable | NSWindowStyleMaskMiniaturizable,
            NSBackingStoreBuffered,
            False,
        )
        self.window.setReleasedWhenClosed_(False)
        self.window.school_picker = self.school_picker
        configure_main_window(self.window)
        self.window.setTitle_(T_WINDOW_TITLE)
        self.window.setDelegate_(self.target)
        root = _FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, WIDTH, HEIGHT))
        self.window.setContentView_(root)
        self._build_sidebar(root)
        self.pages = {}
        for name, build in (("start", self._build_start), (OVERVIEW, self._build_overview),
                            (ACTIVITY, self._build_activity),
                            (CALENDAR, self._build_calendar),
                            (ANNOUNCEMENTS, self._build_announcements),
                            (GENERAL, self._build_general), (COURSES, self._build_courses)):
            page = _FlippedView.alloc().initWithFrame_(NSMakeRect(SIDEBAR, 0, PAGE, HEIGHT))
            page.setAutoresizingMask_(NSViewHeightSizable)
            page.setHidden_(True)
            root.addSubview_(page)
            self.pages[name] = page
            if name == "start":
                build(page, reopen_where)
            else:
                build(page)
        self._build_topbar(root)
        # The fields Başlangıç and Ayarlar share edit the same draft.
        self.mirrors = {}
        for one, other in ((self.start_url, self.url_field), (self.start_dest, self.dest_field),
                           (self.start_autostart, self.autostart)):
            self.mirrors[one], self.mirrors[other] = other, one
        self.set_values(values)
        self.update_status(status)
        self.refresh_courses()  # the sidebar shows how many courses sync from the start
        self._show_section()
        self._mirror()

    def _mirror(self) -> None:
        if RIGHT_TO_LEFT:
            rtl_layout.mirror(self.window.contentView())

    # -- layout --------------------------------------------------------------
    def _build_sidebar(self, root) -> None:
        sidebar = NSVisualEffectView.alloc().initWithFrame_(NSMakeRect(0, 0, SIDEBAR, HEIGHT))
        sidebar.setMaterial_(NSVisualEffectMaterialSidebar)
        sidebar.setBlendingMode_(NSVisualEffectBlendingModeBehindWindow)
        sidebar.setState_(NSVisualEffectStateFollowsWindowActiveState)
        sidebar.setAutoresizingMask_(NSViewHeightSizable)
        root.addSubview_(sidebar)
        view = _FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, SIDEBAR, HEIGHT))
        view.setAutoresizingMask_(NSViewWidthSizable | NSViewHeightSizable)
        sidebar.addSubview_(view)

        logo = NSImageView.alloc().initWithFrame_(NSMakeRect(16, 18, 36, 36))
        image = NSImage.alloc().initWithContentsOfFile_(str(LOGO))
        logo.setImage_(image if image is not None and image.isValid() else NSApp.applicationIconImage())
        logo.setImageScaling_(NSImageScaleProportionallyUpOrDown)
        view.addSubview_(logo)
        name = _label(T_WINDOW_TITLE, 13, bold=True)
        name.setFrame_(NSMakeRect(60, 27, SIDEBAR - 72, 18))
        view.addSubview_(name)

        # Drive's "Open Drive folder": the one big button above the sections.
        # A rounded, filled pill with a folder symbol, like Drive's.
        pill = _card(NSMakeRect(14, 70, SIDEBAR - 28, 48))
        pill.setCornerRadius_(16)
        pill.setFillColor_(NSColor.quaternaryLabelColor())
        pill.setBorderWidth_(0)
        content = pill.contentView()
        folder_icon = NSImageView.alloc().initWithFrame_(NSMakeRect(16, 13, 22, 22))
        folder_icon.setImage_(_symbol_image("folder", 17))
        folder_icon.setContentTintColor_(NSColor.labelColor())
        content.addSubview_(folder_icon)
        folder_title = _label(T_OPEN_FOLDER, 14)
        folder_title.setFrame_(NSMakeRect(48, 14, SIDEBAR - 28 - 60, 20))
        content.addSubview_(folder_title)
        self.folder_button = NSButton.buttonWithTitle_target_action_("", self.target, "folder:")
        self.folder_button.setBordered_(False)
        self.folder_button.setTransparent_(True)
        self.folder_button.setAccessibilityLabel_(T_OPEN_FOLDER)
        self.folder_button.setToolTip_(T_OPEN_FOLDER)
        self.folder_button.setFrame_(NSMakeRect(0, 0, SIDEBAR - 28, 48))
        content.addSubview_(self.folder_button)
        view.addSubview_(pill)

        self.nav_items = {}
        y = 134
        for index, section in enumerate(NAV_SECTIONS):
            highlight = _pill(NSMakeRect(10, y, SIDEBAR - 20, 32), NSColor.quaternaryLabelColor())
            highlight.setCornerRadius_(6)
            view.addSubview_(highlight)
            icon = NSImageView.alloc().initWithFrame_(NSMakeRect(20, y + 7, 18, 18))
            icon.setImage_(NSImage.imageWithSystemSymbolName_accessibilityDescription_(NAV_SYMBOLS[section], None))
            view.addSubview_(icon)
            title = _label("", 13)
            title.setFrame_(NSMakeRect(46, y + 7, SIDEBAR - 46 - 16, 18))
            view.addSubview_(title)
            # One transparent button over the row takes the click.
            button = NSButton.buttonWithTitle_target_action_("", self.target, "nav:")
            button.setBordered_(False)
            button.setTransparent_(True)
            button.setTag_(index)
            button.setFrame_(NSMakeRect(10, y, SIDEBAR - 20, 32))
            view.addSubview_(button)
            self.nav_items[section] = (highlight, icon, title, button)
            y += 36
        self.nav_items[ACTIVITY][2].setStringValue_(T_NAV_ACTIVITY)
        self.nav_items[ANNOUNCEMENTS][2].setStringValue_(announcements.T_TAB)
        self.nav_items[COURSES][2].setStringValue_(T_NAV_COURSES)
        self.nav_items[CALENDAR][2].setStringValue_(deadlines.T_TAB)
        self.sidebar_view = view

    def _build_topbar(self, root) -> None:
        """Duraklat / Devam et, Ayarlar and the account: round buttons at the right of every page's title."""
        self.topbar = []
        x = WIDTH - PAD - CTRL
        # The account (initials) opens a popover: who is signed in, with Sign in / Sign out.
        self.avatar = _pill(NSMakeRect(x, CTRL_Y, CTRL, CTRL), NSColor.controlAccentColor().colorWithAlphaComponent_(0.18))
        self.avatar_text = _centered("", NSMakeRect(0, 0, CTRL, CTRL), 13, bold=True)
        self.avatar_text.cell().setAccessibilityElement_(False)  # the button over it speaks for the icon
        self.avatar.contentView().addSubview_(self.avatar_text)
        self.avatar_button = _AvatarButton.alloc().initWithFrame_(NSMakeRect(0, 0, CTRL, CTRL))
        self.avatar_button.setTitle_("")
        self.avatar_button.setBordered_(False)
        self.avatar_button.setTarget_(self.target)
        self.avatar_button.setAction_("avatar:")
        self.avatar_button.setAccessibilityLabel_(T_SECTION_ACCOUNT)
        self.avatar.contentView().addSubview_(self.avatar_button)
        root.addSubview_(self.avatar)
        self._build_account_popover()
        x -= CTRL + 8
        self.gear_button = self._round_button("gearshape", "gear:", x)
        self.gear_button.setToolTip_(T_NAV_GENERAL)
        self.gear_button.setAccessibilityLabel_(T_NAV_GENERAL)
        root.addSubview_(self.gear_button)
        x -= CTRL + 8
        self.pause_button = self._round_button("pause.circle", "pause:", x)
        root.addSubview_(self.pause_button)
        self.topbar = [self.avatar, self.gear_button, self.pause_button]

    def _place_topbar(self, visible: str) -> None:
        """Keep the buttons in the title's row: Home scrolls its title away, and them with it."""
        home = visible == OVERVIEW
        parent = self.overview_scroll.documentView() if home else self.window.contentView()
        right = (PAGE if home else WIDTH) - PAD - CTRL
        for index, view in enumerate(self.topbar):
            if view.superview() != parent:
                parent.addSubview_(view)
            view.setFrameOrigin_((right - index * (CTRL + 8), CTRL_Y))

    def _round_button(self, symbol: str, action: str, x: float):
        button = NSButton.buttonWithTitle_target_action_("", self.target, action)
        button.setBordered_(False)
        button.setImage_(_symbol_image(symbol, 24))
        button.setImagePosition_(1)  # NSImageOnly
        button.setContentTintColor_(NSColor.secondaryLabelColor())
        button.setFrame_(NSMakeRect(x, CTRL_Y, CTRL, CTRL))
        return button

    def _build_account_popover(self) -> None:
        width = ACCOUNT_POPOVER_WIDTH - 2 * ACCOUNT_POPOVER_PAD
        view = _FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, ACCOUNT_POPOVER_WIDTH, 100))
        self.account_label, _ = _wrapping(" ", width, 13, bold=True)
        self.account_school, _ = _wrapping(" ", width, _small(), secondary=True)
        self.account_button = NSButton.buttonWithTitle_target_action_("", self.target, "account:")
        for child in (self.account_label, self.account_school, self.account_button):
            view.addSubview_(child)
        controller = NSViewController.alloc().init()
        controller.setView_(view)
        self.account_popover = NSPopover.alloc().init()
        self.account_popover.setBehavior_(NSPopoverBehaviorTransient)  # a click elsewhere or Escape closes it
        self.account_popover.setContentViewController_(controller)

    def _draw_account_popover(self) -> None:
        """Who is signed in and at which school; otherwise why not, with Sign in."""
        status = self.status
        signed_in = status.form.account_action == "logout"
        width = ACCOUNT_POPOVER_WIDTH - 2 * ACCOUNT_POPOVER_PAD
        y = ACCOUNT_POPOVER_PAD
        lines = ((self.account_label, status.account.title if signed_in else status.form.account),
                 (self.account_school, status.account.school if signed_in else ""))
        for field, text in lines:
            field.setStringValue_(text)
            field.setHidden_(not text)
            if text:
                height = field.fittingSize().height
                field.setFrame_(NSMakeRect(ACCOUNT_POPOVER_PAD, y, width, height))
                y += height + 4
        self.account_label.setTextColor_(NSColor.systemOrangeColor() if status.form.account_warning
                                         else NSColor.labelColor())
        self.account_button.setTitle_(status.form.account_title)
        self.account_button.setEnabled_(status.form.account_enabled)
        y += 8
        self.account_button.setFrame_(NSMakeRect(ACCOUNT_POPOVER_PAD, y, width, BUTTON_HEIGHT))
        height = y + BUTTON_HEIGHT + ACCOUNT_POPOVER_PAD - 4
        view = self.account_popover.contentViewController().view()
        view.setFrameSize_((ACCOUNT_POPOVER_WIDTH, height))
        self.account_popover.setContentSize_((ACCOUNT_POPOVER_WIDTH, height))
        if RIGHT_TO_LEFT:  # the popover is its own window, outside the mirrored one
            rtl_layout.mirror(view)

    def toggle_account_popover(self) -> None:
        if self.account_popover.isShown():
            self.account_popover.close()
            return
        self._draw_account_popover()
        self.account_popover.showRelativeToRect_ofView_preferredEdge_(
            self.avatar_button.bounds(), self.avatar_button, NSMaxYEdge)  # under the (flipped) button
        window = self.account_popover.contentViewController().view().window()
        if window is not None:  # the keyboard starts on the button
            window.makeFirstResponder_(self.account_button)

    @_mirrored
    def account_popover_pressed(self) -> None:
        """The popover's Sign in / Sign out: close it first, so it is not over what comes next."""
        self.account_popover.close()
        self.account_pressed()
        if self.error and self.state.section != GENERAL:
            self.select(GENERAL)  # what stopped the sign-in is shown under Settings

    def _header(self, page, title: str):
        label = _label(title, 22, bold=True)
        label.setFrame_(NSMakeRect(PAD, 26, INNER - 330, 30))
        page.addSubview_(label)
        return label

    def _build_start(self, page, reopen_where: str) -> None:
        scroll, view = _scroll(NSMakeRect(0, 0, PAGE, HEIGHT), 1)
        self.start_scroll = scroll
        page.addSubview_(scroll)
        self.start_update_banner = self._build_update_banner(page)
        title, height = _wrapping(T_START_TITLE, INNER, 20)
        title.setFont_(NSFont.boldSystemFontOfSize_(20))
        height = title.fittingSize().height
        title.setFrame_(NSMakeRect(PAD, 26, INNER, height))
        view.addSubview_(title)
        y = 26 + height + 6
        intro, height = _wrapping(T_START_INTRO, INNER, secondary=True)
        intro.setFrame_(NSMakeRect(PAD, y, INNER, height))
        view.addSubview_(intro)
        top = y + height + 24

        # Left: the three steps, then how to find the window again.
        left = 300
        y = top
        for number, (step, text) in enumerate(START_STEPS, start=1):
            circle = _pill(NSMakeRect(PAD, y, 24, 24), NSColor.quaternaryLabelColor())
            circle.contentView().addSubview_(_centered(str(number), NSMakeRect(0, 0, 24, 24), _small(), bold=True))
            view.addSubview_(circle)
            heading = _label(step, bold=True)
            heading.setFrame_(NSMakeRect(PAD + 36, y + 3, left - 36, 18))
            view.addSubview_(heading)
            body, height = _wrapping(text, left - 36, _small(), secondary=True)
            body.setFrame_(NSMakeRect(PAD + 36, y + 24, left - 36, height))
            view.addSubview_(body)
            y += 24 + height + 18
        hint, height = _wrapping(reopen_hint(reopen_where), left - 14, _small(), secondary=True)
        bar = _pill(NSMakeRect(PAD, y, 2, height), NSColor.controlAccentColor())
        bar.setCornerRadius_(1)
        view.addSubview_(bar)
        hint.setFrame_(NSMakeRect(PAD + 14, y, left - 14, height))
        view.addSubview_(hint)
        left_bottom = y + height

        # Right: the form, then "Giriş yap".
        x, width = PAD + left + 24, INNER - left - 24
        inner = width - 40
        card = _card(NSMakeRect(x, top, width, 100))
        content = card.contentView()
        y = 20
        heading = _label(T_START_FORM, 15, bold=True)
        heading.setFrame_(NSMakeRect(20, y, inner, 20))
        content.addSubview_(heading)
        y += 34
        label = _label(T_URL_LABEL)
        label.setFrame_(NSMakeRect(20, y, inner, 17))
        content.addSubview_(label)
        y += 22
        self.start_url = _school_box(T_URL_PLACEHOLDER)
        self.start_url.setDelegate_(self.target)
        self.start_url.setFrame_(NSMakeRect(20, y, inner, FIELD_HEIGHT))
        content.addSubview_(self.start_url)
        y += FIELD_HEIGHT + 16
        label = _label(T_DEST_LABEL)
        label.setFrame_(NSMakeRect(20, y, inner, 17))
        content.addSubview_(label)
        y += 22
        choose = NSButton.buttonWithTitle_target_action_(T_CHOOSE_FOLDER, self.target, "chooseFolder:")
        choose_width = max(choose.fittingSize().width, 70)
        choose.setFrame_(NSMakeRect(20 + inner - choose_width, y - 4, choose_width, BUTTON_HEIGHT))
        content.addSubview_(choose)
        self.start_dest = NSTextField.textFieldWithString_("")
        self.start_dest.setDelegate_(self.target)
        if licensing.is_mas():
            self.start_dest.setEditable_(False)
            self.start_dest.setSelectable_(True)
            self.start_dest.setPlaceholderString_(T_CHOOSE_FOLDER_PLACEHOLDER)
        self.start_dest.setFrame_(NSMakeRect(20, y, inner - choose_width - 8, FIELD_HEIGHT))
        content.addSubview_(self.start_dest)
        y += FIELD_HEIGHT + 6
        note, height = _wrapping(T_DEST_ROOT_NOTE, inner, _small(), secondary=True)
        note.setFrame_(NSMakeRect(20, y, inner, height))
        content.addSubview_(note)
        y += height + 14
        self.start_autostart = NSButton.checkboxWithTitle_target_action_(T_AUTOSTART, self.target, "changed:")
        self.start_autostart.setFrame_(NSMakeRect(20, y, inner, 18))
        content.addSubview_(self.start_autostart)
        y += 18 + 18
        self.start_button = NSButton.buttonWithTitle_target_action_("", self.target, "start:")
        self.start_button.setFrame_(NSMakeRect(18, y, inner + 4, BUTTON_HEIGHT))
        _primary(self.start_button)
        content.addSubview_(self.start_button)
        y += BUTTON_HEIGHT + 8
        self.demo_button = NSButton.buttonWithTitle_target_action_(T_TRY_DEMO, self.target, "tryDemo:")
        self.demo_button.setFrame_(NSMakeRect(18, y, inner + 4, BUTTON_HEIGHT))
        content.addSubview_(self.demo_button)
        if licensing.is_mas():
            y += BUTTON_HEIGHT + 8
        else:
            self.demo_button.setHidden_(True)
        self.start_message, _ = _wrapping("", inner, _small(), secondary=True)
        self.start_message.setFrame_(NSMakeRect(20, y, inner, 32))
        content.addSubview_(self.start_message)
        y += 32 + 12
        card.setFrame_(NSMakeRect(x, top, width, y))
        content.setFrame_(NSMakeRect(0, 0, width, y))
        view.addSubview_(card)
        view.setFrame_(NSMakeRect(0, 0, PAGE, max(left_bottom, top + y) + PAD))

    def _build_update_banner(self, page):
        box = _card(NSMakeRect(PAD, HEADER, INNER, UPDATE_BANNER_HEIGHT))
        box.setFillColor_(NSColor.controlAccentColor().colorWithAlphaComponent_(0.08))
        box.setBorderColor_(NSColor.controlAccentColor().colorWithAlphaComponent_(0.4))
        content = box.contentView()
        title = _label("", 15, bold=True)
        title.setFrame_(NSMakeRect(20, 18, INNER - 176, 22))
        content.addSubview_(title)
        intro = _label(T_UPDATE_INTRO, _small(), secondary=True)
        intro.setFrame_(NSMakeRect(20, 48, INNER - 176, 18))
        content.addSubview_(intro)
        button = NSButton.buttonWithTitle_target_action_("", self.target, "update:")
        button.setFrame_(NSMakeRect(INNER - 140, (UPDATE_BANNER_HEIGHT - BUTTON_HEIGHT) / 2,
                                    120, BUTTON_HEIGHT))
        _primary(button)
        content.addSubview_(button)
        page.addSubview_(box)
        return box, title, button

    def _build_overview(self, page) -> None:
        # The page scrolls only in a window too short for it; see ``home_recent_rows``.
        self.overview_scroll, view = _scroll(NSMakeRect(0, 0, PAGE, HEIGHT), HEIGHT)
        page.addSubview_(self.overview_scroll)
        page = view
        self.overview_title = self._header(page, "")
        # The line under Home's greeting: the next due dates (hidden without any).
        self.overview_subtitle = _label("", 13, secondary=True)
        self.overview_subtitle.setFrame_(NSMakeRect(PAD, 58, INNER - 330, 17))
        page.addSubview_(self.overview_subtitle)
        self.overview_update_banner = self._build_update_banner(page)

        # Left: Drive's status card: the state in words, the last files and "View all".
        self.status_card = _card(NSMakeRect(PAD, HEADER, LEFT_W, 300))
        content = self.status_card.contentView()
        self.state_icon, self.state_title, self.state_detail, self.scene_view = self._state_header(content, LEFT_W)
        # A note or the last error, the one thing the title and its line have no room for.
        self.account_message = _label("", _small())
        content.addSubview_(self.account_message)
        self.sync_button = _pill_view("", self.target, "sync:", 0, 20, neutral=True)
        content.addSubview_(self.sync_button)
        self.home_action = _pill_view("", self.target, "homeAction:", 0, 20, neutral=True)
        content.addSubview_(self.home_action)
        # The last files: a click opens one in its own application, "⋮" offers to show it in its folder.
        self.recent_scroll, _ = _scroll(NSMakeRect(0, 96, LEFT_W, ROW_HEIGHT), 1)
        self.recent_scroll.setHasVerticalScroller_(False)
        content.addSubview_(self.recent_scroll)
        self.recent_all_box, self.recent_all = self._pill_button(content, T_VIEW_ALL, "showActivity:", 20, 200)
        self.recent_count = _label("", _small(), secondary=True)
        self.recent_count.setAlignment_(NSTextAlignmentRight)
        content.addSubview_(self.recent_count)
        page.addSubview_(self.status_card)
        self._build_notebooklm_card(page)
        self._build_ai_card(page)

        # Right: what needs attention, then the next due dates.
        x = PAD + LEFT_W + GAP
        self.notify_card = _card(NSMakeRect(x, HEADER, RIGHT_W, 150))
        self.notify_body = _FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, RIGHT_W, 150))
        self.notify_card.contentView().addSubview_(self.notify_body)
        page.addSubview_(self.notify_card)
        self.calendar_card = _card(NSMakeRect(x, HEADER + 166, RIGHT_W, 150))
        self.calendar_body = _FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, RIGHT_W, 150))
        self.calendar_card.contentView().addSubview_(self.calendar_body)
        page.addSubview_(self.calendar_card)
        self._build_update_required(page)
        self._home_heights = (150, 150)
        self._home_rows = 0
        self._status_fixed = 0

    def _build_update_required(self, page) -> None:
        """Full-area centered 'Update required' state on Home with a single primary Update button."""
        self.update_required_card = _card(NSMakeRect(PAD, HEADER, INNER, 360))
        self.update_required_card.setHidden_(True)
        content = self.update_required_card.contentView()
        self.update_required_badge = _pill(
            NSMakeRect(0, 0, 56, 56), NSColor.controlAccentColor().colorWithAlphaComponent_(0.14)
        )
        icon = NSImageView.alloc().initWithFrame_(NSMakeRect(14, 14, 28, 28))
        icon.setImage_(_symbol_image("arrow.down.circle", 24))
        icon.setContentTintColor_(NSColor.controlAccentColor())
        self.update_required_badge.contentView().addSubview_(icon)
        content.addSubview_(self.update_required_badge)
        self.update_required_title, _ = _wrapping("", 440, 22, bold=True)
        self.update_required_title.setAlignment_(NSTextAlignmentCenter)
        content.addSubview_(self.update_required_title)
        self.update_required_detail, _ = _wrapping("", 440, 13, secondary=True)
        self.update_required_detail.setAlignment_(NSTextAlignmentCenter)
        content.addSubview_(self.update_required_detail)
        self.update_required_notice, _ = _wrapping("", 440, _small())
        self.update_required_notice.setAlignment_(NSTextAlignmentCenter)
        self.update_required_notice.setTextColor_(NSColor.systemOrangeColor())
        content.addSubview_(self.update_required_notice)
        self.update_required_button = _pill_view("", self.target, "requiredUpdate:", 0, 0, filled=True)
        content.addSubview_(self.update_required_button)
        page.addSubview_(self.update_required_card)

    def _layout_update_required(self, req) -> None:
        text_w = min(440.0, float(INNER - 64))
        self.update_required_title.setStringValue_(req.title)
        self.update_required_title.setPreferredMaxLayoutWidth_(text_w)
        title_h = max(self.update_required_title.fittingSize().height, 28)
        self.update_required_detail.setStringValue_(req.detail)
        self.update_required_detail.setPreferredMaxLayoutWidth_(text_w)
        detail_h = max(self.update_required_detail.fittingSize().height, 18)
        has_notice = bool(req.notice)
        self.update_required_notice.setHidden_(not has_notice)
        notice_h = 0.0
        if has_notice:
            self.update_required_notice.setStringValue_(req.notice)
            self.update_required_notice.setPreferredMaxLayoutWidth_(text_w)
            notice_h = max(self.update_required_notice.fittingSize().height, 16)
        self.update_required_button.setTitle_(req.button_title)
        self.update_required_button.setEnabled_(req.enabled)
        btn_w = max(_pill_width(self.update_required_button), 140.0)
        stack_h = 56 + 16 + title_h + 8 + detail_h + (8 + notice_h if has_notice else 0) + 20 + PILL_H
        avail_h = max(self.pages[OVERVIEW].frame().size.height - HEADER - PAD, stack_h + 64)
        self.update_required_card.setFrame_(NSMakeRect(PAD, HEADER, INNER, avail_h))
        self.update_required_card.contentView().setFrame_(NSMakeRect(0, 0, INNER, avail_h))
        y = max(32.0, (avail_h - stack_h) / 2)
        self.update_required_badge.setFrameOrigin_(((INNER - 56) / 2, y))
        y += 56 + 16
        self.update_required_title.setFrame_(NSMakeRect((INNER - text_w) / 2, y, text_w, title_h))
        y += title_h + 8
        self.update_required_detail.setFrame_(NSMakeRect((INNER - text_w) / 2, y, text_w, detail_h))
        y += detail_h
        if has_notice:
            y += 8
            self.update_required_notice.setFrame_(NSMakeRect((INNER - text_w) / 2, y, text_w, notice_h))
            y += notice_h
        y += 20
        self.update_required_button.setFrame_(NSMakeRect((INNER - btn_w) / 2, y, btn_w, PILL_H))
        self.overview_scroll.documentView().setFrameSize_((PAGE, HEADER + avail_h + PAD))

    def _build_notebooklm_card(self, page) -> None:
        """Under the status card, in its style: a symbol, the state and a line, a pill at the top right."""
        self.notebooklm_card = _card(NSMakeRect(PAD, HEADER, LEFT_W, NOTEBOOKLM_BASE))
        content = self.notebooklm_card.contentView()
        self.notebooklm_icon = NSImageView.alloc().initWithFrame_(NSMakeRect(22, 14, ICON_SIZE, ICON_SIZE))
        self.notebooklm_logo = NSImage.alloc().initWithContentsOfFile_(str(ai_launcher.NOTEBOOK_LOGO))
        content.addSubview_(self.notebooklm_icon)
        self.notebooklm_title = _label(T_NOTEBOOKLM, 17)
        self.notebooklm_title.setFont_(NSFont.systemFontOfSize_weight_(17, -0.4))  # NSFontWeightLight
        content.addSubview_(self.notebooklm_title)
        self.notebooklm_detail = _label("", 13, secondary=True)
        content.addSubview_(self.notebooklm_detail)
        self.notebooklm_secondary = _label("", _small(), secondary=True)
        content.addSubview_(self.notebooklm_secondary)
        self.notebooklm_warning_counts = _label("", _small())
        self.notebooklm_warning_counts.setTextColor_(NSColor.systemOrangeColor())
        content.addSubview_(self.notebooklm_warning_counts)
        self.notebooklm_notice = _label("", _small())
        self.notebooklm_notice.setTextColor_(NSColor.systemOrangeColor())
        content.addSubview_(self.notebooklm_notice)
        self.notebooklm_scene = SyncSceneView.alloc().initWithFrame_(NSMakeRect(14, 12, *SCENE_SMALL))
        content.addSubview_(self.notebooklm_scene)
        self.notebooklm_bar = NSProgressIndicator.alloc().initWithFrame_(NSMakeRect(0, 0, 100, 12))
        self.notebooklm_bar.setStyle_(NSProgressIndicatorStyleBar)
        self.notebooklm_bar.setControlSize_(NSControlSizeSmall)
        self.notebooklm_bar.setMaxValue_(1.0)
        content.addSubview_(self.notebooklm_bar)
        self.notebooklm_button = _pill_view("", self.target, "notebooklm:", 0, 0)
        content.addSubview_(self.notebooklm_button)
        self.notebooklm_open = _pill_view(T_NOTEBOOKLM_OPEN, self.target, "notebooklmOpen:", 0, 0)
        content.addSubview_(self.notebooklm_open)
        self._notebooklm_shown = None  # the state on screen, to fade only between states
        self._notebooklm_height = NOTEBOOKLM_BASE
        page.addSubview_(self.notebooklm_card)

    def _show_notebooklm_bar(self, card) -> None:
        """A bar that fills while files go up, and a moving one while there is no telling how far."""
        bar = self.notebooklm_bar
        bar.setHidden_(not card.running)
        indeterminate = card.running and card.progress is None
        if indeterminate and not bar.isIndeterminate():
            bar.setIndeterminate_(True)
        elif not indeterminate and bar.isIndeterminate():
            bar.stopAnimation_(None)
            bar.setIndeterminate_(False)
        if indeterminate and not reduce_motion():
            bar.startAnimation_(None)
        elif not indeterminate:
            bar.setDoubleValue_(card.progress or 0.0)

    def _layout_notebooklm_card(self) -> float:
        """Fills the card and returns its height; ``_place_notebooklm_card`` puts it on the page."""
        card = self.status.notebooklm
        if card.warning:  # something needs the student: the warning sign takes the logo's place
            self.notebooklm_icon.setImage_(_symbol_image("exclamationmark.triangle", 20))
            self.notebooklm_icon.setContentTintColor_(NSColor.systemOrangeColor())
        else:
            self.notebooklm_icon.setImage_(self.notebooklm_logo)
            self.notebooklm_icon.setContentTintColor_(None)
        self.notebooklm_icon.setHidden_(card.running)
        self.notebooklm_scene.setHidden_(not card.running)
        x = 14 + SCENE_SMALL[0] + 10 if card.running else NOTEBOOKLM_TEXT_X
        text = LEFT_W - x - 20
        self.notebooklm_title.setFrame_(NSMakeRect(x, 16, text, 24))
        y = 46
        for label, value in ((self.notebooklm_detail, card.detail), (self.notebooklm_secondary, card.secondary),
                             (self.notebooklm_warning_counts, card.warning_counts),
                             (self.notebooklm_notice, card.notice)):
            label.setStringValue_(value)
            label.setToolTip_(value or None)
            label.setHidden_(not value)
            if not value:
                continue
            if label is self.notebooklm_detail and card.warning:
                # What broke and what to do: in full, on up to three lines, never cut off.
                label.setLineBreakMode_(NSLineBreakByWordWrapping)
                label.setUsesSingleLineMode_(False)
                label.setMaximumNumberOfLines_(NOTEBOOKLM_WARNING_LINES)
                label.setPreferredMaxLayoutWidth_(text)
                height = ceil(label.cell().cellSizeForBounds_(NSMakeRect(0, 0, text, 1000)).height)
                label.setFrame_(NSMakeRect(x, y, text, height))
                y += height + NOTEBOOKLM_LINE - 17
                continue
            if label is self.notebooklm_detail:
                label.setLineBreakMode_(NSLineBreakByTruncatingTail)
                label.setUsesSingleLineMode_(True)
                label.setMaximumNumberOfLines_(1)
            label.setFrame_(NSMakeRect(x, y, text, 17))
            y += NOTEBOOKLM_LINE
        self._show_notebooklm_bar(card)
        if card.running:
            self.notebooklm_bar.setFrame_(NSMakeRect(x, y + 2, text, 12))
            y += NOTEBOOKLM_LINE
        y += 4
        # The pills share a row under the text; they leave its column only if they would not fit.
        button, opener = self.notebooklm_button, self.notebooklm_open
        button.setHidden_(not card.action)
        button.setTitle_(card.action_title)
        button.setEnabled_(card.enabled)
        opener.setHidden_(not card.open_action)
        width = _pill_width(button)
        needed = width + (8 + _pill_width(opener) if card.open_action else 0)
        left = max(min(NOTEBOOKLM_TEXT_X, LEFT_W - 20 - needed), 20)
        button.setFrame_(NSMakeRect(left, y, width, PILL_H))
        opener.setFrame_(NSMakeRect(left + width + 8, y, _pill_width(opener), PILL_H))
        _tone(self.notebooklm_card, card.warning)
        self._notebooklm_height = y + PILL_H + 16
        return self._notebooklm_height

    def _place_notebooklm_card(self, top: float) -> None:
        """Slides to its place and fades in when the state changed; else it just follows the page."""
        card, box = self.status.notebooklm, self.notebooklm_card
        frame = NSMakeRect(PAD, top, LEFT_W, self._notebooklm_height)
        content = box.contentView()
        content.setFrame_(NSMakeRect(0, 0, LEFT_W, frame.size.height))
        changed = self._notebooklm_shown not in (None, card.kind)
        self._notebooklm_shown = card.kind
        # Right to left the frame is mirrored once laid out, which a slide in progress would undo.
        if not changed or reduce_motion() or not self.state.open or RIGHT_TO_LEFT:
            box.setFrame_(frame)
            return
        content.setAlphaValue_(0.2)
        NSAnimationContext.beginGrouping()
        NSAnimationContext.currentContext().setDuration_(NOTEBOOKLM_FADE)
        box.animator().setFrame_(frame)
        content.animator().setAlphaValue_(1.0)
        NSAnimationContext.endGrouping()

    def _build_ai_card(self, page) -> None:
        """Under the NotebookLM card: a button per installed AI tool, which opens the current term folder
        with it."""
        self.ai_card = _card(NSMakeRect(PAD, HEADER, LEFT_W, NOTEBOOKLM_BASE))
        content = self.ai_card.contentView()
        self.ai_icon = NSImageView.alloc().initWithFrame_(NSMakeRect(22, 18, ICON_SIZE, ICON_SIZE))
        content.addSubview_(self.ai_icon)
        self.ai_title = _label(T_AI_TITLE, 17)
        self.ai_title.setFont_(NSFont.systemFontOfSize_weight_(17, -0.4))  # NSFontWeightLight
        content.addSubview_(self.ai_title)
        self.ai_detail, _ = _wrapping("", LEFT_W - NOTEBOOKLM_TEXT_X - 20, 13, secondary=True)
        content.addSubview_(self.ai_detail)
        self.ai_tools = {key: _logo_button(key, self.target, tag) for tag, key in enumerate(AI_CLIS)}
        for button in self.ai_tools.values():
            content.addSubview_(button)
        self.ai_button = _pill_view("", self.target, "aiAction:", 0, 0)
        content.addSubview_(self.ai_button)
        self.ai_secondary = _pill_view("", self.target, "aiSecondary:", 0, 0)
        content.addSubview_(self.ai_secondary)
        self._ai_height = NOTEBOOKLM_BASE
        page.addSubview_(self.ai_card)

    def _layout_ai_card(self) -> float:
        """Fills the card and returns its height; ``_place_ai_card`` puts it on the page."""
        card = self.status.ai
        symbol, tint = AI_SYMBOLS.get(card.kind, AI_SYMBOLS[AI_OFF])
        self.ai_icon.setImage_(_symbol_image(symbol, 20))
        self.ai_icon.setContentTintColor_(getattr(NSColor, tint)())
        x = NOTEBOOKLM_TEXT_X
        text = LEFT_W - x - 20
        self.ai_title.setStringValue_(card.title)
        self.ai_title.setFrame_(NSMakeRect(x, 16, text, 24))
        detail_color = NSColor.systemOrangeColor() if card.warning else NSColor.secondaryLabelColor()
        if card.kind == AI_COPIED:
            detail_color = NSColor.labelColor()
        self.ai_detail.setTextColor_(detail_color)
        y = 46
        self.ai_detail.setStringValue_(card.detail)
        self.ai_detail.setToolTip_(card.detail or None)
        self.ai_detail.setHidden_(not card.detail)
        if card.detail:
            self.ai_detail.setPreferredMaxLayoutWidth_(text)
            height = max(self.ai_detail.fittingSize().height, 17)
            self.ai_detail.setFrame_(NSMakeRect(x, y, text, height))
            y += height + 4
        y = self._layout_ai_tools(card, x, y)
        button, secondary = self.ai_button, self.ai_secondary
        button.setHidden_(not card.action)
        button.setTitle_(card.action_title)
        button.setEnabled_(card.enabled)
        secondary.setHidden_(not card.secondary_action)
        secondary.setTitle_(card.secondary_title)
        secondary.setEnabled_(card.secondary_enabled)
        if card.action or card.secondary_action:
            y += 6
            # The pills share a row under the text; they leave its column only if they would not fit.
            width = _pill_width(button) if card.action else 0
            other = _pill_width(secondary) if card.secondary_action else 0
            needed = width + other + (8 if width and other else 0)
            left = max(min(x, LEFT_W - 20 - needed), 20)
            button.setFrame_(NSMakeRect(left, y, width, PILL_H))
            secondary.setFrame_(NSMakeRect(left + (width + 8 if width else 0), y, other, PILL_H))
            y += PILL_H
        _tone(self.ai_card, card.warning)
        self._ai_height = y + 16
        return self._ai_height

    def _layout_ai_tools(self, card, x: float, y: float) -> float:
        """The row of tool buttons from ``y``; returns where it ends."""
        shown = {tool.key: tool for tool in card.tools}
        top, left = y + 4, x
        for key, button in self.ai_tools.items():
            tool = shown.get(key)
            button.setHidden_(tool is None)
            if tool is None:
                continue
            button.current = tool.current
            button.setToolTip_(tool.label)
            button.setAccessibilityLabel_(tool.label)
            button.setEnabled_(card.tools_enabled)
            button.setNeedsDisplay_(True)
            button.setFrame_(NSMakeRect(left, top, AI_TOOL_SIZE, AI_TOOL_SIZE))
            left += AI_TOOL_SIZE + 8
        return top + AI_TOOL_SIZE + 2 if shown else y

    def _place_ai_card(self, top: float) -> None:
        frame = NSMakeRect(PAD, top, LEFT_W, self._ai_height)
        self.ai_card.setFrame_(frame)
        self.ai_card.contentView().setFrame_(NSMakeRect(0, 0, LEFT_W, frame.size.height))

    def _state_header(self, content, width: float):
        """Drive's "Up to date" header: a small symbol (the illustration while a sync runs), the
        state in large type and when the last sync ran under it."""
        icon = NSImageView.alloc().initWithFrame_(NSMakeRect(22, 26, ICON_SIZE, ICON_SIZE))
        content.addSubview_(icon)
        scene = SyncSceneView.alloc().initWithFrame_(NSMakeRect(14, 18, *SCENE_SMALL))
        content.addSubview_(scene)
        title = _label("", 26)
        title.setFont_(NSFont.systemFontOfSize_weight_(26, -0.4))  # NSFontWeightLight
        content.addSubview_(title)
        detail = _label("", 13, secondary=True)
        content.addSubview_(detail)
        return icon, title, detail, scene

    def _place_state_header(self, icon, title, detail, scene, width: float, right: float = 0) -> None:
        status = self.status
        syncing = bool(status.scene)
        scene.setHidden_(not syncing)
        icon.setHidden_(syncing)
        x = 14 + SCENE_SMALL[0] + 10 if syncing else 22 + ICON_SIZE + 14
        # Only the title shares its row with the card's button; the line under it runs below the button.
        title.setFrame_(NSMakeRect(x, 20, width - x - 20 - right, 36))
        detail.setFrame_(NSMakeRect(x, 58, width - x - 20, 17))
        home = status.home
        symbol, tint = STATE_SYMBOLS.get(home.kind, STATE_SYMBOLS[STATE_SYNCED])
        icon.setImage_(_symbol_image(symbol, 22))
        icon.setContentTintColor_(getattr(NSColor, tint)())
        title.setStringValue_(home.title)
        detail.setStringValue_(home.detail)
        detail.setToolTip_(home.detail)

    def _pill_button(self, content, title: str, action: str, x: float, y: float, neutral: bool = False):
        """Drive's rounded button ("View all"); returns the button twice (box and button)."""
        button = _pill_view(title, self.target, action, x, y, neutral)
        content.addSubview_(button)
        return button, button

    def show_file_menu(self, sender, path: str) -> None:
        """The "⋮" of a file row: open it, or show it in its folder."""
        menu = NSMenu.alloc().initWithTitle_("")
        for title, action in ((T_OPEN_FILE, "menuOpen:"), (T_SHOW_IN_FOLDER, "menuReveal:")):
            item = menu.addItemWithTitle_action_keyEquivalent_(title, action, "")
            item.setTarget_(self.target)
            item.setRepresentedObject_(path)
        menu.popUpMenuPositioningItem_atLocation_inView_(None, (0, sender.frame().size.height), sender)

    def _card_heading(self, body, title: str, action: str | None = None, link: str = T_VIEW_ALL) -> None:
        heading = _label(title, 13, bold=True)
        heading.setFrame_(NSMakeRect(18, 16, RIGHT_W - 36, 18))
        body.addSubview_(heading)

    def _card_footer(self, body, y: float, title: str, action: str) -> float:
        self._pill_button(body, title, action, 16, y + 4)
        return y + 4 + PILL_H + 18

    def _draw_home_notifications(self) -> float:
        """Home's Announcements card: the newest announcements."""
        rows = tuple(self.on_announcements()[:HOME_ANNOUNCEMENT_ROWS])
        colors = tuple(course_color_index(self.status.course_colors, row.course_code) for row in rows)
        key = ("announcements", rows, colors)
        if key == getattr(self, "_drawn_home_notifications", None):
            return self._home_heights[0]
        self._drawn_home_notifications = key
        self.home_announcements = rows
        body = self.notify_body
        for view in list(body.subviews()):
            view.removeFromSuperview()
        self._card_heading(body, T_HOME_ANNOUNCEMENTS)
        y = 46
        if not rows:
            empty, height = _wrapping(announcements.T_EMPTY, RIGHT_W - 36, _small(), secondary=True)
            empty.setFrame_(NSMakeRect(18, y, RIGHT_W - 36, height))
            body.addSubview_(empty)
            return max(y + height + 18, 120)
        for index, (row, color) in enumerate(zip(rows, colors)):
            title = _label(row.title, 12, bold=True)
            title.setFrame_(NSMakeRect(18, y, RIGHT_W - 36, 17))
            title.setToolTip_(row.title)
            body.addSubview_(title)
            _course_detail(body, 18, y + 18, RIGHT_W - 36, row.detail, row.course_code, row.date, color,
                           course_name_without_code(row.course, row.course_code))
            button = NSButton.buttonWithTitle_target_action_("", self.target, "openHomeAnnouncement:")
            button.setBordered_(False)
            button.setTransparent_(True)
            button.setTag_(index)
            button.setToolTip_(row.detail)
            button.setAccessibilityLabel_(f"{row.title} · {row.detail}")
            button.setFrame_(NSMakeRect(0, y - 4, RIGHT_W, HOME_ROW - 8))
            body.addSubview_(button)
            y += HOME_ROW - 8
        return max(self._card_footer(body, y + 2, T_VIEW_ALL, "showAnnouncements:"), 120)

    def _draw_home_calendar(self) -> float:
        """Home's small calendar: the next due dates, a click opens the note or Blackboard."""
        page = self.on_deadlines()
        from datetime import datetime

        today = datetime.now().astimezone().date()
        rows = deadlines.upcoming_rows(page, HOME_DEADLINE_ROWS)
        colors = tuple(course_color_index(self.status.course_colors, row.course_code) for row in rows)
        key = ("calendar", rows, today, colors)
        if key == getattr(self, "_drawn_home_calendar", None):
            return self._home_heights[1]
        self._drawn_home_calendar = key
        body = self.calendar_body
        for view in list(body.subviews()):
            view.removeFromSuperview()
        self.home_deadline_targets = []
        self._card_heading(body, T_HOME_CALENDAR)
        y = 46
        if not rows:
            empty, height = _wrapping(page.message or T_NO_DEADLINES, RIGHT_W - 36, _small(), secondary=True)
            empty.setFrame_(NSMakeRect(18, y, RIGHT_W - 36, height))
            body.addSubview_(empty)
            y += height + 14
        for row, color in zip(rows, colors):
            title = _label(row.title, 12, bold=True)
            title.setFrame_(NSMakeRect(18, y, RIGHT_W - 36, 17))
            title.setToolTip_(row.title)
            body.addSubview_(title)
            when = deadlines.when_text(row, today)
            detail = f"{when} · {row.course}"
            _course_detail(body, 18, y + 18, RIGHT_W - 36, detail, row.course_code, when, color,
                           course_name_without_code(row.course, row.course_code))
            button = NSButton.buttonWithTitle_target_action_("", self.target, "openHomeDeadline:")
            button.setBordered_(False)
            button.setTransparent_(True)
            button.setTag_(len(self.home_deadline_targets))
            button.setToolTip_(detail)
            button.setAccessibilityLabel_(f"{row.title} · {detail}")
            self.home_deadline_targets.append(row.target)
            button.setFrame_(NSMakeRect(0, y - 4, RIGHT_W, HOME_ROW - 8))
            body.addSubview_(button)
            y += HOME_ROW - 8
        y = self._card_footer(body, y + 4, T_OPEN_CALENDAR, "showCalendar:")
        return max(y, 120)

    def _layout_overview(self) -> None:
        """Left: Drive's status card with the last files; right: announcements and the next due dates."""
        status = self.status
        req = status.update_required
        normal_cards = (self.status_card, self.notebooklm_card, self.ai_card, self.notify_card, self.calendar_card)
        self.update_required_card.setHidden_(req is None)
        for card in normal_cards:
            card.setHidden_(req is not None)
        if req is not None:
            self.overview_update_banner[0].setHidden_(True)
            self._layout_update_required(req)
            return
        top = HEADER + (HOME_SUBTITLE_SHIFT if status.home_subtitle else 0)
        if status.update_banner is not None:
            self.overview_update_banner[0].setFrame_(NSMakeRect(PAD, top, INNER, UPDATE_BANNER_HEIGHT))
            top += UPDATE_BANNER_HEIGHT + GAP
        # The NotebookLM card is laid out first: the files give way to it in a short window.
        notebooklm_space = self._layout_notebooklm_card() + GAP
        ai_height = self._layout_ai_card()
        height = self._layout_status_card(self.pages[OVERVIEW].frame().size.height - top - notebooklm_space - PAD)
        self.status_card.setFrame_(NSMakeRect(PAD, top, LEFT_W, height))
        self.status_card.contentView().setFrame_(NSMakeRect(0, 0, LEFT_W, height))
        self._place_notebooklm_card(top + height + GAP)
        self._place_ai_card(top + height + GAP + notebooklm_space)
        left_bottom = top + height + GAP + notebooklm_space + ai_height
        notify_height = self._draw_home_notifications()
        calendar_height = self._draw_home_calendar()
        self._home_heights = (notify_height, calendar_height)
        x = PAD + LEFT_W + GAP
        for card, body, y, card_height in ((self.notify_card, self.notify_body, top, notify_height),
                                           (self.calendar_card, self.calendar_body, top + notify_height + GAP,
                                            calendar_height)):
            card.setFrame_(NSMakeRect(x, y, RIGHT_W, card_height))
            card.contentView().setFrame_(NSMakeRect(0, 0, RIGHT_W, card_height))
            body.setFrame_(NSMakeRect(0, 0, RIGHT_W, card_height))
        right_bottom = top + notify_height + GAP + calendar_height
        self.overview_scroll.documentView().setFrameSize_((PAGE, max(left_bottom, right_bottom) + PAD))

    @_mirrored
    def reflow_overview(self) -> None:
        """The window's height changed: Home follows when that changes how many files fit."""
        if self.state.section == OVERVIEW and (
            self.status.update_required is not None or self._home_rows != self._fitting_rows()
        ):
            self._layout_overview()

    def _fitting_rows(self) -> int:
        available = self.pages[OVERVIEW].frame().size.height - self.status_card.frame().origin.y
        notebooklm_space = self._notebooklm_height + GAP
        return home_recent_rows(available - notebooklm_space - PAD, self._status_fixed, ROW_HEIGHT,
                                len(self.status.recent))

    def _layout_status_card(self, available: float) -> float:
        """The header, a note if any, as many of the last files as fit in ``available`` points and
        "View all"; returns the card's height. The files still in the list scroll."""
        status = self.status
        home = status.home
        # At most one button at the top right of the card: what the state asks for, else "Sync now".
        # Paused has none: the top bar's play button resumes, as in Drive.
        self.home_action.setHidden_(not home.action)
        self.sync_button.setHidden_(not home.shows_sync)
        button = self.home_action if home.action else self.sync_button if home.shows_sync else None
        if home.action:
            self.home_action.setTitle_(home.action_title)
        width = 0
        if button is not None:
            width = _pill_width(button)
            button.setFrame_(NSMakeRect(LEFT_W - 20 - width, 20, width, PILL_H))
        self._place_state_header(self.state_icon, self.state_title, self.state_detail, self.scene_view,
                                 LEFT_W, right=width + 8)
        y = 92
        has_message = bool(status.account.message)
        self.account_message.setHidden_(not has_message)
        if has_message:
            self.account_message.setFrame_(NSMakeRect(22, y - 6, LEFT_W - 44, 16))
            y += 18
        self._status_fixed = y + 14 + PILL_H + 20
        shown = self._home_rows = home_recent_rows(available, self._status_fixed, ROW_HEIGHT, len(status.recent))
        rows_height = shown * ROW_HEIGHT if shown else 40
        self.recent_scroll.setFrame_(NSMakeRect(0, y, LEFT_W, rows_height))
        y += rows_height + 14
        self.recent_all_box.setFrameOrigin_((20, y))
        self.recent_count.setFrame_(NSMakeRect(LEFT_W - 140, y + 10, 120, 16))
        return y + PILL_H + 20

    def _animate(self) -> None:
        """Run an illustration while it is in view and the window is open; stop it otherwise."""
        for view, section in ((self.scene_view, OVERVIEW), (self.activity_scene, ACTIVITY)):
            shown = section != OVERVIEW or self.status.update_required is None
            if self.status.scene and self.state.open and self.state.section == section and shown:
                view.start()
            else:
                view.stop()
        if (self.status.notebooklm.running and self.state.open and self.state.section == OVERVIEW
                and self.status.update_required is None):
            self.notebooklm_scene.start()
        else:
            self.notebooklm_scene.stop()

    def _build_activity(self, page) -> None:
        self._header(page, T_NAV_ACTIVITY)
        self.activity_card = _card(NSMakeRect(PAD, HEADER, INNER, HEIGHT - HEADER - PAD))
        self.activity_card.setAutoresizingMask_(NSViewHeightSizable)
        content = self.activity_card.contentView()
        content.setAutoresizingMask_(NSViewHeightSizable)
        (self.activity_icon, self.activity_title, self.activity_detail,
         self.activity_scene) = self._state_header(content, INNER)
        # Drive's table: Name, File size, Status.
        for title, x, width, align in ((T_NAME, 22, 300, None), (T_SIZE, INNER - 200, 80, "right"),
                                       (T_STATUS, INNER - 110, 60, "center")):
            head = _label(title, _small(), bold=True, secondary=True)
            head.setFrame_(NSMakeRect(x, 100, width, 16))
            if align == "right":
                head.setAlignment_(NSTextAlignmentRight)
            elif align == "center":
                head.setAlignment_(NSTextAlignmentCenter)
            content.addSubview_(head)
        line = NSBox.alloc().initWithFrame_(NSMakeRect(20, 124, INNER - 40, 1))
        line.setBoxType_(NSBoxSeparator)
        content.addSubview_(line)
        height = self.activity_card.frame().size.height
        self.activity_scroll, _ = _scroll(NSMakeRect(0, 126, INNER, height - 126 - 4), 1)
        self.activity_scroll.setAutoresizingMask_(NSViewHeightSizable)
        content.addSubview_(self.activity_scroll)
        page.addSubview_(self.activity_card)

    @_mirrored
    def refresh_activity(self) -> None:
        self._place_state_header(self.activity_icon, self.activity_title, self.activity_detail,
                                 self.activity_scene, INNER)
        rows = self.status.activity
        if rows == self._drawn_activity:
            return
        self._drawn_activity = rows
        width = INNER
        document = _FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, width, max(len(rows) * ROW_HEIGHT, 56)))
        if not rows:
            empty = _label(T_ACTIVITY_EMPTY, secondary=True)
            empty.setFrame_(NSMakeRect(22, 18, width - 44, 17))
            document.addSubview_(empty)
        for index, row in enumerate(rows):
            y = index * ROW_HEIGHT
            if index:
                line = NSBox.alloc().initWithFrame_(NSMakeRect(20, y, width - 40, 1))
                line.setBoxType_(NSBoxSeparator)
                document.addSubview_(line)
            self._file_row(document, y, width, index, row.name, row.status, row.size, "openActivity:", "activityMenu:",
                           activity=row)
        self.activity_scroll.setDocumentView_(document)

    def _build_announcements(self, page) -> None:
        self._header(page, announcements.T_TAB)
        hint, height = _wrapping(announcements.T_HINT, INNER, _small(), secondary=True)
        hint.setFrame_(NSMakeRect(PAD, 62, INNER, height))
        page.addSubview_(hint)
        top = 62 + height + 16
        self.announcements_scroll, _ = _scroll(NSMakeRect(PAD, top, INNER, HEIGHT - top - PAD), 1)
        page.addSubview_(self.announcements_scroll)

    def _build_general(self, page) -> None:
        """Settings: one scrolling page of sections (a small title over a card of rows)."""
        self._header(page, T_NAV_GENERAL)
        self.form_scroll, view = _scroll(NSMakeRect(0, HEADER - 8, PAGE, HEIGHT - HEADER + 8), 1)
        page.addSubview_(self.form_scroll)
        self.settings_rows = {}
        mas = licensing.is_mas()
        y = 8
        for section in settings_sections(notebooklm=True, auto_relogin=True, mas=mas, account_row=False):
            y = self._build_section(view, section, y)
        if mas:
            self.dest_field.setEditable_(False)
            self.dest_field.setSelectable_(True)
            self.dest_field.setPlaceholderString_(T_CHOOSE_FOLDER_PLACEHOLDER)
        y += PAD - SECTION_GAP
        view.setFrame_(NSMakeRect(0, 0, PAGE, y))
        self.form_height = y

        # The bar under the form: only while something is not saved (or saving failed).
        self.button_bar = _FlippedView.alloc().initWithFrame_(NSMakeRect(0, HEIGHT - BAR, PAGE, BAR))
        self.button_bar.setAutoresizingMask_(NSViewMinYMargin)
        line = NSBox.alloc().initWithFrame_(NSMakeRect(0, 0, PAGE, 1))
        line.setBoxType_(NSBoxSeparator)
        self.button_bar.addSubview_(line)
        self.cancel_button = NSButton.buttonWithTitle_target_action_(T_CANCEL, self.target, "cancel:")
        self.save_button = NSButton.buttonWithTitle_target_action_(T_SAVE, self.target, "save:")
        _primary(self.save_button)
        x = PAD + INNER
        for button in (self.save_button, self.cancel_button):
            width = max(button.fittingSize().width + 16, 90)
            x -= width
            button.setFrame_(NSMakeRect(x, (BAR - BUTTON_HEIGHT) / 2, width, BUTTON_HEIGHT))
            self.button_bar.addSubview_(button)
            x -= 8
        self.error_label = _label("", secondary=True)
        self.error_label.setFrame_(NSMakeRect(PAD, (BAR - 17) / 2, x - PAD - 8, 17))
        self.button_bar.addSubview_(self.error_label)
        page.addSubview_(self.button_bar)

    def _build_section(self, view, section, y: float) -> float:
        """A section's title, its card and its note; returns where the next one starts."""
        title = _label(section.title, 12, bold=True, secondary=not section.danger)
        if section.danger:
            title.setTextColor_(NSColor.systemRedColor())
        title.setFrame_(NSMakeRect(PAD + 4, y, INNER - 8, 16))
        view.addSubview_(title)
        y += 22
        box = _card(NSMakeRect(PAD, y, INNER, 100))
        content = box.contentView()
        height = 0
        if section.key == "calendar":
            height = self._build_google_calendar(content, section)
        else:
            for index, row in enumerate(section.rows):
                if index:
                    content.addSubview_(_hairline(SETTINGS_PAD, height, INNER - 2 * SETTINGS_PAD))
                height += self._settings_row(content, row, height, INNER)
        box.setFrame_(NSMakeRect(PAD, y, INNER, height))
        content.setFrame_(NSMakeRect(0, 0, INNER, height))
        if section.danger:
            _danger_tone(box)
        view.addSubview_(box)
        y += height
        if section.footer:
            note, note_height = _wrapping(section.footer, INNER - 8, _small(), secondary=True)
            note.setFrame_(NSMakeRect(PAD + 4, y + 8, INNER - 8, note_height))
            view.addSubview_(note)
            y += 8 + note_height
        return y + SECTION_GAP

    def _build_google_calendar(self, content, section) -> float:
        """One row shared by the connected, disconnected and reconnect states.

        The status is text on the left; only the actions that apply now sit at the right.
        ``_update_google_calendar`` places both, since they change while the app runs.
        """
        title = _label("", 13)
        detail, self._calendar_line = _wrapping(" ", INNER, _small(), secondary=True)
        detail.setMaximumNumberOfLines_(2)
        detail.cell().setTruncatesLastVisibleLine_(True)  # a long error is whole in the tooltip
        content.addSubview_(title)
        content.addSubview_(detail)
        for row in section.rows:
            button = self._row_control(row)
            button.setHidden_(True)
            content.addSubview_(button)
            self.settings_rows[row.key] = _SettingsRow(title, detail, button)
        return CALENDAR_ROW

    def _update_google_calendar(self, form) -> None:
        state = calendar_presentation(form.calendar, form.calendar_busy, form.calendar_paused,
                                      form.calendar_notice)
        actions = (("google_calendar", state.show_connect, state.button, state.enabled),
                   ("google_calendar_sync", state.show_sync, state.sync_button, state.sync_enabled),
                   ("google_calendar_disconnect", state.show_disconnect, tr("Disconnect"), state.disconnect_enabled))
        x = INNER - SETTINGS_PAD
        for key, visible, text, enabled in reversed(actions):  # from the right edge
            button = self.settings_rows[key].control
            button.setHidden_(not visible)
            button.setEnabled_(enabled)
            if not visible:
                continue
            button.setTitle_(text)
            button.setAccessibilityLabel_(text)
            width = max(button.fittingSize().width + 24, 90)
            x -= width
            button.setFrame_(NSMakeRect(x, (CALENDAR_ROW - BUTTON_HEIGHT) / 2, width, BUTTON_HEIGHT))
            x -= 8
        width = x + 8 - CONTROL_GAP - SETTINGS_PAD
        row = self.settings_rows["google_calendar"]
        row.title.setStringValue_(state.title)
        row.title.setToolTip_(state.title)
        row.title.setTextColor_(NSColor.systemOrangeColor() if state.warning else NSColor.labelColor())
        row.detail.setStringValue_(state.detail)
        row.detail.setToolTip_(state.detail or None)
        row.detail.setHidden_(not state.detail)
        row.detail.setPreferredMaxLayoutWidth_(width)
        detail_height = min(row.detail.fittingSize().height, 2 * self._calendar_line) if state.detail else 0
        top = (CALENDAR_ROW - 18 - (2 + detail_height if state.detail else 0)) / 2
        row.title.setFrame_(NSMakeRect(SETTINGS_PAD, top, width, 18))
        row.detail.setFrame_(NSMakeRect(SETTINGS_PAD, top + 20, width, detail_height))

    def _settings_row(self, content, row, y: float, width: float) -> float:
        """One row at ``y`` in the card's content; returns its height.

        The controls sit at the right edge (a second control, such as "Choose…", to the right of the
        field), the title and the description fill what is left of the left.
        """
        right = width - SETTINGS_PAD
        control = self._row_control(row)
        extra = None
        if row.control != CONTROL_BUTTON and row.button:  # "Choose…" beside the path
            extra = NSButton.buttonWithTitle_target_action_(row.button, self.target, "chooseFolder:")
            extra.setFrameSize_((max(extra.fittingSize().width + 16, 80), BUTTON_HEIGHT))
        controls = [view for view in (control, extra) if view is not None]
        occupied = sum(view.frame().size.width for view in controls) + 8 * (len(controls) - 1)
        text_width = right - occupied - CONTROL_GAP - SETTINGS_PAD

        title = _label(row.title, 13)
        title.setLineBreakMode_(NSLineBreakByTruncatingTail)
        title.setAccessibilityLabel_(row.title) if row.title else None
        detail = None
        detail_height = 0
        lines = LIVE_DETAIL_LINES.get(row.key, 0)
        if row.detail or lines:
            detail, detail_height = _wrapping(row.detail or " ", text_width, _small(), secondary=True)
            detail_height = max(detail_height, lines * (_small() + 5))
        text_height = 18 + (2 + detail_height if detail is not None else 0)
        control_height = max(view.frame().size.height for view in controls)
        height = max(ROW_MIN, 2 * ROW_PAD + text_height, 2 * ROW_PAD + control_height)

        top = (height - text_height) / 2
        title.setFrame_(NSMakeRect(SETTINGS_PAD, y + top, text_width, 18))
        content.addSubview_(title)
        if detail is not None:
            detail.setFrame_(NSMakeRect(SETTINGS_PAD, y + top + 20, text_width, detail_height))
            content.addSubview_(detail)
        x = right
        for view in reversed(controls):  # the last one is the rightmost
            size = view.frame().size
            x -= size.width
            view.setFrame_(NSMakeRect(x, y + (height - size.height) / 2, size.width, size.height))
            content.addSubview_(view)
            x -= 8
        if row.title:
            control.setAccessibilityLabel_(row.title)
        if row.detail:
            control.setAccessibilityHelp_(row.detail)
        self.settings_rows[row.key] = _SettingsRow(title, detail, control)
        for attribute, view in zip(ROW_ATTRIBUTES[row.key], (control, title, detail)):
            if attribute:
                setattr(self, attribute, view)
        return height

    def _row_control(self, row):
        """The row's own control, sized but not placed."""
        if row.control == CONTROL_FIELD:
            if row.key == "base_url":
                field = _school_box(row.placeholder)
            else:
                field = NSTextField.textFieldWithString_("")
                if row.placeholder:
                    field.setPlaceholderString_(row.placeholder)
            field.setDelegate_(self.target)
            field.setFrameSize_((FIELD_WITH_BUTTON if row.button else FIELD_WIDTH, FIELD_HEIGHT))
            return field
        if row.control == CONTROL_POPUP:
            popup = NSPopUpButton.alloc().initWithFrame_pullsDown_(
                NSMakeRect(0, 0, POPUP_WIDTH[row.key], 25), False)
            titles = {"interval": [title for _, title in INTERVAL_OPTIONS],
                      "language": [name for _, name in LANGUAGE_OPTIONS]}.get(row.key)
            if titles:
                popup.addItemsWithTitles_(titles)
            popup.setTarget_(self.target)
            popup.setAction_("changed:")
            return popup
        if row.control == CONTROL_SWITCH:
            switch = NSSwitch.alloc().initWithFrame_(NSMakeRect(0, 0, 40, 22))
            switch.setTarget_(self.target)
            switch.setAction_("changed:")
            switch.setFrameSize_(switch.fittingSize())
            return switch
        button = NSButton.buttonWithTitle_target_action_(row.button, self.target, ROW_ACTIONS[row.key])
        if row.key == "update" and not row.button:
            button.setHidden_(True)
            button.setFrameSize_((0, 0))
            return button
        width = ROW_BUTTON_WIDTH.get(row.key, max(button.fittingSize().width + 24, 90))
        button.setFrameSize_((width, BUTTON_HEIGHT))
        if row.destructive:
            button.setAttributedTitle_(NSAttributedString.alloc().initWithString_attributes_(
                row.button, {NSForegroundColorAttributeName: NSColor.systemRedColor()}))
        return button

    def _apply_row_state(self, key: str, state: RowState) -> None:
        """Show what changes while the app runs: the text, the button title, enabled, the warning color."""
        row = self.settings_rows[key]
        if state.title is not None:
            row.title.setStringValue_(state.title)
            row.title.setToolTip_(state.title)
            row.control.setAccessibilityLabel_(state.title)
        row.title.setTextColor_(NSColor.systemRedColor() if state.warning else NSColor.labelColor())
        if state.detail is not None and row.detail is not None:
            row.detail.setStringValue_(state.detail)
            row.detail.setToolTip_(state.detail or None)
        if state.button is not None:
            row.control.setTitle_(state.button)
        row.control.setEnabled_(state.enabled)

    def _build_calendar(self, page) -> None:
        self._header(page, deadlines.T_TAB)
        hint, height = _wrapping(deadlines.T_HINT, INNER, secondary=True)
        hint.setFrame_(NSMakeRect(PAD, 62, INNER, height))
        page.addSubview_(hint)
        y = 62 + height + 16
        self.calendar_scroll, _ = _scroll(NSMakeRect(PAD, y, INNER, HEIGHT - y - PAD), 1)
        self.calendar_scroll.setAutoresizingMask_(NSViewHeightSizable)
        page.addSubview_(self.calendar_scroll)

    @_mirrored
    def refresh_calendar(self) -> None:
        data = self.on_deadlines()
        colors = tuple(
            tuple(course_color_index(self.status.course_colors, row.course_code) for row in day.rows)
            for day in data.days
        )
        if data == self._drawn_deadlines and colors == self._drawn_deadline_colors:
            return
        self._drawn_deadlines = data
        self._drawn_deadline_colors = colors
        self.deadline_targets = []
        document = _FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, INNER, 1))
        y = 8
        if data.message:
            message, height = _wrapping(data.message, INNER - 16, secondary=True)
            message.setFrame_(NSMakeRect(8, y, INNER - 16, height))
            document.addSubview_(message)
            y += height + 16
        if not data.days:
            empty = _label(deadlines.T_EMPTY, secondary=True)
            empty.setFrame_(NSMakeRect(8, y, INNER - 16, 20))
            document.addSubview_(empty)
            y += 32
        section = None
        for day, day_colors in zip(data.days, colors):
            if day.past != section:
                section = day.past
                heading = _label(deadlines.T_PAST if day.past else deadlines.T_UPCOMING, 15, bold=True)
                heading.setFrame_(NSMakeRect(8, y, INNER - 16, 24))
                document.addSubview_(heading)
                y += 32
                if day.past:
                    hint, height = _wrapping(deadlines.T_PAST_HINT, INNER - 16, secondary=True)
                    hint.setFrame_(NSMakeRect(8, y, INNER - 16, height))
                    document.addSubview_(hint)
                    y += height + 12
            height = 42 + len(day.rows) * ROW_HEIGHT
            card = _card(NSMakeRect(0, y, INNER, height), warning=day.past)
            document.addSubview_(card)
            content = card.contentView()
            title = _label(day.title, 13, bold=True)
            title.setFrame_(NSMakeRect(16, 12, INNER - 32, 18))
            content.addSubview_(title)
            for index, (row, color) in enumerate(zip(day.rows, day_colors)):
                top = 42 + index * ROW_HEIGHT
                time_label = _label(row.time, 13, bold=True)
                time_label.setFrame_(NSMakeRect(16, top + 10, 58, 20))
                content.addSubview_(time_label)
                name = _label(row.title, 13)
                name.setFrame_(NSMakeRect(86, top + 7, INNER - 102, 18))
                name.setToolTip_(row.title)
                content.addSubview_(name)
                _course_detail(content, 86, top + 26, INNER - 102, row.course, row.course_code, "", color,
                               course_name_without_code(row.course, row.course_code))
                button = NSButton.buttonWithTitle_target_action_("", self.target, "openDeadline:")
                button.setBordered_(False)
                button.setTransparent_(True)
                button.setTag_(len(self.deadline_targets))
                self.deadline_targets.append(row.target)
                button.setAccessibilityLabel_(f"{row.title}, {row.course}, {row.time}")
                button.setToolTip_(tr("Open the downloaded note") if not row.target.startswith("https://")
                                   else tr("Open in Blackboard"))
                button.setFrame_(NSMakeRect(0, top, INNER, ROW_HEIGHT))
                content.addSubview_(button)
            y += height + 16
        document.setFrame_(NSMakeRect(0, 0, INNER, y))
        self.calendar_scroll.setDocumentView_(document)

    def _build_courses(self, page) -> None:
        self._header(page, T_NAV_COURSES)
        hint, height = _wrapping(courses.T_HINT, INNER, secondary=True)
        hint.setFrame_(NSMakeRect(PAD, 62, INNER, height))
        page.addSubview_(hint)
        y = 62 + height + 8
        untick, height = _wrapping(courses.T_UNTICK_HINT, INNER, _small(), secondary=True)
        untick.setFrame_(NSMakeRect(PAD, y, INNER, height))
        page.addSubview_(untick)
        y += height + 16
        self.courses_card = _card(NSMakeRect(PAD, y, INNER, HEIGHT - y - PAD))
        self.courses_card.setAutoresizingMask_(NSViewHeightSizable)
        content = self.courses_card.contentView()
        content.setAutoresizingMask_(NSViewHeightSizable)
        self.courses_scroll, _ = _scroll(NSMakeRect(0, 1, INNER, HEIGHT - y - PAD - 2), 1)
        content.addSubview_(self.courses_scroll)
        page.addSubview_(self.courses_card)

    @_mirrored
    def fit_to_screen(self, screen=None) -> None:
        """Open at the size that shows everything, but never taller than ``screen`` allows.

        The student cannot resize it; what does not fit scrolls inside the page.
        """
        screen = screen or self.window.screen() or NSScreen.mainScreen()
        if screen is None:
            return
        visible = screen.visibleFrame()
        frame = self.window.frameRectForContentRect_(NSMakeRect(0, 0, WIDTH, HEIGHT))
        chrome = frame.size.height - HEIGHT
        height = window_height(HEIGHT, chrome, visible.size.height)
        self.window.setContentSize_((WIDTH, height - chrome))
        self.window.center()
        # center() leans towards the top; keep the whole window above the Dock.
        origin = self.window.frame().origin
        top = visible.origin.y + visible.size.height - height
        self.window.setFrameOrigin_((origin.x, max(visible.origin.y, min(origin.y, top))))
        self._layout_overview()
        self._layout_bar()

    # -- behaviour ------------------------------------------------------------
    @_mirrored
    def show(self, section: str | None = None) -> None:
        """Open the window (or bring it forward) on ``section``; see ``WindowState.show``."""
        self.state.show(section)
        self._show_section()
        self.refresh_courses()
        self._animate()
        if not self.window.isVisible():
            self.fit_to_screen()
        present_main_window(self.window, NSApp)
        if self.recent_seen is not None and self._recent_timer is None:
            self._recent_timer = NSTimer.timerWithTimeInterval_target_selector_userInfo_repeats_(
                0.25, self.target, "recentTick:", None, True)
            NSRunLoop.currentRunLoop().addTimer_forMode_(self._recent_timer, NSRunLoopCommonModes)

    @_mirrored
    def select(self, section: str) -> None:
        self.state.select(section)
        self._show_section()
        self._animate()
        self.on_section(section)

    @property
    def section(self) -> str:
        return self.state.section

    @_mirrored
    def _show_section(self) -> None:
        self.school_picker.hide()
        self.account_popover.close()
        section = self.state.section
        visible = OVERVIEW if (section == OVERVIEW and self.status.update_required is not None) else (
            "start" if section == OVERVIEW and self.status.first_run else section
        )
        if self.recent_seen is not None:
            if self.state.open and visible == OVERVIEW and self.status.update_required is None:
                self.recent_seen.show()
            else:
                self.recent_seen.hide()
        for name, page in self.pages.items():
            page.setHidden_(name != visible)
        self._place_topbar(visible)
        # Return signs in on Başlangıç; a hidden button must not take the key elsewhere.
        self.start_button.setKeyEquivalent_("\r" if visible == "start" else "")
        for name, (highlight, icon, title, button) in self.nav_items.items():
            selected = name == section
            highlight.setTransparent_(not selected)
            title.setFont_(NSFont.boldSystemFontOfSize_(13) if selected else NSFont.systemFontOfSize_(13))
            icon.setContentTintColor_(NSColor.controlAccentColor() if selected else NSColor.secondaryLabelColor())
            button.setAccessibilityLabel_(title.stringValue())
        if section == COURSES:
            self.refresh_courses()
        elif section == ACTIVITY:
            self.refresh_activity()
        elif section == CALENDAR:
            self.refresh_calendar()
        elif section == ANNOUNCEMENTS:
            self.refresh_announcements()

    def values(self) -> FormValues:
        if self.terminal_popup is None or not self._terminal_dirty or not self._terminal_choices:
            ai_terminal = self.saved.ai_terminal
        else:
            index = int(self.terminal_popup.indexOfSelectedItem())
            picked = (self._terminal_choices[index][0]
                      if 0 <= index < len(self._terminal_choices) else self.saved.ai_terminal)
            detected = self.status.form.ai_terminals
            if self.saved.ai_terminal == "" and detected and picked == ai_launcher.system_terminal(detected):
                ai_terminal = ""
            else:
                ai_terminal = picked
        return FormValues(
            base_url=str(self.url_field.stringValue()),
            dest=str(self.dest_field.stringValue()),
            autostart=bool(self.autostart.state()),
            check_updates=(
                bool(self.check_updates.state()) if self.check_updates is not None else self.saved.check_updates
            ),
            sync_interval_minutes=next(
                (m for m, title in INTERVAL_OPTIONS if title == str(self.interval_popup.titleOfSelectedItem())), 60
            ),
            language=language_code(str(self.language_popup.titleOfSelectedItem())),
            auto_relogin=bool(self.auto_relogin.state()),
            notebooklm_auto=(
                bool(self.notebooklm_switch.state())
                if self.notebooklm_switch is not None
                else self.saved.notebooklm_auto
            ),
            ai_terminal=ai_terminal,
            ai_resume=(
                bool(self.ai_resume_switch.state())
                if self.ai_resume_switch is not None
                else self.saved.ai_resume
            ),
        )

    @_mirrored
    def set_values(self, values: FormValues) -> None:
        """Show ``values`` as what is saved: the bar goes away."""
        self.school_picker.hide()
        self.saved = values
        self._terminal_dirty = False
        for field in (self.url_field, self.start_url):
            field.setStringValue_(values.base_url)
        for field in (self.dest_field, self.start_dest):
            field.setStringValue_(values.dest)
        for box in (self.autostart, self.start_autostart):
            box.setState_(1 if values.autostart else 0)
        if self.check_updates is not None:
            self.check_updates.setState_(1 if values.check_updates else 0)
        self.auto_relogin.setState_(1 if values.auto_relogin else 0)
        self.interval_popup.selectItemWithTitle_(interval_title(values.sync_interval_minutes))
        self.language_popup.selectItemWithTitle_(language_title(values.language))
        if self.notebooklm_switch is not None:
            self.notebooklm_switch.setState_(1 if values.notebooklm_auto else 0)
        self._refresh_terminal_popup(self.status.form)
        if self.ai_resume_switch is not None:
            self.ai_resume_switch.setState_(1 if values.ai_resume else 0)
        self.show_error("")

    @_mirrored
    def changed(self, control) -> None:
        """A field was edited: keep its twin on the other section in step, then the bar."""
        if control is self.terminal_popup:
            self._terminal_dirty = True
        other = self.mirrors.get(control)
        if other is not None:
            if isinstance(control, NSTextField):
                other.setStringValue_(control.stringValue())
            else:
                other.setState_(control.state())
        self.error = ""
        self._layout_bar()

    def unsaved(self) -> bool:
        return has_changes(self.saved, self.values())

    def _layout_bar(self) -> None:
        visible = self.unsaved() or bool(self.error)
        self.button_bar.setHidden_(not visible)
        # Escape is Vazgeç only while the bar is in view.
        self.cancel_button.setKeyEquivalent_("\x1b" if visible else "")
        self.error_label.setStringValue_(self.error or T_UNSAVED)
        self.error_label.setTextColor_(NSColor.systemRedColor() if self.error else NSColor.secondaryLabelColor())
        height = self.pages[GENERAL].frame().size.height
        top = self.form_scroll.frame().origin.y
        self.form_scroll.setFrame_(NSMakeRect(0, top, PAGE, height - top - (BAR if visible else 0)))
        self.button_bar.setFrame_(NSMakeRect(0, height - BAR, PAGE, BAR))

    @_mirrored
    def show_error(self, message: str) -> None:
        self.error = message
        self._layout_bar()
        self._draw_start_message()

    def _draw_start_message(self) -> None:
        self.start_message.setStringValue_(self.error or self.status.start_message)
        self.start_message.setTextColor_(NSColor.systemRedColor() if self.error else NSColor.secondaryLabelColor())

    @_mirrored
    def discard(self) -> None:
        """Vazgeç: back to what is saved."""
        self.set_values(self.on_values())

    @_mirrored
    def update_status(self, status: MainStatus) -> None:
        first_run_changed = (
            status.first_run != self.status.first_run
            or (status.update_required is None) != (self.status.update_required is None)
        )
        self.status = status
        self.nav_items[OVERVIEW][2].setStringValue_(status.overview_title)
        self.nav_items[OVERVIEW][3].setAccessibilityLabel_(status.overview_title)
        if first_run_changed:
            self._show_section()
        banner = status.update_banner
        for box, title, button in (self.start_update_banner, self.overview_update_banner):
            box.setHidden_(banner is None)
            if banner is not None:
                title.setStringValue_(banner.title)
                title.setToolTip_(banner.title)
                button.setTitle_(banner.button_title)
                button.setEnabled_(banner.enabled)
        self.start_update_banner[0].setFrameOrigin_((PAD, PAD))
        start_top = PAD + UPDATE_BANNER_HEIGHT + GAP if banner is not None else 0
        self.start_scroll.setFrame_(NSMakeRect(0, start_top, PAGE,
                                              self.pages["start"].frame().size.height - start_top))
        # Başlangıç
        self.start_button.setTitle_(status.start_title)
        self.start_button.setEnabled_(status.start_enabled)
        self.demo_button.setHidden_(not status.shows_demo)
        self.demo_button.setEnabled_(status.start_enabled)
        self._draw_start_message()
        # Home
        self.overview_title.setStringValue_(status.home_heading or status.overview_title)
        self.overview_subtitle.setStringValue_(status.home_subtitle)
        self.overview_subtitle.setHidden_(not status.home_subtitle)
        self.sync_button.setTitle_(status.sync_title)
        self.sync_button.setEnabled_(status.sync_enabled)
        self.account_message.setStringValue_(status.account.message)
        self.account_message.setToolTip_(status.account.message or None)
        self.account_message.setTextColor_(NSColor.systemOrangeColor() if status.account.warning
                                           else NSColor.secondaryLabelColor())
        self._layout_overview()
        self._animate()
        self._draw_recent()
        self.refresh_calendar()
        self.refresh_activity()
        self.refresh_announcements()
        if self.state.section == COURSES:
            self.refresh_courses()  # a sync may have found another course
        # The buttons at the top right: Duraklat / Devam et, Ayarlar and the account.
        for view in self.topbar:
            view.setHidden_(not status.shows_account)
        paused = status.paused
        self.pause_button.setImage_(_symbol_image("play.circle.fill" if paused else "pause.circle", 24))
        self.pause_button.setContentTintColor_(NSColor.controlAccentColor() if paused
                                               else NSColor.secondaryLabelColor())
        self.pause_button.setEnabled_(status.pause_enabled)
        self.pause_button.setToolTip_(status.pause_title)
        self.pause_button.setAccessibilityLabel_(status.pause_title)
        card = status.account
        self.avatar_text.setStringValue_(card.initials)
        self.avatar.setFillColor_((NSColor.systemOrangeColor() if card.warning else NSColor.controlAccentColor())
                                  .colorWithAlphaComponent_(0.18))
        self.avatar_button.setToolTip_(card.title)
        self.avatar_button.setAccessibilityHelp_(card.title)
        if not status.shows_account:
            self.account_popover.close()
        self._draw_account_popover()
        # Genel
        form = status.form
        self._refresh_terminal_popup(form)
        for key, state in row_states(form).items():
            if not key.startswith("google_calendar") and key in self.settings_rows:
                self._apply_row_state(key, state)
        self._update_google_calendar(form)
        if "notebooklm_disconnect" in self.settings_rows:
            self._apply_row_state("notebooklm_disconnect", notebooklm_disconnect_state(form))
        if "notebooklm_status" in self.settings_rows:
            self._apply_row_state("notebooklm_status", notebooklm_status_state(form))
        self._animate()
        self.refresh_announcements()

    def _refresh_terminal_popup(self, form) -> None:
        popup = self.terminal_popup
        if popup is None:
            return
        choices = ai_terminal_choices(form.ai_terminals, self.saved.ai_terminal)
        current_key = ""
        if self._terminal_dirty and self._terminal_choices:
            index = int(popup.indexOfSelectedItem())
            if 0 <= index < len(self._terminal_choices):
                current_key = self._terminal_choices[index][0]
        if choices != self._terminal_choices:
            popup.removeAllItems()
            if choices:
                popup.addItemsWithTitles_([name for _, name in choices])
            self._terminal_choices = choices
        if choices:
            keys = [key for key, _ in choices]
            target = (current_key if self._terminal_dirty and current_key in keys
                      else ai_launcher.resolve_terminal(self.saved.ai_terminal, form.ai_terminals))
            if target in keys:
                popup.selectItemAtIndex_(keys.index(target))

    def _draw_recent(self) -> None:
        rows = self.status.recent
        self.recent_count.setStringValue_(recent_count(rows))
        if rows == self._drawn_recent:
            return
        self._drawn_recent = rows
        width = LEFT_W
        shown = rows[:HOME_RECENT_ROWS]
        document = _FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, width, max(len(shown) * ROW_HEIGHT, 40)))
        if not shown:
            empty = _label(T_RECENT_EMPTY, secondary=True)
            empty.setFrame_(NSMakeRect(22, 10, width - 44, 17))
            document.addSubview_(empty)
        for index, row in enumerate(shown):
            self._file_row(document, index * ROW_HEIGHT, width, index, row.name, row.detail, None,
                           "openRecent:", "recentMenu:", recent=row)
        self.recent_scroll.setDocumentView_(document)

    def _file_row(self, document, y: float, width: float, index: int, name: str, detail: str,
                  size: str | None, action: str, menu_action: str, recent: RecentRow | None = None,
                  activity=None) -> None:
        """Drive's file row: icon, name, a line under it, (size), a green check (or YENİ) and "⋮"."""
        icon = NSImageView.alloc().initWithFrame_(NSMakeRect(20, y + 10, 32, 32))
        icon.setImage_(file_icon(name))
        document.addSubview_(icon)
        right = 200 if size is not None else 110
        title = _label(name, 13)
        title.setFrame_(NSMakeRect(64, y + 9, width - 64 - right, 17))
        title.setToolTip_(name)
        document.addSubview_(title)
        if recent:
            _course_detail(document, 64, y + 27, width - 64 - right, detail,
                           recent.course_code, recent.when, recent.color)
        elif activity is not None:
            _course_detail(document, 64, y + 27, width - 64 - right, detail,
                           activity.course_code, activity.status, activity.color, activity.course_title)
        else:
            line = _label(detail, _small(), secondary=True)
            line.setFrame_(NSMakeRect(64, y + 28, width - 64 - right, 15))
            line.setToolTip_(detail)
            document.addSubview_(line)
        # The whole row is one transparent button; "⋮" sits on top of it.
        button = NSButton.buttonWithTitle_target_action_("", self.target, action)
        button.setBordered_(False)
        button.setTransparent_(True)
        button.setTag_(index)
        label = f"{name} · {detail}" if recent and detail else name
        button.setToolTip_(label)
        button.setAccessibilityLabel_(label)
        button.setFrame_(NSMakeRect(0, y, width, ROW_HEIGHT))
        document.addSubview_(button)
        if size is not None:
            size_label = _label(size, 13, secondary=True)
            size_label.setAlignment_(NSTextAlignmentRight)
            size_label.setFrame_(NSMakeRect(width - 200, y + 18, 80, 17))
            document.addSubview_(size_label)
        if recent and recent.is_new:
            # 52 points wide, or wider for a longer word ("NOUVEAU"); the right edge stays put.
            badge = max(52, ceil(_label(T_NEW, 10, bold=True).fittingSize().width) + 12)
            pill = _pill(NSMakeRect(width - 52 - badge, y + 15, badge, 22),
                         NSColor.colorWithSRGBRed_green_blue_alpha_(37 / 255, 99 / 255, 235 / 255, 1))
            label = _centered(T_NEW, NSMakeRect(0, 0, badge, 22), 10, bold=True)
            label.setTextColor_(NSColor.whiteColor())
            pill.contentView().addSubview_(label)
            document.addSubview_(pill)
        else:
            check = NSImageView.alloc().initWithFrame_(NSMakeRect(width - 88, y + 16, 20, 20))
            check.setImage_(_symbol_image("checkmark", 15))
            check.setContentTintColor_(NSColor.systemGreenColor())
            document.addSubview_(check)
        more = NSButton.buttonWithTitle_target_action_("", self.target, menu_action)
        more.setBordered_(False)
        more.setImage_(_symbol_image("ellipsis", 14))
        more.setImagePosition_(1)
        more.setContentTintColor_(NSColor.secondaryLabelColor())
        more.setTag_(index)
        more.setFrame_(NSMakeRect(width - 46, y + 12, 28, 28))
        document.addSubview_(more)

    @_mirrored
    def observe_recent(self) -> None:
        active = (self.state.open and self.section == OVERVIEW and not self.status.first_run
                  and self.status.update_required is None
                  and self.window.isVisible() and not self.window.isMiniaturized()
                  and self.window.isKeyWindow() and NSApp.isActive())
        visible = []
        if active:
            rect = self.recent_scroll.documentVisibleRect()
            top, bottom = rect.origin.y, rect.origin.y + rect.size.height
            if rect.size.height > 0:
                visible = [(row.path, row.at) for index, row in enumerate(self.status.recent)
                           if index * ROW_HEIGHT < bottom and (index + 1) * ROW_HEIGHT > top]
        if self.recent_seen.observe(visible, active):
            self.on_seen()
    @_mirrored
    def refresh_announcements(self) -> None:
        rows = self.on_announcements()
        colors = tuple(course_color_index(self.status.course_colors, row.course_code) for row in rows)
        if rows == self._drawn_announcements and colors == self._drawn_announcement_colors:
            return
        self._drawn_announcements, self._drawn_announcement_colors = rows, colors
        document = _FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, INNER, 1))
        y = 0
        if not rows:
            empty, height = _wrapping(announcements.T_EMPTY, INNER - 40, secondary=True)
            empty.setFrame_(NSMakeRect(20, y + 16, INNER - 40, height))
            document.addSubview_(empty)
            y += height + 32
        for index, (row, color) in enumerate(zip(rows, colors)):
            width = INNER - 40
            title, title_height = _wrapping(row.title, width, 14, bold=True)
            title.setFrame_(NSMakeRect(20, 40, width, title_height))
            preview, preview_height = _wrapping(row.preview, width, _small(), secondary=True)
            preview.setFrame_(NSMakeRect(20, 48 + title_height, width, preview_height))
            height = 64 + title_height + preview_height
            card = _card(NSMakeRect(0, y, INNER, height))
            _course_detail(card.contentView(), 20, 16, width, row.detail, row.course_code, row.date, color,
                           course_name_without_code(row.course, row.course_code))
            for label in (title, preview):
                card.contentView().addSubview_(label)
            button = NSButton.buttonWithTitle_target_action_("", self.target, "openAnnouncement:")
            button.setBordered_(False)
            button.setTransparent_(True)
            button.setTag_(index)
            button.setAccessibilityLabel_(f"{row.title} · {row.detail}")
            button.setFrame_(NSMakeRect(0, 0, INNER, height))
            card.contentView().addSubview_(button)
            document.addSubview_(card)
            y += height + 12
        document.setFrame_(NSMakeRect(0, 0, INNER, max(y, 1)))
        self.announcements_scroll.setDocumentView_(document)

    @_mirrored
    def refresh_courses(self) -> None:
        """Draw Dersler again when the course list or a choice changed."""
        rows = self.on_courses()
        if rows == self._drawn_courses:
            return
        self._drawn_courses = rows
        width = INNER
        document = _FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, width, 1))
        self.course_ids = []
        if not rows:
            empty = _label(courses.T_EMPTY, secondary=True)
            empty.setFrame_(NSMakeRect(20, 16, width - 40, 17))
            document.addSubview_(empty)
        for index, row in enumerate(rows):
            y = index * ROW_HEIGHT
            if index:
                line = NSBox.alloc().initWithFrame_(NSMakeRect(16, y, width - 32, 1))
                line.setBoxType_(NSBoxSeparator)
                document.addSubview_(line)
            title = course_title(row)
            button = NSButton.checkboxWithTitle_target_action_("", self.target, "courseToggled:")
            button.setFrame_(NSMakeRect(16, y + 16, 20, 20))
            button.setTag_(index)
            button.setState_(1 if row.enabled else 0)
            button.setAccessibilityLabel_(title)
            self.course_ids.append(row.id)
            document.addSubview_(button)
            name = _label(title, 13)
            name.setFrame_(NSMakeRect(48, y + 9, width - 68, 17))
            name.setToolTip_(title)
            if not row.enabled:
                name.setTextColor_(NSColor.secondaryLabelColor())
            document.addSubview_(name)
            detail = _label(course_detail(row), _small(), secondary=True)
            detail.setFrame_(NSMakeRect(48, y + 28, width - 68, 15))
            document.addSubview_(detail)
        height = max(len(rows) * ROW_HEIGHT, 50)
        note = courses.termless_hint(rows)
        if note:
            label, label_height = _wrapping(note, width - 32, _small(), secondary=True)
            label.setFrame_(NSMakeRect(16, height + 4, width - 32, label_height))
            document.addSubview_(label)
            height += label_height + 20
        document.setFrame_(NSMakeRect(0, 0, width, height))
        self.courses_scroll.setDocumentView_(document)

    @_mirrored
    def toggle_course(self, course_id: str, enabled: bool) -> None:
        self.on_course_toggle(course_id, enabled)
        self.refresh_courses()

    @_mirrored
    def account_pressed(self) -> None:
        if self.status.form.account_action == "login":
            self.submit(login=True)  # sign in with the address in the field
        else:
            self.on_action(self.status.form.account_action)

    @_mirrored
    def submit(self, login: bool) -> None:
        """Save the form (Kaydet, or before signing in); the window stays open either way."""
        if (
            licensing.is_mas()
            and str(self.url_field.stringValue()).strip()
            and not str(self.dest_field.stringValue()).strip()
        ):
            self.choose_folder()
        error = self.on_submit(self.values(), login)
        if error is None:
            self.set_values(self.on_values())
            return
        message, field = error
        self.show_error(message)
        if self.state.section == OVERVIEW and self.status.first_run:
            target = self.start_url if field == "base_url" else self.start_dest
        else:
            target = self.url_field if field == "base_url" else self.dest_field
        self.window.makeFirstResponder_(target)

    @_mirrored
    def try_demo(self) -> None:
        """Start the offline Demo Mode after ensuring the user explicitly chose a download folder."""
        if licensing.is_mas() and not str(self.dest_field.stringValue()).strip():
            if not self.choose_folder():
                self.show_error(tr("Choose the folder to save the files in."))
                return
        self.on_action(DEMO_ACTION)

    def picked_folder_url(self, dest: Path) -> object | None:
        """Return the ``NSOpenPanel`` ``NSURL`` for ``dest`` when picked in this session."""
        return self._picked_folders.get(os.path.normpath(str(dest)))

    @_mirrored
    def choose_folder(self, sender=None) -> bool:
        panel = NSOpenPanel.openPanel()
        panel.setCanChooseDirectories_(True)
        panel.setCanChooseFiles_(False)
        panel.setCanCreateDirectories_(True)
        panel.setAllowsMultipleSelection_(False)
        panel.setPrompt_(T_CHOOSE_FOLDER_PROMPT)
        panel.setMessage_(T_CHOOSE_FOLDER_MESSAGE)
        raw_dest = str(self.dest_field.stringValue()).strip()
        if raw_dest:
            start = Path(raw_dest).expanduser()
        else:
            real_home = real_user_home()
            docs = real_home / "Documents"
            start = docs if docs.is_dir() else real_home
        while not start.is_dir() and start != start.parent:
            start = start.parent
        panel.setDirectoryURL_(NSURL.fileURLWithPath_(str(start)))
        if panel.runModal() == NSModalResponseOK and panel.URL() is not None:
            chosen_url = panel.URL()
            chosen_path = Path(os.path.normpath(str(chosen_url.path())))
            self._picked_folders[str(chosen_path)] = chosen_url
            shown = display_path(chosen_path)
            for field in (self.dest_field, self.start_dest):
                field.setStringValue_(shown)
            self.changed(self.dest_field)
            return True
        return False

    def close(self) -> None:
        self.window.close()  # windowWillClose_ reports it

    def closed(self) -> None:
        """The window went away: unsaved edits are dropped, the app keeps running."""
        self.state.closed()
        self.account_popover.close()
        if self._recent_timer is not None:
            self._recent_timer.invalidate()
            self._recent_timer = None
        if self.recent_seen is not None:
            self.recent_seen.hide()
        self._animate()
        self.set_values(self.on_values())
        self.on_close()


def ask_dest_choice(old: Path, new: Path, files: int) -> str | None:
    """Ask what happens to the files in ``old``; a ``DEST_CHOICES`` key, or None for "Vazgeç".

    "Taşı" is the default button (Return); Escape cancels the save.
    """
    alert = NSAlert.alloc().init()
    alert.setMessageText_(T_DEST_CHANGE_TITLE)
    alert.setInformativeText_(dest_change_message(old, new, files))
    for _, title in DEST_CHOICES:
        alert.addButtonWithTitle_(title)
    alert.addButtonWithTitle_(T_CANCEL).setKeyEquivalent_("\x1b")
    NSApp.activateIgnoringOtherApps_(True)
    index = alert.runModal() - NSAlertFirstButtonReturn
    return DEST_CHOICES[index][0] if 0 <= index < len(DEST_CHOICES) else None


class _UninstallChoice(NSObject):
    def changed_(self, checkbox):
        self.path_label.setHidden_(not bool(checkbox.state()))


def ask_uninstall(dest: Path) -> bool | None:
    """False keeps course files, True trashes them, None cancels everything."""
    from blackboard_sync import uninstall

    alert = NSAlert.alloc().init()
    alert.setMessageText_(uninstall.TITLE)
    alert.setInformativeText_(uninstall.MESSAGE)
    alert.addButtonWithTitle_(tr("Uninstall"))
    cancel = alert.addButtonWithTitle_(tr("Cancel"))
    cancel.setKeyEquivalent_("\x1b")
    view = NSView.alloc().initWithFrame_(NSMakeRect(0, 0, 440, 110))
    target = _UninstallChoice.alloc().init()
    checkbox = NSButton.checkboxWithTitle_target_action_(uninstall.CHECKBOX, target, "changed:")
    checkbox.setState_(0)
    checkbox.setFrame_(NSMakeRect(0, 80, 440, 24))
    label = NSTextField.wrappingLabelWithString_(tr("The folder whose files go to the Trash:") + f"\n{dest}")
    label.setFrame_(NSMakeRect(0, 0, 440, 72))
    label.setHidden_(True)
    target.path_label = label
    view.addSubview_(checkbox)
    view.addSubview_(label)
    alert.setAccessoryView_(view)
    NSApp.activateIgnoringOtherApps_(True)
    if alert.runModal() != NSAlertFirstButtonReturn:
        return None
    return bool(checkbox.state())


FIRST_COURSES_WIDTH = 460
FIRST_COURSES_ROW = 24
FIRST_COURSES_VISIBLE = 264  # taller lists scroll


def ask_first_courses(card: dict) -> set[str] | None:
    """The card before the first download at a school (``term_confirm``).

    Every course is ticked; returns the ids left ticked on Confirm, None for Not now
    (Escape), which saves nothing.
    """
    rows = term_confirm.card_rows(card)
    alert = NSAlert.alloc().init()
    alert.setMessageText_(term_confirm.T_TITLE)
    alert.setInformativeText_(term_confirm.card_message(card))
    alert.addButtonWithTitle_(term_confirm.T_CONFIRM)
    alert.addButtonWithTitle_(term_confirm.T_NOT_NOW).setKeyEquivalent_("\x1b")
    height = FIRST_COURSES_ROW * len(rows) + 8
    document = _FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, FIRST_COURSES_WIDTH - 18, height))
    boxes = []
    for index, (course_id, label) in enumerate(rows):
        box = NSButton.checkboxWithTitle_target_action_(label, None, None)
        box.setState_(1)
        box.setToolTip_(label)
        box.cell().setLineBreakMode_(NSLineBreakByTruncatingTail)
        box.setFrame_(NSMakeRect(8, 4 + index * FIRST_COURSES_ROW, FIRST_COURSES_WIDTH - 34, FIRST_COURSES_ROW))
        document.addSubview_(box)
        boxes.append((course_id, box))
    scroll = NSScrollView.alloc().initWithFrame_(
        NSMakeRect(0, 0, FIRST_COURSES_WIDTH, min(height, FIRST_COURSES_VISIBLE) + 2))
    scroll.setHasVerticalScroller_(height > FIRST_COURSES_VISIBLE)
    scroll.setBorderType_(NSBezelBorder)
    scroll.setDocumentView_(document)
    alert.setAccessoryView_(scroll)
    NSApp.activateIgnoringOtherApps_(True)
    if alert.runModal() != NSAlertFirstButtonReturn:
        return None
    return {course_id for course_id, box in boxes if box.state()}


def ask_notebooklm_disconnect() -> bool:
    """Confirm first: signing in again takes the student through Google's sign-in."""
    alert = NSAlert.alloc().init()
    alert.setMessageText_(tr("Disconnect Gemini Notebook?"))
    alert.setInformativeText_(tr("The Google session is deleted from this computer. Files already in Gemini Notebook "
                                 "stay there, and new ones are no longer added."))
    alert.addButtonWithTitle_(tr("Disconnect"))
    alert.addButtonWithTitle_(T_CANCEL).setKeyEquivalent_("\x1b")
    NSApp.activateIgnoringOtherApps_(True)
    return alert.runModal() == NSAlertFirstButtonReturn


def ask_calendar_disconnect() -> bool | None:
    """Immediate disconnect; checkbox opt-in deletes the dedicated calendar."""
    alert = NSAlert.alloc().init()
    alert.setMessageText_(tr("Disconnect Google Calendar?"))
    alert.setInformativeText_(tr("Access will be revoked and local Calendar connection data removed."))
    alert.addButtonWithTitle_(tr("Disconnect"))
    alert.addButtonWithTitle_(tr("Cancel"))
    checkbox = NSButton.checkboxWithTitle_target_action_(
        tr("Also delete the Blackboard Deadlines calendar from Google"), None, None)
    checkbox.setFrame_(NSMakeRect(0, 0, 460, 30))
    checkbox.setState_(0)
    alert.setAccessoryView_(checkbox)
    if alert.runModal() != NSAlertFirstButtonReturn:
        return None
    return bool(checkbox.state())

"""The Mac App Store build's Gemini Notebook setup window (AppKit): four numbered steps.

It draws a ``main_window_model.SetupView`` and reports its buttons; ``notebooklm.safari_setup``
does the work. It floats above other apps' windows while it is open, so its steps stay in sight
beside Safari, where the student does them.
"""

from __future__ import annotations

from typing import Callable

from AppKit import (
    NSApp,
    NSBackingStoreBuffered,
    NSButton,
    NSColor,
    NSFloatingWindowLevel,
    NSFont,
    NSImage,
    NSImageView,
    NSPanel,
    NSProgressIndicator,
    NSProgressIndicatorStyleSpinning,
    NSControlSizeSmall,
    NSScreen,
    NSWindowStyleMaskClosable,
    NSWindowStyleMaskTitled,
)
from Foundation import NSMakeRect, NSObject

from blackboard_sync import ai_launcher
from blackboard_sync.i18n import is_rtl
from blackboard_sync.menubar import rtl_layout
from blackboard_sync.menubar.main_window import (
    _centered,
    _FlippedView,
    _hairline,
    _label,
    _pill,
    _pill_view,
    _primary,
    _symbol_image,
    _wrapping,
)
from blackboard_sync.menubar.main_window_model import (
    SETUP_ATTENTION,
    SETUP_DONE,
    SETUP_PENDING,
    SetupView,
)

WIDTH = 460
PAD = 22
MARK = 24  # a step's number or tick
TEXT_X = PAD + MARK + 12
TEXT_W = WIDTH - TEXT_X - PAD
STEP_GAP = 14
BUTTON_H = 28
SCREEN_MARGIN = 24


class _SafariSetupTarget(NSObject):
    def step_(self, sender):
        self.owner.pressed(int(sender.tag()))

    def close_(self, _sender):
        self.owner.window.performClose_(None)

    def sync_(self, _sender):
        self.owner.on_action("sync")

    def windowWillClose_(self, _notification):
        self.owner.on_close()


class SafariSetupWindow:
    """``on_action`` hears a step's ``action`` (``safari_setup.ACT_*``) or "sync"; ``on_close`` the close."""

    def __init__(self, on_action: Callable[[str], None], on_close: Callable[[], None]):
        self.on_action, self.on_close = on_action, on_close
        self.target = _SafariSetupTarget.alloc().init()
        self.target.owner = self
        self.window = NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, WIDTH, 400), NSWindowStyleMaskTitled | NSWindowStyleMaskClosable,
            NSBackingStoreBuffered, False)
        self.window.setReleasedWhenClosed_(False)
        self.window.setHidesOnDeactivate_(False)  # stays beside Safari while the student works there
        self.window.setLevel_(NSFloatingWindowLevel)
        self.window.setDelegate_(self.target)
        self._view: SetupView | None = None
        self._actions: list[str] = []
        self._placed = False

    def show(self, view: SetupView) -> None:
        self.update(view)
        if not self._placed:  # the lower right corner: Safari's toolbar and its pop-ups stay clear
            screen = (NSScreen.mainScreen() or NSScreen.screens()[0]).visibleFrame()
            size = self.window.frame().size
            self.window.setFrameOrigin_((screen.origin.x + screen.size.width - size.width - SCREEN_MARGIN,
                                         screen.origin.y + SCREEN_MARGIN))
            self._placed = True
        self.window.makeKeyAndOrderFront_(None)
        NSApp.activateIgnoringOtherApps_(True)

    def close(self) -> None:
        self.window.close()

    def pressed(self, tag: int) -> None:
        if 0 <= tag < len(self._actions):
            self.on_action(self._actions[tag])

    def update(self, view: SetupView) -> None:
        if view == self._view:
            return
        self._view = view
        self._actions = []
        self.window.setTitle_(view.title)
        root = _FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, WIDTH, 400))
        y = PAD
        logo = NSImageView.alloc().initWithFrame_(NSMakeRect(PAD, y, 36, 36))
        image = (_symbol_image("checkmark.seal.fill", 30) if view.done
                 else NSImage.alloc().initWithContentsOfFile_(str(ai_launcher.NOTEBOOK_LOGO)))
        logo.setImage_(image)
        if view.done:
            logo.setContentTintColor_(NSColor.systemGreenColor())
        root.addSubview_(logo)
        title = _label(view.title, 17, bold=True)
        title.setFrame_(NSMakeRect(PAD + 48, y + 7, WIDTH - PAD * 2 - 48, 24))
        root.addSubview_(title)
        y += 48
        intro, height = _wrapping(view.intro, WIDTH - 2 * PAD, 13, secondary=True)
        intro.setFrame_(NSMakeRect(PAD, y, WIDTH - 2 * PAD, height))
        root.addSubview_(intro)
        y += height + 18
        for step in view.steps:
            y = self._step(root, step, y) + STEP_GAP
        root.addSubview_(_hairline(PAD, y, WIDTH - 2 * PAD))
        y += 12
        footer, height = _wrapping(view.footer, WIDTH - 2 * PAD, NSFont.smallSystemFontSize(), secondary=True)
        footer.setFrame_(NSMakeRect(PAD, y, WIDTH - 2 * PAD, height))
        root.addSubview_(footer)
        y += height + 16
        x = WIDTH - PAD
        for label, action, primary in ((view.sync, "sync:", True), (view.close, "close:", not view.sync and view.done)):
            if not label:
                continue
            button = NSButton.buttonWithTitle_target_action_(label, self.target, action)
            width = max(button.fittingSize().width + 16, 90)
            button.setFrame_(NSMakeRect(x - width, y, width, BUTTON_H))
            if primary:
                _primary(button)
                button.setKeyEquivalent_("\r")
            elif label == view.close and not view.done:
                button.setKeyEquivalent_("\x1b")
            root.addSubview_(button)
            x -= width + 8
        y += BUTTON_H + PAD
        root.setFrameSize_((WIDTH, y))
        frame = self.window.frame()
        top = frame.origin.y + frame.size.height
        self.window.setContentView_(root)
        self.window.setContentSize_((WIDTH, y))
        if self._placed:  # grow or shrink downwards, the title bar stays where the student put it
            self.window.setFrameTopLeftPoint_((self.window.frame().origin.x, top))
        if is_rtl():
            rtl_layout.mirror(root)

    def _step(self, root, step, y: float) -> float:
        """One step at ``y``: its mark, title and, while it is being worked on, how and its button."""
        if step.status == SETUP_DONE:
            mark = NSImageView.alloc().initWithFrame_(NSMakeRect(PAD, y - 1, MARK, MARK))
            mark.setImage_(_symbol_image("checkmark.circle.fill", 20))
            mark.setContentTintColor_(NSColor.systemGreenColor())
            root.addSubview_(mark)
        elif step.status == SETUP_ATTENTION:
            mark = NSImageView.alloc().initWithFrame_(NSMakeRect(PAD, y - 1, MARK, MARK))
            mark.setImage_(_symbol_image("exclamationmark.circle.fill", 20))
            mark.setContentTintColor_(NSColor.systemOrangeColor())
            root.addSubview_(mark)
        else:
            pending = step.status == SETUP_PENDING
            color = NSColor.tertiaryLabelColor() if pending else NSColor.controlAccentColor()
            root.addSubview_(_pill(NSMakeRect(PAD + 1, y, MARK - 2, MARK - 2), color))
            number = _centered(str(step.number), NSMakeRect(PAD + 1, y + 3, MARK - 2, 16), 12, bold=True)
            number.setTextColor_(NSColor.whiteColor())
            root.addSubview_(number)
        title = _label(step.title, 13, bold=step.status not in (SETUP_PENDING, SETUP_DONE),
                       secondary=step.status == SETUP_PENDING)
        title.setFrame_(NSMakeRect(TEXT_X, y + 2, TEXT_W, 18))
        root.addSubview_(title)
        y += 22
        if step.detail:
            detail, height = _wrapping(step.detail, TEXT_W, 13)
            detail.setFrame_(NSMakeRect(TEXT_X, y + 2, TEXT_W, height))
            root.addSubview_(detail)
            y += height + 6
        if step.note:
            x = TEXT_X
            if not step.warning:  # waiting: a small spinner says the app is watching
                spinner = NSProgressIndicator.alloc().initWithFrame_(NSMakeRect(TEXT_X, y + 1, 14, 14))
                spinner.setStyle_(NSProgressIndicatorStyleSpinning)
                spinner.setControlSize_(NSControlSizeSmall)
                spinner.startAnimation_(None)
                root.addSubview_(spinner)
                x += 20
            note, height = _wrapping(step.note, TEXT_X + TEXT_W - x, NSFont.smallSystemFontSize() + 1,
                                     secondary=not step.warning)
            if step.warning:
                note.setTextColor_(NSColor.systemOrangeColor())
            note.setFrame_(NSMakeRect(x, y, TEXT_X + TEXT_W - x, height))
            root.addSubview_(note)
            y += height + 6
        if step.button:
            x = TEXT_X
            for title, action, filled in ((step.button, step.action, True), (step.button2, step.action2, False)):
                if not title:
                    continue
                button = _pill_view(title, self.target, "step:", x, y + 2, filled=filled)
                if x > TEXT_X and x + button.frame().size.width > TEXT_X + TEXT_W:  # no room beside: below
                    y += button.frame().size.height + 6
                    x = TEXT_X
                    button.setFrameOrigin_((x, y + 2))
                button.setTag_(len(self._actions))
                self._actions.append(action)
                root.addSubview_(button)
                x += button.frame().size.width + 8
            y += button.frame().size.height + 6
        return y

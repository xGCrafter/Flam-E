"""The two pop-up windows: the check-in and the warning. Charcoal, plain AppKit."""

import objc
from AppKit import (
    NSBackingStoreBuffered,
    NSButton,
    NSColor,
    NSFont,
    NSFontAttributeName,
    NSFontWeightMedium,
    NSFontWeightRegular,
    NSFloatingWindowLevel,
    NSForegroundColorAttributeName,
    NSImage,
    NSImageScaleProportionallyUpOrDown,
    NSImageView,
    NSMutableParagraphStyle,
    NSPanel,
    NSParagraphStyleAttributeName,
    NSScreen,
    NSTextAlignmentCenter,
    NSTextField,
    NSWindowCollectionBehaviorCanJoinAllSpaces,
    NSWindowStyleMaskBorderless,
    NSWindowStyleMaskNonactivatingPanel,
)
from Foundation import NSAttributedString, NSMakeRect, NSMutableAttributedString, NSObject, NSTimer

from tools.labeller import Labeling
from tools.labeller import assets_dir

BG = (35, 35, 37)
RAISED = (49, 49, 52)
LINE = (66, 66, 70)
TEXT = (237, 237, 239)
MUTED = (161, 161, 166)
EMBER = (255, 115, 39)
DARK = (28, 28, 30)

SCORE_WORDS = ["Scattered", "Drifty", "On and off", "Focused", "Locked in"]
PHONE_WORDS = ["No", "Once", "A few times"]

CHECK_IN_SECONDS = 60
WARNING_SECONDS = 25

_open = {}


def color(rgb, alpha=1.0):
    return NSColor.colorWithSRGBRed_green_blue_alpha_(rgb[0] / 255, rgb[1] / 255, rgb[2] / 255, alpha)


def make_panel(width, height):
    """A rounded charcoal card in the top right corner, under the menu bar."""
    screen = NSScreen.mainScreen().visibleFrame()
    x = screen.origin.x + screen.size.width - width - 16
    y = screen.origin.y + screen.size.height - height - 16
    style = NSWindowStyleMaskBorderless | NSWindowStyleMaskNonactivatingPanel
    panel = NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
        NSMakeRect(x, y, width, height), style, NSBackingStoreBuffered, False
    )
    panel.setLevel_(NSFloatingWindowLevel)
    panel.setOpaque_(False)
    panel.setBackgroundColor_(NSColor.clearColor())
    panel.setHasShadow_(True)
    panel.setHidesOnDeactivate_(False)
    panel.setReleasedWhenClosed_(False)
    panel.setCollectionBehavior_(NSWindowCollectionBehaviorCanJoinAllSpaces)

    content = panel.contentView()
    content.setWantsLayer_(True)
    content.layer().setCornerRadius_(16)
    content.layer().setMasksToBounds_(True)
    content.layer().setBackgroundColor_(color(BG).CGColor())
    content.layer().setBorderWidth_(1)
    content.layer().setBorderColor_(color(TEXT, 0.08).CGColor())
    return panel


def add_sprite(content, name, x, y_from_top, size, panel_height):
    image = NSImage.alloc().initWithContentsOfFile_(str(assets_dir() / (name + ".gif")))
    view = NSImageView.alloc().initWithFrame_(
        NSMakeRect(x, panel_height - y_from_top - size, size, size)
    )
    view.setImage_(image)
    view.setAnimates_(True)
    view.setImageScaling_(NSImageScaleProportionallyUpOrDown)
    content.addSubview_(view)


def add_label(content, text, x, y_from_top, width, height, panel_height, size, muted=False,
              weight=NSFontWeightRegular, wrap=False):
    if wrap:
        label = NSTextField.wrappingLabelWithString_(text)
    else:
        label = NSTextField.labelWithString_(text)
    label.setFrame_(NSMakeRect(x, panel_height - y_from_top - height, width, height))
    label.setFont_(NSFont.systemFontOfSize_weight_(size, weight))
    label.setTextColor_(color(MUTED if muted else TEXT))
    content.addSubview_(label)
    return label


def button_title(lines, text_color, align=NSTextAlignmentCenter):
    """lines = [(text, font size, weight), ...], one per row inside the button."""
    paragraph = NSMutableParagraphStyle.alloc().init()
    paragraph.setAlignment_(align)
    full = NSMutableAttributedString.alloc().init()
    for i, (text, size, weight) in enumerate(lines):
        if i < len(lines) - 1:
            text = text + "\n"
        attributes = {
            NSFontAttributeName: NSFont.systemFontOfSize_weight_(size, weight),
            NSForegroundColorAttributeName: color(text_color),
            NSParagraphStyleAttributeName: paragraph,
        }
        full.appendAttributedString_(NSAttributedString.alloc().initWithString_attributes_(text, attributes))
    return full


def style_button(button, lines, background, text_color, border=True):
    button.setBordered_(False)
    button.setWantsLayer_(True)
    button.layer().setCornerRadius_(10)
    if background is None:
        button.layer().setBackgroundColor_(NSColor.clearColor().CGColor())
    else:
        button.layer().setBackgroundColor_(color(background).CGColor())
    button.layer().setBorderWidth_(1 if (border and background is not None) else 0)
    button.layer().setBorderColor_(color(LINE).CGColor())
    button.setAttributedTitle_(button_title(lines, text_color))


def add_button(content, x, y_from_top, width, height, panel_height, target, action, tag=0):
    button = NSButton.alloc().initWithFrame_(
        NSMakeRect(x, panel_height - y_from_top - height, width, height)
    )
    button.setTarget_(target)
    button.setAction_(action)
    button.setTag_(tag)
    content.addSubview_(button)
    return button


class CheckInHandler(NSObject):
    """Receives the button clicks. Plain Python attributes are filled in by show_checkin()."""

    def pickScore_(self, sender):
        self.score = sender.tag()
        self.refresh()

    def pickPhone_(self, sender):
        if self.phone == sender.tag():
            self.phone = None
        else:
            self.phone = sender.tag()
        self.refresh()

    def pickActivity_(self, sender):
        name = Labeling.ACTIVITIES[sender.tag()]
        self.activity = None if self.activity == name else name
        self.refresh()

    def save_(self, sender):
        if self.score is not None:
            self.finish("saved")

    def skip_(self, sender):
        self.finish("skipped")

    def timeout_(self, timer):
        self.finish("timeout")

    # pyobjc needs this on methods that take arguments but have no underscore in the name
    @objc.python_method
    def refresh(self):
        for number, button in self.score_buttons.items():
            lines = [(str(number), 18, NSFontWeightMedium), (SCORE_WORDS[number - 1], 11, NSFontWeightRegular)]
            if number == self.score:
                style_button(button, lines, EMBER, DARK)
            else:
                style_button(button, lines, RAISED, TEXT)
        for index, button in self.phone_buttons.items():
            lines = [(PHONE_WORDS[index], 13, NSFontWeightRegular)]
            if index == self.phone:
                style_button(button, lines, EMBER, DARK)
            else:
                style_button(button, lines, RAISED, TEXT)
        for index, button in self.activity_buttons.items():
            lines = [(Labeling.activity_label(Labeling.ACTIVITIES[index]), 12, NSFontWeightRegular)]
            if Labeling.ACTIVITIES[index] == self.activity:
                style_button(button, lines, EMBER, DARK)
            else:
                style_button(button, lines, RAISED, TEXT)
        save_lines = [("Save", 14, NSFontWeightMedium)]
        if self.score is None:
            style_button(self.save_button, save_lines, RAISED, MUTED)
        else:
            style_button(self.save_button, save_lines, TEXT, DARK)

    @objc.python_method
    def finish(self, kind):
        if self.done:
            return
        self.done = True
        self.timer.invalidate()
        self.panel.orderOut_(None)
        _open.pop(id(self), None)
        try:
            self.on_done(kind, self.score, self.phone, self.activity)
        except Exception as error:
            print("flame: check-in callback failed:", error)


def show_checkin(span_text, on_done, minutes=15, activity=None):
    """Shows the check-in. on_done(kind, score, phone) is called once."""
    width = 380
    height = 442
    panel = make_panel(width, height)
    content = panel.contentView()

    handler = CheckInHandler.alloc().init()
    handler.panel = panel
    handler.on_done = on_done
    handler.score = None
    handler.phone = None
    handler.done = False
    handler.score_buttons = {}
    handler.phone_buttons = {}
    handler.activity = activity
    handler.activity_buttons = {}

    add_sprite(content, "check_in", 20, 20, 80, height)
    add_label(content, "How focused were you?", 116, 34, 244, 22, height, 17, weight=NSFontWeightMedium)
    add_label(content, span_text, 116, 60, 244, 18, height, 13, muted=True)

    gap = 8
    button_width = (width - 40 - 4 * gap) / 5
    for number in range(1, 6):
        x = 20 + (number - 1) * (button_width + gap)
        handler.score_buttons[number] = add_button(
            content, x, 116, button_width, 64, height, handler, "pickScore:", number
        )

    add_label(content, Labeling.phone_question(minutes), 20, 198, width - 40, 36,
              height, 13, muted=True, wrap=True)
    phone_width = (width - 40 - 2 * gap) / 3
    for index in range(3):
        x = 20 + index * (phone_width + gap)
        handler.phone_buttons[index] = add_button(
            content, x, 242, phone_width, 32, height, handler, "pickPhone:", index
        )

    add_label(content, "What were you mostly doing?", 20, 288, width - 40, 18, height, 13, muted=True)
    per_row = 4
    activity_width = (width - 40 - (per_row - 1) * 6) / per_row
    for index in range(len(Labeling.ACTIVITIES)):
        row, column = divmod(index, per_row)
        x = 20 + column * (activity_width + 6)
        handler.activity_buttons[index] = add_button(
            content, x, 312 + row * 34, activity_width, 28, height, handler, "pickActivity:", index
        )

    skip = add_button(content, 20, 394, 72, 36, height, handler, "skip:")
    style_button(skip, [("Skip", 13, NSFontWeightRegular)], None, MUTED)
    handler.save_button = add_button(content, width - 20 - 110, 394, 110, 36, height, handler, "save:")

    handler.refresh()
    handler.timer = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
        CHECK_IN_SECONDS, handler, "timeout:", None, False
    )
    _open[id(handler)] = handler
    panel.orderFrontRegardless()


def answer_checkin(choice):
    """Answers the open check-in from the keyboard shortcut: 1 to 5 saves that score, 0 skips."""
    for handler in list(_open.values()):
        if not hasattr(handler, "score_buttons"):
            continue
        if choice == 0:
            handler.finish("skipped")
        else:
            handler.score = choice
            handler.refresh()
            handler.finish("saved")


class WarningHandler(NSObject):
    def fair_(self, sender):
        self.finish(True)

    def working_(self, sender):
        self.finish(False)

    def timeout_(self, timer):
        self.finish(None)

    @objc.python_method
    def finish(self, answer):
        if self.done:
            return
        self.done = True
        self.timer.invalidate()
        self.panel.orderOut_(None)
        _open.pop(id(self), None)
        try:
            self.on_answer(answer)
        except Exception as error:
            print("flame: warning callback failed:", error)


def show_warning(message, on_answer):
    """Shows the grumpy flame. on_answer(True) = "Fair", on_answer(False) = "I was working", None = ignored."""
    width = 380
    height = 148
    panel = make_panel(width, height)
    content = panel.contentView()

    handler = WarningHandler.alloc().init()
    handler.panel = panel
    handler.on_answer = on_answer
    handler.done = False

    add_sprite(content, "grumpy", 20, 20, 80, height)
    add_label(content, message, 116, 28, 244, 54, height, 15, weight=NSFontWeightMedium, wrap=True)

    fair = add_button(content, 116, 96, 100, 32, height, handler, "fair:")
    style_button(fair, [("Fair", 13, NSFontWeightMedium)], TEXT, DARK)
    working = add_button(content, 224, 96, 136, 32, height, handler, "working:")
    style_button(working, [("I was working", 13, NSFontWeightRegular)], RAISED, TEXT)

    handler.timer = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
        WARNING_SECONDS, handler, "timeout:", None, False
    )
    _open[id(handler)] = handler
    panel.orderFrontRegardless()

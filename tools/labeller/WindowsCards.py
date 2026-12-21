"""The pop-up cards and dialogs for Windows. Charcoal, plain tkinter."""

import ctypes
import sys
import tkinter as tk
from ctypes import wintypes

from PIL import Image, ImageTk

from tools.labeller import Labeling
from tools.labeller import assets_dir

BG = "#232325"
RAISED = "#313134"
HOVER = "#3c3c40"
LINE = "#424246"
TEXT = "#EDEDEF"
MUTED = "#A1A1A6"
EMBER = "#FF7327"
DARK = "#1C1C1E"
FONT = "Segoe UI"

SCORE_WORDS = ["Scattered", "Drifty", "On and off", "Focused", "Locked in"]
PHONE_WORDS = ["No", "Once", "A few times"]

CHECK_IN_SECONDS = 60
WARNING_SECONDS = 25

GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
GA_ROOT = 2


def make_dpi_aware():
    """Call before the first tk window, so cards are sharp and sized right on high-DPI screens."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


class Popups:
    def __init__(self, root):
        self.root = root
        self.scale = max(1.0, root.winfo_fpixels("1i") / 96.0)
        self.checkin_answer = None
        self.open_cards = []

    def px(self, number):
        return int(round(number * self.scale))

    def work_area(self):
        """(left, top, right, bottom) of the screen without the taskbar."""
        try:
            rect = wintypes.RECT()
            ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0)
            return rect.left, rect.top, rect.right, rect.bottom
        except Exception:
            return 0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight() - self.px(48)

    def make_card(self, width, height):
        """A charcoal card in the bottom right corner that never steals focus."""
        win = tk.Toplevel(self.root)
        win.withdraw()
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=BG, highlightthickness=1, highlightbackground=LINE)
        w, h = self.px(width), self.px(height)
        left, top, right, bottom = self.work_area()
        win.geometry(str(w) + "x" + str(h) + "+" + str(right - w - self.px(16)) + "+" + str(bottom - h - self.px(16)))
        win.update_idletasks()
        self.no_activate(win)
        win.deiconify()
        return win

    def no_activate(self, win):
        if sys.platform != "win32":
            return
        try:
            user32 = ctypes.windll.user32
            hwnd = user32.GetAncestor(win.winfo_id(), GA_ROOT)
            style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)
            try:
                value = ctypes.c_int(2)
                ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(value), 4)
            except Exception:
                pass
        except Exception:
            pass

    def sprite(self, parent, name, size):
        """An animated sprite. Frames are scaled with nearest-neighbour so the pixels stay sharp."""
        gif = Image.open(assets_dir() / (name + ".gif"))
        frames, delays = [], []
        for index in range(getattr(gif, "n_frames", 1)):
            gif.seek(index)
            frame = gif.convert("RGB").resize((size, size), Image.NEAREST)
            frames.append(ImageTk.PhotoImage(frame))
            delays.append(max(40, gif.info.get("duration", 70)))
        label = tk.Label(parent, image=frames[0], bg=BG, bd=0)
        label.frames = frames

        def step(i):
            if not label.winfo_exists():
                return
            label.configure(image=frames[i])
            label.after(delays[i], step, (i + 1) % len(frames))

        step(0)
        return label

    def text(self, parent, words, size=11, color=TEXT, bold=False):
        weight = "bold" if bold else "normal"
        return tk.Label(parent, text=words, bg=BG, fg=color, font=(FONT, size, weight),
                        wraplength=self.px(300), justify="center")

    def button(self, parent, words, command, small=""):
        """A label that acts like a button (so its colours work the same on every Windows)."""
        label = tk.Label(parent, text=words + ("\n" + small if small else ""), bg=RAISED, fg=TEXT,
                         font=(FONT, 11), cursor="hand2", pady=self.px(6))
        label.bind("<Button-1>", lambda event: command())
        label.bind("<Enter>", lambda event: label.configure(bg=label.hover_color))
        label.bind("<Leave>", lambda event: label.configure(bg=label.base_color))
        label.base_color = RAISED
        label.hover_color = HOVER
        return label

    def paint(self, button, background, foreground):
        button.base_color = background
        button.hover_color = background if background == EMBER else HOVER
        button.configure(bg=background, fg=foreground)

    def show_checkin(self, span_text, on_done, minutes=15, activity=None):
        card = self.make_card(340, 510)
        state = {"score": None, "phone": None, "activity": activity, "done": False}
        self.open_cards.append(card)

        def finish(kind):
            if state["done"]:
                return
            state["done"] = True
            self.checkin_answer = None
            card.destroy()
            if card in self.open_cards:
                self.open_cards.remove(card)
            on_done(kind, state["score"], state["phone"], state["activity"])

        def answer(choice):
            if choice == 0:
                finish("skipped")
            else:
                state["score"] = choice
                finish("saved")

        self.checkin_answer = answer

        pad = self.px(14)
        self.sprite(card, "check_in", self.px(80)).pack(pady=(pad, 4))
        self.text(card, "How focused were you?", 14, TEXT, True).pack()
        self.text(card, span_text, 10, MUTED).pack(pady=(2, pad))

        score_row = tk.Frame(card, bg=BG)
        score_row.pack(padx=pad, fill="x")
        score_buttons = {}
        phone_buttons = {}
        activity_buttons = {}
        save = None

        def refresh():
            for number, button in score_buttons.items():
                if number == state["score"]:
                    self.paint(button, EMBER, DARK)
                else:
                    self.paint(button, RAISED, TEXT)
            for index, button in phone_buttons.items():
                if index == state["phone"]:
                    self.paint(button, EMBER, DARK)
                else:
                    self.paint(button, RAISED, TEXT)
            for name, button in activity_buttons.items():
                if name == state["activity"]:
                    self.paint(button, EMBER, DARK)
                else:
                    self.paint(button, RAISED, TEXT)
            if state["score"] is None:
                self.paint(save, RAISED, MUTED)
            else:
                self.paint(save, TEXT, DARK)

        def pick_score(number):
            state["score"] = number
            refresh()

        def pick_phone(index):
            state["phone"] = None if state["phone"] == index else index
            refresh()

        for number in range(1, 6):
            button = self.button(score_row, str(number), lambda n=number: pick_score(n), SCORE_WORDS[number - 1])
            button.configure(font=(FONT, 12), width=5)
            button.grid(row=0, column=number - 1, padx=2, sticky="ew")
            score_row.grid_columnconfigure(number - 1, weight=1)
            score_buttons[number] = button

        self.text(card, Labeling.phone_question(minutes), 10, MUTED).pack(pady=(pad, 6), padx=pad)
        phone_row = tk.Frame(card, bg=BG)
        phone_row.pack(padx=pad, fill="x")
        for index in range(3):
            button = self.button(phone_row, PHONE_WORDS[index], lambda i=index: pick_phone(i))
            button.grid(row=0, column=index, padx=2, sticky="ew")
            phone_row.grid_columnconfigure(index, weight=1)
            phone_buttons[index] = button

        def pick_activity(name):
            state["activity"] = None if state["activity"] == name else name
            refresh()

        self.text(card, "What were you mostly doing?", 10, MUTED).pack(pady=(pad, 6), padx=pad)
        activity_grid = tk.Frame(card, bg=BG)
        activity_grid.pack(padx=pad, fill="x")
        for index, name in enumerate(Labeling.ACTIVITIES):
            row, column = divmod(index, 4)
            button = self.button(activity_grid, Labeling.activity_label(name), lambda n=name: pick_activity(n))
            button.configure(font=(FONT, 10))
            button.grid(row=row, column=column, padx=2, pady=2, sticky="ew")
            activity_grid.grid_columnconfigure(column, weight=1, uniform="activity")
            activity_buttons[name] = button

        bottom = tk.Frame(card, bg=BG)
        bottom.pack(padx=pad, pady=pad, fill="x", side="bottom")
        skip = self.button(bottom, "Skip", lambda: finish("skipped"))
        skip.pack(side="left", expand=True, fill="x", padx=2)
        save = self.button(bottom, "Save", lambda: state["score"] is not None and finish("saved"))
        save.pack(side="left", expand=True, fill="x", padx=2)
        refresh()
        card.after(CHECK_IN_SECONDS * 1000, lambda: finish("timeout"))

    def show_warning(self, message, on_answer):
        card = self.make_card(340, 330)
        state = {"done": False}
        self.open_cards.append(card)

        def finish(answer):
            if state["done"]:
                return
            state["done"] = True
            card.destroy()
            if card in self.open_cards:
                self.open_cards.remove(card)
            on_answer(answer)

        pad = self.px(14)
        self.sprite(card, "grumpy", self.px(100)).pack(pady=(pad, 4))
        self.text(card, message, 13, TEXT, True).pack(padx=pad, pady=(4, pad))
        row = tk.Frame(card, bg=BG)
        row.pack(padx=pad, fill="x")
        fair = self.button(row, "Fair", lambda: finish(True))
        fair.grid(row=0, column=0, padx=2, sticky="ew")
        working = self.button(row, "I was working", lambda: finish(False))
        working.grid(row=0, column=1, padx=2, sticky="ew")
        row.grid_columnconfigure(0, weight=1)
        row.grid_columnconfigure(1, weight=1)
        card.after(WARNING_SECONDS * 1000, lambda: finish(None))

    def dialog(self, title, message, ok, cancel, ask=False):
        """Modal charcoal dialog. Returns True/False, or the typed text when ask=True."""
        win = tk.Toplevel(self.root)
        win.title(title)
        win.configure(bg=BG)
        win.attributes("-topmost", True)
        win.resizable(False, False)
        result = {"value": False}
        pad = self.px(18)
        tk.Label(win, text=message, bg=BG, fg=TEXT, font=(FONT, 11), justify="left",
                 wraplength=self.px(420)).pack(padx=pad, pady=pad)
        entry = None
        if ask:
            entry = tk.Entry(win, bg=RAISED, fg=TEXT, insertbackground=TEXT, relief="flat",
                             font=(FONT, 12), width=26)
            entry.pack(padx=pad, pady=(0, pad), ipady=4)
            entry.focus_set()

        def close(value):
            result["value"] = (entry.get() if ask else value)
            win.destroy()

        row = tk.Frame(win, bg=BG)
        row.pack(padx=pad, pady=(0, pad), fill="x")
        if cancel:
            self.button(row, cancel, lambda: close(False)).pack(side="left", expand=True, fill="x", padx=2)
        self.button(row, ok, lambda: close(True)).pack(side="left", expand=True, fill="x", padx=2)
        win.protocol("WM_DELETE_WINDOW", lambda: close(False))
        win.update_idletasks()
        x = (win.winfo_screenwidth() - win.winfo_width()) // 2
        y = (win.winfo_screenheight() - win.winfo_height()) // 3
        win.geometry("+" + str(x) + "+" + str(y))
        win.grab_set()
        self.root.wait_window(win)
        return result["value"]

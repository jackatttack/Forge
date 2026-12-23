"""The native parts of the forge line: the bar under the page and the note sheet.

Role: ui · Part of: anvil/run_line

    fit_bar(landing)              put the bar under the Run page. True when it is there
    set_bar(landing, bar)         what it offers now, or None for no bar
    type_text(landing, ...)       Landing.type_text, on a sheet in these colours

landing.py calls these, and shows its older page or sheet if one of them fails.

The bar is native because the page cannot be trusted to hold it. Pythonista's web view
may draw a page wrongly after a resize, and the keyboard is a resize: a bar pinned
inside the page was simply not drawn afterwards. Outside the page nothing can cover it.
"""

import time
from types import SimpleNamespace

import ui

from editorkit.native.composer import Composer
from editorkit.windows import look
from editorkit.windows.window import _app

from .run_line import CARD, GROUND, HAIR, HOT, QUIET, RAISED, WORDS


# ---- Settings (editable) -----------------------------------------------

BUTTON_HEIGHT, GAP, EDGE = 48, 9, 14
FOOT = 22                          # clear of the window's resize corner
A_ROW = 3                          # smaller buttons in a row, when More is open
FONT, SMALL_FONT = ('<system-bold>', 17), ('<system-bold>', 14)
MAIN_SHARE = 1.8                   # how much wider the next step is than the others

HEAD, BACK_WIDTH = 56, 92          # the note sheet's top row
QUESTION_FONT, TYPING_FONT = ('<system-bold>', 19), ('<system>', 18)
MOST_QUESTION = 78                 # points: about three lines
INK = '#1a1108'                    # words on an orange button


# ---- The bar -----------------------------------------------------------

def even_row(count):
    """Buttons in a row so that none is left alone: four make two and two."""
    rows = max(1, -(-count // A_ROW))
    return max(1, -(-count // rows))


class Bar(ui.View):
    """Rows of buttons. offer() changes them, wanted_height() says how tall it is."""

    def __init__(self, picked):
        self.picked = picked
        self.rows, self.shown = [], None
        self.background_color = CARD
        self.edge = ui.View()
        self.edge.background_color = HAIR
        self.add_subview(self.edge)

    def offer(self, bar):
        """bar is run_line's: small, main, extra and colour. None empties it."""
        if bar == self.shown:
            return
        self.shown = bar
        for row in self.rows:
            for button, _share in row:
                self.remove_subview(button)
        self.rows = []
        if bar is not None:
            extra = list(bar.extra)
            across = even_row(len(extra))
            self.rows = [[(self.make(label, item, RAISED, WORDS, SMALL_FONT), 1)
                          for label, item in extra[at:at + across]]
                         for at in range(0, len(extra), across)]
            last = [(self.make(label, item, RAISED, WORDS, FONT), 1)
                    for label, item in bar.small]
            if bar.main:
                last.append((self.make(bar.main[0], bar.main[1], bar.colour, INK, FONT),
                             MAIN_SHARE))
            self.rows.append(last)
        self.hidden = not self.rows
        self.layout()

    def make(self, label, item, colour, words, font):
        button = ui.Button(title=label, font=font)
        button.background_color, button.tint_color = colour, words
        button.corner_radius = 12
        button.action = lambda sender: self.picked(item)
        self.add_subview(button)
        return button

    def wanted_height(self):
        if not self.rows:
            return 0
        return 12 + len(self.rows) * (BUTTON_HEIGHT + GAP) - GAP + FOOT

    def layout(self):
        self.edge.frame = (0, 0, self.width, 1)
        y = 12
        for row in self.rows:
            room = max(0, self.width - 2 * EDGE - GAP * (len(row) - 1))
            whole, x = float(sum(share for _button, share in row)), EDGE
            for button, share in row:
                width = room * share / whole
                button.frame = (x, y, width, BUTTON_HEIGHT)
                x += width + GAP
            y += BUTTON_HEIGHT + GAP


class PageWithBar(ui.View):
    """Anvil's Run page with the bar beneath it, as one page of the window."""

    page_margin = 0

    def __init__(self, board, picked):
        self.board, self.bar = board, Bar(picked)
        self.background_color = GROUND

    def adopt(self):
        """Take the page in, once the window has let go of it."""
        self.add_subview(self.board)
        self.add_subview(self.bar)
        self.layout()

    def offer(self, bar):
        self.bar.offer(bar)
        self.layout()

    def layout(self):
        tall = min(self.bar.wanted_height(), self.height)
        self.board.frame = (0, 0, self.width, self.height - tall)
        self.bar.frame = (0, self.height - tall, self.width, tall)

    def tick(self, now):
        self.board.tick(now)                    # the window ticks only its own pages


def holder_of(landing):
    """The page with the bar, when it is around the board that is showing now."""
    holder = getattr(landing, 'line_holder', None)
    return holder if holder is not None and holder.board is landing.board else None


@_app.on_main
def fit_bar(landing):
    if landing is None or landing.window is None or landing.board is None:
        return False
    if holder_of(landing) is not None:
        return True
    if getattr(landing.window, 'full_sheet', None) is not None:
        return False                            # full screen holds the page itself
    holder = PageWithBar(landing.board, landing.picked)
    swap(landing.window, landing.board, holder)
    holder.adopt()
    landing.line_holder = holder
    return True


def swap(window, old, new):
    """The window's Run page becomes new, wherever the window is just now."""
    window.set_page_content('Run', new)
    panel = getattr(window, 'panel', None)
    if panel is not None and getattr(panel, 'page_view', None) is old:
        panel.show_page(new)                    # pinned or hidden: not done by itself


@_app.on_main
def set_bar(landing, bar):
    holder = holder_of(landing)
    if holder is not None:
        holder.offer(bar)


# ---- The note sheet ----------------------------------------------------

def our_palette(window):
    """The editor's palette with these colours over it, as tiles expect one."""
    base = getattr(window, 'palette', None) or look.palette()
    return look.with_colours(base, dict(
        background=CARD, panel=GROUND, text=WORDS, dim=QUIET, accent=HOT, edge=HAIR,
        on_accent=INK))


class NoteSheet(ui.View):
    """Back, what the words are for, then EditorKit's own composer."""

    def __init__(self, composer, title, question, go_back):
        self.composer, self.has_question = composer, bool(question)
        self.background_color = GROUND
        self.back = ui.Button(title='‹ Back', font=FONT)
        self.back.background_color, self.back.tint_color = RAISED, HOT
        self.back.corner_radius = 12
        self.back.action = lambda sender: go_back()
        self.title = ui.Label(text=title, font=FONT, text_color=QUIET,
                              alignment=ui.ALIGN_RIGHT)
        self.question = ui.Label(text=question or '', font=QUESTION_FONT,
                                 text_color=WORDS, number_of_lines=3)
        for view in (self.back, self.title, self.question, composer):
            self.add_subview(view)
        composer.on_height = lambda height: self.layout()

    def layout(self):
        width, y = self.width, HEAD
        self.back.frame = (EDGE, 9, BACK_WIDTH, 40)
        self.title.frame = (EDGE + BACK_WIDTH + GAP, 9,
                            max(0, width - 2 * EDGE - BACK_WIDTH - GAP), 40)
        if self.has_question:
            wide = max(40, width - 2 * EDGE - 4)
            tall = min(MOST_QUESTION, 4 + ui.measure_string(
                self.question.text, max_width=wide, font=QUESTION_FONT)[1])
            self.question.frame = (EDGE + 2, y, wide, tall)
            y += tall + 4
        self.composer.frame = (EDGE - 6, y, max(0, width - 2 * EDGE + 12), min(
            max(0, self.height - y), self.composer.wanted_height(width - 2 * EDGE + 12)))


def type_text(landing, title, on_done, placeholder='Write…', context=None, text='',
              draft_key=None, spellcheck=None, autosave=None):
    """Landing.type_text's sheet: EditorKit's composer, with drafts, autosave and send. Back closes it, and keeps notes as they are typed."""
    from . import landing as window_code

    if landing.typing is not None:
        landing.close_typing()
    question = None if autosave is not None else context
    if question:
        placeholder = 'Type your answer…'       # the question is already above the box
    composer = Composer(
        SimpleNamespace(palette=our_palette(landing.window)), text, placeholder=placeholder,
        on_send=landing.sent, draft_key=draft_key,
        spellcheck=window_code.TYPING_SPELLCHECK if spellcheck is None else spellcheck)
    composer.text_view.font = composer.placeholder.font = TYPING_FONT
    landing.typing = (composer, on_done, autosave)
    landing.autosave_due = time.time() + window_code.AUTOSAVE_SECONDS
    landing.window.show_sheet(NoteSheet(
        composer, 'Saved as you type' if autosave is not None else title, question,
        landing.cancel_typing))
    landing.window.when_still(lambda window: window.focus(composer.text_view))

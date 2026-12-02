"""The op window: one operation's change, pinned beside its file.

Role: present · Part of: anvil/op_window

    from anvil import op_window
    op_window.show(landing, row, stamp, project_root)   # 🔍 Show me on an edit op

Opens the op's file at its first changed line, brings the editor forward and
shows a small window at the top of the code: the op, its WHY and what you can
do, then the change itself (THE CHANGE folds). The changed lines are
selected and the WHY sits as a note on the first.

The window knows the op's state by comparing the file with the op's own
before and after text (STATE_CHECK_SECONDS):

    applied   ⟲ Undo this op     copies REVERT <stamp> / OP: N, starts Forge
    undone    ↻ Redo             reverts the undo run (found in Forge's runs)
    changed   no button          later work sits on top: undo that first

Undo and Redo are Forge runs on purpose: the chat gets a packet for every
change, so the model's picture of the code never drifts from the file.

The window follows its file: while another tab is in front it folds to its
pin; back on the file it opens again (unless you folded it yourself).
Closing it takes its note away. Timed work runs on Anvil's window clock.

Pure parts (tests/smoke_op_window.py): changed_lines, first_change,
file_states, state_of, page_for.
"""
import json
import os
import time
from html import escape

import editorkit as ek
from editorkit import annotations, clip, tabs
from editorkit.web import cards, tiles

from . import items as run_items
from . import page as run_page
from . import renders


# --- Settings ---------------------------------------------------------------

WINDOW_KEY = 'anvil-op'
EMOJI = '🔍'
SIZE = (360, 220)
SHOW_AFTER_SECONDS = 0.4      # after the tab arrives (a window shown with a tab switch vanishes)
GIVE_UP_SECONDS = 4.0         # stop waiting for the file's tab after this
STATE_CHECK_SECONDS = 1.0     # how often the file is compared with the op's states
RUN_LOOKBACK = 40             # recent runs searched for the undo run, for Redo

UNDO = ('undo_op',)
REDO = ('redo_op',)
TOGGLE_DIFF = ('op_diff',)

APPLIED, UNDONE, CHANGED = 'applied', 'undone', 'changed'


# --- What the op changed (pure) ---------------------------------------------

def why_of(row):
    """The op's WHY: line, or ''."""
    directives = (getattr(row, 'parsed_op', None) or {}).get('directives') or {}
    return str(directives.get('WHY') or '').strip()


def changed_lines(before, after):
    """(first, last) lines of after that differ from before, numbered from 1.
    Trims the shared start and end; a pure deletion gives its one line."""
    start = 0
    shortest = min(len(before), len(after))
    while start < shortest and before[start] == after[start]:
        start += 1
    end = 0
    while end < shortest - start and before[-1 - end] == after[-1 - end]:
        end += 1
    first = start + 1
    return first, max(first, len(after) - end)


def file_states(row):
    """(path, before text, after text) for the op's first project text
    file, or None. Another root's files are shown, never opened."""
    for touched in renders.touched_text_files(row):
        if touched.get('root'):
            continue
        return (touched['rel'], str(touched.get('before') or ''),
                str(touched.get('after') or ''))
    return None


def first_change(row):
    """(path, first, last) for the op's first project text file, or None."""
    states = file_states(row)
    if states is None:
        return None
    path, before, after = states
    first, last = changed_lines(before.splitlines(), after.splitlines())
    return path, first, last


def state_of(current, before, after):
    """APPLIED when the file still matches the op's after text, UNDONE when
    it matches its before text, CHANGED otherwise."""
    if current == after:
        return APPLIED
    if current == before:
        return UNDONE
    return CHANGED


def page_for(row, stamp, state=APPLIED, show_diff=True):
    """The window's page: title and target, the WHY, what you can do now,
    then the change itself under a THE CHANGE label that folds."""
    page = cards.Page()
    page.parts.append('<div class="av-page">')
    page.parts.append(
        '<div class="av-verdict-plain"><div class="av-verdict-head">'
        '<span class="av-verdict-words">Op %d · %s</span></div>'
        '<div class="av-verdict-meta">%s  ·  %s</div></div>'
        % (row.number, escape(row.op), escape(row.short_target(70)), escape(stamp or '')))
    why = why_of(row)
    if why:
        page.parts.append('<div class="av-why">%s</div>' % escape(why))
    if state == APPLIED:
        action = run_page.button_html(page, '⟲ Undo this op', UNDO)
    elif state == UNDONE:
        action = ('<div class="av-verdict-meta">Undone in a run of its own.</div>'
                  + run_page.button_html(page, '↻ Redo', REDO))
    else:
        action = ('<div class="av-verdict-meta">This file has changed since this op: '
                  'undo the later work first, newest first.</div>')
    page.parts.append('<div class="av-show">%s</div>' % action)
    page.parts.append(
        '<div class="av-section"%s><span class="av-fold">%s</span>THE CHANGE</div>'
        % (page.go(TOGGLE_DIFF), run_page.UNFOLDED if show_diff else run_page.FOLDED))
    if show_diff:
        context = renders.RenderContext(run_page.open_item, run_page.fold_item, ())
        page.parts.append(renders.edit_html(page, row, getattr(row, 'data', {}), context) or '')
    page.parts.append('</div>')
    return page


def find_undo_run(stamp, number, runs_folder=None, lookback=RUN_LOOKBACK):
    """The stamp of the newest applied run that undid op number of stamp
    (its REVERT says 'Undid op N … of run <stamp>'), or None."""
    folder = runs_folder or run_items.RUNS_FOLDER
    try:
        names = sorted(os.listdir(folder), reverse=True)[:lookback]
    except OSError:
        return None
    marker = 'Undid op %d' % number
    for name in names:
        try:
            with open(os.path.join(folder, name, 'run.json'), encoding='utf-8') as handle:
                run = json.load(handle)
        except (OSError, ValueError):
            continue
        for result in run.get('results') or []:
            message = str((result or {}).get('message') or '')
            if (result.get('status') == 'APPLIED' and message.startswith(marker)
                    and ('of run %s' % stamp) in message):
                return run.get('stamp') or name
    return None


# --- The window -------------------------------------------------------------

def same_file(a, b):
    return bool(a and b) and os.path.realpath(a) == os.path.realpath(b)


class OpWindow(object):
    def __init__(self, landing, row, stamp, project_root):
        self.landing = landing
        self.row = row
        self.stamp = stamp
        self.path, self.before, self.after = file_states(row)
        _, self.first, self.last = first_change(row)
        self.full_path = os.path.join(project_root, self.path)
        self.state = APPLIED
        self.show_diff = True
        self.opened_at = None          # when the file was asked for
        self.seen_at = None            # when its tab was first in front
        self.checked_at = 0.0
        self.arrived = False
        self.folded_by_us = False
        self.noted_line = None

        self.window = ek.Window('Op %d' % row.number, emoji=EMOJI, key=WINDOW_KEY,
                                size=SIZE, home='top_bar', on_close=self.closed)
        self.board = tiles.Cards(self.window, on_pick=self.picked, zoom_key=WINDOW_KEY,
                                 extra_css=run_page.tile_css())
        self.window.add_page('Op', self.board)
        self.timer = landing.window.every(self.tick)

    # Opening ----------------------------------------------------------------

    def open(self):
        self.opened_at = time.time()
        self.landing.opener.go(self.full_path, self.first)
        try:
            self.landing.reveal_editor()
        except Exception:
            pass

    def arrive(self):
        self.arrived = True
        self.state = self.read_state()
        self.draw()
        self.window.show()
        try:
            ek.select(ek.line_range(self.first, self.last))
        except Exception:
            pass
        note = why_of(self.row) or 'Op %d · %s' % (self.row.number, self.row.op)
        if annotations.annotate(self.first, note, 'note'):
            self.noted_line = self.first

    def draw(self):
        self.board.show(page_for(self.row, self.stamp, self.state, self.show_diff),
                        keep_scroll=True)

    # The clock --------------------------------------------------------------

    def on_file(self):
        try:
            return same_file(tabs.current_file(), self.full_path)
        except Exception:
            return False

    def read_state(self):
        try:
            with open(self.full_path, encoding='utf-8') as handle:
                current = handle.read()
        except (OSError, UnicodeDecodeError):
            current = ''
        return state_of(current, self.before, self.after)

    def tick(self, *ignored):
        now = time.time()
        if not self.arrived:
            if self.on_file():
                self.seen_at = self.seen_at or now
                if now - self.seen_at >= SHOW_AFTER_SECONDS:
                    self.arrive()
            elif self.opened_at and now - self.opened_at > GIVE_UP_SECONDS:
                self.stop()
            return
        here = self.on_file()
        folded = self.window.place in ('pin', 'tray', 'tab', 'hidden')
        if not here and not folded:
            self.window.minimise()
            self.folded_by_us = True
        elif here and folded and self.folded_by_us:
            self.window.show()
            self.folded_by_us = False
        if here and now - self.checked_at >= STATE_CHECK_SECONDS:
            self.checked_at = now
            state = self.read_state()
            if state != self.state:
                self.state = state
                self.draw()

    # Taps -------------------------------------------------------------------

    def picked(self, item):
        if not isinstance(item, tuple) or not item:
            return
        if item == UNDO:
            self.run_bundle('ENV: pythonista\nREVERT %s\nOP: %d\n' % (self.stamp, self.row.number),
                            'Undid op %d' % self.row.number)
        elif item == REDO:
            undo_stamp = find_undo_run(self.stamp, self.row.number)
            if undo_stamp is None:
                self.say('No undo run found for op %d in recent runs' % self.row.number)
            else:
                self.run_bundle('ENV: pythonista\nREVERT %s\n' % undo_stamp,
                                'Redid op %d' % self.row.number)
        elif item == TOGGLE_DIFF:
            self.show_diff = not self.show_diff
            self.draw()
        elif item[0] == 'open':
            self.landing.open_file(item[1], item[2])

    def run_bundle(self, text, note):
        """Through Forge, so the change comes back to the chat as a packet;
        quiet, so the editor stays in front while it runs (landing.py)."""
        from . import landing as landing_module
        from . import run_forge
        clip.set_text(text)
        landing_module.quiet_next_run(note)
        run_forge.run_clipboard_bundle(self.say)

    def say(self, text):
        from . import landing as landing_module
        landing_module.say(text)

    # Closing ----------------------------------------------------------------

    def closed(self, *ignored):
        if self.noted_line and self.on_file():
            annotations.remove_annotation(self.noted_line)
        self.noted_line = None
        self.stop()

    def stop(self):
        try:
            self.timer.stop()
        except Exception:
            pass


def show(landing, row, stamp, project_root):
    """Open row's file and the op window beside it. Returns the OpWindow, or
    None when the op changed no project text file."""
    if file_states(row) is None:
        return None
    window = OpWindow(landing, row, stamp, project_root)
    window.open()
    return window
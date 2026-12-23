"""Anvil's window: one editorkit window that shows a Forge run and acts on taps.

Role: present, run · Part of: anvil/window

    from anvil import landing
    landing.show_run(model, items)     # model: Forge's LandingModel; items: items.py

One window (key 'anvil') is kept and reused: a new run redraws its page and
brings it forward. It lands over the console, where a run ends; if the
console cannot take it, it opens over the code.

Pages: Run (page.py), Help (help_page.py, read from Forge by help_data.py:
its ops, docs and the workspace's guides), Aliases (aliases_page.py; read,
checked and written straight to aliases.json by aliases_data.py) and
Projects (projects_page.py: the registered projects and notes left on
them). ◀ in the header goes back from the page opened last. 🕘 in the header swaps the Run page for
Forge's recent runs (runs_page.py, read by history.py); a tap on one shows
it, and ◀ ▶ on the run page step through them too. Toolbox (toolbox_page.py)
is the second tab when editorkit's Toolbox is installed: your tools in your
hub order, and recent scripts.

Board (board.py, board_page.py) is the third tab: everything open across
projects as cards to tick, then copy for the chat or add to the run's reply.

What the bundle asked for (items) shows as Waiting for you. Answers are
saved beside the run as soon as they are given. A single OPEN opens its
file a moment after the landing shows, as EDITOR's quick open always has.

Typing (an ASK's Other, a project note) happens in editorkit's Composer,
shown as a sheet over Anvil's own page, so it stays wherever Anvil is: the
console after a run. Its send button finishes; ↩ in the header closes it
and keeps the draft.

The arrival (verdict pop, growing bars) plays once: ARRIVAL_SECONDS after a
run lands the page is redrawn without it, because a resize builds a fresh
web view that would otherwise play it again.

Rules (library/guides/editorkit.md): card kit only, the clipboard
through editorkit.clip, never ui.delay (timed work runs on the window's
clock), state kept on this object.
"""
import os
import time

import editorkit as ek
from editorkit import clip
from editorkit.web import tiles

from . import items as run_items
from . import page as run_page
from . import run_line
from . import workstation
from . import visual_output
from . import projects as project_data
from . import projects_page
from . import board as board_data
from . import board_page
from . import history as run_history
from . import help_content
from . import help_data
from . import help_page
from . import aliases_data
from . import aliases_page
from . import runs_page
from . import history as run_history
from . import toolbox_entry
from . import toolbox_page


# --- Settings ---------------------------------------------------------------
NO_BUNDLE_NOTE = 'No bundle on the clipboard, so here is the Toolbox. The run is kept in 🕘.'

TITLE = 'Anvil'
EMOJI = '⚒️'
WINDOW_KEY = 'anvil'
FIRST_SIZE = (360, 520)
GONE_PLACES = ('hidden', 'closed')       # Window.place values with nothing on screen
AUTO_OPEN_SECONDS = 1.2                  # the landing shows first, then a lone OPEN opens
ARRIVAL_SECONDS = 1.0                    # then the page is redrawn without its arrival

HISTORY_ICON = '🕘'
HELP_BACK_ICON = '◀'
HELP_ICON = '?'

TYPING_CANCEL_ICON = '↩'
AUTOSAVE_SECONDS = 2.0                   # notes are saved this often while typing
TYPING_SPELLCHECK = True                 # spellcheck and autocorrect start on



def say(words):
    """A short heads-up message; silent where the console module is missing."""
    try:
        import console
        console.hud_alert(words)
    except Exception:
        pass


SETTINGS_ICON = '⚙️'              # the header button for Anvil settings (aliases)
SETTINGS_SIZE = (360, 480)


def show_page(board, page, keep_scroll):
    """board.show(page) in the forge line's colours, keeping the scroll
    position when asked. Falls back to a plain show (back to the top) on an
    editorkit without keep_scroll."""
    if not getattr(page, 'is_forge_line', False):
        run_line.dress(page)
    try:
        board.show(page, keep_scroll=keep_scroll)
    except TypeError:
        board.show(page)


class Landing(object):
    """The Anvil window and the run it is showing."""

    def __init__(self):
        self.window = None
        self.board = None                # the Run page's tile
        self.projects_board = None       # the Projects page's tile
        self.toolbox_board = None        # the Toolbox page's tile (only with Toolbox installed)
        self.toolbox_group = None        # the group shown on the Toolbox page; None: every tool
        self.no_bundle_note = None       # the Toolbox page's note after a no-bundle run
        self.showing_history = False     # 🕘 is on: the Run page lists recent runs
        self.help_board = None           # the Help page's tile
        self.help_view = None            # None: the list; ('op', name) or ('doc', kind, name)
        self.aliases_board = None        # the Aliases page's tile
        self.alias_view = None           # None: the list; else the alias shown
        self.alias_removing = None       # the alias whose 🗑 was tapped once
        self.aliases_path = None         # aliases.json, found once (aliases_data.aliases_path)
        self.opened_tabs = []            # tabs with a page open, oldest first: ◀ goes back from the last
        self.recent_runs = []            # history.recent() summaries for the Runs page
        self.opener = None
        self.model = None
        self.items = []                  # what the bundle asked for (items.py)
        self.answers = {}                # answers so far, by item number
        self.unfolded = set()            # see page.py: sections flipped from their default
        self.arriving = False            # the next draw is a run's first: play the arrival
        self.settle_due = None           # when to redraw without the arrival
        self.open_due = None             # (time, item): a lone OPEN waiting to open
        self.projects = []               # registered projects (projects.py)
        self.chosen_project = None       # id shown on the Projects page; None: the list
        self.typing = None               # (TextBox, on_done) while a text sheet is open
        self.live = None                 # Forge's LiveRun while a run is going
        self.live_version = None         # the LiveRun version last drawn
        self.board_tile = None           # the Board tab's tile
        self.board_cards = []            # board.load_board() cards
        self.board_chosen = []           # keys of ticked cards, in tap order
        self.board_query = ''            # the Board's search words; '' shows everything
        self.board_removing = None       # the card whose 🗑 was tapped once
        self.board_parked_open = False   # the parked group is open
        self.board_open = set()          # projects unfolded on the Board

    # Showing a run
    def show_run(self, model, items=()):
        self.live = None
        self.model = model
        self.items = list(items)
        self.answers = run_items.load_answers(model.stamp)
        self.unfolded = set()
        self.arriving = True
        self.showing_history = False
        if self.window is None or self.window.place in GONE_PLACES:
            self.build_window()
            self.draw(keep_scroll=False)
            self.land()
        else:
            self.draw(keep_scroll=False)
            self.window.show()
        self.settle_due = time.time() + ARRIVAL_SECONDS
        self.plan_auto_open()
        self.refresh_projects()
        self.refresh_runs()
        self.refresh_board()
        # No bundle on the clipboard (Forge run to get to the Toolbox): open
        # on the Toolbox tab with a note, not on a failure.
        no_bundle = self.toolbox_board is not None and run_history.is_no_bundle(model.stamp)
        self.no_bundle_note = NO_BUNDLE_NOTE if no_bundle else None
        self.draw_toolbox()
        toolbox_entry.ensure()
        if no_bundle:
            try:
                self.window.set_page('Toolbox')
            except Exception:
                pass

    # A run still going
    def start_live(self, live):
        """A run has started: show its live page, filled in from live
        (Forge's LiveRun, plain data behind a lock) on the window's clock,
        until show_run replaces it with the finished run."""
        self.close_workstation_reply()
        output = getattr(self, 'visual_output', None)
        if output is not None:
            try:
                output.begin()
            except Exception as error:
                print('Anvil visual output reset:', error)
        self.live = live
        self.live_version = None
        self.showing_history = False
        self.open_due = None
        self.settle_due = None
        if self.typing is not None:
            self.close_typing()
        quiet = quiet_active()
        if self.window is None or self.window.place in GONE_PLACES:
            self.build_window()
            self.draw_live(keep_scroll=False)
            if not quiet:
                self.land()
        else:
            self.draw_live(keep_scroll=False)
            if not quiet:
                self.window.show()

    def follow_live(self):
        if self.showing_history:
            return                       # the run list is up; ◀ Back to run draws the live run
        if self.live.snapshot()['version'] != self.live_version:
            self.draw_live()
        else:
            self.start_clock()      # cheap and guarded: in case a reload lost it

    def draw_live(self, keep_scroll=True):
        snapshot = self.live.snapshot()
        self.live_version = snapshot['version']
        self.offer_bar(None)             # a run still going has no next step yet
        show_page(self.board, run_page.build_live_page(snapshot, self.active_seconds(snapshot)),
                  keep_scroll)
        self.start_clock()

    def active_seconds(self, snapshot):
        """How long the active op has run, timed from when Anvil first saw it
        (its stamp, index and op name together say which op it is)."""
        active = snapshot.get('active')
        if not active:
            self.active_key = None
            return 0.0
        key = (snapshot.get('stamp'), active.get('index'), active.get('op'))
        if key != getattr(self, 'active_key', None):
            self.active_key = key
            self.active_since = time.time()
        return time.time() - self.active_since

    def start_clock(self):
        """Let the page tick the running op's clock itself."""
        try:
            self.board.run(run_page.CLOCK_SCRIPT)
        except Exception:
            pass

    def step_aside(self):
        """Fold away so the built-in landing can show a run's console output."""
        self.live = None
        if self.window is not None and self.window.place not in GONE_PLACES:
            self.window.minimise()

    def build_window(self):
        """Anvil's window: Run and Runs. Forge help opens in a window of its
        own when a help link is tapped (open_help_window); Aliases live in
        ⚙️ Anvil settings (open_settings). Smithy is the way to other tools."""
        self.window = ek.Window(TITLE, emoji=EMOJI, key=WINDOW_KEY, size=FIRST_SIZE)
        run_line.paint(self.window)
        self._folio_reader = None
        self._reply_tile = None
        self.visual_output = None
        try:
            self.visual_output = visual_output.VisualOutput(self)
            if self.live is not None:
                self.visual_output.begin()
        except Exception as error:
            print('Anvil visual output disabled:', error)
        self.board = tiles.Cards(self.window, on_pick=self.picked, zoom_key=WINDOW_KEY,
                                 extra_css=run_page.tile_css())
        self.board.page_margin = 0
        if hasattr(self.board, 'on_field'):
            self.board.on_field(self.field_committed)
        self.window.add_page('Run', self.board)
        self.runs_board = tiles.Cards(self.window, on_pick=self.picked,
                                      zoom_key=WINDOW_KEY + '-runs',
                                      extra_css=run_page.tile_css())
        self.runs_board.page_margin = 0
        self.window.add_page('Runs', self.runs_board)
        self.board_tile = tiles.Cards(self.window, on_pick=self.picked,
                                      zoom_key=WINDOW_KEY + '-board',
                                      extra_css=run_page.tile_css() + board_page.CSS)
        self.board_tile.page_margin = 0
        self.window.add_page('Board', self.board_tile)
        try:
            self.window.set_page('Run')
        except Exception:
            pass

        try:
            from smithy import links as smithy_links
            smithy_links.add_home_button(self.window)
        except Exception:
            # No workspace home to link to: Forge's own help goes here instead.
            self.window.add_button(HELP_ICON, self.open_help, name='help')
        self.window.add_button(SETTINGS_ICON, self.open_settings, name='settings')
        self.opener = ek.Opener(self.window)
        self.window.every(self.tick)
        self.draw_help()
        self.draw_toolbox()
        if self.load_recent_runs():
            self.draw_runs(keep_scroll=False)

    def draw(self, keep_scroll=True):
        """Redraw the Run page: the run list while 🕘 is on, the live run
        while one is going, else the run. A new run passes keep_scroll=False
        and starts at the top; taps keep the page where it was."""
        self.show_history_button()
        if self.showing_history:
            current = self.model.stamp if self.model is not None else None
            self.offer_bar(None)
            show_page(self.board, runs_page.build_runs(self.recent_runs, current), keep_scroll)
            return
        if self.live is not None:
            self.draw_live(keep_scroll)
            return
        if self.model is None:
            return
        output = getattr(self, 'visual_output', None)
        live_windows = ()
        if output is not None:
            try:
                output.discover(self.model.stamp)
                live_windows = output.run_windows
            except Exception as error:
                print('Anvil window discovery:', error)
        show_page(self.board, self.build_run_page(live_windows), keep_scroll)
        self.arriving = False
        if output is not None:
            try:
                output.prepare()
                output.replay(self.board)
            except Exception as error:
                print('Anvil inline previews:', error)

    def build_run_page(self, live_windows=()):
        """The finished run as the forge line (run_line.py). If that cannot
        draw this run, the older page (page.py) does, so a run is never lost
        to how it looks."""
        given = dict(arriving=self.arriving, items=self.items, answers=self.answers,
                     history=self.history_around(), live_windows=live_windows)
        try:
            native_bar = self.fit_bar()
            page = run_line.build_page(self.model, self.unfolded,
                                       native_bar=native_bar, **given)
            page.section()                   # fails here, not while it is shown
            if native_bar and not self.offer_bar(page.bar):
                page = run_line.build_page(self.model, self.unfolded, **given)
            return page
        except Exception as error:
            print('Anvil drew this run on its older page: %r' % error)
            self.offer_bar(None)
            return run_page.build_page(self.model, self.unfolded, **given)

    def fit_bar(self):
        """Put the native bar under the Run page. False when it cannot be there;
        the page then draws its own."""
        try:
            from . import run_line_native
            return run_line_native.fit_bar(self)
        except Exception as error:
            print('Anvil has no native bar here: %r' % error)
            return False

    def offer_bar(self, bar):
        """What the native bar offers now; None empties it. False when there is
        no native bar to offer it."""
        try:
            from . import run_line_native
            if run_line_native.holder_of(self) is None:
                return False
            run_line_native.set_bar(self, bar)
            return True
        except Exception as error:
            print('Anvil could not change its bar: %r' % error)
            return False

    def show_history_button(self):
        """Runs is a tab now (2026-12-02): there is no 🕘 button to light."""
        return

    def toggle_history(self, *ignored):
        """◀ Back to run on the Runs tab: go to the Run tab. (Runs has been
        its own tab since 2026-12-02; this name stays for the tap item.)"""
        self.showing_history = False
        try:
            self.window.set_page('Run')
        except Exception:
            pass

    def land(self):
        """A new window goes to the console when it can, else over the code."""
        if self.window.can_use_console():
            self.window.to_console()
        if self.window.place in GONE_PLACES:
            self.window.show()

    # A lone OPEN opens by itself
    def plan_auto_open(self):
        """One OPEN in the bundle opens after the landing shows, as long as
        nothing is waiting for an answer: opening a file puts the console,
        and Anvil with it, away. Several OPENs, or one beside questions and
        checks, stay as rows to tap. A skipped OPEN never opens."""
        wanted = [item for item in self.items
                  if item.get('kind') == 'open' and not item.get('skipped')]
        self.open_due = None
        if len(wanted) == 1 and not run_items.answerable(self.items):
            self.open_due = (time.time() + AUTO_OPEN_SECONDS, wanted[0])

    def tick(self, now=None):
        """The window's clock: saves text being typed that asked for it,
        follows a live run, settles the arrival, then opens a lone OPEN
        when it is due."""
        self.autosave_typing()
        if self.live is not None:
            self.follow_live()
        if self.settle_due is not None and time.time() >= self.settle_due:
            self.settle_due = None
            self.draw()
        if self.open_due is None or time.time() < self.open_due[0]:
            return
        item = self.open_due[1]
        self.open_due = None
        try:
            import console
            console.hide_output()
        except Exception:
            pass
        self.open_file(item['path'], item.get('target_line'))

    # Taps
    def open_workstation_folio(self, path=None):
        """Keep file preview failures separate from the Forge landing."""
        try:
            reader = workstation.open_folio(self, path)
            if self.window.place == 'console':
                if reader.window.can_use_console():
                    if hasattr(reader.window, 'when_still'):
                        reader.window.when_still(
                            lambda window: window.to_console())
                    else:
                        reader.window.to_console()
        except Exception as error:
            print('Anvil Folio:', repr(error))
            say('Folio: %s' % error)

    def show_workstation_reply(self):
        """Edit the current run's actual answers in a dedicated sheet."""
        if self.model is None:
            return
        try:
            tile = tiles.Cards(
                self.window, on_pick=self.reply_picked,
                extra_css=run_page.tile_css())
            tile.page_margin = 0
            self._reply_stamp = self.model.stamp
            self._reply_raw = False
            self._reply_unfolded = set()
            self._reply_tile = tile
            stamp = self._reply_stamp

            def committed(key, text, how):
                if (self._reply_tile is tile
                        and self.model is not None
                        and self.model.stamp == stamp):
                    self.reply_field(key, text, how)

            tile.on_field(committed)
            self.draw_workstation_reply(keep_scroll=False)
            self.window.show_sheet(tile)
        except Exception as error:
            self._reply_tile = None
            print('Anvil reply editor:', repr(error))
            say('Reply unavailable. Your answers are still on Run.')

    def draw_workstation_reply(self, keep_scroll=True):
        from editorkit.web import cards
        tile = getattr(self, '_reply_tile', None)
        if tile is None or self.model is None:
            return
        if self.model.stamp != self._reply_stamp:
            self.close_workstation_reply()
            return
        if self._reply_raw:
            raw = run_items.reply_text(
                self.model.stamp, self.items, self.answers)
            page = workstation.raw_reply_page(
                cards.Page(), self.model.stamp, raw)
        else:
            page = workstation.editable_reply(
                cards.Page(), self.model.stamp,
                self.items, self.answers,
                self._reply_unfolded, run_page, run_items)
        show_page(tile, page, keep_scroll)
        output = getattr(self, 'visual_output', None)
        if output is not None and not self._reply_raw:
            try:
                output.prepare()
                output.replay(tile)
            except Exception as error:
                print('Anvil reply previews:', error)

    def reply_field(self, key, text, how):
        """Let live notes save without disturbing the keyboard."""
        self.field_committed(key, text, how)
        if key == run_page.NOTES_FIELD:
            return
        if how != 'typing':
            number = run_page.ask_number(key)
            if number is not None:
                self._reply_unfolded.discard(('ask', number))
            self.draw_workstation_reply()

    def reply_picked(self, item):
        """Reply actions operate on the same answer store as Run."""
        if not isinstance(item, tuple) or not item:
            return
        if (self.model is None
                or getattr(self, '_reply_tile', None) is None
                or self.model.stamp != self._reply_stamp):
            self.close_workstation_reply()
            return
        action = item[0]
        if action == 'workstation_back':
            self.close_workstation_reply()
            self.draw(keep_scroll=True)
            return
        if action == 'reply_raw':
            self._reply_raw = True
            self.draw_workstation_reply(keep_scroll=False)
            return
        if action == 'reply_edit':
            self._reply_raw = False
            self.draw_workstation_reply(keep_scroll=False)
            return
        if action == 'fold':
            self._reply_unfolded ^= {item[1]}
            self.draw_workstation_reply()
            return
        if action in ('copy_reply', 'copy_packet'):
            self.picked(item)
            return
        if action in ('check', 'check_couldnt', 'answer',
                      'pick', 'board_reply_clear'):
            self.picked(item)
            if action == 'answer':
                self._reply_unfolded.discard(('ask', item[1]))
            self.draw_workstation_reply()
            return
        self.picked(item)

    def close_workstation_reply(self):
        tile = getattr(self, '_reply_tile', None)
        if tile is not None and self.window is not None:
            if self.window.sheet is tile:
                self.window.close_sheet()
        self._reply_tile = None
    def picked(self, item):
        if not isinstance(item, tuple) or not item:
            return
        action = item[0]
        if action in ('aw_windows', 'aw_windows_refresh',
                      'aw_windows_close', 'aw_window'):
            output = getattr(self, 'visual_output', None)
            if output is None:
                say('Window tools unavailable')
                return
            try:
                if action == 'aw_windows_close':
                    output.close_windows()
                elif action == 'aw_window':
                    if not output.activate(item[1]):
                        say('That window has closed')
                        if self.window.sheet is output.window_tile:
                            output.show_windows()
                else:
                    output.show_windows()
            except Exception as error:
                print('Anvil windows:', repr(error))
                say('Could not open that window')
        elif action == 'folio_home':
            self.open_workstation_folio()
        elif action == 'folio_path':
            self.open_workstation_folio(item[1])
        elif action == 'workstation_reply':
            self.show_workstation_reply()
        elif action == 'workstation_back':
            self.close_workstation_reply()
        elif action == 'fold':
            self.unfolded ^= {item[1]}
            self.draw()
        elif action == 'copy_packet':
            self.copy(self.model.packet, 'Packet copied', 'No packet stored for this run')
        elif action == 'copy_reply':
            self.copy_reply()
        elif action == 'notes':
            self.edit_notes()
        elif action == 'copy_diff':
            self.copy('ENV: pythonista\nDIFF %s' % self.model.stamp, 'DIFF bundle copied')
        elif action == 'run_forge':
            from . import run_forge
            run_forge.run_clipboard_bundle(say)

        elif action == 'open':
            self.open_file(item[1], item[2])
        elif action == 'answer':
            self.choose_answer(item[1], item[2])
        elif action == 'answer_other':
            self.ask_other(item[1])
        elif action == 'check':
            self.toggle_check(item[1])
        elif action == 'project':
            self.chosen_project = item[1]
            self.draw_projects()
        elif action == 'projects_back':
            self.chosen_project = None
            self.draw_projects()
        elif action == 'add_note':
            self.ask_note(item[1])
        elif action == 'history':
            self.show_stored(item[1])
        elif action == 'runs_refresh':
            self.refresh_runs()
        elif action == 'history_close':
            self.toggle_history()
        elif action == 'help_op':
            self.help_parent = self.help_section_view()
            self.help_view = ('op', item[1])
            self.note_opened('Help')
            self.draw_help()
        elif action == 'help_doc':
            self.help_parent = self.help_section_view()
            self.help_view = ('doc', item[1], item[2])
            self.note_opened('Help')
            self.draw_help()
        elif action == 'help_section':
            self.help_parent = None
            self.help_view = ('section', item[1])
            self.note_opened('Help')
            self.draw_help()
        elif action == 'help_lesson':
            self.open_help_lesson(item[1])
        elif action == 'help_back':
            self.step_help_back()
            if self.help_view is None:
                self.close_help()
            else:
                self.draw_help()
        elif action == 'alias':
            self.open_alias(item[1])
        elif action == 'alias_new':
            self.new_alias()
        elif action == 'alias_field':
            self.edit_alias_field(item[1], item[2])
        elif action == 'alias_copy':
            self.copy(item[1], 'Copied "%s": run Forge with it' % item[1])
        elif action == 'alias_args':
            self.ask_alias_args(item[1])
        elif action == 'alias_remove':
            self.remove_alias(item[1])
        elif action == 'aliases_refresh':
            self.draw_aliases(keep_scroll=True)
        elif action == 'alias_back':
            self.close_alias()
        elif action == 'copy_text':
            self.copy(item[1], item[2])
        elif action == 'run_text':
            self.copy(item[1], 'Bundle copied: running Forge')
            from . import run_forge
            run_forge.run_clipboard_bundle(say)
        elif action == 'copy_revert':
            self.copy('ENV: pythonista\nREVERT %s\n' % self.model.stamp,
                      'REVERT bundle copied: run Forge to undo %s' % self.model.stamp)
        elif action == 'copy_carry_on':
            command = run_page.carry_on_command(self.model)
            self.copy(command and 'ENV: pythonista\n%s\n' % command,
                      'Bundle copied: run Forge to carry on', 'Nothing to carry on')
        elif action == 'show_op':
            self.show_op(item[1])
        elif action == 'copy_file':
            self.copy_file(item[1])
        elif action == 'pick':
            self.toggle_pick(item[1], item[2])
        elif action == 'check_couldnt':
            self.set_check_couldnt(item[1])
        elif action == 'board_toggle':
            self.board_toggle(item[1])
        elif action == 'board_copy':
            self.board_copy()
        elif action == 'board_reply':
            self.board_to_reply()
        elif action == 'board_reply_clear':
            self.board_reply_clear()
        elif action == 'board_clear':
            self.board_chosen = []
            self.draw_board()
        elif action == 'board_search':
            self.board_search()
        elif action == 'board_search_clear':
            self.board_query = ''
            self.draw_board(keep_scroll=False)
        elif action == 'board_add':
            self.board_add(item[1] if len(item) > 1 else None)
        elif action == 'board_project':
            self.board_open ^= {item[1]}
            self.draw_board()
        elif action == 'board_remove':
            self.board_remove(item[1])
        elif action == 'board_refresh':
            self.refresh_board(keep_scroll=True)
        elif action == 'board_fold':
            self.board_parked_open = not self.board_parked_open
            self.draw_board()
        elif action == 'run_file':
            # Through Forge, so the run comes back as a packet like any other.
            self.copy('ENV: pythonista\nRUN %s\n' % item[1], 'RUN bundle copied')
            from . import run_forge
            run_forge.run_clipboard_bundle(say)

    def copy(self, text, done, nothing='Nothing to copy'):
        if not text:
            say(nothing)
            return
        clip.set_text(text)
        say(done)

    def show_run_quietly(self, model, items, note):
        """A run started from the op window (undo, redo): record it as usual,
        but keep Anvil folded and the editor in front, and say note. A run
        that was not clean shows normally: that needs a look."""
        self.show_run(model, items)
        if model.verdict[1] != 'success':
            return
        if self.window is not None and self.window.place not in GONE_PLACES:
            self.window.minimise()
        self.reveal_editor()
        say(note)

    def show_op(self, number):
        """🔍 Show me: the op window beside the op's file (op_window.py)."""
        if not self.model or not 1 <= number <= len(self.model.rows):
            return
        from . import op_window
        try:
            shown = op_window.show(self, self.model.rows[number - 1],
                                   self.model.stamp, self.model.project_root)
        except Exception as error:
            say('Show me did not open: %s' % error)
            return
        if shown is None:
            say('Op %d changed no project file to show' % number)

    def copy_file(self, path):
        """Copy a touched file's whole text (project-relative path)."""
        import os
        full = os.path.join(self.model.project_root or '', path)
        try:
            with open(full, encoding='utf-8') as handle:
                text = handle.read()
        except (OSError, UnicodeDecodeError) as error:
            say('Could not read %s: %s' % (path, error))
            return
        self.copy(text, 'Copied %s (%d lines)' % (os.path.basename(path), text.count('\n') + 1))

    def copy_reply(self):
        if not self.model.packet:
            say('No packet stored for this run')
            return
        reply = run_items.reply_text(self.model.stamp, self.items, self.answers)
        self.copy(self.model.packet.rstrip('\n') + '\n\n' + reply + '\n',
                  'Packet with reply copied')

    def open_file(self, path, line):
        full_path = os.path.join(self.model.project_root, path)
        if not os.path.isfile(full_path):
            say('File is no longer there')
            return
        if self._open_in_code(full_path, line):
            return
        self.opener.go(full_path, line or 1)

    def _open_in_code(self, full_path, line=None):
        """Open full_path in Code via smithy.links (launching Code if not running)."""
        try:
            from smithy import links as smithy_links
            if smithy_links.call('open_file', full_path, line):
                return True
        except Exception:
            pass
        try:
            import sys
            docs = os.path.expanduser('~/Documents')
            if docs not in sys.path:
                sys.path.insert(0, docs)
            from projects.ide import ide_app
            return bool(ide_app.open_in_ide(full_path, line))
        except Exception:
            return False

    def open_toolbox(self, *ignored):
        try:
            from editorkit_toolbox import hub
            hub.open_hub()
        except Exception as error:
            say('Toolbox did not open: %s' % error)

    # Toolbox tab
    def draw_toolbox(self):
        """Redraw the Toolbox page (recent scripts change between runs). A
        Toolbox problem never stops a run from showing."""
        if self.toolbox_board is None:
            return
        try:
            page = toolbox_page.build_page(self.toolbox_group)
            if self.no_bundle_note and hasattr(page, 'parts'):
                page.parts.insert(0, '<div class="ek-note" style="margin:4px 0 10px">%s</div>'
                                  % self.no_bundle_note)
            self.toolbox_board.show(page)
        except Exception as error:
            print('[anvil] toolbox page unavailable: %s' % error)

    def toolbox_picked(self, item):
        """A tap on the Toolbox page: a tool opens its own window, a group
        shows its tools, a recent script opens (📜: in a script window).
        Anything else (ℹ️ About, ⚙️ Settings) opens the hub itself."""
        try:
            from editorkit_toolbox import search
            if isinstance(item, search.ViewHit):
                from editorkit_toolbox import scriptview
                scriptview.open_script_window(item.hit.path, item.hit.line)
                self.reveal_editor()
                return
            kind, thing = item
            if kind in ('group', 'back'):
                self.toolbox_group = thing if kind == 'group' else None
                self.draw_toolbox()
            elif kind == 'file':
                ek.open_file(thing)
                self.reveal_editor()
            elif kind == 'tool' and thing.get('open') is not None:
                thing['open']()
                self.reveal_editor()
            elif kind == 'tool':
                say('%s could not load: see it in the Toolbox hub' % thing['name'])
            else:
                self.open_toolbox()
        except Exception as error:
            say('Toolbox: %s' % error)

    def reveal_editor(self):
        """Slide the console away, so what just opened over the code shows
        while Anvil stays in the console. Never raises."""
        try:
            from editorkit_toolbox import scriptops
            scriptops.bring_editor_forward()
        except Exception:
            pass

    # Answers
    def answer_value(self, number):
        return (self.answers.get(str(number)) or {}).get('value')

    def set_answer(self, number, value):
        """Record an answer, save it beside the run at once, and redraw."""
        self.answers[str(number)] = {'value': value}
        self.unfolded.discard(('ask', number))
        self.unfolded.discard(('ask', str(number)))
        run_items.save_answers(self.model.stamp, self.answers)
        self.draw()

    def field_committed(self, key, text, how):
        """A field on the Run page sent its text (editorkit.web.fields).
        Notes save quietly with no redraw, so the keyboard stays up. A typed
        answer saves once typing is done (Return or leaving the field),
        beside any chosen option, then the page redraws and it folds."""
        if self.model is None:
            return
        from . import page as page_parts
        if key == page_parts.NOTES_FIELD:
            self.save_notes(self.model.stamp, text)
            return
        number = page_parts.ask_number(key)
        if number is None or how == 'typing':
            return
        item = self.item_numbered(number)
        if item is None:
            return
        choice = run_items.ask_parts(item, self.answer_value(number))[0]
        self.set_answer(number, run_items.ask_value(choice, text.strip()))

    def toggle_check(self, number):
        """The box: done, or back to not done."""
        self.set_answer(number, self.answer_value(number) is not True)

    def set_check_couldnt(self, number):
        """couldn't test, or back to not done when tapped again."""
        couldnt = run_items.CHECK_COULDNT
        self.set_answer(number, False if self.answer_value(number) == couldnt else couldnt)

    def toggle_pick(self, number, option):
        """Tick or untick one PICK choice; the answer is the ticked list."""
        chosen = list(self.answer_value(number) or [])
        if option in chosen:
            chosen.remove(option)
        else:
            chosen.append(option)
        self.set_answer(number, chosen)

    def item_numbered(self, number):
        return next((item for item in self.items
                     if str(item.get('number')) == str(number)), {})

    def choose_answer(self, number, value):
        """A tapped answer chip. On an ASK the choice joins any typed words
        (items.ask_value), and tapping the chosen option again clears it;
        SCALE takes the number."""
        item = self.item_numbered(number)
        if item.get('kind') != 'ask':
            self.set_answer(number, value)
            return
        choice, typed = run_items.ask_parts(item, self.answer_value(number))
        choice = None if choice == value else value
        self.set_answer(number, run_items.ask_value(choice, typed))

    def ask_other(self, number):
        """✎ Type instead: the composer, with the question quoted above. The
        words sit beside any chosen option; sending blank text removes them
        and keeps the choice."""
        item = self.item_numbered(number)
        typed = run_items.ask_parts(item, self.answer_value(number))[1]

        def save(text):
            choice = run_items.ask_parts(item, self.answer_value(number))[0]
            self.set_answer(number, run_items.ask_value(choice, text))

        self.type_text('Your answer', save,
                       placeholder='Type an answer, or a comment on your choice…',
                       context=item.get('text'), text=typed,
                       draft_key='anvil-%s-%s' % (self.model.stamp, number))

    # Board (board.py, board_page.py)
    def refresh_board(self, keep_scroll=False):
        """Reread the board and redraw its tab. A board problem never stops
        a run from showing: it prints and keeps the old cards."""
        if self.board_tile is None:
            return
        try:
            self.board_cards = board_data.load_board(self.workspace())
        except Exception as error:
            print('[anvil] board unavailable: %s' % error)
        self.draw_board(keep_scroll)

    def draw_board(self, keep_scroll=True):
        if self.board_tile is None:
            return
        can_reply = self.model is not None and bool(getattr(self.model, 'packet', None))
        page = board_page.build_board(self.board_cards, self.board_chosen, self.board_query,
                                      parked_open=self.board_parked_open,
                                      removing=self.board_removing, can_reply=can_reply,
                                      open_projects=self.board_open)
        show_page(self.board_tile, page, keep_scroll)

    def chosen_cards(self):
        known = dict((card['key'], card) for card in self.board_cards)
        return [known[key] for key in self.board_chosen if key in known]

    def board_toggle(self, key):
        self.board_removing = None
        if key in self.board_chosen:
            self.board_chosen.remove(key)
        else:
            self.board_chosen.append(key)
        self.draw_board()

    def board_copy(self):
        chosen = self.chosen_cards()
        self.copy(board_data.picked_text(chosen),
                  'Copied %s for the chat' % run_page.plural(len(chosen), 'card'),
                  'Tick some cards first')

    def board_to_reply(self):
        """Put the ticked cards under BOARD in the run's reply, then show the
        Run tab, where Copy reply sends them with the packet."""
        chosen = self.chosen_cards()
        if not chosen:
            say('Tick some cards first')
            return
        if self.model is None:
            say('No run to reply to')
            return
        self.answers = run_items.with_board(self.answers, board_data.picked_lines(chosen),
                                            board_data.picked_projects(chosen))
        run_items.save_answers(self.model.stamp, self.answers)
        self.board_chosen = []
        say('Added %s to the reply' % run_page.plural(len(chosen), 'card'))
        self.draw()
        self.draw_board()
        try:
            self.window.set_page('Run')
        except Exception:
            pass

    def board_reply_clear(self):
        if self.model is None:
            return
        self.answers = run_items.clear_board(self.answers)
        run_items.save_answers(self.model.stamp, self.answers)
        self.draw()

    def board_search(self):
        def done(text):
            self.board_query = str(text or '').strip()
            self.draw_board(keep_scroll=False)

        self.type_text('Search the board', done, placeholder='Words to find…',
                       context='Every word must match a project, kind or text. '
                               'Send it blank to show everything.',
                       text=self.board_query)

    def board_add(self, project=None):
        """＋ Add: a new card typed in the composer. From a project's heading
        the project is set and the words may lead with a kind ('bug: …');
        from the toolbar they may lead with a project too."""
        project_ids = [row['id'] for row in self.projects]
        kinds = ', '.join(board_data.KINDS)

        def save(text):
            chosen, kind, words = board_data.parse_new_item(
                text, project_ids, project or board_data.GENERAL)
            if not words:
                say('Nothing to add')
                return
            try:
                board_data.add_item(chosen, kind, words, self.workspace())
            except Exception as error:
                say('Not added: %s' % error)
                return
            say('Added a %s to %s' % (kind, chosen))
            self.board_open.add(chosen)
            self.refresh_board(keep_scroll=True)

        if project:
            title = 'Add to %s' % project
            placeholder = 'bug: fix the crash after the race condition'
            context = 'Adding to %s. Lead with a kind (%s) and a colon; optional.' % (project, kinds)
        else:
            title = 'Add to the board'
            placeholder = 'mathskit bug: roots show twice'
            context = 'Lead with a project and a kind (%s) and a colon; both optional.' % kinds
        self.type_text(title, save, placeholder=placeholder, context=context,
                       draft_key='anvil-board-add-%s' % (project or 'any'))

    def board_remove(self, key):
        """🗑 on a board item: the first tap arms it, the second deletes the
        MEMORY entry. PROJECTS rows change at a checkpoint instead."""
        card = next((card for card in self.board_cards if card['key'] == key), None)
        if card is None or not card.get('memory_id'):
            say('PROJECTS rows change at a wrap, not here')
            return
        if self.board_removing != key:
            self.board_removing = key
            self.draw_board()
            return
        self.board_removing = None
        try:
            removed = board_data.remove_item(card['memory_id'], self.workspace())
        except Exception as error:
            say('Not deleted: %s' % error)
            return
        say('Deleted' if removed else 'Already gone')
        if key in self.board_chosen:
            self.board_chosen.remove(key)
        self.refresh_board(keep_scroll=True)

    # Projects
    def workspace(self):
        return getattr(self.model, 'project_root', None) or project_data.DEFAULT_WORKSPACE

    def refresh_projects(self):
        """Reload the catalogue and redraw the Projects page. A projects
        problem never stops a run from showing."""
        try:
            self.projects = project_data.load_projects(self.workspace())
            self.draw_projects()
        except Exception as error:
            print('[anvil] projects page unavailable: %s' % error)

    def draw_projects(self, keep_scroll=False):
        """The list, or the chosen project. Moving between them starts at the
        top; a redraw of the same view (a saved note) keeps the scroll."""
        if self.projects_board is None:
            return                       # no Projects page here (no catalogue)
        project = project_data.find_project(self.projects, self.chosen_project)
        if project is None:
            self.chosen_project = None
            page = projects_page.build_list(self.projects)
        else:
            notes = project_data.notes_for(project['id'], self.workspace())
            page = projects_page.build_detail(project, notes)
        show_page(self.projects_board, page, keep_scroll)

    # Help (help_data.py, help_page.py)
    def draw_help(self, keep_scroll=False):
        """The list of ops, docs and guides, or the one chosen. Read from
        Forge each time, so it matches the Forge that is running. A help
        problem never stops a run from showing."""
        if self.help_window_gone():
            if self.help_view is None:
                return
            self.open_help_window()
        try:
            page = self.help_page()
        except Exception as error:
            print('[anvil] help page unavailable: %s' % error)
            return
        show_page(self.help_board, page, keep_scroll)
        self.show_back_button()

    def help_page(self):
        """The page Help shows: an op, a doc, a section, or the home page."""
        view = self.help_view
        if view and view[0] == 'op':
            op = help_data.op_help(view[1])
            if op is not None:
                return help_page.build_op(op)
        elif view and view[0] == 'doc':
            doc = help_data.find_doc(view[1], view[2], self.workspace())
            if doc is not None:
                return help_page.build_doc(doc, help_data.doc_text(doc))
        elif view and view[0] == 'section':
            key = view[1]
            if key == 'ops':
                return help_page.build_section(key, ops=help_data.ops())
            if key == 'docs':
                return help_page.build_section(key, docs=help_data.docs(),
                                               guides=help_data.guides(self.workspace()))
            if key == 'lessons':
                return help_page.build_section(
                    key, toolbox_lessons=help_data.toolbox_lessons(self.workspace()))
            return help_page.build_section(key)
        self.help_view = None
        return help_page.build_home()

    def help_section_view(self):
        """The section showing now, or None: where an op or doc goes back to."""
        view = self.help_view
        return view if view and view[0] == 'section' else None

    def step_help_back(self):
        """One level up in Help: an op or doc back to the section it was
        opened from, anything else to the home page."""
        view = self.help_view
        parent = getattr(self, 'help_parent', None) if view and view[0] in ('op', 'doc') else None
        self.help_parent = None
        self.help_view = parent
        if parent:
            self.note_opened('Help')

    def open_help_lesson(self, key):
        """A Forge lesson in a window of its own, so Help stays where it was.
        One lesson window, reused: a second lesson replaces the first."""
        lesson = help_content.lesson(key)
        if lesson is None:
            return
        window = getattr(self, 'lesson_window', None)
        if window is None or window.place in GONE_PLACES:
            window = ek.Window(lesson['title'], emoji=lesson['emoji'], key=WINDOW_KEY + '-lesson')
            self.lesson_board = tiles.Cards(window, on_pick=self.picked,
                                            zoom_key=WINDOW_KEY + '-lesson',
                                            extra_css=run_page.tile_css() + help_page.CSS)
            window.add_page('Lesson', self.lesson_board)
            self.lesson_window = window
        else:
            try:
                window.set_title(lesson['title'])
            except Exception:
                pass
        show_page(self.lesson_board, help_page.build_lesson(lesson), False)
        self.show_beside_anvil(window)

    def help_window_gone(self):
        window = getattr(self, 'help_window', None)
        return window is None or self.help_board is None or window.place in GONE_PLACES

    def open_help(self, *ignored):
        """? in the header: Forge's help, starting bundles and tour."""
        if self.help_window_gone():
            self.help_view = None
            self.open_help_window()
        else:
            self.show_beside_anvil(self.help_window)
        self.draw_help()

    def open_help_window(self):
        """Forge help in a window of its own (Help is not a tab any more):
        made when a help link on the Run page is tapped."""
        window = ek.Window('Forge help', emoji='❓', key=WINDOW_KEY + '-help')
        self.help_board = tiles.Cards(window, on_pick=self.picked,
                                      zoom_key=WINDOW_KEY + '-help',
                                      extra_css=run_page.tile_css() + help_page.CSS)
        window.add_page('Help', self.help_board)
        self.help_window = window
        self.show_beside_anvil(window)

    def show_beside_anvil(self, window):
        """Show one of Anvil's other windows (settings, a lesson) where Anvil
        is: in the console when Anvil is there, else over the code. show()
        starts a move and to_console() refuses while one runs, so the console
        is asked for once the window has landed."""
        window.show()
        if self.window is not None and self.window.place == 'console':
            window.when_still(lambda landed: landed.to_console())

    # ◀: back from a Help or Aliases page
    def note_opened(self, tab):
        if tab in self.opened_tabs:
            self.opened_tabs.remove(tab)
        self.opened_tabs.append(tab)

    def tab_has_page_open(self, tab):
        return bool(self.help_view if tab == 'Help' else self.alias_view)

    def show_back_button(self):
        """◀ in the header while a Help or Aliases page is open."""
        try:
            self.window.remove_button('help_back')
        except Exception:
            pass
        if self.help_view or self.alias_view:
            self.window.add_button(HELP_BACK_ICON, self.go_back, name='help_back')

    def go_back(self, *ignored):
        """◀: back to the list of the tab whose page opened last, from
        whichever tab is showing."""
        open_tabs = [tab for tab in self.opened_tabs if self.tab_has_page_open(tab)]
        if not open_tabs:
            open_tabs = [tab for tab in ('Help', 'Aliases') if self.tab_has_page_open(tab)]
        if not open_tabs:
            self.show_back_button()
            return
        tab = open_tabs.pop()
        self.opened_tabs = open_tabs
        if tab == 'Help':
            self.step_help_back()
            self.draw_help()
        else:
            self.alias_view = None
            self.alias_removing = None
            self.draw_aliases()
        try:
            self.window.set_page(tab)
        except Exception:
            pass

    # Aliases (aliases_data.py, aliases_page.py)
    def aliases_file(self):
        if self.aliases_path is None:
            self.aliases_path = aliases_data.aliases_path(run_history.runs_folder())
        return self.aliases_path

    def draw_aliases(self, keep_scroll=False):
        """The aliases by tag, or the one chosen, read fresh from
        aliases.json. An aliases problem never stops a run from showing."""
        if self.aliases_board is None:
            return
        try:
            aliases = aliases_data.load(self.aliases_file())
            entry = aliases.get(self.alias_view) if self.alias_view else None
            if entry is None:
                self.alias_view = None
                self.alias_removing = None
                page = aliases_page.build_list(aliases)
            else:
                page = aliases_page.build_detail(self.alias_view, entry,
                                                 removing=self.alias_removing == self.alias_view)
        except Exception as error:
            print('[anvil] aliases page unavailable: %s' % error)
            say('Aliases: %s' % error)
            return
        show_page(self.aliases_board, page, keep_scroll)
        self.show_back_button()

    def close_help(self):
        """◀ Help on the page: back to the list."""
        self.help_view = None
        if 'Help' in self.opened_tabs:
            self.opened_tabs.remove('Help')
        self.draw_help()

    def close_alias(self):
        """◀ Aliases on the page: back to the list."""
        self.alias_view = None
        self.alias_removing = None
        if 'Aliases' in self.opened_tabs:
            self.opened_tabs.remove('Aliases')
        self.draw_aliases()

    def open_alias(self, name):
        self.alias_view = name
        self.alias_removing = None
        self.note_opened('Aliases')
        self.draw_aliases()

    def op_names(self):
        """Forge's ops: an alias may not take one's name."""
        return help_data.forge_registry()[0]

    def write_alias(self, old_name, fields):
        """Straight to aliases.json (aliases_data keeps the backup)."""
        path = self.aliases_file()
        aliases_data.save(path, aliases_data.apply_edit(aliases_data.load(path), old_name, fields))

    # A new alias: its name, then its expansion; the rest on its page
    def new_alias(self, typed=''):
        self.type_text('New alias: name', self.new_alias_named, placeholder='name',
                       context=aliases_data.field_hint('name'), text=typed, spellcheck=False)

    def new_alias_named(self, typed):
        try:
            fields = aliases_data.with_field(aliases_data.blank_fields(), 'name', typed,
                                             self.op_names())
            if fields['name'] in aliases_data.load(self.aliases_file()):
                raise ValueError('There is already an alias called %s.' % fields['name'])
        except ValueError as error:
            say(str(error))
            self.new_alias(typed)
            return
        except Exception as error:
            say('Aliases: %s' % error)
            return
        self.ask_new_expansion(fields)

    def ask_new_expansion(self, fields, typed=''):
        self.type_text('New alias: %s' % fields['name'],
                       lambda text: self.save_new_alias(fields, text), placeholder='MAP .',
                       context=aliases_data.field_hint('expansion'), text=typed, spellcheck=False)

    def save_new_alias(self, fields, typed):
        try:
            fields = aliases_data.with_field(fields, 'expansion', typed)
            self.write_alias(None, fields)
        except ValueError as error:
            say(str(error))
            self.ask_new_expansion(fields, typed)
            return
        except Exception as error:
            say('Alias not saved: %s' % error)
            return
        say('Saved %s' % fields['name'])
        self.open_alias(fields['name'])

    # One field of an alias
    def edit_alias_field(self, name, field, typed=None):
        """The field in the composer, prefilled; typed: what was sent back
        after a problem."""
        try:
            entry = aliases_data.load(self.aliases_file()).get(name)
        except Exception as error:
            say('Aliases: %s' % error)
            return
        if entry is None:
            say('Alias %s is gone' % name)
            self.draw_aliases()
            return
        fields = aliases_data.fields_of(name, entry)
        text = aliases_data.field_text(fields, field) if typed is None else typed
        label = aliases_data.field_label(field)
        self.type_text('%s: %s' % (name, label),
                       lambda text: self.save_alias_field(name, field, text),
                       placeholder=label, context=aliases_data.field_hint(field),
                       text=text, spellcheck=field == 'description')

    def save_alias_field(self, name, field, typed):
        """Check the one field, then write. A problem says what is wrong
        and reopens the field as typed. A rename follows the alias."""
        try:
            entry = aliases_data.load(self.aliases_file()).get(name)
            if entry is None:
                raise ValueError('Alias %s is gone.' % name)
            fields = aliases_data.with_field(aliases_data.fields_of(name, entry), field, typed,
                                             self.op_names())
            self.write_alias(name, fields)
        except ValueError as error:
            say(str(error))
            self.edit_alias_field(name, field, typed)
            return
        except Exception as error:
            say('Alias not saved: %s' % error)
            return
        say('Saved %s' % aliases_data.field_label(field).lower())
        self.alias_view = fields['name']
        self.draw_aliases(keep_scroll=True)

    def ask_alias_args(self, name):
        """Fill in arguments…: ask for them, then copy 'name args'."""
        try:
            entry = aliases_data.load(self.aliases_file()).get(name) or {}
        except Exception:
            entry = {}

        def copy_line(typed):
            line = ('%s %s' % (name, ' '.join(typed.split()))).strip()
            self.copy(line, 'Copied "%s": run Forge with it' % line)

        self.type_text('Arguments', copy_line, placeholder='arguments…',
                       context=aliases_data.usage(name, entry), spellcheck=False)

    def remove_alias(self, name):
        """🗑 asks for a second tap; the second removes and saves."""
        if self.alias_removing != name:
            self.alias_removing = name
            self.draw_aliases(keep_scroll=True)
            return
        try:
            path = self.aliases_file()
            aliases = aliases_data.load(path)
            aliases.pop(name, None)
            aliases_data.save(path, aliases)
        except Exception as error:
            say('Not removed: %s' % error)
            return
        say('Removed %s' % name)
        self.alias_view = None
        self.alias_removing = None
        self.draw_aliases()

    # Run history (history.py, runs_page.py)
    def history_around(self):
        """(older stamp, newer stamp) around the run shown; never stops a draw."""
        try:
            return run_history.neighbours(self.model.stamp)
        except Exception:
            return (None, None)

    def show_stored(self, stamp):
        """Show a run from Forge's history. No arrival and no auto-open:
        this is looking back. A run that will not load says so."""
        try:
            model, items = run_history.load_model(stamp)
        except Exception as error:
            say('Run %s did not load: %s' % (stamp, error))
            return
        self.live = None
        self.model = model
        self.items = list(items)
        self.answers = run_items.load_answers(model.stamp)
        self.unfolded = set()
        self.arriving = False
        self.open_due = None
        self.showing_history = False
        self.draw(keep_scroll=False)
        self.draw_runs()
        try:
            self.window.set_page('Run')
        except Exception:
            pass

    def refresh_runs(self):
        """Reread Forge's recent runs and redraw the Runs tab."""
        if self.load_recent_runs():
            self.draw_runs()

    def draw_runs(self, keep_scroll=True):
        """The Runs tab: recent runs, newest first, the one shown outlined."""
        board = getattr(self, 'runs_board', None)
        if board is None:
            return
        current = self.model.stamp if self.model is not None else None
        show_page(board, runs_page.build_runs(self.recent_runs, current), keep_scroll)

    def open_settings(self, *ignored):
        """⚙️ Anvil settings: a window of its own, Aliases its first page."""
        window = getattr(self, 'settings_window', None)
        if window is None or window.place in GONE_PLACES:
            window = ek.Window('Anvil settings', emoji=SETTINGS_ICON,
                               key=WINDOW_KEY + '-settings', size=SETTINGS_SIZE)
            self.aliases_board = tiles.Cards(window, on_pick=self.picked,
                                             zoom_key=WINDOW_KEY + '-aliases',
                                             extra_css=(run_page.tile_css() + help_page.CSS
                                                        + aliases_page.CSS))
            window.add_page('Aliases', self.aliases_board)
            self.settings_window = window
        self.draw_aliases(keep_scroll=False)
        self.show_beside_anvil(window)

    def load_recent_runs(self):
        """history.recent() into self.recent_runs. A history problem never
        stops a run from showing: it prints and keeps the old list."""
        try:
            self.recent_runs = run_history.recent()
            return True
        except Exception as error:
            print('[anvil] run history unavailable: %s' % error)
            return False

    def ask_note(self, project_id):
        project = project_data.find_project(self.projects, project_id)
        if project is None:
            say('Project not found')
            return
        title = project.get('title') or project_id

        def save(text):
            try:
                project_data.add_note(project, text, self.workspace())
            except Exception as error:
                say('Note not saved: %s' % error)
                return
            say('Note saved')
            self.draw_projects(keep_scroll=True)

        self.type_text('Note', save, placeholder='Write a note…',
                       context='Note on %s' % title,
                       draft_key='anvil-note-%s' % project_id)

    # Typing in a sheet over Anvil
    # Notes on a run (items.notes_of / with_notes, beside its answers)
    def edit_notes(self):
        """📝 Notes in the composer, prefilled; saved while typing, on send,
        and whenever the composer closes."""
        if self.model is None:
            return
        stamp = self.model.stamp

        def keep(text):
            self.save_notes(stamp, text)

        def finish(text):
            self.save_notes(stamp, text)
            say('Notes saved')
            self.draw(keep_scroll=True)

        self.type_text('Notes', finish, placeholder='Thoughts on this run…',
                       context='Notes on run %s: saved as you type, sent back by '
                               'Copy reply.' % stamp,
                       text=run_items.notes_of(self.answers), autosave=keep)

    def save_notes(self, stamp, text):
        """Write the notes beside run stamp, only when they changed."""
        showing = self.model is not None and self.model.stamp == stamp
        answers = self.answers if showing else run_items.load_answers(stamp)
        updated = run_items.with_notes(answers, text)
        if updated == answers:
            return
        try:
            run_items.save_answers(stamp, updated)
        except Exception as error:
            print('[anvil] notes not saved: %s' % error)
            return
        if showing:
            self.answers = updated

    def typed_text(self, composer):
        try:
            return composer.text_view.text
        except Exception:
            return ''

    def autosave_typing(self):
        """Every AUTOSAVE_SECONDS, hand text being typed to its autosave."""
        if self.typing is None or self.typing[2] is None:
            return
        if time.time() < getattr(self, 'autosave_due', 0):
            return
        self.autosave_due = time.time() + AUTOSAVE_SECONDS
        try:
            self.typing[2](self.typed_text(self.typing[0]))
        except Exception as error:
            print('[anvil] autosave failed: %s' % error)

    def type_text(self, title, on_done, placeholder='Write…', context=None,
                  text='', draft_key=None, spellcheck=None, autosave=None):
        """Open editorkit's Composer as a sheet over Anvil's page, where Anvil
        is (the console after a run). Its send button hands the text to
        on_done(text); Back closes it, keeping the draft. autosave(text), when
        given, is called every AUTOSAVE_SECONDS while typing and whenever the
        composer closes, however it closes. If the sheet in the forge line's
        colours fails, EditorKit's plain one opens."""
        given = dict(placeholder=placeholder, context=context, text=text,
                     draft_key=draft_key, spellcheck=spellcheck, autosave=autosave)
        try:
            from . import run_line_native
            run_line_native.type_text(self, title, on_done, **given)
        except Exception as error:
            print('Anvil opened the plain typing sheet: %r' % error)
            self.type_text_plainly(title, on_done, **given)

    def type_text_plainly(self, title, on_done, placeholder='Write…', context=None,
                          text='', draft_key=None, spellcheck=None, autosave=None):
        """EditorKit's own sheet, with ↩ in the header to close it."""
        from editorkit.native.composer import Composer, ComposerSheet
        if self.typing is not None:
            self.close_typing()
        composer = Composer(self.window, text, placeholder=placeholder, context=context,
                            on_send=self.sent, draft_key=draft_key,
                            spellcheck=TYPING_SPELLCHECK if spellcheck is None else spellcheck)
        self.typing = (composer, on_done, autosave)
        self.autosave_due = time.time() + AUTOSAVE_SECONDS
        self.window.show_sheet(ComposerSheet(composer))
        self.window.add_button(TYPING_CANCEL_ICON, self.cancel_typing, name='typing_cancel')
        self.window.set_title(title)
        self.window.when_still(lambda window: window.focus(composer.text_view))

    def sent(self, text):
        """The composer's send: close the sheet, then hand on the text."""
        if self.typing is None:
            return
        composer, on_done, autosave = self.typing
        self.close_typing()
        on_done(text)

    def cancel_typing(self, *ignored):
        if self.typing is not None:
            saves = self.typing[2] is not None
            self.close_typing()
            if saves:
                self.draw(keep_scroll=True)     # show what was kept

    def close_typing(self):
        composer, on_done, autosave = self.typing
        self.typing = None
        if autosave is not None:
            try:
                autosave(self.typed_text(composer))
            except Exception as error:
                print('[anvil] autosave failed: %s' % error)
        try:
            composer.text_view.end_editing()
        except Exception:
            pass
        self.window.close_sheet()
        self.window.remove_button('typing_cancel')
        self.window.set_title(TITLE)


# Which Anvil this is: tools/install.py writes installed_build.py into the
# installed copy, and tools/probe_loaded.py compares it with what the
# running session has loaded. A copy not installed that way (the source, or
# the Anvil bundled with Forge) says 'unstamped'.
try:
    from .installed_build import BUILD as ANVIL_BUILD
except ImportError:
    ANVIL_BUILD = 'unstamped'


# One Landing for the session. The module lives in site-packages, so it and
# the window survive between Forge runs.
_landing = None


# --- Quiet runs ---------------------------------------------------------------
# The op window's Undo and Redo start Forge runs that should not take the
# screen: the person is looking at the code. quiet_next_run marks the next
# run (for QUIET_SECONDS); its live page and finished page fill in while
# Anvil stays folded, and a clean finish just says note.

QUIET_SECONDS = 30
_quiet = {'until': 0.0, 'note': ''}


def quiet_next_run(note, seconds=QUIET_SECONDS):
    _quiet['until'] = time.time() + seconds
    _quiet['note'] = note


def quiet_active():
    return time.time() < _quiet['until']


def take_quiet():
    """The note for a quiet run, once; None when no quiet run is due."""
    note = _quiet['note'] if quiet_active() else None
    _quiet['until'] = 0.0
    return note


def show_run(model, items=()):
    """Show model's run, and what its bundle asked for, in Anvil. Returns True.
    A run marked by quiet_next_run fills in without taking the screen."""
    global _landing
    if _landing is None:
        _landing = Landing()
    note = take_quiet()
    if note is not None:
        _landing.show_run_quietly(model, items, note)
    else:
        _landing.show_run(model, items)
    return True


def start_live(live):
    """The live listener's dock call, at run start (Forge's thread, as
    show_run is called after the run). Returns True."""
    global _landing
    if _landing is None:
        _landing = Landing()
    _landing.start_live(live)
    return True


def step_aside():
    if _landing is not None:
        _landing.step_aside()

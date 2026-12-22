"""Source code in Folio, read only.

Role: present · Part of: anvil/folio

Shows code with the workspace's own CodeMirror view (projects/ide) when
there is one, else with editorkit's code page (folio_plain_code.py).
The source surface is a window sheet. Opening the file browser can
temporarily replace it, then return to the same source view.
"""

import os
import sys

import ui
from objc_util import on_main_thread

from editorkit.stores import store


# ---- Settings (editable) ---------------------------------------------

STORE_NAME = 'folio_source_lab'
DEFAULT_FONT = 13.0
MIN_FONT = 9.0
MAX_FONT = 24.0
BAR_HEIGHT = 50
MAX_SOURCE_BYTES = 2 * 1024 * 1024

BACKGROUND = '#0d1323'
PANEL = '#151f34'
BUTTON = '#202e49'
TEXT = '#eef3ff'
ACCENT = '#8ab4ff'
DIM = '#a6b6d3'


# ---- Existing CodeView adapter --------------------------------------

def codeview_module(root):
    """Import CodeView using its established projects.ide package path."""
    added = root not in sys.path
    if added:
        sys.path.insert(0, root)
    try:
        from projects.ide import code_view
        return code_view
    except ImportError:
        import runpy
        from types import SimpleNamespace
        here = os.path.dirname(os.path.abspath(__file__))
        return SimpleNamespace(**runpy.run_path(os.path.join(here, 'folio_plain_code.py')))
    finally:
        if added and root in sys.path:
            sys.path.remove(root)


def read_source(path):
    """Read a bounded text preview without changing the source."""
    with open(path, 'rb') as source:
        data = source.read(MAX_SOURCE_BYTES + 1)
    if len(data) > MAX_SOURCE_BYTES:
        raise ValueError('This file exceeds the 2 MB source preview limit.')
    if b'\x00' in data:
        raise ValueError('This file appears to contain binary data.')
    return data.decode('utf-8-sig', errors='replace')


# ---- Reading surface -------------------------------------------------

class SourceSurface(ui.View):
    page_margin = 0
    dismiss_keyboard = False

    def __init__(self, window, root, path, text, on_files, on_edit,
                 line=1, highlights=()):
        super().__init__()
        self.window = window
        self.root = root
        self.path = path
        self.on_files = on_files
        self.on_edit = on_edit
        self.background_color = BACKGROUND
        self.flex = 'WH'
        self.storage = store(STORE_NAME)
        self.font_size = max(
            MIN_FONT, min(MAX_FONT, float(
                self.storage.get('font_size', DEFAULT_FONT))))
        self.wrap = bool(self.storage.get('wrap', True))
        self.buttons = []
        self.code = None

        module = codeview_module(root)
        display_path = os.path.relpath(path, root)
        payload = module.build_payload(
            text, path=display_path, line=line,
            highlight_lines=highlights, wrap=self.wrap,
            font_size=self.font_size)

        self.header = ui.View()
        self.header.background_color = PANEL
        self.add_subview(self.header)

        self.filename = ui.Label()
        self.filename.font = ('<system-bold>', 15)
        self.filename.text_color = TEXT
        self.filename.text = os.path.basename(path)
        self.filename.touch_enabled = False
        self.header.add_subview(self.filename)

        self.detail = ui.Label()
        self.detail.font = ('<system>', 11)
        self.detail.text_color = DIM
        self.detail.touch_enabled = False
        self.line_count = text.count('\n') + 1
        self.header.add_subview(self.detail)

        plain = getattr(module, 'PlainCode', None)
        self.code = (plain(window, payload) if plain is not None
                     else module.CodeView(initial_payload=payload))
        self.add_subview(self.code)

        self.bar = ui.View()
        self.bar.background_color = PANEL
        self.add_subview(self.bar)

        self.make_button('Files', self.files_tapped)
        self.make_button('A−', self.smaller)
        self.make_button('A+', self.larger)
        self.wrap_button = self.make_button('Wrap', self.toggle_wrap)
        self.make_button('Edit ↗', self.edit_tapped)
        self.refresh()

    def make_button(self, label, callback):
        button = ui.Button()
        button.title = label
        button.font = ('<system-bold>', 14)
        button.tint_color = ACCENT
        button.background_color = BUTTON
        button.corner_radius = 9
        button.action = callback
        self.buttons.append(button)
        self.bar.add_subview(button)
        return button

    def refresh(self):
        self.detail.text = '%s lines  ·  %g pt  ·  Read only' % (
            format(self.line_count, ','), self.font_size)
        self.wrap_button.background_color = ACCENT if self.wrap else BUTTON
        self.wrap_button.tint_color = BACKGROUND if self.wrap else ACCENT

    def layout(self):
        if not hasattr(self, 'bar') or self.code is None:
            return
        width = self.width
        height = self.height
        header_height = 48
        self.header.frame = (0, 0, width, header_height)
        self.filename.frame = (12, 4, max(0, width - 24), 23)
        self.detail.frame = (12, 25, max(0, width - 24), 17)
        self.code.frame = (
            0, header_height, width,
            max(0, height - BAR_HEIGHT - header_height))
        self.bar.frame = (
            0, max(0, height - BAR_HEIGHT), width, BAR_HEIGHT)
        if not self.buttons:
            return
        gap = 5
        available = max(0, width - 20 - gap * (len(self.buttons) - 1))
        size = available / len(self.buttons)
        for index, button in enumerate(self.buttons):
            button.frame = (8 + index * (size + gap), 5, size, 40)

    def change_font(self, delta):
        self.font_size = max(
            MIN_FONT, min(MAX_FONT, self.font_size + delta))
        self.storage['font_size'] = self.font_size
        self.code.set_font_size(self.font_size)
        self.refresh()

    def smaller(self, sender):
        self.change_font(-1)

    def larger(self, sender):
        self.change_font(1)

    def toggle_wrap(self, sender):
        self.wrap = not self.wrap
        self.storage['wrap'] = self.wrap
        self.code.set_wrap(self.wrap)
        self.refresh()

    def files_tapped(self, sender):
        self.on_files()

    def edit_tapped(self, sender):
        self.on_edit(self.path)


@on_main_thread
def make_surface(window, root, path, text, on_files, on_edit,
                 line=1, highlights=()):
    return SourceSurface(
        window, root, path, text, on_files, on_edit,
        line=line, highlights=highlights)
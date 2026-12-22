"""Folio's file browser: home, folders, recent and favourite files.

Role: present, gather · Part of: anvil/folio

FilesBrowser(window, root, on_open) presents an independent browser
sheet. on_open(path) receives an absolute path to a selected document
or image folder. It never changes the files it shows.
"""

import html
import os
import re

from editorkit import browse
from editorkit.job import Job
from editorkit.stores import store
from editorkit.web import cards, fields, tiles


# ---- Settings (editable) ---------------------------------------------

STORE_NAME = 'folio_files_lab'
RECENT_LIMIT = 20
FIRST_BATCH = 100

ICLOUD = os.path.expanduser(
    '~/Library/Mobile Documents/iCloud~com~omz-software~Pythonista3/Documents')

IMAGES = {
    '.jpg', '.jpeg', '.png', '.webp', '.gif', '.bmp',
    '.tif', '.tiff', '.heic', '.heif', '.avif',
}

SOURCE = {
    '.py', '.js', '.css', '.html', '.txt', '.md',
    '.json', '.csv', '.xml', '.svg', '.mjs',
}

CSS = """
html, body, #results {
    margin: 0 !important;
    padding: 0 !important;
    background: #0d1323 !important;
}
.fb {
    --bg: #0d1323;
    --surface: #151f34;
    --raised: #202e49;
    --ink: #eef3ff;
    --dim: #a6b6d3;
    --blue: #8ab4ff;
    --mint: #66dfbf;
    --gold: #f4c985;
    --purple: #bd9bff;
    --pink: #ff9caf;
    background: var(--bg);
    color: var(--ink);
    font: 15px/1.4 -apple-system, sans-serif;
    letter-spacing: -.15px;
    padding: 12px 12px 45px;
    min-height: 100%;
    -webkit-user-select: none;
}
.fb * { box-sizing: border-box; }
.fb [data-go] { cursor: pointer; }
.fb [data-go]:active { opacity: .65; }
.fb .row {
    display: flex;
    align-items: center;
    gap: 8px;
}
.fb .wrap { flex-wrap: wrap; }
.fb .grow { flex: 1; min-width: 0; }
.fb .heading {
    font-size: 28px;
    line-height: 1.16;
    font-weight: 730;
    letter-spacing: -.9px;
}
.fb .title {
    font-size: 17px;
    font-weight: 620;
    letter-spacing: -.35px;
    overflow-wrap: anywhere;
}
.fb .dim { color: var(--dim); font-size: 13px; }
.fb .blue { color: var(--blue); }
.fb .gold { color: var(--gold); }
.fb .section {
    font-size: 11px;
    letter-spacing: 1.4px;
    color: var(--dim);
    font-weight: 650;
    margin: 21px 3px 9px;
}
.fb .button {
    font-size: 14px;
    font-weight: 580;
    padding: 10px 12px;
    min-height: 42px;
    display: flex;
    align-items: center;
    justify-content: center;
    background: var(--raised);
    border-radius: 12px;
    color: var(--blue);
    white-space: nowrap;
}
.fb .button.primary {
    background: var(--blue);
    color: var(--bg);
}
.fb .button.icon {
    font-size: 20px;
    min-width: 42px;
    padding: 7px;
}
.fb .space { height: 11px; }
.fb .locations {
    display: grid;
    grid-template-columns: repeat(2,minmax(0,1fr));
    gap: 9px;
}
.fb .location {
    background: var(--surface);
    padding: 14px;
    border-radius: 17px;
    min-height: 105px;
}
.fb .location .symbol {
    font-size: 27px;
    font-weight: 550;
    margin-bottom: 10px;
    line-height: 1;
}
.fb .location .title { font-size: 16px; }
.fb .location .dim { margin-top: 2px; font-size: 12px; }
.fb .group {
    background: var(--surface);
    padding: 0 12px;
    border-radius: 16px;
}
.fb .entry {
    display: flex;
    align-items: center;
    gap: 9px;
    min-height: 62px;
    border-bottom: 1px solid #26344c;
}
.fb .entry:last-child { border-bottom: none; }
.fb .entry-main {
    display: flex;
    align-items: center;
    gap: 11px;
    flex: 1;
    min-width: 0;
    padding: 9px 0;
}
.fb .name {
    font-size: 15px;
    font-weight: 530;
    overflow-wrap: anywhere;
    line-height: 1.3;
}
.fb .info {
    color: var(--dim);
    font-size: 12px;
    margin-top: 3px;
    overflow-wrap: anywhere;
}
.fb .star {
    font-size: 23px;
    width: 40px;
    height: 43px;
    display: flex;
    align-items: center;
    justify-content: center;
    color: #8194b7;
    flex-shrink: 0;
}
.fb .star.on { color: var(--gold); }
.fb .art {
    flex-shrink: 0;
    width: 40px;
    height: 43px;
    display: flex;
    align-items: center;
    justify-content: center;
}
.fb .art svg { width: 100%; height: 100%; display: block; }
.fb .grid {
    display: grid;
    grid-template-columns: repeat(auto-fill,minmax(101px,1fr));
    gap: 8px;
}
.fb .grid .entry {
    display: block;
    position: relative;
    min-width: 0;
    border: none;
    border-radius: 15px;
    background: var(--surface);
    padding: 9px 8px 11px;
}
.fb .grid .entry-main {
    display: block;
    text-align: center;
    padding: 0;
}
.fb .grid .art {
    width: 66px;
    height: 71px;
    margin: 9px auto 7px;
}
.fb .grid .name {
    font-size: 13px;
    font-weight: 550;
    display: -webkit-box;
    -webkit-line-clamp: 3;
    -webkit-box-orient: vertical;
    overflow: hidden;
}
.fb .grid .info {
    font-size: 11px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}
.fb .grid .star {
    position: absolute;
    top: 0;
    right: 0;
    font-size: 19px;
    width: 34px;
    height: 34px;
}
.fb .crumbs {
    display: flex;
    align-items: center;
    gap: 5px;
    overflow-x: auto;
    padding: 6px 0;
    -webkit-overflow-scrolling: touch;
}
.fb .crumb {
    flex-shrink: 0;
    font-size: 13px;
    color: var(--blue);
    padding: 8px 4px;
}
.fb .empty {
    padding: 20px 15px;
    background: var(--surface);
    color: var(--dim);
    border-radius: 15px;
    font-size: 14px;
    line-height: 1.5;
}
.fb .ek-input {
    font-size: 16px !important;
    width: 100%;
    color: var(--ink) !important;
    padding: 12px !important;
    background: var(--surface) !important;
    border: none !important;
    border-radius: 13px !important;
}
.fb .ek-input::placeholder { color: var(--dim); }
.fb .ek-input:focus { box-shadow: inset 0 0 0 1px var(--blue); }
.fb .read {
    background: #163833;
    color: var(--mint);
    padding: 13px;
    font-weight: 600;
    border-radius: 13px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-top: 10px;
}
.fb .warning {
    color: var(--pink);
    background: var(--surface);
    padding: 12px;
    border-radius: 12px;
    margin: 10px 0;
    overflow-wrap: anywhere;
}
.fb .recent {
    display: flex;
    overflow-x: auto;
    gap: 9px;
    padding-bottom: 4px;
    -webkit-overflow-scrolling: touch;
}
.fb .recent-item {
    width: 150px;
    flex-shrink: 0;
    background: var(--surface);
    padding: 13px;
    border-radius: 16px;
}
.fb .recent-item .art { margin-bottom: 10px; }
.fb .recent-item .name {
    display: -webkit-box;
    -webkit-line-clamp: 3;
    -webkit-box-orient: vertical;
    overflow: hidden;
}
@media(min-width:600px) {
    .fb .locations { grid-template-columns: repeat(4,minmax(0,1fr)); }
    .fb .grid { grid-template-columns: repeat(auto-fill,minmax(135px,1fr)); }
}
"""


# ---- Folder data -----------------------------------------------------

CSS += """
.fb .recent-item {
    position: relative;
    padding: 0;
    overflow: hidden;
}
.fb .recent-open {
    padding: 13px;
    min-height: 135px;
}
.fb .recent-remove {
    position: absolute;
    top: 3px;
    right: 3px;
    width: 36px;
    height: 36px;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 20px;
    color: var(--dim);
    border-radius: 50%;
    z-index: 2;
}
.fb .recent-remove:active {
    background: var(--raised);
    color: var(--pink);
}
.fb .recent-undo {
    display: flex;
    align-items: center;
    gap: 10px;
    margin-top: 10px;
    padding: 9px 10px 9px 13px;
    border-radius: 13px;
    background: var(--surface);
}
.fb .recent-undo .removed-name {
    color: var(--dim);
    font-size: 13px;
    flex: 1;
    min-width: 0;
    overflow-wrap: anywhere;
}
.fb .recent-item .name {
    word-break: break-word;
}
"""


def remove_recent(recents, path):
    """Return the remaining paths and the removed path's original index."""
    remaining = list(recents)
    if path not in remaining:
        return remaining, None
    index = remaining.index(path)
    remaining.remove(path)
    return remaining, (index, path)


def restore_recent(recents, removed):
    """Restore a removed shortcut without duplicating a reopened document."""
    restored = list(recents)
    if removed is None:
        return restored
    index, path = removed
    if path not in restored:
        restored.insert(min(index, len(restored)), path)
    return restored[:RECENT_LIMIT]
def natural_key(name):
    return tuple(
        (1, int(part)) if part.isascii() and part.isdigit()
        else (0, part)
        for part in re.split(r'([0-9]+)', name.casefold())
    )


def size_words(size):
    if size < 1024:
        return '%d B' % size
    if size < 1024 * 1024:
        return '%.1f KB' % (size / 1024)
    return '%.1f MB' % (size / (1024 * 1024))


def entry_data(path):
    entry = browse.entry_for(path)
    info = 'Folder'
    if not entry.is_folder:
        try:
            info = size_words(os.path.getsize(path))
        except OSError:
            info = 'Unavailable'
    return {
        'name': entry.name,
        'path': entry.path,
        'folder': entry.is_folder,
        'ext': entry.extension,
        'info': info,
    }


def scan_folder(run, folder):
    rows = []
    with os.scandir(folder) as entries:
        for entry in entries:
            if run.cancelled:
                return []
            if browse.hidden(entry.name) or entry.is_symlink():
                continue
            rows.append(entry_data(entry.path))
    rows.sort(key=lambda row: (
        not row['folder'], natural_key(row['name']), row['name']))
    return rows


def find_icloud():
    for candidate in (
            ICLOUD,
            '/var/mobile/Library/Mobile Documents/'
            'iCloud~com~omz-software~Pythonista3/Documents'):
        if os.path.isdir(candidate):
            return candidate
    return None


# ---- File artwork ----------------------------------------------------

def artwork(row):
    if row['folder']:
        return """
        <svg viewBox="0 0 64 60" xmlns="http://www.w3.org/2000/svg">
            <path fill="#5179bb" d="M4 13Q4 7 10 7H24L30 13H54Q60 13 60 19V47Q60 53 54 53H10Q4 53 4 47Z"/>
            <rect x="9" y="17" width="46" height="29" rx="4" fill="#c1d9ff"/>
            <path fill="#82aff5" d="M3 26Q3 20 9 20H55Q61 20 61 26L58 48Q57 54 51 54H13Q7 54 6 48Z"/>
            <path fill="#a5c9ff" d="M8 21H56Q60 21 60 25H4Q4 21 8 21Z"/>
        </svg>
        """
    extension = row['ext']
    label = extension.lstrip('.').upper()[:5] or 'FILE'
    colour = '#a6b6d3'
    if extension == '.pdf':
        colour = '#ff91a0'
    elif extension in IMAGES:
        colour = '#66dfbf'
    elif extension in ('.py', '.js', '.css'):
        colour = '#8ab4ff'
    elif extension in ('.html', '.svg', '.json'):
        colour = '#bd9bff'
    elif extension in ('.zip', '.tar', '.gz'):
        colour = '#f4c985'
    return """
    <svg viewBox="0 0 58 64" xmlns="http://www.w3.org/2000/svg">
        <path d="M12 3H35L49 17V54Q49 61 42 61H12Q5 61 5 54V10Q5 3 12 3Z"
              fill="%s" fill-opacity=".17" stroke="%s" stroke-width="1.5"/>
        <path d="M35 3V13Q35 17 39 17H49" fill="none" stroke="%s" stroke-width="1.5"/>
        <rect x="10" y="30" width="38" height="17" rx="5" fill="%s"/>
        <text x="29" y="42" text-anchor="middle" fill="#101a2d"
              font-size="10" font-weight="700" font-family="-apple-system,sans-serif">%s</text>
    </svg>
    """ % (colour, colour, colour, colour, html.escape(label))


# ---- Browser ---------------------------------------------------------

class FilesBrowser:
    def __init__(self, window, root, on_open):
        self.window = window
        self.root = os.path.abspath(root)
        self.on_open = on_open
        self.on_return = None
        self.storage = store(STORE_NAME)
        self.favourites = list(self.storage.get('favourites') or [])
        self.recents = list(self.storage.get('recents') or [])
        self.removed_recent = None
        self.views = dict(self.storage.get('views') or {})
        self.folder = None
        self.rows = []
        self.query = ''
        self.limit = FIRST_BATCH
        self.loading = False
        self.notice = ''
        self.history = []
        self.tile = tiles.Cards(
            window, on_pick=self.pick, extra_css=CSS)
        self.tile.page_margin = 0
        self.tile.on_field(self.field)
        self.job = Job(
            window, scan_folder,
            on_done=self.scanned, on_error=self.failed)
        self.locations = [
            ('Pythonista', self.root, '⌂', 'On this device', '#8ab4ff'),
            ('Projects', os.path.join(self.root, 'projects'),
             '◇', 'Your applications', '#bd9bff'),
            ('Library', os.path.join(self.root, 'library'),
             '▤', 'Resources and guides', '#66dfbf'),
            ('Scratch', os.path.join(self.root, 'scratch'),
             '✦', 'Experiments', '#f4c985'),
        ]
        cloud = find_icloud()
        if cloud:
            self.locations.append(
                ('iCloud', cloud, '☁', 'Synced documents', '#8ab4ff'))
        self.cloud = cloud

    def show_home(self, window=None):
        """Return to the workspace home from either the browser or reader."""
        self.history = []
        self.navigate(None, remember=False)
        if self.window.sheet is not self.tile:
            self.window.show_sheet(self.tile)

    def open(self):
        self.window.show_sheet(self.tile)
        if self.folder:
            self.navigate(self.folder, remember=False)
        else:
            self.draw()

    def toggle(self, window=None):
        if self.window.sheet is self.tile:
            self.close()
        else:
            self.open()

    def close(self, restore=True):
        self.job.cancel()
        self.window.close_sheet()
        if restore and self.on_return:
            self.on_return()

    def navigate(self, path, remember=True):
        if remember and self.folder != path:
            self.history.append(self.folder)
        self.job.cancel()
        self.folder = path
        self.query = ''
        self.limit = FIRST_BATCH
        self.notice = ''
        self.rows = []
        self.loading = bool(path)
        self.draw()
        if path:
            self.job.start(path)

    def scanned(self, rows):
        self.loading = False
        self.rows = rows
        self.draw()

    def failed(self, error):
        self.loading = False
        self.notice = str(error).strip().splitlines()[-1]
        self.draw()

    def record(self, path):
        self.removed_recent = None
        self.recents = [path] + [
            other for other in self.recents if other != path]
        self.recents = self.recents[:RECENT_LIMIT]
        self.storage['recents'] = self.recents

    def favourite(self, path):
        if path in self.favourites:
            self.favourites.remove(path)
        else:
            self.favourites.insert(0, path)
        self.storage['favourites'] = list(self.favourites)
        self.draw(keep=True)

    def choose(self, path):
        if not os.path.exists(path):
            self.notice = 'This item is no longer available.'
            self.draw(keep=True)
            return
        if os.path.isdir(path):
            self.navigate(path)
            return
        extension = os.path.splitext(path)[1].lower()
        if extension in IMAGES or extension == '.pdf':
            self.record(path)
            self.close()
            self.on_open(path)
            return
        if extension in SOURCE:
            self.record(path)
            self.close(restore=False)
            self.on_open(path)
            return
        self.notice = 'No viewer yet for %s' % (
            extension or 'this file type')
        self.draw(keep=True)

    def field(self, key, text, how):
        if key == 'files-search' and how != 'typing':
            if self.query != text.strip():
                self.query = text.strip()
                self.limit = FIRST_BATCH
                self.draw()

    def pick(self, item):
        action, value = item
        if action == 'close':
            self.close()
        elif action == 'home':
            self.show_home()
        elif action == 'back':
            self.navigate(
                self.history.pop() if self.history else None,
                remember=False)
        elif action == 'open':
            self.choose(value)
        elif action == 'folder':
            self.navigate(value)
        elif action == 'star':
            self.favourite(value)
        elif action == 'view':
            old = self.views.get(self.folder, 'list')
            self.views[self.folder] = 'grid' if old == 'list' else 'list'
            self.storage['views'] = dict(self.views)
            self.draw()
        elif action == 'read':
            self.record(value)
            self.close()
            self.on_open(value)
        elif action == 'remove_recent':
            self.recents, self.removed_recent = remove_recent(
                self.recents, value)
            self.storage['recents'] = list(self.recents)
            self.draw(keep=True)
        elif action == 'undo_recent':
            self.recents = restore_recent(
                self.recents, self.removed_recent)
            self.removed_recent = None
            self.storage['recents'] = list(self.recents)
            self.draw(keep=True)
        elif action == 'recent':
            if os.path.isdir(value):
                self.close()
                self.on_open(value)
            else:
                self.choose(value)
        elif action == 'more':
            self.limit += FIRST_BATCH
            self.draw(keep=True)
        elif action == 'refresh':
            self.navigate(self.folder, remember=False)
        elif action == 'clear':
            self.query = ''
            self.draw()

    def button(self, label, action, style=''):
        return '<div class="button %s"%s>%s</div>' % (
            style, self.page.go(action), html.escape(label))

    def section(self, text):
        return '<div class="section">%s</div>' % html.escape(text)

    def star(self, path):
        active = path in self.favourites
        return '<div class="star %s"%s>%s</div>' % (
            'on' if active else '',
            self.page.go(('star', path)),
            '★' if active else '☆')

    def entry(self, row):
        return (
            '<div class="entry">'
            '<div class="entry-main"%s>'
            '<div class="art">%s</div>'
            '<div class="grow"><div class="name">%s</div>'
            '<div class="info">%s</div></div></div>%s</div>'
            % (self.page.go(('open', row['path'])),
               artwork(row), html.escape(row['name']),
               html.escape(row['info']), self.star(row['path'])))

    def home(self):
        parts = [
            '<div class="row"><div class="heading grow">Files</div>',
            self.button('Done', ('close', None)),
            '</div>',
            '<div class="dim">Your workspace</div>',
        ]
        recent = [
            path for path in self.recents if os.path.exists(path)]
        if recent:
            parts.append(self.section('CONTINUE'))
            parts.append('<div class="recent">')
            for path in recent:
                row = entry_data(path)
                parts.append(
                    '<div class="recent-item">'
                    '<div class="recent-remove" aria-label="Remove from Continue"%s>×</div>'
                    '<div class="recent-open"%s>'
                    '<div class="art">%s</div>'
                    '<div class="name">%s</div>'
                    '<div class="info">%s</div></div></div>'
                    % (self.page.go(('remove_recent', path)),
                       self.page.go(('recent', path)), artwork(row),
                       html.escape(row['name']), html.escape(row['info'])))
            parts.append('</div>')

        if self.removed_recent:
            removed_name = os.path.basename(self.removed_recent[1])
            parts.append(
                '<div class="recent-undo">'
                '<div class="removed-name">Removed %s from Continue</div>%s</div>'
                % (html.escape(removed_name),
                   self.button('Undo', ('undo_recent', None))))

        parts.append(self.section('FAVOURITES'))
        favourites = [
            entry_data(path) for path in self.favourites
            if os.path.exists(path)]
        if favourites:
            parts.append('<div class="group">')
            parts.extend(self.entry(row) for row in favourites)
            parts.append('</div>')
        else:
            parts.append(
                '<div class="empty"><span class="gold">☆</span>　'
                'Star a file or folder to keep it here.</div>')

        parts.append(self.section('LOCATIONS'))
        parts.append('<div class="locations">')
        for name, path, symbol, subtitle, colour in self.locations:
            if not os.path.isdir(path):
                continue
            parts.append(
                '<div class="location"%s>'
                '<div class="symbol" style="color:%s">%s</div>'
                '<div class="title">%s</div>'
                '<div class="dim">%s</div></div>'
                % (self.page.go(('folder', path)), colour,
                   symbol, html.escape(name), html.escape(subtitle)))
        parts.append('</div>')
        return ''.join(parts)

    def crumbs(self):
        base = self.root
        if self.cloud and (
                self.folder == self.cloud or
                self.folder.startswith(self.cloud + os.sep)):
            base = self.cloud
        label = 'iCloud' if base == self.cloud else 'Pythonista'
        segments = [(label, base)]
        relative = os.path.relpath(self.folder, base)
        current = base
        if relative != '.':
            for name in relative.split(os.sep):
                current = os.path.join(current, name)
                segments.append((name, current))
        return '<div class="crumbs">' + (
            '<span class="dim">›</span>'.join(
                '<div class="crumb"%s>%s</div>'
                % (self.page.go(('folder', path)), html.escape(name))
                for name, path in segments)
        ) + '</div>'

    def directory(self):
        grid = self.views.get(self.folder, 'list') == 'grid'
        name = os.path.basename(self.folder)
        parts = [
            '<div class="row">',
            self.button('‹', ('back', None), 'icon'),
            self.button('⌂ Home', ('home', None)),
            '<div class="grow"></div>',
            self.button('☷' if grid else '⊞', ('view', None), 'icon'),
            self.button('↻', ('refresh', None), 'icon'),
            self.button('Done', ('close', None)),
            '</div>',
            self.crumbs(),
            '<div class="row"><div class="heading grow">%s</div>%s</div>'
            % (html.escape(name), self.star(self.folder)),
            '<div class="space"></div>',
            fields.text(
                'files-search', self.query,
                placeholder='Search this folder…'),
        ]
        if self.query:
            parts.append('<div class="space"></div>')
            parts.append(self.button('Clear search', ('clear', None)))
        if self.loading:
            parts.append(self.section('READING FOLDER…'))
            return ''.join(parts)

        images = [
            row for row in self.rows if row['ext'] in IMAGES]
        if images:
            parts.append(
                '<div class="read"%s><span>Read this folder</span>'
                '<span>%d images　›</span></div>'
                % (self.page.go(('read', self.folder)), len(images)))

        rows = self.rows
        if self.query:
            term = self.query.casefold()
            rows = [row for row in rows if term in row['name'].casefold()]
        folders = sum(1 for row in rows if row['folder'])
        parts.append(self.section(
            '%d FOLDERS　·　%d FILES' % (folders, len(rows) - folders)))
        if not rows:
            parts.append(
                '<div class="empty">%s</div>'
                % ('No matching files.' if self.query else 'This folder is empty.'))
        else:
            parts.append('<div class="%s">' % ('grid' if grid else 'group'))
            parts.extend(self.entry(row) for row in rows[:self.limit])
            parts.append('</div>')
            if len(rows) > self.limit:
                parts.append('<div class="space"></div>')
                parts.append(self.button(
                    'Show more · %d remaining' % (len(rows) - self.limit),
                    ('more', None)))
        return ''.join(parts)

    def draw(self, keep=False):
        self.page = cards.Page()
        content = self.directory() if self.folder else self.home()
        notice = (
            '<div class="warning">%s</div>' % html.escape(self.notice)
            if self.notice else '')
        self.page.parts.append(
            '<div class="fb">' + notice + content + '</div>')
        self.tile.show(self.page, keep_scroll=keep)
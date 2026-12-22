"""Inline visual output and live Editorkit window discovery.

Role: gather, present · Part of: anvil/workstation

Render bounded thumbnails on a worker. All window discovery and
presentation happens on the window clock. No source is executed.
"""

import html
import os
import runpy


# ---- Settings ---------------------------------------------------------

THUMB_EDGE = 640
MAX_THUMBNAILS = 16
MAX_SOURCE_BYTES = 40 * 1024 * 1024
MAX_CACHE_CHARS = 5 * 1024 * 1024
JPEG_QUALITY = 80

IMAGE_EXTENSIONS = frozenset((
    '.png', '.jpg', '.jpeg', '.webp', '.gif',
    '.bmp', '.tif', '.tiff', '.heic', '.heif', '.avif',
))

IGNORE_KEYS = frozenset((
    'anvil', 'anvil_folio',
))

FOLIO = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'folio')


# ---- Thumbnail rendering ---------------------------------------------

def resolve(root, relative):
    root = os.path.realpath(root)
    path = os.path.realpath(os.path.join(root, relative))
    if os.path.commonpath((root, path)) != root:
        raise ValueError('Outside the workspace.')
    if not os.path.exists(path):
        raise FileNotFoundError('File is unavailable.')
    return path


def image_thumbnail(path, edge=THUMB_EDGE):
    import base64
    import io
    from PIL import Image, ImageOps

    if os.path.getsize(path) > MAX_SOURCE_BYTES:
        raise ValueError('Large image. Open in Folio.')

    with Image.open(path) as source:
        source.seek(0)
        if source.width * source.height > 48000000:
            raise ValueError('High-resolution image. Open in Folio.')
        source.thumbnail((edge, edge))
        picture = ImageOps.exif_transpose(source)

        if picture.mode in ('RGBA', 'LA') or 'transparency' in picture.info:
            picture = picture.convert('RGBA')
            paper = Image.new('RGB', picture.size, 'white')
            paper.paste(picture, mask=picture.getchannel('A'))
            picture = paper
        else:
            picture = picture.convert('RGB')

        stream = io.BytesIO()
        picture.save(stream, format='JPEG', quality=JPEG_QUALITY)
        encoded = base64.b64encode(stream.getvalue()).decode('ascii')
        return 'data:image/jpeg;base64,' + encoded


def targets(items):
    """Only eligible visual attachments. Never open source as an image."""
    found = []
    for item in items:
        if item.get('kind') != 'preview':
            continue
        if item.get('missing') or item.get('skipped'):
            continue
        path = item.get('path', '')
        ext = os.path.splitext(path)[1].lower()
        if item.get('folder') or ext == '.pdf' or ext in IMAGE_EXTENSIONS:
            found.append((int(item['number']), path))
        if len(found) >= MAX_THUMBNAILS:
            break
    return tuple(found)


def render_target(root, relative, renderer, collection):
    path = resolve(root, relative)
    if os.path.isdir(path):
        paths = collection['image_paths'](path)
        eligible = [
            entry for entry in paths
            if os.path.splitext(entry)[1].lower() in IMAGE_EXTENSIONS
        ]
        if not eligible:
            raise ValueError('No raster images in this folder.')
        for candidate in eligible[:5]:
            try:
                uri = image_thumbnail(candidate)
                return uri, '%d images' % len(eligible)
            except Exception:
                continue
        raise ValueError('Open collection in Folio.')

    ext = os.path.splitext(path)[1].lower()
    if ext == '.pdf':
        count = renderer['pdf_count'](path)
        uri = renderer['pdf_page'](path, 0, edge=THUMB_EDGE)
        return uri, 'Page 1 of %d' % count
    if ext in IMAGE_EXTENSIONS:
        return image_thumbnail(path), 'Image'
    raise ValueError('No inline renderer.')


def thumbnail_html(uri, caption):
    if not uri.startswith('data:image/jpeg;base64,'):
        raise ValueError('Unexpected thumbnail format.')
    return (
        '<div class="aw-thumb">'
        '<img draggable="false" src="%s">'
        '<div class="aw-thumb-caption">%s</div>'
        '</div>'
        % (html.escape(uri, quote=True), html.escape(caption)))


def render_work(run, stamp, root, requests):
    """A latest-request-wins worker. Deliver each preview as it finishes."""
    renderer = runpy.run_path(os.path.join(FOLIO, 'folio_render.py'))
    collection = runpy.run_path(os.path.join(FOLIO, 'folio_collection.py'))
    cache = {}
    used = 0

    for number, relative in requests:
        if run.cancelled:
            return
        try:
            if relative not in cache:
                uri, caption = render_target(
                    root, relative, renderer, collection)
                markup = thumbnail_html(uri, caption)
                if used + len(markup) > MAX_CACHE_CHARS:
                    raise ValueError('Preview budget reached.')
                used += len(markup)
                cache[relative] = markup
            markup = cache[relative]
        except Exception as error:
            markup = (
                '<div class="aw-thumb-error">%s</div>'
                % html.escape(str(error)[:140]))
        if run.cancelled:
            return
        run.put((stamp, number, markup))


# ---- Live window discovery -------------------------------------------

def windows():
    from editorkit.windows.window import live_windows
    return list(live_windows())


def window_rows(current, owner=None):
    rows = []
    for window in current:
        if window is owner:
            continue
        key = str(getattr(window, 'key', '') or '')
        if key in IGNORE_KEYS:
            continue
        place = getattr(window, 'place', '')
        if place in ('hidden', 'closed'):
            continue
        title = str(getattr(window, 'title', '') or key or 'Window')
        emoji = str(getattr(window, 'emoji', '') or '◇')
        rows.append({
            'id': id(window),
            'key': key,
            'title': title,
            'emoji': emoji,
            'place': place,
        })
    return rows


def new_rows(before, after):
    return [row for row in after if row['id'] not in before]


def window_card(page, row):
    location = {
        'panel': 'Editor',
        'console': 'Console',
        'dock': 'Docked',
        'pin': 'Minimised',
        'tray': 'Tray',
    }.get(row['place'], 'Live')

    return (
        '<div class="aw-window-card"%s>'
        '<div class="aw-window-icon">%s</div>'
        '<div class="aw-window-info">'
        '<div class="aw-window-title">%s</div>'
        '<div class="aw-window-place">%s</div>'
        '</div><div class="aw-window-arrow">↗</div></div>'
        % (page.go(('aw_window', row['id'])),
           html.escape(row['emoji']),
           html.escape(row['title']),
           html.escape(location)))


def window_list(page, rows, button):
    page.parts.append(
        '<div class="aw-reply">'
        '<div class="aw-title">Windows</div>'
        '<div class="aw-subtitle">Open Editorkit tools</div>')
    page.parts.append(
        '<div class="aw-actions">'
        + button(page, '‹ Run', ('aw_windows_close',))
        + button(page, 'Refresh', ('aw_windows_refresh',))
        + '</div>')

    if not rows:
        page.parts.append(
            '<div class="aw-card aw-prose">'
            'No other Editorkit windows are open.</div>')
    else:
        page.parts.append(
            '<div class="aw-kicker">Live · %d</div>' % len(rows))
        for row in rows:
            page.parts.append(window_card(page, row))
    page.parts.append('</div>')
    return page


# ---- Window-owned coordinator ----------------------------------------

class VisualOutput:
    def __init__(self, landing):
        from editorkit.job import Job

        self.landing = landing
        self.stamp = None
        self.signature = None
        self.previews = {}
        self.before = None
        self.run_windows = []
        self.window_stamp = None
        self.window_tile = None
        self.job = Job(
            landing.window, render_work,
            on_items=self.received,
            on_error=self.failed)

    def begin(self):
        self.job.cancel()
        self.stamp = None
        self.signature = None
        self.previews = {}
        self.run_windows = []
        self.window_stamp = None
        self.close_windows()
        try:
            self.before = {
                row['id'] for row in window_rows(
                    windows(), self.landing.window)
            }
        except Exception as error:
            self.before = None
            print('Anvil window inventory:', error)

    def discover(self, stamp):
        if self.window_stamp == stamp:
            return
        self.window_stamp = stamp
        self.run_windows = []
        if self.before is None:
            return
        try:
            now = window_rows(windows(), self.landing.window)
            self.run_windows = new_rows(self.before, now)
        except Exception as error:
            print('Anvil window discovery:', error)
        finally:
            self.before = None

    def prepare(self):
        model = self.landing.model
        if model is None or self.landing.live is not None:
            return
        stamp = model.stamp
        requests = targets(self.landing.items)
        signature = (stamp, requests)
        if self.signature == signature:
            return
        self.job.cancel()
        self.signature = signature
        self.stamp = stamp
        self.previews = {}
        if requests:
            root = (getattr(model, 'project_root', None)
                    or os.path.expanduser('~/Documents'))
            self.job.start(stamp, root, requests)

    def received(self, batch):
        model = self.landing.model
        if model is None or self.landing.live is not None:
            return
        if model.stamp != self.stamp:
            return
        updates = []
        for stamp, number, markup in batch:
            if stamp != self.stamp:
                continue
            selector = '#aw-preview-%d' % number
            self.previews[selector] = markup
            updates.append((selector, markup))
        if not updates:
            return

        if not self.landing.showing_history:
            self.patch(self.landing.board, updates)
        reply = getattr(self.landing, '_reply_tile', None)
        if (reply is not None
                and not getattr(self.landing, '_reply_raw', False)
                and getattr(self.landing, '_reply_stamp', None) == self.stamp):
            self.patch(reply, updates)

    def replay(self, tile):
        if self.previews and self.landing.model is not None:
            if self.landing.model.stamp == self.stamp:
                self.patch(tile, list(self.previews.items()))

    def patch(self, tile, updates):
        try:
            tile.patch_many(updates)
        except Exception as error:
            print('Anvil thumbnail patch:', error)

    def failed(self, error):
        print('Anvil visual worker:', error)

    def show_windows(self):
        from editorkit.web import cards, tiles
        from . import workstation

        rows = window_rows(windows(), self.landing.window)
        if self.window_tile is None:
            self.window_tile = tiles.Cards(
                self.landing.window,
                on_pick=self.landing.picked,
                extra_css=workstation.CSS + CSS)
            self.window_tile.page_margin = 0

        page = window_list(cards.Page(), rows, workstation.button)
        self.window_tile.show(page)
        if self.landing.window.sheet is not self.window_tile:
            self.landing.window.show_sheet(self.window_tile)

    def close_windows(self):
        if (self.window_tile is not None
                and self.landing.window.sheet is self.window_tile):
            self.landing.window.close_sheet()
        self.window_tile = None

    def activate(self, identity):
        for window in windows():
            if id(window) == identity:
                if window.place not in ('closed', 'hidden'):
                    self.close_windows()
                    window.show()
                    return True
        return False


CSS = """
.aw-attachment .aw-attachment-image {
    max-height: none;
    height: auto;
}
.aw-thumb {
    position: relative;
    overflow: hidden;
    margin: 0 12px 12px;
    border-radius: 11px;
    background: #0b1120;
}
.aw-thumb img {
    width: 100%;
    height: auto;
    max-height: 410px;
    object-fit: contain;
    display: block;
    pointer-events: none;
    -webkit-user-drag: none;
}
.aw-thumb-caption {
    position: absolute;
    right: 8px;
    bottom: 8px;
    border-radius: 8px;
    padding: 5px 8px;
    background: rgba(13,19,35,.85);
    color: #e3ebff;
    font: 600 11px -apple-system,sans-serif;
    pointer-events: none;
}
.aw-thumb-error {
    padding: 9px 14px 13px;
    color: #a6b6d3;
    background: #151f34;
    font: 13px/1.4 -apple-system,sans-serif;
}
.aw-window-card {
    display: flex;
    align-items: center;
    gap: 12px;
    border-radius: 16px;
    background: #151f34;
    border: 1px solid #253550;
    padding: 13px;
    margin: 9px 0;
    cursor: pointer;
    -webkit-user-select: none;
}
.aw-window-card:active {
    background: #202e49;
}
.aw-window-icon {
    width: 43px;
    min-width: 43px;
    height: 43px;
    display: flex;
    align-items: center;
    justify-content: center;
    border-radius: 12px;
    font-size: 24px;
    background: #202e49;
}
.aw-window-info {
    flex: 1;
    min-width: 0;
}
.aw-window-title {
    color: #eef3ff;
    font: 650 17px/1.35 -apple-system,sans-serif;
    overflow-wrap: anywhere;
}
.aw-window-place {
    color: #a6b6d3;
    margin-top: 3px;
    font: 13px -apple-system,sans-serif;
}
.aw-window-arrow {
    color: #8ab4ff;
    font-size: 21px;
}
.aw-work-tools .aw-action {
    font-size: 15px;
    gap: 4px;
    padding: 10px 5px;
}
@media (max-width: 315px) {
    .aw-work-tools .aw-action {
        font-size: 13px;
    }
}
"""
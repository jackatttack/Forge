"""Midnight workstation presentation and Folio integration.

Role: present · Part of: anvil/workstation

The run and its reply remain owned by Anvil. Folio is loaded only
when requested, so its absence cannot prevent a Forge run landing.
"""

import html
import os
import runpy


# ---- Appearance ---------------------------------------------------------

BACKGROUND = '#0d1323'
PANEL = '#151f34'
RAISED = '#202e49'
TEXT = '#eef3ff'
DIM = '#a6b6d3'
ACCENT = '#8ab4ff'
GOOD = '#66dfbf'
BAD = '#ff91a0'
VIOLET = '#bd9bff'

FOLIO_READER = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            'folio', 'folio_reader.py')
FILE_LIMIT = 24

SOURCE_EXTENSIONS = frozenset((
    '.py', '.pyw', '.txt', '.md', '.json', '.js', '.mjs',
    '.css', '.html', '.xml', '.csv', '.svg', '.yaml', '.yml',
    '.toml', '.ini', '.log', '.rst', '.sql',
))

MEDIA_EXTENSIONS = frozenset((
    '.pdf', '.png', '.jpg', '.jpeg', '.webp', '.gif',
    '.bmp', '.tif', '.tiff', '.heic',
))


CSS = """
.av-page, .aw-reply {
    --bg: #0d1323;
    --background: #0d1323;
    --panel: #151f34;
    --wash: #1b2841;
    --surface: #151f34;
    --text: #eef3ff;
    --muted: #a6b6d3;
    --line: #293853;
    --accent: #8ab4ff;
    --link: #8ab4ff;
    box-sizing: border-box;
    background: #0d1323;
    color: #eef3ff;
    font-family: -apple-system, BlinkMacSystemFont, sans-serif;
    font-size: 16px;
    line-height: 1.42;
    min-height: 100vh;
    padding: 13px 12px 30px;
    -webkit-text-size-adjust: 100%;
}
.av-page *, .aw-reply * {
    box-sizing: border-box;
}
.av-page .av-hero {
    border-radius: 19px;
    margin: 0 0 12px;
    padding: 15px;
}
.av-page .av-hero-words {
    font-size: 23px;
    font-weight: 750;
    letter-spacing: -.6px;
}
.av-page .av-hero-when {
    font-size: 14px;
    font-weight: 500;
}
.av-page .av-hero-stamp {
    color: #a6b6d3;
    font-size: 11px;
}
.av-page .av-fact {
    border-radius: 12px;
}
.av-page .av-wait {
    margin: 10px 0;
    padding: 15px;
    background: #151f34;
    border: 1px solid #1e2d48;
    border-radius: 17px;
    overflow-wrap: anywhere;
}
.av-page .av-wait-line {
    align-items: flex-start;
    gap: 10px;
}
.av-page .av-wait-text {
    color: #eef3ff;
    font: 600 18px/1.35 -apple-system, sans-serif;
    letter-spacing: -.27px;
}
.av-page .av-num {
    color: #bd9bff;
    font: 700 12px/1.5 -apple-system, sans-serif;
}
.av-page .av-choices {
    display: flex;
    flex-wrap: wrap;
    gap: 7px;
    margin-top: 12px;
}
.av-page .av-choice {
    background: #202e49;
    color: #c8d9f5;
    font: 600 15px/1.35 -apple-system, sans-serif;
    min-height: 42px;
    border: 0;
    border-radius: 12px;
    padding: 11px 14px;
}
.av-page .av-choice.on {
    background: #8ab4ff;
    color: #101a2d;
}
.av-page .av-choice.av-scale {
    min-width: 39px;
    padding: 11px 9px;
}
.av-page .av-answer {
    color: #8ab4ff;
    font-size: 17px;
    font-weight: 650;
}
.av-page .av-typed {
    color: #d6e2fa;
    font-size: 16px;
    white-space: pre-wrap;
}
.av-page .av-check {
    min-height: 40px;
}
.av-page .ek-input {
    color: #eef3ff;
    background: #101a2d;
    border-radius: 12px;
    font: 400 16px/1.45 -apple-system, sans-serif;
    padding: 12px;
}
.av-page .ek-input::placeholder {
    color: #8295b7;
}
.av-page .av-tool, .av-page .av-copy {
    border-radius: 12px;
    font-family: -apple-system, sans-serif;
}
.av-page .av-tool.primary {
    background: #8ab4ff;
    color: #101a2d;
    font-weight: 700;
}
.av-page .av-op {
    border-radius: 14px;
}
.av-page .av-why {
    color: #b4c8e8;
    font: 400 14px/1.45 -apple-system, sans-serif;
}
.av-page .av-cause {
    background: #261d31;
    box-shadow: inset 3px 0 #ff91a0;
    border-radius: 14px;
}
.aw-actions {
    display: flex;
    gap: 8px;
    margin: 12px 0;
}
.aw-action {
    display: flex;
    align-items: center;
    justify-content: center;
    flex: 1;
    min-width: 0;
    min-height: 46px;
    padding: 10px 8px;
    border-radius: 13px;
    background: #202e49;
    color: #bed4fa;
    font: 650 16px/1.25 -apple-system, sans-serif;
    cursor: pointer;
    -webkit-user-select: none;
}
.aw-action:active, .aw-file:active {
    opacity: .68;
    transform: scale(.98);
}
.aw-action.primary {
    background: #8ab4ff;
    color: #101a2d;
}
.aw-kicker {
    margin: 19px 2px 9px;
    color: #a6b6d3;
    font: 750 11px/1.3 -apple-system, sans-serif;
    letter-spacing: 1.65px;
    text-transform: uppercase;
}
.aw-file-strip {
    display: flex;
    gap: 8px;
    overflow-x: auto;
    -webkit-overflow-scrolling: touch;
    padding: 0 0 5px;
    scrollbar-width: none;
}
.aw-file-strip::-webkit-scrollbar {
    display: none;
}
.aw-file {
    flex: 0 0 149px;
    min-width: 0;
    background: #151f34;
    border: 1px solid #21304b;
    padding: 12px;
    border-radius: 15px;
    cursor: pointer;
    -webkit-user-select: none;
}
.aw-file-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 11px;
}
.aw-ext {
    font: 750 11px/1.2 -apple-system, sans-serif;
    letter-spacing: .6px;
    padding: 5px 7px;
    color: #8ab4ff;
    background: #213554;
    border-radius: 7px;
}
.aw-ext.media {
    color: #66dfbf;
    background: #173b3d;
}
.aw-ext.pdf {
    color: #ffacb6;
    background: #402737;
}
.aw-file-state {
    color: #a6b6d3;
    font: 500 11px -apple-system, sans-serif;
}
.aw-file-state.changed {
    color: #66dfbf;
}
.aw-name {
    color: #eef3ff;
    font: 650 15px/1.3 -apple-system, sans-serif;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}
.aw-parent {
    color: #a6b6d3;
    margin-top: 4px;
    font: 400 12px/1.25 -apple-system, sans-serif;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}
.aw-title {
    color: #eef3ff;
    font: 750 27px/1.2 -apple-system, sans-serif;
    letter-spacing: -.7px;
}
.aw-subtitle {
    color: #a6b6d3;
    font: 450 14px/1.45 -apple-system, sans-serif;
    margin-top: 5px;
}
.aw-card {
    background: #151f34;
    border-radius: 16px;
    padding: 15px;
    margin: 9px 0;
    overflow-wrap: anywhere;
}
.aw-question {
    color: #b1c3df;
    font: 500 15px/1.4 -apple-system, sans-serif;
    white-space: pre-wrap;
}
.aw-value {
    color: #8ab4ff;
    font: 650 18px/1.4 -apple-system, sans-serif;
    margin-top: 7px;
    white-space: pre-wrap;
}
.aw-value.positive { color: #66dfbf; }
.aw-value.pending { color: #a6b6d3; }
.aw-prose {
    color: #eef3ff;
    font: 400 16px/1.5 -apple-system, sans-serif;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
}
.aw-raw {
    background: #0a1020;
    border-radius: 12px;
    color: #becde6;
    padding: 12px;
    font: 12px/1.5 Menlo, monospace;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
}
.aw-reply details summary {
    color: #a6b6d3;
    padding: 14px 0;
    font: 600 14px -apple-system, sans-serif;
}
"""


def paint(window):
    """Use Midnight on this window without changing the editor theme."""
    if hasattr(window, 'set_panel_look'):
        window.set_panel_look(
            panel=PANEL, button=RAISED, text=TEXT,
            accent=ACCENT, dim=DIM, edge=RAISED)
    if hasattr(window, 'set_full_look'):
        window.set_full_look(
            background=BACKGROUND, button=RAISED,
            text=TEXT, accent=ACCENT)


def button(page, label, action, primary=False):
    style = 'aw-action primary' if primary else 'aw-action'
    return '<div class="%s"%s>%s</div>' % (
        style, page.go(action), html.escape(label))


def file_card(page, path, changed=False):
    name = os.path.basename(path)
    parent = os.path.basename(os.path.dirname(path)) or 'Workspace'
    extension = os.path.splitext(name)[1].lower()
    kind = 'pdf' if extension == '.pdf' else (
        'media' if extension in MEDIA_EXTENSIONS else '')
    label = extension.lstrip('.').upper()[:7] or 'FILE'
    return (
        '<div class="aw-file"%s>'
        '<div class="aw-file-top">'
        '<span class="aw-ext %s">%s</span>'
        '<span class="aw-file-state %s">%s</span></div>'
        '<div class="aw-name">%s</div>'
        '<div class="aw-parent">%s</div></div>'
        % (page.go(('folio_path', path)),
           kind, html.escape(label),
           'changed' if changed else '',
           'Edited' if changed else 'View',
           html.escape(name), html.escape(parent)))


def add_workspace(page, paths, edited):
    """Add direct access to the viewer and the run's real files."""
    parts = [
        '<div class="aw-actions aw-work-tools">',
        button(page, 'Files', ('folio_home',)),
        button(page, 'Windows', ('aw_windows',)),
        button(page, 'Reply →', ('workstation_reply',), True),
        '</div>',
    ]
    paths = list(dict.fromkeys(
        path for path in paths if isinstance(path, str) and path))
    if paths:
        parts.append('<div class="aw-kicker">Files in this run · %d</div>'
                     % len(paths))
        parts.append('<div class="aw-file-strip">')
        for path in paths[:FILE_LIMIT]:
            parts.append(file_card(page, path, path in edited))
        parts.append('</div>')
    page.parts.append(''.join(parts))


def reply_body(raw):
    """Render the same reply text that the existing clipboard action sends."""
    parts = []
    prose = []

    def flush():
        if prose:
            text = '\n'.join(prose).strip()
            if text:
                parts.append(
                    '<div class="aw-card aw-prose">%s</div>'
                    % html.escape(text))
            prose.clear()

    body_started = False
    free_text = False
    for line in raw.splitlines():
        if not body_started:
            if line.startswith('=== REPLY') or line.startswith('Run:'):
                continue
            if not line.strip():
                continue
            body_started = True

        if line.strip() in ('NOTES', 'BOARD') and not free_text:
            flush()
            parts.append(
                '<div class="aw-kicker">%s</div>'
                % html.escape(line.strip()))
            free_text = True
            continue

        if not free_text and ' -> ' in line:
            flush()
            question, answer = line.split(' -> ', 1)
            tone = ''
            if answer.strip() == 'done':
                tone = 'positive'
            elif answer.strip() in ('not done', 'not answered'):
                tone = 'pending'
            parts.append(
                '<div class="aw-card">'
                '<div class="aw-question">%s</div>'
                '<div class="aw-value %s">%s</div></div>'
                % (html.escape(question), tone, html.escape(answer)))
        else:
            prose.append(line)
    flush()
    if not parts:
        parts.append(
            '<div class="aw-card aw-prose">'
            'Answer a question or add a note on the Run page.</div>')
    return ''.join(parts)


def reply_page(page, stamp, raw):
    parts = [
        '<div class="aw-reply">',
        '<div class="aw-title">Your reply</div>',
        '<div class="aw-subtitle">%s</div>' % html.escape(str(stamp)),
        '<div class="aw-actions">',
        button(page, '‹ Run', ('workstation_back',)),
        button(page, 'Copy with reply', ('copy_reply',), True),
        '</div>',
        reply_body(raw),
        '<details><summary>View raw reply</summary>',
        '<div class="aw-raw">%s</div></details>' % html.escape(raw),
        '<div class="aw-actions">',
        button(page, 'Copy packet', ('copy_packet',)),
        button(page, 'Copy with reply', ('copy_reply',), True),
        '</div></div>',
    ]
    page.parts.append(''.join(parts))
    return page


EDIT_REPLY_CSS = """
.av-page .av-tool.primary {
    border-color: transparent !important;
    box-shadow: none !important;
}
.aw-edit {
    padding-bottom: 42px;
}
.aw-edit .aw-heading {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
}
.aw-edit .aw-progress {
    color: #66dfbf;
    font: 650 14px/1.3 -apple-system,sans-serif;
}
.aw-edit .aw-track {
    margin: 13px 0 17px;
    background: #202e49;
    border-radius: 6px;
    height: 4px;
    overflow: hidden;
}
.aw-edit .aw-fill {
    height: 100%;
    background: #66dfbf;
    border-radius: 6px;
}
.aw-edit .av-done .av-wait-text {
    font-size: 15px;
    font-weight: 500;
    color: #b1c3df;
}
.aw-edit .av-done .av-answer {
    margin: 8px 0 0 25px;
    font-size: 18px;
    font-weight: 650;
    color: #8ab4ff;
}
.aw-edit .av-done {
    cursor: pointer;
}
.aw-edit .av-check.on .av-wait-text {
    color: #c5e8df;
}
.aw-edit .av-check.on .av-box {
    color: #66dfbf;
}
.aw-edit .av-check-alt {
    margin-top: -4px;
    margin-bottom: 12px;
}
.aw-edit .av-check-alt .av-choice {
    font-size: 13px;
    min-height: 34px;
    padding: 8px 12px;
}
.aw-edit .aw-hint {
    color: #a6b6d3;
    font: 400 13px/1.45 -apple-system,sans-serif;
    margin: 10px 2px 16px;
}
.aw-edit .aw-bottom {
    padding-top: 4px;
}
.aw-edit .aw-raw {
    margin-bottom: 15px;
}
.aw-edit .aw-board {
    background: #151f34;
    border-radius: 14px;
    padding: 13px;
    color: #d1def5;
    font: 15px/1.45 -apple-system,sans-serif;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
}
"""

CSS += EDIT_REPLY_CSS


def editable_reply(page, stamp, items, answers, unfolded,
                   page_module, item_module):
    """An editable reply using the same records and controls as Run."""
    questions = [
        item for item in items
        if item.get('kind') in item_module.ANSWERABLE
        or item.get('kind') == 'preview'
        or (item.get('kind') == 'open' and item.get('skipped'))
    ]
    total = len(item_module.answerable(items))
    answered = item_module.answered_count(items, answers)
    percent = 100.0 * answered / total if total else 0

    parts = [
        '<div class="av-page aw-reply aw-edit">',
        '<div class="aw-heading">',
        '<div class="aw-title">Your reply</div>',
    ]
    if total:
        parts.append(
            '<div class="aw-progress">%d / %d</div>'
            % (answered, total))
    parts.extend([
        '</div>',
        '<div class="aw-subtitle">%s</div>' % html.escape(str(stamp)),
        '<div class="aw-actions">',
        button(page, '‹ Run', ('workstation_back',)),
        button(page, 'Copy reply', ('copy_reply',), True),
        '</div>',
    ])

    if total:
        parts.append(
            '<div class="aw-track"><div class="aw-fill" '
            'style="width:%.2f%%"></div></div>' % percent)

    if questions:
        parts.append(
            '<div class="aw-hint">Tap an answer to change it. '
            'Your changes are saved with this run.</div>')
        for item in questions:
            answer = answers.get(str(item['number'])) or {}
            parts.append(page_module.waiting_html(
                page, item, answer, unfolded))

    parts.append('<div class="aw-kicker">Your notes</div>')
    parts.append(page_module.notes_html(
        page, item_module.notes_of(answers)))

    picked = item_module.board_of(answers)
    if picked:
        parts.append('<div class="aw-kicker">From your board</div>')
        parts.append(page_module.board_picks_html(page, picked))

    parts.extend([
        '<div class="aw-bottom">',
        '<div class="aw-actions">',
        button(page, 'Raw reply', ('reply_raw',)),
        button(page, 'Copy packet', ('copy_packet',)),
        '</div>',
        '<div class="aw-actions">',
        button(page, 'Copy packet with reply', ('copy_reply',), True),
        '</div>',
        '<div class="aw-actions">',
        button(page, '‹ Back to run', ('workstation_back',)),
        '</div>',
        '</div></div>',
    ])
    page.parts.append(''.join(parts))
    return page


def raw_reply_page(page, stamp, raw):
    page.parts.append(''.join([
        '<div class="aw-reply">',
        '<div class="aw-title">Raw reply</div>',
        '<div class="aw-subtitle">%s</div>' % html.escape(str(stamp)),
        '<div class="aw-actions">',
        button(page, '‹ Edit reply', ('reply_edit',)),
        button(page, 'Copy reply', ('copy_reply',), True),
        '</div>',
        '<div class="aw-raw">%s</div>' % html.escape(raw),
        '<div class="aw-actions">',
        button(page, '‹ Edit reply', ('reply_edit',)),
        '</div></div>',
    ]))
    return page
ATTACHMENT_CSS = """
.aw-attachment {
    margin: 14px 0;
    overflow: hidden;
    border-radius: 18px;
    background: #151f34;
    border: 1px solid #263957;
}
.aw-attachment-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 13px 15px 0;
}
.aw-attachment-kind {
    font: 750 11px -apple-system,sans-serif;
    color: #bd9bff;
    letter-spacing: 1.5px;
}
.aw-attachment-number {
    color: #91a7c9;
    font: 600 12px -apple-system,sans-serif;
}
.aw-attachment-main {
    padding: 15px;
    display: flex;
    align-items: center;
    gap: 14px;
}
.aw-attachment-icon {
    width: 58px;
    min-width: 58px;
    height: 70px;
    display: flex;
    align-items: center;
    justify-content: center;
    border-radius: 13px;
    border: 1px solid #3b557e;
    background: #203553;
    color: #a9cbff;
    font: 750 13px -apple-system,sans-serif;
}
.aw-attachment-icon.pdf {
    background: #3c2535;
    border-color: #664052;
    color: #ffadba;
}
.aw-attachment-icon.image {
    background: #153839;
    border-color: #275455;
    color: #78e5c8;
}
.aw-attachment-words {
    flex: 1;
    min-width: 0;
}
.aw-attachment-title {
    color: #eef3ff;
    font: 650 18px/1.3 -apple-system,sans-serif;
    overflow-wrap: anywhere;
}
.aw-attachment-path {
    color: #a6b6d3;
    font: 12px/1.45 -apple-system,sans-serif;
    margin-top: 5px;
    overflow-wrap: anywhere;
}
.aw-attachment-open {
    margin: 0 13px 13px;
    border-radius: 12px;
    background: #233958;
    color: #a6c9ff;
    padding: 13px;
    text-align: center;
    font: 650 16px -apple-system,sans-serif;
}
.aw-attachment-open.disabled {
    background: #2a2538;
    color: #ffafbc;
}
.aw-attachment[data-go]:active {
    opacity: .75;
}
.aw-attachment-image {
    width: 100%;
    display: block;
    max-height: 410px;
    object-fit: contain;
    background: #0b1120;
}
.aw-attachment-image:empty {
    display: none;
}
"""

CSS += ATTACHMENT_CSS


def attachment_html(page, item):
    """A path-backed attachment. Never runs the referenced file."""
    path = item.get('path', '')
    name = os.path.basename(path.rstrip('/'))
    ext = os.path.splitext(name)[1].lower()
    title = item.get('text') or name
    if item.get('folder'):
        kind, icon = 'image', 'SET'
    elif ext == '.pdf':
        kind, icon = 'pdf', 'PDF'
    elif ext in MEDIA_EXTENSIONS:
        kind, icon = 'image', ext[1:].upper()
    else:
        kind, icon = 'source', ext[1:].upper()[:7] or 'FILE'

    unavailable = item.get('missing') or item.get('skipped')
    action = '' if unavailable else page.go(('folio_path', path))
    label = 'Open in Folio ↗'
    if item.get('missing'):
        label = 'Attachment unavailable'
    elif item.get('skipped'):
        label = 'Held because the run failed'
    elif item.get('folder'):
        label = 'Browse collection ↗'
    elif kind == 'source':
        label = 'Inspect file ↗'

    return (
        '<div class="aw-attachment"%s>'
        '<div class="aw-attachment-head">'
        '<span class="aw-attachment-kind">%s</span>'
        '<span class="aw-attachment-number">%s</span></div>'
        '<div class="aw-attachment-main">'
        '<div class="aw-attachment-icon %s">%s</div>'
        '<div class="aw-attachment-words">'
        '<div class="aw-attachment-title">%s</div>'
        '<div class="aw-attachment-path">%s</div>'
        '</div></div>'
        '<div class="aw-attachment-image" id="aw-preview-%d"></div>'
        '<div class="aw-attachment-open%s">%s</div></div>'
        % (action,
           'VISUAL REVIEW' if item.get('review') else 'PREVIEW',
           html.escape(str(item.get('number', ''))),
           kind, html.escape(icon),
           html.escape(title), html.escape(path),
           int(item.get('number', 0)),
           ' disabled' if unavailable else '',
           html.escape(label)))
def resolve_file(root, relative):
    if not isinstance(relative, str) or not relative:
        raise ValueError('No file was selected.')
    root = os.path.realpath(root)
    path = os.path.realpath(os.path.join(root, relative))
    if os.path.commonpath((root, path)) != root:
        raise ValueError('Choose this file through Files.')
    if not (os.path.isfile(path) or os.path.isdir(path)):
        raise FileNotFoundError('This file is no longer available.')
    return path


def open_folio(landing, relative=None):
    """Open or reuse the reader owned by this Anvil window."""
    documents = os.path.expanduser('~/Documents')
    root = getattr(landing.model, 'project_root', None) or documents
    path = resolve_file(root, relative) if relative else None
    reader = getattr(landing, '_folio_reader', None)
    if (reader is not None
            and reader.window.place not in ('closed', 'hidden')):
        reader.window.show()
        reader.show_target(path, home=path is None)
        return reader

    if not os.path.isfile(FOLIO_READER):
        raise FileNotFoundError('Folio reader is unavailable.')
    module = runpy.run_path(FOLIO_READER)
    reader = module['main'](
        initial_path=path, browse_home=path is None,
        owner=landing.window, root=root)
    landing._folio_reader = reader
    return reader
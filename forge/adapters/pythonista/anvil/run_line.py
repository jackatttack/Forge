"""The run as a line you follow down: Anvil's run page in the forge look.

Role: present · Part of: anvil/run_line · Pure

    page = build_page(model, unfolded, items=items, answers=answers)

Takes and returns what page.build_page does, and hands back the same taps, so the
window needs no change to show it. paint(window) and dress(page) give the header and
Anvil's other pages the same colours. The page answers three questions in order: what
happened, to what, and what next.

    the head     one large figure and one sentence
    the line     one stop for each file, however many edits it had. A stop shows a
                 name, a place and a bar for each edit. A tap opens the rest
    the bar      the next step, always under the thumb. page.bar says what it offers.
                 With native_bar=True the page leaves it out, because
                 run_line_native.py draws it under the page instead

Colour carries what words would repeat. A stop is hot when it happened, red where the
run broke and cold where it never ran. A bar is pink for a file written whole, violet
for an edit. Text a person did not ask for stays folded.

Fold names, beside page.py's: ('file', path), ('op', number), 'files', 'more',
'looked', ('dryrun', path), ('dryrun-code', number), 'dryrun-steps'.
"""

import difflib
import os
import re
from contextlib import contextmanager
from types import SimpleNamespace

from editorkit.web import cards

from . import dryrun_page
from . import items as run_items
from . import page as run_page
from . import renders
from . import visual_output

escape = cards.escape


# ---- Settings (editable) -----------------------------------------------

TEXT = 1.18                        # how big the words are. 1 is the first version
FILES_SHOWN = 7                    # more than this fold into one stop
FAILED_LINES = 4                   # lines of the text a failed edit looked for
CLOSE_ENOUGH = 0.45                # how alike a line must be to be called closest

HOT, RED, SPARK = '#ff9f43', '#ff5b4a', '#f7d774'
CALM, ASK, COLD = '#6fae7a', '#8ab4ff', '#4a4138'
WHOLE, EDIT = '#e879c9', '#b794f6'
RAN, LOOKED = '#fbab7e', '#7dd3fc'

NOT_FOUND = 'FAILED_NOT_FOUND'             # what Forge calls text it could not find


# ---- The page ----------------------------------------------------------

def build_page(model, unfolded=(), arriving=False, items=(), answers=None,
               history=None, live_windows=(), native_bar=False):
    unfolded, items, answers = set(unfolded), list(items), answers or {}
    page = cards.Page()
    page.is_forge_line = True
    page.parts.append('<style>%s</style>' % scaled(CSS))
    if dryrun_page.is_dry_run(model):
        colour, stops, bar = dry_run(page, model, unfolded)
        head = dry_head(model)
    else:
        colour = HOT if model.verdict[1] == 'success' else RED
        head = run_head(model, items, answers)
        stops = questions(page, items, answers, unfolded)
        stops += opened(page, live_windows) + run_stops(page, model, unfolded)
        bar = run_bar(page, model, colour, items, answers, unfolded, history)
    page.parts.append(
        '<div class="fl%s" style="--c:%s">%s<div class="fl-line">%s</div>%s%s</div>' % (
            ' fl-arrive' if arriving else '', colour, head, ''.join(stops),
            notes(page, answers) + foot(model), '' if native_bar else bar))
    return page


def stop(page, colour, title, words='', right='', bars=(), body='', fold=None,
         is_open=False, kind=''):
    """One stop on the line. fold makes the whole of its top a tap that opens it."""
    go = page.go(run_page.fold_item(fold)) if fold is not None else ''
    return ('<div class="fl-stop%s%s" style="--n:%s"%s><div class="fl-top"%s>'
            '<div class="fl-title">%s</div>%s%s</div>%s%s%s</div>' % (
                kind, ' open' if is_open else '', colour,
                ' data-fold="%s"' % escape(repr(fold)) if fold is not None else '', go,
                escape(title), right,
                '<span class="fl-turn">›</span>' if fold is not None else '',
                '<div class="fl-words">%s</div>' % escape(words) if words else '',
                bars_html(bars), '<div class="fl-body">%s</div>' % body if body else ''))


def bars_html(colours):
    if not colours:
        return ''
    return '<div class="fl-bars">%s</div>' % ''.join(
        '<i style="background:%s"></i>' % colour for colour in colours)


def sizes(added, removed):
    return '<span class="fl-size">%s%s</span>' % (
        '<b>+%d</b>' % added if added else '', '<em>−%d</em>' % removed if removed else '')


def pills(page, buttons):
    return '<div class="fl-pills">%s</div>' % ''.join(
        '<span class="fl-pill %s"%s>%s</span>' % (kind, page.go(item), escape(label))
        for label, item, kind in buttons)


def box(title, lines, colour):
    return '<div class="fl-box"><small>%s</small><pre style="color:%s">%s</pre></div>' % (
        escape(title), colour, escape('\n'.join(lines)))


def place(path):
    """The last two folders: enough to tell files apart, short enough to read."""
    return '/'.join(os.path.dirname(path).split('/')[-2:]) or 'project root'


# ---- The head ----------------------------------------------------------

def head_html(figure, words, under):
    small = ' style="font-size:%dpx"' % (58 if len(figure) < 8 else 44) if len(figure) > 4 else ''
    return ('<div class="fl-head"><div class="fl-figure"%s>%s</div><div class="fl-said">%s</div>'
            '<div class="fl-under">%s</div></div>' % (
                small, escape(figure), escape(words), escape(under)))


def run_head(model, items, answers):
    when = run_page.stamp_words(model.stamp)
    files, total = len(run_page.changed_files(model)), len(model.rows)
    if model.verdict[1] != 'success':
        broke = next((row for row in model.rows if row.tone == 'danger'), None)
        if broke is None and not total:
            return head_html('0', 'Nothing ran', 'Forge could not read this bundle')
        kept = sum(row.tone == 'success' for row in model.rows)
        never = sum(row.tone == 'warning' for row in model.rows)
        said = '%s applied and kept' % run_page.plural(kept, 'step')
        if never:
            said += ', %d never ran' % never
        return head_html('%d/%d' % ((broke or model.rows[-1]).number, total),
                         'Stopped here' if broke else 'Partly done', said)
    waiting = len(run_items.answerable(items)) - run_items.answered_count(items, answers)
    under = 'Clean. All %s applied, %s' % (run_page.plural(total, 'step'), when.split(' · ')[0])
    if waiting > 0:
        under = 'Clean. %s for you' % run_page.plural(waiting, 'question')
    if files:
        return head_html(str(files), 'file changed' if files == 1 else 'files changed', under)
    return head_html(str(total), 'step done, no files changed' if total == 1 else
                     'steps done, no files changed', under)


# ---- The line ----------------------------------------------------------

def run_stops(page, model, unfolded):
    """Files, scripts and looks in the order they first happened."""
    by_path = dict(run_page.changed_files(model))
    paths = list(by_path)
    hidden = [] if 'files' in unfolded else paths[FILES_SHOWN:]
    if len(hidden) == 1:
        hidden = []                             # a fold that hides one saves nothing
    look_run = run_page.is_look_run(model)
    looked = [row for row in model.rows if row.tone == 'success' and is_look(row)]
    never = [row for row in model.rows if row.tone == 'warning']
    stops, done = [], set()
    for row in model.rows:
        if row.tone == 'danger':
            stops.append(broken(page, model, row, unfolded))
        elif row.tone == 'warning':
            if row is never[0]:
                stops.append(never_ran(never))
        elif row.path in by_path and row.op in run_page.EDIT_OPS:
            if row.path in done:
                continue
            done.add(row.path)
            if row.path not in hidden:
                stops.append(file_stop(page, row.path, by_path[row.path], unfolded))
            elif row.path == hidden[0]:
                stops.append(more_files(page, hidden, by_path))
        elif row.op == 'RUN':
            stops.append(ran(page, row, unfolded))
        elif is_look(row) and not look_run and len(looked) > 1:
            if row is looked[0]:
                stops.append(looks(page, looked, unfolded))
        elif row.op not in ('EDITOR', 'WORKSPACE') or look_run:
            stops.append(plain(page, row, unfolded, look_run and len(looked) == 1))
    return stops


def is_look(row):
    return row.op not in run_page.MUTATING_OPS + ('RUN', 'EDITOR', 'WORKSPACE')


def whole_change(path, rows):
    """All of a run's edits to one file as a single change, or None."""
    found = [change for row in rows for change in
             (getattr(row, 'result', None) or {}).get('touched') or []
             if change.get('rel') == path and not change.get('root')]
    if not found or 'after' not in found[-1]:
        return None
    return dict(found[-1], before=found[0].get('before'),
                existed_before=found[0].get('existed_before', True))


def counted(change, rows):
    if change is None:
        parts = [run_page.edit_lines(row) for row in rows]
        return sum(len(new) for old, new in parts), sum(len(old) for old, new in parts)
    before, after = (str(change.get(side) or '').splitlines() for side in ('before', 'after'))
    added = removed = 0
    for tag, a1, a2, b1, b2 in difflib.SequenceMatcher(
            None, before, after, autojunk=False).get_opcodes():
        if tag != 'equal':
            added, removed = added + b2 - b1, removed + a2 - a1
    return added, removed


def file_stop(page, path, rows, unfolded):
    fold = ('file', path)
    change = whole_change(path, rows)
    is_new = change is not None and not change['existed_before']
    gone = change is not None and not change.get('existed_after', True)
    where = 'New, in ' if is_new else 'Deleted from ' if gone else ''
    line = rows[-1].start_line or 1
    is_open = fold in unfolded
    body = file_body(page, path, rows, change, gone, line, unfolded) if is_open else ''
    return stop(page, RED if gone else HOT, os.path.basename(path), where + place(path),
                right=sizes(*counted(change, rows)),
                bars=[WHOLE if row.op == 'WRITE' else EDIT for row in rows],
                body=body, fold=fold, is_open=is_open)


def file_body(page, path, rows, change, gone, line, unfolded):
    whys = dict.fromkeys(str((row.parsed_op.get('directives') or {}).get('WHY') or '')
                         for row in rows)
    said = ''.join('<p class="fl-why">%s</p>' % escape(why) for why in whys if why)
    buttons = [] if gone else [('Open source', run_page.open_item(path, line), 'main')]
    if len(rows) == 1 and not gone:
        buttons.append(('Beside the code', ('show_op', rows[0].number), ''))
    buttons.append(('Copy path', ('copy_text', path, 'Path copied: %s' % path), ''))
    context = renders.RenderContext(run_page.open_item, run_page.fold_item, unfolded)
    drawn = change and renders.edit_html(
        page, SimpleNamespace(result={'touched': [change]}), {}, context)
    return said + pills(page, buttons) + '<div class="fl-diff">%s</div>' % (
        drawn or ''.join(run_page.plain_output_html(row) for row in rows))


def more_files(page, paths, by_path):
    names = [os.path.basename(path) for path in paths]
    shown = ', '.join(names[:3]) + (' and %d more' % (len(names) - 3) if len(names) > 3 else '')
    return stop(page, COLD, run_page.plural(len(paths), 'more file'), shown, fold='files',
                bars=[WHOLE if by_path[path][0].op == 'WRITE' else EDIT for path in paths])


def last_words(row):
    """The last line a script printed: usually the one that says how it went."""
    data = getattr(row, 'data', None) or {}
    text = str(data.get('stdout') or '') or row.preview
    lines = [line.strip() for line in text.splitlines()
             if line.strip() and not line.startswith(('--- ', 'RUN '))]
    return lines[-1][:90] if lines else 'It printed nothing'


def ran(page, row, unfolded):
    name = os.path.basename((row.path or row.target).split(' ')[0])
    fold = ('op', row.number)
    is_open = fold in unfolded
    seconds = '' if row.seconds is None else '<span class="fl-size">%.1fs</span>' % row.seconds
    return stop(page, RAN, 'Ran ' + name, last_words(row), right=seconds, fold=fold,
                is_open=is_open, body=output(page, row, unfolded) if is_open else '')


def output(page, row, unfolded):
    context = renders.RenderContext(run_page.open_item, run_page.fold_item, unfolded)
    return renders.detail_html(page, row, context) or run_page.plain_output_html(row)


def looks(page, rows, unfolded):
    is_open = 'looked' in unfolded
    names = list(dict.fromkeys(
        '%s %s' % (row.op, os.path.basename(row.target) or row.target) for row in rows))
    body = ''.join(plain(page, row, unfolded) for row in rows) if is_open else ''
    return stop(page, LOOKED, 'Looked at %s' % run_page.plural(len(rows), 'thing'),
                ', '.join(names[:2]) + (' and more' if len(names) > 2 else ''),
                fold='looked', is_open=is_open,
                body='<div class="fl-inner">%s</div>' % body if body else '')


def plain(page, row, unfolded, starts_open=False):
    fold = ('op', row.number)
    is_open = (fold in unfolded) != starts_open
    return stop(page, LOOKED if is_look(row) else HOT,
                ('%s %s' % (row.op, row.short_target(46))).strip(), row.message[:90], fold=fold,
                is_open=is_open, body=output(page, row, unfolded) if is_open else '')


def never_ran(rows):
    names = ['%s %s' % (row.op, os.path.basename(row.target) or row.target) for row in rows]
    return ('<div class="fl-stop cold" style="--n:%s"><div class="fl-top"><div class="fl-title">'
            '%s never ran</div></div>%s</div>' % (
                COLD, run_page.plural(len(rows), 'step'),
                ''.join('<div class="fl-words">%s</div>' % escape(name) for name in names[:6])
                + ('<div class="fl-words">and %d more</div>' % (len(names) - 6)
                   if len(names) > 6 else '')))


# ---- Where it broke ----------------------------------------------------

def broken(page, model, row, unfolded):
    """What it wanted, what is there, and the way to the place."""
    fold = ('op', row.number)
    is_open = fold in unfolded
    path = (row.path or row.target).split('::')[0]
    cause, message = next(((cause, message) for heading, cause, message
                           in run_page.failure_causes(model)
                           if heading.startswith('Op %d ' % row.number)), (None, row.message))
    wanted, number, closest = closest_line(model, row, path)
    body, buttons = '', []
    if cause:
        body += box('The error', [cause], '#ff9c90')
    if wanted:
        body += box('It looked for', wanted, '#ff9c90')
    if closest is not None:
        body += box('The closest line, number %d' % number, [closest.strip()], '#9fce7d')
    if os.path.isfile(os.path.join(model.project_root or '', path)):
        buttons.append(('Open source', run_page.open_item(path, number or 1), 'main'))
    body += pills(page, buttons) if buttons else ''
    if is_open:
        body += output(page, row, unfolded)
    words = 'The text to replace was not found' if wanted and row.status == NOT_FOUND else (
        message or row.status)
    return stop(page, RED, '%s %s' % (row.op, os.path.basename(path) or row.target),
                words, body=body, fold=fold, is_open=is_open, kind=' broke')


def closest_line(model, row, path):
    """(the text a failed REPLACE wanted, the number and text of the line most like it)."""
    if row.op != 'REPLACE':
        return [], None, None
    wanted = [line for line in run_page.edit_lines(row)[0] if line.strip()]
    try:
        with open(os.path.join(model.project_root or '', path), encoding='utf-8') as handle:
            lines = handle.read().splitlines()
    except (OSError, UnicodeDecodeError):
        return wanted[:FAILED_LINES], None, None
    present = set(lines)
    odd = next((line for line in wanted if line not in present), None)
    if odd is None:                  # every line is there, so only their order differs
        return wanted[:FAILED_LINES], None, None
    near = difflib.get_close_matches(odd, lines, 1, CLOSE_ENOUGH)
    number = lines.index(near[0]) + 1 if near else None
    return ([odd] if near else wanted[:FAILED_LINES]), number, near[0] if near else None


# ---- What the bundle asked for -----------------------------------------

@contextmanager
def typing_in_the_composer():
    """Boxes that open the native composer instead of fields in the page. page.py
    draws them when it has no fields, which is how it worked at first."""
    before, run_page.editor_fields = run_page.editor_fields, lambda: None
    try:
        yield
    finally:
        run_page.editor_fields = before


def questions(page, items, answers, unfolded):
    if not items:
        return []
    total = len(run_items.answerable(items))
    done = run_items.answered_count(items, answers)
    words = '%d of %d answered' % (done, total) if total else 'Nothing to answer'
    with typing_in_the_composer():
        body = ''.join(run_page.waiting_html(
            page, item, answers.get(str(item['number'])) or {}, unfolded) for item in items)
    return [stop(page, CALM if done == total else ASK, 'For you', words, body=body)]


def opened(page, windows):
    if not windows:
        return []
    return [stop(page, ASK, 'Opened %s' % run_page.plural(len(windows), 'window'),
                 body=''.join(visual_output.window_card(page, row) for row in windows))]


def notes(page, answers):
    picked, written = run_items.board_of(answers), run_items.notes_of(answers)
    return '<div class="fl-notes"><div class="fl-note%s"%s>%s</div>%s</div>' % (
        ' written' if written else '', page.go(run_page.NOTES),
        escape(written or 'Add a note to the packet'),
        run_page.board_picks_html(page, picked) if picked else '')


# ---- The bar -----------------------------------------------------------

KEY = '<div class="fl-key">%s</div>' % ''.join(
    '<span><i style="background:%s"></i>%s</span>' % pair for pair in (
        (WHOLE, 'written whole'), (EDIT, 'an edit'), (RAN, 'ran'), (LOOKED, 'looked at')))

def add_bar(page, colour, small, main, extra=()):
    """Say what the bar offers, and draw it as part of the page."""
    page.bar = SimpleNamespace(colour=colour, small=small, main=main, extra=list(extra))
    more = pills(page, [(label, item, '') for label, item in extra]) if extra else ''
    buttons = ''.join('<div%s>%s</div>' % (page.go(item), escape(label))
                      for label, item in small)
    if main:
        buttons += '<div class="main"%s>%s</div>' % (page.go(main[1]), escape(main[0]))
    return '<div class="fl-bar">%s<div class="fl-row">%s</div></div>' % (more, buttons)


def run_bar(page, model, colour, items, answers, unfolded, history):
    reply = run_items.has_reply(items, answers)
    main = ('Copy reply', run_page.COPY_REPLY) if reply else ('Copy packet', run_page.COPY_PACKET)
    small = [('Close' if 'more' in unfolded else 'More', run_page.fold_item('more'))]
    if model.touched_files:
        small.append(('Revert', run_page.COPY_REVERT))
    extra = []
    if 'more' in unfolded:
        extra = [('Run clipboard', run_page.RUN_FORGE)]
        if run_page.changed_files(model):
            extra.append(('Copy DIFF', run_page.COPY_DIFF))
        if reply:
            extra.append(('Packet only', run_page.COPY_PACKET))
        extra += [('Files', ('folio_home',)), ('Windows', ('aw_windows',))]
        if run_page.carry_on_command(model):
            extra.append(('Copy resume', run_page.COPY_CARRY_ON))
        for word, stamp in zip(('Older run', 'Newer run'), history or (None, None)):
            if stamp:
                extra.append((word, run_page.history_item(stamp)))
    return add_bar(page, colour, small, main, extra)


def foot(model):
    """What the bars mean, and which run this is."""
    return KEY + '<div class="fl-stamp">%s · packet %s</div>' % (
        escape(model.stamp), run_page.packet_size_text(model.packet_bytes))


# ---- The dry run -------------------------------------------------------

STEP_NUMBER = re.compile(r' \(operation \d+\)$')
SENDS, WRITES = 'SENDS TO THE CHAT: ', 'WRITES DOWN, for later sessions to read: '


def dry_head(model):
    review = dryrun_page.review_of(model)
    if review is None or review.get('format') != dryrun_page.FORMAT:
        raise ValueError('a review this page cannot draw')
    goal = (review['assignment'] or {}).get('goal') or 'An ordinary bundle'
    return head_html('Dry run', 'It would fail' if review['problems'] else
                     'Nothing changed yet', goal)


def dry_run(page, model, unfolded):
    """The four things a person agrees to, then the button."""
    review = dryrun_page.review_of(model)
    if review is None or review.get('format') != dryrun_page.FORMAT:
        raise ValueError('a review this page cannot draw')
    context = renders.RenderContext(run_page.open_item, run_page.fold_item, unfolded)
    stops = [stop(page, RED, 'Cannot be confirmed', body=''.join(
        '<p class="fl-why">%s</p>' % escape(line) for line in review['problems']))
             ] if review['problems'] else []
    stops += [dry_files(page, review, context), dry_scripts(page, review, context)]
    stops += dry_words(page, review)
    stops.append(dry_steps(page, review, unfolded))
    small = [('Get it reviewed', ('copy_text', handed_over(review, model.stamp),
                                  'Copied: paste it to another model'))]
    main = None
    if review.get('can_confirm'):
        main = ('Confirm run', ('run_text', dryrun_page.confirm_bundle(model.stamp)))
    else:
        small.append(('Copy packet', run_page.COPY_PACKET))
    colour = RED if review['problems'] else SPARK
    return colour, stops, add_bar(page, colour, small, main)


def handed_over(review, stamp):
    from forge.core.dryrun import handover
    return handover.complete(review, stamp)


def dry_files(page, review, context):
    rows = [row for row in review['files'] if row['change'] != 'unchanged']
    if not rows:
        return stop(page, CALM, 'Changes no files')
    outside = [row for row in rows if row['tone'] != 'good']
    care = [row for row in rows if row['protected']]
    words = ('No assignment, so nothing says which it may change' if not review['assignment']
             else '%s outside the assignment' % run_page.plural(len(outside), 'file')
             if outside else 'All inside the assignment')
    if care:
        words += '. %s' % run_page.plural(len(care), 'sensitive file')
    changes = {dryrun_page.full_name(change): change for change in review['changes']}
    body = ''.join(dry_file(page, row, changes[row['path']], context) for row in rows)
    return stop(page, RED if outside else CALM if review['assignment'] and not care else SPARK,
                'Changes %s' % run_page.plural(len(rows), 'file'), words,
                right=sizes(sum(row['added'] for row in rows),
                            sum(row['removed'] for row in rows)),
                body='<div class="fl-inner">%s</div>' % body)


def dry_file(page, row, change, context):
    fold = ('dryrun', row['path'])
    is_open = fold in context.unfolded
    words = {'new': 'New, in ', 'deleted': 'Deleted from ', 'moved': 'Moved to '}.get(
        row['change'], '') + place(row['path'])
    body = ''
    if is_open:
        said = [row['why'] and '“%s”' % row['why'], row['protected'] and 'Take care: '
                + row['protected'], 'Not visible in the lines: ' + '; '.join(row['notes'])
                if row['notes'] else '']
        body = ''.join('<p class="fl-why">%s</p>' % escape(line) for line in said if line)
        body += '<div class="fl-diff">%s</div>' % dryrun_page.changed_lines(
            page, change, context)
    colour = RED if row['tone'] != 'good' or row['change'] == 'deleted' else (
        SPARK if row['protected'] else WHOLE if row['change'] == 'new' else EDIT)
    return stop(page, colour, dryrun_page.visible(os.path.basename(row['path'])),
                dryrun_page.visible(words), right=sizes(row['added'], row['removed']),
                fold=fold, is_open=is_open, body=body)


def dry_scripts(page, review, context):
    counts = review['counts']
    if not review['scripts'] and not counts['external'] and not counts['unshown']:
        return stop(page, CALM, 'Runs nothing', 'No scripts, installs or web requests')
    body = ''
    for script in review['scripts']:
        fold = ('dryrun-code', script['number'])
        is_open = fold in context.unfolded
        body += stop(page, RAN, dryrun_page.visible(os.path.basename(script['path'])),
                     'Tap to read its code', fold=fold, is_open=is_open,
                     body=dryrun_page.code(page, script) + dryrun_page.loads(script)
                     if is_open else '')
    for step in review['steps']:
        if step['op'] != 'RUN' and (step['effect'] == 'external' or not step['shown']):
            body += stop(page, RED, dryrun_page.visible(
                '%s %s' % (step['op'], step['target'])), step['words'])
    total = len(review['scripts']) + counts['external'] + counts['unshown']
    return stop(page, SPARK, 'Runs %s' % run_page.plural(total, 'thing'),
                'Code can do anything once it runs. Read it first',
                body='<div class="fl-inner">%s</div>' % body)


def dry_words(page, review):
    """What leaves for the chat, what is written down, then any other warning."""
    left = list(review['warnings'])
    sends = [line for line in left if line.startswith(SENDS)]
    writes = [line for line in left if line.startswith(WRITES)]
    other = [line for line in left if line not in sends + writes]
    if not review['assignment']:
        sends = ['%s %s' % (step['op'], step['target']) for step in review['steps']
                 if step['effect'] == 'read' and step['op'] not in ('EDITOR', 'WORKSPACE')]
    stops = [listed(page, SPARK, 'Sends %s to the chat' % run_page.plural(len(sends), 'thing'),
                    'You agree to this by confirming', sends, SENDS) if sends else
             stop(page, CALM, 'Sends nothing extra to the chat')]
    if writes:
        stops.append(listed(page, SPARK, 'Writes %s' % run_page.plural(len(writes), 'note'),
                            'Later sessions will read it', writes, WRITES))
    if other:
        stops.append(listed(page, SPARK, 'Take care', '', other, ''))
    return stops


def listed(page, colour, title, words, lines, start):
    return stop(page, colour, title, words, body=''.join(
        '<div class="fl-box">%s</div>' % escape(dryrun_page.visible(
            in_words(line, start))) for line in lines))


def in_words(line, start):
    """Without the label the stop already carries, or the step number."""
    line = STEP_NUMBER.sub('', line[len(start):] if line.startswith(start) else line)
    return line[:1].upper() + line[1:]


def dry_steps(page, review, unfolded):
    is_open = 'dryrun-steps' in unfolded
    rows = ['%d. %s' % (step['number'], dryrun_page.visible(
        ('%s %s' % (step['op'], step['target'])).strip())) for step in review['steps']]
    return stop(page, COLD, 'All %s in order' % run_page.plural(len(rows), 'step'),
                fold='dryrun-steps', is_open=is_open, body=''.join(
                    '<div class="fl-words">%s</div>' % escape(row) for row in rows)
                if is_open else '')


# ---- The look ----------------------------------------------------------

GROUND, RAISED, CARD = '#141210', '#332c25', '#211d19'
WORDS, QUIET, HAIR = '#f3ece2', '#a0937f', '#3a332b'


def scaled(css):
    """TEXT applied to the words. Figures over 30px are drawings and stay."""
    def bigger(found):
        size = float(found[2])
        return found[1] + '%.4gpx' % (size * (TEXT if size <= 30 else 1))
    return re.sub(r'(font(?:-size)?:[^;}]*?)(\d+(?:\.\d+)?)px', bigger, css)


def paint(window):
    """The window's own header, tabs and pin."""
    if hasattr(window, 'set_panel_look'):
        window.set_panel_look(panel=CARD, button=RAISED, text=WORDS, accent=HOT,
                              dim=QUIET, edge=HAIR)
    if hasattr(window, 'set_full_look'):
        window.set_full_look(background=GROUND, button=RAISED, text=WORDS, accent=HOT)


def dress(page):
    """Anvil's other pages in these colours. Their layout is left alone."""
    page.parts.insert(0, '<style>%s</style>' % OTHERS)
    return page


OTHERS = """
:root, .av-page, .aw-reply { --bg:%(ground)s; --background:%(ground)s; --panel:%(card)s;
  --surface:%(card)s; --card:%(card)s; --wash:#ffffff0d; --wash-strong:#ffffff17; --text:%(words)s;
  --muted:%(quiet)s; --line:%(hair)s; --rule:%(hair)s; --accent:%(hot)s; --link:%(hot)s;
  --av-blue:%(hot)s; }
html, body, .av-page, .aw-reply { background:%(ground)s; color:%(words)s; }
.av-tool.primary, .av-button.primary, .av-choice.on, .aw-action.primary { background:%(hot)s !important;
  border-color:%(hot)s !important; color:#1a1108 !important; }
.aw-action, .aw-file, .aw-window-card, .aw-window-icon, .aw-ext { background:%(card)s !important;
  border-color:%(hair)s !important; color:%(words)s !important; }
.aw-action { background:#332c25 !important; }
""" % dict(ground=GROUND, card=CARD, words=WORDS, quiet=QUIET, hair=HAIR, hot=HOT)

CSS = """
.fl { --text:#f3ece2; --muted:#a0937f; --wash:#ffffff0d; --wash-strong:#ffffff17;
  --rule:#3a332b; --line:#5a4f43; --card:#211d19; --av-blue:#8ab4ff; background:#141210;
  color:var(--text); font:16px/1.4 -apple-system,Inter,sans-serif; margin:0 -8px;
  min-height:100vh; -webkit-text-size-adjust:100%; display:flex; flex-direction:column; }
.fl * { box-sizing:border-box; }
.fl-head { position:relative; padding:28px 22px 22px; border-bottom:3px solid var(--c);
  background:radial-gradient(70% 90% at 50% 100%,color-mix(in srgb,var(--c) 24%,transparent),transparent); }
.fl-figure { font-size:82px; font-weight:800; letter-spacing:-.06em; line-height:.92; color:var(--c); }
.fl-said { font-size:23px; font-weight:700; letter-spacing:-.3px; margin-top:12px; }
.fl-under { color:#b8ab99; margin-top:3px; }
.fl-line { position:relative; padding:24px 18px 6px 20px; flex:1; }
.fl-line:before { content:""; position:absolute; left:31px; top:0; bottom:0; width:4px;
  background:color-mix(in srgb,var(--c) 75%,#141210); }
.fl-stop { position:relative; padding:0 0 22px 44px; }
.fl-stop:before { content:""; position:absolute; left:4px; top:3px; width:19px; height:19px;
  border-radius:5px; transform:rotate(45deg) scale(.82); background:var(--n);
  box-shadow:0 0 0 5px #141210; }
.fl-stop.cold > .fl-top .fl-title, .fl-stop.cold > .fl-words { color:#8b7f70; }
.fl-stop.broke:after, .fl-stop.cold:after { content:""; position:absolute; left:11px; top:27px;
  bottom:-6px; width:4px; background:#352e27; } .fl-stop.cold:after { top:0; z-index:0; }
.fl-stop.cold:before { z-index:1; }
.fl-top { display:flex; align-items:baseline; gap:8px; cursor:pointer; -webkit-user-select:none; }
.fl-title { font-size:17px; font-weight:650; flex:1; min-width:0; overflow-wrap:anywhere; }
.fl-turn { color:#8b7f70; font-size:21px; line-height:.8; transition:transform .15s; }
.fl-stop.open > .fl-top .fl-turn { transform:rotate(90deg); color:var(--n); }
.fl-words { color:#a0937f; font-size:14.5px; overflow-wrap:anywhere; }
.fl-size { font:13px Menlo,"DejaVu Sans Mono",monospace; white-space:nowrap; color:#a0937f; }
.fl-size b { color:#9fce7d; font-weight:500; } .fl-size em { color:#ff9c90; font-style:normal; margin-left:7px; }
.fl-bars { display:flex; flex-wrap:wrap; gap:4px; margin-top:7px; }
.fl-bars i { width:23px; height:7px; border-radius:2px; }
.fl-body { margin-top:10px; }
.fl-inner { margin-top:4px; } .fl-inner .fl-stop { padding:0 0 15px 25px; }
.fl-inner .fl-stop:before { left:0; top:6px; width:11px; height:11px; border-radius:3px; box-shadow:none; }
.fl-inner .fl-title { font-size:16px; font-weight:600; }
.fl-why { margin:0 0 10px; font-size:15.5px; }
.fl-box { background:var(--card); border-radius:12px; padding:11px 14px; margin-top:8px;
  font-size:15px; color:#d9cfc1; overflow-wrap:anywhere; }
.fl-box small { display:block; color:#a0937f; font-size:13.5px; }
.fl-box pre { margin:3px 0 0; font:13.5px/1.55 Menlo,"DejaVu Sans Mono",monospace; white-space:pre-wrap; }
.fl-pills { display:flex; flex-wrap:wrap; gap:8px; margin:10px 0; }
.fl-pill { background:#332c25; border-radius:10px; padding:9px 13px; font-weight:600; font-size:14.5px; cursor:pointer; }
.fl-pill.main { background:var(--n,var(--c)); color:#1a1108; }
.fl-notes { padding:0 18px 8px 20px; }
.fl-bar { position:sticky; bottom:0; z-index:3; background:#211d19; border-top:1px solid #3a332b; padding:12px 16px 26px; }
.fl-bar .fl-pills { margin:2px 0 12px; } .fl-stamp { color:#6f6558; font-size:12px; padding:0 20px 18px; }
.fl-row { display:flex; gap:9px; }
.fl-key { display:flex; flex-wrap:wrap; gap:4px 14px; font-size:13px; color:#8b7f70; padding:10px 20px 3px; }
.fl-key i { display:inline-block; width:15px; height:7px; border-radius:2px; margin-right:6px; }
.fl-row div { flex:1.25; white-space:nowrap; background:#332c25; border-radius:12px; padding:14px 6px; text-align:center; font-weight:700; font-size:15px; cursor:pointer; }
.fl-row .main { flex:2.1; background:var(--c); color:#1a1108; }
.fl .av-wait { font-size:16.5px; line-height:1.4; } .fl .av-choice { font-size:16px; padding:10px 16px; }
.fl .av-num, .fl .av-answer, .fl .av-typed, .fl .av-skipped { font-size:14.5px; }
.fl .av-type-box { font-size:15.5px; padding:12px 14px; margin-top:0; }
.fl-note { background:var(--card); border-radius:12px; padding:14px 16px; color:#a0937f; cursor:pointer;
  font-size:16px; white-space:pre-wrap; overflow-wrap:anywhere; }
.fl-note.written { color:var(--text); }
.fl .av-wait:first-child { border-top:0; padding-top:2px; }
.fl .av-choices { padding-left:0; padding-bottom:9px; }
.fl .file { margin:4px 0 0; }
.fl .file .code, .fl .file .ln { font:11.8px/1.6 Menlo,"DejaVu Sans Mono",monospace; }
.fl-diff .path { display:none; }
.fl-stop .fl-diff { position:relative; z-index:1; margin-left:-42px; background:#141210; }
.fl-inner .fl-stop .fl-diff { margin-left:-67px; }
@keyframes fl-in { from { opacity:0; transform:translateY(6px); } to { opacity:1; transform:none; } }
.fl-arrive .fl-stop { animation:fl-in .3s ease-out both; }
"""

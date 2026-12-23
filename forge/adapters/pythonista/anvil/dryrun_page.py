"""Anvil's dry run view: what a bundle would do, and the button that lets it.

Role: present · Part of: anvil/dryrun · Pure

    is_dry_run(model)                 True for a run that only looked
    add_dry_run(page, model, context) the whole view, in place of Operations

Forge's core/dryrun works out the consequences and hands over one review, plain
data described in its account.py. This only draws it, and decides nothing.

The first screen answers "should I?": what was asked, how much changes, whether it
stays inside the assignment, what it runs, and what is not known. Under it come
warnings, each file (a tap unfolds its changes), scripts and other steps (a tap
unfolds the code), and every step in order. Then the two copies for another model
and the button.

Who says what is kept apart. The goal is the owner's, from this device's record. A
reason on a file or step is the author's, and says so. The rest is Forge's.

The button sends one line, FORGE confirm <stamp>. Forge runs only the bundle it
stored for that stamp, so nothing drawn here can change what is run. A dry run kept
from an older Forge has less in it, and is shown as its plain report.
"""
from types import SimpleNamespace

from . import renders

escape, prose = renders.escape, renders.prose


# --- Settings ---------------------------------------------------------------

BLUE, GREY = '#5AA9FF', '#999999'
TONES = {'good': '#4CD964', 'warning': '#FFD166', 'danger': '#FF5A5F'}
GROUP_ORDER = ('danger', 'warning', 'good')          # the ones to look at come first
CHANGE_COLOURS = {'new': '#4CD964', 'changed': BLUE, 'moved': '#C792EA',
                  'deleted': '#FF5A5F', 'unchanged': GREY}
CODE_LINES_SHOWN = 1500      # of one script; past this a note says how many are left
FORMAT = 2                   # the review this page knows how to draw


# --- Reading the run --------------------------------------------------------

def is_dry_run(model):
    return [row.op for row in model.rows] == ['DRYRUN']


def review_of(model):
    """Forge's findings, or None for a stored run that no longer has them."""
    data = getattr(model.rows[0], 'data', None) or {}
    review = data.get('dryrun')
    return review if isinstance(review, dict) else None


def confirm_bundle(stamp):
    return 'FORGE confirm %s\n' % stamp


def needs_care(review):
    """True when a tap does more than change ordinary files inside the plan."""
    counts = review['counts']
    return bool(counts['scripts'] or counts['external'] or counts['unshown']
                or counts['outside'] or counts['protected'])


# --- The view ---------------------------------------------------------------

def add_dry_run(page, model, context):
    review = review_of(model)
    if review is None:
        page.parts.append(plain(model.rows[0].preview or model.rows[0].message))
        return
    try:
        if review.get('format') != FORMAT:
            raise ValueError('made by another version of Forge')
        parts = summary_parts(page, review, context)
        parts += [copy_buttons(page, review, model.stamp), ending(page, review, model.stamp)]
    except Exception:              # a drawing fault must not leave a bare button
        parts = [plain(model.rows[0].preview), plain_ending(page, review, model.stamp)]
    page.parts += parts


def plain(text):
    return prose.article(prose.code(text, python=False))


def summary_parts(page, review, context):
    parts = [at_a_glance(review)]
    if review['problems']:
        parts.append(prose.article(prose.callout(
            'Why it cannot be confirmed', bullets(review['problems']), kind='danger')))
    if review['warnings']:
        parts.append(prose.article(prose.callout(
            'Read before confirming', bullets(review['warnings']), kind='warning')))
    changes = {full_name(change): change for change in review['changes']}
    for tone in GROUP_ORDER:
        rows = [row for row in review['files'] if row['tone'] == tone]
        for title in dict.fromkeys(row['group'] for row in rows):
            group = [row for row in rows if row['group'] == title]
            parts.append(label(title, len(group), TONES[tone]))
            parts += [file_card(page, row, changes[row['path']], context) for row in group]
    scripts = {row['number']: row for row in review['scripts']}
    for title, rows in (
            ('Scripts it runs', [row for row in review['actions'] if row['op'] == 'RUN']),
            ('Other steps', [row for row in review['actions'] if row['op'] != 'RUN'])):
        if rows:
            parts.append(label(title, len(rows), BLUE))
            parts += [step_card(page, row, scripts, context) for row in rows]
    if len(review['steps']) > 1:
        parts.append(in_order(page, review, context))
    return parts


# --- The first screen -------------------------------------------------------

def at_a_glance(review):
    asked, counts = review['assignment'], review['counts']
    title = as_words(asked['goal']) if asked else 'An ordinary bundle'
    who = ('Your assignment %s' % asked['id'] if asked else
           'It answers no assignment, so nothing here says what it may change')
    can = not review['problems']
    verdict = ('Can be confirmed' if can else 'Cannot be confirmed', 'good' if can else 'danger')
    rows = [('Result', *verdict), ('Files', *file_words(counts)),
            ('Size', size_line(counts), 'plain'), ('Inside the plan', *plan_words(review)),
            ('Sensitive places', *tally(counts['protected'], 'file')),
            ('Runs', *tally(counts['scripts'], 'script')),
            ('Leaves this device', *tally(counts['external'], 'step')),
            ('Not known', *unknowns(review))]
    return prose.article(
        prose.heading(title, 2), prose.meta(who + '. Nothing on this device has changed.')
    ) + '<div class="av-op" style="padding:4px 14px">%s</div>' % ''.join(
        fact(*row, last=row is rows[-1]) for row in rows)


def fact(name, words, tone, last=False):
    return ('<div style="display:flex;gap:12px;padding:9px 0;line-height:1.35;%s">'
            '<span style="flex:0 0 38%%;opacity:.65">%s</span>'
            '<span style="flex:1;overflow-wrap:anywhere;font-weight:600%s">%s</span></div>' % (
                '' if last else 'border-bottom:1px solid rgba(255,255,255,.07)', escape(name),
                ';color:' + TONES[tone] if tone in TONES else '', escape(words)))


def tally(number, word):
    return ('None', 'plain') if not number else (count(number, word), 'warning')


def file_words(counts):
    said = ['%d %s' % (counts[word], word) for word in ('new', 'changed', 'moved', 'deleted')
            if counts[word]]
    return ' · '.join(said) or 'None change', 'danger' if counts['deleted'] else 'plain'


def size_line(counts):
    size = abs(counts['grows'])
    return '+%d −%d lines, %s%s' % (
        counts['added'], counts['removed'], '−' if counts['grows'] < 0 else '+',
        '%d bytes' % size if size < 1024 else '%.1f KB' % (size / 1024))


def plan_words(review):
    asked = review['assignment']
    if not asked:
        return 'No plan to check against', 'warning'
    if not asked['respected']:
        return 'No: it goes outside', 'danger'
    if review['counts']['scripts']:
        return 'Every file, yes. Scripts cannot be checked', 'warning'
    return 'Yes, every file', 'good'


def unknowns(review):
    counts, said = review['counts'], []
    if counts['scripts']:
        said.append('what %s when run' % (
            'the script does' if counts['scripts'] == 1 else 'the scripts do'))
    if counts['unshown']:
        said.append('what %s' % (
            '1 other step changes' if counts['unshown'] == 1
            else '%d other steps change' % counts['unshown']))
    text = ', and '.join(said)
    return (text[0].upper() + text[1:], 'warning') if text else ('Nothing', 'good')


# --- Words from the bundle --------------------------------------------------

def visible(text):
    """Names on one line, with hidden and reordering characters written out."""
    from forge.core.dryrun.report import plain as in_plain_sight
    return in_plain_sight(text)


def as_words(text):
    """The bundle's own words, with prose marks shown as they were typed."""
    return visible(text).replace('`', "'").replace('**', '* *')


def bullets(lines):
    return prose.text('\n'.join('- ' + as_words(line) for line in lines))


def full_name(change):
    return ('%s:' % change['root'] if change['root'] else '') + change['rel']


# --- Cards ------------------------------------------------------------------

def label(title, number, colour):
    return ('<div class="av-section" style="color:%s">%s · %d</div>'
            % (colour, escape(title), number))


def card(colour, top, under, tap=''):
    return ('<div class="av-op"%s style="box-shadow:inset 3px 0 0 %s">'
            '<div class="av-op-top">%s</div>%s</div>' % (tap, colour, top, under))


def note(text):
    return '<div class="av-why">%s</div>' % escape(text) if text else ''


def reason(why):
    """What the author says. It is a claim, so it never stands on its own."""
    return note('The author says: “%s”' % visible(why)) if why else ''


def file_card(page, row, change, context):
    fold = ('dryrun', row['path'])
    is_open = context.is_open(fold, default=False)
    word = 'moved away' if row['moved_to'] else row['change']
    top = ('<span class="av-opname" style="overflow-wrap:anywhere">%s %s</span>'
           '<span style="color:%s;padding-left:8px">%s</span>'
           '<span class="av-plus" style="padding-left:8px">+%d</span>'
           '<span class="av-minus" style="padding-right:0">−%d</span>' % (
               renders.UNFOLDED if is_open else renders.FOLDED, escape(visible(row['path'])),
               CHANGE_COLOURS[row['change']], word, row['added'], row['removed']))
    under = reason(row['why'])
    if row['source']:
        under += note('%s from %s' % (
            'Moved' if row['change'] == 'moved' else 'Copied', visible(row['source'])))
    if row['moved_to']:
        under += note('Its content goes to ' + visible(row['moved_to']))
    if row['notes']:
        under += note('Not visible in the lines: ' + '; '.join(row['notes']))
    if row['protected']:
        under += note('⚠ ' + row['protected'])
    if is_open:
        under += '<div class="av-detail">%s</div>' % changed_lines(page, change, context)
    return card(CHANGE_COLOURS[row['change']], top, under, page.go(context.fold_item(fold)))


def changed_lines(page, change, context):
    if not change['shown_as_text']:
        return prose.article(prose.text(
            'This file is too large or is not text, so its lines are not shown. '
            '%d bytes before, %d after.' % tuple(change['bytes'])))
    row = SimpleNamespace(result={'touched': [change]})
    # A tap would open the live file at a line it does not have yet.
    still = renders.RenderContext(lambda path, line: None, context.fold_item)
    return renders.edit_html(page, row, {}, still)


def step_card(page, row, scripts, context):
    script = scripts.get(row['number'])
    fold = ('dryrun-code', row['number'])
    is_open = script is not None and context.is_open(fold, default=False)
    mark = '' if script is None else (renders.UNFOLDED if is_open else renders.FOLDED) + ' '
    top = ('<span class="av-opname" style="overflow-wrap:anywhere">%s%s</span>'
           % (mark, escape(visible((row['op'] + ' ' + row['target']).strip()))))
    if script is not None:
        top += '<b class="av-open">%s</b>' % ('Hide' if is_open else 'Read code')
    under = note('Step %d. %s' % (row['number'], visible(row['words']))) + reason(row['why'])
    if not row['shown'] and script is None:
        under += note('⚠ Which files it changes cannot be shown')
    if is_open:
        under += '<div class="av-detail">%s%s</div>' % (code(page, script), loads(script))
    tap = page.go(context.fold_item(fold)) if script is not None else ''
    return card(TONES['warning'] if row['attention'] else BLUE, top, under, tap)


def code(page, script):
    """The whole script with line numbers, and a button that copies all of it."""
    if script['text'] is None:
        return prose.article(prose.text('It cannot be shown: %s.' % script['why']))
    lines = script['text'].splitlines()
    rows = [('row', number, line, None)
            for number, line in enumerate(lines[:CODE_LINES_SHOWN], 1)]
    if len(lines) > CODE_LINES_SHOWN:
        rows.append(('row note', None, '⚠ %d more lines are not shown here. Copy code has '
                     'them all.' % (len(lines) - CODE_LINES_SHOWN), None))
    copy = renders.action_buttons_html(page, [(
        '⧉ Copy code · %s' % count(len(lines), 'line'),
        ('copy_text', script['text'], 'Copied %s' % script['path']), '')])
    return copy + renders.code_rows_html(
        page, script['path'], None, [rows], script['path'].endswith('.py'), copy=False)


def loads(script):
    if not script['loads']:
        return ''
    said = [visible(path) + (' (changed by this bundle)' if path in script['loads_changed']
                             else '') for path in script['loads']]
    return note('It also loads these project files, whose code is not shown here%s: %s' % (
        '' if script['loads_all'] else ', and more', ', '.join(said)))


def in_order(page, review, context):
    """The bundle as it would happen, one line for each step."""
    fold = ('dryrun-order', '')
    is_open = context.is_open(fold, default=False)
    top = '<span class="av-opname">%s Every step, in order · %d</span>' % (
        renders.UNFOLDED if is_open else renders.FOLDED, len(review['steps']))
    under = ''
    if is_open:
        for step in review['steps']:
            under += note('%d. %s' % (
                step['number'], visible((step['op'] + ' ' + step['target']).strip())))
    return card(GREY, top, under, page.go(context.fold_item(fold)))


def count(number, word):
    return '%d %s%s' % (number, word, '' if number == 1 else 's')


# --- Handing it to another model --------------------------------------------

def copy_buttons(page, review, stamp):
    """Two messages, each whole in itself: a short one, and one with everything."""
    from forge.core.dryrun import handover
    buttons = []
    for name, build in (('Copy review overview', handover.overview),
                        ('Copy complete review', handover.complete)):
        text = build(review, stamp)
        size = max(1, round(len(text.encode('utf-8')) / 1024))
        buttons.append(('⧉ %s · %d KB' % (name, size),
                        ('copy_text', text, 'Copied: paste it to another model'), ''))
    return renders.action_buttons_html(page, buttons)


# --- The decision -----------------------------------------------------------

def button_words(review):
    """Exactly what a tap does, so the button is never a leap."""
    counts, said = review['counts'], []
    changed = sum(counts[word] for word in ('new', 'changed', 'moved', 'deleted'))
    if changed:
        said.append('change ' + count(changed, 'file'))
    if counts['scripts']:
        said.append('run ' + count(counts['scripts'], 'script'))
    others = [row for row in review['actions'] if row['op'] not in ('RUN', 'COPY', 'MOVE')
              and row['effect'] != 'read'
              # The assignment's own check, which changes nothing.
              and not (review['assignment'] and row['number'] == 1)]
    if others:
        said.append('do ' + count(len(others), 'other step'))
    text = ' and '.join([', '.join(said[:-1]), said[-1]] if len(said) > 1 else said)
    return text or 'run it, changing no files'


def ending(page, review, stamp):
    if not review.get('can_confirm'):
        return nothing_to_confirm()
    words = button_words(review)
    beyond = review['counts']['scripts'] or review['counts']['unshown'] or any(
        row['effect'] not in ('read', 'workspace') for row in review['actions'])
    undo = ('REVERT cannot put everything back.' if review['stuck'] else
            'REVERT can undo the file changes, but not what a script or other step does.'
            if beyond else 'REVERT can undo it.')
    return prose.article(prose.meta(
        'One tap applies exactly what is shown here, once. It stops if a file has moved '
        'on since. ' + undo)) + button(
            page, stamp, '▶ ' + words[0].upper() + words[1:],
            TONES['warning'] if needs_care(review) else BLUE)


def nothing_to_confirm():
    return prose.article(prose.note(
        'Copy the packet and send it back, so the bundle can be corrected.',
        title='Nothing to confirm', kind='danger'))


def plain_ending(page, review, stamp):
    """For a review this page cannot draw: the report above, and plain words."""
    if not review.get('can_confirm'):
        return nothing_to_confirm()
    return button(page, stamp, '▶ Confirm run', TONES['warning'])


def button(page, stamp, words, colour):
    return ('<div class="av-buttons"><div class="av-button primary" '
            'style="background:%s"%s>%s</div></div>' % (
                colour, page.go(('run_text', confirm_bundle(stamp))), escape(words)))

"""Anvil's run page: a finished Forge run as a card page.

Role: present · Part of: anvil/run_page · Pure

Pure: build_page turns Forge's LandingModel into an editorkit cards.Page and
touches no ui, so tests/smoke_page.py can check it headless.

    page = build_page(model)                  # as a run first shows
    page = build_page(model, {'ops'})         # with Operations toggled
    tiles.Cards(window, extra_css=CSS)        # the tile needs Anvil's CSS

Look (2026-11-22): words in the system font, colour only for status. A
clean run's verdict is one line; anything else is a card in its status
colour with the outcome bars. One filled button (Copy packet, or Copy
packet with reply when there is something to send back); history and
Revert sit in a quiet row. Menlo stays for ops, paths and stamps;
editorkit's code view for diffs and its docs look (prose) for output and
failures.

Top to bottom: verdict, buttons, failures, waiting for you, operations,
changed files, touched files (Toolbox file cards). A dry run shows
dryrun_page's view straight after the buttons, in place of Operations.
Sections fold; unfolded
holds the names whose fold state the
user has flipped from its default:

    'ops'             Operations (default: open)
    ('file', path)    one changed file's diff (default: folded)
    ('op', number)    one operation's output (default: open on a look run,
                      one that changed nothing; else folded). Drawn by
                      renders.py where an op has a renderer.
    ('ask', number)   an answered question (default: folded to its answer)

Taps hand back the items below; landing.py acts on them.
"""
import os
import re

from editorkit.web import cards, codeview, prose

try:
    from editorkit.web import visuals
except Exception:                # older editorkit without visuals
    visuals = None

try:
    from editorkit_toolbox import filecards
except Exception:                # no Toolbox: the touched-files cards are left out
    filecards = None

from . import dryrun_page
from . import items as run_items
from . import renders
from . import workstation
from . import visual_output

escape = cards.escape
Row = codeview.Row


# --- Settings ---------------------------------------------------------------

FORGE_PINK = '#E91E63'           # the double rule
FORGE_BLUE = '#5AA9FF'           # buttons, bars, fold marks
TONE_COLOURS = {'success': '#4CD964', 'warning': '#FFD166', 'danger': '#FF5A5F'}
TONE_WORDS = (('success', 'applied'), ('warning', 'skipped'), ('danger', 'failed'))
OP_COLOURS = {                   # Dusk colours by kind of op (Runs cards, ops rows)
    'WRITE': '#d66bc4', 'REPLACE': '#d66bc4', 'INSERT': '#d66bc4', 'DELETE': '#d66bc4',
    'RUN': '#ffb38a',
    'READ': '#9d8cff', 'SEARCH': '#9d8cff', 'MAP': '#9d8cff', 'DIFF': '#9d8cff',
    'MOVE': '#c79bff', 'COPY': '#c79bff', 'BRANCH': '#c79bff', 'REVERT': '#c79bff',
}
OTHER_OP_COLOUR = '#7fb4ff'      # FORGE, PROJECTS, MEMORY, EDITOR and the rest
EDIT_OPS = ('WRITE', 'REPLACE', 'INSERT', 'DELETE')
LOOKED_AT_OPS = ('READ', 'RUN')  # touched files beyond the edited ones
MUTATING_OPS = EDIT_OPS + ('COPY', 'MOVE', 'REVERT', 'BRANCH')  # any of these: not a look run
LIVE_TONES = (('APPLIED', 'success'), ('SKIPPED', 'warning'), ('FAILED', 'danger'))
LIVE_GLYPHS = {'success': '✓', 'warning': '!', 'danger': '✗'}
LIVE_TARGET_CHARACTERS = 70
CARRY_ON_PREFIXES = ('Resume:', 'Repair:')
DIFF_LINES = 12                  # lines of one edit's old or new text shown
OUTPUT_LINES = 24                # lines of an operation's output when unfolded
SPACED_WORD_GAP = '   '
FOLDED, UNFOLDED = '▸', '▾'
PAGE_ZOOM = 1.12                 # the run page's size: a pinch still zooms on top


# --- Items taps hand back ---------------------------------------------------

COPY_PACKET = ('copy_packet',)
COPY_DIFF = ('copy_diff',)
RUN_FORGE = ('run_forge',)             # run the bundle on the clipboard (run_forge.py)
COPY_REPLY = ('copy_reply',)
NOTES = ('notes',)                     # open the run's notes in the composer
COPY_REVERT = ('copy_revert',)       # copy a REVERT bundle for the run shown
COPY_CARRY_ON = ('copy_carry_on',)   # copy its FORGE resume / rerun bundle
CARRY_ON_COMMAND = re.compile(r'FORGE (resume|rerun) \S+')


def open_item(path, line):
    """Open path (project-relative) in Code (or Pythonista's editor) at line."""
    return ('open', path, line)


def fold_item(name):
    """Flip the fold state of the section called name."""
    return ('fold', name)


def answer_item(number, value):
    """Answer ASK item number with value (one of its options)."""
    return ('answer', number, value)


def other_item(number):
    """Type an answer to ASK item number."""
    return ('answer_other', number)


def check_item(number):
    """Tick or untick CHECK item number."""
    return ('check', number)


def history_item(stamp):
    """Show the stored run stamp (◀ ▶ and the Runs page)."""
    return ('history', stamp)


# --- Reading the model ------------------------------------------------------

def spaced(words):
    """'RUN CLEAN' -> 'R U N   C L E A N', Forge's banner style."""
    return SPACED_WORD_GAP.join(' '.join(word) for word in str(words).split())


def plural(count, word):
    return '%d %s%s' % (count, word, '' if count == 1 else 's')


def is_clean(model):
    return model.verdict[1] == 'success'


def op_colour(name):
    return OP_COLOURS.get(name, OTHER_OP_COLOUR)


def op_chip(name, count=1):
    """A small chip in the op's colour: 'REPLACE ×3'."""
    colour = op_colour(name)
    label = escape(name) + (' ×%d' % count if count > 1 else '')
    return ('<span style="display:inline-block;padding:2px 8px;margin:6px 4px 0 0;'
            'border-radius:999px;font:600 11px Menlo,monospace;letter-spacing:.3px;'
            'color:%s;background:%s22;box-shadow:inset 0 0 0 1px %s55">%s</span>'
            % (colour, colour, colour, label))


def is_look_run(model):
    """A run that changed nothing (reads, searches, maps, tests): its output
    is the point, so Operations and each op's output start open."""
    return bool(model.rows) and not any(row.op in MUTATING_OPS for row in model.rows)


def changed_files(model):
    """[(path, [rows])] for files this run edited, in first-edit order."""
    order, by_path = [], {}
    for row in model.rows:
        if row.path and row.op in EDIT_OPS and row.tone == 'success':
            if row.path not in by_path:
                by_path[row.path] = []
                order.append(row.path)
            by_path[row.path].append(row)
    return [(path, by_path[path]) for path in order]


def packet_section(packet, name):
    """The text under '=== NAME ===' in a packet, or ''."""
    lines, inside = [], False
    for line in str(packet or '').splitlines():
        if line.startswith('=== ') and line.rstrip().endswith('==='):
            if inside:
                break
            inside = line.strip() == '=== %s ===' % name
            continue
        if inside:
            lines.append(line)
    return '\n'.join(lines).strip('\n')


def carry_on_lines(model):
    """The packet's Resume: and Repair: lines, which say how to carry on."""
    return [line.strip() for line in model.packet.splitlines()
            if line.strip().startswith(CARRY_ON_PREFIXES)]


def carry_on_command(model):
    """The FORGE resume or rerun command in the packet's carry-on lines, or None."""
    for line in carry_on_lines(model):
        found = CARRY_ON_COMMAND.search(line)
        if found:
            return found.group(0)
    return None


def failure_blocks(failure_text):
    """The packet's FAILURE section as prose: each 'Op N · …' line a small
    heading, the rest read as Forge text ('Fix:' over its list, 'Help:' as
    a term)."""
    chunks, current = [], []
    for line in failure_text.splitlines():
        if line.startswith('Op ') and ' · ' in line and current:
            chunks.append(current)
            current = []
        current.append(line)
    if current:
        chunks.append(current)
    blocks = []
    for chunk in chunks:
        blocks.append(prose.heading(chunk[0].strip(), 4))
        blocks.extend(renders.forge_text_blocks('\n'.join(chunk[1:])))
    return blocks


# The line in an op's output that names what really broke ('ModuleNotFoundError: ...').
ERROR_LINE = re.compile(r'^\s*[A-Za-z_][\w.]*(Error|Exception|Exit|Interrupt)\b')


def op_output(model, number):
    """The lines under '--- op N · …' in the packet's OUTPUT, or []."""
    lines, inside = [], False
    for line in packet_section(model.packet, 'OUTPUT').splitlines():
        if line.startswith('--- op '):
            if inside:
                break
            inside = line.startswith('--- op %d ' % number)
            continue
        if inside:
            lines.append(line)
    return lines


def failure_causes(model):
    """[(heading, cause, message)] per failure in the packet: heading is
    Forge's 'Op 7 · RUN path · STATUS' line, cause the last error line of
    that op's output (None when it has none) and message Forge's own first
    line ('Script exited with code 1')."""
    causes, chunk = [], []
    chunks = []
    for line in packet_section(model.packet, 'FAILURE').splitlines():
        if line.startswith('Op ') and ' · ' in line and chunk:
            chunks.append(chunk)
            chunk = []
        chunk.append(line)
    if chunk:
        chunks.append(chunk)
    for chunk in chunks:
        heading = chunk[0].strip()
        found = re.match(r'Op (\d+) · ', heading)
        if not found:
            continue
        message = next((line.strip() for line in chunk[1:] if line.strip()), '')
        cause = None
        for line in reversed(op_output(model, int(found.group(1)))):
            if ERROR_LINE.match(line):
                cause = line.strip()
                break
        causes.append((heading, cause, message))
    return causes


def carry_on_blocks(line):
    """A Resume: or Repair: line: its command alone in a block to copy, then
    the line's words with the command shown inline."""
    found = CARRY_ON_COMMAND.search(line)
    words = line.split(':', 1)[1].strip() if ':' in line else line
    if not found:
        return [prose.text(words)]
    command = found.group(0)
    return [prose.code(command, python=False),
            prose.text(words.replace(command, '`%s`' % command))]


def clipped(lines, limit):
    """(the first limit lines, how many were left out)."""
    return lines[:limit], max(len(lines) - limit, 0)


def edit_lines(row):
    """(removed lines, added lines) of one edit, from its parsed op."""
    blocks = row.parsed_op.get('blocks') or {}
    old_text = new_text = None
    for key, value in blocks.items():
        if 'OLD' in str(key).upper():
            old_text = str(value)
        if 'NEW' in str(key).upper():
            new_text = str(value)
    if row.op == 'REPLACE' and (old_text is not None or new_text is not None):
        return (old_text or '').splitlines(), (new_text or '').splitlines()
    body = str(row.parsed_op.get('body') or '')
    if body and row.op in ('WRITE', 'INSERT', 'REPLACE'):
        return [], body.splitlines()
    return [], []


def diff_rows(row):
    """One edit as code view rows: a heading, removed lines, then added
    lines numbered from where they landed."""
    removed, added = edit_lines(row)
    start = row.start_line or 1
    rows = [Row('%s  ·  line %d' % (row.op, start), 'heading')]
    if not removed and not added:
        rows.append(Row(row.message or row.status, 'note'))
        return rows
    shown, hidden = clipped(removed, DIFF_LINES)
    rows.extend(Row(line, 'remove') for line in shown)
    if hidden:
        rows.append(Row('… %s removed' % plural(hidden, 'more line'), 'note'))
    shown, hidden = clipped(added, DIFF_LINES)
    rows.extend(Row(line, 'add', number=start + index) for index, line in enumerate(shown))
    if hidden:
        rows.append(Row('… %s added' % plural(hidden, 'more line'), 'note'))
    return rows


# --- The sections -----------------------------------------------------------


def looks_like_bundle(text):
    """True when text reads as a Forge bundle: its first line is an ENV:
    header or starts with an upper-case op name."""
    for line in text.splitlines():
        if line.strip():
            first = line.strip().split()[0]
            return first.upper().startswith('ENV') or (first.isalpha() and first.isupper())
    return False


def section_label(page, words, aside='', fold=None, is_open=False):
    """A small capital label; with fold (a section name) a tap flips it."""
    mark = ''
    if fold is not None:
        mark = '<span class="av-fold">%s</span>' % (UNFOLDED if is_open else FOLDED)
    page.parts.append('<div class="av-section"%s>%s%s<span class="av-aside">%s</span></div>'
                      % (page.go(fold_item(fold)) if fold is not None else '',
                         mark, escape(words), escape(aside)))


def button_html(page, label, item, kind='secondary'):
    """One button. kind 'primary' is the filled one: one per page section."""
    return '<div class="av-button %s"%s>%s</div>' % (kind, page.go(item), escape(label))


def outcomes_html(model):
    """Applied, skipped and failed as bars in their status colours."""
    biggest = max(max(model.counts.values()), 1)
    rows = []
    for tone, word in TONE_WORDS:
        count, colour = model.counts[tone], TONE_COLOURS[tone]
        rows.append(
            '<div class="av-outcome"><span class="av-name" style="color:%s">%s</span>'
            '<span class="av-track"><span class="av-fill" style="width:%d%%;background:%s">'
            '</span></span><span class="av-count">%d</span></div>'
            % (colour, word, round(100.0 * count / biggest), colour, count))
    return '<div class="av-outcomes">%s</div>' % ''.join(rows)


RUN_EXIT = re.compile(r'\bexit (\d+)')


def add_banner(page, model):
    """The verdict as a hero card tinted with the run's tone: a round status
    badge, the verdict and a readable time on one line, the run's facts as
    number tiles (facts_html), the outcome bars when the run was not clean,
    then the raw stamp small at the foot.

    A design choice, 2026-12-06: a plain heading and loose
    numbers were hard to read as the first thing on a landing."""
    words, tone = model.verdict
    dry = dryrun_page.is_dry_run(model)
    if dry:
        words = 'Dry run' if tone != 'danger' else 'Would fail'
    colour = FORGE_BLUE if dry and tone != 'danger' else TONE_COLOURS[tone]
    clean = is_clean(model) or dry
    mark = '👁' if dry else '✓' if clean else HERO_MARKS.get(tone, HERO_DEFAULT_MARK)
    stamp_parts = [model.stamp or 'no stamp']
    mode = (model.mode or '').lower()
    if mode and mode != 'dev':
        stamp_parts.insert(0, mode.upper())
    head = ('<div class="av-hero-head"><span class="av-hero-mark">%s</span>'
            '<span class="av-hero-words">%s</span><span class="av-hero-when">%s</span></div>'
            % (escape(mark), escape(words.capitalize()), escape(stamp_words(model.stamp))))
    outcomes = '' if clean else outcomes_html(model)
    page.parts.append('<div class="av-hero" style="--c:%s">%s%s%s'
                      '<div class="av-hero-stamp">%s</div></div>'
                      % (colour, head, facts_html(model), outcomes,
                         escape('  ·  '.join(stamp_parts))))


def facts_html(model):
    """The run in numbers, large enough to read at a glance: ops, files
    changed, RUN checks passing (only when the run had any), seconds and
    packet size. A small word under each number; no boxes."""
    if dryrun_page.is_dry_run(model):
        return '<div class="av-verdict-meta">Nothing was changed.</div>'
    facts = [(str(len(model.rows)), 'ops', ''),
             (str(len(changed_files(model))), 'changed', '')]
    runs = [row for row in model.rows if row.op == 'RUN']
    if runs:
        passed = 0
        for row in runs:
            found = RUN_EXIT.search(row.message)
            if row.tone == 'success' and (found is None or found.group(1) == '0'):
                passed += 1
        tone = 'success' if passed == len(runs) else 'danger'
        facts.append(('%d/%d' % (passed, len(runs)), 'checks pass', TONE_COLOURS[tone]))
    seconds = getattr(model, 'total_seconds', None)
    if seconds is not None:
        facts.append(('%.2f' % seconds if seconds < 10 else '%.0f' % seconds, 'seconds', ''))
    facts.append((packet_size_text(getattr(model, 'packet_bytes', 0) or 0), 'packet', ''))
    return '<div class="av-facts">%s</div>' % ''.join(
        '<div class="av-fact"><b%s>%s</b><span>%s</span></div>'
        % (' style="color:%s"' % colour if colour else '', escape(value), escape(word))
        for value, word, colour in facts)


def packet_size_text(size):
    """Bytes as the packet line says them: 640 B, 29.7 KB."""
    if size < 1024:
        return '%d B' % size
    return '%.1f KB' % (size / 1024.0)


def add_outcomes(page, model):
    page.parts.append(outcomes_html(model))


def add_button_row(page, buttons, kind='secondary'):
    page.parts.append('<div class="av-buttons">%s</div>' % ''.join(
        button_html(page, label, item, kind) for label, item in buttons))





def tool_html(page, label, item, kind=''):
    """One toolbar pill. kind: 'primary' (the filled one), 'nav', 'danger' or ''."""
    return '<div class="av-tool %s"%s>%s</div>' % (kind, page.go(item), escape(label))




# The badge for each verdict tone; a clean run always shows ✓.
HERO_MARKS = {'success': '✓', 'danger': '✕'}
HERO_DEFAULT_MARK = '!'


def stamp_words(stamp):
    """A run stamp as a time people read ('18:57 · Sun 6 Dec'), or the stamp
    itself when it does not parse."""
    import datetime
    try:
        when = datetime.datetime.strptime((stamp or '')[:15], '%Y%m%d_%H%M%S')
    except ValueError:
        return stamp or 'no stamp'
    return '%s · %s %d %s' % (when.strftime('%H:%M'), when.strftime('%a'), when.day,
                              when.strftime('%b'))


SLIM_BANDS_PX = 48           # the band strip's height above the verdict card


def add_theme_bands(page):
    """A slim strip of the showing theme's chevron bands (smithy.look). Shows
    nothing when Smithy is not installed or the theme has no bands; Anvil
    never depends on Smithy."""
    try:
        from smithy import look
        html = look.current_bands_html(SLIM_BANDS_PX, margin='4px 2px 6px')
    except Exception:
        return
    if html:
        page.parts.append(html)


CARRY_ON_COLOUR = '#FFB020'      # the amber of a How to carry on card


def hero_card_html(mark, title, body_html, colour):
    """A small card in the verdict card's style: a round badge, a title, then body HTML."""
    return ('<div class="av-hero av-hero-small" style="--c:%s"><div class="av-hero-head">'
            '<span class="av-hero-mark">%s</span><span class="av-hero-title">%s</span></div>'
            '%s</div>' % (colour, escape(mark), escape(title), body_html))


def cause_card_html(title, cause, words, colour):
    """A failed op's card: its real error line in a code strip, then Forge's words."""
    body = ''
    if cause:
        body += '<div class="av-hero-code">%s</div>' % escape(cause)
    if words:
        body += '<div class="av-hero-msg">%s</div>' % escape(words)
    return hero_card_html('✕', title, body, colour)


def add_buttons(page, model=None, history=None, reply=False):
    """The run's controls as one compact toolbar in Code's style: the filled
    button first (Copy reply when the bundle asked for something or notes are
    written, else Copy packet), then Run Forge, DIFF when files changed, the
    plain packet beside a reply, ◀ ▶ through Forge's run history, the bundle
    that carries a failed run on, and Revert (tinted red). Controls only copy:
    the bundle is then run in Forge as usual.

    A design choice, 2026-12-06: one wrapping row instead of four stacked rows,
    so the run itself sits right under the verdict."""
    primary = ('Copy reply', COPY_REPLY) if reply else ('Copy packet', COPY_PACKET)
    tools = [(primary[0], primary[1], 'primary'), ('🔨 Run', RUN_FORGE, '')]
    if model is None or changed_files(model):
        tools.append(('⧉ DIFF', COPY_DIFF, ''))
    if reply:
        tools.append(('⧉ Packet', COPY_PACKET, ''))
    if model is not None:
        older, newer = history or (None, None)
        if older:
            tools.append(('◀', history_item(older), 'nav'))
        if newer:
            tools.append(('▶', history_item(newer), 'nav'))
        command = carry_on_command(model)
        if command:
            tools.append(('↪ %s' % command.split()[1], COPY_CARRY_ON, ''))
        if model.touched_files:      # files this run itself changed
            tools.append(('⟲ Revert', COPY_REVERT, 'danger'))
    page.parts.append('<div class="av-toolbar">%s</div>' % ''.join(
        tool_html(page, label, item, kind) for label, item, kind in tools))


def add_failures(page, model, unfolded=()):
    """What broke, cause first, as red cards in the verdict card's style: one
    per failed op, titled with the op, its real error line in a code strip and
    Forge's one-line message under it. Then Forge's own notes folded under a
    label (a tap opens them), then how to carry on as an amber card holding
    the command to copy.

    A design choice, 2026-12-06: failures match the verdict card."""
    danger = TONE_COLOURS['danger']
    causes = failure_causes(model)
    for heading, cause, message in causes:
        title, _, status = heading.rpartition(' · ')
        words = ' · '.join(part for part in (status, message) if part and part != cause)
        page.parts.append(cause_card_html(title or heading, cause, words, danger))
    blocks = []
    failure_text = packet_section(model.packet, 'FAILURE')
    if failure_text and causes:
        is_open = 'failure' in set(unfolded)
        section_label(page, "Forge's notes", fold='failure', is_open=is_open)
        if is_open:
            blocks.append(prose.callout('What went wrong', *failure_blocks(failure_text),
                                        kind='danger'))
    elif failure_text:
        blocks.append(prose.callout('What went wrong', *failure_blocks(failure_text),
                                    kind='danger'))
    else:
        for row in model.rows:
            if row.tone == 'danger':
                page.parts.append(cause_card_html(
                    '%s  %s  %s' % (row.glyph, row.counter, row.op), None,
                    '%s: %s' % (row.status, row.message or 'no message'), danger))
    if blocks:
        page.parts.append(prose.article(*blocks))
    for line in carry_on_lines(model):
        page.parts.append(hero_card_html('↪', 'How to carry on',
                                         prose.article(*carry_on_blocks(line)),
                                         TONE_COLOURS.get('warning', CARRY_ON_COLOUR)))


def waiting_html(page, item, answer, unfolded=()):
    """One requested item (an EDITOR OPEN, ASK, PICK, SCALE, CHECK or NOTE) as
    a row, numbered as in the reply block. An answered ASK or SCALE folds to
    its question and answer; a tap opens it again. A PICK stays open (tick
    several). A CHECK ticks done, or says it couldn't be tested."""
    kind, number = item['kind'], item['number']
    value = answer.get('value')
    number_html = '<span class="av-num">%s</span>' % number

    def line(text):
        return ('<div class="av-wait-line">%s<span class="av-wait-text">%s</span></div>'
                % (number_html, escape(text)))

    if kind == 'preview':
        return workstation.attachment_html(page, item)

    if kind == 'note':
        return '<div class="av-wait">%s</div>' % line(item['text'])

    if kind == 'copy':
        content = str(item.get('content') or '')
        chips = ('<div class="av-choice"%s>⧉ Copy</div>'
                 % page.go(('copy_text', content, 'Copied: %s' % item['text'])))
        if looks_like_bundle(content):
            chips += '<div class="av-choice"%s>▶ Run</div>' % page.go(('run_text', content))
        return ('<div class="av-wait">%s<pre class="av-copy">%s</pre>'
                '<div class="av-choices">%s</div></div>'
                % (line(item['text']), escape(content), chips))

    if item.get('attachment') and item.get('missing'):
        return ('<div class="av-wait">%s'
                '<div class="av-skipped">Review unavailable until the file exists.</div></div>'
                % line(item['text']))

    if kind in ('ask', 'pick', 'scale') and item.get('skipped'):
        return ('<div class="av-wait">%s<div class="av-skipped">not asked: the run was not clean'
                ' \u2014 answer after the fix</div></div>' % line(item['text']))

    if kind == 'open':
        where = item['path']
        if item.get('target_line'):
            where += ':%d' % item['target_line']
        if item.get('skipped'):
            reason = 'file not found' if item.get('missing') else 'not opened: the run was not clean'
            return '<div class="av-wait">%s<div class="av-skipped">%s</div></div>' % (line(where), reason)
        return ('<div class="av-file">%s<span class="av-path">%s</span>'
                '<b class="av-open"%s>Open</b></div>'
                % (number_html, escape(where),
                   page.go(open_item(item['path'], item.get('target_line') or 1))))

    if kind == 'check':
        if item.get('skipped'):
            return ('<div class="av-wait">%s<div class="av-skipped">skipped: the run was not clean</div></div>'
                    % line(item['text']))
        couldnt = value == run_items.CHECK_COULDNT
        box = '☑' if value is True else ('⊘' if couldnt else '☐')
        return ('<div class="av-wait av-check%s"%s>%s<span class="av-box">%s</span>'
                '<span class="av-wait-text">%s</span></div>'
                '<div class="av-choices av-check-alt"><div class="av-choice%s"%s>couldn\u2019t test</div></div>'
                % (' on' if value is True else '', page.go(check_item(number)), number_html,
                   box, escape(item['text']),
                   ' on' if couldnt else '', page.go(('check_couldnt', number))))

    if kind == 'pick':
        chosen = list(value or [])
        choices = ''.join(
            '<div class="av-choice%s"%s>%s%s</div>'
            % (' on' if option in chosen else '', page.go(('pick', number, option)),
               '✓ ' if option in chosen else '', escape(option))
            for option in item.get('options') or [])
        aside = ('<div class="av-typed">%d picked</div>' % len(chosen)) if chosen else ''
        return ('<div class="av-wait">%s<div class="av-choices">%s</div>%s</div>'
                % (line(item['text']), choices, aside))

    fold = ('ask', number)
    if kind == 'scale':
        answered = isinstance(value, (int, float)) and not isinstance(value, bool)
        if answered and fold not in unfolded:
            return ('<div class="av-wait av-done"%s>%s<div class="av-answer">→ %g/10</div></div>'
                    % (page.go(fold_item(fold)), line(item['text']), value))
        choices = ''.join(
            '<div class="av-choice av-scale%s"%s>%d</div>'
            % (' on' if answered and value == score else '', page.go(answer_item(number, score)), score)
            for score in range(11))
        ends = ''
        if item.get('low') or item.get('high'):
            ends = ('<div class="av-scale-ends"><span>0 · %s</span><span>10 · %s</span></div>'
                    % (escape(item.get('low') or ''), escape(item.get('high') or '')))
        return ('<div class="av-wait">%s<div class="av-choices">%s</div>%s</div>'
                % (line(item['text']), choices, ends))

    options = list(item.get('options') or [])
    choice, typed = run_items.ask_parts(item, value)
    status_badge = ''
    if typed and visuals is not None:      # the arrow already says answered; flag typed ones
        status_badge = ' ' + visuals.badge('TYPED', colour=FORGE_BLUE)

    if (choice or typed) and fold not in unfolded:
        said = ' · '.join(escape(str(part)) for part in (choice, typed) if part)
        return ('<div class="av-wait av-done"%s>%s<div class="av-answer">→ %s%s</div></div>'
                % (page.go(fold_item(fold)), line(item['text']), said, status_badge))

    choices = ''.join(
        '<div class="av-choice%s"%s>%s</div>'
        % (' on' if choice == option else '', page.go(answer_item(number, option)),
           escape(option))
        for option in options)
    fields = editor_fields()
    if fields is not None:
        box = fields.text(ask_field(number), typed or '',
                          placeholder='✎ Type instead, or add a comment…')
    elif typed:
        box = ('<div class="av-type-box filled"%s><span class="av-type-label">✎ typed · tap to change</span>%s</div>'
               % (page.go(other_item(number)), escape(typed)))
    else:
        box = ('<div class="av-type-box"%s>✎ Type instead, or add a comment…</div>'
               % page.go(other_item(number)))
    return ('<div class="av-wait">%s<div class="av-choices">%s</div>%s</div>'
            % (line(item['text']), choices, box))


# ---- Typing on the page (editorkit.web.fields, 2026-12-13) -------------------

NOTES_FIELD = 'anvil-notes'        # the 📝 Notes box's field key
ASK_FIELD_PREFIX = 'anvil-ask-'    # plus an item's number: an ASK's typed answer


def editor_fields():
    """editorkit.web.fields, or None on an older editorkit: then Notes and
    typed answers keep their composer rows, so the Forge loop never breaks."""
    try:
        from editorkit.web import fields
        return fields
    except Exception:
        return None


def ask_field(number):
    return ASK_FIELD_PREFIX + str(number)


def ask_number(key):
    """The item number in an ASK field's key, or None for any other key."""
    if not key.startswith(ASK_FIELD_PREFIX):
        return None
    try:
        return int(key[len(ASK_FIELD_PREFIX):])
    except ValueError:
        return None
def notes_html(page, notes):
    """📝 Notes: on every run, under what the bundle asked for. A box to type
    in (editorkit.web.fields, live: saved while typing, sent back by Copy
    reply). On an older editorkit, a row whose tap opens the composer."""
    fields = editor_fields()
    if fields is None:
        if notes:
            label = '📝 Notes · tap to add more'
            shown = '<div class="av-typed" style="white-space:pre-wrap">%s</div>' % escape(notes)
        else:
            label = '📝 Notes · tap to add your thoughts on this run'
            shown = ''
        return ('<div class="av-wait" style="cursor:pointer"%s><div class="av-wait-text">%s</div>%s</div>'
                % (page.go(NOTES), label, shown))
    return ('<div class="av-wait"><div class="av-wait-text">📝 Notes</div>%s</div>'
            % fields.area(NOTES_FIELD, notes or '', placeholder='Your thoughts on this run…',
                          rows=2, live=True))


def board_picks_html(page, lines):
    """Cards added from the Board, shown under Notes until the reply is copied."""
    return ('<div class="av-wait"><div class="av-wait-text">📌 From the Board · %s</div>'
            '<div class="av-copy">%s</div><div class="av-choices">'
            '<div class="av-choice"%s>Take them out of the reply</div></div></div>'
            % (plural(len(lines), 'card'), escape('\n'.join(lines)),
               page.go(('board_reply_clear',))))


def add_waiting(page, items, answers, unfolded=()):
    """Waiting for you: what the bundle asked for, numbered as in the reply,
    then 📝 Notes (always), and the reply button once there is anything to
    send back. That button fills in when every question is answered."""
    answers = answers or {}
    to_answer = run_items.answerable(items) if items else []
    answered = run_items.answered_count(items, answers) if to_answer else 0
    if items:
        aside = '%d of %d answered' % (answered, len(to_answer)) if to_answer else ''
        section_label(page, 'WAITING FOR YOU', aside)
        if visuals is not None and to_answer and answered < len(to_answer):
            page.parts.append(visuals.meter(answered, total=len(to_answer),
                                            label='Replies ready', colour=FORGE_BLUE))
        page.parts.append(''.join(
            waiting_html(page, item, answers.get(str(item['number'])) or {}, unfolded)
            for item in items))
    notes = run_items.notes_of(answers)
    page.parts.append(notes_html(page, notes))
    picked = run_items.board_of(answers)
    if picked:
        page.parts.append(board_picks_html(page, picked))
    if run_items.has_reply(items, answers):
        done = answered == len(to_answer)
        label = 'Copy packet with reply'
        if not done:
            label += ' · %d of %d' % (answered, len(to_answer))
        add_button_row(page, ((label, COPY_REPLY),), kind='primary' if done else 'secondary')


def add_changed(page, model, unfolded):
    files = changed_files(model)
    if not files:
        return
    section_label(page, 'CHANGED', plural(len(files), 'file'))
    for index, (path, rows) in enumerate(files):
        name = ('file', path)
        is_open = name in unfolded
        added = sum(len(edit_lines(row)[1]) for row in rows)
        removed = sum(len(edit_lines(row)[0]) for row in rows)
        line = rows[-1].start_line or 1
        page.parts.append(
            '<div class="av-file"%s><span class="av-fold">%s</span>'
            '<span class="av-path">%s</span><span class="av-plus">+%d</span>'
            '<span class="av-minus">−%d</span><b class="av-open"%s>Open</b></div>'
            % (page.go(fold_item(name)), UNFOLDED if is_open else FOLDED, escape(path),
               added, removed, page.go(open_item(path, line))))
        if is_open:
            found = []
            for row in rows:
                found.extend(diff_rows(row))
            page.parts.append(codeview.rows_section('av%d' % index, None, found)[0])


def touched_files(model):
    """(paths, edited): files the run edited, then ones it read or ran, that
    exist under the project root. edited is the set of edited paths."""
    edited = [path for path, rows in changed_files(model)]
    looked_at = []
    for row in model.rows:
        if row.path and row.op in LOOKED_AT_OPS and row.tone == 'success':
            path = row.path.split('::')[0]
            if path not in edited and path not in looked_at:
                looked_at.append(path)
    root = getattr(model, 'project_root', '') or ''
    paths = [path for path in edited + looked_at
             if root and os.path.isfile(os.path.join(root, path))]
    return paths, set(edited)


def add_touched(page, model):
    """Touched files as the Toolbox draws files (Home, Find): a card each,
    with small actions: copy its path, copy the whole file, and for Python
    run it through Forge. Without the Toolbox's file cards, slim rows: name,
    folder, a tag when edited; a tap opens the file either way."""
    paths, edited = touched_files(model)
    if not paths:
        return
    edited_count = len([path for path in paths if path in edited])
    read_or_run_count = len(paths) - edited_count
    section_label(page, 'TOUCHED', '%d edited · %d read or run'
                  % (edited_count, read_or_run_count))

    if filecards is not None:
        root = model.project_root
        made = []
        for path in paths:
            card = filecards.file_card(os.path.join(root, path), open_item(path, 1),
                                       where=os.path.dirname(path) or '.')
            if hasattr(card, '_replace'):        # cards.Card is a namedtuple: replace, never assign
                card = card._replace(actions=tuple(card.actions or ()) + tuple(touched_actions(path)))
            made.append(card)
        page.grid(made, min_width=filecards.CARD_WIDTH)
        return
    rows = []
    for path in paths:
        tag = '<span class="av-tag">edited</span>' if path in edited else ''
        rows.append('<div class="av-touch"%s><span class="av-touch-name">%s</span>'
                    '<span class="av-touch-where">%s</span>%s</div>'
                    % (page.go(open_item(path, 1)), escape(os.path.basename(path)),
                       escape(os.path.dirname(path) or '.'), tag))
    page.parts.append('<div class="av-group">%s</div>' % ''.join(rows))


def touched_actions(path):
    """A touched file's card actions: ⧉ path, 📋 copy (the whole file) and,
    for Python, ▶ run (a RUN bundle, run through Forge at once)."""
    actions = [cards.Action('⧉ path', ('copy_text', path, 'Path copied: %s' % path)),
               cards.Action('📋 copy', ('copy_file', path))]
    if path.endswith('.py'):
        actions.append(cards.Action('▶ run', ('run_file', path)))
    return actions


def plain_output_html(row):
    """An op's packet preview as prose code: what every op showed before
    renders, and what an op without a renderer still shows."""
    shown, hidden = clipped((row.preview or row.message or 'No output.').splitlines(),
                            OUTPUT_LINES)
    if hidden:
        shown.append('… %s' % plural(hidden, 'more line'))
    return prose.article(prose.code('\n'.join(shown), python=False))


SHOWABLE_OPS = ('WRITE', 'REPLACE', 'INSERT', 'DELETE')   # ops with 🔍 Show me (op_window.py)


def operation_html(page, row, slowest, unfolded, opened_by_default=False):
    name = ('op', row.number)
    colour = TONE_COLOURS[row.tone]
    status = ''
    if row.tone != 'success':
        status = ' <span class="av-status">%s</span>' % escape(row.status)
    bar = ''
    if row.seconds is not None:
        width = max(3, min(100, round(100.0 * row.seconds / max(slowest, 0.001))))
        bar = ('<span class="av-track"><span class="av-fill" style="width:%d%%;'
               'background:%s"></span></span>'
               '<span class="av-secs">%.2fs</span>' % (width, op_colour(row.op), row.seconds))
    detail = ''
    if (name in unfolded) != opened_by_default:
        context = renders.RenderContext(open_item, fold_item, unfolded)
        rendered = renders.detail_html(page, row, context)
        show = ''
        if row.op in SHOWABLE_OPS and row.tone == 'success':
            show = '<div class="av-show">%s</div>' % button_html(
                page, '🔍 Show me beside the code', ('show_op', row.number))
        detail = '<div class="av-detail">%s%s</div>' % (show, rendered or plain_output_html(row))
    why = str((row.parsed_op.get('directives') or {}).get('WHY') or '').strip()
    why_html = '<div class="av-why">%s</div>' % escape(why) if why else ''
    tint = op_colour(row.op)
    return ('<div class="av-op"%s style="--c:%s;box-shadow:inset 3px 0 0 %s">'
            '<div class="av-op-top">'
            '<span class="av-glyph" style="color:%s">%s</span>'
            '<span class="av-counter">%s</span>'
            '<span class="av-opname" style="color:%s">%s%s</span>%s</div>'
            '<div class="av-target">%s</div>%s%s</div>'
            % (page.go(fold_item(name)), tint, tint, colour, escape(row.glyph),
               escape(row.counter), tint, escape(row.op), status, bar,
               escape(row.short_target(70)), why_html, detail))


def add_operations(page, model, unfolded):
    if not model.rows:
        return
    look = is_look_run(model)
    is_open = 'ops' not in unfolded
    summary = ', '.join('%d %s' % (model.counts[tone], word)
                        for tone, word in TONE_WORDS if model.counts[tone])
    section_label(page, 'OPERATIONS', summary, fold='ops', is_open=is_open)
    if is_open:

        page.parts.append(''.join(operation_html(page, row, model.slowest, unfolded, look)
                                  for row in model.rows))


# --- The page ---------------------------------------------------------------

def build_page(model, unfolded=(), arriving=False, items=(), answers=None,
               history=None, live_windows=()):
    """The whole run as one cards.Page.

    unfolded: see the module docstring. arriving=True plays the arrival
    (the verdict rises in, the bars grow); pass it only for a run's first
    draw, or every fold tap would replay it. items and answers (items.py)
    are what the bundle asked for and what has been answered so far.
    """
    unfolded = set(unfolded)
    items = list(items)
    answers = answers or {}
    reply = run_items.has_reply(items, answers)
    page = cards.Page()
    page.parts.append('<div class="av-page%s">' % (' av-arrive' if arriving else ''))
    add_banner(page, model)
    add_buttons(page, model, history, reply=reply)
    if dryrun_page.is_dry_run(model):
        dryrun_page.add_dry_run(
            page, model, renders.RenderContext(open_item, fold_item, unfolded))
        add_waiting(page, items, answers, unfolded)
        page.parts.append('</div>')
        return page
    add_failures(page, model, unfolded)
    try:
        paths, edited = touched_files(model)
        workstation.add_workspace(page, paths, edited)
    except Exception as error:
        print('Anvil file shortcuts:', error)
        workstation.add_workspace(page, (), ())
    if live_windows:
        page.parts.append(
            '<div class="aw-kicker">New windows · %d</div>'
            % len(live_windows))
        for live_window in live_windows:
            page.parts.append(visual_output.window_card(page, live_window))
    add_waiting(page, items, answers, unfolded)
    add_operations(page, model, unfolded)
    add_changed(page, model, unfolded)
    add_touched(page, model)
    page.parts.append('</div>')
    return page


# --- The live page (a run still going) --------------------------------------

def live_tone(status):
    """'APPLIED' -> success, 'SKIPPED_…' -> warning, 'FAILED_…' -> danger."""
    for prefix, tone in LIVE_TONES:
        if str(status).upper().startswith(prefix):
            return tone
    return 'warning'


def short(text, limit=LIVE_TARGET_CHARACTERS):
    text = str(text or '')
    return text if len(text) <= limit else text[:limit - 1] + '…'


def live_row_html(number, entry, slowest):
    tone = live_tone(entry.get('status'))
    colour = TONE_COLOURS[tone]
    width = max(3, min(100, round(100.0 * entry['seconds'] / max(slowest, 0.001))))
    status = ''
    if tone != 'success':
        status = ' <span class="av-status">%s</span>' % escape(entry.get('status') or '')
    return ('<div class="av-op"><div class="av-op-top">'
            '<span class="av-glyph" style="color:%s">%s</span>'
            '<span class="av-counter">%d</span>'
            '<span class="av-opname" style="color:%s">%s%s</span>'
            '<span class="av-track"><span class="av-fill" style="width:%d%%"></span></span>'
            '<span class="av-secs">%.2fs</span></div>'
            '<div class="av-target">%s</div></div>'
            % (colour, LIVE_GLYPHS[tone], number, colour, escape(entry.get('op') or '?'),
               status, width, entry['seconds'], escape(short(entry.get('target')))))


def clock_text(seconds):
    """How long an op has run: 3.4s under a minute, then 1:05."""
    if seconds < 60:
        return '%.1fs' % seconds
    return '%d:%02d' % (seconds // 60, seconds % 60)


# The running op's clock ticks in the page itself, so it keeps counting
# while Python is busy with the op. Each drawn clock carries the seconds
# already run (data-base); a page that redraws picks up from there. Safe
# to run again: it starts one interval per page.
CLOCK_SCRIPT = """
if (!window.avClock) {
  window.avClock = setInterval(function () {
    var clock = document.getElementById('av-clock');
    if (!clock) return;
    if (!clock.dataset.t0)
      clock.dataset.t0 = Date.now() - parseFloat(clock.dataset.base || '0') * 1000;
    var s = (Date.now() - clock.dataset.t0) / 1000;
    var r = Math.floor(s % 60);
    clock.textContent = s < 60 ? s.toFixed(1) + 's'
                               : Math.floor(s / 60) + ':' + (r < 10 ? '0' : '') + r;
  }, 100);
}
"""


def active_row_html(number, active, seconds=0.0):
    """The op still running: its name, a pulse, and a clock counting up
    from seconds (CLOCK_SCRIPT keeps it ticking)."""
    return ('<div class="av-op av-running"><div class="av-op-top">'
            '<span class="av-glyph" style="color:var(--av-blue)">•</span>'
            '<span class="av-counter">%d</span>'
            '<span class="av-opname" style="color:var(--av-blue)">%s '
            '<span class="av-status">running…</span></span>'
            '<span class="av-secs" id="av-clock" data-base="%.2f">%s</span></div>'
            '<div class="av-target">%s</div></div>'
            % (number, escape(active.get('op') or '?'), seconds, clock_text(seconds),
               escape(short(active.get('target')))))


def build_live_page(snapshot, active_seconds=0.0):
    """A run still going, as one cards.Page, from Forge's live record
    (forge.adapters.pythonista.landing.live.LiveRun.snapshot(): stamp, mode,
    total, finished [{op, target, status, seconds}], active, done).
    active_seconds: how long the active op has run so far, for its clock."""
    finished = list(snapshot.get('finished') or [])
    active = snapshot.get('active')
    total = snapshot.get('total') or 0
    step = len(finished) + (1 if active else 0)
    where = 'op %d of %d' % (step, total) if total else 'starting'
    elapsed = sum(entry['seconds'] for entry in finished)
    summary = '%s  ·  %s  ·  %s  ·  %.1fs' % (str(snapshot.get('mode') or 'dev').upper(),
                                            snapshot.get('stamp') or 'no stamp', where, elapsed)
    page = cards.Page()
    page.parts.append('<div class="av-page">')
    page.parts.append(
        '<div class="av-banner"><div class="av-rule"></div>'
        '<div class="av-verdict" style="color:var(--av-blue)">%s</div>'
        '<div class="av-summary">%s</div><div class="av-rule"></div></div>'
        % (escape(spaced('RUNNING')), escape(summary)))
    done_width = round(100.0 * len(finished) / total) if total else 0
    page.parts.append(
        '<div class="av-outcomes"><div class="av-outcome">'
        '<span class="av-name" style="color:var(--av-blue)">done</span>'
        '<span class="av-track"><span class="av-fill" style="width:%d%%"></span></span>'
        '<span class="av-count">%d</span></div></div>' % (done_width, len(finished)))
    section_label(page, 'OPERATIONS', '%d of %d' % (len(finished), total) if total else '')

    slowest = max([entry['seconds'] for entry in finished] + [0.001])
    rows = [live_row_html(index + 1, entry, slowest) for index, entry in enumerate(finished)]
    if active:
        rows.append(active_row_html(step, active, active_seconds))
    page.parts.append(''.join(rows))
    page.parts.append('</div>')
    return page


# --- The look ---------------------------------------------------------------
#
# Theme tokens (var(--text), --muted, --wash, --wash-strong, --rule) for
# everything; colour only says status (TONE_COLOURS) or "tap me" (Forge
# blue). Words in the system font; Menlo for ops, paths and stamps.

CSS = ':root { --av-blue: %s; }\n' % FORGE_BLUE + """
.av-verdict-line { display: flex; align-items: baseline; flex-wrap: wrap; gap: 0 8px;
    padding: 10px 4px 2px; font: 16px/1.4 -apple-system, sans-serif; }
.av-verdict-mark { font-weight: 700; }
.av-verdict-words { font-weight: 600; }
.av-meta { font: 11px/1.5 Menlo, monospace; color: var(--muted); overflow-wrap: anywhere; }
.av-verdict-card { margin: 8px 2px 2px; padding: 10px 12px 8px; border-radius: 12px;
    background: var(--wash); box-shadow: inset 3px 0 0 var(--c, transparent); }
.av-verdict { font: 600 18px/1.3 -apple-system, sans-serif; }
.av-verdict-plain { padding: 12px 4px 4px; }
.av-verdict-head { display: flex; align-items: baseline; gap: 8px;
    font: 600 20px/1.3 -apple-system, sans-serif; color: var(--text); }
.av-verdict-meta { font: 13px/1.5 -apple-system, sans-serif; color: var(--muted);
    padding-top: 2px; overflow-wrap: anywhere; }
.av-facts { display: flex; flex-wrap: wrap; gap: 10px 24px; padding: 12px 0 6px; }
.av-fact { display: flex; flex-direction: column; }
.av-fact b { font: 600 20px/1.2 -apple-system, sans-serif; color: var(--text); }
.av-fact span { font: 500 14px/1.4 -apple-system, sans-serif; color: var(--muted); }
.av-show { padding: 6px 0 10px; }
.av-copy { font: 13px/1.45 Menlo, monospace; color: var(--text); background: var(--wash);
    border-radius: 10px; padding: 10px 12px; margin: 8px 0 6px; white-space: pre-wrap;
    overflow-wrap: anywhere; }
.av-why { font: 15px/1.45 -apple-system, sans-serif; color: var(--text);
    margin: 6px 0 2px; padding: 1px 0 1px 10px;
    box-shadow: inset 2px 0 0 var(--av-blue); }
.av-banner { text-align: center; }
.av-rule { border-top: 1px solid var(--rule); margin: 8px 2px; }
/* Toolbar (2026-12-06): one wrapping row of compact pills in Code's style;
   the filled button stretches, the rest keep their own width. */
.av-toolbar { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin: 6px 0 14px; }
.av-tool { flex: 0 0 auto; padding: 7px 11px; border-radius: 8px; border: 1px solid var(--line);
    background: var(--wash); color: var(--text); font: 600 14px -apple-system, sans-serif;
    white-space: nowrap; cursor: pointer; -webkit-user-select: none; }
.av-tool.primary { flex: 1 1 auto; text-align: center; background: #e8335a;
    border-color: #e8335a; color: #fff; }
.av-tool.nav { min-width: 34px; text-align: center; }
.av-tool.danger { color: #f3a6ad; background: rgba(224,108,117,.14); border-color: rgba(224,108,117,.45); }
/* Verdict card (2026-12-06): the run's tone colour (--c) tints the card
   through a faint overlay, edges it and fills the badge. */
.av-hero { position: relative; isolation: isolate; margin: 6px 2px 10px; padding: 14px 14px 10px;
    border-radius: 14px; background: var(--wash); }
.av-hero::before { content: ""; position: absolute; inset: 0; border-radius: 14px; z-index: -1;
    background: linear-gradient(135deg, var(--c), transparent); opacity: .18; }
.av-hero::after { content: ""; position: absolute; inset: 0; border-radius: 14px;
    border: 1px solid var(--c); opacity: .4; pointer-events: none; }
.av-hero-head { display: flex; align-items: center; gap: 10px; }
.av-hero-mark { width: 28px; height: 28px; border-radius: 14px; display: flex; align-items: center;
    justify-content: center; background: var(--c); color: #fff; font: 700 15px -apple-system, sans-serif;
    flex: 0 0 auto; }
.av-hero-words { font: 700 20px/1.2 -apple-system, sans-serif; color: var(--text); flex: 1 1 auto; }
.av-hero-when { font: 500 14px -apple-system, sans-serif; color: var(--text); opacity: .72;
    white-space: nowrap; }
.av-hero .av-facts { display: grid; grid-template-columns: repeat(auto-fit, minmax(72px, 1fr));
    gap: 8px; padding: 12px 0 0; }
.av-hero .av-fact { background: var(--wash); border-radius: 10px; padding: 8px 10px; }
.av-hero .av-fact b { font: 700 20px/1.15 -apple-system, sans-serif; }
.av-hero .av-fact span { font: 500 13px/1.4 -apple-system, sans-serif; letter-spacing: .02em;
    color: var(--text); opacity: .72; }
.av-hero-stamp { font: 12px/1.4 Menlo, monospace; color: var(--text); opacity: .55;
    text-align: right; padding-top: 8px; }
/* Small cards in the verdict card's style: failures and carry-on (2026-12-06). */
.av-hero-small { padding: 12px 14px; margin: 8px 2px; }
.av-hero-small .av-hero-mark { width: 24px; height: 24px; border-radius: 12px; font-size: 13px; }
.av-hero-title { font: 600 15px/1.3 Menlo, monospace; color: var(--text); flex: 1 1 auto;
    overflow-wrap: anywhere; }
.av-hero-code { margin-top: 10px; padding: 10px 12px; border-radius: 10px; background: var(--wash);
    font: 600 14px/1.45 Menlo, monospace; color: var(--text); white-space: pre-wrap;
    word-break: break-word; }
.av-hero-msg { margin-top: 8px; font: 14px/1.4 -apple-system, sans-serif; color: var(--text);
    opacity: .75; }
.av-summary { font: 11px/1.5 Menlo, monospace; color: var(--muted); padding: 2px 4px 0; }
.av-outcomes { padding: 8px 0 2px; }
.av-outcome { display: flex; align-items: center; font: 13px/1.7 -apple-system, sans-serif; }
.av-name { flex: 0 0 66px; }
.av-track { display: block; flex: 1 1 auto; height: 8px; border-radius: 4px;
    background: var(--wash-strong); overflow: hidden; }
.av-fill { display: block; height: 100%; border-radius: 4px; background: var(--av-blue); }
.av-count { flex: 0 0 30px; text-align: right; font-family: Menlo, monospace; }
.av-buttons { display: flex; padding: 10px 2px 0; }
.av-button { flex: 1 1 0; min-width: 0; margin: 0 4px; text-align: center; padding: 12px 4px;
    border-radius: 12px; font: 600 15px/1.2 -apple-system, sans-serif; cursor: pointer;
    color: var(--av-blue); background: var(--wash-strong); }
.av-button.nav { color: var(--text); }
.av-button.danger { color: #FF5A5F; background: rgba(255, 90, 95, 0.12); }
.av-button.primary { color: #0B1220; background: var(--av-blue); padding: 13px 4px; font-size: 16px; }
.av-controls { display: flex; flex-wrap: wrap; justify-content: center; gap: 2px 22px;
    padding: 10px 4px 0; font: 14px/1.4 -apple-system, sans-serif; }
.av-control { color: var(--muted); cursor: pointer; padding: 4px 2px; }
.av-control.danger { color: #FF5A5F; }
.av-section { font: 600 11px/1.4 -apple-system, sans-serif; color: var(--muted);
    text-transform: uppercase; letter-spacing: 0.06em; padding: 18px 4px 6px; }
.av-aside { font-weight: normal; margin-left: 10px; letter-spacing: 0; text-transform: none; }
.av-fold { display: inline-block; width: 1.3em; color: var(--av-blue); }
.av-file { display: flex; align-items: baseline; padding: 8px 4px;
    border-top: 1px solid var(--rule); font: 12px/1.4 Menlo, monospace; cursor: pointer; }
.av-path { flex: 1 1 auto; min-width: 0; overflow-wrap: anywhere; padding-right: 8px; }
.av-plus { color: #4CD964; padding-right: 6px; }
.av-minus { color: #FF5A5F; padding-right: 10px; }
.av-open { flex: 0 0 auto; font: 600 13px -apple-system, sans-serif; color: var(--av-blue);
    background: var(--wash-strong); border-radius: 8px; padding: 4px 10px; }
.av-op { padding: 9px 12px 10px; margin: 6px 0; border-radius: 12px; background: var(--wash); cursor: pointer; }
.av-op-top { display: flex; align-items: center; font: 13px/1.4 Menlo, monospace; }
.av-glyph { flex: 0 0 18px; font-weight: bold; }
.av-counter { flex: 0 0 48px; color: var(--muted); font-size: 11px; }
.av-opname { flex: 1 1 auto; min-width: 0; font-weight: bold; }
.av-status { font-weight: normal; font-size: 10px; }
.av-op .av-track { flex: 0 0 60px; height: 4px; }
.av-secs { flex: 0 0 48px; text-align: right; color: var(--muted); font-size: 11px; }
.av-target { font: 10px/1.4 Menlo, monospace; color: var(--muted); padding-left: 18px;
    overflow-wrap: anywhere; }
.av-detail { padding: 6px 0 0; }
@keyframes av-pop { from { opacity: 0; transform: translateY(4px); }
    to { opacity: 1; transform: none; } }
@keyframes av-grow { from { width: 0; } }
.av-arrive .av-verdict-line, .av-arrive .av-verdict-card { animation: av-pop 0.3s ease-out; }
.av-arrive .av-fill { animation: av-grow 0.45s ease-out; }
.av-wait { padding: 11px 4px; border-top: 1px solid var(--rule);
    font: 15px/1.4 -apple-system, sans-serif; }
.av-wait-line { display: flex; align-items: baseline; }
.av-wait-text { flex: 1 1 auto; min-width: 0; overflow-wrap: anywhere; }
.av-num { flex: 0 0 24px; color: var(--muted); font: 600 13px/1.4 -apple-system, sans-serif; }
.av-choices { display: flex; flex-wrap: wrap; gap: 8px; padding: 10px 0 2px 24px; }
.av-choice { padding: 8px 15px; border-radius: 18px; background: var(--wash-strong);
    color: var(--text); font: 15px/1.2 -apple-system, sans-serif; cursor: pointer; }
.av-choice.on { background: var(--av-blue); color: #0B1220; font-weight: 600; }
.av-done { cursor: pointer; }
.av-answer { padding: 3px 0 0 24px; color: var(--muted); font-size: 14px; }
.av-check { display: flex; align-items: center; cursor: pointer; padding: 12px 4px; }
.av-box { flex: 0 0 34px; font-size: 24px; line-height: 1; color: var(--av-blue); }
.av-check.on .av-wait-text { opacity: 0.6; }
.av-skipped { color: var(--muted); font-size: 13px; padding: 3px 0 0 24px; }
.av-typed { color: var(--muted); font-size: 14px; padding: 4px 0 0 24px; }
.av-group { margin: 0 2px; border-radius: 12px; background: var(--wash); overflow: hidden; }
.av-touch { display: flex; align-items: baseline; gap: 8px; padding: 10px 12px;
    border-top: 1px solid var(--rule); cursor: pointer; font: 15px/1.3 -apple-system, sans-serif; }
.av-touch:first-child { border-top: none; }
.av-touch-name { font-weight: 600; }
.av-touch-where { flex: 1 1 auto; min-width: 0; color: var(--muted); font-size: 13px;
    overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.av-tag { font: 600 12px -apple-system, sans-serif; color: #4CD964; }
.av-muted { color: var(--muted); }
.av-project-title { font: 600 18px/1.3 -apple-system, sans-serif; padding: 10px 4px 4px; }
.av-field { padding: 6px 4px; font: 14px/1.4 -apple-system, sans-serif; }
.av-field-label { font: bold 10px/1.6 Menlo, monospace; color: var(--muted);
    letter-spacing: 0.04em; }
.av-note-date { font: 11px/1.5 Menlo, monospace; color: var(--muted); }
@keyframes av-pulse { 50% { opacity: 0.5; } }
.av-running { animation: av-pulse 1.2s ease-in-out infinite; }
"""


def tile_css():
    """CSS for a tile showing Anvil's pages: visuals, file cards, and Anvil's look."""
    vis_css = visuals.CSS if visuals is not None else ''
    cards_css = filecards.CSS if filecards is not None else ''
    return (vis_css + cards_css + CSS + HERO_CSS
            + '.av-page { zoom: 1; }\n' + workstation.CSS
            + visual_output.CSS)


# The verdict's at-a-glance tiles and the failure cause cards (2026-11-30).
HERO_CSS = """
.av-verdict-card .ek-vis-stats { margin-top: 10px; }
.av-verdict-card .ek-vis-stat-val { font-size: 20px; }
.av-verdict-card .ek-vis-steps { margin-top: 8px; }
.av-cause { margin: 10px 0; padding: 12px 14px; border-radius: 12px; background: var(--wash);
            box-shadow: inset 3px 0 0 #FF5A5F; }
.av-cause-op { font: 600 12px/1.3 Menlo, monospace; color: var(--muted); }
.av-cause-line { margin-top: 6px; font: 600 15px/1.45 Menlo, monospace; color: var(--text);
                 white-space: pre-wrap; word-break: break-word; }
.av-cause-msg { margin-top: 6px; font-size: 14px; color: var(--muted); }
.av-choice.av-scale { min-width: 30px; text-align: center; padding-left: 8px; padding-right: 8px; }
.av-scale-ends { display: flex; justify-content: space-between; font-size: 12px; color: var(--muted);
                 margin: 2px 4px 0; }
.av-check-alt { margin: -4px 0 6px 34px; }
.av-type-box { margin: 8px 0 2px; padding: 10px 12px; border-radius: 10px; border: 1px dashed var(--line);
    font: 14px/1.4 -apple-system, sans-serif; color: var(--muted); cursor: pointer;
    white-space: pre-wrap; overflow-wrap: anywhere; -webkit-user-select: none; }
.av-type-box.filled { border-style: solid; color: var(--text); background: var(--wash); }
.av-type-label { display: block; font: 600 11px Menlo, monospace; color: var(--muted); margin-bottom: 4px; }
"""

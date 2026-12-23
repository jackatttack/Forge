"""Anvil's Runs page: Forge's recent runs, newest first, one card each.

Role: present · Part of: anvil/runs · Pure

Pure: build_runs(summaries, current) turns history.recent() into a
cards.Page. A tap on a card, or on its dot in the strip, hands back ('history', stamp); Refresh hands
back ('runs_refresh',). Run is its own tab, so there is no Back button. The
run Anvil is showing is outlined. Ops show as chips in their Dusk colours.
"""
from editorkit.web import cards

from . import page as run_page

escape = cards.escape

CHANGED_SHOWN = 3            # changed files listed on a card before "+N more"
OP_NAMES_SHOWN = 6           # op names listed on a card
VERDICT_WORDS = {'success': 'Clean', 'warning': 'Partial', 'danger': 'Failed'}
TONE_ORDER = ('success', 'warning', 'danger')
STRIP_DOT_SIZE = 18          # px; one dot per run in the strip above the cards
NO_BUNDLE_WORD = 'No bundle'
NO_BUNDLE_COLOUR = 'var(--muted)'
UNDO_WORD = 'Undo'                 # a clean run of only REVERTs (history.summary)
DRY_RUN_WORD = 'Dry run'           # a run that only looked (dryrun_page.py)
UNDO_COLOUR = '#A78BFA'            # soft violet: not new work, not a failure
REFRESH = ('runs_refresh',)
BACK_TO_RUN = ('history_close',)   # still understood by landing.py; no button sends it now
VERDICT_MARKS = {'Clean': '✓', 'Partial': '!', 'Failed': '✕', 'Undo': '⟲', 'Dry run': '👁', 'No bundle': '·'}
CARD_FONT = '-apple-system,system-ui,sans-serif'


def counts_words(counts):
    return ', '.join('%d %s' % (counts[tone], word)
                     for tone, word in run_page.TONE_WORDS if counts.get(tone))


def verdict(summary):
    """(word, colour) for a run's card and dot. A run with no bundle on the
    clipboard is grey and a clean run of only REVERTs is violet: neither is
    new work, and neither is a failure."""
    if summary.get('no_bundle'):
        return NO_BUNDLE_WORD, NO_BUNDLE_COLOUR
    if summary.get('undo'):
        return UNDO_WORD, UNDO_COLOUR
    if summary.get('dry_run'):
        return DRY_RUN_WORD, run_page.FORGE_BLUE
    return VERDICT_WORDS[summary['tone']], run_page.TONE_COLOURS[summary['tone']]


def tally_words(summaries):
    """'24 clean · 3 undo · 2 failed · 9 no bundle' across the runs shown."""
    counts = {}
    for summary in summaries:
        key = ('no_bundle' if summary.get('no_bundle')
               else 'undo' if summary.get('undo')
               else 'dry_run' if summary.get('dry_run') else summary['tone'])
        counts[key] = counts.get(key, 0) + 1
    words = ['%d %s' % (counts[tone], VERDICT_WORDS[tone].lower())
             for tone in TONE_ORDER if counts.get(tone)]
    if counts.get('undo'):
        words.insert(1 if counts.get('success') else 0,
                     '%d %s' % (counts['undo'], UNDO_WORD.lower()))
    if counts.get('dry_run'):
        words.append('%d %s' % (counts['dry_run'], DRY_RUN_WORD.lower()))
    if counts.get('no_bundle'):
        words.append('%d %s' % (counts['no_bundle'], NO_BUNDLE_WORD.lower()))
    return ' · '.join(words)


def history_strip(page, summaries, current=None):
    """One dot per run, oldest on the left, coloured by verdict. The run
    Anvil is showing is outlined; a tap opens that run like its card."""
    dots = []
    for summary in reversed(summaries):
        outline = 'outline:2px solid var(--accent);outline-offset:1px;' if summary['stamp'] == current else ''
        dots.append('<span%s style="flex:1 1 0;max-width:%dpx;height:%dpx;border-radius:5px;'
                    'background:%s;%s"></span>'
                    % (page.go(run_page.history_item(summary['stamp'])), STRIP_DOT_SIZE,
                       STRIP_DOT_SIZE, verdict(summary)[1], outline))
    return '<div style="display:flex;gap:3px;margin:8px 0 12px">%s</div>' % ''.join(dots)


def name_counts(names):
    """[(name, count)] in first-seen order: REPLACE REPLACE RUN -> REPLACE ×2, RUN."""
    order, counts = [], {}
    for name in names:
        if name not in counts:
            order.append(name)
        counts[name] = counts.get(name, 0) + 1
    return [(name, counts[name]) for name in order]


def run_card(page, summary, is_current):
    word, colour = verdict(summary)
    names = summary['op_names']
    facts = '%s · %s' % (run_page.plural(len(names), 'op'),
                         counts_words(summary['counts']) or 'none')
    grouped = name_counts(names)
    chips = ''.join(run_page.op_chip(name, count) for name, count in grouped[:OP_NAMES_SHOWN])
    if len(grouped) > OP_NAMES_SHOWN:
        chips += ('<span style="color:var(--muted);font-size:12px"> +%d</span>'
                  % (len(grouped) - OP_NAMES_SHOWN))
    changed = ''
    if summary['changed']:
        shown = summary['changed'][:CHANGED_SHOWN]
        more = len(summary['changed']) - len(shown)
        changed = ('<div style="font-family:Menlo,monospace;font-size:12px;margin-top:8px;'
                   'line-height:1.5;color:var(--text);opacity:.85">%s%s</div>'
                   % ('<br>'.join(escape(path) for path in shown),
                      '<br>+%d more' % more if more > 0 else ''))
    badge = ('<span style="display:inline-flex;align-items:center;justify-content:center;'
             'width:22px;height:22px;border-radius:50%%;background:%s;color:#16131f;'
             'font:700 13px %s">%s</span>'
             % (colour, CARD_FONT, escape(VERDICT_MARKS.get(word, ''))))
    style = ('padding:12px 14px;margin:10px 0;border-radius:14px;background:var(--wash);'
             'font-family:%s;box-shadow:inset 4px 0 0 %s;%s'
             % (CARD_FONT, colour,
                'outline:2px solid var(--accent);outline-offset:-2px;' if is_current else ''))
    return ('<div%s style="%s">'
            '<div style="display:flex;align-items:center;gap:8px">%s'
            '<b style="font:600 16px %s;color:%s">%s</b>'
            '<span style="margin-left:auto;color:var(--muted);font-size:13px">%s</span></div>'
            '<div style="color:var(--muted);font-size:13px;margin-top:6px">%s</div>'
            '<div>%s</div>%s</div>'
            % (page.go(run_page.history_item(summary['stamp'])), style, badge,
               CARD_FONT, colour, escape(word), escape(summary['when']),
               escape(facts), chips, changed))


def build_runs(summaries, current=None):
    page = cards.Page()
    page.parts.append('<div class="av-page">')
    run_page.section_label(page, 'RECENT RUNS', tally_words(summaries) or '%d shown' % len(summaries))
    page.parts.append('<div class="av-toolbar">%s</div>'
                      % run_page.tool_html(page, '↻ Refresh', REFRESH, ''))
    if not summaries:
        page.parts.append('<div style="color:var(--muted)">No stored runs yet.</div>')
    else:
        page.parts.append(history_strip(page, summaries, current))
    for summary in summaries:
        page.parts.append(run_card(page, summary, summary['stamp'] == current))
    page.parts.append('</div>')
    return page
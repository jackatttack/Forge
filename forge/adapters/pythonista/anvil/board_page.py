"""Anvil's Board tab: everything open across projects, as cards to tick.

Role: present · Part of: anvil/board · Pure

    page = build_board(cards, chosen, query, open_projects={'anvil'})
    tiles.Cards(window, extra_css=page.tile_css() + CSS)

Top to bottom: the theme bands, a hero card counting what is shown by
kind, a toolbar (Copy and Add to reply when anything is ticked, then
Search, Add, Refresh), then one heading per project. A project's heading
shows its counts and folds its cards, like Operations on the run page;
its ＋ adds a card straight to that project. Parked projects sit in one
group at the end. A search opens every project it matches.

A card wears its kind's colour in the verdict card's style. Its words are
set in code type. Tapping the card ticks it (and shows all its words);
board items carry a 🗑 that deletes on a second tap.

Taps hand back:

    ('board_toggle', key)       tick or untick a card
    ('board_remove', key)       delete a board item (armed on the first tap)
    ('board_project', project)  open or fold one project
    ('board_add', project)      type a new card for that project
    ('board_add',)              type a new card (project typed or general)
    ('board_copy',)             copy the ticked cards for the chat
    ('board_reply',)            add the ticked cards to the run's reply
    ('board_clear',)            untick everything
    ('board_search',)           type search words
    ('board_search_clear',)     show everything again
    ('board_refresh',)          read the board again
    ('board_fold',)             open or fold the parked group
"""
from editorkit.web import cards as card_kit

from . import board as board_data
from . import page as run_page

escape = card_kit.escape


# ---- Settings (editable) -----------------------------------------------------

BOARD_MARK = '▦'                  # the hero card's badge
BOARD_COLOUR = '#d66bc4'          # the hero card's tint: Dusk's edit pink
KIND_LOOK = {                     # kind: (badge mark, colour)
    'bug': ('!', '#FF5A5F'),
    'check': ('✓', '#4CD964'),
    'issue': ('?', '#FFD166'),
    'next': ('→', '#5AA9FF'),
    'feature': ('+', '#c79bff'),
}
OTHER_KIND_LOOK = ('·', '#9d8cff')
KIND_ORDER = ('bug', 'check', 'issue', 'next', 'feature')    # the hero's tiles
SEVERITY = ('bug', 'issue', 'check', 'feature', 'next')      # which kind edges a project's tab
PLURALS = {'bug': 'bugs', 'check': 'checks', 'issue': 'issues',
           'next': 'next', 'feature': 'features'}


# ---- Items taps hand back ----------------------------------------------------

COPY = ('board_copy',)
REPLY = ('board_reply',)
CLEAR = ('board_clear',)
SEARCH = ('board_search',)
CLEAR_SEARCH = ('board_search_clear',)
ADD = ('board_add',)
REFRESH = ('board_refresh',)
PARKED_FOLD = ('board_fold',)


def toggle_item(key):
    return ('board_toggle', key)


def remove_tap(key):
    return ('board_remove', key)


def project_fold(project):
    return ('board_project', project)


def add_to(project):
    return ('board_add', project)


# ---- Pieces ------------------------------------------------------------------

def kind_look(kind):
    return KIND_LOOK.get(kind, OTHER_KIND_LOOK)


def kind_label(kind, count):
    return kind if count == 1 else PLURALS.get(kind, kind + 's')


def count_kinds(cards):
    """[(kind, count)] in KIND_ORDER, then any other kinds, skipping none."""
    counts = {}
    for card in cards:
        counts[card['kind']] = counts.get(card['kind'], 0) + 1
    order = list(KIND_ORDER) + sorted(kind for kind in counts if kind not in KIND_ORDER)
    return [(kind, counts[kind]) for kind in order if counts.get(kind)]


def counts_words(cards):
    return ' · '.join('%d %s' % (count, kind_label(kind, count))
                      for kind, count in count_kinds(cards))


def fold_mark(is_open):
    return '<span class="av-fold">%s</span>' % (run_page.UNFOLDED if is_open else run_page.FOLDED)


def group_label(page, words, aside, item=None, is_open=None):
    """A section label like the run page's; with item, a tap hands it back."""
    mark = fold_mark(is_open) if is_open is not None else ''
    return ('<div class="av-section"%s>%s%s<span class="av-aside">%s</span></div>'
            % (page.go(item) if item else '', mark, escape(words), escape(aside)))


def edge_colour(rows):
    """The colour of the most pressing kind among rows (SEVERITY order)."""
    kinds = set(card['kind'] for card in rows)
    for kind in SEVERITY:
        if kind in kinds:
            return kind_look(kind)[1]
    return OTHER_KIND_LOOK[1]


def project_label(page, project, rows, is_open):
    """A project's tab: a soft card edged in its most pressing kind's
    colour, its name, and a chip per kind. A tap opens or folds it; its ＋
    adds a card to it. The two taps sit side by side, never one inside the
    other."""
    chips = ''.join(
        '<span class="av-bd-chip" style="--k:%s">%d %s</span>'
        % (kind_look(kind)[1], count, escape(kind_label(kind, count)))
        for kind, count in count_kinds(rows))
    fold = ('<span class="av-bd-fold"%s><span class="av-bd-name">%s%s</span>'
            '<span class="av-bd-chips">%s</span></span>'
            % (page.go(project_fold(project)), fold_mark(is_open), escape(project), chips))
    plus = '<span class="av-bd-plus"%s>＋</span>' % page.go(add_to(project))
    return ('<div class="av-bd-row%s" style="--c:%s">%s%s</div>'
            % (' open' if is_open else '', edge_colour(rows), fold, plus))


def summary_html(shown, query, total):
    """The hero card: Board, how many are shown, a tile per kind."""
    stats = ''.join(
        '<div class="av-bd-stat" style="--k:%s"><b>%d</b><span>%s</span></div>'
        % (kind_look(kind)[1], count, escape(kind_label(kind, count)))
        for kind, count in count_kinds(shown))
    if query:
        when = '“%s” · %d of %d' % (query, len(shown), total)
    else:
        when = run_page.plural(len(shown), 'item')
    return ('<div class="av-hero" style="--c:%s"><div class="av-hero-head">'
            '<span class="av-hero-mark">%s</span><span class="av-hero-words">Board</span>'
            '<span class="av-hero-when">%s</span></div><div class="av-bd-stats">%s</div></div>'
            % (BOARD_COLOUR, escape(BOARD_MARK), escape(when), stats))


def toolbar_html(page, chosen, query, can_reply):
    count = len(chosen)
    tools = []
    if count:
        tools.append(run_page.tool_html(page, '⧉ Copy %d' % count, COPY, 'primary'))
        if can_reply:
            tools.append(run_page.tool_html(page, '↩ Add to reply', REPLY))
        tools.append(run_page.tool_html(page, '✕', CLEAR, 'nav'))
    else:
        tools.append('<span class="av-bd-hint">Tick cards to copy or reply</span>')
    tools.append(run_page.tool_html(page, '🔍 %s' % (query or 'Search'), SEARCH))
    if query:
        tools.append(run_page.tool_html(page, '✕ Clear search', CLEAR_SEARCH))
    tools.append(run_page.tool_html(page, '＋ Add', ADD))
    tools.append(run_page.tool_html(page, '↻', REFRESH, 'nav'))
    return '<div class="av-toolbar">%s</div>' % ''.join(tools)


def card_html(page, card, is_chosen, removing):
    mark, colour = kind_look(card['kind'])
    body = ('<div class="av-bd-body"%s><div class="av-bd-head"><span class="av-bd-mark">%s</span>'
            '<span class="av-bd-kind">%s</span><span class="av-bd-tick">%s</span></div>'
            '<div class="av-bd-text">%s</div></div>'
            % (page.go(toggle_item(card['key'])), escape(mark),
               escape(board_data.kind_words(card)), '☑' if is_chosen else '☐',
               escape(card['text'])))
    if card['source'] == 'memory':
        armed = removing == card['key']
        foot = ('<span>%s</span><span class="av-bd-del%s"%s>%s</span>'
                % (escape(board_data.day_words(card['ts'])), ' armed' if armed else '',
                   page.go(remove_tap(card['key'])), 'tap again to delete' if armed else '🗑'))
    else:
        foot = '<span>from PROJECTS</span>'
    return ('<div class="av-bd-card%s" style="--c:%s">%s<div class="av-bd-foot">%s</div></div>'
            % (' on' if is_chosen else '', colour, body, foot))


def by_project(cards):
    """[(project, cards)] keeping the board's order."""
    groups = []
    for card in cards:
        if groups and groups[-1][0] == card['project']:
            groups[-1][1].append(card)
        else:
            groups.append((card['project'], [card]))
    return groups


def add_projects(page, cards, chosen, removing, open_projects, query):
    """One heading per project; its cards only while it is open (or a
    search is showing)."""
    for project, rows in by_project(cards):
        is_open = bool(query) or project in open_projects
        page.parts.append(project_label(page, project, rows, is_open))
        if is_open:
            page.parts.append('<div class="av-bd-grid">%s</div>' % ''.join(
                card_html(page, card, card['key'] in chosen, removing) for card in rows))


# ---- The page ----------------------------------------------------------------

def build_board(cards, chosen=(), query='', parked_open=False, removing=None, can_reply=True,
                open_projects=()):
    """The Board as one cards.Page. chosen: ticked keys; query: search words;
    removing: the key whose 🗑 was tapped once; can_reply: a run is shown;
    open_projects: the projects unfolded."""
    chosen = list(chosen)
    open_projects = set(open_projects)
    shown = board_data.filter_cards(cards, query)
    page = card_kit.Page()
    page.parts.append('<div class="av-page">')
    run_page.add_theme_bands(page)
    page.parts.append(summary_html(shown, query, len(cards)))
    page.parts.append(toolbar_html(page, chosen, query, can_reply))
    if not shown:
        words = ('Nothing matches “%s”.' % query) if query else \
            'The board is empty. ＋ Add puts the first card on it.'
        page.parts.append('<div class="av-bd-empty">%s</div>' % escape(words))
    add_projects(page, [card for card in shown if card['group'] == 'live'],
                 chosen, removing, open_projects, query)
    parked = [card for card in shown if card['group'] == 'parked']
    if parked:
        is_open = parked_open or bool(query)
        projects = len(by_project(parked))
        page.parts.append(group_label(
            page, 'PARKED', '%s · %s' % (run_page.plural(projects, 'project'),
                                         run_page.plural(len(parked), 'card')),
            PARKED_FOLD, is_open))
        if is_open:
            add_projects(page, parked, chosen, removing, open_projects, query)
    page.parts.append('</div>')
    return page


CSS = """
.av-bd-stats { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
.av-bd-stat { flex: 1 1 56px; padding: 10px 12px; border-radius: 12px; background: var(--wash-strong);
    box-shadow: inset 0 -3px 0 var(--k); }
.av-bd-stat b { display: block; font: 700 22px/1.1 -apple-system, sans-serif; color: var(--text); }
.av-bd-stat span { font: 500 13px/1.4 -apple-system, sans-serif; color: var(--muted); }
.av-bd-hint { align-self: center; color: var(--muted); font: 13px -apple-system, sans-serif;
    flex: 1 1 auto; }
.av-bd-row { display: flex; align-items: center; gap: 10px; margin: 8px 0; padding: 10px 10px 10px 14px;
    border-radius: 12px; background: var(--wash); box-shadow: inset 4px 0 0 var(--c); }
.av-bd-row.open { background: var(--wash-strong); margin-bottom: 10px; }
.av-bd-fold { flex: 1 1 auto; min-width: 0; cursor: pointer; -webkit-user-select: none; }
.av-bd-name { display: flex; align-items: center; gap: 6px; font: 600 17px/1.3 -apple-system, sans-serif;
    color: var(--text); overflow-wrap: anywhere; }
.av-bd-name .av-fold { color: var(--c); }
.av-bd-chips { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 6px; }
.av-bd-chip { padding: 2px 8px; border-radius: 9px; font: 600 12px/1.4 -apple-system, sans-serif;
    color: var(--k); background: var(--wash-strong); box-shadow: inset 0 0 0 1px var(--k); }
.av-bd-plus { flex: 0 0 auto; padding: 3px 12px; border-radius: 8px; border: 1px solid var(--line);
    background: var(--wash); color: var(--text); font: 600 15px -apple-system, sans-serif;
    letter-spacing: 0; cursor: pointer; -webkit-user-select: none; }
.av-bd-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
    gap: 10px; margin: 4px 0 16px; }
.av-bd-card { position: relative; isolation: isolate; border-radius: 14px; background: var(--wash);
    overflow: hidden; display: flex; flex-direction: column; }
.av-bd-card::before { content: ""; position: absolute; inset: 0; z-index: -1;
    background: linear-gradient(135deg, var(--c), transparent 75%); opacity: .16; }
.av-bd-card::after { content: ""; position: absolute; inset: 0; border-radius: 14px;
    border: 1px solid var(--c); opacity: .35; pointer-events: none; }
.av-bd-card.on::after { border-width: 2px; opacity: 1; }
.av-bd-body { flex: 1 1 auto; padding: 10px 12px 6px; cursor: pointer; -webkit-user-select: none; }
.av-bd-head { display: flex; align-items: center; gap: 8px; }
.av-bd-mark { width: 22px; height: 22px; border-radius: 11px; display: flex; align-items: center;
    justify-content: center; background: var(--c); color: #16131f;
    font: 700 13px -apple-system, sans-serif; flex: 0 0 auto; }
.av-bd-kind { flex: 1 1 auto; font: 600 12px Menlo, monospace; color: var(--c);
    text-transform: uppercase; letter-spacing: .06em; }
.av-bd-tick { font: 18px -apple-system, sans-serif; color: var(--muted); }
.av-bd-card.on .av-bd-tick { color: var(--c); }
.av-bd-text { margin-top: 8px; font: 13px/1.5 Menlo, monospace; color: var(--text);
    white-space: pre-wrap; overflow-wrap: anywhere; display: -webkit-box;
    -webkit-line-clamp: 7; -webkit-box-orient: vertical; overflow: hidden; }
.av-bd-card.on .av-bd-text { -webkit-line-clamp: unset; display: block; }
.av-bd-foot { display: flex; align-items: center; gap: 8px; padding: 2px 12px 10px;
    font: 12px Menlo, monospace; color: var(--muted); }
.av-bd-del { margin-left: auto; padding: 3px 8px; border-radius: 7px; background: var(--wash-strong);
    cursor: pointer; -webkit-user-select: none; }
.av-bd-del.armed { background: rgba(224,108,117,.25); color: #f3a6ad; }
.av-bd-empty { color: var(--muted); font: 15px/1.5 -apple-system, sans-serif; padding: 12px 4px; }
"""
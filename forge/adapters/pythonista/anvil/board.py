"""The Board: everything open across projects, as cards to pick from.

Role: gather, store · Part of: anvil/board

    from anvil import board
    cards = board.load_board(workspace)            # every card, live projects first
    shown = board.filter_cards(cards, 'mathskit bug')
    text = board.picked_text(chosen_cards)         # for the chat
    board.add_item('mathskit', 'bug', 'Roots show twice', workspace)
    board.remove_item(memory_id, workspace)

Two sources, one list:
- Board items are MEMORY entries (kind code) tagged 'forge-board', a
  project id and a kind. The assistant adds them with

      MEMORY add code --tags mathskit forge-board bug

  and finds them with MEMORY search; Anvil adds and deletes them through
  the journal's own add_entry and delete_entry, as project notes do.
- Each registered project's next step and known issues come from PROJECTS'
  catalogue. They are read only here: a checkpoint changes them.

A card is a dict:

    key        stable id for ticking: 'memory:<id>', 'next:<project>',
               'issue:<project>:<hash of its text>'
    project    a project id, or GENERAL when the item names none
    kind       one of KINDS for board items; 'next' or 'issue' from PROJECTS
    text       the words, in full
    source     'memory', 'next' or 'issue'
    group      'live' or 'parked' (from the project's status)
    memory_id  the journal id of a board item, else None
    ts         when a board item was added; '' for PROJECTS rows

Without a journal (a fresh Forge has none), board items live in
board.json in Forge's home instead; everything else is the same.

No ui. add_item and remove_item are the only writes.
"""
import hashlib
import json
import os
import sys
from datetime import datetime

from . import items as run_items
from . import projects as project_data
from .items import briefs_line


# ---- Settings (editable) -----------------------------------------------------

BOARD_TAG = 'forge-board'                 # the MEMORY tag that puts an entry on the board
                                          # ('board' alone matched older game-board notes, 2026-12-09)
KINDS = ('bug', 'feature', 'next', 'check')   # the kinds a board item can carry
DEFAULT_KIND = 'next'                     # a board item tagged with no kind
GENERAL = 'general'                       # the project of an item tagged with none
ITEM_KIND = 'code'                        # the MEMORY kind board items are saved as
SOURCE_WORDS = {'next': 'next step', 'issue': 'known issue'}   # how PROJECTS rows are named
DEFAULT_WORKSPACE = project_data.DEFAULT_WORKSPACE


# ---- Rules (do not tune) -----------------------------------------------------
# Status words match PROJECTS' PARKED_STATUSES and HIDDEN_STATUSES, so the
# board groups projects the way PROJECTS list does.

PARKED_WORDS = ('parked',)
HIDDEN_WORDS = ('archived', 'retired', 'merged')
GROUP_ORDER = ('live', 'parked')
SOURCE_ORDER = ('next', 'memory', 'issue')     # within a project: next step first


# ---- Projects ----------------------------------------------------------------

def status_word(project):
    """The first word of a project's status, lower case, without punctuation."""
    words = str(project.get('status') or '').split()
    return words[0].strip('.,;:').lower() if words else ''


def project_group(project):
    """'live', 'parked', or None for a project PROJECTS hides (archived)."""
    word = status_word(project)
    if word in HIDDEN_WORDS:
        return None
    return 'parked' if word in PARKED_WORDS else 'live'


def short_hash(text):
    return hashlib.sha1(text.encode('utf-8')).hexdigest()[:10]


def new_card(key, project, kind, text, source, group, memory_id=None, ts=''):
    return {'key': key, 'project': project, 'kind': kind, 'text': text,
            'source': source, 'group': group, 'memory_id': memory_id, 'ts': ts}


def project_cards(project, group):
    """A project's next step and known issues as cards."""
    project_id = project['id']
    found = []
    next_step = str(project.get('next') or '').strip()
    if next_step:
        found.append(new_card('next:%s' % project_id, project_id, 'next',
                              next_step, 'next', group))
    for issue in project.get('issues') or []:
        text = str(issue).strip()
        if text:
            found.append(new_card('issue:%s:%s' % (project_id, short_hash(text)),
                                  project_id, 'issue', text, 'issue', group))
    return found


# ---- Board items (MEMORY entries) --------------------------------------------

class FileStore:
    """Board items in one JSON file, with the journal calls the board makes."""

    def __init__(self, path):
        self.path = path

    def entries(self):
        try:
            with open(self.path, encoding='utf-8') as handle:
                found = json.load(handle)
        except (OSError, ValueError):
            return []
        return [entry for entry in found if isinstance(entry, dict)] if isinstance(found, list) else []

    def _save(self, entries):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        temporary = self.path + '.tmp'
        with open(temporary, 'w', encoding='utf-8') as handle:
            json.dump(entries, handle, indent=1, ensure_ascii=False)
        os.replace(temporary, self.path)

    def get_day(self, day):
        wanted = day.strftime('%Y-%m-%d')
        return [entry for entry in self.entries() if entry.get('date') == wanted]

    def add_entry(self, text, kind=ITEM_KIND, tags=()):
        now = datetime.now()
        entries = self.entries()
        entry = {'id': '%s_%s' % (now.strftime('%Y%m%d_%H%M%S'), short_hash(repr((now, text)))[:4]),
                 'date': now.strftime('%Y-%m-%d'), 'ts': now.strftime('%Y-%m-%dT%H:%M:%S'),
                 'kind': kind, 'tags': list(tags), 'preview': text[:80], 'body': text}
        self._save(entries + [entry])
        return entry

    def delete_entry(self, entry_id):
        entries = self.entries()
        kept = [entry for entry in entries if entry.get('id') != entry_id]
        if len(kept) == len(entries):
            return False
        self._save(kept)
        return True


def has_journal(workspace):
    library = os.path.join(workspace, project_data.JOURNAL_LIBRARY, 'journal')
    return os.path.isdir(library)


def file_store():
    """board.json in Forge's home, beside artifacts/runs."""
    home = os.path.dirname(os.path.dirname(run_items.RUNS_FOLDER))
    return FileStore(os.path.join(home, 'board.json'))


def journal_store(workspace):
    """The journal's store module, as MEMORY and project notes use it, or a
    FileStore where there is no journal."""
    if not has_journal(workspace):
        return file_store()
    library = os.path.join(workspace, project_data.JOURNAL_LIBRARY)
    if library not in sys.path:
        sys.path.insert(0, library)
    from journal import store
    return store


def board_entries(workspace):
    """Index entries tagged BOARD_TAG."""
    entries = (project_data.memory_index(workspace) if has_journal(workspace)
               else file_store().entries())
    return [entry for entry in entries
            if isinstance(entry, dict)
            and BOARD_TAG in [str(tag).lower() for tag in entry.get('tags') or []]]


def full_bodies(entries, workspace):
    """{id: body} read from the journal's day files. {} when the journal
    cannot be read: the cards then show the index's 80-character preview."""
    if not entries:
        return {}
    try:
        store = journal_store(workspace)
    except Exception:
        return {}
    bodies = {}
    days = set(str(entry.get('date') or entry.get('ts') or '')[:10] for entry in entries)
    for day in sorted(days):
        try:
            stored = store.get_day(datetime.strptime(day, '%Y-%m-%d'))
        except Exception:
            continue
        for entry in stored or []:
            if isinstance(entry, dict):
                bodies[str(entry.get('id'))] = entry.get('body')
    return bodies


def memory_card(entry, bodies, groups):
    """One board item as a card: its tags name the project and the kind."""
    tags = [str(tag).lower() for tag in entry.get('tags') or []]
    project = next((tag for tag in tags if tag in groups), GENERAL)
    kind = next((tag for tag in tags if tag in KINDS), DEFAULT_KIND)
    memory_id = str(entry.get('id') or '')
    text = bodies.get(memory_id) or entry.get('preview') or ''
    return new_card('memory:%s' % memory_id, project, kind, str(text).strip(), 'memory',
                    groups.get(project, 'live'), memory_id, str(entry.get('ts') or ''))


# ---- The board ---------------------------------------------------------------

def load_board(workspace=DEFAULT_WORKSPACE, read_bodies=True):
    """Every card: general items, then each live project (catalogue order,
    active first), then parked ones. read_bodies=False keeps the index
    previews (tests)."""
    projects = project_data.load_projects(workspace)
    groups = {}
    for project in projects:
        groups[str(project['id']).lower()] = project_group(project) or 'parked'
    entries = board_entries(workspace)
    bodies = full_bodies(entries, workspace) if read_bodies else {}
    cards = [memory_card(entry, bodies, groups) for entry in entries]
    for project in projects:
        group = project_group(project)
        if group is not None:
            cards.extend(project_cards(project, group))
    return sort_cards(cards, [str(project['id']).lower() for project in projects])


def sort_cards(cards, project_order):
    rank = dict((project_id, index) for index, project_id in enumerate(project_order))

    def place(card):
        project = card['project'].lower()
        project_rank = -1 if project == GENERAL else rank.get(project, len(rank))
        return (GROUP_ORDER.index(card['group']), project_rank,
                SOURCE_ORDER.index(card['source']))

    newest_first = sorted(cards, key=lambda card: card['ts'], reverse=True)
    return sorted(newest_first, key=place)


def kind_words(card):
    """How a card's kind is said: 'bug', or 'next step' for a PROJECTS row."""
    return SOURCE_WORDS.get(card['source']) or card['kind']


def search_text(card):
    return ' '.join([card['project'], card['kind'], kind_words(card), card['text']]).lower()


def filter_cards(cards, query):
    """The cards holding every word of query; all of them for a blank query."""
    words = str(query or '').lower().split()
    if not words:
        return list(cards)
    return [card for card in cards if all(word in search_text(card) for word in words)]


def day_words(ts):
    """'2026-12-09T08:00:00' -> '9 Dec', or ''."""
    try:
        return datetime.strptime(str(ts)[:10], '%Y-%m-%d').strftime('%-d %b')
    except ValueError:
        return ''


# ---- Typed in Anvil ----------------------------------------------------------

def parse_new_item(text, project_ids, project=GENERAL):
    """(project, kind, words) from what was typed in ＋ Add. A project id
    and a kind, in either order, may lead before a colon:

        'mathskit bug: roots show twice'  -> ('mathskit', 'bug', 'roots show twice')
        'plain words'                     -> (GENERAL, DEFAULT_KIND, 'plain words')

    A colon after other words is part of the text. project is the one to
    use when the words name none (＋ on a project's heading)."""
    text = str(text or '').strip()
    known = set(str(project_id).lower() for project_id in project_ids)
    kind = DEFAULT_KIND
    head, colon, rest = text.partition(':')
    words = head.lower().split()
    if colon and 0 < len(words) <= 2 and all(word in known or word in KINDS for word in words):
        for word in words:
            if word in KINDS:
                kind = word
            else:
                project = word
        text = rest.strip()
    return project, kind, text


def add_item(project, kind, text, workspace=DEFAULT_WORKSPACE):
    """Save a board item as a MEMORY entry. Returns the journal entry.
    Raises ValueError for blank text or an unknown kind."""
    text = str(text or '').strip()
    if not text:
        raise ValueError('A board item needs some words.')
    if kind not in KINDS:
        raise ValueError('%s is not a board kind: use %s.' % (kind, ', '.join(KINDS)))
    store = journal_store(workspace)
    entry = store.add_entry(text, kind=ITEM_KIND, tags=[project, BOARD_TAG, kind])
    project_data._index_cache.clear()
    return entry


def remove_item(memory_id, workspace=DEFAULT_WORKSPACE):
    """Delete a board item's MEMORY entry. True when it was there."""
    store = journal_store(workspace)
    removed = store.delete_entry(memory_id)
    project_data._index_cache.clear()
    return bool(removed)


# ---- Sending to the chat -----------------------------------------------------

def picked_lines(cards):
    """One line per card: '- [mathskit · bug] words (MEMORY <id>)'."""
    lines = []
    for card in cards:
        text = '\n  '.join(str(card['text']).splitlines())
        line = '- [%s · %s] %s' % (card['project'], kind_words(card), text)
        if card.get('memory_id'):
            line += ' (MEMORY %s)' % card['memory_id']
        lines.append(line)
    return lines


def picked_projects(cards):
    """The registered projects the cards belong to, in first-seen order."""
    found = []
    for card in cards:
        if card['project'] != GENERAL and card['project'] not in found:
            found.append(card['project'])
    return found


def picked_text(cards):
    """The cards as a block for the chat, with a PROJECTS brief line."""
    if not cards:
        return ''
    lines = ['=== BOARD ===', 'Picked from my Forge board:'] + picked_lines(cards)
    projects = picked_projects(cards)
    if projects:
        lines.append(briefs_line(projects))
    return '\n'.join(lines) + '\n'
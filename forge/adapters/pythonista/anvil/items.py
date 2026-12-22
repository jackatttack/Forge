"""What a bundle asks for: EDITOR items, the answers given, and the reply.

Role: contracts, clean · Part of: anvil/items · Pure

Pure (no ui): tests/smoke_items.py checks it.

    items = collect(run)                    # from the EDITOR op's result data
    answers = load_answers(stamp)           # {'1': {'value': 'no'}, ...}
    save_answers(stamp, answers)            # anvil.json in the run's folder
    text = reply_text(stamp, items, answers)

An item is a dict: kind ('open', 'ask', 'check', 'note'), number (1-based,
in bundle order), skipped, and text / options / path / target_line by kind.
Answers are keyed by the item's number as a string, because they are
stored as JSON. An ASK's value is the chosen or typed answer; a CHECK's is
True once ticked.
"""
import json
import os


# --- Settings ---------------------------------------------------------------

RUNS_FOLDER = os.path.expanduser('~/.forge/artifacts/runs')
ANSWERS_FILE = 'anvil.json'
ANSWERABLE = ('ask', 'pick', 'scale', 'check')   # kinds that go into the reply as answers
CHECK_COULDNT = 'couldnt_test'       # a CHECK's third state, beside done (True) and not done
NEEDS_CLEAN_RUN = ('open', 'check', 'ask', 'pick', 'scale', 'preview')  # held on an unclean run
                                            # a device question about work that did not land is moot


# --- Items ------------------------------------------------------------------

def run_is_clean(run):
    """True when the run and every operation in it applied."""
    def applied(status):
        return str(status or '').upper().startswith('APPLIED')

    if not applied((run or {}).get('status')):
        return False
    return all(applied(result.get('status'))
               for result in (run or {}).get('results') or []
               if isinstance(result, dict))


def collect(run):
    """Every item the run's EDITOR ops handed over, numbered in bundle order."""
    clean = run_is_clean(run)
    found = []
    for result in (run or {}).get('results') or []:
        data = result.get('data') if isinstance(result, dict) else None
        handed = data.get('anvil') if isinstance(data, dict) else None
        for item in (handed or {}).get('items') or []:
            item = dict(item)
            item['number'] = len(found) + 1
            item['skipped'] = bool(item.get('missing')) or (
                item.get('kind') in NEEDS_CLEAN_RUN and not clean)
            found.append(item)
    return found


def answerable(items):
    """The items still open to answer: ASK and CHECK that were not skipped."""
    return [item for item in items
            if item.get('kind') in ANSWERABLE and not item.get('skipped')]


# --- ASK answers: a choice, typed words, or both ----------------------------
# A stored ASK value is an option, typed words (older runs), or
# {'choice': option or None, 'typed': words} when both are given.

def ask_parts(item, value):
    """(choice, typed) for an ASK's stored value; None and '' when unset."""
    options = list(item.get('options') or [])
    if isinstance(value, dict):
        return value.get('choice') or None, str(value.get('typed') or '')
    if not value:
        return None, ''
    if value in options:
        return value, ''
    return None, str(value)


def ask_value(choice, typed):
    """The value to store for a choice and typed words: the plain option
    when nothing is typed, else both."""
    typed = str(typed or '').strip()
    if not typed:
        return choice
    return {'choice': choice, 'typed': typed}


def ask_words(item, value):
    """'no', 'typed: words' or 'no · typed: words' for the reply."""
    choice, typed = ask_parts(item, value)
    return ' · '.join(part for part in (choice, typed and 'typed: ' + typed) if part)


def is_answered(item, answers):
    """A CHECK is answered when done or couldn't-test, a SCALE by any number
    (0 included), a PICK by one choice or more, an ASK by any answer."""
    value = ((answers or {}).get(str(item['number'])) or {}).get('value')
    kind = item.get('kind')
    if kind == 'check':
        return value is True or value == CHECK_COULDNT
    if kind == 'scale':
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if kind == 'ask':
        choice, typed = ask_parts(item, value)
        return bool(choice or typed)
    return bool(value)


def answered_count(items, answers):
    return sum(1 for item in answerable(items) if is_answered(item, answers))


# --- Answers on disk --------------------------------------------------------

def answers_path(stamp, runs_folder=RUNS_FOLDER):
    return os.path.join(runs_folder, str(stamp), ANSWERS_FILE)


def load_answers(stamp, runs_folder=RUNS_FOLDER):
    """The saved answers for a run, or {} when there are none."""
    try:
        with open(answers_path(stamp, runs_folder), 'r', encoding='utf-8') as handle:
            stored = json.load(handle)
        return dict(stored.get('answers') or {})
    except (OSError, ValueError, AttributeError):
        return {}


def save_answers(stamp, answers, runs_folder=RUNS_FOLDER):
    """Save answers beside the run. False when the run's folder is gone
    (Forge keeps a limited number of runs)."""
    path = answers_path(stamp, runs_folder)
    if not stamp or not os.path.isdir(os.path.dirname(path)):
        return False
    temporary = path + '.tmp'
    with open(temporary, 'w', encoding='utf-8') as handle:
        json.dump({'answers': answers}, handle, indent=2)
    os.replace(temporary, path)
    return True


# --- The way back to the chat -----------------------------------------------

NOTES_KEY = 'notes'          # the reader's notes on a run, saved beside its answers


def notes_of(answers):
    """The notes written on a run, or ''."""
    return str(((answers or {}).get(NOTES_KEY) or {}).get('value') or '')


def with_notes(answers, text):
    """answers with the notes set to text; blank text removes them."""
    answers = dict(answers or {})
    text = str(text or '').rstrip()
    if text.strip():
        answers[NOTES_KEY] = {'value': text}
    else:
        answers.pop(NOTES_KEY, None)
    return answers


# --- Cards added from the Board --------------------------------------------

BOARD_KEY = 'board'          # Board cards added to a run's reply, beside its answers


def briefs_line(project_ids):
    """'Briefs: PROJECTS brief a · PROJECTS brief b' (the Board and the reply)."""
    return 'Briefs: ' + ' · '.join('PROJECTS brief %s' % project for project in project_ids)


def board_of(answers):
    """The Board lines added to this run's reply, or []."""
    return list(((answers or {}).get(BOARD_KEY) or {}).get('value') or [])


def board_projects(answers):
    return list(((answers or {}).get(BOARD_KEY) or {}).get('projects') or [])


def with_board(answers, lines, projects):
    """answers with lines (board.picked_lines) added under BOARD, each kept
    once, in order; projects are the ones to brief."""
    answers = dict(answers or {})
    kept, briefs = board_of(answers), board_projects(answers)
    kept += [line for line in lines if line not in kept]
    briefs += [project for project in projects if project not in briefs]
    if kept:
        answers[BOARD_KEY] = {'value': kept, 'projects': briefs}
    return answers


def clear_board(answers):
    answers = dict(answers or {})
    answers.pop(BOARD_KEY, None)
    return answers


def has_reply(items, answers):
    """True when there is anything to send back: questions, notes or cards."""
    return bool((answerable(items) if items else [])
                or notes_of(answers) or board_of(answers))


def reply_text(stamp, items, answers):
    """The REPLY block appended to the packet by Copy packet with reply:
    each item's answer, then cards added from the Board, then the notes."""
    lines = ['=== REPLY ===', 'Run: %s' % stamp]
    for item in items:
        kind, number = item.get('kind'), item['number']
        value = ((answers or {}).get(str(number)) or {}).get('value')
        if kind in ('ask', 'pick', 'scale'):
            if item.get('skipped'):
                outcome = ('held (attachment unavailable)'
                           if item.get('attachment') and item.get('missing')
                           else 'held (the run was not clean)')
            elif not is_answered(item, answers):
                outcome = 'not answered'
            elif kind == 'pick':
                outcome = ', '.join(str(choice) for choice in value)
            elif kind == 'scale':
                outcome = '%g/10' % value
            else:
                outcome = ask_words(item, value)
            lines.append('%d. %s %s -> %s' % (number, kind.upper(), item['text'], outcome))
        elif kind == 'check':
            if item.get('skipped'):
                outcome = 'skipped (the run was not clean)'
            elif value is True:
                outcome = 'done'
            elif value == CHECK_COULDNT:
                outcome = "couldn't test"
            else:
                outcome = 'not done'
            lines.append('%d. CHECK %s -> %s' % (number, item['text'], outcome))
        elif kind == 'open' and item.get('skipped'):
            reason = 'file not found' if item.get('missing') else 'the run was not clean'
            lines.append('%d. OPEN %s -> not opened (%s)' % (number, item['path'], reason))
    picked = board_of(answers)
    if picked:
        lines += ['BOARD'] + picked
        projects = board_projects(answers)
        if projects:
            lines.append(briefs_line(projects))
    notes = notes_of(answers)
    if notes:
        lines += ['NOTES', notes]
    return '\n'.join(lines)
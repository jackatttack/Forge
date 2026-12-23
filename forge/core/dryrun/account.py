"""
The review: the one record of what a bundle would do.

Role: clean, contracts · Part of: forge/core/dryrun

    result = perform(run, environment)

fills in run['dryrun'] and returns the single row the run shows. The review is
result['data']['dryrun'], plain data that a packet, a page, an operation or
another model can all be given. Nothing else decides what would happen.

    format        2
    bundle        the operations exactly as written, the text that is confirmed
    headline      one line
    can_confirm   False when anything in problems, or when it was not stored
    problems      why it cannot be confirmed
    warnings      what to read before confirming
    counts        new, changed, moved, deleted, unchanged: files
                  added, removed: lines. grows: bytes, may be negative
                  scripts, external, unshown, outside, protected: how many
    files         one row for each file that ends up different, or was rewritten:
                    path, change (new, changed, moved, deleted, unchanged),
                    source (what it was copied or moved from, or ''),
                    moved_to (for the old place of a moved file, or ''),
                    added, removed (lines), bytes (before, after), notes (what
                    the lines do not show), steps (operation numbers), why,
                    protected (why it matters, or ''), protected_kind,
                    group and tone (who it belongs to; set by an assignment),
                    live (its version now, None when missing)
    changes       the same files with their text, before and after
    steps         one row for each operation, in order:
                    number, op, target, effect, words, attention, why,
                    shown (False when its file changes cannot be shown),
                    files ([{path, change}] this operation alone touched),
                    sources (paths copied or moved from), script (or None)
    scripts       one row for each RUN, in order, never merged:
                    number, path, text and why (one or the other), sha,
                    written (by this bundle, before this step), changes_later,
                    loads (project files its imports name), loads_changed (the
                    ones this bundle changes), loads_all, unread
    actions       the steps that are not WRITE, REPLACE, INSERT or DELETE
    stuck         files that REVERT could not put back after this bundle
    watched       {path: state} that must still hold when it is confirmed
    expected      {'number': {path: state}} that must hold as each step starts
    goal, label, assignment    what an operation said of the whole delivery
        assignment: {id, goal, own, reference, run, respected}

files, changes, scripts and actions keep the fields older pages read.
"""

import difflib
import posixpath
import re

from . import policy, report
from .marker import DRYRUN, fingerprint
from .paths import clean_path, full_name, target_path
from .trial import EDITS, TRANSFERS, TRIED, try_operations


FORMAT = 2
WOULD_FAIL = 'FAILED_DRYRUN'

# What confirming needs again. It is kept on the run itself.
KEPT = ('format', 'fingerprint', 'can_confirm', 'watched', 'expected', 'label',
        'assignment')


# ----- The result of a dry run ------------------------------------------

def perform(run, environment, stored=True):
    """Look at run['parsed_ops'] and return the single result to show.

    The run then holds one row, DRYRUN, in place of the operations it did not
    execute. run['dryrun'] is what FORGE confirm checks later.
    """
    from forge.core.models import make_result

    ctx = {'environment': environment, 'project_root': run['project_root'],
           'run': run}
    ops = run['parsed_ops']
    review = make_review(ctx, ops)
    review['bundle'] = run['dryrun_text']
    review['fingerprint'] = fingerprint(run['dryrun_text'])
    review['can_confirm'] = bool(stored and not review['problems'])

    run['dryrun'] = {key: review[key] for key in KEPT}
    run['dryrun']['by_host'] = bool(run.get('review_asked'))
    if review['label']:
        run['label'] = review['label']
    run['parsed_ops'] = [{'op': DRYRUN, 'target': '', 'directives': {},
                          'body': '', 'blocks': {}}]

    result = make_result(DRYRUN)
    result['args'] = report.count(len(ops), 'operation')
    result['status'] = WOULD_FAIL if review['problems'] else DRYRUN
    result['message'] = (review['problems'][0] if review['problems']
                         else review['headline'])
    result['preview'] = '\n'.join(report.lines(review))
    result['data'] = {'dryrun': review}
    return result


def make_review(ctx, ops):
    trial = try_operations(ctx, ops)
    review = {
        'format': FORMAT, 'problems': list(trial.problems), 'warnings': [],
        'goal': '', 'label': '', 'assignment': None,
        'watched': trial.watched, 'stuck': trial.stuck,
        'expected': {str(number): states for number, states in trial.before.items()},
        'changes': [plain_change(item) for item in trial.changes],
    }
    review['steps'] = [step_row(ctx, number, op, trial)
                       for number, op in enumerate(ops, 1)]
    review['files'] = file_rows(ctx, ops, review)
    review['scripts'] = script_rows(ops, trial, review)
    for step in review['steps']:
        step['script'] = next((row['path'] for row in review['scripts']
                               if row['number'] == step['number']), None)
        if step['op'] == 'RUN':
            step['words'] = script_words(step, review)
    review['problems'] += missing_scripts(review) + open_elsewhere(ctx, review)
    let_operations_speak(ctx, ops, review)
    review['actions'] = [step for step in review['steps'] if step['op'] not in EDITS]
    review['counts'] = counts(review)
    review['warnings'] = report.general_warnings(review) + review['warnings']
    review['headline'] = report.headline(review)
    return review


# ----- Files ------------------------------------------------------------

def plain_change(item):
    """What a diff needs, with nothing pointing into the scratch folder."""
    from forge.core.content_records import state_content

    kept = {key: item.get(key) for key in (
        'rel', 'root', 'before', 'after', 'existed_before', 'existed_after',
        'before_sha', 'after_sha')}
    kept['kind'] = 'file'
    contents = [state_content(item, side) for side in ('before', 'after')]
    kept['shown_as_text'] = all(
        content.get('encoding', 'utf-8') == 'utf-8' for content in contents)
    kept['bytes'] = [content.get('size', 0) for content in contents]
    return kept


def exact_lines(text):
    """Lines with their endings, so a missing last one counts as a change."""
    return re.findall(r'[^\n]*\n|[^\n]+', text or '')


def line_counts(before, after):
    added = removed = 0
    for tag, a1, a2, b1, b2 in difflib.SequenceMatcher(
            None, exact_lines(before), exact_lines(after),
            autojunk=False).get_opcodes():
        if tag != 'equal':
            added, removed = added + b2 - b1, removed + a2 - a1
    return added, removed


def byte_notes(change):
    """What a person comparing lines would not see."""
    if not change['shown_as_text'] or not change['existed_after']:
        return []
    before, after = change['before'] or '', change['after'] or ''
    notes = []
    if change['existed_before']:
        if after.endswith('\n') != before.endswith('\n') and before and after:
            notes.append('adds the final newline' if after.endswith('\n')
                         else 'removes the final newline')
        if ('\r\n' in before) != ('\r\n' in after) and before and after:
            notes.append('line endings become %s' % (
                'Windows style' if '\r\n' in after else 'plain newlines'))
        if before != after and before.split() == after.split():
            notes.append('only spaces or line breaks differ')
    elif after and not after.endswith('\n'):
        notes.append('has no final newline')
    if after.startswith('\ufeff') and not before.startswith('\ufeff'):
        notes.append('starts with an invisible byte order mark')
    return notes


def change_word(change):
    if not change['existed_before']:
        return 'new' if change['existed_after'] else 'unchanged'
    if not change['existed_after']:
        return 'deleted'
    return 'unchanged' if change['before_sha'] == change['after_sha'] else 'changed'


def file_rows(ctx, ops, review):
    came_from = origins(ops, review['steps'])
    rows = []
    for change in review['changes']:
        path = full_name(change)
        steps = [step for step in review['steps']
                 if any(row['path'] == path for row in step['files'])]
        added, removed = line_counts(change['before'], change['after'])
        kind, protected = policy.protection(ctx, path)
        rows.append({
            'path': path, 'change': change_word(change), 'source': '',
            'moved_to': '', 'added': added, 'removed': removed,
            'bytes': change['bytes'], 'notes': byte_notes(change),
            'steps': [step['number'] for step in steps],
            'why': ' '.join(dict.fromkeys(step['why'] for step in steps if step['why'])),
            'protected': protected, 'protected_kind': kind,
            'group': 'Files', 'tone': 'good',
            'live': change['before_sha'] if change['existed_before'] else None,
        })
    by_path = {row['path']: row for row in rows}
    for path, (source, moved) in came_from.items():
        row, old = by_path.get(path), by_path.get(source)
        if row is None or row['change'] == 'deleted':
            continue
        row['source'] = source
        if moved and old and old['change'] == 'deleted':
            old['moved_to'] = path
            if row['change'] == 'new':
                row['change'] = 'moved'
                # Its lines went with it: count only what differs on arrival.
                texts = {full_name(change): change for change in review['changes']}
                row['added'], row['removed'] = line_counts(
                    texts[source]['before'], texts[path]['after'])
                old['added'] = old['removed'] = 0
    return rows


def origins(ops, steps):
    """{path: (what it was copied from, True when that was a MOVE)}, for files a
    transfer wrote last."""
    found = {}
    for step, op in zip(steps, ops):
        for row in step['files']:
            found.pop(row['path'], None)
        if op['op'] not in TRANSFERS:
            continue
        source, target = target_path(op), clean_path(op['directives'].get('TO'))
        for row in step['files']:
            path = row['path']
            if row['change'] == 'deleted' or not (path + '/').startswith(target + '/'):
                continue
            found[path] = (source + path[len(target):], op['op'] == 'MOVE')
    return found


# ----- Operations -------------------------------------------------------

def step_row(ctx, number, op, trial):
    """One operation: what it says, and what it did to the copies."""
    from forge.core.operation_policy import resolve_policy
    from forge.core.registry import get_op

    directives = op['directives']
    effect = resolve_policy(get_op(op['op']), op)['effect']
    if op['op'] == 'URL':
        effect = 'external'        # a request can carry something out
    words, attention = policy.EFFECT_WORDS[effect]
    result = trial.results.get(number) or {}
    row = {
        'number': number, 'op': op['op'], 'effect': effect,
        'target': (op['target'] or directives.get('ARGS', '')).strip(),
        'why': directives.get('WHY', ''), 'words': words, 'attention': attention,
        'shown': op['op'] in TRIED or effect in policy.QUIET_EFFECTS,
        'files': [], 'sources': [], 'script': None,
    }
    if op['op'] in TRIED:
        row['files'] = [{'path': full_name(item), 'change': change_word(item)}
                        for item in map(plain_step, result.get('touched') or [])]
        row.update(words=str(result.get('message') or 'Not reached'), attention=False)
    if op['op'] in TRANSFERS:
        row['target'] += ' → ' + str(directives.get('TO') or '').strip()
        written = [each for each in row['files'] if each['change'] != 'deleted']
        if row['files']:
            row['words'] = '%s %s' % ('Copies' if op['op'] == 'COPY' else 'Moves',
                                      report.count(len(written), 'file'))
            gone = len(row['files']) - len(written) - (
                len(written) if op['op'] == 'MOVE' else 0)
            if gone > 0:
                row['words'] += ' and deletes ' + report.count(gone, 'file')
        row['sources'] = [target_path(op)]
    elif op['op'] == 'RUN':
        row['target'] = (op['target'] + ' ' + directives.get('ARGS', '')).strip()
    elif effect == 'read' and policy.looks_private(
            [clean_path(target_path(op)), directives.get('ARGS', '')]):
        row.update(words='Copies something that looks private into the packet',
                   attention=True)
    return row


def plain_step(item):
    from forge.core.content_records import state_content

    return {'rel': posixpath.normpath(str(item.get('rel'))),
            'root': item.get('root') or '',
            'existed_before': item.get('existed_before'),
            'existed_after': item.get('existed_after'),
            'before_sha': state_content(item, 'before')['sha256'],
            'after_sha': state_content(item, 'after')['sha256']}


def script_rows(ops, trial, review):
    files = {row['path']: row for row in review['files']}
    after = {full_name(change): change for change in review['changes']}
    rows = []
    for number, script in sorted(trial.scripts.items()):
        name = script['path']
        live = trial.watched.get(name) or ''
        final = after.get(name)
        now = live.partition(':')[2] if final is None else (
            final['after_sha'] if final['existed_after'] else None)
        rows.append(dict(
            script, number=number,
            written=script['sha'] is not None and 'file:' + script['sha'] != live,
            changes_later=script['sha'] is not None and now != script['sha'],
            loads_changed=[path for path in script['loads'] if path in files
                           and files[path]['change'] != 'unchanged']))
    return rows


def script_words(step, review):
    row = next((row for row in review['scripts']
                if row['number'] == step['number']), None)
    if row is None or row['sha'] is None:
        return 'Runs code that is not here when this step is reached'
    words = 'Runs code (%s)' % (
        'a script this bundle writes' if row['written']
        else 'a script already on this device')
    if row['changes_later']:
        words += '. A later operation changes this script, after it has run'
    if row['loads']:
        words += '. It loads %s' % report.count(len(row['loads']), 'other project file')
        if row['loads_changed']:
            words += ', %d changed by this bundle' % len(row['loads_changed'])
    return words


def missing_scripts(review):
    return ['Operation %d, RUN %s: %s, so what would run cannot be shown'
            % (row['number'], row['path'], row['why'])
            for row in review['scripts'] if row['sha'] is None]


def open_elsewhere(ctx, review):
    """The host may refuse to write a file, such as one with unsaved edits in an
    open editor tab. Asking changes nothing."""
    from forge.core import host_hooks
    from .paths import live_path

    found = []
    for row in review['files']:
        path, problem = live_path(ctx, row['path'])
        if problem or row['live'] is None or row['change'] == 'unchanged':
            continue
        try:
            host_hooks.before_write(path)
        except host_hooks.HostRefusal as error:
            found.append('%s: %s' % (row['path'], error))
    return found


def let_operations_speak(ctx, ops, review):
    from forge.core.registry import get_op

    # Last to first, so the first operation hears the others before it judges them.
    ctx = dict(ctx, review=review)
    for step, op in reversed(list(zip(review['steps'], ops))):
        describe = getattr(get_op(op['op']), 'describe_dry_run', None)
        if not callable(describe):
            continue
        try:
            add_description(step, review, describe(ctx, op, review['files']) or {})
        except Exception as error:
            review['problems'].append(
                'Operation %d, %s could not say what it would do: %s'
                % (step['number'], op['op'], error))


def add_description(step, review, said):
    step['words'] = str(said.get('words') or step['words'])
    step['attention'] = bool(said.get('attention', step['attention']))
    if said.get('changes_files') is False:
        step['shown'] = True
        if 'attention' not in said:
            step['attention'] = False
    for key in ('goal', 'label'):
        review[key] = str(said.get(key) or review[key])
    review['assignment'] = said.get('assignment') or review['assignment']
    for key in ('warnings', 'problems'):
        review[key] += [str(line) for line in said.get(key) or []]
    for row in review['files']:
        if row['path'] in (said.get('groups') or {}):
            row['group'], row['tone'] = said['groups'][row['path']]


# ----- Counting ---------------------------------------------------------

def counts(review):
    files, steps = review['files'], review['steps']
    changed = [row for row in files if row['change'] != 'unchanged']
    found = {word: sum(row['change'] == word and not row['moved_to'] for row in files)
             for word in ('new', 'changed', 'moved', 'deleted', 'unchanged')}
    found.update(
        added=sum(row['added'] for row in files),
        removed=sum(row['removed'] for row in files),
        grows=sum(row['bytes'][1] - row['bytes'][0] for row in files),
        scripts=len([step for step in steps if step['op'] == 'RUN']),
        external=len([step for step in steps if step['effect'] == 'external']),
        unshown=len([step for step in steps
                     if not step['shown'] and step['op'] != 'RUN']),
        outside=len([row for row in changed if row['tone'] != 'good']),
        protected=len([row for row in changed if row['protected']]))
    return found

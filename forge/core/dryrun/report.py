"""
The review in words: a headline, warnings, and the packet's lines.

Role: present · Part of: forge/core/dryrun · Pure

It only words what account.py found. The changed lines themselves are for a page
or for handover.py.
"""

from . import policy


# ----- Editable settings ------------------------------------------------

# Characters of the bundle's sha256 shown in packets.
SHOWN = 12


# ----- Small words ------------------------------------------------------

def count(number, word):
    return '%d %s%s' % (number, word, '' if number == 1 else 's')


def plain(text):
    """Text from the bundle on one line, with nothing that hides or reorders."""
    text = ' '.join(str(text).split())
    return ''.join(letter if letter.isprintable() and not
                   policy.MISLEADING.match(letter)
                   else '\\u%04x' % ord(letter) for letter in text)


def size_words(number):
    sign, number = ('−' if number < 0 else '+'), abs(number)
    return sign + ('%d bytes' % number if number < 1024 else '%.1f KB' % (number / 1024))


def file_line(row):
    """One file, in full: where it came from and what its lines do not show."""
    parts = [plain(row['path']), row['change'], '+%d -%d' % (row['added'], row['removed'])]
    if row['source']:
        parts.append(('moved' if row['change'] == 'moved' else 'copied')
                     + ' from ' + plain(row['source']))
    if row['moved_to']:
        parts.append('its content goes to ' + plain(row['moved_to']))
    return ' · '.join(parts + row['notes'] + [row['group'].lower()])


# ----- Headline and warnings --------------------------------------------

def headline(review):
    if review['problems']:
        return 'This bundle cannot be confirmed'
    counts = review['counts']
    kinds = ['%d %s' % (counts[word], word) for word in
             ('new', 'changed', 'moved', 'deleted') if counts[word]]
    total = sum(counts[word] for word in ('new', 'changed', 'moved', 'deleted'))
    parts = ['Would change %s (%s)' % (count(total, 'file'), ', '.join(kinds)) if total
             else 'Has no file edits of its own' if counts['scripts'] or counts['unshown']
             else 'Would change no files']
    changed = [row for row in review['files'] if row['change'] != 'unchanged']
    for tone in ('danger', 'warning'):
        titles = [row['group'] for row in changed if row['tone'] == tone]
        parts += ['%d %s' % (titles.count(title), title.lower())
                  for title in dict.fromkeys(titles)]
    if counts['scripts']:
        parts.append('runs ' + count(counts['scripts'], 'script'))
    if counts['unshown']:
        parts.append(count(counts['unshown'], 'step') + ' cannot be shown')
    return ' · '.join(parts)


def general_warnings(review):
    # One line for each reason, so a long list never hides a different one.
    found = []
    marked = [row for row in review['files'] if row['protected']]
    for reason in dict.fromkeys(row['protected'] for row in marked):
        names = [row['path'] for row in marked if row['protected'] == reason]
        found.append('%s %s %s' % (
            names[0] if len(names) == 1 else '%d files, such as %s,' % (
                len(names), names[0]),
            'is' if len(names) == 1 else 'are each', reason))
    found += ['%s holds hidden or reordering characters, so it may not read the '
              'way it runs' % name for name in misleading(review)]
    found += ['%s cannot be shown: %s' % (row['path'], row['why'])
              for row in review['scripts'] if row['text'] is None]
    found += ['%s: %s' % (plain('%s %s' % (step['op'], step['target'])), step['words'])
              for step in review['steps'] if step['attention']]
    changes_files = [step['number'] for step in review['steps'] if step['files']]
    guessing = [step['number'] for step in review['steps'] if not step['shown']]
    if guessing and changes_files and guessing[0] < changes_files[-1]:
        found.append(
            'Operation %d comes before some of the file changes. If it touches those '
            'files itself, the run stops there rather than do something not shown.'
            % guessing[0])
    if review['stuck']:
        found.append('REVERT could not put %s back, because of what stands in that '
                     'place afterwards' % ', '.join(review['stuck']))
    if any(step['op'] == 'RUN' for step in review['steps']):
        found.append('What a script does when it runs is not known until it runs. '
                     'Its code is shown; its effects are not.')
    return found


def misleading(review):
    """Files whose text holds characters that hide or reorder what is there,
    counted only when this bundle adds them, or when it runs the file."""
    from .paths import full_name

    found = [full_name(change) for change in review['changes']
             if policy.adds_misleading(change['before'], change['after'])]
    found += [row['path'] for row in review['scripts']
              if policy.MISLEADING.search(row['text'] or '')]
    found += [plain(row['path']) for row in review['files']
              if policy.MISLEADING.search(row['path'])]
    return list(dict.fromkeys(found))


# ----- The packet -------------------------------------------------------

def lines(review):
    """The packet's account."""
    counts = review['counts']
    found = [review['headline'] + '. Nothing was changed.']
    if counts['added'] or counts['removed']:
        found.append('+%d -%d lines, %s overall' % (
            counts['added'], counts['removed'], size_words(counts['grows'])))
    if review['goal']:
        found.append(review['goal'])
    for title, rows in (('PROBLEMS', review['problems']),
                        ('READ BEFORE CONFIRMING', review['warnings'])):
        found += ['', title] + ['- ' + row for row in rows] if rows else []
    if review['files']:
        found += ['', 'FILES'] + ['- ' + file_line(row) for row in review['files']]
    if review['actions']:
        found += ['', 'ALSO'] + ['- op %d · %s · %s' % (
            row['number'], plain((row['op'] + ' ' + row['target']).strip()), row['words'])
            for row in review['actions']]
    return found


def header_lines(run):
    from .marker import SEND_AGAIN

    review = run.get('dryrun') or {}
    shown = str(review.get('fingerprint') or run.get('bundle_fingerprint') or '')[:SHOWN]
    if run.get('confirms'):
        found = ['Confirms: dry run %s · bundle %s' % (run['confirms'], shown)]
        if run.get('status') == 'FAILED':
            found.append('Carry on: send what is left as a new bundle, with '
                         'DRYRUN on top. This run cannot be resumed.')
        return found
    if not review:
        return []
    if not review['can_confirm']:
        return ['Dry run: nothing was changed. To fix it, %s' % SEND_AGAIN]
    return ['Dry run: nothing was changed. The person applies it with Confirm run '
            '(FORGE confirm %s) · bundle %s' % (run.get('stamp'), shown)]

"""
From a stored review to a run, checked at every step.

Role: gather, clean · Part of: forge/core/dryrun

load_confirmed refuses, before anything runs, unless this is a stored dry run
that may be confirmed, has not been, and whose files are as they were shown.
step_check then asks the same of each file operation and script as its turn
comes, because an earlier script can move them.
"""

import json
import os
import re

from .account import FORMAT
from .marker import SEND_AGAIN, fingerprint, take_marker
from .paths import state


CONFIRMED_FILE = 'confirmed.json'
NOT_AS_SHOWN = 'SKIPPED_NOT_AS_SHOWN'

_CONFIRM_LINE = re.compile(r'^FORGE[ \t]+confirm(?:[ \t]+(\S+))?$')


def confirm_stamp(text):
    """The stamp in a whole-bundle FORGE confirm line, '' if missing, or None."""
    lines = [line for line in str(text or '').splitlines() if line.strip()]
    match = _CONFIRM_LINE.match(lines[0].strip()) if len(lines) == 1 else None
    return (match.group(1) or '') if match else None


def _folder(stamp, project_root, environment, mode):
    from forge.core import run_storage

    return run_storage._run_dir(
        project_root, stamp, mode=mode, environment=environment,
    )


def load_confirmed(stamp, project_root=None, environment=None, mode='dev'):
    """Return {'text', 'app', 'fingerprint', 'expected'} of a dry run that may
    now run. Raises ValueError, before anything runs, when it may not.
    """
    from forge.core import run_storage
    from forge.core.preparse import take_env_header, unwrap_fenced_bundle

    def stored(name):
        return run_storage.read_text(
            project_root, stamp, name, mode=mode, environment=environment,
        )

    if not stamp:
        raise ValueError('FORGE confirm needs the stamp of a dry run.')
    try:
        record = json.loads(stored('run.json') or 'null')
    except ValueError:
        record = None
    review = (record or {}).get('dryrun')
    if not isinstance(review, dict):
        raise ValueError(
            'Run %s is not a stored dry run, so there is nothing to confirm.'
            % stamp
        )
    if review.get('format') != FORMAT:
        raise ValueError(
            'Dry run %s was made by another version of Forge. Nothing ran. Send '
            'the bundle again to see it as this one would run it.' % stamp
        )
    if not review.get('can_confirm'):
        raise ValueError(
            'Dry run %s found problems, so it cannot be confirmed: %s.'
            % (stamp, SEND_AGAIN)
        )
    earlier = stored(CONFIRMED_FILE)
    if earlier:
        raise ValueError(
            'Dry run %s was already confirmed, in run %s. To do it again, send '
            'the bundle again.' % (stamp, json.loads(earlier).get('run'))
        )
    ctx = {'environment': environment, 'project_root': project_root}
    moved = not_as_shown(ctx, review['watched'])
    if moved:
        raise ValueError(
            'Changed since the dry run: %s. Nothing ran. Send the bundle again '
            'to see it as things are now.' % ', '.join(moved)
        )
    text, app = take_env_header(stored('bundle.txt') or '')
    fenced = unwrap_fenced_bundle(text)
    if fenced is not None:
        text = fenced[0]
        if app is None:
            text, app = take_env_header(text)
    text, dry = take_marker(text)
    if dry and app is None:
        text, app = take_env_header(text)
    if not dry and not review.get('by_host'):
        raise ValueError('The stored bundle of run %s was altered.' % stamp)
    return {'text': text, 'app': app, 'fingerprint': review['fingerprint'],
            'expected': review['expected']}


def not_as_shown(ctx, states):
    return [name for name, was in sorted(states.items()) if state(ctx, name) != was]


def check_confirmed(text, expected, stamp):
    """Raise unless the text about to run is, exactly, the one shown.

    Checked after aliases are expanded: an alias may have changed since.
    """
    if fingerprint(text) != expected:
        raise ValueError(
            'This is not the bundle that dry run %s showed. Nothing ran.' % stamp
        )


def note_confirmed(run, environment):
    """Record which run used a dry run, before that run does anything."""
    path = os.path.join(
        _folder(run['confirms'], run['project_root'], environment, run['mode']),
        CONFIRMED_FILE,
    )
    # Mode x: two taps cannot both get through.
    with open(path, 'x', encoding='utf-8') as handle:
        json.dump({'run': run.get('stamp')}, handle)


def step_check(expected):
    """The engine's step for a confirmed run: None to go ahead, or the refusal."""
    def step(ctx, number, op):
        moved = not_as_shown(ctx, expected.get(str(number)) or {})
        if not moved:
            return None
        return NOT_AS_SHOWN, (
            '%s is not as the dry run showed it at this step. Something earlier in '
            'this run, or outside it, changed it. This step and later changes did '
            'not run.' % ', '.join(moved))
    return step

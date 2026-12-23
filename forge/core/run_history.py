"""How long runs are kept, how much of each is kept, and the run ledger.

Role: store · Part of: forge/core

Three tiers, newest first:

    full     the newest storage.max_runs runs (default 100): everything,
             so REVERT, REVERT OP: N, DIFF <stamp> and resume all work
    light    older runs up to storage.history_days old (default 30):
             bundle, packet and a run record without file contents, so
             history stays browsable; recovery data is gone and REVERT
             refuses with "Manifest not found"
    gone     anything older is deleted

Separately, every stored run appends one line to the lane's ledger
(artifacts/runs_ledger.jsonl for the normal lane). The ledger is never
pruned; at a few hundred bytes a run it is the long-term record of how
Forge is used: op outcomes, failure kinds, recovery used, timings, sizes
and help lookups.

Nothing here can lose recovery data for the newest max_runs runs.
"""

import json
import os
import shutil
import time

DEFAULT_HISTORY_DAYS = 30
LIGHT_MARKER = 'light.json'
STAMP_FORMAT = '%Y%m%d_%H%M%S'

# Fields of a changed-file record that locate it without its contents.
REFERENCE_FIELDS = (
    'rel', 'root', 'kind', 'existed_before', 'existed_after',
    'before_sha', 'after_sha',
)

# FORGE subcommands that are a model looking something up.
LOOKUP_COMMANDS = ('help', 'ops', 'bundle', 'docs', 'search', 'config')


# --- What a stored run keeps -------------------------------------------------

def slim_stored_run(run):
    """The run as it should be written to run.json.

    run.json used to hold every changed file's text up to four times:
    plain and inside *_content, in each op's record and again in
    touched_files (which manifest.json already holds in full). This keeps:

    - touched_files as references; manifest.json stays the recovery record
    - each op's own records (REVERT OP: N and Anvil's op window need them),
      minus a *_content copy whose text only repeats the plain field;
      content_records.state_content rebuilds it from the plain text

    Returns a new dict; the live run is untouched.
    """
    stored = dict(run)
    stored['touched_files'] = [
        reference(item) for item in run.get('touched_files') or []
        if isinstance(item, dict)
    ]
    results = []
    for result in run.get('results') or []:
        if isinstance(result, dict) and result.get('touched'):
            result = dict(result)
            result['touched'] = [
                without_repeated_text(item) if isinstance(item, dict) else item
                for item in result['touched']
            ]
        results.append(result)
    stored['results'] = results
    return stored


def reference(item):
    return {key: item[key] for key in REFERENCE_FIELDS if key in item}


def without_repeated_text(item):
    """Drop before_content/after_content when they only repeat plain text.

    Binary ('blob') descriptions are kept: they point at the snapshot file
    and have no plain-text twin.
    """
    slim = dict(item)
    for side in ('before', 'after'):
        content = slim.get(side + '_content')
        if (
            isinstance(content, dict)
            and content.get('encoding') == 'utf-8'
            and side in slim
            and content.get('text') == slim[side]
        ):
            del slim[side + '_content']
    return slim


# --- Tiers -------------------------------------------------------------------

def history_days(environment=None):
    storage = (environment or {}).get('storage') or {}
    try:
        days = int(storage.get('history_days', DEFAULT_HISTORY_DAYS))
    except (TypeError, ValueError):
        return DEFAULT_HISTORY_DAYS
    return max(days, 0)


def stamp_age_days(name, now=None):
    """Age of a run from its stamp name, or None if the name isn't a stamp."""
    try:
        started = time.mktime(time.strptime(name[:15], STAMP_FORMAT))
    except (ValueError, OverflowError):
        return None
    return ((now or time.time()) - started) / 86400.0


def is_light(run_directory):
    return os.path.isfile(os.path.join(run_directory, LIGHT_MARKER))


def lighten_run(run_directory):
    """Drop a run's recovery data and file contents, keep its history.

    Order matters: the manifest goes first, so a crash part-way leaves a
    run that REVERT refuses rather than one it restores from half the data.
    """
    manifest = os.path.join(run_directory, 'manifest.json')
    if os.path.exists(manifest):
        os.remove(manifest)
    shutil.rmtree(os.path.join(run_directory, 'snapshots'), ignore_errors=True)

    record_path = os.path.join(run_directory, 'run.json')
    try:
        with open(record_path, encoding='utf-8') as handle:
            record = json.load(handle)
    except (OSError, ValueError):
        record = None
    if isinstance(record, dict):
        record['touched_files'] = [
            reference(item) for item in record.get('touched_files') or []
            if isinstance(item, dict)
        ]
        for result in record.get('results') or []:
            if isinstance(result, dict) and result.get('touched'):
                result['touched'] = [
                    reference(item) for item in result['touched']
                    if isinstance(item, dict)
                ]
        record['light'] = True
        _write_json(record_path, record)

    _write_json(os.path.join(run_directory, LIGHT_MARKER), {
        'lightened': time.strftime(STAMP_FORMAT),
        'kept': 'bundle, packet and run record without file contents',
    })


def apply_tiers(root, keep, days, now=None):
    """Bound one run lane. Returns {'lightened': [...], 'removed': [...]}.

    Runs are ordered newest first by stamp name. The newest `keep` stay
    full. Older runs within `days` are lightened once; older still are
    deleted. Folders whose name isn't a stamp are not Forge runs: they are
    neither counted nor touched. Failures are skipped and retried on the
    next stored run.
    """
    outcome = {'lightened': [], 'removed': []}
    records = []
    current_time = time.time() if now is None else now

    try:
        with os.scandir(root) as entries:
            for entry in entries:
                if not entry.is_dir(follow_symlinks=False):
                    continue
                age = stamp_age_days(entry.name, current_time)
                if age is not None:
                    records.append((entry.name, age))
    except OSError:
        return outcome

    records.sort(reverse=True)

    for name, age in records[int(keep):]:
        path = os.path.join(root, name)
        try:
            if age <= days:
                if not is_light(path):
                    lighten_run(path)
                    outcome['lightened'].append(name)
            else:
                shutil.rmtree(path)
                outcome['removed'].append(name)
        except OSError:
            pass

    return outcome


# --- Ledger ------------------------------------------------------------------

def ledger_path(runs_root_path):
    """runs/ -> runs_ledger.jsonl beside it; each lane has its own ledger."""
    folder, lane = os.path.split(os.path.normpath(runs_root_path))
    return os.path.join(folder, lane + '_ledger.jsonl')


def ledger_entry(run):
    """One compact line about a run, for spotting patterns over months."""
    results = [r for r in run.get('results') or [] if isinstance(r, dict)]
    ops = []
    failures = {}
    lookups = []
    reverts = 0
    op_reverts = 0
    for result in results:
        op = str(result.get('op') or '?')
        status = str(result.get('status') or '')
        ops.append([op, status, result.get('elapsed_ms')])
        if status and status not in ('APPLIED', 'DRYRUN'):
            failures[status] = failures.get(status, 0) + 1
        command = str(result.get('args') or result.get('target') or '')
        if op == 'FORGE' and command.split(' ', 1)[0] in LOOKUP_COMMANDS:
            lookups.append(command[:60])
        if op == 'REVERT':
            reverts += 1
            if str(result.get('message') or '').startswith('Undid op'):
                op_reverts += 1

    timed = [entry[2] for entry in ops if isinstance(entry[2], (int, float))]
    entry = {
        'stamp': run.get('stamp'),
        'version': run.get('version'),
        'app': run.get('app'),
        'env': run.get('bundle_env'),
        'status': run.get('status'),
        'label': run.get('label'),
        'confirms': run.get('confirms'),
        'ops': ops,
        'failures': failures,
        'parse_hints': len(run.get('parse_hints') or []),
        'recovery': {
            key: value for key, value in (
                ('rerun_of', run.get('rerun_of')),
                ('resume_of', run.get('resume_of')),
                ('reverts', reverts),
                ('op_reverts', op_reverts),
            ) if value
        },
        'lookups': lookups,
        'ops_ms': round(sum(timed), 1) if timed else None,
        'bundle_bytes': len((run.get('input_bundle') or '').encode('utf-8')),
        'packet_bytes': run.get('packet_bytes'),
        'changed_files': len(run.get('touched_files') or []),
    }
    return {key: value for key, value in entry.items() if value not in (None, {}, [])}


def append_ledger(runs_root_path, run):
    """Best effort: a ledger write never fails a run."""
    try:
        line = json.dumps(ledger_entry(run), sort_keys=True, default=str)
        with open(ledger_path(runs_root_path), 'a', encoding='utf-8') as handle:
            handle.write(line + '\n')
    except Exception:
        pass


def _write_json(path, value):
    temporary = path + '.tmp'
    with open(temporary, 'w', encoding='utf-8') as handle:
        handle.write(json.dumps(value, indent=2, sort_keys=True) + '\n')
    os.replace(temporary, path)
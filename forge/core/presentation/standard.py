"""
Standard text presentation for portable Forge.

Role: present · Part of: forge/presentation

The canonical packet remains untouched. Standard presentation appends one
small human summary after it.

This module is deliberately platform-independent.
"""


def _counts(run):
    applied = 0
    skipped = 0
    failed = 0

    for result in (run or {}).get('results') or []:
        status = str(
            result.get('status')
            or ''
        ).upper()

        if status == 'DRYRUN':
            continue
        if status == 'APPLIED':
            applied += 1
        elif status.startswith('SKIPPED'):
            skipped += 1
        else:
            failed += 1

    return applied, skipped, failed


def _changed_files(run):
    """Return one label per changed file, identified by root and path.

    The shared change collector owns file identity, so a.txt and
    icloud:a.txt count as two files here, exactly as they do in the
    packet, run storage and DIFF.
    """
    # Imported here so this module keeps no module-level dependencies.
    from forge.core.content_records import collect_changes

    labels = []
    for change in collect_changes(run):
        root = change.get('root') or ''
        relative = change.get('rel') or ''
        labels.append(root + ':' + relative if root else relative)
    return sorted(labels)



def _packet_bytes(run):
    value = (run or {}).get(
        'packet_bytes'
    )

    if value is not None:
        try:
            return max(
                0,
                int(
                    value
                ),
            )
        except Exception:
            pass

    packet = str(
        (run or {}).get(
            'packet'
        )
        or ''
    )

    return len(
        packet.encode(
            'utf-8'
        )
    )


def _format_bytes(value):
    try:
        value = max(
            0,
            int(
                value
            ),
        )
    except Exception:
        value = 0

    if value < 1024:
        return '%d B' % value

    if value < (
        1024
        * 1024
    ):
        return '%.1f KB' % (
            value
            / 1024.0
        )

    return '%.1f MB' % (
        value
        / (
            1024.0
            * 1024.0
        )
    )

def format_summary(run):
    """Return the small standard human summary."""
    run = run or {}

    applied, skipped, failed = _counts(
        run
    )

    changed = _changed_files(
        run
    )

    lines = [
        '=== FORGE SUMMARY ===',
        'Status: %s'
        % str(
            run.get('status')
            or 'UNKNOWN'
        ).upper(),
        'Ops: %d applied · %d skipped · %d failed'
        % (
            applied,
            skipped,
            failed,
        ),
        'Changed: %d file%s'
        % (
            len(changed),
            '' if len(changed) == 1 else 's',
        ),
        'Packet: %s'
        % _format_bytes(
            _packet_bytes(
                run
            )
        ),
    ]

    chain = run.get('chain') or []
    if len(chain) > 1:
        # A bundle that ended with FORGE rerun or FORGE resume ran as two
        # runs. The counts here cover both.
        lines.insert(
            1,
            'Runs: ' + ' then '.join(str(stamp) for stamp in chain),
        )

    errors = run.get('errors') or []

    if errors:
        # Count the lines the packet's Errors list actually shows, where
        # repeated skips after one failure are merged into a single line.
        # Imported here so this module keeps no module-level dependencies.
        from forge.core.protocol.packet import collapse_skip_errors

        lines.append(
            'Errors: %d'
            % len(collapse_skip_errors(errors))
        )

    return (
        '\n'.join(lines).rstrip()
        + '\n'
    )


def render_standard(run):
    """
    Return canonical packet followed by the standard human summary.

    run['packet'] is never modified.
    """
    run = run or {}

    packet = str(
        run.get('packet')
        or ''
    )

    summary = format_summary(
        run
    )

    if not packet:
        return summary

    if not packet.endswith('\n'):
        packet += '\n'

    return (
        packet
        + '\n'
        + summary
    )
"""
REVERT Forge op.

Role: store · Part of: forge/ops/revert

Restore project-owned touched files from a stored Forge run.
"""


SPEC = {
    'name': 'REVERT',
    'target_kind': 'none',
    'body_mode': 'forbidden',
    'allowed_directives': set([
        'ARGS',
        'OP',
    ]),
    'required_directives': set(),
}


HELP = {
    'summary': 'Restore project files to their pre-run state using a stored Forge run.',
    'brief': (
        'REVERT <run stamp> · find stamps with FORGE runs latest and review '
        'with DIFF <stamp> first.'
    ),
    'minimal_example': [
        'FORGE runs latest',
        '',
        'DIFF 20260831_120000',
        '',
        'REVERT 20260831_120000',
    ],
    'directives': {
        'OP': 'Undo only operation N of that run (its number in the OPS list).',
    },
    'internal_directives': [
        'ARGS',
    ],
    'common_failures': [
        'Omitting the explicit stored-run stamp.',
        'Passing latest instead of the stamp reported by FORGE runs latest.',
        'Expecting REVERT to restore only one file from a multi-file run.',
        'Current contents, existence, or file type differ from the recorded final state.',
        'An older record lacks explicit existence metadata.',
        'A recovery snapshot is missing or fails its checksum.',
    ],
    'safe_usage': [
        'Inspect the target run with DIFF <stamp> before recovering.',
        'REVERT refuses drift; inspect and reconcile newer work explicitly.',
        'Treat REVERT as whole-run recovery unless OP: N names one operation.',
        'With several operations on one file, undo the latest first.',
        'Check a failed result because restoration may have been partial.',
    ],
    'related_ops': ['BRANCH', 'DIFF', 'FORGE'],
}


HINTS = {
    '_max_hints': 1,

    'undo': {
        'message': (
            'REVERT with OP: N undoes one operation, and only while its '
            'files still match what that operation left.'
        ),
        'why': 'Undoing over a later change would lose it, so the undo is refused.',
        'next': [
            'When the message names a later op, undo that one first '
            '(REVERT <stamp> with OP: <that number>), then this one.',
            'Check the run and its op numbers with FORGE runs show <stamp>.',
        ],
    },

    'run': {
        'message': 'REVERT needs a stored run id.',
        'why': 'Forge uses the recovery snapshots stored with that run.',
        'example': [
            'FORGE runs latest',
            '',
            'REVERT 20260831_120000',
        ],
        'next': [
            'Use FORGE runs to locate the stamp.',
            'Use DIFF <stamp> first if unsure.',
        ],
    },
}


EFFECT = 'workspace'


def validate(parsed_op):
    directives = parsed_op.get('directives') or {}
    args = (
        directives.get('ARGS')
        or parsed_op.get('target')
        or ''
    ).strip()

    errors = []
    if not args:
        errors.append('REVERT requires a run stamp')
    if 'OP' in directives and op_number(parsed_op) is None:
        errors.append(
            "OP must be a whole number of 1 or more: the operation's "
            "number in that run's OPS list"
        )
    return errors


def op_number(parsed_op):
    """OP: N as a whole number of 1 or more; None when missing or invalid."""
    value = str((parsed_op.get('directives') or {}).get('OP') or '').strip()
    if not value.isdigit() or int(value) < 1:
        return None
    return int(value)


def execute(ctx, parsed_op, result):
    from forge.core.environment import path_from_ctx
    from forge.core.file_safety import record_touched
    from forge.core.run_storage import revert_op, revert_run

    environment = ctx.get('environment') or {}
    run = ctx.get('run') or {}
    args = (
        (parsed_op.get('directives') or {}).get('ARGS')
        or parsed_op.get('target')
        or ''
    ).strip()

    report = {}
    result['data'] = report

    def record_change(change):
        record_touched(ctx, result, change)

    options = dict(
        mode=run.get('mode') or 'dev',
        environment=environment,
        on_change=record_change,
        report=report,
    )
    number = op_number(parsed_op)
    if number is not None:
        report['op'] = number
        ok, message = revert_op(
            path_from_ctx(ctx, 'project_root'), args, number, **options
        )
    else:
        ok, message = revert_run(
            path_from_ctx(ctx, 'project_root'), args, **options
        )
    result['status'] = 'APPLIED' if ok else (
        report.get('status') or 'FAILED_RECOVERY'
    )
    result['message'] = message

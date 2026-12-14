"""
WRITE Forge op.

Role: store · Part of: forge/ops/write

One complete-file verb:

- missing path -> create
- existing identical file -> clean no-op
- existing different file -> explicit overwrite confirmation required
"""

import os

from forge.core.file_safety import (
    CompileBlocked,
    checked_write,
    read_text,
    record_touched,
    safe_target,
    split_root_prefix,
    touched_file,
    write_text,
)


SPEC = {
    'name': 'WRITE',
    'target_kind': 'path',
    'body_mode': 'required',
    'allowed_directives': set([
        'CONFIRM',
        'ALLOW_BROKEN',
        'IF_VERSION',
        'FINAL_NEWLINE',
    ]),
    'required_directives': set(),
}


HELP = {
    'summary': 'Write complete file contents, creating new files or explicitly overwriting existing files.',
    'brief': (
        'Replacing different content needs CONFIRM: overwrite (the literal '
        'word) · IF_VERSION: missing means create only · Python must compile '
        'unless ALLOW_BROKEN: yes · FINAL_NEWLINE: yes ends the file with '
        'a newline.'
    ),
    'minimal_example': [
        'WRITE scratch/example.txt',
        'BEGIN_BODY',
        'hello',
        'END_BODY',
        '',
        'WRITE scratch/example.txt',
        'CONFIRM: overwrite',
        'BEGIN_BODY',
        'replacement',
        'END_BODY',
    ],
    'directives': {
        'IF_VERSION': (
            'Refuse the write unless the file still has this version from '
            'an earlier READ or edit result; missing means create only.'
        ),
        'ALLOW_BROKEN': (
            'With yes, bypass Python compilation only for a '
            'deliberately invalid fixture.'
        ),
        'CONFIRM': (
            'Use the exact value overwrite to replace a different '
            'existing file in full.'
        ),
        'FINAL_NEWLINE': (
            'With yes, end the file with one newline. Bundle bodies drop '
            'trailing blank lines, so this is the only way to write one.'
        ),
    },
    'common_failures': [
        'No complete body was supplied.',
        'An existing file differs and CONFIRM: overwrite is missing.',
        'The target is a directory or escapes the project root.',
        'Python compilation failed.',
    ],
    'safe_usage': [
        'Use WRITE for complete-file content only.',
        'Use CONFIRM: overwrite, not CONFIRM: yes, for full replacement.',
        'Use ALLOW_BROKEN only for deliberate invalid test fixtures.',
        'Prefer REPLACE for surgical changes to existing files.',
    ],
    'related_ops': ['READ', 'REPLACE', 'INSERT', 'DIFF', 'REVERT'],
}


HINTS = {
    '_max_hints': 1,

    'body': {
        'message': 'WRITE needs complete file content.',
        'why': 'WRITE owns the whole target file, so Forge needs the full requested text.',
        'example': [
            'WRITE scratch/example.txt',
            'BEGIN_BODY',
            'hello',
            'END_BODY',
        ],
        'next': [
            'Add BEGIN_BODY / END_BODY.',
            'Use REPLACE or INSERT for surgical edits.',
        ],
    },

    'overwrite confirmation': {
        'message': 'Existing files require explicit overwrite confirmation.',
        'why': 'WRITE refuses to replace different existing content accidentally.',
        'example': [
            'WRITE scratch/example.txt',
            'CONFIRM: overwrite',
            'BEGIN_BODY',
            'replacement',
            'END_BODY',
        ],
        'next': [
            'READ the file if unsure.',
            'Use CONFIRM: overwrite only when replacing the whole file is intentional.',
        ],
    },

    'compile': {
        'message': 'WRITE refused a body that would not compile (Python) or parse (a checked language).',
        'why': 'Forge checks Python, and any file type with a language adapter, before writing it.',
        'next': [
            'Fix the syntax and retry.',
            'Use ALLOW_BROKEN: yes only for deliberate broken fixtures.',
        ],
    },
}


EFFECT = 'workspace'


def validate(parsed_op):
    errors = []

    if not (
        parsed_op.get('target')
        or ''
    ).strip():
        errors.append(
            'WRITE requires a target path'
        )

    if not parsed_op.get('body'):
        errors.append(
            'WRITE requires body content'
        )

    final_newline = str(
        (parsed_op.get('directives') or {}).get('FINAL_NEWLINE')
        or ''
    ).strip().lower()

    if final_newline and final_newline not in (
        'yes', 'no', 'true', 'false', '1', '0',
    ):
        errors.append(
            'FINAL_NEWLINE must be yes or no'
        )

    compile_error = _preflight_compile_error(parsed_op)
    if compile_error:
        errors.append(compile_error)

    return errors


def _preflight_language_error(target, body):
    """The same refusal for a file type a language adapter checks
    (core/languages.py); '' when none does or the body parses."""
    from forge.core import languages

    blocked = languages.check(target, body)
    if not blocked:
        return ''
    return (
        'WRITE refused: %s would not parse. Line %s: %s. '
        'Use ALLOW_BROKEN: yes only for deliberate broken fixtures.'
        % (target, blocked[0], blocked[1])
    )


def _preflight_compile_error(parsed_op):
    """Return why a Python body cannot compile, or '' when it can.

    A WRITE body is the complete file, so this check needs nothing from
    disk and runs before any operation in the bundle. A bundle refused
    here has changed nothing and can be repaired and replayed with
    FORGE rerun, instead of stopping half applied at the broken file.
    execute() still compile-checks as the last line of defence.
    """
    target = (parsed_op.get('target') or '').strip()
    directives = parsed_op.get('directives') or {}
    body = parsed_op.get('body') or ''

    if not body or _truthy(directives.get('ALLOW_BROKEN')):
        return ''
    if not target.endswith('.py'):
        return _preflight_language_error(target, body)
    if _truthy(directives.get('FINAL_NEWLINE')):
        body += '\n'

    try:
        compile(body, target, 'exec')
    except SyntaxError as e:
        return (
            'WRITE refused: %s would not compile. Line %s: %s. '
            'Use ALLOW_BROKEN: yes only for deliberate broken fixtures.'
            % (target, e.lineno, e.msg)
        )
    except ValueError as e:
        return 'WRITE refused: %s would not compile: %s' % (target, e)
    return ''


def _truthy(value):
    return str(
        value
        or ''
    ).strip().lower() in (
        'yes',
        'true',
        '1',
    )


def _overwrite_confirmed(value):
    return str(
        value
        or ''
    ).strip().lower() in (
        'overwrite',
        'yes',
        'true',
        '1',
        'confirm',
    )


def execute(ctx, parsed_op, result):
    target = (
        parsed_op.get('target')
        or ''
    ).strip()

    body = (
        parsed_op.get('body')
        or ''
    )

    directives = (
        parsed_op.get('directives')
        or {}
    )

    # The parser strips trailing blank lines from every body, so a body can
    # never end with a newline. FINAL_NEWLINE: yes adds exactly one, before
    # the unchanged check and compilation, so EXPORT can copy a file that
    # ends with a newline byte for byte.
    if _truthy(directives.get('FINAL_NEWLINE')):
        body += '\n'

    root, abs_path, err = safe_target(
        ctx,
        target,
    )

    if err:
        result['status'] = 'FAILED_IO'
        result['message'] = err
        return

    existed_before = os.path.exists(
        abs_path
    )

    if existed_before and not os.path.isfile(
        abs_path
    ):
        result['status'] = 'FAILED_IO'
        result['message'] = (
            'Target exists but is not a file: '
            + target
        )
        return

    # Keep the exact original, text or binary, so REVERT can restore it.
    from forge.core.file_safety import load_for_overwrite, new_file_source

    source = (
        load_for_overwrite(ctx, abs_path)
        if existed_before
        else new_file_source(abs_path)
    )
    is_text = source['text'] is not None
    before = source['original'].get('text', '') if is_text else ''

    if existed_before and is_text and before == body:
        result['status'] = 'APPLIED'
        result['message'] = (
            'File already has requested content: '
            + target
        )
        result['file'] = target
        result['preview'] = (
            'WRITE %s\nmode: unchanged\n%d bytes'
            % (
                target,
                len(body),
            )
        )
        result['data'] = {
            'path': target,
            'bytes': len(body),
            'mode': 'unchanged',
            'changed': False,
            'existed_before': True,
        }
        return

    if (
        existed_before
        and not _overwrite_confirmed(
            directives.get('CONFIRM')
        )
    ):
        result['status'] = 'FAILED_CONFIRM'
        result['message'] = (
            'WRITE overwrite confirmation required for existing file: '
            + target
        )
        return

    allow_broken = _truthy(
        directives.get(
            'ALLOW_BROKEN'
        )
    )

    from forge.core.file_safety import commit_edit, edit_change

    try:
        written = commit_edit(
            source,
            body,
            compile_python=not allow_broken,
        )

    except OSError as e:
        result['status'] = 'FAILED_IO'
        result['message'] = 'Could not write file: %s. File untouched.' % e
        return

    except CompileBlocked as e:
        result['status'] = 'FAILED_COMPILE'
        result['message'] = (
            'WRITE refused: file would not ' + e.verb + '. '
            'Line %s: %s. File untouched. '
            'Use ALLOW_BROKEN: yes only for deliberate broken fixtures.'
            % (
                e.lineno,
                e.msg,
            )
        )
        return

    root_name, relative = split_root_prefix(target)

    touched = edit_change(
        relative,
        source,
        written,
        root=root_name or '',
    )

    record_touched(
        ctx,
        result,
        touched,
    )

    mode = (
        'overwrite'
        if existed_before
        else 'create'
    )

    result['status'] = 'APPLIED'
    result['message'] = (
        (
            'Overwrote file: '
            if existed_before
            else 'Created file: '
        )
        + target
    )

    result['preview'] = (
        'WRITE %s\nmode: %s\n%d bytes written'
        % (
            target,
            mode,
            len(body),
        )
    )

    result['file'] = target
    result['data'] = {
        'path': target,
        'bytes': len(body),
        'mode': mode,
        'changed': True,
        'existed_before': bool(
            existed_before
        ),
    }
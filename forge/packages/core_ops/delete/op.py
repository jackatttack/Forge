"""
DELETE operation.

Role: store · Part of: forge/ops/delete

Public deletion verb for Forge.

DELETE removes existing things deliberately:
- whole files
- whole Python definitions (path::Target)
- explicit file line ranges
- exact old text blocks
"""

import os

from forge.core.file_safety import read_text, record_touched, safe_target, touched_file, write_text, split_root_prefix


SPEC = {
    'name': 'DELETE',
    'target_kind': 'path',
    'body_mode': 'optional',
    'allowed_directives': set(['CONFIRM', 'IF_VERSION', 'LINES', 'OCCURRENCE', 'ALL']),
    'required_directives': set(),
}

HELP = {
    'summary': 'Delete a file, explicit file line range, or exact text block.',
    'brief': (
        'A whole file, LINES: a-b, or an exact BEGIN_OLD block · repeated '
        'OLD needs OCCURRENCE: N, or ALL: yes with CONFIRM: yes · '
        'path::Target removes a whole Python definition · IF_VERSION pins.'
    ),
    'minimal_example': [
        'DELETE scratch/example.txt',
        '',
        'DELETE app.py::old_helper',
        '',
        'DELETE docs/example.txt',
        'LINES: 12-15',
        '',
        'DELETE docs/example.txt',
        'BEGIN_OLD',
        'exact text to remove',
        'END_OLD',
        '',
        'DELETE docs/example.txt',
        'ALL: yes',
        'CONFIRM: yes',
        'BEGIN_OLD',
        'repeated exact text',
        'END_OLD',
    ],
    'directives': {
        'IF_VERSION': (
            'Refuse the delete unless the file still has this version from '
            'an earlier READ or edit result.'
        ),
        'ALL': (
            'With yes, delete every exact OLD match. '
            'Requires CONFIRM: yes.'
        ),
        'CONFIRM': (
            'Use yes with ALL or when the shared core guard '
            'requires confirmation.'
        ),
        'LINES': (
            'Inclusive start-end line range to delete.'
        ),
        'OCCURRENCE': (
            'One-based exact OLD-block match to delete.'
        ),
    },
    'common_failures': [
        'The target does not exist or is a directory.',
        'A path::Target was not found, or shares its line with other code.',
        'The exact OLD block matched zero or several times.',
        'ALL: yes was supplied without CONFIRM: yes.',
        'The deletion would leave invalid Python.',
    ],
    'safe_usage': [
        'READ the exact target, range, or block first.',
        'Use whole-file deletion only with an exact file path.',
        'Treat OLD blocks as exact-only text.',
        'Use ALL only when every match is intentionally in scope.',
        'Use the returned run stamp with DIFF and REVERT for recovery.',
    ],
    'related_ops': ['READ', 'REPLACE', 'DIFF', 'REVERT'],
}


HINTS = {
    'failed_ambiguous': {
        'message': 'The OLD block matched more than once, so nothing was deleted.',
        'why': 'Deleting the first match silently could remove the wrong copy.',
        'next': [
            'Add OCCURRENCE: N to delete one specific match.',
            'Or widen OLD with neighbouring lines until it is unique.',
            'Use ALL: yes with CONFIRM: yes only when every match should go.',
        ],
    },
    '_max_hints': 1,
    'failed_compile': {
        'message': 'The deletion would break the file, so nothing was written.',
        'why': 'Forge checks the result before writing: Python must compile, and a file type with a language adapter must parse. Deleting these lines would leave it broken.',
        'next': [
            'READ the surrounding code; the range may cut a construct in half.',
            'Widen or narrow LINES / the OLD block to remove a complete construct.',
        ],
    },
    'all: yes requires confirm': {
        'message': 'DELETE with ALL: yes requires CONFIRM: yes.',
        'why': 'ALL expands one exact-block deletion into every matching block, so Forge requires explicit acknowledgement of the broader destructive scope.',
        'example': [
            'DELETE docs/example.txt',
            'ALL: yes',
            'CONFIRM: yes',
            'BEGIN_OLD',
            'repeated exact text',
            'END_OLD',
        ],
        'next': [
            'Use OCCURRENCE: N instead when only one repeated match should be removed.',
            'Use ALL: yes only when every exact match is intentionally being deleted.',
        ],
    },
    'shares a line': {
        'message': 'The definition shares a line with other code, so nothing was deleted.',
        'why': 'DELETE path::Target removes whole lines, which would take the other code with it.',
        'next': [
            'Delete it with an exact BEGIN_OLD block instead.',
        ],
    },
    'not found': {
        'message': 'DELETE target was not found.',
        'why': 'The path may be wrong, the file may already be gone, or the OLD block did not match.',
        'example': [
            'READ docs/example.txt',
            '',
            'DELETE docs/example.txt',
        ],
        'next': [
            'Check the path with MAP or READ.',
            'For block deletion, copy OLD text exactly from READ output.',
        ],
    },
}


def _parse_bool(value):
    return str(value or '').strip().lower() in ('1', 'yes', 'y', 'true', 'on', 'all')


def _as_int(value, default):
    try:
        return int(str(value).strip())
    except Exception:
        return default


def _parse_lines(value):
    text = str(value or '').strip()
    if '-' not in text:
        return None

    left, _sep, right = text.partition('-')
    try:
        return int(left.strip()), int(right.strip())
    except Exception:
        return None


def _has_old_block(parsed_op):
    return 'OLD' in (parsed_op.get('blocks') or {})


EFFECT = 'workspace'


def validate(parsed_op):
    errors = []
    target = (parsed_op.get('target') or '').strip()
    directives = parsed_op.get('directives') or {}
    blocks = parsed_op.get('blocks') or {}

    if not target:
        errors.append('DELETE requires a target path')

    if (
        _parse_bool(directives.get('ALL'))
        and str(directives.get('CONFIRM') or '').strip().lower() != 'yes'
    ):
        errors.append('DELETE ALL: yes requires CONFIRM: yes')

    has_lines = 'LINES' in directives
    has_old = _has_old_block(parsed_op)

    if '::' in target and (has_lines or has_old):
        errors.append(
            'DELETE path::Target removes the whole definition; '
            'it cannot be combined with LINES or BEGIN_OLD'
        )

    if has_lines and has_old:
        errors.append('DELETE cannot use both LINES and BEGIN_OLD')

    if has_lines:
        parsed = _parse_lines(directives.get('LINES'))
        if not parsed:
            errors.append('DELETE LINES must be start-end')
        else:
            start, end = parsed
            if start < 1 or end < start:
                errors.append('Invalid DELETE LINES range')

    if has_old:
        old = blocks.get('OLD')
        if old is None:
            errors.append('DELETE block mode requires BEGIN_OLD / END_OLD')
        elif old == '':
            errors.append('DELETE OLD block must not be empty')

        if 'OCCURRENCE' in directives:
            n = _as_int(directives.get('OCCURRENCE'), 0)
            if n < 1:
                errors.append('DELETE OCCURRENCE must be an integer >= 1')

    return errors


def _replace_range_with_empty(before, start, end):
    lines = before.splitlines(True)
    total = len(lines)

    if end > total:
        return None, 'LINES out of range: file has %d lines' % total

    out = lines[:start - 1] + lines[end:]

    if before and not before.endswith('\n') and out:
        out[-1] = out[-1].rstrip('\n')

    return ''.join(out), None


def _execute_file_delete(ctx, target, result):
    from forge.core.file_safety import read_text_exact

    root, abs_path, err = safe_target(ctx, target)
    if err:
        result['status'] = 'FAILED_INVALID_PATH'
        result['message'] = err
        return

    if not os.path.exists(abs_path):
        result['status'] = 'FAILED_NOT_FOUND'
        result['message'] = 'File not found: ' + target
        return

    if not os.path.isfile(abs_path):
        result['status'] = 'FAILED_IO'
        result['message'] = 'Target exists but is not a file: ' + target
        return

    # Keep the exact original, text or binary, so REVERT can restore it.
    from forge.core.file_safety import deletion_change, load_for_overwrite

    source = load_for_overwrite(ctx, abs_path)
    os.remove(abs_path)

    target_root, target_rel = split_root_prefix(target)
    touched = deletion_change(target_rel, source, root=target_root or '')
    record_touched(ctx, result, touched)

    result['status'] = 'APPLIED'
    result['message'] = 'Deleted file: ' + target
    result['preview'] = 'DELETE %s\nmode: file' % target
    result['file'] = target
    result['data'] = {'path': target, 'mode': 'file', 'deleted': True}


def _execute_lines_delete(ctx, target, parsed_op, result):
    root, abs_path, err = safe_target(ctx, target)
    if err:
        result['status'] = 'FAILED_INVALID_PATH'
        result['message'] = err
        return

    if not os.path.isfile(abs_path):
        result['status'] = 'FAILED_NOT_FOUND'
        result['message'] = 'File not found: ' + target
        return

    from forge.core.file_safety import NotTextFile, load_for_edit

    try:
        source = load_for_edit(abs_path)
    except NotTextFile as e:
        result['status'] = 'FAILED_IO'
        result['message'] = str(e)
        return
    before = source['text']
    start, end = _parse_lines((parsed_op.get('directives') or {}).get('LINES'))
    after, err = _replace_range_with_empty(before, start, end)
    if err:
        # The bundle was well formed; the file does not have those lines now.
        result['status'] = 'FAILED_NOT_FOUND'
        result['message'] = err
        return

    from forge.core.file_safety import CompileBlocked, commit_edit, edit_change

    try:
        written = commit_edit(source, after)
    except CompileBlocked as e:
        result['status'] = 'FAILED_COMPILE'
        result['message'] = (
            'Delete refused: result would not %s. Line %s: %s. '
            'File untouched.' % (e.verb, e.lineno, e.msg)
        )
        return
    except OSError as e:
        result['status'] = 'FAILED_IO'
        result['message'] = 'Could not write file: %s. File untouched.' % e
        return

    target_root, target_rel = split_root_prefix(target)
    touched = edit_change(target_rel, source, written, root=target_root or '')
    record_touched(ctx, result, touched)

    result['status'] = 'APPLIED'
    result['message'] = 'Deleted lines %d-%d in %s' % (start, end, target)
    result['preview'] = 'DELETE %s\nmode: lines\nLINES: %d-%d' % (target, start, end)
    result['file'] = target
    result['data'] = {'path': target, 'mode': 'lines', 'start': start, 'end': end}


def _execute_block_delete(ctx, target, parsed_op, result):
    root, abs_path, err = safe_target(ctx, target)
    if err:
        result['status'] = 'FAILED_INVALID_PATH'
        result['message'] = err
        return

    if not os.path.isfile(abs_path):
        result['status'] = 'FAILED_NOT_FOUND'
        result['message'] = 'File not found: ' + target
        return

    directives = parsed_op.get('directives') or {}
    blocks = parsed_op.get('blocks') or {}
    old = blocks.get('OLD')

    from forge.core.file_safety import NotTextFile, load_for_edit

    try:
        source = load_for_edit(abs_path)
    except NotTextFile as e:
        result['status'] = 'FAILED_IO'
        result['message'] = str(e)
        return
    before = source['text']
    count = before.count(old)

    if count == 0:
        from forge.core.near_match import describe_closest
        result['status'] = 'FAILED_NOT_FOUND'
        result['message'] = (
            'OLD block matched 0 times\n' + describe_closest(before, old)
        )
        return

    delete_all = _parse_bool(directives.get('ALL'))
    occurrence = _as_int(directives.get('OCCURRENCE'), 1)

    if delete_all:
        after = before.replace(old, '')
        deleted = count
    else:
        if occurrence > count:
            result['status'] = 'FAILED_NOT_FOUND'
            result['message'] = 'OCCURRENCE %d out of range; OLD block matched %d times' % (occurrence, count)
            return

        if count > 1 and 'OCCURRENCE' not in directives:
            result['status'] = 'FAILED_AMBIGUOUS'
            from forge.core.near_match import describe_matches
            result['message'] = (
                'OLD block matched %d times; use OCCURRENCE: N or ALL: yes\n' % count
                + describe_matches(before, old)
            )
            return

        parts = before.split(old)
        after = old.join(parts[:occurrence]) + old.join(parts[occurrence:])
        deleted = 1

    from forge.core.file_safety import CompileBlocked, commit_edit, edit_change

    try:
        written = commit_edit(source, after)
    except CompileBlocked as e:
        result['status'] = 'FAILED_COMPILE'
        result['message'] = (
            'Delete refused: result would not %s. Line %s: %s. '
            'File untouched.' % (e.verb, e.lineno, e.msg)
        )
        return
    except OSError as e:
        result['status'] = 'FAILED_IO'
        result['message'] = 'Could not write file: %s. File untouched.' % e
        return

    target_root, target_rel = split_root_prefix(target)
    touched = edit_change(target_rel, source, written, root=target_root or '')
    record_touched(ctx, result, touched)

    result['status'] = 'APPLIED'
    result['message'] = 'Deleted %d block(s) in %s' % (deleted, target)
    result['preview'] = 'DELETE %s\nmode: block\nblocks deleted: %d' % (target, deleted)
    result['file'] = target
    result['data'] = {'path': target, 'mode': 'block', 'deleted': deleted, 'matches': count}


def _other_code_on_its_lines(text, resolved):
    """Return other code sharing the definition's first or last line, or ''.

    Deleting whole lines is only safe when the definition owns them. A
    trailing comment belongs to the definition and goes with it.
    """
    start_offset = resolved.get('start_offset')
    end_offset = resolved.get('end_offset')
    if start_offset is None or end_offset is None:
        return ''

    line_start = text.rfind('\n', 0, start_offset) + 1
    before_it = text[line_start:start_offset].strip()

    line_end = text.find('\n', end_offset)
    if line_end < 0:
        line_end = len(text)
    after_it = text[end_offset:line_end].strip()
    if after_it.startswith('#'):
        after_it = ''

    return before_it or after_it


def _first_line_to_cut(lines, first_line):
    """Return the line to cut from.

    The blank lines directly above the definition go with it, so the
    spacing below it is left for whatever now follows the code above.
    """
    cut_from = first_line
    while cut_from > 1 and not lines[cut_from - 2].strip():
        cut_from -= 1
    return cut_from


def _execute_target_delete(ctx, target, result):
    """Delete one whole Python definition named by path::Target.

    The definition's own lines go, decorators included, with the blank
    lines directly above it. A comment block directly above is not part
    of the definition and stays. The result is compile-checked before it
    is written, so deleting the only statement in a body is refused.
    """
    from forge.core.ast_tools import resolve_ast_target
    from forge.core.file_safety import (
        CompileBlocked, NotTextFile, commit_edit, edit_change, load_for_edit,
    )

    file_target, _separator, ast_target = target.partition('::')

    root, file_abs, err = safe_target(ctx, file_target)
    if err:
        result['status'] = 'FAILED_INVALID_PATH'
        result['message'] = err
        return

    try:
        file_ref = os.path.relpath(file_abs, root)
    except Exception:
        file_ref = split_root_prefix(file_target)[1]

    resolved = resolve_ast_target(root, file_ref + '::' + ast_target)
    if not resolved or not resolved.get('ok'):
        result['status'] = (resolved or {}).get('code') or 'FAILED_NOT_FOUND'
        result['message'] = (
            (resolved or {}).get('error') or ('Target not found: ' + target)
        )
        return

    try:
        source = load_for_edit(resolved.get('file_abs'))
    except NotTextFile as e:
        result['status'] = 'FAILED_IO'
        result['message'] = str(e)
        return
    before = source['text']

    other_code = _other_code_on_its_lines(before, resolved)
    if other_code:
        result['status'] = 'FAILED_UNSUPPORTED'
        result['message'] = (
            'Target shares a line with other code (%s), so its whole lines '
            'cannot be removed. Delete it with an exact BEGIN_OLD block '
            'instead. File untouched.' % other_code
        )
        return

    first_line = int(resolved.get('first_line') or resolved.get('start') or 1)
    last_line = int(resolved.get('end') or first_line)
    cut_from = _first_line_to_cut(before.splitlines(), first_line)

    after, err = _replace_range_with_empty(before, cut_from, last_line)
    if err:
        result['status'] = 'FAILED_NOT_FOUND'
        result['message'] = err
        return

    try:
        written = commit_edit(source, after)
    except CompileBlocked as e:
        result['status'] = 'FAILED_COMPILE'
        result['message'] = (
            'Delete refused: result would not %s. Line %s: %s. '
            'File untouched.' % (e.verb, e.lineno, e.msg)
        )
        return
    except OSError as e:
        result['status'] = 'FAILED_IO'
        result['message'] = 'Could not write file: %s. File untouched.' % e
        return

    target_root, target_rel = split_root_prefix(file_target)
    touched = edit_change(target_rel, source, written, root=target_root or '')
    record_touched(ctx, result, touched)

    kind = resolved.get('kind') or 'definition'
    result['status'] = 'APPLIED'
    result['message'] = 'Deleted %s lines %d-%d' % (target, cut_from, last_line)
    result['preview'] = (
        'DELETE %s\nmode: ast\nkind: %s\nlines: %d-%d'
        % (target, kind, cut_from, last_line)
    )
    result['file'] = file_target
    result['data'] = {
        'path': file_target,
        'mode': 'ast',
        'target': ast_target,
        'kind': kind,
        'start': cut_from,
        'end': last_line,
    }


def execute(ctx, parsed_op, result):
    target = (parsed_op.get('target') or '').strip()
    directives = parsed_op.get('directives') or {}

    if '::' in target:
        _execute_target_delete(ctx, target, result)
    elif 'LINES' in directives:
        _execute_lines_delete(ctx, target, parsed_op, result)
    elif _has_old_block(parsed_op):
        _execute_block_delete(ctx, target, parsed_op, result)
    else:
        _execute_file_delete(ctx, target, result)

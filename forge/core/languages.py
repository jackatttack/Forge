"""Optional language adapters: what Forge knows about files beyond Python.

Role: contracts, run · Part of: forge/core

Python is built in. Any other file type is taught by a language adapter: a
module named in forge.json's "languages" list, imported the first time a
file of its type is touched. Forge never needs one. With none configured,
or one that fails to import, Forge behaves exactly as before and
problems() says why.

A language module provides:

    NAME                 'JavaScript'
    EXTENSIONS           ('.js', '.mjs')   lower case, with the dot
    check(text, path)    optional: None when text parses, else
                         {'line', 'column', 'message'}, counted from 1
    outline(text, path)  optional: top-level items, each
                         {'name', 'kind', 'parent', 'start_line',
                          'end_line', 'start', 'end'}; start and end are
                         Python str offsets (text[start:end] is the item)

Core uses check as a syntax gate before a write, beside Python's compile
check and skipped the same way (ALLOW_BROKEN). Only new breakage is
refused: a file that did not parse before the edit is not checked. outline
gives path::name targets to READ, REPLACE, INSERT and DELETE.

An adapter that raises is reported in problems(), never fatal: the edit
goes ahead unchecked rather than Forge breaking (a design choice,
2026-12-07).
"""
import importlib
import os
from typing import Any, Dict, List, Optional

_configured: Optional[List[str]] = None   # dotted names; None until configure() or first use
_loaded: Optional[Dict[str, Any]] = None      # {extension: language module}
_problems: List[str] = []                 # one line per adapter problem, newest last


# ---- Configuration ----------------------------------------------------------------

def configure(names):
    """Use these dotted module names; nothing is imported until needed."""
    global _configured, _loaded
    _configured = [str(name).strip() for name in (names or []) if str(name).strip()]
    _loaded = None
    del _problems[:]


def reset():
    """Forget everything: the next use reads forge.json again (tests)."""
    global _configured, _loaded
    _configured = None
    _loaded = None
    del _problems[:]


def register(module):
    """Add a language module directly, beside any configured ones."""
    table = _ensure()
    for extension in tuple(getattr(module, 'EXTENSIONS', ())):
        table[str(extension).lower()] = module


def _configured_names():
    if _configured is not None:
        return _configured
    try:
        from forge.core.config import load_config
        from forge.standard import default_forge_home

        return list(load_config(default_forge_home()).get('languages') or [])
    except Exception as error:
        _problems.append('could not read the languages setting: %s: %s' % (type(error).__name__, error))
        return []


def _ensure():
    global _loaded
    if _loaded is not None:
        return _loaded
    table = {}
    for name in _configured_names():
        try:
            module = importlib.import_module(name)
            extensions = tuple(getattr(module, 'EXTENSIONS'))
        except Exception as error:
            _problems.append('language %r could not be loaded: %s: %s' % (name, type(error).__name__, error))
            continue
        for extension in extensions:
            table.setdefault(str(extension).lower(), module)
    _loaded = table
    return table


# ---- Looking a file up ------------------------------------------------------------

def for_path(path):
    """The language module for path's file type, or None (always None for .py)."""
    extension = os.path.splitext(str(path or ''))[1].lower()
    if not extension or extension == '.py':
        return None
    return _ensure().get(extension)


def outlines(path):
    """True when a language can give path::name targets for this file."""
    language = for_path(path)
    return language is not None and callable(getattr(language, 'outline', None))


def problems():
    """Adapter problems so far, one line each."""
    _ensure()
    return list(_problems)


def _name(language):
    return str(getattr(language, 'NAME', '') or getattr(language, '__name__', 'its language'))


# ---- The syntax gate --------------------------------------------------------------

def check(path, text, before=None):
    """None, or (line, message) when the edit would leave path unparseable.

    before is the file's text before the edit: when that did not parse
    either, the edit is let through, so only new breakage is refused.
    """
    language = for_path(path)
    if language is None or not callable(getattr(language, 'check', None)):
        return None
    try:
        if before is not None and language.check(before, str(path)):
            return None
        error = language.check(text or '', str(path))
    except Exception as failure:
        _problems.append('%s check failed on %s: %s: %s'
                         % (_name(language), path, type(failure).__name__, failure))
        return None
    if not error:
        return None
    message = '%s (column %s, checked as %s)' % (
        error.get('message') or 'does not parse', error.get('column', '?'), _name(language))
    return int(error.get('line') or 1), message


# ---- Outlines for READ TARGETS: yes -------------------------------------------

def leading_comment(lines, start_line):
    """The comment just above an item, as one line: the first line of a run
    of // comments, or the first words of a /* ... */ block; '' if none."""
    index = start_line - 2
    if index < 0 or index >= len(lines):
        return ''
    above = lines[index].strip()
    if above.startswith('//'):
        first = index
        while first > 0 and lines[first - 1].strip().startswith('//'):
            first -= 1
        return lines[first].strip().lstrip('/').strip()
    if above.endswith('*/'):
        first = index
        while first > 0 and '/*' not in lines[first]:
            first -= 1
        for line in lines[first:index + 1]:
            text = line.strip().lstrip('/*').rstrip('*/').strip()
            if text:
                return text
    return ''


def target_rows(file_abs, rel, text):
    """(rows, error) for READ TARGETS: yes on a file a language outlines,
    in list_targets' shape: target, start, end, range, doc, indent."""
    language = for_path(file_abs)
    if language is None:
        return None, 'No language outlines %s' % rel
    try:
        items = list(language.outline(text, str(file_abs)) or [])
    except Exception as error:
        return None, '%s does not parse: %s' % (rel, error)

    lines = text.split('\n')
    rows = []
    for item in items:
        parent = item.get('parent')
        name = str(item.get('name'))
        kind = item.get('kind') or ''
        if parent:
            target = '%s::%s.%s' % (rel, parent, name)
        elif kind == 'class':
            target = '%s::%s.*' % (rel, name)
        elif kind == 'variable':
            target = '%s::@%s' % (rel, name)
        else:
            target = '%s::%s' % (rel, name)
        start, end = int(item['start_line']), int(item['end_line'])
        rows.append({
            'target': target,
            'start': start,
            'end': end,
            'range': '[%d]' % start if start == end else '[%d-%d]' % (start, end),
            'doc': leading_comment(lines, start),
            'indent': 1 if parent else 0,
            'kind': kind,
        })
    return rows, None
# ---- Targets ----------------------------------------------------------------------

def resolve_target(file_abs, file_ref, text, class_name, target_name):
    """resolve_ast_target's answer for a file a language outlines.

    name           a top-level item
    Class.member   a member of a class; when no class has it, the whole
                   dotted name as one top-level item (window.ideJump)
    Class.*        the whole class
    @name          the same as name (Python's spelling for assignments)
    """
    language = for_path(file_abs)
    shown = '%s::%s' % (file_ref, (class_name + '.' if class_name else '') + str(target_name or ''))
    if language is None:
        return {'ok': False, 'error': 'No language outlines %s' % file_ref}
    try:
        items = list(language.outline(text, str(file_abs)) or [])
    except Exception as error:
        return {'ok': False, 'error': '%s does not parse, so it has no targets: %s' % (file_ref, error)}

    wanted = str(target_name or '').lstrip('@')
    top = [item for item in items if not item.get('parent')]
    if class_name and wanted == '*':
        matches = [item for item in top if item.get('name') == class_name]
    elif class_name:
        matches = [item for item in items
                   if item.get('parent') == class_name and item.get('name') == wanted]
        if not matches:
            matches = [item for item in top if item.get('name') == class_name + '.' + wanted]
    else:
        matches = [item for item in top if item.get('name') == wanted]

    if not matches:
        names = sorted({str(item.get('name')) for item in top})
        return {'ok': False, 'error': 'Target not found: %s. Top-level names: %s'
                % (shown, ', '.join(names[:15]) or 'none')}
    if len(matches) > 1:
        lines = ', '.join(str(item.get('start_line')) for item in matches)
        return {'ok': False, 'code': 'FAILED_AMBIGUOUS',
                'error': 'Ambiguous target: %s matched %d items (lines %s). '
                         'Disambiguate the source or target a unique name.'
                         % (shown, len(matches), lines)}

    item = matches[0]
    return {
        'ok': True,
        'file_abs': file_abs,
        'file_ref': file_ref,
        'class_name': class_name,
        'target_name': target_name,
        'kind': item.get('kind') or 'item',
        'start': int(item['start_line']),
        'end': int(item['end_line']),
        'first_line': int(item['start_line']),
        'start_offset': int(item['start']),
        'end_offset': int(item['end']),
        'source_text': text,
        'language': _name(language),
    }
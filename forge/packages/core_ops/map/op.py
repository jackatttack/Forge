"""
MAP core op.

Role: gather · Part of: forge/ops/map

Show structure, not full contents.

MAP is READ's cousin:
- READ shows content.
- SEARCH finds matches.
- MAP shows shape and useful next inspection targets.
"""

import ast
import os

from forge.core.file_safety import safe_target, read_text
from forge.core.symbol_index import render_symbol_index


SPEC = {
    'name': 'MAP',
    'target_kind': 'path',
    'body_mode': 'forbidden',
    'allowed_directives': set(['MODE', 'DEPTH', 'LIMIT', 'DOCS', 'GLOB', 'KEY']),
    'required_directives': set(),
}


# Folders and files that directory maps and symbol indexes never show.
# One list, so both views always agree about what counts as noise.
NOISE_DIR_NAMES = frozenset([
    '.git', '__pycache__', '.pytest_cache', '.mypy_cache',
    'patch_runs', 'script_snapshots', 'build', 'dist',
    'node_modules', '.venv', 'venv',
    'site-packages', 'site-packages-2', 'site-packages-3',
    'artifacts', 'snapshots',
])
NOISE_FILE_NAMES = frozenset(['.DS_Store', 'crash_log.txt', 'crash_trail.json'])

# Data folders a directory map folds into its "filtered" note: caches,
# thumbnails and backups can hold thousands of files and no code. Mapping a
# path inside one of them shows everything. Symbol indexes are unaffected.
DATA_DIR_NAMES = frozenset(['cache', 'caches', 'thumbs', 'thumbnails', 'previews', 'backups'])

# How many filtered names a directory note spells out before "+N".
FILTERED_NAMES_SHOWN = 4


HELP = {
    'summary': 'Map project, directory, Python-file structure, and opt-in code relationships without dumping full contents.',
    'brief': (
        'MODE: symbols indexes every Python file under a directory '
        '(GLOB names, KEY: id shows a value per file) · MODE: relationships '
        'shows who imports a file · DEPTH 0-5 · LIMIT default 80.'
    ),
    'minimal_example': [
        'MAP forge',
        '',
        'MAP forge',
        'DEPTH: 2',
        '',
        'MAP forge/forge/core/runner.py',
        '',
        'MAP forge/forge/core/runner.py',
        'MODE: imports',
        '',
        'MAP forge/forge/core/runner.py',
        'MODE: targets',
        '',
        'MAP forge/forge/core/runner.py',
        'MODE: relationships',
        '',
        'MAP projects/example',
        'MODE: symbols',
        '',
        'MAP projects/example',
        'MODE: symbols',
        'GLOB: *_family.py',
        'KEY: id',
    ],
    'directives': {
        'DEPTH': (
            'Directory expansion depth from 0 to 5; default 1. '
            'Zero lists immediate children; each increment expands one level.'
        ),
        'DOCS': (
            'Include documentation hints in file maps; default yes. '
            'Directory maps list names only.'
        ),
        'LIMIT': (
            'Maximum listed entries; default 80. Directory maps prioritise '
            'root entries, then share remaining space across folders. '
            'Headers and the root row are outside this budget.'
        ),
        'MODE': (
            'Choose auto, targets, imports, relationships, or symbols. '
            'symbols lists every Python file under a directory with its '
            'top-level classes and functions.'
        ),
        'GLOB': (
            'With MODE: symbols, comma-separated file-name patterns such as '
            '*_family.py; names only, case-insensitive.'
        ),
        'KEY': (
            'With MODE: symbols, show each file\'s values for this name, '
            'from assignments (id = ...) and keyword arguments (Info(id=...)).'
        ),
    },
    'common_failures': [
        'Missing target path.',
        'Using MAP when full source content is needed. Use READ for contents.',
        'Expecting MAP to search for arbitrary text. Use SEARCH for locating matches.',
        'Expecting MODE: relationships to prove dynamic Python dispatch. It reports statically resolved relationships only.',
    ],
    'safe_usage': [
        'Use MAP before broad READ on unfamiliar projects.',
        'Use MAP on directories for navigation and package shape.',
        'Use MAP on Python files for imports and READ-ready targets.',
        'Use MODE: imports for dependency-focused view (suppresses targets).',
        'Use MODE: targets for target-focused view (suppresses imports).',
        'Use MODE: relationships on a Python file for reverse imports and statically resolved external callers.',
        'Use MODE: symbols on a Python directory to find which file defines what.',
        'To find who imports a module, MAP that file with MODE: relationships.',
        'Use SEARCH when looking for a specific symbol or phrase.',
    ],
    'related_ops': ['READ', 'SEARCH'],
}


HINTS = {
    '_max_hints': 1,
    'target': {
        'message': 'MAP needs a path target.',
        'why': 'MAP describes the structure or relationships of a file or directory.',
        'example': [
            'MAP forge',
            '',
            'MAP forge/forge/core/runner.py',
        ],
        'next': [
            'Use MAP on a directory for a project overview.',
            'Use MAP on a Python file for imports, targets, or relationships.',
        ],
    },
    'mode': {
        'message': 'MAP MODE must be auto, targets, imports, relationships, or symbols.',
        'why': 'MAP has a small set of focused structural views.',
        'example': [
            'MAP forge/forge/core/runner.py',
            'MODE: imports',
            '',
            'MAP forge/forge/core/runner.py',
            'MODE: targets',
            '',
            'MAP forge/forge/core/runner.py',
            'MODE: relationships',
        ],
        'next': ['Use MODE: auto unless you need a focused view.'],
    },
}


_STDLIBISH = set([
    'abc', 'argparse', 'ast', 'base64', 'binascii', 'bisect',
    'collections', 'concurrent', 'configparser', 'contextlib', 'copy', 'csv',
    'dataclasses', 'datetime', 'decimal', 'difflib', 'enum',
    'fractions', 'functools', 'glob',
    'hashlib', 'heapq', 'html', 'http',
    'importlib', 'inspect', 'io', 'itertools',
    'json', 'logging',
    'math', 'mimetypes', 'multiprocessing',
    'operator', 'os',
    'pathlib', 'pickle', 'platform', 'plistlib', 'pprint',
    'queue', 'random', 're',
    'secrets', 'shlex', 'shutil', 'signal', 'socket', 'sqlite3',
    'statistics', 'string', 'struct', 'subprocess', 'sys',
    'tempfile', 'textwrap', 'threading', 'time', 'timeit', 'token', 'tokenize',
    'traceback', 'types', 'typing',
    'unicodedata', 'unittest', 'urllib', 'uuid',
    'warnings', 'weakref',
    'xml', 'zipfile', 'zlib',
])


def _as_int(value, default):
    try:
        return int(str(value).strip())
    except Exception:
        return default


def _truthy(value, default=True):
    text = str(value if value is not None else '').strip().lower()
    if not text:
        return bool(default)
    return text in ('1', 'yes', 'y', 'true', 'on')


def _mode(parsed_op):
    directives = parsed_op.get('directives') or {}
    return str(directives.get('MODE') or 'auto').strip().lower() or 'auto'

def _preview_sections(lines):
    data = {
        'fields': {},
        'sections': {},
        'map_target': '',
        'map_type': '',
    }

    current = None

    for raw in list(lines or []):
        line = str(raw or '').rstrip()
        stripped = line.strip()

        if not stripped:
            continue

        if stripped.startswith('MAP '):
            data['map_target'] = stripped[4:].strip()
            current = None
            continue

        if stripped.startswith('TYPE='):
            data['map_type'] = stripped.split('=', 1)[1].strip()
            current = None
            continue

        if stripped.endswith(':') and not stripped.startswith('-'):
            current = stripped[:-1]
            data['sections'].setdefault(current, [])
            continue

        if current:
            data['sections'].setdefault(current, []).append(line)
            continue

        if ':' in stripped:
            key, value = stripped.split(':', 1)
            data['fields'][key.strip().lower()] = value.strip()

    return data


def _section_rows(map_data, name):
    return list(((map_data or {}).get('sections') or {}).get(name) or [])


def _command_rows(map_data):
    rows = []
    for name in (
        'Suggested next reads',
        'Suggested dependency maps',
        'Suggested next steps',
    ):
        for row in _section_rows(map_data, name):
            text = str(row or '').strip()
            if text.startswith('- '):
                text = text[2:].strip()
            if text:
                rows.append(text)
    return rows


def _local_dependency_rows(map_data):
    rows = []
    for row in _section_rows(map_data, 'Suggested dependency maps'):
        text = str(row or '').strip()
        if text.startswith('- MAP '):
            rows.append(text[6:].strip())
    return rows


def _target_rows_from_preview(map_data):
    return _section_rows(map_data, 'Targets') + _section_rows(map_data, 'Target highlights')


def _import_rows_from_preview(map_data):
    return _section_rows(map_data, 'Imports') + _section_rows(map_data, 'Import summary')


def _shape_summary(map_data):
    fields = (map_data or {}).get('fields') or {}
    summary = {}
    for key in ('files', 'dirs', 'python files', 'lines', 'imports', 'targets'):
        value = fields.get(key)
        if value is None:
            continue
        try:
            summary[key.replace(' ', '_')] = int(str(value).strip())
        except Exception:
            summary[key.replace(' ', '_')] = value
    return summary

def _agent_commands(map_data):
    commands = _command_rows(map_data)
    reads = []
    maps = []
    seen_reads = set()
    seen_maps = set()

    for cmd in commands:
        text = str(cmd or '').strip()
        if text.startswith('READ ') and text not in seen_reads:
            reads.append(text)
            seen_reads.add(text)
        elif text.startswith('MAP ') and text not in seen_maps:
            maps.append(text)
            seen_maps.add(text)

    return reads, maps


def _role_from_path(target, kind, map_data):
    target = str(target or '').replace('\\', '/')
    lower = target.lower()
    kind = str(kind or '').strip().lower()
    sections = (map_data or {}).get('sections') or {}
    fields = (map_data or {}).get('fields') or {}

    if kind == 'directory':
        if '/core_ops/' in lower or '/custom_ops/' in lower:
            return 'op_package'
        if lower.endswith('/docs') or '/docs/' in lower:
            return 'docs'
        if 'smoke' in lower or 'test' in lower:
            return 'smokes'
        if lower.startswith('archive/') or '/archive/' in lower:
            return 'archive_reference'
        if lower.startswith('projects/') and lower.count('/') <= 1:
            return 'project_root'
        return 'directory'

    name = target.rsplit('/', 1)[-1]

    if name in ('op.py', 'manifest.py') and ('/core_ops/' in lower or '/custom_ops/' in lower):
        return 'op_file'
    if name == 'pages.py' and ('/core_ops/' in lower or '/custom_ops/' in lower):
        return 'surface_page'
    if 'renderer' in lower or '/render/' in lower:
        return 'renderer'
    if '/components/' in lower or '/component' in lower:
        return 'component'
    if 'smoke' in lower or 'test_' in lower or lower.endswith('_test.py'):
        return 'smoke'
    if name in ('entry.py', 'main.py', 'launcher.py') or name.startswith('run_'):
        return 'launcher'
    if name.upper() in ('README.TXT', 'README.MD', 'HANDOFF.TXT', 'PROJECT_CONTROL.TXT', 'ROADMAP.TXT'):
        return 'project_doc'
    if kind == 'python-file':
        target_rows = sections.get('Targets') or sections.get('Target highlights') or []
        joined = '\n'.join(str(x) for x in target_rows)
        if 'render_' in joined or '_render' in joined:
            return 'renderer_like_python'
        if 'execute' in joined and 'SPEC' in joined:
            return 'op_like_python'
        return 'python_file'

    if str(fields.get('path') or '').lower().endswith(('.txt', '.md', '.rst')):
        return 'doc_file'

    return kind or 'unknown'


def _agent_warnings(target, kind, map_data):
    warnings = []
    target = str(target or '').replace('\\', '/')
    lower = target.lower()
    fields = (map_data or {}).get('fields') or {}
    sections = (map_data or {}).get('sections') or {}

    parts = set(
        part
        for part in lower.strip('/').split('/')
        if part
    )

    if parts.intersection({
        'archive',
        'archives',
        'archived',
        'backup',
        'backups',
    }):
        warnings.append(
            'archive/backup-looking path'
        )

    if parts.intersection({
        'test',
        'tests',
        'testing',
        'fixture',
        'fixtures',
    }):
        warnings.append(
            'test/fixture-looking path'
        )

    if parts.intersection({
        'generated',
        'vendor',
        'vendored',
        'third_party',
        'third-party',
    }):
        warnings.append(
            'generated/vendor-looking path'
        )
    if fields.get('scale'):
        warnings.append(str(fields.get('scale')))
    if kind == 'python-file' and not sections.get('Suggested next reads'):
        warnings.append('no suggested target reads found')

    return warnings


def _agent_data(target, kind, map_data):
    reads, maps = _agent_commands(map_data)
    warnings = _agent_warnings(target, kind, map_data)
    fields = (map_data or {}).get('fields') or {}

    return {
        'role': _role_from_path(target, kind, map_data),
        'suggested_reads': reads,
        'suggested_maps': maps,
        'large_file': bool(fields.get('scale')),
        'warnings': warnings,
    }


def _relationship_scope(root, abs_path):
    """
    Choose a bounded project scope for relationship indexing.

    Prefer the nearest ancestor that looks like an actual project root. This
    works for ordinary repositories and nested projects/monorepos without
    knowing anything about a particular workspace layout.

    If no project marker exists, fall back to the containing directory.
    """
    root_abs = os.path.abspath(
        root
    )

    path_abs = os.path.abspath(
        abs_path
    )

    if os.path.isdir(
        path_abs
    ):
        current = path_abs
    else:
        current = os.path.dirname(
            path_abs
        )

    markers = {
        'pyproject.toml',
        'setup.py',
        'setup.cfg',
        'requirements.txt',
        'package.json',
        'cargo.toml',
        'go.mod',
        'gemfile',
        'composer.json',
        'readme',
        'readme.md',
        'readme.txt',
        '.git',
    }

    while True:
        try:
            names = set(
                name.lower()
                for name in os.listdir(
                    current
                )
            )
        except Exception:
            names = set()

        if names.intersection(
            markers
        ):
            scope = os.path.relpath(
                current,
                root_abs,
            ).replace(
                os.sep,
                '/',
            )

            return (
                '.'
                if scope == '.'
                else scope
            )

        if current == root_abs:
            break

        parent = os.path.dirname(
            current
        )

        if (
            parent == current
            or not (
                parent == root_abs
                or parent.startswith(
                    root_abs
                    + os.sep
                )
            )
        ):
            break

        current = parent

    rel = _rel(
        root_abs,
        abs_path,
    ).replace(
        os.sep,
        '/',
    )

    parent = os.path.dirname(
        rel
    ).replace(
        os.sep,
        '/',
    )

    return parent or '.'


def _render_python_relationships(root, abs_path, target, limit):
    """
    Render opt-in whole-project relationships for one Python file.

    Import codegraph lazily so normal MAP modes remain independent from the
    relationship engine.
    """
    from forge.core.codegraph import (
        build_index,
        callers,
        reverse_imports,
        summary,
    )

    rel = _rel(root, abs_path)
    scope = _relationship_scope(root, abs_path)
    index = build_index(root, scope)
    info = summary(index)

    definitions = [
        row
        for row in index.get('definitions') or []
        if row.get('path') == rel
    ]

    reverse_rows = reverse_imports(index, rel)

    lines = [
        'MAP %s' % target,
        'TYPE=python-relationships',
        'path: ' + rel,
        'graph scope: ' + scope,
        'indexed files: %d' % info.get('files', 0),
        'definitions: %d' % len(definitions),
        'reverse imports: %d' % len(reverse_rows),
        'graph errors: %d' % info.get('errors', 0),
    ]

    lines.append('')
    lines.append('Reverse imports:')

    if reverse_rows:
        for row in reverse_rows[:limit]:
            lines.append(
                '- %s:%s · %s'
                % (
                    row.get('path') or '?',
                    row.get('line') or 0,
                    row.get('scope') or '',
                )
            )

        if len(reverse_rows) > limit:
            lines.append(
                '- ... %d more reverse import(s)'
                % (len(reverse_rows) - limit)
            )
    else:
        lines.append('- none found')

    relationship_rows = []

    for definition in definitions:
        target_ref = definition.get('target') or ''

        if not target_ref:
            continue

        caller_rows = [
            row
            for row in callers(index, target_ref)
            if row.get('path') != rel
        ]

        if not caller_rows:
            continue

        caller_files = sorted(set(
            row.get('path') or ''
            for row in caller_rows
            if row.get('path')
        ))

        relationship_rows.append({
            'target': target_ref,
            'kind': definition.get('kind') or '',
            'name': definition.get('name') or '',
            'calls': len(caller_rows),
            'files': caller_files,
        })

    relationship_rows.sort(
        key=lambda row: (
            -int(row.get('calls') or 0),
            row.get('name') or '',
        )
    )

    lines.append('')
    lines.append('Resolved external callers:')

    if relationship_rows:
        for row in relationship_rows[:limit]:
            files = row.get('files') or []
            preview = ', '.join(files[:4])

            if len(files) > 4:
                preview += ', +%d more' % (len(files) - 4)

            lines.append(
                '- %s · %s · %d resolved call(s) across %d file(s)'
                % (
                    row.get('kind') or '?',
                    row.get('target') or row.get('name') or '?',
                    row.get('calls') or 0,
                    len(files),
                )
            )

            if preview:
                lines.append('  - ' + preview)

        if len(relationship_rows) > limit:
            lines.append(
                '- ... %d more externally referenced definition(s)'
                % (len(relationship_rows) - limit)
            )
    else:
        lines.append('- none found')

    lines.append('')
    lines.append(
        'note: relationships are statically resolved; '
        'dynamic dispatch and runtime-generated imports may not be visible.'
    )

    return lines


def _globs(directives):
    """Read the GLOB directive as a list of file-name patterns."""
    return [
        part.strip()
        for part in str((directives or {}).get('GLOB') or '').split(',')
        if part.strip()
    ]


EFFECT = 'read'


def validate(parsed_op):
    errors = []
    target = (parsed_op.get('target') or '').strip()
    if not target:
        errors.append('MAP requires a target path')

    mode = _mode(parsed_op)
    if mode not in ('auto', 'targets', 'imports', 'relationships', 'symbols'):
        errors.append(
            'MAP MODE must be auto, targets, imports, relationships, or symbols, got: '
            + mode
        )

    symbol_directives = parsed_op.get('directives') or {}
    globs = _globs(symbol_directives)
    key = str(symbol_directives.get('KEY') or '').strip()
    if (globs or key) and mode != 'symbols':
        errors.append('MAP GLOB and KEY work only with MODE: symbols')
    for glob in globs:
        if '/' in glob:
            errors.append('MAP GLOB matches file names only, so %r cannot contain /' % glob)
    if key and not key.isidentifier():
        errors.append('MAP KEY must be a Python name, got: %r' % key)

    directives = parsed_op.get('directives') or {}

    depth = _as_int(directives.get('DEPTH'), 1)
    if depth < 0:
        errors.append('MAP DEPTH must be >= 0')
    elif depth > 5:
        errors.append('MAP DEPTH must be <= 5')

    limit = _as_int(directives.get('LIMIT'), 80)
    if limit < 1:
        errors.append('MAP LIMIT must be >= 1')

    return errors


def _rel(root, path):
    try:
        return os.path.relpath(path, root)
    except Exception:
        return path


def _is_python(path):
    return os.path.splitext(path)[1].lower() == '.py'


def _first_meaningful_line(text):
    for line in (text or '').splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith('#'):
            stripped = stripped.lstrip('#').strip()
        if stripped:
            return stripped[:140]
    return ''


def _module_doc(tree):
    try:
        return (ast.get_docstring(tree) or '').strip().splitlines()[0].strip()
    except Exception:
        return ''


def _end_lineno(node):
    value = getattr(node, 'end_lineno', None)
    if value:
        return value

    best = getattr(node, 'lineno', 1)
    for child in ast.walk(node):
        n = getattr(child, 'lineno', None)
        if n and n > best:
            best = n
    return best


def _range_text(node):
    start = getattr(node, 'lineno', 1)
    end = _end_lineno(node)
    if start == end:
        return '[%d]' % start
    return '[%d-%d]' % (start, end)


def _first_doc(node):
    try:
        raw = ast.get_docstring(node) or ''
        for line in raw.splitlines():
            stripped = line.strip()
            if stripped:
                return stripped[:90]
    except Exception:
        pass
    return ''


def _assignment_names(node):
    names = []

    if isinstance(node, ast.Assign):
        targets = node.targets or []
    elif isinstance(node, ast.AnnAssign):
        targets = [getattr(node, 'target', None)]
    else:
        targets = []

    def collect(target):
        if isinstance(target, ast.Name):
            names.append(target.id)
        elif isinstance(target, (ast.Tuple, ast.List)):
            for item in target.elts or []:
                collect(item)

    for target in targets:
        collect(target)

    return names


def _import_rows(tree):
    rows = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names or []:
                if alias.name:
                    rows.append({
                        'module': alias.name,
                        'name': alias.name,
                        'line': getattr(node, 'lineno', 1),
                        'text': 'import ' + alias.name,
                    })

        elif isinstance(node, ast.ImportFrom):
            module = node.module or ''
            if getattr(node, 'level', 0):
                module = ('.' * int(node.level)) + module

            if module:
                rows.append({
                    'module': module,
                    'name': module,
                    'line': getattr(node, 'lineno', 1),
                    'text': 'from %s import ...' % module,
                })

            for alias in node.names or []:
                if module and alias.name:
                    full = module + '.' + alias.name
                else:
                    full = alias.name or module
                if full:
                    rows.append({
                        'module': module or full,
                        'name': full,
                        'line': getattr(node, 'lineno', 1),
                        'text': 'from %s import %s' % (module, alias.name),
                    })

    return rows


def _module_to_local_path(root, file_abs, module_name):
    module_name = str(module_name or '').strip()
    if not module_name or module_name.startswith('.'):
        return ''

    rel_parts = module_name.split('.')
    candidates = []

    def add_base(base):
        if not base:
            return
        candidates.append(os.path.join(base, *(rel_parts + ['__init__.py'])))
        candidates.append(os.path.join(base, *rel_parts) + '.py')

    # Project root first.
    add_base(root)

    # Then walk upward from the file's directory. This catches public Forge's
    # common shape where project_root is Documents but packages live under
    # Keep filesystem paths such as forge/core distinct from Python module names.
    current = os.path.dirname(os.path.abspath(file_abs))
    root_abs = os.path.abspath(root)
    seen = set()

    while current and current not in seen:
        seen.add(current)
        add_base(current)

        if current == root_abs:
            break

        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent

    for path in candidates:
        if os.path.isfile(path):
            return _rel(root, path)

    return ''


def _classify_import(root, file_abs, module_name):
    top = str(module_name or '').lstrip('.').split('.')[0]
    local = _module_to_local_path(root, file_abs, module_name)

    if local:
        return 'local', local
    if top in _STDLIBISH:
        return 'stdlib', ''
    if module_name.startswith('.'):
        return 'relative', ''
    return 'external', ''


def _target_rows(root, file_abs, rel, tree):
    rows = []

    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            target = '%s::%s.*' % (rel, node.name)
            rows.append({
                'kind': 'class',
                'name': node.name,
                'range': _range_text(node),
                'target': target,
                'doc': _first_doc(node),
                'indent': 0,
            })

            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    rows.append({
                        'kind': 'method',
                        'name': '%s.%s' % (node.name, item.name),
                        'range': _range_text(item),
                        'target': '%s::%s.%s' % (rel, node.name, item.name),
                        'doc': _first_doc(item),
                        'indent': 1,
                    })
                elif isinstance(item, (ast.Assign, ast.AnnAssign)):
                    for name in _assignment_names(item):
                        rows.append({
                            'kind': 'assignment',
                            'name': '%s.%s' % (node.name, name),
                            'range': _range_text(item),
                            'target': '%s::%s.@%s' % (rel, node.name, name),
                            'doc': '',
                            'indent': 1,
                        })

        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            rows.append({
                'kind': 'function',
                'name': node.name,
                'range': _range_text(node),
                'target': '%s::%s' % (rel, node.name),
                'doc': _first_doc(node),
                'indent': 0,
            })

        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            for name in _assignment_names(node):
                rows.append({
                    'kind': 'assignment',
                    'name': name,
                    'range': _range_text(node),
                    'target': '%s::@%s' % (rel, name),
                    'doc': '',
                    'indent': 0,
                })

    return rows


def _render_file_basic(root, abs_path, target, docs):
    rel = _rel(root, abs_path)
    try:
        text = read_text(abs_path)
    except Exception as e:
        return ['MAP %s' % target, 'TYPE=file', 'Could not read: %s: %s' % (type(e).__name__, e)]

    lines = [
        'MAP %s' % target,
        'TYPE=file',
        'path: ' + rel,
        'lines: %d' % len(text.splitlines()),
        'size: %d B' % len(text.encode('utf-8')),
    ]

    if docs:
        hint = _first_meaningful_line(text)
        if hint:
            lines.append('hint: ' + hint)

    lines.append('')
    lines.append('Suggested next reads:')
    lines.append('- READ %s' % rel)
    return lines


def _render_python_file(root, abs_path, target, mode, docs, limit):
    rel = _rel(root, abs_path)

    try:
        text = read_text(abs_path)
    except Exception as e:
        return ['MAP %s' % target, 'TYPE=python-file', 'Could not read: %s: %s' % (type(e).__name__, e)]

    source_lines = text.splitlines()

    try:
        tree = ast.parse(text)
    except SyntaxError as e:
        return [
            'MAP %s' % target,
            'TYPE=python-file',
            'path: ' + rel,
            'lines: %d' % len(source_lines),
            'syntax: SyntaxError: %s' % e,
            '',
            'Suggested next reads:',
            '- READ %s' % rel,
        ]

    imports = _import_rows(tree)
    targets = _target_rows(root, abs_path, rel, tree)

    line_count = len(source_lines)
    large_file = line_count > 700 or len(targets) > 35 or len(imports) > 40
    full_imports = mode == 'imports'
    full_targets = mode == 'targets'

    lines = [
        'MAP %s' % target,
        'TYPE=python-file',
        'path: ' + rel,
        'lines: %d' % line_count,
        'imports: %d' % len(imports),
        'targets: %d' % len(targets),
    ]

    if large_file:
        lines.append('scale: large file — compact structural summary')

    if docs:
        doc = _module_doc(tree)
        if doc:
            lines.append('doc: ' + doc[:140])

    def row_start(row):
        raw = str(row.get('range') or '[999999]').strip().strip('[]')
        try:
            return int(raw.split('-')[0])
        except Exception:
            return 999999

    def row_span(row):
        raw = str(row.get('range') or '[0-0]').strip().strip('[]')
        try:
            parts = raw.split('-')
            a = int(parts[0])
            b = int(parts[-1])
            return max(1, b - a + 1)
        except Exception:
            return 1

    import_seen = set()
    import_rows = []
    local_paths = []
    external_names = []
    stdlib_names = []
    relative_names = []

    for row in imports:
        name = row.get('name') or row.get('module') or ''
        if not name or name in import_seen:
            continue
        import_seen.add(name)
        kind, local = _classify_import(root, abs_path, row.get('module') or name)
        import_rows.append((row, kind, local, name))
        if kind == 'local' and local and local not in local_paths:
            local_paths.append(local)
        elif kind == 'external' and name not in external_names:
            external_names.append(name)
        elif kind == 'stdlib' and name not in stdlib_names:
            stdlib_names.append(name)
        elif kind == 'relative' and name not in relative_names:
            relative_names.append(name)

    show_imports = mode in ('auto', 'imports')
    show_targets = mode in ('auto', 'targets')

    if show_imports:
        if not imports:
            lines.append('')
            lines.append('Imports: none')
        elif full_imports or not large_file:
            lines.append('')
            lines.append('Imports:')
            count = 0
            for row, kind, local, name in import_rows:
                suffix = ' -> ' + local if local else ''
                lines.append('- line %04d · %-8s · %s%s' % (
                    int(row.get('line') or 0),
                    kind,
                    name,
                    suffix,
                ))
                count += 1
                if count >= limit:
                    lines.append('- ... import limit reached')
                    break
        else:
            lines.append('')
            lines.append('Import summary:')
            lines.append('- local modules: %d' % len(local_paths))
            lines.append('- stdlib imports: %d' % len(stdlib_names))
            lines.append('- external imports: %s' % (', '.join(external_names[:8]) if external_names else 'none'))
            if len(external_names) > 8:
                lines.append('- external overflow: %d more' % (len(external_names) - 8))
            if local_paths:
                lines.append('- top local dependencies:')
                for path in local_paths[:min(10, limit)]:
                    lines.append('  - ' + path)
                if len(local_paths) > min(10, limit):
                    lines.append('  - ... %d more local dependencies' % (len(local_paths) - min(10, limit)))
            lines.append('- Use MODE: imports for full import listing.')

    kind_counts = {}
    for row in targets:
        kind = row.get('kind') or '?'
        kind_counts[kind] = kind_counts.get(kind, 0) + 1

    def target_score(row):
        kind = row.get('kind') or ''
        name = row.get('name') or ''
        span = row_span(row)

        if kind == 'assignment' and name == 'SPEC':
            return 0
        if kind == 'assignment' and name == 'HELP':
            return 1
        if kind == 'assignment' and name == 'HINTS':
            return 2
        if name == 'validate':
            return 3
        if name == 'execute':
            return 4
        if name == 'main':
            return 5
        if name.endswith('.__init__') or name == '__init__':
            return 6
        if name.endswith('.layout') or name == 'layout':
            return 7
        if name.endswith('.draw') or name == 'draw':
            return 8
        if 'touch_' in name or '.touch_' in name:
            return 9
        if kind == 'class' and not name.startswith('_'):
            return 10
        if row.get('doc'):
            return 11
        if kind == 'function' and not name.startswith('_'):
            return 12
        if kind == 'method' and not name.startswith('_') and span <= 80:
            return 13
        if name.startswith('_render'):
            return 20
        if name.startswith('_apply') or 'apply' in name:
            return 21
        if name.startswith('_sync') or 'sync' in name:
            return 22
        if name.startswith('_'):
            return 30
        return 40

    ranked_targets = list(targets)
    ranked_targets.sort(key=lambda r: (
        target_score(r),
        -1 if row_span(r) > 40 else 0,
        row_start(r),
        r.get('name') or '',
    ))

    if show_targets:
        lines.append('')
        if not targets:
            lines.append('Targets: none')
        elif full_targets or not large_file:
            lines.append('Targets:')
            for idx, row in enumerate(targets):
                if idx >= limit:
                    lines.append('- ... target limit reached')
                    break
                pad = '  ' * int(row.get('indent') or 0)
                line = '- %s%-10s %-28s %-9s %s' % (
                    pad,
                    row.get('kind') or '',
                    row.get('name') or '',
                    row.get('range') or '',
                    row.get('target') or '',
                )
                if (
                    row.get('kind') == 'class'
                    and str(row.get('target') or '').endswith('.*')
                    and row_span(row) >= 300
                ):
                    line += ' — huge class · prefer method reads'
                if docs and row.get('doc'):
                    line += ' — ' + row.get('doc')
                lines.append(line.rstrip())
        else:
            lines.append('Target summary:')
            for key in sorted(kind_counts):
                lines.append('- %s: %d' % (key, kind_counts[key]))

            lines.append('')
            lines.append('Target highlights:')
            emitted = 0
            for row in ranked_targets:
                if emitted >= min(18, limit):
                    break
                name = row.get('name') or ''
                target_ref = row.get('target') or ''
                if not target_ref:
                    continue
                line = '- %-10s %-30s %-9s %s' % (
                    row.get('kind') or '',
                    name[:30],
                    row.get('range') or '',
                    target_ref,
                )
                if (
                    row.get('kind') == 'class'
                    and str(row.get('target') or '').endswith('.*')
                    and row_span(row) >= 300
                ):
                    line += ' — huge class · prefer method reads'
                if docs and row.get('doc'):
                    line += ' — ' + row.get('doc')
                lines.append(line.rstrip())
                emitted += 1

            if len(targets) > emitted:
                lines.append('- ... %d more target(s)' % (len(targets) - emitted))
            lines.append('- Use MODE: targets for full target listing.')

    # --- Suggested reads (suppress when MODE: imports) ---
    if show_targets:
        suggestions = []
        seen_suggestions = set()

        for row in ranked_targets:
            target_ref = row.get('target')
            if not target_ref or target_ref in seen_suggestions:
                continue

            kind = row.get('kind') or ''
            name = row.get('name') or ''
            span = row_span(row)

            # Avoid massive class dumps in default suggestions.
            if kind == 'class' and span > 300 and not full_targets:
                continue
            if target_ref.endswith('.*') and span > 300 and not full_targets:
                continue

            seen_suggestions.add(target_ref)
            suggestions.append(target_ref)

            if len(suggestions) >= (8 if large_file else 5):
                break

        lines.append('')
        lines.append('Suggested next reads:')
        if suggestions:
            for target_ref in suggestions:
                lines.append('- READ %s' % target_ref)
        else:
            lines.append('- READ %s' % rel)

    # --- Suggested dependency maps (suppress when MODE: targets) ---
    if show_imports and local_paths:
        # Filter self from dependency suggestions.
        dep_paths = [p for p in local_paths if p != rel]
        if dep_paths:
            lines.append('')
            lines.append('Suggested dependency maps:')
            for path in dep_paths[:min(12, limit)]:
                lines.append('- MAP %s' % path)
            if len(dep_paths) > min(12, limit):
                lines.append('- ... %d more local dependency map(s)' % (len(dep_paths) - min(12, limit)))

    return lines


def _filtered_summary(names):
    """Name what a directory note filtered: a few names, then +N for the rest."""
    names = sorted(names, key=lambda name: (name.casefold(), name))
    shown = names[:FILTERED_NAMES_SHOWN]
    text = ', '.join(shown)
    if len(names) > len(shown):
        text += ' +%d' % (len(names) - len(shown))
    return text


def _render_directory(root, abs_path, target, mode, depth, docs, limit):
    """Select entries fairly, then render each once under its parent."""
    noise_dirs = NOISE_DIR_NAMES
    noise_files = NOISE_FILE_NAMES
    relative = os.path.relpath(abs_path, root) if root else abs_path
    inside_data = any(part in DATA_DIR_NAMES
                      for part in os.path.normpath(relative).split(os.sep))
    if not inside_data:
        noise_dirs = noise_dirs | DATA_DIR_NAMES

    def make_node(path, name, is_dir, level):
        return {
            'path': path, 'name': name, 'directory': is_dir,
            'level': level, 'children': [], 'selected': [],
            'filtered': 0, 'filtered_names': [],
            'error': '', 'link': os.path.islink(path),
        }

    def inspect(node):
        # Do not follow directory links, including a requested link target.
        if node['link']:
            return
        try:
            with os.scandir(node['path']) as entries:
                children = []
                for entry in entries:
                    is_dir = entry.is_dir(follow_symlinks=False)
                    if (entry.name.startswith('.')
                            or entry.name in noise_files
                            or (is_dir and entry.name in noise_dirs)):
                        node['filtered'] += 1
                        node['filtered_names'].append(entry.name)
                        continue
                    children.append(make_node(
                        entry.path, entry.name, is_dir, node['level'] + 1,
                    ))
            node['children'] = sorted(
                children,
                key=lambda child: (
                    not child['directory'],
                    child['name'].casefold(),
                    child['name'],
                ),
            )
        except OSError as exc:
            node['error'] = type(exc).__name__

    base = make_node(abs_path, _rel(root, abs_path), True, -1)
    inspect(base)
    parents = [base]
    selected = []

    # Root entries first. At each deeper level, take one child per
    # parent per round so a large early folder cannot use all space.
    for level in range(depth + 1):
        offsets = [0] * len(parents)
        next_parents = []
        while len(selected) < limit:
            progress = False
            for index, parent in enumerate(parents):
                offset = offsets[index]
                if offset >= len(parent['children']):
                    continue
                child = parent['children'][offset]
                offsets[index] += 1
                parent['selected'].append(child)
                selected.append(child)
                progress = True
                if child['directory']:
                    inspect(child)
                    next_parents.append(child)
                if len(selected) >= limit:
                    break
            if not progress:
                break
        parents = next_parents
        if not parents or len(selected) >= limit:
            break

    files = sum(not node['directory'] for node in selected)
    dirs = sum(node['directory'] for node in selected)
    py_files = sum(
        not node['directory'] and _is_python(node['path'])
        for node in selected
    )
    lines = [
        'MAP %s' % target,
        'TYPE=directory',
        'path: ' + _rel(root, abs_path),
        'depth: %d' % depth,
        'view: source-focused',
        'count scope: displayed entries only',
        'files: %d' % files,
        'dirs: %d' % dirs,
        'python files: %d' % py_files,
        '',
        'Structure:',
    ]

    def notes(node):
        parts = []
        if node['link']:
            parts.append('symlink; not followed')
        if node['error']:
            parts.append('unreadable: ' + node['error'])
        hidden = len(node['children']) - len(node['selected'])
        if hidden:
            reason = 'depth' if node['level'] >= depth else 'limit'
            parts.append('+%d more; %s' % (hidden, reason))
        if node['filtered']:
            parts.append('%d filtered: %s' % (
                node['filtered'],
                _filtered_summary(node['filtered_names']),
            ))
        if (node['directory'] and not node['children']
                and not node['filtered'] and not node['error']
                and not node['link']):
            parts.append('empty')
        return '  [' + '; '.join(parts) + ']' if parts else ''

    def render(node, indent):
        suffix = '/' if node['directory'] else ''
        lines.append('  ' * indent + node['name'] + suffix + notes(node))
        for child in node['selected']:
            render(child, indent + 1)

    render(base, 0)

    # A truncated tree cannot show where Python code is defined; point at
    # the index that can, but only when Python files are actually present.
    inspected = [base] + [node for node in selected if node['directory']]
    truncated = any(len(node['children']) > len(node['selected']) for node in inspected)
    has_python = any(
        not child['directory'] and child['name'].endswith('.py')
        for node in inspected
        for child in node['children']
    )
    if truncated and has_python:
        lines.append('')
        lines.append('Python symbols for every file: MAP %s | MODE: symbols' % target)

    return lines


def execute(ctx, parsed_op, result):
    raw_target = (parsed_op.get('target') or '').strip()
    directives = parsed_op.get('directives') or {}
    mode = _mode(parsed_op)
    depth = _as_int(directives.get('DEPTH'), 1)
    depth = max(0, min(depth, 5))
    limit = _as_int(directives.get('LIMIT'), 80)
    limit = max(1, limit)
    docs = _truthy(directives.get('DOCS'), default=True)

    root, abs_path, err = safe_target(ctx, raw_target)
    if err:
        result['status'] = 'FAILED_INVALID_PATH'
        result['message'] = err
        return

    if not os.path.exists(abs_path):
        result['status'] = 'FAILED_NOT_FOUND'
        result['message'] = 'Target not found: ' + raw_target
        return

    if mode == 'symbols':
        lines = render_symbol_index(
            abs_path,
            raw_target,
            NOISE_DIR_NAMES,
            globs=_globs(directives),
            key=str(directives.get('KEY') or '').strip() or None,
            limit=limit,
        )
        kind = 'symbol-index'

    elif mode == 'relationships':
        if not _is_python(abs_path):
            result['status'] = 'FAILED_INVALID_TARGET'
            result['message'] = (
                'MAP MODE: relationships currently requires a Python file.'
            )
            return

        try:
            lines = _render_python_relationships(
                root,
                abs_path,
                raw_target,
                limit,
            )
        except Exception as e:
            result['status'] = 'FAILED'
            result['message'] = (
                'Relationship map failed: %s: %s'
                % (type(e).__name__, e)
            )
            return

        kind = 'python-relationships'

    elif os.path.isdir(abs_path):
        lines = _render_directory(
            root,
            abs_path,
            raw_target,
            mode,
            depth,
            docs,
            limit,
        )
        kind = 'directory'

    elif _is_python(abs_path):
        lines = _render_python_file(
            root,
            abs_path,
            raw_target,
            mode,
            docs,
            limit,
        )
        kind = 'python-file'

    else:
        lines = _render_file_basic(
            root,
            abs_path,
            raw_target,
            docs,
        )
        kind = 'file'

    map_data = _preview_sections(lines)

    result['status'] = 'APPLIED'
    result['message'] = '%s mapped' % kind
    result['preview'] = '\n'.join(lines).rstrip()
    result['data'] = {
        'target': raw_target,
        'kind': kind,
        'mode': mode,
        'depth': depth,
        'limit': limit,
        'docs': docs,
        'map_target': map_data.get('map_target') or raw_target,
        'map_type': map_data.get('map_type') or kind,
        'fields': map_data.get('fields') or {},
        'sections': map_data.get('sections') or {},
        'shape': _shape_summary(map_data),
        'commands': _command_rows(map_data),
        'imports_preview': _import_rows_from_preview(map_data),
        'targets_preview': _target_rows_from_preview(map_data),
        'local_dependencies': _local_dependency_rows(map_data),
        'agent': _agent_data(raw_target, kind, map_data),
    }

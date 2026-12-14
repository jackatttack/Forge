# SEARCH operation.
#
# Find text in files under a project-relative file or directory.
# Supports explicit QUERY plus readable inline forms:
# - SEARCH path FOR text
# - SEARCH text IN path
#
# Defaults are tuned for daily-driver use: source/doc extensions by default,
# noisy generated directories skipped, results grouped by file for scanning.

"""SEARCH operation.

Role: gather · Part of: forge/ops/search
"""

import os
import re

from forge.core.file_safety import safe_target, read_text


# Directories skipped during recursive walks by basename.
_SKIP_DIR_NAMES = set([
    '.git',
    '.Trash',
    '__pycache__',
    'artifacts',
    'site-packages',
    'site-packages-2',
    'site-packages-3',
    'stash',
    'stash_extensions',
    'snapshots',
    'forge2_runs',
    'patch_runs',
])

# Project-relative path suffixes skipped during walks. Catches Forge-generated
# run/branch/pack artifacts wherever they live in the package tree.
_SKIP_PATH_SUFFIXES = (
    ('artifacts', 'branches'),
    ('artifacts', 'runs'),
    ('artifacts', 'packed'),
    ('artifacts', 'runs_ephemeral'),
)

# Default extensions when EXT is not given: Python, web source (JS, HTML,
# CSS) and common docs. .mjs (often vendored bundles) and .json (often big
# data files) stay opt-in through EXT, 2026-12-07.
_DEFAULT_EXTS = ('.py', '.txt', '.md', '.js', '.html', '.css')

# EXT: all searches every extension. Without this, a search that finds
# nothing cannot be distinguished from a search that never looked, which
# is the most misleading answer a locator can give.
_EXT_ALL_TOKENS = ('all', '*', 'any')

# Skipped directory names that are never worth reporting. These are
# caches, vendored packages, and Forge's own artifacts: their absence
# from results tells the reader nothing. A skipped dot-directory such as
# .github IS worth reporting, because it may hold real project content.
_UNREPORTED_SKIP_DIRS = set(_SKIP_DIR_NAMES)


SPEC = {
    'name': 'SEARCH',
    'target_kind': 'path',
    # Optional body: one search pattern per line (see _body_patterns).
    'body_mode': 'optional',
    'allowed_directives': set([
        'QUERY', 'CASE', 'LIMIT', 'EXT',
        'MATCH', 'CONTEXT', 'FILTER', 'EXCLUDE', 'ACTIVE_ONLY', 'GLOB',
        'DEFINES', 'CALLS', 'IMPORTS', 'ASSIGNS',
        'EXPECT_HITS',
    ]),
    'required_directives': set(),
}


# Most lines SEARCH shows on either side of each hit. Larger requests are
# capped to this rather than refused, so one generous CONTEXT cannot fail a
# whole bundle. Keep the 0-50 in HELP['brief'] in step with it.
MAX_CONTEXT = 50


HELP = {
    'summary': 'Search project files by text or Python AST structure.',
    'brief': (
        'SEARCH path FOR text, or one pattern per body line (LIMIT then '
        'applies per pattern) · MATCH exact|fuzzy|regex|ast · CONTEXT 0-50 '
        '· GLOB filters file names · EXPECT_HITS asserts a count.'
    ),
    'minimal_example': [
        'SEARCH forge FOR package contract',
        '',
        'SEARCH package contract IN forge',
        '',
        'SEARCH forge',
        'QUERY: package contract',
        '',
        'SEARCH forge FOR render hints',
        'MATCH: fuzzy',
        'CONTEXT: 3',
        '',
        'SEARCH forge FOR surface',
        'EXT: .py,.txt',
        'LIMIT: 40',
        '',
        'SEARCH . FOR workflow_dispatch',
        'EXT: all',
        '',
        'SEARCH forge',
        'MATCH: ast',
        'DEFINES: run_text',
        '',
        'SEARCH forge',
        'MATCH: ast',
        'CALLS: parse_bundle',
        '',
        'SEARCH forge',
        'MATCH: ast',
        'IMPORTS: forge.core.preparse',
        '',
        'SEARCH forge',
        'MATCH: ast',
        'ASSIGNS: SPEC',
        'CASE: yes',
        '',
        'SEARCH forge',
        'MATCH: ast',
        'CALLS: expand_bundle',
        'FILTER: forge/core',
        '',
        'SEARCH projects/example',
        'GLOB: *_family.py',
        'LIMIT: 20',
        'BEGIN_BODY',
        'difficulty_descriptions',
        'GeneratorInfo',
        'END_BODY',
    ],
    'directives': {
        'EXPECT_HITS': (
            'Fail the op, and stop later mutations, unless the hit count '
            'matches: 0, 3, >0, >=2, <5 or <=5. Counts are capped by LIMIT.'
        ),
        'ACTIVE_ONLY': (
            'With yes, exclude common archive, reference, and '
            'staging paths.'
        ),
        'ASSIGNS': (
            'In AST mode, find assignments to this name.'
        ),
        'CALLS': (
            'In AST mode, find calls to this function or method name.'
        ),
        'CASE': (
            'With yes, make matching case-sensitive.'
        ),
        'CONTEXT': (
            'Number of neighbouring lines shown around text hits, 0 to 20.'
        ),
        'DEFINES': (
            'In AST mode, find function, method, or class definitions.'
        ),
        'EXCLUDE': (
            'Comma-separated path substrings to exclude.'
        ),
        'EXT': (
            'Comma-separated file extensions, or all. Defaults are '
            'narrow and reported in the result scope.'
        ),
        'FILTER': (
            'Include only paths containing this substring.'
        ),
        'GLOB': (
            'Comma-separated file-name patterns such as *_family.py; only '
            'files whose name matches one are searched. Names only, '
            'case-insensitive; use FILTER for paths.'
        ),
        'IMPORTS': (
            'In AST mode, find imports of this module.'
        ),
        'LIMIT': (
            'Maximum matches returned; the default is 80. With body '
            'patterns the limit applies to each pattern separately.'
        ),
        'MATCH': (
            'Matching mode: exact, fuzzy, regex, or ast.'
        ),
        'QUERY': (
            'Explicit text query; useful when shortcut syntax '
            'would be ambiguous.'
        ),
    },
    'common_failures': [
        'Concluding text is absent without checking skipped extensions.',
        'Using text search when Python structure is the real question.',
        'Using MATCH: ast without an AST selector.',
        'Searching an unnecessarily broad tree without path filters.',
    ],
    'safe_usage': [
        'Prefer SEARCH path FOR text for ordinary text searches.',
        'Read the result scope before treating zero hits as evidence.',
        'Use explicit AST selectors for structural Python searches.',
        'Inspect a returned file or AST target with READ.',
    ],
    'related_ops': ['MAP', 'READ'],
}


HINTS = {
    '_max_hints': 1,
    'failed_expectation': {
        'message': 'A SEARCH assertion did not hold, so later mutations were skipped.',
        'why': 'EXPECT_HITS compares the hit count with what the bundle expected.',
        'next': [
            'If hits were found that should be gone, READ the hits listed in the preview.',
            'If LIMIT was reached, raise LIMIT and rerun.',
            'If the expectation itself was wrong, fix EXPECT_HITS rather than the code.',
        ],
    },
    'query': {
        'message': 'SEARCH needs a query or AST search directive.',
        'why': 'Text search needs text. AST search needs a structural directive such as DEFINES, CALLS, IMPORTS, or ASSIGNS.',
        'example': [
            'SEARCH forge FOR package contract',
            '',
            'SEARCH forge',
            'QUERY: package contract',
            '',
            'SEARCH forge',
            'MATCH: ast',
            'CALLS: parse_bundle',
        ],
        'next': [
            'Use SEARCH path FOR text for simple text searches.',
            'Use QUERY when the search text is long or awkward.',
            'Use MATCH: ast with DEFINES, CALLS, IMPORTS, or ASSIGNS for Python structure.',
            'Use EXT to widen the file types scanned.',
        ],
    },
    'no hits': {
        'message': 'SEARCH found no hits.',
        'why': 'The query may be too specific, the target too narrow, or the text/structure may not exist in scanned files.',
        'example': [
            'SEARCH forge FOR hint',
            'MATCH: fuzzy',
            '',
            'SEARCH hint IN forge',
            '',
            'SEARCH forge',
            'MATCH: ast',
            'CALLS: parse_bundle',
        ],
        'next': [
            'Try MATCH: fuzzy for token-based text matching.',
            'For AST search, try a shorter name such as parse_bundle instead of module.parse_bundle.',
            'Use CASE: yes only when exact case matters.',
            'Broaden EXT, e.g. EXT: .py,.txt,.md,.json',
            'Search a wider directory or remove FILTER.',
        ],
    },
    'match must be': {
        'message': 'SEARCH MATCH must be exact, fuzzy, regex, or ast.',
        'why': 'SEARCH supports text matching and Python AST structural matching.',
        'example': [
            'SEARCH forge FOR render hints',
            'MATCH: fuzzy',
            '',
            'SEARCH forge',
            'MATCH: ast',
            'CALLS: parse_bundle',
        ],
        'next': ['Use MATCH: exact, MATCH: fuzzy, MATCH: regex, or MATCH: ast'],
    },
}


def _as_int(value, default):
    try:
        return int(str(value).strip())
    except Exception:
        return default


def _truthy(value):
    return str(value or '').strip().lower() in ('1', 'yes', 'y', 'true', 'on')


def _describe_exts(exts):
    """Human-readable extension scope. exts of None means everything."""
    if exts is None:
        return 'all'
    return ','.join(sorted(exts))


def _exts_for_data(exts):
    """Machine-readable extension scope for result data."""
    if exts is None:
        return 'all'
    return sorted(exts)


def _scope_notes(exts, stats):
    """
    Describe what a search did NOT look at.

    Returns zero, one, or two lines. Silence when nothing was skipped:
    a search that read everything should not have to say so.
    """
    notes = []

    skipped_ext = int((stats or {}).get('skipped_ext') or 0)
    if skipped_ext and exts is not None:
        notes.append(
            'skipped: %d file%s by extension (searched %s — use EXT: all to widen)'
            % (
                skipped_ext,
                '' if skipped_ext == 1 else 's',
                _describe_exts(exts),
            )
        )

    skipped_dirs = sorted((stats or {}).get('skipped_dirs') or [])
    if skipped_dirs:
        notes.append('skipped dirs: ' + ', '.join(skipped_dirs))

    return notes


def _result_message(hits, searched, exts, stats):
    """
    One-line summary for the packet's ops list.

    Zero hits is the case that misleads, so the count of unread files
    rides along with it rather than living only in the preview.
    """
    text = '%d hits across %d files scanned' % (hits, searched)

    skipped_ext = int((stats or {}).get('skipped_ext') or 0)
    if skipped_ext and exts is not None:
        text += ', %d skipped by extension' % skipped_ext

    return text


def _parse_exts(value):
    """
    Parse the EXT directive into a set of extensions, or None for all.

    Returns None when the caller asked for every extension, which callers
    must treat as "do not filter" rather than "filter against nothing".
    """
    raw = str(value or '').strip()

    if not raw:
        return set(_DEFAULT_EXTS)

    if raw.strip().lower() in _EXT_ALL_TOKENS:
        return None

    out = set()
    for part in raw.replace(';', ',').split(','):
        item = part.strip().lower()
        if not item:
            continue
        if not item.startswith('.'):
            item = '.' + item
        out.add(item)

    return out or set(_DEFAULT_EXTS)

def _strip_wrapping_quotes(text):
    """
    Remove one pair of wrapping quotes from a search query.

    Inside the pair, a backslash before the same kind of quote means a
    literal quote, so a query can contain the quote character it is
    wrapped in. Other backslashes are left exactly as written.
    """
    text = str(text or '').strip()
    if len(text) >= 2:
        first = text[0]
        last = text[-1]
        if first == last and first in ('"', "'"):
            # No strip here: quoting is how a query keeps leading or
            # trailing spaces, as in FOR " for ".
            inner = text[1:-1]
            return inner.replace('\\' + first, first)
    return text


def _shown_path(target, rel):
    """
    Return rel as the packet should show it: with the target's root prefix.

    A hit in icloud:notes.py must be shown, and suggested for READ, as
    icloud:notes.py; the bare path would point at the project root.
    Filtering still uses the bare rel, so FILTER, EXCLUDE and GLOB behave
    the same in every root.
    """
    from forge.core.file_safety import split_root_prefix
    root_name = split_root_prefix(target)[0]
    if root_name:
        return '%s:%s' % (root_name, rel)
    return rel


def _inline_target_query(target, directives):
    target = str(target or '').strip()
    directives = directives or {}

    explicit = _strip_wrapping_quotes(directives.get('QUERY') or '')
    if explicit:
        return target, explicit

    marker = ' FOR '
    if marker in target:
        left, _sep, right = target.partition(marker)
        return left.strip(), _strip_wrapping_quotes(right)

    marker = ' IN '
    if marker in target:
        left, _sep, right = target.rpartition(marker)
        return right.strip(), _strip_wrapping_quotes(left)

    return target, ''


def _normalize_ws(s):
    return ' '.join(s.split())


def _fuzzy_match(pattern, line):
    needle = _normalize_ws(pattern).lower()
    hay = _normalize_ws(line).lower()
    if not needle:
        return False
    tokens = [t for t in needle.split(' ') if t]
    return all(tok in hay for tok in tokens)

def _parse_csv(value):
    return [part.strip() for part in str(value or '').split(',') if part.strip()]


def _active_only_excludes(enabled):
    if not enabled:
        return []
    return [
        'archive/',
        'workspaces/forge2/',
        'workspaces/forge_reboot/',
        'workspaces/forge_public_release/',
        'packed/',
        'backups/',
    ]


def _path_excluded(rel, exclude_terms):
    rel_norm = str(rel or '').replace('\\', '/')
    for term in exclude_terms or []:
        term = str(term or '').replace('\\', '/').strip()
        if term and term in rel_norm:
            return True
    return False


def _classify_text_hit(rel, line):
    rel_norm = str(rel or '').replace('\\', '/').lower()
    stripped = str(line or '').strip()
    code = stripped.lower()

    if rel_norm.endswith(('.md', '.txt', '.rst')):
        return 'doc'
    if '/smoke' in rel_norm or 'smoke' in rel_norm or '/test' in rel_norm or 'test_' in rel_norm:
        if 'assert' in code:
            return 'test_assertion'
        return 'test'
    if rel_norm.endswith('.py'):
        if code.startswith('#'):
            return 'comment'
        if code.startswith('def ') or code.startswith('async def '):
            return 'function'
        if code.startswith('class '):
            return 'class'
        if code.startswith('import ') or code.startswith('from '):
            return 'import'
        if re.match(r'^[A-Za-z_][A-Za-z0-9_]*\s*=', stripped):
            return 'assignment'
        if '"' in stripped or "'" in stripped:
            return 'string_or_code'
        return 'code'
    return 'text'


def _suggest_read_for_hit(hit):
    rel = str((hit or {}).get('file') or '').strip()
    if not rel:
        return ''
    line = int((hit or {}).get('line') or 0)
    kind = str((hit or {}).get('kind') or '').strip()

    if (hit or {}).get('target'):
        return 'READ ' + str((hit or {}).get('target')).strip()

    if kind in ('function', 'class') and rel.endswith('.py'):
        return 'MAP ' + rel

    if line > 0:
        start = max(1, line - 8)
        end = line + 12
        return 'READ %s\nLINES: %d-%d' % (rel, start, end)

    return 'READ ' + rel


def _unique_suggested_reads(hits, limit=6):
    suggestions = []
    seen = set()
    for hit in hits or []:
        cmd = _suggest_read_for_hit(hit)
        if not cmd or cmd in seen:
            continue
        suggestions.append(cmd)
        seen.add(cmd)
        if len(suggestions) >= int(limit or 6):
            break
    return suggestions


# ---- Several patterns and file-name scoping ---------------------------------
#
# Editable: the most body patterns one SEARCH accepts.
MAX_BODY_PATTERNS = 20


def _body_patterns(parsed_op):
    """
    Return the search patterns written as body lines, one per line.

    Blank lines and repeats are ignored, surrounding whitespace is trimmed,
    and one pair of wrapping quotes is removed, so a body line means what
    the same text would mean after FOR.
    """
    body = str((parsed_op or {}).get('body') or '')
    patterns = []
    for line in body.splitlines():
        pattern = _strip_wrapping_quotes(line)
        if pattern and pattern not in patterns:
            patterns.append(pattern)
    return patterns


def _body_pattern_errors(patterns, query, match_mode):
    """Explain why a set of body patterns cannot run, or return []."""
    errors = []
    if query:
        errors.append(
            'SEARCH takes its pattern inline, from QUERY, or as body lines, not both'
        )
    if match_mode == 'ast':
        errors.append(
            'SEARCH body patterns work with MATCH exact, fuzzy or regex, not ast'
        )
    if len(patterns) > MAX_BODY_PATTERNS:
        errors.append(
            'SEARCH accepts at most %d body patterns, got %d'
            % (MAX_BODY_PATTERNS, len(patterns))
        )
    if match_mode == 'regex':
        for pattern in patterns:
            try:
                re.compile(pattern)
            except re.error as e:
                errors.append('SEARCH regex pattern %r is invalid: %s' % (pattern, e))
    return errors


def _name_matches_globs(rel, globs):
    """True when the file name matches any GLOB pattern, or when there are none."""
    import fnmatch

    if not globs:
        return True
    name = os.path.basename(rel).lower()
    return any(fnmatch.fnmatchcase(name, glob.lower()) for glob in globs)


def _path_selected(rel, scope):
    """Apply FILTER, EXCLUDE and GLOB to one project-relative path."""
    if scope['path_filter'] and scope['path_filter'] not in rel:
        return False
    if _path_excluded(rel, scope['exclude_terms']):
        return False
    return _name_matches_globs(rel, scope['globs'])


def _line_matcher(pattern, match_mode, case_sensitive):
    """Return a function that says whether one line matches pattern."""
    if match_mode == 'regex':
        regex = re.compile(pattern, 0 if case_sensitive else re.IGNORECASE)
        return lambda line: regex.search(line) is not None
    if match_mode == 'fuzzy':
        return lambda line: _fuzzy_match(pattern, line)
    if case_sensitive:
        return lambda line: pattern in line
    needle = pattern.lower()
    return lambda line: needle in line.lower()


def _match_label(match_mode, case_sensitive):
    """
    Header line naming the match mode and whether case counts.

    Exact, regex and AST matching ignore case unless CASE: yes. That is easy
    to forget when an EXPECT_HITS: 0 fails on a hit in a different case, so
    the header always says which one ran. Fuzzy matching always ignores case.
    """
    if match_mode == 'fuzzy':
        return 'MATCH=fuzzy, any case'
    if case_sensitive:
        return 'MATCH=%s, case-sensitive' % match_mode
    return 'MATCH=%s, any case (CASE: yes to match case)' % match_mode


def _record_hit(file_hits, lines, lineno, context):
    """Add one matching line, and its CONTEXT neighbours, to a file's hit table."""
    start = max(1, lineno - context)
    end = min(len(lines), lineno + context)
    for number in range(start, end + 1):
        is_match = number == lineno
        existing = file_hits.get(number)
        if existing:
            existing['match'] = existing['match'] or is_match
        else:
            file_hits[number] = {'text': lines[number - 1].rstrip(), 'match': is_match}


def _execute_multi_pattern(result, root, abs_path, target, patterns, scope):
    """
    Search for several text patterns in one pass and report each separately.

    Each file is read once and every pattern is tested against it. Every
    pattern keeps its own hit table and its own LIMIT, so one noisy pattern
    cannot starve the others; a line matching two patterns appears under
    both. The preview opens with a count table marking any pattern whose
    limit was reached, then lists hits grouped by pattern.

    data['hits'] is the combined list, so EXPECT_HITS judges the total.
    """
    limit = scope['limit']
    context = scope['context']
    exts = scope['exts']
    scan_stats = {}

    searches = [
        {
            'pattern': pattern,
            'matches': _line_matcher(pattern, scope['match_mode'], scope['case_sensitive']),
            'files': {},
            'hits': 0,
            'limit_reached': False,
        }
        for pattern in patterns
    ]
    searched = 0

    for path in _iter_files(root, abs_path, exts, scan_stats):
        try:
            rel = os.path.relpath(path, root)
        except Exception:
            rel = path

        if not _path_selected(rel, scope):
            continue
        rel = _shown_path(target, rel)

        try:
            text = read_text(path)
        except Exception:
            continue

        searched += 1
        lines = text.splitlines()

        for search in searches:
            if search['limit_reached']:
                continue
            for idx, line in enumerate(lines):
                if not search['matches'](line):
                    continue
                _record_hit(search['files'].setdefault(rel, {}), lines, idx + 1, context)
                search['hits'] += 1
                if search['hits'] >= limit:
                    search['limit_reached'] = True
                    break

        if all(search['limit_reached'] for search in searches):
            break

    total_hits = sum(search['hits'] for search in searches)
    capped = [search for search in searches if search['limit_reached']]
    files_hit = len(set(rel for search in searches for rel in search['files']))

    header = [
        'SEARCH %d patterns in %s [%d hit%s across %d file%s scanned, %d file%s hit]' % (
            len(searches),
            target,
            total_hits, '' if total_hits == 1 else 's',
            searched, '' if searched == 1 else 's',
            files_hit, '' if files_hit == 1 else 's',
        ),
    ]
    header.append('EXT=' + _describe_exts(exts))
    header.extend(_scope_notes(exts, scan_stats))
    header.append(_match_label(scope['match_mode'], scope['case_sensitive']))
    if scope['path_filter']:
        header.append('FILTER=%r' % scope['path_filter'])
    if scope['exclude_terms']:
        header.append('EXCLUDE=%r' % ','.join(scope['exclude_terms']))
    if scope['globs']:
        header.append('GLOB=%r' % ','.join(scope['globs']))
    header.append('LIMIT=%d per pattern' % limit)
    if context:
        header.append(_context_label(context))

    out = ['\n'.join(header), '', 'Patterns:']
    for search in searches:
        out.append('  %4d  %r%s' % (
            search['hits'],
            search['pattern'],
            '  (LIMIT reached, more may exist)' if search['limit_reached'] else '',
        ))

    flat_hits = []
    for search in searches:
        out.append('')
        out.append('--- %r: %d hit%s ---' % (
            search['pattern'],
            search['hits'],
            '' if search['hits'] == 1 else 's',
        ))
        if not search['files']:
            out.append('(no hits)')
            continue
        for rel in sorted(search['files']):
            out.append(rel)
            file_hits = search['files'][rel]
            for lineno in sorted(file_hits):
                item = file_hits[lineno]
                marker = '>' if item['match'] else ' '
                kind = _classify_text_hit(rel, item['text']) if item['match'] else ''
                label = (' [%s]' % kind) if kind else ''
                out.append('  %s%04d:%s %s' % (marker, lineno, label, item['text']))
                if item['match']:
                    flat_hits.append({
                        'file': rel,
                        'line': lineno,
                        'text': item['text'],
                        'kind': kind,
                        'pattern': search['pattern'],
                    })

    suggested_reads = _unique_suggested_reads(flat_hits)
    if suggested_reads:
        out.append('')
        out.append('Suggested next reads:')
        for cmd in suggested_reads:
            out.append('- ' + cmd.replace('\n', ' | '))

    message = '%d patterns · %s' % (
        len(searches),
        _result_message(total_hits, searched, exts, scan_stats),
    )
    if capped:
        message += ', LIMIT reached for %d' % len(capped)

    result['status'] = 'APPLIED'
    result['message'] = message
    result['preview'] = '\n'.join(out)
    result['data'] = {
        'target': target,
        'query': '',
        'patterns': [
            {
                'pattern': search['pattern'],
                'hits': search['hits'],
                'limit_reached': search['limit_reached'],
            }
            for search in searches
        ],
        'hits': flat_hits,
        'searched': searched,
        'files_hit': files_hit,
        'limit': limit,
        'limit_per_pattern': True,
        'limit_reached': bool(capped),
        'case_sensitive': scope['case_sensitive'],
        'match_mode': scope['match_mode'],
        'context': context,
        'path_filter': scope['path_filter'],
        'exclude_terms': list(scope['exclude_terms']),
        'globs': list(scope['globs']),
        'suggested_reads': suggested_reads,
        'exts': _exts_for_data(exts),
        'skipped_ext': int(scan_stats.get('skipped_ext') or 0),
        'skipped_dirs': sorted(scan_stats.get('skipped_dirs') or []),
    }


EFFECT = 'read'


def validate(parsed_op):
    errors = []
    raw_target = (parsed_op.get('target') or '').strip()
    directives = parsed_op.get('directives') or {}
    target, query = _inline_target_query(raw_target, directives)

    if not target:
        errors.append('SEARCH requires a target file or directory')

    match_mode = str(directives.get('MATCH') or 'exact').strip().lower()
    ast_terms = [
        str(directives.get('DEFINES') or '').strip(),
        str(directives.get('CALLS') or '').strip(),
        str(directives.get('IMPORTS') or '').strip(),
        str(directives.get('ASSIGNS') or '').strip(),
    ]

    body_patterns = _body_patterns(parsed_op)

    if body_patterns:
        errors.extend(_body_pattern_errors(body_patterns, query, match_mode))
    elif not query and match_mode != 'ast':
        errors.append(
            'SEARCH requires QUERY or inline syntax: SEARCH path FOR text, '
            'or one pattern per body line'
        )

    for glob in _parse_csv(directives.get('GLOB')):
        if '/' in glob:
            errors.append(
                'SEARCH GLOB matches file names only, so %r cannot contain /; '
                'use FILTER for paths' % glob
            )

    if match_mode == 'ast' and not query and not body_patterns and not any(ast_terms):
        errors.append('SEARCH MATCH: ast requires QUERY, DEFINES, CALLS, IMPORTS, or ASSIGNS')

    limit = _as_int(directives.get('LIMIT'), 80)
    if limit < 1:
        errors.append('SEARCH LIMIT must be >= 1')

    match_mode = str(directives.get('MATCH') or 'exact').strip().lower()
    if match_mode not in ('exact', 'fuzzy', 'regex', 'ast'):
        errors.append('SEARCH MATCH must be exact, fuzzy, regex, or ast, got: ' + match_mode)

    context_raw = directives.get('CONTEXT')
    if context_raw not in (None, ''):
        context = _as_int(context_raw, -1)
        if context < 0:
            errors.append('SEARCH CONTEXT must be >= 0')
        # Values above MAX_CONTEXT are capped at run time, not refused.

    return errors


def _context_label(context):
    """Header text for CONTEXT, marking when the cap was applied."""
    if context >= MAX_CONTEXT:
        return 'CONTEXT=%d (max)' % context
    return 'CONTEXT=%d' % context


def _should_skip_dir(root, dirpath, dirname):
    if dirname in _SKIP_DIR_NAMES:
        return True
    if dirname.startswith('.'):
        return True

    full = os.path.join(dirpath, dirname)
    try:
        rel = os.path.relpath(full, root)
    except Exception:
        return False

    parts = tuple(rel.replace('\\', '/').split('/'))
    for suffix in _SKIP_PATH_SUFFIXES:
        if len(parts) >= len(suffix) and parts[-len(suffix):] == suffix:
            return True

    return False


def _iter_files(root, abs_path, exts, stats=None):
    """
    Yield candidate files under abs_path.

    exts is a set of lowercase extensions, or None to accept every file.

    stats, when supplied, is a dict this function fills in so the caller
    can report what was NOT searched:
      skipped_ext   count of files excluded by the extension filter
      skipped_dirs  sorted names of dot-directories pruned from the walk

    Reporting the shape of the exclusion matters more than it looks: a
    caller that sees only "0 hits" will conclude the text is absent when
    it may simply never have been read.
    """
    if stats is None:
        stats = {}

    stats.setdefault('skipped_ext', 0)
    skipped_dirs = stats.setdefault('skipped_dirs', set())

    def accepted(path):
        if exts is None:
            return True
        return os.path.splitext(path)[1].lower() in exts

    if os.path.isfile(abs_path):
        if accepted(abs_path):
            yield abs_path
        else:
            stats['skipped_ext'] += 1
        return

    for dirpath, dirnames, filenames in os.walk(abs_path):
        kept = []
        for name in dirnames:
            if _should_skip_dir(root, dirpath, name):
                # Only surface pruned directories that might hold real
                # project content. Caches and vendored trees are noise.
                if name not in _UNREPORTED_SKIP_DIRS:
                    skipped_dirs.add(name)
                continue
            kept.append(name)

        dirnames[:] = kept

        for name in filenames:
            if name.startswith('.'):
                continue

            path = os.path.join(dirpath, name)
            if not accepted(path):
                stats['skipped_ext'] += 1
                continue

            yield path


def execute(ctx, parsed_op, result):
    raw_target = (parsed_op.get('target') or '').strip()
    directives = parsed_op.get('directives') or {}
    target, query = _inline_target_query(raw_target, directives)

    root, abs_path, err = safe_target(ctx, target)
    if err:
        result['status'] = 'FAILED_INVALID_PATH'
        result['message'] = err
        return

    if not os.path.exists(abs_path):
        result['status'] = 'FAILED_NOT_FOUND'
        result['message'] = 'Target not found: ' + target
        return

    # Not stripped again: _inline_target_query has already trimmed the
    # query, and a quoted query keeps its leading and trailing spaces.
    query = str(query or '')
    case_sensitive = _truthy(directives.get('CASE'))
    limit = _as_int(directives.get('LIMIT'), 80)
    exts = _parse_exts(directives.get('EXT'))
    scan_stats = {}
    match_mode = str(directives.get('MATCH') or 'exact').strip().lower()
    context = _as_int(directives.get('CONTEXT'), 0)
    context = max(0, min(context, MAX_CONTEXT))
    path_filter = (directives.get('FILTER') or '').strip()
    exclude_terms = _parse_csv(directives.get('EXCLUDE'))
    exclude_terms.extend(_active_only_excludes(_truthy(directives.get('ACTIVE_ONLY'))))
    globs = _parse_csv(directives.get('GLOB'))

    if match_mode == 'ast':
        from forge.core.ast_search import search_ast_files

        ast_exts = _parse_exts(directives.get('EXT') or '.py')
        files = []
        for path in _iter_files(root, abs_path, ast_exts, scan_stats):
            try:
                rel = os.path.relpath(path, root)
            except Exception:
                rel = path
            if path_filter and path_filter not in rel:
                continue
            if _path_excluded(rel, exclude_terms):
                continue
            if not _name_matches_globs(rel, globs):
                continue
            files.append(path)

        criteria = {
            'defines': directives.get('DEFINES') or query,
            'calls': directives.get('CALLS') or '',
            'imports': directives.get('IMPORTS') or '',
            'assigns': directives.get('ASSIGNS') or '',
            'case_sensitive': case_sensitive,
        }

        hits, searched, syntax_errors, stopped_at_limit = search_ast_files(
            root,
            files,
            criteria,
            limit=limit,
        )

        # AST hits come back relative to the resolved root; show the prefix.
        for hit in hits:
            for key in ('file', 'target'):
                if hit.get(key):
                    hit[key] = _shown_path(target, hit[key])

        files_hit = len(set([h.get('file') for h in hits]))
        header = [
            "SEARCH AST in %s [%d hit%s across %d Python file%s scanned, %d file%s hit]" % (
                target,
                len(hits), '' if len(hits) == 1 else 's',
                searched, '' if searched == 1 else 's',
                files_hit, '' if files_hit == 1 else 's',
            ),
        ]
        header.append(_match_label('ast', case_sensitive))
        if criteria.get('defines'):
            header.append('DEFINES=%r' % criteria.get('defines'))
        if criteria.get('calls'):
            header.append('CALLS=%r' % criteria.get('calls'))
        if criteria.get('imports'):
            header.append('IMPORTS=%r' % criteria.get('imports'))
        if criteria.get('assigns'):
            header.append('ASSIGNS=%r' % criteria.get('assigns'))
        if path_filter:
            header.append('FILTER=%r' % path_filter)
        if globs:
            header.append('GLOB=%r' % ','.join(globs))
        if exclude_terms:
            header.append('EXCLUDE=%r' % ','.join(exclude_terms))
        header.append('EXT=' + _describe_exts(ast_exts))
        header.extend(_scope_notes(ast_exts, scan_stats))
        header.append('LIMIT=%d' % limit)
        if stopped_at_limit:
            header.append('(limit reached, results may be incomplete)')
        if syntax_errors:
            header.append('syntax_errors=%d' % len(syntax_errors))

        out = ['\n'.join(header)]

        if not hits:
            out.append('(no hits)')
        else:
            grouped = {}
            for hit in hits:
                grouped.setdefault(hit.get('file'), []).append(hit)

            for rel in sorted(grouped):
                out.append(rel)
                for hit in grouped[rel]:
                    out.append(
                        '  >%04d: %-10s %-24s %s' % (
                            int(hit.get('line') or 0),
                            hit.get('kind') or '',
                            hit.get('name') or '',
                            hit.get('target') or '',
                        )
                    )
                    text = hit.get('text') or ''
                    if text:
                        out.append('         ' + text)

        result['status'] = 'APPLIED'
        result['message'] = '%d AST hits across %d files scanned' % (len(hits), searched)
        result['preview'] = '\n'.join(out)
        result['data'] = {
            'target': target,
            'query': query,
            'hits': hits,
            'searched': searched,
            'files_hit': files_hit,
            'limit': limit,
            'limit_reached': stopped_at_limit,
            'case_sensitive': case_sensitive,
            'match_mode': match_mode,
            'path_filter': path_filter,
            'exclude_terms': list(exclude_terms),
            'suggested_reads': _unique_suggested_reads(hits),
            'globs': list(globs),
            'exts': _exts_for_data(ast_exts),
            'skipped_ext': int(scan_stats.get('skipped_ext') or 0),
            'skipped_dirs': sorted(scan_stats.get('skipped_dirs') or []),
            'syntax_errors': syntax_errors,
        }
        return

    body_patterns = _body_patterns(parsed_op)
    if body_patterns:
        _execute_multi_pattern(result, root, abs_path, target, body_patterns, {
            'match_mode': match_mode,
            'case_sensitive': case_sensitive,
            'limit': limit,
            'context': context,
            'exts': exts,
            'path_filter': path_filter,
            'exclude_terms': exclude_terms,
            'globs': globs,
        })
        return

    # Compile regex up front so a bad pattern fails clean.
    regex = None
    if match_mode == 'regex':
        try:
            flags = 0 if case_sensitive else re.IGNORECASE
            regex = re.compile(query, flags)
        except re.error as e:
            result['status'] = 'FAILED_PARSE'
            result['message'] = 'Invalid regex: ' + str(e)
            return

    needle = query if case_sensitive else query.lower()

    grouped = {}        # rel_path -> {lineno: {'text': str, 'match': bool}}
    overflow = {}       # rel_path -> matches beyond the per-file cap
    total_hits = 0
    searched = 0
    stopped_at_limit = False

    # In a directory search one noisy file (a log, a backup copy) could
    # otherwise take every hit. Each file may use at most a quarter of LIMIT,
    # never fewer than 3; the rest are counted, not shown. EXPECT_HITS needs
    # the true count, so it switches the cap off.
    per_file_cap = limit
    if os.path.isdir(abs_path) and 'EXPECT_HITS' not in directives:
        per_file_cap = max(3, limit // 4)

    for path in _iter_files(root, abs_path, exts, scan_stats):
        try:
            rel = os.path.relpath(path, root)
        except Exception:
            rel = path

        if path_filter and path_filter not in rel:
            continue
        if _path_excluded(rel, exclude_terms):
            continue
        if not _name_matches_globs(rel, globs):
            continue
        rel = _shown_path(target, rel)

        try:
            text = read_text(path)
        except Exception:
            continue

        searched += 1
        lines = text.splitlines()
        file_matches = 0

        for idx, line in enumerate(lines):
            lineno = idx + 1

            if match_mode == 'regex':
                matched = regex.search(line) is not None
            elif match_mode == 'fuzzy':
                matched = _fuzzy_match(query, line)
            else:
                hay = line if case_sensitive else line.lower()
                matched = needle in hay

            if not matched:
                continue

            file_matches += 1
            if file_matches > per_file_cap:
                overflow[rel] = overflow.get(rel, 0) + 1
                continue

            file_hits = grouped.setdefault(rel, {})

            if context:
                start = max(1, lineno - context)
                end = min(len(lines), lineno + context)
                for ctx_lineno in range(start, end + 1):
                    ctx_text = lines[ctx_lineno - 1].rstrip()
                    is_match = ctx_lineno == lineno
                    existing = file_hits.get(ctx_lineno)
                    if existing:
                        existing['match'] = existing.get('match', False) or is_match
                    else:
                        file_hits[ctx_lineno] = {'text': ctx_text, 'match': is_match}
            else:
                file_hits[lineno] = {'text': line.rstrip(), 'match': True}

            total_hits += 1
            if total_hits >= limit:
                stopped_at_limit = True
                break

        if stopped_at_limit:
            break

    files_hit = len(grouped)

    header = [
        "SEARCH %r in %s [%d hit%s across %d file%s scanned, %d file%s hit]" % (
            query,
            target,
            total_hits, '' if total_hits == 1 else 's',
            searched, '' if searched == 1 else 's',
            files_hit, '' if files_hit == 1 else 's',
        ),
    ]
    header.append('EXT=' + _describe_exts(exts))
    header.extend(_scope_notes(exts, scan_stats))
    header.append(_match_label(match_mode, case_sensitive))
    if path_filter:
        header.append('FILTER=%r' % path_filter)
    if globs:
        header.append('GLOB=%r' % ','.join(globs))
    if exclude_terms:
        header.append('EXCLUDE=%r' % ','.join(exclude_terms))
    header.append('LIMIT=%d' % limit)
    if context:
        header.append(_context_label(context))
    if stopped_at_limit:
        header.append('(limit reached, results may be incomplete)')
    if overflow:
        hidden = sum(overflow.values())
        header.append('(per-file cap %d: %d more hit%s in %d file%s not shown)' % (
            per_file_cap,
            hidden, '' if hidden == 1 else 's',
            len(overflow), '' if len(overflow) == 1 else 's',
        ))

    out = ['\n'.join(header)]

    flat_hits = []
    if not grouped:
        out.append('(no hits)')
    else:
        for rel in sorted(grouped):
            if overflow.get(rel):
                out.append('%s  (+%d more hits here; SEARCH this file to see them)' % (
                    rel, overflow[rel]))
            else:
                out.append(rel)
            for lineno in sorted(grouped[rel]):
                item = grouped[rel][lineno]
                marker = '>' if item.get('match') else ' '
                kind = _classify_text_hit(rel, item.get('text', '')) if item.get('match') else ''
                label = (' [%s]' % kind) if kind and item.get('match') else ''
                out.append('  %s%04d:%s %s' % (marker, lineno, label, item.get('text', '')))
                if item.get('match'):
                    flat_hits.append({
                        'file': rel,
                        'line': lineno,
                        'text': item.get('text', ''),
                        'kind': kind,
                    })

    suggested_reads = _unique_suggested_reads(flat_hits)
    if suggested_reads:
        out.append('')
        out.append('Suggested next reads:')
        for cmd in suggested_reads:
            out.append('- ' + cmd.replace('\n', ' | '))

    result['status'] = 'APPLIED'
    result['message'] = _result_message(total_hits, searched, exts, scan_stats)
    result['preview'] = '\n'.join(out)
    result['data'] = {
        'target': target,
        'query': query,
        'hits': flat_hits,
        'searched': searched,
        'files_hit': files_hit,
        'limit': limit,
        'limit_reached': stopped_at_limit,
        'per_file_cap': per_file_cap,
        'per_file_overflow': dict(overflow),
        'case_sensitive': case_sensitive,
        'match_mode': match_mode,
        'context': context,
        'path_filter': path_filter,
        'exclude_terms': list(exclude_terms),
        'globs': list(globs),
        'suggested_reads': suggested_reads,
        'exts': _exts_for_data(exts),
        'skipped_ext': int(scan_stats.get('skipped_ext') or 0),
        'skipped_dirs': sorted(scan_stats.get('skipped_dirs') or []),
    }
def check_expectations(parsed_op, result):
    """
    Judge EXPECT_HITS after a successful search.

    The count is the number of hits returned, so it is capped by LIMIT.
    When the limit was reached, only lower bounds (>N, >=N) can be judged;
    an exact or upper-bound expectation fails and asks for a higher LIMIT.
    """
    from forge.core.bundle_controls import count_meets, parse_count_expectation

    directives = parsed_op.get('directives') or {}
    if 'EXPECT_HITS' not in directives:
        return

    written = str(directives.get('EXPECT_HITS') or '').strip()

    def fail(message):
        result['status'] = 'FAILED_EXPECTATION'
        result['message'] = 'EXPECT_HITS %s: %s' % (written, message)

    try:
        expectation = parse_count_expectation(written)
    except ValueError as e:
        fail(str(e))
        return

    data = result.get('data') or {}
    count = len(data.get('hits') or [])

    if data.get('limit_reached') and expectation[0] in ('=', '<', '<='):
        fail('LIMIT reached at %d hits, so the true count is unknown; raise LIMIT' % count)
        return

    if not count_meets(count, expectation):
        fail('found %d hits' % count)
        return

    result['message'] = str(result.get('message') or '') + ' · expected %s: met' % written

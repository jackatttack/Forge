"""
Shared file/path safety helpers for Forge.

Role: clean · Part of: forge/core

Keep this small and boring. Mutating ops should use the same project-root
checks so safety behaviour is consistent across CREATE/REPLACE/DELETE/MOVE.
"""

import os


def project_root(ctx):
    """Return Forge's explicit project filesystem boundary."""
    from forge.core.environment import path_from_ctx

    return path_from_ctx(
        ctx,
        'project_root',
    )


# ---------------------------------------------------------------------------
# Named roots
#
# Forge resolves every path against exactly one root. By default that is
# project_root, unchanged. A path may instead opt in to a configured
# additional root using a "name:" prefix:
#
#     projects/app.py          -> project_root (default, unchanged)
#     icloud:tools/patcher.py  -> the root configured as "icloud"
#
# Named roots come from environment['roots'], a plain {name: absolute_path}
# mapping supplied by configuration. An unknown or unconfigured name is an
# error rather than a silent fall back to project_root, because silently
# writing to the wrong tree is the one failure this must never produce.
# ---------------------------------------------------------------------------

ROOT_SEPARATOR = ':'


def split_root_prefix(rel_path):
    """
    Split "name:relative/path" into (root_name, relative_path).

    Returns (None, rel_path) when no prefix is present, which is the
    ordinary case. A Windows-style drive letter is not a concern here
    because Forge paths are always project-relative and POSIX-shaped.
    """
    text = str(rel_path or '').strip()

    if ROOT_SEPARATOR not in text:
        return None, text

    name, _, remainder = text.partition(ROOT_SEPARATOR)
    name = name.strip()

    # A separator inside a path segment ("a/b:c") is not a root prefix.
    if not name or os.sep in name or '/' in name:
        return None, text

    # "app.py::main" is an AST target on a root-level file. The first
    # colon belongs to "::", so it is not a root separator.
    if remainder.startswith(ROOT_SEPARATOR):
        return None, text

    return name, remainder.strip()


def named_roots(ctx):
    """Return the configured {name: absolute_path} mapping, possibly empty."""
    from forge.core.environment import from_ctx

    roots = (from_ctx(ctx) or {}).get('roots') or {}

    if not isinstance(roots, dict):
        return {}

    return roots


def resolve_root(ctx, rel_path):
    """
    Return (root, relative_path, error) for one requested path.

    Without a prefix this returns project_root and the path unchanged, so
    existing behaviour is exactly preserved.
    """
    name, remainder = split_root_prefix(rel_path)

    if name is None:
        return project_root(ctx), remainder, None

    roots = named_roots(ctx)
    target = roots.get(name)

    if not target:
        known = ', '.join(sorted(roots)) or 'none configured'
        return None, remainder, (
            'Unknown root %r (known roots: %s)' % (name, known)
        )

    if not remainder:
        return os.path.abspath(str(target)), '', None

    return os.path.abspath(str(target)), remainder, None


def resolve_under_root(root, rel_path):
    root = os.path.abspath(root)
    rel_path = str(rel_path or '').strip()
    return os.path.abspath(os.path.join(root, rel_path))


def in_root(root, path):
    root_real = os.path.realpath(os.path.abspath(root))
    path_real = os.path.realpath(os.path.abspath(path))
    return path_real == root_real or path_real.startswith(root_real + os.sep)


def safe_target(ctx, rel_path):
    """
    Resolve a requested path to (root, absolute_path, error).

    The path may carry a "name:" root prefix. Without one it resolves
    against project_root exactly as before.
    """
    root, relative, error = resolve_root(ctx, rel_path)

    if error:
        return None, None, error

    abs_path = resolve_under_root(root, relative)

    if not in_root(root, abs_path):
        return root, abs_path, 'Path escapes project root'

    return root, abs_path, None


def read_text(path):
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        return f.read()


def write_text(path, text):
    from forge.core import host_hooks

    parent = os.path.dirname(path)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent)
    host_hooks.before_write(path)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text or '')
    host_hooks.after_write(path)

def read_text_exact(path):
    """
    Return a file's exact UTF-8 text, raising UnicodeDecodeError otherwise.

    Unlike read_text this never replaces undecodable bytes and never
    translates newlines, so a recorded "before" restores byte-for-byte.
    """
    with open(path, 'rb') as handle:
        return handle.read().decode('utf-8')

class CompileBlocked(Exception):
    """Raised when a write is refused because the new text would not compile
    (Python) or parse (a file type a language adapter checks).

    verb is 'compile' or 'parse', for messages: "result would not <verb>".
    """

    def __init__(self, path, lineno, msg):
        self.path = path
        self.lineno = lineno
        self.msg = msg
        self.verb = 'compile' if str(path).endswith('.py') else 'parse'
        super().__init__('%s line %s: %s' % (path, lineno, msg))


def checked_write(path, text):
    """
    Write text, refusing to write a .py file that does not compile.

    The compile check runs BEFORE any disk write, so a failing patch
    never touches the file. Non-.py paths write normally.
    """
    if str(path or '').endswith('.py'):
        try:
            compile(text or '', str(path), 'exec')
        except SyntaxError as e:
            raise CompileBlocked(str(path), e.lineno, e.msg)
    from forge.core import languages

    blocked = languages.check(path, text or '')
    if blocked:
        raise CompileBlocked(str(path), blocked[0], blocked[1])
    write_text(path, text)


def touched_file(
    rel, before, after, existed_before=True, existed_after=True, root='',
):
    """
    Describe a text-file change, including absence versus empty content.

    ``root`` is the name of the configured root the path belongs to, or
    empty for the project root. It is recorded separately rather than
    left as a prefix on ``rel`` so recovery can resolve the path against
    the tree it was actually written to.
    """
    return {
        'rel': rel,
        'root': str(root or ''),
        'before': before or '',
        'after': after or '',
        'existed_before': bool(existed_before),
        'existed_after': bool(existed_after),
        'kind': 'file',
    }


def record_touched(ctx, result, touched):
    """Append a completed change to both operation and run records."""
    result.setdefault('touched', []).append(touched)
    run = (ctx or {}).get('run')
    if run is not None:
        run.setdefault('touched_files', []).append(touched)


# --- exact text edits ---------------------------------------------------------
#
# Text-editing operations load a file with load_for_edit, transform the text
# view, then commit_edit and record edit_change. The original bytes are kept
# exactly, so REVERT restores them; untouched line endings and any BOM are
# written back as they were; the write is staged and atomically installed
# after checking the file has not changed since it was loaded.

class NotTextFile(ValueError):
    """Raised when a text edit targets a file that is not valid UTF-8."""

    def __init__(self, path):
        super().__init__(
            'Not valid UTF-8 text, so it cannot be edited as text: %s. '
            'Nothing was changed. WRITE with CONFIRM: overwrite can replace '
            'the whole file.' % path
        )


def load_for_edit(path):
    """Load a text file for editing, keeping what is needed to write it back.

    Returns a dict:
        path, existed  the file and whether it existed (always True here)
        text           the editing view
        newline        '\\r\\n' when the view must be converted back on commit
        original       exact content description of the bytes on disk

    When every line break in the file is CRLF, the view uses LF so bundle
    text (always LF) matches, and commit_edit converts back. Files with LF
    or mixed line endings are edited exactly as stored, because converting
    a mixed file would change lines the edit never touched. A BOM stays in
    the view as U+FEFF and is written back unchanged.
    """
    from forge.core.file_content import text_content

    with open(path, 'rb') as handle:
        data = handle.read()
    try:
        exact = data.decode('utf-8')
    except UnicodeDecodeError:
        raise NotTextFile(path)

    crlf_count = data.count(b'\r\n')
    all_crlf = crlf_count > 0 and crlf_count == data.count(b'\n')
    return {
        'path': path,
        'existed': True,
        'text': exact.replace('\r\n', '\n') if all_crlf else exact,
        'newline': '\r\n' if all_crlf else '\n',
        'original': text_content(exact),
    }


def load_for_overwrite(ctx, path):
    """Load any existing file that WRITE may replace in full.

    Text files are described exactly as text. Anything else is kept as a
    byte snapshot in the run's content store, so REVERT can restore it.
    WRITE replaces the whole file, so no line-ending conversion applies.
    """
    try:
        source = load_for_edit(path)
    except NotTextFile:
        from forge.core.content_records import run_content_store
        from forge.core.file_content import ContentStore

        run = (ctx or {}).get('run')
        store = run_content_store(run) if run is not None else ContentStore()
        source = {
            'path': path,
            'existed': True,
            'text': None,
            'original': store.capture(path),
        }
    source['newline'] = '\n'
    return source


def new_file_source(path):
    """Describe a file that does not exist yet, for commit_edit."""
    from forge.core.file_content import text_content

    return {
        'path': path,
        'existed': False,
        'text': '',
        'newline': '\n',
        'original': text_content(''),
    }


def commit_edit(source, text, compile_python=True):
    """Write the edited view back exactly and return its content description.

    Raises CompileBlocked before touching disk when a .py result would not
    compile, and OSError when the file changed since it was loaded or the
    staged write fails. In every failure case the file is left as it was.
    """
    from forge.core.file_content import atomic_install, matches_file, text_content

    path = source['path']
    text = text or ''
    if source.get('newline') == '\r\n':
        text = text.replace('\r\n', '\n').replace('\n', '\r\n')

    if compile_python and str(path).endswith('.py'):
        try:
            compile(text, str(path), 'exec')
        except SyntaxError as e:
            raise CompileBlocked(str(path), e.lineno, e.msg)

    if compile_python:
        # Other file types are checked by their language adapter when one
        # is configured (core/languages.py). A file that did not parse
        # before the edit is left to the edit: only new breakage is refused.
        from forge.core import languages

        blocked = languages.check(path, text, before=source.get('text'))
        if blocked:
            raise CompileBlocked(str(path), blocked[0], blocked[1])

    def still_as_loaded():
        if source['existed']:
            if not matches_file(path, source['original']):
                raise OSError('File changed while it was being edited: ' + path)
        elif os.path.lexists(path):
            raise OSError('File appeared while it was being created: ' + path)

    content = text_content(text)
    atomic_install(path, content, before_replace=still_as_loaded)
    return content


def edit_change(relative, source, written, root=''):
    """Record a committed edit with its exact original and final content."""
    from forge.core.content_records import content_change

    return content_change(
        relative, source['original'], written,
        existed_before=source['existed'], existed_after=True, root=root,
    )


def deletion_change(relative, source, root=''):
    """Record a deleted file with its exact original content."""
    from forge.core.content_records import content_change
    from forge.core.file_content import text_content

    return content_change(
        relative, source['original'], text_content(''),
        existed_before=True, existed_after=False, root=root,
    )

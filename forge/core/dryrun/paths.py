"""
Names, links, and what is at a path right now.

Role: gather, clean · Part of: forge/core/dryrun

state(ctx, name) is one short string for whatever is there. Two equal strings
mean nothing that matters has changed:

    missing             nothing there, and it could be made
    file:<sha256>       an ordinary file
    folder:<sha256>     a folder, by the names and contents of its files
    link                its path goes through a link
    blocked             a file stands where one of its folders should be
    other               a device, a socket, or something too large to look through
"""

import fnmatch
import hashlib
import os
import posixpath


# ----- Editable settings ------------------------------------------------

# The most a dry run copies or reads through for one bundle. Past either limit
# an operation is not shown, and cannot be confirmed.
MOST_FILES = 3000
MOST_BYTES = 60 * 1024 * 1024


class TooMuch(Exception):
    """A folder is over the limits above."""


# ----- Names ------------------------------------------------------------

def clean_path(name):
    """No ./ or .. left, so a path is judged by where it really leads."""
    name = str(name or '').strip()
    if not name or '://' in name:
        return name
    from forge.core.file_safety import split_root_prefix

    root, rest = split_root_prefix(name)
    rest = posixpath.normpath(rest) if rest else ''
    return '%s:%s' % (root, rest) if root else rest


def target_path(op):
    """The file an operation names, without any ::code target."""
    return clean_path(str(op.get('target') or '').split('::', 1)[0])


def full_name(change):
    return ('%s:' % change['root'] if change['root'] else '') + change['rel']


def inside(path, places):
    """True when path is one of places or lies under one."""
    return any(path == place or path.startswith(place + '/') for place in places)


# ----- Where a name leads -----------------------------------------------

def live_path(ctx, name):
    """Return (path, problem). A path through a link is a problem: it is not
    the file its name says, so a person would be shown the wrong thing."""
    from forge.core.file_safety import safe_target, split_root_prefix

    root, path, error = safe_target(ctx, name)
    if error:
        return None, error
    plain = os.path.normpath(os.path.join(
        os.path.realpath(root), split_root_prefix(name)[1]))
    if plain != os.path.realpath(path) or os.path.islink(path):
        return None, 'its path goes through a link, so it is not the file it names'
    return plain, ''


def file_in_the_way(path):
    """The ordinary file standing where a folder of path should be, or ''."""
    parent = os.path.dirname(path)
    while parent and parent != os.path.dirname(parent):
        if os.path.isdir(parent):
            return ''
        if os.path.lexists(parent):
            return parent
        parent = os.path.dirname(parent)
    return ''


# ----- What is there ----------------------------------------------------

def state(ctx, name):
    path, problem = live_path(ctx, name)
    if problem:
        return 'link'
    try:
        if os.path.isfile(path):
            return 'file:' + file_sha(path)
        if os.path.isdir(path):
            return 'folder:' + folder_sha(path)
        if os.path.lexists(path):
            return 'other'
    except (OSError, TooMuch):
        return 'other'
    return 'blocked' if file_in_the_way(path) else 'missing'


def file_sha(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for piece in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(piece)
    return digest.hexdigest()


def folder_sha(top):
    """One hash for the files under a folder. What COPY always leaves behind,
    such as __pycache__, is left out, so running a script does not look like a
    change to its folder."""
    from forge.core.file_transfer import DEFAULT_EXCLUDES

    rows, size = [], 0
    for relative, path in folder_files(top):
        if any(fnmatch.fnmatchcase(part, pattern) for part in relative.split('/')
               for pattern in DEFAULT_EXCLUDES):
            continue
        if os.path.islink(path) or not os.path.isfile(path):
            rows.append((relative, 'odd'))
            continue
        size += os.path.getsize(path)
        if size > MOST_BYTES:
            raise TooMuch('more than %d MB' % (MOST_BYTES // 1024 // 1024))
        rows.append((relative, file_sha(path)))
    return hashlib.sha256(repr(rows).encode('utf-8', 'backslashreplace')).hexdigest()


def folder_files(top):
    """[(relative name, path)] for every file and link under top, sorted."""
    found = []
    for folder, folders, names in os.walk(top):
        links = [name for name in folders if os.path.islink(os.path.join(folder, name))]
        for name in names + links:
            path = os.path.join(folder, name)
            found.append((os.path.relpath(path, top).replace(os.sep, '/'), path))
            if len(found) > MOST_FILES:
                raise TooMuch('more than %d files' % MOST_FILES)
    return sorted(found)

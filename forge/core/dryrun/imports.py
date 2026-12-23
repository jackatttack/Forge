"""
The project files a script would load, as far as its import lines tell.

Role: gather · Part of: forge/core/dryrun · Pure

    loaded_by(name, folders, look)
        {'loads': [paths], 'loads_all': False when the list was cut short,
         'unread': [paths whose own imports could not be read]}

look(path) gives a real path to read, or ''. Names are found the way RUN sets up
Python's path: the project folder, then PATHS, then the script's own folder. A
name found in none of them is an installed package and is not listed. An import
made up while running (importlib, exec) cannot be seen from here.
"""

import ast
import posixpath


# ----- Editable settings ------------------------------------------------

# Loaded files followed for one script. Past it, the review says so.
MOST_LOADED = 200


def loaded_by(name, folders, look):
    seen = {}

    def look_once(path):
        if path not in seen:
            seen[path] = look(path)
        return seen[path]

    return _follow(name, folders, look_once)


def _follow(name, folders, look):
    places = [''] + [folder for folder in folders if folder]
    places.append(posixpath.dirname(name))
    waiting, found, unread, whole = [name], [], [], True
    while waiting:
        current = waiting.pop(0)
        for module in _modules(current, look, unread):
            for path in _files(module, current, places, look):
                if path in found or path == name:
                    continue
                if len(found) >= MOST_LOADED:
                    whole = False
                    continue
                found.append(path)
                waiting.append(path)
    return {'loads': sorted(found), 'loads_all': whole, 'unread': unread}


def _modules(path, look, unread):
    """[(dots, dotted name)] for every import line in the file."""
    try:
        with open(look(path), 'rb') as handle:
            parsed = ast.parse(handle.read())
    except (OSError, SyntaxError, ValueError, RecursionError):
        unread.append(path)
        return []
    wanted = []
    for node in ast.walk(parsed):
        if isinstance(node, ast.Import):
            wanted += [(0, each.name) for each in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ''
            wanted.append((node.level, base))
            wanted += [(node.level, (base + '.' + each.name).strip('.'))
                       for each in node.names if each.name != '*']
    return wanted


def _files(module, importer, places, look):
    dots, dotted = module
    if dots:
        folder = posixpath.dirname(importer)
        for _ in range(dots - 1):
            folder = posixpath.dirname(folder)
        places = [folder]
    parts = [part for part in dotted.split('.') if part]
    for place in places:
        found, folder = [], place
        for index, part in enumerate(parts):
            folder = posixpath.join(folder, part)
            for path in (folder + '/__init__.py', folder + '.py'):
                if look(path):
                    found.append(path)
                    break
        if found:
            return found
    return []

"""List a tree's ordinary files, and refuse anything that could lead outside.

Role: gather, clean · Part of: tools/off_device · Pure

    files, left_out = list_files(root)
        files      {"folder/name.py": Path}, the ones compared and sent
        left_out   ["local", ".git"], present but never looked into

    check_name(name)          a path a bundle can name safely
    check_place(root, name)   and that leads to an ordinary file, or to none

A symbolic link, a linked folder, a file with a second name (a hard link), a
pipe or a device raises UnsafeFile. None is ever followed or read, because its
content may belong to something outside the desk. Files are refused by name, so
that the person working there can decide what each one should have been.

This guards against accidents. It does not hold against a program that swaps a
file for a link between this check and the read that follows it.
"""

from pathlib import Path
from unicodedata import category
import os
import stat


# ---- Settings (editable) -----------------------------------------------

IGNORE = {"__pycache__", "local"}     # and anything hidden
MOST_SHOWN = 10                       # problems named in one message


# ---- Rules (do not tune) -----------------------------------------------

# Unicode kinds no path may hold: control characters, line and paragraph
# separators, and bytes that are not UTF-8. They could end a bundle's line.
UNSEEN = ("Cc", "Zl", "Zp", "Cs")


class UnsafeFile(ValueError):
    """Something here is not an ordinary file or folder of its own."""


def hidden(name):
    """True for a path that is never compared or sent."""
    return any(part in IGNORE or part.startswith(".")
               for part in name.split("/"))


# ---- Looking through a tree --------------------------------------------

def list_files(root):
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise UnsafeFile("%s is missing, or is not a folder of its own" % root)
    files, left_out, problems = {}, [], []
    waiting = [root]
    while waiting:
        for entry in sorted(os.scandir(waiting.pop()), key=lambda e: e.name):
            path = Path(entry.path)
            name = path.relative_to(root).as_posix()
            if hidden(name):
                left_out.append(name)
            elif entry.is_dir(follow_symlinks=False):
                waiting.append(path)
            elif trouble(path):
                problems.append("%s %s" % (name, trouble(path)))
            else:
                files[name] = path
    if problems:
        more = len(problems) - MOST_SHOWN
        raise UnsafeFile(
            "Only ordinary files can be used in %s:\n    %s%s\nReplace each "
            "with a real copy, or move it out." % (
                root, "\n    ".join(problems[:MOST_SHOWN]),
                "\n    and %d more" % more if more > 0 else ""))
    return dict(sorted(files.items())), sorted(left_out)


def trouble(path):
    """Why this path is not an ordinary file of its own, or ''."""
    details = path.lstat()
    if stat.S_ISLNK(details.st_mode):
        return "is a link to " + os.readlink(str(path))
    if not stat.S_ISREG(details.st_mode):
        return "is not a regular file"
    if details.st_nlink > 1:
        return "has another name elsewhere (a hard link)"
    return ""


# ---- One path ----------------------------------------------------------

def check_name(name):
    """Refuse a name that could leave the tree or be misread in a bundle."""
    if (not name or ":" in name or "\\" in name or name != name.strip()
            or any(category(letter) in UNSEEN for letter in name)
            or any(part in ("", ".", "..") for part in name.split("/"))):
        raise UnsafeFile("%r is not a plain path inside the desk" % name)


def check_place(root, name):
    """Refuse a path that passes through a link or ends at anything odd."""
    check_name(name)
    path = Path(root)
    for part in name.split("/")[:-1]:
        path = path / part
        if path.is_symlink() or (path.exists() and not path.is_dir()):
            raise UnsafeFile("%r is not a plain path inside the desk: %s is "
                             "not a folder of its own" % (name, path.name))
    path = path / name.split("/")[-1]
    if os.path.lexists(str(path)) and trouble(path):
        raise UnsafeFile("%r is not a plain path inside the desk: it %s"
                         % (name, trouble(path)))
    return path
"""Assignments, kept in Forge's own folder on the phone.

Role: store · Part of: forge_workspaces

    <forge home>/workspaces/assignments/<id>.json    what was handed out

The copy of an assignment inside a pack is only a copy. These are the ones a
delivery is checked against, and no pack or project folder holds them. Only the
owner's own commands write them: pack, allow and close. What became of each
delivery is not kept here (history.py).
"""

from pathlib import Path
import json
import os
import re
import tempfile


# ---- Rules (do not tune) -----------------------------------------------

NAME = re.compile(r"[A-Za-z0-9_-]{1,100}$")


def place(home, kind, name=""):
    if name and not NAME.match(name):
        raise ValueError("Not a usable name: %r" % name[:80])
    folder = Path(home) / "workspaces" / kind
    return folder / (name + ".json") if name else folder


def save(home, kind, name, record):
    """Write beside the old copy, then swap, so neither is ever half there."""
    path = place(home, kind, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_whole(path, json.dumps(record, indent=1).encode("utf-8"))


def write_whole(path, data):
    handle, partial = tempfile.mkstemp(prefix=".partial-", dir=str(path.parent))
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
        os.replace(partial, str(path))
    except BaseException:
        os.unlink(partial)
        raise


def load(home, kind, name):
    """The record, or None when there is none. Damage raises ValueError."""
    path = place(home, kind, name)
    if not path.is_file():
        return None
    record = json.loads(path.read_text(encoding="utf-8"))
    if kind == "assignments" and record.get("format") == 1:
        record["pack_run"] = record.get("run")
        record["run"] = []
        record["format"] = 2
    return record


def names(home, kind):
    """Newest first."""
    folder = place(home, kind)
    found = list(folder.glob("*.json")) if folder.is_dir() else []
    return [path.stem for path in
            sorted(found, key=lambda path: path.stat().st_mtime, reverse=True)]

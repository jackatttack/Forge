"""Bring an agent's copy up to date without another pack.

Role: gather, clean · Part of: forge_workspaces

    changed = look(root, record, held)     what differs from what the agent holds
    text = write_sync(record, changed, stamp)

A sync is a text file laid out as a Forge bundle: one WRITE for each file, whole.
It is for the agent's desk.py and never for a phone. Its first operation is
WORKSPACE arrived, which a phone refuses, and then nothing after it runs.

held is {path: sha256} as packed, moved on by every delivery applied since. Syncs
already made are not counted, because nobody here knows if one was ever attached.
So each sync holds everything since the pack, and only the latest is needed.

The first operation carries JSON:

    assignment   its id and terms now, so the agent's copy is not out of date
    files        {path: sha256} of each file sent
    gone         files the phone no longer has
    withheld     files that look as if they hold a key: named, never sent
    folders      {folder: digest} of every file in the assignment, so that the
                 agent can prove its whole copy matches and not only these files
    encoded      {path: base64} for what a WRITE cannot carry exactly
"""

from pathlib import Path
import base64
import hashlib
import io
import json
import re
import zipfile

from forge.core.app_identity import KNOWN_APPS, detect_app

import forge_workspace_packing as packing
import forge_workspace_selection as selection


# ---- Settings (editable) -----------------------------------------------

TEXT_NAME, ZIP_NAME = "workspace_sync.txt", "workspace_sync.zip"
MOST_TEXT = 100000                 # bytes. A longer sync is zipped


# ---- What changed ------------------------------------------------------

def look(root, record, held):
    root = Path(root)
    names = selected(root, record)
    names |= {name for name in held if ":" not in name and is_plain(root / name)}
    current, contents, withheld = {}, {}, []
    for name in sorted(names):
        data = (root / name).read_bytes()
        version = hashlib.sha256(data).hexdigest()
        if held.get(name) != version and packing.KEYS.search(data):
            withheld.append(name)
            continue
        current[name] = version
        if held.get(name) != version:
            contents[name] = data
    gone = sorted(name for name, version in held.items()
                  if version and ":" not in name and name not in names)
    return {"current": current, "contents": contents, "gone": gone,
            "withheld": withheld}


def selected(root, record):
    """What a pack of this assignment would take now."""
    rows = [(role, path) for role in ("own", "reference", "run")
            for path in record.get(role, []) if (root / path).exists()]
    request = {"rows": rows, "extras": record.get("extras", [])}
    return set(selection.gather_for_pack(root, request)[0])


def is_plain(path):
    return path.is_file() and not path.is_symlink()


def folders(versions):
    """{folder: digest of its files}. tools/off_device/sync_in.py has the same
    function, and a test holds the two together."""
    rows = {}
    for name in sorted(versions):
        rows.setdefault(name.rpartition("/")[0], []).append(
            "%s %s\n" % (name, versions[name]))
    return {folder: hashlib.sha256("".join(lines).encode("utf-8")).hexdigest()[:16]
            for folder, lines in rows.items()}


# ---- Writing it --------------------------------------------------------

def write_sync(record, changed, stamp):
    writes, encoded = [], {}
    for name, data in changed["contents"].items():
        text = as_text(data)
        if text is None:
            encoded[name] = base64.b64encode(data).decode("ascii")
        else:
            writes.append(write_operation(name, text))
    top = {"assignment": {key: record.get(key, []) for key in
                          ("id", "goal", "own", "reference", "run")},
           "stamp": stamp,
           "files": {name: changed["current"][name] for name in changed["contents"]},
           "gone": changed["gone"], "withheld": changed["withheld"],
           "folders": folders(changed["current"]), "encoded": encoded}
    app = detect_app()
    first = "%sWORKSPACE arrived %s\nBEGIN_BODY\n%s\nEND_BODY\n" % (
        "ENV: %s\n\n" % app if app in KNOWN_APPS else "",
        record["id"], json.dumps(top, indent=1))
    return "\n".join([first] + writes)


def as_text(data):
    """The text, if a WRITE can carry it exactly, or None."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    ending = text[len(text.rstrip()):]
    odd = re.search(r"[\x00-\x08\x0b-\x1f\x7f\x85\u2028\u2029\ufeff]", text)
    return None if odd or not text.strip() or ending not in ("", "\n") else text


def write_operation(name, text):
    tag = ""
    if re.search(r"^(BEGIN|END)_", text, re.M):
        tag = "raw"
        while "@" + tag in text:
            tag += "x"
        tag = " @" + tag
    return "WRITE %s\n%sBEGIN_BODY%s\n%s\nEND_BODY%s\n" % (
        name, "FINAL_NEWLINE: yes\n" if text.endswith("\n") else "",
        tag, text.rstrip(), tag)


def as_file(text):
    """(name, bytes, the name it makes out of date)."""
    data = text.encode("utf-8")
    if len(data) <= MOST_TEXT:
        return TEXT_NAME, data, ZIP_NAME
    holder = io.BytesIO()
    with zipfile.ZipFile(holder, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as out:
        out.writestr(TEXT_NAME, data)
    return ZIP_NAME, holder.getvalue(), TEXT_NAME

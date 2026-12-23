"""Bring a desk up to date from the phone's WORKSPACE sync, without a new pack.

Role: gather, clean, store · Part of: tools/off_device · Pure

    done = bring_in(desk, path, keep=())

path is workspace_sync.txt, or the .zip that holds one when it is long. It carries
whole files, each with its sha256, and a digest of every folder in the assignment.
So this proves two things before anything on disk changes: each file arrived
undamaged, and with them the whole of phone matches the real one.

A file changed both here and on the phone stops the sync. Nobody can say from here
which is right. Named in keep, phone takes the phone's version and work keeps
yours. bundle would then replace theirs with yours, so join the two by hand first.

work is updated before phone. If this is cut off between them, running it again
finishes the job.
"""

from pathlib import Path
import base64
import hashlib
import json
import os
import re
import tempfile
import zipfile

from phone_mirror import (LANDING, fingerprint, recover_phone, replace_phone,
                          scratch_copy)
from plain_files import check_place, hidden, list_files


# ---- Rules (do not tune) -----------------------------------------------

TEXT_NAME = "workspace_sync.txt"
RECORD = "off_device.json"
STAMP = re.compile(r"\d{8}_\d{6}(_\d+)*$")


class SyncError(ValueError):
    """The sync cannot be used. Nothing was changed."""


# ---- Reading it --------------------------------------------------------

def read_sync(path):
    """(details, {name: bytes}), every file held to its sha256."""
    from desk import parse
    rows = parse(read_text(Path(path)))
    if not rows or rows[0]["op"] != "WORKSPACE" or not re.match(
            r"arrived \S+$", rows[0]["target"]):
        raise SyncError("This is not a sync: it does not start with WORKSPACE arrived")
    details = json.loads(rows[0]["BODY"])
    if not STAMP.match(details["stamp"]):
        raise SyncError("The sync does not say which run made it")
    contents = {name: base64.b64decode(data)
                for name, data in details["encoded"].items()}
    for row in rows[1:]:
        if row["op"] != "WRITE" or row["target"] in contents:
            raise SyncError("A sync holds one WRITE for each file, not %s %s"
                            % (row["op"], row["target"]))
        newline = "\n" if row["directives"].get("FINAL_NEWLINE") == "yes" else ""
        contents[row["target"]] = (row["BODY"] + newline).encode("utf-8")
    odd = sorted(set(contents) ^ set(details["files"]))
    if odd:
        raise SyncError("Cut short? The list and the files differ: " + some(odd))
    damaged = [name for name, data in contents.items()
               if digest(data) != details["files"][name]]
    if damaged:
        raise SyncError("Damaged on the way: " + some(damaged))
    return details, contents


def read_text(path):
    """Exactly as sent, whatever line endings this computer prefers."""
    try:
        if zipfile.is_zipfile(str(path)):
            with zipfile.ZipFile(str(path)) as archive:
                if archive.namelist() != [TEXT_NAME]:
                    raise SyncError("This zip is not a sync. Use open for a pack.")
                return archive.read(TEXT_NAME).decode("utf-8")
        return path.read_bytes().decode("utf-8").replace("\r\n", "\n")
    except (OSError, UnicodeDecodeError) as error:
        raise SyncError("%s cannot be read: %s" % (path, error))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def some(names):
    names = sorted(names)
    return ", ".join(names[:10]) + (
        " and %d more" % (len(names) - 10) if len(names) > 10 else "")


# ---- Checks ------------------------------------------------------------

def check_assignment(record, details):
    ours, theirs = record.get("assignment") or {}, details["assignment"]
    if ours.get("id") != theirs["id"]:
        raise SyncError("This sync is for assignment %s, and this desk has %s"
                        % (theirs["id"], ours.get("id") or "none"))
    if details["stamp"] < record.get("synced", ""):
        raise SyncError("This sync is from %s, and the desk already has the later "
                        "one from %s" % (details["stamp"], record["synced"]))


def folders(versions):
    """{folder: digest of its files}. forge_local/ops/workspace/sync.py has the
    same function, and a test holds the two together."""
    rows = {}
    for name in sorted(versions):
        rows.setdefault(name.rpartition("/")[0], []).append(
            "%s %s\n" % (name, versions[name]))
    return {folder: hashlib.sha256("".join(lines).encode("utf-8")).hexdigest()[:16]
            for folder, lines in rows.items()}


def covered(name, record, details):
    """Whether the phone counted this file. Others came from ordinary bundles."""
    terms = details["assignment"]
    places = terms["own"] + terms["reference"] + terms["run"]
    if name in record.get("kit", ()):          # came with WORKSPACE, not from there
        return False
    return name not in details["withheld"] and (
        name in record["files"] or name in details["files"]
        or any(name == place or name.startswith(place + "/") for place in places))


def check_whole(tree, record, details):
    here = folders({name: digest(path.read_bytes())
                    for name, path in list_files(tree)[0].items()
                    if covered(name, record, details)})
    wrong = [folder for folder in set(here) | set(details["folders"])
             if here.get(folder) != details["folders"].get(folder)]
    if wrong:
        raise SyncError(
            "Even with this sync, these folders are not as they are on the phone: %s\n"
            "Has every delivery's packet been landed? If so, ask for a new pack."
            % some(wrong))


def both_changed(phone, work, target):
    """Names edited here that the phone has changed too, and not to the same thing."""
    return sorted(name for name, data in target.items()
                  if data != phone.get(name)
                  and work.get(name) not in (phone.get(name), data))


# ---- Bringing it in ----------------------------------------------------

def bring_in(desk, path, keep=()):
    """Raises SyncError, MirrorError or UnsafeFile before anything has changed."""
    desk = Path(desk)
    details, contents = read_sync(path)
    record = json.loads((desk / RECORD).read_text(encoding="utf-8"))
    check_assignment(record, details)
    recover_phone(desk)
    keep_reference(desk)
    target = dict(contents, **dict.fromkeys(details["gone"]))
    if any(hidden(name) for name in target):
        raise SyncError("The sync names a hidden or local file")
    phone, work = (contents_of(desk / side, target) for side in ("phone", "work"))
    both = both_changed(phone, work, target)
    stuck = [name for name in both if name not in keep]
    if stuck:
        raise SyncError("Changed here and on the phone: %s\nTo keep yours in work, "
                        "and join the two by hand, add --keep NAME for each"
                        % ", ".join(stuck))
    before = fingerprint(desk / "phone")
    with scratch_copy(desk, LANDING) as scratch:
        put(scratch, target)
        check_whole(scratch, record, details)
        put(desk / "work", {name: data for name, data in target.items()
                            if name not in both})
        replace_phone(desk, scratch, before, details["stamp"])
    record.update(synced=details["stamp"],
                  assignment=dict(record["assignment"], **details["assignment"]))
    write_whole(desk / RECORD, json.dumps(record, separators=(",", ":")).encode())
    return {"assignment": details["assignment"], "kept": both,
            "withheld": details["withheld"],
            "changed": sorted(name for name in target if target[name] != phone[name]),
            "already": sum(target[name] == phone[name] for name in target)}


def keep_reference(desk):
    """The packed Forge is copied aside before phone moves (forge_reference.py)."""
    from forge_reference import exported_hashes, find_forge
    if exported_hashes(desk):
        find_forge(desk)


def contents_of(tree, names):
    """{name: bytes, or None where there is no file}."""
    paths = {name: check_place(tree, name) for name in names}
    return {name: path.read_bytes() if path.is_file() else None
            for name, path in paths.items()}


def put(tree, target):
    for name, data in target.items():
        path = check_place(tree, name)
        if data is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            write_whole(path, data)
        elif path.is_file():
            path.unlink()


def write_whole(path, data):
    handle, partial = tempfile.mkstemp(prefix=".partial-", dir=str(path.parent))
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
        os.replace(partial, str(path))
    except BaseException:
        os.unlink(partial)
        raise

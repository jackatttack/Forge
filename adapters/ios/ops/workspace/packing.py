"""Make one small archive and the assignment that goes with it.

Role: store · Part of: forge_workspaces

    record, report = make_pack(root, home, request, stamp)

desk.py opens the archive. off_device.json inside it lists every file with its
sha256, and carries a copy of the assignment. Files that look as if they hold a
key are left out and named, whatever they are called.
"""

from datetime import datetime
from importlib.util import find_spec
from pathlib import Path
import hashlib
import io
import json
import re
import sys
import zipfile

from forge.core.app_identity import detect_app

import forge_workspace_outgoing as outgoing
import forge_workspace_records as records
import forge_workspace_selection as selection


# ---- Settings (editable) -----------------------------------------------

NAME = "workspace.zip"                    # one file, replaced by each pack

START = """START HERE

Goal: %(goal)s

You may change: %(own)s
For reading only: %(reference)s
Scripts elsewhere you may run: %(run)s
Everything else is here so that you can work, not to be changed.

1. K=kit/tools/off_device
   unzip %(name)s "tools/off_device/*" -d kit
   python3 -B $K/desk.py open %(name)s DESK
2. python3 -B $K/desk.py brief DESK          one screen: the job, the files, the sizes
   python3 -B $K/desk.py brief DESK PATH     what one file or folder holds
   Then the guide: DESK/work/library/guides/off-device-workspace.md, from
   "Instructions for the autonomous agent"
3. Change files in DESK/work only. Never DESK/phone.
   python3 -B $K/run_tests.py DESK/work PROJECT      a project's own tests
   python3 -B $K/desk.py run DESK SCRIPT ...         one of the owner's own tools
   Both supply stand-ins for Pythonista's modules. Do not write your own.
4. python3 -B $K/desk.py bundle DESK delivery.txt --after after.txt --why why.txt
5. Send delivery.txt. It starts with DRYRUN, so on the phone it changes nothing:
   it shows the person what it would do. Only their own tap applies it.
   Never send FORGE confirm yourself, and never take DRYRUN off.
6. python3 -B $K/desk.py landed DESK delivery.txt packet.txt
   with the packet that comes back after they confirm.
7. If files change on the phone, or you need another to read, ask the owner for
   WORKSPACE sync %(id)s
   and run: python3 -B $K/desk.py sync DESK workspace_sync.txt

Assignment %(id)s. The phone keeps its own copy, and holds a delivery to it:

- A file changed, moved or deleted outside the first list is refused. So is a copy
  from outside both lists, and a script that is in neither the first nor the last.
- Installs, downloads, GIT, URL and REVERT are never part of a delivery. Describe
  what is needed, and the owner sends it in a bundle of its own.
- If the work needs more, stop and say what and why. Only the owner can widen an
  assignment.
"""


# ---- Rules (do not tune) -----------------------------------------------

KEYS = re.compile(rb"ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{40}"
                  rb"|\bsk-[A-Za-z0-9_-]{32}|\bAKIA[0-9A-Z]{16}\b"
                  rb"|-----BEGIN [A-Z ]*PRIVATE KEY-----\s+[A-Za-z0-9+/]{40}")


def make_pack(root, home, request, stamp):
    files, skipped = selection.gather_for_pack(root, request)
    contents, keys = {}, []
    for name in sorted(files):
        data = (Path(root) / name).read_bytes()
        if KEYS.search(data):
            keys.append(name)
        else:
            contents[name] = data
    record = describe(home, request, stamp, files, contents)
    kit = {name: path.read_bytes() for name, path in selection.brought_kit(root).items()}
    contents.update(kit)
    for word in request["extras"]:
        for package in selection.PACKAGES.get(word, ()):
            contents.update(read_package(package))
    contents["assignment/START_HERE.txt"] = start_text(record).encode("utf-8")
    data = zipped(contents, {
        "app": detect_app(), "kit": sorted(kit),
        "packed": record["made"], "python": sys.version.split()[0],
        "asked_for": record["own"] + record["reference"] + record["run"],
        "assignment": {key: record[key] for key in
                       ("id", "goal", "own", "reference", "run", "extras", "made")}})
    where = outgoing.hand_over(root, NAME, data)[1]
    record["archive"] = {"name": NAME, "bytes": len(data), "files": len(contents)}
    records.save(home, "assignments", record["id"], record)
    roles = dict(files, **dict.fromkeys(kit, "kit"))
    return record, where + report(record, roles, skipped, keys, contents)


def describe(home, request, stamp, files, contents):
    """The assignment, with the exact version of every file handed out."""
    first = next(path for role, path in request["rows"] if role == "own")
    base = "%s-%s" % (re.sub(r"[^A-Za-z0-9_]+", "_", first.split("/")[-1]),
                      stamp[4:8] + "-" + stamp[9:13])
    name, count = base, 1
    while records.load(home, "assignments", name) is not None:
        count += 1
        name = "%s-%d" % (base, count)
    return {
        "format": 2, "id": name, "goal": request["goal"], "pack_run": stamp,
        "made": datetime.now().isoformat(timespec="seconds"),
        "own": [path for role, path in request["rows"] if role == "own"],
        "reference": [path for role, path in request["rows"] if role == "reference"],
        "run": [path for role, path in request["rows"] if role == "run"],
        "extras": request["extras"], "state": "open",
        "files": {path: hashlib.sha256(data).hexdigest()
                  for path, data in contents.items()}}


def start_text(record):
    return START % dict(record, name=NAME, own=", ".join(record["own"]),
                        reference=", ".join(record["reference"]) or "nothing extra",
                        run=", ".join(record["run"]) or "none")


def read_package(name):
    """An installed package, without its own tests, or {} if it is not here."""
    spec = find_spec(name)
    if not spec or not spec.submodule_search_locations:
        raise ValueError("%s is not installed here" % name)
    folder = Path(list(spec.submodule_search_locations)[0])
    return {"packages/%s/%s" % (name, path.relative_to(folder).as_posix()):
            path.read_bytes() for path in sorted(folder.rglob("*.py"))
            if not {"tests", "benchmarks"} & set(path.relative_to(folder).parts)}


def zipped(contents, details):
    details["files"] = {name: hashlib.sha256(data).hexdigest()
                        for name, data in contents.items()}
    holder = io.BytesIO()
    with zipfile.ZipFile(holder, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as out:
        for name, data in contents.items():
            out.writestr(name, data)
        out.writestr("off_device.json", json.dumps(details, separators=(",", ":")))
    return holder.getvalue()


def report(record, files, skipped, keys, contents):
    lines = ["Assignment %s" % record["id"], "Goal: " + record["goal"]]
    lines += ["own        " + path for path in record["own"]]
    lines += ["reference  " + path for path in record["reference"]]
    lines += ["may run    " + path for path in record["run"]]
    lines += sizes(files, contents)
    if record["extras"]:
        lines.append("with " + ", ".join(record["extras"]))
    lines += ["LEFT OUT, looks like it holds a key: " + name for name in keys]
    lines += ["left behind, %s: %d" % pair for pair in sorted(skipped.items())]
    lines.append("Only names and well-known key shapes are checked. Look before "
                 "you share anything private.")
    return lines


def sizes(files, contents):
    """One line for each kind of content, before compression, largest first."""
    words = {"own": "to change", "reference": "for reading", "run": "scripts it may run",
             "kit": "added so the work can be done", "": "packages and the assignment"}
    rows = []
    for role, text in words.items():
        mine = [len(data) for name, data in contents.items() if files.get(name, "") == role]
        if mine:
            rows.append((sum(mine), "%d files %s, %.0f KB before compression" % (
                len(mine), text, sum(mine) / 1024)))
    return [line for size, line in sorted(rows, reverse=True)]

"""The assistant's side of off-device work: copy, change, bundle, confirm.

Role: run, check · Part of: tools/off_device · Pure · Entry

Runs in the assistant's own workspace, never on the phone.

    python3 desk.py open off_device.zip DESK     unpack and prove the copy
    python3 desk.py brief DESK [PATH]            the job and the files on one screen
    python3 desk.py run DESK SCRIPT ...          one of the owner's own tools, here
    python3 desk.py changes DESK                 what differs from the phone
    python3 desk.py bundle DESK out.txt --after after.txt --why why.txt
                                                 write a bundle and rehearse it
    python3 desk.py landed DESK out.txt packet.txt
                                                 bring the copy up to date
    python3 desk.py sync DESK workspace_sync.txt
                                                 take in what else changed there

Every bundle starts with DRYRUN. On the phone it changes nothing: it shows what it
would do, and the person's Confirm run applies it. With a pack from WORKSPACE pack
it also names its assignment. landed wants the packet from the confirmed run, and
checks that it names this exact bundle.

A desk is a folder with two trees:

    DESK/phone   the files exactly as they are on the phone. Never edit it.
    DESK/work    the copy to change and test

DESK/packages holds the phone's sympy, for run_tests.py. It never goes back.

bundle compares the two byte for byte and writes the smallest safe edits. Each
is pinned: a new file must still be missing on the phone, and a changed or
deleted one must still be the version packed. Then real Forge rehearses them on
a scratch copy of phone (forge_replay.py), and the result must equal work. That
Forge is the one the pack was made with, kept apart from phone and work in
DESK/forge_reference; --forge CHECKOUT names another (forge_reference.py).
Operations that are not file edits are never run here. They are listed as NOT
REHEARSED. Links and other odd files are refused (plain_files.py), and hidden
or local ones are listed as LEFT OUT.

out.txt must be a new name, outside the desk. An existing file is never
replaced, because landed needs the exact bundle that was sent.

after.txt holds the operations that follow the edits (RUN, PROJECTS, EDITOR).
why.txt has lines "file name | reason", for the WHY on each file.

landed reads the returned packet (receipt.py). Every line must name the
operation and target sent, in order. It replays only the edits the packet says
were APPLIED, through the same Forge, and compares each file's v: hash with the
phone's own, so phone is never a guess, even after a run that stopped halfway.
If anything disagrees, phone is left as it was. It speaks only for the files
those edits touched: what a RUN or a COPY did, or anything else changed on the
phone, stays unknown. If an earlier landed was cut off while it replaced phone,
the next one puts the old phone back first, given proof (phone_mirror.py).

sync takes the file that WORKSPACE sync saves on the phone, instead of a new pack.
It holds whatever changed there since the pack, by anyone, and proves that all of
phone then matches (sync_in.py). A file changed on both sides stops it.

landed exits 0 when the whole delivery was applied, 3 when it was read but the
delivery failed, even if every edit in it landed, and 1 when it was refused and
nothing here changed. It believes packets only from the app the pack was made in:
Pythonista, Juno or PythonIDE. --app unknown lets you practise with a desktop packet
on a throwaway desk.
"""

from contextlib import contextmanager
from pathlib import Path
import argparse
import ast
import difflib
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile


# ---- Settings (editable) -----------------------------------------------

MOST_BLOCKS = 14          # more changed places than this: send the whole file
MOST_CHANGED = 0.8        # or when the blocks are this much of the new file
WHY_LIMIT = 160           # Forge refuses a longer WHY
PHONE_PYTHON = (3, 10)

APPS = ("pythonista", "pythonide", "juno")        # what an ENV: line may name
EDITS = ("WRITE", "REPLACE", "DELETE")
OTHERS = ("RUN", "EDITOR", "PROJECTS", "MEMORY", "FORGE", "READ", "SEARCH",
          "MAP", "INSERT", "COPY", "MOVE", "DIFF", "BRANCH", "RUFF", "TY",
          "KIT", "WORKSPACE")
RECORD = "off_device.json"            # what the phone packed, with hashes
BESIDE = ("packages/", "assignment/")  # in the pack, but not files of the phone's
LANDED_BUT_FAILED = 3   # exit code. 1 is a refusal, 2 a mistyped command
CHANGES_UNSEEN = ("RUN", "INSERT", "COPY", "MOVE", "BRANCH", "RUFF", "KIT")


# ---- Files -------------------------------------------------------------

# The other files of this kit are imported where they are used, not above, so
# that open works from desk.py alone, before the kit has been unpacked.

def tree(root):
    """{name: path} of the ordinary files. Links and oddities stop here."""
    return look_through(root)[0]


def look_through(root):
    from plain_files import UnsafeFile, list_files
    try:
        return list_files(root)
    except UnsafeFile as error:
        raise SystemExit(str(error))


def tell_left_out(desk):
    """Name what is in work but is never compared, so nobody assumes it was."""
    skipped = [name for name in look_through(desk / "work")[1]
               if not name.endswith("__pycache__")]
    if skipped:
        print("LEFT OUT (hidden or local, never compared or sent): "
              + ", ".join(skipped[:10])
              + (" and %d more" % (len(skipped) - 10) if len(skipped) > 10
                 else ""), file=sys.stderr)


def short_hash(data):
    """The v: Forge prints beside a file."""
    return hashlib.sha256(data).hexdigest()[:8]


def changes(desk):
    """[(added, changed or deleted, path)] between phone and work."""
    if not os.path.lexists(str(desk / "phone")):
        raise SystemExit("%s is missing. If landed was cut off, run the same "
                         "landed command again to put it back." % (desk / "phone"))
    phone, work = tree(desk / "phone"), tree(desk / "work")
    found = []
    for name in sorted(set(phone) | set(work)):
        if name not in phone:
            found.append(("added", name))
        elif name not in work:
            found.append(("deleted", name))
        elif phone[name].read_bytes() != work[name].read_bytes():
            found.append(("changed", name))
    return found


# ---- Opening a pack ----------------------------------------------------

def open_pack(pack, desk):
    """Everything is checked in memory, then built beside desk and renamed, so
    a bad pack leaves nothing that looks like a desk."""
    if desk.exists() or desk.is_symlink():
        raise SystemExit("%s exists already. Choose a new folder." % desk)
    details, contents = read_pack(pack)
    holder = Path(tempfile.mkdtemp(prefix=".opening-", dir=str(desk.parent)))
    try:
        stage = holder / "desk"
        (stage / "phone").mkdir(parents=True)
        (stage / RECORD).write_bytes(contents.pop(RECORD))
        for name, data in contents.items():
            side = stage if name.startswith(BESIDE) else stage / "phone"
            (side / name).parent.mkdir(parents=True, exist_ok=True)
            (side / name).write_bytes(data)
        shutil.copytree(str(stage / "phone"), str(stage / "work"))
        if os.path.lexists(str(desk)):
            raise SystemExit("%s appeared while the pack was opening. It was "
                             "left alone." % desk)
        stage.rename(desk)
    finally:
        shutil.rmtree(str(holder), ignore_errors=True)
    print("PASS: %d files match the phone, packed %s, Python %s"
          % (len(details["files"]), details["packed"], details["python"]))
    if details.get("assignment"):
        print("ASSIGNMENT: %(id)s\nGOAL: %(goal)s" % details["assignment"])
        print("READ FIRST: %s" % (desk / "assignment/START_HERE.txt"))


def read_pack(pack):
    """(record, {name: bytes}) if the pack holds what its record lists, no
    more and no less. The hashes show it is undamaged, not who made it."""
    with zipfile.ZipFile(str(pack)) as source:
        names = source.namelist()
        for name in names:
            if ("\\" in name or ":" in name
                    or any(part in ("", ".", "..") for part in name.split("/"))):
                raise SystemExit("Unsafe path in the pack: %r" % name)
        if RECORD not in names or len(set(names)) != len(names):
            raise SystemExit("This is not a pack: %s is missing, or a file is "
                             "in it twice." % RECORD)
        contents = {name: source.read(name) for name in names}
    details = json.loads(contents[RECORD].decode("utf-8"))
    odd = set(details["files"]) ^ (set(names) - {RECORD})
    if odd:
        raise SystemExit("The pack and its record list different files: "
                         + ", ".join(sorted(odd)[:10]))
    wrong = [name for name, value in details["files"].items()
             if hashlib.sha256(contents[name]).hexdigest() != value]
    if wrong:
        raise SystemExit("Damaged in transit: " + ", ".join(wrong[:10]))
    return details, contents


# ---- The assignment ----------------------------------------------------

def read_assignment(desk):
    """The pack's copy of the assignment, or None for an ordinary pack."""
    record = desk / RECORD
    if not record.is_file():
        return None
    return json.loads(record.read_text(encoding="utf-8")).get("assignment")


def packed_in(desk):
    """The app the pack was made in. Older packs do not say: they are Pythonista's."""
    record = desk / RECORD
    details = json.loads(record.read_text(encoding="utf-8")) if record.is_file() else {}
    return details.get("app") or "pythonista"


def fingerprint(text):
    """What Forge calls this bundle: core/dryrun.py's fingerprint, which leaves
    out the ENV: and DRYRUN lines. A test holds the two together."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    while lines and (not lines[0].strip() or lines[0].strip() == "DRYRUN"
                     or lines[0].startswith("ENV:")):
        lines.pop(0)
    return hashlib.sha256("\n".join(lines).rstrip().encode("utf-8")).hexdigest()


def heading(desk):
    """The top of every bundle. The assignment, if any, is its first operation."""
    assignment, app = read_assignment(desk), packed_in(desk)
    top = ("ENV: %s\n" % app if app in APPS else "") + "DRYRUN\n"
    return top + ("\nWORKSPACE deliver %s\n" % assignment["id"] if assignment else "")


def check_scope(desk, found, allowed=()):
    """Stop here if the phone would refuse it. The phone's own record decides; this
    is only its copy, and saves a wasted trip."""
    assignment = read_assignment(desk)
    if not assignment:
        return
    outside = [name for kind, name in found
               if not any(name == place or name.startswith(place + "/")
                          for place in assignment["own"] + list(allowed))]
    if outside:
        raise SystemExit(
            "Outside the assignment, so the phone will refuse it: %s\nTake these out "
            "of work, or tell the owner what is needed and why. Only they can widen "
            "it. After WORKSPACE allow, give the same paths with --allowed."
            % ", ".join(outside))


# ---- Writing the edits -------------------------------------------------

def marker(*texts):
    """Tag a block whose own text has Forge markers in it."""
    if not any(re.search(r"^(BEGIN|END)_", text, re.M) for text in texts):
        return ""
    tag = "raw"
    while any("@" + tag in text for text in texts):
        tag += "x"
    return " @" + tag


def ending(text):
    """The blank end of a text. Forge drops it from every block it reads."""
    return text[len(text.rstrip()):]


def solid(lines):
    """True if a block of these lines keeps its first and last line exactly."""
    return bool(lines and lines[0].strip() and lines[-1].strip()
                and not ending(lines[-1]))


def blocks(old, new):
    """[(old text, new text)], each old text found once and not blank-edged."""
    a, b = old.split("\n"), new.split("\n")
    spans = []
    for kind, i1, i2, j1, j2 in difflib.SequenceMatcher(
            None, a, b, autojunk=False).get_opcodes():
        if kind == "equal":
            continue
        while not (solid(a[i1:i2]) and solid(b[j1:j2])
                   and old.count("\n".join(a[i1:i2])) == 1):
            if i1 == 0 and i2 == len(a):
                return None                      # send the whole file
            if i1 > 0:
                i1, j1 = i1 - 1, j1 - 1
            if i2 < len(a):
                i2, j2 = i2 + 1, j2 + 1
        if spans and i1 <= spans[-1][1] + 1:
            last = spans[-1]
            spans[-1] = (last[0], max(i2, last[1]), last[2], max(j2, last[3]))
        else:
            spans.append((i1, i2, j1, j2))
    return [("\n".join(a[i1:i2]), "\n".join(b[j1:j2]))
            for i1, i2, j1, j2 in spans]


def usable(pairs, old, new):
    """True if these blocks turn old into new, one at a time."""
    if not pairs or len(pairs) > MOST_BLOCKS:
        return False
    if sum(len(x) + len(y) for x, y in pairs) > MOST_CHANGED * len(new):
        return False
    for before, after in pairs:
        if old.count(before) != 1 or "\r" in before + after:
            return False
        old = old.replace(before, after)
    return old == new


def read_exact(path):
    """The text with its line endings as they are."""
    try:
        return path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        raise SystemExit("%s is not text, so a bundle cannot carry it. Make "
                         "it on the phone with a RUN." % path)


def all_windows(text):
    """True if every line ends CRLF. Forge edits such a file as if it were LF
    and puts the endings back."""
    return "\r\n" in text and text.count("\r\n") == text.count("\n")


def whole(name, text, pin, why):
    """A whole file, or stop if a bundle cannot carry it exactly."""
    problem = ("is empty" if not text.strip() else
               "has carriage returns" if "\r" in text else
               "ends with blank lines or spaces" if ending(text) not in ("", "\n")
               else "")
    if problem:
        raise SystemExit("%s %s, and a Forge WRITE cannot carry that. Change "
                         "the file, or make it on the phone with a RUN."
                         % (name, problem))
    tag = marker(text)
    return "WRITE %s\n%s%s%sBEGIN_BODY%s\n%s\nEND_BODY%s\n" % (
        name, why, pin, "FINAL_NEWLINE: yes\n" if ending(text) else "",
        tag, text.rstrip(), tag)


def edits_for(desk, kind, name, why):
    """The operations for one file, each refused if the phone has moved on."""
    from plain_files import UnsafeFile, check_name
    try:
        check_name(name)
    except UnsafeFile as error:
        raise SystemExit(str(error))
    if kind == "added":
        return [whole(name, read_exact(desk / "work" / name),
                      "IF_VERSION: missing\n", why)]
    pin = "IF_VERSION: %s\n" % short_hash((desk / "phone" / name).read_bytes())
    if kind == "deleted":
        return ["DELETE %s\n%s%s" % (name, why, pin)]
    old, new = (read_exact(desk / side / name) for side in ("phone", "work"))
    if all_windows(old) and all_windows(new):
        old, new = old.replace("\r\n", "\n"), new.replace("\r\n", "\n")
        if ending(old) != ending(new):
            raise SystemExit("%s has Windows line endings and a new last line "
                             "ending. A bundle cannot carry that." % name)
    pairs = (blocks(old.rstrip(), new.rstrip())
             if ending(old) == ending(new) else None)
    if not usable(pairs, old, new):
        return [whole(name, read_exact(desk / "work" / name),
                      "CONFIRM: overwrite\n" + pin, why)]
    out = []
    for i, (before, after) in enumerate(pairs):
        tag = marker(before, after)
        out.append("REPLACE %s\n%s%sBEGIN_OLD%s\n%s\nEND_OLD%s\n"
                   "BEGIN_NEW%s\n%s\nEND_NEW%s\n" % (
                       name, why if i == 0 else "", pin, tag, before, tag,
                       tag, after, tag))
    return out


def order(change):
    """New files, then code, then tests, then documents, then removals."""
    kind, name = change
    return (kind == "deleted", name.endswith((".txt", ".md")),
            "/tests/" in name, kind != "added", name)


def reasons(path):
    if not path:
        return {}
    rows = [line.split("|", 1) for line in Path(path).read_text(
        encoding="utf-8").splitlines() if "|" in line]
    return {name.strip(): reason.strip() for name, reason in rows}


# ---- Reading a bundle --------------------------------------------------

def parse(text):
    """[{op, target, directives, BODY, OLD, NEW, text}] in Forge's order. text is
    the operation as written, for forge_replay."""
    lines, found, i = text.split("\n"), [], 0
    start = re.compile(r"(%s)\b ?(.*)$" % "|".join(EDITS + OTHERS))
    while i < len(lines):
        line = lines[i]
        if not line.strip() or line.startswith("ENV:") or line == "DRYRUN":
            i += 1
            continue
        head = start.match(line)
        if not head:
            raise SystemExit("Line %d is not an operation: %s"
                             % (i + 1, line[:80]))
        row = {"op": head[1], "target": head[2].strip(), "directives": {}}
        began = i
        i += 1
        while i < len(lines) and lines[i].strip():
            directive = re.match(r"([A-Z_]+): ?(.*)$", lines[i])
            block = re.match(r"BEGIN_(BODY|OLD|NEW)( @\w+)?$", lines[i])
            if block:
                end = ("END_%s%s" % (block[1], block[2] or "")).split()
                stop = next((n for n in range(i + 1, len(lines))
                             if lines[n].split() == end
                             and not lines[n][:1].isspace()), None)
                if stop is None:
                    raise SystemExit("Line %d opens a block that never closes"
                                     % (i + 1))
                row[block[1]] = "\n".join(lines[i + 1:stop])
                i = stop + 1
            elif directive:
                if directive[1] in row["directives"]:
                    raise SystemExit("%s twice in %s %s" % (
                        directive[1], row["op"], row["target"]))
                row["directives"][directive[1]] = directive[2]
                i += 1
            else:
                raise SystemExit("Line %d is not understood: %s"
                                 % (i + 1, lines[i][:80]))
        if len(row["directives"].get("WHY", "")) > WHY_LIMIT:
            raise SystemExit("WHY is too long for " + row["target"])
        row["text"] = "\n".join(lines[began:i])
        found.append(row)
    return found


@contextmanager
def mirror_errors(kept=""):
    """Say what went wrong in one line, not a traceback."""
    from phone_mirror import MirrorError
    from plain_files import UnsafeFile
    try:
        yield
    except (MirrorError, UnsafeFile) as error:
        raise SystemExit(str(error) + kept)


def forge_versions(desk, tree, rows, forge):
    """Replay edits with real Forge. Returns the version each one left."""
    from forge_reference import find_forge
    from forge_replay import ReplayError, replay
    try:
        runtime, origin = find_forge(desk, forge)
        versions = replay(runtime, tree, rows)
    except ReplayError as error:
        raise SystemExit(str(error))
    if rows:
        print("Edits replayed by Forge in %s (%s)" % (runtime, origin))
    return versions


def rehearse(desk, text, forge=None):
    """Run the edits on a copy of phone and compare every byte with work."""
    from phone_mirror import REHEARSAL, scratch_copy
    from plain_files import hidden
    rows = parse(text)
    edits = [row for row in rows if row["op"] in EDITS]
    names = {row["target"].split("::")[0] for row in edits}
    for row in rows:
        if row["op"] == "PROJECTS" and "BODY" in row:
            json.loads(row["BODY"])
    with mirror_errors(), scratch_copy(desk, REHEARSAL) as scratch:
        forge_versions(desk, scratch, edits, forge)
        unseen = [name for name in sorted(names) if hidden(name)]
        if unseen:
            raise SystemExit("%s is in a hidden or left-out folder, which "
                             "the rehearsal does not compare" % unseen[0])
        result, work = tree(scratch), tree(desk / "work")
        wrong = [name for name in sorted(set(result) | set(work))
                 if name not in result or name not in work
                 or result[name].read_bytes() != work[name].read_bytes()]
        if wrong:
            raise SystemExit("The bundle does not give work: "
                             + ", ".join(wrong[:10]))
    check_python(desk, names)
    return rows


def check_python(desk, names):
    """This Python may be newer than the phone's, so check for that one too."""
    for name in sorted(names):
        path = desk / "work" / name
        if name.endswith(".py") and path.exists():
            try:
                ast.parse(path.read_bytes(), feature_version=PHONE_PYTHON)
            except SyntaxError as error:
                raise SystemExit("%s would not compile on the phone's Python: "
                                 "%s" % (name, error))


def make_bundle(desk, out, after, why, forge=None, allowed=()):
    out = Path(out)
    check_output(desk, out)
    found, told = sorted(changes(desk), key=order), reasons(why)
    check_scope(desk, found, allowed)
    if not found and not after:
        raise SystemExit("work is the same as phone, so there is nothing to "
                         "send.")
    parts = [heading(desk)]
    for kind, name in found:
        reason = told.get(name) or told.get(Path(name).name)
        parts += edits_for(desk, kind, name,
                           "WHY: %s\n" % reason if reason else "")
    if after:
        parts.append(Path(after).read_text(encoding="utf-8").strip() + "\n")
    text = "\n".join(parts)
    rows = rehearse(desk, text, forge)
    publish(out, text)
    for kind, name in found:
        print("%-8s %s" % (kind, name))
    print("DRY RUN FIRST: the phone will call this bundle " + fingerprint(text)[:12])
    print("PASS: %d files, %d operations, %.0f KB. The rehearsal gives work."
          % (len(found), len(rows), len(text.encode("utf-8")) / 1024))
    for number, row in enumerate(rows, 1):
        if row["op"] not in EDITS:
            print("NOT REHEARSED: %d. %s %s" % (number, row["op"], row["target"]))
    tell_left_out(desk)
    tell_leftovers(desk)


def check_output(desk, out):
    """The bundle must be a new file, outside the desk. Nothing is touched."""
    if os.path.lexists(str(out)):
        raise SystemExit("%s exists already, and is never replaced. landed "
                         "needs the exact bundle that was sent. Choose a new "
                         "name." % out)
    folder = out.parent.resolve()
    if not folder.is_dir():
        raise SystemExit("There is no folder %s" % out.parent)
    if any(place.samefile(desk) for place in (folder,) + tuple(folder.parents)):
        raise SystemExit("%s is inside the desk. Put the bundle outside it, so "
                         "it cannot become part of the work." % out)


def publish(out, text):
    """Write the whole file under another name, then give it its own. If this
    fails or is killed, nothing called out is left to be sent by mistake."""
    partial = None
    try:
        handle, partial = tempfile.mkstemp(prefix=".partial-",
                                           dir=str(out.parent))
        with os.fdopen(handle, "wb") as stream:
            stream.write(text.encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        # Keep mkstemp's private permissions for the completed delivery.
        name_new_file(partial, out)
    except OSError as error:
        raise SystemExit("The bundle could not be written to %s: %s"
                         % (out, error))
    finally:
        if partial:
            try:
                os.unlink(partial)
            except OSError:
                pass        # gone already, or harmless under that name


def name_new_file(partial, out):
    """Give a finished file its name, but never an existing file's name."""
    try:
        os.link(partial, str(out))
    except FileExistsError:
        raise SystemExit("%s appeared while this was running. It was left "
                         "alone, and no bundle was written." % out)
    except OSError:                      # some disks have no hard links
        if os.path.lexists(str(out)):
            raise
        os.rename(partial, str(out))


# ---- After the packet --------------------------------------------------

def landed(desk, bundle, packet, forge=None, app=None):
    """Replay what the packet proves was applied, checked by its versions.

    Returns True if the whole delivery was applied. Only a packet from app,
    or else from where the pack was made, is believed. Nothing on disk is touched until both files have been read and
    agree with each other.
    """
    from phone_mirror import (LANDING, recover_phone, replace_phone,
                              scratch_copy)
    from phone_mirror import fingerprint as mirror_state
    from receipt import (ReceiptError, check_named, confirmed_edits,
                         read_receipt)

    app = app or packed_in(desk)
    sent = read_input(bundle)
    rows = parse(sent)
    try:
        receipt = read_receipt(read_input(packet))
        if receipt["app"] != app:
            raise ReceiptError("This packet is from App: %s, not %s, so it "
                               "says nothing about the phone. To practise on "
                               "a throwaway desk, give --app %s."
                               % (receipt["app"], app, receipt["app"]))
        if "\nDRYRUN\n" in "\n" + sent.split("BEGIN_")[0]:
            check_named(receipt, fingerprint(sent))
        confirmed = confirmed_edits(rows, receipt)
    except ReceiptError as error:
        raise SystemExit("%s\nphone is unchanged." % error)
    with mirror_errors("\nThis packet was not landed."):
        run = recover_phone(desk)
        if run:
            print("RECOVERED: landing run %s was cut off. The phone from "
                  "before it is back." % run)
        before = mirror_state(desk / "phone")
        with scratch_copy(desk, LANDING) as scratch:
            check_replay(desk, scratch, confirmed, forge)
            replace_phone(desk, scratch, before, receipt["run"])
    report_landing(rows, receipt, confirmed)
    tell_leftovers(desk)
    return receipt["status"] == "APPLIED"


def read_input(path):
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise SystemExit("%s cannot be read: %s\nNothing was changed."
                         % (path, error))


def check_replay(desk, scratch, confirmed, forge):
    """Every edit must leave the version the phone reported."""
    try:
        versions = forge_versions(desk, scratch,
                                  [row for row, shown in confirmed], forge)
    except SystemExit as error:
        raise SystemExit("%s\nphone is unchanged. If this packet was landed "
                         "before, nothing is missing." % error)
    for (row, shown), here in zip(confirmed, versions):
        if here != shown:
            raise SystemExit("%s is different on the phone. READ it before "
                             "going on." % row["target"])


def tell_leftovers(desk):
    from phone_mirror import leftovers
    for name in leftovers(desk):
        print("LEFTOVER: %s may be from an interrupted run. Nothing uses it "
              "now, and nothing here will delete it." % (desk / name),
              file=sys.stderr)


def report_landing(rows, receipt, confirmed):
    """The delivery's own result first, then what the mirror now knows."""
    from receipt import APPLIED, other_changes

    sent = sum(row["op"] in EDITS for row in rows)
    files = {row["target"].split("::")[0] for row, version in confirmed}
    print("%s. Run %s, App: %s." % (
        "PASS: the whole delivery was applied"
        if receipt["status"] == APPLIED else "FAILED DELIVERY",
        receipt["run"], receipt["app"]))
    for line, row in zip(receipt["rows"], rows):
        name = "%d. %s %s" % (line["number"], row["op"], row["target"])
        if line["status"] != APPLIED:
            print("NOT DONE: %s (%s)" % (name, line["status"]))
        if (row["op"] in CHANGES_UNSEEN
                and not line["status"].startswith("SKIPPED")):
            print("NOT MIRRORED: %s may have changed files on the phone" % name)
            for changed in {row["target"], row["directives"].get("TO")} & files:
                print("UNSURE: %s was edited and then named by that operation. "
                      "READ it before editing it again" % changed)
    for name in other_changes(confirmed, receipt):
        print("NOT MIRRORED: the phone also changed", name)
    print("CONFIRMED: %d of %d edits, in %d files. phone now has those. No "
          "other file was checked." % (len(confirmed), sent, len(files)))
    if receipt["app"] not in APPS:
        print("NOTE: this packet is not from a phone app.")


# ---- Changes made on the phone -----------------------------------------

def sync(desk, path, keep=()):
    from forge_replay import ReplayError
    from sync_in import SyncError, bring_in
    try:
        with mirror_errors("\nNothing was changed."):
            done = bring_in(desk, path, keep)
    except (SyncError, ReplayError) as error:
        raise SystemExit("%s\nNothing was changed." % error)
    for name in done["changed"]:
        print("%-8s %s" % ("updated" if (desk / "phone" / name).exists()
                           else "removed", name))
    for name in done["kept"]:
        print("KEPT YOURS in work: %s. phone has the owner's. Join them before "
              "you bundle." % name)
    for name in done["withheld"]:
        print("NOT SENT, it looks as if it holds a key: " + name)
    print("PASS: %d files updated, %d were here already. All of phone now matches "
          "the real one." % (len(done["changed"]), done["already"]))
    print("MAY CHANGE: " + ", ".join(done["assignment"]["own"]))
    tell_leftovers(desk)


# ---- The owner's own tools ---------------------------------------------

def run_here(desk, script, words):
    """Run a script from work, with stand-ins where it expects Pythonista. What it
    writes in work is part of the changes, unless it is hidden or local."""
    import subprocess
    from run_tests import helpers
    tree = (desk / "work").resolve()
    path = tree / script
    if not path.is_file():
        raise SystemExit("There is no %s in work. brief shows what is." % script)
    folders, sympy_here = helpers(tree)
    root = tree.joinpath(*Path(script).parts[:2])
    before = changes(desk)
    done = subprocess.run([sys.executable, "-B", str(path)] + words, env=dict(
        os.environ, OFF_DEVICE_TREE=str(tree),
        PYTHONPATH=os.pathsep.join(map(str, folders + [root]))))
    if not sympy_here:
        print("NOTE: sympy is not here, so a small part of it was used instead.")
    for kind, name in changes(desk):
        if (kind, name) not in before:
            print("NOW IN WORK: %s %s" % (kind, name))
    raise SystemExit(done.returncode)


# ---- Command line ------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    for name, places in (("open", ("pack", "desk")), ("changes", ("desk",)),
                         ("brief", ("desk",)), ("run", ("desk",)),
                         ("bundle", ("desk", "out")),
                         ("landed", ("desk", "bundle", "packet")),
                         ("sync", ("desk", "file"))):
        command = commands.add_parser(name)
        for place in places:
            command.add_argument(place, type=Path)
        if name == "bundle":
            command.add_argument("--after")
            command.add_argument("--why")
            command.add_argument("--allowed", action="append", default=[])
        if name == "brief":
            command.add_argument("path", nargs="?")
        if name == "run":
            command.add_argument("script")
            command.add_argument("words", nargs=argparse.REMAINDER)
        if name == "sync":
            command.add_argument("--keep", action="append", default=[])
        if name in ("bundle", "landed"):
            command.add_argument("--forge", type=Path)
        if name == "landed":
            command.add_argument("--app")
    given = parser.parse_args()
    if given.command == "open":
        open_pack(given.pack, given.desk)
    elif given.command == "changes":
        for kind, name in changes(given.desk):
            print("%-8s %s" % (kind, name))
        tell_left_out(given.desk)
    elif given.command == "bundle":
        make_bundle(given.desk, given.out, given.after, given.why,
                    given.forge, given.allowed)
    elif given.command == "brief":
        from brief import brief
        print(brief(given.desk, given.path))
    elif given.command == "run":
        run_here(given.desk, given.script, given.words)
    elif given.command == "sync":
        sync(given.desk, given.file, given.keep)
    elif not landed(given.desk, given.bundle, given.packet, given.forge,
                    given.app):
        raise SystemExit(LANDED_BUT_FAILED)


if __name__ == "__main__":
    main()
"""Keep DESK/phone safe while landed replaces it, and after an interruption.

Role: store · Part of: tools/off_device · Pure

    with scratch_copy(desk, prefix) as copy     a throwaway copy of phone
    replace_phone(desk, copy, before, run)      put the checked copy in
    recover_phone(desk)                         only if phone is missing

The rule: this kit deletes only folders that the same process has just made.
Whatever it finds on disk, whatever its name, it leaves alone and mentions.

landed works in a new folder, DESK/.landing-XXXX. Replacing phone is then:

    1. write swap.json there: who made it, the run, a fingerprint of phone
    2. move  phone                  to  .landing-XXXX/previous
    3. move  .landing-XXXX/phone    to  phone
    4. delete .landing-XXXX

An error at any step puts the old phone back. If the program is killed, phone
is missing only between 2 and 3. recover_phone then moves previous back, and
needs exactly one folder whose swap.json was written here and whose previous
still has the fingerprint written in it. Anything else is refused, with
nothing moved. Killed at any other step, phone is whole, and the folder stays
until a person removes it.
"""

from contextlib import contextmanager
from pathlib import Path
import hashlib
import json
import os
import shutil
import tempfile

from plain_files import UnsafeFile, list_files, trouble


# ---- Rules (do not tune) -----------------------------------------------

LANDING, REHEARSAL = ".landing-", ".rehearsal-"
NOTE = "swap.json"
MADE_BY = "tools/off_device/phone_mirror.py"


class MirrorError(ValueError):
    """phone could not be replaced or recovered safely. Nothing was lost."""


def fingerprint(root):
    """One hash for a tree's names and content."""
    files, left_out = list_files(root)
    whole = hashlib.sha256()
    for name, path in files.items():
        whole.update(json.dumps(
            [name, hashlib.sha256(path.read_bytes()).hexdigest()]).encode())
    whole.update(json.dumps(left_out).encode())
    return whole.hexdigest()


# ---- A copy to work on -------------------------------------------------

@contextmanager
def scratch_copy(desk, prefix):
    list_files(desk / "phone")
    holder = Path(tempfile.mkdtemp(prefix=prefix, dir=str(desk)))
    try:
        # Links can only be in hidden folders by now. They stay links.
        shutil.copytree(str(desk / "phone"), str(holder / "phone"),
                        symlinks=True)
        yield holder / "phone"
    finally:
        # While it holds the old phone, this folder may be the only copy.
        if not os.path.lexists(str(holder / "previous")):
            shutil.rmtree(str(holder), ignore_errors=True)


# ---- Replacing phone ---------------------------------------------------

def replace_phone(desk, copy, before, run):
    """before is phone's fingerprint from when the copy was made."""
    phone, previous = desk / "phone", copy.parent / "previous"
    if fingerprint(phone) != before:
        raise MirrorError("phone changed while this was running. Something "
                          "else is using this desk.")
    write_note(copy.parent / NOTE, {"made_by": MADE_BY, "run": run,
                                    "previous": before})
    try:
        phone.rename(previous)
        copy.rename(phone)
    except BaseException:
        if previous.exists() and not os.path.lexists(str(phone)):
            previous.rename(phone)
        raise
    # phone is complete now, so trouble here must not look like a refusal.
    shutil.rmtree(str(previous), ignore_errors=True)


def write_note(path, details):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(details, stream)
        stream.flush()
        os.fsync(stream.fileno())


# ---- After an interruption ---------------------------------------------

def recover_phone(desk):
    """Put the old phone back if a swap was cut off. Returns the run it was
    for, or None if phone is there and nothing was needed."""
    phone = desk / "phone"
    if os.path.lexists(str(phone)):
        return None
    proven = [(holder, note) for holder, note in
              ((place, proof(place)) for place in sorted(desk.glob(LANDING + "*")))
              if note]
    if len(proven) != 1:
        raise MirrorError(
            "%s is missing, and %d folders prove they hold the old one. "
            "Nothing was moved.\nLook in %s for a folder called previous "
            "inside one starting %s, or for phone.previous from an older kit. "
            "If you are sure of it, rename it to phone yourself. Otherwise "
            "open the original pack in a new folder and land its packets again."
            % (phone, len(proven), desk, LANDING))
    holder, note = proven[0]
    (holder / "previous").rename(phone)
    return note["run"]


def proof(holder):
    """swap.json, if it was written here and still describes previous."""
    note = holder / NOTE
    try:
        if holder.is_symlink() or trouble(note):
            return None
        details = json.loads(note.read_text(encoding="utf-8"))
        if (details["made_by"] == MADE_BY and details["run"]
                and details["previous"] == fingerprint(holder / "previous")):
            return details
    except (OSError, ValueError, KeyError, TypeError, UnsafeFile):
        pass
    return None


def leftovers(desk):
    """Names that may come from an interrupted run. Never removed here."""
    return sorted(path.name for path in desk.iterdir()
                  if path.name.startswith((LANDING, REHEARSAL)))
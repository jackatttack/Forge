"""Choose the Forge that judges a bundle, and keep it from changing.

Role: gather, store · Part of: tools/off_device · Pure

    path, origin = find_forge(desk, given)

DESK/phone moves on: landed brings home whatever the phone accepted, and that
can include dev/forge/repo itself. A Forge changed by this assignment must not
judge the assignment's next bundle. So the Forge that came in the pack is
copied once to DESK/forge_reference, and that copy is the judge from then on.
landed asks for it before it moves phone, so it is always made in time.

Every use checks each file of it against off_device.json, the hashes written
when the pack was made. Nothing in this kit ever updates it.

What this trusts: off_device.json, and so the pack. The hashes show that this
is the Forge that was exported. They do not show that the export was good, nor
that it is the version installed on the phone.

If the check fails, open the original pack again in a new folder, then either
work there, or give --forge NEW/phone/dev/forge/repo here.
"""

from importlib.util import find_spec
from pathlib import Path
import hashlib
import json
import os
import shutil
import tempfile

from forge_replay import ReplayError
from plain_files import UnsafeFile, check_place, list_files


# ---- Rules (do not tune) -----------------------------------------------

RECORD = "off_device.json"                   # what the phone packed
CHECKOUT = "dev/forge/repo"                  # where a pack carries Forge
REFERENCE = "forge_reference"                # the copy kept, beside phone
MARK_OF_FORGE = "forge/packages/core_ops/write/op.py"

RECOVER = ("Open the original pack again in a new folder and give --forge "
           "NEW/phone/%s, or go on working there." % CHECKOUT)


# ---- The choice --------------------------------------------------------

def find_forge(desk, given=None):
    """(checkout, where it came from). Asked for, else exported, else
    importable. A pack's own Forge that fails its check is never passed over
    for another: that raises ReplayError."""
    if given:
        path = Path(given).resolve()
        if not (path / MARK_OF_FORGE).is_file():
            raise ReplayError("There is no Forge checkout in %s" % given)
        return path, ("chosen with --forge" + (
            ", and it is a CANDIDATE" if is_candidate(path) else ""))
    hashes = exported_hashes(desk)
    if hashes:
        return (kept_reference(desk, hashes).resolve(),
                "as exported in this pack, checked")
    installed = find_spec("forge")
    if installed and installed.origin:
        path = Path(installed.origin).resolve().parents[1]
        if (path / MARK_OF_FORGE).is_file() and not is_candidate(path):
            return path, "found on Python's path, not checked"
    raise ReplayError("No Forge to rehearse with. Pack %s with the project, "
                      "or give --forge CHECKOUT." % CHECKOUT)


def is_candidate(path):
    """True inside the work tree of any desk, this one or another."""
    return any(parent.name == "work" and (parent.parent / "phone").is_dir()
               for parent in path.parents)


# ---- The kept copy -----------------------------------------------------

def exported_hashes(desk):
    """{path inside the checkout: sha256} from the pack's record, or {}."""
    record = desk / RECORD
    if not record.is_file():
        return {}
    files = json.loads(record.read_text(encoding="utf-8"))["files"]
    lead = CHECKOUT + "/"
    return {name[len(lead):]: value for name, value in files.items()
            if name.startswith(lead)}


def kept_reference(desk, hashes):
    reference = desk / REFERENCE
    if not os.path.lexists(str(reference)):
        make_reference(desk, hashes)
    try:
        files, left_out = list_files(reference)
    except UnsafeFile as error:
        raise ReplayError("%s\n%s" % (error, RECOVER))
    odd = sorted((set(files) ^ set(hashes)) | set(left_out)) or [
        name for name, path in files.items() if digest(path) != hashes[name]]
    if odd:
        raise ReplayError("%s is no longer the Forge that was exported: %s\n%s"
                          % (reference, ", ".join(odd[:5]), RECOVER))
    return reference


def make_reference(desk, hashes):
    """Copy the exported files out of phone, if they are still as exported."""
    holder = Path(tempfile.mkdtemp(prefix=".reference-", dir=str(desk)))
    try:
        for name, expected in hashes.items():
            source = check_place(desk / "phone" / CHECKOUT, name)
            if not source.is_file() or digest(source) != expected:
                raise ReplayError(
                    "The Forge in phone is not the one exported (%s), and no "
                    "copy was kept.\n%s" % (name, RECOVER))
            target = holder / "copy" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(str(source), str(target))
        if os.path.lexists(str(desk / REFERENCE)):
            raise ReplayError("%s appeared while it was being made. Run this "
                              "again." % (desk / REFERENCE))
        (holder / "copy").rename(desk / REFERENCE)
    except UnsafeFile as error:
        raise ReplayError("%s\n%s" % (error, RECOVER))
    finally:
        shutil.rmtree(str(holder), ignore_errors=True)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
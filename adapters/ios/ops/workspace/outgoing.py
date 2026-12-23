"""Put a file where the owner can see and attach it.

Role: store · Part of: forge_workspaces

    where, notes = hand_over(root, name, data, instead_of=())

In Pythonista the place is On My iPhone > Pythonista 3 in the Files app. Pythonista
keeps the project root in a separate folder that Files does not show, so only iOS can
say where the visible one is. If iOS gives no answer the file goes to the project
root, and the notes say so first. Juno and PythonIDE work in a folder the person can
open, so there the project root is the place. There is one file of each name: a new
one replaces the last.
"""

from pathlib import Path
import os
import zipfile

from forge.core.app_identity import detect_app

import forge_workspace_records as records


# ---- Settings (editable) -----------------------------------------------

SEEN_AS = "Files > On My iPhone > Pythonista 3 > "
# Apps whose project root the person can open themselves, and what to call it.
OPEN_ROOTS = {"juno": "Juno's file list, beside forge_entry.py",
              "pythonide": "your PythonIDE workspace, beside forge-entry.py"}


# ---- Rules (do not tune) -----------------------------------------------

DOCUMENTS, THIS_USER = 9, 1               # iOS's numbers for an app's own folder
PACK_RECORD = "off_device.json"           # only our own packs hold this


def visible_folder():
    """The app's folder in Files. Raises when this is not iOS or it will not say."""
    from objc_util import ObjCClass
    manager = ObjCClass("NSFileManager").defaultManager()
    found = manager.URLsForDirectory_inDomains_(DOCUMENTS, THIS_USER)
    folder = Path(str(found.objectAtIndex_(0).path()))
    if not folder.is_dir():
        raise OSError("there is no folder %s" % folder)
    return folder


def hand_over(root, name, data, instead_of=()):
    """instead_of names other files of ours that this one makes out of date."""
    root = Path(root)
    if detect_app() in OPEN_ROOTS:
        return leave_in_root(root, name, data, instead_of, OPEN_ROOTS[detect_app()])
    try:
        folder = visible_folder()
        place(folder / name, data)
    except Exception as error:            # objc_util raises many kinds
        place(root / name, data)
        return str(root / name), [
            "NOT IN THE FILES APP: it is in the project root, %s" % (root / name),
            "Reason: %s: %s" % (type(error).__name__, error)]
    for other in instead_of:
        if (folder / other).is_file():
            (folder / other).unlink()
    old = root / name
    if folder.resolve() != root.resolve() and is_our_pack(old):
        old.unlink()                      # from when packs were saved there
    return SEEN_AS + name, ["Saved in " + SEEN_AS + name,
                            "It replaces the last one."]


def leave_in_root(root, name, data, instead_of, called):
    place(root / name, data)
    for other in instead_of:
        if (root / other).is_file():
            (root / other).unlink()
    return str(root / name), ["Saved as %s in %s" % (name, called),
                              "It replaces the last one."]


def place(path, data):
    records.write_whole(path, data)
    os.chmod(str(path), 0o644)


def is_our_pack(path):
    if path.is_symlink() or not path.is_file() or not zipfile.is_zipfile(str(path)):
        return False
    with zipfile.ZipFile(str(path)) as archive:
        return PACK_RECORD in archive.namelist()

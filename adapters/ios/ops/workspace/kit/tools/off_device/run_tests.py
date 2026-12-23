"""Run projects' own tests off the phone, with stand-ins for Pythonista.

Role: check · Part of: tools/off_device · Entry

    python3 run_tests.py DESK/work my_game drawing
    python3 run_tests.py DESK/work my_game --only score levels

Runs in the assistant's workspace. Each test is its own process with a time
limit. The result has three lists, and only the first is a problem:

    FAIL         the test ran and something is wrong
    PHONE ONLY   it needs a module that is not here, so nobody has checked it
    SLOW         over SLOW seconds here. Never gate a bundle on one of these

Run it once before changing anything. That list is the starting point: a test
that failed then was failing already.
"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
import os
import re
import subprocess
import sys
import time


# ---- Settings (editable) -----------------------------------------------

LIMIT = 300        # seconds for one test
SLOW = 15
AT_ONCE = 2
HERE = Path(__file__).resolve().parent

# What an error says when the cause is this workspace and not the code.
NOT_HERE = re.compile(r"No module named|needs the phone|has no off-device "
                      r"stand-in|needs the real sympy|PDFKit")


def helpers(tree):
    """([folders to import from], True if the real sympy is here)."""
    folders = [HERE / "stand_ins"]
    if (tree / "dev/forge/repo/forge").is_dir():
        folders.append(tree / "dev/forge/repo")          # the Forge in the pack
    packed = tree.parent / "packages"
    for extra in ([], [packed]):
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, extra)))
        if not subprocess.run([sys.executable, "-c", "import sympy"], env=env,
                              capture_output=True).returncode:
            return folders + extra, True
    return folders + [HERE / "if_missing"], False


def run(tree, path, folders):
    env = dict(os.environ, OFF_DEVICE_TREE=str(tree), PYTHONPATH=os.pathsep
               .join(map(str, folders)))
    began = time.time()
    try:
        done = subprocess.run([sys.executable, str(path)], env=env, text=True,
                              capture_output=True, timeout=LIMIT)
        lines = done.stderr.strip().splitlines()
        note = "" if done.returncode == 0 else (
            lines[-1] if lines else "exit %d" % done.returncode)
    except subprocess.TimeoutExpired:
        note = "no result after %d seconds" % LIMIT
    return path, note, time.time() - began


def find_project(tree, name):
    """projects/<name>, or the path as given. A name that is nowhere stops here,
    because no tests found must not look like all tests passed."""
    for path in (tree / "projects" / name, tree / name):
        if path.is_dir():
            return path
    raise SystemExit("There is no project %s in %s" % (name, tree))


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("tree", type=Path)
    parser.add_argument("projects", nargs="+")
    parser.add_argument("--only", nargs="*", default=[])
    given = parser.parse_args()
    tree = given.tree.resolve()
    roots = [find_project(tree, name) for name in given.projects]
    tests = [path for root in roots
             for pattern in ("smoke_*.py", "test_*.py")
             for path in sorted((root / "tests").glob(pattern))
             if not given.only or any(w in path.name for w in given.only)]
    if not tests:
        raise SystemExit("No smoke_*.py or test_*.py in a tests folder of: "
                         + ", ".join(given.projects))
    folders, sympy_here = helpers(tree)
    with ThreadPoolExecutor(AT_ONCE) as pool:
        results = list(pool.map(lambda p: run(tree, p, folders + roots), tests))
    failed = 0
    for path, note, _ in results:
        if note:
            missing = NOT_HERE.search(note)
            failed += not missing
            print("%s %s  %s" % ("PHONE ONLY" if missing else "FAIL      ",
                                 path.name, note[:170]))
    for path, note, seconds in results:
        if seconds > SLOW:
            print("SLOW       %s  %d seconds" % (path.name, seconds))
    print("%d of %d pass" % (sum(not note for _, note, _ in results),
                             len(results)))
    if not sympy_here:
        print("sympy is not here, so a small part of it was used instead. "
              "Run the algebra tests on the phone too.")
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
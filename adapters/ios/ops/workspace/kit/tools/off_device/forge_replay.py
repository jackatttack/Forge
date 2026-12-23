"""Run a bundle's file edits through real Forge, on a throwaway tree.

Role: run · Part of: tools/off_device · Entry

    versions = replay(runtime, tree, rows)  edits tree; one version per row

runtime is a Forge checkout, chosen by forge_reference.py. rows come from
desk.parse. Only WRITE, REPLACE and DELETE are ever run, only
on plain paths inside tree. Anything else raises ReplayError first. So does an
edit Forge refuses; tree is then part changed, so give it a scratch copy.

Forge runs in its own Python process: this file again, started with -I so that
nothing from the caller's folder or environment is imported. Its home, storage,
aliases and temporary files are all in a folder that is deleted afterwards. It
has no named roots and no local operations. This keeps edits in their place. It
is not a sandbox for running untrusted code, and no RUN is given to it.
"""

from pathlib import Path
import json
import subprocess
import sys
import tempfile


# ---- Settings (editable) -----------------------------------------------

LIMIT = 120                                  # seconds for one replay


# ---- Rules (do not tune) -----------------------------------------------

EDITS = ("WRITE", "REPLACE", "DELETE")


class ReplayError(ValueError):
    """The edits were refused, or could not be tried."""


# ---- What may be replayed ----------------------------------------------

def check_edit(tree, row):
    # Imported here because the child process, which is this same file, starts
    # with -I and cannot see the rest of the kit.
    from plain_files import UnsafeFile, check_place
    name = "%s %s" % (row["op"], row["target"])
    if row["op"] not in EDITS:
        raise ReplayError(name + ": only file edits are replayed")
    try:
        check_place(tree, row["target"].split("::")[0])
    except UnsafeFile as error:
        raise ReplayError("%s: %s" % (name, error))


# ---- Running them ------------------------------------------------------

def replay(runtime, tree, rows):
    """Apply every row to tree in order. Returns the versions left behind."""
    for row in rows:
        check_edit(tree, row)
    if not rows:
        return []
    job = {"bundle": "\n\n".join(row["text"] for row in rows) + "\n",
           "expected": [[row["op"], row["target"]] for row in rows]}
    with tempfile.TemporaryDirectory(prefix="forge-replay-") as state:
        try:
            done = subprocess.run(
                [sys.executable, "-I", "-B", "-X", "utf8",
                 str(Path(__file__).resolve()), str(Path(runtime).resolve()),
                 str(tree.resolve()), state],
                input=json.dumps(job).encode("ascii"), capture_output=True,
                cwd=state, env={"HOME": state, "TMPDIR": state}, timeout=LIMIT)
        except subprocess.TimeoutExpired:
            raise ReplayError("Forge gave no answer in %d seconds" % LIMIT)
    if done.returncode:
        raise ReplayError("Forge could not run here:\n"
                          + done.stderr.decode("utf-8", "replace")[-1500:])
    answer = json.loads(done.stdout.decode("ascii"))
    if Path(runtime).resolve() not in Path(answer["forge"]).resolve().parents:
        raise ReplayError("The wrong Forge answered: " + answer["forge"])
    for number, result in enumerate(answer["results"], 1):
        if result["status"] != "APPLIED":
            raise ReplayError("Forge refused edit %d, %s %s: %s. %s" % (
                number, result["op"], result["target"], result["status"],
                result["message"]))
    if answer["status"] != "APPLIED" or len(answer["results"]) != len(rows):
        raise ReplayError("Forge refused the edits before running any:\n"
                          + "\n".join(answer["errors"]))
    return [result["version_after"] for result in answer["results"]]


def child(runtime, tree, state):
    """The other process: check that Forge reads the same edits, then run."""
    sys.path.insert(0, runtime)
    import forge
    from forge.core.parser import parse_bundle
    from forge.core.registry import discover_ops

    job = json.loads(sys.stdin.read())
    discover_ops()
    parsed = parse_bundle(job["bundle"])
    seen = [[row["op"], row["target"]] for row in parsed["ops"]]
    if not parsed["errors"] and seen != job["expected"]:
        raise SystemExit("Forge reads other operations in this bundle: %r"
                         % seen[:10])
    run = forge.run_text(job["bundle"], environment=forge.make_environment(
        project_root=tree, forge_home=state + "/home",
        storage_root=state + "/storage", aliases_path=state + "/aliases.json",
        host="rehearsal"))
    sys.stdout.write(json.dumps({
        "forge": forge.__file__, "status": run["status"],
        "errors": [str(error) for error in run["errors"]],
        "results": [{"op": result["op"], "target": result["target"],
                     "status": result["status"], "message": result["message"],
                     "version_after": result.get("version_after")}
                    for result in run["results"]]}))


if __name__ == "__main__":
    child(*sys.argv[1:])
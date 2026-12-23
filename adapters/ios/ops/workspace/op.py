# portable-forge-workspace-op
"""WORKSPACE: hand work out as a small archive, and hold what returns to it.

Role: run · Part of: forge_workspaces · Entry

    pack      one archive, and an assignment kept on the phone
    deliver   the first operation of a delivery. In a dry run it holds the whole
              bundle to the assignment, and refuses what goes beyond it. Outside
              one it refuses
    allow     widen an assignment. Owner only: it must be a bundle of its own
    close     finish with an assignment
    list      the assignments, and what became of each delivery
    sync      what changed since the pack, as one text file for the agent
    preview   sizes only

The files beside this one do the work. They are loaded again for every bundle,
like this file, so an edit to them is live in the next one.
"""

import importlib.util
import json
import os
import sys

from forge.core.environment import from_ctx, path_from_ctx
from forge.core.operation_policy import subcommand_word

EFFECTS = {"preview": "read", "list": "read", "pack": "forge_state",
           "sync": "forge_state",
           "deliver": "forge_state", "allow": "forge_state", "close": "forge_state"}
SPEC = dict(name="WORKSPACE", target_kind="none", body_mode="optional",
            allowed_directives={"ARGS"}, required_directives={"ARGS"})
HELP = {
    "summary": "Pack work for an agent, and check what comes back against the assignment.",
    "brief": "pack · sync, deliver, allow or close <assignment> · list · preview.",
    "minimal_example": [
        "WORKSPACE pack", "BEGIN_BODY", "goal Add a high score table",
        "own my_game", "reference shared/drawing.py", "END_BODY"],
    "safe_usage": [
        "A delivery starts with DRYRUN, then WORKSPACE deliver <assignment>.",
        "deliver refuses, and stops the bundle, unless a dry run was confirmed.",
        "A delivery that goes beyond its assignment cannot be confirmed.",
        "allow takes own, reference and run lines. Only the owner sends it, alone.",
        "A delivery may read beyond its assignment. The dry run says what would be sent.",
        "sync saves what changed since the pack. Attach that file instead of a new zip.",
        "sync takes reference lines, for files the agent also needs. Then send it alone.",
        "The packet says where the file was saved. Each replaces the last.",
        "run names a script elsewhere that a delivery may run, such as a test runner.",
        "A bare name selects projects/<name>, or <name> beside it. One file is fine.",
        "The receiving tools and Forge's engine are always added.",
        "Add: with maths, typst, guides or apps, only when the work needs them."],
    "common_failures": ["Missing, overlapping, excluded or linked selections.",
                        "A delivery sent without DRYRUN on top."],
}


# ---- Loading the files beside this one ---------------------------------

def load(*names):
    """Fresh copies, in order, each importable by the ones after it."""
    folder, loaded = os.path.dirname(os.path.abspath(__file__)), []
    for name in names:
        spec = importlib.util.spec_from_file_location(
            "forge_workspace_" + name, os.path.join(folder, name + ".py"))
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        loaded.append(module)
    return loaded


# ---- What Forge asks of an operation -----------------------------------

def effect(parsed_op):
    return EFFECTS.get(subcommand_word(parsed_op), "unknown")


def arguments(parsed_op):
    return ((parsed_op.get("directives") or {}).get("ARGS") or "").split()


def validate(parsed_op):
    words, body = arguments(parsed_op), parsed_op.get("body") or ""
    command = words[0] if words else ""
    expected = {"preview": 1, "list": 1, "pack": 1, "sync": 2, "deliver": 2,
                "allow": 2, "close": 2}
    if command == "arrived":
        return ["This file is a sync for an agent, not a bundle for a phone. Attach it "
                "to the chat. Nothing in it ran."]
    if len(words) != expected.get(command, 0):
        return ["Use WORKSPACE pack, list, preview, or sync, deliver, allow or close "
                "with <assignment>"]
    if command == "sync":
        return check_sync_body(body)
    if (command in ("pack", "preview", "allow")) != bool(body.strip()):
        return ["WORKSPACE %s %s a body" % (command, "takes no" if body.strip() else "needs")]
    if command in ("pack", "preview", "allow"):
        try:
            load("selection")[0].read_request(body, packing=command == "pack")
        except ValueError as error:
            return [str(error)]
    return []


def check_sync_body(body):
    if not body.strip():
        return []
    try:
        request = load("selection")[0].read_request(body)
    except ValueError as error:
        return [str(error)]
    if (request["goal"] or request["extras"]
            or any(role != "reference" for role, path in request["rows"])):
        return ["WORKSPACE sync takes reference lines only. WORKSPACE allow changes "
                "what an agent may do"]
    return []


def execute(ctx, parsed_op, result):
    command, *rest = arguments(parsed_op)
    try:
        message, lines, data = COMMANDS[command](ctx, parsed_op, *rest)
        result.update(status="APPLIED", message=message,
                      preview="\n".join(lines), data=data)
    except (OSError, ValueError) as error:
        result.update(status="FAILED_REFUSED", message=str(error), preview=str(error))


def places(ctx):
    return path_from_ctx(ctx, "project_root"), path_from_ctx(ctx, "forge_home")


# ---- Handing out -------------------------------------------------------

def preview(ctx, parsed_op):
    selection = load("selection")[0]
    root = places(ctx)[0]
    request = selection.read_request(parsed_op["body"], root=root)
    files, skipped = selection.gather(root, request["rows"])
    size = {name: os.path.getsize(os.path.join(root, name)) for name in files}
    message = "%d candidates, %d bytes before compression" % (len(files), sum(size.values()))
    lines = [message]
    for role, path in request["rows"]:
        mine = [name for name in files if name == path or name.startswith(path + "/")]
        lines.append("%s  %s  %d files  %d bytes" % (
            role, path, len(mine), sum(size[name] for name in mine)))
    lines += ["left behind, %s: %d" % pair for pair in sorted(skipped.items())]
    lines.append("Sizes only. No file was opened and nothing was packed. pack also "
                 "adds the receiving tools.")
    return message, lines, {"skipped": dict(skipped)}


def pack(ctx, parsed_op):
    selection, records, outgoing, packing = load(
        "selection", "records", "outgoing", "packing")
    root, home = places(ctx)
    record, lines = packing.make_pack(
        root, home, selection.read_request(parsed_op["body"], packing=True, root=root),
        str(ctx["run"].get("stamp") or ""))
    archive = record["archive"]
    message = "%s: %d files, %.0f KB, assignment %s" % (
        archive["name"], archive["files"], archive["bytes"] / 1024, record["id"])
    lines += overlaps(home, record, records)
    return message, [message] + lines, {"assignment": record["id"]}


def sync(ctx, parsed_op, name):
    selection, records, outgoing, packing, sync, history = load(
        "selection", "records", "outgoing", "packing", "sync", "history")
    root, home = places(ctx)
    record = find_assignment(ctx, name)
    if (parsed_op.get("body") or "").strip():
        refuse_company(ctx)
        record = widen(ctx, parsed_op, record)
        missing = [path for path in record["reference"]
                   if not os.path.exists(os.path.join(root, path)) and path not in
                   find_assignment(ctx, name)["reference"]]
        if missing:
            raise ValueError("Not on this phone: %s. Nothing was saved."
                             % ", ".join(missing))
    if record["state"] != "open":
        raise ValueError("Assignment %s is closed. Pack the work again." % name)
    held = history.held(from_ctx(ctx), record)
    changed = sync.look(root, record, held)
    stamp = str(ctx["run"].get("stamp") or "")
    saved_as, data, older = sync.as_file(sync.write_sync(record, changed, stamp))
    where = outgoing.hand_over(root, saved_as, data, instead_of=(older,))[1]
    versions = {path: changed["current"][path] for path in changed["contents"]}
    versions.update(dict.fromkeys(changed["gone"]))
    records.save(home, "assignments", name,
                 dict(record, synced={"run": stamp, "files": versions}))
    message = "%s: %d changed or new, %d gone, %.0f KB, assignment %s" % (
        saved_as, len(changed["contents"]), len(changed["gone"]),
        len(data) / 1024, name)
    lines = [message] + where + sync_lines(held, changed)
    return message, lines, {"assignment": name, "file": saved_as}


def sync_lines(held, changed):
    lines = ["%s  %s" % ("changed" if held.get(path) else "new    ", path)
             for path in changed["contents"]]
    lines += ["gone     " + path for path in changed["gone"]]
    lines += ["LEFT OUT, looks like it holds a key: " + path
              for path in changed["withheld"]]
    if not lines:
        lines = ["Nothing has changed since the pack and its deliveries."]
    return lines + ["%d files in the assignment were compared"
                    % len(changed["current"])]


def overlaps(home, record, records):
    """Two agents given the same files will undo each other's work."""
    inside = load("scope")[0].inside
    found = []
    for name in records.names(home, "assignments"):
        other = records.load(home, "assignments", name)
        shared = [path for path in record["own"] if inside(path, other["own"])
                  or any(inside(place, [path]) for place in other["own"])]
        if name != record["id"] and other["state"] == "open" and shared:
            found.append("ALSO HANDED OUT in %s: %s. If that work is finished, "
                         "WORKSPACE close %s" % (name, ", ".join(shared), name))
    return found


def list_assignments(ctx, parsed_op):
    records, history = load("records", "history")
    home, lines, count = places(ctx)[1], [], 0
    for name in records.names(home, "assignments"):
        record, count = records.load(home, "assignments", name), count + 1
        found = history.rounds(from_ctx(ctx), record)
        applied = sum(row["outcome"] == history.APPLIED for row in found)
        lines += ["%s · %s" % (name, record["goal"]),
                  "  %s, made %s · %.0f KB, %d files · %d applied" % (
                      record["state"], record["made"], record["archive"]["bytes"] / 1024,
                      record["archive"]["files"], applied)]
        lines += ["  %s: %s" % pair for pair in terms_in_words(record)]
        lines += ["  delivery %s %s" % (row["run"], row["outcome"]) for row in found]
    message = "%d assignment%s" % (count, "" if count == 1 else "s")
    return message, lines or ["No assignments yet."], {}


def terms_in_words(record):
    rows = (("may change", record["own"]), ("may read", record["reference"]),
            ("may run", record.get("run")))
    return [(words, ", ".join(paths)) for words, paths in rows if paths]


# ---- The owner's changes to an assignment ------------------------------

def refuse_company(ctx):
    """The owner's commands stand alone, so nobody can slip one into a delivery."""
    review = ctx.get("review")
    steps = review["steps"] if review else ctx["run"].get("parsed_ops") or []
    if len(steps) != 1:
        raise ValueError("This changes what an agent may do, so it must be a bundle "
                         "of its own. Nothing was changed.")


def allow(ctx, parsed_op, name):
    refuse_company(ctx)
    records, record = load("records")[0], find_assignment(ctx, name)
    widened = widen(ctx, parsed_op, record)
    records.save(places(ctx)[1], "assignments", name, widened)
    message = "assignment %s widened. The agent's next delivery may use it" % name
    return message, [message] + ["%s: %s" % pair for pair in terms_in_words(widened)], {}


def widen(ctx, parsed_op, record):
    if record["state"] != "open":
        raise ValueError("Assignment %s is closed. Pack the work again." % record["id"])
    request = load("selection")[0].read_request(parsed_op["body"], root=places(ctx)[0])
    widened = dict(record, run=list(record.get("run", [])))
    for role, path in request["rows"]:
        if role == "own":            # what was only for reading may now be changed
            widened["reference"] = [old for old in widened["reference"] if old != path]
        if path not in widened[role]:
            widened[role] = widened[role] + [path]
    return widened


def close(ctx, parsed_op, name):
    """Later deliveries are refused. The list of versions goes; the record stays."""
    refuse_company(ctx)
    record = find_assignment(ctx, name)
    record.update(state="closed", files={})
    load("records")[0].save(places(ctx)[1], "assignments", name, record)
    message = "assignment %s closed" % name
    return message, [message], {}


# ---- Taking back -------------------------------------------------------

def find_assignment(ctx, name):
    record = load("records")[0].load(places(ctx)[1], "assignments", name)
    if record is None:
        raise ValueError("No assignment called %s on this phone. WORKSPACE list "
                         "shows them." % name)
    return record


def describe_dry_run(ctx, parsed_op, files):
    """What a dry run shows for this operation (forge/core/dryrun)."""
    command, *rest = arguments(parsed_op)
    if command in ("allow", "close"):
        refuse_company(ctx)
        record = find_assignment(ctx, rest[0])
        if command == "close":
            return {"words": "Closes assignment " + rest[0]}
        return {"attention": True, "words": "Widens assignment %s. Afterwards: %s" % (
            rest[0], "; ".join("%s %s" % pair for pair in
                               terms_in_words(widen(ctx, parsed_op, record))))}
    if command != "deliver":
        return {}
    review = ctx.get("review")
    if review is None:
        raise ValueError("This Forge cannot hold a delivery to its assignment. "
                         "Update Forge first")
    history, scope, telling = load("history", "scope", "telling")
    record = find_assignment(ctx, rest[0])
    versions = history.baseline(from_ctx(ctx), record)
    said = scope.judge(record, review, versions)
    has = record["own"] + record["reference"] + record.get("run", [])
    told = telling.tell(record, review["steps"], ctx["run"]["parsed_ops"],
                        lambda path: path in versions or scope.inside(path, has),
                        lambda path: size_in_words(places(ctx)[0], path))
    for kind in ("warnings", "problems"):
        said[kind] = told[kind] + said[kind]
    return said


def size_in_words(root, path):
    try:
        size = os.path.getsize(os.path.join(root, path))
        return "%d letters" % size if size < 1024 else "%.1f KB" % (size / 1024)
    except OSError:
        return ""


def deliver(ctx, parsed_op, name):
    """Runs first in a confirmed delivery. It only checks: whether the delivery was
    applied is not known yet, and Forge's own history will say."""
    scope, record = load("scope")[0], find_assignment(ctx, name)
    confirms = ctx["run"].get("confirms")
    if not confirms:
        raise ValueError("A delivery must be shown first. Put DRYRUN on the line "
                         "under ENV:, then confirm it. Nothing after this ran.")
    shown = shown_terms(ctx, confirms)
    if record["state"] != "open" or shown != scope.terms(record):
        raise ValueError("Assignment %s was closed or changed after dry run %s. Send "
                         "the delivery again. Nothing after this ran." % (name, confirms))
    ctx["run"]["label"] = name
    message = "assignment %s, shown in dry run %s" % (name, confirms)
    return message, [message], {}


def shown_terms(ctx, stamp):
    from forge.core.run_storage import read_text
    stored = json.loads(read_text(None, stamp, "run.json", environment=from_ctx(ctx)) or "{}")
    shown = (stored.get("dryrun") or {}).get("assignment") or {}
    return {key: shown.get(key) for key in ("own", "reference", "run")}


COMMANDS = {"preview": preview, "pack": pack, "list": list_assignments,
            "sync": sync,
            "deliver": deliver, "allow": allow, "close": close}

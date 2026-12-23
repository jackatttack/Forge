"""Hold a delivery to the assignment it answers.

Role: clean · Part of: forge_workspaces · Pure

    said = judge(assignment, review, baseline)

review is Forge's own account of the bundle (forge/core/dryrun/account.py). The
answer is in the shape its describe_dry_run asks for: anything in "problems" stops
the delivery being confirmed. The assignment is the phone's own record, never the
copy that travelled in the pack. baseline is {path: version} as last handed out or
applied.

What is held to the assignment is everything Forge can establish: each file an
operation writes, moves or deletes, each file it copies from, and which scripts
run. What a script does once it runs cannot be held to anything, and that is said.
"""


# ---- Settings (editable) -----------------------------------------------

# Places where a change matters more than its size: (start of path, why). They
# may be handed out like any other. Forge itself already points out installed
# packages, launchers, installers, its own records and its operations.
SENSITIVE = (
    ("tools/off_device/", "part of the tools that check deliveries"),
    ("dev/forge/", "Forge's own source, live only after an install"),
    ("projects/anvil/", "the page you confirm deliveries on, live only after an install"),
    ("projects/editorkit/", "what the page is built on, live only after an install"),
    ("library/guides/", "instructions that later sessions follow"),
    ("library/journal/", "your private journal"),
    ("projects/project_hub/notes/", "the project catalogue"),
)

# Operations that keep records or ask you things, and may be part of any delivery.
RECORDS = ("PROJECTS", "MEMORY", "EDITOR")

OWN = ("Inside the assignment", "good")
REFERENCE = ("Given for reading only", "warning")
OUTSIDE = ("Outside the assignment", "danger")


# ---- Judging -----------------------------------------------------------

def inside(path, places):
    return any(path == place or path.startswith(place + "/") for place in places)


def group_of(path, assignment):
    if inside(path, assignment["own"]):
        return OWN
    return REFERENCE if inside(path, assignment["reference"]) else OUTSIDE


def is_installer(path):
    return "install" in path.rsplit("/", 1)[-1].casefold()


def files_outside(assignment, steps):
    """Every file any step touches, even one a later step removes again."""
    touched = dict.fromkeys(row["path"] for step in steps for row in step["files"])
    strays = [path for path in touched if not inside(path, assignment["own"])]
    found = []
    reading = [path for path in strays if inside(path, assignment["reference"])]
    if reading:
        found.append("Given for reading only, but this delivery changes: "
                     + ", ".join(reading))
    outside = [path for path in strays if path not in reading]
    if outside:
        found.append("Outside the assignment: " + ", ".join(outside))
    return found


def sources_outside(assignment, steps):
    """A copy can carry something private into a place that is packed later."""
    allowed = assignment["own"] + assignment["reference"]
    return ["Copies or moves from outside the assignment: " + path
            for step in steps for path in step["sources"]
            if not inside(path, allowed)]


def operations_not_allowed(assignment, steps, scripts):
    found = []
    code = {row["number"]: row for row in scripts}
    may_run = assignment["own"] + assignment.get("run", [])
    for step in steps:
        name = ("operation %d, %s %s" % (step["number"], step["op"], step["target"])).strip()
        row = code.get(step["number"])
        if step["op"] == "WORKSPACE":
            if step["number"] != 1:
                found.append("Only WORKSPACE deliver may be used in a delivery, once, "
                             "as its first operation: " + name)
        elif step["op"] == "RUN":
            if row is None:
                continue                      # an earlier step already failed
            if is_installer(row["path"]):
                found.append("Installs are never part of a delivery. Send this in a "
                             "bundle of its own: " + name)
            elif not inside(row["path"], may_run):
                found.append("Runs a script the assignment does not name: " + name)
            elif row["text"] is None:
                found.append("Runs code that cannot be shown: %s (%s)" % (name, row["why"]))
        elif step["effect"] == "external":
            found.append("Reaches outside this device: " + name)
        elif step["op"] in RECORDS or (step["op"], step["effect"]) == ("BRANCH", "forge_state"):
            continue
        elif not step["shown"] or step["effect"] == "forge_state":
            found.append("Cannot be held to the assignment, so it needs a bundle of "
                         "its own: " + name)
        elif step["effect"] == "read" and step["attention"]:
            found.append("Reads something that looks private into the packet: " + name)
    return found


def sensitive(files):
    """One warning for each kind of place, however many files are in it."""
    found = []
    for start, why in SENSITIVE:
        count = sum(row["path"].casefold().startswith(start) for row in files
                    if row["change"] != "unchanged")
        if count:
            found.append("%d file%s in %s: %s" % (
                count, "" if count == 1 else "s", start, why))
    return found


def moved(files, baseline):
    """Files that are not as they were last handed out or applied."""
    return [row["path"] for row in files if row["live"] != baseline.get(row["path"])]


def judge(assignment, review, baseline):
    files, steps = review["files"], review["steps"]
    strays = files_outside(assignment, steps) + sources_outside(assignment, steps)
    problems = strays + operations_not_allowed(assignment, steps, review["scripts"])
    if assignment["state"] != "open":
        problems.insert(0, "This assignment is closed. Pack the work again.")
    elif problems:
        problems.append("To permit any of this, you (not the agent) can widen the "
                        "assignment with WORKSPACE allow %s" % assignment["id"])
    warnings = sensitive(files)
    changed = moved(files, baseline)
    if changed:
        warnings.append("Changed on your phone since the pack, or never in it: "
                        + ", ".join(changed))
    return {
        "words": "Answers assignment " + assignment["id"], "attention": False,
        "goal": "Goal: " + assignment["goal"], "label": assignment["id"],
        "problems": problems, "warnings": warnings,
        "groups": {row["path"]: group_of(row["path"], assignment) for row in files},
        "assignment": dict(terms(assignment), id=assignment["id"],
                           goal=assignment["goal"], respected=not strays)}


def terms(assignment):
    """What an assignment allows. A delivery is confirmed under these, exactly."""
    return {"own": assignment["own"], "reference": assignment["reference"],
            "run": assignment.get("run", [])}

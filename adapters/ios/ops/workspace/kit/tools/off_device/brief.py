"""One screen about a desk, so that nobody reads whole files to find their way.

Role: present · Part of: tools/off_device · Pure

    print(brief(desk))              the job, what may change, what to read, the files
    print(brief(desk, "a/b.py"))    what one file or folder holds

Sizes are in tokens, about four letters each, because reading is what costs an
agent most. It reports only names, sizes and first lines, so it is a map and never
a substitute for reading what you are about to change.
"""

from pathlib import Path
import ast
import json


# ---- Settings (editable) -----------------------------------------------

LETTERS_A_TOKEN = 4
MOST_FILES = 40              # in one folder, before it is summed up
MOST_ROWS = 120
WIDTH = 150
GUIDES = ("START_HERE", "HANDOFF", "README", "COMPONENTS")


def brief(desk, path=None):
    desk = Path(desk)
    from desk import changes, tree
    files = tree(desk / "work")
    if path:
        return shorten(about(files, path.strip("/")))
    rows = the_job(desk)
    waiting = changes(desk)
    rows += ["", "CHANGED SO FAR: %d" % len(waiting)]
    rows += ["  %-8s %s" % change for change in waiting[:20]]
    terms = read_terms(desk)
    rows += ["", "READ FIRST"] + [
        "  " + line(name, files[name]) for name in files
        if Path(name).stem in GUIDES and inside(name, terms["own"] + terms["reference"])]
    for word, places in (("MAY CHANGE", terms["own"]), ("FOR READING", terms["reference"])):
        rows += ["", word]
        for place in places:
            rows += ["  " + row for row in summed_up(files, place)]
    return shorten(rows)


# ---- The job -----------------------------------------------------------

def read_terms(desk):
    record = json.loads((desk / "off_device.json").read_text(encoding="utf-8"))
    terms = record.get("assignment") or {}
    return {key: terms.get(key) or [] if key in ("own", "reference", "run")
            else terms.get(key, "") for key in ("id", "goal", "own", "reference", "run")}


def the_job(desk):
    terms = read_terms(desk)
    rows = ["GOAL: " + (terms["goal"] or "none given"), "ASSIGNMENT: " + terms["id"]]
    if terms["run"]:
        rows.append("MAY ALSO RUN: " + ", ".join(terms["run"]))
    return rows


# ---- Files -------------------------------------------------------------

def inside(name, places):
    return any(name == place or name.startswith(place + "/") for place in places)


def tokens(paths):
    return sum(path.stat().st_size for path in paths) // LETTERS_A_TOKEN


def summed_up(files, place):
    """The place, then each part directly inside it."""
    mine = {name: path for name, path in files.items() if inside(name, [place])}
    if list(mine) == [place]:
        return [line(place, mine[place])]
    rows = ["%s  %d files, %s tokens" % (place, len(mine), count(tokens(mine.values())))]
    parts = {}
    for name, path in mine.items():
        rest = name[len(place) + 1:].split("/")
        parts.setdefault(rest[0] + ("/" if len(rest) > 1 else ""), []).append(path)
    single = [part for part in parts if not part.endswith("/")]
    if len(single) > MOST_FILES:
        rows.append("  %d files directly here. brief DESK %s lists them" % (
            len(single), place))
    for part, paths in sorted(parts.items()):
        if part.endswith("/"):
            rows.append("  %-34s %d files, %s tokens" % (
                part, len(paths), count(tokens(paths))))
        elif len(single) <= MOST_FILES:
            rows.append("  " + line(part, paths[0]))
    return rows


def line(name, path):
    return "%-36s %6s  %s" % (name, count(tokens([path])), first_words(path))


def count(number):
    return "%.1fk" % (number / 1000) if number >= 1000 else str(number)


def first_words(path):
    """What the file says of itself: its docstring's first line, or its first line."""
    try:
        text = path.read_text(encoding="utf-8")
        if path.suffix == ".py":
            return (ast.get_docstring(ast.parse(text)) or "").strip().split("\n")[0]
    except (SyntaxError, ValueError):
        return "(cannot be read)"
    if path.suffix not in (".md", ".txt"):
        return ""
    return next((row.strip("# ").strip() for row in text.split("\n")
                 if row.strip("#=- ")), "")


# ---- Looking closer ----------------------------------------------------

def about(files, place):
    if place in files:
        return [line(place, files[place]), ""] + holds(files[place])
    if not any(inside(name, [place]) for name in files):
        near = [name for name in files if Path(place).name in name][:8]
        return ["Nothing here is called %s" % place] + ["  " + name for name in near]
    direct = {name: path for name, path in files.items()
              if name.rpartition("/")[0] == place}
    rows = summed_up(files, place)
    return rows if len(direct) <= MOST_FILES else rows + [
        "  " + line(Path(name).name, path) for name, path in direct.items()]


def holds(path):
    """A Python file's names with their line numbers, or a document's headings."""
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix != ".py":
        return ["%5d  %s" % (number, row.strip()) for number, row in
                enumerate(text.split("\n"), 1) if row.startswith("#")
                or (row.isupper() and len(row) < 90 and not row.startswith(" "))]
    rows = []
    try:
        body = ast.parse(text).body
    except SyntaxError as error:
        return ["does not parse: %s" % error]
    for node in body:
        rows += named(node, "")
        if isinstance(node, ast.ClassDef):
            for inner in node.body:
                rows += named(inner, "    ")
    return rows


def named(node, indent):
    if isinstance(node, ast.Assign):
        names = [target.id for target in node.targets
                 if isinstance(target, ast.Name) and target.id.isupper()]
        return ["%5d  %s%s" % (node.lineno, indent, name) for name in names]
    if isinstance(node, ast.ClassDef):
        title = "class " + node.name
    elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        title = "%s(%s)" % (node.name, ", ".join(arg.arg for arg in node.args.args))
    else:
        return []
    said = (ast.get_docstring(node) or "").split("\n")[0]
    return ["%5d  %s%s%s" % (node.lineno, indent, title, "  · " + said if said else "")]


def shorten(rows):
    rows = [row[:WIDTH].rstrip() for row in rows]
    if len(rows) > MOST_ROWS:
        rows = rows[:MOST_ROWS] + ["and %d more lines. Name a smaller folder or a file."
                                   % (len(rows) - MOST_ROWS)]
    return "\n".join(rows)

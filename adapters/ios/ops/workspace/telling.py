"""Say in plain words what a delivery would send out or write down.

Role: clean · Part of: forge_workspaces · Pure

    said = tell(assignment, steps, ops, given, measure)
        {"warnings": [...], "problems": [...]}

An agent may ask to read anything. The owner agrees by confirming, so he must see
first what would reach the chat. Each read of something the agent was not given gets
its own line, which Anvil shows under "Read before confirming". So does each note or
project record, with its words, because later sessions read those as true.

steps is Forge's account of the bundle and ops the same operations as written. given
holds the paths the agent has already. measure(path) is "12 KB", or "" if unknown.
"""

# ---- Settings (editable) -----------------------------------------------

LONGEST = 220                             # letters of a note to show

# Answers that hold nothing of the owner's, by operation and first word.
HARMLESS = {"FORGE": ("help", "ops", "bundle", "config", "docs", "audit"),
            "MEMORY": ("guides", "guide")}

# What each reading operation puts in the chat.
READS = {"READ": "the text of %s", "SEARCH": "every matching line in %s",
         "MAP": "the file names in %s", "DIFF": "the changes in %s",
         "CLIPBOARD": "the whole of %s, in place of the packet"}


def tell(assignment, steps, ops, given, measure):
    warnings, problems = [], []
    for step, op in zip(steps, ops):
        name, words = step["op"], step["target"].split()
        first = words[0].casefold() if words else ""
        if name in ("WORKSPACE", "EDITOR", "BRANCH") or first in HARMLESS.get(name, ()):
            continue
        if name == "MEMORY" and first == "delete":
            problems.append("A delivery cannot delete your notes: operation %d, MEMORY %s"
                            % (step["number"], step["target"]))
        elif step["effect"] == "read":
            sent = what_is_sent(step, op, given, measure)
            if sent:
                warnings.append("SENDS TO THE CHAT: %s (operation %d)"
                                % (sent, step["number"]))
        elif name in ("MEMORY", "PROJECTS"):
            warnings.append("WRITES DOWN, for later sessions to read: %s %s: %s" % (
                name, step["target"], shorten(op.get("body"))))
    return {"warnings": warnings, "problems": problems}


def what_is_sent(step, op, given, measure):
    """In words, or "" when the agent has it already."""
    name = step["op"]
    if name == "EXPORT":
        return "the whole of %s, in place of the packet" % shorten(op.get("body"))
    if name not in READS:
        return "whatever %s %s answers" % (name, step["target"])
    path = place(op)
    if name != "DIFF" and given(path):
        return ""
    size = measure(path) if name in ("READ", "CLIPBOARD") else ""
    lines = (op.get("directives") or {}).get("LINES")
    return (READS[name] % (path or "this workspace")
            + (", lines " + lines if lines else "")
            + (" (the file is %s)" % size if size else ""))


def place(op):
    target = (op.get("target") or (op.get("directives") or {}).get("ARGS") or "").strip()
    return target.split("::")[0].split(" FOR ")[0].strip().rstrip("/")


def shorten(text):
    text = " ".join(str(text or "").split())
    return text if len(text) <= LONGEST else "%s… and %d more letters" % (
        text[:LONGEST], len(text) - LONGEST)

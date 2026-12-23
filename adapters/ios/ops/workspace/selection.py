"""Which files a workspace takes, and which stay on the phone.

Role: gather, clean · Part of: forge_workspaces

    request = read_request(body)      {"goal", "rows": [(role, path)], "extras"}
    files, skipped = gather(root, request["rows"])
                                      {path: role}, {reason: count}
    kit = brought_kit(root)           {path in the pack: file}, for the parts of the
                                      receiving kit this workspace has no source for

Roles: own (may be changed), reference (for reading), run (a script elsewhere that
a delivery may run), kit (added by pack so the other side can work). Links are never followed.
"""

from collections import Counter
from pathlib import Path
import stat
import unicodedata


# ---- Settings (editable) -----------------------------------------------

SOURCE = ".py .ipynb .js .mjs .css .html .typ .toml .json .md .txt .svg .csv".split()
MAX_SOURCE = 1500000                      # bytes, for one source file
MAX_ENGINE = 40000000                     # for wasm and fonts under foundry/engines
MOST_PATHS = 20

# What "with <word>" adds. maths also adds Pythonista's sympy and mpmath.
EXTRAS = {
    "maths": [],
    "typst": ["foundry/engines/typst", "tools/off_device/typst.mjs"],
    "guides": ["library/guides"],
    "apps": ["tools/off_device/desktop.py"],
}
PACKAGES = {"maths": ("sympy", "mpmath")}

# Every pack: the receiving tools, the Forge that rehearses, two guides.
KIT = ["tools/off_device", "dev/forge/repo/forge",
       "library/guides/off-device-workspace.md", "library/guides/code-style.md"]
# The stand-ins for Pythonista always go: without them most Studio tests cannot run.
KIT_LEAVES = ["tools/off_device/tests", "tools/off_device/typst.mjs",
              "tools/off_device/desktop.py", "tools/off_device/pack.py",
              "dev/forge/repo/forge/adapters", "dev/forge/repo/forge/docs"]


# ---- Rules (do not tune) -----------------------------------------------

# Not projects: installed packages, the guides and journal, and Forge's launchers.
NEVER = {"library", "site-packages", "site-packages-2", "site-packages-3",
         "forge_entry.py", "forge-entry.py"}
# Where a pack finds a part of the kit that is not in the workspace. An installed
# WORKSPACE carries its own; Forge is the one that is running.
CARRIED = Path(__file__).resolve().parent / "kit"
FORGE = "dev/forge/repo/forge"
SKIP = "archive backups snapshots script_snapshots dist node_modules __pycache__".split()
PRIVATE = "local journal keys private catalogue.json remote_config.py".split()
WORDS = ("secret", "token", "credential", "password", "api_key", "checkpoint_history")


def exclusion(name):
    """Why a file or folder with this name stays behind, or ''."""
    key = name.casefold()
    if key.startswith("."):
        return "hidden"
    if key in PRIVATE or any(word in key for word in WORDS):
        return "sensitive"
    if key in SKIP:
        return "generated or archived"
    return ""


# ---- Reading the request -----------------------------------------------

def read_request(body, packing=False, root=None):
    """root lets a bare name find a project kept outside projects/."""
    goal, rows, extras, seen, scripts = "", [], [], [], []
    for line in str(body or "").splitlines():
        if not line.strip():
            continue
        word, _, rest = line.strip().partition(" ")
        rest = rest.strip()
        if word == "goal" and rest and not goal:
            goal = rest
        elif word == "with" and rest:
            extras += rest.replace(",", " ").split()
        elif word in ("own", "reference") and rest:
            rows.append((word, check_path(rest, seen, root)))
        elif word == "run" and rest:
            rows.append((word, check_script(rest, scripts)))
        else:
            raise ValueError("Use own, reference or run with a path, one goal line, "
                             "or with: " + line.strip()[:60])
    unknown = sorted(set(extras) - set(EXTRAS))
    if unknown:
        raise ValueError("with takes %s, not %s" % (
            ", ".join(sorted(EXTRAS)), ", ".join(unknown)))
    if not rows or len(rows) > MOST_PATHS:
        raise ValueError("Select 1 to %d separate paths" % MOST_PATHS)
    if packing and not goal:
        raise ValueError("A pack needs a goal line, so the assignment says "
                         "what it is for")
    if packing and all(role != "own" for role, path in rows):
        raise ValueError("A pack needs at least one own path")
    return {"goal": goal, "rows": rows, "extras": sorted(set(extras))}


def check_script(name, seen):
    """A script elsewhere that a delivery may run. Never an installer: the owner
    installs, in a bundle of its own."""
    if "install" in name.rsplit("/", 1)[-1].casefold():
        raise ValueError("An assignment cannot include an install: " + name[:80])
    if "/" not in name or not name.endswith(".py"):
        raise ValueError("run names one script, such as tools/check.py: " + name[:80])
    return check_path(name, seen)


def check_path(name, seen, root=None):
    parts = name.split("/")
    if len(parts) == 1 and name.casefold() not in NEVER and not (
            root and not (Path(root) / "projects" / name).exists()
            and (Path(root) / name).exists()):
        parts.insert(0, "projects")
    if (parts[0].casefold() in NEVER or ":" in name or "\\" in name
            or not name.isprintable()
            or any(not part or exclusion(part) for part in parts)):
        raise ValueError("Invalid or excluded selection: " + name[:80])
    key = unicodedata.normalize("NFC", "/".join(parts).casefold()) + "/"
    if any(key.startswith(old) or old.startswith(key) for old in seen):
        raise ValueError("Overlapping selections: " + name[:80])
    seen.append(key)
    return "/".join(parts)


# ---- Finding the files -------------------------------------------------

def gather(root, rows, leave=()):
    """Every wanted file under each path. The first role to claim it wins."""
    files, skipped = {}, Counter()
    for role, name in rows:
        path = Path(root)
        for part in name.split("/"):
            path = path / part
            if path.is_symlink():
                raise ValueError("Linked selection refused: " + name)
        if not path.exists():
            raise ValueError("Missing: " + name)
        for found in walk(Path(root), path, skipped, leave):
            files.setdefault(found, role)
    return files, skipped


def gather_for_pack(root, request):
    """The person's paths, then the kit and any extras."""
    root = Path(root)
    files, skipped = gather(root, request["rows"])
    added = [name for word in request["extras"] for name in EXTRAS[word]]
    absent = [name for name in added if not (root / name).exists()]
    if absent:
        raise ValueError("Not in this workspace, so it cannot be added with \"with\": "
                         + ", ".join(absent))
    kit = [("kit", name) for name in KIT if (root / name).exists()]
    for rows, leave in ((kit, KIT_LEAVES), ([("kit", name) for name in added], ())):
        for name, role in gather(root, rows, leave)[0].items():
            files.setdefault(name, role)
    return files, skipped


def brought_kit(root):
    """What pack adds from elsewhere, so that a workspace with nothing but Forge
    installed can still hand work out."""
    import forge
    root, found = Path(root), {}
    for name in KIT:
        if (root / name).exists():
            continue
        if name == FORGE:
            top = Path(forge.__file__).resolve().parent
            lead, base = name[:-len(top.name)], top.parent
        else:
            top, lead, base = CARRIED / name, "", CARRIED
        if top.exists():
            for path in walk(base, top, Counter(),
                             [place[len(lead):] for place in KIT_LEAVES]):
                found[lead + path] = base / path
    return found


def walk(root, path, skipped, leave):
    waiting = [path]
    while waiting:
        item = waiting.pop()
        name = item.relative_to(root).as_posix()
        if name in leave:
            continue
        reason = exclusion(item.name)
        info = item.lstat()
        if not reason and stat.S_ISDIR(info.st_mode):
            waiting.extend(item.iterdir())
            continue
        if not reason and not stat.S_ISREG(info.st_mode):
            reason = "link or special"
        if not reason:
            engine = (name.startswith("foundry/engines/")
                      and item.suffix.lower() in (".wasm", ".ttf", ".otf"))
            if not engine and item.suffix.lower() not in SOURCE:
                reason = "type"
            elif info.st_size > (MAX_ENGINE if engine else MAX_SOURCE):
                reason = "oversize"
        if reason:
            skipped[reason] += 1
        else:
            yield name

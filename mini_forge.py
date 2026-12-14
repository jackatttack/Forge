# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#
#     █▀▄▀█ █ █▄ █ █
#     █ ▀ █ █ █ ▀█ █
#
#     █▀▀ █▀█ █▀█ █▀▀ █▀▀
#     █▀  █▄█ █▀▄ █▄█ ██▄
#
#     Any AI. One Python file.
#
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#
#  Welcome to Mini Forge.
#
#  Build software with your AI
#  through the clipboard.
#
#  GET STARTED
#  ───────────
#
#   1   Copy the word BOOT
#   2   Run this file
#   3   Paste into your AI chat
#   4   Start building
#
#  THE LOOP
#  ────────
#
#  Your AI writes instructions.
#  You review and run them.
#  Mini Forge returns results.
#  Paste them back and repeat.
#
#  QUICK COMMANDS
#  ──────────────
#
#  BOOT   Start a session
#  LAST   Recover a result
#  UNDO   Undo recorded edits
#
#  STAY IN CONTROL
#  ───────────────
#
#  Review bundles before running.
#  RUN executes arbitrary Python
#  with your app's permissions.
#  Review results before sharing.
#
#  Pythonista uses the clipboard.
#  Desktop uses standard input.
#
#  github.com/jackatttack/Forge
#  MIT License
#
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  AI operating manual below.
#  Feel free to explore.
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#
"""Mini Forge — single-file, clipboard-driven Python harness for LLMs.

Put BOOT on the clipboard, hit run and paste the result to an AI. 

Trust boundary: file ops stay inside `root`, but RUN executes arbitrary
Python with the host application's full permissions.

## THE LOOP
1. Send one copyable bundle in a single fenced code block.
2. User runs mini_forge.py (clipboard on Pythonista, stdin on desktop).
3. User pastes the `=== MINI FORGE ===` packet back. Ground truth is the
   packet; never claim an edit or test result without one.

## SYNTAX
- Separate ops with a blank line. `#` and `ENV:` lines are ignored.
- Directives (`KEY: value`) sit directly under the op line.
- Bodies use `BEGIN_BODY`/`END_BODY` (or `BEGIN_OLD`/`END_OLD` and
  `BEGIN_NEW`/`END_NEW`) at column 0.

## OPERATIONS (11)
- BOOT [DEPTH: 2]
    Returns this manual, runtime info, and a shallow workspace map.
- MAP [path] [DEPTH: 3]
    Directory tree (skips dotfiles, .git, __pycache__, venvs).
- READ path [LINES: a-b]  |  READ path::Class.method
    Reads file, slice, or Python AST target (with decorators) + v:hash.
- SEARCH path FOR query [LIMIT: 80]
    Substring search across .py files (`file:line: text`).
- WRITE path [IF_VERSION: hash|missing] + BEGIN_BODY
    Creates or overwrites a file (creates parent folders).
- REPLACE path::Target [IF_VERSION:] [INDENT: auto|literal] + BEGIN_BODY
  REPLACE path [IF_VERSION:] + BEGIN_OLD / BEGIN_NEW
    Replaces an AST target (auto-indented by default) or unique block.
- INSERT path::Target | path [ANCHOR: line] [POSITION: before|after]
  [IF_VERSION:] [INDENT: auto|literal] + BEGIN_BODY
    Inserts before/after a target or unique anchor line (auto-indented).
- DELETE path [IF_VERSION:]
    Deletes a file.
- RUN path [ARGS: ...]
    Runs script in-process, adds script dir + root to sys.path, chdirs
    to script dir, evicts cached project modules, captures stdout/stderr.
- UNDO
    Restores files from the last mutating run. Running again redoes.
- LAST
    Run alone to recover the previous packet, including failures.
    Re-running a Mini Forge packet leaves it unchanged.

## SAFETY & GATING
- Whole bundle is parsed and ops/directives/blocks validated before running.
- Every .py edit is compile()-checked before touching disk.
- Failed mutation -> rolls back earlier writes in the bundle & stops work.
- Failed RUN -> keeps earlier writes, stops later mutations and RUN ops.
- Failed READ/MAP/SEARCH -> sets Status: FAILED, continues later ops.
- IF_VERSION pins against the file's 8-char hash before its first edit.
"""

import ast
import contextlib
import hashlib
import importlib.util
import json
import os
import re
import runpy
import shlex
import sys
import tempfile
import textwrap
import traceback
from pathlib import Path

# Editable limits & settings
VERSION = "1.0.0-rc4"
MAX_PACKET_CHARS = 40000
MAX_RUN_CHARS = 100000
MAX_SEARCH_HITS = 80
MAX_MAP_DEPTH = 3
PYTHONISTA_EDITOR_SYNC = True
UNDO_FILE = ".mini_forge_undo.json"
LAST_FILE = ".mini_forge_last.txt"
SKIP_DIRS = {".git", "__pycache__", ".venv", "venv"}
MUTATIONS = {"WRITE", "REPLACE", "INSERT", "DELETE", "UNDO"}
VALID_DIRS = {
    "BOOT": {"DEPTH"},
    "MAP": {"DEPTH"},
    "READ": {"LINES"},
    "SEARCH": {"FOR", "LIMIT"},
    "WRITE": {"IF_VERSION"},
    "REPLACE": {"IF_VERSION", "INDENT"},
    "INSERT": {"IF_VERSION", "POSITION", "ANCHOR", "INDENT"},
    "DELETE": {"IF_VERSION"},
    "RUN": {"ARGS"},
    "UNDO": set(),
}
VALID_BLOCKS = {
    "BOOT": set(),
    "MAP": set(),
    "READ": set(),
    "SEARCH": set(),
    "WRITE": {"BODY"},
    "REPLACE": {"BODY", "OLD", "NEW"},
    "INSERT": {"BODY"},
    "DELETE": set(),
    "RUN": set(),
    "UNDO": set(),
}


class _RunError(Exception):
    def __init__(self, summary, detail):
        super().__init__(summary)
        self.detail = detail


class BoundedBuffer:
    def __init__(self, limit=MAX_RUN_CHARS):
        self.limit, self.parts, self.size, self.truncated = limit, [], 0, False

    def write(self, s):
        if self.size < self.limit:
            chunk = s[: self.limit - self.size]
            self.parts.append(chunk)
            self.size += len(chunk)
            if len(chunk) < len(s):
                self.truncated = True
        else:
            self.truncated = True
        return len(s)

    def flush(self):
        pass

    def getvalue(self):
        out = "".join(self.parts)
        if self.truncated:
            out += f"\n... (run output truncated at {self.limit} chars)\n"
        return out


def _check_target_syntax(arg):
    path_s, target = arg.split("::", 1)
    if not path_s.strip() or not target or not all(p.isidentifier() for p in target.split(".")):
        raise ValueError(f"Invalid target syntax: {arg}")


def validate_op(op):
    name, arg, dirs, blocks = op["op"], op["arg"], op["dirs"], op["blocks"]
    if name in {"READ", "WRITE", "REPLACE", "INSERT", "DELETE", "RUN"} and not arg:
        raise ValueError(f"{name} requires a path argument")
    if name in {"READ", "REPLACE", "INSERT"} and "::" in arg:
        _check_target_syntax(arg)
    if "DEPTH" in dirs:
        if not dirs["DEPTH"].isdigit():
            raise ValueError(f"DEPTH must be a non-negative integer, got {dirs['DEPTH']!r}")
    if "LIMIT" in dirs:
        if not dirs["LIMIT"].isdigit() or int(dirs["LIMIT"]) < 1:
            raise ValueError(f"LIMIT must be a positive integer, got {dirs['LIMIT']!r}")
    if "LINES" in dirs:
        m = re.fullmatch(r"(\d+)-(\d+)", dirs["LINES"])
        if not m or int(m.group(1)) < 1 or int(m.group(1)) > int(m.group(2)):
            raise ValueError(f"LINES must be start-end with 1 <= start <= end, got {dirs['LINES']!r}")
    if "POSITION" in dirs and dirs["POSITION"].lower() not in ("before", "after"):
        raise ValueError(f"POSITION must be before or after, got {dirs['POSITION']!r}")
    if "INDENT" in dirs and dirs["INDENT"].lower() not in ("auto", "literal"):
        raise ValueError(f"INDENT must be auto or literal, got {dirs['INDENT']!r}")
    if "IF_VERSION" in dirs:
        v = dirs["IF_VERSION"]
        if v != "missing" and not re.fullmatch(r"[0-9a-f]{8}", v):
            raise ValueError(f"IF_VERSION must be 'missing' or 8-char hex, got {v!r}")
    if "ARGS" in dirs:
        shlex.split(dirs["ARGS"])
    if name == "READ" and "::" in arg and "LINES" in dirs:
        raise ValueError("READ cannot combine ::target with LINES:")
    if name == "WRITE" and "BODY" not in blocks:
        raise ValueError("WRITE needs BEGIN_BODY")
    if name == "REPLACE":
        if "::" in arg:
            if set(blocks) != {"BODY"}:
                raise ValueError("REPLACE path::target needs only BEGIN_BODY")
        else:
            if set(blocks) != {"OLD", "NEW"}:
                raise ValueError("REPLACE needs BEGIN_OLD and BEGIN_NEW")
            if "INDENT" in dirs:
                raise ValueError("REPLACE INDENT: only applies to path::target")
    if name == "INSERT":
        if "BODY" not in blocks:
            raise ValueError("INSERT needs BEGIN_BODY")
        if not blocks["BODY"]:
            raise ValueError("INSERT body cannot be empty")
        if "::" in arg and "ANCHOR" in dirs:
            raise ValueError("INSERT cannot combine ::target with ANCHOR:")
        if "::" not in arg and "ANCHOR" not in dirs:
            raise ValueError("INSERT needs path::target or ANCHOR:")
    if name == "SEARCH":
        m = re.match(r"^(.*?)\s+FOR\s+(.*)$", arg)
        if m and "FOR" in dirs:
            raise ValueError("SEARCH cannot specify both inline FOR and FOR: directive")
        query = (m.group(2) if m else dirs.get("FOR", "")).strip().strip('"')
        if not query:
            raise ValueError("SEARCH query cannot be empty")


def parse_bundle(text):
    ops, lines, i = [], text.splitlines(), 0
    while i < len(lines):
        raw = lines[i].strip()
        i += 1
        if not raw or raw.startswith("#") or raw.startswith("ENV:"):
            continue
        parts = raw.split(None, 1)
        op_name = parts[0].upper()
        if op_name not in VALID_DIRS:
            raise ValueError(f"Unknown op: {op_name}")
        op = {"op": op_name, "arg": parts[1].strip() if len(parts) > 1 else "", "dirs": {}, "blocks": {}}
        while i < len(lines):
            cur = lines[i]
            if not cur.strip():
                i += 1
                break
            m = re.fullmatch(r"BEGIN_([A-Z]+)", cur)
            if m:
                name, buf = m.group(1), []
                if name not in VALID_BLOCKS[op_name]:
                    raise ValueError(f"Unknown block BEGIN_{name} for {op_name}")
                if name in op["blocks"]:
                    raise ValueError(f"Duplicate block BEGIN_{name} in {op_name}")
                i += 1
                while i < len(lines) and lines[i] != f"END_{name}":
                    buf.append(lines[i])
                    i += 1
                if i >= len(lines):
                    raise ValueError(f"Unclosed BEGIN_{name} in {op_name}")
                i += 1
                op["blocks"][name] = "\n".join(buf)
            elif ":" in cur and re.match(r"^[A-Z_]+:", cur.strip()):
                k, v = cur.split(":", 1)
                k = k.strip()
                if k not in VALID_DIRS[op_name]:
                    raise ValueError(f"Unknown directive {k} for {op_name}")
                if k in op["dirs"]:
                    raise ValueError(f"Duplicate directive {k} in {op_name}")
                op["dirs"][k] = v.strip()
                i += 1
            else:
                raise ValueError(f"Unexpected line in {op_name}: {cur}")
        validate_op(op)
        ops.append(op)
    return ops


def safe_path(root, rel, for_write=False):
    p = (root / (rel or ".")).resolve()
    if p != root and root not in p.parents:
        raise ValueError(f"Path escapes root: {rel}")
    if for_write:
        for internal in (UNDO_FILE, LAST_FILE):
            if p == (root / internal).resolve():
                raise ValueError(f"Protected file: {internal}")
    return p


def file_version(path):
    if not path.exists():
        return "missing"
    return hashlib.sha256(path.read_bytes()).hexdigest()[:8]


def _tab_action(path, mode, text=None):
    if not PYTHONISTA_EDITOR_SYNC:
        return None
    try:
        from objc_util import ObjCClass, NSRange, on_main_thread
    except ImportError:
        return None
    target = path.resolve()

    @on_main_thread
    def _run():
        app = ObjCClass("UIApplication").sharedApplication()
        win = app.keyWindow() if app else None
        root_vc = win.rootViewController() if win else None
        detail = root_vc.detailViewController() if root_vc and hasattr(root_vc, "detailViewController") else None
        tabs = detail.tabViewControllers() if detail and hasattr(detail, "tabViewControllers") else None
        if not tabs:
            return None
        for tab in tabs:
            if not tab.isViewLoaded() or not hasattr(tab, "filePath") or not hasattr(tab, "editorView"):
                continue
            fp = tab.filePath()
            if not fp or Path(str(fp)).resolve() != target:
                continue
            ev = tab.editorView()
            tv = ev.textView() if ev else None
            if not tv:
                continue
            cur = tv.text()
            cur_str = str(cur) if cur is not None else ""
            if mode == "read":
                return cur_str
            if mode == "sync":
                safe_text = text if text else "\n"
                utf16_len = len(cur_str.encode("utf-16-le")) // 2
                rng = ObjCClass("OMTextRange").rangeWithNSRange_(NSRange(0, utf16_len))
                tv.replaceRange_withText_(rng, safe_text)
                return True
        return None

    return _run()


def check_open_tab(path, for_delete=False):
    tab_text = _tab_action(path, "read")
    if tab_text is None:
        return
    if for_delete:
        raise ValueError(f"Close open tab before deleting: {path.name}")
    if path.exists():
        disk_text = path.read_text(encoding="utf-8")
        if tab_text != disk_text and not (disk_text == "" and tab_text == "\n"):
            raise ValueError(f"Open tab has unsaved changes for {path.name}; save or close tab first")


def atomic_write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=".mf_tmp_")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise
    if path.name not in (UNDO_FILE, LAST_FILE):
        _tab_action(path, "sync", text)


def skip_directory(name):
    return name.startswith(".") or name.startswith("site-packages") or name in SKIP_DIRS


def map_tree(base, max_depth):
    tree = []
    for p, ds, fs in os.walk(base):
        ds[:] = sorted(d for d in ds if not skip_directory(d))
        fs = sorted(f for f in fs if not f.startswith("."))
        rel = Path(p).relative_to(base)
        depth = len(rel.parts)
        indent = "  " * depth
        if rel.parts:
            if depth >= max_depth and (ds or fs):
                tree.append(f"{indent}{rel.name}/  [+{len(ds) + len(fs)} more; depth limit]")
                ds[:] = []
                continue
            tree.append(f"{indent}{rel.name}/")
        elif depth >= max_depth:
            ds[:] = []
        for f in fs:
            tree.append(f"{indent}  {f}")
    return "\n".join(tree)


def find_target(src, target):
    tree = ast.parse(src)
    nodes, found = tree.body, None
    parts = target.split(".")
    for idx, name in enumerate(parts):
        matches = [
            n for n in nodes
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.name == name
        ]
        if not matches:
            raise KeyError(f"Target not found: {target}")
        if len(matches) > 1:
            raise ValueError(f"Ambiguous target {target}: {len(matches)} matches")
        found = matches[0]
        if idx < len(parts) - 1:
            nodes = getattr(found, "body", [])
    start = min([found.lineno] + [d.lineno for d in getattr(found, "decorator_list", [])])
    return start, found.end_lineno


def format_body(body, reference_line, mode="auto"):
    mode = mode.lower()
    if mode not in ("auto", "literal"):
        raise ValueError(f"INDENT must be auto or literal, got {mode}")
    if not body:
        return []
    if mode == "literal":
        return body.split("\n")
    indent = reference_line[: len(reference_line) - len(reference_line.lstrip(" \t"))]
    dedented = textwrap.dedent(body)
    return [(indent + line if line.strip() else "") for line in dedented.split("\n")]


def check_python(path, text):
    if str(path).endswith(".py"):
        compile(text, str(path), "exec")


def evict_project_modules(root):
    self_file = Path(__file__).resolve()
    for name, mod in list(sys.modules.items()):
        mf = getattr(mod, "__file__", None)
        if not mf:
            continue
        try:
            mp = Path(mf).resolve()
        except OSError:
            continue
        if mp == self_file or (mp != root and root not in mp.parents):
            continue
        rel_parts = mp.relative_to(root).parts[:-1]
        if any(skip_directory(part) for part in rel_parts):
            continue
        sys.modules.pop(name, None)


def restore_backups(root, data):
    resolved = []
    for rel, content in data.items():
        p = safe_path(root, rel, for_write=True)
        check_open_tab(p, for_delete=(content is None))
        resolved.append((p, content))
    for p, content in resolved:
        if content is None:
            p.unlink(missing_ok=True)
        else:
            atomic_write(p, content)


def assemble_packet(head_block, outputs, limit):
    if not outputs:
        packet = head_block
    else:
        ordered = [text for _, _, text in sorted(outputs, key=lambda x: (x[0], x[1]))]
        prefix = "\n=== OUTPUT ===\n"
        notice = f"\n... (packet truncated at {limit} chars)\n"
        budget = limit - len(head_block) - len(prefix)
        kept, truncated = [], False
        for chunk in ordered:
            sep = "\n" if kept else ""
            if len(sep) + len(chunk) <= budget:
                kept.append(sep + chunk)
                budget -= len(sep) + len(chunk)
            else:
                allow = max(0, budget - len(notice) - len(sep))
                if allow > 0:
                    kept.append(sep + chunk[:allow])
                truncated = True
                break
        body = prefix + "".join(kept) + (notice if truncated else "\n")
        packet = head_block + body
    if len(packet) > limit:
        notice = f"\n... (packet truncated at {limit} chars)\n"
        packet = packet[: max(0, limit - len(notice))] + notice
    return packet


def run_bundle(bundle_text, root="."):
    root = Path(root).resolve()
    command = bundle_text.strip()
    if command.startswith("=== MINI FORGE ==="):
        return bundle_text
    if command.upper() == "LAST":
        try:
            path = safe_path(root, LAST_FILE)
            return path.read_bytes().decode("utf-8")
        except FileNotFoundError:
            return "=== MINI FORGE ===\nStatus: EMPTY\nNo saved packet.\n"
        except (OSError, UnicodeError, ValueError) as e:
            return f"=== MINI FORGE ===\nStatus: FAILED\nLAST: {e}\n"
    packet = _run_bundle(bundle_text, root)
    if not packet.startswith("=== MINI FORGE ===\nStatus: EMPTY\n"):
        try:
            atomic_write(root / LAST_FILE, packet)
        except (OSError, UnicodeError) as e:
            packet += f"\nLAST save failed: {e}\n"
    return packet


def _run_bundle(bundle_text, root):
    try:
        ops = parse_bundle(bundle_text)
    except Exception as e:
        return f"=== MINI FORGE ===\nStatus: FAILED_PARSE\nError: {e}\n"
    if not ops:
        return "=== MINI FORGE ===\nStatus: EMPTY\nNo operations in bundle.\n"

    results, outputs, backups, start_versions, applied_muts = [], [], {}, {}, []
    mut_failed = stop_work = any_failed = False

    def record_start(path):
        rel = path.relative_to(root).as_posix()
        if rel not in start_versions:
            start_versions[rel] = file_version(path)
        return rel

    def check_version(path, dirs):
        rel = record_start(path)
        if "IF_VERSION" in dirs and start_versions[rel] != dirs["IF_VERSION"]:
            raise ValueError(f"Stale version for {rel}: expected {dirs['IF_VERSION']}, actual {start_versions[rel]}")

    def save_backup(path, for_delete=False):
        rel = record_start(path)
        check_open_tab(path, for_delete=for_delete)
        if rel not in backups:
            backups[rel] = path.read_text(encoding="utf-8") if path.exists() else None

    for idx, op in enumerate(ops, 1):
        name, arg, dirs, blocks = op["op"], op["arg"], op["dirs"], op["blocks"]
        if stop_work and (name in MUTATIONS or name == "RUN"):
            results.append(f"{idx}. SKIPPED | {name} | {arg}")
            continue
        try:
            out, note, prio = "", "", 3
            if name == "BOOT":
                depth = int(dirs.get("DEPTH", 2))
                sync_state = "on" if PYTHONISTA_EDITOR_SYNC else "off"
                out = (
                    f"{(__doc__ or '').strip()}\n\n"
                    f"## RUNTIME\nVersion: {VERSION}\nEditorSync: {sync_state}\n"
                    f"Root: {root}\nPython: {sys.version.split()[0]}\nPlatform: {sys.platform}\n\n"
                    f"## WORKSPACE MAP\n{map_tree(root, depth) or '(empty)'}"
                )

            elif name == "MAP":
                out = map_tree(safe_path(root, arg or "."), int(dirs.get("DEPTH", MAX_MAP_DEPTH)))

            elif name == "READ":
                path_s, target = (arg.split("::", 1) + [None])[:2]
                p = safe_path(root, path_s)
                src = p.read_text(encoding="utf-8")
                note = f"v:{file_version(p)}"
                lines = src.splitlines()
                if target:
                    a, b = find_target(src, target)
                    out = "\n".join(f"{n}: {lines[n - 1]}" for n in range(a, b + 1))
                elif "LINES" in dirs:
                    a, b = map(int, dirs["LINES"].split("-"))
                    out = "\n".join(f"{n}: {lines[n - 1]}" for n in range(a, min(b, len(lines)) + 1))
                else:
                    out = "\n".join(
                        f"{n}: {line}" for n, line in enumerate(lines, 1)
                    )

            elif name == "SEARCH":
                m = re.match(r"^(.*?)\s+FOR\s+(.*)$", arg)
                base_s, query = (m.group(1), m.group(2)) if m else (arg or ".", dirs.get("FOR", ""))
                query = query.strip('"')
                limit = int(dirs.get("LIMIT", MAX_SEARCH_HITS))
                base = safe_path(root, base_s)
                hits, truncated = [], False
                for cur_dir, ds, fs in os.walk(base):
                    ds[:] = sorted(d for d in ds if not skip_directory(d))
                    for fn in sorted(f for f in fs if f.endswith(".py") and not f.startswith(".")):
                        rp = (Path(cur_dir) / fn).resolve()
                        if rp != root and root not in rp.parents:
                            continue
                        for n, line in enumerate(rp.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
                            if query in line:
                                if len(hits) >= limit:
                                    truncated = True
                                    break
                                hits.append(f"{rp.relative_to(root).as_posix()}:{n}: {line.strip()}")
                        if truncated:
                            break
                    if truncated:
                        break
                if truncated:
                    hits.append(f"... (truncated at {limit} hits)")
                out = "\n".join(hits) or "(no hits)"

            elif name == "WRITE":
                p = safe_path(root, arg, for_write=True)
                check_version(p, dirs)
                body = blocks["BODY"] + "\n"
                check_python(p, body)
                save_backup(p)
                atomic_write(p, body)
                note = f"v:{file_version(p)}"

            elif name == "REPLACE":
                path_s, target = (arg.split("::", 1) + [None])[:2]
                p = safe_path(root, path_s, for_write=True)
                check_version(p, dirs)
                src = p.read_text(encoding="utf-8")
                if target:
                    a, b = find_target(src, target)
                    lines = src.splitlines()
                    new_lines = format_body(blocks["BODY"], lines[a - 1], dirs.get("INDENT", "auto"))
                    new_src = "\n".join(lines[: a - 1] + new_lines + lines[b:]) + "\n"
                else:
                    old, new = blocks["OLD"], blocks["NEW"]
                    if src.count(old) != 1:
                        raise ValueError(f"Expected 1 match for OLD, found {src.count(old)}")
                    new_src = src.replace(old, new, 1)
                check_python(p, new_src)
                save_backup(p)
                atomic_write(p, new_src)
                note = f"v:{file_version(p)}"

            elif name == "INSERT":
                path_s, target = (arg.split("::", 1) + [None])[:2]
                p = safe_path(root, path_s, for_write=True)
                check_version(p, dirs)
                src = p.read_text(encoding="utf-8")
                lines = src.splitlines()
                pos = dirs.get("POSITION", "after").lower()
                if pos not in ("before", "after"):
                    raise ValueError(f"INSERT POSITION must be before or after, got {pos}")
                mode = dirs.get("INDENT", "auto")
                if target:
                    a, b = find_target(src, target)
                    new_lines = format_body(blocks["BODY"], lines[a - 1], mode)
                    at = a - 1 if pos == "before" else b
                else:
                    anchor = dirs["ANCHOR"]
                    matches = [
                        i for i, line in enumerate(lines) if anchor in line
                    ]
                    if len(matches) != 1:
                        raise ValueError(f"Expected 1 anchor match for {anchor!r}, found {len(matches)}")
                    new_lines = format_body(blocks["BODY"], lines[matches[0]], mode)
                    at = matches[0] if pos == "before" else matches[0] + 1
                new_src = "\n".join(lines[:at] + new_lines + lines[at:]) + "\n"
                check_python(p, new_src)
                save_backup(p)
                atomic_write(p, new_src)
                note = f"v:{file_version(p)}"

            elif name == "DELETE":
                p = safe_path(root, arg, for_write=True)
                check_version(p, dirs)
                if not p.exists():
                    raise FileNotFoundError(f"File not found: {arg}")
                save_backup(p, for_delete=True)
                p.unlink()

            elif name == "RUN":
                prio = 2
                p = safe_path(root, arg)
                buf = BoundedBuffer(MAX_RUN_CHARS)
                old_argv, old_path, old_cwd = sys.argv, list(sys.path), os.getcwd()
                try:
                    sys.argv = [str(p)] + shlex.split(dirs.get("ARGS", ""))
                    sys.path = [str(p.parent), str(root)] + old_path
                    evict_project_modules(root)
                    os.chdir(p.parent)
                    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                        # Same-size edits can reuse stale timestamp-based bytecode.
                        with tempfile.TemporaryDirectory() as cache:
                            previous_cache = sys.pycache_prefix
                            try:
                                sys.pycache_prefix = cache
                                runpy.run_path(str(p), run_name="__main__")
                            finally:
                                sys.pycache_prefix = previous_cache
                except KeyboardInterrupt:
                    raise _RunError("Interrupted by user", buf.getvalue())
                except SystemExit as se:
                    if se.code not in (None, 0):
                        raise _RunError(f"exit {se.code}", buf.getvalue())
                except Exception as exc:
                    tb_text = traceback.format_exc().strip()
                    captured = buf.getvalue().strip()
                    detail = f"{tb_text}\n--- captured output ---\n{captured}" if captured else tb_text
                    raise _RunError(f"{type(exc).__name__}: {exc}", detail)
                finally:
                    os.chdir(old_cwd)
                    sys.argv, sys.path = old_argv, old_path
                out = buf.getvalue()

            elif name == "UNDO":
                prio = 2
                raw_data = json.loads((root / UNDO_FILE).read_text(encoding="utf-8"))
                if not isinstance(raw_data, dict):
                    raise ValueError("Incompatible undo file format")
                restore_map = {}
                for rel, entry in raw_data.items():
                    if not isinstance(entry, dict) or "before" not in entry or "after_hash" not in entry:
                        raise ValueError(f"Incompatible undo entry for {rel}")
                    p = safe_path(root, rel, for_write=True)
                    before = entry["before"]
                    after_hash = entry["after_hash"]
                    cur_hash = file_version(p)
                    if cur_hash != after_hash:
                        raise ValueError(
                            f"Cannot undo {rel}: file changed since last run (expected {after_hash}, actual {cur_hash})"
                        )
                    restore_map[rel] = before
                for rel, before in restore_map.items():
                    save_backup(safe_path(root, rel, for_write=True), for_delete=(before is None))
                restore_backups(root, restore_map)
                out = f"Restored {len(restore_map)} file(s)"

            suffix = f" :: {note}" if note else ""
            if name in MUTATIONS:
                applied_muts.append(len(results))
            results.append(f"{idx}. APPLIED | {name} | {arg}{suffix}")
            if out:
                hdr = f"--- {idx}. {name} {arg}" + (f" ({note})" if note else "") + " ---"
                outputs.append((prio, idx, f"{hdr}\n{out}"))
        except _RunError as e:
            results.append(f"{idx}. FAILED | {name} | {arg} :: {e}")
            if e.detail:
                outputs.append((1, idx, f"--- {idx}. {name} {arg} (FAILED) ---\n{e.detail}"))
            any_failed = stop_work = True
        except Exception as e:
            results.append(f"{idx}. FAILED | {name} | {arg} :: {e}")
            any_failed = True
            if name in MUTATIONS:
                mut_failed = stop_work = True
            elif name == "RUN":
                stop_work = True

    notes = []
    if mut_failed and backups:
        try:
            restore_backups(root, backups)
            for r_idx in applied_muts:
                results[r_idx] = results[r_idx].replace(" APPLIED | ", " ROLLED_BACK | ", 1)
            notes.append(f"Rollback: restored {len(backups)} file(s)")
        except Exception as e:
            notes.append(f"Rollback FAILED: {e}")
            any_failed = True
    elif backups:
        try:
            undo_payload = {
                rel: {"before": content, "after_hash": file_version(safe_path(root, rel))}
                for rel, content in backups.items()
            }
            atomic_write(root / UNDO_FILE, json.dumps(undo_payload))
        except Exception as e:
            notes.append(f"Undo save FAILED: {e}")
            any_failed = True

    status = "FAILED" if any_failed else "APPLIED"
    header = f"=== MINI FORGE ===\nStatus: {status}"
    if notes:
        header += "\n" + "\n".join(notes)
    head_block = header + "\n\n=== OPS ===\n" + "\n".join(results) + "\n"
    return assemble_packet(head_block, outputs, MAX_PACKET_CHARS)


def default_root():
    here = Path(__file__).resolve()
    in_pythonista = importlib.util.find_spec("objc_util") is not None or "Pythonista" in str(here)
    if in_pythonista:
        for p in here.parents:
            if p.name == "Documents":
                return p
    return here.parent


def main():
    root = default_root()
    try:
        from objc_util import ObjCClass
        pb = ObjCClass("UIPasteboard").generalPasteboard()
        packet = run_bundle(str(pb.string() or ""), root=root)
        pb.setString_(packet)
        print(packet)
    except ImportError:
        print(run_bundle(sys.stdin.read(), root=root))


if __name__ == "__main__":
    main()
#
# ───────────────────────────────────────────
# MIT License
#
# Copyright (c) 2026 Forge contributors
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

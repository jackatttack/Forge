"""What became of each delivery, from Forge's own run history.

Role: gather, clean · Part of: forge_workspaces

    rounds(environment, record)      [{run, shown, outcome}], oldest first
    baseline(environment, record)    {path: version} as last handed out or applied
    held(environment, record)        the same, without counting syncs

Nothing is written down here. A run is only known to have been applied once it has
finished, and by then Forge has recorded it: the ledger (forge/core/run_history.py)
has the status, the assignment and the dry run it confirmed. The same record is
never kept twice, so the two cannot disagree.
"""

from pathlib import Path
import json


SHOWN = "shown, not confirmed"
REFUSED = "refused when it was looked at"
APPLIED = "applied"
PARTLY = "partly applied"
FAILED = "failed, no file change recorded"
UNKNOWN = "confirmed, but no result was recorded"


def rounds(environment, record):
    from forge.core.run_history import ledger_path
    from forge.core.run_storage import runs_root

    runs = Path(runs_root(environment=environment))
    older = {row.get("applied") for row in record.get("deliveries") or []}
    rows, confirmed = [], set()
    for entry in entries(Path(ledger_path(str(runs))), record["id"], older):
        stamp, status = str(entry.get("stamp")), entry.get("status")
        dry_run = entry.get("confirms")
        if status == "DRYRUN":
            outcome = SHOWN
        elif not dry_run and stamp not in older:
            outcome = REFUSED
        else:
            confirmed.add(dry_run)
            outcome = (APPLIED if status == "APPLIED"
                       else PARTLY if entry.get("changed_files") else FAILED)
        rows.append({"run": stamp, "shown": dry_run, "outcome": outcome})
    for row in rows:
        if row["outcome"] == SHOWN and (runs / row["run"] / "confirmed.json").is_file():
            row["outcome"] = "confirmed" if row["run"] in confirmed else UNKNOWN
    return [row for row in rows if row["outcome"] != "confirmed"]


def entries(ledger, name, older):
    """The ledger's lines about this assignment. A damaged line is passed over."""
    if not ledger.is_file():
        return
    with ledger.open(encoding="utf-8") as lines:
        for line in lines:
            if name not in line and not any(str(stamp) in line for stamp in older):
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if entry.get("label") == name or entry.get("stamp") in older:
                yield entry


def baseline(environment, record):
    """What the owner last handed out or applied, syncs included."""
    return versions_after(environment, record, record.get("synced") or {})


def held(environment, record):
    """What the agent surely has, if it landed its packets. A sync may never have
    been attached, so it does not count."""
    return versions_after(environment, record, {})


def versions_after(environment, record, synced):
    """The versions packed, moved on by every file a confirmed delivery changed. A
    run Forge has since deleted cannot be counted, and its files then show as
    changed since the pack: more warnings, never fewer."""
    from forge.core.run_storage import read_text

    versions = dict(record.get("files") or {})
    waiting = dict(synced)
    for row in rounds(environment, record):
        if waiting and row["run"] > waiting["run"]:
            versions.update(waiting.pop("files"))
            waiting = {}
        if row["outcome"] not in (APPLIED, PARTLY):
            continue
        try:
            stored = json.loads(read_text(None, row["run"], "run.json",
                                          environment=environment) or "{}")
        except ValueError:
            continue
        for item in stored.get("touched_files") or []:
            name = ("%s:" % item["root"] if item.get("root") else "") + item["rel"]
            versions[name] = item.get("after_sha") if item.get("existed_after") else None
    if waiting:
        versions.update(waiting["files"])
    return versions

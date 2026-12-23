"""Read a returned Forge packet and hold it against the bundle that was sent.

Role: clean · Part of: tools/off_device · Pure

    receipt = read_receipt(packet text)
        {"run": stamp, "app": host name, "status": "APPLIED" or "FAILED",
         "rows": [{"number", "status", "op", "rest"}],
         "outcome", "failures", "changed", "summary": the packet's other
         accounts of the same run, for cross-checking}

    confirmed_edits(rows, receipt)
        [(bundle row, version)] for every edit the packet proves was applied.
        version is Forge's 8 characters, or "missing" for a deleted file.

    other_changes(confirmed, receipt)
        files the packet says changed that no confirmed edit accounts for

rows come from desk.parse. These raise ReceiptError, and touch no file, when
the evidence is missing, malformed, impossible or about something else.

Confirmed edits are not a successful delivery. When receipt["status"] is
FAILED the delivery failed, even if every edit in it was applied.

What a receipt cannot prove: for an ordinary bundle, Forge does not print which
one it ran, so a packet from another run with the same operations, targets and
resulting versions looks the same here. A confirmed dry run does better: its
packet names the bundle by its sha256, and check_named holds it to that. The versions are also short, so they show that
content agrees, not who produced it. A packet rewritten with care, so that all
its accounts agree, would be believed.
"""

import re


# ---- Rules (do not tune): the packet Forge writes ----------------------
# Sources, under dev/forge/repo/forge/core: protocol/packet.py for the layout,
# engine.py and operation_policy.py for what stops what.

APPLIED, FAILED, MISSING = "APPLIED", "FAILED", "missing"
STALE, AFTER_FAILURE = "SKIPPED_STALE_READ", "SKIPPED_AFTER_FAILURE"
EDITS = ("WRITE", "REPLACE", "DELETE")

# Every way Forge can report an edit that did not land. test_receipts.py
# checks this list against the operations' own source.
EDIT_FAILURES = {
    STALE, AFTER_FAILURE, "FAILED_AMBIGUOUS", "FAILED_COMPILE",
    "FAILED_CONFIRM", "FAILED_INVALID_PATH", "FAILED_IO", "FAILED_NOT_FOUND",
    "FAILED_PARSE", "FAILED_RUNTIME", "FAILED_UNSUPPORTED"}

# Other operations, local ones included, may name their own failures, but only
# in these families. UNKNOWN is Forge's own word for an op that said nothing.
OTHER_FAILURE = re.compile(r"((FAILED|SKIPPED)(_[A-Z]+)*|UNKNOWN)$")

READS = ("READ", "SEARCH", "MAP", "DIFF", "FORGE")       # never stopped
STOPPED = EDITS + ("INSERT", "COPY", "MOVE", "RUN")      # always stopped
STOPPERS = EDITS + ("INSERT", "COPY", "MOVE")            # always stop others

RUN_LINE, OPS_LINE = "=== FORGE RUN ===", "=== OPS ==="
FAILURE_LINE, CHANGED_LINE = "=== FAILURE ===", "=== CHANGED ==="
OUTPUT_LINE, SUMMARY_LINE = "=== OUTPUT ===", "=== FORGE SUMMARY ==="
SECTION = re.compile(r"=== .+ ===$")
OPERATION = re.compile(r"(\d+)\. ([A-Z_]+) \| ([A-Z_]+) \| (.+)$")
VERSION = re.compile(r" · v:([0-9a-f]{8}|missing)$")
STAMP = re.compile(r"\d{8}_\d{6}(_\d+)*$")

# Header facts that mean this packet is not one plain run of the bundle.
JOINED_RUNS = ("Rerun of", "Resume of", "Follows", "Follow-on")


class ReceiptError(ValueError):
    """The packet does not prove what was asked of it."""


# ---- Reading the packet ------------------------------------------------

def read_receipt(text):
    lines = [line.rstrip() for line in text.strip().split("\n")]
    if lines[0] != RUN_LINE:
        raise ReceiptError("This does not start with %s. Save the packet "
                           "alone in its file." % RUN_LINE)
    if lines.count(RUN_LINE) != 1:
        raise ReceiptError("This packet holds more than one run. Give one "
                           "run at a time, or ask for a fresh pack.")
    if OPS_LINE not in lines:
        raise ReceiptError("The packet has no OPS section. Was it cut short?")
    start = lines.index(OPS_LINE)
    header, rest = read_header(lines[1:start]), lines[start + 1:]
    # A script's output is quoted under OUTPUT and may imitate any section, so
    # only what comes before it is read. The summary is the last one there is.
    ours = rest[:rest.index(OUTPUT_LINE)] if OUTPUT_LINE in rest else rest
    receipt = {"run": header["Run"], "app": header.get("App", "unknown"),
               "status": header["Status"], "confirms": header.get("Confirms"),
               "outcome": header.get("Outcome"),
               "rows": read_operations(ours, header["Status"]),
               "failures": section(ours, FAILURE_LINE),
               "changed": section(ours, CHANGED_LINE),
               "summary": section(rest, SUMMARY_LINE)}
    check_accounts_agree(receipt)
    return receipt


def read_header(lines):
    header = {}
    for line in filter(None, lines):
        name, colon, value = line.partition(": ")
        if not colon or name in header:
            raise ReceiptError("The packet's header is damaged: " + line[:80])
        header[name] = value
    for name in JOINED_RUNS:
        if name in header:
            raise ReceiptError("This run was joined to another (%s: %s). Only "
                               "a single plain run can be confirmed; ask for "
                               "a fresh pack." % (name, header[name][:60]))
    if not STAMP.match(header.get("Run", "")) or not header.get("Status"):
        raise ReceiptError("The packet does not name its run and status.")
    if header["Status"] == "DRYRUN" or "Dry run" in header:
        raise ReceiptError("This packet is from the dry run, which changed "
                           "nothing. Give the one that comes after Confirm run.")
    return header


def check_named(receipt, fingerprint):
    """The packet must say it confirmed this very bundle."""
    named = re.search(r"· bundle ([0-9a-f]{12})$", receipt["confirms"] or "")
    if not named:
        raise ReceiptError("This packet does not say which dry run it confirmed. "
                           "Did the bundle run without its DRYRUN line?")
    if named[1] != fingerprint[:12]:
        raise ReceiptError("This packet confirmed bundle %s, and this is %s."
                           % (named[1], fingerprint[:12]))


def section(lines, title):
    """The lines under the last section with this title, or None."""
    if title not in lines:
        return None
    after = lines[len(lines) - lines[::-1].index(title):]
    end = next((i for i, line in enumerate(after) if SECTION.match(line)),
               len(after))
    return [line for line in after[:end] if line]


def read_operations(lines, run_status):
    found = []
    for line in lines:
        if SECTION.match(line):
            break
        if not line:
            continue
        if line == "(none)":
            raise ReceiptError("Nothing ran (%s), so there is nothing to "
                               "confirm." % run_status)
        match = OPERATION.match(line)
        if not match:
            raise ReceiptError("This OPS line is damaged: " + line[:80])
        found.append({"number": int(match[1]), "status": match[2],
                      "op": match[3], "rest": match[4]})
        check_status(found[-1])
    return found


def check_status(row):
    status = row["status"]
    known = (status in EDIT_FAILURES if row["op"] in EDITS
             else OTHER_FAILURE.match(status))
    if status != APPLIED and not known:
        raise ReceiptError("Operation %d: %s is not something Forge says of a "
                           "%s." % (row["number"], status, row["op"]))


# ---- Does the packet agree with itself? --------------------------------

def check_accounts_agree(receipt):
    """Forge tells the same story in up to four places. Compare them."""
    statuses = [row["status"] for row in receipt["rows"]]
    applied = statuses.count(APPLIED)
    skipped = sum(status.startswith("SKIPPED") for status in statuses)
    failed = len(statuses) - applied - skipped
    expected = APPLIED if statuses and applied == len(statuses) else FAILED
    if receipt["status"] != expected:
        raise ReceiptError("The packet says %s, but its operations do not."
                           % receipt["status"])
    if receipt["outcome"] is not None:
        first = next((i for i, status in enumerate(statuses, 1)
                      if status != APPLIED and (not failed or not
                                                status.startswith("SKIPPED"))), 0)
        outcome = ("%d applied · %d failed · %d skipped · first %s at op %d of "
                   "%d" % (applied, failed, skipped, "failure" if failed
                           else "skip", first, len(statuses)))
        if expected == APPLIED or receipt["outcome"] != outcome:
            raise ReceiptError("The packet's Outcome line does not match its "
                               "operations.")
    if (receipt["failures"] is None) != (expected == APPLIED):
        raise ReceiptError("The packet says %s but %s a FAILURE section." % (
            expected, "has no" if receipt["failures"] is None else "has"))
    if receipt["summary"] is not None:
        counts = "Ops: %d applied · %d skipped · %d failed" % (
            applied, skipped, failed)
        if not {counts, "Status: " + expected} <= set(receipt["summary"]):
            raise ReceiptError("The packet's summary does not match its "
                               "operations.")


# ---- Holding it against the bundle -------------------------------------

def label(row):
    """What Forge prints after the operation's name."""
    return row["target"] or row["directives"].get("ARGS") or "?"


def confirmed_edits(rows, receipt):
    """Every line is checked before any edit is believed."""
    shown = receipt["rows"]
    if len(shown) != len(rows):
        raise ReceiptError("The packet has %d operations and the bundle %d. "
                           "Is it the right packet?" % (len(shown), len(rows)))
    messages = [message_for(number, line, row)
                for number, (line, row) in enumerate(zip(shown, rows), 1)]
    check_order_of_events(rows, shown)
    confirmed = []
    for number, (line, row, message) in enumerate(zip(shown, rows, messages), 1):
        if line["status"] != APPLIED:
            check_explained(number, line, row, receipt["failures"])
        elif row["op"] in EDITS:
            version = version_in(message, row, number)
            check_listed(row, message, receipt["changed"])
            confirmed.append((row, version))
    return confirmed


def message_for(number, line, row):
    """Forge's message for this row, once its number, op and target match."""
    message = message_after(line["rest"], label(row))
    if (line["number"], line["op"]) != (number, row["op"]) or message is None:
        raise ReceiptError("Operation %d should be %s %s. The packet says "
                           "%d. %s | %s" % (number, row["op"], label(row),
                                            line["number"], line["op"],
                                            line["rest"][:80]))
    if message and line["status"] != APPLIED:
        raise ReceiptError("Operation %d is %s, and Forge prints no result "
                           "beside that." % (number, line["status"]))
    return message


def message_after(rest, expected):
    """Forge's message after the exact target, or None for another target."""
    if rest == expected:
        return ""
    lead = expected + " :: "
    return rest[len(lead):] if rest.startswith(lead) else None


def stops_others(row):
    """True, False, or None when only the phone's own copy of the op knows."""
    asked = row["directives"]
    if ("EXPECT_HITS" in asked or asked.get("STOP_ON_FAIL", "").strip().lower()
            in ("yes", "true", "on", "1")):
        return True
    if row["op"] in STOPPERS:
        return True
    return False if row["op"] in READS + ("RUN",) else None


def check_order_of_events(rows, shown):
    """After a failure that stops the bundle, Forge runs only reads."""
    must_stop = may_stop = False
    for number, (row, line) in enumerate(zip(rows, shown), 1):
        status, name = line["status"], "Operation %d, %s %s," % (
            number, row["op"], label(row))
        if status == AFTER_FAILURE:
            if not may_stop or row["op"] in READS:
                raise ReceiptError(name + " has no earlier failure that could "
                                   "have skipped it.")
            continue
        if must_stop and row["op"] in STOPPED:
            raise ReceiptError("%s cannot be %s. An earlier failure had "
                               "already stopped the bundle." % (name, status))
        if status == STALE and "IF_VERSION" not in row["directives"]:
            raise ReceiptError(name + " has no IF_VERSION to be stale.")
        if status != APPLIED:
            stops = stops_others(row)
            must_stop = must_stop or stops is True
            may_stop = may_stop or stops is not False


def check_explained(number, line, row, failures):
    """Forge explains each failure once, under its own heading."""
    shown = label(row) if label(row) != "?" else ""
    heading = "Op %d · %s · %s" % (
        number, ("%s %s" % (row["op"], shown)).strip(), line["status"])
    if line["status"] != AFTER_FAILURE and heading not in (failures or []):
        raise ReceiptError("Operation %d is %s, but the packet's FAILURE "
                           "section does not explain it." % (number, line["status"]))


def check_listed(row, message, changed):
    """An edit that changed a file has that file under CHANGED."""
    path = row["target"].split("::")[0]
    if message.startswith("File already has requested content"):
        return
    if not any(line.startswith("- %s — " % path) for line in changed or []):
        raise ReceiptError("%s was edited, but the packet's CHANGED section "
                           "does not list it." % path)


def other_changes(confirmed, receipt):
    ours = tuple("- %s — " % row["target"].split("::")[0]
                 for row, version in confirmed)
    return [line[2:].split(" — ")[0] for line in receipt["changed"] or []
            if line.startswith("- ") and not line.startswith(ours or ("\n",))]


def removes_file(row):
    """True for DELETE of a whole file, not of lines or a definition in it."""
    return (row["op"] == "DELETE" and "OLD" not in row
            and "LINES" not in row["directives"] and "::" not in row["target"])


def version_in(message, row, number):
    """The version Forge left behind. A deleted file must say missing."""
    match = VERSION.search(message)
    name = "Operation %d, %s %s," % (number, row["op"], row["target"])
    if not match:
        raise ReceiptError(name + " is APPLIED but shows no v: version. "
                           "Without it nothing is confirmed.")
    if (match[1] == MISSING) != removes_file(row):
        raise ReceiptError("%s cannot leave v:%s." % (name, match[1]))
    return match[1]
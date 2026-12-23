"""
Dry runs: see what a bundle would do, then confirm it.

Role: contracts · Part of: forge/core/dryrun

A bundle whose top line is the one word DRYRUN (an ENV: line may come before or
after it) changes nothing. Forge reads it with its real parser, tries its file
operations in order on copies in a temporary folder, and reports. The person
applies exactly that bundle with

    FORGE confirm <stamp of the dry run>

which Anvil sends from its button. A confirmed run is an ordinary run, with its
own stamp, packet and REVERT. A host can also ask for the dry run itself, with
run_text(bundle, review=True), whatever the bundle says on top.

    marker.py    the top of a bundle: is this a dry run?
    paths.py     names, links, and what is at a path right now
    trial.py     the operations tried, one at a time, on copies
    imports.py   the project files a script loads
    policy.py    which places and effects deserve a second look
    account.py   the review: the one record of what would happen
    confirm.py   from a stored review to a run, checked at every step
    report.py    the review as lines for a packet
    handover.py  the review as a message for another model

Everything a person or model is shown comes from the review account.py makes.
Nothing else works out consequences for itself.

What is promised:

- With DRYRUN on top, or review=True, nothing outside a temporary folder
  changes, and no script runs.
- WRITE, REPLACE, INSERT, DELETE, COPY and MOVE are carried out in order by the
  real engine, on copies. What they would leave behind is exactly what is shown.
- Every script is shown as it would be when its own RUN is reached.
- What cannot be shown is named. It is never counted as shown.
- A confirmed run stops before any file operation or script that no longer finds
  the files as they were shown, also when an earlier script moved them.

What is not promised: what a script does once it runs, or what it loads in ways
that cannot be read from its import lines. An operation is also taken at its word
about its effect. The stored review is an ordinary file in Forge's home. So this
protects against a surprising bundle, not against code already allowed to run.

An operation can say more about itself by defining

    describe_dry_run(ctx, parsed_op, files) -> dict, every key optional
        words          what it would do, in place of the general sentence
        attention      True to mark it as something to look at
        changes_files  False when it changes no project file, whatever effect
                       it declares for failure gating
        warnings       lines to read before confirming
        problems       lines that stop this bundle being confirmed
        groups         {path: (title, 'good', 'warning' or 'danger')}
        goal           one line shown under the headline
        label          a short name kept in the run history
        assignment     what the owner asked for (account.py says its shape)

It must only look. files are review['files'], and ctx['review'] is the whole of it.
The first operation is asked last, so it can judge what the others said.
"""

from .account import perform
from .confirm import (
    check_confirmed, confirm_stamp, load_confirmed, note_confirmed, step_check,
)
from .marker import DRYRUN, SEND_AGAIN, refuse_disguise, starts_dry, take_marker
from .report import header_lines

# Forge workspaces: hand a bigger job to an agent

Ordinary Forge is a short loop: a bundle goes in, a packet comes back. A workspace is
for work that would take many of those. You pack the files, an agent with its own
computer works on a copy, and one delivery comes back for you to look at.

    you      WORKSPACE pack            a small zip, and an assignment kept on your device
    agent    opens it, works, tests    on its own copy
    agent    sends delivery.txt        it starts with DRYRUN, so it changes nothing
    you      run it, read, confirm     only your confirmation applies it
    you      send the packet back      the agent's copy is now up to date

Your device stays in charge. Being asked to build something is not permission to
install it.

It works in Pythonista, Juno and PythonIDE. The agent needs Python 3.10 or later and
somewhere to run it: a coding agent, or a chat that can open files and run code.


## For the owner

### Pack

    WORKSPACE pack
    BEGIN_BODY
    goal Add a high score table that survives a restart
    own my_game
    reference shared/drawing.py
    END_BODY

    goal        One line: what the job is. You see it again when the work comes back.
    own         A file or folder the agent may change.
    reference   A file or folder it may read.
    run         A script elsewhere that a delivery may run, such as a test runner.
    with maths  Adds your SymPy and mpmath, when the agent has none.

A bare name means projects/<name>, or <name> in your main folder when there is no such
project. Keep own narrow: a folder being useful to read is a reason for reference.

The packet says where workspace.zip was saved. Each pack replaces the last. Hidden
files, names that sound private and text shaped like an access key are left out, but
that is not a promise: look at the list before you share it.

Attach the zip and say what you want. An agent that has never seen Forge is told what
to do by assignment/START_HERE.txt inside it.

### Look at what comes back

Before you run a delivery, read its first lines yourself:

    ENV: pythonista
    DRYRUN

    WORKSPACE deliver my_game-1223-2136

ENV: names your app. Without DRYRUN a bundle runs at once. Without the deliver line
nothing holds it to the assignment.

With both, Forge tries the file edits on copies and shows you every change, every
script in full, and anything it would send to the chat. It cannot be confirmed if it
goes outside own, runs a script it was not given, installs or downloads something.

To apply it, press Confirm run in Anvil. In PythonIDE, or anywhere without Anvil, read
the packet, then run this yourself, with the stamp the packet gives:

    FORGE confirm 20261223_120000

An agent must never send you that line. If you are not happy, do nothing and say what
should change.

What a script does once it runs cannot be shown or held to anything. Read it, or give
the whole review to another model first.

### Along the way

    WORKSPACE list                  your assignments, and what became of each delivery
    WORKSPACE sync <assignment>     you changed files here: a small file for the agent
    WORKSPACE allow <assignment>    widen it, with own, reference and run lines
    WORKSPACE close <assignment>    finished: later deliveries are refused

Send allow and close as bundles of their own. DIFF <stamp> shows what a delivery
changed and REVERT <stamp> puts recorded file changes back. Neither can undo what a
script did.


## Instructions for the autonomous agent

You are working on a copy of someone's workspace. Their brief says what to do, and
assignment/START_HERE.txt says what you may change. Hold to both.

### Open it

    K=kit/tools/off_device
    unzip workspace.zip "tools/off_device/*" -d kit
    python3 -B $K/desk.py open workspace.zip DESK
    python3 -B $K/desk.py brief DESK

    DESK/phone            the files as they are on the device. Never edit these.
    DESK/work             your copy. Change files here and nowhere else.
    DESK/forge_reference  the Forge that checks your delivery. Never edit it.

Keep reports, screenshots and deliveries outside DESK/work, or they become part of
what you send. Use python3 -B, so that Python leaves no caches there.

### Work

- Run the existing tests before changing anything, and note what already fails.
- Read a project's README, HANDOFF and tests before its code.
- Use what is there. Leave unrelated code alone. Do not weaken a test to pass it.
- Write for the device's Python, which may be older than yours (3.10 in Pythonista).
- Make routine choices yourself and report them. Ask about the ones that are not yours.

    python3 -B $K/run_tests.py DESK/work PROJECT     tests, with stand-ins
    python3 -B $K/desk.py run DESK SCRIPT            one of the owner's own tools
    python3 -B $K/desk.py changes DESK               what you have changed

The stand-ins are for Pythonista's ui, editor, console, clipboard and objc_util. They
let much of the code run. They do not show that it works on the device.

### Deliver

    python3 -B $K/desk.py bundle DESK delivery.txt --why why.txt

why.txt has a line for each file: name | reason. The tool writes the edits, pins each
to the version you were given, and rehearses them with real Forge.

- Send source and tests. Leave installs, downloads, GIT and URL to the owner, in a
  bundle of their own.
- Never take DRYRUN or the WORKSPACE deliver line off.
- Never send FORGE confirm, and never ask for a check to be skipped.
- If you need more than you were given, say what and why. Only the owner widens it.

With it, say what changed, what you tested and where, what you could not test, and
what the owner should check on the device. Keep these apart: written, tested here,
rehearsed, applied on the device, seen working by the owner.

### Afterwards

Save the packet from the confirmed run, whole, as packet.txt:

    python3 -B $K/desk.py landed DESK delivery.txt packet.txt

It checks the packet against the delivery and brings DESK/phone up to date. A dry
run's packet will not do: nothing had happened yet. If a confirmed delivery failed part
way, land that packet too, then send what is left as a new delivery.

If files changed on the device since the pack, ask for WORKSPACE sync, then:

    python3 -B $K/desk.py sync DESK workspace_sync.txt


## What this does not promise

- The hashes show a pack is undamaged. They do not show who made it.
- A script runs with everything your app can do. No assignment can hold it.
- One agent at a time for each file. WORKSPACE pack warns when two jobs overlap.
- What works on the agent's computer still needs your device.

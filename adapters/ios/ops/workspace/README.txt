WORKSPACE
=========

Pack work for an agent, and check what comes back against the assignment.

    WORKSPACE pack
    BEGIN_BODY
    goal Add a high score table that survives a restart
    own my_game
    reference shared/drawing.py
    END_BODY

    WORKSPACE list

A bare name selects projects/<name>, or <name> in the main folder when there is no
such project. Installed packages, library/ and Forge's launchers cannot be selected.
Leave out "with" unless the work needs it. maths adds this app's SymPy and mpmath.
typst, guides and apps add foundry/engines/typst, library/guides and
tools/off_device/desktop.py, in a workspace that has them.

The packet says where the zip was saved, and each replaces the last one:

    Pythonista   Files > On My iPhone > Pythonista 3. If iOS will not say where that
                 is, the packet says so first and names the other place
    Juno         Juno's file list, beside forge_entry.py
    PythonIDE    the workspace folder

The agent's tools, Forge's engine and the guide are always added, from this workspace
if it has their source, or else from the installed copies.

KEEPING THE AGENT UP TO DATE

    The agent's own bundle was run     give it the packet, as always
    Anything else changed here         WORKSPACE sync <assignment>
    It needs another file to read      the same, with reference lines
    A new job, or a new chat           WORKSPACE pack

    WORKSPACE sync <assignment>
    BEGIN_BODY
    reference projects/my_game/levels
    END_BODY

The body is optional. With one, send it alone, because it widens the assignment.
Attach workspace_sync.txt from the same folder. It is zipped if it is long. It holds
everything changed since the pack that no delivery accounts for, so only the latest
is ever needed. A phone refuses to run it. The agent's desk.py checks each file and
then every folder, and stops if a file was changed on both sides.

WHAT COMES BACK

    ENV: pythonista
    DRYRUN

    WORKSPACE deliver <assignment>

    ...the changes...

DRYRUN is Forge's own, and works on any bundle (FORGE bundle explains it). It
changes nothing. Anvil shows what would happen, and its button applies exactly that.
Without Anvil, read the packet and run FORGE confirm <stamp> yourself.

deliver holds the whole bundle to the assignment kept on this phone. The delivery
cannot be confirmed if it:

    changes, moves or deletes a file outside the own paths, even for a moment
    copies from outside the own and reference paths
    runs a script that is neither own nor named with run, or that cannot be shown
    runs an installer, wherever it is
    uses URL, GIT, REVERT, ALIAS or anything else Forge cannot show in full
    reads something that looks private into the packet

A delivery may read anything, because you agree by confirming. Before you do, "Read
before confirming" names each thing it would send to the chat that the agent was not
given, and shows the words of any note or project record it would write. It cannot
delete a note.

PROJECTS, MEMORY, EDITOR and BRANCH create are allowed. What a script does once it
runs cannot be held to anything: read it.

A bundle without a deliver line is not an autonomous delivery. With DRYRUN it is
shown and you decide. With neither it runs at once, so look for DRYRUN before
running an agent's work, or use Forge's review entry, which always only shows.

WHEN AN AGENT NEEDS MORE

    WORKSPACE allow <assignment>
    BEGIN_BODY
    own shared/drawing.py
    run tools/check_everything.py
    END_BODY

You send this, never the agent. It must be a bundle of its own, so it cannot be
slipped into a delivery. run names one script elsewhere that may run. pack takes the
same line. A delivery already shown must be sent again afterwards.

    WORKSPACE close <assignment>

Later deliveries are refused. pack says when the same files are also handed out in
another open assignment.

WHAT BECAME OF IT

WORKSPACE list takes this from Forge's own run history: shown, refused, applied,
partly applied, failed, or confirmed with no result recorded (Forge was cut off).
Nothing is noted here when a delivery starts.

FILES

    op.py           the commands
    selection.py    which files are taken
    packing.py      the archive
    sync.py         what changed since, as one text file
    outgoing.py     where both are saved
    records.py      assignments, in <forge home>/workspaces
    scope.py        a delivery held to its assignment
    telling.py      what a delivery would send out or write down, in words
    history.py      what became of each delivery, from Forge's run history

It needs a Forge whose dry runs have format 2. On an older one deliver refuses.

kit/, in an installed copy, holds the agent's tools and the guide.

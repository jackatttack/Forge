"""What Anvil's Help teaches someone new to Forge: the home page's
sections, Start here, the tour, starting bundles, Forge's lessons and a
plain name for each operation.

Role: data · Part of: anvil/help · Pure

Words only; help_page.py draws them. Every bundle here uses public Forge
operations only, so it runs on any Forge that shows Anvil. Lesson and
section texts are markdown as help_page.markdown_blocks reads it: ##
headings, - bullets, and code indented four spaces after a blank line.
"""


# --- The home page ------------------------------------------------------------

HOME_LINE = 'New to Forge? Start here, then take the tour.'

# (key, emoji, title, caption): one card each, in this order.
SECTIONS = [
    ('start', '👋', 'Start here', 'what Forge is'),
    ('tour', '🧭', 'Tour', 'learn by running'),
    ('bundles', '📋', 'Starting bundles', 'copy and run'),
    ('lessons', '🎓', 'Lessons', 'how it works'),
    ('ops', '🔧', 'Operations', 'every op'),
    ('docs', '📚', 'Docs', 'docs and guides'),
]


# --- Start here ---------------------------------------------------------------

START = """
Forge lets a chat model change the code on your phone, safely, one step at a time.

## The loop

- The model writes a **bundle**: a short plain-text list of operations.
- You copy it and run Forge. Forge checks the whole bundle, then runs it.
- Forge puts a **packet** on the clipboard: what happened, op by op. Paste it back to the model.

Nothing changes until you run a bundle, and the packet is the truth about what happened. Every change is stored with its run, so any run can be undone.

## After a run

This window shows the verdict at the top, anything the run is waiting for, then Operations, the files it changed and the files it touched. When you're done, Copy packet and paste it into the chat.
"""

# The packet of a boot bundle is the model's briefing: run it, paste the
# whole packet into a new chat, then say what you want to work on.
NEW_USER_BOOT = """ENV: pythonista
FORGE boot

FORGE bundle

FORGE ops

MAP .
DEPTH: 1
"""

COMPACT_BOOT = """ENV: pythonista
FORGE boot

FORGE ops

MAP .
DEPTH: 1
"""

START_BUNDLES = [
    {'title': 'New here: brief a model',
     'words': ('Run it, then paste the whole packet into a new chat. It holds Forge\'s rules, '
               'its bundle grammar, every operation and the top of your Documents folder, so '
               'the model can start straight away. Then say what you want to work on.'),
     'bundle': NEW_USER_BOOT},
    {'title': 'Compact boot',
     'words': ('When you know the loop: the rules and the operations in a smaller packet. '
               'Paste it into a new chat the same way.'),
     'bundle': COMPACT_BOOT},
]


# --- The tour -----------------------------------------------------------------

TOUR_INTRO = """
Six small runs in a practice folder, scratch/forge_tour. Run them in order; each says what to look at afterwards. Nothing outside that folder is touched.
"""

TOUR = [
    {'title': '1 · Make a file and run it',
     'words': ('Forge writes a tiny script and runs it. Open Operations: the RUN shows what it '
               'printed. On the WRITE, tap 🔍 Show me to see the file beside its change.'),
     'bundle': """ENV: pythonista
WRITE scratch/forge_tour/greet.py
WHY: a tiny script to practise on
CONFIRM: overwrite
BEGIN_BODY
def greet(name):
    return 'Hello, ' + name


print(greet('Forge'))
END_BODY

RUN scratch/forge_tour/greet.py
"""},
    {'title': '2 · Look before you change',
     'words': ('Three ways to look, none of which change anything: MAP shows the shape of a folder, '
               'READ path::name reads one function, SEARCH finds text.'),
     'bundle': """ENV: pythonista
MAP scratch/forge_tour

READ scratch/forge_tour/greet.py::greet

SEARCH scratch/forge_tour FOR "Hello"
"""},
    {'title': '3 · Make a change',
     'words': ('REPLACE swaps the whole greet function. The WHY line is optional: it shows under the op '
               'and beside the code. Tap 🔍 Show me on the REPLACE, then try ⟲ Undo and Redo there.'),
     'bundle': """ENV: pythonista
REPLACE scratch/forge_tour/greet.py::greet
WHY: greet now shouts, so the change is easy to spot
BEGIN_BODY
def greet(name):
    return 'HELLO, ' + name.upper() + '!'
END_BODY

RUN scratch/forge_tour/greet.py
"""},
    {'title': '4 · When something fails',
     'words': ('This one fails on purpose: it looks for text that is not there. Nothing changes; the '
               'page leads with the cause, and the RUN after it is skipped so nothing builds on a '
               'broken step.'),
     'bundle': """ENV: pythonista
REPLACE scratch/forge_tour/greet.py
BEGIN_OLD
return 'Goodbye, ' + name
END_OLD
BEGIN_NEW
return 'Bye, ' + name
END_NEW

RUN scratch/forge_tour/greet.py
"""},
    {'title': '5 · Undo a whole run',
     'words': ('Open the Runs tab, tap the run from step 3, then ⟲ Revert this run. This bundle lists '
               'recent runs, so you can see their stamps too.'),
     'bundle': 'ENV: pythonista\nFORGE runs\n'},
    {'title': '6 · Tidy up',
     'words': 'Deletes the practice script. Run the tour again any time.',
     'bundle': 'ENV: pythonista\nDELETE scratch/forge_tour/greet.py\n'},
]

MODEL_TOUR = {
    'title': 'Let a model lead the tour',
    'words': 'Paste this into a chat and the model takes you through it, one bundle at a time.',
    'bundle': """Take me through Forge's tour. Work only in scratch/forge_tour. One small bundle per reply, each starting with ENV: pythonista, and a WHY: line on every change. After each packet, tell me in a sentence what to look at in Anvil (the run page, 🔍 Show me, Undo, the Runs tab), then send the next step: make a file and run it; look at it with MAP, READ and SEARCH; change one function; make a run fail on purpose; undo a run; tidy up.""",
    'run': False,
}


# --- Starting bundles ---------------------------------------------------------

BUNDLES_INTRO = """
Ready-made bundles for everyday moves. ▶ Run copies one and runs Forge; ⧉ Copy just copies, so you can change it first. Ones with your_script.py need a real path.
"""

BUNDLES = START_BUNDLES + [
    {'title': 'What can Forge do?', 'words': 'Every operation, with its directives.',
     'bundle': 'ENV: pythonista\nFORGE ops\n'},
    {'title': 'See a folder', 'words': 'The shape of your Documents folder, two levels deep.',
     'bundle': 'ENV: pythonista\nMAP .\nDEPTH: 2\n'},
    {'title': 'Find text everywhere', 'words': 'Change TODO to what you are looking for.',
     'bundle': 'ENV: pythonista\nSEARCH . FOR "TODO"\nACTIVE_ONLY: yes\nLIMIT: 20\n'},
    {'title': 'Read part of a file', 'words': 'Lines 1 to 80 of one file.',
     'bundle': 'ENV: pythonista\nREAD your_script.py\nLINES: 1-80\n', 'run': False},
    {'title': 'Read one function', 'words': 'path::name reads just that function or class.',
     'bundle': 'ENV: pythonista\nREAD your_script.py::main\n', 'run': False},
    {'title': 'Run a script', 'words': 'Runs it and shows what it printed.',
     'bundle': 'ENV: pythonista\nRUN your_script.py\n', 'run': False},
    {'title': 'Recent runs', 'words': 'Stamps, verdicts and the files each run changed.',
     'bundle': 'ENV: pythonista\nFORGE runs\n'},
    {'title': 'Is Forge healthy?', 'words': 'Checks Forge\'s own install and settings.',
     'bundle': 'ENV: pythonista\nFORGE audit\n'},
    {'title': 'Folders and settings', 'words': 'Where Forge works, and the folders it can reach.',
     'bundle': 'ENV: pythonista\nFORGE config\n'},
]


# --- Lessons ------------------------------------------------------------------

LESSONS = [
    {'key': 'loop', 'emoji': '🔁', 'title': 'The loop',
     'words': 'Bundles, packets, and why nothing breaks halfway.',
     'text': """
A bundle is plain text: operations separated by blank lines, each with its directives on the lines below it.

    ENV: pythonista
    READ app.py::main

    RUN app.py

## Why the loop is safe

- Forge parses the whole bundle before running anything, so a typo stops it before any file changes.
- Ops run in order. A failed change skips every later change, so nothing builds on a broken step.
- Every change is stored with its run, so the run can be undone.
- The packet says exactly what happened. A model should trust the packet, not its memory.

## Your part

Copy, run, paste back. Read the verdict at the top. If the page shows Waiting for you, answer that before you copy the packet.
"""},
    {'key': 'look', 'emoji': '🔍', 'title': 'Look before you change',
     'words': 'MAP, SEARCH and READ, and how paths work.',
     'text': """
Most mistakes come from editing the wrong place. Look first; looking never changes anything.

- MAP folder shows the shape of a folder or file. DEPTH says how deep.
- SEARCH folder FOR "text" finds every place some text appears. CONTEXT shows lines around each hit.
- READ path reads a file; LINES reads part of it.
- READ path::name reads one function or class; path::Class.method reads one method.

## Paths

Paths start from Pythonista's Documents folder, for example projects/game/main.py. The bundle FORGE config shows the folders Forge can reach.
"""},
    {'key': 'change', 'emoji': '✏️', 'title': 'Making changes',
     'words': 'The smallest edit that fits, and the optional WHY line.',
     'text': """
Use the smallest change that fits:

- REPLACE path::name swaps a whole function or class.
- REPLACE path with BEGIN_OLD and BEGIN_NEW swaps one exact piece of text.
- INSERT adds lines beside an ANCHOR line, or after a function.
- WRITE makes a new file, or replaces a whole one with CONFIRM: overwrite.
- DELETE removes a file, a function, or an exact piece of text.

Edits refuse to land when the text they expect has moved, so a stale edit fails safely instead of breaking the file.

## WHY, if you want it

Any op can carry one line saying why it is there:

    REPLACE app.py::main
    WHY: main now stops early when there is nothing to do
    BEGIN_BODY
    def main():
        return
    END_BODY

Anvil shows it under the op and beside the code in 🔍 Show me. Leave it out and nothing else changes.
"""},
    {'key': 'fail', 'emoji': '🧯', 'title': 'When a run fails',
     'words': 'What failed, what still ran, and how to carry on.',
     'text': """
A failed run says what broke first. The run page leads with the cause, and the packet's FAILURE section says it once, with how to fix it.

- Nothing ran (FAILED_PARSE): the bundle itself had a mistake. The packet's Repair line says how to fix the stored bundle and replay it.
- Part ran (FAILED): changes before the failure applied and later ones were skipped. The Resume line carries on from the failed op once the cause is fixed.
- A test failed: a RUN that exits with an error is only a report, unless it carries STOP_ON_FAIL: yes, which stops the changes after it.

Paste the packet back either way: the model needs it to choose the fix.
"""},
    {'key': 'undo', 'emoji': '⟲', 'title': 'Undo and redo',
     'words': 'A whole run, or just one op.',
     'text': """
Every run that changed files can be undone.

- A whole run: ⟲ Revert this run on its page, or REVERT with its stamp.
- One op: 🔍 Show me on the op, then ⟲ Undo; or REVERT with OP and the op's number.
- Redo: an undo is a run of its own, so reverting the undo puts the change back.

REVERT refuses when the files have changed since, so it never throws newer work away. With several changes to one file, undo the latest first.

    ENV: pythonista
    REVERT 20260101_120000
    OP: 2
"""},
    {'key': 'talk', 'emoji': '💬', 'title': 'Talking back',
     'words': 'Notes, replies, and copying paths and files.',
     'text': """
The packet can carry more than results.

- 📝 Notes is on every run: type what looked wrong or what to try next. Copy packet with reply sends it under NOTES.
- When a bundle asks you something, your answers come back in the same packet.
- ⧉ on a code header copies its path; touched files can be copied or run from their cards.
"""},
]


# --- Operations ---------------------------------------------------------------

OP_WORDS = {
    'FORGE': 'Forge itself',
    'MAP': 'see the shape',
    'READ': 'read a file',
    'SEARCH': 'find text',
    'WRITE': 'make a file',
    'REPLACE': 'change code',
    'INSERT': 'add code',
    'DELETE': 'remove',
    'COPY': 'copy files',
    'MOVE': 'move files',
    'RUN': 'run a script',
    'DIFF': 'see changes',
    'REVERT': 'undo a run',
    'BRANCH': 'checkpoint',
    'URL': 'fetch the web',
    'ALIAS': 'shortcuts',
}


# --- Lookups ------------------------------------------------------------------

def section(key):
    """(key, emoji, title, caption) for a section key, or None."""
    for entry in SECTIONS:
        if entry[0] == key:
            return entry
    return None


def lesson(key):
    for entry in LESSONS:
        if entry['key'] == key:
            return entry
    return None


def all_bundles():
    """Every bundle Help shows, for checks."""
    return START_BUNDLES + TOUR + [MODEL_TOUR] + BUNDLES
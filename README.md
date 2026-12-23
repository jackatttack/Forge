# Forge

**Local development through conversation.**

Your code is somewhere the AI can't reach. Forge fixes that with the clipboard.

Build software with ChatGPT, Claude or another AI chat. Inspect your
files, make targeted edits, run Python and bring real results back
into the conversation.

No API keys. No background agent. You decide what runs.

## Start with Mini Forge

**One Python file. No dependencies to install.**

[Download Mini Forge](https://raw.githubusercontent.com/jackatttack/Forge/main/mini_forge.py)
· [Read the source](mini_forge.py)

### In Pythonista (iPhone or iPad)

**Five lines to install. Two taps to start.**

Create a new script in Pythonista, paste this in and press Run.

    import urllib.request, editor, objc_util, os
    p = os.path.expanduser('~/Documents/mini_forge.py')
    urllib.request.urlretrieve('https://raw.githubusercontent.com/jackatttack/Forge/main/mini_forge.py', p)
    objc_util.ObjCClass('UIPasteboard').generalPasteboard().setString_('BOOT')
    editor.open_file(p)

Mini Forge opens automatically, with `BOOT` already on your clipboard.

1. Press Run again.
2. Review the result and paste it into your AI chat.
3. Tell it what you want to build.

That's it.

The installer downloads the current version from GitHub and replaces
any existing `mini_forge.py` in your Pythonista Documents folder.
You can run it again to update.

Mini Forge uses your Documents folder as its workspace.
Check the returned workspace map before sharing it.

That's the entire setup. Mini Forge carries its own operating manual
and teaches the model how to work with it.

### In Juno (iPhone or iPad)

Paste this into a notebook cell and run it.

    import urllib.request, os, runpy
    p = os.path.expanduser('~').split('/Library/')[0] + '/Documents/mini_forge.py'
    urllib.request.urlretrieve('https://raw.githubusercontent.com/jackatttack/Forge/main/mini_forge.py', p)
    runpy.run_path(p)['system_clipboard']()[1]('BOOT')

Then open `mini_forge.py` from Juno's Documents folder and run it.
It reads and writes the clipboard, just as it does in Pythonista.

### On desktop

Save the script in the folder you want to work in.

    echo BOOT | python mini_forge.py

Paste the result into your AI chat. Save subsequent bundles as
`bundle.txt` and run them with:

    python mini_forge.py < bundle.txt

Review bundles before running them and check packets before sharing
them. A BOOT packet includes information about your workspace.

## How it works

Forge uses two pieces of ordinary text.

**A bundle** contains the instructions your AI proposes.

**A packet** reports what actually happened when you ran them.

For example, ask your assistant to create a small Python program and
check that it works. It might return this bundle:

    WRITE hello.py
    IF_VERSION: missing
    BEGIN_BODY
    def greet(name):
        return f"Hello, {name}!"

    assert greet("Forge") == "Hello, Forge!"
    print(greet("Forge"))
    END_BODY

    RUN hello.py

Review the instructions, copy them and run Mini Forge.

Mini Forge returns this packet:

    === MINI FORGE ===
    Status: APPLIED

    === OPS ===
    1. APPLIED | WRITE | hello.py :: v:d3b1b2c2
    2. APPLIED | RUN | hello.py

    === OUTPUT ===
    --- 2. RUN hello.py ---
    Hello, Forge!

Paste the packet back into the conversation.

Your assistant can now inspect the real result, improve the program,
address an error or move on to the next feature.

**The packet is ground truth.**

Every exchange brings the conversation back into contact with the
actual project.

## Built on an iPhone

Forge started with a simple frustration. I wanted to build software
on my phone with an AI assistant, and I was spending far too much
time copying individual pieces of code between apps.

So I built Forge.

Later, I used Mini Forge to inspect Forge itself, benchmark its
performance and remove over 1,300 lines from the runtime. The revised
checkout passed all 672 tests.

That entire investigation ran locally on an iPhone.

## Choose your Forge

Both versions use the same basic development loop.

| | Mini Forge | Forge |
|---|---|---|
| Distribution | One Python file | Python package |
| Setup | Download and run | Install |
| Operations | 12 | 16 public, plus extensions |
| File inspection | Yes | Advanced |
| Targeted code editing | Yes | Yes |
| Python execution | Yes | Configurable |
| Recovery | Undo, redo and resume | Revert, resume and rerun |
| File transfers | — | Copy and move |
| Language adapters | — | Extensible |
| Run history | Last packet | Persistent history |
| Custom operations | — | Yes |
| Dry runs you confirm | — | Yes |
| Workspaces for agents | — | On iPhone and iPad |

Start with Mini Forge. Move to Forge when your projects need more
powerful inspection, recovery or integration.

Each version carries its own operating manual.

- **Mini Forge** — `BOOT`
- **Forge** — `FORGE boot`

Start a new conversation with the manual for the version you're using.

## What can Mini Forge do?

| Command | Purpose |
|---|---|
| `BOOT` | Teach the assistant and map the workspace |
| `MAP` | Explore a directory |
| `READ` | Read a file, line range or Python definition |
| `SEARCH` | Find text in Python source |
| `WRITE` | Create or replace a file |
| `REPLACE` | Replace a code target or exact text block |
| `INSERT` | Add code beside a target or anchor |
| `DELETE` | Delete a file |
| `RUN` | Execute a Python script and capture its output |
| `UNDO` | Restore the previous recorded file changes |
| `LAST` | Recover the previous packet |
| `RESUME` | Carry on a failed bundle from the step that failed |

Mini Forge checks Python syntax before writing files, supports
version-pinned edits and rolls back earlier file edits when a
mutation fails.

Run `UNDO` again to redo. Run `LAST` if you lose the clipboard result.

When a bundle fails, Mini Forge saves it. Your AI sends only the fix,
ending with `RESUME`, and the work carries on without repeating the
steps that already succeeded.

## Install Forge

### Pythonista, Juno and PythonIDE (iPhone or iPad)

**One script for every app.** Make a new script, paste this in and run it.
Run it again any time to update. In PythonIDE, make it in the workspace folder
you want Forge to work in.

    import urllib.request
    url = ('https://raw.githubusercontent.com/'
           'jackatttack/Forge/main/bootstrap/start.py')
    source = urllib.request.urlopen(url).read()
    exec(compile(source, 'start.py', 'exec'), {'__name__': '__main__'})

What each app gets:

| | Pythonista | Juno | PythonIDE |
|---|---|---|---|
| Forge | Yes | Yes | Yes |
| [Workspaces](#hand-over-a-bigger-job) | Yes | Yes | Yes |
| Anvil | Yes | Experimental | Experimental |

**Anvil** is where a run opens: a line you follow down, with a stop for each
file, what failed and why, previews of documents and pictures, and any
questions your assistant asked. Your answers go back with the packet. It needs
[editorkit](https://github.com/jackatttack/editorkit), which the same script
installs.

Restart the app, then copy this and run Forge:

    FORGE boot

Paste the result into your AI chat.

**To run Forge**, copy a bundle, then:

- in Pythonista, tap **Forge** in the wrench menu, or run `forge_entry.py`
- in Juno, run `forge_entry.py`, and close Anvil with ✕ when you are done
- in PythonIDE, run `forge-entry.py`, and close Anvil the same way

Read the source first if you like:
[start.py](bootstrap/start.py) picks
[pythonista.py](bootstrap/pythonista.py), [juno.py](bootstrap/juno.py) or
[pythonide.py](bootstrap/pythonide.py). Forge works without editorkit: to
leave it out, see the [installation guide](docs/INSTALLING.md).

**Anvil in Juno and PythonIDE is experimental.** It works by floating windows
over the app, which neither was designed for, so an app update could break it.
If a window ever causes trouble, set `SHOW_ANVIL = False` in the launcher.
Forge itself does not depend on it.

### Desktop

    pip install portable-forge

Run a bundle from a file or standard input:

    python -m forge bundle.txt

    python -m forge < bundle.txt

From a local repository checkout:

    python install.py --source .

See the [installation guide](docs/INSTALLING.md) for other options.

## Hand over a bigger job

Some work is too big to pass back and forth. Pack the files for an agent that
has its own computer, and let it build and test on a copy:

    WORKSPACE pack
    BEGIN_BODY
    goal Add a high score table that survives a restart
    own my_game
    reference shared/drawing.py
    END_BODY

Attach the small zip it makes to your chat. The agent's tools and instructions
are inside.

One delivery comes back. It starts with `DRYRUN`, so running it changes nothing:
Forge shows you every edit and every script, and refuses anything outside what
you handed over. Only your confirmation applies it.

`DRYRUN` works on any bundle, not only these. Put it alone on the line under
`ENV:`, or on the first line.

See [Forge workspaces](docs/WORKSPACES.md) for both sides of the contract.

## Going further

Forge includes a self-describing operation catalogue and comprehensive
help for models and humans.

    FORGE ops

    FORGE help REPLACE

    FORGE help REPLACE full

    FORGE docs

    FORGE audit

The portable runtime supports custom operations, language adapters
and different host environments.

- [How Forge works](docs/HOW_FORGE_WORKS.md)
- [Installation guide](docs/INSTALLING.md)
- [Host adapters](docs/HOST_ADAPTERS.md)
- [Custom operations](docs/CUSTOM_OPS.md)
- [Embedding Forge in Python](docs/EMBEDDING.md)

## Safety

You choose which bundles to run.

Read proposed instructions before executing them. File operations
are constrained to configured workspace roots, but `RUN` executes
Python with the permissions of its host application.

Recovery mechanisms cover recorded file changes. They cannot undo
arbitrary effects of executed programs.

Packets may contain source code, filenames, paths and program output.
Review them before sharing with any AI service.

Mini Forge stores its latest packet and undo information locally in
hidden files. Full Forge maintains structured run history and recovery
records.

See the [Forge safety model](docs/SAFETY.md).

## Project status

Forge is actively developed and used for real projects. The public
API, packaging and host integrations may evolve before a stable
1.0 release.

## License

MIT License. See [LICENSE](LICENSE).
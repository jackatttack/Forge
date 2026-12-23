# Forge bootstrap helpers

Bootstrap helpers are for Python environments where obtaining or installing a
full repository is inconvenient.

A bootstrap should remain very small.

Its job is:

    obtain install.py
            |
            v
    run install.py with suitable arguments

The repository-root install.py remains the one authoritative installer.

A bootstrap must not grow into a second installer implementation.

## Pythonista

The initial bootstrap template is:

    pythonista.py

The Pythonista bootstrap currently uses:

    REPOSITORY = jackatttack/Forge
    REF = main

The README one-copy bootstrap therefore installs the current public main
branch. Tagged releases can still be installed explicitly through `install.py`
with `--ref <tag>`.

## PythonIDE

The development bootstrap is:

    pythonide.py

PythonIDE development installs currently use:

    REPOSITORY = jackatttack/Forge
    REF = main

This deliberately tracks the GitHub development branch so Forge changes can be
tested in PythonIDE without waiting for a new PyPI release. The bootstrap only
downloads and launches the repository-root install.py; it does not duplicate
installer logic.

For the cleanest development setup, remove any existing PyPI-installed Portable
Forge runtime before using this bootstrap.

## Juno

The bootstrap is:

    juno.py

It runs install.py with --juno-documents, pointing at Juno's Documents
folder (found from wherever the notebook runs). That installs the runtime
into Documents/site-packages, Forge home into Documents/.forge, and the Juno
adapter (forge_entry.py and juno_clipboard.py) into Documents. It tracks
jackatttack/Forge main, like the PythonIDE bootstrap.

Restart the Juno kernel after installing or updating.

## start.py

One entry for Pythonista, Juno and PythonIDE: it finds the app and runs that
app's bootstrap. The README points here.

## editorkit

install.py brings editorkit in Pythonista and Juno when it installs from
GitHub. The two bootstraps take main(editorkit='no') to leave it out.

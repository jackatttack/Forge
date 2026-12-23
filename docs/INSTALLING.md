# Installing Forge

Portable Forge is intended to support several installation routes.

## Standard Python packaging

Forge is published as the normal Python distribution:

    portable-forge

Install it with:

    pip install portable-forge

The Python import is:

    import forge

## Pure Python installer

The repository includes a standard-library-only installer:

    install.py

Its purpose is to support environments where pip is unavailable or
inconvenient.

The installer can install from:

- a local checkout;
- a tagged GitHub release archive;
- an explicit archive URL.

The installer should copy only the runtime packages:

    forge/
    forge/core/
    forge/packages/

Platform adapters and documentation remain repository assets.

## Bootstrap helpers

Some environments make downloading a repository awkward.

Small bootstrap scripts can live under:

    bootstrap/

A bootstrap should only obtain and invoke install.py with suitable arguments.

The bootstrap must not become a second installer implementation.

## Pythonista, Juno and PythonIDE

bootstrap/start.py finds the app and runs its bootstrap, which runs install.py.
The core runtime is the same in every app. What goes beside it differs:

    Pythonista   forge_entry.py, the wrench menu, EDITOR, WORKSPACE, editorkit
    Juno         forge_entry.py, juno_clipboard.py, EDITOR, WORKSPACE, editorkit
    PythonIDE    forge-entry.py, forge_live_ui.py, EDITOR, WORKSPACE, editorkit

EDITOR and WORKSPACE go into Forge's ops folder. An op of the same name that you
wrote yourself is left alone.

editorkit comes only with an install from GitHub, never from a local checkout.
To leave it out:

    python install.py --github jackatttack/Forge --without-editorkit

or in the app, using that app's own bootstrap in place of start.py:

    import urllib.request
    url = ('https://raw.githubusercontent.com/'
           'jackatttack/Forge/main/bootstrap/pythonista.py')
    source = urllib.request.urlopen(url).read()
    bootstrap = {'__name__': 'bootstrap'}
    exec(compile(source, 'pythonista.py', 'exec'), bootstrap)
    bootstrap['main'](editorkit='no')

## Release installs

The public repository is:

    jackatttack/Forge

Stable installation uses the tagged release:

    python install.py --github jackatttack/Forge --ref v0.1.1

For deliberate development testing, main remains available:

    python install.py --github jackatttack/Forge --ref main
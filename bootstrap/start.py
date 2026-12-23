"""
Install or update Forge on an iPhone or iPad, in Pythonista, Juno or PythonIDE.

Role: run · Part of: forge/bootstrap · Entry

One script for every app. It works out which app it is running in, then runs
that app's own bootstrap (pythonista.py, juno.py or pythonide.py, beside this
file on GitHub). In Pythonista and Juno that brings editorkit too, so runs
open in Anvil. PythonIDE shows runs in its own console.

In PythonIDE, run it from the workspace folder you want Forge to work in.
"""
import os
import sys
import urllib.request

BOOTSTRAPS = 'https://raw.githubusercontent.com/jackatttack/Forge/main/bootstrap/'


NAMES = {'pythonista': 'Pythonista', 'juno': 'Juno', 'pythonide': 'PythonIDE'}


def which_app():
    """'juno', 'pythonista', 'pythonide' or None. Juno is looked for first, because
    packages there can bring Pythonista-like modules."""
    places = ' '.join(str(place) for place in (sys.executable, sys.prefix, os.__file__))
    if 'Juno.app' in places:
        return 'juno'
    if 'Pythonista' in places:
        return 'pythonista'
    if 'Python IDE' in places:
        return 'pythonide'
    return None


def main():
    app = which_app()
    if app is None:
        print('This installer is for Pythonista, Juno and PythonIDE.')
        print('On a computer: pip install portable-forge')
        return
    print('Installing Forge for %s...' % NAMES[app])
    with urllib.request.urlopen(BOOTSTRAPS + app + '.py') as response:
        source = response.read()
    bootstrap = {'__name__': 'forge_bootstrap', '__file__': app + '.py'}
    exec(compile(source, app + '.py', 'exec'), bootstrap)
    bootstrap['main']()


if __name__ == '__main__':
    main()

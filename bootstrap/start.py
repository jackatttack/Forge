"""
Install or update Forge on an iPhone or iPad, in Pythonista or Juno.

Role: run · Part of: forge/bootstrap · Entry

One script for both apps. It works out which app it is running in, then runs
that app's own bootstrap (pythonista.py or juno.py, beside this file on
GitHub), which installs Forge, and then editorkit, so runs open in Anvil.

To install Forge without editorkit, run the app's own bootstrap instead: it
asks first.
"""
import os
import sys
import urllib.request

BOOTSTRAPS = 'https://raw.githubusercontent.com/jackatttack/Forge/main/bootstrap/'


def which_app():
    """'juno', 'pythonista' or None. Juno is looked for first, because
    packages there can bring Pythonista-like modules."""
    places = ' '.join(str(place) for place in (sys.executable, sys.prefix, os.__file__))
    if 'Juno.app' in places:
        return 'juno'
    if 'Pythonista' in places:
        return 'pythonista'
    return None


def main():
    app = which_app()
    if app is None:
        print('This installer is for Pythonista and Juno.')
        print('On a computer: pip install portable-forge')
        return
    print('Installing Forge for %s...' % app.capitalize())
    with urllib.request.urlopen(BOOTSTRAPS + app + '.py') as response:
        source = response.read()
    bootstrap = {'__name__': 'forge_bootstrap', '__file__': app + '.py'}
    exec(compile(source, app + '.py', 'exec'), bootstrap)
    bootstrap['main'](editorkit='yes')


if __name__ == '__main__':
    main()

"""
Portable Forge bootstrap for Pythonista.

Role: run · Part of: forge/bootstrap · Entry

The bootstrap installs the current Portable Forge main branch.

It has one job:

    download install.py
    ->
    run install.py

The installer detects Pythonista, chooses site-packages-3, installs the
runtime including forge.adapters.pythonista, creates the root forge_entry.py
launcher, removes an owned legacy root renderer when present, and opens a newly
created launcher on first installation.
"""

import os
import runpy
import sys
import tempfile
import urllib.request


REPOSITORY = 'jackatttack/Forge'
REF = 'main'


def main(editorkit='ask'):
    """editorkit: 'ask', or 'yes' to install it without asking."""
    installer_url = (
        'https://raw.githubusercontent.com/'
        + REPOSITORY
        + '/'
        + REF
        + '/install.py'
    )

    print(
        'Downloading Portable Forge installer...'
    )

    with urllib.request.urlopen(
        installer_url
    ) as response:
        source = response.read()

    descriptor, installer_path = tempfile.mkstemp(
        prefix='portable_forge_install_',
        suffix='.py',
    )

    os.close(
        descriptor
    )

    with open(
        installer_path,
        'wb',
    ) as handle:
        handle.write(
            source
        )

    old_argv = list(
        sys.argv
    )

    install_code = 0

    try:
        sys.argv = [
            installer_path,
            '--github',
            REPOSITORY,
            '--ref',
            REF,
            '--force',
        ]

        try:
            runpy.run_path(
                installer_path,
                run_name='__main__',
            )

        except SystemExit as exc:
            install_code = (
                exc.code
                if exc.code is not None
                else 0
            )

    finally:
        sys.argv = old_argv

        try:
            os.remove(
                installer_path
            )
        except OSError:
            pass

    if install_code not in (
        0,
        None,
    ):
        raise RuntimeError(
            'Portable Forge installer failed with code %r.'
            % install_code
        )

    print('')
    print(
        'Portable Forge bootstrap complete.'
    )

    offer_editorkit(editorkit)


EDITORKIT_INSTALLER = (
    'https://raw.githubusercontent.com/jackatttack/editorkit/main/install.py'
)


def offer_editorkit(choice='ask'):
    """Offer editorkit once Forge is installed. With it, Forge's runs land
    in Anvil (a run view with Help, starting bundles and a tour); without
    it, Forge shows its built-in landing. Enter alone means yes. Already
    installed: nothing is asked. A failure here never undoes the Forge
    install; it says how to install editorkit by hand."""
    import importlib.util

    if choice != 'yes' and importlib.util.find_spec('editorkit') is not None:
        print('editorkit is already installed: runs land in Anvil.')
        return

    print('')
    print('Forge works on its own. With editorkit, runs land in Anvil:')
    print('a run view with Help, starting bundles and a guided tour.')
    try:
        answer = ('y' if choice == 'yes'
                  else input('Install editorkit too? [Y/n] ').strip().lower())
    except (EOFError, KeyboardInterrupt):
        answer = 'n'
    if answer not in ('', 'y', 'yes'):
        print('Skipped. Install it any time from github.com/jackatttack/editorkit')
        return

    try:
        print('Downloading the editorkit installer...')
        with urllib.request.urlopen(EDITORKIT_INSTALLER) as response:
            source = response.read()
        exec(compile(source, 'install.py', 'exec'), {'__name__': '__main__'})
    except SystemExit as exc:
        if exc.code not in (0, None):
            print('editorkit\'s installer stopped with code %r.' % exc.code)
            print('Forge is installed and works without it.')
    except Exception as error:
        print('editorkit did not install: %s' % error)
        print('Forge is installed and works without it. Try again from')
        print('github.com/jackatttack/editorkit')


if __name__ == '__main__':
    main()
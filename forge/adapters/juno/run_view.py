"""Show a finished run in Anvil, floating over Juno.

Role: present · Part of: forge/adapters/juno

    from forge.adapters.juno import run_view
    run_view.show(run, documents, forge_home)

The same Anvil and editorkit as in Pythonista. It needs editorkit's Juno
layer (editorkit_juno); without it, or when forge.json says
"presenter": "builtin", no window opens, the console says why, and the packet
stays the result.
Called after the packet is on the clipboard, so a problem here never costs a
run. The script stays until every window is closed.
"""
import importlib
import importlib.util
import os
import sys
import traceback

BUNDLED = 'forge.adapters.pythonista.anvil'
BUILTIN = 'builtin'


def view_package(forge_home):
    """The Anvil to use: the package forge.json's presenter names, else the
    one inside Forge. None when the setting asks for no run view."""
    from forge.adapters.pythonista.presenter import configured_name
    name = configured_name(forge_home)
    if name == BUILTIN:
        return None
    return name.rsplit('.', 1)[0] if '.' in name else BUNDLED


def missing():
    """The packages Anvil needs that cannot be found here."""
    return [name for name in ('editorkit', 'editorkit_juno')
            if importlib.util.find_spec(name) is None]


def for_juno(text):
    """A bundle Anvil copies, addressed to Juno. A Shortcut sends one with no
    address to Pythonista, where a Juno run cannot be confirmed."""
    if text and text.startswith('ENV: pythonista'):
        return text.replace('ENV: pythonista', 'ENV: juno', 1)
    if text and text.startswith('FORGE confirm '):
        return 'ENV: juno\n' + text
    return text


def fit(package, documents, forge_home):
    """Point Anvil at Juno's folders, and give buttons that need Pythonista
    plain words instead. Returns the package's forge_presenter module."""
    from forge.adapters.pythonista.landing import model
    items, landing, run_forge, toolbox_page, presenter = (
        importlib.import_module(package + '.' + name)
        for name in ('items', 'landing', 'run_forge', 'toolbox_page', 'forge_presenter'))

    runs = os.path.join(forge_home, 'artifacts', 'runs')
    model.RUNS_FOLDER = items.RUNS_FOLDER = runs
    for name in ('answers_path', 'load_answers', 'save_answers'):
        function = getattr(items, name)
        function.__defaults__ = function.__defaults__[:-1] + (runs,)

    def run_clipboard_bundle(say=print):
        say('Bundle ready: run forge_entry.py')
        return False
    run_forge.run_clipboard_bundle = run_clipboard_bundle
    toolbox_page.available = lambda: False       # Toolbox works on Pythonista's editor

    copy = landing.Landing.copy

    def copy_for_juno(self, text, *words):
        text = for_juno(text)
        return copy(self, text, *words)
    landing.Landing.copy = copy_for_juno
    landing.Landing.open_file = (
        lambda self, path, line: self.open_workstation_folio(path)
        if hasattr(self, 'open_workstation_folio') else landing.say('Open it from Juno'))
    return presenter


def forget(package):
    """Drop Anvil's modules: the next run gets a fresh editorkit, and they
    would hold on to this one."""
    for name in list(sys.modules):
        if name == package or name.startswith(package + '.'):
            del sys.modules[name]


def show(run, documents, forge_home):
    """Show run and wait until the windows are closed. True when shown."""
    package = None
    try:
        if not isinstance(run, dict):
            return False
        absent = missing()
        if absent:
            # The folder matters: a launcher left in an old folder looks there.
            print('Anvil did not open: %s is not installed in %s' % (
                ' and '.join(absent), os.path.join(documents, 'site-packages')))
            return False
        package = view_package(forge_home)
        if package is None:
            print('Anvil is off: .forge/forge.json says "presenter": "builtin"')
            return False
        import editorkit_juno
        shown = False
        with editorkit_juno.windows() as ek:
            presenter = fit(package, documents, forge_home)
            shown = bool(ek._app.on_main(presenter.show_after_run)(run) is not False)
        return shown
    except KeyboardInterrupt:
        return True                       # stopped in Juno: the windows are closed
    except Exception:
        print('Anvil could not show this run; the packet is on the clipboard.')
        print(traceback.format_exc(limit=4))
        return False
    finally:
        if package:
            forget(package)

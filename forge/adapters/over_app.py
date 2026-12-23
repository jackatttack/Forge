"""Show a finished run in Anvil, floating over Juno or PythonIDE.

Role: present · Part of: forge/adapters

    from forge.adapters import over_app
    again = over_app.show(run, project_root, forge_home, app='juno')

The same Anvil and editorkit as in Pythonista. It needs the editorkit_juno layer,
which serves both apps. Without it, or when forge.json says "presenter": "builtin", no
window opens, the console says why, and the packet stays the result. Called after the
packet is on the clipboard, so a problem here never costs a run.

The script stays until every window is closed. Confirm run, Run clipboard and the
other run buttons put a bundle on the clipboard and close the windows. show() is then
True, and the launcher runs what is on the clipboard: neither app has an address that
could start the launcher again.

What the windows said is kept in <forge home>/anvil_log.txt, for when one misbehaves.
"""
import importlib
import importlib.util
import os
import sys
import traceback

BUNDLED = 'forge.adapters.pythonista.anvil'
BUILTIN = 'builtin'
LOG = 'anvil_log.txt'
PACKAGES = {'juno': 'site-packages', 'pythonide': ''}      # where the app keeps them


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


def addressed(text, app):
    """A bundle Anvil copies, addressed to this app. A Shortcut sends one with
    no address to Pythonista, where this app's run cannot be confirmed."""
    if text and text.startswith('ENV: pythonista'):
        return text.replace('ENV: pythonista', 'ENV: ' + app, 1)
    if text and text.startswith('FORGE confirm '):
        return 'ENV: %s\n%s' % (app, text)
    return text


def fit(package, forge_home, app, run_again):
    """Point Anvil at this app's folders, and give buttons that need Pythonista
    something they can do here. Returns the package's forge_presenter module."""
    from forge.adapters.pythonista.landing import model
    items, landing, run_forge, toolbox_page, presenter = (
        importlib.import_module(package + '.' + name)
        for name in ('items', 'landing', 'run_forge', 'toolbox_page', 'forge_presenter'))

    runs = os.path.join(forge_home, 'artifacts', 'runs')
    model.RUNS_FOLDER = items.RUNS_FOLDER = runs
    for name in ('answers_path', 'load_answers', 'save_answers'):
        function = getattr(items, name)
        function.__defaults__ = function.__defaults__[:-1] + (runs,)

    run_forge.run_clipboard_bundle = run_again
    toolbox_page.available = lambda: False       # Toolbox works on Pythonista's editor

    copy = landing.Landing.copy
    landing.Landing.copy = lambda self, text, *words: copy(self, addressed(text, app), *words)
    landing.Landing.open_file = (
        lambda self, path, line: self.open_workstation_folio(path)
        if hasattr(self, 'open_workstation_folio') else landing.say('Open it in the app'))
    return presenter


def forget(package):
    """Drop Anvil's modules: the next run gets a fresh editorkit, and they
    would hold on to this one."""
    for name in list(sys.modules):
        if name == package or name.startswith(package + '.'):
            del sys.modules[name]


def ready(run, project_root, forge_home, app):
    """The Anvil to use, or None once the console has said why there is none."""
    if not isinstance(run, dict):
        return None
    absent = missing()
    if absent:
        # The folder matters: a launcher left in an old folder looks there.
        print('Anvil did not open: %s is not installed in %s' % (
            ' and '.join(absent), os.path.join(project_root, PACKAGES.get(app, ''))))
        return None
    package = view_package(forge_home)
    if package is None:
        print('Anvil is off: .forge/forge.json says "presenter": "builtin"')
    return package


def fresh_log(forge_home):
    path = os.path.join(forge_home, LOG)
    try:
        with open(path, 'w', encoding='utf-8'):
            return path
    except OSError:
        return None


def show(run, project_root, forge_home, app='juno'):
    """Show run and wait until the windows are closed. True when a button asked
    for the bundle on the clipboard to be run next."""
    package, asked = None, []
    try:
        package = ready(run, project_root, forge_home, app)
        if package is None:
            return False
        import editorkit_juno
        with editorkit_juno.windows(fresh_log(forge_home)) as ek:
            def run_again(say=print):
                asked.append(True)
                ek.close_windows()
                return True
            presenter = fit(package, forge_home, app, run_again)
            ek._app.on_main(presenter.show_after_run)(run)
    except KeyboardInterrupt:
        return False                      # stopped in the app: the windows are closed
    except Exception:
        print('Anvil could not show this run; the packet is on the clipboard.')
        print(traceback.format_exc(limit=4))
    finally:
        if package:
            forget(package)
    return bool(asked)

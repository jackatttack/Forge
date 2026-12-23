"""
Review the clipboard: show what a bundle would do, whatever it says on top.

Role: run · Part of: forge/adapters/pythonista · Entry

forge_entry.py runs what is on the clipboard, and it is the bundle's own DRYRUN
line that makes it a dry run. Here the person decides instead. Nothing on the
clipboard is ever run from here: a bundle without DRYRUN is still only shown, and
FORGE confirm, rerun and resume are refused.

A launcher is two lines (forge_review.py). On a Forge without this file they
fail to import, and nothing happens.

    from forge.adapters.pythonista.review_entry import main
    main()
"""

import os

PROJECT_ROOT = '~/Documents'


def main(project_root=None, read=None, write=None, present=True):
    """Returns the run, or None for an empty clipboard."""
    import forge

    if read is None or write is None:
        from forge.adapters.pythonista import pasteboard
        read, write = read or pasteboard.get_text, write or pasteboard.set_text
    bundle = str(read() or '')
    if not bundle.strip():
        print('Forge review: the clipboard is empty.')
        return None
    root = os.path.abspath(os.path.expanduser(project_root or PROJECT_ROOT))
    progress = _listener() if present else None
    run = forge.run_text(bundle, project_root=root, on_event=progress, review=True)
    write(forge.render_standard(run).replace('\x00', r'\x00'))
    if present:
        _show(run, progress)
    return run


def _listener():
    """The presenter named in forge.json, else the classic console, else none."""
    try:
        from forge.adapters.pythonista import presenter
        from forge.adapters.pythonista.console_ui import ForgeConsoleUI
        return presenter.make_listener(ForgeConsoleUI) or ForgeConsoleUI()
    except Exception:
        return None


def _show(run, progress):
    """Presentation only. If nothing can draw it, the packet is printed."""
    try:
        from forge.adapters.pythonista import presenter
        presenter.show_after_run(run, progress)
    except Exception:
        import forge
        print(forge.render_standard(run))

"""Launch Forge asynchronously from Anvil.

Role: run · Part of: anvil/run_forge · Entry

Ask UIKit to launch forge_entry.py through Pythonista's URL scheme.
The launcher owns clipboard input, validation and execution.

Keep the tap callback short. Reading the clipboard twice and opening
the URL through webbrowser inside a WebView callback introduced two
unnecessary opportunities for the UI to block.
"""
import time
from urllib.parse import quote


# ---- Settings (editable) ---------------------------------------------

LAUNCHER = 'forge_entry.py'     # Relative to Pythonista Documents.
TAP_GUARD_SECONDS = 1.0        # Ignore accidental repeat launches.


# ---- Launching -------------------------------------------------------

_last_launch = None


def launcher_url(launcher=LAUNCHER):
    """Pythonista's URL that runs launcher."""
    return 'pythonista3://%s?action=run' % quote(launcher)


def open_launcher(url):
    """Submit an asynchronous URL request to UIKit on the UI thread."""
    from objc_util import ObjCClass, ns, on_main_thread

    @on_main_thread
    def submit():
        application = ObjCClass('UIApplication').sharedApplication()
        target = ObjCClass('NSURL').URLWithString_(url)
        if target is None:
            raise ValueError('Invalid Forge launcher URL')
        application.openURL_options_completionHandler_(
            target, ns({}), None
        )

    submit()


def run_clipboard_bundle(say=print):
    """Request one launch. True means submitted, not completed."""
    global _last_launch

    now = time.monotonic()
    if (_last_launch is not None
            and now - _last_launch < TAP_GUARD_SECONDS):
        return False

    _last_launch = now
    try:
        open_launcher(launcher_url())
    except Exception as error:
        _last_launch = None
        say('Could not start Forge: %s' % error)
        return False
    return True
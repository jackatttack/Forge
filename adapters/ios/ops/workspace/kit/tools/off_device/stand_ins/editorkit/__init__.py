"""The real editorkit, off the phone, with a stand-in for its window.

Role: check · Part of: tools/off_device

Runs the packed editorkit's own __init__ in this module, so its pages, cards,
fields, jobs and stores are the real ones. Then off_device_window gives it a
window with no motion. Pack editorkit with any project that uses it.
"""

import os
from pathlib import Path

_REAL = (Path(os.environ.get("OFF_DEVICE_TREE", "."))
         / "projects/editorkit/editorkit")
if not _REAL.is_dir():
    raise ImportError("editorkit needs the phone, or a pack that names it")

__path__ = [str(_REAL)]
__file__ = str(_REAL / "__init__.py")
exec(compile((_REAL / "__init__.py").read_text(encoding="utf-8"),
             __file__, "exec"), globals())

import off_device_window
off_device_window.fit(globals())
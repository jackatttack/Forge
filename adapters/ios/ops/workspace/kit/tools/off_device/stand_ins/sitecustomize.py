"""Off-device: let code that loads Apple's PDFKit start up without it.

Role: check · Part of: tools/off_device

Python imports this by itself at start-up. objc_util's PDFDocument then reads
the file with pypdf.
"""

import ctypes

_CDLL = ctypes.CDLL


class CDLL(_CDLL):
    def __init__(self, name=None, *args, **options):
        if name and "PDFKit" in str(name):
            self._name = name
            return
        super().__init__(name, *args, **options)


ctypes.CDLL = CDLL
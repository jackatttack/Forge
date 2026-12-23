"""Off-device stand-in for objc_util: PDF text works, the rest needs the phone.

Role: check · Part of: tools/off_device · Pure
"""

import ctypes


def on_main_thread(function):
    return function


def ns(value):
    return value


def sel(name):
    return name


class CGPoint(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]


class CGSize(ctypes.Structure):
    _fields_ = [("width", ctypes.c_double), ("height", ctypes.c_double)]


class CGRect(ctypes.Structure):
    _fields_ = [("origin", CGPoint), ("size", CGSize)]


class NSRange(ctypes.Structure):
    _fields_ = [("location", ctypes.c_ulong), ("length", ctypes.c_ulong)]


nsurl = ns
CGFloat = ctypes.c_double
UIEdgeInsets = CGRect
ObjCInstance = ObjCBlock = c = None


def create_objc_class(name, *args, **options):
    raise RuntimeError("making the class %s needs the phone" % name)


class _Page:
    def __init__(self, page):
        self.page = page

    def string(self):
        return self.page.extract_text()


class _PDF:
    def initWithURL_(self, path):
        import pypdf
        self.reader = pypdf.PdfReader(path)
        return self

    def pageCount(self):
        return len(self.reader.pages)

    def pageAtIndex_(self, index):
        return _Page(self.reader.pages[index])


class ObjCClass:
    def __init__(self, name):
        self.name = name

    def __getattr__(self, name):
        if (self.name, name) == ("NSURL", "fileURLWithPath_"):
            return str
        if (self.name, name) == ("PDFDocument", "alloc"):
            return _PDF
        raise RuntimeError("%s.%s needs the phone" % (self.name, name))
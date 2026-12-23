"""Off-device stand-in for ui: views that hold their settings and draw nothing.

Role: check · Part of: tools/off_device

WebView is the exception. With a browser attached (desktop.py does it) the
page is real: Chrome shows it, its scripts run, and its links come back to the
delegate as they do in Pythonista. With none, a page just waits, unloaded.
"""

browser = None               # desktop.py puts its browser here

ALIGN_LEFT, ALIGN_CENTER, ALIGN_RIGHT, ALIGN_JUSTIFIED, ALIGN_NATURAL = range(5)
AUTOCAPITALIZE_NONE, AUTOCAPITALIZE_WORDS, AUTOCAPITALIZE_SENTENCES = range(3)
CONTENT_SCALE_TO_FILL, CONTENT_SCALE_ASPECT_FIT = range(2)
NAMES = {"white": "#ffffff", "black": "#000000", "clear": "#00000000"}


def parse_color(colour):
    if isinstance(colour, (tuple, list)):
        return tuple(colour) + (1.0,) * (4 - len(colour))
    if isinstance(colour, (int, float)):
        return (colour, colour, colour, 1.0)
    text = NAMES.get(colour, colour or "#00000000").lstrip("#")
    if len(text) == 3:
        text = "".join(letter * 2 for letter in text)
    values = [int(text[i:i + 2], 16) / 255 for i in range(0, len(text), 2)]
    return tuple(values) + (1.0,) * (4 - len(values))


def animate(animation, *args, completion=None, **options):
    animation()
    if completion:
        completion()


def measure_string(text, max_width=0, font=("", 14), **options):
    return len(str(text)) * font[1] * 0.55, font[1] * 1.2


class _Plain:
    """What a view's objc_instance answers here: nothing of interest."""

    def className(self):
        return "OffDevice"

    def subviews(self):
        return []

    def respondsToSelector_(self, name):
        return False

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *args: None


class View:
    def __new__(cls, *args, **options):
        view = object.__new__(cls)
        view.__dict__.update(subviews=[], superview=None, name="", hidden=False,
                             _frame=(0.0, 0.0, 100.0, 100.0),
                             objc_instance=_Plain())
        return view

    def __init__(self, *args, **options):
        for name, value in options.items():
            setattr(self, name, value)

    @property
    def frame(self):
        return self._frame

    @frame.setter
    def frame(self, frame):
        resized = tuple(frame)[2:] != self._frame[2:]
        self._frame = tuple(float(value) for value in frame)
        if resized:
            self.layout()

    @property
    def bounds(self):
        return (0.0, 0.0) + self._frame[2:]

    def layout(self):
        pass

    def add_subview(self, view):
        view.superview = self
        self.subviews.append(view)

    def remove_subview(self, view):
        if view in self.subviews:
            self.subviews.remove(view)
        view.superview = None

    def bring_to_front(self):
        pass

    send_to_back = set_needs_display = bring_to_front


def _side(index):
    def read(view):
        return view._frame[index]

    def write(view, value):
        frame = list(view._frame)
        frame[index] = value
        view.frame = frame
    return property(read, write)


View.x, View.y, View.width, View.height = map(_side, range(4))


class Label(View):
    pass


class Button(View):
    pass


class TextField(View):
    pass


class TextView(View):
    pass


class ScrollView(View):
    pass


class ImageView(View):
    pass


class Image:
    """Only so that code can ask whether something is one."""


class WebView(View):
    delegate = None
    html = ""

    def load_html(self, html):
        self.html = html
        if browser is not None:
            browser.load(self, html)

    def eval_js(self, script):
        return browser.run(self, script) if browser is not None else ""


def __getattr__(name):
    if name.startswith("__"):
        raise AttributeError(name)
    raise NotImplementedError("ui.%s needs the phone" % name)
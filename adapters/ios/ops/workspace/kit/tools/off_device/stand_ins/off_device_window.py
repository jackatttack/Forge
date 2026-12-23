"""The window editorkit's pages live in off the phone: no motion, no gestures.

Role: check · Part of: tools/off_device

It keeps what the real Window promises a page: names, one page showing, a
sheet over it, events and a clock. Pins, docking, dragging, the header and
its tabs are the phone's and are not here.
"""

SIZE = (393, 760)            # a page on an iPhone, in points
COLOURS = {"background": "#1b1e27", "bar_background": "#242833",
           "default_text": "#e8eaf0", "line_number": "#8d93a5",
           "tint": "#6cb2ff", "separator_line": "#3a4050"}
SYNTAX = {"kw": "#ff7ab2", "fn": "#6cb2ff", "cls": "#8be0d0",
          "builtin": "#b98cff", "self": "#b98cff", "str": "#ffd479",
          "num": "#ffa45c", "com": "#7d8499"}

windows = []


class Window:
    def __init__(self, title="", *args, key=None, **options):
        from editorkit.windows import look
        self.palette = look.palette()
        self.title, self.key = title, key or title
        self.pages, self.page, self.sheet = [], None, None
        self.place = "hidden"
        self.clock, self.listeners = [], {}

    # ---- Pages and the sheet --------------------------------------------

    def _fit(self, thing):
        """The view for anything a page takes: a view, cards, HTML or text."""
        from editorkit.windows import content
        view = content.view_for(thing, self)
        view.frame = (0, 0) + SIZE
        return view

    def add_page(self, name, thing):
        self.pages.append((name, self._fit(thing)))
        self.page = self.page or name
        return self

    def set_page_content(self, name, thing):
        if name not in self.page_names():
            return self.add_page(name, thing)
        self.pages = [(old, self._fit(thing) if old == name else view)
                      for old, view in self.pages]
        return self

    def page_names(self):
        return [name for name, _ in self.pages]

    def set_page(self, name):
        if name in self.page_names() and name != self.page:
            self.page = name
            self.emit("page", name)

    def show_sheet(self, view):
        old, self.sheet = self.sheet, view
        if view is not None:
            self._fit(view)
        if old is not None and old is not view and hasattr(
                old, "sheet_closed"):
            old.sheet_closed(self)
        return self

    def close_sheet(self):
        return self.show_sheet(None)

    def showing(self):
        """The view a person would see: the sheet, or else the page."""
        return self.sheet or dict(self.pages).get(self.page)

    # ---- Life -----------------------------------------------------------

    def show(self, page=None):
        self.page = page or self.page
        self.place = "panel"
        if self not in windows:
            windows.append(self)
        return self

    def close(self):
        if self in windows:
            windows.remove(self)
        self.place = "closed"
        self.emit("close")

    def on(self, event, function):
        self.listeners.setdefault(event, []).append(function)
        return function

    def emit(self, event, *values):
        for function in list(self.listeners.get(event, [])):
            function(self, *values)

    def every(self, function):
        self.clock.append(function)
        return function

    def beat(self, now=0):
        """One tick of the clock, for the window and all it holds."""
        for function in list(self.clock):
            function(now)
        for view in [view for _, view in self.pages] + [self.sheet]:
            if hasattr(view, "tick"):
                view.tick(now)

    # ---- Accepted, and nothing to see -----------------------------------

    def when_still(self, function):
        function(self)

    def can_use_console(self):
        return False

    def _quiet(self, *args, **options):
        return self

    set_panel_look = set_full_look = set_title = set_pin_text = _quiet
    add_button = set_button = remove_button = set_accessory = _quiet
    minimise = to_dock = to_panel = to_console = restyle = focus = _quiet


def fit(names):
    """Give the real editorkit this window and a fixed set of colours."""
    from editorkit import themes, windows as package
    from editorkit.windows import window
    for place in (window, package):
        place.Window = Window
        place.live_windows = lambda: list(windows)
    names.update(Window=Window, live_windows=package.live_windows)
    for name, function in {
            "theme_colours": lambda: dict(COLOURS),
            "syntax_colours": lambda: dict(SYNTAX),
            "current_theme": lambda: "Off device",
            "theme_names": lambda: ["Off device"]}.items():
        setattr(themes, name, function)
        if name in names:
            names[name] = function
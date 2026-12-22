"""Source code on an editorkit page: colours, line numbers, wrapping.

Role: present · Part of: anvil/folio

Stands in for the CodeMirror view where a workspace has none, with the few
calls folio_source.py makes: build_payload, set_font_size and set_wrap.
"""

from editorkit.web import codeview, tiles


# ---- Settings (editable) ---------------------------------------------

COLOURED_LINES = 6000            # longer files are shown without colours

CSS = """
html, body, #results { background: #0d1323 !important; }
#results { padding: 6px 0 30px !important; }
.fp { color: #eef3ff; font-family: Menlo, monospace; font-size: 13px; line-height: 1.45; }
.fp-line { display: flex; }
.fp-number { flex: 0 0 auto; text-align: right; padding: 0 10px 0 6px; color: #62718f;
    -webkit-user-select: none; }
.fp-code { white-space: pre-wrap; overflow-wrap: anywhere; min-width: 0; flex: 1 1 auto; }
.fp-long .fp-code { white-space: pre; overflow-wrap: normal; }
.fp-line.marked { background: rgba(138, 180, 255, .16); }
"""


def build_payload(text, path='', line=1, highlight_lines=(), wrap=True, font_size=13.0,
                  **ignored):
    return {'text': str(text or ''), 'path': str(path), 'line': int(line or 1),
            'highlight': set(highlight_lines or ()), 'wrap': bool(wrap),
            'font_size': float(font_size)}


def code_html(payload):
    lines = payload['text'].split('\n')
    python = payload['path'].endswith('.py') and len(lines) <= COLOURED_LINES
    classes = codeview.syntax_classes(payload['text']) if python else {}
    width = '%.1fem' % (0.62 * len(str(len(lines))) + 1.2)
    rows = []
    for number, line in enumerate(lines, 1):
        marked = ' marked' if number in payload['highlight'] else ''
        rows.append('<div class="fp-line%s" id="fp-%d"><div class="fp-number" style="width:%s">'
                    '%d</div><div class="fp-code">%s</div></div>'
                    % (marked, number, width, number,
                       codeview.line_html(line, classes.get(number, []), []) or ' '))
    return '<div class="fp">%s</div>' % ''.join(rows)


class PlainCode(tiles.Code):
    page_margin = 0

    def __init__(self, window, payload):
        tiles.Code.__init__(self, window, extra_css=CSS)
        self.set_html(code_html(payload))
        self.set_font_size(payload['font_size'])
        self.set_wrap(payload['wrap'])
        if payload['line'] > 1:
            self.run("document.getElementById('fp-%d').scrollIntoView({block: 'center'})"
                     % min(payload['line'], payload['text'].count('\n') + 1))

    def set_font_size(self, size):
        self.run("document.querySelector('.fp').style.fontSize = '%.1fpx'" % float(size))

    def set_wrap(self, on):
        self.run("document.querySelector('.fp').className = '%s'" % ('fp' if on else 'fp fp-long'))

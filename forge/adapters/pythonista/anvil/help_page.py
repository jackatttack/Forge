"""Anvil's Help page: Forge's operations, its docs and the workspace's
guides, in the prose look of the Toolbox's Explain.

Role: present · Part of: anvil/help · Pure

Pure: build_list, build_op and build_doc turn help_data's records into
cards.Page objects. Taps hand back:

    ('help_op', name)            an operation's full help
    ('help_doc', kind, name)     a Forge doc or a guide
    ('help_back',)               ◀ Help at the top: back a level
    ('help_section', key)        a section of the home page
    ('help_lesson', key)         a Forge lesson, in a window of its own
    ('run_text', bundle)         copy a bundle and run Forge
    ('open', path, line)         open a file (Toolbox's lessons)
    ('copy_text', text, done)    copy text, then say done

The list reads like a settings screen: one column of rows in rounded
groups, names in code type, words in the system font. A page ends with
its copy button and ↑ Top; going back is the ◀ in the window's header
(landing.py), so nothing sits over the words.

markdown_blocks reads READMEs and guides; Forge's plain text (its .txt
docs, the bundle grammar) goes through renders.forge_text_blocks.
"""
from editorkit.web import cards, prose

from . import help_content
from . import page as run_page
from . import renders


# --- Settings ---------------------------------------------------------------

CODE_INDENT = '    '           # markdown: indented this far after a blank line is code
MARKDOWN_SNIFF_LINES = 40      # a # heading in this many lines: read as markdown
BACK = ('help_back',)

SANS = "-apple-system,system-ui,'Helvetica Neue',sans-serif"

CSS = """
.hp-group{background:var(--wash);border-radius:12px;overflow:hidden;margin:6px 0 16px}
.hp-row{position:relative;padding:10px 30px 10px 12px;cursor:pointer;font-family:SANS;
  border-top:1px solid var(--rule)}
.hp-row:first-child{border-top:none}
.hp-row::after{content:'\\203A';position:absolute;right:12px;top:50%;
  transform:translateY(-50%);color:var(--muted);font-size:20px}
.hp-name{font-family:Menlo,monospace;font-weight:600;font-size:14px;color:var(--accent)}
.hp-name.hp-local{color:var(--text)}
.hp-title{font-weight:600;font-size:15px;line-height:1.3;color:var(--text)}
.hp-words{font-size:14px;line-height:1.4;color:var(--muted);margin-top:2px}
.hp-slug{font-family:Menlo,monospace;font-size:11px;color:var(--muted);margin-top:4px}
.hp-none{color:var(--muted);margin:14px 4px;font-family:SANS}
.hp-foot{margin:20px 0 10px}
.hp-ops{display:grid;grid-template-columns:repeat(auto-fill,minmax(104px,1fr));gap:8px;margin:6px 0 16px}
.hp-op{background:var(--wash);border-radius:10px;padding:9px 10px;cursor:pointer}
.hp-op-name{font-family:Menlo,monospace;font-weight:600;font-size:14px;color:var(--accent)}
.hp-op-name.hp-local{color:var(--text)}
.hp-op-words{font-family:SANS;font-size:12px;color:var(--muted);margin-top:2px}
.hp-bundle{margin:2px 0 18px}
.hp-runs{margin:6px 0 0}
""".replace('SANS', SANS)


def escape(text):
    return cards.escape(str(text))


# --- The list ---------------------------------------------------------------

def op_row(page, op):
    return ('<div class="hp-row"%s><div class="hp-name%s">%s</div>'
            '<div class="hp-words">%s</div></div>'
            % (page.go(('help_op', op.name)), '' if op.public else ' hp-local',
               escape(op.name), escape(op.summary or 'No summary.')))


def doc_source(doc):
    if doc.kind == 'guide':
        return 'library/guides/%s.md' % doc.name
    return 'FORGE bundle' if doc.name == 'bundle' else 'FORGE docs %s' % doc.name


def doc_row(page, doc):
    return ('<div class="hp-row"%s><div class="hp-title">%s</div>'
            '<div class="hp-words">%s</div><div class="hp-slug">%s</div></div>'
            % (page.go(('help_doc', doc.kind, doc.name)), escape(doc.title),
               escape(doc.words), escape(doc_source(doc))))


def add_section(page, label, aside, rows):
    if not rows:
        return
    run_page.section_label(page, label, aside)
    page.parts.append('<div class="hp-group">%s</div>' % ''.join(rows))


def build_list(ops, docs, guides):
    page = cards.Page()
    page.parts.append('<div class="av-page">')
    if not ops:
        page.parts.append('<div class="hp-none">Forge\'s operations could not be read here.</div>')
    public = [op for op in ops if op.public]
    local = [op for op in ops if not op.public]
    add_section(page, 'OPERATIONS', '%d public' % len(public), [op_row(page, op) for op in public])
    add_section(page, 'FORGE DOCS', run_page.plural(len(docs), 'page'),
                [doc_row(page, doc) for doc in docs])
    add_section(page, 'LOCAL OPS', '%d installed' % len(local), [op_row(page, op) for op in local])
    add_section(page, 'GUIDES', run_page.plural(len(guides), 'guide'),
                [doc_row(page, doc) for doc in guides])
    page.parts.append('</div>')
    return page


# --- One page ---------------------------------------------------------------

def add_foot(page, copy_label, copy_text):
    """The end of a page: copy its bundle, or jump back to the top."""
    page.parts.append('<div class="av-buttons hp-foot">'
                      '<div class="av-button"%s>%s</div>'
                      '<div class="av-button" style="cursor:pointer" '
                      'onclick="window.scrollTo(0,0)">↑ Top</div></div>'
                      % (page.go(('copy_text', copy_text, 'Copied: run Forge to paste it')),
                         escape(copy_label)))


def add_back_row(page):
    """◀ Help on its own row at the top (the header's ◀ alone is too small
    and not obvious)."""
    page.parts.append('<div class="av-buttons"><div class="av-button"%s>◀ Help</div></div>'
                      % page.go(BACK))


def build_op(op):
    page = cards.Page()
    page.parts.append('<div class="av-page">')
    add_back_row(page)
    facts = ['core op' if op.public else 'local extension']
    if op.target:
        facts.append('target: ' + op.target)
    if op.body:
        facts.append('body: ' + op.body)
    blocks = [prose.heading(op.name, 1), prose.meta(' · '.join(facts))]
    if op.summary:
        blocks.append(prose.text(op.summary))
    if op.brief:
        blocks.append(prose.text(op.brief))
    if op.example:
        blocks += [prose.heading('Example', 3), prose.code('\n'.join(op.example), python=False)]
    if op.directives:
        blocks += [prose.heading('Directives', 3), prose.terms(op.directives)]
    if op.readme.strip():
        blocks.append(prose.heading('Reference', 2))
        blocks += markdown_blocks(op.readme, skip_title=op.name, shift=1)
    page.parts.append(prose.article(*blocks))
    add_foot(page, 'Copy help bundle', 'ENV: pythonista\nFORGE help %s full\n' % op.name)
    page.parts.append('</div>')
    return page


def build_doc(doc, text):
    page = cards.Page()
    page.parts.append('<div class="av-page">')
    add_back_row(page)
    if doc.kind == 'guide':
        where = 'Guide · library/guides/%s.md' % doc.name
        copy_label, copy_text = 'Copy guide bundle', 'ENV: pythonista\nMEMORY guide %s\n' % doc.name
    else:
        where = 'Forge doc · %s' % doc_source(doc)
        copy_label, copy_text = 'Copy doc bundle', 'ENV: pythonista\n%s\n' % doc_source(doc)
    blocks = [prose.heading(doc.title, 1), prose.meta(where)]
    if looks_like_markdown(text):
        blocks += markdown_blocks(text, skip_title=doc.title)
    else:
        blocks += renders.forge_text_blocks(text, limit=None)
    page.parts.append(prose.article(*blocks))
    add_foot(page, copy_label, copy_text)
    page.parts.append('</div>')
    return page


# --- The learning tab: home, sections, lessons --------------------------------

HOME_CARD_WIDTH = 130          # narrowest a home card gets before the grid drops a column


def build_home():
    """Help's front page: a line of welcome, then a card per section in the
    Toolbox's look."""
    page = cards.Page()
    page.parts.append('<div class="av-page">')
    page.parts.append(prose.article(prose.heading('Forge help', 1),
                                    prose.meta(help_content.HOME_LINE)))
    page.grid([cards.Card(title, item=('help_section', key), body=cards.face(emoji, caption))
               for key, emoji, title, caption in help_content.SECTIONS],
              min_width=HOME_CARD_WIDTH)
    page.parts.append('</div>')
    return page


def bundle_html(page, bundle):
    """One ready-made bundle: its title, a line on what it does, the text
    with ⧉ Copy, and ▶ Run when it can run as it stands."""
    blocks = [prose.heading(bundle['title'], 3)]
    if bundle.get('words'):
        blocks.append(prose.text(bundle['words']))
    blocks.append(prose.code(bundle['bundle'], python=False))
    html = prose.article(*blocks)
    if bundle.get('run', True):
        html += ('<div class="av-buttons hp-runs"><div class="av-button"%s>▶ Run</div></div>'
                 % page.go(('run_text', bundle['bundle'])))
    return '<div class="hp-bundle">%s</div>' % html


def op_grid_html(page, ops):
    """Operations as small tiles: the name, and a few plain words."""
    tiles = ['<div class="hp-op"%s><div class="hp-op-name%s">%s</div>'
             '<div class="hp-op-words">%s</div></div>'
             % (page.go(('help_op', op.name)), '' if op.public else ' hp-local',
                escape(op.name), escape(help_content.OP_WORDS.get(op.name, '')))
             for op in ops]
    return '<div class="hp-ops">%s</div>' % ''.join(tiles)


def lesson_row(page, lesson):
    return ('<div class="hp-row"%s><div class="hp-title">%s %s</div>'
            '<div class="hp-words">%s</div></div>'
            % (page.go(('help_lesson', lesson['key'])), escape(lesson['emoji']),
               escape(lesson['title']), escape(lesson['words'])))


def toolbox_lesson_row(page, title, path):
    return ('<div class="hp-row"%s><div class="hp-title">%s</div>'
            '<div class="hp-words">Opens in the editor: run it to start.</div></div>'
            % (page.go(('open', path, 1)), escape(title)))


def build_section(key, ops=(), docs=(), guides=(), toolbox_lessons=()):
    """One section of the home page. ops, docs, guides and toolbox_lessons
    are only read by the sections that show them."""
    page = cards.Page()
    page.parts.append('<div class="av-page">')
    add_back_row(page)
    entry = help_content.section(key) or (key, '', key.title(), '')
    page.parts.append(prose.article(prose.heading(entry[2], 1), prose.meta(entry[3])))

    if key == 'start':
        page.parts.append(prose.article(*markdown_blocks(help_content.START)))
        page.parts += [bundle_html(page, bundle) for bundle in help_content.START_BUNDLES]
    elif key == 'tour':
        page.parts.append(prose.article(*markdown_blocks(help_content.TOUR_INTRO)))
        page.parts += [bundle_html(page, step) for step in help_content.TOUR]
        page.parts.append(bundle_html(page, help_content.MODEL_TOUR))
    elif key == 'bundles':
        page.parts.append(prose.article(*markdown_blocks(help_content.BUNDLES_INTRO)))
        page.parts += [bundle_html(page, bundle) for bundle in help_content.BUNDLES]
    elif key == 'lessons':
        add_section(page, 'FORGE', run_page.plural(len(help_content.LESSONS), 'lesson'),
                    [lesson_row(page, lesson) for lesson in help_content.LESSONS])
        add_section(page, 'TOOLBOX', run_page.plural(len(toolbox_lessons), 'lesson'),
                    [toolbox_lesson_row(page, title, path) for title, path in toolbox_lessons])
    elif key == 'ops':
        public = [op for op in ops if op.public]
        local = [op for op in ops if not op.public]
        run_page.section_label(page, 'PUBLIC', '%d' % len(public))
        page.parts.append(op_grid_html(page, public))
        if local:
            run_page.section_label(page, 'LOCAL', '%d installed' % len(local))
            page.parts.append(op_grid_html(page, local))
    elif key == 'docs':
        add_section(page, 'FORGE DOCS', run_page.plural(len(docs), 'page'),
                    [doc_row(page, doc) for doc in docs])
        add_section(page, 'GUIDES', run_page.plural(len(guides), 'guide'),
                    [doc_row(page, doc) for doc in guides])
    page.parts.append('</div>')
    return page


def build_lesson(lesson):
    """A Forge lesson for its own window: heading, the lesson, nothing to
    go back to (closing the window is the way out)."""
    page = cards.Page()
    page.parts.append('<div class="av-page">')
    blocks = [prose.heading('%s %s' % (lesson['emoji'], lesson['title']), 1),
              prose.meta(lesson['words'])]
    blocks += markdown_blocks(lesson['text'])
    page.parts.append(prose.article(*blocks))
    page.parts.append('</div>')
    return page


# --- Reading markdown -------------------------------------------------------

def looks_like_markdown(text):
    for line in str(text).splitlines()[:MARKDOWN_SNIFF_LINES]:
        if line.startswith('# ') or line.startswith('## '):
            return True
    return False


def next_is_code(lines, index):
    """Whether the next non-blank line after index is indented code."""
    for line in lines[index + 1:]:
        if line.strip():
            return line.startswith(CODE_INDENT)
    return False


def markdown_blocks(text, skip_title=None, shift=0):
    """Markdown as prose blocks: # headings (pushed down shift levels), - and
    1. bullets, Key: value terms, and code indented four spaces after a
    blank line. Blank lines inside code are kept, so a bundle example stays
    one block to copy. A level-1 heading equal to skip_title is dropped:
    the page already shows it."""
    lines = [line.rstrip().replace('\t', CODE_INDENT) for line in str(text).splitlines()]
    built = renders.ProseBuilder()
    for index, line in enumerate(lines):
        stripped = line.strip()
        level = len(stripped) - len(stripped.lstrip('#'))
        after_blank = index == 0 or not lines[index - 1].strip()
        term = renders.TERM_LINE.match(stripped)
        if not stripped:
            if built.kind == 'code' and next_is_code(lines, index):
                built.add('code', '')
            else:
                built.finish()
        elif line.startswith(CODE_INDENT) and (built.kind == 'code' or after_blank):
            built.add('code', line[len(CODE_INDENT):])
        elif 1 <= level <= 4 and stripped[level:level + 1] == ' ':
            words = stripped[level:].strip()
            if level == 1 and skip_title and words.lower() == str(skip_title).lower():
                built.finish()
            else:
                built.heading(words, min(level + shift, 4))
        elif stripped[:2] in ('- ', '* '):
            built.bullet('• ' + stripped[2:])
        elif renders.is_numbered(stripped):
            built.bullet(stripped)
        elif built.kind == 'bullet' and line[:1] == ' ':
            built.held.append(stripped)
        elif term and line[:1] != ' ':
            built.add('terms', term.groups())
        else:
            built.add('prose', stripped)
    return built.finished_blocks()
"""
EDITOR custom op.

Role: run · Part of: anvil/editor_op

Schedule Pythonista editor navigation and annotations after a Forge run.

portable-forge-editor-op: added by an iOS install, never by pip. It lets Forge point you at
specific files and lines without making the editor behaviour part of the public
portable core.
"""

import os
import time
import traceback


SPEC = {
    'name': 'EDITOR',
    'target_kind': 'none',
    'body_mode': 'optional',
    'allowed_directives': set(['ARGS', 'DELAY', 'LOAD_DELAY', 'STEP_DELAY', 'NEW_TAB', 'LOG']),
    'required_directives': set(),
}


HELP = {
    'summary': 'Open and annotate Pythonista files, PREVIEW attachments inline in Anvil, REVIEW documents and collect feedback.',
    'subject': [
        'Body is a small step script: FILE, CLEAR, ANNOTATE, SELECT, WAIT.',
        'Quick open: ARGS: open path/to/file.py [line] opens one file and selects the line.',
        'PREVIEW path | optional caption shows an attachment in Anvil. Use a workspace-relative PDF, raster image, image folder or source file.',
        'REVIEW path | optional caption adds the attachment and an Approve / Reject / Revise question with an editable comment.',
        'Attachments reference existing files or outputs generated earlier in the bundle. They never execute Python.',
        'Anvil items, in the same body: OPEN path [line], ASK question | a | b, PICK question | a | b (tick several), SCALE question [| low | high] (0-10), CHECK text (done or couldn\'t test), NOTE text.',
        'Anvil holds OPEN, CHECK, ASK, PICK and SCALE when the run was not clean (the reply marks them held or skipped); NOTE always shows.',
        'COPY label, then the text indented 4 spaces below: shown with Copy, and Run when the text is a bundle. Always shows.',
    ],
    'minimal_example': [
        'EDITOR',
        'DELAY: 1.0',
        'BEGIN_BODY',
        'FILE scratch/example.py',
        'CLEAR',
        'ANNOTATE 10 warning This line needs review.',
        'SELECT 10',
        'WAIT 2.0',
        'FILE scratch/other.py',
        'ANNOTATE 4 success This file was also touched.',
        'SELECT 4',
        'END_BODY',
    ],
    'common_failures': [
        'Pythonista editor module is unavailable.',
        'Target file does not exist.',
        'Line number is not an integer.',
        'Console remains visible if console.hide_output is unavailable.',
    ],
    'safe_usage': [
        'EDITOR v0 does not edit disk files.',
        'Use after mutating ops to visually review changed code.',
        'Use DELAY so Forge output renders before editor navigation starts.',
        'Keep live-edit behaviour out of v0.',
    ],
}


HINTS = {
    '_max_hints': 1,
    'body': {
        'message': 'EDITOR needs a body script.',
        'why': 'The body tells Forge which files and lines to show in Pythonista.',
        'example': [
            'EDITOR',
            'BEGIN_BODY',
            'FILE scratch/example.py',
            'ANNOTATE 10 warning Review this line.',
            'SELECT 10',
            'END_BODY',
        ],
        'next': ['Add FILE / ANNOTATE / SELECT commands in the body.'],
    },
}


_KEEPALIVE = []


def _truthy(value):
    return str(value or '').strip().lower() in ('yes', 'true', '1', 'y', 'on')


def _float(value, default):
    try:
        return float(str(value or '').strip())
    except Exception:
        return default


def _project_root(ctx):
    return os.path.abspath((ctx or {}).get('project_root') or os.getcwd())


def _rel_abs(root, rel):
    rel = str(rel or '').strip()
    if not rel:
        raise ValueError('empty path')
    if os.path.isabs(rel):
        abs_path = os.path.abspath(rel)
    else:
        abs_path = os.path.abspath(os.path.join(root, rel))
    root_abs = os.path.abspath(root)
    if not (abs_path == root_abs or abs_path.startswith(root_abs + os.sep)):
        raise ValueError('path escapes project root: %s' % rel)
    return abs_path


def _line_start_offset(text, line_no):
    if line_no <= 1:
        return 0
    pos = 0
    current = 1
    while current < line_no:
        idx = text.find('\n', pos)
        if idx == -1:
            return len(text)
        pos = idx + 1
        current += 1
    return pos


# --- Anvil items (EDITOR v2) --------------------------------------------------
#
# OPEN, ASK, PICK, SCALE, CHECK and NOTE are not editor steps. execute() hands them to
# Anvil in result['data']['anvil'], and Anvil shows them on the run's
# landing (projects/anvil/docs/DESIGN.txt). Anvil, which sees the whole
# finished run, decides what is skipped when the run was not clean.

ITEM_KINDS = ('open', 'ask', 'check', 'note', 'pick', 'scale', 'copy',
              'preview')
# Anvil's presenter: a personal install, or the copy that ships with Forge.
ANVIL_PRESENTERS = ('anvil.forge_presenter', 'forge.adapters.pythonista.anvil.forge_presenter')


def _parse_item(s, lineno):
    """One Anvil item line (OPEN, ASK, PICK, SCALE, CHECK, NOTE), or None for
    other lines. PICK is ASK with several answers allowed; SCALE asks 0-10,
    with optional words for each end."""
    verb, _, rest = s.partition(' ')
    verb = verb.upper()
    rest = rest.strip()

    if verb in ('PREVIEW', 'REVIEW'):
        path, separator, caption = rest.partition('|')
        path = path.strip()
        caption = caption.strip()
        if not path:
            raise ValueError(
                'line %d: %s expects a workspace path' % (lineno, verb))
        if os.path.isabs(path) or '..' in path.replace('\\', '/').split('/'):
            raise ValueError(
                'line %d: use a workspace-relative attachment path' % lineno)
        return {
            'kind': 'preview',
            'path': path,
            'text': caption or os.path.basename(path.rstrip('/')),
            'review': verb == 'REVIEW',
            'line': lineno,
        }
    if verb == 'OPEN':
        path, target_line = rest, None
        tail = rest.rsplit(None, 1)
        if len(tail) == 2 and tail[1].isdigit():
            path, target_line = tail[0].strip(), int(tail[1])
        if not path:
            raise ValueError('line %d: OPEN expects: OPEN path [line]' % lineno)
        return {'kind': 'open', 'path': path, 'target_line': target_line, 'line': lineno}

    if verb in ('ASK', 'PICK'):
        parts = [part.strip() for part in rest.split('|')]
        options = [part for part in parts[1:] if part]
        if not parts[0]:
            raise ValueError('line %d: %s expects: %s question | answer | answer'
                             % (lineno, verb, verb))
        if verb == 'PICK' and len(options) < 2:
            raise ValueError('line %d: PICK expects two or more choices: PICK question | a | b'
                             % lineno)
        return {'kind': verb.lower(), 'text': parts[0], 'options': options, 'line': lineno}

    if verb == 'SCALE':
        parts = [part.strip() for part in rest.split('|')]
        if not parts[0] or len(parts) > 3:
            raise ValueError('line %d: SCALE expects: SCALE question [| low end | high end]' % lineno)
        return {'kind': 'scale', 'text': parts[0],
                'low': parts[1] if len(parts) > 1 else '',
                'high': parts[2] if len(parts) > 2 else '', 'line': lineno}

    if verb in ('CHECK', 'NOTE'):
        if not rest:
            raise ValueError('line %d: %s expects some text' % (lineno, verb))
        return {'kind': verb.lower(), 'text': rest, 'line': lineno}

    return None


def _items_for_anvil(root, steps):
    """The body's Anvil items as plain data, in body order."""
    items = []
    for step in steps:
        kind = step.get('kind')
        if kind not in ITEM_KINDS:
            continue
        item = {'kind': kind}
        if kind == 'preview':
            path = step['path']
            item['path'] = path
            item['text'] = step['text']
            item['review'] = bool(step.get('review'))
            try:
                absolute = os.path.realpath(_rel_abs(root, path))
                workspace = os.path.realpath(root)
                inside = os.path.commonpath((workspace, absolute)) == workspace
                item['missing'] = not (
                    inside and (os.path.isfile(absolute)
                                or os.path.isdir(absolute)))
                item['folder'] = bool(
                    inside and os.path.isdir(absolute))
            except (OSError, ValueError):
                item['missing'] = True
                item['folder'] = False
            items.append(item)
            if item['review']:
                items.append({
                    'kind': 'ask',
                    'text': 'Review: %s [%s]' % (item['text'], path),
                    'options': ['Approve', 'Reject', 'Revise'],
                    'attachment': path,
                    'missing': item['missing'],
                })
            continue
        if kind == 'open':
            item['path'] = step['path']
            item['target_line'] = step.get('target_line')
            try:
                item['missing'] = not os.path.isfile(_rel_abs(root, step['path']))
            except ValueError:
                item['missing'] = True
        else:
            item['text'] = step['text']
            if kind in ('ask', 'pick'):
                item['options'] = list(step.get('options') or [])
            if kind == 'scale':
                item['low'] = step.get('low') or ''
                item['high'] = step.get('high') or ''
            if kind == 'copy':
                item['content'] = step.get('content') or ''
        items.append(item)
    return items


def _anvil_presents(ctx):
    """True when Anvil shows this run: forge.json names an Anvil presenter,
    or names none and Forge's automatic choice is the Anvil it ships with
    (editorkit and the Toolbox installed). Asks Forge's own seam, so the
    two can never disagree."""
    environment = (ctx or {}).get('environment') or {}
    name = str(environment.get('presenter') or '').strip()
    if name:
        return name in ANVIL_PRESENTERS
    try:
        from forge.adapters.pythonista.presenter import bundled_name
        return bool(bundled_name())
    except Exception:
        return False


def _items_preview(items, anvil_presents):
    """The items as packet text, so the chat sees what was asked."""
    lines = ['Anvil items: %d' % len(items)]
    if not anvil_presents:
        lines.append("Anvil is not Forge's presenter: ASK, CHECK and NOTE are listed here only.")
    for number, item in enumerate(items, 1):
        if item['kind'] == 'preview':
            words = '%s | %s' % (item['path'], item['text'])
            if item.get('missing'):
                words += ' (unavailable)'
        elif item['kind'] == 'open':
            words = item['path']
            if item.get('target_line'):
                words += ' %d' % item['target_line']
            if item.get('missing'):
                words += '  (file not found)'
        else:
            words = item['text']
        lines.append('%d. %s %s' % (number, item['kind'].upper(), words))
    return '\n'.join(lines)


def _parse_line(raw, lineno):
    s = raw.strip()
    if not s or s.startswith('#'):
        return None

    upper = s.upper()

    if upper.startswith('FILE '):
        return {'kind': 'file', 'path': s[5:].strip(), 'line': lineno}
    if upper.startswith('FILE:'):
        return {'kind': 'file', 'path': s.split(':', 1)[1].strip(), 'line': lineno}

    if upper == 'CLEAR':
        return {'kind': 'clear', 'line': lineno}

    if upper.startswith('WAIT '):
        return {'kind': 'wait', 'seconds': s[5:].strip(), 'line': lineno}
    if upper.startswith('WAIT:'):
        return {'kind': 'wait', 'seconds': s.split(':', 1)[1].strip(), 'line': lineno}

    if upper.startswith('SELECT '):
        return {'kind': 'select', 'target_line': s[7:].strip(), 'line': lineno}
    if upper.startswith('SELECT:'):
        return {'kind': 'select', 'target_line': s.split(':', 1)[1].strip(), 'line': lineno}

    if upper.startswith('ANNOTATE '):
        rest = s[9:].strip()
        parts = rest.split(None, 2)
        if len(parts) < 3:
            raise ValueError('line %d: ANNOTATE expects: ANNOTATE line style text' % lineno)
        return {
            'kind': 'annotate',
            'target_line': parts[0],
            'style': parts[1],
            'text': parts[2],
            'line': lineno,
        }

    item = _parse_item(s, lineno)
    if item is not None:
        return item

    raise ValueError('line %d: unknown EDITOR command: %s' % (lineno, s))


def _parse_body(body):
    """Body lines to steps. COPY label takes the lines indented four spaces
    under it (blank lines inside kept) as its text, dedented: something for
    the user to copy, or run when it is a bundle."""
    steps = []
    lines = (body or '').splitlines()
    index = 0
    while index < len(lines):
        raw = lines[index]
        lineno = index + 1
        index += 1
        stripped = raw.strip()
        if stripped.upper() == 'COPY' or stripped.upper().startswith('COPY '):
            content, index = _indented_block(lines, index)
            if not content.strip():
                raise ValueError(
                    'line %d: COPY expects a label, then the text to copy '
                    'indented 4 spaces on the lines below it' % lineno)
            steps.append({'kind': 'copy', 'text': stripped[4:].strip() or 'Copy',
                          'content': content, 'line': lineno})
            continue
        step = _parse_line(raw, lineno)
        if step:
            steps.append(step)
    return steps


def _indented_block(lines, index):
    """(text, next index): the lines from index indented four or more
    spaces, dedented by four. A blank line stays inside when the block
    carries on after it."""
    taken = []
    while index < len(lines):
        line = lines[index]
        if line.startswith('    '):
            taken.append(line[4:])
            index += 1
        elif (not line.strip() and index + 1 < len(lines)
              and lines[index + 1].startswith('    ')):
            taken.append('')
            index += 1
        else:
            break
    return '\n'.join(taken), index



def _target_words(parsed_op):
    return [p.lower() for p in _target_text(parsed_op).split()]


def _target_text(parsed_op):
    """The raw ARGS (or target) string, case preserved for paths."""
    directives = (parsed_op or {}).get('directives') or {}
    return str(directives.get('ARGS') or (parsed_op or {}).get('target') or '').strip()


def _open_request(parsed_op):
    """Return (path, line) for ARGS: open <path> [line], or None.

    A trailing whole number is the line to select; everything between
    'open' and it is the path, so paths containing spaces still work.
    line is None when no number is given.
    """
    text = _target_text(parsed_op)
    parts = text.split()
    if not parts or parts[0].lower() != 'open':
        return None
    rest = text[len(parts[0]):].strip()
    line = None
    tail = rest.rsplit(None, 1)
    if len(tail) == 2 and tail[1].isdigit():
        rest, line = tail[0].strip(), int(tail[1])
    return rest, line


def _steps_for_open(path, line):
    """Quick open: show one file and, optionally, select one line."""
    steps = [{'kind': 'file', 'path': path, 'line': 0}]
    if line is not None:
        steps.append({'kind': 'select', 'target_line': str(line), 'line': 0})
    return steps


def _line_count(path):
    try:
        with open(path, 'r', encoding='utf-8', errors='replace') as f:
            return len(f.read().splitlines())
    except Exception:
        return 1


def _show_run_include_noise(ctx):
    run = (ctx or {}).get('run') or {}
    parsed = run.get('current_parsed_op') or {}
    words = _target_words(parsed)
    return 'all' in words or 'verbose' in words


def _is_show_run_noise(rel):
    rel = str(rel or '').replace('\\', '/').strip()
    base = os.path.basename(rel)

    if rel.startswith('scratch/patch_'):
        return True
    if rel.startswith('scratch/probe_'):
        return True
    if rel.startswith('scratch/') and base.endswith('_log.txt'):
        return True
    if rel.startswith('scratch/') and base.endswith('_log_v2.txt'):
        return True
    if rel.startswith('scratch/') and base.endswith('_log_v3.txt'):
        return True
    if rel.startswith('scratch/') and base.endswith('_log_v4.txt'):
        return True

    return False


def _steps_for_show_run(root, ctx):
    run = (ctx or {}).get('run') or {}
    touched = run.get('touched_files') or []
    include_noise = _show_run_include_noise(ctx)
    seen = set()
    files = []

    for item in touched:
        rel = item.get('rel') or item.get('path') or item.get('file') or ''
        rel = str(rel).strip()
        if not rel or rel in seen:
            continue

        if not include_noise and _is_show_run_noise(rel):
            continue

        try:
            abs_path = _rel_abs(root, rel)
        except Exception:
            continue

        if not os.path.isfile(abs_path):
            continue

        seen.add(rel)
        files.append((rel, abs_path, item))

    steps = []

    for index, pair in enumerate(files, 1):
        rel, abs_path, item = pair
        focus_line = 1

        steps.append({'kind': 'file', 'path': rel, 'line': 0})
        steps.append({'kind': 'clear', 'line': 0})
        steps.append({
            'kind': 'annotate',
            'target_line': str(focus_line),
            'style': 'success',
            'text': 'SHOW RUN: file %d of %d touched by this Forge run.' % (index, len(files)),
            'line': 0,
        })

        if item.get('existed_before') is False:
            steps.append({
                'kind': 'annotate',
                'target_line': str(focus_line),
                'style': 'mark',
                'text': 'This file was created during the run.',
                'line': 0,
            })
        else:
            steps.append({
                'kind': 'annotate',
                'target_line': str(focus_line),
                'style': 'warning',
                'text': 'This file was touched during the run. Future versions can derive tighter changed-line ranges from DIFF.',
                'line': 0,
            })

        steps.append({'kind': 'select', 'target_line': str(focus_line), 'line': 0})

        if index < len(files):
            steps.append({'kind': 'wait', 'seconds': '1.4', 'line': 0})

    return steps


def _steps_from_target(root, ctx, parsed_op, body):
    request = _open_request(parsed_op)
    if request is not None:
        return _steps_for_open(*request)
    words = _target_words(parsed_op)
    if len(words) >= 2 and words[0] == 'show' and words[1] == 'run':
        return _steps_for_show_run(root, ctx)
    return _parse_body(body)


# Failure gating (forge.core.operation_policy). Showing a run or playing a
# scripted review only presents what happened, so those still run after an
# earlier failure. "open <path>" is different: it ends a bundle by handing
# someone a file to run on device, and after a failure the work it was meant
# to show did not all land (an install may have been skipped). So open is
# declared as an effect and is skipped after a failure, and its own failure
# never blocks anything else.
OWN_FAILURE_BLOCKS = False


def effect(parsed_op):
    return 'workspace' if _open_request(parsed_op) is not None else 'read'


def describe_dry_run(ctx, parsed_op, files):
    """What a dry run says of this op (forge/core/dryrun): what it opens,
    how much it asks, and any bundle it offers to run."""
    request = _open_request(parsed_op)
    if request is not None:
        return {'words': 'Opens %s in the editor' % request[0],
                'changes_files': False}
    steps = _parse_body(parsed_op.get('body') or '') if parsed_op.get('body') else []
    kinds = [step['kind'] for step in steps]
    said = ['opens ' + step['path'] for step in steps if step['kind'] == 'open']
    asks = sum(kinds.count(kind) for kind in ('ask', 'pick', 'scale', 'check'))
    if asks:
        said.append('asks %d question%s' % (asks, '' if asks == 1 else 's'))
    offered = [step.get('content') or '' for step in steps if step['kind'] == 'copy']
    if offered:
        said.append('offers %d text%s to copy or run' % (
            len(offered), '' if len(offered) == 1 else 's'))
    answer = {'words': 'Shows you things: ' + ', '.join(said) if said else 'Looks only',
              'changes_files': False}
    if any(_runs_at_once(text) for text in offered):
        answer.update(attention=True, words=answer['words'] + '. One of them is a bundle '
                      'that would run at once, without being shown first')
    return answer


def _runs_at_once(text):
    """True for a bundle offered with ▶ Run that has no DRYRUN on top."""
    from forge.core.dryrun import starts_dry
    from forge.core.parser import parse_bundle
    from forge.core.preparse import take_env_header

    if starts_dry(text):
        return False
    parsed = parse_bundle(take_env_header(text)[0])
    return bool(parsed['ops']) and not parsed['errors']


def validate(parsed_op):
    errors = []
    body = parsed_op.get('body') or ''
    words = _target_words(parsed_op)
    auto_mode = len(words) >= 2 and words[0] == 'show' and words[1] == 'run'

    # Automatic modes derive their steps at runtime from ctx/run data, so they
    # deliberately do not require or validate a body script.
    if auto_mode:
        return errors

    # ARGS: open <path> [line] derives its own steps, so it needs no body.
    request = _open_request(parsed_op)
    if request is not None:
        if not request[0]:
            errors.append('EDITOR open needs a path: ARGS: open path/to/file.py [line]')
        return errors

    if not body.strip():
        errors.append('EDITOR requires body commands, or use ARGS: show run')
        return errors

    try:
        steps = _parse_body(body)
        if not steps:
            errors.append('EDITOR body has no runnable commands')
    except Exception as e:
        errors.append(str(e))
        return errors

    styles = set(['success', 'warning', 'error', 'mark'])

    for step in steps:
        if step['kind'] in ('annotate', 'select'):
            try:
                int(str(step.get('target_line') or '').strip())
            except Exception:
                errors.append('line %d: line number must be an integer' % step.get('line'))

        if step['kind'] == 'annotate':
            style = str(step.get('style') or '').strip().lower()
            if style not in styles:
                errors.append('line %d: annotation style must be one of: %s' % (
                    step.get('line'),
                    ', '.join(sorted(styles)),
                ))

        if step['kind'] == 'wait':
            try:
                float(str(step.get('seconds') or '').strip())
            except Exception:
                errors.append('line %d: WAIT expects seconds' % step.get('line'))

    return errors


class _EditorPlan(object):
    def __init__(self, root, steps, settings):
        self.root = root
        self.steps = steps
        self.settings = settings
        self.index = 0
        self.current_abs = None
        self.current_rel = None
        self.done = False

    def log(self, msg):
        log_rel = self.settings.get('log') or 'scratch/editor_op_log.txt'
        try:
            log_abs = _rel_abs(self.root, log_rel)
            parent = os.path.dirname(log_abs)
            if parent and not os.path.isdir(parent):
                os.makedirs(parent)
            with open(log_abs, 'a', encoding='utf-8') as f:
                f.write('%s  %s\n' % (time.strftime('%H:%M:%S'), msg))
        except Exception:
            pass

    def hide_console(self):
        try:
            import console
            console.hide_output()
        except Exception as e:
            self.log('hide_console failed: %r' % e)

    def schedule(self, delay):
        try:
            import ui
            ui.delay(self.run_next, max(0.0, float(delay)))
        except Exception:
            self.log('schedule failed:\n' + traceback.format_exc())

    def start(self):
        _KEEPALIVE.append(self)
        self.log('EDITOR plan start: %d step(s)' % len(self.steps))
        self.schedule(self.settings.get('delay'))

    def select_line(self, editor, line_no):
        text = editor.get_text() or ''
        start = _line_start_offset(text, line_no)
        end = text.find('\n', start)
        if end == -1:
            end = len(text)
        editor.set_selection(start, end, scroll=True)
        self.log('selected line %s range=(%s,%s)' % (line_no, start, end))

    def run_next(self):
        if self.done:
            return

        try:
            self.hide_console()

            if self.index >= len(self.steps):
                self.done = True
                self.log('EDITOR plan complete')
                return

            step = self.steps[self.index]
            self.index += 1

            import editor

            kind = step.get('kind')

            if kind == 'file':
                rel = step.get('path') or ''
                abs_path = _rel_abs(self.root, rel)
                if not os.path.isfile(abs_path):
                    self.log('file missing: %s' % rel)
                    self.schedule(self.settings.get('step_delay'))
                    return

                self.current_abs = abs_path
                self.current_rel = rel
                editor.open_file(abs_path, new_tab=self.settings.get('new_tab'))
                self.log('opened file: %s' % rel)
                self.schedule(self.settings.get('load_delay'))
                return

            if kind == 'wait':
                seconds = _float(step.get('seconds'), self.settings.get('step_delay'))
                self.log('wait %.2fs' % seconds)
                self.schedule(seconds)
                return

            if not self.current_abs:
                self.log('step skipped before FILE: %s' % kind)
                self.schedule(self.settings.get('step_delay'))
                return

            if kind == 'clear':
                editor.clear_annotations(self.current_abs)
                self.log('cleared annotations: %s' % self.current_rel)
                self.schedule(self.settings.get('step_delay'))
                return

            if kind == 'annotate':
                line_no = int(str(step.get('target_line')).strip())
                style = str(step.get('style') or 'warning').strip().lower()
                text = step.get('text') or ''
                editor.annotate_line(line_no, text=text, style=style, expanded=True, filename=self.current_abs, scroll=False)
                self.log('annotated %s:%s style=%s' % (self.current_rel, line_no, style))
                self.schedule(self.settings.get('step_delay'))
                return

            if kind == 'select':
                active = editor.get_path()
                if active != self.current_abs:
                    editor.open_file(self.current_abs, new_tab=self.settings.get('new_tab'))
                    self.index -= 1
                    self.log('re-opened current file before select: %s' % self.current_rel)
                    self.schedule(self.settings.get('load_delay'))
                    return

                line_no = int(str(step.get('target_line')).strip())
                self.select_line(editor, line_no)
                self.schedule(self.settings.get('step_delay'))
                return

            self.log('unknown runtime step: %s' % kind)
            self.schedule(self.settings.get('step_delay'))

        except Exception:
            self.log('EDITOR runtime error:\n' + traceback.format_exc())
            self.schedule(self.settings.get('step_delay'))


def execute(ctx, parsed_op, result):
    root = _project_root(ctx)
    directives = parsed_op.get('directives') or {}
    body = parsed_op.get('body') or ''

    # Quick open fails loudly on a bad path; body scripts only log it.
    request = _open_request(parsed_op)
    if request is not None:
        try:
            abs_path = _rel_abs(root, request[0])
        except ValueError as e:
            result['status'] = 'FAILED_NOT_FOUND'
            result['message'] = 'EDITOR open: %s' % e
            return
        if not os.path.isfile(abs_path):
            result['status'] = 'FAILED_NOT_FOUND'
            result['message'] = 'EDITOR open: file not found: %s' % request[0]
            return

    try:
        steps = _steps_from_target(root, ctx, parsed_op, body)
    except Exception as e:
        result['status'] = 'FAILED_PARSE'
        result['message'] = str(e)
        return

    # Anvil items leave the step list here. With Anvil presenting, it shows
    # them (and opens a lone OPEN). Without it, OPEN still opens its file,
    # as ARGS: open does.
    items = _items_for_anvil(root, steps)
    steps = [step for step in steps if step.get('kind') not in ITEM_KINDS]
    anvil_presents = _anvil_presents(ctx)
    if items and not anvil_presents:
        for item in items:
            if item['kind'] == 'open' and not item.get('missing'):
                steps.extend(_steps_for_open(item['path'], item['target_line']))

    if items and not steps:
        result['status'] = 'APPLIED'
        result['message'] = 'EDITOR: %d item(s) for Anvil' % len(items)
        result['preview'] = _items_preview(items, anvil_presents)
        result['data'] = {'steps': 0, 'files': [], 'annotations': 0, 'selections': 0,
                          'anvil': {'items': items}}
        return

    if not steps:
        result['status'] = 'FAILED_NOT_FOUND'
        result['message'] = 'EDITOR found no files to show'
        result['preview'] = 'EDITOR show run\\n(no touched files found for this run)'
        result['data'] = {'steps': 0, 'files': [], 'annotations': 0, 'selections': 0}
        return

    settings = {
        'delay': _float(directives.get('DELAY'), 1.2),
        'load_delay': _float(directives.get('LOAD_DELAY'), 0.9),
        'step_delay': _float(directives.get('STEP_DELAY'), 0.35),
        'new_tab': _truthy(directives.get('NEW_TAB') or 'no'),
        'log': str(directives.get('LOG') or 'scratch/editor_op_log.txt').strip(),
    }

    plan = _EditorPlan(root, steps, settings)
    plan.start()

    files = [s.get('path') for s in steps if s.get('kind') == 'file']
    annotations = [s for s in steps if s.get('kind') == 'annotate']
    selections = [s for s in steps if s.get('kind') == 'select']

    preview = [
        'EDITOR scheduled: ' + (str((parsed_op.get('directives') or {}).get('ARGS') or parsed_op.get('target') or '').strip() or 'manual'),
        'delay: %.2fs' % settings['delay'],
        'load_delay: %.2fs' % settings['load_delay'],
        'step_delay: %.2fs' % settings['step_delay'],
        'new_tab: %s' % settings['new_tab'],
        'log: %s' % settings['log'],
        'steps: %d' % len(steps),
        'files: %d' % len(files),
        'annotations: %d' % len(annotations),
        'selections: %d' % len(selections),
        '',
        'Files:',
    ]
    for path in files[:20]:
        preview.append('- ' + str(path))
    if len(files) > 20:
        preview.append('... clipped %d file(s) ...' % (len(files) - 20))

    result['status'] = 'APPLIED'
    result['message'] = 'Editor review scheduled: %d step(s)' % len(steps)
    result['preview'] = '\n'.join(preview).rstrip()
    result['data'] = {
        'steps': len(steps),
        'files': files,
        'annotations': len(annotations),
        'selections': len(selections),
        'settings': settings,
    }
    if items:
        result['data']['anvil'] = {'items': items}
        result['preview'] += '\n\n' + _items_preview(items, anvil_presents)

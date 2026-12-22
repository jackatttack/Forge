"""Folio: read PDFs, pictures, picture folders and source in a window.

Role: present, run · Part of: anvil/folio · Entry

Anvil opens it; run by hand it starts at its file browser. The viewing surface owns gestures through
ekTouch.viewport. A worker produces images and the window clock delivers
the newest result. Document progress is independent of Forge.
"""

import os
import runpy


# ---- Settings (editable) ---------------------------------------------

WINDOW_KEY = 'editorkit.folio.reader'
STATE_FOLDER = '~/Documents/.editorkit'      # where reading positions are kept
STATE_FILE = 'folio_reading.json'

# (title, path from the workspace) for documents always listed. None ship.
DOCUMENTS = ()

CSS = """
html, body {
    background: #0b1120 !important;
    margin: 0 !important;
}
#results { padding: 0 !important; margin: 0 !important; }
.fr {
    background: #0b1120;
    color: #eef3ff;
    font: 15px/1.35 -apple-system, sans-serif;
    padding: 8px 9px 16px;
    box-sizing: border-box;
    -webkit-user-select: none;
}
.fr * { box-sizing: border-box; }
.fr .bar {
    display: flex;
    align-items: center;
    gap: 6px;
}
.fr .btn {
    display: flex;
    justify-content: center;
    align-items: center;
    min-height: 42px;
    border-radius: 11px;
    padding: 8px 12px;
    background: #1d2941;
    color: #b6c7e6;
    font-size: 14px;
    font-weight: 570;
    cursor: pointer;
    white-space: nowrap;
}
.fr .btn:active { opacity: .6; }
.fr .btn.chosen {
    color: #101a2d;
    background: #97bcff;
}
.fr .grow { flex: 1; min-width: 0; }
.fr .caption {
    font-size: 12px;
    color: #93a6c8;
    padding: 9px 4px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}
.fr .counter {
    flex: 1;
    text-align: center;
    font-size: 16px;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
}
.fr .stage {
    width: 100%;
    height: 340px;
    position: relative;
    background: #070c16;
    overflow: hidden;
    touch-action: none;
    border-radius: 7px;
}
.fr .stage img {
    max-width: none !important;
    max-height: none !important;
    position: absolute;
    display: block;
    left: 0;
    top: 0;
    transform-origin: 0 0;
    will-change: transform;
    pointer-events: none;
    -webkit-user-drag: none;
}
.fr .placeholder {
    display: flex;
    align-items: center;
    justify-content: center;
    height: 100%;
    width: 100%;
    padding: 24px;
    text-align: center;
    color: #9eb4d8;
}
.fr .bottom { margin-top: 9px; }
.fr .arrow { font-size: 23px; min-width: 48px; }
.fr .scale {
    font-size: 12px;
    color: #91b9ff;
    font-variant-numeric: tabular-nums;
}
.fr .rail {
    height: 3px;
    background: #1c2940;
    margin-top: 9px;
    border-radius: 3px;
    overflow: hidden;
}
.fr .rail div {
    height: 100%;
    background: #77d9c3;
}
.fr .error { color: #ff9cae; }
"""

# ---- Immersive reading ------------------------------------------------

CSS += """
html, body, #results {
    width: 100% !important;
    height: 100% !important;
    padding: 0 !important;
    margin: 0 !important;
    overflow: hidden !important;
}
.fr {
    position: absolute;
    top: 0;
    right: 0;
    bottom: 0;
    left: 0;
    width: 100%;
    height: 100%;
    padding: 0;
    overflow: hidden;
    background: #070c16;
}
.fr .stage {
    position: absolute;
    left: 0;
    top: 0;
    width: 100%;
    height: 100%;
    border-radius: 0;
    background: #070c16;
    z-index: 1;
}
.fr .overlay {
    position: absolute;
    left: 9px;
    right: 9px;
    z-index: 4;
    opacity: 0;
    visibility: hidden;
    pointer-events: none;
    transition: opacity .17s ease, transform .17s ease,
                visibility 0s linear .17s;
    background: rgba(15,24,43,.94);
    border: 1px solid rgba(180,201,238,.16);
    border-radius: 17px;
    box-shadow: 0 5px 20px rgba(0,0,0,.24);
    -webkit-backdrop-filter: blur(16px);
    backdrop-filter: blur(16px);
    padding: 8px;
}
.fr .top-controls {
    top: 9px;
    transform: translateY(-9px);
}
.fr .bottom-controls {
    bottom: 10px;
    transform: translateY(9px);
}
.fr.controls .overlay {
    opacity: 1;
    visibility: visible;
    pointer-events: auto;
    transform: translateY(0);
    transition-delay: 0s;
}
.fr .bottom {
    margin-top: 0;
}
.fr .caption {
    padding: 9px 5px 1px;
    font-size: 12px;
}
.fr .scale {
    padding: 9px 5px 1px;
}
.fr .btn {
    min-height: 42px;
    padding: 8px 10px;
    font-size: 14px;
    border-radius: 11px;
}
.fr .arrow {
    min-width: 43px;
    font-size: 24px;
}
.fr .counter {
    font-size: 15px;
    font-weight: 600;
}
.fr .rail {
    margin: 8px 4px 1px;
    height: 3px;
}
.fr .page-flash {
    position: absolute;
    z-index: 3;
    bottom: 15px;
    left: 50%;
    transform: translateX(-50%);
    padding: 6px 13px;
    border-radius: 20px;
    background: rgba(13,21,38,.82);
    color: #f3f6ff;
    font-size: 13px;
    font-weight: 550;
    font-variant-numeric: tabular-nums;
    pointer-events: none;
    opacity: 0;
    animation: folioFlash 1.15s ease both;
}
.fr.controls .page-flash {
    display: none;
}
@keyframes folioFlash {
    0% { opacity: 0; }
    12% { opacity: 1; }
    64% { opacity: 1; }
    100% { opacity: 0; }
}
"""
SCRIPT = r"""
/* Folio's single-page viewing surface.
   Role: present · Part of: anvil/folio
   Receives an image in the page. Hands page turns to Python. */
(function () {
    var bound = null;
    var dispose = null;
    var layoutNow = null;
    var controlsVisible = false;

    function showControls(visible) {
        controlsVisible = visible;
        var reader = document.querySelector('.fr');
        if (reader) {
            reader.classList.toggle('controls', visible);
        }
    }

    function attach() {
        var stage = document.getElementById('folio-stage');
        if (!stage || stage === bound) { return; }
        if (dispose) { dispose(); }
        bound = stage;
        window.folioFit = null;
        showControls(controlsVisible);
        var image = stage.querySelector('img');
        var scaleLabel = document.getElementById('folio-scale');
        var mode = stage.getAttribute('data-mode') || 'page';
        var scale = 1;
        var x = 0;
        var y = 0;
        var minimum = 1;
        var maximum = 8;
        var width = 1;
        var height = 1;
        var swipeX = 0;
        var swipeY = 0;
        var pinched = false;
        var travel = 0;
        var previousWidth = 0;
        var previousHeight = 0;

        // Motion settings: velocity in CSS pixels per millisecond.
        var decay = 0.994;
        var stopSpeed = 0.025;
        var maximumSpeed = 2.8;
        var velocityX = 0;
        var velocityY = 0;
        var lastDrag = 0;
        var lastFrame = 0;
        var motionFrame = 0;
        var paintFrame = 0;
        var lastPercentage = -1;

        function queuePaint() {
            if (paintFrame) { return; }
            paintFrame = requestAnimationFrame(function () {
                paintFrame = 0;
                if (bound === stage) { paint(); }
            });
        }

        function stopMotion() {
            if (motionFrame) {
                cancelAnimationFrame(motionFrame);
                motionFrame = 0;
            }
            velocityX = 0;
            velocityY = 0;
            lastDrag = 0;
            lastFrame = 0;
        }

        function coast(now) {
            motionFrame = 0;
            if (bound !== stage || !document.body.contains(stage)) {
                stopMotion();
                return;
            }
            var elapsed = Math.min(32, Math.max(1, now - lastFrame));
            lastFrame = now;
            var friction = Math.pow(decay, elapsed);
            velocityX *= friction;
            velocityY *= friction;

            var wantedX = x + velocityX * elapsed;
            var wantedY = y + velocityY * elapsed;
            x = wantedX;
            y = wantedY;
            paint();

            // A page edge absorbs movement on that axis only.
            if (Math.abs(x - wantedX) > 0.01) { velocityX = 0; }
            if (Math.abs(y - wantedY) > 0.01) { velocityY = 0; }

            if (Math.hypot(velocityX, velocityY) > stopSpeed) {
                motionFrame = requestAnimationFrame(coast);
            } else {
                stopMotion();
            }
        }

        function startMotion() {
            var now = performance.now();
            if (!lastDrag || now - lastDrag > 85 ||
                Math.hypot(velocityX, velocityY) < 0.09) {
                stopMotion();
                return;
            }
            lastFrame = now;
            motionFrame = requestAnimationFrame(coast);
        }

        function sampleVelocity(dx, dy) {
            var now = performance.now();
            var elapsed = lastDrag ? now - lastDrag : 16;
            if (elapsed > 85) {
                velocityX = 0;
                velocityY = 0;
                elapsed = 16;
            }
            elapsed = Math.max(5, elapsed);
            lastDrag = now;
            var vx = clamp(dx / elapsed, -maximumSpeed, maximumSpeed);
            var vy = clamp(dy / elapsed, -maximumSpeed, maximumSpeed);
            velocityX = velocityX * 0.55 + vx * 0.45;
            velocityY = velocityY * 0.55 + vy * 0.45;
        }

        function clamp(value, low, high) {
            return Math.max(low, Math.min(high, value));
        }

        function paint() {
            if (!image || !image.naturalWidth) { return; }
            var w = width * scale;
            var h = height * scale;
            var sw = stage.clientWidth;
            var sh = stage.clientHeight;
            x = w <= sw ? (sw - w) / 2 : clamp(x, sw - w, 0);
            y = h <= sh ? (sh - h) / 2 : clamp(y, sh - h, 0);
            image.style.transform =
                'translate3d(' + x + 'px,' + y + 'px,0) scale(' + scale + ')';
            var percentage = Math.round(100 * scale / minimum);
            if (scaleLabel && percentage !== lastPercentage) {
                lastPercentage = percentage;
                scaleLabel.textContent = percentage + '%';
            }
        }

        function fit(nextMode) {
            stopMotion();
            mode = nextMode || mode;
            if (!image || !image.naturalWidth) { return; }
            width = image.naturalWidth;
            height = image.naturalHeight;
            image.style.width = width + 'px';
            image.style.height = height + 'px';
            var sw = stage.clientWidth;
            var sh = stage.clientHeight;
            if (!sw || !sh) { return; }
            previousWidth = sw;
            previousHeight = sh;
            minimum = Math.min(sw / width, sh / height);
            maximum = Math.max(minimum * 8, sw / width * 2);
            scale = mode === 'width' ? sw / width : minimum;
            x = (sw - width * scale) / 2;
            y = mode === 'width' ? 0 : (sh - height * scale) / 2;
            paint();
        }

        function layout() {
            var available = Math.max(1, window.innerHeight);
            stage.parentElement.style.height = available + 'px';
            stage.style.height = available + 'px';
            if (stage.clientWidth !== previousWidth ||
                stage.clientHeight !== previousHeight) {
                fit(mode);
            }
        }

        layoutNow = layout;
        layout();
        if (!image) {
            if (stage.querySelector('.error')) {
                showControls(true);
            }
            return;
        }

        image.onload = function () { fit(mode); };
        if (image.complete && image.naturalWidth) { fit(mode); }

        function resetGesture() {
            swipeX = 0;
            swipeY = 0;
            pinched = false;
            travel = 0;
        }

        var braking = false;

        function brake() {
            braking = !!motionFrame;
            stopMotion();
        }

        stage.addEventListener('touchstart', brake, {passive: true});
        stage.addEventListener('pointerdown', brakePointer, {passive: true});

        function brakePointer(event) {
            if (event.pointerType !== 'touch') { brake(); }
        }

        var releaseViewport = window.ekTouch.viewport(stage, {
            drag: function (dx, dy) {
                travel += Math.hypot(dx, dy);
                if (scale <= minimum * 1.015 && !pinched) {
                    swipeX += dx;
                    swipeY += dy;
                    return;
                }
                sampleVelocity(dx, dy);
                x += dx;
                y += dy;
                queuePaint();
            },
            pinch: function (ratio) {
                pinched = true;
                stopMotion();
                var old = scale;
                scale = clamp(scale * ratio, minimum, maximum);
                var cx = stage.clientWidth / 2;
                var cy = stage.clientHeight / 2;
                x = cx - (cx - x) * scale / old;
                y = cy - (cy - y) * scale / old;
                queuePaint();
            },
            release: function () {
                if (!pinched && travel < 9) {
                    if (!braking) {
                        showControls(!controlsVisible);
                    }
                } else if (!pinched && Math.abs(swipeX) > 48 &&
                           Math.abs(swipeX) > Math.abs(swipeY) * 1.45) {
                    showControls(false);
                    window.ekSend('folioTurn', {
                        delta: swipeX < 0 ? 1 : -1
                    });
                } else if (scale > minimum * 1.015 && travel >= 9) {
                    startMotion();
                }
                braking = false;
                resetGesture();
            },
            cancel: function () {
                stopMotion();
                braking = false;
                resetGesture();
            }
        });

        dispose = function () {
            stopMotion();
            if (paintFrame) {
                cancelAnimationFrame(paintFrame);
                paintFrame = 0;
            }
            stage.removeEventListener('touchstart', brake);
            stage.removeEventListener('pointerdown', brakePointer);
            releaseViewport();
        };
        window.folioFit = fit;
    }

    function resize() {
        if (layoutNow) { layoutNow(); }
    }

    window.addEventListener('resize', resize);
    var observer = new MutationObserver(attach);
    observer.observe(document.body, {childList: true, subtree: true});
    attach();
})();
"""


def main(initial_path=None, browse_home=False, owner=None, root=None):
    import html
    import json
    import queue
    import threading
    import editorkit as ek
    from editorkit.web import cards, tiles
    from objc_util import on_main_thread

    folder = os.path.dirname(os.path.abspath(__file__))
    root = os.path.abspath(root or os.path.expanduser('~/Documents'))
    renderer = runpy.run_path(os.path.join(folder, 'folio_render.py'))
    collection = runpy.run_path(os.path.join(folder, 'folio_collection.py'))
    browser_module = runpy.run_path(os.path.join(folder, 'folio_files.py'))
    source_module = runpy.run_path(os.path.join(folder, 'folio_source.py'))
    from editorkit.job import Job
    source_list = list(DOCUMENTS)
    example_count = len(source_list)
    state_folder = os.path.expanduser(STATE_FOLDER)
    os.makedirs(state_folder, exist_ok=True)
    state_path = os.path.join(state_folder, STATE_FILE)
    window_key = WINDOW_KEY if owner is None else 'anvil_folio'
    if owner is not None:
        state_path = os.path.join(state_folder, 'anvil_folio_state.json')
    css = CSS
    script = SCRIPT
    filesystem = os
    escape = html.escape

    def read_state():
        try:
            with open(state_path, encoding='utf-8') as source:
                data = json.load(source)
        except FileNotFoundError:
            data = {}
        if not isinstance(data, dict):
            raise ValueError('Invalid Folio reading state.')
        return data

    def save_state(state):
        temporary = state_path + '.tmp'
        with open(temporary, 'w', encoding='utf-8') as output:
            json.dump(state, output, indent=2)
        filesystem.replace(temporary, state_path)

    class Reader:
        def __init__(self):
            self.state = read_state()
            options = {'owner': owner} if owner is not None else {}
            self.window = ek.Window(
                'Folio', emoji='📖', key=window_key, **options)
            if hasattr(self.window, 'set_panel_look'):
                self.window.set_panel_look(
                    panel='#151f34', button='#202e49',
                    text='#eef3ff', accent='#8ab4ff',
                    dim='#a6b6d3', edge='#202e49')
            self.tile = tiles.Cards(
                self.window, on_pick=self.pick, extra_css=css,
                extra_js=script, pinch=None)
            self.tile.page_margin = 0
            self.tile.on_message('folioTurn', self.turn_message)
            self.window.add_page('Reader', self.tile)
            self.browser = browser_module['FilesBrowser'](
                self.window, root, self.open_path)
            self.browser.on_return = self.restore_source
            self.source_surface = None
            self.source_pending = None
            self.source_job = Job(
                self.window, self.read_source,
                on_done=self.source_ready,
                on_error=self.source_failed)
            self.opener = ek.Opener(self.window)
            self.window.add_button(
                '⌂', self.browser.show_home, name='files_home')
            self.window.add_button(
                '📁', self.browser.toggle, name='files')
            self.window.every(self.tick)
            self.result = queue.Queue()
            self.lock = threading.Lock()
            self.pending = None
            self.running = False
            self.serial = 0
            self.book = None
            self.image = ''
            self.error = ''
            self.document = 0
            self.mode = self.state.get('mode', 'page')
            self.cache = {}
            self.cache_keys = []

        def read_source(self, run, path):
            return path, source_module['read_source'](path)

        def open_source(self, path):
            self.source_pending = path
            self.window.set_title('Loading…')
            self.source_job.start(path)

        def source_ready(self, result):
            path, text = result
            if path != self.source_pending:
                return
            self.source_pending = None
            try:
                surface = source_module['make_surface'](
                    self.window, root, path, text,
                    self.browser.open, self.edit_source)
                self.source_surface = surface
                self.window.set_title('Folio')
                if self.window.sheet is not self.browser.tile:
                    self.window.show_sheet(surface)
            except Exception as error:
                self.source_failed(str(error))

        def source_failed(self, error):
            self.source_pending = None
            self.window.set_title('Folio')
            self.browser.open()
            self.browser.notice = str(error).strip().splitlines()[-1]
            self.browser.draw(keep=True)
            print('Folio source:', error)

        def restore_source(self):
            if self.source_surface is not None:
                self.window.show_sheet(self.source_surface)

        def edit_source(self, path):
            self.opener.go(path, 1)

        def leave_source(self):
            self.source_job.cancel()
            self.source_pending = None
            if self.source_surface is not None:
                if self.window.sheet is self.source_surface:
                    self.window.close_sheet()
                self.source_surface = None
            self.window.set_title('Folio')
        def open_path(self, path):
            path = filesystem.path.abspath(path)
            if (filesystem.path.isfile(path)
                    and filesystem.path.splitext(path)[1].lower()
                    in browser_module['SOURCE']):
                self.open_source(path)
                return
            self.leave_source()
            if not filesystem.path.exists(path):
                self.error = 'File is no longer available.'
                self.image = ''
                self.draw()
                return
            item = (filesystem.path.basename(path), path)
            if len(source_list) == example_count:
                source_list.append(item)
            else:
                source_list[example_count] = item
            self.cache.clear()
            self.cache_keys.clear()
            self.state['external_path'] = path
            self.open_document(example_count)
        def open_document(self, index):
            self.serial += 1
            self.document = index
            self.error = ''
            self.book = None
            self.image = ''
            relative = source_list[index][1]
            path = filesystem.path.join(root, relative)
            try:
                self.book = collection['open_collection'](
                    path, pdf_count=renderer['pdf_count'])
                if index < example_count:
                    self.book.restore(self.state.get(relative))
                elif filesystem.path.isdir(path) or path.lower().endswith('.pdf'):
                    self.book.restore(self.state.get(self.book.source))
                self.state['last_document'] = index
                self.request()
            except Exception as error:
                self.error = str(error)
                self.draw()

        def remember(self):
            if not self.book:
                return
            state_key = (
                source_list[self.document][1]
                if self.document < example_count else self.book.source)
            self.state[state_key] = self.book.bookmark()
            if self.document >= example_count:
                self.state['external_path'] = self.book.source
            self.state['mode'] = self.mode
            try:
                save_state(self.state)
            except Exception as error:
                self.error = 'Bookmark save failed: %s' % error
                print(self.error)

        def request(self):
            self.serial += 1
            self.error = ''
            self.remember()
            key = self.book.page()
            self.image = self.cache.get(key, '')
            self.draw()
            if self.image:
                with self.lock:
                    self.pending = None
                return
            with self.lock:
                self.pending = (self.serial, key)
                start = not self.running
                if start:
                    self.running = True
            if start:
                threading.Thread(target=self.work, daemon=True).start()

        def work(self):
            while True:
                with self.lock:
                    if self.pending is None:
                        self.running = False
                        return
                    serial, key = self.pending
                    self.pending = None
                try:
                    uri = renderer['render'](*key)
                    self.result.put((serial, key, uri, ''))
                except Exception as error:
                    self.result.put((serial, key, '', str(error)))

        def tick(self, now):
            while True:
                try:
                    serial, key, image, error = self.result.get_nowait()
                except queue.Empty:
                    return
                if serial != self.serial:
                    continue
                self.image = image
                self.error = error or self.error
                if image:
                    self.cache[key] = image
                    if key in self.cache_keys:
                        self.cache_keys.remove(key)
                    self.cache_keys.append(key)
                    while len(self.cache_keys) > 4:
                        self.cache.pop(self.cache_keys.pop(0), None)
                self.draw()

        def turn_message(self, data):
            if isinstance(data, dict):
                delta = data.get('delta')
                if delta in (-1, 1):
                    self.turn(delta)

        def turn(self, delta):
            if self.book is None:
                return
            previous = self.book.index
            self.book.step(delta)
            if self.book.index != previous:
                self.request()

        def pick(self, action):
            kind, value = action
            if kind == 'home':
                self.browser.show_home()
            elif kind == 'files':
                self.browser.open()
            elif kind == 'document':
                if value != self.document or self.book is None:
                    self.open_document(value)
            elif kind == 'turn':
                self.turn(value)
            elif kind == 'fit':
                self.mode = value
                self.remember()
                self.tile.run(
                    'window.folioFit && window.folioFit(%s);'
                    % json.dumps(value))

        def button(self, page, label, action, style=''):
            return (
                '<div class="btn %s"%s>%s</div>'
                % (style, page.go(action), escape(label)))

        def draw(self):
            page = cards.Page()
            parts = [
                '<div class="fr">',
                '<div class="overlay top-controls"><div class="bar">',
            ]
            parts.append(self.button(
                page, '⌂ Home', ('home', None), 'grow'))
            parts.append(self.button(
                page, '📁 Files', ('files', None), 'grow'))
            parts.append('</div>')

            title = filesystem.path.basename(source_list[self.document][1])
            if self.book and self.book.kind == 'folder':
                title = filesystem.path.basename(self.book.page()[0])
            parts.append(
                '<div class="bar"><div class="caption grow">%s</div>'
                '<span class="scale" id="folio-scale">—</span></div></div>'
                % escape(title))
            parts.append(
                '<div class="stage" id="folio-stage" data-mode="%s">'
                % escape(self.mode, quote=True))
            if self.image:
                parts.append('<img draggable="false" src="%s">' % self.image)
            elif self.error:
                parts.append(
                    '<div class="placeholder error">%s</div>' % escape(self.error))
            else:
                parts.append('<div class="placeholder">Drawing page…</div>')
            parts.append('</div>')

            label = self.book.label() if self.book else '—'
            if self.image:
                parts.append(
                    '<div class="page-flash">%s</div>' % escape(label))
            parts.append(
                '<div class="overlay bottom-controls"><div class="bar bottom">')
            parts.append(self.button(page, '‹', ('turn', -1), 'arrow'))
            parts.append('<div class="counter">%s</div>' % escape(label))
            parts.append(self.button(page, 'Fit', ('fit', 'page')))
            parts.append(self.button(page, 'Width', ('fit', 'width')))
            parts.append(self.button(page, '›', ('turn', 1), 'arrow'))
            parts.append('</div>')
            if self.book:
                percent = 100 * (self.book.index + 1) / self.book.count
                parts.append(
                    '<div class="rail"><div style="width:%.2f%%"></div></div>'
                    % percent)
            parts.append('</div></div>')
            page.parts.append(''.join(parts))
            self.tile.show(page, keep_scroll=False)

        def show_target(self, path=None, home=False):
            if self.window.sheet is self.browser.tile:
                self.window.close_sheet()
            if home:
                self.browser.show_home()
            elif path:
                self.open_path(path)
            else:
                self.browser.open()

        def show(self):
            self.window.show()
            if initial_path or browse_home:
                self.show_target(initial_path, browse_home)
                return
            index = self.state.get('last_document', 0)
            external = self.state.get('external_path')
            if (index == example_count and isinstance(external, str)
                    and filesystem.path.exists(external)):
                self.open_path(external)
                return
            if not example_count:
                self.browser.show_home()
                return
            if not isinstance(index, int) or not 0 <= index < example_count:
                index = 0
            self.open_document(index)

    @on_main_thread
    def present():
        reader = Reader()
        reader.show()
        return reader

    return present()


if __name__ == '__main__':
    main()

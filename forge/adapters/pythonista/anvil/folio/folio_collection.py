"""Ordered document and image collections for the Folio viewer lab.

Role: clean, gather · Part of: anvil/folio

A collection describes its available pages without loading their pixels.
PDF page counts come from the rendering adapter. Image collections use
natural filename order and include neighbours of a selected image.
"""

import os
import re


# ---- Settings (editable) ---------------------------------------------

IMAGE_EXTENSIONS = (
    '.png', '.jpg', '.jpeg', '.webp', '.gif', '.bmp',
    '.tif', '.tiff', '.heic', '.heif', '.avif',
)
VECTOR_EXTENSIONS = ('.svg',)
WEB_EXTENSIONS = ('.html', '.htm')


# ---- File classification --------------------------------------------

def file_kind(path):
    extension = os.path.splitext(path)[1].lower()
    if extension == '.pdf':
        return 'pdf'
    if extension in IMAGE_EXTENSIONS:
        return 'image'
    if extension in VECTOR_EXTENSIONS:
        return 'svg'
    if extension in WEB_EXTENSIONS:
        return 'html'
    return None


def natural_key(path):
    """Page 2 precedes Page 10. Equal numeric names sort predictably."""
    name = os.path.basename(path)
    parts = re.split(r'([0-9]+)', name.casefold())
    tokens = tuple(
        (1, int(part)) if part.isascii() and part.isdigit()
        else (0, part)
        for part in parts
    )
    return tokens, name.casefold(), name


def image_paths(folder):
    """Direct image neighbours only. Leave hidden and nested files alone."""
    found = []
    with os.scandir(folder) as entries:
        for entry in entries:
            if entry.name.startswith('.'):
                continue
            if file_kind(entry.name) not in ('image', 'svg'):
                continue
            if entry.is_file(follow_symlinks=False):
                found.append(entry.path)
    return tuple(sorted(found, key=natural_key))


# ---- Page collection -------------------------------------------------

class Collection:
    """A PDF, image folder or individual webpage, indexed from zero."""

    def __init__(self, kind, source, paths, count, start=0):
        if count < 1:
            raise ValueError('The collection contains no readable pages.')
        self.kind = kind
        self.source = source
        self.paths = tuple(paths)
        self.count = count
        self.index = self.clamp(start)

    def clamp(self, index):
        return max(0, min(int(index), self.count - 1))

    def go(self, index):
        self.index = self.clamp(index)
        return self.index

    def step(self, delta):
        return self.go(self.index + delta)

    def page(self, index=None):
        """Return the file path and zero-based page within that file."""
        number = self.index if index is None else self.clamp(index)
        if self.kind == 'pdf':
            return self.source, number
        return self.paths[number], 0

    def label(self):
        return '%d / %d' % (self.index + 1, self.count)

    def bookmark(self):
        """Include the filename so adding earlier images keeps our place."""
        path, page = self.page()
        return {
            'source': self.source,
            'kind': self.kind,
            'index': self.index,
            'path': path,
            'page': page,
        }

    def restore(self, bookmark):
        if not isinstance(bookmark, dict):
            return False
        if bookmark.get('source') != self.source:
            return False
        if bookmark.get('kind') != self.kind:
            return False
        if self.kind == 'folder':
            path = bookmark.get('path')
            if path in self.paths:
                self.go(self.paths.index(path))
                return True
        index = bookmark.get('index')
        if isinstance(index, int) and not isinstance(index, bool):
            self.go(index)
            return True
        return False


def open_collection(path, pdf_count=None):
    """Open a folder or file. PDF callers supply a page-count function."""
    path = os.path.abspath(os.path.expanduser(path))
    if os.path.isdir(path):
        paths = image_paths(path)
        return Collection('folder', path, paths, len(paths))

    if not os.path.isfile(path):
        raise FileNotFoundError(path)

    kind = file_kind(path)
    if kind == 'pdf':
        if pdf_count is None:
            raise ValueError('A PDF page-count function is required.')
        return Collection('pdf', path, (path,), int(pdf_count(path)))

    if kind in ('image', 'svg'):
        folder = os.path.dirname(path)
        paths = image_paths(folder)
        if path not in paths:
            return Collection('image', path, (path,), 1)
        return Collection('folder', folder, paths, len(paths), paths.index(path))

    if kind == 'html':
        return Collection('html', path, (path,), 1)

    raise ValueError('Unsupported viewer file: %s' % path)
"""Render one page of a document or picture for Folio.

Role: gather, present · Part of: anvil/folio

No UI calls. The reader requests one page at a time on a worker.
Returns an image data URI suitable for a web viewing surface.
"""

import base64
import ctypes
import io
import os


# ---- Settings (editable) ---------------------------------------------

PDF_EDGE = 1900
IMAGE_EDGE = 2600
JPEG_QUALITY = 0.91
PDF_CROP_BOX = 1


# ---- PDFKit ----------------------------------------------------------

_kit = {}


def pdfkit():
    if not _kit:
        from objc_util import ObjCClass, c
        ObjCClass('NSBundle').bundleWithPath_(
            '/System/Library/Frameworks/PDFKit.framework').load()
        jpeg = c.UIImageJPEGRepresentation
        jpeg.argtypes = [ctypes.c_void_p, ctypes.c_double]
        jpeg.restype = ctypes.c_void_p
        _kit.update(
            document=ObjCClass('PDFDocument'),
            url=ObjCClass('NSURL'),
            jpeg=jpeg,
        )
    return _kit


def open_pdf(path):
    kit = pdfkit()
    url = kit['url'].fileURLWithPath_(path)
    document = kit['document'].alloc().initWithURL_(url)
    if document is None:
        raise ValueError('PDFKit could not open ' + os.path.basename(path))
    if document.isLocked():
        document.unlockWithPassword_('')
    if document.isLocked():
        raise ValueError('This PDF requires a password.')
    if int(document.pageCount()) < 1:
        raise ValueError('The PDF contains no pages.')
    return document


def pdf_count(path):
    return int(open_pdf(path).pageCount())


def pdf_page(path, index, edge=PDF_EDGE):
    from objc_util import ObjCInstance, CGSize

    document = open_pdf(path)
    count = int(document.pageCount())
    if not 0 <= index < count:
        raise IndexError('Page %d outside 1–%d' % (index + 1, count))

    page = document.pageAtIndex_(index)
    image = page.thumbnailOfSize_forBox_(
        CGSize(edge, edge), PDF_CROP_BOX,
        argtypes=[CGSize, ctypes.c_long],
        restype=ctypes.c_void_p)
    if not image:
        raise ValueError('PDFKit could not draw page %d.' % (index + 1))

    pointer = pdfkit()['jpeg'](image, JPEG_QUALITY)
    if not pointer:
        raise ValueError('Page JPEG encoding failed.')

    data = ObjCInstance(pointer)
    encoded = str(data.base64EncodedStringWithOptions_(0))
    return 'data:image/jpeg;base64,' + encoded


# ---- Images ----------------------------------------------------------

def image_page(path):
    from PIL import Image, ImageOps

    with Image.open(path) as source:
        source.seek(0)
        source.thumbnail((IMAGE_EDGE, IMAGE_EDGE))
        image = ImageOps.exif_transpose(source)
        if image.mode in ('RGBA', 'LA') or 'transparency' in image.info:
            image = image.convert('RGBA')
            background = Image.new('RGB', image.size, 'white')
            background.paste(image, mask=image.getchannel('A'))
            image = background
        else:
            image = image.convert('RGB')
        stream = io.BytesIO()
        image.save(stream, 'JPEG', quality=92)
    return 'data:image/jpeg;base64,' + base64.b64encode(
        stream.getvalue()).decode('ascii')


def render(path, index=0):
    extension = os.path.splitext(path)[1].lower()
    if extension == '.pdf':
        return pdf_page(path, index)
    if extension in ('.html', '.htm', '.svg'):
        raise ValueError('Web and vector rendering are awaiting their own adapter.')
    return image_page(path)
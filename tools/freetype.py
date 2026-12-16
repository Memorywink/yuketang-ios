"""Pure-Python + Pillow implementation of the small freetype-py subset used by util.py.

The original Android build used the freetype-py wheel. iOS has no freetype-py
wheel, so util.draw_cn_text_no_pillow() gets this compatible shim instead.
Only the API surface that util.py touches is implemented.
"""

import os

from PIL import Image, ImageDraw, ImageFont

FT_LOAD_DEFAULT = 0
FT_LOAD_RENDER = 1 << 2
FT_LOAD_TARGET_NORMAL = 0
FT_LOAD_TARGET_LIGHT = 1 << 16
FT_LOAD_TARGET_MONO = 2 << 16
FT_LOAD_TARGET_LCD = 3 << 16


class _Vec(object):
    __slots__ = ("x", "y")

    def __init__(self, x=0, y=0):
        self.x = x
        self.y = y


class _Size(object):
    __slots__ = ("ascender", "descender", "height", "width")

    def __init__(self, ascender=0, descender=0):
        self.ascender = ascender
        self.descender = descender
        self.height = ascender - descender
        self.width = 0


class _Bitmap(object):
    __slots__ = ("width", "rows", "buffer", "pitch", "num_grays", "pixel_mode")

    def __init__(self, width=0, rows=0, buffer=b""):
        self.width = width
        self.rows = rows
        self.buffer = buffer
        self.pitch = width
        self.num_grays = 256
        self.pixel_mode = 2  # FT_PIXEL_MODE_GRAY


class _Glyph(object):
    __slots__ = ("bitmap", "bitmap_top", "bitmap_left", "advance")

    def __init__(self):
        self.bitmap = _Bitmap()
        self.bitmap_top = 0
        self.bitmap_left = 0
        self.advance = _Vec()


class Face(object):
    """Drop-in replacement for freetype.Face backed by Pillow's FreeType."""

    def __init__(self, file):
        self.path = os.fspath(file) if hasattr(file, "__fspath__") else str(file)
        self._px = 16
        self._fonts = {}
        self.glyph = _Glyph()
        self.size = _Size(12 << 6, -(3 << 6))
        self._apply_size()

    def _font(self, px):
        font = self._fonts.get(px)
        if font is None:
            font = ImageFont.truetype(self.path, px)
            self._fonts[px] = font
        return font

    def _apply_size(self):
        try:
            asc, desc = self._font(self._px).getmetrics()
        except Exception:
            asc, desc = self._px, max(1, self._px // 4)
        self.size = _Size(asc << 6, -(desc << 6))

    def set_pixel_sizes(self, width, height):
        self._px = max(1, int(height))
        self._apply_size()
        return 0

    def set_char_size(self, width, height, hres=72, vres=72):
        px = int(round(height / 64.0))
        if px > 0:
            self._px = px
        self._apply_size()
        return 0

    def load_char(self, char, flags=0):
        glyph = _Glyph()
        font = self._font(self._px)
        text = char if isinstance(char, str) else chr(char)
        if not text or text.isspace():
            try:
                adv = font.getlength(text or " ")
            except Exception:
                adv = 0
            glyph.advance = _Vec(int(round(adv * 64)), 0)
            self.glyph = glyph
            return 0
        try:
            bbox = font.getbbox(text)
            adv = font.getlength(text)
        except Exception:
            bbox = (0, 0, 0, 0)
            adv = 0
        left, top, right, bottom = [int(v) for v in bbox]
        w = max(0, right - left)
        h = max(0, bottom - top)
        data = b""
        if w and h:
            try:
                img = Image.new("L", (w, h), 0)
                ImageDraw.Draw(img).text((-left, -top), text, font=font, fill=255)
                data = img.tobytes()
            except Exception:
                w = h = 0
                data = b""
        asc = self.size.ascender >> 6
        glyph.bitmap = _Bitmap(w, h, data)
        glyph.bitmap_top = asc - top
        glyph.bitmap_left = left
        glyph.advance = _Vec(int(round(adv * 64)), 0)
        self.glyph = glyph
        return 0

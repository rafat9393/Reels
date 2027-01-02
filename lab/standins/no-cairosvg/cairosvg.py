"""cairosvg's one call that the tools use, by the system's librsvg, for a machine that has not the package itself."""
from __future__ import annotations

import ctypes
import io
import re

import numpy as np
from PIL import Image

__version__ = "librsvg"
RSVG, CAIRO, GOBJECT = (ctypes.CDLL(name) for name in ("librsvg-2.so.2", "libcairo.so.2", "libgobject-2.0.so.0"))
P, D, I = ctypes.c_void_p, ctypes.c_double, ctypes.c_int


class Rect(ctypes.Structure):
    _fields_ = [(k, D) for k in ("x", "y", "width", "height")]


for lib, name, out, *takes in ((RSVG, "rsvg_handle_new_from_data", P, ctypes.c_char_p, ctypes.c_size_t, P), (RSVG, "rsvg_handle_render_document", I, P, P, ctypes.POINTER(Rect), P),
                               (RSVG, "rsvg_handle_get_intrinsic_dimensions", None, P, *[P] * 6), (CAIRO, "cairo_image_surface_create_for_data", P, P, I, I, I, I),
                               (CAIRO, "cairo_create", P, P), (CAIRO, "cairo_destroy", None, P), (CAIRO, "cairo_surface_flush", None, P), (CAIRO, "cairo_surface_destroy", None, P), (GOBJECT, "g_object_unref", None, P)):
    made = getattr(lib, name)
    made.restype, made.argtypes = out, takes


def svg2png(bytestring: bytes, output_width: int, **_) -> bytes:
    handle = RSVG.rsvg_handle_new_from_data(bytestring, len(bytestring), None)
    if not handle:
        raise ValueError("librsvg does not read this SVG")
    has, view = I(), Rect()
    RSVG.rsvg_handle_get_intrinsic_dimensions(handle, None, None, None, None, ctypes.byref(has), ctypes.byref(view))
    top = re.search(rb"<(?:\w+:)?svg\b[^>]*>", bytestring).group(0)
    size = [float(m.group(1)) if (m := re.search(rb'\b%s="([\d.]+)' % k, top)) else None for k in (b"width", b"height")]
    wide, high = (s or v for s, v in zip(size, (view.width, view.height)))
    w, h = output_width, max(int(round(high * output_width / wide)), 1)
    px = np.zeros((h, w, 4), np.uint8)
    surface = CAIRO.cairo_image_surface_create_for_data(px.ctypes.data, 0, w, h, 4 * w)
    context = CAIRO.cairo_create(surface)
    passed = RSVG.rsvg_handle_render_document(handle, context, ctypes.byref(Rect(0, 0, w, h)), None)
    CAIRO.cairo_surface_flush(surface)
    CAIRO.cairo_destroy(context)
    CAIRO.cairo_surface_destroy(surface)
    GOBJECT.g_object_unref(handle)
    if not passed:
        raise ValueError("librsvg does not draw this SVG")
    alpha = px[..., 3:].astype(np.uint16)
    colour = np.where(alpha, np.minimum((px[..., 2::-1].astype(np.uint16) * 255 + alpha // 2) // np.maximum(alpha, 1), 255), 0)
    out = io.BytesIO()
    Image.fromarray(np.dstack([colour, alpha]).astype(np.uint8), "RGBA").save(out, "PNG", compress_level=1)
    return out.getvalue()

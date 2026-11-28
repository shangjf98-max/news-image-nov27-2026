#!/usr/bin/env python3
"""Friday 27 November 2026 in one picture.

A one-day world-news broadsheet drawn from scratch with the Python
standard library only: a bytearray RGB canvas, hand-built vector
serif/sans glyphs, flat multi-element scene illustrations, a dotted
world map, and a hand-rolled PNG writer. Rendered at 2x and
box-filtered down to 1024x1024 for anti-aliased edges.

Writes $MAKEFUN_OUTPUT_DIR/entry.png (default ./out).
Deterministic: same bytes on every run.
"""

import hashlib
import os
import struct
import sys
import zlib

SS = 2                    # supersampling factor
PAGE = 1024               # final page size in px
W = PAGE * SS             # working canvas width
H = PAGE * SS
OUT = os.environ.get("MAKEFUN_OUTPUT_DIR", "out")

# ---------------------------------------------------------------- palette
PAPER = (251, 248, 241)   # warm white
INK = (24, 24, 22)        # near-black
NAVY = (20, 38, 78)       # dark blue panels
NAVY2 = (28, 52, 102)
RED = (178, 39, 30)       # rules, stamps, emphasis
GOLD = (196, 154, 60)
GREY = (110, 108, 100)
LGREY = (210, 205, 190)
CREAM = (244, 238, 224)
SKY = (158, 196, 222)
SKY2 = (120, 165, 205)
SEA = (46, 92, 140)
GREEN = (62, 125, 50)
BROWN = (146, 96, 58)
ORANGE = (208, 122, 31)
TEAL = (31, 122, 109)
PURPLE = (107, 79, 161)
WHITE = (255, 255, 255)

REGION_COLORS = {
    "Europe": (46, 95, 163),
    "North America": (31, 122, 109),
    "Asia": (107, 79, 161),
    "Africa": (62, 125, 50),
    "Middle East": (166, 58, 46),
    "Latin America": (208, 122, 31),
    "Oceania": (46, 139, 154),
    "Global": (110, 108, 100),
}


# ---------------------------------------------------------------- canvas
class Canvas:
    """RGB bytearray canvas, origin top-left, y down."""

    def __init__(self, w, h, bg):
        self.w = w
        self.h = h
        self.px = bytearray(bytes(bg) * (w * h))

    def rect(self, x, y, w, h, color):
        x = int(round(x))
        y = int(round(y))
        w = int(round(w))
        h = int(round(h))
        if w <= 0 or h <= 0:
            return
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self.w, x + w)
        y1 = min(self.h, y + h)
        if x1 <= x0 or y1 <= y0:
            return
        row = bytes(color) * (x1 - x0)
        stride = self.w * 3
        for yy in range(y0, y1):
            base = yy * stride + x0 * 3
            self.px[base:base + len(row)] = row

    def hline(self, x, y, w, color, thick=1):
        self.rect(x, y, w, thick, color)

    def vline(self, x, y, h, color, thick=1):
        self.rect(x, y, thick, h, color)

    def poly(self, pts, color):
        """Even-odd scanline fill of a polygon [(x, y), ...]."""
        if len(pts) < 3:
            return
        ys = [p[1] for p in pts]
        y0 = max(0, int(min(ys)))
        y1 = min(self.h - 1, int(max(ys)) + 1)
        n = len(pts)
        edges = []
        for i in range(n):
            ax, ay = pts[i]
            bx, by = pts[(i + 1) % n]
            if ay == by:
                continue
            edges.append((ax, ay, bx, by))
        row = bytes(color)
        stride = self.w * 3
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            xs = []
            for ax, ay, bx, by in edges:
                if (ay <= yc < by) or (by <= yc < ay):
                    t = (yc - ay) / (by - ay)
                    xs.append(ax + t * (bx - ax))
            if len(xs) < 2:
                continue
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                xa = max(0, int(xs[k]))
                xb = min(self.w, int(xs[k + 1]) + 1)
                if xb <= xa:
                    continue
                base = y * stride + xa * 3
                self.px[base:base + (xb - xa) * 3] = row * (xb - xa)

    def disc(self, cx, cy, r, color, sides=14):
        import math
        pts = []
        for i in range(sides):
            a = 2.0 * math.pi * i / sides
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        self.poly(pts, color)

    def ellipse(self, cx, cy, rx, ry, color, sides=18):
        import math
        pts = []
        for i in range(sides):
            a = 2.0 * math.pi * i / sides
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.poly(pts, color)


def lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def shade(color, f):
    """Multiply colour by f (0..1) toward black, or toward white if f > 1."""
    if f <= 1.0:
        return tuple(max(0, min(255, int(round(c * f)))) for c in color)
    return tuple(max(0, min(255, int(round(c + (255 - c) * (f - 1.0)))))
            for c in color)


# ---------------------------------------------------------------- png out
def write_png(path, w, h, rgb):
    def chunk(kind, data):
        c = struct.pack(">I", len(data)) + kind + data
        return c + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    idat = zlib.compress(bytes(raw), 9)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
           + chunk(b"IDAT", idat) + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def downscale2(src, w, h):
    """Box-filter 2x downscale of an RGB bytearray (w,h even).

    A 2x2 block that is not perfectly flat gets a tiny deterministic nudge
    (-2..+2 per channel, from a hash of the output pixel position), so
    anti-aliased edges and gradients carry many distinct tones instead of
    a handful of flat blends. Flat blocks stay exactly flat, so paper and
    solid panels stay clean. The nudge is a pure function of (ox, oy), so
    the output is byte-identical on every run.
    """
    ow, oh = w // 2, h // 2
    out = bytearray(ow * oh * 3)
    sw = w * 3
    for oy in range(oh):
        r0 = (oy * 2) * sw
        r1 = r0 + sw
        for ox in range(ow):
            i0 = r0 + ox * 6
            i1 = r1 + ox * 6
            o = (oy * ow + ox) * 3
            a0, a1, a2, a3 = src[i0], src[i0 + 3], src[i1], src[i1 + 3]
            b0, b1, b2, b3 = (src[i0 + 1], src[i0 + 4], src[i1 + 1],
                             src[i1 + 4])
            c0, c1, c2, c3 = (src[i0 + 2], src[i0 + 5], src[i1 + 2],
                             src[i1 + 5])
            if a0 == a1 == a2 == a3 and b0 == b1 == b2 == b3 and \
                    c0 == c1 == c2 == c3:
                out[o] = a0
                out[o + 1] = b0
                out[o + 2] = c0
                continue
            mix = (ox * 374761393 + oy * 668265263) & 0xFFFFFFFF
            mix ^= mix >> 13
            mix = (mix * 1274126177) & 0xFFFFFFFF
            n0 = (mix % 5) - 2
            n1 = ((mix >> 5) % 5) - 2
            n2 = ((mix >> 10) % 5) - 2
            out[o] = min(255, max(0, (a0 + a1 + a2 + a3 + 2) // 4 + n0))
            out[o + 1] = min(255, max(0, (b0 + b1 + b2 + b3 + 2) // 4 + n1))
            out[o + 2] = min(255, max(0, (c0 + c1 + c2 + c3 + 2) // 4 + n2))
    return out

# ---------------------------------------------------------------- glyphs
# Hand-built vector letterforms on a 16 (wide) x 20 (tall) unit grid.
# Cap height y 0..16, baseline y 16, x-height top y 5, descender y 20.
# Each glyph: (advance_units, [strokes]); stroke = (width_class, points).
# Width classes: T thick stem, t thin stroke, M medium, D dot (octagon).
# In serif mode T strokes get serif bars at vertical ends on y in
# {0, 5, 16, 20}; in sans mode every stroke is uniform and serifless.
SERIF_W = {"T": 2.7, "t": 1.35, "M": 2.0, "D": 3.2}
SANS_W = {"T": 2.0, "t": 2.0, "M": 2.0, "D": 2.8}
SERIF_YS = (0, 5, 16, 20)

GLYPH = {
    "A": (15, [("T", [(1, 16), (7.5, 0), (14, 16)]), ("t", [(5.3, 10.5), (9.7, 10.5)])]),
    "B": (13, [("T", [(2, 0), (2, 16)]), ("T", [(2, 1), (9, 1), (11, 3), (11, 6), (9, 8), (2, 8)]), ("T", [(2, 8), (10, 8), (12, 10), (12, 14), (10, 16), (2, 16)])]),
    "C": (13, [("T", [(11, 1), (5, 1), (2, 4), (2, 12), (5, 15), (11, 15)])]),
    "D": (14, [("T", [(2, 0), (2, 16)]), ("T", [(2, 0), (9, 0), (12, 3), (12, 13), (9, 16), (2, 16)])]),
    "E": (12, [("T", [(2, 0), (2, 16)]), ("t", [(2, 1), (11, 1)]), ("t", [(2, 8), (10, 8)]), ("t", [(2, 15), (11, 15)])]),
    "F": (11, [("T", [(2, 0), (2, 16)]), ("t", [(2, 1), (11, 1)]), ("t", [(2, 8), (9, 8)])]),
    "G": (14, [("T", [(11, 1), (5, 1), (2, 4), (2, 12), (5, 15), (11, 15)]), ("T", [(11, 15), (11, 9)]), ("t", [(7, 9), (11, 9)])]),
    "H": (14, [("T", [(2, 0), (2, 16)]), ("T", [(12, 0), (12, 16)]), ("t", [(2, 8), (12, 8)])]),
    "I": (7, [("T", [(3.5, 0), (3.5, 16)])]),
    "J": (11, [("T", [(8, 0), (8, 13), (6, 15), (3, 15), (2, 13)]), ("t", [(3, 1), (11, 1)])]),
    "K": (13, [("T", [(2, 0), (2, 16)]), ("T", [(11, 1), (3, 9)]), ("T", [(4, 8), (11, 15)])]),
    "L": (12, [("T", [(2, 0), (2, 16)]), ("t", [(2, 15), (11, 15)])]),
    "M": (16, [("T", [(1, 16), (1, 0), (8, 10), (15, 0), (15, 16)])]),
    "N": (14, [("T", [(2, 16), (2, 0), (12, 16), (12, 0)])]),
    "O": (14, [("T", [(4, 1), (10, 1), (13, 4), (13, 12), (10, 15), (4, 15), (1, 12), (1, 4), (4, 1)])]),
    "P": (13, [("T", [(2, 0), (2, 16)]), ("T", [(2, 1), (9, 1), (11, 3), (11, 6), (9, 8), (2, 8)])]),
    "Q": (14, [("T", [(4, 1), (10, 1), (13, 4), (13, 12), (10, 15), (4, 15), (1, 12), (1, 4), (4, 1)]), ("t", [(9, 11), (13, 16)])]),
    "R": (13, [("T", [(2, 0), (2, 16)]), ("T", [(2, 1), (9, 1), (11, 3), (11, 6), (9, 8), (2, 8)]), ("T", [(7, 8), (12, 16)])]),
    "S": (13, [("T", [(11, 2), (8, 0), (4, 0), (2, 2), (2, 5), (4, 7), (10, 9), (12, 11), (12, 14), (10, 16), (6, 16), (3, 14)])]),
    "T": (13, [("t", [(1, 1), (12, 1)]), ("T", [(6.5, 1), (6.5, 16)])]),
    "U": (14, [("T", [(2, 0), (2, 12), (4, 15), (10, 15), (12, 12), (12, 0)])]),
    "V": (14, [("T", [(1, 0), (7, 16), (13, 0)])]),
    "W": (16, [("T", [(1, 0), (4, 16), (8, 7), (12, 16), (15, 0)])]),
    "X": (14, [("T", [(2, 0), (12, 16)]), ("T", [(12, 0), (2, 16)])]),
    "Y": (13, [("T", [(1, 0), (6.5, 8), (12, 0)]), ("T", [(6.5, 8), (6.5, 16)])]),
    "Z": (13, [("t", [(1, 1), (12, 1)]), ("T", [(12, 1), (1, 15)]), ("t", [(1, 15), (12, 15)])]),
    "0": (13, [("T", [(4, 1), (9, 1), (12, 4), (12, 12), (9, 15), (4, 15), (1, 12), (1, 4), (4, 1)])]),
    "1": (11, [("t", [(4, 4), (8, 1)]), ("T", [(8, 0), (8, 16)]), ("t", [(4, 15), (12, 15)])]),
    "2": (13, [("T", [(3, 2), (6, 0), (10, 0), (12, 2), (12, 6), (2, 15)]), ("t", [(2, 15), (12, 15)])]),
    "3": (13, [("T", [(3, 1), (9, 1), (11, 3), (11, 6), (8, 8)]), ("T", [(8, 8), (11, 10), (11, 13), (9, 15), (3, 15)])]),
    "4": (13, [("T", [(10, 0), (2, 11)]), ("t", [(1, 11), (11, 11)]), ("T", [(8, 0), (8, 16)])]),
    "5": (13, [("t", [(2, 1), (10, 1)]), ("T", [(2, 1), (2, 8), (9, 8), (11, 10), (11, 13), (9, 15), (3, 15)])]),
    "6": (13, [("T", [(11, 1), (6, 1), (2, 5), (2, 12), (5, 15), (10, 15), (12, 13), (12, 9), (10, 7), (5, 7)])]),
    "7": (13, [("t", [(2, 1), (12, 1)]), ("T", [(12, 1), (4, 16)])]),
    "8": (13, [("T", [(5, 1), (9, 1), (11, 3), (11, 6), (9, 8), (5, 8), (3, 6), (3, 3), (5, 1)]), ("T", [(5, 8), (9, 8), (11, 10), (11, 13), (9, 15), (5, 15), (3, 13), (3, 10), (5, 8)])]),
    "9": (13, [("T", [(3, 15), (8, 15), (12, 11), (12, 4), (9, 1), (4, 1), (2, 3), (2, 7), (4, 9), (9, 9)])]),
    "a": (12, [("T", [(11, 5), (11, 16)]), ("T", [(3, 7), (5, 5), (9, 5), (11, 7), (11, 13), (9, 15), (5, 15), (3, 13), (3, 7)])]),
    "b": (11, [("T", [(2, 0), (2, 16)]), ("T", [(2, 10), (5, 6), (9, 5), (11, 7), (11, 12), (9, 15), (5, 15), (2, 14)])]),
    "c": (11, [("T", [(10, 6), (5, 5), (2, 8), (2, 13), (5, 15), (10, 15)])]),
    "d": (11, [("T", [(9, 0), (9, 16)]), ("T", [(9, 10), (6, 5), (3, 5), (1, 7), (1, 13), (3, 15), (6, 15), (9, 14)])]),
    "e": (11, [("T", [(3, 9), (3, 6), (6, 4), (9, 5), (10, 7), (10, 9)]), ("T", [(10, 9), (3, 9), (2, 11), (3, 14), (6, 15), (9, 15), (10, 14)])]),
    "f": (9, [("T", [(5, 1), (5, 16)]), ("T", [(8, 2), (6, 0), (4, 1)]), ("t", [(2, 7), (8, 7)])]),
    "g": (11, [("T", [(3, 7), (5, 5), (9, 5), (11, 7), (11, 13), (9, 15), (5, 15), (3, 13), (3, 7)]), ("T", [(11, 5), (11, 16), (10, 19), (6, 20), (3, 19)])]),
    "h": (11, [("T", [(2, 0), (2, 16)]), ("T", [(2, 9), (5, 5), (8, 5), (10, 8), (10, 16)])]),
    "i": (5, [("T", [(2, 5), (2, 16)]), ("D", [(2, 1.5)])]),
    "j": (6, [("T", [(4, 5), (4, 16), (3, 19), (1, 19)]), ("D", [(4, 1.5)])]),
    "k": (11, [("T", [(2, 0), (2, 16)]), ("T", [(10, 5), (3, 11)]), ("T", [(4, 10), (10, 16)])]),
    "l": (5, [("T", [(2, 0), (2, 16)])]),
    "m": (15, [("T", [(2, 5), (2, 16)]), ("T", [(2, 9), (5, 5), (7, 5), (9, 8), (9, 16)]), ("T", [(9, 9), (11, 5), (13, 5), (14, 8), (14, 16)])]),
    "n": (11, [("T", [(2, 5), (2, 16)]), ("T", [(2, 9), (5, 5), (8, 5), (10, 8), (10, 16)])]),
    "o": (11, [("T", [(3, 7), (5, 5), (8, 5), (10, 7), (10, 13), (8, 15), (5, 15), (3, 13), (3, 7)])]),
    "p": (11, [("T", [(2, 5), (2, 20)]), ("T", [(2, 10), (5, 5), (8, 5), (10, 7), (10, 13), (8, 15), (5, 15), (2, 14)])]),
    "q": (11, [("T", [(9, 5), (9, 20)]), ("T", [(9, 10), (6, 5), (3, 5), (1, 7), (1, 13), (3, 15), (6, 15), (9, 14)])]),
    "r": (8, [("T", [(2, 5), (2, 16)]), ("T", [(2, 9), (4, 5), (7, 5), (8, 7)])]),
    "s": (10, [("T", [(8, 6), (6, 5), (4, 5), (2, 7), (2, 9), (4, 10), (7, 10), (9, 12), (9, 14), (7, 15), (4, 15), (3, 14)])]),
    "t": (8, [("T", [(4, 1), (4, 15), (6, 15)]), ("t", [(2, 7), (7, 7)])]),
    "u": (11, [("T", [(2, 5), (2, 12), (4, 15), (6, 15), (8, 13)]), ("T", [(8, 5), (8, 16)])]),
    "v": (11, [("T", [(1, 5), (5.5, 16), (10, 5)])]),
    "w": (15, [("T", [(1, 5), (3.5, 16), (7, 8), (10.5, 16), (14, 5)])]),
    "x": (11, [("T", [(2, 5), (9, 15)]), ("T", [(9, 5), (2, 15)])]),
    "y": (11, [("T", [(1, 5), (5, 16), (10, 5)]), ("T", [(5, 16), (5, 19), (3, 20)])]),
    "z": (10, [("t", [(2, 5), (9, 5)]), ("T", [(9, 5), (2, 15)]), ("t", [(2, 15), (9, 15)])]),
    ".": (5, [("D", [(2.5, 15)])]),
    ",": (5, [("D", [(2.5, 15)]), ("t", [(2.5, 16), (1, 19.5)])]),
    ":": (5, [("D", [(2.5, 7)]), ("D", [(2.5, 14.5)])]),
    ";": (5, [("D", [(2.5, 7)]), ("D", [(2.5, 14.5)]), ("t", [(2.5, 16), (1, 19.5)])]),
    "'": (5, [("M", [(3.5, 0), (2, 4.5)])]),
    "\u2019": (5, [("M", [(3.5, 0), (2, 4.5)])]),
    '"': (8, [("M", [(3, 0), (1.5, 4.5)]), ("M", [(7, 0), (5.5, 4.5)])]),
    "\u201c": (8, [("M", [(3, 0), (1.5, 4.5)]), ("M", [(7, 0), (5.5, 4.5)])]),
    "\u201d": (8, [("M", [(3, 0), (1.5, 4.5)]), ("M", [(7, 0), (5.5, 4.5)])]),
    "-": (9, [("t", [(1, 9.5), (8, 9.5)])]),
    "\u2013": (12, [("t", [(1, 9.5), (11, 9.5)])]),
    "\u2014": (15, [("t", [(0.5, 9.5), (14.5, 9.5)])]),
    "(": (7, [("T", [(5.5, 0), (2, 4), (2, 12), (5.5, 16)])]),
    ")": (7, [("T", [(1.5, 0), (5, 4), (5, 12), (1.5, 16)])]),
    "/": (10, [("T", [(2.5, 16), (9.5, 0)])]),
    "%": (15, [("D", [(3.5, 3.5)]), ("D", [(11.5, 12.5)]), ("T", [(2, 15), (13, 1)])]),
    "\u20ac": (13, [("T", [(11, 2), (5, 1), (2, 4), (2, 12), (5, 15), (11, 15)]), ("t", [(1, 6), (11, 6)]), ("t", [(1, 10), (11, 10)])]),
    "$": (12, [("T", [(10, 2.5), (7, 0.5), (4, 0.5), (2, 2.5), (2, 5), (4, 7), (9, 8.5), (11, 10.5), (11, 13.5), (9, 15.5), (5, 15.5), (3, 14)]), ("M", [(6.5, -1), (6.5, 17)])]),
    "&": (13, [("T", [(8, 1), (4, 1), (1.5, 3.5), (1.5, 6.5), (4, 9), (9, 9)]), ("T", [(9, 9), (2, 15.5)]), ("T", [(4, 9), (8, 13)])]),
    "!": (5, [("T", [(2.5, 0), (2.5, 11)]), ("D", [(2.5, 15)])]),
    "?": (11, [("T", [(3, 3.5), (5, 1), (8, 1), (10, 3), (10, 6), (7, 9), (6, 11.5)]), ("D", [(6, 15)])]),
    "+": (13, [("t", [(1.5, 8), (11.5, 8)]), ("T", [(6.5, 2.5), (6.5, 13.5)])]),
    "=": (13, [("t", [(2, 6), (11, 6)]), ("t", [(2, 11), (11, 11)])]),
    "\u00b7": (5, [("D", [(2.5, 8)])]),
    "\u2022": (6, [("D", [(3, 8.5)])]),
    "\u00b0": (7, [("T", [(4, 1), (6.5, 1), (7.5, 2.5), (7.5, 4.5), (6, 6), (4, 5.5), (3, 3.5), (4, 1)])]),
    "\u00d7": (11, [("T", [(3, 6), (8, 12)]), ("T", [(8, 6), (3, 12)])]),
    " ": (6, []),
}


# ---------------------------------------------------------------- text engine
def _stroke_width(cls, serif):
    return (SERIF_W if serif else SANS_W)[cls]


def _draw_segment(cv, x1, y1, x2, y2, hw, color):
    """One thick segment: rect if axis-aligned, quad if diagonal."""
    if abs(x2 - x1) < 0.01:
        x = min(x1, x2)
        cv.rect(x - hw, min(y1, y2), 2 * hw, abs(y2 - y1) + 0.01, color)
    elif abs(y2 - y1) < 0.01:
        y = min(y1, y2)
        cv.rect(min(x1, x2), y - hw, abs(x2 - x1) + 0.01, 2 * hw, color)
    else:
        import math
        dx, dy = x2 - x1, y2 - y1
        ln = math.hypot(dx, dy)
        px, py = -dy / ln * hw, dx / ln * hw
        cv.poly([(x1 + px, y1 + py), (x1 - px, y1 - py),
                 (x2 - px, y2 - py), (x2 + px, y2 + py)], color)


def _draw_glyph(cv, ox, baseline, scale, ch, color, serif, italic):
    adv, strokes = GLYPH.get(ch, GLYPH["?"])
    slant = 0.20 if italic else 0.0

    def px(gx, gy):
        return ox + (gx + slant * (16.0 - gy)) * scale

    def py(gy):
        return baseline + (gy - 16.0) * scale

    for cls, pts in strokes:
        if cls == "D":
            r = _stroke_width("D", serif) * scale * 0.5
            for gx, gy in pts:
                cv.disc(px(gx, gy), py(gy), r, color, sides=10)
            continue
        w = _stroke_width(cls, serif) * scale
        hw = w / 2.0
        xy = [(px(gx, gy), py(gy)) for gx, gy in pts]
        for i in range(len(xy) - 1):
            _draw_segment(cv, xy[i][0], xy[i][1], xy[i + 1][0], xy[i + 1][1],
                          hw, color)
            # square joint cap so angled joins have no notch
            jx, jy = xy[i + 1]
            cv.rect(jx - hw, jy - hw, 2 * hw, 2 * hw, color)
        # serif bars on vertical thick stems ending on a serif line
        if serif and cls == "T":
            for k in (0, len(pts) - 1):
                gx, gy = pts[k]
                other = pts[1] if k == 0 else pts[-2]
                if abs(other[0] - gx) < 0.01 and gy in SERIF_YS:
                    bw = 2.7 * scale * 2.3
                    bh = 1.15 * scale
                    cv.rect(px(gx, gy) - bw / 2, py(gy) - bh / 2, bw, bh, color)
    return adv * scale


def text_width(text, size, spacing=0.04, serif=False):
    scale = size / 16.0
    total = 0.0
    for ch in text:
        adv = GLYPH.get(ch, GLYPH["?"])[0]
        total += adv * scale + spacing * size
    return total - spacing * size if text else 0.0


def draw_text(cv, x, y, text, size, color, serif=False, italic=False,
              spacing=0.04, align="l"):
    """Draw text with baseline at y (final-page coords, scaled by SS)."""
    x *= SS
    y *= SS
    size *= SS
    total = text_width(text, size / SS, spacing, serif) * SS
    if align == "c":
        x -= total / 2.0
    elif align == "r":
        x -= total
    cx = x
    for ch in text:
        if ch == " ":
            cx += GLYPH[" "][0] * (size / 16.0) + spacing * size
            continue
        cx += _draw_glyph(cv, cx, y, size / 16.0, ch, color, serif, italic)
        cx += spacing * size
    return total / SS


def wrap_lines(text, size, max_w, spacing=0.04, serif=False):
    """Greedy word wrap; returns list of lines fitting max_w (final px)."""
    words = text.split()
    lines, cur = [], ""
    for word in words:
        trial = (cur + " " + word).strip()
        if text_width(trial, size, spacing, serif) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def draw_para(cv, x, y, text, size, max_w, color, leading=None, serif=False,
              italic=False, spacing=0.04, max_lines=None):
    """Draw a wrapped paragraph; returns the y after the last line."""
    leading = leading or size * 1.28
    lines = wrap_lines(text, size, max_w, spacing, serif)
    if max_lines:
        lines = lines[:max_lines]
    cy = y
    for line in lines:
        draw_text(cv, x, cy, line, size, color, serif=serif, italic=italic,
                  spacing=spacing)
        cy += leading
    return cy

# ---------------------------------------------------------------- draw helpers (final-page coords)
def R(cv, x, y, w, h, c):
    cv.rect(x * SS, y * SS, w * SS, h * SS, c)


def D(cv, cx, cy, r, c, sides=14):
    cv.disc(cx * SS, cy * SS, r * SS, c, sides)


def E(cv, cx, cy, rx, ry, c, sides=18):
    cv.ellipse(cx * SS, cy * SS, rx * SS, ry * SS, c, sides)


def P(cv, pts, c):
    cv.poly([(x * SS, y * SS) for x, y in pts], c)


def _h(i, s):
    """Deterministic pseudo-random 0..1 from two ints (no random module)."""
    v = (i * 2654435761 + s * 40503) & 0xFFFFFFFF
    v ^= v >> 13
    v = (v * 1274126177) & 0xFFFFFFFF
    return ((v ^ (v >> 16)) & 0xFFFF) / 65535.0


def stars(cv, x, y, w, h, n, seed):
    """Scattered stars / sparks in white and gold."""
    for i in range(n):
        px = x + _h(i, seed) * w
        py = y + _h(i, seed + 7) * h
        c = (255, 244, 200) if _h(i, seed + 3) > 0.6 else (235, 240, 250)
        D(cv, px, py, 0.7 + _h(i, seed + 11) * 0.8, c)


def smoke(cv, x, y, r):
    """Smoke puff: four overlapping circles in grey shades."""
    for dx, dy, rr, c in ((0, 0, r, (120, 116, 108)),
                          (-r * 0.7, -r * 0.4, r * 0.7, (150, 146, 138)),
                          (r * 0.6, -r * 0.5, r * 0.55, (90, 86, 80)),
                          (0, -r * 0.8, r * 0.45, (180, 176, 168))):
        D(cv, x + dx, y + dy, rr, c)


def windows(cv, x, y, w, h, cols, rows, seed):
    """Lit windows in two gold shades plus dark panes."""
    cw, ch = w / cols, h / rows
    for i in range(cols):
        for j in range(rows):
            t = _h(i * 7 + j, seed)
            c = (255, 200, 80) if t > 0.66 else (
                (240, 178, 62) if t > 0.33 else (62, 54, 44))
            R(cv, x + i * cw + cw * 0.2, y + j * ch + ch * 0.25,
              cw * 0.6, ch * 0.5, c)


def waves(cv, x, y, w, n, seed):
    """Sea wave strokes in two blues."""
    for i in range(n):
        px = x + _h(i, seed) * (w - 26)
        py = y + _h(i, seed + 5) * 8
        c = (120, 170, 210) if _h(i, seed + 2) > 0.5 else (70, 120, 170)
        R(cv, px, py, 22 + _h(i, seed + 9) * 10, 1.6, c)


def rain(cv, x, y, w, h, n, seed):
    """Rain streaks in pale blue-grey."""
    for i in range(n):
        px = x + _h(i, seed) * w
        py = y + _h(i, seed + 4) * h
        R(cv, px, py, 1.2, 5 + _h(i, seed + 8) * 3, (178, 198, 220))


def glow(cv, cx, cy, r, c1, c2):
    """Radial glow: six concentric circles from c1 to c2."""
    for i in range(6):
        t = i / 5.0
        D(cv, cx, cy, r * (1 - t * 0.8), lerp(c1, c2, t))


def birds(cv, x, y, n, seed):
    """Small dark birds: pairs of dots."""
    for i in range(n):
        px = x + _h(i, seed) * 60
        py = y + _h(i, seed + 6) * 10
        D(cv, px, py, 0.9, (30, 30, 32))
        D(cv, px + 4, py, 0.9, (30, 30, 32))


def sky(cv, x, y, w, h, top, bot):
    """Smooth vertical gradient sky, one colour per row."""
    vgrad(cv, x, y, w, h, top, bot)


def vgrad(cv, x, y, w, h, top, bot):
    """Per-row vertical gradient (final-page coords)."""
    rows = max(1, int(round(h * SS)))
    for i in range(rows):
        t = i / max(1, rows - 1)
        cv.rect(int(round(x * SS)), int(round(y * SS)) + i,
                int(round(w * SS)), 1, lerp(top, bot, t))


def ground(cv, x, y, w, h, c):
    vgrad(cv, x, y, w, h, shade(c, 1.08), shade(c, 0.88))


def person(cv, x, y, s, shirt, skin=(214, 178, 140)):
    """Tiny standing figure, s = height in px."""
    D(cv, x, y - s * 0.82, s * 0.13, skin)
    R(cv, x - s * 0.13, y - s * 0.68, s * 0.26, s * 0.42, shirt)
    R(cv, x - s * 0.11, y - s * 0.26, s * 0.09, s * 0.26, INK)
    R(cv, x + s * 0.02, y - s * 0.26, s * 0.09, s * 0.26, INK)


def tree(cv, x, y, s, c=GREEN):
    R(cv, x - s * 0.06, y - s * 0.4, s * 0.12, s * 0.4, BROWN)
    D(cv, x, y - s * 0.55, s * 0.32, c)


def flag(cv, x, y, w, h, bands):
    """Vertical stack of coloured bands (list of colours)."""
    for i, c in enumerate(bands):
        R(cv, x, y + h * i / len(bands), w, h / len(bands) + 1, c)


def banner(cv, x, y, w, text, c=RED, size=11):
    """Red banner label with white bold sans text, left-anchored."""
    tw = text_width(text, size, 0.14) + 12
    bw = min(w, tw)
    R(cv, x, y, bw, size + 8, c)
    draw_text(cv, x + 6, y + size + 2, text, size, WHITE, serif=False,
              spacing=0.05)


def pill(cv, x, y, text, c, size=8.5):
    """Confidence pill: coloured rounded-ish box, white text."""
    tw = text_width(text, size, 0.12) + 10
    R(cv, x, y, tw, size + 6, c)
    draw_text(cv, x + 5, y + size + 1, text, size, WHITE, serif=False,
              spacing=0.05)
    return tw


# ---------------------------------------------------------------- the day's news (from research-nov27.md)
LEADS = [
    dict(num=1, place="BRUSSELS \u00b7 DIPLOMACY", tag="CONFIRMED",
         banner="\u20ac45BN \u00b7 NO DEAL",
         head="EU summit ends with no deal on \u20ac45bn Ukraine loan",
         deck="EU leaders end their Brussels summit with no agreement on the 2028\u20132034 budget or the \u20ac45bn loan for Ukraine in 2027; 24 of 27 back it.",
         why="Covers most of Kyiv\u2019s \u20ac70bn gap."),
    dict(num=2, place="KYIV \u00b7 WAR", tag="CONFIRMED",
         banner="155 DRONES \u00b7 110 DOWNED",
         head="Russia fires 155 drones at Ukraine overnight",
         deck="Russia launches 155 attack drones overnight, 83 of them jet-powered Shaheds; defences down 110, but 27 sites are hit and four are killed.",
         why="Energy and rail sites hit hard."),
    dict(num=3, place="RIYADH \u00b7 SANAA \u00b7 WAR", tag="CONFIRMED",
         banner="11 KILLED \u00b7 50 TARGETS",
         head="Saudi strikes kill 11 in Yemen as Houthis target Riyadh",
         deck="The coalition says it intercepted two Houthi drones over Riyadh and hit 50 targets; Houthi media say a Saudi strike killed 11.",
         why="Worst day since the 2022 truce broke."),
]

CARDS = [
    dict(num=4, place="PARIS \u00b7 ECONOMY", tag="CONFIRMED",
         banner="\u22120.2% GDP",
         head="France slips into recession as GDP falls 0.2%",
         deck="INSEE revises Q3 GDP to \u22120.2% and Q2 to a slight fall: two quarters of contraction; deficit hits 5.6%."),
    dict(num=5, place="WELLINGTON \u00b7 POLITICS", tag="OFFICIAL",
         banner="65 OF 130 SEATS",
         head="New Zealand election ends in deadlock",
         deck="The coalition holds 65 of 130 seats, one short; the new Opportunity Party, with seven seats, holds the balance."),
    dict(num=6, place="OTTAWA \u00b7 POLITICS", tag="CONFIRMED",
         banner="6\u20131 RULING",
         head="Canada\u2019s top court upholds Quebec symbols ban",
         deck="The Supreme Court largely upholds Bill 21 in a 6\u20131 ruling, barring public servants from wearing religious symbols."),
    dict(num=7, place="WASHINGTON \u00b7 TECH", tag="REPORTED",
         banner="CLOUD ONE BREACH",
         head="Hackers breach US Air Force Cloud One",
         deck="Reuters reports hackers got into Cloud One, a major Air Force cloud environment; who is responsible is unconfirmed."),
    dict(num=8, place="LONDON \u00b7 POLITICS", tag="CONFIRMED",
         banner="PATRIOTS DELAYED",
         head="Zelensky: Putin \u201ccan\u2019t be a friend\u201d",
         deck="In a BBC interview Zelensky calls Trump\u2019s \u201cmy friend\u201d line strange and warns Patriot delays are costing lives."),
    dict(num=9, place="ANKARA \u00b7 DIPLOMACY", tag="CONFIRMED",
         banner="10-YEAR PACT",
         head="Erdogan completes Mecca defence pact approval",
         deck="Erdogan formally approves the Mecca defence pact with Pakistan and Saudi Arabia; the three hold talks in Islamabad."),
    dict(num=10, place="KARACHI \u00b7 ACCIDENTS", tag="CONFIRMED",
         banner="54 HOURS \u00b7 ALIVE",
         head="Karachi survivor pulled out alive after 54 hours",
         deck="Rescuers pull Muhammad Adil, 28, alive from a collapsed building after 54 hours; the death toll rises to eight."),
    dict(num=11, place="ROME \u00b7 HUMANITARIAN", tag="OFFICIAL",
         banner="16 HOTSPOTS",
         head="UN warns hunger worsening in 16 hotspots",
         deck="A joint FAO/WFP assessment lists 16 hunger hotspots set to worsen by May 2027, up from 13; funding is down 62%."),
    dict(num=12, place="LONDON \u00b7 DEFENCE", tag="CONFIRMED",
         banner="$6BN \u00b7 400+ VEHICLES",
         head="BAE wins $6bn combat vehicle deal",
         deck="BAE will supply 400+ CV90 vehicles to five European nations in a joint deal; deliveries begin in 2030."),
    dict(num=13, place="HANOI \u00b7 ECONOMY", tag="OFFICIAL",
         banner="3 NEW APPLICANTS",
         head="CPTPP opens talks with three new countries",
         deck="Ministers agree accession working groups for the UAE, Indonesia and the Philippines; Uruguay talks continue."),
    dict(num=14, place="GULF OF OMAN \u00b7 CONFLICT", tag="REPORTED",
         banner="15TH SHIP DISABLED",
         head="US disables 15th ship in Iran blockade",
         deck="CENTCOM says an aircraft disabled the Palau-flagged M/V Pacific Archer as it tried to run the US blockade."),
]

BRIEFS = [
    (15, "Trump calls GDP figures \u201cfake\u201d, demands probe", "AP"),
    (16, "Brent crude about $96.60 as Hormuz fears persist", "Reuters"),
    (17, "Dow futures up 683 before short Black Friday session", "DJ"),
    (18, "Spain ends election campaign ahead of Sunday vote", "AP"),
    (19, "Taiwan holds local elections on Saturday", "AP"),
    (20, "South Korea repatriates six North Korean fishermen", "OC"),
    (21, "Ukraine says laser downed a Russian jet drone", "Guardian"),
    (22, "Meituan beats earnings as delivery price war cools", "DJ"),
    (23, "Thailand, Myanmar agree 12 river monitoring sites", "Reuters"),
    (24, "UK benefits services offline after cyber incident", "OC"),
    (25, "Australia sanctions over attacks on Jewish sites", "OC"),
    (26, "Uganda to pull troops from Lubero in DR Congo", "OC"),
    (27, "Guinea-Bissau delays civilian rule until 2028", "OC"),
    (28, "Deadly militant attack in southwest Niger", "OC"),
    (29, "More civilian deaths in RSF attacks in Darfur", "OC"),
    (30, "Costa Rica bars UN rapporteur Albanese", "OC"),
    (31, "Venezuela may lift bans on opposition figures", "OC"),
    (32, "Argentina bars central bank funding the state", "OC"),
    (33, "Black Friday shoppers undeterred; Amazon protests", "AP"),
    (34, "Macy\u2019s 100th parade goes ahead on Saturday", "AP"),
    (35, "Biden memoir sells about 21,000 in first week", "Circana"),
    (36, "Rocker wins Best in Show at National Dog Show", "AP"),
    (37, "NYC mayor Mamdani has surgery for torn Achilles", "AP"),
    (38, "LA schools block Google AI on student devices", "AP"),
]

NUMBERS = [
    ("\u20ac45bn", "EU loan, not agreed"),
    ("155", "fired at Ukraine"),
    ("110", "downed or suppressed"),
    ("65/130", "NZ seats, one short"),
    ("$96.60", "a barrel"),
    ("16", "hotspots, up from 13"),
]

TIMELINE = [
    ("03:27", "Zelensky interview"),
    ("06:59", "Karachi toll 7"),
    ("07:45", "France recession"),
    ("08:00", "110 drones downed"),
    ("13:33", "Karachi survivor"),
    ("14:30", "US markets open"),
    ("17:09", "Mecca pact talks"),
]

REGION_COUNTS = [
    ("North America", 10), ("Europe", 8), ("Asia", 6), ("Africa", 5),
    ("Middle East", 4), ("Latin America", 3), ("Oceania", 2),
]

EXCLUDED = ("GTA VI $3.79bn sales \u2014 20 Nov \u00b7 SpaceX Starmind approval \u2014 25 Nov \u00b7 "
            "Trump tariffs on 14 economies \u2014 25 Nov \u00b7 Kuwait drone attack \u2014 26 Nov \u00b7 "
            "Bangkok refinery blast \u2014 26 Nov \u00b7 UK net migration 77,000 \u2014 26 Nov \u00b7 "
            "Babcock \u00a38.7bn submarine deal \u2014 26 Nov \u00b7 Thanksgiving storm blackout \u2014 26 Nov \u00b7 "
            "Chess Game 3 draw \u2014 26 Nov \u00b7 Depardieu trial order \u2014 26 Nov")

# ---------------------------------------------------------------- scenes (final-page coords)
def sc_eu(cv, x, y, w, h):
    sky(cv, x, y, w, h, (150, 185, 220), (220, 232, 242))
    birds(cv, x + w * 0.70, y + h * 0.08, 3, 81)
    D(cv, x + w * 0.20, y + h * 0.42, h * 0.30, NAVY)
    for i in range(12):
        import math
        a = 2 * math.pi * i / 12
        D(cv, x + w * 0.20 + h * 0.21 * math.cos(a),
          y + h * 0.42 + h * 0.21 * math.sin(a), 1.6, GOLD)
    R(cv, x + w * 0.42, y + h * 0.62, w * 0.52, h * 0.10, (122, 84, 52))
    R(cv, x + w * 0.46, y + h * 0.72, w * 0.10, h * 0.05, WHITE)
    R(cv, x + w * 0.60, y + h * 0.72, w * 0.10, h * 0.05, WHITE)
    R(cv, x + w * 0.74, y + h * 0.72, w * 0.10, h * 0.05, WHITE)
    flag(cv, x + w * 0.44, y + h * 0.10, w * 0.07, h * 0.42,
         [(46, 95, 163), (244, 214, 60)])
    flag(cv, x + w * 0.56, y + h * 0.10, w * 0.07, h * 0.42,
         [(178, 39, 30), (244, 214, 60), (178, 39, 30)])
    flag(cv, x + w * 0.68, y + h * 0.10, w * 0.07, h * 0.42,
         [(46, 95, 163), (244, 214, 60), (178, 39, 30)])
    D(cv, x + w * 0.88, y + h * 0.30, h * 0.20, GOLD)
    glow(cv, x + w * 0.88, y + h * 0.30, h * 0.28, (255, 222, 110),
         (232, 190, 60))
    draw_text(cv, x + w * 0.88 - 5, y + h * 0.30 + 5, "\u20ac", 13, NAVY,
              serif=True, align="c")


def sc_kyiv(cv, x, y, w, h):
    sky(cv, x, y, w, h, (8, 12, 34), (56, 76, 126))
    stars(cv, x, y, w, h * 0.30, 20, 31)
    for bx, bw, bh in [(0.02, 0.16, 0.42), (0.20, 0.12, 0.58), (0.34, 0.18, 0.48),
                       (0.54, 0.12, 0.62), (0.68, 0.16, 0.44), (0.86, 0.12, 0.55)]:
        R(cv, x + w * bx, y + h - h * bh, w * bw, h * bh, (22, 30, 58))
        for wy in range(3):
            R(cv, x + w * (bx + 0.03), y + h - h * bh + 6 + wy * 12, 4, 5, GOLD)
    D(cv, x + w * 0.78, y + h * 0.30, h * 0.16, ORANGE)
    D(cv, x + w * 0.78, y + h * 0.30, h * 0.09, (244, 214, 60))
    glow(cv, x + w * 0.78, y + h * 0.30, h * 0.24, (255, 200, 80),
         (230, 110, 30))
    smoke(cv, x + w * 0.60, y + h * 0.20, 8)
    for dx, dy in [(0.18, 0.22), (0.42, 0.14), (0.62, 0.26), (0.88, 0.12)]:
        cx, cy = x + w * dx, y + h * dy
        R(cv, cx - 7, cy - 1, 14, 2, (200, 200, 200))
        R(cv, cx - 1, cy - 7, 2, 14, (200, 200, 200))
        D(cv, cx, cy, 2.5, RED)
    P(cv, [(x + w * 0.30, y + h), (x + w * 0.44, y + h * 0.28),
           (x + w * 0.50, y + h * 0.28), (x + w * 0.58, y + h)],
      (150, 180, 210))


def sc_riyadh(cv, x, y, w, h):
    sky(cv, x, y, w, h, (224, 150, 80), (250, 226, 180))
    glow(cv, x + w * 0.68, y + h * 0.14, 10, (255, 210, 100), (240, 140, 50))
    smoke(cv, x + w * 0.75, y + h * 0.30, 7)
    birds(cv, x + w * 0.10, y + h * 0.12, 3, 91)
    R(cv, x, y + h * 0.72, w, h * 0.28, (196, 150, 96))
    R(cv, x + w * 0.10, y + h * 0.42, w * 0.10, h * 0.30, (120, 92, 70))
    R(cv, x + w * 0.24, y + h * 0.52, w * 0.12, h * 0.20, (120, 92, 70))
    R(cv, x + w * 0.42, y + h * 0.18, w * 0.10, h * 0.54, (96, 72, 54))
    P(cv, [(x + w * 0.42, y + h * 0.18), (x + w * 0.52, y + h * 0.18),
           (x + w * 0.47, y + h * 0.34)], (96, 72, 54))
    R(cv, x + w * 0.60, y + h * 0.55, w * 0.14, h * 0.17, (120, 92, 70))
    for sx, sy in [(0.72, 0.30), (0.80, 0.42), (0.86, 0.24)]:
        E(cv, x + w * sx, y + h * sy, 9, 16, (110, 110, 110))
    P(cv, [(x + w * 0.30, y + h * 0.20), (x + w * 0.38, y + h * 0.24),
           (x + w * 0.30, y + h * 0.28)], (60, 60, 60))
    D(cv, x + w * 0.68, y + h * 0.14, 5, GOLD)


def sc_france(cv, x, y, w, h):
    sky(cv, x, y, w, h, (170, 200, 226), (236, 240, 246))
    birds(cv, x + w * 0.60, y + h * 0.12, 4, 101)
    glow(cv, x + w * 0.85, y + h * 0.12, 9, (255, 220, 120), (250, 190, 60))
    R(cv, x, y + h * 0.78, w, h * 0.22, (120, 150, 110))
    P(cv, [(x + w * 0.14, y + h * 0.78), (x + w * 0.22, y + h * 0.14),
           (x + w * 0.30, y + h * 0.78)], (90, 70, 60))
    R(cv, x + w * 0.20, y + h * 0.30, w * 0.04, h * 0.06, (90, 70, 60))
    R(cv, x + w * 0.18, y + h * 0.55, w * 0.08, h * 0.05, (90, 70, 60))
    for i, bh in enumerate([0.30, 0.42, 0.34, 0.52]):
        R(cv, x + w * (0.44 + i * 0.11), y + h * (0.78 - bh), w * 0.07,
          h * bh, (70, 110, 160))
    P(cv, [(x + w * 0.42, y + h * 0.30), (x + w * 0.58, y + h * 0.44),
           (x + w * 0.72, y + h * 0.34), (x + w * 0.88, y + h * 0.52)],
      RED)
    P(cv, [(x + w * 0.88, y + h * 0.52), (x + w * 0.82, y + h * 0.50),
           (x + w * 0.88, y + h * 0.60)], RED)
    D(cv, x + w * 0.80, y + h * 0.68, h * 0.13, GOLD)
    draw_text(cv, x + w * 0.80 - 3, y + h * 0.68 + 4, "\u20ac", 10, NAVY,
              serif=True, align="c")


def sc_nz(cv, x, y, w, h):
    sky(cv, x, y, w, h, (130, 180, 215), (225, 235, 242))
    birds(cv, x + w * 0.55, y + h * 0.10, 3, 121)
    glow(cv, x + w * 0.88, y + h * 0.12, 8, (255, 220, 120), (250, 190, 60))
    tree(cv, x + w * 0.62, y + h * 0.80, 14)
    tree(cv, x + w * 0.36, y + h * 0.82, 12)
    E(cv, x + w * 0.5, y + h * 0.95, w * 0.55, h * 0.30, GREEN)
    R(cv, x + w * 0.12, y + h * 0.55, w * 0.20, h * 0.22, (200, 200, 200))
    E(cv, x + w * 0.22, y + h * 0.55, w * 0.10, h * 0.10, (170, 170, 170))
    R(cv, x + w * 0.18, y + h * 0.42, w * 0.08, h * 0.13, (160, 160, 160))
    for fx in (0.14, 0.19, 0.24, 0.29):
        R(cv, x + w * fx, y + h * 0.62, 4, 8, NAVY)
    R(cv, x + w * 0.60, y + h * 0.60, w * 0.14, h * 0.17, NAVY)
    R(cv, x + w * 0.63, y + h * 0.55, w * 0.08, h * 0.05, RED)
    flag(cv, x + w * 0.80, y + h * 0.18, w * 0.10, h * 0.30,
         [(20, 38, 78), (178, 39, 30)])
    tree(cv, x + w * 0.48, y + h * 0.80, 16)


def sc_canada(cv, x, y, w, h):
    sky(cv, x, y, w, h, (180, 200, 220), (240, 242, 246))
    stars(cv, x, y, w, h * 0.5, 24, 131)
    glow(cv, x + w * 0.50, y + h * 0.15, 9, (255, 220, 120), (250, 190, 60))
    tree(cv, x + w * 0.30, y + h * 0.70, 16)
    tree(cv, x + w * 0.70, y + h * 0.72, 14)
    P(cv, [(x + w * 0.10, y + h * 0.30), (x + w * 0.50, y + h * 0.12),
           (x + w * 0.90, y + h * 0.30)], (210, 205, 190))
    for cx in (0.16, 0.36, 0.56, 0.76):
        R(cv, x + w * cx, y + h * 0.30, w * 0.06, h * 0.42, (235, 232, 222))
        R(cv, x + w * (cx - 0.01), y + h * 0.30, w * 0.08, h * 0.04, WHITE)
    R(cv, x + w * 0.10, y + h * 0.72, w * 0.80, h * 0.06, (210, 205, 190))
    R(cv, x + w * 0.44, y + h * 0.20, w * 0.12, h * 0.06, GOLD)
    D(cv, x + w * 0.86, y + h * 0.60, h * 0.14, RED)
    P(cv, [(x + w * 0.86, y + h * 0.46), (x + w * 0.80, y + h * 0.60),
           (x + w * 0.86, y + h * 0.74), (x + w * 0.92, y + h * 0.60)], RED)
    R(cv, x + w * 0.06, y + h * 0.55, w * 0.10, h * 0.04, BROWN)
    R(cv, x + w * 0.10, y + h * 0.59, w * 0.02, h * 0.12, BROWN)


def sc_cloud(cv, x, y, w, h):
    sky(cv, x, y, w, h, (150, 185, 220), (230, 238, 246))
    rain(cv, x + w * 0.05, y + h * 0.05, w * 0.4, h * 0.30, 14, 141)
    glow(cv, x + w * 0.80, y + h * 0.42, 10, (255, 120, 80), (200, 40, 30))
    E(cv, x + w * 0.30, y + h * 0.30, w * 0.20, h * 0.16, WHITE)
    E(cv, x + w * 0.45, y + h * 0.24, w * 0.16, h * 0.20, WHITE)
    E(cv, x + w * 0.58, y + h * 0.32, w * 0.16, h * 0.13, WHITE)
    for rx in (0.14, 0.30, 0.46):
        R(cv, x + w * rx, y + h * 0.55, w * 0.10, h * 0.30, (40, 48, 66))
        for ly in range(3):
            R(cv, x + w * (rx + 0.015), y + h * (0.60 + ly * 0.07), 5, 3,
              (80, 220, 120))
    P(cv, [(x + w * 0.80, y + h * 0.30), (x + w * 0.68, y + h * 0.58),
           (x + w * 0.92, y + h * 0.58)], RED)
    draw_text(cv, x + w * 0.80, y + h * 0.55, "!", 16, WHITE, serif=True,
              align="c")
    R(cv, x + w * 0.70, y + h * 0.66, w * 0.20, h * 0.06, GOLD)


def sc_zelensky(cv, x, y, w, h):
    sky(cv, x, y, w, h, (30, 40, 72), (80, 100, 145))
    stars(cv, x + w * 0.55, y + h * 0.05, w * 0.4, h * 0.25, 10, 151)
    glow(cv, x + w * 0.78, y + h * 0.32, 8, (200, 210, 230), (120, 130, 150))
    R(cv, x + w * 0.10, y + h * 0.18, w * 0.42, h * 0.44, NAVY2)
    R(cv, x + w * 0.13, y + h * 0.22, w * 0.36, h * 0.36, (18, 28, 56))
    draw_text(cv, x + w * 0.31, y + h * 0.48, "BBC", 18, WHITE, serif=True,
              align="c")
    flag(cv, x + w * 0.60, y + h * 0.20, w * 0.10, h * 0.40,
         [(46, 95, 163), (244, 214, 60)])
    D(cv, x + w * 0.78, y + h * 0.32, h * 0.14, (120, 130, 140))
    R(cv, x + w * 0.76, y + h * 0.44, w * 0.04, h * 0.22, (90, 100, 110))
    person(cv, x + w * 0.30, y + h * 0.92, h * 0.30, (60, 80, 110))
    person(cv, x + w * 0.88, y + h * 0.92, h * 0.26, (140, 60, 50))


def sc_mecca(cv, x, y, w, h):
    sky(cv, x, y, w, h, (232, 200, 140), (250, 236, 205))
    glow(cv, x + w * 0.86, y + h * 0.14, 9, (255, 220, 120), (250, 190, 60))
    birds(cv, x + w * 0.15, y + h * 0.10, 3, 161)
    R(cv, x + w * 0.08, y + h * 0.30, w * 0.05, h * 0.48, (220, 210, 190))
    P(cv, [(x + w * 0.08, y + h * 0.30), (x + w * 0.105, y + h * 0.20),
           (x + w * 0.13, y + h * 0.30)], (220, 210, 190))
    R(cv, x + w * 0.30, y + h * 0.42, w * 0.34, h * 0.36, (30, 28, 26))
    R(cv, x + w * 0.30, y + h * 0.48, w * 0.34, h * 0.06, GOLD)
    R(cv, x + w * 0.44, y + h * 0.58, w * 0.06, h * 0.12, GOLD)
    flag(cv, x + w * 0.72, y + h * 0.22, w * 0.08, h * 0.30,
         [(178, 39, 30), (255, 255, 255)])
    flag(cv, x + w * 0.82, y + h * 0.22, w * 0.08, h * 0.30,
         [(20, 90, 50), (255, 255, 255)])
    D(cv, x + w * 0.86, y + h * 0.14, 5, GOLD)
    stars(cv, x + w * 0.30, y + h * 0.42, w * 0.34, h * 0.36, 8, 171)


def sc_karachi(cv, x, y, w, h):
    sky(cv, x, y, w, h, (210, 190, 155), (245, 232, 210))
    smoke(cv, x + w * 0.30, y + h * 0.45, 7)
    glow(cv, x + w * 0.82, y + h * 0.18, 9, (255, 210, 100), (240, 160, 50))
    birds(cv, x + w * 0.50, y + h * 0.08, 3, 181)
    D(cv, x + w * 0.82, y + h * 0.18, h * 0.14, GOLD)
    P(cv, [(x + w * 0.05, y + h * 0.80), (x + w * 0.20, y + h * 0.45),
           (x + w * 0.38, y + h * 0.80)], (150, 148, 142))
    P(cv, [(x + w * 0.30, y + h * 0.80), (x + w * 0.48, y + h * 0.55),
           (x + w * 0.66, y + h * 0.80)], (130, 128, 122))
    R(cv, x + w * 0.60, y + h * 0.80, w * 0.30, h * 0.06, (120, 118, 112))
    R(cv, x + w * 0.68, y + h * 0.80, w * 0.04, h * 0.06, WHITE)
    P(cv, [(x + w * 0.72, y + h * 0.10), (x + w * 0.90, y + h * 0.22),
           (x + w * 0.86, y + h * 0.24), (x + w * 0.70, y + h * 0.14)],
      (220, 180, 60))
    R(cv, x + w * 0.70, y + h * 0.14, w * 0.02, h * 0.30, (120, 100, 60))
    person(cv, x + w * 0.18, y + h * 0.80, h * 0.26, ORANGE)
    person(cv, x + w * 0.86, y + h * 0.80, h * 0.26, (70, 110, 160))

def sc_hunger(cv, x, y, w, h):
    sky(cv, x, y, w, h, (232, 212, 170), (250, 240, 215))
    glow(cv, x + w * 0.20, y + h * 0.18, 10, (255, 220, 120), (250, 190, 60))
    birds(cv, x + w * 0.60, y + h * 0.08, 3, 191)
    P(cv, [(x + w * 0.30, y + h * 0.25), (x + w * 0.42, y + h * 0.20),
           (x + w * 0.48, y + h * 0.35), (x + w * 0.44, y + h * 0.55),
           (x + w * 0.36, y + h * 0.70), (x + w * 0.28, y + h * 0.55),
           (x + w * 0.26, y + h * 0.38)], (150, 130, 90))
    for wx in (0.58, 0.68, 0.78):
        R(cv, x + w * wx, y + h * 0.30, 2, h * 0.45, GOLD)
        for gy in range(4):
            D(cv, x + w * wx, y + h * (0.32 + gy * 0.08), 2.5, (200, 160, 60))
    E(cv, x + w * 0.86, y + h * 0.68, w * 0.09, h * 0.10, BROWN)
    R(cv, x + w * 0.77, y + h * 0.66, w * 0.18, h * 0.03, (120, 85, 50))
    D(cv, x + w * 0.20, y + h * 0.18, 5, GOLD)


def sc_bae(cv, x, y, w, h):
    sky(cv, x, y, w, h, (170, 190, 210), (232, 236, 242))
    smoke(cv, x + w * 0.14, y + h * 0.30, 6)
    glow(cv, x + w * 0.88, y + h * 0.14, 8, (255, 220, 120), (250, 190, 60))
    birds(cv, x + w * 0.40, y + h * 0.10, 3, 201)
    R(cv, x, y + h * 0.70, w, h * 0.30, (120, 128, 110))
    R(cv, x + w * 0.06, y + h * 0.45, w * 0.16, h * 0.25, (150, 150, 150))
    R(cv, x + w * 0.08, y + h * 0.38, w * 0.03, h * 0.07, (120, 120, 120))
    E(cv, x + w * 0.14, y + h * 0.36, 5, 10, (180, 180, 180))
    E(cv, x + w * 0.52, y + h * 0.62, w * 0.22, h * 0.12, (50, 60, 50))
    R(cv, x + w * 0.34, y + h * 0.44, w * 0.36, h * 0.18, (70, 84, 66))
    R(cv, x + w * 0.44, y + h * 0.34, w * 0.16, h * 0.12, (70, 84, 66))
    R(cv, x + w * 0.60, y + h * 0.38, w * 0.14, h * 0.03, (50, 60, 50))
    for fx, fc in [(0.78, (46, 95, 163)), (0.83, (244, 214, 60)),
                   (0.88, (178, 39, 30)), (0.93, (62, 125, 50))]:
        flag(cv, x + w * fx, y + h * 0.20, w * 0.04, h * 0.26, [fc, WHITE])


def sc_cptpp(cv, x, y, w, h):
    sky(cv, x, y, w, h, (130, 175, 215), (215, 230, 242))
    waves(cv, x, y + h * 0.65, w, 12, 211)
    glow(cv, x + w * 0.90, y + h * 0.14, 8, (255, 220, 120), (250, 190, 60))
    birds(cv, x + w * 0.10, y + h * 0.08, 3, 221)
    R(cv, x, y + h * 0.62, w, h * 0.38, SEA)
    for wy in range(3):
        R(cv, x + w * 0.05, y + h * (0.68 + wy * 0.09), w * 0.90, 2, WHITE)
    R(cv, x + w * 0.12, y + h * 0.50, w * 0.55, h * 0.12, (40, 48, 66))
    R(cv, x + w * 0.16, y + h * 0.38, w * 0.10, h * 0.12, (178, 39, 30))
    R(cv, x + w * 0.28, y + h * 0.38, w * 0.10, h * 0.12, (46, 95, 163))
    R(cv, x + w * 0.40, y + h * 0.38, w * 0.10, h * 0.12, (62, 125, 50))
    R(cv, x + w * 0.52, y + h * 0.38, w * 0.10, h * 0.12, GOLD)
    flag(cv, x + w * 0.74, y + h * 0.18, w * 0.08, h * 0.30,
         [(20, 90, 50), (255, 255, 255), (178, 39, 30)])
    flag(cv, x + w * 0.84, y + h * 0.18, w * 0.08, h * 0.30,
         [(178, 39, 30), (255, 255, 255)])
    D(cv, x + w * 0.90, y + h * 0.14, 5, GOLD)


def sc_blockade(cv, x, y, w, h):
    sky(cv, x, y, w, h, (140, 180, 218), (220, 232, 244))
    waves(cv, x, y + h * 0.58, w, 12, 231)
    smoke(cv, x + w * 0.82, y + h * 0.22, 6)
    glow(cv, x + w * 0.88, y + h * 0.52, 7, (255, 180, 60), (230, 100, 30))
    birds(cv, x + w * 0.15, y + h * 0.08, 3, 241)
    R(cv, x, y + h * 0.55, w, h * 0.45, SEA)
    for wy in range(3):
        R(cv, x + w * 0.05, y + h * (0.62 + wy * 0.10), w * 0.90, 2, WHITE)
    R(cv, x + w * 0.08, y + h * 0.46, w * 0.60, h * 0.12, (30, 36, 52))
    R(cv, x + w * 0.60, y + h * 0.34, w * 0.08, h * 0.12, WHITE)
    R(cv, x + w * 0.16, y + h * 0.38, w * 0.08, h * 0.08, (178, 39, 30))
    R(cv, x + w * 0.28, y + h * 0.38, w * 0.08, h * 0.08, GOLD)
    R(cv, x + w * 0.40, y + h * 0.38, w * 0.08, h * 0.08, (46, 95, 163))
    E(cv, x + w * 0.82, y + h * 0.22, w * 0.10, h * 0.07, (50, 55, 60))
    R(cv, x + w * 0.70, y + h * 0.20, w * 0.24, h * 0.02, (50, 55, 60))
    R(cv, x + w * 0.78, y + h * 0.28, w * 0.02, h * 0.16, (50, 55, 60))
    D(cv, x + w * 0.88, y + h * 0.52, 4, ORANGE)


SCENES = {1: sc_eu, 2: sc_kyiv, 3: sc_riyadh, 4: sc_france, 5: sc_nz,
          6: sc_canada, 7: sc_cloud, 8: sc_zelensky, 9: sc_mecca,
          10: sc_karachi, 11: sc_hunger, 12: sc_bae, 13: sc_cptpp,
          14: sc_blockade}

# Dotted world map: 52 columns x 18 rows, '#' = land.
MAP_ROWS = [
    "               ###             #################",
    "  ############ ###      ####  ###################",
    " ##############        ###########################",
    "  ############          #########################",
    "   ##########            ####  #################",
    "    ########             ####################",
    "     ######              #######    #######",
    "      ####              ########  ### ####",
    "       ##     #### ##    ####     ###",
    "       ##     #####      ###      ##",
    "        #     ######     ##       #",
    "              ######     ##",
    "               ####      ##      ###",
    "               ###       #      #####",
    "                ##              ######",
    "                #                ####",
    "                                 ##",
    "                                                 #",
]

# (story num, map col, map row) — nudged apart so pins never touch
PINS = [(1, 26, 3), (2, 31, 2), (3, 32, 7), (4, 24, 3), (5, 50, 17),
        (6, 8, 3), (7, 7, 5), (8, 23, 1), (9, 38, 5), (10, 37, 7),
        (11, 28, 5), (12, 27, 0), (13, 42, 7), (14, 35, 8)]


# ---------------------------------------------------------------- layout
def fit_size(text, nominal, max_w, serif=False, spacing=0.04):
    """Largest size <= nominal whose width fits max_w."""
    size = nominal
    while size > 8 and text_width(text, size, spacing, serif) > max_w:
        size -= 1
    return size


def draw_bold(cv, x, y, text, size, color, **kw):
    draw_text(cv, x, y, text, size, color, **kw)
    draw_text(cv, x + 0.9, y, text, size, color, **kw)


def num_badge(cv, x, y, n, size=13):
    """Red circle with white number, top-left of an illustration."""
    D(cv, x + size / 2, y + size / 2, size / 2 + 1, RED)
    draw_text(cv, x + size / 2, y + size / 2 + size * 0.32, str(n),
              size * 0.78, WHITE, serif=False, spacing=0.04, align="c")


def tag_line(cv, x, y, place, tag, right_x):
    draw_bold(cv, x, y, place, 8.5, GREY, serif=False, spacing=0.05)
    colors = {"CONFIRMED": (46, 125, 50), "OFFICIAL": (20, 38, 78),
              "REPORTED": (160, 110, 20), "CLAIM": (178, 39, 30)}
    tw = text_width(tag, 8, 0.12) + 9
    pill(cv, right_x - tw - 2, y - 8.5, tag, colors.get(tag, GREY), size=8)

# ---------------------------------------------------------------- build
GLYPH["\u2212"] = GLYPH["-"]  # minus sign draws as hyphen
DECKC = (58, 56, 52)


def frame(cv, x, y, w, h, c, t=1):
    R(cv, x, y, w, t, c)
    R(cv, x, y + h - t, w, t, c)
    R(cv, x, y, t, h, c)
    R(cv, x + w - t, y, t, h, c)


def build():
    cv = Canvas(W, H, PAPER)
    vgrad(cv, 0, 0, PAGE, PAGE, (252, 249, 242), (238, 230, 212))

    # ---- counts header
    draw_bold(cv, 16, 20, "38 STORIES \u00b7 7 REGIONS \u00b7 12 FIELDS", 11,
              INK, spacing=0.05)
    draw_bold(cv, 1008, 20, "ALL FROM FRIDAY 27 NOVEMBER 2026", 11, RED,
              spacing=0.05, align="r")
    R(cv, 16, 26, 976, 1.5, INK)

    # ---- masthead + kicker
    ms = fit_size("Friday 27 November 2026", 56, 960, serif=True)
    draw_text(cv, 512, 80, "Friday 27 November 2026", ms, INK, serif=True,
              spacing=0.05, align="c")
    ks = fit_size("EU summit ends with no deal on \u20ac45bn loan \u00b7 "
                  "155 drones over Ukraine \u00b7 Saudi strikes kill 11 in Yemen",
                  14, 960, serif=True)
    draw_text(cv, 512, 100,
              "EU summit ends with no deal on \u20ac45bn loan \u00b7 "
              "155 drones over Ukraine \u00b7 Saudi strikes kill 11 in Yemen",
              ks, RED, serif=True, italic=True, spacing=0.05, align="c")

    # ---- numbers strip
    vgrad(cv, 16, 108, 976, 52, NAVY, (34, 60, 112))
    cw = 976 / 6.0
    for i, (fig, lab) in enumerate(NUMBERS):
        cx = 16 + cw * i
        col = GOLD if i == 0 else WHITE
        draw_text(cv, cx + cw / 2, 138, fig, 23, col, serif=True,
                  spacing=0.04, align="c")
        draw_text(cv, cx + cw / 2, 154, lab, 9, WHITE, serif=False,
                  spacing=0.04, align="c")
        if i:
            cv.rect((16 + cw * i) * SS, 116 * SS, 1 * SS, 40 * SS, NAVY2)

    # ---- region chips
    chips = []
    total = 0.0
    for name, n in REGION_COUNTS:
        label = name.upper() + " " + str(n)
        tw = text_width(label, 10, 0.12) + 16
        chips.append((label, REGION_COLORS[name], tw))
        total += tw
    total += 6 * (len(chips) - 1)
    cx = (1024 - total) / 2
    for label, col, tw in chips:
        R(cv, cx, 164, tw, 18, col)
        draw_bold(cv, cx + tw / 2, 177, label, 10, WHITE, spacing=0.05,
                  align="c")
        cx += tw + 6

    # ---- UTC strip
    vgrad(cv, 16, 188, 976, 26, NAVY, (34, 60, 112))
    draw_bold(cv, 26, 205, "THE DAY IN UTC", 10, GOLD, spacing=0.05)
    cellw = (996 - 150) / 7.0
    for i, (tm, lab) in enumerate(TIMELINE):
        x0 = 150 + cellw * i
        draw_bold(cv, x0 + 4, 199, tm, 10, GOLD, spacing=0.04)
        draw_text(cv, x0 + 4, 210, lab, 8.5, WHITE, spacing=0.04)
        if i:
            cv.rect((150 + cellw * i) * SS, 192 * SS, 1 * SS, 18 * SS, NAVY2)

    # ---- leads
    for k, lead in enumerate(LEADS):
        x = 16 + k * 334
        SCENES[lead["num"]](cv, x, 220, 324, 88)
        frame(cv, x, 220, 324, 88, LGREY)
        num_badge(cv, x + 4, 224, lead["num"])
        banner(cv, x, 220 + 88 - 19, 324, lead["banner"], RED, 11)
        tag_line(cv, x, 320, lead["place"], lead["tag"], x + 324)
        y = draw_para(cv, x, 338, lead["head"], 16, 324, INK, serif=True,
                      max_lines=2, leading=20)
        y = draw_para(cv, x, y + 2, lead["deck"], 9.5, 324, DECKC,
                      max_lines=3, leading=12)
        w = text_width("WHY IT MATTERS  ", 9, 0.05)
        draw_bold(cv, x, y + 2, "WHY IT MATTERS  ", 9, RED, spacing=0.05)
        draw_text(cv, x + w, y + 2, lead["why"], 9.5, INK, italic=True,
                  spacing=0.05)

    # ---- cards
    for j, card in enumerate(CARDS):
        row, col = divmod(j, 4)
        x = 16 + col * 250
        y = 428 + row * 134
        SCENES[card["num"]](cv, x, y, 242, 48)
        frame(cv, x, y, 242, 48, LGREY)
        num_badge(cv, x + 3, y + 3, card["num"], size=11)
        banner(cv, x, y + 48 - 17, 242, card["banner"], RED, 9.5)
        tag_line(cv, x, y + 54, card["place"], card["tag"], x + 242)
        y2 = draw_para(cv, x, y + 70, card["head"], 12, 242, INK, serif=True,
                       max_lines=2, leading=15)
        draw_para(cv, x, y2 + 1, card["deck"], 9, 242, DECKC, max_lines=3,
                  leading=11)

    # ---- map (left) + briefs (right)
    draw_bold(cv, 16, 844, "WHERE IT HAPPENED", 10, INK, spacing=0.05)
    draw_text(cv, 330, 844, "numbers match pictures 1\u201314", 8.5, GREY,
              align="r")
    mx, my = 16, 850
    cellw, cellh = 314 / 52.0, 82 / 18.0
    vgrad(cv, mx, my, 314, 82, (22, 38, 70), (36, 58, 100))
    for r, row in enumerate(MAP_ROWS):
        for c, ch in enumerate(row):
            if ch == "#":
                if c < 19 and r < 9:
                    dc = (74, 190, 168)      # North America
                elif 10 <= c <= 18 and r >= 9:
                    dc = (242, 164, 62)      # Latin America
                elif 24 <= c <= 30 and r < 6:
                    dc = (96, 152, 222)      # Europe
                elif 24 <= c <= 31 and r >= 6:
                    dc = (112, 192, 92)      # Africa
                elif c >= 31 and r < 9:
                    dc = (172, 132, 222)     # Asia
                elif c >= 41 and r >= 12:
                    dc = (92, 202, 222)      # Oceania
                else:
                    dc = (196, 192, 182)
                D(cv, mx + c * cellw + cellw / 2, my + r * cellh + cellh / 2,
                  1.7, dc)
    for num, gc, gr in PINS:
        px = mx + gc * cellw + cellw / 2
        py = my + gr * cellh + cellh / 2
        D(cv, px, py, 4.5, RED)
        draw_text(cv, px, py + 2.2, str(num), 6, WHITE, spacing=0.04,
                  align="c")
    lx = 16
    codes = {"North America": "NA", "Europe": "EU", "Asia": "AS",
             "Africa": "AF", "Middle East": "ME", "Latin America": "LA",
             "Oceania": "OC"}
    for name, n in REGION_COUNTS:
        R(cv, lx, 936, 5, 5, REGION_COLORS[name])
        lx += 7
        lx += draw_text(cv, lx, 941, codes[name] + " " + str(n), 8.5,
                        GREY, spacing=0.04) + 6
    draw_bold(cv, 16, 952, "HOW SURE", 8.5, INK, spacing=0.04)
    draw_text(cv, 84, 952,
              "OFFICIAL the body itself \u00b7 CONFIRMED 2+ outlets", 8.5,
              GREY, spacing=0.04)
    draw_text(cv, 16, 962,
              "REPORTED one outlet \u00b7 CLAIM one side \u00b7 FORECAST expected",
              8.5, GREY, spacing=0.04)

    draw_bold(cv, 342, 844, "ALSO ON FRIDAY 27 NOVEMBER \u2014 24 MORE DATED STORIES",
              10, INK, spacing=0.05)
    for k, (num, text, src) in enumerate(BRIEFS):
        col, row = divmod(k, 12)
        bx = 342 + col * 334
        by = 854 + row * 10.2
        draw_bold(cv, bx, by, str(num), 8, RED, spacing=0.04)
        draw_text(cv, bx + 14, by, text + " (" + src + ")", 8, INK,
                  spacing=0.04)

    # ---- date check
    frame(cv, 16, 972, 976, 26, RED, t=1.5)
    draw_bold(cv, 24, 983, "DATE CHECK", 9, RED, spacing=0.05)
    draw_text(cv, 110, 983,
              "Left out as other days\u2019 news: GTA VI $3.79bn sales \u2014 20 Nov \u00b7 "
              "SpaceX Starmind \u2014 25 Nov \u00b7 Trump tariffs \u2014 25 Nov \u00b7 "
              "Kuwait attack \u2014 26 Nov", 8.5, INK, spacing=0.04)
    draw_text(cv, 24, 993,
              "Bangkok blast \u2014 26 Nov \u00b7 UK migration 77,000 \u2014 26 Nov \u00b7 "
              "Babcock deal \u2014 26 Nov \u00b7 Thanksgiving storm \u2014 26 Nov \u00b7 "
              "Chess Game 3 \u2014 26 Nov \u00b7 Depardieu trial \u2014 26 Nov",
              8.5, INK, spacing=0.04)

    # ---- footer
    draw_text(cv, 512, 1006,
              "Every story happened or was first reported on Friday 27 November 2026. "
              "Claims are attributed. No speculation shown as fact.", 8.5,
              GREY, spacing=0.04, align="c")
    draw_text(cv, 512, 1015,
              "Sources: Reuters, AP, BBC, INSEE, NZ Electoral Commission, FAO/WFP, "
              "CPTPP, Ukrinform, Al Jazeera, Dawn, BAE Systems, CENTCOM, Statistics Canada.",
              8.5, GREY, spacing=0.04, align="c")
    return cv


def main():
    cv = build()
    small = downscale2(cv.px, W, H)
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, "entry.png")
    n = write_png(path, PAGE, PAGE, small)
    digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
    print("wrote %s (%d bytes) sha256=%s" % (path, n, digest))
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""One-off: turn the label letters of Gillius ADF No2 Cond into SWF glyph shapes.

Writes tools/label_glyphs.json, which patch_swf.py reads, so building the SWFs
does not need fontTools. Run again only to change the label's letters:

    python3 -m venv /tmp/ft && /tmp/ft/bin/pip install fonttools
    /tmp/ft/bin/python tools/make_label_font.py
"""
import json
import os

from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.recordingPen import RecordingPen
from fontTools.ttLib import TTFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONT = os.path.join(HERE, "fonts", "GilliusADFNo2Cond-Regular.otf")
CHARS = "".join(sorted(set("Classic Mode" + "QoL Mode")))
EM = 1024 * 20  # DefineFont3 em square
# The original label font, Gill Sans MT Condensed, is narrower: "Beta" is 1.26 em
# there (its DefineText advances) and 1.739 em in Gillius. Squash to match.
X_SCALE = 1.26 / 1.739


class Bits:
    def __init__(self):
        self.bits = []

    def u(self, v, n):
        self.bits += [(v >> (n - 1 - i)) & 1 for i in range(n)]

    def s(self, v, n):
        self.u(v & ((1 << n) - 1), n)

    def data(self):
        b = self.bits + [0] * (-len(self.bits) % 8)
        return bytes(int("".join(map(str, b[i:i + 8])), 2) for i in range(0, len(b), 8))


def nbits(*vals):
    return max(max(abs(v) for v in vals).bit_length() + 1, 2)


def shape(ops, k):
    """RecordingPen ops (quadratic) -> SWF SHAPE: one fill (fillStyle0), no lines."""
    w = Bits()
    w.u(1, 4), w.u(0, 4)  # NumFillBits, NumLineBits
    pos = (0, 0)
    first = True
    pt = lambda p: (round(p[0] * k * X_SCALE), round(-p[1] * k))  # y down

    def line(to):
        nonlocal pos
        dx, dy = to[0] - pos[0], to[1] - pos[1]
        if dx or dy:
            n = nbits(dx, dy)
            w.u(1, 1), w.u(1, 1), w.u(n - 2, 4), w.u(1, 1), w.s(dx, n), w.s(dy, n)
        pos = to

    def curve(c, to):
        nonlocal pos
        v = (c[0] - pos[0], c[1] - pos[1], to[0] - c[0], to[1] - c[1])
        n = nbits(*v)
        w.u(1, 1), w.u(0, 1), w.u(n - 2, 4)
        for x in v:
            w.s(x, n)
        pos = to

    start = None
    for op, args in ops:
        if op == "moveTo":
            p = pt(args[0])
            w.u(0, 4), w.u(1 if first else 0, 1), w.u(1, 1)  # TypeFlag NewStyles LineStyle FillStyle1, FillStyle0, MoveTo
            n = nbits(*p)
            w.u(n, 5), w.s(p[0], n), w.s(p[1], n)
            if first:
                w.u(1, 1)
            first, pos, start = False, p, p
        elif op == "lineTo":
            line(pt(args[0]))
        elif op == "qCurveTo":
            pts = [pt(a) for a in args]
            offs, end = pts[:-1], pts[-1]
            for i, c in enumerate(offs):
                to = end if i == len(offs) - 1 else ((c[0] + offs[i + 1][0]) // 2, (c[1] + offs[i + 1][1]) // 2)
                curve(c, to)
        elif op in ("closePath", "endPath"):
            line(start)
    w.u(0, 6)
    return w.data()


def main():
    f = TTFont(FONT)
    upm = f["head"].unitsPerEm
    gs = f.getGlyphSet()
    cmap = f.getBestCmap()
    out = {"name": f["name"].getDebugName(4), "upm": upm, "glyphs": {}}
    for ch in CHARS:
        g = cmap[ord(ch)]
        rec = RecordingPen()
        gs[g].draw(Cu2QuPen(rec, max_err=upm / 1000, reverse_direction=False))
        out["glyphs"][ch] = {"advance": round(gs[g].width * X_SCALE, 2), "shape": shape(rec.value, EM / upm).hex()}
    json.dump(out, open(os.path.join(HERE, "label_glyphs.json"), "w"), indent=1)
    print(len(CHARS), "glyphs")


main()

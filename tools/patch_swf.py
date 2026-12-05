"""Apply AniMachine fixes to the original SWF.

usage: python3 -I tools/patch_swf.py original.swf patched.swf            (Updated build)
       python3 -I tools/patch_swf.py --classic original.swf classic.swf  (Classic build)
       python3 -I tools/patch_swf.py --retro original.swf retro.swf      (Retro build)

Retro:   only the two fixes the editor needs to work at all (export button and
         export window). Original drawn cursor, 145 x 100 GIFs.
Classic: Retro + system cursors (no drawn cursor, no hand over big areas) and
         faster GIF export. Still 145 x 100 GIFs, no extra tools.
Updated: everything (bigger GIFs, extra tools, rotated selection box).
The "Beta 0.700" label shows in Retro only; Classic says "Classic Mode", Updated "QoL Mode".

Each patch replaces an exact byte sequence inside the decompressed SWF with
another of the same length, so no offsets or tag lengths change. A patch
that does not match exactly once aborts the whole run.
"""
import json, os, struct, sys, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import avm1  # noqa: E402
import inject_cursor  # noqa: E402
import inject_extras  # noqa: E402
import inject_selbox  # noqa: E402
import inject_sound  # noqa: E402
import inject_rotate  # noqa: E402
import inject_autosave  # noqa: E402

# Width of exported GIFs in pixels (the editor's own default was 145).
GIF_WIDTH = inject_cursor.GIF_WIDTH
GIF_HEIGHT = GIF_WIDTH * 700 // 900  # the editor's document is 900 x 700

PATCHES = [
    (
        "Export button: call Main.showExportWindow() instead of the never-created exportWindow.Show",
        # push 'callback', r1, 'exportWindow'; getMember; push 'Show'; getMember
        bytes.fromhex("96 0600 0824 0401 0817 4E 96 0200 081B 4E".replace(" ", "")),
        # push 'callback', r1, 'showExportWindow'; getMember; push 'Show'; pop
        bytes.fromhex("96 0600 0824 0401 0816 4E 96 0200 081B 17".replace(" ", "")),
    ),
    (
        "Export window: find _root.popupContainer when opening, not at class load (it didn't exist yet)",
        # push 3, 'ExportWindow'; getVar; push 'CONTAINER'; getMember; push 'attachMovie'; callMethod
        bytes.fromhex("96 0700 0703000000 0801 1C 96 0200 0819 4E 96 0200 081A 52".replace(" ", "")),
        # push 3, '_root'; getVar; push 'popupContainer'; getMember; push 'attachMovie'; callMethod
        bytes.fromhex("96 0700 0703000000 089A 1C 96 0200 089B 4E 96 0200 081A 52".replace(" ", "")),
    ),
    (
        "GIF export: capture frames at GIF_WIDTH x GIF_HEIGHT instead of 145 x 100 (export preview stays small)",
        # push r1, 'currentImage', 100, 145, 2, r1, 'currentImageNum'
        bytes.fromhex("0401 0836 0764000000 0791000000 0702000000 0401 0848".replace(" ", "")),
        bytes.fromhex("0401 0836".replace(" ", "")) + b"\x07" + GIF_HEIGHT.to_bytes(4, "little")
        + b"\x07" + GIF_WIDTH.to_bytes(4, "little")
        + bytes.fromhex("0702000000 0401 0848".replace(" ", "")),
    ),
    (
        "Cursor: keep the system cursor (Mouse.show instead of Mouse.hide) and don't attach the drawn cursor",
        # SuperMouse.Show: Mouse.hide(); removeMovieClip(this.g); this.g = mouseContainer.attachMovie(_libName, 'mouse', 0)
        bytes.fromhex("0813 1C 96 0200 081B 52 17 96 0400 0401 0815 4E 25"
                      " 96 1A00 0401 0815 060000000000000000 081C 0403 0703000000 0402 081D 4E 96 0200 081E 52".replace(" ", "")),
        # Mouse.show(); ...; this.g = mouseContainer.attachMovie('hide', ...) -> no such symbol, so undefined
        bytes.fromhex("0813 1C 96 0200 0821 52 17 96 0400 0401 0815 4E 25"
                      " 96 1A00 0401 0815 060000000000000000 081C 081B 0703000000 0402 081D 4E 96 0200 081E 52".replace(" ", "")),
    ),
]

# The "Beta 0.700" label (right of the editor) is two static texts placed on the
# main timeline: "Beta" (char 453, depth 397) and "0.700" (char 454, depth 398).
# Their embedded font (Gill Sans MT Condensed) only has those letters, so Classic
# and Updated point the two placements at new static texts: one line, and an
# empty one. The letters come from Gillius ADF No2 Cond, a free Gill Sans
# look-alike (tools/fonts/), embedded as glyph shapes in a DefineFont3, as the
# original does; tools/make_label_font.py made tools/label_glyphs.json from it.
LABEL_IDS = (2000, 2001)
LABEL_FONT_ID = 2002
LABEL_TEXT = {"classic": "Classic Mode", "updated": "QoL Mode"}
# Stage geometry of the "Beta" placement the text inherits, and the look wanted.
BETA_X, BETA_Y, BETA_SCALE = 620.75, 425.6, 0.5071258544921875
LABEL_SIZE = 15.2        # stage px em, as "Beta"
LABEL_CENTRE = 637       # stage x: middle of the panel space left of its curved edge
LABEL_BASELINE = 446     # stage y: the middle of the old two lines
LABEL_BOLD = 0.04        # em: the text is drawn twice this far apart, as Gill Sans MT Condensed is heavier
LABEL_COLOUR = (0x00, 0x00, 0x00)
GLYPHS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "label_glyphs.json")))


def _rect(xmin, xmax, ymin, ymax):
    vals = (xmin, xmax, ymin, ymax)
    n = max(v.bit_length() for v in vals) + 1
    bits = f"{n:05b}" + "".join(format(v & ((1 << n) - 1), f"0{n}b") for v in vals)
    bits += "0" * (-len(bits) % 8)
    return bytes(int(bits[i:i + 8], 2) for i in range(0, len(bits), 8))


def _local_twips(stage_px, origin=0.0):
    return round((stage_px - origin) / BETA_SCALE * 20)


def _tag(code, body):
    return struct.pack("<HI", (code << 6) | 0x3F, len(body)) + body


def _font_tag():
    """DefineFont3 with the label letters (no layout: DefineText gives advances)."""
    chars = list(GLYPHS["glyphs"])
    shapes = [bytes.fromhex(GLYPHS["glyphs"][c]["shape"]) for c in chars]
    wide = 2 * (len(chars) + 1) + sum(map(len, shapes)) > 0xFFFF
    fmt, size = ("<I", 4) if wide else ("<H", 2)
    offs, at = [], size * (len(chars) + 1)
    for sh in shapes:
        offs.append(at)
        at += len(sh)
    name = GLYPHS["name"].encode() + b"\x00"
    body = struct.pack("<HBB", LABEL_FONT_ID, 0x04 | (0x08 if wide else 0), 1) + bytes([len(name)]) + name
    body += struct.pack("<H", len(chars)) + b"".join(struct.pack(fmt, o) for o in offs + [at])
    body += b"".join(shapes) + b"".join(struct.pack("<H", ord(c)) for c in chars)
    return _tag(75, body)


def _text(cid, text):
    """DefineText: one line, centred on LABEL_CENTRE, in the label font."""
    chars = list(GLYPHS["glyphs"])
    height = _local_twips(LABEL_SIZE)
    advs = [round(GLYPHS["glyphs"][c]["advance"] / GLYPHS["upm"] * height) for c in text]
    x0 = _local_twips(LABEL_CENTRE, BETA_X) - sum(advs) // 2
    y = _local_twips(LABEL_BASELINE, BETA_Y)
    body = struct.pack("<H", cid) + _rect(x0, x0 + max(sum(advs) + round(LABEL_BOLD * height), 1), y - height, y + height // 4) + b"\x00"
    gbits, abits = max(len(chars).bit_length(), 1), max(advs + [1]).bit_length() + 1
    body += bytes([gbits, abits])
    if text:
        body += bytes([0x8F]) + struct.pack("<H", LABEL_FONT_ID) + bytes(LABEL_COLOUR)
        body += struct.pack("<hhHB", x0, y, height, len(text))
        bits = "".join(format(chars.index(c), f"0{gbits}b") + format(a, f"0{abits}b") for c, a in zip(text, advs))
        bits += "0" * (-len(bits) % 8)
        glyphs = bytes(int(bits[i:i + 8], 2) for i in range(0, len(bits), 8))
        body += glyphs + bytes([0x81]) + struct.pack("<hB", x0 + round(LABEL_BOLD * height), len(text)) + glyphs
    return _tag(11, body + b"\x00")


def label_patches():
    return [
        ("Label: 'Beta' placement shows the new mode text",
         bytes.fromhex("8f06068d01c501"), bytes.fromhex("8f06068d01") + struct.pack("<H", LABEL_IDS[0])),
        ("Label: '0.700' placement shows an empty field",
         bytes.fromhex("8f06068e01c601"), bytes.fromhex("8f06068e01") + struct.pack("<H", LABEL_IDS[1])),
    ]


# Which patches (by index into PATCHES) and injected code each build gets.
BUILDS = {
    "retro": ([0, 1], lambda: inject_sound.PROGRAM),
    "classic": ([0, 1, 3], lambda: inject_cursor.CURSOR + inject_sound.PROGRAM + inject_autosave.PROGRAM),
    "updated": ([0, 1, 2, 3], lambda: inject_cursor.PROGRAM + inject_extras.PROGRAM + inject_selbox.PROGRAM
                + inject_rotate.PROGRAM + inject_sound.PROGRAM + inject_autosave.PROGRAM),
}


def main(src, dst, build="updated"):
    which, code = BUILDS[build]
    raw = open(src, "rb").read()
    if raw[:3] != b"CWS":
        sys.exit("expected a zlib-compressed SWF (CWS)")
    body = bytearray(raw[:8] + zlib.decompress(raw[8:]))
    patches = [PATCHES[i] for i in which] + (label_patches() if build in LABEL_TEXT else [])
    if build in LABEL_TEXT:  # define the new texts just before the label is placed
        body = avm1.insert_before_tag(
            body, lambda code, data: code == 26 and data[:3] == bytes.fromhex("068d01"),
            _font_tag() + _text(LABEL_IDS[0], LABEL_TEXT[build]) + _text(LABEL_IDS[1], ""))
    for name, old, new in patches:
        assert len(old) == len(new), name
        n = body.count(old)
        if n != 1:
            sys.exit(f"patch '{name}': expected 1 match, found {n}")
        i = body.find(old)
        body[i:i + len(old)] = new
        print("applied:", name)
    if code is None:
        open(dst, "wb").write(bytes(body[:8]) + zlib.compress(bytes(body[8:]), 9))
        return
    # Inject new AS2 code just before the frame script that starts the editor.
    body = avm1.insert_before_tag(
        body, lambda code, data: code == 12 and b"animationId" in data,
        avm1.do_action_tag(code()))
    print("injected:", {"retro": "sound picker", "classic": "system cursors, sound picker, autosave"}.get(
        build, "system cursors, editor extras, sound picker, autosave"))
    open(dst, "wb").write(bytes(body[:8]) + zlib.compress(bytes(body[8:]), 9))

if __name__ == "__main__":
    args = sys.argv[1:]
    build = "updated"
    if args and args[0] in ("--classic", "--retro"):
        build = args.pop(0)[2:]
    main(*args, build=build)

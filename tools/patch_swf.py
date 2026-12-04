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
import os, struct, sys, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import avm1  # noqa: E402
import inject_cursor  # noqa: E402
import inject_extras  # noqa: E402
import inject_selbox  # noqa: E402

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
# Their embedded font only has those letters, so Classic and Updated point the two
# placements at new text fields instead: one line of text, and an empty one.
LABEL_IDS = (2000, 2001)
LABEL_TEXT = {"classic": "Classic Mode", "updated": "QoL Mode"}


def _rect(xmin, xmax, ymin, ymax):
    vals = (xmin, xmax, ymin, ymax)
    n = max(v.bit_length() for v in vals) + 1
    bits = f"{n:05b}" + "".join(format(v & ((1 << n) - 1), f"0{n}b") for v in vals)
    bits += "0" * (-len(bits) % 8)
    return bytes(int(bits[i:i + 8], 2) for i in range(0, len(bits), 8))


def _edit_text(cid, text):
    """DefineEditText: read-only, not selectable, device font, dark grey, one centred line.
    It sits under the "Beta" placement (x 620.75, scale 0.507 on stage), so the box
    spans stage x 610..678 (the space left of the panel's curved edge) and
    355 twips is about 9 px on stage."""
    body = struct.pack("<H", cid) + _rect(-424, 2258, 320, 900)
    body += bytes([0x80 | 0x08 | 0x04 | 0x01, 0x10 | 0x20])  # HasText ReadOnly HasTextColor HasFont / NoSelect HasLayout
    body += struct.pack("<HH", 452, 355) + bytes([0x22, 0x22, 0x22, 0xFF])
    body += struct.pack("<BHHHh", 2, 0, 0, 0, 0)  # centred, no margins
    body += b"\x00" + text.encode() + b"\x00"  # no variable name, initial text
    return struct.pack("<HI", (37 << 6) | 0x3F, len(body)) + body


def label_patches():
    return [
        ("Label: 'Beta' placement shows the new mode text",
         bytes.fromhex("8f06068d01c501"), bytes.fromhex("8f06068d01") + struct.pack("<H", LABEL_IDS[0])),
        ("Label: '0.700' placement shows an empty field",
         bytes.fromhex("8f06068e01c601"), bytes.fromhex("8f06068e01") + struct.pack("<H", LABEL_IDS[1])),
    ]


# Which patches (by index into PATCHES) and injected code each build gets.
BUILDS = {
    "retro": ([0, 1], None),
    "classic": ([0, 1, 3], lambda: inject_cursor.CURSOR),
    "updated": ([0, 1, 2, 3], lambda: inject_cursor.PROGRAM + inject_extras.PROGRAM + inject_selbox.PROGRAM),
}


def main(src, dst, build="updated"):
    which, code = BUILDS[build]
    raw = open(src, "rb").read()
    if raw[:3] != b"CWS":
        sys.exit("expected a zlib-compressed SWF (CWS)")
    body = bytearray(raw[:8] + zlib.decompress(raw[8:]))
    patches = [PATCHES[i] for i in which] + (label_patches() if build in LABEL_TEXT else [])
    if build in LABEL_TEXT:  # define the new text fields just before the label is placed
        body = avm1.insert_before_tag(
            body, lambda code, data: code == 26 and data[:3] == bytes.fromhex("068d01"),
            _edit_text(LABEL_IDS[0], LABEL_TEXT[build]) + _edit_text(LABEL_IDS[1], ""))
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
    print("injected:", "system cursors" if build == "classic" else "system cursors and editor extras")
    open(dst, "wb").write(bytes(body[:8]) + zlib.compress(bytes(body[8:]), 9))

if __name__ == "__main__":
    args = sys.argv[1:]
    build = "updated"
    if args and args[0] in ("--classic", "--retro"):
        build = args.pop(0)[2:]
    main(*args, build=build)

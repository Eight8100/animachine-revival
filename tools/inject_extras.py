"""AS2 code injected into the Updated build only: page-callable editor commands.

Each command becomes an ExternalInterface callback on the player element, so
site/updated.js can call e.g. player.amSelectAll(). They all act on the
editor's Main.instance through methods the editor already has.
"""
from avm1 import UNDEF
from inject_cursor import var, member
from inject_selbox import get, mcall


def main_inst():
    return member(member(var("_global"), "Main"), "instance")


def call(obj_prog, method, args=()):
    """obj.method(args...) with the result dropped. args: list of programs."""
    out = []
    for a in reversed(args):
        out += a
    return out + [("push", len(args))] + obj_prog + [("push", method), "callMethod", "pop"]


def callback(name, params, body):
    ei = member(member(var("flash"), "external"), "ExternalInterface")
    return [("func", params, body), ("push", None), ("push", name), ("push", 3), *ei,
            ("push", "addCallback"), "callMethod", "pop"]


M = main_inst()


def key_down(code):
    return mcall(get("Key"), "isDown", [[("push", code)]])


def alt_drag_duplicate():
    """Alt / Option (or Ctrl) + drag on the selection drops a copy and drags it.
    The editor has this for Ctrl in TransformTool.handleFramePress, but nothing
    calls that: pressing the selection box goes straight to startMove. So wrap
    startMove. Pasting re-enters startMove through FakePress, so a flag makes
    it paste once and then drag the copy."""
    proto = member(member(var("_global"), "TransformTool"), "prototype")
    this = get("this")
    return [
        *proto, ("push", "amStartMove"), *member(proto, "startMove"), "setMember",
        *proto, ("push", "startMove"),
        ("func", [], [
            *member(this, "amDup"), ("if", "move"),
            *key_down(18), *key_down(17), "or", *member(var("_global"), "amAlt"), "or", "not", ("if", "move"),
            *var("_global"), ("push", "amAlt"), ("push", False), "setMember",
            *this, ("push", "amDup"), ("push", True), "setMember",
            *mcall(member(member(this, "main"), "currentFrame"), "PasteShapes",
                   [mcall(member(this, "currentGroup"), "__get__Shapes")]), "pop",
            *mcall(this, "FakePress"), "pop",
            *this, ("push", "amDup"), ("push", False), "setMember",
            ("jump", "end"),
            ("label", "move"),
            *mcall(this, "amStartMove"), "pop",
            ("label", "end"),
        ]),
        "setMember",
    ]


def backspace_deletes():
    """The editor deletes shapes with Delete only; Mac keyboards' delete key is
    Backspace. Not while a text field (a name box, say) has focus."""
    return [
        ("push", "amKeys"), ("push", 0), ("push", "Object"), "new", "setVar",
        *get("amKeys"), ("push", "onKeyDown"),
        ("func", [], [
            *mcall(get("Key"), "getCode"), ("push", 8), "eq2", "not", ("if", "end"),
            *mcall(get("Selection"), "getFocus"), ("push", None), "eq2", "not", ("if", "end"),
            *mcall(member(M, "currentFrame"), "DeleteShapesInSelection"), "pop",
            ("label", "end"),
        ]),
        "setMember",
        *mcall(get("Key"), "addListener", [get("amKeys")]), "pop",
    ]

PROGRAM = [
    # Ctrl+A: select every shape in the current frame
    *callback("amSelectAll", [], call(member(M, "currentFrame"), "SelectAll")
              + call(member(M, "currentFrame"), "DrawAndShowTransTool", [[("push", UNDEF)]])),
    # Ctrl+D: duplicate the selection (copy + paste, the editor's own C / V)
    *callback("amDuplicate", [], call(M, "CopyShapes") + call(M, "PasteShapes")),
    # Restore zoom: back to 100 % and centred, then redraw the handles
    *callback("amZoomReset", [], call(member(M, "screen"), "ResetDoc") + call(M, "postZoom")),
    # Set the colour from a number (0xRRGGBB): update the picker, then colour the selection
    *callback("amSetColor", ["c"], call(member(M, "simpleColorPicker"), "SetCurrentColor", [var("c")])
              + call(M, "SetColor", [var("c")])),
    # Current colour, so the page can show it as hex
    *callback("amGetColor", [], [*member(M, "currentColor"), "return"]),
    # For tests: "frames,shapes in this frame,zoom %"
    *callback("amInfo", [], [*member(member(M, "frames"), "length"), ("push", ","), "add2",
                             *member(member(member(M, "currentFrame"), "content"), "length"), "add2",
                             ("push", ","), "add2", *member(member(M, "screen"), "Zoom"), "add2", "return"]),
    # The page reports whether Alt / Option was held for each mouse press
    # (Ruffle doesn't always get the Alt key itself, e.g. Option on a Mac).
    *callback("amAltDown", ["a"], [*var("_global"), ("push", "amAlt"), *var("a"), "setMember"]),
    *alt_drag_duplicate(),
    *backspace_deletes(),
    ("push", "[AniMachine] updated-mode commands ready"), "trace",
]

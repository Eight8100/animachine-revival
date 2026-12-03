"""AS2 code injected into the Updated build only: page-callable editor commands.

Each command becomes an ExternalInterface callback on the player element, so
site/updated.js can call e.g. player.amSelectAll(). They all act on the
editor's Main.instance through methods the editor already has.
"""
from avm1 import UNDEF
from inject_cursor import var, member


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

PROGRAM = [
    # Ctrl+A: select every shape in the current frame
    *callback("amSelectAll", [], call(member(M, "currentFrame"), "SelectAll")
              + call(member(M, "currentFrame"), "DrawAndShowTransTool", [[("push", UNDEF)]])),
    # Ctrl+D: duplicate the selection (copy + paste, the editor's own C / V)
    *callback("amDuplicate", [], call(M, "CopyShapes") + call(M, "PasteShapes")),
    # Restore zoom: back to 100 % and centred, then redraw the handles
    *callback("amZoomReset", [], call(member(M, "screen"), "ResetDoc") + call(M, "postZoom")),
    # Add one frame after the current one (the editor's Insert)
    *callback("amInsertFrame", [], call(M, "InsertFrame")),
    # Set the colour from a number (0xRRGGBB): update the picker, then colour the selection
    *callback("amSetColor", ["c"], call(member(M, "simpleColorPicker"), "SetCurrentColor", [var("c")])
              + call(M, "SetColor", [var("c")])),
    # Current colour, so the page can show it as hex
    *callback("amGetColor", [], [*member(M, "currentColor"), "return"]),
    # For tests: "frames,shapes in this frame,zoom %"
    *callback("amInfo", [], [*member(member(M, "frames"), "length"), ("push", ","), "add2",
                             *member(member(member(M, "currentFrame"), "content"), "length"), "add2",
                             ("push", ","), "add2", *member(member(M, "screen"), "Zoom"), "add2", "return"]),
    ("push", "[AniMachine] updated-mode commands ready"), "trace",
]

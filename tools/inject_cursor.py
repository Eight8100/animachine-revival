"""AS2 code injected into AniMachine: proper system cursors, faster GIF export.

* SuperMouse (the app's cursor manager) no longer draws a cursor: each
  cursor change is forwarded to the page as amCursor(name) / amCursorRot(deg),
  and the page shows a matching CSS cursor.
* Large clips with mouse handlers (canvas, panels, dialog backdrops) stop
  showing the hand; small ones (buttons) keep it. Re-checked once a second (only large clips are walked into)
  because windows and shapes come and go.
"""
from avm1 import UNDEF  # noqa: F401  (handy when editing)

BIG_W, BIG_H = 160, 110  # stage pixels; anything larger is "background"
GIF_WIDTH = 435  # exported GIF width in pixels (the editor's own was 145)


def var(name):
    return [("push", name), "getVar"]


def member(obj_prog, name):
    return obj_prog + [("push", name), "getMember"]


def ei_call(fn, arg_prog):
    # flash.external.ExternalInterface.call(fn, arg)
    ei = member(member(var("flash"), "external"), "ExternalInterface")
    return arg_prog + [("push", fn), ("push", 2)] + ei + [("push", "call"), "callMethod", "pop"]


def set_proto(method, params, body):
    return var("amSM") + [("push", method), ("func", params, body), "setMember"]


def amfix_body():
    c = var("c")
    b = var("b")
    width = member(b, "xMax") + member(b, "xMin") + ["sub", ("push", BIG_W), "gt"]
    height = member(b, "yMax") + member(b, "yMin") + ["sub", ("push", BIG_H), "gt"]
    return [
        ("push", "mc"), "getVar", "enumerate2",
        ("label", "loop"),
        ("storeReg", 0), ("push", None), "eq2", ("if", "end"),
        ("push", "c"), ("push", "mc"), "getVar", ("push", ("reg", 0)), "getMember", "defLocal",
        *c, "typeof", ("push", "movieclip"), "eq2", "not", ("if", "loop"),
        *member(c, "_parent"), *var("mc"), "eq2", "not", ("if", "loop"),
        ("push", "b"), *var("_root"), ("push", 1), *c, ("push", "getBounds"), "callMethod", "defLocal",
        *width, *height, "or", "not", ("if", "loop"),
        # big clip: no hand, and look inside it (children of small clips are small too)
        *c, ("push", "useHandCursor"), ("push", False), "setMember",
        *c, ("push", 1), ("push", "amFix"), "callFunc", "pop",
        ("jump", "loop"),
        ("label", "end"),
    ]


def handle_angle():
    """If the cursor is a resize one, send the pointer's angle from the selection centre."""
    fb = var("fb")
    centre = lambda lo, hi: member(fb, lo) + member(fb, hi) + ["add2", ("push", 2), "div"]
    return [
        *var("n"), ("push", "scaleRight"), "eq2", *var("n"), ("push", "skew"), "eq2", "or", "not", ("if", "noangle"),
        ("push", "fb"), *var("_root"), ("push", 1),
        *member(member(member(var("_global"), "TransformTool"), "instance"), "handleMC"),
        ("push", "frame"), "getMember", ("push", "getBounds"), "callMethod", "defLocal",
        # Math.atan2(dy, dx) * 180/PI  -> args pushed in reverse: dx, dy
        *member(var("_root"), "_xmouse"), *centre("xMin", "xMax"), "sub",
        *member(var("_root"), "_ymouse"), *centre("yMin", "yMax"), "sub",
        ("push", 2), *var("Math"), ("push", "atan2"), "callMethod",
        ("push", 57.29577951308232), "mul",
        ("storeReg", 1), "pop",
        *ei_call("amCursorRot", [("push", ("reg", 1))]),
        ("label", "noangle"),
    ]


def export_without_lzw():
    """ExportWindow.compressImage: skip the slow AS2 LZW pass and tag the frame
    with its real size ("WxH:" + RLE data); the page decodes it (site/shim.js)."""
    img = member(var("this"), "currentImage")
    return [
        *member(var("_global"), "ExportWindow"), ("push", "prototype"), "getMember",
        ("push", "compressImage"),
        ("func", [], [
            *var("this"), ("push", "imageData"),
            *member(img, "width"), ("push", "x"), "add2", *member(img, "height"), "add2",
            ("push", ":"), "add2", *member(var("this"), "imageData"), "add2",
            "setMember",
            *var("this"), ("push", "state"), *member(member(var("_global"), "ExportWindow"), "STATE_COMPRESS_DONE"),
            "setMember",
        ]),
        "setMember",
    ]


def export_preview_scale():
    """The export dialog shows each captured frame in a 145 x 100 box; keep it that size."""
    proto = member(member(var("_global"), "ExportWindow"), "prototype")
    box = member(member(var("this"), "g"), "imageContainer")
    pct = 100.0 * min(145 / GIF_WIDTH, 100 / (GIF_WIDTH * 700 // 900))
    return [
        *proto, ("push", "amStartProcess"), *member(proto, "startProcess"), "setMember",
        *proto, ("push", "startProcess"),
        ("func", [], [
            ("push", 0), *var("this"), ("push", "amStartProcess"), "callMethod", "pop",
            *box, ("push", "_xscale"), ("push", pct), "setMember",
            *box, ("push", "_yscale"), ("push", pct), "setMember",
        ]),
        "setMember",
    ]


# Classic build: system cursors, no hand on big areas, faster export (GIF size unchanged).
CURSOR = [
    ("push", "amSM"), *member(member(var("_global"), "SuperMouse"), "prototype"), "setVar",
    *set_proto("Show", ["n"], [
        *var("this"), ("push", "currentCrsr"), *var("n"), "setMember",
        *handle_angle(),
        *ei_call("amCursor", var("n")),
    ]),
    *set_proto("Hide", [], ei_call("amCursor", [("push", "select")])),
    *set_proto("Rotate", ["r"], ei_call("amCursorRot", var("r"))),
    *set_proto("mouseMoved", [], []),
    *var("_global"), ("push", "amFix"), ("func", ["mc"], amfix_body()), "setMember",
    *var("_root"), ("push", 1), ("push", "amFix"), "callFunc", "pop",
    *var("_root"), ("push", 1000), *var("amFix"), ("push", 3), ("push", "setInterval"), "callFunc", "pop",
    *export_without_lzw(),
    ("push", "[AniMachine] cursor injection: SuperMouse "), *var("amSM"), "typeof", "add2", "trace",
]

# Updated build: the same, plus a fixed-size preview for the bigger GIF frames.
PROGRAM = CURSOR + export_preview_scale()

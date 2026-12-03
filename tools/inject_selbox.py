"""Updated build: the selection box follows the shapes' rotation.

The editor's TransformTool already handles a rotated box (after you rotate
with the handles, scaling follows the rotated axes), but Draw() rebuilds it
axis-aligned every time a selection is made, so scaling a rotated shape skews
it. This wraps Draw(): when every selected shape has the same orientation
(modulo 90 degrees), the box is rebuilt around them in that orientation.

    TT.amDraw = TT.Draw;
    TT.Draw = function (g, i) {
      this.amDraw(g, i);
      if (this.handleMC == undefined || this.shapes.length == 0) return;
      var t = atan2(movies[0] matrix b, a);   if |sin 2t| ~ 0 (axis-aligned already) -> return
      for each movie: if |sin(2 * (its angle - t))| > 0.02 -> return   // mixed rotations
          for each corner of mc.getBounds(mc): to global, then to (u, v) rotated by -t; track min/max
      handleMC._rotation = t; place it at the (u0, v0) corner; frame size = far corner in handleMC coords
      no custom pivot -> pivot to the box centre
      this.frameToHandles();
    }
"""
from inject_cursor import var, member

BIG = 1e9


def get(name):
    return [("push", name), "getVar"]


def let(name, prog):
    return [("push", name), *prog, "defLocal"]


def assign(name, prog):
    return [("push", name), *prog, "setVar"]


def mcall(obj, method, args=()):
    """obj.method(args) -> value left on the stack."""
    out = []
    for a in reversed(args):
        out += a
    return out + [("push", len(args))] + obj + [("push", method), "callMethod"]


def math(fn, *args):
    return mcall(get("Math"), fn, list(args))


def num(v):
    return [("push", float(v))]


def setm(obj, name, prog):
    return obj + [("push", name), *prog, "setMember"]


def add(a, b):
    return a + b + ["add2"]


def sub(a, b):
    return a + b + ["sub"]


def mul(a, b):
    return a + b + ["mul"]


def point(x, y):
    return [("push", "x"), *x, ("push", "y"), *y, ("push", 2), "initObject"]


THIS = get("this")
HMC = member(THIS, "handleMC")


def angle_of(mc):
    m = member(member(mc, "transform"), "matrix")
    return math("atan2", member(m, "b"), member(m, "a"))


def corner(cx, cy):
    """Corner of the current shape's local bounds -> track (u, v) min/max."""
    b = get("b")
    p = get("p")
    u = add(mul(member(p, "x"), get("cs")), mul(member(p, "y"), get("sn")))
    v = sub(mul(member(p, "y"), get("cs")), mul(member(p, "x"), get("sn")))
    out = assign("p", point(member(b, cx), member(b, cy)))
    out += mcall(get("mc"), "localToGlobal", [p]) + ["pop"]
    out += assign("u", u) + assign("v", v)
    for name, val, fn in (("u0", "u", "min"), ("u1", "u", "max"), ("v0", "v", "min"), ("v1", "v", "max")):
        out += assign(name, math(fn, get(name), get(val)))
    return out


def unrotate(u, v):
    """(u, v) in the box frame -> global point object."""
    return point(sub(mul(u, get("cs")), mul(v, get("sn"))), add(mul(u, get("sn")), mul(v, get("cs"))))


BODY = [
    # this.amDraw(g, i)
    *mcall(THIS, "amDraw", [get("g"), get("i")]), "pop",
    *HMC, ("push", None), "eq2", ("if", "end"),
    *member(member(THIS, "shapes"), "length"), ("push", 0), "eq2", ("if", "end"),
    *let("mv", member(THIS, "movies")),
    *let("t", angle_of(member(get("mv"), "0"))),
    # already (nearly) axis-aligned: leave the editor's box alone
    *math("abs", math("sin", mul(num(2), get("t")))), *num(0.002), "lt", ("if", "end"),
    *let("cs", math("cos", get("t"))), *let("sn", math("sin", get("t"))),
    *let("u0", num(BIG)), *let("v0", num(BIG)), *let("u1", num(-BIG)), *let("v1", num(-BIG)),
    *let("k", num(0)), *let("mc", [("push", None)]), *let("b", [("push", None)]),
    *let("p", [("push", None)]), *let("u", num(0)), *let("v", num(0)),
    ("label", "loop"),
    *get("k"), *member(get("mv"), "length"), "lt", "not", ("if", "done"),
    *assign("mc", get("mv") + get("k") + ["getMember"]),
    # different orientation (other than 90-degree turns): keep the editor's box
    *math("abs", math("sin", mul(num(2), sub(angle_of(get("mc")), get("t"))))), *num(0.02), "gt", ("if", "end"),
    *assign("b", mcall(get("mc"), "getBounds", [get("mc")])),
    *corner("xMin", "yMin"), *corner("xMax", "yMin"), *corner("xMin", "yMax"), *corner("xMax", "yMax"),
    *assign("k", add(get("k"), num(1))),
    ("jump", "loop"),
    ("label", "done"),
    # rotate and place the box
    *setm(HMC, "_rotation", mul(get("t"), num(57.29577951308232))),
    *let("q", unrotate(get("u0"), get("v0"))),
    *mcall(member(HMC, "_parent"), "globalToLocal", [get("q")]), "pop",
    *setm(HMC, "_x", member(get("q"), "x")),
    *setm(HMC, "_y", member(get("q"), "y")),
    *assign("q", unrotate(get("u1"), get("v1"))),
    *mcall(HMC, "globalToLocal", [get("q")]), "pop",
    *setm(member(HMC, "frame"), "_width", member(get("q"), "x")),
    *setm(member(HMC, "frame"), "_height", member(get("q"), "y")),
    # default pivot = box centre
    *mcall(member(THIS, "currentGroup"), "__get__PivotX"), ("push", None), "eq2", "not", ("if", "handles"),
    *assign("q", unrotate(mul(add(get("u0"), get("u1")), num(0.5)), mul(add(get("v0"), get("v1")), num(0.5)))),
    *mcall(member(HMC, "_parent"), "globalToLocal", [get("q")]), "pop",
    *setm(THIS, "pivotX", member(get("q"), "x")),
    *setm(THIS, "pivotY", member(get("q"), "y")),
    *setm(member(THIS, "pivotMC"), "_x", member(get("q"), "x")),
    *setm(member(THIS, "pivotMC"), "_y", member(get("q"), "y")),
    ("label", "handles"),
    *mcall(THIS, "frameToHandles"), "pop",
    ("label", "end"),
]

PROTO = member(member(var("_global"), "TransformTool"), "prototype")

PROGRAM = [
    *PROTO, ("push", "amDraw"), *member(PROTO, "Draw"), "setMember",
    *PROTO, ("push", "Draw"), ("func", ["g", "i"], BODY), "setMember",
]

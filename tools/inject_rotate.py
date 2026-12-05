"""Updated build: rotating a selection keeps its shapes together.

TransformTool rotates a little on every frame: it reads each shape's position
and matrix back, turns them by the angle since the last frame, and writes them
again. Positions are rounded to 1/20 px and matrices re-quantised on every
write, so over a long rotation (worst with the pivot far from the shapes,
where each step moves them furthest) the shapes drift apart.

Now each shape's position and matrix are remembered when the rotation starts,
and every frame they are set from that start state and the total angle, so
nothing builds up:

    TT.amStartRotation = TT.startRotation;
    TT.startRotation = function () {
      this.amStartRotation();
      this.amRot0 = [];
      for (k = 0; k < this.movies.length; k++) {
        mc = this.movies[k];  p = {x: mc._x, y: mc._y};  doc.localToGlobal(p);
        this.amRot0[k] = {m: mc.transform.matrix, x: p.x, y: p.y};
      }
    };
    TT.amRefreshAngle = TT.refreshAngle;
    TT.refreshAngle = function () {
      this.amRefreshAngle();               // the editor's own step (box, handles)
      a = this.lastMouse;                  // total angle since the start, degrees
      for each shape k with a start state s:
        q = this.rotate({_x: s.x, _y: s.y}, this.pivotMC, a);  doc.globalToLocal(q);
        m = s.m.clone();  r = new flash.geom.Matrix();  r.rotate(-a * PI / 180);  m.concat(r);
        this.movies[k].owner.Rotate(m, q.x, q.y);
    };
    stopRotation: forget the start state afterwards.
"""
from inject_cursor import var, member
from inject_selbox import get, let, assign, mcall, setm, add, mul, num, point

THIS = get("this")
TT = member(member(var("_global"), "TransformTool"), "prototype")
DOC = mcall(member(THIS, "screen"), "__get__Doc")


def obj(**fields):
    out = []
    for k, v in fields.items():
        out += [("push", k), *v]
    return out + [("push", len(fields)), "initObject"]


def wrap(name, saved, body):
    return [
        *TT, ("push", saved), *member(TT, name), "setMember",
        *TT, ("push", name), ("func", [], [*mcall(THIS, saved), "pop", *body]), "setMember",
    ]


START = [
    *setm(THIS, "amRot0", [("push", 0), ("push", "Array"), "new"]),
    *let("mv", member(THIS, "movies")),
    *let("doc", DOC),
    *let("k", num(0)), *let("mc", [("push", None)]), *let("p", [("push", None)]),
    ("label", "loop"),
    *get("k"), *member(get("mv"), "length"), "lt", "not", ("if", "done"),
    *assign("mc", get("mv") + get("k") + ["getMember"]),
    *assign("p", point(member(get("mc"), "_x"), member(get("mc"), "_y"))),
    *mcall(get("doc"), "localToGlobal", [get("p")]), "pop",
    *member(THIS, "amRot0"), *get("k"),
    *obj(m=member(member(get("mc"), "transform"), "matrix"), x=member(get("p"), "x"), y=member(get("p"), "y")),
    "setMember",
    *assign("k", add(get("k"), num(1))),
    ("jump", "loop"),
    ("label", "done"),
]

REFRESH = [
    *member(THIS, "amRot0"), ("push", None), "eq2", ("if", "end"),
    *let("a", member(THIS, "lastMouse")),
    *let("mv", member(THIS, "movies")),
    *let("doc", DOC),
    *let("k", num(0)), *let("s", [("push", None)]), *let("q", [("push", None)]),
    *let("m", [("push", None)]), *let("r", [("push", None)]),
    ("label", "loop"),
    *get("k"), *member(get("mv"), "length"), "lt", "not", ("if", "end"),
    *assign("s", member(THIS, "amRot0") + get("k") + ["getMember"]),
    *get("s"), ("push", None), "eq2", ("if", "next"),
    *assign("q", mcall(THIS, "rotate", [obj(_x=member(get("s"), "x"), _y=member(get("s"), "y")),
                                        member(THIS, "pivotMC"), get("a")])),
    *mcall(get("doc"), "globalToLocal", [get("q")]), "pop",
    *assign("m", mcall(member(get("s"), "m"), "clone")),
    *assign("r", [("push", 0), *member(var("flash"), "geom"), ("push", "Matrix"), "newMethod"]),
    *mcall(get("r"), "rotate", [mul(get("a"), num(-0.017453292519943295))]), "pop",
    *mcall(get("m"), "concat", [get("r")]), "pop",
    *mcall(member(get("mv") + get("k") + ["getMember"], "owner"), "Rotate",
           [get("m"), member(get("q"), "x"), member(get("q"), "y")]), "pop",
    ("label", "next"),
    *assign("k", add(get("k"), num(1))),
    ("jump", "loop"),
    ("label", "end"),
]

STOP = [*setm(THIS, "amRot0", [("push", None)])]

PROGRAM = (wrap("startRotation", "amStartRotation", START)
           + wrap("refreshAngle", "amRefreshAngle", REFRESH)
           + wrap("stopRotation", "amStopRotation", STOP))

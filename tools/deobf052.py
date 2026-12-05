"""Deobfuscate AniMachine v0.52beta (original/flash-2007.swf).

The obfuscator hides real AS2 in a state machine on a local variable "\\x01"
(see NOTES-0.52.md). Here each action block is run as a mixed program:

* junk runs concretely: the state variable, constants it compares and adds,
  and ifs whose condition is a known value;
* real instructions are recorded with their stack effect, on symbolic values;
  a real if (unknown condition) explores both sides.

A push item belongs to whoever consumes it: kept if a real instruction uses it.
The real instructions are then laid out again with fresh jumps, and the SWF is
rebuilt without the junk (and without the obfuscator's tag-253 filler).

usage: deobf052.py in.swf out.swf
"""
import struct
import sys
import zlib

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from as2dis_tables import NAMES  # noqa: E402

STATE = "\x01"
SYM = object()
ENUM = object()


class V:
    __slots__ = ("val", "kind", "orig")

    def __init__(self, val, kind, orig=()):
        self.val, self.kind, self.orig = val, kind, frozenset(orig)


class Node:
    def __init__(self, pc, op, raw, items=None):
        self.pc, self.op, self.raw = pc, op, raw
        self.items = items          # push: [(raw item bytes, value)]
        self.keep = set()           # push: indexes of items a real op used
        self.succ = []              # [next] or [fallthrough, taken] for if
        self.body = None            # function: clean body bytes


# stack effects of real ops: (pops, pushes); None = special
FIXED = {
    0x1C: (1, 1), 0x1D: (2, 0), 0x3C: (2, 0), 0x41: (1, 0), 0x4E: (2, 1), 0x4F: (3, 0), 0x17: (1, 0),
    0x0A: (2, 1), 0x0B: (2, 1), 0x0C: (2, 1), 0x0D: (2, 1), 0x0E: (2, 1), 0x0F: (2, 1), 0x10: (2, 1),
    0x11: (2, 1), 0x12: (1, 1), 0x13: (2, 1), 0x14: (1, 1), 0x15: (3, 1), 0x18: (1, 1), 0x20: (1, 0),
    0x21: (2, 1), 0x22: (2, 1), 0x23: (3, 0), 0x24: (3, 0), 0x25: (1, 0), 0x26: (1, 0), 0x28: (0, 0),
    0x29: (2, 1), 0x2B: (2, 1), 0x30: (1, 1), 0x31: (1, 1), 0x32: (1, 1), 0x33: (1, 1), 0x34: (0, 1),
    0x35: (3, 1), 0x36: (1, 1), 0x37: (1, 1), 0x3A: (2, 1), 0x3B: (1, 1), 0x3F: (2, 1), 0x44: (1, 1),
    0x45: (1, 1), 0x47: (2, 1), 0x48: (2, 1), 0x49: (2, 1), 0x4A: (1, 1), 0x4B: (1, 1), 0x50: (1, 1),
    0x51: (1, 1), 0x54: (2, 1), 0x60: (2, 1), 0x61: (2, 1), 0x62: (2, 1), 0x63: (2, 1), 0x64: (2, 1),
    0x65: (2, 1), 0x66: (2, 1), 0x67: (2, 1), 0x68: (2, 1), 0x69: (2, 0), 0x9F: (1, 0), 0x9A: (2, 0),
    0x9E: (1, 0), 0x04: (0, 0), 0x05: (0, 0), 0x06: (0, 0), 0x07: (0, 0), 0x08: (0, 0), 0x09: (0, 0),
    0x81: (0, 0), 0x83: (0, 0), 0x8B: (0, 0), 0x8C: (0, 0), 0x87: (0, 0), 0x88: (0, 0),
}


def push_items(a):
    """-> [(raw bytes, python value or SYM)] for a push payload."""
    r, out = 0, []
    while r < len(a):
        t, s = a[r], r
        r += 1
        if t == 0:
            e = a.index(b"\0", r)
            v = a[r:e].decode("latin1")
            r = e + 1
        elif t == 1:
            v = struct.unpack("<f", a[r:r + 4])[0]; r += 4
        elif t in (2, 3):
            v = None
        elif t == 4:
            v = SYM; r += 1
        elif t == 5:
            v = bool(a[r]); r += 1
        elif t == 6:
            v = struct.unpack("<d", a[r + 4:r + 8] + a[r:r + 4])[0]; r += 8
        elif t == 7:
            v = struct.unpack("<i", a[r:r + 4])[0]; r += 4
        elif t == 8:
            v = ("pool", a[r]); r += 1
        elif t == 9:
            v = ("pool", struct.unpack("<H", a[r:r + 2])[0]); r += 2
        else:
            raise ValueError(f"push type {t}")
        out.append((a[s:r], v))
    return out


class Fail(Exception):
    pass


def num(v):
    if isinstance(v, bool):
        return float(v)
    if isinstance(v, (int, float)):
        return float(v)
    if v is None:
        return 0.0
    try:
        return float(v)
    except (TypeError, ValueError):
        return float("nan")


def deobf(code, lo, hi, entry, pool):
    """Clean bytes for the code in [lo, hi) starting at entry."""
    nodes, memo = [], {}
    head = {"first": None}

    def real(vals):
        for v in vals:
            for (node, i) in v.orig:
                node.keep.add(i)

    def explore(pc, stack, svar, pred):
        """Run from pc; link the first real node to pred (node, slot)."""
        steps = 0
        while True:
            steps += 1
            if steps > 200000:
                raise Fail("too many steps")
            if pc == hi:      # ran off the end
                link(pred, None)
                return
            if not (0 <= pc < len(code)):
                raise Fail(f"jump outside file: {pc}")
            key = (pc, svar, len(stack), tuple((v.kind, v.val if v.kind != "sym" else None) for v in stack[-6:]))
            if key in memo:
                link(pred, memo[key])
                return
            op = code[pc]
            if op >= 0x80:
                ln = struct.unpack("<H", code[pc + 1:pc + 3])[0]
                a, nxt = code[pc + 3:pc + 3 + ln], pc + 3 + ln
            else:
                a, nxt = b"", pc + 1

            def pop():
                if not stack:
                    return V(None, "const")
                if stack[-1].val is ENUM:
                    return V(SYM, "sym")
                return stack.pop()

            # ---------- junk-or-real decisions ----------
            if op == 0x96:
                items = push_items(a)
                n = new_node(pc, op, code[pc:nxt], items, key, pred)
                for i, (raw, v) in enumerate(items):
                    if v is SYM or (isinstance(v, tuple)):
                        stack.append(V(SYM if v is SYM else v, "sym" if v is SYM else "const", [(n, i)]))
                    else:
                        stack.append(V(v, "const", [(n, i)]))
                pred, pc = (n, 0), nxt
                continue
            if op == 0x99:
                pc = nxt + struct.unpack("<h", a)[0]
                continue
            if op == 0x9D:
                c = pop()
                if c.kind != "sym":     # junk: condition known
                    pc = nxt + struct.unpack("<h", a)[0] if c.val else nxt
                    continue
                real([c])
                n = new_node(pc, op, None, None, key, pred)
                done = list(stack)
                if c.kind == "enumend":   # for-in finished: its marker is gone
                    i = max(j for j, v in enumerate(done) if v.val is ENUM)
                    del done[i:]
                work.append((nxt, list(stack), svar, (n, 0)))
                work.append((nxt + struct.unpack("<h", a)[0], done, svar, (n, 1)))
                return
            if op in (0x1C, 0x1D, 0x3C):
                if op == 0x1C:
                    name = stack[-1] if stack else None
                    if name and name.kind == "const" and name.val == STATE:
                        stack.pop()
                        stack.append(V(svar, "state"))
                        pc = nxt
                        continue
                else:
                    if len(stack) >= 2 and stack[-2].kind == "const" and stack[-2].val == STATE:
                        v = stack.pop()
                        stack.pop()
                        if v.kind == "sym":
                            raise Fail("state set from real value")
                        svar = v.val
                        pc = nxt
                        continue
            if op in (0x0E, 0x0A, 0x0B, 0x12, 0x47, 0x49):
                ar = 1 if op == 0x12 else 2
                args = stack[-ar:] if len(stack) >= ar else None
                if args and all(x.kind != "sym" for x in args) and \
                        (any(x.kind == "state" for x in args) or op in (0x12, 0x0E)):
                    for _ in range(ar):
                        stack.pop()
                    x = [y.val for y in args]
                    if op == 0x12:
                        r = not x[0]
                    elif op in (0x0E, 0x49):
                        r = num(x[0]) == num(x[1])
                    elif op in (0x0A, 0x47):
                        r = num(x[0]) + num(x[1])
                    else:
                        r = num(x[0]) - num(x[1])
                    stack.append(V(r, "state" if op in (0x0A, 0x0B, 0x47) else "const"))
                    pc = nxt
                    continue
            # ---------- real instruction ----------
            if op in (0x9B, 0x8E):
                hdr = a
                e = hdr.index(b"\0")
                r = e + 1
                nparams = struct.unpack("<H", hdr[r:r + 2])[0]
                r += 2
                if op == 0x8E:
                    r += 3
                    for _ in range(nparams):
                        r = hdr.index(b"\0", r + 1) + 1
                else:
                    for _ in range(nparams):
                        r = hdr.index(b"\0", r) + 1
                cs = struct.unpack("<H", hdr[r:r + 2])[0]
                raw_body = code[nxt:nxt + cs]
                if b"\x00\x01\x00" in raw_body:
                    body = deobf(code, nxt, nxt + cs, nxt, pool)
                else:           # not obfuscated: keep as it is
                    body = raw_body
                n = new_node(pc, op, bytes([op]) + struct.pack("<H", ln) + hdr[:r], None, key, pred)
                n.body = body
                if e > 0:    # named function: defines it, no push
                    pass
                else:
                    stack.append(V(SYM, "sym"))
                pred, pc = (n, 0), nxt + cs
                continue
            if op in (0x00, 0x3E, 0x2A):
                if op != 0x00:
                    real([pop()])
                n = new_node(pc, op, code[pc:nxt], None, key, pred)
                return
            if op == 0x4C:     # dup
                v = stack[-1] if stack else V(None, "const")
                real([v])
                n = new_node(pc, op, code[pc:nxt], None, key, pred)
                stack.append(V(v.val, v.kind if v.kind == "sym" else "sym"))
                pred, pc = (n, 0), nxt
                continue
            if op == 0x4D:     # swap
                x, y = pop(), pop()
                real([x, y])
                n = new_node(pc, op, code[pc:nxt], None, key, pred)
                stack += [x, y]
                pred, pc = (n, 0), nxt
                continue
            if op in (0x46, 0x55):     # enumerate: pushes null + names
                real([pop()])
                n = new_node(pc, op, code[pc:nxt], None, key, pred)
                stack.append(V(ENUM, "sym"))
                pred, pc = (n, 0), nxt
                continue
            if op in (0x52, 0x3D, 0x40, 0x53, 0x42, 0x43, 0x2C):
                fixed = {0x52: 2, 0x3D: 1, 0x40: 1, 0x53: 2, 0x42: 0, 0x43: 0, 0x2C: 1}[op]
                first = [pop() for _ in range(fixed)]
                cnt = pop()
                if cnt.kind == "sym":
                    raise Fail(f"argument count unknown at {pc}")
                k = int(num(cnt.val)) * (2 if op == 0x43 else 1)
                args = [pop() for _ in range(k)]
                real(first + [cnt] + args)
                n = new_node(pc, op, code[pc:nxt], None, key, pred)
                if op != 0x2C:
                    stack.append(V(SYM, "sym"))
                pred, pc = (n, 0), nxt
                continue
            if op in FIXED:
                pops, pushes = FIXED[op]
                ends = op in (0x49, 0x0E) and len(stack) >= 2 and stack[-2].val is ENUM
                args = [pop() for _ in range(pops)]
                real(args)
                n = new_node(pc, op, code[pc:nxt], None, key, pred)
                stack += [V(SYM, "enumend" if ends else "sym") for _ in range(pushes)]
                pred, pc = (n, 0), nxt
                continue
            raise Fail(f"unhandled op {NAMES.get(op, hex(op))} at {pc}")

    def new_node(pc, op, raw, items, key, pred):
        n = Node(pc, op, raw, items)
        nodes.append(n)
        memo[key] = n
        link(pred, n)
        return n

    def link(pred, n):
        if pred is None:
            head["first"] = n
            return
        node, slot = pred
        while len(node.succ) <= slot:
            node.succ.append(None)
        node.succ[slot] = n

    work = [(entry, [], None, None)]
    while work:
        explore(*work.pop())
    return layout(head["first"], nodes)


def node_bytes(n):
    if n.op == 0x96:
        items = b"".join(raw for i, (raw, _) in enumerate(n.items) if i in n.keep)
        return b"\x96" + struct.pack("<H", len(items)) + items if items else b""
    if n.op in (0x9B, 0x8E):
        return n.raw + struct.pack("<H", len(n.body)) + n.body
    if n.op == 0x9D:
        return b"\x9d\x02\x00\x00\x00"   # offset filled in later
    return n.raw


def layout(first, nodes):
    order, placed = [], set()
    todo = [first]
    while todo:
        n = todo.pop()
        while n is not None and id(n) not in placed:
            placed.add(id(n))
            order.append(n)
            if n.op == 0x9D:
                todo.append(n.succ[1] if len(n.succ) > 1 else None)
            nxt = n.succ[0] if n.succ else None
            if n.op in (0x00, 0x3E, 0x2A):
                nxt = None
            n = nxt
    # where each node needs an explicit jump to its successor
    pos = {id(n): i for i, n in enumerate(order)}
    jumps = {}
    for i, n in enumerate(order):
        if n.op in (0x00, 0x3E, 0x2A):
            continue
        s = n.succ[0] if n.succ else None
        if s is None:
            jumps[id(n)] = "end"
        elif pos.get(id(s)) != i + 1:
            jumps[id(n)] = s
    # offsets
    off, at = {}, 0
    for n in order:
        off[id(n)] = at
        at += len(node_bytes(n)) + (5 if id(n) in jumps else 0)
    end = at
    out = bytearray()
    for n in order:
        b = bytearray(node_bytes(n))
        here = len(out) + len(b)
        if n.op == 0x9D:
            tgt = n.succ[1]
            t = off[id(tgt)] if tgt is not None else end
            b[3:5] = struct.pack("<h", t - here)
        out += b
        if id(n) in jumps:
            j = jumps[id(n)]
            t = end if j == "end" else off[id(j)]
            out += b"\x99\x02\x00" + struct.pack("<h", t - (len(out) + 5))
    return bytes(out)


def _skip_bits(b, pos, fields):
    """Skip a MATRIX (fields='m') or CXFORMWITHALPHA ('c') at byte pos."""
    bit = pos * 8

    def u(n):
        nonlocal bit
        v = 0
        for _ in range(n):
            v = v << 1 | (b[bit >> 3] >> (7 - (bit & 7))) & 1
            bit += 1
        return v
    if fields == "m":
        for _ in range(2):          # scale, rotate
            if u(1):
                n = u(5)
                bit += 2 * n
        n = u(5)                    # translate
        bit += 2 * n
    else:
        add, mult = u(1), u(1)
        n = u(4)
        bit += n * 4 * (add + mult)
    return (bit + 7) >> 3


def clip_actions(q, body, clean):
    """PlaceObject2 with onClipEvent code: clean each event's actions."""
    f, r = body[0], 3
    if f & 0x02:
        r += 2
    if f & 0x04:
        r = _skip_bits(body, r, "m")
    if f & 0x08:
        r = _skip_bits(body, r, "c")
    if f & 0x10:
        r += 2
    if f & 0x20:
        r = body.index(b"\0", r) + 1
    if f & 0x40:
        r += 2
    out = bytearray(body[:r + 6])     # reserved + all event flags
    r += 6
    while True:
        ev = struct.unpack("<I", body[r:r + 4])[0]
        if ev == 0:
            out += body[r:r + 4]
            break
        size = struct.unpack("<I", body[r + 4:r + 8])[0]
        a = r + 8
        key = b""
        if ev & 0x00020000:            # keyPress: key code first
            key, a = body[a:a + 1], a + 1
        end = r + 8 + size
        code = clean(q + a, q + end, body[a:end], f"clip event at {q}")
        out += body[r:r + 4] + struct.pack("<I", len(key) + len(code)) + key + code
        r = end
    return bytes(out)


def rebuild(d):
    """Rebuild the tag stream with DoInitAction / DoAction deobfuscated."""
    stats = {"ok": 0, "fail": 0}

    def clean(start, end, code, what):
        try:
            out = deobf(d, start, end, start, [])
            stats["ok"] += 1
            return out + b"\x00"
        except Fail as e:
            stats["fail"] += 1
            print("  kept as is:", what, "-", e)
            return code

    def tags(p, end):
        out = bytearray()
        while p < end:
            h = struct.unpack("<H", d[p:p + 2])[0]
            t, ln = h >> 6, h & 63
            q = p + 2
            if ln == 63:
                ln = struct.unpack("<I", d[q:q + 4])[0]
                q += 4
            body = d[q:q + ln]
            if t == 253:
                p = q + ln
                continue
            if t == 59:
                body = body[:2] + clean(q + 2, q + ln, body[2:], f"init {struct.unpack('<H', body[:2])[0]}")
            elif t == 12:
                body = clean(q, q + ln, body, f"frame action at {p}")
            elif t == 39:
                body = body[:4] + tags(q + 4, q + ln)
            elif t == 26 and body[0] & 0x80:
                body = clip_actions(q, body, clean)
            out += struct.pack("<HI", (t << 6) | 0x3F, len(body)) + body
            p = q + ln
            if t == 0:
                break
        return bytes(out)

    nb = d[8] >> 3
    hdr = 8 + (5 + 4 * nb + 7) // 8 + 4
    body = d[8:hdr] + tags(hdr, len(d))
    return body, stats


if __name__ == "__main__":
    raw = open(sys.argv[1], "rb").read()
    d = raw[:8] + zlib.decompress(raw[8:])
    body, stats = rebuild(d)
    out = b"CWS" + raw[3:4] + struct.pack("<I", 8 + len(body)) + zlib.compress(body, 9)
    open(sys.argv[2], "wb").write(out)
    print(stats, len(out), "bytes")

"""Flow-following AS2 disassembler, for obfuscated SWFs (AniMachine 0.52).

Reads instructions the way the player runs them: from each entry point,
following jumps and both sides of ifs, instead of straight through the
bytes. Junk the obfuscator puts between real instructions is never reached,
so it is never shown.

usage: as2flow.py file.swf ClassName      (an exported init block, e.g. Main)
       as2flow.py file.swf --list
Prints the reachable code in run order, unconditional jumps followed inline.
"""
import struct
import sys
import zlib

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from as2dis_tables import NAMES  # noqa: E402


def load(path):
    b = open(path, "rb").read()
    d = b[:8] + zlib.decompress(b[8:]) if b[:1] == b"C" else b
    nb = d[8] >> 3
    p = 8 + (5 + 4 * nb + 7) // 8 + 4
    exports, inits = {}, {}

    def walk(p, end):
        while p < end:
            h = struct.unpack("<H", d[p:p + 2])[0]
            t, ln = h >> 6, h & 63
            p += 2
            if ln == 63:
                ln = struct.unpack("<I", d[p:p + 4])[0]
                p += 4
            if t == 56:
                n = struct.unpack("<H", d[p:p + 2])[0]
                q = p + 2
                for _ in range(n):
                    cid = struct.unpack("<H", d[q:q + 2])[0]
                    q += 2
                    e = d.index(b"\0", q)
                    exports[cid] = d[q:e].decode("latin1").replace("__Packages.", "")
                    q = e + 1
            if t == 59:
                inits[struct.unpack("<H", d[p:p + 2])[0]] = (p + 2, d[p + 2:p + ln])
            if t == 39:
                walk(p + 4, p + ln)
            if t == 0:
                return
            p += ln
    walk(p, len(d))
    return {exports.get(c, f"sprite{c}"): v for c, v in inits.items()}


def decode(code, q, pool):
    """-> (op, length incl. header, text, extra) for the instruction at q."""
    op = code[q]
    if op < 0x80:
        return op, 1, NAMES.get(op, hex(op)), None
    ln = struct.unpack("<H", code[q + 1:q + 3])[0]
    a = code[q + 3:q + 3 + ln]
    size = 3 + ln
    name = NAMES.get(op, hex(op))
    if op == 0x88:
        n = struct.unpack("<H", a[:2])[0]
        r, items = 2, []
        for _ in range(n):
            e = a.index(b"\0", r)
            items.append(a[r:e].decode("latin1"))
            r = e + 1
        return op, size, f"constants [{n}]", items
    if op == 0x96:
        r, items = 0, []
        while r < ln:
            t = a[r]
            r += 1
            if t == 0:
                e = a.index(b"\0", r)
                items.append(repr(a[r:e].decode("latin1")))
                r = e + 1
            elif t == 1:
                items.append(str(struct.unpack("<f", a[r:r + 4])[0])); r += 4
            elif t == 2:
                items.append("null")
            elif t == 3:
                items.append("undef")
            elif t == 4:
                items.append(f"r{a[r]}"); r += 1
            elif t == 5:
                items.append(str(bool(a[r]))); r += 1
            elif t == 6:
                items.append(repr(struct.unpack("<d", a[r + 4:r + 8] + a[r:r + 4])[0])); r += 8
            elif t == 7:
                items.append(str(struct.unpack("<i", a[r:r + 4])[0])); r += 4
            elif t in (8, 9):
                i = a[r] if t == 8 else struct.unpack("<H", a[r:r + 2])[0]
                r += 1 if t == 8 else 2
                items.append(repr(pool[i]) if i < len(pool) else f"c{i}")
            else:
                items.append(f"?type{t}")
                break
        return op, size, "push " + ", ".join(items), None
    if op in (0x99, 0x9D):
        return op, size, name, struct.unpack("<h", a[:2])[0]
    if op == 0x87:
        return op, size, f"storeReg r{a[0]}", None
    if op in (0x9B, 0x8E):
        e = a.index(b"\0")
        fn = a[:e].decode("latin1")
        r = e + 1
        np_ = struct.unpack("<H", a[r:r + 2])[0]
        r += 2
        params = []
        if op == 0x8E:
            r += 3
            for _ in range(np_):
                reg = a[r]
                e = a.index(b"\0", r + 1)
                params.append(a[r + 1:e].decode("latin1") + (f"@r{reg}" if reg else ""))
                r = e + 1
        else:
            for _ in range(np_):
                e = a.index(b"\0", r)
                params.append(a[r:e].decode("latin1"))
                r = e + 1
        cs = struct.unpack("<H", a[r:r + 2])[0]
        return op, size, f"function {fn}({', '.join(params)})", cs
    return op, size, f"{name} {a.hex()}", None


def flow(code, start=0, end=None, pool=None, ind="", out=None, entry=None):
    """Print reachable code from start, in run order, within [start, end)."""
    end = len(code) if end is None else end
    pool = [] if pool is None else pool
    out = sys.stdout if out is None else out
    done, labels, todo = set(), {}, [start if entry is None else entry]
    while todo:
        q = todo.pop(0)
        if q in done:
            continue
        if not (start <= q < end):
            out.write(f"{ind}  ;; -> outside block: {q}\n")
            continue
        if q != (start if entry is None else entry):
            out.write(f"{ind}L{q}:\n")
        while start <= q < end and q not in done:
            done.add(q)
            op, size, text, extra = decode(code, q, pool)
            nxt = q + size
            if op == 0x88:
                pool[:] = extra
            if op == 0x99:
                tgt = nxt + extra
                if tgt in done:
                    out.write(f"{ind}  goto L{tgt}\n")
                    break
                q = tgt
                continue
            if op == 0x9D:
                tgt = nxt + extra
                out.write(f"{ind}  if goto L{tgt}\n")
                todo.append(tgt)
                q = nxt
                continue
            if op in (0x9B, 0x8E):
                out.write(f"{ind}  {text} {{\n")
                flow(code, nxt, nxt + extra, pool, ind + "    ", out)
                out.write(f"{ind}  }}\n")
                q = nxt + extra
                continue
            out.write(f"{ind}  {text}\n")
            if op in (0x00, 0x3E, 0x2A):
                break
            q = nxt
        else:
            if q in done:
                out.write(f"{ind}  goto L{q}\n")


if __name__ == "__main__":
    blocks = load(sys.argv[1])
    if sys.argv[2] == "--list":
        print(" ".join(sorted(blocks)))
    else:
        flow(blocks[sys.argv[2]][1])

"""Tiny AVM1 (ActionScript 2 bytecode) assembler, enough to inject small scripts.

Code is a list of instructions:
    ("push", value, ...)   strings, ints, floats, True/False, None (null), UNDEF
    ("label", name)        jump target
    ("if", name) / ("jump", name)
    ("func", [params], body)   anonymous DefineFunction; pushes the function
    "getVar", "setMember", ... (plain opcodes, see OPS)
"""
import struct

UNDEF = object()

OPS = {
    "not": 0x12, "pop": 0x17, "getVar": 0x1C, "setVar": 0x1D, "callFunc": 0x3D,
    "return": 0x3E, "defLocal": 0x3C, "typeof": 0x44, "eq2": 0x49, "strictEq": 0x66,
    "getMember": 0x4E, "setMember": 0x4F, "callMethod": 0x52, "enumerate2": 0x55,
    "sub": 0x0B, "gt": 0x67, "lt": 0x48, "or": 0x11, "and": 0x10, "dup": 0x4C,
    "add2": 0x47, "new": 0x40, "newMethod": 0x53, "trace": 0x26, "mul": 0x0C, "div": 0x0D, "initObject": 0x43,
}


def _push(values):
    out = bytearray()
    for v in values:
        if v is None:
            out += b"\x02"
        elif v is UNDEF:
            out += b"\x03"
        elif isinstance(v, bool):
            out += b"\x05" + bytes([int(v)])
        elif isinstance(v, int):
            out += b"\x07" + struct.pack("<i", v)
        elif isinstance(v, float):
            d = struct.pack("<d", v)
            out += b"\x06" + d[4:] + d[:4]
        elif isinstance(v, tuple) and v[0] == "reg":
            out += b"\x04" + bytes([v[1]])
        else:
            out += b"\x00" + str(v).encode("utf-8") + b"\x00"
    return out


def _action(code, payload=b""):
    if code < 0x80:
        return bytes([code])
    return bytes([code]) + struct.pack("<H", len(payload)) + payload


def assemble(prog):
    """Assemble to bytes (without the final End action)."""
    chunks = []  # (kind, data) where kind in bytes/label/branch
    for ins in prog:
        if isinstance(ins, str):
            chunks.append(("bytes", _action(OPS[ins])))
        elif ins[0] == "push":
            chunks.append(("bytes", _action(0x96, _push(ins[1:]))))
        elif ins[0] == "storeReg":
            chunks.append(("bytes", _action(0x87, bytes([ins[1]]))))
        elif ins[0] == "label":
            chunks.append(("label", ins[1]))
        elif ins[0] in ("if", "jump"):
            chunks.append(("branch", (0x9D if ins[0] == "if" else 0x99, ins[1])))
        elif ins[0] == "func":
            params, body = ins[1], assemble(ins[2])
            head = b"\x00" + struct.pack("<H", len(params))
            for p in params:
                head += p.encode() + b"\x00"
            head += struct.pack("<H", len(body))
            chunks.append(("bytes", _action(0x9B, head) + body))
        else:
            raise ValueError(ins)
    # branches are always 5 bytes, so positions are known up front
    pos, labels = 0, {}
    for kind, data in chunks:
        if kind == "label":
            labels[data] = pos
        else:
            pos += 5 if kind == "branch" else len(data)
    out, pos = bytearray(), 0
    for kind, data in chunks:
        if kind == "bytes":
            out += data
            pos += len(data)
        elif kind == "branch":
            op, name = data
            pos += 5
            out += bytes([op]) + struct.pack("<H", 2) + struct.pack("<h", labels[name] - pos)
    return bytes(out)


def do_action_tag(prog):
    body = assemble(prog) + b"\x00"
    return struct.pack("<H", (12 << 6) | 0x3F) + struct.pack("<I", len(body)) + body


def insert_before_tag(swf, predicate, tag_bytes):
    """swf: decompressed bytes. Insert a tag before the first top-level tag where predicate(code, body) is true."""
    nbits = swf[8] >> 3
    p = 8 + (5 + 4 * nbits + 7) // 8 + 4
    while p < len(swf):
        h = struct.unpack("<H", swf[p:p + 2])[0]
        code, length, start = h >> 6, h & 0x3F, p + 2
        if length == 0x3F:
            length = struct.unpack("<I", swf[start:start + 4])[0]
            start += 4
        if predicate(code, swf[start:start + length]):
            out = bytearray(swf[:p] + tag_bytes + swf[p:])
            out[4:8] = struct.pack("<I", len(out))
            return out
        if code == 0:
            break
        p = start + length
    raise SystemExit("insert point not found")

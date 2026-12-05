"""Build a playable AniMachine v0.52beta from original/flash-2007.swf.

1. deobf052: remove the obfuscation (the code Ruffle can't follow).
2. Switch off the beta's time bomb: TimeBombB.GetPermission() refused to start
   the editor after April 2007 (and burned a flag into a SharedObject), so
   it now always says yes.
3. The SFX folder buttons use the page's file picker (tools/inject_sound.py,
   as in 0.700: Ruffle has no FileReferenceList, so the editor locked up).

usage: build052.py original/flash-2007.swf site/AniMachine-beta.swf
"""
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import avm1  # noqa: E402
import deobf052  # noqa: E402
import inject_sound  # noqa: E402
from inject_cursor import var, member  # noqa: E402

NO_TIME_BOMB = [
    *member(var("TimeBombB"), "prototype"), ("push", "GetPermission"),
    ("func", [], [("push", True), "return"]),
    "setMember",
]


def main(src, dst):
    raw = open(src, "rb").read()
    d = raw[:8] + zlib.decompress(raw[8:])
    body, stats = deobf052.rebuild(d)
    if stats["fail"]:
        sys.exit(f"deobfuscation failed for {stats['fail']} blocks")
    swf = bytearray(raw[:8] + body)
    swf[4:8] = struct.pack("<I", len(swf))
    swf = avm1.insert_before_tag(
        swf, lambda code, data: code == 12 and b"animationId" in data,
        avm1.do_action_tag(NO_TIME_BOMB + inject_sound.PROGRAM))
    open(dst, "wb").write(b"CWS" + bytes(swf[3:8]) + zlib.compress(bytes(swf[8:]), 9))
    print("built", dst, stats)


if __name__ == "__main__":
    main(*sys.argv[1:])

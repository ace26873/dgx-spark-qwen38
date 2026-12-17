#!/usr/bin/env python3
"""Set the window of a DeepSeek V4.1 GGUF in its header, in place: deepseek4.context_length, the 8 bytes of a u64.

The DeepSeek V4.1 Flash 1214 lane (install-deepseek-v41.sh) runs it on the model it serves. ds4-dfm-rs reads V4.1's
window from that key alone and refuses --ctx for it (its ds4-server-rs.rs), and its admission asks for every request
904 bytes of available memory per token of that window: set to the 524,288 tokens the lane gives its clients, each
request asks 904 MiB less than at the pack's 1,048,576. The key bounds the engine's context and sizes what it
allocates, and nothing it computes reads it: its RoPE reads the model's original context, a constant
(DS4_ROPE_ORIG_CTX, 65,536, its ds4.c and ds4_ds41_forward.inc). Nothing else of the file is written, and its size does
not change.

usage: gguf-window.py FILE FROM TO
  The key must hold FROM (it is then written TO, synced, and read back) or TO already (nothing is written). Exit 0
  once the file's key holds TO, 1 with the reason otherwise: the key absent or of another type, another value, a
  write that did not take. The standard library alone.
"""
import os
import struct
import sys

KEY = b"deepseek4.context_length"
U64 = 10                                # GGUF's type of an unsigned 64-bit value
SIZES = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
STRING, ARRAY = 8, 9


class Unread(Exception):
    """The header is not one this reads."""


def find(path):
    """(the key's type, the offset of its value, its value) in the file's header, or Unread."""
    with open(path, "rb") as f:
        def take(n):
            b = f.read(n)
            if len(b) != n:
                raise Unread("the header ends before its keys do")
            return b

        def skip(t, depth=0):
            if t == STRING:
                f.seek(struct.unpack("<Q", take(8))[0], 1)
            elif t == ARRAY and depth == 0:
                et, n = struct.unpack("<IQ", take(12))
                if et in SIZES:
                    f.seek(SIZES[et] * n, 1)
                elif et == STRING:
                    for _ in range(n):
                        skip(et, depth + 1)
                else:
                    raise Unread(f"an array of type {et}")
            elif t in SIZES:
                f.seek(SIZES[t], 1)
            else:
                raise Unread(f"a value of type {t}")
        if take(4) != b"GGUF":
            raise Unread("not a GGUF file")
        version, _, n_kv = struct.unpack("<IQQ", take(20))
        if version != 3:
            raise Unread(f"GGUF version {version}")
        for _ in range(n_kv):
            key = take(struct.unpack("<Q", take(8))[0])
            t = struct.unpack("<I", take(4))[0]
            if key == KEY:
                at = f.tell()
                return t, at, struct.unpack("<Q", take(8))[0] if t == U64 else None
            skip(t)
    raise Unread(f"no {KEY.decode()} in its header")


def main(argv):
    if len(argv) != 3 or not all(a.isdigit() for a in argv[1:]):
        print(__doc__.strip().split("\n\n")[-1], file=sys.stderr)
        return 2
    path, old, new = argv[0], int(argv[1]), int(argv[2])
    try:
        t, at, value = find(path)
    except (OSError, Unread, struct.error) as e:
        print(f"{path}: {e}", file=sys.stderr)
        return 1
    if t != U64:
        print(f"{path}: {KEY.decode()} is of type {t}, not a u64", file=sys.stderr)
        return 1
    if value == new:
        print(f"the model's window: {new:,} tokens already")
        return 0
    if value != old:
        print(f"{path}: {KEY.decode()} holds {value:,}, neither {old:,} nor {new:,}: not written", file=sys.stderr)
        return 1
    size = os.path.getsize(path)
    fd = os.open(path, os.O_WRONLY)
    try:
        if os.pwrite(fd, struct.pack("<Q", new), at) != 8:
            print(f"{path}: the write of its window was cut", file=sys.stderr)
            return 1
        os.fsync(fd)
    finally:
        os.close(fd)
    try:
        again = find(path)
    except (OSError, Unread, struct.error) as e:
        print(f"{path}: read back: {e}", file=sys.stderr)
        return 1
    if again != (U64, at, new) or os.path.getsize(path) != size:
        print(f"{path}: its window reads {again[2]} back, not {new}", file=sys.stderr)
        return 1
    print(f"the model's window: {new:,} tokens, written in its header (it held {old:,})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

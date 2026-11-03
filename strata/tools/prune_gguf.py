"""Write a copy of a Qwen3.6-35B-A3B GGUF that keeps only the K most-used experts of every layer.

    python prune_gguf.py SRC.gguf DST.gguf expert_counts.json K

Nothing is requantised: an expert's weights are one contiguous block of the quantised tensor (the expert axis is the slowest-varying one),
so the kept blocks are copied byte for byte. The router rows (ffn_gate_inp, one row per expert) are sliced with the same indices, and the
metadata expert_count is patched. expert_used_count (8) is unchanged. The source file is only read.
"""
import json
import re
import struct
import sys

src, dst, counts_path, keep = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
counts = {int(k): v for k, v in json.load(open(counts_path)).items()}

f = open(src, "rb")
rd = lambda fmt: struct.unpack("<" + fmt, f.read(struct.calcsize("<" + fmt)))
assert f.read(4) == b"GGUF"
version, nt, nkv = rd("I")[0], rd("Q")[0], rd("Q")[0]
assert version == 3


def rstr():
    n, = rd("Q")
    return f.read(n).decode("utf8")


def skip_val(t):
    if t == 8:
        rstr()
    elif t == 9:
        et, = rd("I")
        n, = rd("Q")
        for _ in range(n):
            skip_val(et)
    else:
        f.read({0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}[t])


expert_count_pos, alignment, n_expert = None, 32, None
for _ in range(nkv):
    key = rstr()
    t, = rd("I")
    pos = f.tell()
    if key.endswith(".expert_count"):
        assert t == 4
        expert_count_pos = pos
        n_expert, = rd("I")
        continue
    if key == "general.alignment":
        alignment, = rd("I")
        continue
    skip_val(t)
kv_end = f.tell()
assert n_expert is not None and keep < n_expert
infos = []
for _ in range(nt):
    name = rstr()
    nd, = rd("I")
    dims = [rd("Q")[0] for _ in range(nd)]
    t, = rd("I")
    off, = rd("Q")
    infos.append([name, dims, t, off])
data_start = (f.tell() + alignment - 1) // alignment * alignment
import os
total = os.path.getsize(src) - data_start
order = sorted(range(nt), key=lambda i: infos[i][3])
sizes = {}
for a, b in zip(order, order[1:] + [None]):
    sizes[a] = (infos[b][3] if b is not None else total) - infos[a][3]

kept = {L: sorted(sorted(range(n_expert), key=lambda e: -counts[L][e])[:keep]) for L in counts}
json.dump({str(L): v for L, v in kept.items()}, open(dst + ".kept.json", "w"))

new = []  # (info index, kind, layer)
for i, (name, dims, t, off) in enumerate(infos):
    m = re.match(r"blk\.(\d+)\.(.*)", name)
    kind = None
    if m and re.fullmatch(r"ffn_(gate|up|down)_exps\.weight", m.group(2)):
        assert dims[-1] == n_expert
        kind = "exps"
    elif m and m.group(2) == "ffn_gate_inp.weight":
        assert dims[-1] == n_expert
        kind = "router"
    elif n_expert in dims and m:
        print("WARNING: tensor with a 256-sized axis left unchanged:", name, dims)
    new.append((i, kind, int(m.group(1)) if m else None))

# new tensor infos with aligned offsets
out_infos, cursor = [], 0
for i, kind, L in new:
    name, dims, t, off = infos[i]
    size = sizes[i]
    if kind:
        per = size // n_expert
        assert per * n_expert == size
        size = per * keep
        dims = dims[:-1] + [keep]
    cursor = (cursor + alignment - 1) // alignment * alignment
    out_infos.append((name, dims, t, cursor, size))
    cursor += size

f.seek(0)
header = bytearray(f.read(kv_end))
struct.pack_into("<I", header, expert_count_pos, keep)
with open(dst, "wb") as o:
    o.write(header)
    for name, dims, t, off, size in out_infos:
        nb = name.encode("utf8")
        o.write(struct.pack("<Q", len(nb)) + nb + struct.pack("<I", len(dims)) + b"".join(struct.pack("<Q", d) for d in dims) + struct.pack("<I", t) + struct.pack("<Q", off))
    pad = (o.tell() + alignment - 1) // alignment * alignment - o.tell()
    o.write(b"\0" * pad)
    base = o.tell()
    for (name, dims, t, off, size), (i, kind, L) in zip(out_infos, new):
        o.write(b"\0" * (base + off - o.tell()))
        osize = sizes[i]
        if kind is None:
            f.seek(data_start + infos[i][3])
            left = size
            while left:
                chunk = f.read(min(left, 64 << 20))
                o.write(chunk)
                left -= len(chunk)
        else:
            per = osize // n_expert
            for e in kept[L]:
                f.seek(data_start + infos[i][3] + e * per)
                o.write(f.read(per))
print("wrote", dst, "tensors", nt, "bytes", os.path.getsize(dst), "experts per layer", keep, "of", n_expert)

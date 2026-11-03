"""Write a copy of a Qwen3.6-35B-A3B GGUF whose experts are reordered by use and split into a hot and a cold tensor per matrix.

    python split_experts_gguf.py SRC.gguf DST.gguf expert_counts.json HOT_TOTAL [KEEP]

Per layer the experts are sorted by how often the calibration data selected them (expert_counts.json, from llama-imatrix). The HOT_TOTAL most-used
experts over all layers together become the hot experts: a layer keeps the n_hot (>= 1) of its experts that rank in that global top list, stored
as the regular blk.N.ffn_{gate,up,down}_exps.weight tensors (expert ids 0..n_hot-1); the others become blk.N.ffn_{gate,up,down}_exps.cold
(ids n_hot..KEEP-1), each followed by 8 all-zero dummy experts. The router rows (ffn_gate_inp) are permuted the same way, so the model computes exactly what the original does.
KEEP (default: all) additionally drops the least-used experts (pruning) and patches expert_count. Nothing is requantised: an expert's weights are a
contiguous block of the quantised tensor. The source file is only read.
"""
import json
import os
import re
import struct
import sys

src, dst, counts_path, hot_total = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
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
keep = int(sys.argv[5]) if len(sys.argv) > 5 else n_expert
ND = 8  # extra all-zero "dummy" experts appended to the hot and to the cold tensor (= expert_used_count; see build_moe_ffn)
assert n_expert is not None and keep <= n_expert
infos = []
for _ in range(nt):
    name = rstr()
    nd, = rd("I")
    dims = [rd("Q")[0] for _ in range(nd)]
    t, = rd("I")
    off, = rd("Q")
    infos.append([name, dims, t, off])
data_start = (f.tell() + alignment - 1) // alignment * alignment
total = os.path.getsize(src) - data_start
order = sorted(range(nt), key=lambda i: infos[i][3])
sizes = {}
for a, b in zip(order, order[1:] + [None]):
    sizes[a] = (infos[b][3] if b is not None else total) - infos[a][3]

# permutation per layer: experts by decreasing use; keep the first `keep`
perm = {L: sorted(range(n_expert), key=lambda e: (-counts[L][e], e))[:keep] for L in counts}
ranked = sorted(((counts[L][e], L, e) for L in counts for e in perm[L]), reverse=True)
hot_set = {(L, e) for _, L, e in ranked[:hot_total]}
n_hot = {L: max(1, sum(1 for e in perm[L] if (L, e) in hot_set)) for L in counts}
n_hot = {L: min(n_hot[L], keep - 1) for L in n_hot}
# hot experts of a layer are the first n_hot of its permutation (they are its most used, so they are exactly the ones in the global top list)
json.dump({"perm": {str(L): perm[L] for L in perm}, "n_hot": {str(L): n_hot[L] for L in n_hot}}, open(dst + ".layout.json", "w"))
print("hot experts per layer: min %d max %d total %d; keep %d of %d" % (min(n_hot.values()), max(n_hot.values()), sum(n_hot.values()), keep, n_expert))

# output tensor list: (name, dims, type, kind, source index, layer, part)
out = []
for i, (name, dims, t, off) in enumerate(infos):
    m = re.match(r"blk\.(\d+)\.(.*)", name)
    if m and re.fullmatch(r"ffn_(gate|up|down)_exps\.weight", m.group(2)):
        L = int(m.group(1))
        assert dims[-1] == n_expert
        base = m.group(2)[: -len(".weight")]
        out.append((name, dims[:-1] + [n_hot[L] + ND], t, "exps_hot", i, L))
        out.append((f"blk.{L}.{base}.cold", dims[:-1] + [keep - n_hot[L] + ND], t, "exps_cold", i, L))
    elif m and m.group(2) == "ffn_gate_inp.weight":
        L = int(m.group(1))
        assert dims[-1] == n_expert
        out.append((name, dims[:-1] + [keep], t, "router", i, L))
    else:
        out.append((name, dims, t, "copy", i, None))

# offsets
placed, cursor = [], 0
for name, dims, t, kind, i, L in out:
    size = sizes[i]
    if kind != "copy":
        per = size // n_expert
        assert per * n_expert == size
        nsel = {"exps_hot": n_hot[L] + ND if L is not None else 0, "exps_cold": keep - n_hot[L] + ND if L is not None else 0, "router": keep}[kind]
        size = per * nsel
    cursor = (cursor + alignment - 1) // alignment * alignment
    placed.append((name, dims, t, cursor, size, kind, i, L))
    cursor += size

f.seek(0)
header = bytearray(f.read(kv_end))
struct.pack_into("<Q", header, 8, len(placed))  # the tensor count follows the 4-byte magic and the 4-byte version
if keep != n_expert:
    struct.pack_into("<I", header, expert_count_pos, keep)
with open(dst, "wb") as o:
    o.write(header)
    for name, dims, t, off, size, kind, i, L in placed:
        nb = name.encode("utf8")
        o.write(struct.pack("<Q", len(nb)) + nb + struct.pack("<I", len(dims)) + b"".join(struct.pack("<Q", d) for d in dims) + struct.pack("<I", t) + struct.pack("<Q", off))
    o.write(b"\0" * ((o.tell() + alignment - 1) // alignment * alignment - o.tell()))
    base_pos = o.tell()
    for name, dims, t, off, size, kind, i, L in placed:
        o.write(b"\0" * (base_pos + off - o.tell()))
        osize = sizes[i]
        src_off = data_start + infos[i][3]
        if kind == "copy":
            f.seek(src_off)
            left = size
            while left:
                chunk = f.read(min(left, 64 << 20))
                o.write(chunk)
                left -= len(chunk)
        else:
            per = osize // n_expert
            ids = {"exps_hot": perm[L][: n_hot[L]], "exps_cold": perm[L][n_hot[L]:], "router": perm[L]}[kind]
            for e in ids:
                f.seek(src_off + e * per)
                o.write(f.read(per))
            if kind != "router":
                o.write(bytes(per * ND))
print("wrote", dst, "tensors", len(placed), "bytes", os.path.getsize(dst))

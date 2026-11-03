"""
Can this machine run a 35B-A3B MoE model (Qwen3.5 / Qwen3.6) with expert offload, and what speed should it get?

    python strata/check_device.py [--ram-reserve 5.5] [--vram-reserve 2.0] [--ubatch 512]

Reads the GPU (nvidia-smi), RAM, RAM modules and free disk of this machine, then for every Unsloth quant of Qwen3.5-35B-A3B estimates
  * how much of the file has to sit in system RAM (the rest of the VRAM budget holds attention, shared weights and a few experts)
  * whether that fits in RAM once Windows and your apps have taken their share
  * a decode (tokens/s) and prefill (tokens/s) range for llama.cpp with `-ngl 99 --n-cpu-moe N`
The speed numbers are a MODEL, not a measurement: they scale one published measurement (see README.md) by memory bandwidth and PCIe
bandwidth. Nothing is downloaded. The constants are at the top so they can be changed.
"""
import argparse
import ctypes
import shutil
import subprocess
import sys

# Unsloth GGUF file sizes in GB (huggingface.co/unsloth/Qwen3.5-35B-A3B-GGUF) and mean KL divergence vs the unquantised model
# (unsloth.ai/docs/models/qwen3.5/gguf-benchmarks, measured before their 5 March 2026 re-quantisation; None = not in that table)
QUANTS = [
    ("UD-IQ2_XXS", 10.7, 0.1846), ("UD-IQ2_M", 11.4, None), ("UD-Q2_K_XL", 12.2, 0.0970),
    ("UD-IQ3_XXS", 13.1, 0.0501), ("UD-IQ3_S", 13.6, 0.0457), ("Q3_K_S", 15.3, None), ("Q3_K_M", 16.4, 0.0324),
    ("UD-Q3_K_XL", 16.6, 0.0308), ("UD-IQ4_XS", 17.5, None), ("UD-IQ4_NL", 17.8, None), ("Q4_K_S", 20.7, None),
    ("Q4_K_M", 22.0, 0.0192), ("UD-Q4_K_XL", 22.2, 0.0137), ("Q5_K_M", 26.2, None), ("Q6_K", 28.9, 0.0041), ("Q8_0", 36.9, 0.0026),
]
PARAMS_B = 35.5                 # total parameters (billions)
ACTIVE_EXPERT_B = 2.1           # parameters in the 8 routed experts per token (of ~3B active; the rest is attention/shared, kept on the GPU)
# calibration: XDA Developers, RTX 3070 Mobile 8 GB, Qwen3.6-35B-A3B UD-IQ4_XS (16.5 GiB), --n-cpu-moe 28 of 40 layers, llama-bench default
# --ubatch-size 512: 32.8 tok/s decode, 341 tok/s pp512. That article does not state the CPU or RAM speed.
CAL_DECODE_EFF = 0.30           # decode / bandwidth upper bound. XDA's run implies 0.39 if its RAM was dual-channel DDR5-4800; 0.30 is deliberately lower
CAL_PREFILL_EFF = 0.32          # prefill / PCIe-transfer upper bound for ubatch 512 and PCIe 4.0 x16 (gives 356 tok/s for the XDA setup)


def ram_gb():
    class MEM(ctypes.Structure):
        _fields_ = [("l", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong), ("avail", ctypes.c_ulonglong),
                    ("tpf", ctypes.c_ulonglong), ("apf", ctypes.c_ulonglong), ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong), ("ext", ctypes.c_ulonglong)]
    m = MEM()
    m.l = ctypes.sizeof(MEM)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.total / 1e9, m.avail / 1e9


def gpu():
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,pcie.link.gen.max,pcie.link.width.max", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=20).stdout.strip().split(",")
        return out[0].strip(), float(out[1]) / 1024 * 1.048576, out[2].strip(), out[3].strip()
    except Exception:
        return "unknown", 8.0, "4", "8"


def ram_modules():
    try:
        ps = "Get-CimInstance Win32_PhysicalMemory | ForEach-Object { '{0},{1}' -f $_.ConfiguredClockSpeed, [math]::Round($_.Capacity/1GB) }"
        rows = [r.split(",") for r in subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=30).stdout.split()]
        return len(rows), float(rows[0][0])
    except Exception:
        return 1, 5600.0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ram-reserve", type=float, default=5.5, help="GB of RAM Windows and your usual apps keep (measured: 14 of 15.7 GB in use with a browser open)")
    ap.add_argument("--vram-reserve", type=float, default=2.0, help="GB of VRAM for the KV cache, compute buffers and the display")
    ap.add_argument("--ubatch", type=int, default=512, help="llama.cpp --ubatch-size (512 is the default and what the calibration used)")
    ap.add_argument("--drive", default="C:/")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    name, vram, pcie_gen, pcie_w = gpu()
    total, avail = ram_gb()
    modules, mts = ram_modules()
    channels = 1 if modules == 1 else 2
    ram_bw = mts * 8 / 1000 * channels * 0.75                   # GB/s: transfers x 8 bytes x channels x 75% achievable
    pcie_bw = {"3": 0.985, "4": 1.97, "5": 3.94}.get(pcie_gen, 1.97) * int(pcie_w) * 0.8
    print(f"GPU {name}, {vram:.1f} GB VRAM, PCIe gen{pcie_gen} x{pcie_w} (~{pcie_bw:.0f} GB/s usable)")
    print(f"RAM {total:.1f} GB total, {avail:.1f} GB free right now; {modules} module(s) at {mts:.0f} MT/s -> {channels} channel(s), ~{ram_bw:.0f} GB/s usable")
    free_disk = shutil.disk_usage(args.drive).free / 1e9
    print(f"Disk {args.drive} free {free_disk:.1f} GB   | RAM budget for the model: {total - args.ram_reserve:.1f} GB (total minus {args.ram_reserve} GB reserved)")
    print()
    print(f"{'quant':<12}{'file GB':>8}{'mean KLD':>10}{'in RAM GB':>11}{'fits RAM?':>11}{'decode tok/s':>14}{'prefill tok/s':>15}{'TTFT 1k/4k/8k prompt (s)':>28}")
    budget_ram = total - args.ram_reserve
    for q, gb, kld in QUANTS:
        on_gpu = min(gb, max(0.0, vram - args.vram_reserve))
        in_ram = gb - on_gpu
        frac = in_ram / gb
        bpw = gb * 8 / PARAMS_B
        token_gb = ACTIVE_EXPERT_B * bpw / 8
        decode_hi = ram_bw / max(token_gb * frac, 1e-6) * CAL_DECODE_EFF
        xfer = in_ram / pcie_bw                                 # seconds to push the CPU-resident experts over PCIe once per ubatch
        prefill_hi = args.ubatch / max(xfer, 1e-6) * CAL_PREFILL_EFF
        verdict = "yes" if in_ram <= budget_ram * 0.85 else ("tight" if in_ram <= budget_ram * 1.05 else "no")
        slow = {"yes": 1.0, "tight": 0.6, "no": 0.15}[verdict]  # a model that spills to the SSD page cache loses most of its speed
        dec = f"{decode_hi * slow * 0.65:.0f}-{decode_hi * slow:.0f}"
        pre = f"{prefill_hi * slow * 0.65:.0f}-{prefill_hi * slow:.0f}"
        ttft = "/".join(f"{n / (prefill_hi * slow):.0f}-{n / (prefill_hi * slow * 0.65):.0f}" for n in (1000, 4000, 8000))
        print(f"{q:<12}{gb:>8.1f}{(f'{kld:.3f}' if kld else '-'):>10}{in_ram:>11.1f}{verdict:>11}{dec:>14}{pre:>15}{ttft:>28}")
    print("\nTTFT excludes the image encoder: roughly +2 s if it runs on the GPU (+~1.2 GB VRAM), roughly +12-25 s on the CPU (estimate, not measured).")
    print("Speeds are estimates scaled from one published run (README.md); a file that does not fit in RAM spills to the SSD and is far slower than 'tight'.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

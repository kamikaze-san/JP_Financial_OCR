"""Download the minimal CUDA 13.4.3 packages listed in the approved plan from NVIDIA's redistributable manifest, check each SHA-256 against the manifest,
and merge them into one tree (toolchain/cuda). Nothing is installed system-wide."""
import hashlib
import json
import shutil
import urllib.request
import zipfile
from pathlib import Path

BASE = "https://developer.download.nvidia.com/compute/cuda/redist/"
PACKAGES = ["libcublas", "libnvvm", "cuda_nvcc", "libnvptxcompiler", "cccl", "cuda_cudart", "cuda_ctadvisor",
            "cuda_crt", "cuda_cuxxfilt", "cuda_nvml_dev", "cuda_profiler_api"]
root = Path(r"C:\Users\NewGr\llm\toolchain")
dl, out = root / "downloads", root / "cuda"
dl.mkdir(parents=True, exist_ok=True)
out.mkdir(parents=True, exist_ok=True)
manifest = json.load(urllib.request.urlopen(BASE + "redistrib_13.4.3.json"))
total = 0
for name in PACKAGES:
    w = manifest[name]["windows-x86_64"]
    target = dl / Path(w["relative_path"]).name
    if not target.exists() or target.stat().st_size != int(w["size"]):
        urllib.request.urlretrieve(BASE + w["relative_path"], target)
    h = hashlib.sha256(target.read_bytes()).hexdigest()
    assert h == w["sha256"], f"{name}: checksum mismatch"
    total += int(w["size"])
    with zipfile.ZipFile(target) as z:
        top = {n.split("/")[0] for n in z.namelist() if n.strip("/")}
        tmp = root / "unpack_tmp"
        shutil.rmtree(tmp, ignore_errors=True)
        z.extractall(tmp)
    for d in tmp.iterdir():
        for item in d.iterdir():
            dest = out / item.name
            if item.is_dir():
                shutil.copytree(item, dest, dirs_exist_ok=True)
            else:
                shutil.copy2(item, dest)
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"{name:20s} {int(w['size']) / 1e6:7.1f} MB  sha256 ok")
print(f"downloaded {total / 1e6:.0f} MB; tree at {out}")

"""Calibration text for expert-usage counts: for every dev gold page, the Stage-1 prompt, the PDF page's text layer and the 35B's own JSON answer.
Teacher-forcing this text through the model makes it route tokens the way generation of those answers does (decode-phase routing is what matters for speed).
Dev pages only; the sealed test and fresh set E are not touched."""
import json
import sys
from pathlib import Path

import fitz

sys.path.insert(0, r"C:\Users\NewGr\Downloads\JP_Parser")
from solution2.extract import stage1_prompt
from solution2.tdnet.snapshot import resolve_manifest

data = Path(r"C:\Users\NewGr\Downloads\JP_Parser\solution2\data\tdnet")
manifest = resolve_manifest(json.loads((data / "prepared" / "manifest.json").read_text(encoding="utf-8")), data)
pages = [m for m in manifest if m["split"] == "dev" and m["status"] == "gold"]
runs = [data / "eval_runs" / "dev_l35_dev26", data / "eval_runs" / "dev_l35_dev26b"]
prompt = stage1_prompt()
parts, used = [], 0
for m in pages:
    raw = None
    for r in runs:
        for f in r.glob(f"{m['docID']}_p{m['page_index'] + 1}/page{m['page_index'] + 1}_vlm_raw.json"):
            raw = f.read_text(encoding="utf-8")
    if raw is None:
        continue
    with fitz.open(m["pdf"]) as doc:
        text = doc[m["page_index"]].get_text()
    parts.append(f"{prompt}\n\n[PDF text]\n{text}\n\n[Answer]\n{raw}\n")
    used += 1
out = Path(r"C:\Users\NewGr\llm\runs\calib_dev.txt")
out.write_text("\n\n".join(parts), encoding="utf-8")
print(used, "pages,", len(out.read_text(encoding="utf-8")), "characters ->", out)

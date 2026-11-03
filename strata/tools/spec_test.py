"""One whole-page JSON read of the AVANTIA p9 page against the running llama-server; prints speed and an output hash."""
import sys, time, json, hashlib
sys.path.insert(0, r"C:\Users\NewGr\Downloads\JP_Parser")
sys.path.insert(0, r"C:\Users\NewGr\Downloads\JP_Parser\strata\shim")
import ollama
from solution2.extract import stage1_prompt
img = r"C:\Users\NewGr\Downloads\JP_Parser\solution2\data\tdnet\eval_runs\dev_l35_probe\140120261006546514_p9\images\140120261006546514_page_9_200dpi.png"
t = time.perf_counter()
r = ollama.chat(model="x", format="json", messages=[{"role": "user", "content": stage1_prompt(), "images": [img]}],
                options={"num_predict": int(__import__("os").environ.get("NP","4096")), "temperature": 0.0})
wall = time.perf_counter() - t
txt = r["message"]["content"]
print(f"wall {wall:.1f}s  chars {len(txt)}  md5 {hashlib.md5(txt.encode()).hexdigest()[:10]}")

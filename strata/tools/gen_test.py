"""Text-only long-prompt generation test against the running server: ~3.3k-token prompt, 300 generated tokens."""
import sys, time, json, os
sys.path.insert(0, r"C:\Users\NewGr\Downloads\JP_Parser\strata\shim")
import ollama
txt = "売上高は前年同期比で増加しました。営業利益は減少しました。" * 230
t = time.perf_counter()
ollama.chat(messages=[{"role": "user", "content": txt + "\n\n上の文章の続きを、会計用語を使って日本語で長く書いてください。"}], options={"num_predict": 300, "temperature": 0.0})
print(f"wall {time.perf_counter() - t:.1f}s")

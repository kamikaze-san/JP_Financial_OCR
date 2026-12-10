# Non-Chinese open-weight VLMs: consolidated results

Metric: **rows exact** = structure-blind match of numeric rows against text-layer gold (higher is better);
**pages with a number error** / **silent errors** = wrong numbers (must be 0 trusted); **time/page** = mean
first-read wall clock. All runs: first read only, repair off, greedy (temperature 0).

Two hardware/settings generations — do not compare times across them:

| | A. RTX 4060 laptop (source: `solution2/RESULTS.md` §1q, §1q-followups) | B. Apple M4 Pro, 273 GB/s (this repo, `benchmark_results/m4pro_2026-12-09_lmstudio_mlx.md`, 2026-12-09) |
| :-- | :-- | :-- |
| Pages | 19 dev pages, 477 gold rows | 4 dev pages (AVANTIA p9/p10, G-ライズ p6/p7), 92 gold rows |
| Runtime | Ollama, Q4/e4b quants, 8 GB GPU | LM Studio :1234 (GGUF + MLX) or scratch mlx_vlm server :8899 |
| Read | whole-page JSON @200 dpi, or bands @300 dpi | whole-page Markdown @200 dpi |
| Thinking | explicit `--think on\|off` | Inkling `off`; Gemma/Muse model default |

## A. RTX 4060 laptop, Ollama (RESULTS.md §1q)

| Model (vendor) | Read / thinking | Rows exact | Pages with a number error | Time/page mean |
| :-- | :-- | --: | --: | --: |
| Nemotron-3.5-bolt e4b (NVIDIA) | bands / **on** | **472/477 (99.0%)** | **0** | 58.1 s |
| Nemotron-3.5-bolt e4b (NVIDIA) | bands / off | 447/477 (93.7%) | 10 | 36.1 s |
| Nemotron-3.5-bolt e4b (NVIDIA) | JSON / on | 443/477 (92.9%) | 6 | 26.1 s |
| Ministral-3 3B (Mistral) | bands / default | 419/477 (87.8%) | 17 | 33.5 s |
| Gemma 4 e2b QAT (Google) | Markdown/HTML plain prompts, thinking off, 200 dpi | 76–88% | — | 7–18 s |
| Gemma 4 e4b / e2b (Google) | any | could not see images at all via Ollama 0.40.11 (known Ollama bug) | — | — |

No configuration in §1q had a page the verifier trusted with a wrong number.

## B. Apple M4 Pro 48 GB, 273 GB/s (2026-12-09) — full dev split, 26 gold pages

Whole-page Markdown @200 dpi, no repair, greedy; one model resident at a time, `--num-ctx 8192`, batched
via `--concurrency`. 4-page-sample TTFT in the detailed log (`m4pro_2026-12-09_lmstudio_mlx.md`).

| Model (vendor) | Backend | Rows exact (of all 767 dev gold rows) | Pages trusted (of 26) | Silent errors | Time/page |
| :-- | :-- | --: | --: | --: | --: |
| Muse-Glimmer 30B IQ3_XXS | LM Studio (GGUF) | **758/767 (98.8%)** | **25/26** | 0 | 124 s (c=1) |
| Inkling-2-Mini 4bit (Thinking Machines, rel. 2026-11-20) | scratch mlx_vlm :8899 | 710/767 (92.6%; 1 page genuine model failure) | 2/26 (22 flagged) | 0 | 57.5 s (c=2) |
| Gemma 4 26B A4B 4bit (Google) | LM Studio (MLX) | 664/767 (86.6%; incl. 1 re-run page) | 6/26 (19 flagged) | 0 | **10.0 s** (c=4) |

Caveats for B: LM Studio's server layer may add overhead vs the raw engine (not measured); Inkling-2 is
brand new and LM Studio cannot load its architecture, so its path is likely unoptimized; Inkling TTFT is a
`max_tokens=1` approximation (no streaming from the scratch server, hence no decode tok/s). "Pages trusted"
= v2 verifier vouched (no failed equation, ≥95% of numeric cells in a balanced equation).

## Takeaways

- Best accuracy: Nemotron-3.5-bolt e4b in bands with thinking on (A) and Muse-Glimmer 30B (B) — both
  99.0% / 96.7% of rows, zero wrong numbers vouched.
- Best speed: Gemma 4 26B A4B on the M4 Pro (13.6 s/page, 2.2 s TTFT) — note Gemma 4 failed via Ollama on
  the laptop but works via LM Studio MLX here.
- New on this Mac and worth watching: Inkling-2-Mini (accurate, but every page flagged for a missing/extra
  row, and slow on its current runtime).

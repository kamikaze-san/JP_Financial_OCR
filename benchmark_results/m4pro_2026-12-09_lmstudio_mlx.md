# Local Apple Silicon run: Gemma 4 26B A4B, Inkling-2-Mini, Muse-Glimmer 30B (2026-12-09)

First-read comparison on this Mac, whole-page **Markdown** (`--format markdown`), 200 dpi, no repair loop.
Same 4 dev pages for every model, one request at a time. Hardware: Apple M4 Pro, 273 GB/s memory bandwidth
(Apple spec). Single runs on 4 pages — directional, not a sealed test.

## Results

The 4 pages: AVANTIA p9/p10 (J-GAAP) and G-ライズ p6/p7 (IFRS) from the TDnet dev sample — 92 gold rows with
numbers in total.

| Model | Served via | Rows exact | Pages trusted | Silent errors | Time/page | TTFT | Decode |
| :-- | :-- | --: | --: | --: | --: | --: | --: |
| Muse-Glimmer 30B IQ3_XXS (GGUF) | LM Studio :1234 | **89/92 (96.7%)** | **4/4** | 0 | 126 s | ~127 s * | ~12 tok/s |
| Inkling-2-Mini 4bit (MLX) | scratch mlx_vlm server :8899 | 88/92 (95.7%) | 0/4 (all flagged) | 0 | 87 s | ~14.5 s † | n/a † |
| Gemma 4 26B A4B 4bit (MLX) | LM Studio :1234 | 80/92 (87.0%) | 1/4 (3 flagged) | 0 | **13.6 s** | **2.2 s** | ~71 tok/s |

- **"Pages trusted"** = the v2 verifier vouched for the page: no failed accounting equation, nothing
  unparseable, and ≥95% of numeric cells covered by a balanced equation. Trusted pages need no review;
  "flagged" pages are `needs_review` (here: missing/extra rows). **"Silent errors"** = a wrong number the
  verifier trusted anyway — zero for all three models; every miss was caught (`true_flag`).
- Muse p9 shows 3 "misplaced" rows in the row comparison but `wrong_before: 0`: that is a label-matching
  artifact of the structure-blind scorer (row labels differed from gold), not wrong numbers. The parser
  does not correct anything; trust comes from the numbers balancing, not from the markdown parser.

**Thinking setting per model (not uniform):** Inkling ran with `--think off`; Gemma and Muse with
`--think default` (each model's own template default). The shim forwards `think` as
`chat_template_kwargs.enable_thinking` only with `SHIM_LLAMA_CPP=1` (used for the mlx_vlm server); against
LM Studio (`SHIM_LLAMA_CPP=0`) it is dropped. Muse-Glimmer's template uses `reasoning_strength`, which the
flag does not map to.

## TTFT / decode caveats

- Gemma and Muse TTFT come from **streaming** responses (time to first chunk) on LM Studio. Muse's TTFT
  includes loading the 13 GB GGUF on first call; steady-state TTFT is lower. Decode tok/s counts streamed
  chunks (~1 chunk/token, approximate).
- **Inkling has no decode number because the scratch mlx_vlm server does not stream** — only wall-clock per
  page exists there. Its TTFT is a `max_tokens=1` approximation (prefill + 1 token, model warm), not a true
  streamed first-token time. Its "loop" model also emits reasoning text even with thinking off; the server
  wrapper strips the special tokens.

## Serving caveats

- Gemma and Muse were served by **LM Studio's local server**; the server layer and its defaults can add
  overhead versus calling the raw engine directly (community reports of measurable tok/s loss vs raw
  llama.cpp/mlx-lm; not measured here), so treat their times as an upper bound.
- **Inkling-2-Mini is brand new** (Thinking Machines Lab, released 2026-11-20): LM Studio could not load its
  `inkling2_loop` architecture at all, and mlx-vlm support for it only landed in recent upstream PRs — its
  runtime path is likely not yet optimized, so 87 s/page may improve with a better-supported runtime.

## How to reproduce

```bash
# venv: uv venv /tmp/jpocr --python 3.12 && uv pip install --python /tmp/jpocr/bin/python -r requirements.txt
# Gemma / Muse (LM Studio serves both GGUF and MLX on :1234):
PYTHONPATH=strata/shim LLAMA_SERVER=http://127.0.0.1:1234 SHIM_LLAMA_CPP=0 \
  /tmp/jpocr/bin/python -m solution2.tdnet eval --data-dir solution2/data_sample/tdnet --split dev \
  --model gemma-4-26b-a4b-it-mlx --format markdown --no-repair \
  --docs 140120261006546514 140120261014550624 --run-name g4a4b_md
# Inkling: serve with mlx-vlm 0.8.2 (scratch server, not in repo):
#   python mlx_server.py ~/.lmstudio/models/lmstudio-community/Inkling-2-Mini-MLX-4bit 8899
PYTHONPATH=strata/shim LLAMA_SERVER=http://127.0.0.1:8899 SHIM_LLAMA_CPP=1 \
  /tmp/jpocr/bin/python -m solution2.tdnet eval --data-dir solution2/data_sample/tdnet --split dev \
  --model inkling-2-mini --format markdown --no-repair --think off \
  --docs 140120261006546514 140120261014550624 --run-name inkling_md
# Muse: imported once with `lms import -y --user-repo bartowski/Muse-Glimmer-30B-GGUF <path to IQ3_XXS.gguf>`
#   (weights in ~/Downloads/halo-data/glimmer/iq3-gguf/, with mmproj); then as above with
#   --model muse-glimmer-30b@iq3_xxs
```

Raw reports (git-ignored): `solution2/data_sample/tdnet/eval_dev_{g4a4b_md,inkling_md,muse_md}.{json,txt}`.
TTFT probe script (streaming, scratch): `/tmp/probe_vlm.py`.

## Code changes made for this run (uncommitted)

- `strata/shim/ollama.py`: sends `"model"` in the request body (LM Studio 400s without it; llama-server
  tolerated its absence); `SHIM_LLAMA_CPP=0` drops llama.cpp-only `chat_template_kwargs`.
- `solution2/formats.py`: `MarkdownCropReader` + `markdown_crop_prompt` (JSON-free repair reader for
  models/servers without JSON mode, e.g. diffusion LLMs); `think` passthrough on `MarkdownBandReader`.
- `solution2/edinet/eval.py`, `solution2/tdnet/__main__.py`: `--repair-reader {auto,json,markdown}`.

`python -m pytest -q`: 174 passed.

Not run yet: gemma-4 QAT variant, gemma-4-E4B, DiffusionGemma (256-token output cap → bands only).

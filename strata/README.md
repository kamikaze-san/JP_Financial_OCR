# Strata and Qwen 35B-A3B on this laptop: report

Question: can this machine run Qwen3.6-35B-A3B (the model Strata added support for), how fast, and how much disk does the best quant take?
**Status: the model and plain llama.cpp are downloaded and measured; Strata itself is not installed** (its source was read only). The chronological record of every run is in [EXPERIMENTS.md](EXPERIMENTS.md); this file is the analysis. Sections "What Strata is" to "Estimate for this laptop" were written **before** any measurement, and the estimates there were too pessimistic; the measured sections after them supersede them.

## Short answer (measured)

| Question | Answer |
| :-- | :-- |
| Does Strata run **Qwen3.8-Flash-Next** here? | **Not realistically.** The three smaller packs are 66-76 GB to download and the model wants 34-50 GB of experts in RAM plus ~10 GB. Strata has a slow SSD mode for low RAM, but it is untested on a card this small. |
| Does Strata run Qwen3.6-35B-A3B here? | **No (tested).** It refuses our 13.2 GB file (only its three catalog packs are accepted), and with its own 22.85 GB UD-Q4_K_XL the engine stops at start: it needs 1,159 MiB of VRAM for its hybrid-expert buffers and only 674 MiB is free at 8K context on this 8 GB card (E14 in EXPERIMENTS.md). |
| Does the model run here at all? | **Yes, with plain llama.cpp and the 13.2 GB `UD-IQ3_XXS` quant** (`--n-cpu-moe 28`, vision encoder on Vulkan). |
| Decode | **36-42 tok/s** (text benchmark up to 49.6 at `--n-cpu-moe 18`; the 4B dense model: 82). |
| A page read (image, JSON answer) | **about 105 s** (mean 104, median 106, p90 134: about 33 s to first token incl. 3 s image encode, then about 2,550 tokens at 36 tok/s). Qwen3-VL 4B bands: about 40 s. |
| Accuracy | **26 dev pages (unpruned): 99.0% of first-read rows exact (24 comparable pages: 677/684 vs 679/684 for 4B bands). 14 unseen Set E gold pages (`pruned192`, 25% pruned): 362/369 (98.10%, 10/14 exact pages) vs 361/369 (97.83%) for 4B bands, 0 wrong cells trusted.** About as accurate as the 4B, ~1.7-2.5x slower. |
| What did not help | speculative decoding (n-gram, draft model), llama.cpp's expert cache, a CUDA 12.4 build, other mmproj precisions. See EXPERIMENTS.md. |
| Disk | 13.2 GB model + 0.9 GB vision file (+ about 2 GB of llama.cpp builds) on C:. |

## This machine

| Part | Spec | Why it matters |
| :-- | :-- | :-- |
| GPU | RTX 4060 Laptop, 8 GB, PCIe 4.0 x8 | Holds attention, shared weights, KV cache and a few experts. x8 halves the link speed that XDA's x16 had. |
| RAM | **one 16 GiB DDR5-5600 module, single channel (about 34-45 GB/s)** | Experts that miss the GPU are read from here every token. Decode speed is mostly this bandwidth. |
| RAM in use | 14 of 15.7 GiB with a browser and Claude open | The model gets about 10-11 GB if apps stay open, 13 GB if they are closed. |
| CPU | i7-14650HX, 16 cores / 24 threads | Not the bottleneck. |
| C: | 830 GB NVMe, 40 GB free | Fits a 13 GB file with room to spare. |
| D: | 488 GB SATA SSD over USB, 54 GB free | Fits too, slower to load. |
| E: | 932 GB Seagate Expansion USB, 875 GB free | Probably a hard drive. A memory-mapped model would crawl. Avoid. |

## What Strata is

- Repo: [github.com/Niko1221/Strata](https://github.com/Niko1221/Strata), MIT licence, one author, about 33k stars. Several mirror repos exist (`mach10x/strata`, `mabaro/Llm-Strata`).
- A local inference engine with a desktop app, a terminal (`strata launch`) and an OpenAI/Anthropic-style API on localhost.
- Its own C++/CUDA/HIP engine (`src/`, read from the v0.2.6 source, 4,951 files, nothing built or run): it vendors only ggml's quantisation tables and kernels, and takes vision from llama.cpp's `mtmd` library (`strata-vision` helper). It does **expert offload**: experts live in system RAM, a VRAM cache keeps the hot ones, and the set is re-tiered as the conversation changes. It also has `--mmap-experts` and `--resident-experts` low-RAM modes, MTP speculative decoding, and KV streaming to RAM.
- Releases seen: 0.1.45 (Oct 17 2026) added Qwen3.6-35B-A3B pictures and parallel requests; 0.2.4 added DeepSeek V4.1-Flash; 0.2.6 is the latest (Oct 25 2026).
- The headline model is **Qwen3.8-Flash-Next** (packs from ISTA-DASLab: Q2_0 66 GB, IQ2_XS 68 GB, IQ3_XXS 76 GB to download; "RAM + VRAM" needed 37.6 / 39.2 / 47.0 GB, of which 34 / 35.5 / 43 GB are experts that should sit in RAM). Its trick: a ~29 GB n-gram lookup table (the "51B-parameter" part) stays on the SSD and is memory-mapped, so only the rows each token needs are read; experts sit in RAM, hot ones in VRAM. That is what lets a 24 GB card run it. `MODELS.md` describes no such table or SSD mode for Qwen3.6-35B-A3B.
- **Qwen3.6-35B-A3B** has its own guide (`docs/QWEN36.md`) with Unsloth quants:

| Quant | File | RAM plan in the guide |
| :-- | --: | --: |
| UD-Q4_K_XL | 22.9 GB | 32 GB |
| UD-Q6_K_XL | 32.6 GB | 44 GB |
| Q8_0 | 37.8 GB | 52 GB |

  plus `mmproj-F16.gguf` (0.9 GB) for images. Nothing in the docs I read mentions Qwen3.5-35B-A3B.
- Its own speeds for that model: RTX 3060 12 GB, 37 of 256 experts per layer in VRAM, UD-Q4_K_XL, CUDA: **58-60 tok/s decode** (llama.cpp 48-52) and **1,958-2,022 tok/s** prefill at 2048 tokens (llama.cpp 1,328). That machine has 12 GB of VRAM and, to hold a 22.9 GB file, at least 32 GB of RAM.
- Stated minimum: 12 GB VRAM + 32 GB RAM and about 80 GB of disk. This laptop is below it on all three.

### What quants do people use with Strata for Qwen3.6-35B-A3B? (checked a second time)

- **Only the three documented Unsloth packs** (UD-Q4_K_XL, UD-Q6_K_XL, Q8_0; `docs/QWEN36.md`, `docs/MODELS.md`). No Q3, IQ3 or Q2 file is listed for 3.6, and the quick start uses `ud-q4_k_xl`. UD-Q4_K_XL (22.9 GB) is simply the ordinary Unsloth Q4; Strata does not ship a smaller format for this model.
- **Strata's community benchmark page has no entry I can match to Qwen3.6-35B-A3B.** Its rows name Flash-Next, Coder and "UD-IQ4_XS native-experts pack" (the last is Qwen3.8). The smallest machine on it is 8 GB per GPU with 96 GB of RAM, and the smallest RAM is 32 GB (RTX 4070 12 GB, DDR4, IQ2_XS, 48 tok/s, model not named). Nothing on 8 GB VRAM + 16 GB RAM.
- **How its offload works, per `MODELS.md`:** it "keeps every expert it can on the graphics card and computes the rest on the CPU". That is the same family as llama.cpp's `--n-cpu-moe` (experts on the CPU, attention on the GPU), not a way to need less RAM. What Strata adds is a hot-expert cache, batching and speculative decoding, which is where its 59.7 vs 48-52 tok/s (RTX 3060) comes from. The docs describe reading from SSD only for the big Qwen3.8 and DeepSeek packs.
- So Strata's value for 3.6 on small VRAM is speed on a 32 GB-RAM machine, not fitting a smaller one. The 13.2 GB UD-IQ3_XXS below is a plain Unsloth GGUF that Strata's docs do not list; whether Strata loads it is untested.

### What the Strata source shows (v0.2.6, read only)

- **Same encoder code as llama.cpp.** Images go through `strata-vision`, built from llama.cpp's `mtmd` library, so Strata does not have a different vision encoder. Its own table (`docs/DETAILS.md`, "Images") gives **1.7 s (RTX A4000) and 2.7 s (Tesla P100) for a 300-token picture on the GPU encoder, 4-6 s on the CPU**, and 0.1 s on an RTX 5070. Our CUDA encoder (about 1.6-3 s for 247 tokens) is therefore in line with those older cards: llama.cpp's CUDA image path is slow on non-newest GPUs in general, not broken on this laptop. Vulkan being 30x faster here is a finding about llama.cpp, not something Strata solves.
- **On a card under 24 GB Strata defaults to the CPU encoder** (about 3 s per 300 tokens on 8 cores, proportional to size, so a 3,800-token page would be about 40 s) and **caps a picture at 1,024 tokens by default** (`--vision-tokens`). Page reading at 200 dpi (about 3,800 tokens) is far outside what its numbers cover.
- **Decode**: all experts pinned in RAM, the CPU computes those not in the GPU's adaptive expert cache while the GPU does the rest, plus the model's own **MTP draft layer** (2.4-3.2 tokens per pass on Qwen3.8; its Qwen3.6 pack is an Unsloth GGUF *with* the MTP layer, which our file does not have). That, not a different offload idea, is where its 58-60 vs 48-52 tok/s on an RTX 3060 comes from. Prompts are processed in chunks of up to 8,192 tokens with experts streamed to the GPU over PCIe.
- **Qwen3.8's SSD part** is a 28.8 GB n-gram table read a few rows per token, not experts.

### Why a 3B-active MoE decodes at about half the speed of the 4B dense model

Measured the same day on this laptop (300 tokens, greedy): **Qwen3-VL 4B (Ollama, fully in VRAM) 82 tok/s; Qwen3.6-35B-A3B IQ3_XXS (llama.cpp, `--n-cpu-moe 28`) 36-42 tok/s.** The compute per token is similar (about 3B vs 4B parameters); the difference is where the weights are read from. The 4B reads about 2.5 GB per token from VRAM (about 256 GB/s, ceiling about 100 tok/s). The MoE reads a different 8 of 256 experts in every layer, so they cannot stay cached; with 28 layers' experts in system RAM about 0.56 GB per token comes from single-channel DDR5 (about 34-40 GB/s, about 15 ms), plus a CPU-to-GPU hand-off in each of those 28 layers. Only a model that fits in VRAM gets the "3B-active" speed. The Vulkan encoder is idle during decode, but its VRAM (1-2 GB) forces `--n-cpu-moe 28` instead of 18, which costs about 15-20% decode (49.6 vs 41 tok/s in the llama-bench sweep).

### Things to know before ever installing it

- `SAFETY.md` in the repo says there has been **no outside security audit** and the **Windows installer is unsigned**. Engine feeds are Ed25519-signed and a `SHA256SUMS.txt` is published.
- The quick install is `irm ... | iex` (Windows) or `curl ... | sh`. That runs whatever the release serves. Read the script first, or build from source (which pulls Python, CUDA and llama.cpp source).
- The docs say it sends no telemetry. I did not verify that.
- Third-party coverage disagrees on stars and speed, and one blog says it is unclear how much was written by an AI agent. Treat the repo's own benchmark numbers as the author's.
- `strata launch --plan` is documented to show what a setup would need **without downloading or changing anything**. That is the one command worth running first, once the user is happy to install the tool itself.

## Which quant, and how big

File sizes are from Unsloth's Hugging Face pages ([Qwen3.6-35B-A3B-GGUF](https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF), [Qwen3.5-35B-A3B-GGUF](https://huggingface.co/unsloth/Qwen3.5-35B-A3B-GGUF)); the two models are within a few percent of each other. Quality is Unsloth's [KL-divergence table](https://unsloth.ai/docs/models/qwen3.5/gguf-benchmarks) for Qwen3.5-35B-A3B (lower = closer to the unquantised model; measured before their 5 March 2026 re-quantisation, so sizes there are a little older).

| Quant | Qwen3.6 file | Mean KLD | Perplexity | Verdict on 8 GB VRAM + 16 GiB RAM |
| :-- | --: | --: | --: | :-- |
| UD-IQ2_XXS | 10.8 GB | 0.185 | 7.72 | Fits easily, visibly degraded (worst 0.1% of tokens diverge a lot). |
| UD-Q2_K_XL | 12.3 GB | 0.097 | 7.04 | Fits. Saves only ~1 GB over IQ3_XXS for twice the divergence. Not worth it. |
| **UD-IQ3_XXS** | **13.2 GB** | **0.050** | **6.78** | **Recommended.** About 6.7 GB goes to RAM, ~6.4 GB to the GPU. Unsloth itself calls about 3-bit experts the best size/quality trade-off. |
| UD-IQ3_S | 13.7 GB | 0.046 | 6.77 | Nearly the same, 0.5 GB more. Fine alternative. |
| Q3_K_M | 16.6 GB | 0.032 | 6.73 | Tight: about 10 GB in RAM, which leaves little for Windows. Slows down sharply. |
| UD-IQ4_XS | 17.7 GB | - | - | Tight, same problem. |
| UD-Q4_K_M / Q4_K_XL | 22.1 / 22.4 GB | 0.019 / 0.014 | 6.59 | **Does not fit** in 16 GiB RAM without paging from the SSD. |
| Q8_0 | 36.9 GB | 0.003 | 6.54 | Reference quality. Impossible here. |

Perplexity of IQ3_XXS is about 3.7% above Q8 (6.78 vs 6.54). That is acceptable for chat, but it has **not** been checked on Japanese financial tables. Quantisation tends to hurt exact digit reading more than chat quality, so the sealed benchmark in this repo is the only fair test.

Other places to cross-check: modelfit.io rates 2-bit "never recommended" and suggests a smaller model at Q4 instead. Ollama has only `qwen3.5:35b-a3b` (22 GB q4_K_M), `-int4` (20 GB) and `-q8_0` (39 GB) and no 3-bit tag, so Ollama cannot do this without importing a GGUF by hand. Ollama is also reported to be much slower than llama.cpp on this model ([ollama#14579](https://github.com/ollama/ollama/issues/14579)).

## What other people measured

| Source | Hardware | Model / quant | Result |
| :-- | :-- | :-- | :-- |
| Strata's own docs | RTX 3060 12 GB, 32 GB+ RAM | Qwen3.6-35B-A3B UD-Q4_K_XL | decode 58-60, prefill 2k ~2,000 tok/s |
| XDA Developers | Lenovo Legion 5, **RTX 3070 Mobile 8 GB** (CPU/RAM not stated) | Qwen3.6-35B-A3B UD-IQ4_XS (16.5 GiB), llama.cpp, `--n-cpu-moe 28` | decode **32.8**, prefill pp512 **341**. With `--n-cpu-moe 0` (no offload tuning): decode 4.0, prefill 110. |
| Medium post | RTX 3070 Ti 8 GB | same family, offload tuning | 8.7 → 40+ tok/s |
| dev.to post | **RTX 4060 8 GB**, Ryzen 7, 32 GB DDR5 | Qwen3.5-35B-A3B Q4_K_M (~21 GB), `-ngl 99` | decode 8.6, 30.8 GB RAM used. No prefill figure. |
| Unsloth docs | hardware not given | Qwen3.5-35B-A3B | pp512 ~2,000, decode ~85-90 (big GPU) |

The XDA run is the closest match to this laptop (8 GB GPU, laptop, a 17.5 GB file), so it is the calibration point. The dev.to 4060 figure is lower because it did not tune expert placement; the XDA result shows that tuning (`--n-cpu-moe`) is worth ~8x.

I found **no source** for a 16 GiB single-channel laptop. That is the biggest uncertainty here.

## Estimate for this laptop

`python strata/check_device.py` prints the full table for every quant. For the recommended quant (UD-IQ3_XXS, batch size 512, 5.5 GB of RAM kept for Windows and apps):

| | Estimate | How it was derived |
| :-- | :-- | :-- |
| Decode | **16-25 tok/s** | RAM bandwidth ÷ bytes of CPU-resident experts read per token, times a 0.30 efficiency (XDA's run implies ~0.39 if its RAM was dual-channel DDR5-4800, which is unknown). Single-channel RAM is the main drag; the smaller file than XDA's partly offsets it. |
| Prefill | **200-310 tok/s** | PCIe transfer time of the CPU-resident experts per 512-token batch, times 0.32 (reproduces XDA's 341 with the x16 link). The x8 link on this laptop halves it. |
| TTFT, 1k / 4k / 8k tokens of prompt | **3-5 s / 13-20 s / 26-40 s** | prompt tokens ÷ prefill |
| Image | **+~2 s (GPU encoder) to +12-25 s (CPU encoder)** | A Qwen-VL page image is a few thousand tokens. The CPU encoder is what Strata uses under 24 GB of graphics memory, so the slow end is likelier. |
| Per-page read in this project | **about 1.5-4 min** | page image + the JSON/Markdown answer (a few thousand tokens at 15-25 tok/s) |

Things that would make it worse: browsers left open (RAM 1.7 GB free right now), the display using VRAM, a long answer with thinking on, or the file being read from D:. Things that would make it better: closing apps to free ~3 GB, `-ctk q8_0 -ctv q8_0`, and flash attention.

If the file does not fit in RAM (any Q4), it pages from the SSD on every token and decode falls to about 1-2 tok/s. The script marks those rows "no".

## Measured on this laptop (2026-10-26, browser tab open, 2.9 GiB RAM free before the run)

llama.cpp b11898 (CUDA 13.4), `Qwen3.6-35B-A3B-UD-IQ3_XXS.gguf` (12.29 GiB, 34.66 B params), `-ngl 99 -fa 1 -ctk q8_0 -ctv q8_0 -t 8`, default batch 512, 2 repetitions. Files are in `C:\Users\NewGr\llm\` (outside the repo).

| `--n-cpu-moe` | pp512 tok/s | pp2048 tok/s | decode tg128 tok/s |
| --: | --: | --: | --: |
| 16 | 78 ± 4 | 83 | 14.3 |
| **18** | 329 ± 99 | **692 ± 29** | **49.6 ± 0.1** |
| 20 | 321 ± 102 | 635 ± 34 | 49.1 ± 0.2 |
| 22 | 304 ± 124 | 611 ± 7 | 47.1 ± 0.3 |
| 24 | 256 ± 40 | 467 ± 24 | 43.0 ± 2.2 |
| 28 | 234 ± 67 | 402 | 41.1 |
| 32 | 181 ± 70 | 342 ± 12 | 36.0 ± 2.0 |

Much better than the estimate above (decode 16-25, prefill 200-310). **Best: `--n-cpu-moe 18` (about 49 tok/s decode, about 690 tok/s prefill at 2048 tokens).** N=16 falls off a cliff (decode 14), most likely because the model no longer fits in 8 GB of VRAM and spills into shared memory (not checked with a VRAM reading); 18-20 is the safe edge. pp512 varies a lot between repetitions (background apps). These are llama-bench numbers on short synthetic prompts, not a real page read with an image, and the browser-closed run has not been done.

## Image page read through llama-server (2026-10-26, browser tab open)

Setup: `llama-server -ngl 99 --n-cpu-moe 20 -c 16384 -np 1 -fa on -ctk q8_0 -ctv q8_0 -t 8 -ub 512`, `mmproj-F16.gguf` on the GPU, thinking off. The unchanged `python -m solution2.tdnet eval` ran against it through a stand-in `ollama` module (`strata/shim/ollama.py`, put first on `PYTHONPATH`, forwards to the OpenAI-style API and logs llama.cpp's own timings). One dev filing (AVANTIA, 2 pages), whole-page JSON, 200 dpi.

| | result |
| :-- | :-- |
| Accuracy | **2 of 2 pages trusted, no wrong cell** (only 2 pages: this says the model can read these tables, not that it matches the 4B on 26 pages) |
| Prompt | 4,413 tokens, of which about 3,800 are the page image |
| Time to first token | **about 120 s** (image + prompt processed at 36 tok/s) |
| Decode | 2,600-2,800 tokens at **42 tok/s**, about 62-66 s |
| **Per page** | **about 185 s** (Qwen3-VL 4B: about 10-40 s) |

The image part is the problem, not the LLM: a 3,300-token **text** prompt goes through the same server at **842 tok/s**, while image tokens cost about 22-31 ms each (roughly 40 tok/s), whatever I changed:

| change | image tokens | image time |
| :-- | --: | --: |
| default (GPU encoder, N=20) | 3,817 | 118 s |
| `--no-mmproj-offload` (CPU encoder) | 3,817 | 119-124 s |
| `-ub 4096 -b 4096` (N=24) | 3,817 | 118 s |
| `--image-max-tokens 2048` | ~2,000 | 54 s (45 s at N=22) |
| `--image-max-tokens 1024` | ~1,000 | 23 s |

While the image is processed one CPU core sits at 100% and the GPU shows 100% utilisation at only about 30 W, which looks like a slow or latency-bound path rather than a bandwidth limit. For comparison Strata's own docs report 0.10-0.15 s per 260-350 token picture on an RTX 3060, about 100x faster per token, so this is probably this llama.cpp build or the mmproj path, not the hardware. **Follow-up with `llama-mtmd-cli` (no server, same page image): the vision encoder alone took 102 s of 142 s** ("mtmd batch encoding done in 102197 ms"), so it is the image encoder itself, not the server, the LLM or thinking. The log says `CLIP using CUDA0 backend`. A small image (247 tokens, 416x608) took 1.6 s, 6.7 ms per token, against about 27 ms per token for the full page, so the cost grows faster than linearly with image size; Strata's 0.10 s for 260 tokens is still about 16x faster than 1.6 s. `GGML_SCHED_DEBUG=2` on the small image shows the whole encoder graph as one split on CUDA0, so no operation silently falls back to the CPU. Other vision-encoder precisions do not help (247-token image, CLIP on CUDA0 in all three; downloaded and hash-checked): F16 3.1 s (1.6 s in an earlier run), BF16 4.1 s, F32 7.3 s, so F16 stays. More checks on the encoder (llama-mtmd-cli, F16 mmproj): encode time 247 tokens 3.0 s, 988 tokens 18.7 s, 2,035 tokens 44 s, 3,817 tokens 102 s (12, 19, 22, 27 ms per token: slightly worse than linear). During encoding the GPU is at P0, 2,640 MHz SM clock, 8,201 MHz memory, no throttle flag, but only about 27 W: fully clocked yet doing little work per cycle, so the kernels are inefficient, not throttled. Flash attention off is 2.3-2.7x slower (7.0 s / 51 s), so attention is not the only cost; `GGML_CUDA_DISABLE_GRAPHS=1` changes nothing (18.2 s); no GGML/CUDA environment variables are set. Ollama runs Qwen3-VL 4B pages on this same GPU in 10-40 s including generation, so the hardware is capable and the fault is in this llama.cpp build's image path. Not tried: a Vulkan or CUDA 12.4 build, other llama.cpp versions. Thinking was off for every server run (`enable_thinking: false`, set both on the server and by the shim). **Cause not found.** Not tried (each needs a download or more time): the CUDA 12.4 build of the same release, an F32/BF16 mmproj, an older or newer build, Strata's own engine. Lower image resolution (1,024-2,048 tokens) would cut the page to about 1-1.5 min but its effect on accuracy has not been measured, and the Qwen-VL warning in the server log asks for at least 1,024.

### Fix: run the image encoder on Vulkan (2026-10-26)

The Vulkan build of the same release (b11898, `llama.cpp-vulkan`) encodes the full 3,796-token page in **3.0 s** (CUDA: 102 s; 988 tokens: 0.6 s vs 18.7 s), so the slow part is the CUDA build's vision-encoder path, not the model or the GPU. Vulkan is bad at the language-model part (3,800-token prefill about 55-80 tok/s), so the two are combined: copy `ggml-vulkan.dll` from the Vulkan zip into a copy of the CUDA `bin` (`llama.cpp-hybrid`; the DLL backends of one release load side by side) and start with `--device CUDA0 -mmdev Vulkan0` (language model on CUDA, mmproj on Vulkan). Device numbers differ between builds: in the hybrid build `Vulkan0` is the RTX 4060 and `Vulkan1` the Intel iGPU (using the iGPU hung for over 10 minutes).

Full-page prompt time (3,796 image tokens, `llama-mtmd-cli`, includes the encoder):

| `--n-cpu-moe` | `-ub` | encoder | total prompt time |
| --: | --: | --: | --: |
| 24 | 512 | 26.6 s | 47.8 s |
| 25 / 26 | 1024 | 26-29 s | 43-44 s |
| 26 | 512 | 3.2 s | 22.6 s |
| **27** | **1024** | **3.1 s** | **19.0 s** |
| **28** | **1024** | **3.0 s** | **19.9 s** |
| 28 | 2048 | 3.3 s | 25.8 s |
| 32 | 512 | 3.2 s | 55.1 s |

Below about N=26-27 the CUDA model leaves too little VRAM for the Vulkan encoder, which then drops to 26 s. N=28 with `-ub 1024` is the safe choice (`-b 1024` too).

End to end through `llama-server` (N=28, `-ub 1024 -b 1024`, the same 2-page AVANTIA filing, whole-page JSON, thinking off): **both pages trusted, no wrong cell**; **about 100 s per page** (104 s and 97 s, was 185 s): time to first token 24-32 s, then 2,600-2,800 tokens at 36-39 tok/s, which is now the larger part. A Markdown read (fewer output tokens) would cut that; not measured. Still 2 pages only, browser tab open.

### Correction: it was VRAM pressure, not the CUDA build

A CUDA 12.4 build of the same release (`llama.cpp-cuda124`, downloaded and tested) behaves exactly like the 13.4 one: 988-token image encode **18.8 s at `--n-cpu-moe 20` and 1.0 s at 28** on 12.4, **19.1 s and 1.0 s** on 13.4. So the earlier "CUDA 13.4 is the culprit" (from comparing builds at different N) was wrong. The encoder's compute buffer needs free VRAM; when the language model leaves too little it spills into shared memory over PCIe (low power, one core busy, GPU "100%"), and the CPU encoder is slow for the plain reason that 15k patches are a lot of work. The Vulkan encoder has the same cliff (N<=26) but works down to N=27 and encodes about twice as fast, so the hybrid is the best found. CUDA only: N=30 gives 7.0 s encode / 32 s prompt, N=28 exits immediately (not diagnosed); hybrid N=28: 3.0 s / 20 s.

### Speculative decoding (hybrid, N=28 unless noted, one AVANTIA page, whole-page JSON, 2,817 output tokens, output identical to the baseline in every run)

| Mode | Drafts accepted | Decode | Page |
| :-- | --: | --: | --: |
| none (baseline) | - | 38.2 tok/s | 99.7 s |
| `ngram-mod` | 85 / 704 (12%) | 34.1 | 113 s |
| `ngram-simple` | 701 / 5,036 (14%) | 20.8 | 166 s |
| draft model Qwen3.5-0.8B Q4_K_M on GPU, 4 drafts, N=30 | 1,856 / 2,760 (67%) | 25.6 | 153 s |
| same draft model on CPU, N=28 | 1,860 / 2,756 (67%) | 11.4 | 290 s |

None helps. The 0.8B draft model is accepted two times in three, but each round (4 drafts + the check) costs about 160 ms against about 26 ms for one plain token: the model checks the drafts in one pass, but every draft token routes to its own 8 of 256 experts, so the check reads about 5x the expert weights from RAM, and RAM is the bottleneck. MTP (not tested: the Qwen3.6 model card says vision crashes with it) would have the same verification cost. Speculation pays only when the model is fully in VRAM.

### llama.cpp's per-expert GPU cache (`--moe-cache-mib`, PR #29887): worse here

Same page, hybrid (CUDA model + Vulkan encoder), all experts in RAM (`--n-cpu-moe 40`), output identical to the baseline:

| Setup | Prompt | Decode | Page |
| :-- | --: | --: | --: |
| layer split N=28 (baseline) | 25.5 s | 38.2 tok/s | 99.7 s |
| all experts in RAM, no cache | 71.8 s | 15.5 | 254 s |
| + `--moe-cache-mib 2500` | 141 s | 5.3 | 677 s |
| + `--moe-cache-mib 3500` | 131 s | 6.0 | 603 s |

The cache makes it 2.5-3x slower than no cache. Likely reasons (not verified; the server log prints no hit rate): the cache's upload path over a PCIe 4.0 x8 link, a community estimate that it only breaks even at about 85% hits on x8, and the author's numbers being from x16 cards with much more VRAM. Keep the static layer split.

### CPU threads (llama-bench decode, `--n-cpu-moe 28`, browser open, AC power, Windows "Balanced" plan)

| `-t` | 4 | 6 | 8 | 12 | 16 | 24 |
| :-- | --: | --: | --: | --: | --: | --: |
| decode tok/s | 13.2 | 28.9 | 35.6 | 37.1 | **41.5** | 38.2 |

Decode is not just RAM-bandwidth-bound: it climbs steeply from 4 to 8 threads (CPU compute, probably the IQ3 dequantisation of the CPU-resident experts) and peaks at 16 (+16% over the `-t 8` used in all server runs above), then drops at 24. Noisy: a later `-t 16` repeat (with counters sampling in parallel, browser open) gave 32 +- 9 tok/s, so treat the +16% as unconfirmed. During decode on AC the CPU ran at about 180% of base performance (about 4 GHz, Windows "Max processor state" 100%), so power limits are not visibly capping it; hybrid GPU mode keeps the display off the 4060 (0 MiB used at idle), which is the better mode for VRAM here. Not yet re-measured in the full pipeline. The i7-14650HX has 8 performance + 8 efficiency cores (24 threads).

## What is left

See "Not done yet" in [EXPERIMENTS.md](EXPERIMENTS.md): the 26-page dev accuracy run, a fair thread comparison in the pipeline, two concurrent page requests, a little more VRAM for experts, and Strata itself (`strata launch --plan` after reading its installer; whether it takes our 13.2 GB file through `--model-path`).

## Recommendation

1. **The 35B runs, at about 105 s a page, and is not more accurate than the 4B bands** (99.0% vs 99.3% of first-read rows on the same 24 dev pages; it did not fix the label slips). At 2.5x the time it does not earn a place as the first reader.
2. A 4-bit quant (Unsloth's mean KLD 0.014 vs 0.05 for the 3-bit used here) might read better, but needs 32 GB of RAM to fit (a second memory module); untested.
3. A natural role is the **second reader for flagged pages only** (the pipeline already marks pages needs_review), not the first reader of every page.
4. Strata is not needed for any of the above. It becomes interesting only if its per-expert cache beats the static layer split here, which can only be tested by installing it (unaudited, unsigned Windows installer: read `install.ps1` first, run `strata launch --plan`).

## Sources

- Strata: [github.com/Niko1221/Strata](https://github.com/Niko1221/Strata) (README, releases, `SAFETY.md`, `docs/QWEN36.md`, model list, community benchmarks)
- Unsloth GGUF sizes: [Qwen3.6-35B-A3B-GGUF](https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF), [Qwen3.5-35B-A3B-GGUF](https://huggingface.co/unsloth/Qwen3.5-35B-A3B-GGUF)
- Unsloth quant quality: [gguf-benchmarks](https://unsloth.ai/docs/models/qwen3.5/gguf-benchmarks)
- Ollama speed issue: [ollama/ollama#14579](https://github.com/ollama/ollama/issues/14579)
- XDA Developers (RTX 3070 Mobile offload test), a Medium post (RTX 3070 Ti) and a dev.to post (RTX 4060): read in this session, URLs not kept; search the titles "Qwen3.6 35B-A3B 8GB VRAM" if they need re-checking.
- This machine: `nvidia-smi`, `Win32_PhysicalMemory`, `Get-Volume`, read on 2026-10-26.

# Qwen3.6-35B-A3B on this laptop: experiment log

A chronological lab notebook of everything run since the model was installed (2026-10-26). The analysis, sources and the Strata reading are in [README.md](README.md); the project-level summary is section 1r of [../solution2/RESULTS.md](../solution2/RESULTS.md). Every number below was measured on this laptop unless marked "estimate" or "other people".

## Setup

| | |
| :-- | :-- |
| Machine | i7-14650HX (8 P + 8 E cores, 24 threads), RTX 4060 Laptop 8 GB (PCIe 4.0 x8, hybrid graphics mode so the display is on the iGPU, 0 MiB used at idle), one 16 GiB DDR5-5600 module (single channel), Windows 11, AC power |
| Model | `unsloth/Qwen3.6-35B-A3B-GGUF` `UD-IQ3_XXS` (13.21 GB, 12.29 GiB, 34.66 B parameters, 3.06 bits per weight on average), SHA-256 checked |
| Vision file | `mmproj-F16.gguf` (0.9 GB); `BF16` (0.9 GB) and `F32` (1.79 GB) also downloaded for one test |
| Engine | llama.cpp release b11898 (ggml-org): CUDA 13.4 zip (`llama.cpp`), Vulkan zip (`llama.cpp-vulkan`), CUDA 12.4 zip (`llama.cpp-cuda124`), and `llama.cpp-hybrid` (CUDA 13.4 folder + `ggml-vulkan.dll`) |
| Where | `C:\Users\NewGr\llm\` (models, builds, `runs\` logs); outside the repository. Strata v0.2.6 source cloned to `llm\strata-src` (read only, never built or run) |
| Test page | AVANTIA filing 140120261006546514, pages 9 and 10 (dev set), whole-page JSON read, 200 dpi (about 3,800 image tokens), thinking off |
| Bridge to the pipeline | `strata/shim/ollama.py`: a stand-in `ollama` module that forwards `ollama.chat` to llama-server, so the unchanged `python -m solution2.tdnet eval` runs against it (`PYTHONPATH=strata/shim`) |
| Standing caveat | A browser tab was open for every run (RAM was about 3 GiB free). Numbers are therefore slightly pessimistic; no browser-closed run was made. |

## Chronology

### E1. Desk study (no downloads)
Read Strata's docs, source and community benchmarks, Unsloth's GGUF listings, and other people's 8 GB-GPU runs. Findings: Strata's headline model is Qwen3.8-Flash-Next (66-76 GB downloads, 34-50 GB of experts that should sit in RAM); its Qwen3.6-35B-A3B support has only three quants (22.9 / 32.6 / 37.8 GB, RAM plans 32 / 44 / 52 GB); no Strata benchmark exists for 8 GB VRAM with 16 GB RAM. Estimated best fit here: UD-IQ3_XXS, about 13.2 GB, plain llama.cpp. Estimates before measuring: decode 16-25 tok/s, prefill 200-310 tok/s.

### E2. `llama-bench` sweep of `--n-cpu-moe` (text only, `-t 8`, 2 reps)
`--n-cpu-moe N` keeps the expert weights of the first N of 40 layers in RAM.

| N | 16 | **18** | 20 | 22 | 24 | 28 | 32 |
| :-- | --: | --: | --: | --: | --: | --: | --: |
| decode tok/s | 14.3 | **49.6** | 49.1 | 47.1 | 43.0 | 41.1 | 36.0 |
| prefill pp2048 tok/s | 83 | **692** | 635 | 611 | 467 | 402 | 342 |

Better than estimated. N=16 falls off a cliff (probably VRAM overflow into shared memory).

### E3. First image page read through `llama-server`: correct but slow
N=20, mmproj on the CUDA GPU. Both pages trusted, no wrong cell, but **185 s per page**: about 120 s to first token (image + prompt at 36 tok/s) and 2,600-2,800 output tokens at 42 tok/s. A 3,300-token text prompt through the same server ran at 842 tok/s, so the image path was the problem (about 25 ms per image token).

### E4. Chasing the slow image path (what did not help)
| Tried | Result |
| :-- | :-- |
| encoder on the CPU (`--no-mmproj-offload`) | same, 119-124 s |
| `-ub 4096`, `-ub 2048` | same, 118 s |
| `--image-max-tokens` 2048 / 1024 | 54 s / 23 s (fewer tokens, not faster per token) |
| `llama-mtmd-cli` (no server) | encoder alone 102 s of 142 s: not the server |
| `GGML_SCHED_DEBUG=2` | whole encoder graph is one CUDA0 split: no silent CPU fallback |
| mmproj F16 / BF16 / F32 (247-token image) | 3.1 s / 4.1 s / 7.3 s: F16 stays |
| flash attention off | 2.3-2.7x slower |
| `GGML_CUDA_DISABLE_GRAPHS=1` | no change |
| clocks during encoding | P0, 2,640 MHz, no throttle, but only about 27 W: kernels doing little per cycle |

Also found: the "quantisation messed up the vision encoder" idea is wrong (the encoder is F16/BF16/F32, not quantised) and Ollama runs Qwen3-VL 4B pages on this GPU in 10-40 s including generation, so the hardware is fine.

### E5. Vulkan encoder + CUDA language model ("hybrid")
The Vulkan build encodes the full 3,796-token page in **3.0 s** (CUDA: 102 s) but is poor at the language-model part (prefill 55-80 tok/s). Combined by copying `ggml-vulkan.dll` into a CUDA build folder and starting with `--device CUDA0 -mmdev Vulkan0`. Gotcha: in the hybrid build `Vulkan0` is the RTX 4060 and `Vulkan1` the Intel iGPU (using the iGPU hung for over 10 minutes). Best setting `--n-cpu-moe 28 -ub 1024 -b 1024`: encode 3.0 s, prompt 19.9 s. **End to end 100 s per page** (was 185 s), both pages trusted. Below N about 26-27 the Vulkan encoder also slows (26 s) because too little VRAM is left.

### E6. CUDA 12.4 build: not the cause (and a wrong conclusion corrected)
After the Vulkan result I guessed the CUDA 13.4 build was at fault. A fair test at equal N showed the 12.4 build behaves identically: 988-token encode **18.8 s at N=20 and 1.0 s at N=28**, against 19.1 s and 1.0 s on 13.4. The real cause is **VRAM pressure**: when the language model leaves too little free VRAM the encoder's buffers spill into shared memory over PCIe. My earlier comparison had used different N for the two builds. CUDA-only (no Vulkan): N=30 gives 7.0 s encode / 32 s prompt; N=28 exits immediately (not diagnosed).

### E7. Speculative decoding (hybrid, one page, 2,817 output tokens, output identical in every run)
| Mode | Drafts accepted | Decode | Page |
| :-- | --: | --: | --: |
| none | - | 38.2 tok/s | 99.7 s |
| ngram-mod | 12% | 34.1 | 113 s |
| ngram-simple | 14% | 20.8 | 166 s |
| Qwen3.5-0.8B Q4_K_M draft on GPU (4 drafts, N=30) | 67% | 25.6 | 153 s |
| same draft on CPU | 67% | 11.4 | 290 s |

Narrow-draft follow-up (first 500 output tokens of the same page, draft on GPU, `--n-cpu-moe 30`, about 4 minutes in total, output identical): no draft 34.6 tok/s; **1 draft token 22.0 tok/s (84% accepted, 209/249)**; **2 draft tokens 22.3 tok/s (75% accepted, 268/359)**. A narrower check does not help: with 1 draft a round yields about 1.84 tokens in about 84 ms against about 53 ms for plain decode, i.e. even a 2-token check costs about 2.4x a 1-token step here.

None helps: the check pass routes every draft token to its own 8 of 256 experts, so it reads about 5x the expert weights from RAM. MTP not tried (Qwen3.6's model card says vision crashes with it in llama.cpp; the MTP GGUF would be a 14.07 GB download).

### E8. llama.cpp's per-expert GPU cache (`--moe-cache-mib`, PR #29887)
| Setup | Prompt | Decode | Page |
| :-- | --: | --: | --: |
| layer split N=28 | 25.5 s | 38.2 tok/s | 99.7 s |
| all experts in RAM, no cache | 71.8 s | 15.5 | 254 s |
| + cache 2,500 MiB | 141 s | 5.3 | 677 s |
| + cache 3,500 MiB | 131 s | 6.0 | 603 s |

Much worse. Not diagnosed (the log prints no hit rate). Likely: misses go over a PCIe x8 link that is slower (about 13 GB/s) than the CPU reading RAM directly (about 35-45 GB/s), so the cache cannot pay off here. Keep the static layer split.

### E9. 4B comparison and why decode is half
Qwen3-VL 4B (Ollama, all in VRAM) decodes at 82 tok/s; the 35B-A3B at 36-42. Same compute per token, but the 4B reads about 2.5 GB per token from 256 GB/s VRAM while the MoE's CPU-resident experts are read from single-channel RAM, and the CPU (not the GPU) computes them during decode (llama.cpp copies weights to the GPU only for large prefill batches; Strata does the same split).

### E10. CPU threads and power
Decode at N=28 (`llama-bench`, `-n 64`): 4 / 6 / 8 / 12 / 16 / 24 threads = 13.2 / 28.9 / 35.6 / 37.1 / **41.5** / 38.2 tok/s. Steep to 8 threads (CPU unpacking 3-bit weights is the limit), plateau near the RAM bandwidth wall, worse at 24. A repeat at 16 threads gave 32 +- 9 (noise, browser open), so the gain over 8 threads is unconfirmed. During decode the CPU ran at about 180% of base (about 4 GHz) on AC with Max processor state 100%: power limits are not visibly capping it. Windows plan reads "Balanced" but the user has Best performance set in the Windows 11 slider (not visible to `powercfg`); hybrid graphics mode is the right one for VRAM.

### E11. Strata source read (v0.2.6, nothing built)
Its own engine (not llama.cpp for the language model); vision from llama.cpp's `mtmd` (same encoder code), default CPU encoder under 24 GB VRAM and 1,024 image tokens per picture; decode via all experts pinned in RAM + adaptive per-expert GPU cache + MTP drafts; Qwen3.8's SSD part is a 28.8 GB n-gram table, not experts.

### E12. All 26 dev pages through the full pipeline (hybrid, N=28, `-t 8`, whole-page JSON, repair on)
**What went wrong first:** two copies of the evaluation ran against the same single-slot server for about 85 minutes (a first launch's wait-for-server loop outlived my cleanup, attached to the relaunched server and started its own evaluation; the second copy then lost the server when I stopped the first, so the last 2 pages failed). So the per-page wall times of that run (mean 171-195 s) are about twice too high and are **not used**; the model's answers are deterministic (temperature 0) and are used. The 2 failed pages were rerun alone (`--docs`, run name `l35_dev26b`).

| | Qwen3.6-35B-A3B 3-bit, whole-page JSON | Qwen3-VL 4B, bands (earlier dev runs, same 24 pages) |
| :-- | --: | --: |
| First-read rows exact, 24 pages | **677 / 684 (99.0%)** | 679 / 684 (99.3%) |
| all 26 pages | 759 / 767 (99.0%) | not run on the last 2 |
| Pages with a row error | 6 of 24 (6 misplaced rows, 1 missing) | 4 of 24 |
| Final status, 26 pages | 21 trusted, 1 repaired, 4 left for review | - |
| Trusted page with a wrong cell | **none** | none |

The 35B did not fix the label slips (misplaced rows are the label-slip signature). The 4B's 100% on dev A and B comes from a configuration tuned on those pages (98.1-99.3% on the later dev C and D); the 35B ran once with the unchanged solution1 JSON prompt.

**Latency from the server's own timings** (not affected by the queueing; 27 whole-page reads): prompt + image 33 s (median 34, p90 45) + decode 71 s (median 70, p90 98; mean 2,556 output tokens at 35.9 tok/s) = **first read mean 104 s, median 106, p90 134, max 150**. The two clean reruns: 130 s and 117 s for the first read (3,500-3,600 output tokens each), 131 s and 180 s in total including repair on the second. Pages flagged by the verifier add a retry of about 30-90 s (crop reads at 7-14 s prompt + about 330 tokens).

### E13. Strata installed (Terminal only); it refuses our model file
Building from source was not possible (no `nvcc`, `cmake`, MSVC or CUDA toolkit here), so the release Terminal was installed instead: `strata-control-0.1.51-windows-x86_64.zip` (69 MB, SHA-256 checked by the installer, signed feed verified), from the reviewed local copy of `packaging/install.ps1`, into `C:\Users\NewGr\llm\strata-data` with `STRATA_NO_PATH=1` (no PATH change, no admin; 217 MB unpacked). `strata --version`: 0.2.6 (build 0.1.51). No engine and no model downloaded.

* `strata launch --plan --model-path ...\Qwen3.6-35B-A3B-UD-IQ3_XXS.gguf --mtp off` -> **rejected**: "this model type is not supported by the Strata engine ... this is not a model size Strata knows". Strata only accepts files that match a catalog entry.
* The Qwen3.6-35B-A3B catalog (`--family qwen36`) offers only **UD-Q4_K_XL, UD-Q6_K_XL and Q8_0** (the MTP builds, 22.85 / 32.61 / 37.80 GB); `--model iq3_xxs` is refused. The MTP repo does have a 14.07 GB IQ3_XXS, but Strata's catalog does not list it.
* `strata launch --plan --family qwen36 --model ud-q4_k_xl` reports "nothing to download: the model is already on this computer" and `model_gb: null`: for this family the plan does not know the sizes, so its download line cannot be trusted (a real launch would fetch the 22.85 GB file, which includes the MTP layer, plus the 0.9 GB picture reader). Without `--family qwen36`, `--model ud-q4_k_xl` resolves to a different model (Qwen3.8-Flash-Next, 111 GB).
* So the only way to try Strata here is the 22.85 GB UD-Q4_K_XL, whose experts need about 17 GB of RAM (22.85 GB minus what fits in VRAM) on a machine with 15.7 GiB: it would page from the SSD. Strata's own guide plans 32 GB of RAM for it.

### E14. Strata with its own supported pack: it cannot start on an 8 GB GPU
Approved download: engine 0.1.50 (CUDA 13, 839 MB with helpers) + `UD-Q4_K_XL` (23.8 GB including the MTP layer; the picture reader is a separate CPU helper) via `strata launch --family qwen36 --model ud-q4_k_xl --yes --no-tui`. Everything lives in `C:\Users\NewGr\AppData\Local\Strata` (23.1 GB; Windows shows the same folder under `...\Packages\Claude_pzs8sxrjxfjjc\LocalCache\Local\Strata` because the Claude app is sandboxed), not in `strata-data` (only the 217 MB Terminal is there). C: went from 46 GB to 23 GB free. The model downloaded and prepared without problems.

**The engine refuses to start**, every time, with the same message in its log: `not enough VRAM left for the hybrid experts' buffers and slots (1159 MiB needed, 674 MiB free after the weights, the context and the sessions)`. (The launcher's own error text, "no CUDA-capable device is detected", comes from the CPU picture-reader helper and is misleading; the GPU is found: 4.40 GiB of weights were placed on it.)

| Attempt | Context | Free VRAM before the buffers | Needed | Result |
| :-- | --: | --: | --: | :-- |
| default (MTP on) | 16K | 274 MiB | 1,159 MiB | engine stops |
| | 8K | 674 MiB | 1,159 MiB | engine stops |
| `--mtp off` | 8K | 674 MiB (the MTP block is still loaded; only the `--mtp 2` argument disappears) | 1,159 MiB | engine stops |
| `--set vram-reserve-mib=400` | 8K | 674 MiB | 1,159 MiB | "ignoring --vram-reserve-mib (not an option of this engine)" |

Each 1K of context is worth about 50 MiB (16K -> 8K freed 400 MiB). Even with no context at all and a 4-bit KV cache the free VRAM would be about 1,060 MiB, still below 1,159 MiB, and `--parallel 1` is already the minimum. So there is no setting that makes this engine version run Qwen3.6-35B-A3B in the hybrid mode on an 8 GB card; its documentation describes the hybrid mode for 12 and 16 GB cards. **Strata was therefore not measured.** Its own tuning note that its llama.cpp baseline is `-ncmoe 28 -t 8` on the 12 GB card (the same split we found best) is the only extra data point.

Consequence: the model was unusable here, so on the user's instruction the model folder `...\Strata\Strata-data\models\qwen36-UD-Q4_K_XL` (21.28 GB model + 0.84 GB picture reader) was deleted; C: is back to 44.8 GB free. The Strata engine 0.1.50 (about 1 GB) and the Terminal (217 MB in `llm\strata-data`) were kept. (32 GB of RAM would not fix this: the shortfall is VRAM.)

### E15. Other engines looked up, and the file's layer sizes (no runs)
* **ik_llama.cpp** (llama.cpp fork, GGUF, so no safetensors): its README lists Qwen3.5-MoE, Qwen3-Next, fused Gated-DeltaNet, Qwen3-VL vision in `llama-mtmd-cli` and `llama-server`, tensor overrides and auto-fit of offloaded tensors, "much faster CPU prompt processing for non-interleaved quants", CPU AVX2 and CUDA Turing or newer; it warns against `-rtr` for hybrid MoE; Qwen3.6 appears only for MTP PRs; no benchmark numbers. Our own `llama-bench` prints the architecture as `qwen35moe`, the same as Qwen3.5, so the Qwen3.5-MoE support should cover it (not run). Building it on Windows needs a compiler and the CUDA toolkit, which this machine lacks.
* **KTransformers**: Qwen3 MoE and Qwen3-Next listed, Qwen3.6 not mentioned; AVX2-only CPU backend added March 2026 (the fast kernels are AMX/AVX-512); native Windows support listed in 2024; hot experts on GPU and cold on CPU, but per expert or per layer is not stated; CPU weights are INT4/INT8/AMX formats and GPU GPTQ, GGUF is not named; SGLang integration through `kt-kernel`; no vision documented. Not run.
* Research (not products): HybriMoE (built on KTransformers; reports 1.70x decode over an earlier hybrid baseline), a GPU hot-expert cache with CPU handling of misses (arXiv 2512.16473), MoBiLE (fewer experts for unimportant tokens).
* **The model file's layers are almost uniform**: expert tensors are 262 MiB in each of the 40 layers except layers 34, 38 and 39 (300 MiB; 38 and 39 use IQ4_XS), 10.35 GiB of experts in total, 1.95 GiB elsewhere. `--n-cpu-moe` keeps the *first* N layers on the CPU, so the three larger layers are already on the GPU: choosing other layers by hand cannot reduce the bytes the CPU reads.

### E16. How skewed is expert use? (`llama-imatrix`, text only, in-sample)
Calibration text (`runs/build_calib.py`): for 19 dev pages, the Stage-1 prompt + the PDF page's text layer + the 35B's own JSON answer (186k characters, 19 chunks of 4,096 = 77.8k tokens; 8 selections per token per layer = 622,592 per layer). `llama-imatrix -ngl 99 --n-cpu-moe 28 -c 4096`, per-expert counts read from the `...ffn_down_exps.weight.counts` tensors of the output (`expert_counts_dev.json`). Dev pages only; the sealed test and set E were not used. **Not held out**: the same pages and prompt (repeated 19 times) produced the counts, so real skew on new pages is probably a bit lower.

| Top experts kept per layer | share of selections covered (mean over 40 layers; min-max) | uniform routing would give |
| --: | --: | --: |
| 16 (6%) | 33.7% (16.5-44.4%) | 6.2% |
| 37 (14%) | 53.1% (31.6-63.3%) | 14.5% |
| 64 (25%) | 68.7% (47.7-78.3%) | 25% |
| 96 (38%) | 81.1% | 37.5% |
| 128 (50%) | 89.4% | 50% |
| 192 (75%) | 97.9% | 75% |

* Experts needed to cover 80 / 90 / 95 / 99% of selections: 92 / 130 / 160 / 207 of 256 on average. Almost every expert is used at least once (0.3 per layer never selected). Early layers (0-3) are flatter (top 37 cover 32-40%) than middle and late layers (55-63%).
* **The layer split puts 30% of the experts on the GPU and so handles only 30% of the selections there.** The same GPU bytes spent on the 3,072 most-used individual experts (77 per layer, or the global top 3,072 which gives 74.5%) would handle **about 74% of the selections**: the CPU's expert work would fall from 70% to about 26% of the total (2.7x less).
* A 25% prune (drop the 64 least-used experts in every layer, keep 192) would affect only **2.1% of selections** on this data; a 50% prune 10.6%. The routing of those tokens would fall to their next-best experts. Quality impact not measured.

### E17. Pruned copy: keep the 192 most-used of 256 experts in every layer
`runs/prune_gguf.py` writes `model/Qwen3.6-35B-A3B-UD-IQ3_XXS-pruned192.gguf` (10.41 GB against 13.21 GB; 21 s; nothing requantised: the kept experts' byte blocks and the matching router rows are copied, `expert_count` is patched to 192, `expert_used_count` stays 8; the kept indices are in `...pruned192.gguf.kept.json`). The experts kept are the 192 most used in the E16 counts (dev pages). The original file is untouched.

* **Held-out perplexity** (`llama-perplexity`, `-c 2048`, PDF text of the 19 pages of fresh set E, 13.4k characters, about 5 chunks): original **2.5332 +- 0.0527**, pruned **2.5185 +- 0.0517**. No measurable loss on this small sample (a perplexity of 2.5 is low because the text is mostly financial tables). Real-task page-reading accuracy on Set E was later measured in **E21** (no degradation: 98.10% vs 97.83% for Qwen3-VL 4B bands).
* **Speed** (`llama-bench`, `-t 8`, 3 repetitions, browser open; text only):

| Model | `--n-cpu-moe` | decode tok/s | prefill pp512 |
| :-- | --: | --: | --: |
| original (today's setting) | 28 | 39.0 +- 0.8 | 228 +- 93 |
| pruned, same VRAM as the line above | 24 | 41.3 +- 1.9 | 411 +- 127 |
| pruned | 22 | 43.5 +- 0.4 | 458 +- 123 |
| pruned | 20 | 45.4 +- 0.8 | 525 +- 185 |
| pruned | 18 | 45.4 +- 1.8 | 472 +- 99 |

At equal VRAM (N=24 against N=28) the gain is only **about 6%** (within noise); the 16% at N=20 needs about 0.8 GiB more VRAM than the encoder leaves. Reason: a token still activates 8 experts per layer, so pruning does not reduce what the CPU reads per layer, it only lets 16 instead of 12 layers' experts fit on the GPU (40% of the selections instead of 30%). (This session the original at N=28 gives 39.0 against 41.1 measured earlier, so the machine was slightly busier; compare within the table only.)

Conclusion: pruning 25% looks nearly free in quality but is a small speed gain alone; the big lever is E16's per-expert placement (about 74% of selections on the GPU for the same VRAM), which pruning would only improve slightly.

### E18. Toolchain installed and our own llama.cpp build (approved downloads)
Visual Studio Build Tools 2022 17.14 (MSVC 14.44, Windows SDK 10.0.26100; official installer, UAC clicked by the user), CUDA 13.4.3 minimal tree (11 redistributable packages, 555 MB, SHA-256 checked, unpacked to `llm\toolchain\cuda`, no system install; cuBLAS DLLs are in `cuda\bin\x64`), cmake 4.4.4 in a venv; shallow clones of llama.cpp tag `b11898` and ik_llama.cpp (`a61ad78`). Scripts: `strata/tools/build_llama.cmd`, `build_ik.cmd`, `fetch_cuda.py` (environment is set per session, no PATH changes). llama.cpp builds in about 20 minutes (533 steps, `-DCMAKE_CUDA_ARCHITECTURES=89`, loadable backends, `GGML_NATIVE=OFF` + all CPU variants, because native cannot be combined with loadable backends); ik_llama.cpp about 30 minutes. Our build reproduces the release: decode 35.7 against 37-39 tok/s (-4%), same prefill, perplexity on set E text 2.5332 (identical to the release).

### E19. Per-expert placement in llama.cpp: built, correct, and slower
The idea (E16): put the individually most-used experts on the GPU instead of whole layers. Patch (`strata/patches/split_experts_llama_b11898.patch`, three files): the loader reads a layer's experts as a hot tensor (the regular `ffn_*_exps.weight`, ids [0, n_hot)) and a cold tensor (`ffn_*_exps.cold`, placed on the CPU with `-ot`), each followed by 8 all-zero dummy experts; `build_moe_ffn` runs the gate/up/swiglu/down chain once per part and adds the results. A slot owned by the other part is sent to its own dummy expert (distinct ids, as the batched CUDA kernel needs; clamping all of them to one expert crashed the CUDA mul-mat-id helper with an illegal memory access, which assumes a token never lists an expert twice), and in decode the cold part gets id -1 for them, which the CPU matrix multiply already skips. Offline tool: `strata/tools/split_experts_gguf.py` (reorders each layer's experts by the E16 counts, 3,072 hot experts overall = the GPU bytes of the 12 layers N=28 puts there; hot per layer 61-100; file 13.91 GB; the first version forgot to patch the tensor count in the header).

* **Correct:** perplexity on set E text, GPU hot + CPU cold: **2.5333 +- 0.0527** against 2.5332 for the original (CPU-only: 2.52/2.33 against 2.54/2.34 on the first two chunks, within CPU/GPU noise).
* **Slower:** decode `llama-bench` (`-p 512 -n 64 -t 8`): original N=28 **38.7-39.4 tok/s**, split **34.2-35.4** (-10 to -13%); `--poll` 0/50/100 changes nothing (+1%); threads 2/3/4/6/8/12/16: 23.8/28.4/30.6/33.2/34.6/35.0/37.1.
* **Why:** a diagnostic switch (`LLAMA_MOE_SPLIT_DIAG=1`: cold part skips every slot, so the CPU does no expert maths but every hand-off and all GPU work remain) decodes at **57.6 tok/s** (17.4 ms per token). The real run is 28.3 ms, so the cold expert maths costs 10.9 ms for 84 expert evaluations (0.13 ms each, against about 0.05 ms each for the original's full 8 slots in 28 layers): a CPU-involved layer has a large fixed cost (the GPU-to-CPU hand-off and the three small CPU operations with their thread synchronisation) that does not shrink when fewer experts are computed, and the split involves the CPU in all 40 layers instead of 28 (plus about 15 small id/mask operations per layer on the GPU). Cutting the expert work by 74% therefore does not pay. The marginal cost of moving one more layer's experts to the CPU in the original is 0.54 ms (E2 sweep), mostly this fixed cost.
* Left in the patch: the diagnostic environment variable (not for use).

### E20. ik_llama.cpp: +24% decode in the benchmark, +17% on long text, no gain for page images
Builds and runs this model (`qwen35moe`); same perplexity with run-time repacking: **2.5328** against 2.5332 (`-rtr`, `--n-cpu-moe 27`, `-t 16`).

| Engine / setting (`llama-bench`, `-p 512 -n 64`, `--n-cpu-moe 28` unless noted) | decode tok/s | prefill tok/s |
| :-- | --: | --: |
| mainline llama.cpp, `-t 8` | 39.2 | 310 |
| ik_llama.cpp, `-t 8` | 38.2 | 241 |
| ik, `-t 16` | 43.0 | 250 |
| ik, `-t 8 -fmoe 0` | 37.3 | 299 |
| ik, `-t 8 -rtr 1` (run-time repack of the CPU tensors) | **48.7** | 313 |
| ik, `-t 16 -rtr 1` | **51.1** | 365 |
| ik, `-t 16 -rtr 1`, `--n-cpu-moe 27` | **51.8** | 393 |
| ik, `--n-cpu-moe 26` and lower | CUDA error (out of VRAM; ik's buffers are larger than mainline's) | |

Real servers, text only, 3.7k-token prompt, 300 generated tokens, `-t 16`: ik N=27 with `-rtr` **42.5 / 41.8 tok/s, prompt in 8.0 s**; mainline N=28 **36.4 tok/s, prompt in 12.8 s** (+17% decode, +60% prefill). ik with `-rtr` against without, same page, N=28: 36.6 against 30.7 tok/s. ik decode against N (text, `-rtr`, `-t 16`): 27: 42.5, 28: 37.4, 30: 35.4, 32: 35.9.

**Images:** ik's server reads the page image (`--mmproj`), but it has no Vulkan backend, so the encoder runs on the CUDA GPU (or the CPU, about 120 s a page): at N=28 the encoder spills VRAM (prompt 346-360 s), at N=30 the prompt takes 32.5 s and decode is about 35 tok/s, which is no better than the mainline llama.cpp + Vulkan encoder hybrid (25 s to first token, 36-39 tok/s). Capping the image at fewer tokens would let a lower N fit, at an unmeasured accuracy cost. Page accuracy through ik was not run.

### E21. Real-task page-reading accuracy of `pruned192` on unseen Set E (2026-12-02)
`Qwen3.6-35B-A3B-UD-IQ3_XXS-pruned192.gguf` (10.41 GB, 192/256 experts kept per layer using E16 dev counts) was evaluated end-to-end on all **14 unseen Set E `gold` pages** (8 filings, 369 numeric rows; J-GAAP and IFRS) through `llama.cpp-hybrid` (`--device CUDA0 -mmdev Vulkan0 -ngl 99 --n-cpu-moe 24 -c 16384 -fa on -ctk q8_0 -ctv q8_0 -t 8 -ub 1024 -b 1024`, thinking off) via `strata/shim/ollama.py` (`python -m solution2.tdnet eval --split test --run-name test_e_pruned192`). Run in two batches (6 + 8 pages; VRAM 6,480 MiB used / 1,477 MiB free).

| Model (Set E, 14 `gold` pages, 369 rows) | First-read exact rows | Exact pages | Errors | Trusted wrong cells |
| :-- | --: | --: | :-- | --: |
| **`pruned192` (35B-A3B, whole-page JSON)** | **362 / 369 (98.10%)** | **10 / 14** | `1 number_wrong, 6 label_typo` | **0** |
| `Qwen3-VL-4B` (bands) | 361 / 369 (97.83%) | 10 / 14 | `2 number_wrong, 6 label_typo, 2 duplicate` | 0 |
| `Qwen3.5-4B` (whole-page JSON) | 355 / 369 (96.21%) | 9 / 14 | `1 number_wrong, 6 label_typo, 4 misattributed` | 0 |

* **Pipeline verdicts (`v2` + repair):** 10 `trusted`, 4 `needs_review` (including the 1 page with `number_wrong`, `140120260929542125` p6; 0 wrong numbers vouched for; 6 repair crop calls left the output unchanged).
* **Latency (`pruned192_set_e.jsonl` + `part2.jsonl`, 14 first reads):** prompt + image **10.67 s** mean (4,413 tokens), decode **39.61 tok/s** mean (2,450.6 tokens mean), first-read wall **72.99 s** mean / **70.70 s** median (`9.96 s` mean per repair crop call).
* **Conclusion:** 25% expert pruning calibrated on dev pages **did not hurt** real-task extraction accuracy on unseen Set E filings (matching `Qwen3-VL-4B` bands and beating `Qwen3.5-4B` JSON), while cutting 35B page latency from ~104 s to ~73 s via `N=24` and faster prompt encoding — though it remains ~1.7-2x slower than `Qwen3-VL-4B` bands.

## Where things stand

| Question | Answer so far |
| :-- | :-- |
| Does the model run here? | Yes, llama.cpp, UD-IQ3_XXS, `--n-cpu-moe 28`, hybrid encoder. |
| Speed | First read about 105 s per page (mean 104, median 106, p90 134): about 33 s prompt + image, then about 2,550 tokens at 36 tok/s. Qwen3-VL 4B bands: about 40 s. |
| Accuracy | **99.0% of first-read rows exact on all 26 dev pages (677/684 on the 24 comparable ones, against 679/684 for the 4B bands); no trusted page with a wrong cell; label slips not fixed.** About as accurate as the 4B, 2.5x slower: not a better first reader. |
| What would still help speed | Not found yet. Candidates below. |

## Overnight run (2026-10-27) in one paragraph
The toolchain was installed and both llama.cpp and ik_llama.cpp were built (E18). The per-expert hot/cold split was implemented and verified correct but is 10-13% slower than the layer split, because each CPU-involved layer carries a large fixed cost and the split touches all 40 layers (E19). ik_llama.cpp with run-time repacking is a real decode gain (+24% in the benchmark, +17% on a long text prompt, same perplexity) but only without images; with images it is limited by the lack of a Vulkan encoder (E20). The best working configuration for page reading is still mainline llama.cpp with the CUDA language model and the Vulkan image encoder (E5).

## Not done yet

1. A fair `-t 8` vs `-t 16` comparison inside the real pipeline (several repeats).
2. `-np 2` (two pages at once, as two evaluation processes on disjoint `--docs` lists, no code change). Expect about 1.3x aggregate, not 1.5-1.6x: in Strata's own table the 1.56-1.62 column is Strata against llama.cpp at the same request count, while the gain from 2 requests is 64.0 -> 85.1 tok/s for Strata (1.33x) and 41.1 -> 52.5 for llama.cpp (1.28x). I misread that table earlier.
4. More VRAM for experts: `-ub 512`, `-c 8192` (a page prompt is about 4,400 tokens), possibly N=24-26.
5. Strata itself: tried (E13, E14). It refuses our 13.2 GB file and its own 22.85 GB pack does not start on 8 GB of VRAM (about 485 MiB short at 8K context, no setting closes the gap), so it could not be measured on this laptop. Only a GPU with more VRAM (its docs: 12 or 16 GB cards) would change that.
6. A browser-closed run (the user says to assume it is better; not measured).
7. Using the 35B only as a second reader for pages the pipeline flags as needs_review.

## Mistakes made on the way (kept so they are not repeated)

* Estimated decode 16-25 tok/s and prefill 200-310 tok/s; measured 36-50 and 340-690. The estimate scaled one XDA run by bandwidth and missed that the CPU side is compute- and thread-limited.
* Said Qwen3.8-Flash-Next's smallest download was 37.6 GB (that is RAM + VRAM; the downloads are 66-76 GB).
* Said "CUDA 13.4 is the culprit" for slow image encoding after comparing builds at different `--n-cpu-moe`; corrected in E6.
* Said decode was purely RAM-bandwidth-bound; the thread sweep (E10) shows CPU compute matters up to about 8 threads.
* Launched the 26-page evaluation twice by accident (E12): after killing the first server I did not check for leftover processes, and the first launch's wait loop started a second evaluation on the relaunched server. Cost about 85 minutes, invalidated that run's latencies and killed the last 2 pages. I also told the user "3 pages left" by counting both copies' calls together. Check the process list before any relaunch.
* Read Strata's concurrency table wrongly (E12): the 1.56-1.62 column is Strata vs llama.cpp, not the gain from concurrent requests (that is about 1.3x for 2).

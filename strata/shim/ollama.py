"""
A stand-in for the `ollama` Python package that sends the same calls to a llama.cpp `llama-server` (OpenAI-compatible API).

The solution2 pipeline only uses `ollama.chat(...)` and `ollama.generate(...)`, always imported inside functions, so putting this
folder first on PYTHONPATH lets the unchanged benchmark run against llama-server (see strata/README.md):

    PYTHONPATH=strata/shim python -m solution2.tdnet eval --model qwen3.6-35b-a3b-iq3 ...

Environment: LLAMA_SERVER (default http://127.0.0.1:8080), SHIM_LOG (jsonl file; one line per call with llama.cpp's own timings).
Thinking is always off unless the caller passes think=True. Nothing here is used by the normal (Ollama) code path.

Any OpenAI-compatible vision server works, not just llama-server. For example LM Studio (which serves both
GGUF and MLX models on this Mac):

    PYTHONPATH=strata/shim LLAMA_SERVER=http://127.0.0.1:1234 SHIM_LLAMA_CPP=0 \
        python -m solution2.tdnet eval --model gemma-4-26b-a4b-it-mlx --format markdown_plain ...

SHIM_LLAMA_CPP=0 drops `chat_template_kwargs` from the request body (a llama.cpp extension other servers may
reject); `think` is then ignored. `response_format: json_object` is still sent when the caller asks for
format="json" — servers without JSON mode (e.g. diffusion LLMs) should use the markdown first-read formats.
"""
import base64
import json
import os
import time
import urllib.request

SERVER = os.environ.get("LLAMA_SERVER", "http://127.0.0.1:8080")
LOG = os.environ.get("SHIM_LOG", "")
LLAMA_CPP = os.environ.get("SHIM_LLAMA_CPP", "1") == "1"


def _image_part(path):
    with open(path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode()
    return {"type": "image_url", "image_url": {"url": "data:image/png;base64," + b64}}


def chat(model=None, messages=None, options=None, format=None, think=None, **_ignored):
    options = options or {}
    msgs = []
    for m in messages:
        content = [_image_part(p) for p in m.get("images", [])] + [{"type": "text", "text": m["content"]}]
        msgs.append({"role": m["role"], "content": content})
    body = {"model": model, "messages": msgs, "temperature": options.get("temperature", 0.0), "max_tokens": options.get("num_predict", 8192)}
    if LLAMA_CPP:
        body["chat_template_kwargs"] = {"enable_thinking": bool(think)}
    for k in ("top_p", "top_k", "presence_penalty"):
        if k in options:
            body[k] = options[k]
    if format == "json":
        body["response_format"] = {"type": "json_object"}
    req = urllib.request.Request(SERVER + "/v1/chat/completions", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=3600) as r:
        out = json.loads(r.read())
    wall = time.perf_counter() - t0
    if LOG:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"wall_s": round(wall, 2), "finish": out["choices"][0].get("finish_reason"), "usage": out.get("usage"),
                                "timings": out.get("timings")}) + "\n")
    # reasoning models (e.g. Muse-Glimmer via LM Studio) may put the whole reply in reasoning_content
    msg = out["choices"][0]["message"]
    return {"message": {"role": "assistant", "content": msg.get("content") or msg.get("reasoning_content") or ""},
            "done_reason": out["choices"][0].get("finish_reason")}


def generate(model=None, prompt="", options=None, keep_alive=None, **_ignored):
    """Minimal /v1/completions call: used by the pipeline only to warm/load the model (keep_alive ignored)."""
    body = {"model": model, "prompt": prompt, "max_tokens": 1,
            "temperature": (options or {}).get("temperature", 0.0)}
    req = urllib.request.Request(SERVER + "/v1/completions", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=3600) as r:
        out = json.loads(r.read())
    return {"response": out["choices"][0].get("text", ""), "done_reason": out["choices"][0].get("finish_reason")}

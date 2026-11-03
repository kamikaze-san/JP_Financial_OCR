"""
A stand-in for the `ollama` Python package that sends the same calls to a llama.cpp `llama-server` (OpenAI-compatible API).

The solution2 pipeline only uses `ollama.chat(...)` and `ollama.generate(...)`, always imported inside functions, so putting this
folder first on PYTHONPATH lets the unchanged benchmark run against llama-server (see strata/README.md):

    PYTHONPATH=strata/shim python -m solution2.tdnet eval --model qwen3.6-35b-a3b-iq3 ...

Environment: LLAMA_SERVER (default http://127.0.0.1:8080), SHIM_LOG (jsonl file; one line per call with llama.cpp's own timings).
Thinking is always off unless the caller passes think=True. Nothing here is used by the normal (Ollama) code path.
"""
import base64
import json
import os
import time
import urllib.request

SERVER = os.environ.get("LLAMA_SERVER", "http://127.0.0.1:8080")
LOG = os.environ.get("SHIM_LOG", "")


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
    body = {"messages": msgs, "temperature": options.get("temperature", 0.0), "max_tokens": options.get("num_predict", 8192),
            "chat_template_kwargs": {"enable_thinking": bool(think)}}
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
    return {"message": {"role": "assistant", "content": out["choices"][0]["message"].get("content") or ""},
            "done_reason": out["choices"][0].get("finish_reason")}


def generate(*_args, **_kwargs):
    return {}

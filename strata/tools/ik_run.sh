#!/bin/bash
# usage: ik_run.sh NAME [extra server args...]   (ik_llama.cpp server, one whole-page JSON read of the AVANTIA p9 page)
name=$1; shift
cd /c/Users/NewGr/llm
export PATH="/c/Users/NewGr/llm/toolchain/cuda/bin/x64:/c/Users/NewGr/llm/toolchain/cuda/bin:$PATH"
taskkill //F //IM llama-server.exe >/dev/null 2>&1; sleep 2
./build-ik/bin/llama-server.exe -m model/Qwen3.6-35B-A3B-UD-IQ3_XXS.gguf --mmproj model/mmproj-F16.gguf -ngl 99 -c 16384 -np 1 -fa on -ctk q8_0 -ctv q8_0 -ub 1024 -b 1024 --host 127.0.0.1 --port 8080 --chat-template-kwargs '{"enable_thinking":false}' "$@" > runs/srv_$name.log 2>&1 &
for i in $(seq 1 80); do curl -s -m 3 http://127.0.0.1:8080/health | grep -q ok && break; sleep 3; done
if ! curl -s -m 3 http://127.0.0.1:8080/health | grep -q ok; then echo "$name: server failed to start"; tail -8 runs/srv_$name.log | cut -c1-220; taskkill //F //IM llama-server.exe >/dev/null 2>&1; exit 1; fi
rm -f runs/spec_$name.jsonl
SHIM_LOG=C:/Users/NewGr/llm/runs/spec_$name.jsonl python -X utf8 runs/spec_test.py | sed "s/^/$name: /"
python - <<PY
import json
for l in open(r'C:/Users/NewGr/llm/runs/spec_$name.jsonl'):
    d=json.loads(l); t=d.get('timings') or {}
    print("$name: prompt", t.get('prompt_n'), round((t.get('prompt_ms') or 0)/1000,1),'s | decode', t.get('predicted_n'), round(t.get('predicted_per_second') or 0,1),'tok/s | finish', d.get('finish'))
PY
taskkill //F //IM llama-server.exe >/dev/null 2>&1

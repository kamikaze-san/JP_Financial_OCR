#!/bin/bash
# usage: gen_run.sh NAME BINDIR [server args...]
name=$1; bin=$2; shift 2
cd /c/Users/NewGr/llm
export PATH="/c/Users/NewGr/llm/toolchain/cuda/bin/x64:/c/Users/NewGr/llm/toolchain/cuda/bin:$PATH"
taskkill //F //IM llama-server.exe >/dev/null 2>&1; sleep 2
./$bin/llama-server.exe -m model/Qwen3.6-35B-A3B-UD-IQ3_XXS.gguf -ngl 99 -c 16384 -np 1 -fa on -ctk q8_0 -ctv q8_0 -ub 1024 -b 1024 --host 127.0.0.1 --port 8080 --chat-template-kwargs '{"enable_thinking":false}' "$@" > runs/srv_$name.log 2>&1 &
for i in $(seq 1 80); do curl -s -m 3 http://127.0.0.1:8080/health | grep -q ok && break; sleep 3; done
rm -f runs/gen_$name.jsonl
SHIM_LOG=C:/Users/NewGr/llm/runs/gen_$name.jsonl python -X utf8 runs/gen_test.py > /dev/null
python - <<PY
import json
for l in open(r'C:/Users/NewGr/llm/runs/gen_$name.jsonl'):
    d=json.loads(l); t=d.get('timings') or {}
    print("$name: prompt", t.get('prompt_n'), round((t.get('prompt_ms') or 0)/1000,1),'s | decode', t.get('predicted_n'), round(t.get('predicted_per_second') or 0,1),'tok/s')
PY
taskkill //F //IM llama-server.exe >/dev/null 2>&1

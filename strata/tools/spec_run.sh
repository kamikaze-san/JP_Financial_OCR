#!/bin/bash
# usage: spec_run.sh NAME BIN [extra server args...]
name=$1; bin=$2; shift 2
cd /c/Users/NewGr/llm
taskkill //F //IM llama-server.exe >/dev/null 2>&1; sleep 2
./$bin/bin/llama-server.exe -m model/Qwen3.6-35B-A3B-UD-IQ3_XXS.gguf --mmproj model/mmproj-F16.gguf --device CUDA0 -mmdev Vulkan0 -ngl 99 --n-cpu-moe 28 -c 16384 -np 1 -fa on -ctk q8_0 -ctv q8_0 -t 8 -ub 1024 -b 1024 --host 127.0.0.1 --port 8080 --chat-template-kwargs '{"enable_thinking":false}' "$@" > runs/srv_$name.log 2>&1 &
for i in $(seq 1 60); do curl -s -m 3 http://127.0.0.1:8080/health | grep -q ok && break; sleep 3; done
if ! curl -s -m 3 http://127.0.0.1:8080/health | grep -q ok; then echo "$name: server failed to start"; tail -5 runs/srv_$name.log | cut -c1-200; exit 1; fi
rm -f runs/spec_$name.jsonl
SHIM_LOG=C:/Users/NewGr/llm/runs/spec_$name.jsonl python -X utf8 runs/spec_test.py | sed "s/^/$name: /"
python - <<PY
import json
for l in open(r'C:/Users/NewGr/llm/runs/spec_$name.jsonl'):
    d=json.loads(l); t=d['timings']
    print("$name: prompt", t['prompt_n'], round(t['prompt_ms']/1000,1),'s | decode', t['predicted_n'], round(t['predicted_per_second'],1),'tok/s |', {k:t[k] for k in t if 'draft' in k})
PY
grep -iE "error|abort|crash|not supported|failed" runs/srv_$name.log | head -3 | cut -c1-200
taskkill //F //IM llama-server.exe >/dev/null 2>&1

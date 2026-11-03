import base64
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.stdout.reconfigure(encoding="utf-8")

from bs4 import BeautifulSoup
import ollama

from solution1.baseline_data import get_baseline_raw_tree
from solution1.models import NormalizedDocumentTree, RawDocumentTree
from solution1.normalizer import normalize_tree, parse_numeric_value
from solution2.formats import compare_numeric_rows, parse_table_text
from solution2.verify.join import join_tables

ROOT = Path(__file__).resolve().parents[1]
CUDA_PATH = r"C:\Users\NewGr\llm\toolchain\cuda\bin\x64;C:\Users\NewGr\llm\toolchain\cuda\bin"

KANJI_VARIANTS = {
    "流动": "流動",
    "资产": "資産",
    "负债": "負債",
    "剩余": "剰余",
    "金额": "金額",
    "債權": "債権",
    "现在": "現在",
    "たな卸資産": "棚卸資産",
}


def clean_account_name(name: str) -> str:
    name = unicodedata.normalize("NFKC", name)
    name = re.sub(r"[\s\u3000()（）]", "", name)
    for k, v in KANJI_VARIANTS.items():
        name = name.replace(k, v)
    return name


COMPANIES = [
    {
        "id": "company_02_calbee",
        "name": "Calbee, Inc. (2229)",
        "golden_anchor": "dataset/benchmark_suite/company_02_calbee/golden_anchor.json",
        "pages": [
            "dataset/benchmark_suite/company_02_calbee/page_1.png",
            "dataset/benchmark_suite/company_02_calbee/page_2.png",
        ],
        "is_t_account": False,
    },
    {
        "id": "company_01_yamato",
        "name": "Yamato Mobility & Mfg. (7886)",
        "golden_anchor": "dataset/benchmark_suite/company_01_yamato/golden_anchor.json",
        "pages": [
            "dataset/benchmark_suite/company_01_yamato/page_1.png",
        ],
        "is_t_account": True,
    },
    {
        "id": "baseline_yamato",
        "name": "Baseline (Yamato 2026/25)",
        "golden_anchor": "baseline_tree",
        "pages": [
            "solution1/rendered_images_200dpi/balance_sheet_after_correction_page_1.png",
        ],
        "is_t_account": False,
    },
]

PROMPT_MARKDOWN = (
    "Convert this page to Markdown. Render the table as a Markdown table, one row per line, "
    "copying every account name and number exactly as printed."
)

PROMPT_HTML_T_ACCOUNT = (
    "You are an expert OCR table engine. Extract the entire balance sheet table from this Japanese financial document into an HTML <table>.\n"
    "This document has a two-column balance sheet format (Assets on the left, Liabilities and Net Assets on the right).\n"
    "Output ONLY the HTML <table> element starting with <table> and ending with </table>.\n"
    "Preserve all account names exactly as written, and keep negative symbols (such as △, ▲, or -) and numerals intact."
)


def run_model_inference(model: str, comp_id: str, img_path: str, is_t_account: bool = False) -> Tuple[str, float]:
    out_dir = ROOT / "benchmark_results" / "raw_cache" / model.replace(":", "_")
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_file = out_dir / f"{comp_id}_{Path(img_path).stem}.txt"
    time_file = out_dir / f"{comp_id}_{Path(img_path).stem}.time"

    if cache_file.exists() and time_file.exists():
        return cache_file.read_text(encoding="utf-8"), float(time_file.read_text().strip())

    t0 = time.perf_counter()

    if model == "unlimited-ocr-2":
        env = os.environ.copy()
        env["PATH"] = CUDA_PATH + ";" + env.get("PATH", "")
        cmd = [
            r"C:\Users\NewGr\llm\build-unlimited-ocr2\bin\llama-mtmd-cli.exe",
            "-m",
            r"C:\Users\NewGr\llm\model\Unlimited-OCR-2-Q4_K_M.gguf",
            "--mmproj",
            r"C:\Users\NewGr\llm\model\mmproj-Unlimited-OCR-2-F16.gguf",
            "-ngl",
            "99",
            "--jinja",
            "--temp",
            "0",
            "-c",
            "8192",
            "-n",
            "2048",
            "--image",
            str(ROOT / img_path),
            "-p",
            "<PAGE><__media__>Multi page parsing.",
        ]
        proc = subprocess.run(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
        raw_text = proc.stdout
    else:
        prompt = PROMPT_HTML_T_ACCOUNT if is_t_account else PROMPT_MARKDOWN
        with open(ROOT / img_path, "rb") as f:
            b64_img = base64.b64encode(f.read()).decode("utf-8")
        resp = ollama.chat(
            model=model,
            messages=[{"role": "user", "content": prompt, "images": [b64_img]}],
            options={"temperature": 0.0, "num_predict": 4096, "num_ctx": 16384},
        )
        raw_text = resp["message"]["content"]

    elapsed = time.perf_counter() - t0
    cache_file.write_text(raw_text, encoding="utf-8")
    time_file.write_text(f"{elapsed:.2f}")
    return raw_text, elapsed


def parse_t_account_rows(raw_text: str) -> List[Tuple[str, List[str]]]:
    """Parse 4-column T-account into distinct (account, values) pairs for Left (Assets) and Right (Liab/Equity)."""
    rows = []
    # 1. HTML Table
    soup = BeautifulSoup(raw_text, "html.parser")
    table = soup.find("table")
    if table:
        for tr in table.find_all("tr"):
            tds = [c.get_text(strip=True) for c in tr.find_all(["th", "td"])]
            if len(tds) >= 4:
                acc_l = clean_account_name(tds[0])
                val_l = tds[1]
                acc_r = clean_account_name(tds[2])
                val_r = tds[3]
                if acc_l and acc_l not in ["科目", "資産の部", "資産", "金額"]:
                    rows.append((acc_l, [val_l]))
                if acc_r and acc_r not in ["科目", "負債の部", "純資産の部", "負債及び純資産の部", "金額"]:
                    rows.append((acc_r, [val_r]))
            elif len(tds) >= 2:
                acc = clean_account_name(tds[0])
                if acc and acc not in ["科目", "資産の部", "負債の部", "純資産の部", "金額"]:
                    rows.append((acc, tds[1:]))
        if rows:
            return rows

    # 2. Markdown Table
    try:
        tree = parse_table_text(raw_text)
        for r in tree.rows:
            acc = clean_account_name(r.account_raw)
            if acc and acc not in ["科目", "資産の部", "負債の部", "純資産の部", "金額"]:
                if len(r.values) >= 3 and not r.values[1].replace(",", "").replace("-", "").isdigit():
                    rows.append((acc, [r.values[0]]))
                    acc_r = clean_account_name(r.values[1])
                    if acc_r and acc_r not in ["科目", "負債の部", "純資産の部", "金額"]:
                        rows.append((acc_r, [r.values[2]]))
                else:
                    rows.append((acc, r.values))
        if rows:
            return rows
    except Exception:
        pass

    # 3. Interleaved text lines (e.g. PaddleOCR)
    lines = [l.strip() for l in raw_text.splitlines() if l.strip()]
    i = 0
    while i < len(lines):
        line = lines[i]
        if i + 1 < len(lines):
            nxt = lines[i + 1].replace(",", "").replace("△", "").replace("-", "")
            if any(c.isdigit() for c in nxt) and not any(c.isdigit() for c in line[:3]):
                acc = clean_account_name(line)
                if acc and acc not in ["科目", "資産の部", "負債の部", "純資産の部", "金額"]:
                    rows.append((acc, [lines[i + 1]]))
                i += 2
                continue
        i += 1
    return rows


def evaluate_company(model: str, company: dict) -> dict:
    comp_id = company["id"]
    comp_name = company["name"]
    is_t = company["is_t_account"]
    model_rows = []
    total_time = 0.0

    if is_t:
        for p_path in company["pages"]:
            raw_text, elapsed = run_model_inference(model, comp_id, p_path, is_t)
            total_time += elapsed
            model_rows.extend(parse_t_account_rows(raw_text))
    else:
        trees = []
        for p_path in company["pages"]:
            raw_text, elapsed = run_model_inference(model, comp_id, p_path, is_t)
            total_time += elapsed
            try:
                tree = parse_table_text(raw_text)
                trees.append(tree)
            except Exception as e:
                print(f"[{model} on {comp_name}] parse_table_text warning on {p_path}: {e}")

        if trees:
            joined = trees[0]
            for t in trees[1:]:
                joined = join_tables(joined, t)
            for r in joined.rows:
                acc = clean_account_name(r.account_raw)
                if acc and acc not in ["科目", "資産の部", "負債の部", "純資産の部"]:
                    model_rows.append((acc, r.values))

    # Evaluate against golden
    if company["golden_anchor"] == "baseline_tree":
        gold_raw = get_baseline_raw_tree()
        golden_tree = normalize_tree(gold_raw)
    else:
        with open(ROOT / company["golden_anchor"], "r", encoding="utf-8") as f:
            golden_tree = NormalizedDocumentTree.model_validate_json(f.read())

    golden_dates = [p.date for p in golden_tree.periods]
    eval_golden = [it for it in golden_tree.items if it.role not in ["section_header", "group_header", "category_header"]]

    total_cells = 0
    exact_matches = 0
    mismatches = []
    model_idx = 0

    for g_item in eval_golden:
        g_acc = clean_account_name(g_item.account_jp)
        found_row = None
        for i in range(model_idx, min(model_idx + 4, len(model_rows))):
            m_acc, m_vals = model_rows[i]
            if g_acc in m_acc or m_acc in g_acc:
                found_row = m_vals
                model_idx = i + 1
                break
        if found_row is None:
            for i, (m_acc, m_vals) in enumerate(model_rows):
                if g_acc == m_acc:
                    found_row = m_vals
                    break

        for d_idx, date in enumerate(golden_dates):
            total_cells += 1
            expected_val = g_item.reported_values.get(date) if hasattr(g_item, "reported_values") else g_item.normalized_values.get(date)
            pred_val = parse_numeric_value(found_row[d_idx]) if found_row and d_idx < len(found_row) else None

            if expected_val is None:
                if pred_val is None or pred_val == 0.0:
                    exact_matches += 1
                else:
                    mismatches.append({"account": g_acc, "date": date, "exp": "None", "pred": str(pred_val)})
            else:
                if pred_val == expected_val:
                    exact_matches += 1
                else:
                    mismatches.append({"account": g_acc, "date": date, "exp": f"{expected_val:,.0f}", "pred": str(pred_val)})

    em_rate = (exact_matches / total_cells * 100) if total_cells > 0 else 0.0
    return {
        "model": model,
        "company": comp_name,
        "total_time": round(total_time, 2),
        "total_cells": total_cells,
        "exact_matches": exact_matches,
        "em_rate": round(em_rate, 2),
        "mismatches": mismatches,
    }


def main():
    models = [
        "paddleocr-vl-1.6:latest",
        "minicpm-ocr:latest",
        "ovisocr-3:latest",
        "xiaomi-ocr-0:latest",
        "lfm3-vl:latest",
        "unlimited-ocr-2",
        "olmocr-2:latest",
    ]

    print("=" * 80)
    print("STARTING EXPANDED VLM & OCR BENCHMARK EVALUATIONS")
    print(f"Models:    {models}")
    print(f"Filings:   {[c['name'] for c in COMPANIES]}")
    print("=" * 80)

    results = []
    for comp in COMPANIES:
        print(f"\n>>> EVALUATING {comp['name']} <<<")
        for m in models:
            try:
                res = evaluate_company(m, comp)
                results.append(res)
                print(
                    f"[{m:<24} on {comp['name']:<28}] {res['total_time']:>5.1f}s | "
                    f"EM: {res['exact_matches']:>3}/{res['total_cells']:<3} ({res['em_rate']:>5.1f}%)"
                )
            except Exception as e:
                print(f"[{m} on {comp['name']}] Error: {e}")

    out_json = ROOT / "benchmark_results" / "expanded_matrix_summary.json"
    out_json.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nAll evaluations complete! Saved to {out_json}")


if __name__ == "__main__":
    main()

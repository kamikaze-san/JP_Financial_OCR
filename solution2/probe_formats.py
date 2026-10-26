"""One-page probe: does a model answer a page with a Markdown or HTML table, and how many rows are right after conversion?

    python -m solution2.probe_formats qwen3.5:4b qwen3.5:2b gemma4:e2b-it-qat
Several prompts per format (Qwen3-VL's own mode words and a plain instruction), thinking off. Page: G-ライズ p6 (IFRS, 16 rows with numbers)."""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from solution1.models import RawDocumentTree  # noqa: E402
from solution2.extract import render_page  # noqa: E402
from solution2.formats import compare_numeric_rows, parse_table_text  # noqa: E402

SAMPLE = ROOT / "solution2" / "data_sample" / "tdnet"
DOC, PAGE = "140120261014550624", 5
PROMPTS = {
    "markdown (QwenVL word)": "QwenVL Markdown",
    "markdown (plain)": "Convert this page to Markdown. Render the table as a Markdown table, one row per line, copying every account name and number exactly as printed.",
    "html (QwenVL sentence)": "Parse this document page into QwenVL HTML format.",
    "html (plain)": "Convert the table on this page to HTML. Use one <tr> per row, with the account name in the first <td> and one <td> per numeric column. Output only the HTML.",
}


def main(models) -> int:
    import ollama
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    gold = RawDocumentTree.model_validate_json((SAMPLE / "prepared" / f"{DOC}_p{PAGE + 1}.json").read_text(encoding="utf-8"))
    img = render_page(SAMPLE / "raw" / DOC / f"{DOC}.pdf", PAGE, ROOT / "solution2" / "data" / "smoke", 200)
    for model in models:
        for name, prompt in PROMPTS.items():
            t0 = time.perf_counter()
            try:
                kw = {}
                try:
                    resp = ollama.chat(model=model, messages=[{"role": "user", "content": prompt, "images": [str(img)]}],
                                       options={"num_ctx": 16384, "num_predict": 8192, "temperature": 0.0}, think=False)
                except Exception:
                    resp = ollama.chat(model=model, messages=[{"role": "user", "content": prompt, "images": [str(img)]}],
                                       options={"num_ctx": 16384, "num_predict": 8192, "temperature": 0.0})
                text = resp["message"]["content"]
            except Exception as exc:
                print(f"{model:<20}{name:<24} error: {str(exc)[:80]}", flush=True)
                continue
            secs = time.perf_counter() - t0
            try:
                tree = parse_table_text(text)
                r = compare_numeric_rows(tree, gold)
                print(f"{model:<20}{name:<24} {secs:5.1f}s  rows {len(tree.rows):>2}  exact {r['exact']}/{r['gold_rows']}  misplaced {r['misplaced']} missing {r['missing']} extra {r['extra']}", flush=True)
            except Exception as exc:
                print(f"{model:<20}{name:<24} {secs:5.1f}s  no table ({str(exc)[:50]}); starts: {text[:70]!r}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

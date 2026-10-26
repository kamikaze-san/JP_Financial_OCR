"""One-page smoke test of vision models on the Stage-1 JSON read: does the model answer in the schema, how long does it take, how many rows are right?

    python -m solution2.smoke_models gemma4:e4b:off gemma4:e2b:on ministral-3:3b:default
A spec is model:mode with mode on | off | default (the model's own default for reasoning); add `@bands` to read the page in bands instead
(ministral-3:3b:default@bands)."""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from solution1.models import RawDocumentTree  # noqa: E402
from solution2.extract import ollama_extractor, render_page  # noqa: E402
from solution2.formats import compare_numeric_rows  # noqa: E402
from solution2.verify import parse_stage1, verify_document  # noqa: E402

SAMPLE = ROOT / "solution2" / "data_sample" / "tdnet"
DOC, PAGE = "140120261014550624", 5            # G-ライズ p6: an IFRS balance sheet, 16 rows with numbers


def smoke(spec: str) -> dict:
    spec_full = spec
    bands = spec.endswith("@bands")
    spec = spec[: -len("@bands")] if bands else spec
    model, mode = spec.rsplit(":", 1)
    think = {"on": True, "off": False, "default": None}[mode]
    gold = RawDocumentTree.model_validate_json((SAMPLE / "prepared" / f"{DOC}_p{PAGE + 1}.json").read_text(encoding="utf-8"))
    img = render_page(SAMPLE / "raw" / DOC / f"{DOC}.pdf", PAGE, ROOT / "solution2" / "data" / "smoke", 300 if bands else 200)
    if bands:
        from solution2.bands import BandConfig, band_extractor
        extractor = band_extractor(model, BandConfig(dpi=300, think=think))
    else:
        extractor = ollama_extractor(model, think=think)
    t0 = time.perf_counter()
    text = extractor(str(img))
    secs = time.perf_counter() - t0
    row = {"spec": spec_full, "secs": round(secs, 1), "answered": bool(text), "chars": len(text or "")}
    if text:
        try:
            tree, notes = parse_stage1(text)
            row.update(compare_numeric_rows(tree, gold))
            row["rows"] = len(tree.rows)
            row["trusted"] = verify_document(tree).trusted
        except Exception as exc:
            row["error"] = f"not Stage-1 JSON: {str(exc)[:70]}"
    return row


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    for spec in (argv if argv is not None else sys.argv[1:]):
        r = smoke(spec)
        print(json.dumps(r, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

import pytest

from solution1.models import RawDocumentTree
from solution2.formats import compare_numeric_rows, parse_table_text
from solution2.verify import verify_document

HTML = ("<html><body><p>決算短信</p><p>(単位：千円)</p><table><thead><tr><th>前連結会計年度</th><th>当連結会計年度</th></tr>"
        "<tr><th>(2025年3月31日)</th><th>(2026年3月31日)</th></tr></thead><tbody>"
        "<tr><td>資産の部</td><td></td></tr><tr><td>流動資産</td><td></td></tr>"
        "<tr><td>現金及び預金</td><td>1,000</td><td>1,100</td></tr>"
        "<tr><td>売掛金</td><td>500</td><td>－</td></tr>"
        "<tr><td>流動資産合計</td><td>1,500</td><td>1,100</td></tr></tbody></table></body></html>")

MARKDOWN = """```markdown
(単位：千円)

|  | 前連結会計年度 (2025年3月31日) | 当連結会計年度 (2026年3月31日) |
|---|---|---|
| **資産の部** |  |  |
| **流動資産** |  |  |
| 現金及び預金 | 1,000 | 1,100 |
| 売掛金 | 500 | - |
| 流動資産合計 | 1,500 | 1,100 |
```"""


@pytest.mark.parametrize("text", [HTML, MARKDOWN], ids=["html", "markdown"])
def test_table_text_becomes_a_verified_stage1_tree(text):
    tree = parse_table_text(text)
    assert tree.metadata.unit_raw.replace("(", "").replace(")", "") == "単位：千円"
    assert [p.raw_date for p in tree.metadata.periods] == ["(2025年3月31日)", "(2026年3月31日)"]
    labels = [(r.account_raw, r.values) for r in tree.rows]
    assert labels[0] == ("資産の部", []) and labels[1] == ("流動資産", [])          # headings are rows without values, not metadata
    assert ("現金及び預金", ["1,000", "1,100"]) in labels
    assert not [f for f in verify_document(tree).findings if f.kind == "equation_failed"]      # 流動資産合計 balances (a half statement is not trusted as a whole)


def test_no_table_is_an_error():
    with pytest.raises(ValueError):
        parse_table_text("<html><body><div class='image' data-bbox='0 0 1000 1000'></div></body></html>")


def test_row_comparison_ignores_structure_and_sees_a_shift():
    gold = parse_table_text(HTML)
    assert compare_numeric_rows(parse_table_text(MARKDOWN), gold) == {"gold_rows": 3, "exact": 3, "misplaced": 0, "missing": 0, "extra": 0}
    shifted = RawDocumentTree.model_validate_json(gold.model_dump_json())
    shifted.rows[2].account_raw, shifted.rows[3].account_raw = shifted.rows[3].account_raw, shifted.rows[2].account_raw
    res = compare_numeric_rows(shifted, gold)
    assert res["exact"] == 1 and res["misplaced"] == 2


def test_indentation_spelled_as_markup_is_not_part_of_the_label():
    text = ("(単位：千円)\n\n|  | 前期 (2025年3月31日) | 当期 (2026年3月31日) |\n|---|---|---|\n| **負債の部** |  |  |\n"
            "| \quad\quad借入金 | 100 | 110 |\n| &nbsp;&nbsp;&nbsp;&nbsp;社債 | 50 | 60 |\n| 負債合計 | 150 | 170 |\n")
    tree = parse_table_text(text)
    labels = [r.account_raw for r in tree.rows]
    assert "借入金" in labels and "社債" in labels
    assert [r.indent_level for r in tree.rows if r.account_raw == "借入金"] == [2]


def test_math_wrapped_numbers_and_plain_text_rows_are_read():
    md = ("(単位：千円)\n\n| | 前期 (2025年3月31日) | 当期 (2026年3月31日) |\n| :--- | :--- | :--- |\n| **資産** | | |\n"
          "| 現金 | $1,000$ | $1,100$ |\n| 売掛金 | $500$ | - |\n| 資産合計 | $1,500$ | $1,100$ |\n")
    tree = parse_table_text(md)
    assert [(r.account_raw, r.values) for r in tree.rows if r.values] == [("現金", ["1,000", "1,100"]), ("売掛金", ["500", "-"]), ("資産合計", ["1,500", "1,100"])]
    plain = "```markdown\n(単位：千円)\n前期 (2025年3月31日) 当期 (2026年3月31日)\n資産\n現金 1,000 1,100\n売掛金 500 -\n資産合計 1,500 1,100\n```"
    rows = [(r.account_raw, r.values) for r in parse_table_text(plain).rows if r.values]
    assert rows == [("現金", ["1,000", "1,100"]), ("売掛金", ["500", "-"]), ("資産合計", ["1,500", "1,100"])]

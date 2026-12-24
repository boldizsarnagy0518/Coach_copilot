"""The drawing of a training block."""

from src.demo import VERA, spreadsheets
from src.sheet_view import block_html

GRID = spreadsheets()[0].worksheet("C2B1").get_all_values()


def test_block_marks_only_the_used_cells():
    html = block_html("C2B1", GRID, {"T7"})
    assert html.count("used in the answer") == 1
    assert 'class="set used" id="cell-T7"' in html
    assert "2.5 kg under plan" in html and "Week 4" in html and "Friday" in html


def test_sheet_text_cannot_add_html():
    grid = [list(r) for r in GRID]
    grid[6][1] = "<script>x</script>"
    assert "<script>" not in block_html("<b>C2B1</b>", grid) and "<b>C2B1" not in block_html("<b>C2B1</b>", grid)
    assert "<script>" not in block_html("Other", [["<script>x</script>", "1"]])


def test_another_layout_is_shown_as_it_is():
    html = block_html("Other", [["Squat", "101"], ["", ""], [VERA, "51"]], {"A1"})
    assert "Squat" in html and 'id="cell-A3"' in html and 'class="used"' in html

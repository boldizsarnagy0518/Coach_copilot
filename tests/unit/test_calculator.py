"""Tests for calculator helpers and tool wrappers."""

import pytest

from src.tools.calculators import (
    calculate_e1rm,
    calculate_e1rm_with_rpe,
    calculate_ipf_gl,
    calculate_plates,
    calculate_training_weight,
    e1rm,
    ipf_gl,
    plates,
)


# The coach's chart, written down a second time on purpose: it checks the file that the app reads.
CHART = """\
rpe,1,2,3,4,5,6,7,8,9,10,11,12
10,100,95.5,92.2,89.2,86.3,83.7,81.1,78.6,76.2,73.9,70.7,68
9.5,97.8,93.9,90.7,87.8,85,82.4,79.9,77.4,75.1,72.3,69.4,66.7
9,95.5,92.2,89.2,86.3,83.7,81.1,78.6,76.2,73.9,70.7,68,65.3
8.5,93.9,90.7,87.8,85,82.4,79.9,77.4,75.1,72.3,69.4,66.7,64
8,92.2,89.2,86.3,83.7,81.1,78.6,76.2,73.9,70.7,68,65.3,62.6
7.5,90.7,87.8,85,82.4,79.9,77.4,75.1,72.3,69.4,66.7,64,61.3
7,89.2,86.3,83.7,81.1,78.6,76.2,73.9,70.7,68,65.3,62.6,59.9
6.5,87.8,85,82.4,79.9,77.4,75.1,72.3,69.4,66.7,64,61.3,58.6
6,86.3,83.7,81.1,78.6,76.2,73.9,70.7,68,65.3,62.6,59.9,57.2
5.5,85,82.4,79.9,77.4,75.1,72.3,69.4,66.7,64,61.3,58.6,55.8
5,83.7,81.1,78.6,76.2,73.9,70.7,68,65.3,62.6,59.9,57.2,54.4
4.5,82.4,79.9,77.4,75.1,72.3,69.4,66.7,64,61.3,58.6,55.8,53
4,81.1,78.6,76.2,73.9,70.7,68,65.3,62.6,59.9,57.2,54.4,51.6"""


def test_e1rm_basic():
    assert e1rm(100, 5) == 116.7
    assert e1rm(140, 1) == 140.0


def test_e1rm_validation():
    with pytest.raises(ValueError):
        e1rm(-1, 5)
    with pytest.raises(ValueError):
        e1rm(100, 0)


def test_ipf_gl_basic():
    assert ipf_gl(600, 83, is_male=True) > 0
    assert ipf_gl(450, 63, is_male=False) > 0


def test_plates_basic():
    result = plates(140)
    assert result["actual"] == 140
    assert 25 in result["plates"]


def test_plates_validation():
    with pytest.raises(ValueError):
        plates(15, bar=20)


def test_tool_wrappers_return_text():
    assert "E1RM:" in calculate_e1rm.invoke({"weight": 100, "reps": 5})
    assert "IPF GL Points:" in calculate_ipf_gl.invoke(
        {"total": 600, "bodyweight": 83, "is_male": True}
    )
    assert "Per side:" in calculate_plates.invoke({"target": 100, "bar": 20})


def test_every_chart_cell():
    header, *lines = [line.split(",") for line in CHART.splitlines()]
    cells = [(rpe, reps, percent) for rpe, *row in lines for reps, percent in zip(header[1:], row, strict=True)]
    assert len(cells) == 13 * 12
    for rpe, reps, percent in cells:
        text = calculate_training_weight.invoke({"max_weight": 100, "reps": int(reps), "rpe": float(rpe)})
        assert f"is {percent}% of 1RM" in text and f"exactly {percent} kg" in text
        assert "E1RM: 100.0 kg" in calculate_e1rm_with_rpe.invoke({"weight": float(percent), "reps": int(reps), "rpe": float(rpe)})


def test_training_weight_shows_percent_exact_and_rounded_weight():
    text = calculate_training_weight.invoke({"max_weight": 200, "reps": 5, "rpe": 7.5})
    assert "79.9%" in text and "exactly 159.8 kg" in text and "rounded to 2.5 kg: 160 kg" in text
    assert "79.9%" in text and "pontosan 159.8 kg" in text and "2.5 kg-ra kerekítve 160 kg" in text


def test_a_weight_in_the_middle_is_rounded_up():
    for max_weight, rounded in ((101.25, "102.5"), (103.75, "105")):
        assert f"rounded to 2.5 kg: {rounded} kg." in calculate_training_weight.invoke({"max_weight": max_weight, "reps": 1, "rpe": 10})


def test_e1rm_names_its_method():
    with_rpe = calculate_e1rm_with_rpe.invoke({"weight": 100, "reps": 5, "rpe": 7.5})
    assert "125.2 kg" in with_rpe and "RPE chart" in with_rpe and "RPE-táblázat" in with_rpe and "Epley" not in with_rpe
    for tool in (calculate_e1rm, calculate_e1rm_with_rpe):
        text = tool.invoke({"weight": 100, "reps": 5})
        assert text == "E1RM: 116.7 kg (Epley formula: 100.0 * (1 + 5/30))"


@pytest.mark.parametrize("reps, rpe", [(5, 7.3), (5, 3), (5, 3.5), (5, 10.5), (13, 8), (0, 8)])
def test_outside_the_chart_is_an_error(reps, rpe):
    for text in (
        calculate_training_weight.invoke({"max_weight": 200, "reps": reps, "rpe": rpe}),
        calculate_e1rm_with_rpe.invoke({"weight": 100, "reps": reps, "rpe": rpe}),
    ):
        assert text.startswith("Error") and "4 to 10 in steps of 0.5" in text and "1 to 12" in text
        assert "4 és 10 közötti" in text and "1-12 ismétlés" in text
        assert "%" not in text and " kg" not in text


def test_a_max_has_to_be_positive():
    assert calculate_training_weight.invoke({"max_weight": 0, "reps": 5, "rpe": 8}).startswith("Error")

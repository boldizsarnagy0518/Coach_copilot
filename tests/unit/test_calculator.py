"""Tests for calculator helpers and tool wrappers."""

import pytest

from src.tools.calculators import (
    calculate_e1rm,
    calculate_ipf_gl,
    calculate_plates,
    e1rm,
    ipf_gl,
    plates,
)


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

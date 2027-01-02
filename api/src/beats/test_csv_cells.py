"""Typed text in a CSV file: what a spreadsheet would run, and what it wouldn't."""

import pytest

from beats.domain.csv_cells import typed_cell


@pytest.mark.parametrize("text", ["=1+1", "+1", "-1", "@SUM(A1)", "\t=1", "\r=1", "=1\nx"])
def test_what_would_start_a_formula_is_text(text):
    assert typed_cell(text) == f"'{text}"


@pytest.mark.parametrize("text", ["Invoice = paid", "a\n=1", "'=1", "Müller", "10:30 call"])
def test_anything_else_is_as_it_was_typed(text):
    assert typed_cell(text) == text


def test_nothing_is_a_blank():
    assert typed_cell(None) == typed_cell("") == ""

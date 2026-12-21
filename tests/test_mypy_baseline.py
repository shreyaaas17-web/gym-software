from collections import Counter

import pytest

from scripts.check_mypy_baseline import (
    BaselineCheckError,
    diagnostics_over_baseline,
    parse_mypy_output,
)


def test_diagnostics_ignore_source_line_numbers():
    first = parse_mypy_output(
        "app/example.py:10: error: Bad type [arg-type]\n"
        "Found 1 error in 1 file (checked 4 source files)\n",
        return_code=1,
    )
    later = parse_mypy_output(
        "app/example.py:99: error: Bad type [arg-type]\n"
        "Found 1 error in 1 file (checked 4 source files)\n",
        return_code=1,
    )

    assert first.diagnostics == later.diagnostics


def test_additional_copy_of_existing_error_is_a_new_diagnostic():
    baseline = Counter({("app/example.py", "arg-type", "Bad type"): 1})
    current = Counter({("app/example.py", "arg-type", "Bad type"): 2})

    assert diagnostics_over_baseline(current, baseline) == Counter(
        {("app/example.py", "arg-type", "Bad type"): 1}
    )


@pytest.mark.parametrize(
    "output",
    [
        "app/example.py:1: error: Bad type [arg-type]\n",
        "app/example.py:1: error: Bad type [arg-type]\n"
        "Found 1 error in 1 file (errors prevented further checking)\n",
    ],
)
def test_missing_or_early_completion_summary_fails_closed(output):
    with pytest.raises(BaselineCheckError):
        parse_mypy_output(output, return_code=1, minimum_checked=1)


def test_mypy_crash_fails_closed_even_if_output_contains_a_summary():
    with pytest.raises(BaselineCheckError, match="unexpectedly"):
        parse_mypy_output(
            "Found 0 errors in 0 files (checked 0 source files)\n",
            return_code=2,
        )


def test_fewer_checked_files_than_baseline_fails_closed():
    with pytest.raises(BaselineCheckError, match="checked only"):
        parse_mypy_output(
            "Success: no issues found in 129 source files\n",
            return_code=0,
            minimum_checked=130,
        )

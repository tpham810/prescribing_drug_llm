"""Smoke tests for the prescribing_drug_llm package."""

import prescribing_drug_llm


def test_package_imports() -> None:
    """Package imports cleanly."""
    assert prescribing_drug_llm.__doc__ is not None

# INF601 - Advanced Programming in Python
# Alex Crenshaw
# Final Project

"""Tests for CVE ID extraction."""

import pytest

from app.services.cves import extract_cves


def test_single_cve():
    assert extract_cves("Patch CVE-2024-3400 now.") == ["CVE-2024-3400"]


def test_multiple_cves_sorted_by_year_then_number():
    text = "Fixes CVE-2024-10000, CVE-2023-4966 and CVE-2024-9999."
    assert extract_cves(text) == ["CVE-2023-4966", "CVE-2024-9999", "CVE-2024-10000"]


def test_duplicates_collapse():
    assert extract_cves("CVE-2024-3400 ... CVE-2024-3400 ... cve-2024-3400") == ["CVE-2024-3400"]


def test_lowercase_is_normalized():
    assert extract_cves("see cve-2021-44228") == ["CVE-2021-44228"]


@pytest.mark.parametrize("dash", ["‐", "‑", "–", "—"])
def test_unicode_dashes_are_normalized(dash):
    assert extract_cves(f"CVE{dash}2021{dash}44228") == ["CVE-2021-44228"]


@pytest.mark.parametrize("cve", ["CVE-2024-1234", "CVE-2024-12345", "CVE-2024-123456", "CVE-2024-1234567"])
def test_four_to_seven_digit_numbers(cve):
    assert extract_cves(cve) == [cve]


def test_leading_zeros_are_kept():
    assert extract_cves("CVE-2014-0160 (Heartbleed)") == ["CVE-2014-0160"]


@pytest.mark.parametrize(
    "text",
    [
        "CVE-24-1234",  # 2-digit year
        "CVE-2024-123",  # too few digits
        "CVE-2024-12345678",  # too many digits
        "XCVE-2024-1234",  # part of a longer word
        "CVE-2024-1234a",  # letters stuck to the end
        "CVE 2024 1234",  # spaces, not dashes
        "CVE-٢٠٢٤-1234",  # Arabic-Indic digits are not [0-9]
    ],
)
def test_invalid_formats_are_ignored(text):
    assert extract_cves(text) == []


def test_cve_inside_punctuation_and_html():
    text = '(CVE-2023-20198), <a href="x">CVE-2023-20273</a>; "CVE-2023-4966".'
    assert extract_cves(text) == ["CVE-2023-4966", "CVE-2023-20198", "CVE-2023-20273"]


@pytest.mark.parametrize("text", ["", None, "A Cisco zero-day is being exploited."])
def test_no_cves(text):
    # The last case is the documented limitation: no CVE ID, no match.
    assert extract_cves(text) == []

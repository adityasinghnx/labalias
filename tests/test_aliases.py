"""One test per alias in the table, plus the ambiguous and unknown cases."""

from __future__ import annotations

import pytest

from labalias import AMBIGUOUS, MARKERS, normalize

HIGH = [(alias, m.loinc_code) for m in MARKERS for alias in m.aliases]
MEDIUM = [(alias, m.loinc_code) for m in MARKERS for alias in m.assumed_aliases]


@pytest.mark.parametrize(("alias", "code"), HIGH)
def test_every_alias_maps_with_high_confidence(alias: str, code: str) -> None:
    r = normalize(alias)
    assert r.matched
    assert r.loinc_code == code
    assert r.confidence == "high"
    assert r.needs_review is False


@pytest.mark.parametrize(("alias", "code"), MEDIUM)
def test_every_assumed_alias_maps_with_medium_confidence_and_a_note(alias: str, code: str) -> None:
    r = normalize(alias)
    assert r.loinc_code == code
    assert r.confidence == "medium"
    assert r.notes, "an assumed mapping must say what it assumed"
    assert r.needs_review is False


@pytest.mark.parametrize("alias", sorted(AMBIGUOUS))
def test_every_ambiguous_name_needs_review_and_has_no_code(alias: str) -> None:
    r = normalize(alias, 1.0, "mg/dL")
    assert r.matched is False
    assert r.loinc_code is None
    assert r.value is None
    assert r.needs_review is True
    assert r.confidence == "none"


@pytest.mark.parametrize(
    ("printed", "code"),
    [
        ("S. Creatinine", "2160-0"),
        ("Serum Creatinine", "2160-0"),
        ("CREATININE, SERUM", "2160-0"),
        ("Glycosylated Hb", "4548-4"),
        ("Glyco Hb", "4548-4"),
        ("HbA1c", "4548-4"),
        ("SGPT", "1742-6"),
        ("ALT (SGPT)", "1742-6"),
        ("S.G.O.T.", "1920-8"),
        ("SGOT", "1920-8"),
        ("Total Leucocyte Count (TLC)", "26464-8"),
        ("TLC", "26464-8"),
        ("Haemoglobin", "718-7"),
        ("T3 - Total", "3053-6"),
        ("Free T4", "3024-7"),
        ("TSH", "3016-3"),
        ("25-OH Vitamin D", "62292-8"),
        ("Vitamin B12", "2132-9"),
        ("S. Bilirubin (Total)", "1975-2"),
        ("Blood Urea Nitrogen", "3094-0"),
    ],
)
def test_printed_spellings(printed: str, code: str | None) -> None:
    assert normalize(printed).loinc_code == code


def test_case_and_punctuation_are_ignored() -> None:
    assert normalize("  s.  CREATININE  ").loinc_code == "2160-0"
    assert normalize("glyco-hb").loinc_code == "4548-4"


def test_specimen_prefix_is_only_dropped_for_known_names() -> None:
    assert normalize("S. Something Else").matched is False


def test_unknown_name_needs_review() -> None:
    r = normalize("Made Up Marker X", 5, "mg/dL")
    assert r.matched is False
    assert r.loinc_code is None
    assert r.needs_review is True


def test_tc_lists_both_candidates() -> None:
    assert set(normalize("TC").candidates) == {"26464-8", "2093-3"}


def test_dlc_is_a_panel_with_no_candidates() -> None:
    r = normalize("DLC")
    assert r.needs_review is True
    assert r.candidates == ()


def test_urea_and_bun_are_kept_apart() -> None:
    assert normalize("Blood Urea").loinc_code == "3091-6"
    assert normalize("BUN").loinc_code == "3094-0"


def test_result_carries_long_common_name() -> None:
    r = normalize("SGPT")
    assert r.loinc_long_common_name == (
        "Alanine aminotransferase [Enzymatic activity/volume] in Serum or Plasma"
    )


def test_dotted_abbreviations_collapse_and_match() -> None:
    sgot = normalize("S.G.O.T.")
    assert sgot.matched is True
    assert sgot.loinc_code == "1920-8"
    assert sgot.needs_review is False

    sgpt = normalize("S.G.P.T.")
    assert sgpt.matched is True
    assert sgpt.loinc_code == "1742-6"
    assert sgpt.needs_review is False


def test_dotted_abbreviations_do_not_break_prefixes_or_false_match() -> None:
    assert normalize("S. Creatinine").loinc_code == "2160-0"

    unknown = normalize("X.Y.Z.")
    assert unknown.matched is False
    assert unknown.needs_review is True


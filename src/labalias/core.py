"""Name and unit normalization."""

from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass
from typing import Any, Literal

from ._data import AMBIGUOUS, MARKERS, SOURCES, Marker
from .units import normalize_unit

Confidence = Literal["high", "medium", "none"]

# Leading words that some reports put before the test name ("S. Creatinine").
# They are only dropped when the rest of the name is a known alias.
_SPECIMEN_PREFIXES = ("s", "serum", "sr")


def normalize_name(name: str) -> str:
    """Lower-case ``name`` and turn all punctuation into single spaces.

    >>> normalize_name("S. Creatinine")
    's creatinine'
    >>> normalize_name("ALT (SGPT)")
    'alt sgpt'
    """
    s = name.lower().replace("&", " and ")
    # Collapse dotted single-letter abbreviations (e.g. "S.G.O.T." -> "sgot")
    # without touching single-letter prefixes like "S. Creatinine" or decimals.
    s = re.sub(
        r"(?<![a-z0-9])(?:[a-z]\.)+[a-z]\.?(?![a-z0-9])",
        lambda m: m.group(0).replace(".", ""),
        s,
    )
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return " ".join(s.split())


def _build_index() -> dict[str, tuple[Marker, str | None]]:
    index: dict[str, tuple[Marker, str | None]] = {}
    for marker in MARKERS:
        entries = [(a, None) for a in marker.aliases] + list(marker.assumed_aliases.items())
        for alias, note in entries:
            if alias in index or alias in AMBIGUOUS:
                raise ValueError(f"alias {alias!r} is defined twice")
            index[alias] = (marker, note)
    return index


_INDEX = _build_index()
_BY_CODE = {m.loinc_code: m for m in MARKERS}


@dataclass(frozen=True)
class Result:
    """What ``normalize`` found.

    ``needs_review`` is True whenever a person should look before the result is
    used: the name is unknown or ambiguous, the unit is unknown, or the value
    could not be read.
    """

    input_name: str
    input_value: Any
    input_unit: str | None
    matched: bool
    loinc_code: str | None
    loinc_long_common_name: str | None
    canonical_unit: str | None
    value: float | None
    confidence: Confidence
    needs_review: bool
    notes: tuple[str, ...] = ()
    candidates: tuple[str, ...] = ()
    conversion_source: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["notes"] = list(self.notes)
        d["candidates"] = list(self.candidates)
        return d


def _lookup(key: str) -> tuple[Marker, str | None] | str | None:
    """Return (marker, note), an AMBIGUOUS key, or None."""
    words = key.split(" ")
    tries = [key]
    if len(words) > 1 and words[0] in _SPECIMEN_PREFIXES:
        tries.append(" ".join(words[1:]))
    for k in tries:
        if k in AMBIGUOUS:
            return k
        if k in _INDEX:
            return _INDEX[k]
    return None


def _parse_value(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str):
        try:
            number = float(value.strip())
        except ValueError:
            return None
    else:
        return None
    return number if math.isfinite(number) else None


def normalize(name: str, value: Any = None, unit: str | None = None) -> Result:
    """Map a printed lab test name (and optionally its value and unit) to LOINC.

    >>> r = normalize("S. Creatinine", 1.0, "mg/dL")
    >>> r.loinc_code, r.value, r.canonical_unit, r.needs_review
    ('2160-0', 1.0, 'mg/dL', False)
    """
    base = {"input_name": name, "input_value": value, "input_unit": unit}
    found = _lookup(normalize_name(name))

    if found is None:
        return Result(
            **base,
            matched=False,
            loinc_code=None,
            loinc_long_common_name=None,
            canonical_unit=None,
            value=None,
            confidence="none",
            needs_review=True,
            notes=("Name not in the labalias table.",),
        )

    if isinstance(found, str):
        amb = AMBIGUOUS[found]
        return Result(
            **base,
            matched=False,
            loinc_code=None,
            loinc_long_common_name=None,
            canonical_unit=None,
            value=None,
            confidence="none",
            needs_review=True,
            notes=(amb.reason,),
            candidates=amb.candidates,
        )

    marker, assumption = found
    notes: list[str] = []
    confidence: Confidence = "high"
    if assumption:
        notes.append(assumption)
        confidence = "medium"

    needs_review = False
    converted: float | None = None
    source: str | None = None

    conversion = marker.units.get(normalize_unit(unit)) if unit is not None else None
    if unit is not None and conversion is None:
        needs_review = True
        notes.append(
            f"Unit {unit!r} is not known for {marker.loinc_code}; "
            f"expected one of: {', '.join(sorted(marker.units))}."
        )

    if value is not None:
        number = _parse_value(value)
        if number is None:
            needs_review = True
            notes.append(f"Value {value!r} is not a plain number.")
        elif unit is None:
            needs_review = True
            notes.append("A value was given without a unit.")
        elif conversion is not None:
            converted = number * conversion.factor + conversion.offset
            if conversion.source is not None:
                source = SOURCES[conversion.source]

    return Result(
        **base,
        matched=True,
        loinc_code=marker.loinc_code,
        loinc_long_common_name=marker.long_common_name,
        canonical_unit=marker.canonical_unit,
        value=converted,
        confidence=confidence,
        needs_review=needs_review,
        notes=tuple(notes),
        conversion_source=source,
    )


def list_markers() -> list[dict[str, Any]]:
    """Return the curated table as plain dicts (code, name, unit, aliases)."""
    return [
        {
            "loinc_code": m.loinc_code,
            "loinc_long_common_name": m.long_common_name,
            "canonical_unit": m.canonical_unit,
            "aliases": sorted([*m.aliases, *m.assumed_aliases]),
            "units": sorted(m.units),
        }
        for m in MARKERS
    ]


def get_marker(loinc_code: str) -> Marker | None:
    return _BY_CODE.get(loinc_code)

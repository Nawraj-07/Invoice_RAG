"""Configurable bank-statement column profiles."""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class ColumnBand:
    """Column identified by absolute page coords or relative fractions (0–1)."""

    name: str
    x0: float
    x1: float


@dataclass
class BankProfile:
    id: str
    name: str
    detect_patterns: list[re.Pattern[str]]
    columns: list[ColumnBand]
    date_patterns: list[re.Pattern[str]]
    header_keywords: list[str] = field(default_factory=list)
    footer_keywords: list[str] = field(default_factory=list)
    letterhead_keywords: list[str] = field(default_factory=list)
    period_line_patterns: list[re.Pattern[str]] = field(default_factory=list)
    summary_keywords: list[str] = field(default_factory=list)
    # Explicit markers that open the statement-summary zone (not mid-table labels)
    summary_markers: list[str] = field(default_factory=list)
    # Label → field map for columnar STATEMENT SUMMARY blocks
    summary_label_map: dict[str, str] = field(default_factory=dict)
    holder_patterns: list[re.Pattern[str]] = field(default_factory=list)
    # Relative y band where txn table usually starts (skip letterhead)
    table_top_ratio: float = 0.18
    table_bottom_ratio: float = 0.92
    # Max distance (as fraction of page width) for nearest-band assignment
    nearest_band_max_frac: float = 0.04
    # Max fraction of page width for the transaction-date column when derived from headers
    date_band_max_frac: float = 0.11


# Registry filled by modules
_PROFILES: dict[str, BankProfile] = {}


def register_profile(profile: BankProfile) -> BankProfile:
    _PROFILES[profile.id] = profile
    return profile


def get_profile(profile_id: str) -> BankProfile | None:
    return _PROFILES.get(profile_id)


def detect_profile(sample_text: str) -> BankProfile | None:
    text = sample_text or ""
    for profile in _PROFILES.values():
        if profile.id == "generic_indian":
            continue
        if any(p.search(text) for p in profile.detect_patterns):
            return profile
    # Generic Indian bank statement heuristic
    if re.search(r"(?i)closing\s+balance|withdrawal\s+amt|deposit\s+amt|value\s*dt", text):
        return _PROFILES.get("generic_indian") or _PROFILES.get("hdfc")
    return None


def list_profiles() -> list[BankProfile]:
    return list(_PROFILES.values())

"""Allowlisted mapping from pack calculation_handler IDs → calc.py handlers.

Never execute code from JSON. Missing IDs are ignored safely.
"""

from __future__ import annotations

from collections.abc import Callable

# Handler IDs declared in D2 packs → private calc functions by name.
# Values are import-time resolved in try_calculate to avoid circular imports.
CALC_HANDLER_ALLOWLIST: dict[str, str] = {
    "gst_percent": "_gst",
    "tds_flat": "_tds_flat",
    "working_capital": "_working_capital",
    "ratio": "_ratio",
    "gross_net_profit": "_gross_net_profit",
}


def resolve_allowed_handler_names(handler_ids: list[str] | None) -> list[str]:
    """Return allowlisted calc function names for configured pack IDs (order preserved)."""
    if not handler_ids:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for hid in handler_ids:
        key = (hid or "").strip()
        fn = CALC_HANDLER_ALLOWLIST.get(key)
        if not fn or fn in seen:
            continue
        seen.add(fn)
        out.append(fn)
    return out


def filter_handlers_by_names(
    all_handlers: tuple[Callable[..., dict | None], ...],
    preferred_names: list[str],
) -> tuple[Callable[..., dict | None], ...]:
    """Reorder: preferred allowlisted handlers first, then the rest (deduped)."""
    by_name = {fn.__name__: fn for fn in all_handlers}
    ordered: list[Callable[..., dict | None]] = []
    seen: set[str] = set()
    for name in preferred_names:
        fn = by_name.get(name)
        if fn is None or name in seen:
            continue
        ordered.append(fn)
        seen.add(name)
    for fn in all_handlers:
        if fn.__name__ in seen:
            continue
        ordered.append(fn)
        seen.add(fn.__name__)
    return tuple(ordered)

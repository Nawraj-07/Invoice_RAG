
from pathlib import Path


def guess_domain(relative_path: str) -> str:
    normalized_path = relative_path.replace("\\", "/").lower()
    path_parts = normalized_path.split("/")

    if "audit_tax" in path_parts:
        return "audit"

    if "raw/itr_downloads" in normalized_path:
        return "direct_tax"

    if "raw/rbi_downloads" in normalized_path:
        return "rbi_banking"

    if "raw/rag" in normalized_path:
        if "company_law" in normalized_path:
            return "company_law"
        return "firm"

    if any(
        keyword in normalized_path
        for keyword in ("municipal", "mohua", "haryana")
    ):
        return "municipal"

    return "unknown"

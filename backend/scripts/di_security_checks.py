"""ClamAV EICAR, oversize validation, API key hash storage checks."""

from __future__ import annotations

import tempfile
from pathlib import Path

from app.core.config import settings
from app.db import SessionLocal
from app.document_intelligence.malware import scan_file
from app.document_intelligence.validation import validate_upload
from app.models.user import ApiKey


def main() -> None:
    eicar = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
    p = Path(tempfile.gettempdir()) / "eicar.com"
    p.write_bytes(eicar)
    clean, err = scan_file(p)
    print("CLAMAV_CLEAN", clean)
    print("CLAMAV_ERR", err)
    p.unlink(missing_ok=True)

    oversized = b"%PDF-1.4\n" + (b"0" * (settings.UPLOAD_MAX_FILE_BYTES + 1))
    vr = validate_upload(filename="big.pdf", data=oversized)
    print("OVERSIZE_OK", vr.ok)
    print("OVERSIZE_ERR", vr.error)

    session = SessionLocal()
    rows = session.query(ApiKey).limit(10).all()
    print("API_KEYS", len(rows))
    for row in rows:
        assert len(row.key_hash) == 64
        assert not row.key_hash.startswith("cak_")
        print("HASH_OK", row.id, "prefix", row.key_prefix)
    session.close()
    print("SECURITY_CHECKS_DONE")


if __name__ == "__main__":
    main()

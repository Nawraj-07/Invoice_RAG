"""Tests for controlled Qdrant consistency repair (mocked externals)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.ingest import repair_qdrant
from app.ingest.repair_qdrant import (
    inspect_document,
    repair_document,
    repair_documents,
    verify_document_consistency,
)


def _chunk(chunk_id: int, document_id: int = 1) -> SimpleNamespace:
    return SimpleNamespace(
        id=chunk_id,
        document_id=document_id,
        page_number=1,
        chunk_index=chunk_id,
        text=f"text-{chunk_id}",
        char_count=10,
    )


def _point(point_id: int, document_id: int = 1, **payload_overrides) -> dict:
    payload = {
        "document_id": document_id,
        "chunk_id": point_id,
        "page_number": 1,
        "chunk_index": 0,
        "relative_path": "doc.pdf",
        "text": f"text-{point_id}",
        "char_count": 10,
    }
    payload.update(payload_overrides)
    return {"id": point_id, "payload": payload}


def _session_with_doc(
    document: SimpleNamespace | None,
    chunks: list[SimpleNamespace],
) -> MagicMock:
    session = MagicMock()
    session.get.return_value = document

    query = MagicMock()
    filtered = MagicMock()
    ordered = MagicMock()
    ordered.all.return_value = chunks
    filtered.order_by.return_value = ordered
    query.filter.return_value = filtered
    session.query.return_value = query
    return session


def test_dry_run_does_not_call_embed_or_mutate():
    document = SimpleNamespace(
        id=1,
        relative_path="a.pdf",
        ingest_status="embedded",
    )
    chunks = [_chunk(10), _chunk(11)]
    session = _session_with_doc(document, chunks)
    embed_fn = MagicMock()
    lister = MagicMock(return_value=[_point(10), _point(99)])  # one orphan

    report = repair_document(
        session,
        1,
        execute=False,
        embed_fn=embed_fn,
        qdrant_lister=lister,
    )

    embed_fn.assert_not_called()
    session.commit.assert_not_called()
    assert report.executed is False
    assert report.planned_action == "re_embed_via_embed_document"
    assert report.orphan_point_ids == [99]
    assert report.missing_chunk_ids == [11]
    assert report.success is True


def _load_cli_module():
    import importlib.util
    from pathlib import Path

    path = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "repair_qdrant_documents.py"
    )
    spec = importlib.util.spec_from_file_location(
        "repair_qdrant_documents_cli",
        path,
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_missing_execute_flag_in_cli_defaults_to_dry_run():
    cli = _load_cli_module()

    with patch.object(cli, "init_db"), patch.object(
        cli, "SessionLocal"
    ) as session_local, patch.object(
        cli, "repair_documents", return_value=[]
    ) as repair:
        session_local.return_value = MagicMock()
        code = cli.main(["--ids", "1,2"])

    assert code == 0
    kwargs = repair.call_args.kwargs
    assert kwargs["execute"] is False


def test_only_explicit_ids_are_processed():
    document = SimpleNamespace(
        id=5,
        relative_path="a.pdf",
        ingest_status="embedded",
    )
    session = _session_with_doc(document, [_chunk(1, 5)])
    seen: list[int] = []

    def fake_lister(doc_id: int) -> list[dict]:
        seen.append(doc_id)
        return [_point(1, document_id=doc_id)]

    reports = repair_documents(
        session,
        [5, 5],
        execute=False,
        qdrant_lister=fake_lister,
    )
    assert [r.document_id for r in reports] == [5]
    assert seen == [5]


def test_empty_ids_rejected():
    session = MagicMock()
    with pytest.raises(ValueError, match="non-empty explicit list"):
        repair_documents(session, [], execute=False)


def test_invalid_document_id_rejected():
    session = _session_with_doc(None, [])
    with pytest.raises(ValueError, match="not found"):
        inspect_document(session, 999, qdrant_lister=lambda _id: [])


def test_documents_without_chunks_rejected():
    document = SimpleNamespace(
        id=7,
        relative_path="empty.pdf",
        ingest_status="embedded",
    )
    session = _session_with_doc(document, [])
    report = repair_document(
        session,
        7,
        execute=True,
        embed_fn=MagicMock(),
        qdrant_lister=lambda _id: [],
    )
    assert report.planned_action == "reject_no_chunks"
    assert report.success is False
    assert "no PostgreSQL chunks" in (report.error or "")


def test_existing_vectors_replaced_on_execute():
    document = SimpleNamespace(
        id=1,
        relative_path="a.pdf",
        ingest_status="embedded",
    )
    chunks = [_chunk(10), _chunk(11)]
    session = _session_with_doc(document, chunks)

    state = {"points": [_point(10), _point(99)]}

    def lister(_doc_id: int) -> list[dict]:
        return list(state["points"])

    def embed_fn(doc_id: int, _session) -> dict:
        assert doc_id == 1
        state["points"] = [_point(10), _point(11)]
        document.ingest_status = "embedded"
        return {"document_id": 1, "chunk_count": 2}

    report = repair_document(
        session,
        1,
        execute=True,
        embed_fn=embed_fn,
        qdrant_lister=lister,
    )
    assert report.executed is True
    assert report.success is True
    assert report.orphan_point_ids == []
    assert report.missing_chunk_ids == []
    assert report.qdrant_point_count == 2


def test_missing_vectors_restored_on_execute():
    document = SimpleNamespace(
        id=1,
        relative_path="a.pdf",
        ingest_status="embedded",
    )
    chunks = [_chunk(4), _chunk(5), _chunk(6)]
    session = _session_with_doc(document, chunks)
    state = {"points": []}

    def lister(_doc_id: int) -> list[dict]:
        return list(state["points"])

    def embed_fn(doc_id: int, _session) -> dict:
        state["points"] = [_point(4), _point(5), _point(6)]
        return {"document_id": doc_id, "chunk_count": 3}

    report = repair_document(
        session,
        1,
        execute=True,
        embed_fn=embed_fn,
        qdrant_lister=lister,
    )
    assert report.success is True
    assert report.qdrant_point_count == 3
    assert report.missing_chunk_ids == []


def test_stale_vectors_removed_on_execute():
    document = SimpleNamespace(
        id=81,
        relative_path="dup.pdf",
        ingest_status="embedded",
    )
    chunks = [_chunk(100, 81)]
    session = _session_with_doc(document, chunks)
    state = {"points": [_point(100, 81), _point(200, 81), _point(201, 81)]}

    def lister(_doc_id: int) -> list[dict]:
        return list(state["points"])

    def embed_fn(doc_id: int, _session) -> dict:
        state["points"] = [_point(100, doc_id)]
        return {"document_id": doc_id, "chunk_count": 1}

    before = inspect_document(session, 81, qdrant_lister=lister)
    assert before.orphan_point_ids == [200, 201]

    report = repair_document(
        session,
        81,
        execute=True,
        embed_fn=embed_fn,
        qdrant_lister=lister,
    )
    assert report.success is True
    assert report.orphan_point_ids == []
    assert report.qdrant_point_count == 1


def test_openai_failure_does_not_mark_success_or_claim_execute_delete():
    """embed_document embeds before delete; failure means no repair success."""
    document = SimpleNamespace(
        id=1,
        relative_path="a.pdf",
        ingest_status="chunked",
    )
    chunks = [_chunk(10)]
    session = _session_with_doc(document, chunks)
    existing = [_point(10)]

    def embed_fn(_doc_id: int, _session) -> dict:
        raise RuntimeError("OpenAI 401")

    report = repair_document(
        session,
        1,
        execute=True,
        embed_fn=embed_fn,
        qdrant_lister=lambda _id: existing,
    )
    assert report.success is False
    assert report.executed is False
    assert "embed_document failed" in (report.error or "")
    session.rollback.assert_called()
    # Status not silently flipped by repair wrapper.
    assert document.ingest_status == "chunked"


def test_verification_failure_is_reported_and_stops_batch():
    docs = {
        1: SimpleNamespace(
            id=1, relative_path="ok.pdf", ingest_status="embedded"
        ),
        2: SimpleNamespace(
            id=2, relative_path="bad.pdf", ingest_status="embedded"
        ),
        3: SimpleNamespace(
            id=3, relative_path="skip.pdf", ingest_status="embedded"
        ),
    }
    session = MagicMock()
    session.get.side_effect = lambda _model, doc_id: docs[doc_id]

    calls: list[int] = []

    def embed_fn(doc_id: int, _session) -> dict:
        calls.append(doc_id)
        return {"document_id": doc_id}

    def lister(doc_id: int) -> list[dict]:
        # Doc 1 consistent; doc 2 still has orphan after "embed".
        if doc_id == 1:
            return [_point(1, 1)]
        return [_point(1, doc_id), _point(999, doc_id)]

    with patch.object(
        repair_qdrant,
        "_load_chunks",
        side_effect=lambda _s, doc_id: [_chunk(1, doc_id)],
    ):
        reports = repair_documents(
            session,
            [1, 2, 3],
            execute=True,
            embed_fn=embed_fn,
            qdrant_lister=lister,
        )

    assert calls == [2]
    assert reports[0].success is True
    assert reports[0].planned_action == "already_consistent"
    assert reports[1].success is False
    assert reports[1].error
    assert len(reports) == 2  # stopped; doc 3 not processed


def test_legacy_rag_docs_never_accessed_via_inspect():
    document = SimpleNamespace(
        id=1,
        relative_path="a.pdf",
        ingest_status="embedded",
    )
    session = _session_with_doc(document, [_chunk(1)])
    with patch.object(repair_qdrant.settings, "QDRANT_COLLECTION", "rag_docs"):
        with pytest.raises(ValueError, match="rag_docs"):
            inspect_document(session, 1, qdrant_lister=lambda _id: [])


def test_list_points_helper_refuses_rag_docs():
    from app.ingest import qdrant_store

    client = MagicMock()
    with patch.object(qdrant_store.settings, "QDRANT_COLLECTION", "rag_docs"):
        with pytest.raises(ValueError, match="rag_docs"):
            qdrant_store.list_points_for_document(client, document_id=1)
    client.scroll.assert_not_called()


def test_cli_parse_ids_rejects_invalid():
    import argparse

    cli = _load_cli_module()
    with pytest.raises(argparse.ArgumentTypeError):
        cli.parse_ids("1,abc")
    with pytest.raises(argparse.ArgumentTypeError):
        cli.parse_ids("")
    assert cli.parse_ids("1, 179,496") == [1, 179, 496]


def test_verify_raises_on_count_mismatch():
    document = SimpleNamespace(
        id=1,
        relative_path="a.pdf",
        ingest_status="embedded",
    )
    session = _session_with_doc(document, [_chunk(1), _chunk(2)])
    with pytest.raises(ValueError, match="Verification failed"):
        verify_document_consistency(
            session,
            1,
            qdrant_lister=lambda _id: [_point(1)],
        )

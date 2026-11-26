"""D2 — Domain Pack foundation tests (no chat integration)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.domain_intelligence.loader import (
    DomainPackError,
    clear_pack_cache,
    default_packs_root,
    list_pack_ids,
    load_pack,
)
from app.domain_intelligence.registry import DomainRegistry, get_registry
from app.ingest.doc_type import DOC_TYPES

PACKS = ("gst", "income_tax", "audit", "company_law", "accounting")


@pytest.fixture()
def registry() -> DomainRegistry:
    clear_pack_cache()
    reg = DomainRegistry()
    reg.reload()
    return reg


def test_all_domain_packs_load(registry: DomainRegistry):
    ids = list_pack_ids()
    for pack_id in PACKS:
        assert pack_id in ids
        pack = load_pack(pack_id)
        assert pack.id == pack_id
        assert pack.version
        assert pack.topics
        registry.get_pack(pack_id)


def test_every_topic_has_valid_id(registry: DomainRegistry):
    for pack_id in PACKS:
        pack = registry.get_pack(pack_id)
        for topic in pack.topics:
            assert topic.id
            assert topic.name


def test_checklist_and_evaluation_refs_resolve(registry: DomainRegistry):
    for pack_id in PACKS:
        pack = registry.get_pack(pack_id)
        checklist_ids = {c.id for c in pack.checklists}
        evaluation_ids = {e.id for e in pack.evaluations}
        for topic in pack.topics:
            for cid in topic.checklist_ids:
                assert cid in checklist_ids
                registry.get_checklist(pack_id, cid)
            for eid in topic.evaluation_ids:
                assert eid in evaluation_ids
                registry.get_evaluation(pack_id, eid)


def test_gst_has_at_least_15_evaluations(registry: DomainRegistry):
    pack = registry.get_pack("gst")
    assert len(pack.evaluations) >= 15


def test_other_domains_have_at_least_5_evaluations(registry: DomainRegistry):
    for pack_id in PACKS:
        if pack_id == "gst":
            continue
        pack = registry.get_pack(pack_id)
        assert len(pack.evaluations) >= 5, pack_id


def test_gst_pilot_topics_present(registry: DomainRegistry):
    pack = registry.get_pack("gst")
    ids = {t.id for t in pack.topics}
    for required in (
        "itc",
        "tax_invoice",
        "gstr1",
        "gstr3b",
        "gstr9",
        "gstr9c",
        "e_invoicing",
        "e_way_bills",
    ):
        assert required in ids
    itc = registry.get_topic("gst", "itc")
    assert any("16" in a or "itc" in a.lower() for a in itc.aliases)
    assert "itc_eligibility_review" in itc.checklist_ids
    cases = registry.evaluations_for_topic("gst", "itc")
    assert cases


def test_doc_types_in_packs_are_known(registry: DomainRegistry):
    allowed = set(DOC_TYPES)
    for pack_id in PACKS:
        for topic in registry.get_pack(pack_id).topics:
            for dt in topic.retrieval_hints.preferred_doc_types:
                assert dt in allowed
            for dt in topic.retrieval_hints.excluded_doc_types:
                assert dt in allowed


def test_disabled_pack_blocks_topic_lookup(tmp_path: Path):
    src = default_packs_root() / "accounting"
    dst = tmp_path / "accounting"
    dst.mkdir()
    for name in ("pack.json", "topics.json", "checklists.json", "evaluations.json"):
        text = (src / name).read_text(encoding="utf-8")
        if name == "pack.json":
            data = json.loads(text)
            data["enabled"] = False
            text = json.dumps(data)
        (dst / name).write_text(text, encoding="utf-8")

    # Also need only this pack in root for isolation
    reg = DomainRegistry(packs_root=tmp_path)
    reg.reload()
    pack = reg.get_pack("accounting")
    assert pack.enabled is False
    with pytest.raises(DomainPackError, match="disabled"):
        reg.get_topic("accounting", "depreciation")


def test_unknown_domain_controlled_error(registry: DomainRegistry):
    with pytest.raises(DomainPackError, match="unknown domain pack"):
        registry.get_pack("not_a_real_domain")


def test_malformed_json_rejected(tmp_path: Path):
    pack_dir = tmp_path / "broken"
    pack_dir.mkdir()
    (pack_dir / "pack.json").write_text("{not-json", encoding="utf-8")
    (pack_dir / "topics.json").write_text('{"topics": []}', encoding="utf-8")
    (pack_dir / "checklists.json").write_text('{"checklists": []}', encoding="utf-8")
    (pack_dir / "evaluations.json").write_text('{"evaluations": []}', encoding="utf-8")
    with pytest.raises(DomainPackError, match="malformed JSON"):
        load_pack("broken", packs_root=tmp_path)


def test_duplicate_topic_ids_rejected(tmp_path: Path):
    src = default_packs_root() / "accounting"
    dst = tmp_path / "accounting"
    dst.mkdir()
    for name in ("pack.json", "checklists.json", "evaluations.json"):
        (dst / name).write_text((src / name).read_text(encoding="utf-8"), encoding="utf-8")
    topics = json.loads((src / "topics.json").read_text(encoding="utf-8"))
    # Duplicate first topic id
    dup = dict(topics["topics"][0])
    topics["topics"].append(dup)
    (dst / "topics.json").write_text(json.dumps(topics), encoding="utf-8")
    with pytest.raises(DomainPackError, match="duplicate topic"):
        load_pack("accounting", packs_root=tmp_path)


def test_missing_checklist_ref_rejected(tmp_path: Path):
    src = default_packs_root() / "accounting"
    dst = tmp_path / "accounting"
    dst.mkdir()
    for name in ("pack.json", "checklists.json", "evaluations.json"):
        (dst / name).write_text((src / name).read_text(encoding="utf-8"), encoding="utf-8")
    topics = json.loads((src / "topics.json").read_text(encoding="utf-8"))
    topics["topics"][0]["checklist_ids"] = ["does_not_exist_checklist"]
    # Keep evaluation refs valid by clearing them for this topic
    topics["topics"][0]["evaluation_ids"] = []
    topics["topics"][0]["related_topics"] = []
    (dst / "topics.json").write_text(json.dumps(topics), encoding="utf-8")
    with pytest.raises(DomainPackError, match="missing checklist"):
        load_pack("accounting", packs_root=tmp_path)


def test_invalid_doc_type_rejected(tmp_path: Path):
    src = default_packs_root() / "accounting"
    dst = tmp_path / "accounting"
    dst.mkdir()
    for name in ("pack.json", "checklists.json", "evaluations.json"):
        (dst / name).write_text((src / name).read_text(encoding="utf-8"), encoding="utf-8")
    topics = json.loads((src / "topics.json").read_text(encoding="utf-8"))
    topics["topics"][0]["retrieval_hints"]["preferred_doc_types"] = ["not_a_real_type"]
    (dst / "topics.json").write_text(json.dumps(topics), encoding="utf-8")
    with pytest.raises(DomainPackError, match="invalid doc_type"):
        load_pack("accounting", packs_root=tmp_path)


def test_path_traversal_blocked():
    with pytest.raises(DomainPackError, match="path separators|traversal|invalid pack"):
        load_pack("../gst")
    with pytest.raises(DomainPackError, match="path separators|traversal|invalid pack"):
        load_pack("gst/../../etc")


def test_invalid_legal_date_range_rejected():
    from app.domain_intelligence.schemas import LegalReference
    from datetime import date

    with pytest.raises(Exception):
        LegalReference(
            reference_type="Section",
            identifier="x",
            effective_from=date(2024, 1, 1),
            effective_to=date(2023, 1, 1),
        )


def test_get_registry_lists_enabled(registry: DomainRegistry):
    enabled = {p.id for p in registry.list_enabled()}
    assert "gst" in enabled
    assert set(PACKS).issubset(set(registry.list_available()))


def test_usage_examples(registry: DomainRegistry):
    """Short API smoke used in D2 report examples."""
    assert "gst" in registry.list_available()
    gst = load_pack("gst")
    itc = registry.get_topic("gst", "itc")
    checklist = registry.get_checklist("gst", itc.checklist_ids[0])
    evals = registry.evaluations_for_topic("gst", "itc")
    assert gst.name == "GST"
    assert checklist.items
    assert evals

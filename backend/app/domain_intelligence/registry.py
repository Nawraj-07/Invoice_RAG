"""In-memory Domain Pack registry (D2). Does not modify chat routing."""

from __future__ import annotations

from pathlib import Path

from app.domain_intelligence.loader import (
    DomainPackError,
    clear_pack_cache,
    default_packs_root,
    list_pack_ids,
    load_pack,
)
from app.domain_intelligence.schemas import (
    Checklist,
    DomainPack,
    DomainTopic,
    EvaluationCase,
    PackMetadata,
)


class DomainRegistry:
    """Load and index packs once; lookup by domain / topic / checklist / evaluation."""

    def __init__(self, *, packs_root: Path | None = None) -> None:
        self._root = (packs_root or default_packs_root()).resolve()
        self._packs: dict[str, DomainPack] = {}
        self._errors: dict[str, str] = {}

    @property
    def packs_root(self) -> Path:
        return self._root

    def reload(self) -> None:
        """Reload all packs from disk. Collects per-pack errors without aborting all."""
        clear_pack_cache()
        self._packs.clear()
        self._errors.clear()
        seen_domains: set[str] = set()
        for pack_id in list_pack_ids(packs_root=self._root):
            try:
                pack = load_pack(pack_id, packs_root=self._root)
                if pack.id in seen_domains:
                    raise DomainPackError(f"duplicate domain id {pack.id!r}")
                seen_domains.add(pack.id)
                self._packs[pack.id] = pack
            except DomainPackError as exc:
                self._errors[pack_id] = str(exc)
                continue

        # Global topic uniqueness across enabled packs (safer for future resolver).
        topic_owners: dict[str, str] = {}
        for pack in self._packs.values():
            for topic in pack.topics:
                key = f"{pack.id}:{topic.id}"
                # within-pack duplicates already rejected by schema
                global_key = topic.id
                owner = topic_owners.get(global_key)
                if owner and owner != pack.id:
                    # Soft warning stored; do not fail load of both packs.
                    self._errors[f"topic_collision:{global_key}"] = (
                        f"topic id {global_key!r} appears in both "
                        f"{owner!r} and {pack.id!r} (resolver must use domain+topic)"
                    )
                else:
                    topic_owners[global_key] = pack.id

    def list_available(self) -> list[str]:
        return sorted(self._packs.keys())

    def list_enabled(self) -> list[DomainPack]:
        return [p for p in self._packs.values() if p.enabled]

    def get_pack(self, pack_id: str) -> DomainPack:
        if pack_id not in self._packs:
            detail = self._errors.get(pack_id)
            suffix = f" ({detail})" if detail else ""
            raise DomainPackError(f"unknown domain pack {pack_id!r}{suffix}")
        return self._packs[pack_id]

    def get_metadata(self, pack_id: str) -> PackMetadata:
        return self.get_pack(pack_id).metadata

    def get_topic(self, pack_id: str, topic_id: str) -> DomainTopic:
        pack = self.get_pack(pack_id)
        if not pack.enabled:
            raise DomainPackError(f"domain pack {pack_id!r} is disabled")
        for topic in pack.topics:
            if topic.id == topic_id:
                if not topic.enabled:
                    raise DomainPackError(
                        f"topic {topic_id!r} in pack {pack_id!r} is disabled"
                    )
                return topic
        raise DomainPackError(
            f"unknown topic {topic_id!r} in domain pack {pack_id!r}"
        )

    def get_checklist(self, pack_id: str, checklist_id: str) -> Checklist:
        pack = self.get_pack(pack_id)
        for checklist in pack.checklists:
            if checklist.id == checklist_id:
                return checklist
        raise DomainPackError(
            f"unknown checklist {checklist_id!r} in domain pack {pack_id!r}"
        )

    def get_evaluation(self, pack_id: str, evaluation_id: str) -> EvaluationCase:
        pack = self.get_pack(pack_id)
        for case in pack.evaluations:
            if case.id == evaluation_id:
                return case
        raise DomainPackError(
            f"unknown evaluation {evaluation_id!r} in domain pack {pack_id!r}"
        )

    def evaluations_for_topic(
        self, pack_id: str, topic_id: str
    ) -> list[EvaluationCase]:
        topic = self.get_topic(pack_id, topic_id)
        pack = self.get_pack(pack_id)
        by_id = {e.id: e for e in pack.evaluations}
        return [by_id[eid] for eid in topic.evaluation_ids if eid in by_id]

    def load_errors(self) -> dict[str, str]:
        return dict(self._errors)


_DEFAULT_REGISTRY: DomainRegistry | None = None


def get_registry(*, reload: bool = False) -> DomainRegistry:
    """Process-wide registry with lazy load."""
    global _DEFAULT_REGISTRY
    if _DEFAULT_REGISTRY is None or reload:
        reg = DomainRegistry()
        reg.reload()
        _DEFAULT_REGISTRY = reg
    return _DEFAULT_REGISTRY

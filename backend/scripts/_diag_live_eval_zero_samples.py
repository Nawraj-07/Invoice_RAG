"""Read-only diagnostic for chatbot_opt live eval zero/low sample counts.

Does not modify production settings, DB, or Qdrant.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BASELINE_DIR = REPO / "reports" / "chatbot_opt" / "baseline"
ABLATION_DIR = REPO / "reports" / "chatbot_opt" / "ablation"


def summarize_baseline(path: Path) -> None:
    d = json.loads(path.read_text(encoding="utf-8"))
    print(f"\n=== {path.name} ===")
    print(
        f"live_answers={d.get('live_answers')} "
        f"live_retrieval={d.get('live_retrieval')}"
    )
    ans = d.get("answer_cases") or []
    ret = d.get("retrieval_cases") or []
    print(f"answer_cases={len(ans)} retrieval_cases={len(ret)}")
    print(f"latency={d.get('latency')}")
    print(f"retrieval_summary={d.get('retrieval_summary')}")
    if ans:
        err = Counter((c.get("error") or "OK")[:120] for c in ans)
        print("answer error buckets:")
        for k, v in err.most_common():
            print(f"  {v}x {k}")
        ok = [c.get("case_id") for c in ans if not c.get("error")]
        print(f"answer success case_ids={ok}")
    if ret:
        err = Counter((c.get("error") or "OK")[:120] for c in ret)
        print("retrieval error buckets:")
        for k, v in err.most_common():
            print(f"  {v}x {k}")
        ok = [c for c in ret if not c.get("error")]
        print(f"retrieval success={len(ok)} failed={len(ret)-len(ok)}")


def main() -> None:
    for p in sorted(BASELINE_DIR.glob("BASELINE_*.json")):
        if "LATEST" in p.name:
            continue
        summarize_baseline(p)
    summarize_baseline(BASELINE_DIR / "BASELINE_LATEST.json")

    abl = ABLATION_DIR / "ABLATION_LATEST.json"
    if abl.exists():
        d = json.loads(abl.read_text(encoding="utf-8"))
        print(f"\n=== {abl.name} live={d.get('live')} ===")
        # Ablation report does not currently store per-case errors.
        print("summary=", json.dumps(d.get("summary"), indent=2)[:2000])

    from app.evaluation.dataset_loader import DATASET_FILES, DATASETS_DIR, load_dataset

    print("\n=== DATASETS ===")
    print(f"DATASETS_DIR={DATASETS_DIR} exists={DATASETS_DIR.is_dir()}")
    for name, fn in DATASET_FILES.items():
        path = DATASETS_DIR / fn
        print(f"  {name}: exists={path.exists()} path={path}")
    ds = load_dataset("retrieval")
    labelled = [c for c in ds if c.labelled_retrieval]
    print(f"retrieval loaded={len(ds)} labelled_retrieval={len(labelled)}")

    # Probe one live retrieval call without changing settings.
    if labelled:
        from app.ingest.retrieve import search_chunks

        q = labelled[0].question
        print(f"\n=== probe search_chunks case={labelled[0].id} ===")
        print(f"question[:80]={q[:80]!r}")
        try:
            hits = search_chunks(q, limit=3)
            print(f"probe_ok hits={len(hits)}")
            if hits:
                print("top_path=", hits[0].get("relative_path"))
        except Exception as exc:
            print(f"probe_error {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()

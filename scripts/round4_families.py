"""Round 4 by attack family (`docs/RESULTS.md`, round 4): the same 320 attacks and the same four lanes, counted per family.

    python scripts/round4_families.py        # about a minute on the offline simulator; writes data/round4/families.json

No new run and no new hypothesis: round 4 runs again exactly as `python -m payee_sentinel.verify` runs it (ten chains of
four six-week periods, seeds 501-594, callbacks that follow the policy 70 % of the time), with its reference lane
without best practices, and each lane is counted per attack family: what it stopped before any money moved and what
got through, then the honest payments, bank changes and suppliers it stopped by mistake in periods 2-4, of how many
honest bank changes, and the honest payments that waited for an analyst's call. The counting is
`payee_sentinel.verify.by_family`, so `verify --quick` checks the README against this file and `verify` against a fresh
run.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from payee_sentinel.verify import ROUND4_CHAINS, by_family, family_rows, run_family_lanes   # noqa: E402


def main() -> None:
    started = time.strftime("%Y-%m-%d %H:%M")
    lanes = by_family(run_family_lanes())
    path = ROOT / "data" / "round4" / "families.json"
    path.parent.mkdir(exist_ok=True)
    path.write_bytes((json.dumps(dict(ran_at=started, finished_at=time.strftime("%Y-%m-%d %H:%M"),
                                      chains=ROUND4_CHAINS, compliance=0.7, lanes=lanes), indent=1) + "\n")
                     .encode("utf-8"))
    print("\n".join(family_rows(lanes)))
    print("written:", path.relative_to(ROOT).as_posix())


if __name__ == "__main__":
    main()

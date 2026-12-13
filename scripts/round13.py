"""Round 13 (`docs/HYPOTHESES.md`): Meko's lane of rounds 4 and 9 again, on real Meko (Meko local).

    meko start                                  # in Ubuntu (WSL 2): Meko local 1.20261210.0
    MEKO_MCP_URL=http://127.0.0.1:7777/mcp MEKO_API_URL=http://127.0.0.1:7777/api/v1 MEKO_API_KEY=<meko token> \\
        python scripts/round13.py --part round4  # round 4's chains 501-504, ..., 591-594
    ...     python scripts/round13.py --part round9  # round 9's chains 901-904, ..., 991-994, on Madrid's book
    ...     python scripts/round13.py --part dev     # the development chain 1-4, to check the code

Each chain runs on Meko local (`evaluate.run_chain_on`, each supplier's memories in a case file of its own, read with
Meko's `run_id`: `agents.Memory.case_file`) and on the simulator (`evaluate.run_chain`), on the same worlds; the
simulator's run must give the published figures again. `data/round13/dev_before_case_files.json` is the development
chain before the case files. Out: `data/round13/<part>.json`, with every
decision that differs between the two and Meko's calls per period with their times. The token is never written.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from payee_sentinel.context import meko  # noqa: E402
from payee_sentinel.evaluate import run_chain, run_chain_on  # noqa: E402
from payee_sentinel.scenario import load_book  # noqa: E402

PARTS = {"dev": ([[1, 2, 3, 4]], None),
         "round4": ([[500 + 10 * k + i for i in range(1, 5)] for k in range(10)], None),
         "round9": ([[900 + 10 * k + i for i in range(1, 5)] for k in range(10)], "data/madrid_2025_book.csv")}
PUBLISHED = {"round4": dict(stopped=319, money=12535, frictions=4.20, hours=136.7),
             "round9": dict(stopped=319, money=12030, frictions=4.33, hours=135.2)}
MEKO_LOCAL = "Meko local 1.20261210.0 (github.com/yugabyte/meko), in Ubuntu on WSL 2"


def frictions(r) -> int:
    return r.fp_holds + r.blocked_legit_changes + r.false_freezes


def row(chains: list[list]) -> dict:
    rs = [r for chain in chains for r in chain]
    later = [r for chain in chains for r in chain[1:]]
    stopped_later = [a for r in later for a in r.attacks if a.stopped]
    return dict(attacks=sum(len(r.attacks) for r in rs), stopped=sum(a.stopped for r in rs for a in r.attacks),
                money=round(sum(r.loss for r in rs), 2),
                frictions_per_period_2_4=round(statistics.mean(frictions(r) for r in later), 2),
                hours_before_target_2_4=round(statistics.mean(a.hours_before_target or 0 for a in stopped_later), 1),
                missed=[dict(seed=r.seed, case=a.id, kind=a.kind, stage=a.stage) for r in rs for a in r.attacks
                        if not a.stopped])


def differences(sim: list[list], real: list[list]) -> list[dict]:
    out = []
    for cs, cr in zip(sim, real):
        for s, r in zip(cs, cr):
            for a, b in zip(s.attacks, r.attacks):
                if (a.stage, a.stopped, round(a.loss_eur, 2)) != (b.stage, b.stopped, round(b.loss_eur, 2)):
                    out.append(dict(seed=s.seed, case=a.id, kind=a.kind, simulator=a.stage, meko_local=b.stage,
                                    simulator_loss=round(a.loss_eur, 2), meko_local_loss=round(b.loss_eur, 2)))
            if frictions(s) != frictions(r):
                out.append(dict(seed=s.seed, frictions_simulator=frictions(s), frictions_meko_local=frictions(r)))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", choices=PARTS, default="dev")
    args = ap.parse_args()
    assert meko.LOCAL, "point MEKO_MCP_URL and MEKO_API_URL at Meko local first"
    chains, book_path = PARTS[args.part]
    book = load_book(ROOT / book_path) if book_path else None
    began = time.strftime("%Y-%m-%d %H:%M")
    store, tag, log = meko.MekoClient(timeout=120.0), f"r13-{args.part}-{int(time.time())}", []
    real = []
    for i, chain in enumerate(chains):
        real.append(run_chain_on(store, chain, "learning2", True, 0.7, book=book, tag=f"{tag}-c{i}", log=log,
                                 case_files=True))
        print(f"chain {i + 1}/{len(chains)} on Meko local: stopped {sum(a.stopped for r in real[-1] for a in r.attacks)}"
              f" of {sum(len(r.attacks) for r in real[-1])}", flush=True)
    sim = [run_chain(chain, "learning2", True, 0.7, book=book) for chain in chains]
    ms = [c.latency_ms for calls in log for c in calls if c.latency_ms is not None]
    by_tool = Counter(c.tool for calls in log for c in calls)
    rows = {"meko_local": row(real), "simulator": row(sim)}
    verdicts = {}
    if args.part in PUBLISHED:
        pub, r, s = PUBLISHED[args.part], rows["meko_local"], rows["simulator"]
        verdicts = {"simulator_reproduces_published": s["stopped"] == pub["stopped"] and round(s["money"]) == pub["money"]
                    and s["frictions_per_period_2_4"] == pub["frictions"] and s["hours_before_target_2_4"] == pub["hours"],
                    "H42": dict(holds=r["stopped"] >= 317, stopped=r["stopped"]),
                    "H43": dict(holds=abs(r["frictions_per_period_2_4"] - pub["frictions"]) <= 0.5,
                                frictions=r["frictions_per_period_2_4"]),
                    "H44": dict(holds=r["hours_before_target_2_4"] >= 0.8 * pub["hours"],
                                hours=r["hours_before_target_2_4"])}
    summary = dict(began=began, ended=time.strftime("%Y-%m-%d %H:%M"), part=args.part, engine=MEKO_LOCAL,
                   datapack_prefix=tag, case_files=True, rows=rows, verdicts=verdicts, differences=differences(sim, real),
                   calls_per_period=round(sum(by_tool.values()) / max(1, len(log)), 1), calls_by_tool=dict(by_tool),
                   call_ms=dict(median=statistics.median(ms), p95=sorted(ms)[int(0.95 * len(ms)) - 1], max=max(ms))
                   if ms else None)
    out = ROOT / "data" / "round13" / f"{args.part}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(json.dumps(summary, indent=1, default=str).encode("utf-8"))
    print(json.dumps({k: summary[k] for k in ("rows", "verdicts", "calls_per_period", "call_ms")}, indent=1,
                     default=str)[:3000])


if __name__ == "__main__":
    main()

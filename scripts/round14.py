"""Round 14 (`docs/HYPOTHESES.md`): the ledger decides whom the call-back reaches.

    python scripts/round14.py --part dev          # the development chain 1-4, to check the code
    python scripts/round14.py --part test         # the test: new seeds 1301-1304, ..., 1391-1394, run once
    python scripts/round14.py --part test --postgres   # H47: Meko's lane with the history on Postgres in Meko

Round 4's lanes with best practices (silos, shared table, Meko with learning v2), each with the three ways a clerk who
follows the policy can get the number: `oracle` (the simulator's real number, rounds 4-12), `history` (the ledger's
"as of" query) and `today` (the vendor master's current value). Out: `data/round14/<part>.json`; with `--postgres`,
`data/round14/<part>_postgres.json`, every query with its time, and no host, user or password.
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

from payee_sentinel.evaluate import run_chain  # noqa: E402

PARTS = {"dev": [[1, 2, 3, 4]], "test": [[1300 + 10 * k + i for i in range(1, 5)] for k in range(10)]}
LANES = ("siloed", "shared", "learning2")
DIALS = ("oracle", "history", "today")
EXPOSED = 86            # counted on the test worlds before any lane ran (HYPOTHESES.md, round 14)


def frictions(r) -> int:
    return r.fp_holds + r.blocked_legit_changes + r.false_freezes


def lane_row(chains: list[list]) -> dict:
    rs = [r for chain in chains for r in chain]
    later = [r for chain in chains for r in chain[1:]]
    stopped_later = [a for r in later for a in r.attacks if a.stopped]
    dialed = [x for r in rs for x in r.dialed]
    return dict(attacks=sum(len(r.attacks) for r in rs), stopped=sum(a.stopped for r in rs for a in r.attacks),
                money=round(sum(r.loss for r in rs), 2),
                frictions_per_period_2_4=round(statistics.mean(frictions(r) for r in later), 2),
                hours_before_target_2_4=round(statistics.mean(a.hours_before_target or 0 for a in stopped_later), 1)
                if stopped_later else None,
                policy_calls=len(dialed), reached_thief=sum(x["thief"] for x in dialed),
                reached_real_number=sum(x["real"] for x in dialed),
                thief_by_kind=dict(Counter(x["kind"] for x in dialed if x["thief"])),
                missed_by_kind=dict(Counter(a.kind for r in rs for a in r.attacks if not a.stopped)),
                ledger_queries_per_period=round(statistics.mean(r.ledger_queries for r in rs), 1))


def same_periods(a: list[list], b: list[list]) -> bool:
    return all((x.loss, frictions(x), [c.stage for c in x.attacks]) == (y.loss, frictions(y), [c.stage for c in y.attacks])
               for ca, cb in zip(a, b) for x, y in zip(ca, cb))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", choices=PARTS, default="dev")
    ap.add_argument("--postgres", action="store_true", help="H47: Meko's lane, history, ledger on Postgres in Meko")
    args = ap.parse_args()
    out_dir = ROOT / "data" / "round14"
    out_dir.mkdir(parents=True, exist_ok=True)
    began = time.strftime("%Y-%m-%d %H:%M")
    if args.postgres:
        from payee_sentinel.context import load_env
        from payee_sentinel.ledger import PgLedger
        load_env()
        ledgers = []

        def make(run_id):
            if ledgers:
                ledgers[-1].close()                 # one open connection at a time
            ledgers.append(PgLedger(f"{run_id}-{int(time.time())}"))
            return ledgers[-1]
        pg = [run_chain(c, "learning2", True, 0.7, dial="history", make_ledger=make) for c in PARTS[args.part]]
        sqlite = [run_chain(c, "learning2", True, 0.7, dial="history") for c in PARTS[args.part]]
        ms = [q.ms for led in ledgers for q in led.queries]
        version = ledgers[-1].q("SELECT version()", ())[0][0].split(" on ")[0] if ledgers else None
        if ledgers:
            ledgers[-1].close()
        summary = dict(began=began, ended=time.strftime("%Y-%m-%d %H:%M"), part=args.part, server=version,
                       kind=ledgers[0].kind if ledgers else None, same_as_sqlite=same_periods(pg, sqlite),
                       row_postgres=lane_row(pg), row_sqlite=lane_row(sqlite), queries=len(ms),
                       query_ms=dict(median=statistics.median(ms), p95=sorted(ms)[int(0.95 * len(ms)) - 1],
                                     max=max(ms)) if ms else None,
                       query_kinds=dict(Counter(q.sql.split(" ")[0] for led in ledgers for q in led.queries)))
        summary["verdicts"] = {"H47": dict(holds=summary["same_as_sqlite"])}
        (out_dir / f"{args.part}_postgres.json").write_bytes(json.dumps(summary, indent=1).encode("utf-8"))
        print(json.dumps(summary, indent=1))
        return
    runs = {(lane, dial): [run_chain(c, lane, True, 0.7, dial=dial) for c in PARTS[args.part]]
            for lane in LANES for dial in DIALS}
    rows = {f"{lane}+bp/{dial}": lane_row(chains) for (lane, dial), chains in runs.items()}
    verdicts = {}
    if args.part == "test":
        h = lambda lane: rows[f"{lane}+bp/history"]["stopped"] - rows[f"{lane}+bp/today"]["stopped"]  # noqa: E731
        verdicts = {
            "H45": dict(holds=all(same_periods(runs[(lane, "oracle")], runs[(lane, "history")]) for lane in LANES)),
            "H46": dict(holds=all(rows[f"{lane}+bp/today"]["reached_thief"] == EXPOSED for lane in LANES)
                        and h("siloed") >= 5 and h("shared") <= 2 and h("learning2") <= 2,
                        reached_thief={lane: rows[f"{lane}+bp/today"]["reached_thief"] for lane in LANES},
                        fewer_stopped_with_today={lane: h(lane) for lane in LANES})}
    summary = dict(began=began, ended=time.strftime("%Y-%m-%d %H:%M"), part=args.part, rows=rows, verdicts=verdicts)
    (out_dir / f"{args.part}.json").write_bytes(json.dumps(summary, indent=1).encode("utf-8"))
    for name, row in rows.items():
        print(name.ljust(22), {k: row[k] for k in ("stopped", "money", "frictions_per_period_2_4", "reached_thief")})
    print(json.dumps(verdicts))


if __name__ == "__main__":
    main()

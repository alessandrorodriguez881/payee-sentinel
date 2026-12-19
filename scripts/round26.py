"""Round 26 (`docs/HYPOTHESES.md`, written before this code): a call-back instead of a freeze when only signal types
match. On the offline simulator only: no Meko, no model, no key.

    python scripts/round26.py        # a few minutes: three lanes, with and without the stress, on 20 chains

Three lanes with round 4's settings (best practices in every lane, call-backs that follow the policy 70 % of the time):
the shared table, Meko as built, and Meko with the rule (`freeze_needs_evidence`). Each runs on ten new chains of four
periods (seeds 2601-2694), the main test, and on round 4's own chains (seeds 501-594), the control; each also runs
with the stress variant, in which one call in five to the number on file 60 days earlier does not get through
(`unanswered`). Honest counts are those of periods 2-4, as round 4 counts them. Round 4 as published must come out
again first (table and Meko as built: 319 of 320, EUR 12,535, 3.83 and 4.20 frictions per period). The counts go to
`data/round26/results.json`.
"""
from __future__ import annotations

import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from payee_sentinel.evaluate import run_chain  # noqa: E402
from payee_sentinel.verify import ROUND4_CHAINS  # noqa: E402

OUT = ROOT / "data" / "round26" / "results.json"
NEW_CHAINS = [[2600 + 10 * k + i for i in range(1, 5)] for k in range(10)]     # 2601-2604, ..., 2691-2694
LANES = {"shared_table": dict(mode="shared"), "meko": dict(mode="learning2"),
         "meko_rule": dict(mode="learning2", freeze_needs_evidence=True)}
STRESS = 0.2                     # one call in five to the number on file 60 days earlier does not get through
MOST_FROZEN = 5                  # H92
LEAST_STOPPED, MOST_FEWER = 318, 1          # H93
MOST_FEWER_UNDER_STRESS = 2                 # H96
ROUND4 = {"shared_table": (319, 12535, 3.83), "meko": (319, 12535, 4.20)}    # as published (docs/RESULTS.md)


def run_lane(lane: str, chains: list[list[int]], unanswered: float = 0.0) -> list:
    kw = dict(LANES[lane])
    mode = kw.pop("mode")
    return [run_chain(chain, mode, True, 0.7, unanswered=unanswered, **kw) for chain in chains]


def counts(runs: list) -> dict:
    """One lane on a set of chains: attacks stopped of all, money lost, and the honest frictions of periods 2-4."""
    every = [r for chain in runs for r in chain]
    later = [r for chain in runs for r in chain[1:]]
    frictions = [r.fp_holds + r.blocked_legit_changes + r.false_freezes + r.rule_callbacks for r in later]
    return dict(attacks=sum(len(r.attacks) for r in every), stopped=sum(r.stopped for r in every),
                loss_eur=round(sum(r.loss for r in every), 2), periods=len(later),
                honest_frozen=sum(r.false_freezes for r in later),
                honest_changes_blocked=sum(r.blocked_legit_changes for r in later),
                honest_payments_held=sum(r.fp_holds for r in later),
                honest_callbacks_asked=sum(r.rule_callbacks for r in later),
                frictions_per_period=round(statistics.mean(frictions), 2),
                callbacks_asked=sum(len(r.rule_log) for r in every),
                unanswered_calls=sum(r.unanswered_calls for r in every))


def stopped_before_money(runs: list) -> dict:
    """(seed, attack) -> (steps before the theft, steps counted from the rule's call-back when one stopped it), for
    the attacks stopped before any money moved in periods 2-4."""
    out = {}
    for chain in runs:
        for r in chain[1:]:
            calls = {x["attack"]: x.get("steps_from_call") for x in r.rule_log
                     if x["attack"] and x["result"] == "denied"}
            for a in r.attacks:
                if a.stopped and a.stage in ("early", "at_payment"):
                    out[(r.seed, a.id)] = (a.steps_before, calls.get(a.id, a.steps_before))
    return out


def steps(lane_runs: list, table_runs: list) -> dict:
    """Mean steps before the theft on the attacks both this lane and the table stop before money moves."""
    mine, table = stopped_before_money(lane_runs), stopped_before_money(table_runs)
    both = sorted(set(mine) & set(table))
    if not both:
        return dict(attacks=0)
    return dict(attacks=len(both), lane=round(statistics.mean(mine[k][0] for k in both), 2),
                lane_from_call=round(statistics.mean(mine[k][1] for k in both), 2),
                table=round(statistics.mean(table[k][0] for k in both), 2))


def one_set(chains: list[list[int]]) -> dict:
    runs = {(lane, s): run_lane(lane, chains, s) for lane in LANES for s in (0.0, STRESS)}
    out = {}
    for s, name in ((0.0, "main"), (STRESS, "stress")):
        out[name] = {lane: dict(counts(runs[lane, s]), steps_vs_table=steps(runs[lane, s], runs["shared_table", s]))
                     for lane in LANES}
    return out


def main() -> dict:
    control = one_set(ROUND4_CHAINS)
    for lane, (stopped, loss, frictions) in ROUND4.items():
        c = control["main"][lane]
        assert (c["stopped"], round(c["loss_eur"]), c["frictions_per_period"]) == (stopped, loss, frictions), (lane, c)
        assert c["honest_frozen"] == (28 if lane == "meko" else 0), (lane, c)
    new = one_set(NEW_CHAINS)
    m, rule, table = new["main"]["meko"], new["main"]["meko_rule"], new["main"]["shared_table"]
    sm, srule = new["stress"]["meko"], new["stress"]["meko_rule"]
    verdicts = {
        "H92": rule["honest_frozen"] <= MOST_FROZEN,
        "H93": rule["stopped"] >= LEAST_STOPPED and rule["stopped"] >= m["stopped"] - MOST_FEWER,
        "H94": rule["steps_vs_table"]["lane"] >= rule["steps_vs_table"]["table"],
        "H95": rule["frictions_per_period"] <= m["frictions_per_period"],
        "H96": srule["stopped"] >= sm["stopped"] - MOST_FEWER_UNDER_STRESS,
    }
    data = dict(round=26, written="docs/HYPOTHESES.md, round 26", new_chains=NEW_CHAINS, control_chains=ROUND4_CHAINS,
                stress=STRESS, new=new, control=control, verdicts=verdicts)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    return data


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    d = main()
    for where in ("new", "control"):
        for variant in ("main", "stress"):
            print(f"{where}, {variant}:")
            for lane, c in d[where][variant].items():
                s = c["steps_vs_table"]
                print(f"  {lane:13} stopped {c['stopped']}/{c['attacks']}  lost €{c['loss_eur']:,.0f}  "
                      f"frozen {c['honest_frozen']}  blocked {c['honest_changes_blocked']}  held "
                      f"{c['honest_payments_held']}  calls asked {c['callbacks_asked']} (honest "
                      f"{c['honest_callbacks_asked']})  frictions {c['frictions_per_period']}/period  "
                      f"unanswered {c['unanswered_calls']}  steps {s.get('lane')} vs table {s.get('table')} "
                      f"(from the call {s.get('lane_from_call')}, on {s['attacks']})")
    print("verdicts:", d["verdicts"])

"""Round 13's three worlds on Meko Cloud, every lane on the simulator (`docs/HYPOTHESES.md`, H119-H122 and E34).

    python scripts/round13_cloud_lanes.py     # 4 seconds on the offline simulator: data/round13/cloud_worlds_lanes.json

Three periods of round 4 ran on Meko Cloud (seeds 501, 502 and 511, on 17, 21 and 23 Dec) and each gave the
simulator's result attack by attack: 24 of 24 attacks stopped before the payment run, €0 lost. Silos and a shared
table do not run on Meko. This runs them on the simulator in the same three worlds, with round 4's best practices in
every lane (Verification of Payee and call-backs that follow the policy 70 % of the time), next to Meko's lane, as
round 4 runs them: the first chain's first two periods (501, then 502 with what 501 approved) and the second chain's
first (511). No Meko, no key and no network. Meko's lane is checked against the three periods recorded on Meko Cloud
(`data/round13/cloud_*.json`): the same stops, stages, losses, steps, hours and frictions, attack by attack.
"""
from __future__ import annotations

import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from payee_sentinel.evaluate import mean_steps, run_chain  # noqa: E402

CHAINS = [[501, 502], [511]]          # round 4's first chain, its first two periods; its second chain, the first
LANES = {"silos": "siloed", "shared_table": "shared", "meko": "learning2"}   # round 4's names -> the engine's modes
CLOUD = {501: "cloud_501_account2.json", 502: "cloud_502_after_501_account2.json", 511: "cloud_511_account1.json"}
OUT = ROOT / "data" / "round13" / "cloud_worlds_lanes.json"


def frictions(r) -> int:
    """As `scripts/round13_cloud.py` counts them: honest payments held, bank changes blocked, suppliers frozen."""
    return r.fp_holds + r.blocked_legit_changes + r.false_freezes


def cases(r) -> list[dict]:
    return [dict(case=a.id, kind=a.kind, stopped=a.stopped, stage=a.stage, loss=round(a.loss_eur, 2),
                 steps_before=a.steps_before, hours_before_target=a.hours_before_target) for a in r.attacks]


def row(r) -> dict:
    stopped = [a for a in r.attacks if a.stopped]
    return dict(attacks=len(r.attacks), stopped=len(stopped), early=sum(a.stage == "early" for a in stopped),
                at_payment=sum(a.stage == "at_payment" for a in stopped),
                contained=sum(a.stage == "contained" for a in r.attacks),
                missed=sum(not a.stopped and a.stage != "contained" for a in r.attacks), money=round(r.loss, 2),
                mean_steps=mean_steps(r.attacks),
                mean_hours=round(statistics.mean([a.hours_before_target or 0 for a in stopped]), 1)
                if stopped else None,
                frictions=frictions(r), held=r.fp_holds, blocked=r.blocked_legit_changes, frozen=r.false_freezes,
                cases=cases(r))


def total(rows: list[dict]) -> dict:
    every = [c for x in rows for c in x["cases"]]
    stopped = [c for c in every if c["stopped"]]
    steps = [c["steps_before"] for c in stopped if c["stage"] in ("early", "at_payment")]
    return dict(attacks=len(every), stopped=len(stopped), early=sum(c["stage"] == "early" for c in stopped),
                at_payment=sum(c["stage"] == "at_payment" for c in stopped),
                contained=sum(x["contained"] for x in rows), missed=sum(x["missed"] for x in rows),
                money=round(sum(x["money"] for x in rows), 2),
                mean_steps=round(statistics.mean(steps), 2) if steps else None,
                mean_hours=round(statistics.mean([c["hours_before_target"] or 0 for c in stopped]), 1)
                if stopped else None,
                frictions=sum(x["frictions"] for x in rows), held=sum(x["held"] for x in rows),
                blocked=sum(x["blocked"] for x in rows), frozen=sum(x["frozen"] for x in rows))


def as_on_meko_cloud(worlds: dict) -> dict:
    """Meko's lane here against the periods recorded on Meko Cloud: the same outcome, attack by attack."""
    out = {}
    for seed, name in CLOUD.items():
        cloud = json.loads((ROOT / "data" / "round13" / name).read_text(encoding="utf-8"))["rows"]["meko_cloud"]
        here = worlds[str(seed)]["meko"]
        key = lambda cs: [(c["case"], c["stopped"], c["stage"], c["loss"], c["steps_before"],  # noqa: E731
                           c["hours_before_target"]) for c in cs]
        out[str(seed)] = (key(here["cases"]) == key(cloud["cases"]) and here["money"] == cloud["money"]
                          and here["frictions"] == cloud["frictions"])
    return out


def side_by_side(worlds: dict) -> list[dict]:
    """E34: attack by attack, each lane's stage, steps and hours, and which lane acts first."""
    out = []
    for seed, lanes in worlds.items():
        for k, meko in enumerate(lanes["meko"]["cases"]):
            each = {lane: lanes[lane]["cases"][k] for lane in LANES}
            hours = {lane: c["hours_before_target"] for lane, c in each.items() if c["stopped"]}
            first = sorted(lane for lane, h in hours.items() if h is not None and h == max(hours.values()))
            out.append(dict(seed=int(seed), case=meko["case"], kind=meko["kind"],
                            **{lane: dict(stage=c["stage"], stopped=c["stopped"], loss=c["loss"],
                                          steps_before=c["steps_before"], hours_before_target=c["hours_before_target"])
                               for lane, c in each.items()},
                            first=first))
    return out


def verdicts(totals: dict, attacks: list[dict]) -> dict:
    t, s, m = totals["shared_table"], totals["silos"], totals["meko"]
    both = [a for a in attacks if a["meko"]["stopped"] and a["shared_table"]["stopped"]]
    gap = [a["meko"]["hours_before_target"] - a["shared_table"]["hours_before_target"] for a in both]
    missed_cost = all(a["silos"]["loss"] == 0 for a in attacks if a["silos"]["stopped"])   # money only where missed
    return {"H119": dict(holds=t["stopped"] == t["attacks"] and t["money"] == 0, stopped=t["stopped"],
                         money=t["money"]),
            "H120": dict(holds=s["stopped"] >= 21 and missed_cost, stopped=s["stopped"], money=s["money"]),
            "H121": dict(holds=m["mean_steps"] - t["mean_steps"] >= 0.5 and t["mean_steps"] >= s["mean_steps"],
                         meko=m["mean_steps"], shared_table=t["mean_steps"], silos=s["mean_steps"]),
            "H122": dict(holds=bool(gap) and statistics.mean(gap) >= 24, attacks_both_stop=len(both),
                         mean_hours_earlier=round(statistics.mean(gap), 1) if gap else None,
                         median_hours_earlier=round(statistics.median(gap), 1) if gap else None)}


def measure() -> dict:
    runs = {lane: [r for chain in CHAINS for r in run_chain(chain, mode, True, 0.7)] for lane, mode in LANES.items()}
    worlds = {str(r.seed): {} for r in runs["meko"]}
    for lane, rs in runs.items():
        for r in rs:
            worlds[str(r.seed)][lane] = row(r)
    totals = {lane: total([worlds[seed][lane] for seed in worlds]) for lane in LANES}
    attacks = side_by_side(worlds)
    return dict(chains=CHAINS, best_practices=True, compliance=0.7, lanes=LANES, worlds=worlds, totals=totals,
                meko_as_on_meko_cloud=as_on_meko_cloud(worlds), verdicts=verdicts(totals, attacks), attacks=attacks)


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    started = time.strftime("%Y-%m-%d %H:%M:%S")
    out = dict(ran_at=started, **measure(), finished_at=time.strftime("%Y-%m-%d %H:%M:%S"))
    OUT.write_bytes((json.dumps(out, indent=1) + "\n").encode("utf-8"))
    for lane, t in out["totals"].items():
        print(f"{lane:12} stopped {t['stopped']} of {t['attacks']} ({t['early']} before the payment run), "
              f"€{t['money']:,.0f}, steps {t['mean_steps']}, hours {t['mean_hours']}, frictions {t['frictions']}")
    print("Meko's lane as on Meko Cloud:", out["meko_as_on_meko_cloud"])
    print(json.dumps(out["verdicts"], indent=1))
    print("written:", OUT.relative_to(ROOT).as_posix())


if __name__ == "__main__":
    main()

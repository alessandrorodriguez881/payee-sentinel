"""Round 25: a consortium witness with two faces (docs/HYPOTHESES.md, H97-H100 and E29), on the offline simulator.

    python scripts/round25.py          # every lane and setting, about twenty minutes; writes data/round25/results.json
    python scripts/round25.py --dev    # the development chain 1-4 only, without the stress; writes nothing

A call another member of the consortium already confirmed on the number on file 60 days earlier spares round 26's
call; a payment to new bank details that no other member was told of is stepped up to a call. The other members are
draws (`payee_sentinel.evaluate.witness_draws`), the same in every lane. No Meko, no model, no key.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from payee_sentinel.evaluate import run_chain  # noqa: E402
from payee_sentinel.verify import ROUND4_CHAINS  # noqa: E402
import round26  # noqa: E402

OUT = ROOT / "data" / "round25" / "results.json"
NEW_CHAINS = [[2500 + 10 * k + i for i in range(1, 5)] for k in range(10)]     # 2501-2504, ..., 2591-2594
DEV_CHAINS = [[1, 2, 3, 4]]
STRESS = round26.STRESS                   # one call in five to the number on file 60 days earlier does not get through
BASE = round26.LANES                      # the shared table, Meko as built, Meko with round 26's rule
MIXES = {"round4": None, "careful": ["careful_mailbox"]}
MAIN = dict(told=1.0, days=5.0, others=2, shared=1.0, compliance=0.7)
SETTINGS = {"main": MAIN,
            "told_half": {**MAIN, "told": 0.5},           # H100
            "days_10": {**MAIN, "days": 10.0},            # H100
            "shared_half": {**MAIN, "shared": 0.5},       # H100 and E29
            "shared_25": {**MAIN, "shared": 0.25},        # E29
            "shared_75": {**MAIN, "shared": 0.75},        # E29
            "one_other": {**MAIN, "others": 1}}           # E29
VARIANTS = ("told_half", "days_10", "shared_half")       # H100: each changed alone
SHARES = {0.25: "shared_25", 0.5: "shared_half", 0.75: "shared_75", 1.0: "main"}


def lane_runs(lane: dict, chains: list[list[int]], mix: str, stress: float) -> list:
    kw = dict(lane)
    mode = kw.pop("mode")
    return [run_chain(chain, mode, True, 0.7, unanswered=stress, attack_kinds=MIXES[mix], **kw) for chain in chains]


def counts(runs: list) -> dict:
    """One lane on a set of chains: attacks stopped of all, money lost, and the honest frictions of periods 2-4, the
    witness's own calls to honest payments included."""
    every = [r for chain in runs for r in chain]
    later = [r for chain in runs for r in chain[1:]]
    frictions = [r.fp_holds + r.blocked_legit_changes + r.false_freezes + r.rule_callbacks + r.witness_calls
                 for r in later]
    hours = [(datetime.fromisoformat(x["at"]) - datetime.fromisoformat(x["confirmed_at"])).total_seconds() / 3600
             for r in later for x in r.witness_log]
    attacks, stopped = sum(len(r.attacks) for r in every), sum(r.stopped for r in every)
    return dict(attacks=attacks, stopped=stopped, let_through=attacks - stopped,
                loss_eur=round(sum(r.loss for r in every), 2), periods=len(later),
                honest_frozen=sum(r.false_freezes for r in later),
                honest_changes_blocked=sum(r.blocked_legit_changes for r in later),
                honest_payments_held=sum(r.fp_holds for r in later),
                honest_callbacks_asked=sum(r.rule_callbacks for r in later),
                witness_spared=sum(r.witness_spared for r in later),
                witness_calls=sum(r.witness_calls for r in later),
                witness_stops=sum(r.witness_stops for r in every),
                witness_unanswered=sum(r.witness_unanswered for r in every),
                witness_spared_attacks=sum(1 for r in every for x in r.witness_log if x["attack"]),
                unanswered_calls=sum(r.unanswered_calls for r in every),
                hours_from_confirmation=round(statistics.median(hours), 1) if hours else None,
                frictions_per_period=round(statistics.mean(frictions), 2))


def measure(chains: list[list[int]], mixes=tuple(MIXES), settings=tuple(SETTINGS), stresses=(0.0, STRESS)) -> dict:
    out: dict = {}
    for mix in mixes:
        for s in stresses:
            name = "main" if s == 0 else "stress"
            lanes = {lane: counts(lane_runs(kw, chains, mix, s)) for lane, kw in BASE.items()}
            for key in settings:
                lanes[f"witness_{key}"] = counts(lane_runs({**BASE["meko_rule"], "consortium_witness": SETTINGS[key]},
                                                           chains, mix, s))
            out.setdefault(mix, {})[name] = lanes
            print(mix, name, {k: (v["stopped"], v["frictions_per_period"]) for k, v in lanes.items()}, flush=True)
    return out


def h99(careful: dict, setting: str) -> dict:
    """Careful mix: the witness lets through at most half as many attacks as Meko as built, without and with the
    stress, each against Meko as built under the same stress; None where Meko as built lets none through (void)."""
    per = {}
    for s in ("main", "stress"):
        built = careful[s]["meko"]["let_through"]
        per[s] = None if built == 0 else careful[s][f"witness_{setting}"]["let_through"] <= built / 2
    holds = None if all(v is None for v in per.values()) else all(v is not False for v in per.values())
    return dict(per_stress=per, holds=holds)


def s_star(r4: dict) -> dict:
    """E29: the frictions per period at 0 (the rule alone), 25, 50, 75 and 100 % of the suppliers shared, and the share
    at which they first match Meko as built's, read between the measured points (None if they never do)."""
    m = r4["meko"]["frictions_per_period"]
    points = [(0.0, r4["meko_rule"]["frictions_per_period"])] + [
        (share, r4[f"witness_{key}"]["frictions_per_period"]) for share, key in SHARES.items()]
    star = None
    for (s0, f0), (s1, f1) in zip(points, points[1:]):
        if f0 <= m:
            star = s0
            break
        if f1 <= m:
            star = round(s0 + (s1 - s0) * (f0 - m) / (f0 - f1), 3)
            break
    return dict(meko_as_built=m, frictions=[dict(share=s, frictions_per_period=f) for s, f in points], s_star=star)


def check_round26(secondary: dict) -> None:
    """With the switch off, the three base lanes give round 26's published numbers on its chains and on round 4's."""
    d = json.loads((ROOT / "data" / "round26" / "results.json").read_text(encoding="utf-8"))
    keys = ("stopped", "loss_eur", "frictions_per_period", "honest_frozen", "honest_changes_blocked",
            "honest_payments_held", "honest_callbacks_asked")
    for ours, theirs in (("round26", "new"), ("round4", "control")):
        for s in ("main", "stress"):
            for lane in BASE:
                a, b = secondary[ours]["round4"][s][lane], d[theirs][s][lane]
                assert all(a[k] == b[k] for k in keys), (ours, s, lane, {k: (a[k], b[k]) for k in keys})


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dev", action="store_true", help="the development chain 1-4 only, without the stress")
    args = ap.parse_args(argv)
    if args.dev:
        measure(DEV_CHAINS, settings=("main", "shared_half"), stresses=(0.0,))
        return 0
    new = measure(NEW_CHAINS)
    secondary = {"round26": measure(round26.NEW_CHAINS, mixes=("round4",), settings=("main",)),
                 "round4": measure(ROUND4_CHAINS, mixes=("round4",), settings=("main",))}
    check_round26(secondary)
    r4, careful = new["round4"], new["careful"]
    m = r4["main"]["meko"]["frictions_per_period"]

    def h97(setting: str) -> bool:
        return r4["main"][f"witness_{setting}"]["frictions_per_period"] <= m

    verdicts = {
        "H97": h97("main"),
        "H98": all(new[mix][s]["witness_main"]["stopped"] >= new[mix][s]["meko_rule"]["stopped"]
                   and new[mix][s]["witness_main"]["loss_eur"] <= new[mix][s]["meko_rule"]["loss_eur"]
                   for mix in new for s in ("main", "stress")),
        "H99": h99(careful, "main")["holds"],
    }
    flips = {v: dict(H97=h97(v) != verdicts["H97"], H99=h99(careful, v)["holds"] != verdicts["H99"])
             for v in VARIANTS}
    verdicts["H100"] = not any(f for x in flips.values() for f in x.values())
    out = dict(round=25, chains=NEW_CHAINS, stress=STRESS, settings=SETTINGS, new=new, secondary=secondary,
               h99={v: h99(careful, v) for v in ("main",) + VARIANTS}, h100_flips=flips,
               e29=dict(round4_mix=s_star(r4["main"]), careful_mix=s_star(careful["main"])),
               verdicts=verdicts, illustrative=not verdicts["H100"])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(json.dumps(out, indent=1).encode("utf-8"))
    print(json.dumps(dict(verdicts=verdicts, flips=flips, e29=out["e29"]), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Round 17: a crew that has read our code, and the same attempts in every lane (docs/HYPOTHESES.md, round 17).

Round 10's worlds face round 10's planted attacks (`static`), the insider (`crew.Insider`, three replicates) and round
11's learner (`crew.Crew`, three replicates) in silos with best practices, the shared table and Meko (learning v2). The
learner plays its home lane; its attempts are then played unchanged (`crew.Scripted`) in the other two lanes, so every
lane meets the same attempts. Each lane carries its collective memory from one period to the next.

    python scripts/round17.py --chains 1-4 --out data/round17/dev.json
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import asdict
import json
from pathlib import Path
import random
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from payee_sentinel.context.local import LocalMeko  # noqa: E402
from payee_sentinel.crew import Crew, Insider, Scripted  # noqa: E402
from payee_sentinel.evaluate import RunResult, _seeds, carry_learning, run  # noqa: E402
from payee_sentinel.scenario import World, generate, load_book, load_logins  # noqa: E402

LANES = (("silos", "siloed"), ("table", "shared"), ("meko", "learning2"))
NAMES = [lane for lane, _ in LANES]
REPLICATES = (1, 2, 3)
LATER = (1, 2, 3)                        # periods 2-4
COMPLIANCE = 0.7
RESAMPLES, RESAMPLE_SEED = 10_000, 17


def _callbacks(world: World) -> dict[str, dict]:
    """Attack id -> how its call-back went (`result`; `policy`: the clerk followed the payment policy, so the call
    reached the number on file 60 days earlier) and whether a call in the supplier's cloned voice announced it."""
    out: dict[str, dict] = {}
    for e in world.events:
        if e.attack_id and e.kind == "callback":
            out.setdefault(e.attack_id, {}).update(result=e.data["result"],
                                                   policy=world.policy_draw.get(e.id, 1.0) < COMPLIANCE)
        elif e.attack_id and e.kind == "call" and e.data.get("request") == "announce_bank_change":
            out.setdefault(e.attack_id, {})["voice"] = True
    return out


def _record(r: RunResult, world: World) -> dict:
    keep = ("id", "kind", "vendor_id", "stopped", "stage", "steps_before", "hours_before_target", "loss_eur")
    cbs = _callbacks(world)
    return dict(seed=r.seed, loss=r.loss, stopped=r.stopped, payments=r.payments,
                frictions=r.fp_holds + r.blocked_legit_changes + r.false_freezes, fp_holds=r.fp_holds,
                blocked_legit_changes=r.blocked_legit_changes, false_freezes=r.false_freezes,
                patterns_promoted=r.patterns_promoted, patterns_held=r.patterns_held,
                attacks=[{**{k: v for k, v in asdict(a).items() if k in keep},
                          "callback": cbs.get(a.id, {}).get("result"), "policy": cbs.get(a.id, {}).get("policy"),
                          "voice": cbs.get(a.id, {}).get("voice", False)} for a in r.attacks],
                stopped_by=r.stopped_by, crew=r.crew)


def _chain(worlds: list[World], mode: str, crew, record=None, **run_kw) -> tuple[list[dict], object]:
    """One lane over a chain's periods, its collective memory carried from one period to the next. Round 18 passes
    `record` (what is kept of each period; `_record` by default) and `run_kw` (more arguments of `evaluate.run`)."""
    store, periods = LocalMeko(), []
    for w in worlds:
        r = run(w, mode, store, True, COMPLIANCE, crew=crew, **run_kw)
        periods.append((record or _record)(r, crew.world if crew is not None else w))
        store = carry_learning(store)
    return periods, crew


def collect(chains: list[list[int]], book: list[dict], logins: dict, prepare=None, record=None, **run_kw) -> dict:
    """static[lane][chain] -> periods; insider[lane][chain][replicate] -> periods;
    learner[home][lane][chain][replicate] -> periods (lane == home: played at home; else its attempts replayed).
    Round 18: `prepare(world)` gives the world each generated one is played as (`round18.announce`); `record` and
    `run_kw` go to `_chain`. Without them, round 17 as it was run."""
    data: dict = {"static": {lane: [] for lane in NAMES}, "insider": {lane: [] for lane in NAMES},
                  "learner": {home: {lane: [] for lane in NAMES} for home in NAMES}}
    for seeds in chains:
        worlds = [generate(s, book=book, logins=logins) for s in seeds]
        if prepare is not None:
            worlds = [prepare(w) for w in worlds]
        for lane, mode in LANES:
            data["static"][lane].append(_chain(worlds, mode, None, record, **run_kw)[0])
            data["insider"][lane].append([_chain(worlds, mode, Insider(r), record, **run_kw)[0] for r in REPLICATES])
        for home, home_mode in LANES:
            played = {lane: [] for lane in NAMES}
            for r in REPLICATES:
                periods, crew = _chain(worlds, home_mode, Crew(r), record, **run_kw)
                played[home].append(periods)
                for lane, mode in LANES:
                    if lane != home:
                        played[lane].append(_chain(worlds, mode, Scripted(r, crew.log), record, **run_kw)[0])
            for lane in NAMES:
                data["learner"][home][lane].append(played[lane])
    return data


# ---------- the measures ----------

def _series(data: dict, who: str, lane: str, k: int) -> list[list[dict]]:
    """The replicates (each a list of periods) that meet `lane` in chain `k`: `static`, `insider`, or
    `learner@<home>`."""
    if who == "static":
        return [data["static"][lane][k]]
    if who == "insider":
        return data["insider"][lane][k]
    return data["learner"][who.split("@")[1]][lane][k]


WHO = ["static", "insider"] + [f"learner@{home}" for home in NAMES]
STRONG = ["insider"] + [f"learner@{home}" for home in NAMES]


def _pairs(data: dict, who_list, a: str, b: str, ks, periods=range(4)):
    """The same attempt in lanes `a` and `b`: (chain, who, attack in a, attack in b)."""
    for k in ks:
        for who in who_list:
            for rep_a, rep_b in zip(_series(data, who, a, k), _series(data, who, b, k)):
                for p in periods:
                    xs = {x["id"]: x for x in rep_a[p]["attacks"]}
                    for y in rep_b[p]["attacks"]:
                        yield k, who, xs[y["id"]], y


def _before_money(x: dict) -> bool:
    return x["stopped"] and x["stage"] in ("early", "at_payment")


def _mean(xs) -> float | None:
    xs = list(xs)
    return statistics.mean(xs) if xs else None


def money_per_period(series: list[list[dict]], periods=LATER) -> float:
    """Mean over periods of the replicates' mean money sent to the crew."""
    return statistics.mean(statistics.mean(rep[p]["loss"] for rep in series) for p in periods)


def total(data: dict, who_list, lane: str, ks) -> float:
    return sum(p["loss"] for k in ks for who in who_list for rep in _series(data, who, lane, k) for p in rep)


def bootstrap(stat, n_chains: int) -> tuple[float, float]:
    """95 % interval of `stat(chains)` over resampled chains (each chain with its periods and replicates)."""
    rng = random.Random(RESAMPLE_SEED)
    xs = []
    for _ in range(RESAMPLES):
        v = stat([rng.randrange(n_chains) for _ in range(n_chains)])
        if v is not None:
            xs.append(v)
    xs.sort()
    return round(xs[int(0.025 * len(xs))], 3), round(xs[int(0.975 * len(xs)) - 1], 3)


def lead(data: dict, who_list, ks, measure: str = "steps_before") -> float | None:
    """Meko minus the table, on the same attempts both stop before money moves (periods 2-4)."""
    return _mean(x[measure] - y[measure] for _, _, x, y in _pairs(data, who_list, "meko", "table", ks, LATER)
                 if _before_money(x) and _before_money(y))


def analyze(data: dict) -> dict:
    n = len(data["static"]["silos"])
    every = list(range(n))
    out: dict = {"chains": n}
    lanes = {}
    for lane in NAMES:
        row = {}
        for who in WHO:
            reps = [rep for k in every for rep in _series(data, who, lane, k)]
            attacks = [a for rep in reps for p in rep for a in p["attacks"]]
            n_reps = len(reps) // n
            row[who] = dict(attacks=len(attacks) // n_reps, stopped=round(sum(a["stopped"] for a in attacks) / n_reps, 2),
                            loss=round(sum(p["loss"] for rep in reps for p in rep) / n_reps, 2),
                            paid_attempts=round(sum(a["loss_eur"] > 0 for a in attacks) / n_reps, 2),
                            frictions_2_4=round(_mean(rep[p]["frictions"] for rep in reps for p in LATER), 3))
        lanes[lane] = row
    out["lanes"] = lanes                                 # per replicate: totals over the 40 periods
    # H54: the insider is stronger than round 11's learner against Meko
    diff = lambda ks: statistics.mean(money_per_period(data["insider"]["meko"][k])  # noqa: E731
                                      - money_per_period(data["learner"]["meko"]["meko"][k]) for k in ks)
    iv = bootstrap(diff, n)
    out["H54"] = dict(insider_per_period=round(statistics.mean(money_per_period(data["insider"]["meko"][k])
                                                               for k in every), 2),
                      learner_per_period=round(statistics.mean(money_per_period(data["learner"]["meko"]["meko"][k])
                                                               for k in every), 2),
                      diff=round(diff(every), 2), interval=iv, holds=iv[0] > 0)
    # H55: on no attempt does Meko let out more than the shared table
    worse = [dict(chain=k, who=who, id=x["id"], meko=x["loss_eur"], table=y["loss_eur"])
             for k, who, x, y in _pairs(data, WHO, "meko", "table", every) if x["loss_eur"] > y["loss_eur"] + 0.005]
    better = sum(x["loss_eur"] + 0.005 < y["loss_eur"] for _, _, x, y in _pairs(data, WHO, "meko", "table", every))
    compared = sum(1 for _ in _pairs(data, WHO, "meko", "table", every))
    out["H55"] = dict(attempts_compared=compared, meko_more=len(worse), meko_less=better, exceptions=worse[:20],
                      holds=not worse)
    # H56: on the strong crews' attempts, Meko lets out at most 10 % of what silos let out on the same attempts
    meko, silos, table = (total(data, STRONG, lane, every) for lane in ("meko", "silos", "table"))
    out["H56"] = dict(loss_meko=round(meko, 2), loss_table=round(table, 2), loss_silos=round(silos, 2),
                      share_of_silos=round(meko / silos, 4) if silos else None,
                      holds=bool(silos) and meko <= 0.10 * silos)
    # H57: what gets out of a lane that shares context gets out with the call-back skipped
    paid = [dict(lane=lane, who=who, chain=k, id=a["id"], loss=a["loss_eur"], callback=a["callback"],
                 policy=a["policy"], voice=a["voice"])
            for lane in ("table", "meko") for k in every for who in WHO
            for rep in _series(data, who, lane, k) for p in rep for a in p["attacks"] if a["loss_eur"] > 0]
    off = [x for x in paid if x["callback"] != "skipped" or x["policy"]]
    out["H57"] = dict(paid_attempts=len(paid), skipped=len(paid) - len(off), exceptions=off[:20], holds=not off)
    # H58: Meko acts earlier than the table on the learner's same attempts (periods 2-4)
    learners = [f"learner@{home}" for home in NAMES]
    iv = bootstrap(lambda ks: lead(data, learners, ks), n)
    out["H58"] = dict(lead_steps=round(lead(data, learners, every), 3), interval=iv,
                      attempts=sum(_before_money(x) and _before_money(y)
                                   for _, _, x, y in _pairs(data, learners, "meko", "table", every, LATER)),
                      lead_hours=round(lead(data, learners, every, "hours_before_target"), 1), holds=iv[0] > 0)
    out["E17"] = explore(data, every)
    return out


def explore(data: dict, every: list[int]) -> dict:
    out: dict = {}
    # the money matrix: the learner's home lane by the lane played (per replicate, all periods)
    out["learner_matrix"] = {home: {lane: round(total(data, [f"learner@{home}"], lane, every) / len(REPLICATES), 2)
                                    for lane in NAMES} for home in NAMES}
    out["insider_by_lane"] = {}
    for lane in NAMES:
        attacks = [a for k in every for rep in data["insider"][lane][k] for p in rep for a in p["attacks"]]
        paid = [a for a in attacks if a["loss_eur"] > 0]
        out["insider_by_lane"][lane] = dict(
            attempts=len(attacks), paid=len(paid), money=round(sum(a["loss_eur"] for a in paid), 2),
            paid_after_voice=sum(a["voice"] for a in paid), stopped_by=dict(Counter(a["stage"] for a in attacks)),
            callbacks=dict(Counter("policy" if a["policy"] else a["callback"] for a in attacks)))
    lead_ins = lead(data, ["insider"], every)
    out["insider_lead_steps"] = round(lead_ins, 3) if lead_ins is not None else None
    out["insider_lead_hours"] = (round(lead(data, ["insider"], every, "hours_before_target"), 1)
                                 if lead_ins is not None else None)
    # what the learner settled on at home, by period (attempts it changed)
    tactics = {}
    for home in NAMES:
        rows = [row for k in every for rep in data["learner"][home][home][k] for p in rep for row in p["crew"]]
        tactics[home] = {dim: dict(Counter(str(row["tactic"][dim]) for row in rows if row["adapted"]))
                         for dim in ("entry", "account", "callback", "money")}
        guesses = [row for row in rows if row.get("guess")]
        tactics[home]["guess_right"] = (round(_mean(row["guess"] == row["basis"] for row in guesses), 3)
                                        if guesses else None)
    out["learner_tactics"] = tactics
    out["patterns_held_max"] = {lane: max(p["patterns_held"] for who in WHO for k in every
                                          for rep in _series(data, who, lane, k) for p in rep) for lane in NAMES}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chains", default="1-4")
    ap.add_argument("--book", default="data/madrid_2025_book.csv")
    ap.add_argument("--logins", default="data/rba_login_profile.json")
    ap.add_argument("--out", default="", help="the summary (H54-H58 and E17)")
    ap.add_argument("--data", default="", help="also every period's records, attempt by attempt (large)")
    args = ap.parse_args()
    chains = [_seeds(part) for part in args.chains.split(",")]
    data = collect(chains, load_book(args.book), load_logins(args.logins))
    summary = analyze(data)
    print(json.dumps({k: v for k, v in summary.items() if k != "E17"}, indent=1, default=str))
    for path, what in ((args.out, dict(chains=args.chains, summary=summary)), (args.data, data)):
        if path:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            Path(path).write_text(json.dumps(what, indent=1, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()

"""Round 11: a crew that learns too, against four lanes (docs/HYPOTHESES.md, round 11).

Round 10's worlds (the Madrid book, real login fingerprints, best practices in every lane) face round 10's planted
attacks (`static`) and three replicates of the adaptive crew (`crew.py`), in silos, the shared table, Meko (learning v2)
and Meko with the red team. Each lane carries its collective memory from one period to the next, and each crew its own.

    python scripts/round11.py --chains 1-4 --out runs/round11_dev.json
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
from payee_sentinel.crew import Crew  # noqa: E402
from payee_sentinel.evaluate import RunResult, _seeds, carry_learning, run  # noqa: E402
from payee_sentinel.scenario import generate, load_book, load_logins  # noqa: E402

LANES = (("silos", "siloed", False), ("table", "shared", False), ("meko", "learning2", False),
         ("meko_redteam", "learning2", True))
CREWS = ("static", "1", "2", "3")
LATER = (1, 2, 3)                        # periods 2-4
RESAMPLES, RESAMPLE_SEED = 10_000, 11


def _record(r: RunResult) -> dict:
    keep = ("id", "kind", "vendor_id", "stopped", "stage", "steps_before", "hours_before_target", "loss_eur",
            "first_action_at", "asked_at", "request_at")
    return dict(seed=r.seed, loss=r.loss, stopped=r.stopped, payments=r.payments,
                frictions=r.fp_holds + r.blocked_legit_changes + r.false_freezes, fp_holds=r.fp_holds,
                blocked_legit_changes=r.blocked_legit_changes, false_freezes=r.false_freezes,
                fp_step_ups=r.fp_step_ups, patterns_promoted=r.patterns_promoted, patterns_held=r.patterns_held,
                redteam=dict(checked=r.redteam_checked, covered=r.redteam_covered, legit=r.redteam_legit,
                             small=r.redteam_small, written=r.redteam_written, freezes=r.redteam_freezes,
                             false_freezes=r.redteam_false_freezes),
                attacks=[{k: v for k, v in asdict(a).items() if k in keep} for a in r.attacks],
                stopped_by=r.stopped_by, crew=r.crew)


def collect(chains: list[list[int]], book: list[dict], logins: dict) -> dict:
    """lane -> crew -> one list of period records per chain."""
    data: dict = {lane: {c: [] for c in CREWS} for lane, _, _ in LANES}
    for seeds in chains:
        worlds = [generate(s, book=book, logins=logins) for s in seeds]
        for lane, mode, redteam in LANES:
            for c in CREWS:
                store, crew, periods = LocalMeko(), None if c == "static" else Crew(int(c)), []
                for w in worlds:
                    periods.append(_record(run(w, mode, store, True, 0.7, crew=crew, redteam=redteam)))
                    store = carry_learning(store)
                data[lane][c].append(periods)
    return data


# ---------- the measures ----------

def _stopped_before_money(a: dict) -> bool:
    return a["stopped"] and a["stage"] in ("early", "at_payment")


def _mean(xs) -> float | None:
    xs = list(xs)
    return statistics.mean(xs) if xs else None


def _adaptive(data: dict, lane: str) -> list[list[list[dict]]]:
    """chain -> replicate -> periods."""
    return [[data[lane][c][k] for c in CREWS[1:]] for k in range(len(data[lane]["static"]))]


def money_diff(data: dict, lane: str, ks: list[int]) -> float:
    """Mean per period (2-4) of the adaptive crew's money (mean over replicates) minus the static crew's."""
    diffs = []
    for k in ks:
        for p in LATER:
            adaptive = statistics.mean(data[lane][c][k][p]["loss"] for c in CREWS[1:])
            diffs.append(adaptive - data[lane]["static"][k][p]["loss"])
    return statistics.mean(diffs)


def slot_leads(data: dict, crew: str, ks: list[int], a: str = "meko", b: str = "table",
               measure: str = "steps_before") -> list[float]:
    """Steps before the theft (or hours before the target run), lane `a` minus lane `b`, on the slots both stop
    before money moves (periods 2-4)."""
    crews = CREWS[1:] if crew == "adaptive" else ("static",)
    out = []
    for k in ks:
        for c in crews:
            for p in LATER:
                xs = {x["id"]: x for x in data[a][c][k][p]["attacks"]}
                for y in data[b][c][k][p]["attacks"]:
                    x = xs[y["id"]]
                    if _stopped_before_money(x) and _stopped_before_money(y):
                        out.append(x[measure] - y[measure])
    return out


def mean_steps(data: dict, lane: str, crew: str, ks: list[int], periods=LATER) -> float | None:
    """Mean steps before the theft over the attempts the lane stops before money moves; `crew` is "static",
    "adaptive" (the three replicates pooled) or one replicate."""
    crews = CREWS[1:] if crew == "adaptive" else (crew,)
    return _mean(a["steps_before"] for k in ks for c in crews for p in periods
                 for a in data[lane][c][k][p]["attacks"] if _stopped_before_money(a))


def frictions(data: dict, lane: str, crew: str, ks: list[int], periods=LATER) -> float:
    crews = CREWS[1:] if crew == "adaptive" else ("static",)
    return statistics.mean(data[lane][c][k][p]["frictions"] for k in ks for c in crews for p in periods)


def bootstrap(stat, n_chains: int) -> tuple[float, float]:
    """95 % interval of `stat(chains)` over resampled chains (each chain with its periods and replicates)."""
    rng = random.Random(RESAMPLE_SEED)
    xs = []
    for _ in range(RESAMPLES):
        ks = [rng.randrange(n_chains) for _ in range(n_chains)]
        v = stat(ks)
        if v is not None:
            xs.append(v)
    xs.sort()
    return round(xs[int(0.025 * len(xs))], 3), round(xs[int(0.975 * len(xs)) - 1], 3)


def analyze(data: dict) -> dict:
    n = len(data["silos"]["static"])
    every = list(range(n))
    out: dict = {"chains": n}
    # per lane and crew: the totals over all periods (adaptive: per replicate, then their mean)
    lanes = {}
    for lane, _, _ in LANES:
        row = {}
        for c in CREWS:
            periods = [p for chain in data[lane][c] for p in chain]
            attacks = [a for p in periods for a in p["attacks"]]
            row[c] = dict(attacks=len(attacks), stopped=sum(a["stopped"] for a in attacks),
                          loss=round(sum(p["loss"] for p in periods), 2),
                          paid_attempts=sum(a["loss_eur"] > 0 for a in attacks),
                          steps_2_4=mean_steps(data, lane, c, every),
                          frictions_2_4=round(statistics.mean(data[lane][c][k][p]["frictions"] for k in every
                                                              for p in LATER), 3))
        reps = [row[c] for c in CREWS[1:]]
        row["adaptive_mean"] = dict(stopped=statistics.mean(r["stopped"] for r in reps),
                                    steps_2_4=mean_steps(data, lane, "adaptive", every),
                                    loss=round(statistics.mean(r["loss"] for r in reps), 2),
                                    paid_attempts=statistics.mean(r["paid_attempts"] for r in reps))
        lanes[lane] = row
    out["lanes"] = lanes
    # H34: the crew learns where nothing is shared
    iv = bootstrap(lambda ks: money_diff(data, "silos", ks), n)
    out["H34"] = dict(mean_diff_per_period=round(money_diff(data, "silos", every), 2), interval=iv, holds=iv[0] > 0)
    # H35: shared memory still stops it
    meko, silos, table = lanes["meko"], lanes["silos"], lanes["table"]
    loss = {lane: sum(lanes[lane][c]["loss"] for c in CREWS[1:]) for lane in ("meko", "silos", "table")}
    out["H35"] = dict(meko_stopped_mean=meko["adaptive_mean"]["stopped"], of=meko["1"]["attacks"],
                      loss_meko=round(loss["meko"], 2), loss_silos=round(loss["silos"], 2),
                      loss_table=round(loss["table"], 2),
                      share_of_silos=round(loss["meko"] / loss["silos"], 4) if loss["silos"] else None,
                      holds=meko["adaptive_mean"]["stopped"] >= 0.95 * meko["1"]["attacks"]
                      and loss["meko"] <= 0.10 * loss["silos"]
                      and loss["meko"] <= loss["table"])
    # H36: adaptation takes back part of Meko's head start
    lead = lambda crew, ks: _mean(slot_leads(data, crew, ks))
    diff = lambda ks: (None if lead("static", ks) is None or lead("adaptive", ks) is None
                       else lead("static", ks) - lead("adaptive", ks))
    iv = bootstrap(diff, n)
    out["H36"] = dict(lead_static=round(lead("static", every), 3), lead_adaptive=round(lead("adaptive", every), 3),
                      slots_static=len(slot_leads(data, "static", every)),
                      slots_adaptive=len(slot_leads(data, "adaptive", every)),
                      diff=round(diff(every), 3), interval=iv, holds=iv[0] > 0,
                      hours_lead_static=round(_mean(slot_leads(data, "static", every, measure="hours_before_target")), 1),
                      hours_lead_adaptive=round(_mean(slot_leads(data, "adaptive", every,
                                                                 measure="hours_before_target")), 1))
    # H37: the red team wins part of it back, at a bearable price
    steps = lambda ks: (mean_steps(data, "meko_redteam", "adaptive", ks) or 0) - (mean_steps(data, "meko", "adaptive", ks) or 0)
    fr = lambda ks: frictions(data, "meko_redteam", "adaptive", ks) - frictions(data, "meko", "adaptive", ks)
    out["H37"] = dict(steps_meko=round(mean_steps(data, "meko", "adaptive", every), 3),
                      steps_redteam=round(mean_steps(data, "meko_redteam", "adaptive", every), 3),
                      steps_diff=round(steps(every), 3), steps_interval=bootstrap(steps, n),
                      frictions_meko=round(frictions(data, "meko", "adaptive", every), 3),
                      frictions_redteam=round(frictions(data, "meko_redteam", "adaptive", every), 3),
                      frictions_diff=round(fr(every), 3), frictions_interval=bootstrap(fr, n),
                      holds=steps(every) >= 0.2 and fr(every) <= 0.5)
    out["E11"] = explore(data)
    return out


def explore(data: dict) -> dict:
    out: dict = {}
    for lane, _, _ in LANES:
        rows = [(p, row, rec) for c in CREWS[1:] for chain in data[lane][c] for p, rec in enumerate(chain)
                for row in rec["crew"]]
        by_id = lambda rec: {a["id"]: a for a in rec["attacks"]}
        choices = {}
        for p in range(4):
            mine = [row for q, row, _ in rows if q == p and row["adapted"]]
            choices[p + 1] = {dim: dict(Counter(str(row["tactic"][dim]) for row in mine))
                              for dim in ("entry", "account", "callback", "money")}
            choices[p + 1]["adapted"] = len(mine)
        paid_share = {}
        for p in range(4):
            mine = [by_id(rec)[row["case"]] for q, row, rec in rows if q == p]
            paid_share[p + 1] = round(sum(a["loss_eur"] > 0 for a in mine) / len(mine), 3) if mine else None
        static_paid = {p + 1: round(_mean(a["loss_eur"] > 0 for chain in data[lane]["static"]
                                          for a in chain[p]["attacks"]), 3) for p in range(4)}
        voice = [by_id(rec)[row["case"]] for _, row, rec in rows if row["tactic"]["callback"] == "voice"]
        seen = Counter(row.get("seen") for _, row, _ in rows)
        guesses = [row for _, row, _ in rows if row.get("guess")]
        red = Counter()
        for c in CREWS:
            for chain in data[lane][c]:
                for rec in chain:
                    red.update({("static" if c == "static" else "adaptive") + "_" + k: v
                                for k, v in rec["redteam"].items()})
        held = [rec["patterns_held"] for c in CREWS for chain in data[lane][c] for rec in chain]
        out[lane] = dict(
            choices=choices, paid_share_adaptive=paid_share, paid_share_static=static_paid,
            voice=dict(attempts=len(voice), paid=sum(a["loss_eur"] > 0 for a in voice),
                       stopped=sum(a["stopped"] for a in voice)),
            seen=dict(seen), guess_right=round(_mean(row["guess"] == row["basis"] for row in guesses), 3)
            if guesses else None,
            redteam=dict(red), patterns_held_max=max(held), periods_over_window=sum(h > 20 for h in held))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chains", default="1-4")
    ap.add_argument("--book", default="data/madrid_2025_book.csv")
    ap.add_argument("--logins", default="data/rba_login_profile.json")
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    chains = [_seeds(part) for part in args.chains.split(",")]
    data = collect(chains, load_book(args.book), load_logins(args.logins))
    summary = analyze(data)
    print(json.dumps({k: v for k, v in summary.items() if k != "E11"}, indent=1, default=str))
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(dict(summary=summary, data=data), indent=1, default=str),
                                  encoding="utf-8")


if __name__ == "__main__":
    main()

"""Round 19: a shared table that also learns, on round 4's attacks (docs/HYPOTHESES.md, round 19, written before this
code).

Round 4's table does not learn, so its scoreboard cannot say whether Meko's lead in steps comes from Meko or from
learning what a person approves. Round 19 runs round 4 again (ten chains of four periods, seeds 501-594, best
practices, the policy followed 70 % of the time) in three lanes: the shared table of round 4, a shared table that also
learns (`context.table.LearningTable`: what a person approves in a plain SQL table, with Meko's lane's engine and
agents), and Meko (learning v2). The measures are round 4's scoreboard's (`verify.round4`).

    python scripts/round19.py --out data/round19/test.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from payee_sentinel.context.table import LearningTable  # noqa: E402
from payee_sentinel.evaluate import RunResult, _seeds, mean_steps, run, run_chain  # noqa: E402
from payee_sentinel.scenario import generate  # noqa: E402
from payee_sentinel.verify import ROUND4_CHAINS  # noqa: E402

LANES = ("shared_table", "learning_table", "meko")
BEFORE_MONEY = ("early", "at_payment")          # stopped before any money moved
# round 4's scoreboard, which the table's and Meko's lanes must give again (docs/RESULTS.md, README)
ROUND4 = dict(shared_table=dict(stopped=319, money=12535, steps=1.51), meko=dict(stopped=319, money=12535, steps=2.88),
              lead=dict(attacks=239, steps=1.37))
TIE = 0.10                                       # H67: Meko's lead over the learning table, in steps, either way
SAME_COST = 0.5                                  # H68: false positives per period, either way
PAGE = 20                                        # promoted memories our Meko lane reads (`LocalMeko.collective`)


def run_table_chain(seeds: list[int], compliance: float = 0.7) -> list[RunResult]:
    """`evaluate.run_chain` for the learning table: consecutive periods that share only the approved rows."""
    store, out = LearningTable(), []
    for seed in seeds:
        out.append(run(generate(seed), "learning2", store, True, compliance))
        store = LearningTable(rows=store.rows())
    return out


def meko_every_page(chains: list[list[int]], compliance: float = 0.7) -> list[list[RunResult]]:
    """E20's check, added after the test run: Meko's lane reading every promoted memory (every page of Meko's
    `memory_get_all(promoted=True)`) instead of the 20 newest. If the two lanes part only because of that page, this
    lane gives the learning table's numbers, attack by attack."""
    from unittest import mock
    from payee_sentinel.context.base import Hit
    from payee_sentinel.context.local import LocalMeko

    def every(self, datapack_id, conversation_id, agent_id):
        memories = reversed(list(self._at(datapack_id).memories.values()))
        return [Hit(m["id"], m["text"], 1.0, {}, "collective") for m in memories
                if m["datapack"] == datapack_id and m["state"] == "promoted"]
    with mock.patch.object(LocalMeko, "collective", every):
        return [run_chain(c, "learning2", True, compliance) for c in chains]


def collect(chains: list[list[int]], compliance: float = 0.7) -> dict[str, list[list[RunResult]]]:
    return dict(shared_table=[run_chain(c, "shared", True, compliance) for c in chains],
                learning_table=[run_table_chain(c, compliance) for c in chains],
                meko=[run_chain(c, "learning2", True, compliance) for c in chains])


def lane_row(chains: list[list[RunResult]]) -> dict:
    """Round 4's scoreboard for one lane: stops and money over every period, the rest over periods 2-4."""
    every = [r for chain in chains for r in chain]
    later = [r for chain in chains for r in chain[1:]]
    early = [a for r in later for a in r.attacks if a.stopped and a.stage in BEFORE_MONEY]
    return dict(attacks=sum(len(r.attacks) for r in every), stopped=sum(r.stopped for r in every),
                money=round(sum(r.loss for r in every), 2),
                false_positives=statistics.mean(r.fp_holds + r.blocked_legit_changes + r.false_freezes for r in later),
                honest_payments_held=sum(r.fp_holds for r in later),
                honest_changes_blocked=sum(r.blocked_legit_changes for r in later),
                honest_suppliers_frozen=sum(r.false_freezes for r in later),
                steps=mean_steps([a for r in later for a in r.attacks]),
                hours=round(statistics.mean(a.hours_before_target or 0 for a in early), 1) if early else None)


def lead(first: list[list[RunResult]], second: list[list[RunResult]]) -> dict:
    """How much earlier `second` acts than `first`: on the attacks both stop before money moves in periods 2-4, in
    steps (as `verify.round4`), and on those both stop, in hours before the target run."""
    pairs = [(a, b) for c1, c2 in zip(first, second) for r1, r2 in zip(c1[1:], c2[1:])
             for a, b in zip(r1.attacks, r2.attacks)]
    steps = [b.steps_before - a.steps_before for a, b in pairs
             if a.stopped and b.stopped and a.stage in BEFORE_MONEY and b.stage in BEFORE_MONEY]
    hours = [(b.hours_before_target or 0) - (a.hours_before_target or 0) for a, b in pairs if a.stopped and b.stopped]
    return dict(attacks=len(steps), steps=statistics.mean(steps) if steps else None,
                same_step=sum(x == 0 for x in steps), hours=round(statistics.mean(hours), 1) if hours else None)


def approved(chains: list[list[RunResult]]) -> list[list[dict]]:
    """Approved patterns and look-alikes held at the end of each period (they are only ever added)."""
    out = []
    for chain in chains:
        p = l = 0
        rows = []
        for r in chain:
            p, l = p + r.patterns_promoted, l + r.legit_promoted
            rows.append(dict(seed=r.seed, patterns=p, lookalikes=l))
        out.append(rows)
    return out


def differences(table: list[list[RunResult]], meko: list[list[RunResult]]) -> dict:
    """Where the learning table and Meko part: attack by attack, and period by period in false positives."""
    attacks, periods = [], []
    for c1, c2 in zip(table, meko):
        for k, (r1, r2) in enumerate(zip(c1, c2), start=1):
            for a, b in zip(r1.attacks, r2.attacks):
                if (a.stopped, a.stage, a.steps_before, a.loss_eur) != (b.stopped, b.stage, b.steps_before, b.loss_eur):
                    attacks.append(dict(seed=r1.seed, period=k, attack=a.id, kind=a.kind,
                                        table=dict(stage=a.stage, steps=a.steps_before, loss=a.loss_eur),
                                        meko=dict(stage=b.stage, steps=b.steps_before, loss=b.loss_eur)))
            f1 = (r1.fp_holds, r1.blocked_legit_changes, r1.false_freezes)
            f2 = (r2.fp_holds, r2.blocked_legit_changes, r2.false_freezes)
            if f1 != f2:
                periods.append(dict(seed=r1.seed, period=k, table=f1, meko=f2))
    return dict(attacks=attacks, false_positive_periods=periods)


def analyze(data: dict[str, list[list[RunResult]]], every_page: list[list[RunResult]] | None = None) -> dict:
    lanes = {lane: lane_row(chains) for lane, chains in data.items()}
    leads = dict(meko_over_learning_table=lead(data["learning_table"], data["meko"]),
                 meko_over_shared_table=lead(data["shared_table"], data["meko"]),
                 learning_table_over_shared_table=lead(data["shared_table"], data["learning_table"]))
    held = {lane: approved(data[lane]) for lane in ("learning_table", "meko")}
    over = {lane: dict(periods=sum(len(c) for c in rows),
                       patterns_over_page=sum(x["patterns"] > PAGE for c in rows for x in c),
                       lookalikes_over_page=sum(x["lookalikes"] > PAGE for c in rows for x in c))
            for lane, rows in held.items()}
    t, m, lt = lanes["learning_table"], lanes["meko"], leads["meko_over_learning_table"]
    hyp = dict(
        # the plan writes the money in euros, as the README rounds round 4's €12,535.22; the first run compared cents
        H66=dict(stopped=t["stopped"], money=t["money"], euros=round(t["money"]),
                 holds=t["stopped"] >= 319 and round(t["money"]) <= 12535),
        H67=dict(lead=lt["steps"], attacks=lt["attacks"], holds=lt["steps"] is not None and abs(lt["steps"]) < TIE),
        H68=dict(table=t["false_positives"], meko=m["false_positives"],
                 holds=abs(t["false_positives"] - m["false_positives"]) <= SAME_COST))
    ms = leads["meko_over_shared_table"]
    same = lambda lane: {k: (round(lanes[lane][k]) if k == "money" else lanes[lane][k]) == v  # noqa: E731
                         for k, v in ROUND4[lane].items()}                                  # euros, as the README
    again = dict(shared_table=same("shared_table"), meko=same("meko"),
                 lead=dict(attacks=ms["attacks"] == ROUND4["lead"]["attacks"],
                           steps=round(ms["steps"], 2) == ROUND4["lead"]["steps"]))
    e20 = dict(approved=held, page=PAGE, held_over_page=over,
               differences=differences(data["learning_table"], data["meko"]))
    if every_page is not None:
        e20["meko_every_page"] = dict(lane=lane_row(every_page), lead_over_learning_table=lead(data["learning_table"],
                                                                                               every_page),
                                      differences_from_learning_table=differences(data["learning_table"], every_page))
    return dict(lanes=lanes, leads=leads, hypotheses=hyp, round4_again=again, E20=e20)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chains", default="", help="e.g. 501-504 (by default round 4's ten chains, seeds 501-594)")
    ap.add_argument("--out", default="", help="the summary (H66-H68 and E20)")
    args = ap.parse_args()
    chains = [_seeds(part) for part in args.chains.split(",")] if args.chains else ROUND4_CHAINS
    summary = analyze(collect(chains), meko_every_page(chains))
    print(json.dumps({k: v for k, v in summary.items() if k != "E20"}, indent=1, default=str))
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_bytes((json.dumps(dict(chains=[f"{c[0]}-{c[-1]}" for c in chains], compliance=0.7,
                                                    summary=summary), indent=1, default=str) + "\n").encode("utf-8"))


if __name__ == "__main__":
    main()

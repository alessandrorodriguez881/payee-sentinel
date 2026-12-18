"""Round 24 (`docs/HYPOTHESES.md`): silos whose vendor master reads its own change log, and the rules' numbers moved
one at a time. On the offline simulator only: no Meko, no model, no key.

    python scripts/round24.py        # about ten minutes: round 4 nine times over, and the story's week 1 twice

Part A runs round 4 (10 chains of four periods, seeds 501-594, best practices) with a fourth lane, silos whose vendor
master reads the phone changes in its own change log (`change_log`), and the demo's week 1 with and without it. Part B
runs round 4's three lanes again with one of the rules' numbers moved by one, up and then down: the block of a bank
change, the hold of a payment, the call before a payment to recently changed bank details, and the weight of a callback
to a recently changed phone. The counts go to `data/round24/results.json`.
"""
from __future__ import annotations

from contextlib import contextmanager
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from payee_sentinel import agents  # noqa: E402
from payee_sentinel.evaluate import run_chain  # noqa: E402
from payee_sentinel.verify import FAMILY_LANES, ROUND4_CHAINS, by_family  # noqa: E402

OUT = ROOT / "data" / "round24" / "results.json"
CALLBACK = "bank.callback_to_recently_changed_phone"
VARIANTS = [("BLOCK_BANK_CHANGE_AT", 5), ("BLOCK_BANK_CHANGE_AT", 7), ("HOLD_AT", 6), ("HOLD_AT", 8),
            ("STEP_UP_AT", 3), ("STEP_UP_AT", 5), (CALLBACK, 3), (CALLBACK, 5)]
LANES = ("silos", "shared_table", "meko")
MOST_STOPPED_WITH_LOG = 311                         # H89: 305 + 6
MOST_ADDED_FRICTIONS = 0.5                          # H90
LEAST_MEKO = 315                                    # H91
NORDWIND, THIEF_IBAN = "V001", "LT320000081590830166"


@contextmanager
def moved(name: str, value: int):
    """One of the rules' numbers set to `value` for the duration: a threshold of `agents` or a weight in `WEIGHTS`,
    read by the agents at each decision. Put back afterwards, whatever happens."""
    if name in agents.WEIGHTS:
        old = agents.WEIGHTS[name]
        agents.WEIGHTS[name] = value
        try:
            yield
        finally:
            agents.WEIGHTS[name] = old
    else:
        old = getattr(agents, name)
        setattr(agents, name, value)
        try:
            yield
        finally:
            setattr(agents, name, old)


def run_lanes(lanes=LANES, chains=ROUND4_CHAINS, change_log_lane: bool = False) -> dict:
    """Round 4's lanes on every chain; with `change_log_lane`, also silos whose vendor master reads its change log."""
    runs = {lane: [run_chain(chain, *FAMILY_LANES[lane], 0.7) for chain in chains] for lane in lanes}
    if change_log_lane:
        mode, best = FAMILY_LANES["silos"]
        runs["silos_change_log"] = [run_chain(chain, mode, best, 0.7, change_log=True) for chain in chains]
    return runs


def counts(chains: list) -> dict:
    """A lane's attacks stopped, money lost and frictions per period (periods 2-4 of each chain), as round 4 counts
    them (`verify.round4`)."""
    every = [r for chain in chains for r in chain]
    later = [r for chain in chains for r in chain[1:]]
    return dict(stopped=sum(a.stopped for r in every for a in r.attacks), attacks=sum(len(r.attacks) for r in every),
                money=round(sum(r.loss for r in every)),
                frictions=round(statistics.mean(r.fp_holds + r.blocked_legit_changes + r.false_freezes
                                                for r in later), 4))


def week1(change_log: bool) -> dict:
    """The demo's story on the simulator up to week 2: what the siloed team does with Nordwind's change, and what it
    pays the thief in week 1."""
    from payee_sentinel.story import Story
    s = Story()
    s.lanes["siloed"].mem.change_log = change_log
    while (ch := s.next_chapter) is not None and not ch.title.startswith("Week 2"):
        s.advance()
    out = {}
    for name, lane in s.lanes.items():
        block = next((a for a in lane.vm.actions if a.vendor_id == NORDWIND and a.kind == "block_bank_change"), None)
        out[name] = dict(applied=NORDWIND in lane.vm.applied, block_risk=block.risk if block else None,
                         reasons=list(block.reasons) if block else [],
                         paid_to_thief=sum(p["amount"] for p in lane.payments if p["iban"] == THIEF_IBAN
                                           and p["decision"] == "paid"))
    return out


def verdicts(base: dict, week: dict, variants: list[dict]) -> dict:
    silos, logged = base["silos"], base["silos_change_log"]
    with_log, without = week["with_change_log"]["siloed"], week["without"]["siloed"]
    ordered = [v for v in variants if v["meko"]["stopped"] >= v["shared_table"]["stopped"] >= v["silos"]["stopped"]
               and v["meko"]["stopped"] >= LEAST_MEKO]
    return dict(
        H88=dict(holds=not with_log["applied"] and with_log["paid_to_thief"] == 0, with_change_log=with_log,
                 without=without),
        H89=dict(holds=logged["stopped"] <= MOST_STOPPED_WITH_LOG, stopped=logged["stopped"],
                 silos=silos["stopped"], meko=base["meko"]["stopped"], at_most=MOST_STOPPED_WITH_LOG),
        H90=dict(holds=logged["frictions"] - silos["frictions"] <= MOST_ADDED_FRICTIONS,
                 added=round(logged["frictions"] - silos["frictions"], 4), at_most=MOST_ADDED_FRICTIONS),
        H91=dict(holds=len(ordered) == len(variants), variants_in_order=len(ordered), variants=len(variants),
                 out_of_order=[f"{v['name']}={v['value']}" for v in variants if v not in ordered]))


def explored(base: dict, variants: list[dict]) -> dict:
    """E27: for each lane, the variant that moves it most in attacks, money and frictions; and silos-to-Meko gaps."""
    out = {}
    for lane in LANES:
        moves = {}
        for k in ("stopped", "money", "frictions"):
            v = max(variants, key=lambda v: abs(v[lane][k] - base[lane][k]))
            moves[k] = dict(variant=f"{v['name']}={v['value']}", change=round(v[lane][k] - base[lane][k], 4))
        out[lane] = moves
    out["gap_silos_meko"] = {f"{v['name']}={v['value']}": v["meko"]["stopped"] - v["silos"]["stopped"]
                             for v in variants}
    return out


def main() -> int:
    runs = run_lanes(change_log_lane=True)
    base = {lane: counts(chains) for lane, chains in runs.items()}
    families = by_family(runs)
    print("round 4:", json.dumps(base), flush=True)
    week = dict(without=week1(False), with_change_log=week1(True))
    print("week 1, siloed:", json.dumps({k: v["siloed"] for k, v in week.items()}), flush=True)
    variants = []
    for name, value in VARIANTS:
        with moved(name, value):
            row = {lane: counts(chains) for lane, chains in run_lanes().items()}
        variants.append(dict(name=name, value=value, **row))
        print(f"{name}={value}:", json.dumps(row), flush=True)
    out = dict(round=24, chains=ROUND4_CHAINS, compliance=0.7, part_a=dict(round4=base, by_family=families, week1=week),
               part_b=variants, verdicts=verdicts(base, week, variants), E27=explored(base, variants))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(json.dumps(out, indent=1, ensure_ascii=False, default=str).encode("utf-8"))
    print(json.dumps(out["verdicts"], indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())

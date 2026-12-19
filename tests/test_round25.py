"""Round 25: the consortium witness (`evaluate.witness_draws`, docs/HYPOTHESES.md H97-H100), on the offline simulator."""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from payee_sentinel.evaluate import Witness, run_chain, witness_draws  # noqa: E402
from payee_sentinel.scenario import generate  # noqa: E402

MAIN = dict(told=1.0, days=5.0, others=2, shared=1.0, compliance=0.7)


def requests(world, thief: bool) -> list:
    return [e for e in world.events if e.kind == "bank_change_request" and bool(e.attack_id) == thief]


def test_a_thief_is_told_to_no_one_and_confirmed_by_no_one():
    world = generate(1)
    w = witness_draws(world, **MAIN)
    thieves = requests(world, True)
    assert thieves
    for e in thieves:
        later = e.ts + timedelta(days=60)
        assert w.seen_only_here(e.vendor_id, e.data["new_iban"], later)
        assert w.confirmed_at(e.vendor_id, e.data["new_iban"], later) is None


def test_honest_changes_are_told_within_five_days_and_confirmed_only_on_the_old_number():
    world = generate(1)
    w = witness_draws(world, **MAIN)
    honest = requests(world, False)
    assert honest
    for e in honest:
        key = (e.vendor_id, e.data["new_iban"])
        assert len(w.told[key]) >= 2 and all(abs(t - e.ts) <= timedelta(days=5) for t in w.told[key])
        assert all(n == world.vendors[e.vendor_id].phone for _, n in w.calls.get(key, []))
    assert any(w.calls.get((e.vendor_id, e.data["new_iban"])) for e in honest)


def test_only_a_call_to_the_number_on_file_60_days_earlier_counts():
    t0 = datetime(2026, 11, 2, 9)
    w = Witness(told={("V1", "IB1"): [t0]}, calls={("V1", "IB1"): [(t0, "+1 555 0100")]}, shared={"V1"},
                old_numbers={"V1": "+1 555 0199"})
    assert w.confirmed_at("V1", "IB1", t0 + timedelta(days=1)) is None     # a number given in an email
    w.old_numbers["V1"] = "+1 555 0100"
    assert w.confirmed_at("V1", "IB1", t0 + timedelta(days=1)) == t0
    assert w.confirmed_at("V1", "IB1", t0 - timedelta(hours=1)) is None    # not yet
    assert not w.seen_only_here("V1", "IB1", t0) and w.seen_only_here("V1", "IB2", t0)
    w.shared.clear()                                                       # not known to be shared: silent
    assert not w.seen_only_here("V1", "IB2", t0) and w.confirmed_at("V1", "IB1", t0) is None


def test_the_draws_are_nested_across_settings():
    world = generate(2)
    full = witness_draws(world, **MAIN)
    half = witness_draws(world, **{**MAIN, "told": 0.5})
    wide = witness_draws(world, **{**MAIN, "days": 10.0})
    assert all(set(ts) <= set(full.told[k]) for k, ts in half.told.items())
    asked = {(e.vendor_id, e.data["new_iban"]): e.ts for e in requests(world, False)}
    assert all(abs(x - (asked[k] + 2 * (t - asked[k]))) <= timedelta(milliseconds=1)     # twice as far, to the µs
               for k, ts in full.told.items() for t, x in zip(ts, wide.told[k], strict=True))
    shared = [witness_draws(world, **{**MAIN, "shared": s}).shared for s in (0.25, 0.5, 0.75, 1.0)]
    assert all(a <= b for a, b in zip(shared, shared[1:])) and shared[-1] == set(world.vendors)


def test_with_no_supplier_shared_the_witness_lane_is_round_26s_rule():
    def key(r):
        return (r.stopped, r.loss, r.fp_holds, r.blocked_legit_changes, r.false_freezes, r.rule_callbacks,
                r.fp_step_ups)

    rule = run_chain([1, 2], "learning2", True, 0.7, freeze_needs_evidence=True)
    silent = run_chain([1, 2], "learning2", True, 0.7, freeze_needs_evidence=True, consortium_witness={**MAIN, "shared": 0.0})
    assert [key(r) for r in rule] == [key(r) for r in silent]
    assert all(r.witness_spared == r.witness_calls == r.witness_stops == 0 for r in silent)


def test_the_witness_needs_round_26s_rule():
    with pytest.raises(AssertionError):
        run_chain([1], "learning2", True, 0.7, consortium_witness=MAIN)


def test_on_the_development_chain_no_thief_is_spared_a_call_and_honest_payments_get_calls():
    runs = run_chain([1, 2, 3, 4], "learning2", True, 0.7, freeze_needs_evidence=True, consortium_witness=MAIN,
                     attack_kinds=["careful_mailbox"])
    assert not any(x["attack"] for r in runs for x in r.witness_log)
    assert sum(r.witness_calls for r in runs) >= 1

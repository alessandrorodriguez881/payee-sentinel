"""Round 26 (docs/HYPOTHESES.md, written before this code): a call-back instead of a freeze when only signal types
match, and a stress variant in which a share of the calls to the number on file 60 days earlier do not get through.
Tried on the development chain 1-4 only."""
from dataclasses import replace
from datetime import timedelta
import json
from pathlib import Path

import pytest

from payee_sentinel.agents import FREEZE_EVIDENCE, Memory, PortalAgent, Signal
from payee_sentinel.context.local import LocalMeko
from payee_sentinel.evaluate import run_chain, unanswered_calls
from payee_sentinel.scenario import generate

DEV = [1, 2, 3, 4]
PATTERN = ["portal.new_device", "portal.contact_change_new_device", "contact.phone_changed"]


@pytest.fixture(scope="module")
def dev():
    lanes = {"meko": {}, "rule": dict(freeze_needs_evidence=True), "meko_stress": dict(unanswered=0.2),
             "rule_stress": dict(freeze_needs_evidence=True, unanswered=0.2)}
    return {name: run_chain(DEV, "learning2", True, 0.7, **kw) for name, kw in lanes.items()}


def _matching(needs_evidence: bool):
    """A memory with one approved attack pattern, and a vendor whose signals match it."""
    world = generate(1)
    store = LocalMeko()
    mem = Memory(store, "learning2", world.vendors, freeze_needs_evidence=needs_evidence)
    ids = store.memory_add(mem.patterns_dp, mem.conversation("auditor"), "auditor",
                           f"A pattern. Signal types: [{', '.join(PATTERN)}]",
                           dict(kind="pattern", signal_types=PATTERN))
    store.promote(mem.patterns_dp, ids)
    e = world.events[0]
    for t in PATTERN:
        mem.write(Signal(t, e.vendor_id, e.ts, "portal", [e.id], ""))
    return mem, PortalAgent(mem), replace(e, ts=e.ts + timedelta(minutes=1))


def test_a_match_without_evidence_asks_for_the_call_back_and_with_evidence_freezes():
    mem, agent, e = _matching(needs_evidence=False)
    agent._check_patterns(e)
    assert [f.kind for f in mem.freezes] == ["freeze_vendor"] and mem.flags == []          # as built: a freeze
    mem, agent, e = _matching(needs_evidence=True)
    agent._check_patterns(e)
    assert mem.freezes == [] and [f.kind for f in mem.flags] == ["callback_first"]
    assert mem.callback_first[e.vendor_id].reasons[0] == "pattern.match"
    agent._check_patterns(e)
    assert len(mem.flags) == 1                                                            # asked once
    assert FREEZE_EVIDENCE == {"consortium.known_infrastructure", "memory.like_confirmed_scam"}
    for evidence in sorted(FREEZE_EVIDENCE):
        mem, agent, e = _matching(needs_evidence=True)
        mem.write(Signal(evidence, e.vendor_id, e.ts, "portal", [e.id], ""))
        agent._check_patterns(e)
        assert [f.kind for f in mem.freezes] == ["freeze_vendor"] and mem.flags == []


def test_on_the_development_chain_the_rule_freezes_no_honest_supplier_and_stops_what_meko_stops(dev):
    meko, rule = dev["meko"], dev["rule"]
    assert sum(r.stopped for r in rule) == sum(r.stopped for r in meko) == 32
    assert sum(r.loss for r in rule) == sum(r.loss for r in meko) == 0
    assert sum(r.false_freezes for r in meko) > 0
    assert all(r.false_freezes == 0 and r.unanswered_calls == 0 for r in rule)
    asked = [x for r in rule for x in r.rule_log]
    assert asked and all((x["result"] == "denied") == bool(x["attack"]) for x in asked)     # every call got through
    assert all(x.get("steps_from_call", 0) >= 0 for x in asked)
    assert sum(r.rule_callbacks for r in rule) == sum(1 for x in asked if not x["attack"])
    assert all(r.rule_log == [] and r.rule_callbacks == 0 for r in meko)                    # as built: none


def test_the_stress_draws_are_fixed_and_the_same_in_every_lane(dev):
    again = run_chain(DEV, "learning2", True, 0.7, unanswered=0.2)
    table = run_chain(DEV, "shared", True, 0.7, unanswered=0.2)
    counts = [r.unanswered_calls for r in dev["meko_stress"]]
    assert sum(counts) > 0
    assert [r.unanswered_calls for r in again] == [r.unanswered_calls for r in table] == counts
    # the rule asks for more calls to the number on file 60 days earlier, so more of them can fail
    assert all(a >= b for a, b in zip([r.unanswered_calls for r in dev["rule_stress"]], counts))
    assert [(r.stopped, round(r.loss, 2)) for r in again] == [(r.stopped, round(r.loss, 2)) for r in dev["meko_stress"]]


def test_the_same_call_fails_or_gets_through_the_same_way_in_every_lane(dev):
    table = run_chain(DEV, "shared", True, 0.7, unanswered=0.2)
    for k, seed in enumerate(DEV):
        fails = unanswered_calls(generate(seed), 0.2)
        assert fails and fails == unanswered_calls(generate(seed), 0.2)       # fixed by the period's seed alone
        assert unanswered_calls(generate(seed), 0.0) == set()
        failed = {lane: set(runs[k].unanswered_ids) for lane, runs in
                  (("table", table), ("meko", dev["meko_stress"]), ("rule", dev["rule_stress"]))}
        assert all(f <= fails for f in failed.values())                      # only the drawn calls fail
        assert failed["table"] == failed["meko"] <= failed["rule"]           # a call both make fails in both


def test_the_readme_says_what_the_committed_run_gave():
    """The honest note on round 26 quotes data/round26/results.json, verdicts included."""
    root = Path(__file__).resolve().parents[1]
    d = json.loads((root / "data" / "round26" / "results.json").read_text(encoding="utf-8"))
    m, rule = d["new"]["main"]["meko"], d["new"]["main"]["meko_rule"]
    srule, stable, smeko = (d["new"]["stress"][k] for k in ("meko_rule", "shared_table", "meko"))
    assert rule["stopped"] == m["stopped"] == rule["attacks"] == 320
    assert srule["stopped"] == stable["stopped"] == smeko["stopped"]
    assert d["verdicts"] == {"H92": True, "H93": True, "H94": True, "H95": False, "H96": True}
    from payee_sentinel.verify import pages             # the honest notes are in docs/DETAILS.md
    note = pages()
    assert (f"cuts honest freezes from {m['honest_frozen']} to {rule['honest_frozen']} on ten new chains without "
            f"losing a stop") in note
    assert f"it loses {320 - srule['stopped']} of 320, as many as Meko as built and the table" in note
    assert (f"its {rule['honest_callbacks_asked']} call-backs to honest suppliers leave "
            f"{rule['frictions_per_period']:.2f} frictions per period against Meko's {m['frictions_per_period']:.2f} "
            f"(round 26)") in note

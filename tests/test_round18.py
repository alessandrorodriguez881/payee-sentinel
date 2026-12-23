"""Round 18 (docs/HYPOTHESES.md, written before this code): a call announcing a bank change leaves a note that only one
rule reads, and the supplier's own calls before a share of the legitimate changes (`scripts/round18.py`)."""
from dataclasses import asdict
from datetime import timedelta
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from payee_sentinel import agents  # noqa: E402
from payee_sentinel.agents import (ANNOUNCED, NOTES, Memory, Signal, SupportAgent, VendorMasterAgent,  # noqa: E402
                                   observable, pattern_match, risk_of)
from payee_sentinel.context.base import Hit  # noqa: E402
from payee_sentinel.context.local import LocalMeko  # noqa: E402
from payee_sentinel.crew import Crew, Insider  # noqa: E402
from payee_sentinel.evaluate import carry_learning, run  # noqa: E402
from payee_sentinel.scenario import generate, load_book, load_logins  # noqa: E402
import round17  # noqa: E402
import round18  # noqa: E402

BOOK = load_book("data/madrid_2025_book.csv")
LOGINS = load_logins("data/rba_login_profile.json")
EXTRA = ("rule_callbacks", "announced", "announced_kinds", "rule_legit")    # what round 18 adds to a period's record


@pytest.fixture(scope="module")
def worlds():
    return [generate(s, book=BOOK, logins=LOGINS) for s in (1, 2)]


def _calls(world):
    return [e for e in world.events if e.id.endswith(round18.SUFFIX)]


def _as_round17(periods):
    """A period's records without what round 18 adds (its friction count then equals round 17's)."""
    out = []
    for p in periods:
        q = {k: v for k, v in p.items() if k not in EXTRA}
        q["frictions"] = p["frictions"] - p["rule_callbacks"]
        q["attacks"] = [{k: v for k, v in a.items() if k != "rule"} for a in p["attacks"]]
        out.append(q)
    return out


def test_announce_only_adds_the_suppliers_calls_before_legitimate_changes(worlds):
    for w in worlds:
        before = ([(e.id, e.ts, dict(e.data)) for e in w.events], [list(c.event_ids) for c in w.benign])
        legit = {e.id: e for e in w.events if e.kind == "bank_change_request" and e.benign_id}
        kinds = {c.id: c.kind for c in w.benign}
        assert len(legit) == 14                                         # as the pre-registration says
        seen = {}
        for share in (0.0, 0.25, 0.5, 1.0):
            a = round18.announce(w, share)
            calls = _calls(a)
            assert [e for e in a.events if not e.id.endswith(round18.SUFFIX)] == w.events   # none removed or moved
            assert a.events == sorted(a.events, key=lambda e: (e.ts, e.id))
            assert len({e.id for e in a.events}) == len(a.events)
            assert (a.vop, a.policy_draw, a.attacks, a.vendors) == (w.vop, w.policy_draw, w.attacks, w.vendors)
            for c in calls:
                req = legit[c.id[:-len(round18.SUFFIX)]]
                assert (c.channel, c.kind, c.data["request"]) == ("support", "call", "announce_bank_change")
                assert c.attack_id is None
                assert c.vendor_id == req.vendor_id and c.benign_id == req.benign_id
                assert timedelta(hours=1) <= req.ts - c.ts <= timedelta(hours=4)
                moved = [e.data["new"] for e in w.events if e.vendor_id == c.vendor_id and e.ts <= c.ts
                         and e.kind == "call" and e.data.get("request") == "update_phone"]
                assert c.data["caller"] == (moved[-1] if moved else w.vendors[c.vendor_id].phone)
                assert bool(moved) == (kinds[c.benign_id] == "office_move")          # its number moved before
                case = next(x for x in a.benign if x.id == c.benign_id)
                old = next(x for x in w.benign if x.id == c.benign_id)
                assert [i for i in case.event_ids if i != c.id] == old.event_ids and c.id in case.event_ids
            seen[share] = {c.id: c.ts for c in calls}
        assert seen[0.0] == {} and len(seen[1.0]) == 14
        for low, high in ((0.25, 0.5), (0.5, 1.0)):                     # a lower share: some of a higher one's calls
            assert all(seen[high].get(i) == ts for i, ts in seen[low].items())
        assert ([(e.id, e.ts, e.data) for e in w.events], [c.event_ids for c in w.benign]) == before   # untouched
    assert sum(len(_calls(round18.announce(w, 0.5))) for w in worlds) > 0


def test_the_note_scores_nothing_and_takes_no_part_in_a_pattern(worlds):
    assert agents.WEIGHTS[ANNOUNCED] == 0 and NOTES == {ANNOUNCED}
    assert [t for t, x in agents.WEIGHTS.items() if x <= 0] == [ANNOUNCED]
    at, v = worlds[0].events[0].ts, "V002"
    sigs = [Signal(t, v, at, "portal", ["E00001"], "") for t in ("portal.contact_change", "bank.foreign_iban")]
    note = Signal(ANNOUNCED, v, at, "support", ["E00002"], "")
    assert risk_of(sigs + [note]) == risk_of(sigs) == (3, ["bank.foreign_iban", "portal.contact_change"])
    assert observable({ANNOUNCED, "portal.contact_change", "pay.recent_bank_change"}) == {"portal.contact_change"}
    a, b, c = "portal.contact_change", "bank.callback_denied", "bank.foreign_iban"
    p = Hit("p", "", 1, {"signal_types": [a, b, c]}, "collective")
    with_note = Hit("q", "", 1, {"signal_types": [a, b, ANNOUNCED]}, "collective")
    assert pattern_match({a, b, ANNOUNCED}, [p, with_note]) is None          # two types and a note: no match
    assert pattern_match({a, b, c, ANNOUNCED}, [p]) is p                    # and a note blocks none either
    # learning v2: a legitimate look-alike that showed all the vendor showed still cancels the match with the note
    store = LocalMeko()
    mem = Memory(store, "learning2", worlds[0].vendors)
    for dp, kind, types in ((mem.patterns_dp, "pattern", [a, b, c]),
                            (mem.legit_dp, "legit", [a, b, c, "email.urgency"])):
        ids = store.memory_add(dp, mem.conversation("auditor"), "auditor",
                               f"A {kind}. Signal types: [{', '.join(types)}]", dict(kind=kind, signal_types=types))
        store.promote(dp, ids)
    assert mem.learned_match({a, b, c, "bank.vop_no_match"}, "payments") is not None     # the patterns are read
    assert mem.learned_match({a, b, c}, "payments") is None
    assert mem.learned_match({a, b, c, ANNOUNCED}, "payments") is None


def test_only_the_rule_writes_the_note_and_only_shared_memory_shows_it_to_the_vendor_master(worlds):
    w = round18.announce(worlds[0], 1.0)
    call = _calls(w)[0]
    later = call.ts + timedelta(hours=2)
    off = SupportAgent(Memory(LocalMeko(), "shared", w.vendors))
    off.on_event(call)
    assert off.emitted == []                                            # rounds 1-17: no rule reads the call
    for mode in ("siloed", "shared", "learning2"):
        mem = Memory(LocalMeko(), mode, w.vendors)
        support = SupportAgent(mem, announce_rule=True)
        support._check_patterns = lambda e: pytest.fail("a note is followed by no pattern check")
        support.on_event(call)
        assert [(s.type, s.weight, s.evidence) for s in support.emitted] == [(ANNOUNCED, 0, [call.id])]
        note = VendorMasterAgent(mem).announced(call.vendor_id, later)
        assert (note is None) if mode == "siloed" else (note.type == ANNOUNCED and note.evidence == [call.id])


def test_the_rule_asks_for_the_policy_call_back_on_announced_legitimate_changes_and_counts_it(worlds):
    asked = 0
    for w in worlds:
        a = round18.announce(w, 1.0)
        skipped = {e.id for e in a.events if e.benign_id and e.kind == "callback" and e.data["phone_source"] == "none"
                   and a.policy_draw[e.id] >= 0.7}
        for mode in ("siloed", "shared", "learning2"):
            r = run(a, mode, LocalMeko(), True, 0.7, announce_rule=True)
            plain = run(w, mode, LocalMeko(), True, 0.7)
            assert all(x["attack"] is None for x in r.announce_log)      # no crew here, so no announced attack
            got = {x["event"] for x in r.announce_log}
            assert got == (set() if mode == "siloed" else skipped)
            assert r.announce_callbacks == len(got)
            assert sum(f["kind"] == "announced_callback" for f in r.frictions_log) == len(got)
            # the change is applied after the call-back, as it was without it: nothing else moves
            assert (r.loss, r.fp_holds, r.blocked_legit_changes, r.false_freezes, r.fp_step_ups) == \
                   (plain.loss, plain.fp_holds, plain.blocked_legit_changes, plain.false_freezes, plain.fp_step_ups)
            asked += len(got)
            nothing = run(round18.announce(w, 0.0), mode, LocalMeko(), True, 0.7, announce_rule=True)
            assert nothing.announce_log == [] and nothing.announce_callbacks == 0
    assert asked > 0


def test_with_the_rule_off_the_calls_change_nothing_and_round_18_is_round_17():
    before = round17.collect([[1, 2]], BOOK, LOGINS)
    calls = round18.collect([[1, 2]], BOOK, LOGINS, 0.5, rule=False)
    assert sum(p["announced"] for p in calls["static"]["silos"][0]) > 0
    for who in round17.WHO:
        for lane in round17.NAMES:
            old, new = round17._series(before, who, lane, 0), round17._series(calls, who, lane, 0)
            assert [_as_round17(rep) for rep in new] == old, (who, lane)
            assert all(p["rule_callbacks"] == 0 and not any(a["rule"] for a in p["attacks"])
                       for rep in new for p in rep)


def _crew_chain(worlds, mode, crew, rule):
    """(result, the world as played, notes written) per period."""
    store, out = LocalMeko(), []
    for w in worlds:
        r = run(w, mode, store, True, 0.7, crew=crew, announce_rule=rule)
        notes = sum(m["metadata"].get("type") == ANNOUNCED for m in store.memories.values())
        out.append((r, crew.world if crew is not None else w, notes))
        store = carry_learning(store)
    return out


def _outcome(chain):
    keep = ("id", "kind", "stopped", "stage", "steps_before", "hours_before_target", "loss_eur", "first_action_at")
    return [(r.loss, r.fp_holds, r.blocked_legit_changes, r.false_freezes, r.stopped_by,
             [{k: x for k, x in asdict(a).items() if k in keep} for a in r.attacks]) for r, *_ in chain]


@pytest.mark.parametrize("crew", [lambda: None, lambda: Insider(1), lambda: Crew(1)],
                         ids=["static", "insider", "learner"])
def test_in_silos_the_rule_changes_nothing(worlds, crew):
    calls = [round18.announce(w, 1.0) for w in worlds]
    on, off = _crew_chain(calls, "siloed", crew(), True), _crew_chain(worlds, "siloed", crew(), False)
    assert _outcome(on) == _outcome(off)
    assert all(r.announce_log == [] for r, *_ in on)
    assert all(notes >= 14 for *_, notes in on) and all(notes == 0 for *_, notes in off)   # written, never read


def test_where_memory_is_shared_a_skipped_call_back_after_an_announced_change_becomes_the_policys(worlds):
    """The mechanism on the development chain [1, 2]: every attempt of the insider whose call-back the clerk skipped
    (off the policy, after the call in the supplier's cloned voice) gets the policy's call-back and is denied, unless
    it was stopped before that call-back; so none of them gets money out. Silos never read the note."""
    calls = [round18.announce(w, 0.5) for w in worlds]
    asked = {}
    for mode in ("siloed", "shared", "learning2"):
        for replicate in (1, 2, 3):
            on, off = Insider(replicate), Insider(replicate)
            chain_on, chain_off = _crew_chain(calls, mode, on, True), _crew_chain(worlds, mode, off, False)
            assert [(x["tag"], x["tactic"], x["settled"]) for x in on.log] == \
                   [(x["tag"], x["tactic"], x["settled"]) for x in off.log]          # the same attempts
            for (r, w, _), (r0, *_) in zip(chain_on, chain_off):
                rule = {x["attack"] for x in r.announce_log if x["attack"]}
                asked[mode] = asked.get(mode, 0) + len(rule)
                if mode == "siloed":
                    assert not rule and _outcome([(r,)]) == _outcome([(r0,)])
                    continue
                cbs = {e.attack_id: e for e in w.events if e.attack_id and e.kind == "callback"}
                for a, a0 in zip(r.attacks, r0.attacks):
                    cb = cbs[a.id]
                    skipped = cb.data["phone_source"] == "none" and w.policy_draw[cb.id] >= 0.7
                    earlier = a.first_action_at is not None and a.first_action_at < cb.ts.isoformat()
                    assert (a.id in rule) == (skipped and not earlier), a.id
                    if a.id in rule:
                        assert a.stopped and a.stage == "early" and a.loss_eur == 0
                        assert a.first_action_at == cb.ts.isoformat() and "reject_bank_change" in a.actions[0]
                    elif mode == "shared":                              # the table learns nothing across attempts,
                        assert asdict(a) == asdict(a0)                  # so the rest stays as in round 17
    assert asked["siloed"] == 0 and asked["shared"] > 0 and asked["learning2"] > 0

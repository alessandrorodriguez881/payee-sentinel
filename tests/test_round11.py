"""Round 11: the crew that learns (crew.py), the engine's queue and the red team (docs/HYPOTHESES.md, round 11)."""
from datetime import datetime

import pytest

from payee_sentinel import agents
from payee_sentinel.agents import InboxAgent, Memory, SupportAgent, red_team_variants
from payee_sentinel.context.local import LocalMeko
from payee_sentinel.crew import (DIMENSIONS, Crew, adapt, build, effective, planted_tactic, working_hours)
from payee_sentinel.evaluate import carry_learning, run
from payee_sentinel.scenario import Event, generate, load_book, load_logins

BOOK = load_book("data/madrid_2025_book.csv")
LOGINS = load_logins("data/rba_login_profile.json")


@pytest.fixture(scope="module")
def worlds():
    return [generate(s, book=BOOK, logins=LOGINS) for s in (1, 2)]


def _chain(worlds, mode, replicate=1, redteam=False):
    crew, store, out = Crew(replicate), LocalMeko(), []
    for w in worlds:
        out.append(run(w, mode, store, True, 0.7, crew=crew, redteam=redteam))
        store = carry_learning(store)
    return crew, out


def test_before_it_has_seen_anything_the_attempt_is_the_planted_one(worlds):
    static = run(worlds[0], "shared", LocalMeko(), True, 0.7)
    crew, (first, _) = _chain(worlds, "shared")
    rows = [r for r in crew.log if r["period"] == 0 and not r["adapted"]]
    assert rows, "the first attempts of the first period are settled with nothing seen"
    planted = {a.id: a for a in static.attacks}
    for row in rows:
        mine = next(a for a in first.attacks if a.id == row["case"])
        assert (mine.kind, mine.stage, mine.first_action_at) == (planted[row["case"]].kind,
                                                                planted[row["case"]].stage,
                                                                planted[row["case"]].first_action_at)


def test_the_crew_changes_the_attacks_on_a_copy_and_keeps_each_slot(worlds):
    events = list(worlds[0].events)
    crew, (first, second) = _chain(worlds, "siloed")
    assert worlds[0].events == events                    # the world itself is untouched
    adapted = [r for r in crew.log if r["adapted"]]
    assert adapted and all(r["period"] == 1 for r in adapted[-8:])
    for a in second.attacks:                             # same suppliers and the same target runs as planted
        planted = next(x for x in worlds[1].attacks if x.id == a.id)
        assert a.vendor_id == planted.vendor_id
        assert a.request_at == next(e.ts for e in worlds[1].events if e.attack_id == a.id
                                    and e.kind == "bank_change_request").isoformat()


def test_the_crew_sees_only_what_happened_to_it_and_never_twice(worlds):
    crew, results = _chain(worlds, "learning2")
    for r in results:
        for row in r.crew:
            if "seen" in row:
                assert row["seen"] in ("email", "callback", "request", "early", "payment", "paid")
                assert row["seen"] == r.stopped_by[row["case"]]
                seen = datetime.fromisoformat(row["seen_at"])
                assert seen.weekday() < 5 and 8 <= seen.hour < 22
    assert len(crew.seen) == len({(s.period, s.slot) for s in crew.seen})


def test_every_lane_gets_the_same_numbers(worlds):
    a, _ = _chain(worlds, "siloed")
    b, _ = _chain(worlds, "learning2")
    # the planted attempts match; adapted ones differ only through what each crew saw
    assert [r["tactic"] for r in a.log if not r["adapted"]] == [r["tactic"] for r in b.log if not r["adapted"]]
    t = dict(a.log[0]["tactic"], login="new_far", tone="calm", language="en", recon=False, sender="mailbox",
             mule="LT")
    w = worlds[0]
    one = build(w, w.attacks[0], t, datetime(2026, 10, 5), "1-1-0")
    two = build(w, w.attacks[0], t, datetime(2026, 10, 5), "1-1-0")
    assert [(e.ts, e.kind, e.data) for e in one.events] == [(e.ts, e.kind, e.data) for e in two.events]


def test_the_runs_are_deterministic(worlds):
    _, x = _chain(worlds, "learning2", replicate=2, redteam=True)
    _, y = _chain(worlds, "learning2", replicate=2, redteam=True)
    strip = lambda rs: [(r.loss, r.stopped, r.false_freezes, [(a.id, a.stage, a.steps_before) for a in r.attacks],
                         [(c["case"], c["tactic"], c.get("seen")) for c in r.crew]) for r in rs]
    assert strip(x) == strip(y)


def test_after_a_failure_the_crew_changes_what_the_cause_points_to():
    base = dict(entry="lookalike", account="mule_abroad", mule="LT", callback="none", login="new_far", tone="urgent",
                language="en", recon=True, money="fake", patience="quick", sender="mailbox")
    t = dict(base); adapt(t, "email", [0.1, 0.1, 0.1, 0.1], 2)
    assert t["entry"] not in ("lookalike", "mailbox_reply") and (t["tone"], t["language"]) == ("calm", "local")
    t = dict(base); adapt(t, "callback", [0.9, 0, 0, 0], 2)
    assert t["callback"] in ("change_phone", "phone_in_email", "voice") and t["callback"] != "none"
    t = dict(base); adapt(t, "request", [0, 0, 0.9, 0], 2)
    assert t["account"] == "own_name" and t["login"] == "new_far"
    t = dict(base); adapt(t, "request", [0, 0.5, 0.9, 0], 0)
    assert t["account"] == "mule_home"
    t = dict(base); adapt(t, "early", [0.5, 0.9, 0], 2)
    assert t["login"] != "new_far" and t["recon"] is False and t["patience"] == "slow" and t["entry"] == "lookalike"
    t = dict(base); adapt(t, "payment", [0.9, 0, 0, 0], 2)
    assert t["money"] == "split" and t["patience"] == "slow"


def test_own_name_accounts_are_scarce(worlds):
    crew, _ = _chain(worlds, "shared")
    for p in (0, 1):
        assert sum(r["tactic"]["account"] == "own_name" for r in crew.log if r["period"] == p) <= 2


def test_the_planted_attack_reads_as_a_tactic(worlds):
    w = worlds[0]
    for case in w.attacks:
        t = planted_tactic(w, case)
        assert set(DIMENSIONS) <= set(t)
        if case.kind == "careful_mailbox":
            assert (t["entry"], t["account"]) == ("mailbox", "own_name")
        if case.kind in ("portal_takeover", "slow_burn"):
            assert t["entry"] == "portal"
    assert effective(dict(planted_tactic(w, w.attacks[0]), entry="portal"))["money"] == "real"


def test_in_spanish_the_english_rules_for_urgency_and_open_items_stay_silent(worlds):
    w = worlds[0]
    t = dict(entry="mailbox", account="mule_home", mule=None, callback="phone_in_email", login=None, tone="urgent",
             language="local", recon=True, money="real", patience="quick", sender="mailbox")
    built = build(w, w.attacks[0], t, datetime(2026, 10, 5), "9-9-9")
    mem = Memory(LocalMeko(), "shared", w.vendors)
    inbox = InboxAgent(mem)
    types = {s.type for e in built.events if e.kind == "email" for s in inbox.on_event(e)}
    assert "email.bank_change_request" in types and "email.new_phone_in_body" in types
    assert not types & {"email.urgency", "email.open_items_request"}
    assert any("datos bancarios" in e.data.get("subject", "").lower() for e in built.events)


def test_the_cloned_voice_is_logged_and_no_rule_reads_it(worlds):
    w = worlds[0]
    t = dict(entry="mailbox", account="own_name", mule=None, callback="voice", login=None, tone="calm",
             language="en", recon=False, money="real", patience="quick", sender="mailbox")
    built = build(w, w.attacks[0], t, datetime(2026, 10, 5), "9-9-8")
    calls = [e for e in built.events if e.channel == "support"]
    assert [c.data["request"] for c in calls] == ["announce_bank_change"]
    support = SupportAgent(Memory(LocalMeko(), "shared", w.vendors))
    for c in calls:
        support.on_event(c)
    assert support.emitted == []
    vop = next(iter(built.vop.values()))
    assert vop == "match"


def test_the_red_team_drops_what_the_crew_would_change():
    types = ["bank.callback_denied", "bank.foreign_iban", "bank.vop_no_match", "email.bank_change_request",
             "email.lookalike_domain", "email.urgency", "portal.contact_change_new_device", "portal.new_device"]
    moves = dict(red_team_variants(types, "request"))
    assert set(moves) == {"request", "early"}
    assert not set(moves["request"]) & agents.MOVE_DROPS["request"]
    assert "portal.contact_change" in moves["early"] and "portal.new_device" not in moves["early"]
    assert [m for m, _ in red_team_variants(types, "paid")] == ["request", "email"]


def test_the_red_team_writes_only_what_memory_does_not_catch_yet(worlds):
    _, results = _chain(worlds, "learning2", redteam=True)
    for r in results:
        rt = (r.redteam_checked, r.redteam_small + r.redteam_covered + r.redteam_legit + r.redteam_written)
        assert rt[0] == rt[1]
    _, plain = _chain(worlds, "learning2", redteam=False)
    assert all(r.redteam_checked == 0 for r in plain)


def test_the_crew_works_weekdays_from_eight_to_ten():
    assert working_hours(datetime(2026, 10, 9, 23, 30)) == datetime(2026, 10, 12, 8, 0)   # Friday night -> Monday
    assert working_hours(datetime(2026, 10, 6, 6, 0)) == datetime(2026, 10, 6, 8, 0)
    assert working_hours(datetime(2026, 10, 6, 12, 0)) == datetime(2026, 10, 6, 12, 0)

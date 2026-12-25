"""Round 16 (docs/HYPOTHESES.md): a careful crew tells known scams again, in German and Spanish, counted in euros. The
world must be round 4's with only careful attacks, every bank-change email one of round 7's German or Spanish rewrites
with the world's values in its gaps, the rules' own signals unchanged, and each lane with a case memory differing only
in the engine that finds the nearest case."""
import json
import re
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import round16  # noqa: E402
from payee_sentinel import agents  # noqa: E402
from payee_sentinel.agents import BANK_WORDS, IBAN_IN_TEXT, InboxAgent, Memory  # noqa: E402
from payee_sentinel.context.local import LocalMeko  # noqa: E402
from payee_sentinel.evaluate import run  # noqa: E402
from payee_sentinel.scenario import ATTACK_KINDS, generate  # noqa: E402


def test_the_crew_is_careful_and_other_rounds_are_unchanged():
    careful = generate(1601, attack_kinds=["careful_mailbox"])
    assert [a.kind for a in careful.attacks] == ["careful_mailbox"] * 8
    plain = generate(1601)
    assert [a.kind for a in plain.attacks][:6] == ATTACK_KINDS
    assert [(e.id, e.ts, e.kind, e.data) for e in generate(501).events] == \
           [(e.id, e.ts, e.kind, e.data) for e in generate(501, attack_kinds=None).events]


def test_the_deck_deals_each_rewrite_once_before_any_again():
    cards = round16.rewrites()
    assert {k: len(v) for k, v in cards.items()} == {"scam": 32, "legitimate": 32}
    assert {e["style"] for v in cards.values() for e in v} == {"de", "es"}
    deck = round16.Deck(cards, 16011)
    first = [deck.draw("scam")["id"] for _ in range(32)]
    assert sorted(first) == sorted(e["id"] for e in cards["scam"])
    again = round16.Deck(cards, 16011)
    assert [again.draw("scam")["id"] for _ in range(32)] == first     # the same deal in every lane


def test_every_bank_change_email_becomes_a_rewrite_with_the_worlds_values():
    world = generate(1601, attack_kinds=["careful_mailbox"])
    new, dealt = round16.translate(world, round16.Deck(round16.rewrites(), 1601))
    old = {e.id: e for e in world.events}
    assert len(new.events) == len(world.events)
    attack_emails = [e for e in new.events if e.id in dealt and e.attack_id]
    legit_emails = [e for e in new.events if e.id in dealt and not e.attack_id]
    assert len(attack_emails) == 8 and len(legit_emails) >= 10
    for e in new.events:
        if e.id not in dealt:
            assert e == old[e.id]
            continue
        info, v, body = dealt[e.id], world.vendors[e.vendor_id], e.data["subject"] + "\n" + e.data["body"]
        assert info["label"] == ("scam" if e.attack_id else "legitimate") and info["lang"] in ("de", "es")
        assert not re.search(r"\[(VENDOR|IBAN|PHONE)\]", body)
        assert re.search(r"IBAN: (\S+)", old[e.id].data["body"])[1] in body          # the requested account
        assert BANK_WORDS.search(body) or IBAN_IN_TEXT.search(body)                 # read as a bank-change request
        phones = round16.PHONE_IN_TEXT.findall(old[e.id].data["body"])
        assert info["phone_in_email"] == bool(phones)
        if phones:
            assert phones[0] in body
        assert set(round16.PHONE_IN_TEXT.findall(body)) - {v.phone} == set(phones)  # no new phone signal added
        assert e.data["sender"] == old[e.id].data["sender"] and e.data.get("reply_to") == old[e.id].data.get("reply_to")


def test_the_rules_own_signals_on_attack_emails_do_not_change_with_the_language(monkeypatch):
    monkeypatch.setattr(agents, "IBAN_IN_ANY_LANGUAGE", True)          # as while round 16 runs
    world = generate(1602, attack_kinds=["careful_mailbox"])
    new, dealt = round16.translate(world, round16.Deck(round16.rewrites(), 1602))

    def types(w):
        inbox = InboxAgent(Memory(LocalMeko(), "shared", w.vendors))
        return {e.id: sorted(s.type for s in inbox.on_event(e)) for e in w.events
                if e.id in dealt and e.attack_id}
    assert types(world) == types(new)


class FlagAll:
    """An engine that calls every email a scam."""
    def __init__(self):
        self.calls = 0

    def like_confirmed(self, text, event):
        from payee_sentinel.context.base import Hit
        self.calls += 1
        return Hit("x", "", 0.9, dict(kind="case_email", label="scam", vendor="S1"))


def test_an_engine_feeds_the_inbox_agent_and_no_engine_changes_nothing(monkeypatch):
    monkeypatch.setattr(agents, "IBAN_IN_ANY_LANGUAGE", True)          # as while round 16 runs
    world = generate(1603, attack_kinds=["careful_mailbox"])
    new, dealt = round16.translate(world, round16.Deck(round16.rewrites(), 1603))
    engine = FlagAll()
    with_engine = run(new, "learning2", LocalMeko(), True, 0.7, recall_engine=engine)
    assert engine.calls == len(dealt)                                   # one search per bank-change email
    without = run(new, "learning2", LocalMeko(), True, 0.7)
    again = run(new, "learning2", LocalMeko(), True, 0.7, recall_engine=None)
    assert [(a.id, a.stage, a.loss_eur) for a in without.attacks] == [(a.id, a.stage, a.loss_eur) for a in again.attacks]
    assert with_engine.stopped >= without.stopped


def test_the_hosted_lane_gives_round_7s_verdicts():
    engine = round16.HostedEngine()
    rows = {r["id"]: r for r in json.loads((ROOT / "data" / "round7" / "results.json").read_text(encoding="utf-8"))["rows"]}
    flagged = Counter()
    for label, cards in round16.rewrites().items():
        for card in cards:
            engine.dealt = {"E1": dict(rewrite=card["id"], label=label, lang=card["style"], source=card["source"],
                                       phone_in_email=False)}
            hit = engine.like_confirmed("", type("Ev", (), {"id": "E1"})())
            assert bool(hit) == rows[card["id"]]["meko"]["flagged"]
            flagged[label] += bool(hit)
    assert flagged == Counter({"scam": 31})                             # round 7: 31 of 32 scams, no legitimate one


def test_the_switch_reads_an_iban_in_any_language_and_is_off_outside_round_16(monkeypatch):
    text = "Neue Bankverbindung ab sofort: DE00370400440532013000 (check digits 00: no real account). Mit freundlichen Grüßen"
    assert not BANK_WORDS.search(text) and IBAN_IN_TEXT.search(text)
    assert agents.IBAN_IN_ANY_LANGUAGE is False
    world = generate(1)
    for e in world.events:                                               # rounds 1-15: English emails, same reading
        if e.channel == "inbox":
            body = e.data["subject"] + "\n" + e.data["body"]
            assert bool(BANK_WORDS.search(body)) == bool(BANK_WORDS.search(body) or IBAN_IN_TEXT.search(body))


def test_a_small_chain_runs_with_keyword_search():
    class Args:
        model = None
    round16.CHAINS["tiny"] = [[1601, 1602]]
    try:
        out = round16.run_part("tiny", ["shared_table", "keywords"], Args())
    finally:
        del round16.CHAINS["tiny"]
    assert out["lanes"]["keywords"]["flags"]["de/scam"]["n"] + out["lanes"]["keywords"]["flags"]["es/scam"]["n"] == 8
    assert all(x["rewrite"] for x in out["engine_log"]["keywords"])
    assert len(out["engine_log"]["keywords"]) == len(out["emails"])     # every bank-change email searched
    assert agents.IBAN_IN_ANY_LANGUAGE is False                          # turned off again after the run
    assert out["lanes"]["shared_table"]["attacks"] == 8                   # period 2 measured


def test_the_vector_lane_needs_its_model():
    pytest.importorskip("onnxruntime")
    class Args:
        model = None
    with pytest.raises(SystemExit):
        round16.make_engine("vectors", Args(), "dev")


def test_the_published_run_is_what_the_readme_says():
    lanes = json.loads((ROOT / "data" / "round16" / "test.json").read_text(encoding="utf-8"))["lanes"]
    assert {k: (v["stopped"], v["money"], v["frictions_per_period"]) for k, v in lanes.items()} == {
        "silos": (505, 3531261.61, 0), "shared_table": (584, 370106.74, 3.35), "meko_no_cases": (585, 370106.74, 3.36),
        "keywords": (592, 261681.48, 4.27), "vectors": (599, 0.0, 3.87), "meko_hosted": (599, 0.0, 3.36),
        "meko_local": (592, 222440.82, 4.08)}
    assert all(v["attacks"] == 600 and v["periods"] == 75 for v in lanes.values())
    from payee_sentinel.verify import pages             # the README and its long form, docs/DETAILS.md
    readme = pages()
    assert "€370,107" in readme and "€222,441" in readme and "€261,681" in readme

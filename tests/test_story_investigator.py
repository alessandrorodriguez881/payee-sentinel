"""Since 14-dec the story has round 12's investigator in it. In week 2 Van Dijk Elektro really changes its bank details,
as it announced in October, and its first payment to the new account is doubtful for the rules (risk 3, one point under
the call-back). The investigator reads Meko's memory and the ledger before the money goes, and the payment's decision
trace keeps what it read: the memories, the SQL and its answer. These tests use a fake model, so they need no key."""
from datetime import datetime
from pathlib import Path

import pytest

from payee_sentinel.agents import STEP_UP_AT
from payee_sentinel.context.local import LocalMeko
from payee_sentinel.context.replay import Replayer
from payee_sentinel.ledger import SqliteLedger
from payee_sentinel.reader import Reader
from payee_sentinel.story import (CHAPTERS, CHAPTERS_BEFORE_15DEC, INVOICES, V003_NEW_IBAN, VENDORS, Story,
                                  _REAL_CHANGE)

ROOT = Path(__file__).resolve().parents[1]
NO_OBJECTION = dict(verdict="no_objection", reasons=[dict(
    text="The callback went to the number on file 60 days earlier.", cites=["L1", "V003-B2"])])
HOLD = dict(verdict="hold_for_person", reasons=[dict(text="A first payment to a new account.", cites=["L2"])])


class Fake(Reader):
    """A model that answers only the investigator, always the same, and keeps the case sheets it was given."""
    label = "a fake model"

    def __init__(self, answer):
        super().__init__(None, "fake-model")
        self.answer, self.sheets = answer, []

    def _ask(self, system, user, schema, conversation_id, name):
        if not name.startswith("investigator"):
            return None, {}, "not in this test"
        self.sheets.append(user)
        return self.answer, dict(model="fake-model", input_tokens=1000, output_tokens=100), ""


def _run(reader=None) -> Story:
    story = Story(LocalMeko, reader=reader)
    for ch in CHAPTERS:
        story.advance()
        if ch.key == "audit":
            story.promote("V001")
    return story


def _van_dijk(story: Story) -> dict:
    return next(d for d in story.lanes["learning2"].log if d["agent"] == "payments" and d["vendor_id"] == "V003"
                and d["at"].day == 26)


@pytest.fixture(scope="module")
def released():
    reader = Fake(NO_OBJECTION)
    return _run(reader), reader


def test_a_new_run_has_it_and_older_recordings_replay_without_it():
    assert Story().recording_flags()["investigator"] is True and Story().chapters is CHAPTERS
    replay = Replayer(ROOT / "recordings" / "real-meko-2026-12-10-0df69c53.json")
    assert not replay.investigator
    old = Story(lambda: replay, run_id=replay.run_id)
    assert not old.investigator and old.chapters is CHAPTERS_BEFORE_15DEC


def test_the_real_change_looks_like_one_and_is_applied_in_both_lanes():
    email, request, callback = _REAL_CHANGE
    v = VENDORS["V003"]
    assert email.data["sender"] == v.email and "8 October" in email.data["body"] and V003_NEW_IBAN in email.data["body"]
    assert (request.data["device"], request.data["country"], request.data["holder"]) == (v.devices[0], "NL", v.name)
    assert (callback.data["phone"], callback.data["phone_source"]) == (v.phone, "policy")
    story = _run()
    for lane in story.lanes.values():
        assert lane.current["V003"] == V003_NEW_IBAN
        assert {s.type for s in lane.mem.written if s.vendor_id == "V003" and s.agent == "inbox"} <= {
            "email.bank_change_request"}               # no urgency, no phone, its own domain, no known scam's words
    assert story.summary()["siloed"]["lost"] == 85250 and story.summary()["learning2"]["lost"] == 0


def test_without_a_model_the_doubtful_payment_is_released_by_the_rules_and_says_so():
    story = _run()
    d = _van_dijk(story)
    assert d["outcome"] == "allow" and d["risk"] == STEP_UP_AT - 1 and "no model to ask" in d["rule"]
    assert d["investigator"]["verdict"] == "not asked" and "ledger" not in d
    run2 = next(out for ch, out in story.done if ch.key == "run2")["learning2"]
    assert any("doubtful payment" in line for st in run2.steps for line in st.lines)


def test_the_investigator_reads_the_ledger_and_its_trace_keeps_the_sql(released):
    story, reader = released
    assert len(reader.sheets) == 1                     # only the doubtful payment is asked about
    sheet = reader.sheets[0]
    ledger = sheet.split("The company's ledger (its Postgres database), read for this payment:\n", 1)[1]
    assert ledger.startswith(f"L1 phone number on file on 2026-09-27, 60 days before this run: {VENDORS['V003'].phone}")
    d = _van_dijk(story)
    applied = next(x for x in story.lanes["learning2"].log if x["vendor_id"] == "V003" and x["what"] ==
                   "bank change applied")
    assert f"L2 bank-change request V003-B1 of 2026-11-23 10:24 via portal: new account {V003_NEW_IBAN}; applied " \
           f"on 2026-11-23 14:30, decision trace {applied['trace_id']}" in ledger
    assert "L3 payment of invoice VDE-88214 in the run of 2026-11-19 08:00: 12,480.00 EUR" in ledger
    assert d["outcome"] == "allow" and d["investigator"]["verdict"] == "no_objection"
    assert d["investigator"]["reasons"] == NO_OBJECTION["reasons"] and len(d["investigator"]["memory_ids"]) == 5
    assert [q["rows"] for q in d["ledger"]] == [1, 1, 1] and all(q["sql"].startswith("SELECT") for q in d["ledger"])
    assert d["ledger_db"] == SqliteLedger.kind
    # the same reading is in the conversation turn the store keeps: Meko's decision trace
    turn = next(m for c in story.lanes["learning2"].store.conversations.values() for m in c["messages"]
                if m["metadata"].get("investigator"))
    assert turn["metadata"]["ledger"] == d["ledger"] and turn["metadata"]["investigator"]["verdict"] == "no_objection"
    assert any("read the ledger" in step for step in turn["plan"])


def test_a_hold_costs_one_call_and_no_money():
    story = _run(Fake(HOLD))
    d = _van_dijk(story)
    assert d["outcome"] == "hold" and "investigator asks" in d["rule"]
    paid = {p["invoice"]: p["decision"] for p in story.lanes["learning2"].payments}
    assert paid["VDE-88301"] == "hold"
    assert story.summary()["siloed"]["lost"] == 85250 and story.summary()["learning2"]["lost"] == 0
    held = story.ledger.table("payments")
    assert next(p for p in held if p["invoice_no"] == "VDE-88301")["decision"] == "hold"


def test_only_the_doubtful_payment_is_asked_about(released):
    story, reader = released
    asked = [d for d in story.lanes["learning2"].log if d.get("investigator")]
    assert [(d["vendor_id"], d["at"]) for d in asked] == [("V003", datetime(2026, 11, 26, 8, 0))]
    assert sum(len(v) for v in INVOICES.values()) == len([d for d in story.lanes["learning2"].log
                                                          if d["agent"] == "payments"])
    assert not any(d.get("investigator") for d in story.lanes["siloed"].log)     # silos have no investigator


def test_the_ledger_answers_the_case_records_on_sqlite():
    ledger = SqliteLedger("t")
    ledger.setup({"V003": VENDORS["V003"]}, since=datetime(2026, 7, 19))
    lines, queries = ledger.case_records("V003", datetime(2026, 11, 26, 8))
    assert lines == [f"L1 phone number on file on 2026-09-27, 60 days before this run: {VENDORS['V003'].phone} "
                     f"(on file since 2026-07-19, onboarding)", "L2 no earlier payment in the ledger"]
    assert [q.rows for q in queries] == [1, 0, 0] and queries == ledger.queries[-3:]


def test_the_run_recorded_on_hosted_meko_on_14_dec_replays_with_its_reading():
    """Kept apart from the recordings the demo opens on (`recordings/investigator/`): its week-1 search was already
    strong, so it does not show the self-learning loop's low → high that the 10 Dec run shows."""
    import json
    from payee_sentinel.reader import ReplayReader
    path = ROOT / "recordings" / "investigator" / "real-meko-2026-12-14-8b5db54b.json"
    replay = Replayer(path)
    assert replay.investigator and replay.run_filter
    story = Story(lambda: replay, run_id=replay.run_id, make_ledger=SqliteLedger,
                  reader=ReplayReader.from_recording(path))
    for ch in list(story.chapters):
        story.advance()
        if ch.key == "audit":
            story.promote("V001")
    assert replay.tape["pos"] == len(replay.tape["entries"])
    assert story.summary()["siloed"]["lost"] == 85250 and story.summary()["learning2"]["lost"] == 0
    d = _van_dijk(story)
    assert d["outcome"] == "allow" and d["investigator"]["verdict"] == "no_objection"
    assert d["investigator"]["model"] == "openai/gpt-oss-120b" and len(d["ledger"]) == 3
    assert any("L1" in r["cites"] for r in d["investigator"]["reasons"])      # it cites the ledger's phone number
    amp = json.loads((path.parent / "ledger" / path.name).read_text(encoding="utf-8"))
    assert amp["live_run_on_postgres"] and amp["server"].startswith("PostgreSQL")
    assert [(q.sql, q.rows) for q in story.ledger.queries] == [(q["sql"], q["rows"]) for q in amp["queries"]]

"""Round 12's investigator (`payee_sentinel/investigator.py`): a model that reads the doubtful payments and may only
ask a person to look. These tests use a fake model, so they need no key: the guardrails are code, and they hold
whatever the model says."""
from datetime import datetime, timedelta
import importlib.util
from pathlib import Path

import pytest

from payee_sentinel import evaluate
from payee_sentinel.agents import LOOKBACK, STEP_UP_AT, Action
from payee_sentinel.investigator import Investigator, records_sheet
from payee_sentinel.scenario import Event

RUN = datetime(2026, 11, 5, 8, 0)
ROOT = Path(__file__).resolve().parents[1]


class Fake:
    """A model that gives the same answer to every question (or none), and counts the questions."""

    def __init__(self, answer):
        self.answer, self.asked = answer, []

    def _ask(self, system, user, schema, conversation_id, name):
        self.asked.append(user)
        answer = self.answer(user) if callable(self.answer) else self.answer
        return answer, dict(input_tokens=1000, output_tokens=100), "" if answer else "no answer"


def _callback_id(sheet: str) -> str:
    """The callback's record id, or the first record's when the callback is older than the records shown."""
    lines = sheet.split("Records of the last 30 days:\n", 1)[1].splitlines()
    return next((x for x in lines if " callback about the bank change" in x), lines[0]).split(" ", 1)[0]


def _hold(sheet: str) -> dict:
    return dict(verdict="hold_for_person", reasons=[dict(text="Nobody called the supplier back.",
                                                         cites=[_callback_id(sheet)])])


def test_only_releases_one_point_under_the_step_up_after_a_recent_change():
    recent, old = RUN - timedelta(days=5), RUN - LOOKBACK - timedelta(days=1)
    doubtful = Investigator.doubtful
    assert doubtful(STEP_UP_AT - 1, None, recent, RUN)
    assert not doubtful(STEP_UP_AT - 1, Action(RUN, "payments", "step_up", "V1", 4, [], "I1"), recent, RUN)
    assert not doubtful(STEP_UP_AT - 1, Action(RUN, "payments", "hold", "V1", 9, [], "I1"), recent, RUN)
    assert not doubtful(STEP_UP_AT - 1, None, None, RUN)                    # no bank change
    assert not doubtful(STEP_UP_AT - 1, None, old, RUN)                     # a change before the look-back
    assert not doubtful(STEP_UP_AT - 2, None, recent, RUN)                  # other risks: the rules decide alone


def _event(i, at, kind, **data):
    return Event(f"E{i:05d}", at, "vendor_master" if kind in ("callback", "bank_change_request") else "portal",
                 kind, "V001", data)


def test_records_are_written_in_words_and_logins_are_grouped():
    events = [_event(1, RUN - timedelta(days=9), "login", device="dev-a", country="DE", success=True),
              _event(2, RUN - timedelta(days=8), "login", device="dev-a", country="DE", success=True),
              _event(3, RUN - timedelta(days=4), "bank_change_request", via="email", new_iban="DE00 1", holder="X"),
              _event(4, RUN - timedelta(days=4, hours=-3), "callback", phone=None, phone_source="none",
                     result="skipped"),
              _event(5, RUN - timedelta(days=60), "login", device="dev-b", country="DE", success=True)]
    lines = records_sheet(events, RUN, {"E00003": "match"})
    assert len(lines) == 3                                                 # the old login is out of the window
    assert "2 such logins" in lines[0]
    assert "Verification of Payee: match" in lines[1]
    assert lines[2].endswith("no call was made (skipped)")


@pytest.fixture(scope="module")
def chain():
    """The development chain 1-4 with the rules alone: Meko's lane, learning v2, best practices."""
    return evaluate.run_chain([1, 2, 3, 4], "learning2", True, 0.7)


def _totals(runs):
    return [(r.seed, r.loss, r.fp_holds, r.fp_step_ups, sum(a.stopped for a in r.attacks)) for r in runs]


def test_a_model_that_never_objects_changes_nothing(chain):
    fake = Fake(dict(verdict="no_objection", reasons=[]))
    runs = evaluate.run_chain([1, 2, 3, 4], "learning2", True, 0.7, investigator=Investigator(fake))
    assert fake.asked                                                      # it was asked, and it changed nothing
    assert _totals(runs) == _totals(chain)


def test_with_no_answer_the_rules_decide(chain):
    fake = Fake(None)                                                      # no key, a rate limit, an error
    runs = evaluate.run_chain([1, 2, 3, 4], "learning2", True, 0.7, investigator=Investigator(fake))
    assert fake.asked and _totals(runs) == _totals(chain)
    assert all(x["verdict"] is None and not x["held"] for r in runs for x in r.investigator)


def test_it_can_only_add_holds_for_a_person(chain):
    inv = Investigator(Fake(_hold))                                        # holds everything it is asked about
    runs = evaluate.run_chain([1, 2, 3, 4], "learning2", True, 0.7, investigator=inv)
    asked = [x for r in runs for x in r.investigator]
    assert asked and all(x["held"] for x in asked)
    for before, after in zip(chain, runs):
        assert after.loss <= before.loss
        assert sum(a.stopped for a in after.attacks) >= sum(a.stopped for a in before.attacks)
        assert after.fp_step_ups == before.fp_step_ups                     # no step-up lowered or raised
        assert after.fp_holds == before.fp_holds + sum(not x["attacker"] for x in after.investigator)


def test_a_reason_must_cite_what_it_was_given_and_invent_no_number():
    inv = Investigator(None)
    sheet = "Payment of 1,250.00 EUR on 2026-11-05.\nE00004 2026-11-01 10:00 callback about the bank change: no call"
    labels = {"E00004": "record", "M1": "mem-uuid"}

    def ask(*reasons, verdict="hold_for_person"):
        inv.reader = Fake(dict(verdict=verdict, reasons=list(reasons)))
        return inv.review(sheet, labels)

    r = ask(dict(text="No call on 1 Nov, for 1,250 EUR.", cites=["E00004"]))
    assert r.holds and r.reasons[0]["cites"] == ["E00004"]                 # 1 Nov and 1,250 are in the sheet
    r = ask(dict(text="No call was made.", cites=["E99999"]))
    assert not r.holds and "does not hold" in r.dropped[0][1]               # an id it was not given
    r = ask(dict(text="No call was made.", cites=[]))
    assert not r.holds and r.dropped[0][1] == "cites nothing it was given"
    r = ask(dict(text="It is 48,000 EUR, far too much.", cites=["E00004"]))
    assert not r.holds and "numbers" in r.dropped[0][1]                     # a number the sheet does not hold
    r = ask(dict(text="M1 and E00004 say so.", cites=["m1", "E00004"]))
    assert r.holds and r.reasons[0]["cites"] == ["M1", "E00004"]           # labels are names: their digits are fine
    r = ask(*[dict(text=f"Reason {k}.", cites=["E00004"]) for k in "abcd"])
    assert len(r.reasons) == 3                                             # at most three reasons are read


def test_the_saved_answers_replay_without_a_key(tmp_path):
    spec = importlib.util.spec_from_file_location("round12", ROOT / "scripts" / "round12.py")
    round12 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(round12)
    saved = round12.SavedAnswers(tmp_path / "answers.json")
    with pytest.raises(round12.Missing):                                   # nothing saved and no model: stop
        saved._ask("system", "sheet", {}, None, "investigator: doubtful payment")
    saved.answers[round12._key("system", "sheet")] = dict(data=dict(verdict="no_objection", reasons=[]),
                                                             usage={}, note="")
    assert saved._ask("system", "sheet", {}, None, "x")[0]["verdict"] == "no_objection"


def test_what_is_published_hides_the_simulators_random_contacts():
    """The simulator's IBANs, phones and domains are random, so they could belong to someone: the saved sheets and
    answers number each IBAN and phone and end each domain in `.example`; `.test` addresses are reserved already."""
    import random
    from payee_sentinel.scenario import _lookalike, _make_vendors, _phone, make_iban
    spec = importlib.util.spec_from_file_location("round12", ROOT / "scripts" / "round12.py")
    round12 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(round12)
    rng = random.Random(12)
    for v in _make_vendors(rng, 12).values():
        mule, other = make_iban(rng, "LT"), _phone(rng, v.phone.split()[0])
        fake = _lookalike(rng, v.domain)
        text = (f"invoice of {v.name} ({v.domain}) to {v.iban}, sender {v.email}; new iban {mule}, reply to "
                f"accounts" + f"@{fake}, call {other}, not {v.phone}; again {v.iban} and {other}; finance.x@mail.test")
        names = {}
        out = round12.public(text, names)
        assert not [x for x in (v.iban, mule, other, v.phone) if x in out], out
        assert out.count(f"[IBAN 1, {v.country}]") == 2 and "[IBAN 2, LT]" in out and out.count("[phone 1, ") == 2
        assert f"({v.domain}.example)" in out and f"{v.email}.example;" in out and f"@{fake}.example," in out
        assert "finance.x@mail.test" in out and round12.public(out) == out
        assert round12.public(f"pay to {mule}", names) == "pay to [IBAN 2, LT]"       # an answer shares the sheet's numbers
        narrow = other.replace(" ", "\u202f")                                     # as the model wrote one on 24 Dec
        assert round12.public(f"called {narrow}", names) == f"called {names[other]}"   # the same phone, the same number
    for f in (ROOT / "data" / "round12").glob("*.json"):
        text = f.read_text(encoding="utf-8")
        assert round12.public(text) == text, f.name                                 # nothing left to hide

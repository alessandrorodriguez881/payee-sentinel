"""A person's approval of a payment, bound to the exact payment it approves (`payee_sentinel/approvals.py`, added on
2026-12-15), and the demo's step at «Two weeks later»: Nordwind's payment changed after its approval."""
from dataclasses import replace
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from payee_sentinel.approvals import Payment, approve, approved, bank_file, cents, currency_code, normal_iban
from payee_sentinel.context.local import LocalMeko
from payee_sentinel.context.replay import Replayer, latest_recording
from payee_sentinel.ledger import SqliteLedger
from payee_sentinel.reader import ReplayReader
from payee_sentinel.signing import private_key, public_key
from payee_sentinel.story import APPROVER, APPROVER_KEYS, BUYER, BUYER2, CREW, FORGER, VENDORS, Story

APP = str(Path(__file__).resolve().parents[1] / "app.py")
AT = datetime(2026, 11, 19, 8, 15)
IBAN = VENDORS["V001"].iban                          # Nordwind's own account (invented: its bank code is no bank's)
CREW_IBAN = CREW["V001"]["iban"]                     # the account the crew asked for in the Nordwind case
NORDWIND = Payment(BUYER, VENDORS["V001"].name, IBAN, 48300.00, "EUR", "NW-2026-1187")
BLOCKED = "the signature no longer matches, so the payment stays out of the bank file and goes back to a person."


def _spaced(iban: str) -> str:
    return " ".join(iban[i:i + 4] for i in range(0, len(iban), 4))


def _approval(signer: str = APPROVER) -> dict:
    """Nordwind's payment approved in the name of Hallberg's head of accounts payable, signed with `signer`'s key."""
    return approve(NORDWIND, APPROVER, AT, private_key(signer))


def test_the_exact_approval_verifies_and_signs_these_fields_only():
    a = _approval()
    assert approved(a, NORDWIND, APPROVER_KEYS)
    assert {k: v for k, v in a.items() if k != "signature"} == dict(
        kind="payment_approval", company=BUYER, vendor=VENDORS["V001"].name, iban=IBAN, amount_cents=4830000,
        currency="EUR", approver=APPROVER, at="2026-11-19T08:15:00")


def test_an_iban_changed_after_the_approval_fails():
    a = _approval()
    last = "1" if IBAN[-1] != "1" else "2"
    for iban in (CREW_IBAN, VENDORS["V002"].iban, IBAN[:-1] + last, IBAN.replace("0", "O", 1)):
        assert not approved(a, replace(NORDWIND, iban=iban), APPROVER_KEYS)


def test_an_amount_changed_by_one_cent_fails():
    a = _approval()
    for amount in (48300.01, 48299.99, "48300.01", Decimal("48299.99")):
        assert not approved(a, replace(NORDWIND, amount=amount), APPROVER_KEYS)
    for amount in (48300, "48300.00", Decimal("48300.000"), 48300.0):     # the same amount, written another way
        assert approved(a, replace(NORDWIND, amount=amount), APPROVER_KEYS)


def test_a_vendor_changed_after_the_approval_fails():
    a = _approval()
    for vendor in ("Nordwind Logistik AG", "Nordwind Logistik GmbH ", "nordwind logistik gmbh", VENDORS["V002"].name):
        assert not approved(a, replace(NORDWIND, vendor=vendor), APPROVER_KEYS)


def test_the_currency_the_company_the_approver_and_the_time_are_bound_too():
    a = _approval()
    assert not approved(a, replace(NORDWIND, currency="GBP"), APPROVER_KEYS)
    assert not approved(a, replace(NORDWIND, company=BUYER2), APPROVER_KEYS)
    assert not approved(dict(a, at="2026-11-19T08:16:00"), NORDWIND, APPROVER_KEYS)
    other = f"{BUYER}, another approver"
    assert not approved(dict(a, approver=other), NORDWIND, {**APPROVER_KEYS, other: public_key(other)})
    assert approved(a, replace(NORDWIND, currency=" eur"), APPROVER_KEYS)    # the same currency, written loosely


def test_a_signature_by_another_member_s_key_fails():
    for signer in (BUYER, BUYER2, FORGER, f"{BUYER2}, head of accounts payable"):
        assert not approved(_approval(signer), NORDWIND, APPROVER_KEYS)
    a = _approval()
    assert not approved(a, NORDWIND, {APPROVER: public_key(BUYER2)})     # a register holding another member's key
    assert not approved(a, NORDWIND, {})                                # an approver the company never registered
    someone = approve(NORDWIND, "someone else", AT, private_key("someone else"))
    assert not approved(someone, NORDWIND, APPROVER_KEYS)               # a valid signature, by no registered approver
    for broken in (None, {}, dict(a, signature=""), dict(a, signature="zz"), dict(a, signature=12),
                   {k: v for k, v in a.items() if k != "approver"}):
        assert not approved(broken, NORDWIND, APPROVER_KEYS)


def test_an_iban_with_spaces_or_in_lower_case_still_verifies():
    a = _approval()
    for written in (_spaced(IBAN), _spaced(IBAN).lower(), IBAN.lower(), f" {IBAN} "):
        assert approved(a, replace(NORDWIND, iban=written), APPROVER_KEYS)
    assert approve(replace(NORDWIND, iban=_spaced(IBAN).lower()), APPROVER, AT, private_key(APPROVER)) == a


def test_normalising_never_lets_a_different_iban_or_amount_pass():
    assert normal_iban(_spaced(IBAN).lower()) == IBAN
    lookalikes = (IBAN.replace("E", "Е", 1),          # a Cyrillic Е for the Latin E
                  IBAN.replace("4", "٤", 1),          # an Arabic-Indic four
                  "Ｄ" + IBAN[1:],                     # a full-width Ｄ
                  IBAN[:4] + "ı" + IBAN[5:],          # a dotless ı, which upper() would turn into I
                  "-".join(_spaced(IBAN).split()),         # dashes are not spaces
                  IBAN[:12], "", None)
    for bad in lookalikes:
        with pytest.raises(ValueError):
            normal_iban(bad)
        assert not approved(_approval(), replace(NORDWIND, iban=bad), APPROVER_KEYS)
    assert cents(48300.0) == cents("48300.00") == cents(Decimal("48300.000")) == cents(48300) == 4830000
    assert cents(7915.4) == 791540
    for bad in (0.1 + 0.2, "48300.004", 48300.005, True, 0, -48300, "NaN", "Infinity", "1e13", "48,300", None, [1]):
        with pytest.raises(ValueError):
            cents(bad)
    assert not approved(_approval(), replace(NORDWIND, amount="48300.004"), APPROVER_KEYS)   # never rounded
    assert currency_code(" eur ") == "EUR"
    for bad in ("EURO", "€", "E1R", "", None, "ЕUR"):
        with pytest.raises(ValueError):
            currency_code(bad)


def test_the_bank_file_takes_a_payment_that_needed_a_person_only_with_its_approval():
    kessler = Payment(BUYER, VENDORS["V006"].name, VENDORS["V006"].iban, 9340.0, "EUR", "KA-1043")
    a, swapped = _approval(), replace(NORDWIND, iban=CREW_IBAN)
    assert bank_file([kessler], [NORDWIND], {NORDWIND.ref: a}, APPROVER_KEYS) == ([kessler, NORDWIND], [])
    assert bank_file([kessler], [swapped], {NORDWIND.ref: a}, APPROVER_KEYS) == ([kessler], [swapped])
    assert bank_file([], [NORDWIND], {}, APPROVER_KEYS) == ([], [NORDWIND])          # no approval: back to a person
    # one approval, one payment: a copy goes back to a person, even filed under another invoice with the signature
    # spelt in capitals
    copy = replace(NORDWIND, ref="NW-2026-1187-copy")
    assert bank_file([], [NORDWIND, NORDWIND], {NORDWIND.ref: a}, APPROVER_KEYS) == ([NORDWIND], [NORDWIND])
    filed = {NORDWIND.ref: a, copy.ref: dict(a, signature=a["signature"].upper())}
    assert bank_file([], [NORDWIND, copy], filed, APPROVER_KEYS) == ([NORDWIND], [copy])


def _until(story: Story, key: str) -> Story:
    """The story up to the chapter `key`, with the pattern promoted after the audit, as in the recorded runs."""
    while not story.done or story.done[-1][0].key != key:
        ch = story.next_chapter
        story.advance()
        if ch.key == "audit":
            story.promote("V001")
    return story


def test_the_demo_step_says_who_approved_what_and_changes_nothing_else():
    s = _until(Story(LocalMeko), "summary")
    lane = s.lanes["learning2"]
    payments, summary = [dict(p) for p in lane.payments], s.summary()
    head = (f"Hallberg's head of accounts payable approved €48,300 to Nordwind Logistik GmbH, IBAN {_spaced(IBAN)}, "
            "on Thu 19 Nov at 08:15, and signed the approval. ")
    iban = s.change_after_approval("iban")
    assert iban["line"] == (head + f"The IBAN in the payment instruction was then changed to {_spaced(CREW_IBAN)}, "
                                   f"the account the crew asked for on Tue 17 Nov: {BLOCKED}")
    amount = s.change_after_approval("amount")
    assert amount["line"] == (head + "The amount in the payment instruction was then changed by one cent, to "
                                     f"€48,300.01: {BLOCKED}")
    for r in (iban, amount):
        assert r["as_approved_in_file"] and r["back_to_person"]
        assert approved(r["approval"], r["approved"], APPROVER_KEYS)
        assert not approved(r["approval"], r["changed"], APPROVER_KEYS)
    # nothing else moves: the same payments, the same money, and no call to the store (`summary` counts them)
    assert [dict(p) for p in lane.payments] == payments and s.summary() == summary
    assert summary["siloed"]["lost"] == 85250 and summary["learning2"]["lost"] == 0
    with pytest.raises(ValueError):
        s.change_after_approval("vendor")


def test_in_the_replay_of_the_recorded_run_the_step_calls_nothing_and_the_replay_goes_on():
    path = latest_recording()
    replay = Replayer(path)
    s = _until(Story(lambda: replay, run_id=replay.run_id, make_ledger=SqliteLedger,
                     reader=ReplayReader.from_recording(path)), "summary")
    at = replay.pos
    assert s.change_after_approval("iban")["back_to_person"] and s.change_after_approval("amount")["back_to_person"]
    assert replay.pos == at                              # nothing asked of Meko: the recording holds no such call
    while s.next_chapter:
        s.advance()
    assert replay.pos == len(replay.entries)             # and the rest of the run replays as it was recorded


def _button(at, starts):
    return next(b for b in at.button if b.label.startswith(starts))


def test_the_public_demo_keeps_the_changed_payment_out_and_nothing_else_moves(monkeypatch):
    """The public demo (the replay of the run recorded on real Meko), at «Two weeks later»: each button says who
    approved what, what changed and that the payment stays out of the bank file. The rest of the page, €85,250 and €0
    included, stays as it was, Meko is not called, and the replay goes on to its end."""
    for key in ("MEKO_API_KEY", "MEKO_API_KEY_2", "ANTHROPIC_API_KEY", "GROQ_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr("payee_sentinel.context.load_env", lambda *a, **k: None)
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert next(r for r in at.radio if r.label == "Which run to watch").value == "Replay of a recorded run"
    _button(at, "Start on Monday morning").click()
    at.run()
    for _ in range(3):                                   # Tuesday, payment run, audit
        _button(at, "Next:").click()
        at.run()
    _button(at, "Promote to collective memory").click()  # as the person did in the recorded run
    at.run()
    while at.subheader[0].value != "Two weeks later":
        _button(at, "Next:").click()
        at.run()
        assert not at.exception
    page = lambda: ([m.value for m in at.markdown], [(m.label, m.value) for m in at.metric])  # noqa: E731
    before = page()
    assert sorted(value for label, value in before[1] if label == "Sent to the attackers") == ["€0", "€85,250"]
    replay = at.session_state["story"].lanes["learning2"].store
    pos = replay.pos
    at.button(key="after_approval_iban").click().run()
    assert not at.exception
    said = [s.value for s in at.success if "head of accounts payable approved €48,300" in s.value]
    assert len(said) == 1 and f"changed to {_spaced(CREW_IBAN)}" in said[0] and said[0].endswith(BLOCKED)
    assert any("Unchanged, the same approval verifies and the payment goes into the bank file." in c.value
               for c in at.caption)
    assert page() == before and replay.pos == pos        # nothing else on the page moved, and Meko was not called
    at.button(key="after_approval_amount").click().run()
    assert any(f"changed by one cent, to €48,300.01: {BLOCKED}" in s.value for s in at.success)
    assert page() == before and replay.pos == pos
    while (b := next((b for b in at.button if b.label.startswith("Next:")), None)) and not b.disabled:
        b.click()
        at.run()
        assert not at.exception and not any("Press Start again." in e.value for e in at.error)
    assert at.subheader[0].value == "What the consortium shares"    # the replay went on to its end

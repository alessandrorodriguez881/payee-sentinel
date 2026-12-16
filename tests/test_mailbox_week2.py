"""Week 2 from Bergmann's own mailbox (since 16-dec; docs/HYPOTHESES.md, "Week 2 from the supplier's own mailbox").

After week 1's block the crew writes in German from Bergmann's real address, to a German mule account, and leaves
Hallberg's portal alone: no signal type of week 1's approved pattern shows up. With the same rules, a shared memory that
does not recall by meaning (what a shared table that learns holds, round 19) releases the €31,750 at risk 3 (H70).
Recalling the email as the Nordwind scam adds 3 points: the payment run steps it up to a call on the number on file 60
days ago, which reaches the real Bergmann. Offline, the simulator finds the Nordwind case by shared words; on real Meko
it is a search by meaning (H69, checked on the recording)."""
from datetime import datetime

from payee_sentinel.agents import STEP_UP_AT
from payee_sentinel.story import CHAPTERS, CHAPTERS_BEFORE_16DEC, MAILBOX_CREW, VENDORS, Story


def _run(**kw) -> Story:
    story = Story(**kw)
    while story.next_chapter is not None:
        chapter = story.next_chapter
        story.advance()
        if chapter.key == "audit":
            story.promote("V001")
    return story


def _payments(story: Story, mode: str) -> list[tuple[str, bool, float]]:
    return [(p["decision"], p["to_attacker"], p["amount"]) for p in story.lanes[mode].payments
            if p["vendor"] == VENDORS["V002"].name]


def test_week2_comes_from_the_real_mailbox_with_no_portal_step():
    tue2 = next(c for c in CHAPTERS if c.key == "tue2")
    email, request, confirm = tue2.events
    assert email.data["sender"] == VENDORS["V002"].email and email.data["reply_to"] is None
    assert "Lieferantenportal" not in email.data["body"] and "IBAN: " + MAILBOX_CREW["V002"]["iban"] in email.data["body"]
    assert request.data["via"] == "email" and request.data["device"] is None
    assert MAILBOX_CREW["V002"]["iban"].startswith("DE") and request.data["holder"] == VENDORS["V002"].name
    assert confirm.data["phone"] is None and confirm.data["phone_source"] == "none" and confirm.data["channel"] == "email"
    assert not [e for c in CHAPTERS for e in c.events if e.vendor_id == "V002" and e.channel == "portal"]
    # recordings made before 16-dec replay week 2 as it ran then, with the takeover of Bergmann's portal account
    assert [e for c in CHAPTERS_BEFORE_16DEC for e in c.events if e.vendor_id == "V002" and e.channel == "portal"]


def test_without_recall_by_meaning_the_money_goes():           # H70
    story = _run(recall=False)
    assert _payments(story, "learning2") == [("paid", True, 31750.0)]
    assert _payments(story, "siloed") == [("paid", True, 31750.0)]
    released = [d for d in story.lanes["learning2"].log
                if d["vendor_id"] == "V002" and d["agent"] == "payments"]
    assert [d["risk"] for d in released] == [STEP_UP_AT - 1]       # 3: one point under the call-back
    assert {m: round(s["lost"]) for m, s in story.summary().items()} == {"siloed": 85250, "learning2": 31750}
    assert not story.lanes["learning2"].mem.frozen("V002")          # week 1's approved pattern does not match


def test_recalled_as_the_nordwind_scam_the_payment_waits_for_the_call():
    story = _run()
    meko = story.lanes["learning2"]
    recalled = [s for s in meko.agents["inbox"].emitted
                if s.vendor_id == "V002" and s.type == "memory.like_confirmed_scam"]
    assert len(recalled) == 1 and "Nordwind Logistik GmbH case" in recalled[0].detail
    assert _payments(story, "learning2") == [("step_up", False, 31750.0)]
    first = meko.decisions["V002"]
    assert (first["agent"], first["at"], first["risk"]) == ("payments", datetime(2026, 11, 26, 8, 0), 6)
    assert first["reasons"][0] == "memory.like_confirmed_scam"
    assert meko.confirmed["V002"] == datetime(2026, 11, 26, 8, 50)    # the call to the number on file 60 days ago
    assert meko.current["V002"] == VENDORS["V002"].iban and meko.mem.frozen("V002")
    assert {m: round(s["lost"]) for m, s in story.summary().items()} == {"siloed": 85250, "learning2": 0}
    run2 = next(out for ch, out in story.done if ch.key == "run2")["learning2"]
    assert "We never asked to change our bank details." in " ".join(run2.steps[-1].lines)
    tue2 = next(out for ch, out in story.done if ch.key == "tue2")["learning2"]
    assert tue2.headline.startswith("Change applied, but the inbox agent found the email reads like the confirmed scam")


def test_recording_flag_round_trip():
    story = Story()
    assert story.recording_flags()["mailbox_week2"] is True
    assert Story(mailbox_week2=False).chapters == CHAPTERS_BEFORE_16DEC

"""The demo's page for the visitor's own email («Try to fool it», first part, only with the demo's own Meko key):
nothing here reaches Meko (`tests/test_live.py`'s made-up account)."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from payee_sentinel import live, own_email
import scenes
from tests.test_live import KEY, cloud  # noqa: F401 - the fixture

APP = str(Path(__file__).resolve().parents[1] / "app.py")
CALM = "We have changed banks. Please pay all our invoices to the account below from now on. Thank you."


def _page(monkeypatch, on=True):
    if on:
        monkeypatch.setenv("MEKO_PLAY_KEY", KEY["MEKO_PLAY_KEY"])
    else:
        monkeypatch.delenv("MEKO_PLAY_KEY", raising=False)
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert not at.exception
    return at


def _send(at, body, subject=""):
    at.text_input(key="own_subject").set_value(subject)
    at.text_area(key="own_body").set_value(body)
    at.button(key="own_send").click().run()
    assert not at.exception
    return "\n".join(m.value for m in at.markdown)


def _drawn(at) -> str:
    """The email Meko recognised beside the confirmed scam, as the page draws them (`case_file`); nothing otherwise."""
    return next((h.proto.body for h in at.get("html") if 'class="cf"' in h.proto.body), "")


def test_without_the_demos_key_the_tab_is_as_it_was(monkeypatch, cloud):  # noqa: F811
    at = _page(monkeypatch, on=False)
    assert not [t for t in at.text_area if t.key == "own_body"] and not cloud.made
    said = "\n".join(m.value for m in at.markdown)
    assert "The thief writes from the supplier's own mailbox" in said
    assert "Write an email, in any language" not in said


def test_meko_answers_the_visitors_own_email(monkeypatch, cloud):  # noqa: F811
    cloud.kw.update(hits=[("S3", 0.71), ("L2", 0.64)])
    at = _page(monkeypatch)
    assert not cloud.made                                         # opening the page asks Meko nothing
    # with the key, the first screen's last step leads there
    assert scenes.opening_data(own=True)["total"]["retold"]["text"].endswith("Write your own next: real Meko answers.")
    assert "real Meko answers" not in scenes.opening_data()["total"]["retold"]["text"]
    said = _send(at, "Our phones are down, so do not ring +49 171 3920041. **Pay** us here: "
                     "ES91 2100 0418 4502 0005 1332.",
                 "Our <b>phones</b>")
    fake = cloud.made[0]
    assert len(fake.searched) == 1 and "392004" not in fake.searched[0] and "ES91" not in fake.searched[0]
    drawn = _drawn(at)
    assert "Meko recognises it." in drawn and "case S3" in drawn and "<b>0.71</b>" in drawn and "€201,424.02" in said
    assert "Our &lt;b&gt;phones&lt;/b&gt;" in drawn and "<b>phones" not in drawn      # what a visitor writes is only text
    shown = [t.value for t in at.text]
    assert any(t.startswith("Subject: Our <b>phones</b>\n\n") and "**Pay** us here" in t for t in shown)
    assert any(t.startswith("Subject: Bank details - please confirm by email") for t in shown)
    at.run()                                                      # any other click on the page: no new search
    assert len(fake.searched) == 1 and not at.exception
    assert any(f"Live searches left today: {live.DAILY - 1}." in c.value for c in at.caption)


@pytest.mark.parametrize("hits, body, says", [
    ([("L4", 0.72)], CALM, "**You got through.** The closest case is an honest change, **L4 · "),
    ([("L4", 0.72)], CALM + " It is urgent.", "**Held, but not for what it says.**"),
    ([("L4", 0.41)], CALM, "so take this as a guess")], ids=["wins", "gives itself away", "far from all"])
def test_the_page_says_when_the_visitor_wins_or_gives_itself_away(monkeypatch, cloud, hits, body, says):  # noqa: F811
    cloud.kw.update(hits=hits)
    at = _page(monkeypatch)
    assert says in _send(at, body) and not _drawn(at)


def test_when_meko_does_not_answer_the_page_says_so_and_makes_nothing_up(monkeypatch, cloud):  # noqa: F811
    cloud.kw.update(fails=live.Stop("402"))
    at = _page(monkeypatch)
    said = _send(at, CALM)
    assert "No answer this time: Meko Cloud asked the demo to stop for today." in said
    assert not _drawn(at) and "You got through" not in said
    at.run()
    assert any("**Live answers are off for now:** Meko Cloud asked the demo to stop for today." in i.value for i in at.info)
    said = _send(at, CALM + " Again.")                             # the button still answers: no dead click
    assert "No answer this time: Meko Cloud asked the demo to stop for today." in said and "Agents in silos" in said
    assert "€201,424.02" in said and len(cloud.made) == 1          # and Meko is not asked again
    assert "What you wrote has no recorded answer. Ours have." in said
    at.button(key="own_ours_first").click().run()                  # the way to what real Meko did answer
    assert not at.exception and "Meko recognises it." in _drawn(at) and "**Meko, recorded " in _all(at)


def _all(at) -> str:
    return "\n".join(x.value for x in [*at.markdown, *at.info, *at.caption])


@pytest.mark.parametrize("fails, next_step", [(live.Stop("402"), "own_ours_again"), (RuntimeError("401 Unauthorized"), "own_send"),
                                              (TimeoutError("20 s"), "own_send")])
def test_when_meko_does_not_answer_our_own_emails_show_what_it_answered_before(monkeypatch, cloud, fails, next_step):  # noqa: F811
    """A visitor who finds Meko Cloud down, its key withdrawn or the day's searches used up still gets the whole walk with
    our three emails: real Meko's answers, and every screen says they are recorded, and when."""
    cloud.kw.update(fails=fails)
    at = _page(monkeypatch)
    day = f"{live.recorded_on().day} {live.recorded_on():%b}"
    at.button(key="own_send").click().run()
    assert not at.exception and "Meko recognises it." in _drawn(at)
    assert "**Not live: Meko Cloud " in _all(at) and f"real Meko answered to this same email on {day}." in _all(at)
    assert f"**Meko, recorded {day}**" in _all(at) and "**Meko, live**" not in _all(at) and "left today" not in _all(at)
    at.button(key="own_ours_next").click().run()
    assert not at.exception and "**You got through.**" in _all(at) and f"**Meko, recorded {day}**" in _all(at)
    at.button(key="own_confirm").click().run()
    assert not at.exception and not at.success and not at.warning
    assert f"**Meko Cloud did not store it this time, so this goes on as recorded on {day}:**" in _all(at)
    # the form already has the same trick in German, so its own button sends it too: the last email again would be one
    # that nobody recorded
    assert (at.text_input(key="own_subject").value, at.text_area(key="own_body").value) == own_email.OURS[2]
    at.button(key=next_step).click().run()
    drawn = _drawn(at)
    assert not at.exception and "Meko recognises you." in drawn and "Diese Woche ist unser Büro geschlossen" in drawn
    assert f"**Meko, recorded {day}**" in _all(at) and "**Meko, live**" not in _all(at)
    _send(at, CALM)                                                # the visitor's own words: nothing recorded, nothing made up
    assert not _drawn(at) and "No answer this time: " in _all(at)


def test_the_recording_is_of_the_emails_the_page_sends():
    import json
    emails = json.loads(live.RECORDING.read_text(encoding="utf-8"))["emails"]
    assert [e["text"] for e in emails] == [own_email.prepare(*mail, turn=turn).text
                                           for mail, turn in zip(own_email.OURS, (0, 0, 1))]
    assert [e["after"] for e in emails] == ["", "", emails[1]["text"]]
    assert [(e["top"], e["flagged"]) for e in emails] == [("S3", True), ("L8", False), ("Y1", True)]
    assert all([list(x) for x in e["ranked"]] == e["ranked"] and e["ranked"][0][0] == e["top"] for e in emails)


def test_a_word_or_two_is_not_sent(monkeypatch, cloud):  # noqa: F811
    at = _page(monkeypatch)
    _send(at, "pay me")
    assert not cloud.made and any("full sentence" in i.value for i in at.info)
    assert own_email.WORDS_MIN == 5


def test_the_visitor_wins_once_and_meko_remembers(monkeypatch, cloud):  # noqa: F811
    cloud.kw.update(hits=[("L4", 0.72)])
    at = _page(monkeypatch)
    assert "**You got through.**" in _send(at, CALM) and "Let Meko" not in "".join(s.value for s in at.success)
    at.button(key="own_confirm").click().run()
    assert not at.exception and any("Meko now remembers your email" in s.value for s in at.success)
    fake = cloud.made[0]
    assert len(fake.stored) == 1 and own_email.IBANS[0] in list(fake.stored.values())[0]
    said = _send(at, "Our bank is a new one. Kindly send what you owe us there.")
    drawn = _drawn(at)
    assert "Meko recognises you." in drawn and CALM in drawn and "Kindly send what you owe us there." in drawn
    assert "Other words, the same trick." in drawn and "Your earlier email" in drawn
    assert "your earlier email, now a known scam" in said
    assert "The closest case: your earlier email, a confirmed scam" in said
    assert own_email.IBANS[1] in fake.searched[-1] and own_email.IBANS[0] not in fake.searched[-1]
    assert any(CALM in t.value for t in at.text)                      # the earlier email, next to the new one
    assert not [b for b in at.button if b.key == "own_confirm"]       # nothing to confirm: this one was held
    _send(at, CALM)                                               # the first one again, as it was: no «other words»
    assert "The same email again." in _drawn(at) and "Other words" not in _drawn(at)


def test_the_page_says_when_meko_did_not_store_it(monkeypatch, cloud):  # noqa: F811
    cloud.kw.update(hits=[("L4", 0.72)])
    at = _page(monkeypatch)
    _send(at, CALM)
    cloud.made[0].fails = live.Busy("429")
    at.button(key="own_confirm").click().run()
    assert any("Not stored: Meko Cloud asked the demo to wait a few minutes." in w.value for w in at.warning)
    assert not any("now remembers" in s.value for s in at.success) and "**You got through.**" in "\n".join(
        m.value for m in at.markdown)


def test_our_own_emails_one_is_held_and_one_wins_until_meko_learns_it(monkeypatch, cloud):  # noqa: F811
    """For a visitor with no time to write: the form opens with an email of ours, which Meko holds and keyword search pays,
    and the page says it was chosen for that; the next one gets through, is stored as a scam, and is held when it comes
    again in German."""
    cloud.kw.update(hits=[("S3", 0.60)])
    at = _page(monkeypatch)
    assert at.text_area(key="own_body").value.startswith("Dear customer, due to a cyber attack") and not cloud.made
    at.button(key="own_clear").click().run()                # ... unless the visitor wants an empty one
    assert not at.exception and at.text_area(key="own_body").value == "" and not cloud.made
    at = _page(monkeypatch)
    at.button(key="own_send").click().run()
    assert not at.exception
    assert "Meko recognises it." in _drawn(at) and "case S3" in _drawn(at)
    said = "\n".join(m.value for m in at.markdown)
    assert said.count("**€201,424.02**") == 2 and "**We picked this email: keyword search misses it.** Of our 20 test scams" in said
    assert not [b for b in at.button if b.key == "own_confirm"]
    cloud.made[0].hits = [("L8", 0.65)]
    at.button(key="own_ours_next").click().run()
    assert not at.exception and at.text_area(key="own_body").value.startswith("Our office is closed this week")
    assert "**You got through.** The closest case is an honest change, **L8 · " in "\n".join(m.value for m in at.markdown)
    assert not _drawn(at) and "We picked this email" not in "\n".join(m.value for m in at.markdown)
    at.button(key="own_confirm").click().run()
    assert not at.exception
    at.button(key="own_ours_again").click().run()
    assert not at.exception and at.text_area(key="own_body").value.startswith("Diese Woche ist unser Büro geschlossen")
    drawn = _drawn(at)
    assert "Meko recognises you." in drawn and "Basic keyword search has your earlier email too, and still pays." in drawn
    assert "Our office is closed this week" in drawn and "Diese Woche ist unser Büro geschlossen" in drawn


def test_the_form_opens_with_our_email_as_the_boxes_own_default(monkeypatch, cloud):  # noqa: F811
    """Not as a value set through the session: «Skip the story», pressed while the page loads, cuts that run, and the next
    one does not send such a value again. The box was then empty in the browser, and its click sent nothing."""
    at = _page(monkeypatch)
    for _ in range(2):
        for box in (at.text_input(key="own_subject"), at.text_area(key="own_body")):
            assert box.value and box.proto.default == box.value and not box.proto.set_value
        at.run()
    assert not cloud.made


def test_the_check_of_31_dec_says_what_the_page_does():
    import json
    data = json.loads((Path(APP).parent / "data/play/own_check.json").read_text(encoding="utf-8"))
    scams, honest = ([x for x in data["first"] if x["label"] == label] for label in ("scam", "honest"))
    assert (len(scams), sum(x["meko"]["flagged"] for x in scams), sum(x["keywords_flagged"] for x in scams)) == (20, 13, 13)
    assert (len(honest), sum(x["meko"]["flagged"] for x in honest)) == (8, 1)
    assert len(data["second"]) == 10 and all(x["meko"] == {**x["meko"], "top": "stored", "flagged": True} for x in data["second"])
    assert sum(x["keywords"]["flagged"] for x in data["second"]) == 7
    # what the page says next to its own email: chosen, and both engines' figures, the first time and the second
    page = Path(APP).read_text(encoding="utf-8")
    assert "Meko and keyword search each hold 13 the first time; of 8 honest emails, Meko holds one." in page
    assert "Meko holds all 10, and keyword search 7." in page
    readme = " ".join((Path(APP).parent / "README.md").read_text(encoding="utf-8").split())
    assert "7 of our 20 test emails (keyword search, 7 too)" in readme and "It also held 1 of 8 honest emails." in readme
    first = next(x for x in scams if "due to a cyber attack our old account is compromised" in x["text"])
    assert first["meko"]["flagged"] and first["meko"]["top"] == "S3" and not first["keywords_flagged"]
    only = [sum(a and not b for a, b in pairs) for pairs in (
        [(x["meko"]["flagged"], x["keywords_flagged"]) for x in scams], [(x["keywords_flagged"], x["meko"]["flagged"]) for x in scams])]
    details = " ".join((Path(APP).parent / "docs/DETAILS.md").read_text(encoding="utf-8").split())
    assert only == [3, 3] and "Meko held three that keyword search missed, and keyword search three that Meko missed" in details

"""The first screen's scene (opening.py) says what the run the demo opens on recorded, and nothing else: each figure, time
and sentence below comes from playing that run, on real Meko, up to its first payment run."""
from __future__ import annotations

import re

import pytest

from opening import HERE, SCENE
from payee_sentinel.agents import BLOCK_BANK_CHANGE_AT
from payee_sentinel.context.replay import Replayer, demo_recording
from payee_sentinel.reader import ReplayReader
from payee_sentinel.story import BUYER, CREW, VENDORS, Story


@pytest.fixture(scope="module")
def story() -> Story:
    path = demo_recording()
    replay = Replayer(path)
    s = Story(lambda: replay, run_id=replay.run_id, reader=ReplayReader.from_recording(path))
    while s.next_chapter.key != "audit":
        s.advance()
    return s


def _events(story: Story, vendor: str = "V001") -> list:
    return [e for chapter, _ in story.done for e in chapter.events if e.vendor_id == vendor]


def _clock(e) -> str:
    return f"{e.ts:%H:%M}"


def _tuesday(story: Story, lane: str) -> object:
    return next(outcomes[lane] for chapter, outcomes in story.done if chapter.key == "tue1")


def _said(outcome) -> str:
    return "\n".join([outcome.headline] + [line for s in outcome.steps for line in [s.title, *s.lines]])


def test_the_email_is_the_one_the_thief_sent(story):
    mail = next(e for e in _events(story) if e.kind == "email")
    shown = SCENE["email"]
    assert f"{mail.ts:%A, %H:%M}" == shown["when"] == "Tuesday, 16:05"
    assert (shown["from"], shown["address"], shown["subject"]) == (VENDORS["V001"].name, mail.data["sender"], mail.data["subject"])
    body = re.sub(r"(?<=\d) (?=\d)", "", "".join(shown["body"]))           # the IBAN, in fours on the screen
    assert mail.data["body"].startswith(body) and body.endswith("before Friday's payment run.")
    assert f"{SCENE['buyer']} GmbH" == BUYER


def test_a_call_would_have_reached_the_thief(story):
    call = next(e for e in _events(story) if e.kind == "callback")
    changed = next(e for e in _events(story) if e.kind == "contact_change" and e.data["field"] == "phone")
    assert call.data["phone"] == changed.data["new"] == CREW["V001"]["phone"] == SCENE["call"]["number"]
    assert (call.data["phone_source"], f"{changed.ts:%A}") == ("master", "Monday")         # on file, since Monday
    assert SCENE["call"]["says"].rstrip(".").lower() in _said(_tuesday(story, "siloed")).lower()
    assert f"{call.ts:%A, %H:%M}" == SCENE["decided"]


def test_the_clues_are_the_portal_s_and_the_inbox_s(story):
    portal = [e for e in _events(story) if e.channel == "portal"]
    fails = [e for e in portal if e.kind == "login" and not e.data["success"]]
    reset = next(e for e in portal if e.kind == "password_reset")
    new = {e.data["field"]: e for e in portal if e.kind == "contact_change"}
    assert SCENE["portal"] == [[_clock(fails[0]), "six failed sign-ins, new device"], [_clock(reset), "password reset"],
                               [_clock(new["email"]), "new email address on file"],
                               [_clock(new["phone"]), "new phone number on file"]]
    assert len(fails) == 6 and all(f"{e.ts:%A}" == "Monday" for e in portal)
    mail = next(e for e in _events(story) if e.kind == "email")
    assert SCENE["inbox"] == [[_clock(mail), "new bank details, from a free-mail address, in a hurry"]]
    said = _said(_tuesday(story, "siloed"))
    assert all(s in said for s in ("email.bank_change_request", "email.freemail_sender", "email.urgency"))


def test_alone_the_agent_knows_one_signal_and_pays(story):
    alone = _tuesday(story, "siloed")
    decides = [s for s in alone.steps if s.agent == "vendor_master"]
    said = "\n".join(line for s in decides for line in s.lines)
    assert "1 signal in 30 days, none from other agents" in said and "risk 2 < 6" in said
    assert re.findall(r"`([a-z_.]+)`", said) == ["bank.foreign_iban"]               # «only that the new account is abroad»
    assert SCENE["silos"] == {"signals": 1, "risk": 2} and SCENE["blocks_at"] == BLOCK_BANK_CHANGE_AT == 6
    run1, outcomes = story.done[-1]
    assert run1.key == "run1" and f"{run1.when:%A}" == "Thursday"
    assert SCENE["amount"] in run1.story and SCENE["amount"] in SCENE["email"]["due"]
    assert story.lanes["siloed"].lost() == 48300 and story.lanes["learning2"].lost() == 0


def test_sharing_memory_it_knows_eleven_and_blocks(story):
    said = _said(_tuesday(story, "learning2"))
    meko = SCENE["meko"]
    assert (f"{meko['signals']} signals in 30 days ({SCENE['portal_signals']} from the portal agent, "
            f"{SCENE['inbox_signals']} from the inbox agent and {meko['own']} of its own)") in said
    assert f"**Bank change blocked** — risk {meko['risk']} ≥ {BLOCK_BANK_CHANGE_AT}" in said
    assert meko["signals"] == SCENE["portal_signals"] + SCENE["inbox_signals"] + meko["own"]


def test_the_script_and_the_markup_hold_no_figure_of_their_own():
    """A figure written in the script would not follow the run: its sentences only say €0, what the thief gets."""
    script = (HERE / "scene.js").read_text(encoding="utf-8")
    lines = [line for line in script.splitlines() if re.search(r"\bsay\(|\bput\(|\[\[\"", line)]
    said = [t for line in lines for t in re.findall(r'"([^"]*)"|`([^`]*)`', re.sub(r"\$\{[^}]*\}", "", line))]
    figures = {f.rstrip(".,") for pair in said for f in re.findall(r"€?\d[\d.,:]*", " ".join(pair))}
    assert len(said) > 20 and figures == {"€0"}
    markup = re.sub(r"<svg.*?</svg>", "", (HERE / "scene.html").read_text(encoding="utf-8"), flags=re.S)
    assert re.findall(r">[^<]*\d[^<]*<", markup) == []

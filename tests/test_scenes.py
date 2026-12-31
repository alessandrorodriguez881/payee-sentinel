"""The demo's two scenes (scenes.py) say what was recorded, and nothing else. The first screen's: each figure, time and
sentence comes from playing the run the demo opens on, on real Meko, up to its first payment run. The game's: each email
and verdict comes from round 20's files, and each count is the round's."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import round6_meaning as r6  # noqa: E402

from payee_sentinel import play  # noqa: E402
from payee_sentinel.agents import BLOCK_BANK_CHANGE_AT
from payee_sentinel.context.replay import Replayer, demo_recording
from payee_sentinel.reader import ReplayReader
from payee_sentinel.story import BUYER, CREW, VENDORS, Story
from scenes import HERE, SCENE, retold_emails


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


# ---------- the game's scene: round 20 ----------
@pytest.fixture(scope="module")
def shown() -> dict:
    return retold_emails()


def _flagged(shown: dict, engine: str, label: str, setting: int = 0) -> list[str]:
    of = {c["id"]: c["label"] for c in shown["cases"]}
    return [e["id"] for e in shown["emails"] if of[e["case"]] == label and e[engine]["flagged"][setting]]


def test_the_emails_are_round_20s_with_their_gaps_filled_and_no_account(shown):
    cases, emails, _ = play.round20()
    assert [c["id"] for c in shown["cases"]] == list(cases) and [e["id"] for e in shown["emails"]] == list(emails)
    assert len(cases) == 16 and len(emails) == 112 and shown["languages"] == play.LANGUAGE
    for e in shown["emails"]:
        source = emails[e["id"]]
        assert (e["case"], e["lang"]) == (source["source"], source["style"]) and e["id"] == f"{e['case']}-{e['lang']}"
        assert source["fill"]["IBAN"] not in e["body"] and source["fill"]["VENDOR"] in e["body"]
    blanks = set()
    for x in [*shown["cases"], *shown["emails"]]:
        said = x["subject"] + x["body"]
        assert not re.search(r"\[(VENDOR|SIGNER|IBAN|PHONE)\]|\b[A-Z]{2}\d{2}", said), x["id"]
        blanks |= {x["id"]} if re.search(r"\[[A-Z_0-9]+\]", said) else set()
    assert len(blanks) == 7                    # the other model's own, such as [DATE]: the page says so (RETELL_HOW)
    assert "Seven emails keep blanks which that model left, such as [DATE]" in (HERE.parent / "app.py").read_text(encoding="utf-8")


def test_the_verdicts_are_the_ones_recorded_on_18_dec(shown):
    verdicts = play.round20()[2]
    for e in shown["emails"]:
        for engine in ("keywords", "vectors", "meko"):
            assert e[engine]["flagged"][0] == verdicts[e["id"]][engine]["flagged"], (e["id"], engine)
            assert e[engine]["closest"] == verdicts[e["id"]][engine]["top"]
            assert engine == "keywords" or len(set(e[engine]["flagged"])) == 1          # one setting only
    counts = {k: [[len(_flagged(shown, k, label, s)) for s in (0, 1)] for label in ("scam", "legitimate")]
              for k in ("keywords", "vectors", "meko")}
    assert counts == {"keywords": [[41, 52], [9, 13]], "vectors": [[54, 54], [1, 1]], "meko": [[56, 56], [0, 0]]}


def test_what_the_round_s_files_do_not_hold_is_what_its_script_makes_now():
    more = json.loads((play.DATA / "round20" / "scene.json").read_text(encoding="utf-8"))
    assert more["keywords_two_letters"] == r6.keyword_flagged(20, 2)
    assert more["confirmed"] == {c["case"]: {**c["fill"], "IBAN": play.hidden(c["fill"]["IBAN"])}
                                 for c in r6.confirmed_cases()}


def test_it_opens_on_the_only_scam_both_others_miss_and_says_so(shown):
    scams = [e for e in shown["emails"] if e["case"].startswith("S")]
    missed = [e["id"] for e in scams if not (e["keywords"]["flagged"][0] or e["vectors"]["flagged"][0])]
    assert missed == [shown["first"]] == ["S1-pl"]
    assert "The first email is the only scam that both others miss as set before the test." in shown["note"]
    assert "A plain vector table comes close." in shown["note"] and "Meko's answers on real Meko" in shown["note"]
    assert shown["first_honest"] in _flagged(shown, "keywords", "legitimate")            # one of its false alarms
    # what the agents remember of it is the email of the first screen, but for the account
    known = next(c for c in shown["cases"] if c["id"] == "S1")
    first = re.sub(r"IBAN: .*", "", "".join(SCENE["email"]["body"]))
    assert re.sub(r"IBAN: .*", "", known["body"]).startswith(first) and known["subject"] == SCENE["email"]["subject"]


@pytest.mark.parametrize(("scene", "allowed"), [("opening", {"€0"}), ("retell", set())])
def test_the_script_and_the_markup_hold_no_figure_of_their_own(scene, allowed):
    """A figure written in the script would not follow the recording: the only one is €0, what the thief gets."""
    script = (HERE / f"{scene}.js").read_text(encoding="utf-8")
    lines = [line for line in script.splitlines() if re.search(r"\bsay\(|\bput\(|\[\[\"|^\s+`", line)]
    said = [t for line in lines for t in re.findall(r'"([^"]*)"|`([^`]*)`', re.sub(r"\$\{[^}]*\}", "", line))]
    figures = {f.rstrip(".,") for pair in said for f in re.findall(r"€?\d[\d.,:]*", " ".join(pair))}
    assert len(said) > 20 and figures == allowed
    markup = re.sub(r"<svg.*?</svg>", "", (HERE / f"{scene}.html").read_text(encoding="utf-8"), flags=re.S)
    assert re.findall(r">[^<]*\d[^<]*<", markup) == []

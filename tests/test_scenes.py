"""The demo's two scenes (scenes.py) say what was recorded, and nothing else. The first screen's: each figure, time and
sentence comes from playing the run the demo opens on, on real Meko, and its last figures from round 4. The game's: each
email and verdict comes from round 20's files, and each count is the round's."""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import round6_meaning as r6  # noqa: E402

from payee_sentinel import play  # noqa: E402
from payee_sentinel.agents import BLOCK_BANK_CHANGE_AT
from payee_sentinel.context.local import LocalMeko
from payee_sentinel.context.replay import Replayer, demo_recording
from payee_sentinel.reader import ReplayReader
from payee_sentinel.story import BUYER, BUYER2, CREW, VENDORS, Story
from payee_sentinel.world import VENDORS2
from scenes import HERE, SCENE, retold_emails


def _play(until: str | None) -> Story:
    path = demo_recording()
    replay = Replayer(path)
    s = Story(lambda: replay, run_id=replay.run_id, reader=ReplayReader.from_recording(path))
    while s.next_chapter and s.next_chapter.key != until:
        s.advance()
        if s.done[-1][0].key == "audit":
            s.promote("V001")                  # «the pattern you approved»: a person did, in the recorded run
    return s


@pytest.fixture(scope="module")
def story() -> Story:
    return _play(until="audit")


@pytest.fixture(scope="module")
def whole() -> Story:
    return _play(until=None)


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
    # its own two: the account abroad, and a call-back that went to a number put on file the day before
    own = [s for s in _tuesday(story, "learning2").steps if s.agent == "vendor_master"]
    assert re.findall(r"`(bank\.[a-z_]+)`", "\n".join(line for s in own for line in s.lines)) == [
        "bank.foreign_iban", "bank.callback_to_recently_changed_phone"]
    changed = next(e for e in _events(story) if e.kind == "contact_change" and e.data["field"] == "phone")
    call = next(e for e in _events(story) if e.kind == "callback")
    assert (call.ts.date() - changed.ts.date()).days == 1 and meko["sees"].endswith(f"a call to a number changed on {changed.ts:%A}")


def test_the_calls_to_meko_are_the_ones_on_the_tape(story):
    """What the scene writes on each arrow: the tool, and how many times that agent called it about this supplier."""
    calls = [c for c in story.lanes["learning2"].store.calls if "V001" in c.summary]
    until = next(i for i, c in enumerate(calls) if c.agent_id == "vendor_master" and c.summary.startswith("Decision on"))
    made = [(c.agent_id, c.tool) for c in calls[:until]]
    write, read, save = SCENE["calls"]["write"], SCENE["calls"]["read"], SCENE["calls"]["save"]
    assert made.count(("portal", write)) == SCENE["portal_signals"] and made.count(("inbox", write)) == SCENE["inbox_signals"]
    assert made.count(("vendor_master", write)) == SCENE["meko"]["own"] and ("vendor_master", read) in made
    tape = json.loads(demo_recording().read_text(encoding="utf-8"))["entries"]
    block = next(e for e in tape if e["method"] == "add_message" and str(e["result"]).startswith(SCENE["meko"]["trace"]))
    assert [(c["agent_id"], c["tool"], c["summary"]) for c in block["calls"]] == [("vendor_master", save, "bank change blocked")]


def test_if_it_was_really_them_a_call_and_a_click_release_it(story):
    """The branch of the blocked change: the recorded call of 17:30 to the old number, with an honest answer, and how many
    honest changes round 4 blocked, had just been confirmed, or had a payment due within a day."""
    said, lane = SCENE["honest"], json.loads((play.DATA / "round4" / "families.json").read_text(encoding="utf-8"))["lanes"]["meko"]
    call = next(s for s in _tuesday(story, "learning2").steps if s.agent == "analyst")
    assert call.title.startswith("Tue 17:30 · calls Nordwind Logistik GmbH on ") and said["when"] == "Tuesday, 17:30, your call"
    number, since = said["number"].split(", on file ")
    assert number == VENDORS["V001"].phone and f"on {number}, the number on file {since}" in call.title
    assert any("We never asked to change our bank details." in x for x in call.lines)     # in the recorded run, the thief
    assert said["caveat"].startswith("A what-if: in the recorded run, this call uncovers the thief.")
    later = lane["later_periods"]
    assert (f"{later['honest_changes_blocked']} of {later['honest_changes']} honest bank changes were stopped. In "
            f"{later['honest_changes_confirmed']} the supplier had just confirmed on an old number: one click. Only "
            f"{later['honest_changes_rushed']} had a payment due within a day.") in said["caveat"]
    assert said["released"][1] == f"They get {SCENE['amount']}."


def test_the_next_company_is_ready_before_he_asks(whole):
    """Week 3 of the same recording: his steps on Monday, the freeze, and when he asks on Tuesday."""
    said, net = SCENE["next"], whole.network()
    assert BUYER2.startswith(said["buyer"]) and said["when"] == f"{net['consortium']:%A} {net['consortium'].day} November, two weeks later"
    first = next(e for e in _events(whole) if e.channel == "portal" and e.data.get("success") is False)
    assert (net["consortium"].date() - first.ts.date()).days == 14
    events = [e for ch, _ in whole.done if ch.key in ("mon3", "tue3") for e in ch.events if e.vendor_id == "V101"]
    assert said["about"] == "its supplier " + VENDORS2["V101"].name.removesuffix(" GmbH")
    fails = [e for e in events if e.kind == "login" and not e.data["success"]]
    reset = next(e for e in events if e.kind == "password_reset")
    new = {e.data["field"]: e for e in events if e.kind == "contact_change"}
    odd, asks = [e for e in events if e.kind == "email"]
    assert len(fails) == 7 and new["email"].ts < new["phone"].ts and "Liste aller offenen Rechnungen" in odd.data["body"]
    assert said["monday"] == [[_clock(fails[0]), "seven failed sign-ins, new device"], [_clock(reset), "password reset"],
                              [_clock(new["phone"]), "new email address and phone on file"],
                              [_clock(odd), "asks for the list of open invoices"]]
    assert f"{net['consortium']:%H:%M}, bank details frozen" == said["frozen"] and net["consortium"] == odd.ts
    frozen = whole.act["consortium"].decisions["V101"]
    assert frozen["what"] == "bank details frozen by an approved pattern" and "pattern.match" in frozen["reasons"]
    assert asks.ts == net["asked"] and round((net["asked"] - net["consortium"]).total_seconds() / 3600) == said["hours"]
    assert said["tuesday"] == [[f"{net['asked']:%H:%M}", "asks to be paid to a new account: too late"],
                               [f"{net['alone']:%H:%M}", "on its own, this company stops him only now"]]
    assert net["asked"] < net["alone"] and net["asked"].date() == net["alone"].date()
    # what the caveat owes: without Monday's email, the freeze comes on Tuesday, at the thief's own email
    details = " ".join((HERE.parent / "docs" / "DETAILS.md").read_text(encoding="utf-8").split())
    assert "without it, the consortium would freeze the vendor on Tuesday, at the attacker's own email" in details


def test_without_his_monday_email_sharing_still_acts_first():
    """The caveat of that step, on our simulator: nothing on Monday afternoon, and the freeze comes as he asks."""
    story = Story(LocalMeko)
    story.chapters = [replace(ch, events=[e for e in ch.events if e.kind != "email"]) if ch.key == "mon3" else ch
                      for ch in story.chapters]
    for ch in story.chapters:
        story.advance()
        if ch.key == "audit":
            story.promote("V001")
    net = story.network()
    assert net["consortium"] == net["asked"] < net["alone"] and net["asked"].date() == net["alone"].date()
    assert SCENE["next"]["caveat"] == (
        f"Had he sent no email on Monday, sharing would stop him as he asks, at {net['consortium']:%H:%M}: still first.")


def test_the_first_screen_says_what_these_emails_cost():
    amount, what = SCENE["fact"]
    details = (HERE.parent / "docs" / "DETAILS.md").read_text(encoding="utf-8")
    assert f"**{amount}** in business email compromise losses reported to the FBI" in details and "2025" in what and "FBI" in what


def test_the_last_figures_are_round_4s():
    said, data = SCENE["total"], play.DATA
    round4 = json.loads((data / "round4" / "families.json").read_text(encoding="utf-8"))
    add = lambda lane, k: sum(f[k] for f in round4["lanes"][lane]["by_family"].values())  # noqa: E731
    for name, lane in (("silos", "silos"), ("meko", "meko")):
        assert said[name] == {"euros": round(add(lane, "money")), "stopped": add(lane, "stopped")}
        assert add(lane, "attacks") == said["attacks"]
    assert said["when"].startswith(f"{sum(len(c) for c in round4['chains'])} periods of six weeks")
    assert (add("shared_table", "stopped"), round(add("shared_table", "money"))) == (said["meko"]["stopped"], said["meko"]["euros"])
    engine = json.loads((data / "round13" / "round4.json").read_text(encoding="utf-8"))["rows"]["meko_local"]
    assert engine["stopped"] == said["meko"]["stopped"] and f"the same {engine['stopped']}." in said["text"]
    # on this screen a shared table ends as Meko does, and the scene says so
    assert "A shared table does as well here" in said["caveat"]
    # the price, as the README says it (payee_sentinel.verify holds that sentence to the round)
    readme = " ".join((HERE.parent / "README.md").read_text(encoding="utf-8").split())
    assert "about one honest bank change in five is blocked until a person releases it" in readme
    calls = "one or two calls a week"                       # as the price's card counts them
    assert calls in said["caveat"] and calls in (HERE.parent / "app.py").read_text(encoding="utf-8")


# ---------- the game's scene: round 20 ----------
@pytest.fixture(scope="module")
def shown() -> dict:
    return retold_emails()


def _flagged(shown: dict, engine: str, label: str, setting: int = 0) -> list[str]:
    of = {c["id"]: c["label"] for c in shown["cases"]}
    return [e["id"] for e in shown["emails"] if of[e["case"]] == label and e[engine]["flagged"][setting]]


def test_the_story_ends_on_the_56_emails_and_who_recognises_them(shown):
    told = SCENE["total"]["retold"]
    assert [e["name"] for e in told["engines"]] == [e["name"] for e in shown["engines"]]
    for said, engine in zip(told["engines"], (e["key"] for e in shown["engines"])):
        found, flagged = ([len(_flagged(shown, engine, label, setting)) for setting in (0, 1)] for label in ("scam", "legitimate"))
        assert said["found"] == (found if engine == "keywords" else found[:1])
        missed = [told["emails"] - n for n in found]
        assert said["rest"] == {"keywords": f"misses {missed[1]} to {missed[0]}, and flags {flagged[0]} to {flagged[1]} honest emails",
                                "vectors": f"misses {missed[0]}, and flags {flagged[0]} honest email",
                                "meko": "misses none, and flags no honest email"}[engine]
    of = Counter(next(c["label"] for c in shown["cases"] if c["id"] == e["case"]) for e in shown["emails"])
    assert of["scam"] == of["legitimate"] == told["emails"] == told["engines"][-1]["found"][0] == 56
    assert not _flagged(shown, "meko", "legitimate") and "it recognises all 56, and flags none of 56 honest ones." in told["text"]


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
    assert ("The first email is the hardest of the 56: the only one that both others miss, with keyword search as we "
            "set it before the test.") in shown["note"]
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

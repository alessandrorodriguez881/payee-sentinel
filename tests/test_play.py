"""The demo's game, «Play the thief» (`payee_sentinel/play.py`): the visitor's attempt, once, in the four lanes of the
scoreboard's engine."""
from pathlib import Path
import re
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from payee_sentinel import play  # noqa: E402
from payee_sentinel.evaluate import run, run_chain  # noqa: E402
from payee_sentinel.scenario import generate  # noqa: E402
import round19  # noqa: E402


def _attacks(r):
    return [(a.id, a.stopped, a.stage, a.first_action_at, a.loss_eur) for a in r.attacks]


def test_the_teams_are_the_scoreboards():
    """Without the visitor, each team's second period is round 4's (round 19's for the table that learns), attack by
    attack: the game changes one attack, not the engine. The shared table is always one of the teams."""
    assert [key for key, *_ in play.LANES] == ["silos", "table", "learning_table", "meko"]
    for key, _, mode, kind in play.LANES:
        mine = run(generate(play.SECOND), mode, play._store(mode, kind), True, play.COMPLIANCE)
        theirs = (round19.run_table_chain([play.FIRST, play.SECOND], play.COMPLIANCE) if kind == "table"
                  else run_chain([play.FIRST, play.SECOND], mode, True, play.COMPLIANCE))[1]
        assert _attacks(mine) == _attacks(theirs), key


@pytest.fixture(scope="module")
def front():
    """The page's first attempt: the supplier's own mailbox, an account in its own name, its phone changed first
    through the support line; the clerk calls the number in front of them."""
    return play.play("mailbox", "own_name", "change_phone", "calm", "quick", "front")


def test_sharing_stops_what_silos_pay(front):
    silos = front.lane("silos")
    assert not silos.stopped and silos.loss_eur == 201424.02 and silos.first_action is None
    for key in ("table", "learning_table", "meko"):
        r = front.lane(key)
        assert r.stopped and r.stage == "early" and r.loss_eur == 0, key
        assert "bank.callback_to_recently_changed_phone" in r.first_action, key
        assert [n.signal for n in r.noticed if n.decided] == ["contact.phone_changed",
                                                              "support.contact_change_weak_check",
                                                              "bank.callback_to_recently_changed_phone"], key
    # in silos the vendor-master agent decides on its own notes: the support line's never reach it
    assert any(n.agent == "support" for n in silos.noticed)
    assert not any(n.signal == "bank.callback_to_recently_changed_phone" for n in silos.noticed)
    assert front.moves[-1].what == "Your clerk calls the number on file today, the thief's: the thief confirms"


def test_the_clerk_decides_what_still_gets_through():
    """README: a crew with its own papers gets through when the clerk skips the call-back, in every lane; when the
    clerk follows the policy, the real supplier says no in every lane."""
    skip = play.play("mailbox", "own_name", "none", "calm", "quick", "skip")
    policy = play.play("mailbox", "own_name", "none", "calm", "quick", "policy")
    assert all(not r.stopped for r in skip.lanes) and {r.loss_eur for r in skip.lanes} == {201424.02}
    assert all(r.stopped and r.stage == "early" and "bank.callback_denied" in r.first_action for r in policy.lanes)


def test_the_page_shows_no_number_iban_or_domain_of_the_simulator(front):
    """As in round 12's published texts: the simulator's phones, IBANs and domains are random and could be someone's,
    so the steps say whose they are instead."""
    for game in (front, play.play("lookalike", "mule_abroad", "phone_in_email", "urgent", "quick", "front"),
                 play.play("portal_new", "mule_home", "change_phone", "calm", "slow", "front")):
        text = " ".join(m.what for m in game.moves)
        assert not re.search(r"\+\d|[A-Z]{2}\d{2}[A-Z0-9]{8,}|@|\.(de|at|es|nl|test)\b", text), text


def test_a_portal_attack_sends_no_email_and_the_insider_shows_no_new_device():
    insider = play.play("portal_own", "own_name", "voice", "calm", "slow", "skip")
    assert not any(m.what.startswith("Email") for m in insider.moves)
    assert any("the supplier's own device" in m.what for m in insider.moves)
    assert not any("password" in m.what for m in insider.moves)


def test_every_attack_the_page_can_set_up_is_counted_as_the_page_says():
    """`data/play/all.json` (`scripts/play_all.py`): the 792 attacks, run once beforehand. The table that learns does
    what Meko does in all of them and the shared table stops the same ones; every team pays only when the account is in
    the supplier's own name and the clerk skips the call-back. A sample of rows runs again to the same result."""
    import json
    import play_all
    data = json.loads((Path(__file__).resolve().parents[1] / "data" / "play" / "all.json").read_text(encoding="utf-8"))
    rows = data["rows"]
    assert [tuple(r["choice"]) for r in rows] == play_all.choices() and len(rows) == 792
    assert data["summary"] == play_all.summary(rows) and data["teams"] == play_all.TEAMS
    s = data["summary"]
    assert s["learning_table_as_meko"] == s["table_outcome_as_meko"] == 792
    assert s["who_pays"] == {"none": 732, "silos": 46, "silos table learning_table meko": 14}
    everyone = [r["choice"] for r in rows if not r["lanes"]["meko"]["stopped"]]
    assert all(c[1] == "own_name" and c[5] == "skip" for c in everyone)
    readme = " ".join((Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8").split())
    assert ("Of the 792 attacks the page can set up, every team stops 732, only silos pay for 46, and every team pays "
            "for 14, each with an account in the supplier's own name and a clerk who skips the call-back; in all 792 "
            "the table that learns does what Meko does") in readme
    for i in (0, 97, 401, 791):
        assert play_all.row(tuple(rows[i]["choice"])) == rows[i]

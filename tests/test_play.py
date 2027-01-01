"""The demo's game, «Try to fool it» (`payee_sentinel/play.py`; «Play the thief» until 25 Dec): the visitor's attempt,
once, in the four lanes of the scoreboard's engine."""
import json
from pathlib import Path
import re
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from payee_sentinel import play  # noqa: E402
from payee_sentinel.context.local import LocalMeko  # noqa: E402
from payee_sentinel.evaluate import honest_stops, run, run_chain  # noqa: E402
from payee_sentinel.scenario import generate  # noqa: E402
from payee_sentinel.verify import ROUND4_CHAINS, pages  # noqa: E402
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
    # the run pays two invoices to the thief: each payment's signal names its invoice, so no two lines are alike
    paid = [n.plain for n in silos.noticed if n.agent == "payments"]
    assert len(paid) == 3 and len({(n.at, n.plain) for n in silos.noticed}) == len(silos.noticed)
    assert sorted(p.rsplit(", invoice ", 1)[1] for p in paid) == ["V035-2026-R186", "V035-2026002", "V035-2026002"]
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
    """`data/play/all.json` (`scripts/play_all.py`): the 792 attacks the thief's choices make, run once beforehand,
    of which the page offers 180. The table that learns does what Meko does in all of them and the shared table stops
    the same ones; every team pays only when the account is in the supplier's own name and the clerk skips the
    call-back. The choices the page leaves out change no team's result in any pair of attacks that differ only in them.
    A sample of rows runs again to the same result."""
    import json
    import play_all
    data = json.loads((Path(__file__).resolve().parents[1] / "data" / "play" / "all.json").read_text(encoding="utf-8"))
    rows = data["rows"]
    assert [tuple(r["choice"]) for r in rows] == play_all.choices() and len(rows) == 792
    assert data["summary"] == play_all.summary(rows) and data["teams"] == play_all.TEAMS
    s = data["summary"]
    assert s["learning_table_as_meko"] == s["table_outcome_as_meko"] == 792
    assert s["who_pays"] == {"none": 732, "silos": 46, "silos table learning_table meko": 14}
    assert s["page"] == {"attacks": 180, "who_pays": {"none": 160, "silos": 17, "silos table learning_table meko": 3},
                         "learning_table_as_meko": 180, "table_outcome_as_meko": 180, "table_first_action_as_meko": 69}
    assert sum(play.offered(c) for c in play_all.choices()) == 180
    pairs = lambda n: dict(pairs=n, changed=0)  # noqa: E731
    assert s["left_out"] == dict(pace=pairs(396), voice=pairs(198), language=pairs(216),
                                 trap_after_phone=dict.fromkeys(("phone_in_email", "change_phone", "voice"), pairs(54)))
    everyone = [r["choice"] for r in rows if not r["lanes"]["meko"]["stopped"]]
    assert all(c[1] == "own_name" and c[5] == "skip" for c in everyone)
    readme = pages()                    # «More in the demo», in docs/DETAILS.md since the README is one page
    assert ("Of the 180 attacks the page can set up, both stop 160, only silos pay for 17, and both pay for 3, each "
            "with an account in the supplier's own name and a clerk who skips the call-back") in readme
    assert ("In these attacks a shared table and a table that learns (round 19), one click away under «Compare with a "
            "shared table», end as Meko does, the shared table in 111 of the 180 with a different first action") in readme
    assert ("Three of the thief's choices are left out because they changed no team's result in any of the 792 "
            "attacks they make: the pace, a call in the supplier's cloned voice and an email in the supplier's "
            "language") in readme
    for i in (0, 97, 401, 791):
        assert play_all.row(tuple(rows[i]["choice"])) == rows[i]


# ---------- the thief comes back, at the next company ----------
def test_the_second_try_is_the_same_attack_with_the_same_account_at_another_company():
    """`play.again`: the next company buys from the same supplier, and the thief comes with the account, the phone and the
    device of the first try, six weeks later. In the page's first attempt the agents on their own pay him again; sharing
    memory stops him one step before the money, and with the first company's cases, three."""
    from datetime import datetime
    choice = ("mailbox", "own_name", "change_phone", "calm", "quick", "front")
    first, back = play.play(*choice), play.again(*choice)
    assert [r.key for r in back.lanes] == ["silos", "alone", "meko"] == [k for k, *_ in play.NEXT_LANES]
    assert back.supplier["name"] == first.supplier["name"] == play.target()["name"]
    days = [(datetime.fromisoformat(b) - datetime.fromisoformat(a)).days for a, b in
            ((first.request_at, back.request_at), (first.payment_run, back.payment_run))]
    assert all(28 <= d <= 56 for d in days)
    silos, alone, meko = back.lanes
    assert (silos.stopped, silos.loss_eur) == (False, 19831.12)
    assert (alone.stopped, alone.steps_before, meko.stopped, meko.steps_before) == (True, 1, True, 3)
    # the same account in both tries: what makes the first company's cases of use, and a shared list too
    tactic, judge = play.tactic_of(*choice[:5]), play.Judge(play.tactic_of(*choice[:5]), choice[5])
    run(generate(play.SECOND), "learning2", play._store("learning2", "meko"), True, play.COMPLIANCE, crew=judge)
    used = play.infrastructure(judge.world, judge.world.attacks[play.SLOT])
    again = play.Back(tactic, choice[5], used)
    supplier = judge.world.vendors[judge.world.attacks[play.SLOT].vendor_id]
    run(play._next_world(supplier), "siloed", LocalMeko(), True, play.COMPLIANCE, crew=again)
    assert again.world.attacks[play.SLOT].new_iban == used["iban"] and used["iban"]
    assert again.world.seed == play.NEXT_SECOND != play.SECOND


def test_every_second_try_is_counted_as_the_page_says():
    """`data/play/again.json` (`scripts/play_all.py --again`): the page's 180 attacks at the next company. The agents on
    their own pay 20, sharing memory inside the company 3, and with the first company's cases none; no attack does
    better for reading them. The docs say so with their caveat. A sample of rows runs again to the same result."""
    import json
    import play_all
    folder = Path(__file__).resolve().parents[1] / "data" / "play"
    data, first = (json.loads((folder / f"{n}.json").read_text(encoding="utf-8")) for n in ("again", "all"))
    rows = data["rows"]
    assert [tuple(r["choice"]) for r in rows] == [c for c in play_all.choices() if play.offered(c)] and len(rows) == 180
    assert data["summary"] == play_all.again_summary(rows, first["rows"]) and data["teams"] == play_all.NEXT_TEAMS
    assert data["summary"] == {"attacks": 180, "first": {"pays": {"silos": 20, "meko": 3}, "steps": {"silos": 1.29, "meko": 1.99}},
                               "again": {"pays": {"silos": 20, "alone": 3, "meko": 0},
                                         "steps": {"silos": 1.29, "alone": 1.99, "meko": 2.4}}}
    assert {play.ending(r["lanes"][k])[0] for r in rows for k in play_all.NEXT_TEAMS} <= {"paid to you", *play.OUTCOME.values()}
    docs = pages()
    assert ("at the next company the agents on their own pay 20 of the 180, the ones sharing memory 3, and with the first "
            "company's cases too, none") in docs
    assert "a shared list of confirmed accounts that blocks outright would stop him as well" in docs
    for i in (3, 90, 171):
        assert play_all.again_row(tuple(rows[i]["choice"])) == rows[i]


# ---------- the second part: retell a confirmed scam ----------
def test_the_retelling_runs_in_round_16s_lanes_without_meko_local():
    """Round 16's lanes (`scripts/round16.py`), the same modes, with the hosted lane's verdicts from round 20 instead
    of round 7; Meko local is the one lane left out (round 20 has no verdict of it)."""
    import round16
    theirs = {"silos": "silos", "table": "shared_table", "meko_no_cases": "meko_no_cases", "keywords": "keywords",
              "vectors": "vectors", "meko": "meko_hosted"}
    assert [key for key, *_ in play.RETELL_LANES] == list(theirs)
    for key, _, mode, engine in play.RETELL_LANES:
        assert round16.LANES[theirs[key]][0] == mode, key
        assert (engine is None) == (round16.LANES[theirs[key]][1] is None), key
    assert set(round16.LANES) - set(theirs.values()) == {"meko_local"}


@pytest.fixture(scope="module")
def retold():
    """S6, the careful attacker's calm notice, told again in Spanish (one of the 15 retold scams keyword search misses;
    the second part's first email until 28 Dec), with the clerk skipping the call-back."""
    return play.retell("S6-es", "skip")


def test_recall_by_meaning_stops_what_the_lanes_without_the_cases_pay(retold):
    """Without the confirmed cases, and with keyword search (nearest case L1, a legitimate change), the thief is paid;
    the vector table and Meko find S6 itself and the payment waits for a call to the number on file."""
    out = {r.key: (r.stopped, r.stage, r.loss_eur) for r in retold.lanes}
    assert out == {"silos": (False, None, 201424.02), "table": (False, None, 201424.02),
                   "meko_no_cases": (False, None, 201424.02), "keywords": (False, None, 201424.02),
                   "vectors": (True, "at_payment", 0), "meko": (True, "at_payment", 0)}
    for key in ("keywords", "vectors", "meko"):
        assert retold.lane(key).recall == dict(retold.verdicts[key], engine=key), key
    assert [retold.verdicts[k]["top"] for k in ("keywords", "vectors", "meko")] == ["L1", "S6", "S6"]
    recalled = [n for n in retold.lane("meko").noticed if n.signal == "memory.like_confirmed_scam"]
    assert [(n.agent, n.plain, n.weight) for n in recalled] == [("inbox", "the email reads like a confirmed scam (S6)",
                                                                 3)]
    assert not any(n.signal == "memory.like_confirmed_scam" for n in retold.lane("keywords").noticed)
    assert retold.moves[0].what == "Email from the supplier's own address: «Nuevos datos bancarios»"


def test_with_the_call_back_every_lane_stops_the_retelling():
    for clerk in ("policy", "front"):
        game = play.retell("S6-es", clerk)
        assert all(r.stopped and r.stage == "early" and "bank.callback_denied" in r.first_action
                   for r in game.lanes), clerk


def test_a_retelling_without_the_word_iban_is_read_as_a_bank_change_and_the_switch_goes_back_off():
    """Case S5's seven retellings have no word «IBAN»: as in round 16, an IBAN in the text is read as a bank-change
    request in any language (`retell` asserts that each engine was asked once), and only while the retelling runs."""
    from payee_sentinel import agents
    game = play.retell("S5-pl", "skip")
    mail = play.round20()[1]["S5-pl"]
    filled = play.fill(mail["body"], mail["fill"])
    assert not agents.BANK_WORDS.search(filled) and agents.IBAN_IN_TEXT.search(filled)
    assert {r.key for r in game.lanes if r.stopped} == {"vectors", "meko"}      # keyword search's nearest is L7
    assert agents.IBAN_IN_ANY_LANGUAGE is False


def test_the_retelling_shows_no_number_iban_or_domain_of_the_simulator(retold):
    text = " ".join([m.what for m in retold.moves] + [n.plain for r in retold.lanes for n in r.noticed])
    assert not re.search(r"\+\d|[A-Z]{2}\d{2}[A-Z0-9]{8,}|@|\.(de|at|es|nl|test)\b", text), text


def test_the_email_shown_is_the_attempts_own_with_its_account_hidden(retold):
    """The page shows the email the lanes read in the attempt, with the supplier the decision is about, not the one
    round 20 invented for the retelling, and the account the thief asks for, in the country the steps name, without a
    digit of it."""
    recorded = play.round20()[1]["S6-es"]
    teller = play.Teller(recorded, "skip")
    with play._iban_in_any_language():
        run(generate(play.SECOND), "siloed", LocalMeko(), True, play.COMPLIANCE, crew=teller)
    read, iban = teller.email.data, teller.iban
    assert read["body"].count(iban) == 1 and len(iban) == 22
    assert play.hidden(iban) == "DE•• •••• •••• •••• •••• ••"
    assert retold.sent == {"subject": read["subject"], "body": read["body"].replace(iban, play.hidden(iban))}
    body = retold.sent["body"]
    assert retold.supplier["name"] == "Falkenrot Kunststoff GmbH" and body.count("Falkenrot Kunststoff GmbH") == 2
    assert "a new account in Germany, held by Falkenrot Kunststoff GmbH" in retold.moves[1].what
    assert recorded["fill"]["VENDOR"] not in body and recorded["fill"]["IBAN"] not in body
    assert not re.search(r"[A-Z]{2}\d{2}[A-Z0-9]{8,}", body)


def test_every_retelling_is_counted_as_the_page_says():
    """`data/play/retold.json` (`scripts/play_all.py --retold`): the 56 retold scams with each choice of the clerk.
    With the call-back made every lane stops all 56; when the clerk skips it, the lanes without the cases stop none and
    each engine's lane stops what its engine flags; S1 in Polish, the page's opening email, is the only one that gets
    past both keyword search's lane and the vector table. The engines' verdicts are round 20's: keyword search 41 scams
    and 9 false alarms, the vector table 54 and 1, Meko 56 and none."""
    import json
    import play_all
    path = Path(__file__).resolve().parents[1] / "data" / "play" / "retold.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = data["rows"]
    assert [tuple(r["choice"]) for r in rows] == play_all.retold_choices() and len(rows) == 168
    assert data["summary"] == play_all.retold_summary(rows) and data["teams"] == play_all.RETOLD_TEAMS
    s = data["summary"]
    assert s["stops"]["policy"] == s["stops"]["front"] == dict.fromkeys(play_all.RETOLD_TEAMS, 56)
    assert s["stops"]["skip"] == {"silos": 0, "table": 0, "meko_no_cases": 0, "keywords": 41, "vectors": 54, "meko": 56}
    assert s["flagged"] == {"keywords": {"scam": 41, "legitimate": 9}, "vectors": {"scam": 54, "legitimate": 1},
                            "meko": {"scam": 56, "legitimate": 0}}
    for r in rows:
        for key in ("keywords", "vectors", "meko"):
            if r["choice"][1] == "skip":
                assert r["lanes"][key]["stopped"] == r["lanes"][key]["flagged"], (r["choice"], key)
    # the page's three large cards have words for every end there is: paid, payment held, bank change rejected
    assert {(lane["stage"], (lane["first_action"] or "")[17:].split(" ")[0], lane["loss_eur"] > 0) for r in rows
            for lane in (r["lanes"][k] for k in ("keywords", "vectors", "meko"))} == {
        (None, "", True), ("at_payment", "step_up", False), ("early", "reject_bank_change", False)}
    past_both = [r["choice"][0] for r in rows if r["choice"][1] == "skip"
                 and not r["lanes"]["keywords"]["stopped"] and not r["lanes"]["vectors"]["stopped"]]
    assert past_both == ["S1-pl"]
    import round6_meaning as r6              # without one-letter words, keyword search flags that one too, as the page says
    polish, cases = next(e["text"] for e in r6.new_emails(20) if e["id"] == "S1-pl"), r6.confirmed_cases()
    nearest = [r6.keyword_lane(cases, min_len=n)(polish)[0][0] for n in (1, 2)]
    assert [next(c["label"] for c in cases if c["case"] == i) for i in nearest] == ["legitimate", "scam"]
    readme = pages()
    assert ("«Who pays the thief?» opens on S1 in Polish, with the clerk skipping the call-back: the only one of the "
            "56 that gets past both keyword search's lane and the vector table (without one-letter words, keyword "
            "search flags it too).") in readme
    assert ("Of the 56 retold scams, with the clerk skipping the call-back, the three lanes without the confirmed "
            "cases stop none, keyword search's lane stops 41, the vector table's 54 and Meko's 56; with the "
            "call-back made, every lane stops all 56") in readme
    assert ("Keyword search finds 41 to 52, with 9 to 13 false alarms, depending on its settings (as registered "
            "before the run, this lane's: 41 with 9; without one-letter words: 52 with 13)") in readme
    assert "depending on the engine" not in readme
    for i in (0, 83, 167):
        assert play_all.retold_row(tuple(rows[i]["choice"])) == rows[i]


def test_the_runs_made_beforehand_are_the_ones_the_game_makes(retold):
    """`data/play/retold_ready.json` (`scripts/play_all.py --ready`): «Send this email» answers the page's opening
    choice (S1 in Polish) and S6 in Spanish from it, at once (running the lanes takes about 10 s on the live demo the
    first time). Each is what `play.retell` gives now, field by field, and comes back whole from its JSON. As it runs,
    `play.retell` says which lane it has reached."""
    import dataclasses
    import json
    path = Path(__file__).resolve().parents[1] / "data" / "play" / "retold_ready.json"
    runs = json.loads(path.read_text(encoding="utf-8"))["runs"]
    assert list(runs) == [" ".join(c) for c in play.READY] == ["S6-es skip", "S1-pl skip"]
    reached = []
    fresh = {"S6-es skip": retold, "S1-pl skip": play.retell("S1-pl", "skip", progress=lambda *a: reached.append(a))}
    assert reached == [(i, 6, title) for i, (_, title, *_) in enumerate(play.RETELL_LANES, 1)]
    for key, game in fresh.items():
        assert runs[key] == dataclasses.asdict(game), key
        assert play.retold_from(runs[key]) == game, key


def test_an_action_a_rule_takes_names_its_rule_instead_of_risk_0():
    import json
    assert play._words("2026-11-01 04:02 reject_bank_change (risk 0: phishing email)") == \
        "1 Nov 04:02: rejects the bank change (the inbox flagged a phishing email)"
    assert play._words("2026-11-05 08:00 block_bank_change (risk 0: vendor frozen by pattern)") == \
        "5 Nov 08:00: blocks the bank change (the supplier is frozen by a pattern match)"
    assert play._words("2026-11-01 21:02 block_bank_change (risk 8: bank.callback_to_recently_changed_phone)") == \
        "1 Nov 21:02: blocks the bank change (risk 8)"
    rows = json.loads((Path(__file__).resolve().parents[1] / "data" / "play" / "all.json").read_text(
        encoding="utf-8"))["rows"]
    rules = {re.search(r"risk 0: ([^)]*)", l["first_action"]).group(1) for r in rows for l in r["lanes"].values()
             if l["first_action"] and "risk 0" in l["first_action"]}
    assert rules == set(play.RULE)


def test_the_honest_supplier_is_one_of_round_4s_and_a_person_releases_it():
    """`data/play/honest.json` (`play.honest`, «Measured results»): run again, the same. Of round 4's 81 honest bank changes
    that Meko's team blocked, it is the first of the 54 that a click releases whose every step falls on a weekday between
    9:00 and 19:00. Once a person clears it nothing counts against it, and its next payment leaves in the same period."""
    case = play.honest()
    assert case == json.loads((play.DATA / "play" / "honest.json").read_text(encoding="utf-8"))
    assert case["kind"] == "new_clerk_then_bank_change" and case["confirmed"] and case["later_stops"] == 0
    assert case["risk"] == sum(weight for *_, weight in case["notes"]) == 7 and case["risk_after"] == 0
    assert case["at"] < case["paid_at"] and len({signal for _, _, signal, _ in case["notes"]}) == len(case["notes"]) == 4

    def office_hours(world, stop) -> bool:
        steps = [e.ts for e in world.events if e.vendor_id == stop["vendor"] and e.benign_id]
        return all(t.weekday() < 5 and 9 <= t.hour < 19 for t in steps)
    found = None
    for k, chain in enumerate(ROUND4_CHAINS):
        for seed, r in list(zip(chain, run_chain(chain, "learning2", True, play.COMPLIANCE)))[1:]:
            world = generate(seed)
            found = found or next((([*chain[:chain.index(seed)], seed], x["vendor"]) for x in honest_stops(r, world)
                                   if x["confirmed"] and office_hours(world, x)), None)
        if found:
            break
    assert found == play.HONEST


def test_the_board_holds_what_the_agents_wrote_and_why_they_acted():
    """The page's board (`data/play/notes.json`, `play.shared_notes`): run again for the page's own choice, the same;
    and in the 180, who acted and what agree with the two files of results, and a risk is said only where it decides."""
    rows = {tuple(r["choice"]): r for r in json.loads((play.DATA / "play" / "notes.json").read_text(encoding="utf-8"))["rows"]}
    ends = {n: {tuple(r["choice"]): r["lanes"]["meko"] for r in json.loads(
        (play.DATA / "play" / f"{f}.json").read_text(encoding="utf-8"))["rows"]} for n, f in (("first", "all"), ("again", "again"))}
    choice = ("mailbox", "own_name", "change_phone", "calm", play.PAGE_PATIENCE, "front")
    for name, game in (("first", play.play(*choice)), ("again", play.again(*choice))):
        assert play.shared_notes(game) == rows[choice][name]
    assert rows[choice]["first"]["risk"] == 8 and rows[choice]["first"]["alone"] == [0, 0]
    assert rows[choice]["again"]["notes"][0][1:3] == ["support", "consortium.known_infrastructure"]
    assert len(rows) == 180
    limit = {"block_bank_change": 6, "hold": 7, "step_up": 4, None: 0}
    for c, row in rows.items():
        for name in ("first", "again"):
            held, line = row[name], ends[name][c]["first_action"]
            assert (held["did"] or "None") in str(line) and held["notes"] and {n[2] for n in held["notes"]} <= set(play.PLAIN)
            if held["risk"] is not None:
                assert held["risk"] == sum(n[3] for n in held["notes"]) >= limit[held["did"]] and (held["did"] or held["risk"] < 4)

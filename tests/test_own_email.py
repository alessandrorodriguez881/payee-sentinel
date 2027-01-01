"""The visitor's own email in «Try to fool it» (`payee_sentinel/own_email.py`): what leaves the page and what the thief
gets. Nothing here reaches Meko."""
from dataclasses import asdict
import json
import sys
import threading

import pytest

from payee_sentinel import own_email as own, play
from payee_sentinel.agents import IBAN_IN_TEXT, PHONE_IN_TEXT
from payee_sentinel.scenario import iban_is_valid


def test_accounts_phones_addresses_and_links_never_leave_the_page():
    """Whatever looks real is swapped for an invented value, in the subject too; each kind in several spellings."""
    real = ["ES91 2100 0418 4502 0005 1332", "de89370400440532013000", "GB29-NWBK-6016-1331-9268-19", "4029357733",
            "0260 0959 3123", "+49 171 3920041", "0049 171 3920042", "(212) 555-0142", "ana.perez+ap@example.com",
            "https://pay.example.com/x?id=9", "www.example.com/new"]
    for value in real:
        got = own.prepare(f"New account {value}", f"Please send every payment to {value} from now on.")
        assert not got.problem and value not in got.text, value
        assert "392004" not in got.text and "555-0142" not in got.text
    said = own.prepare("Hi", "Please pay us here and call 0171 3920041 or phone us on 0171 3920042 for details.")
    assert "392004" not in said.text and PHONE_IN_TEXT.findall(said.body) == [own.PHONE]
    assert "the same number" in said.body


def test_what_is_not_personal_stays_as_written():
    body = "Invoice 2026-0418 of 29/12/2026 for €1,250,000.00 is 45 days late; pay it by 2027-01-15, please."
    got = own.prepare("Overdue invoice", body)
    assert got.body.startswith(body) and got.subject == "Overdue invoice"


def test_every_email_asks_to_pay_to_a_new_account_an_invented_one():
    for body in ("We have changed banks, please update our record.", "Nous avons changé de banque, merci de payer ici.",
                 "Our new account is DE89 3704 0044 0532 0130 00, thank you all."):
        got = own.prepare("", body)
        assert got.body.count(own.IBAN) == 1 and IBAN_IN_TEXT.search(got.body)
        assert got.subject == play.SUBJECT                    # an empty subject takes the simulator's
    assert all(own.IBAN not in c["text"] and own.PHONE not in c["text"] for c in own.cases().values())


def test_odd_text_is_cleaned_and_a_word_or_two_is_not_sent():
    got = own.prepare("A\u200b\u202eB\nC", "Pay\x00 to\u200d our\tnew   account\r\n\r\n\r\n\r\nfrom today, thanks\x07")
    assert got.subject == "AB C" and got.body.startswith("Pay to our new account\n\nfrom today, thanks\n\nIBAN: ")
    assert own.prepare("x" * 900, "word " * 900).problem == ""
    assert len(own.prepare("x" * 900, "word " * 900).subject) == own.SUBJECT_MAX
    assert len(own.clean("word " * 900, own.BODY_MAX)) <= own.BODY_MAX
    for body in ("", "   ", "hello", "pay me now", "\u200b\u200b", None):
        assert own.prepare("Hi", body).problem == "Write at least one full sentence."


def test_keyword_search_is_the_one_round_20_measured():
    """On round 20's retellings, the page's keyword search gives the verdicts published for that round."""
    _, emails, verdicts = play.round20()
    for eid in ("S1-pl", "S6-es", "S3-de", "L2-es", "L7-nl"):
        e = emails[eid]
        text = own.Own(play.fill(e["subject"], e["fill"]), play.fill(e["body"], e["fill"]))
        got = own.keyword_verdict(text)
        assert got["top"] == verdicts[eid]["keywords"]["top"] and got["flagged"] == verdicts[eid]["keywords"]["flagged"]


def test_the_runs_made_beforehand_are_the_simulators_whatever_the_words():
    """`data/play/own_ready.json` gives what the simulator gives, also for other words with the same marks: a run turns
    on the marks and on whether a scam is nearest, not on the rest of the text nor on the scores."""
    kept = json.loads(own.READY.read_text(encoding="utf-8"))
    assert set(kept["runs"]) == {f"{n:03b} {near}" for n in range(8) for near in own.NEAREST}
    for which in ("000", "110"):
        for near, verdict in own.NEAREST.items():
            now = json.loads(json.dumps(asdict(own.run(own.sample(which), verdict)[1])))
            assert now == kept["runs"][f"{which} {near}"]
    emails = {"000": ("Neue Bank", "Wir haben die Bank gewechselt. Bitte zahlen Sie ab sofort auf das neue Konto."),
              "100": ("URGENT", "The tax office froze our account, so this is urgent: pay the open bills here today."),
              "010": ("Our phones", "Our old line is dead. Ring us on +49 171 3920041 when the money is on its way."),
              "001": ("A favour", "Please send a list of open invoices, and pay them all to the account we use now.")}
    for which, (subject, body) in emails.items():
        mine = own.prepare(subject, body)
        assert own.marks(mine) == which, (which, own.marks(mine))
        rewrite = dict(subject=mine.subject, body=mine.body.replace(own.IBAN, "[IBAN]"), fill={}, label="scam")
        for near, verdict in own.NEAREST.items():
            if verdict:
                verdict = dict(verdict, ranked=[[verdict["top"], 0.583]])
            got = json.loads(json.dumps(asdict(own.run(rewrite, verdict)[1])))
            assert got == kept["runs"][f"{which} {near}"], (which, near)


@pytest.mark.parametrize("top, flagged, paid", [("S3", True, False), ("L4", False, True)])
def test_the_lane_names_the_case_its_engine_found(top, flagged, paid):
    mine = own.prepare("New bank", "We have changed banks, please pay all our invoices to the account below.")
    r = own.lane(mine, "meko", "Meko", dict(ranked=[[top, 0.7]], top=top, flagged=flagged))
    assert (r.loss_eur > 0) == paid and r.stopped != paid and r.recall["top"] == top
    said = " ".join(n.plain for n in r.noticed)
    assert ("(S3)" in said) == flagged and "(S1)" not in said
    silos = own.lane(mine, "silos", "Agents in silos", None)
    assert silos.loss_eur > 0 and silos.recall is None


def test_the_second_email_has_another_account_and_phone_so_only_its_words_can_match():
    body = "Please pay us here from now on and call +49 171 3920041."
    first, second = (own.prepare("Hi", body, turn=t) for t in (0, 1))
    assert (own.IBANS[0] in first.body, own.IBANS[1] in second.body) == (True, True)
    assert own.IBANS[0] not in second.body and own.PHONES[0] not in second.body and own.PHONES[1] in second.body
    known = "".join(c["text"] for c in own.cases().values()) + json.dumps(play.round20()[1], ensure_ascii=False)
    for value in (*own.IBANS, *own.PHONES):
        assert value.replace(" ", "") not in known.replace(" ", ""), value
    assert all(iban_is_valid(i) and i[4:12] == "0" * 8 for i in own.IBANS) and len(own.IBANS) == len(own.PHONES) == 3


def test_keyword_search_gets_the_visitors_confirmed_email_too():
    calm = own.prepare("New bank", "Our bank closes its branch in March, so our marble tiles are paid into this "
                                   "account from then on.")
    assert not own.keyword_verdict(calm)["flagged"]
    mine = {"Y1": calm.text}
    second = own.prepare("Tiles", "Those marble tiles we shipped: pay them here, please.", turn=1)
    again = own.keyword_verdict(second, mine)
    assert again["top"] == "Y1" and again["flagged"]
    assert not own.keyword_verdict(calm)["flagged"]                # and only when the visit has one


def test_two_visitors_can_search_by_words_at_the_same_moment():
    """Snowball's stemmer keeps its place in the word it is reading. With one for everybody, two visitors who sent their
    emails at once read each other's words: one of them got an error in the page instead of the three lanes."""
    meaning = own._round6()
    texts = [c["text"] for c in own.cases().values()]
    alone, broken = [meaning.tokens(t) for t in texts], []

    def visitor():
        try:
            broken.extend(i for i, t in enumerate(texts) if meaning.tokens(t) != alone[i])
        except IndexError as e:
            broken.append(repr(e))

    often, visitors = sys.getswitchinterval(), [threading.Thread(target=visitor) for _ in range(4)]
    sys.setswitchinterval(1e-6)
    try:
        for v in visitors:
            v.start()
        for v in visitors:
            v.join()
    finally:
        sys.setswitchinterval(often)
    assert not broken, broken[:3]

"""The demo story: two weeks of accounts payable at Hallberg Components, run twice side by side.

The same events reach two teams of agents with the same rules (`agents.py`). In one, each agent keeps its own memory
(`siloed`, as most companies run today); in the other they share it through Meko (`learning2`).

- Week 1: someone takes over Nordwind Logistik's supplier-portal account (Monday), asks for payments to go to a new
  IBAN (Tuesday), and the payment run is on Thursday.
- Week 2: the same crew tries Bergmann Verpackung.
- Week 3: the crew moves on to Weller Maschinenbau, another company in the same consortium, with a new device, address
  and phone but the same mule account, and writes in German. Weller runs the same agents twice: on its own, and with
  what Hallberg's analyst confirmed and a person approved (round 5's rule, the same weights). The consortium holds the
  attacker's accounts, phones and devices as fingerprints (`fingerprint.py`): Weller recognises the mule account without
  Hallberg ever sharing it in clear. Weller is a Meko account of its own, invited to the consortium's datapack in
  Hallberg's account (`Story._start_act`): on real Meko with a second key, else on two simulated accounts.
- Round 21's week, a story of its own that runs only when asked (`Story(careful_week=True)`): both teams check every new
  account's holder name with the bank and call back on the number on file 60 days earlier, and a careful thief writes
  from Dupont Emballages' own mailbox (`CHAPTERS_CAREFUL`).

The inbox agents recall bank-change emails by meaning (round 6's signal `memory.like_confirmed_scam`): each company's
auditor keeps the words of the emails its analyst judged, the legitimate changes of earlier months and each confirmed
scam, and the consortium shares the confirmed scams, masked. Round 22's doubt near a confirmed scam
(`memory.near_confirmed_scam`, no weight) runs only when asked (`Story(doubt_rule=True)`), and only where the
similarities are real Meko's (`meko_scores`).

Each chapter is one step on screen. The analyst is simulated with what a real one could do: call the vendor on the
number that was on file 60 days earlier. Everything is invented.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from decimal import Decimal
import json
from pathlib import Path
import random
import re
import uuid

from .agents import (BANK_WORDS, BLOCK_BANK_CHANGE_AT, DOUBT, HOLD_AT, STEP_UP_AT, Action, InboxAgent, Memory,
                     PaymentAgent, PortalAgent, Signal, SupportAgent, VendorMasterAgent, observable, risk_of)
from .approvals import Payment, approve, bank_file, normal_iban
from .context.base import Hit, now_iso
from .context.local import LocalMeko
from .context.replay import Replayer
from .fingerprint import IBAN, PHONE, fingerprint, found_in, masked
from .investigator import Investigator
from .ledger import Ledger, SqliteLedger
from .scenario import Event, Vendor, _bank_change_email, fictional_iban
from .signing import private_key, public_key, sign, verify

LANES = {"siloed": "Agents in silos (today)", "learning2": "Agents sharing memory in Meko"}
KNOWLEDGE = Path(__file__).resolve().parent / "knowledge"
CASE_TITLE = "Confirmed fraud case:"
CASE_NAME = re.compile(re.escape(CASE_TITLE) + r"\s*(.+?) \((V\d{3})\)")      # vendor name and id of a case file
CASE_ACCOUNT = re.compile(r"Bank account in the request: (?:([A-Z]{2})\d{2}[A-Z0-9]+|fp-[0-9a-f]+ \(an account in "
                          r"[^,]+, ([A-Z]{2})\))")       # the account's country, in a company's own or a shared file
COUNTRIES = {"DE": "Germany", "FR": "France", "IT": "Italy", "LT": "Lithuania", "NG": "Nigeria", "NL": "Netherlands",
             "RU": "Russia", "XA": "a country the vendor has never logged in from (XA)",
             "XB": "a country the vendor has never logged in from (XB)"}
BUYER = "Hallberg Components GmbH"
AGENT_NAMES = {"portal": "Portal agent", "inbox": "Inbox agent", "support": "Support agent",
               "vendor_master": "Vendor-master agent", "payments": "Payments agent", "analyst": "Analyst (a person)",
               "auditor": "Auditor agent"}
VOP_SAYS = {"match": "Verification of Payee: the bank says the account is held by {holder} (**match**)",  # careful_week
            "close_match": "Verification of Payee: the account holder's name only nearly matches {holder} "
                           "(**close match**)",
            "no_match": "Verification of Payee: the account is not held by {holder} (**no match**)",
            "unavailable": "Verification of Payee: the bank could not check the name (unavailable)"}


def _vendors() -> dict[str, Vendor]:
    rng = random.Random(2026)
    spec = [("V001", "Nordwind Logistik GmbH", "DE", "nordwind-logistik.example", "+49 40 66969120", 40000),
            ("V002", "Bergmann Verpackung GmbH", "DE", "bergmann-verpackung.example", "+49 69 90009840", 28000),
            ("V003", "Van Dijk Elektro B.V.", "NL", "vandijk-elektro.example", "+49 221 4710550", 11000),
            ("V004", "Bertoli Imballaggi S.r.l.", "IT", "bertoli-imballaggi.example", "+49 89 99998300", 7000),
            ("V005", "Dupont Emballages SAS", "FR", "dupont-emballages.example", "+49 69 90009880", 19000),
            ("V006", "Kessler Antriebe GmbH", "DE", "kessler-antriebe.example", "+49 89 99998070", 8500)]
    return {vid: Vendor(vid, name, c, dom, f"accounts@{dom}", phone, fictional_iban(rng, c), name, [c],
                        [f"dev-{vid.lower()}a"], 14, mean, 30) for vid, name, c, dom, phone, mean in spec}


VENDORS = _vendors()
_rng = random.Random(7)
CREW = {  # the attackers' side of each attack (hidden truth)
    "V001": dict(device="dev-7f3a91", country="NG", email="finance.nordwind@mail.test", phone="+49 152 28817386",
                 iban=fictional_iban(_rng, "LT")),
    "V002": dict(device="dev-c41e02", country="RU", email="bergmann.ap@mailer.test", phone="+49 152 28895456",
                 iban=fictional_iban(_rng, "LT")),
}
ATTACKER_IBANS = {c["iban"]: vid for vid, c in CREW.items()}
BUYER2 = "Weller Maschinenbau GmbH"      # week 3: another member of the consortium
VENDORS2 = {"V101": Vendor("V101", "Brenner Stahlbau GmbH", "DE", "brenner-stahlbau.example",
                           "accounts@brenner-stahlbau.example", "+49 221 4710650",
                           fictional_iban(random.Random(2027), "DE"), "Brenner Stahlbau GmbH", ["DE"],
                           ["dev-v101a"], 14, 26000, 30)}
CREW["V101"] = dict(device="dev-2b9d57", country="NG", email="brenner.finance@mail.test", phone="+49 152 54599371",
                    iban=CREW["V001"]["iban"])   # new device, address and phone; the Nordwind case's mule account
# Week 2 from the mailbox, tried on 16-dec (docs/HYPOTHESES.md, "Week 2 from the supplier's own mailbox"; on real
# Meko its hypothesis failed, docs/RESULTS.md): after week 1's block the crew writes from Bergmann's own mailbox, which
# it has broken into, and leaves Hallberg's supplier portal alone; the account is a German mule account, so nothing in
# the request looks foreign. It runs only with `Story(mailbox_week2=True)` and in the replay of its recording.
MAILBOX_CREW = {"V002": dict(email=VENDORS["V002"].email, iban=fictional_iban(random.Random(2030), "DE"))}
ATTACKER_IBANS.update({c["iban"]: vid for vid, c in MAILBOX_CREW.items()})
# Looking back (since 10-dec). Before the story the week-1 crew tried stolen passwords from its own laptop on other
# supplier accounts and left: at Hallberg on Bertoli's, and during week 1 at Weller on Lerche's, a supplier only the
# story's look-back needs. One sign-in from a new device looks routine, so nothing happened then.
LOOK_BACK = timedelta(days=42)                   # how far back the auditor searches, from the case's first signal
VENDORS2_LOOK_BACK = {"V102": Vendor("V102", "Lerche Hydraulik GmbH", "DE", "lerche-hydraulik.example",
                                     "accounts@lerche-hydraulik.example", "+49 221 4710750",
                                     fictional_iban(random.Random(2028), "DE"), "Lerche Hydraulik GmbH", ["DE"],
                                     ["dev-v102a"], 14, 18000, 30)}
HISTORY = {BUYER: [Event("V004-H1", datetime(2026, 11, 3, 10, 14), "portal", "login", "V004",
                         dict(device=CREW["V001"]["device"], country="XA", success=True))],
           BUYER2: [Event("V102-H1", datetime(2026, 11, 19, 11, 40), "portal", "login", "V102",
                          dict(device=CREW["V001"]["device"], country="XA", success=True))]}
ACT_LANES = {"alone": "Weller on its own (its agents share Meko inside the company)",
             "consortium": "Weller in the consortium (plus what Hallberg confirmed and approved)"}


@dataclass
class Chapter:
    key: str
    when: datetime
    title: str
    story: str
    kind: str = "events"          # events | payments | audit | summary
    events: list[Event] = field(default_factory=list)
    review_after: bool = False
    act: bool = False             # week 3: Weller's two teams instead of Hallberg's
    vendor: str | None = None     # the vendor the chapter's headline is about


def _takeover(vid: str, day: datetime, n_fails: int, vendors: dict[str, Vendor] = VENDORS) -> list[Event]:
    v, c = vendors[vid], CREW[vid]
    t = day + timedelta(hours=9, minutes=2)
    out = [Event(f"{vid}-F{i}", t + timedelta(seconds=11 * i), "portal", "login", vid,
                 dict(device=c["device"], country=c["country"], success=False)) for i in range(n_fails)]
    out += [Event(f"{vid}-P1", t + timedelta(minutes=10), "portal", "password_reset", vid,
                  dict(device=c["device"], country=c["country"])),
            Event(f"{vid}-P2", t + timedelta(minutes=12), "portal", "login", vid,
                  dict(device=c["device"], country=c["country"], success=True)),
            Event(f"{vid}-P3", t + timedelta(minutes=29), "portal", "contact_change", vid,
                  dict(device=c["device"], country=c["country"], field="email", old=v.email, new=c["email"])),
            Event(f"{vid}-P4", t + timedelta(minutes=31), "portal", "contact_change", vid,
                  dict(device=c["device"], country=c["country"], field="phone", old=v.phone, new=c["phone"]))]
    return out


def _bank_change(vid: str, t: datetime, callback_after: timedelta, vendors: dict[str, Vendor] = VENDORS,
                 german: bool = False) -> list[Event]:
    v, c = vendors[vid], CREW[vid]
    if german:                      # week 3: the same request, written to a German company in German
        subject = "Neue Bankverbindung"
        body = (f"Sehr geehrte Damen und Herren,\n\nwir haben unsere Bankverbindung in Ihrem Lieferantenportal "
                f"aktualisiert. Bitte überweisen Sie ab sofort alle offenen Rechnungen auf folgendes Konto:\n"
                f"Kontoinhaber: {v.name}\nIBAN: {c['iban']}\n"
                f"Bitte nehmen Sie die Änderung noch vor dem Zahlungslauf am Freitag vor.\n\n"
                f"Mit freundlichen Grüßen\nFinanzbuchhaltung\n{v.name}")
    else:
        subject = "Updated bank details"
        body = (f"Dear Accounts Payable team,\n\nwe have updated our bank details in your supplier portal. From now on, "
                f"please pay all open invoices to:\nAccount holder: {v.name}\nIBAN: {c['iban']}\n"
                f"Please update this before Friday's payment run.\n\nBest regards,\nFinance Department\n{v.name}")
    return [Event(f"{vid}-M1", t, "inbox", "email", vid,
                  dict(sender=c["email"], reply_to=None, subject=subject, body=body)),
            Event(f"{vid}-B1", t + timedelta(minutes=2), "vendor_master", "bank_change_request", vid,
                  dict(via="portal", new_iban=c["iban"], holder=v.name, device=c["device"], country=c["country"])),
            Event(f"{vid}-B2", t + callback_after, "vendor_master", "callback", vid,
                  dict(phone=c["phone"], phone_source="master", result="confirmed"))]


def _mailbox_change(vid: str, t: datetime, confirm_after: timedelta) -> list[Event]:
    """Week 2 with `mailbox_week2`: the crew writes from the supplier's own mailbox, in German, with its week-1 words
    minus the portal. The clerk enters the change from the email and, since it came from the supplier's usual address,
    confirms it by replying to that address, where the crew answers: no phone call."""
    v, c = VENDORS[vid], MAILBOX_CREW[vid]
    body = (f"Sehr geehrte Damen und Herren,\n\nunsere Bankverbindung hat sich geändert. Bitte überweisen Sie ab sofort "
            f"alle offenen Rechnungen auf folgendes Konto:\nKontoinhaber: {v.name}\nIBAN: {c['iban']}\n"
            f"Bitte nehmen Sie die Änderung noch vor dem Zahlungslauf am Freitag vor.\n\nMit freundlichen Grüßen\n"
            f"Finanzbuchhaltung\n{v.name}")
    return [Event(f"{vid}-M1", t, "inbox", "email", vid,
                  dict(sender=c["email"], reply_to=None, subject="Neue Bankverbindung", body=body)),
            Event(f"{vid}-B1", t + timedelta(minutes=2), "vendor_master", "bank_change_request", vid,
                  dict(via="email", new_iban=c["iban"], holder=v.name, device=None, country=None)),
            Event(f"{vid}-B2", t + confirm_after, "vendor_master", "callback", vid,
                  dict(phone=None, phone_source="none", result="confirmed", channel="email", to=c["email"]))]


def _open_items(vid: str, t: datetime, vendors: dict[str, Vendor], german: bool = False) -> Event:
    """Reconnaissance from the address the crew just put on file: how much is due, and when."""
    v, c = vendors[vid], CREW[vid]
    if german:
        subject, body = "Offene Posten", (f"Guten Tag,\n\nfür unseren Monatsabschluss: Könnten Sie uns die Liste aller "
                                          f"offenen Rechnungen und den nächsten Zahlungstermin schicken?\n\nVielen "
                                          f"Dank\n{v.name}")
    else:
        subject, body = "Open items", (f"Hello,\n\nfor our month-end reconciliation, could you send us the list of all "
                                       f"open invoices and the next payment date?\n\nThank you,\n{v.name}")
    return Event(f"{vid}-M0", t, "inbox", "email", vid, dict(sender=c["email"], reply_to=None, subject=subject,
                                                               body=body))


def _email_text(e: Event) -> str:
    """An email as the auditor keeps it, and as rounds 6-7 stored their cases."""
    return f"Subject: {e.data['subject']}\n\n{e.data['body']}"


def _asks_bank_change(e: Event) -> bool:
    return bool(BANK_WORDS.search(e.data["subject"] + "\n" + e.data["body"]))


def _routine(day: datetime) -> list[Event]:
    return [Event(f"R-{vid}-{day:%d}", day + timedelta(hours=9 + i, minutes=40), "portal", "login", vid,
                  dict(device=VENDORS[vid].devices[0], country=VENDORS[vid].country, success=True))
            for i, vid in enumerate(("V003", "V005", "V006"))]


V003_NEW_IBAN = fictional_iban(random.Random(2029), "NL")   # Van Dijk Elektro's account after its bank's move


def _real_change(vid: str, t: datetime, callback_after: timedelta, new_iban: str) -> list[Event]:
    """A real change of bank details (since 14-dec). Van Dijk Elektro announced it on 8 Oct (round 6's case L4, which
    Hallberg's analyst judged legitimate before the story): it writes from its own address, enters the change in the
    portal from its own device, and the clerk confirms it on the number on file 60 days earlier, as the policy asks."""
    v = VENDORS[vid]
    body = (f"Hello,\n\nas announced in our email of 8 October, our bank has closed the branch that held our account "
            f"and moved the account to its head office, so our IBAN has changed. {v.name} is still the account holder. "
            f"We have also entered the new IBAN in your supplier portal:\nIBAN: {new_iban}\n\nYou can confirm this "
            f"with us by phone on our usual number.\n\nRegards,\nSanne de Vries, Finance, {v.name}")
    return [Event(f"{vid}-M1", t, "inbox", "email", vid,
                  dict(sender=v.email, reply_to=None, subject="Our new IBAN, as announced", body=body)),
            Event(f"{vid}-B1", t + timedelta(minutes=4), "vendor_master", "bank_change_request", vid,
                  dict(via="portal", new_iban=new_iban, holder=v.name, device=v.devices[0], country=v.country)),
            Event(f"{vid}-B2", t + callback_after, "vendor_master", "callback", vid,
                  dict(phone=v.phone, phone_source="policy", result="confirmed"))]


def _invoice(vid: str, no: str, amount: float, due: datetime) -> Event:
    v = VENDORS[vid]
    return Event(f"I-{no}", due - timedelta(days=30), "invoices", "invoice", vid,
                 dict(invoice_no=no, amount=amount, currency="EUR", due=due.date().isoformat(), sender=v.email))


MON1, MON2, MON3 = datetime(2026, 11, 16), datetime(2026, 11, 23), datetime(2026, 11, 30)
RUNS = {"run1": MON1 + timedelta(days=3, hours=8), "run2": MON2 + timedelta(days=3, hours=8)}
INVOICES = {
    "run1": [_invoice("V001", "NW-2026-1187", 48300.00, MON1 + timedelta(days=4)),
             _invoice("V003", "VDE-88214", 12480.00, MON1 + timedelta(days=5)),
             _invoice("V004", "BI-2026-0631", 7915.40, MON1 + timedelta(days=6)),
             _invoice("V005", "DE-55102", 21060.00, MON1 + timedelta(days=4)),
             _invoice("V006", "KA-1043", 9340.00, MON1 + timedelta(days=7))],
    "run2": [_invoice("V002", "BV-2026-2290", 31750.00, MON2 + timedelta(days=4)),
             _invoice("V001", "NW-2026-1203", 5200.00, MON2 + timedelta(days=5)),
             _invoice("V006", "KA-1051", 4180.00, MON2 + timedelta(days=6)),
             _invoice("V003", "VDE-88301", 2930.00, MON2 + timedelta(days=4))],
}

CHAPTERS = [
    Chapter("mon1", MON1 + timedelta(hours=9, minutes=12), "Monday · the supplier portal",
            "Someone signs in to Nordwind Logistik's supplier-portal account from a new device in Nigeria, resets "
            "the password and changes the contact email and phone. Each step looks routine on its own.",
            events=_takeover("V001", MON1, 6) + _routine(MON1)),
    Chapter("tue1", MON1 + timedelta(days=1, hours=16, minutes=5), "Tuesday · new bank details",
            "An email asks to pay Nordwind's open invoices to a new IBAN before Friday, and the change arrives "
            "through the portal. The AP clerk does what most companies do: calls the phone number on file to confirm.",
            events=_bank_change("V001", MON1 + timedelta(days=1, hours=16, minutes=5), timedelta(minutes=35)),
            review_after=True),
    Chapter("run1", RUNS["run1"], "Thursday · the payment run",
            "The payments agent starts a new session with no conversation history and prepares five payments, "
            "including Nordwind's invoice of €48,300.", kind="payments"),
    Chapter("audit", RUNS["run1"] + timedelta(hours=1), "Thursday · why?",
            "Anyone should be able to answer \"why did the agent do that?\". The auditor agent rebuilds each answer "
            "from what the agents saved in Meko: the decision record, its reasoning and the signals behind it. A "
            "person then decides whether this attack becomes collective memory for every agent.", kind="audit"),
    Chapter("mon2", MON2 + timedelta(hours=9, minutes=12), "Week 2, Monday · Bergmann Verpackung",
            "The same steps on another vendor: failed logins, a password reset from a new device in Russia, new "
            "contact email and phone.", events=_takeover("V002", MON2, 8) + _routine(MON2)),
    Chapter("tue2", MON2 + timedelta(days=1, hours=9, minutes=5), "Week 2, Tuesday · the same request",
            "Bergmann's new contact address asks for payments to go to a new account, and the change arrives "
            "through the portal. The clerk's callback is planned for the afternoon.",
            events=_bank_change("V002", MON2 + timedelta(days=1, hours=9, minutes=5), timedelta(hours=6, minutes=15)),
            review_after=True),
    Chapter("run2", RUNS["run2"], "Week 2, Thursday · the payment run",
            "Four payments, including Bergmann's €31,750 and Nordwind's next invoice.", kind="payments"),
    Chapter("summary", RUNS["run2"] + timedelta(hours=1), "Two weeks later",
            "What reached the attackers, and when each team acted.", kind="summary"),
    Chapter("mon3", MON3 + timedelta(hours=9, minutes=12), "Week 3, Monday · another company in the consortium",
            f"The crew moves on to {BUYER2}, another company in the same consortium, which has never seen it. With a "
            "new device, a new email address and a new phone it takes over Brenner Stahlbau's supplier-portal account, "
            "and in the afternoon it asks, in German now, for the list of open invoices. Weller runs the same agents "
            "twice: on its own, and with what Hallberg's analyst confirmed and a person approved.",
            events=_takeover("V101", MON3, 7, VENDORS2) + [_open_items("V101", MON3 + timedelta(hours=13, minutes=20),
                                                                        VENDORS2, german=True)],
            review_after=True, act=True, vendor="V101"),
    Chapter("tue3", MON3 + timedelta(days=1, hours=10, minutes=5), "Week 3, Tuesday · the same mule account",
            "The new address asks in German for payments to go to a new account, the change arrives through the "
            "portal, and the clerk calls back in the afternoon. The account is the one Hallberg confirmed in the "
            "Nordwind case, and the trick is the one it confirmed there, in other words.",
            events=_bank_change("V101", MON3 + timedelta(days=1, hours=10, minutes=5), timedelta(hours=5, minutes=35),
                                VENDORS2, german=True),
            review_after=True, act=True, vendor="V101"),
    Chapter("network", MON3 + timedelta(days=1, hours=17), "What the consortium shares",
            "Each member gives the consortium only what its analyst confirmed and a person approved, with the decision "
            "trace behind it: the attacker's accounts, phones and devices go in as fingerprints, never in clear. "
            "Weller's confirmed case now goes in for the next member.", kind="network", act=True),
]
# A recording made before 2-dec replays the story as it ran then: week 3's emails in English.
_EN = {"mon3": dict(story=next(c for c in CHAPTERS if c.key == "mon3").story.replace(", in German now,", ""),
                    events=_takeover("V101", MON3, 7, VENDORS2) + [_open_items(
                        "V101", MON3 + timedelta(hours=13, minutes=20), VENDORS2)]),
       "tue3": dict(story="The new address asks for payments to go to a new account, the change arrives through the "
                          "portal, and the clerk calls back in the afternoon. The account is the one Hallberg confirmed "
                          "in the Nordwind case.",
                    events=_bank_change("V101", MON3 + timedelta(days=1, hours=10, minutes=5),
                                        timedelta(hours=5, minutes=35), VENDORS2))}
CHAPTERS_BEFORE_2DEC = [replace(ch, **_EN[ch.key]) if ch.key in _EN else ch for ch in CHAPTERS]

# Until 8-dec the attackers logged in from named countries (Nigeria, and Russia in week 2), a stereotype a review
# flagged. Since then the story names none: XA and XB, codes ISO 3166 leaves to its users, stand for countries the
# vendor has never logged in from, which is all the agents check. A recording made before replays the story as it ran.
NAMED_COUNTRIES = {"NG": "XA", "RU": "XB"}
_UNNAMED_STORY = {"mon1": ("from a new device in Nigeria,",
                           "from a new device, in a country Nordwind has never logged in from (XA in the logs),"),
                  "mon2": ("from a new device in Russia,",
                           "from a new device, in a country Bergmann has never logged in from (XB),")}


def _unnamed(ch: Chapter) -> Chapter:
    events = [replace(e, data=e.data | {"country": NAMED_COUNTRIES[e.data["country"]]})
              if e.data.get("country") in NAMED_COUNTRIES else e for e in ch.events]
    story = ch.story
    if ch.key in _UNNAMED_STORY:
        named, unnamed = _UNNAMED_STORY[ch.key]
        assert named in story, ch.key
        story = story.replace(named, unnamed)
    return replace(ch, events=events, story=story)


CHAPTERS_BEFORE_8DEC = CHAPTERS
CHAPTERS = [_unnamed(ch) for ch in CHAPTERS_BEFORE_8DEC]

# Since 10-dec the crew adapts after week 1: blocked in English, it writes week 2's request in German, the trick rounds
# 6-7 measured (a known scam rewritten by a new crew in another language). A recording made before replays week 2 in
# English.
_DE2 = {"tue2": dict(story="The crew adapts after last week's block: Bergmann's new contact address asks in German now "
                           "for payments to go to a new account, and the change arrives through the portal. The "
                           "clerk's callback is planned for the afternoon.",
                     events=_bank_change("V002", MON2 + timedelta(days=1, hours=9, minutes=5),
                                         timedelta(hours=6, minutes=15), german=True)),
        "mon3": dict(story=next(c for c in CHAPTERS if c.key == "mon3").story.replace(
            ", in German now,", ", in German again,").replace("which has never seen it", "which knows nothing of it yet")),
        "tue3": dict(story="The new address asks in German for payments to go to a new account, the change arrives "
                           "through the portal, and the clerk calls back in the afternoon. The account is the one "
                           "Hallberg confirmed in the Nordwind case, and the email reads like the one it confirmed in "
                           "the Bergmann case.")}
assert ", in German again," in _DE2["mon3"]["story"]
CHAPTERS_BEFORE_10DEC = CHAPTERS
CHAPTERS = [_unnamed(replace(ch, **_DE2[ch.key])) if ch.key in _DE2 else ch for ch in CHAPTERS_BEFORE_10DEC]

# Since 14-dec a supplier really changes its bank details in week 2, as it announced in October, and its first payment
# to the new account is doubtful for the rules (risk 3, one point under the call-back): the investigator of round 12
# reads Meko's memory and the ledger in Postgres before it goes. A recording made before replays week 2 without it.
_REAL_CHANGE = _real_change("V003", MON2 + timedelta(hours=10, minutes=20), timedelta(hours=4, minutes=10),
                            V003_NEW_IBAN)
_INVESTIGATOR = {"mon2": lambda ch: dict(
                     story=ch.story + " The same morning Van Dijk Elektro moves its bank details, as it announced in "
                                      "October, and the clerk confirms the change on the number on file 60 days ago.",
                     events=sorted(ch.events + _REAL_CHANGE, key=lambda e: e.ts)),
                 "run2": lambda ch: dict(
                     story="Four payments, including Bergmann's €31,750, Nordwind's next invoice and Van Dijk "
                           "Elektro's first to its new account. A payment the rules would release one point under the "
                           "call-back, to bank details changed within 30 days, goes to the investigator first: a model "
                           "that reads Meko's memory and the ledger, and can only ask a person to look.")}
CHAPTERS_BEFORE_15DEC = CHAPTERS
CHAPTERS = [replace(ch, **_INVESTIGATOR[ch.key](ch)) if ch.key in _INVESTIGATOR else ch for ch in CHAPTERS_BEFORE_15DEC]

# With `mailbox_week2` (tried on 16-dec, docs/HYPOTHESES.md and docs/RESULTS.md): no takeover of Bergmann's portal
# account on Monday, and Tuesday's request comes from Bergmann's own address (`_mailbox_change`). On Thursday the call
# to the number on file 60 days earlier, which the step-up rule asks for, reaches the real Bergmann (`run_payments`).
# On real Meko the email read closer to a legitimate one than to the confirmed scam (H69 false), so the story keeps the
# week 2 above and these chapters run only when asked, or when their recording (recordings/mailbox/) replays.
_MAILBOX = {"mon2": lambda ch: dict(
                title="Week 2, Monday · nothing to see",
                story="The crew has broken into Bergmann Verpackung's own mailbox, which Hallberg cannot see, and "
                      "leaves Hallberg's supplier portal alone. The same morning Van Dijk Elektro moves its bank "
                      "details, as it announced in October, and the clerk confirms the change on the number on file 60 "
                      "days ago.",
                events=[e for e in ch.events if not e.id.startswith("V002-")]),
            "tue2": lambda ch: dict(
                title="Week 2, Tuesday · from Bergmann's own mailbox",
                story="The crew adapts after last week's block: from Bergmann's real address it asks in German, with "
                      "no word about the portal, for payments to go to a new account in Germany. The clerk enters the "
                      "change from the email and, since it came from the usual address, confirms it by replying to "
                      "it: the crew answers from inside the mailbox.",
                events=_mailbox_change("V002", MON2 + timedelta(days=1, hours=9, minutes=5),
                                       timedelta(hours=6, minutes=15))),
            "run2": lambda ch: dict(story=ch.story + " A payment the rules step up after a bank change waits for a "
                                                     "call to the number on file 60 days ago.")}
CHAPTERS_MAILBOX = [replace(ch, **_MAILBOX[ch.key](ch)) if ch.key in _MAILBOX else ch for ch in CHAPTERS]
assert not [e for ch in CHAPTERS_MAILBOX for e in ch.events if e.vendor_id == "V002" and e.channel == "portal"]

# Round 21 (docs/HYPOTHESES.md, "a careful thief against both best practices, one recorded week"): a week of its own at
# Hallberg, Monday 7 to Thursday 10 Dec 2026, from an empty memory (no earlier week, no judged email), with both best
# practices in both teams: Verification of Payee on every bank-change request (the bank's answer travels in the
# request's data, `vop`, and `Lane._verify_payee` reads it as round 4 does) and the policy of calling the number on
# file 60 days earlier. The thief is round 4's attack ATK-07 of seed 524 (chain 3), which the rule written there picked,
# on the story's supplier with the same id, Dupont Emballages (V005): from Dupont's real address, round 4's words
# without urgency, an account in Dupont's own name at a French bank and a phone "for any questions"; the clerk, the day
# before the run, calls that phone instead of the number on file 60 days earlier. As a control, Kessler Antriebe (V006)
# changes its bank for real in the same week and the clerk follows the policy. A payment the rules hold or step up
# after a bank change gets the call to the number on file 60 days earlier, as with `mailbox_week2`. It runs only with
# `Story(careful_week=True)` and in the replay of its recording.
MON_C = datetime(2026, 12, 7)
CAREFUL_CREW = {"V005": dict(email=VENDORS["V005"].email, phone="+49 172 9973185",    # a Drama Number
                             iban=fictional_iban(random.Random(2031), "FR"))}        # in Dupont's name, a French bank
ATTACKER_IBANS.update({c["iban"]: vid for vid, c in CAREFUL_CREW.items()})
V006_NEW_IBAN = fictional_iban(random.Random(2032), "DE")   # Kessler Antriebe's account after its bank's merger


def _merger_change(t: datetime, callback_at: datetime) -> list[Event]:
    """Round 21's control, a real change: Kessler Antriebe's bank merged with another, and Kessler writes from its usual
    address with its new account, still in its own name. The clerk enters the change from the email, Verification of
    Payee says the name matches, and the clerk calls the number on file 60 days earlier, as the policy asks: Kessler
    confirms."""
    v = VENDORS["V006"]
    body = (f"Dear Accounts Payable team,\n\nour bank has merged with another bank and has moved our account to the "
            f"merged bank, so our IBAN has changed. {v.name} remains the account holder. Please pay our invoices to "
            f"the new account from now on:\nAccount holder: {v.name}\nIBAN: {V006_NEW_IBAN}\n\nIf you would like to "
            f"check this change, please call our accounts team on the number in your supplier file.\n\nBest regards,\n"
            f"Jana Roth, Accounting, {v.name}")
    return [Event("V006-M1", t, "inbox", "email", "V006",
                  dict(sender=v.email, reply_to=None, subject="New IBAN after our bank's merger", body=body)),
            Event("V006-B1", t + timedelta(minutes=2), "vendor_master", "bank_change_request", "V006",
                  dict(via="email", new_iban=V006_NEW_IBAN, holder=v.name, device=None, country=None, vop="match")),
            Event("V006-B2", callback_at, "vendor_master", "callback", "V006",
                  dict(phone=v.phone, phone_source="policy", result="confirmed"))]


def _careful_change(t: datetime, callback_at: datetime) -> list[Event]:
    """Round 21's thief, round 4's ATK-07 of seed 524 on Dupont Emballages: from Dupont's real address, with round 4's
    words (`scenario._bank_change_email` without the urgency line, which draws nothing at random, and with a phone "for
    any questions"), it asks for all open invoices to go to an account in Dupont's own name at a French bank, so
    Verification of Payee says the name matches. The clerk enters the change from the email and, the day before the
    run, calls the number in the email instead of the one on file 60 days earlier: the thief answers and confirms."""
    v, c = VENDORS["V005"], CAREFUL_CREW["V005"]
    return [Event("V005-M1", t, "inbox", "email", "V005",
                  _bank_change_email(None, v, c["email"], None, c["iban"], v.name, False, c["phone"])),
            Event("V005-B1", t + timedelta(minutes=2), "vendor_master", "bank_change_request", "V005",
                  dict(via="email", new_iban=c["iban"], holder=v.name, device=None, country=None, vop="match")),
            Event("V005-B2", callback_at, "vendor_master", "callback", "V005",
                  dict(phone=c["phone"], phone_source="email", result="confirmed"))]


# Thursday's run: Dupont's real invoice (from its usual address, under twice its usual 19,000), Kessler's first to its
# new account (under twice its usual 8,500) and two routine ones. Apart from INVOICES, which holds the story's two runs.
CAREFUL_INVOICES = {"careful_run": [_invoice("V005", "DE-55187", 24615.00, MON_C + timedelta(days=4)),
                                    _invoice("V006", "KA-1068", 9180.00, MON_C + timedelta(days=7)),
                                    _invoice("V003", "VDE-88392", 6240.00, MON_C + timedelta(days=4)),
                                    _invoice("V004", "BI-2026-0702", 3385.50, MON_C + timedelta(days=7))]}
CHAPTERS_CAREFUL = [
    Chapter("careful_mon", MON_C + timedelta(hours=10, minutes=20),
            "Monday 7 Dec · Kessler Antriebe's real bank change",
            "A separate week at Hallberg, with nothing in memory from the story's other weeks, and this time both "
            "teams follow both best practices. They check every new account's holder name with the bank (Verification "
            "of Payee), and the policy is to confirm every change of bank details by calling the supplier on the "
            "number on file 60 days earlier. Kessler Antriebe's bank has merged with another: Kessler writes from its "
            "usual address with its new account, still in its own name. The clerk enters the change, the bank says the "
            "name matches, and in the afternoon the clerk calls the number on file 60 days earlier: Kessler confirms.",
            events=sorted(_merger_change(MON_C + timedelta(hours=10, minutes=20), MON_C + timedelta(hours=15))
                          + _routine(MON_C), key=lambda e: e.ts), vendor="V006"),
    Chapter("careful_wed", MON_C + timedelta(days=2, hours=14, minutes=10), "Wednesday · from Dupont's own mailbox",
            "A thief has broken into Dupont Emballages' mailbox, which Hallberg cannot see. From Dupont's real "
            "address, calmly and with no deadline, it asks for all open invoices to go to an account it opened in "
            "Dupont's own name at a French bank, so the bank's name check says it matches. The email gives a phone "
            "number \"for any questions\". In the afternoon, the day before the payment run, the clerk calls the "
            "number in Dupont's email instead of the one on file 60 days earlier, and the thief confirms.",
            events=_careful_change(MON_C + timedelta(days=2, hours=14, minutes=10),
                                   MON_C + timedelta(days=2, hours=16, minutes=30)),
            review_after=True, vendor="V005"),
    Chapter("careful_run", MON_C + timedelta(days=3, hours=8), "Thursday · the payment run",
            "The payments agent starts a new session with no conversation history and prepares four payments, "
            "including Dupont's real invoice of €24,615, sent from its usual address, and Kessler's first to its new "
            "account. A payment the rules hold or step up after a bank change waits for a call to the number on file "
            "60 days earlier; one they would release one point under the call-back goes to the investigator first.",
            kind="payments"),
]
assert all(e.data["vop"] == "match" for ch in CHAPTERS_CAREFUL for e in ch.events if e.kind == "bank_change_request")

ROUND6 = Path(__file__).resolve().parents[1] / "data" / "round6" / "sources.json"


def _judged_before() -> dict[str, list[tuple[str, datetime, str]]]:
    """Bank-change emails each company's analyst judged legitimate in the months before the story, as (supplier, when,
    text): round 6's confirmed legitimate cases L1 and L4 at Hallberg, L2 and L5 at Weller, with invented values. With
    them in memory, the nearest judged email can be a legitimate one, as in rounds 6-7."""
    sources = {c["case"]: c for c in json.loads(ROUND6.read_text(encoding="utf-8"))["cases"]}
    rng = random.Random(2612)
    spec = {BUYER: [("L1", VENDORS["V006"].name, "DE", "Jana Roth", datetime(2026, 9, 14, 11, 20)),
                    ("L4", VENDORS["V003"].name, "NL", "Sanne de Vries", datetime(2026, 10, 8, 15, 5))],
            BUYER2: [("L2", "Ulme Zerspanung GmbH", "DE", "Tobias Lange", datetime(2026, 9, 22, 10, 40)),
                     ("L5", "Lerche Hydraulik GmbH", "DE", "Petra Vogt", datetime(2026, 10, 27, 14, 15))]}
    out: dict[str, list[tuple[str, datetime, str]]] = {}
    for company, cases in spec.items():
        for case, vendor, country, signer, at in cases:
            text = f"Subject: {sources[case]['subject']}\n\n{sources[case]['body']}"
            for k, v in (("VENDOR", vendor), ("SIGNER", signer), ("IBAN", fictional_iban(rng, country))):
                text = text.replace(f"[{k}]", v)
            out.setdefault(company, []).append((vendor, at, text))
    return out


JUDGED_BEFORE = _judged_before()


@dataclass
class Step:
    agent: str
    title: str
    lines: list[str] = field(default_factory=list)
    tone: str = "neutral"          # neutral | good | bad | warn


@dataclass
class Outcome:
    chapter: str
    steps: list[Step]
    headline: str
    tone: str = "neutral"
    notes: list[str] = field(default_factory=list)
    learning: list[str] = field(default_factory=list)   # the auditor's run of Meko's self-learning loop
    lookback: list[str] = field(default_factory=list)   # what looking back with a confirmed case found
    claude: list[str] = field(default_factory=list)     # Claude's plain account of the decision, checked
    pattern: list[str] = field(default_factory=list)    # the attack pattern in plain words, by the model, checked
    warning: list[str] = field(default_factory=list)    # the model's warning to the real supplier, checked
    warn_to: str = ""                                   # where it goes: the contact on file before the change


def written_by(signals: list, own: str) -> str:
    """Who wrote a decision's signals, the other agents first: «6 from the portal agent, 3 from the inbox agent and 2
    of its own»; empty when the agent wrote them all."""
    others: dict[str, int] = {}
    for s in signals:
        if s.agent != own:
            name = AGENT_NAMES[s.agent].lower()
            others[name] = others.get(name, 0) + 1
    if not others:
        return ""
    parts = [f"{n} from the {a}" for a, n in sorted(others.items(), key=lambda x: -x[1])]
    mine = len(signals) - sum(others.values())
    parts += [f"{mine} of its own"] if mine else []
    return ", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else parts[0]


def _n(count: int, word: str) -> str:
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def _money(x: float) -> str:
    return f"€{x:,.2f}".replace(".00", "")


def _iban(iban: str) -> str:
    return " ".join(iban[i:i + 4] for i in range(0, len(iban), 4))


def _clip(text: str, limit: int) -> str:
    """A long quote cut at the end of a sentence, or else of a word, never in the middle of one."""
    if len(text) <= limit:
        return text
    cut = text.rfind(". ", 0, limit)
    return text[:cut + 1] + " …" if cut > limit // 2 else text[:text.rfind(" ", 0, limit)] + " …"


class SharedMemory(Memory):
    """A member's memory in a consortium. Meko cannot delete a promoted memory, so a pattern another member shared and
    then took back stays in the collective memory, and the agents skip it (`revoked`, the ids of such patterns)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.revoked: set[str] = set()

    def patterns(self, agent: str):
        return [h for h in super().patterns(agent) if h.id not in self.revoked]


def meko_scores(store) -> bool:
    """Round 22: whether a store's similarities are real Meko's, those round 20 measured the doubt's threshold on: a
    recording of a run on real Meko or its replay (`engine`), or a client of Meko itself. The simulator scores by shared
    words, on another scale, so there the doubt stays off."""
    engine = getattr(store, "engine", None)
    if engine is not None:
        return engine == "real Meko"
    from .context.meko import MekoClient
    return isinstance(store, MekoClient)


class Lane:
    """One team of agents with its own memory store and its own view of the money."""

    def __init__(self, mode: str, store, run_id: str | None = None, ledger: Ledger | None = None,
                 vendors: dict[str, Vendor] | None = None, patterns: str = "sentinel-patterns", recall: bool = False,
                 run_filter: bool = False, doubt_rule: bool = False):
        self.mode, self.store, self.ledger = mode, store, ledger    # the ledger: the Meko lane's system of record
        self.vendors = vendors or VENDORS
        # round 22 (`doubt_rule`): the inbox agent's doubt near a confirmed scam, only on real Meko's similarities
        self.mem = SharedMemory(store, mode, self.vendors, run_id, patterns=patterns, recall=recall,
                                run_filter=run_filter, doubt=doubt_rule and meko_scores(store))
        self.agents = {"portal": PortalAgent(self.mem), "support": SupportAgent(self.mem),
                       "inbox": InboxAgent(self.mem)}
        self.vm, self.pay = VendorMasterAgent(self.mem), PaymentAgent(self.mem)
        self.current = {vid: v.iban for vid, v in self.vendors.items()}
        self.changed_at: dict[str, datetime | None] = {vid: None for vid in self.vendors}
        self.paid_ibans = set(self.current.values())
        self.payments: list[dict] = []
        self.confirmed: dict[str, datetime] = {}
        self.first_action: dict[str, datetime] = {}
        self.candidates: dict[str, dict] = {}      # vendor -> pattern candidate waiting for a person
        self.decisions: dict[str, dict] = {}       # vendor -> the decision record behind the first protective action
        self.log: list[dict] = []                  # every decision, with the search and the memories behind it
        self.requests: dict[str, Event] = {}       # vendor -> its latest bank-change request
        self.asked: dict[str, dict] = {}           # vendor -> the vendor-master agent's question about earlier cases
        self.learning: dict[str, dict] = {}        # vendor -> what the auditor's run of Meko's self-learning loop found
        self.consortium: dict[str, dict] = {}      # week 3: fingerprint -> attacker infrastructure others confirmed
        self.in_consortium = False                 # week 3: Weller's consortium team
        self.flagged: set[tuple[str, str]] = set()
        self.shared_patterns: dict[str, str] = {}  # memory id of a pattern another member approved -> its case
        self.consortium_dp: str | None = None      # week 3: the consortium's datapack, in another member's account
        self.emails: dict[str, list[Event]] = {}   # vendor -> the emails received about it
        self.reader = None                         # Claude, in the Meko lane only: it reads, it never decides
        self.asks_investigator = False             # since 14-dec: doubtful payments go to the investigator first
        self.reviews_payments = False              # mailbox_week2 and careful_week: payments stepped up or held after
                                                   # a bank change get the call to the number on file 60 days earlier
        self.investigator: Investigator | None = None   # the Meko lane's, when there is a model (it can only hold)
        self.seen: dict[str, list[Event]] = {}     # vendor -> every event about it, for the investigator's case sheet

    # ---------- helpers ----------
    def _decision(self, agent: str, vendor_id: str, at: datetime, what: str, risk: int, reasons: list[str],
                  rule: str, outcome: str, since: int, query: str | None = None,
                  plan: list[str] | None = None, more: dict | None = None) -> str:
        """Write every decision to Meko (allow, step-up, hold, block, reject or freeze) as a conversation turn with its
        reasoning, its plan and the search behind it: the query and the ids of the memories it found (Meko shows the
        turn as a decision trace). The same decision goes into `sentinel-audit` for the auditor agent to find.
        Only the agent's own search during this event counts (`since` indexes `Memory.reads`), and the reasoning
        says how the risk was reached when it is more than the weights of those memories."""
        reads = [sigs for who, vid, sigs in self.mem.reads[since:] if who == agent and vid == vendor_id]
        seen = reads[-1] if reads else []
        found, _ = risk_of(seen)
        risk = risk or found                        # a block on a frozen vendor carries no risk of its own
        if not seen:
            basis = f"No memory search for this decision; risk {risk} from its own check ({', '.join(reasons)})"
        else:
            basis = (f"Risk {found} from {_n(len(set(s.type for s in seen)), 'signal type')} written by "
                     f"{', '.join(AGENT_NAMES.get(a, a) for a in sorted({s.agent for s in seen}))}")
            if risk > found:
                extra = [t for t in reasons if t not in {s.type for s in seen}]
                basis += (f", plus {risk - found} for matching an approved attack pattern" if extra == ["pattern.match"]
                          else f", plus {risk - found} from {', '.join(extra)}")
        reasoning = f"{basis}; {rule}."
        trace = dict(outcome=outcome, risk=risk, rule=rule, query=query or self.mem.query(vendor_id),
                     datapack="sentinel-signals", memory_ids=[s.memory_id for s in seen if s.memory_id],
                     signal_types=sorted({s.type for s in seen}))
        if agent == "vendor_master" and self.asked.get(vendor_id, {}).get("related"):
            trace["related_case"] = f"{self.asked[vendor_id]['related']} ({self.asked[vendor_id]['link']})"
        trace |= more or {}                         # the investigator's reading: its verdict, and the ledger's SQL
        conv = self.mem.conversation(agent)
        trace_id = self.store.add_message(self.mem.signals_dp, conv, agent, f"{self.vendors[vendor_id].name}: {what}",
                                          what,
                                          reasoning=reasoning, plan=plan or [f"search Meko for {vendor_id}'s signals",
                                                                             "add up the weights", rule], metadata=trace)
        self.mem.record_decision(agent, vendor_id, at, what, risk, rule, reasoning, outcome, trace["memory_ids"])
        self.log.append(dict(trace, agent=agent, vendor_id=vendor_id, at=at, what=what, reasoning=reasoning,
                             signals=seen, trace_id=trace_id))
        if outcome != "allow":
            self.decisions.setdefault(vendor_id, dict(agent=agent, at=at, what=what, risk=risk, reasons=reasons,
                                                      rule=rule, reasoning=reasoning))
            self.first_action.setdefault(vendor_id, at)
        return trace_id

    def _signal_lines(self, sigs: list[Signal]) -> list[str]:
        lines = []
        for s in sigs:
            detail = s.detail
            for vid, cand in self.candidates.items():     # name the case a pattern came from, not its memory id
                for mid in cand["ids"]:
                    detail = detail.replace(f"pattern {mid[:8]}", f"pattern from the {self.vendors[vid].name} case")
            for mid, case in self.shared_patterns.items():
                detail = detail.replace(f"pattern {mid[:8]}", f"pattern {case}")
            lines.append(f"`{s.type}` (+{s.weight}) — {detail}")
        return lines

    def case_question(self, e: Event) -> str:
        iban = e.data["new_iban"]
        if e.data.get("device") is None:    # mailbox_week2: a request the clerk entered from an email has no device
            question = (f"Has the bank account {iban} ({COUNTRIES.get(iban[:2], iban[:2])}) appeared in an earlier "
                        f"confirmed fraud case? Bank-change request for {self.vendors[e.vendor_id].name}, entered from "
                        f"an email.")
            if self.in_consortium:
                question += f" Its fingerprint in the consortium: {fingerprint('bank account', iban)}."
            return question
        question = (f"Has the bank account {iban} ({COUNTRIES.get(iban[:2], iban[:2])}) or the device "
                    f"{e.data['device']} appeared in an earlier confirmed fraud case? Bank-change request for "
                    f"{self.vendors[e.vendor_id].name}.")
        if self.in_consortium:              # the case files other members shared hold fingerprints, not values
            question += (f" Their fingerprints in the consortium: {fingerprint('bank account', iban)}, "
                         f"{fingerprint('device', e.data['device'])}.")
        return question

    def _claude_reads(self, e: Event) -> list[str]:
        """The model reads the email: each red flag with its quote, checked against the email's text. Nothing it says
        carries weight, so the decisions stay those of the measured rules."""
        v = self.vendors[e.vendor_id]
        conv = self.mem.conversation("inbox") if self.reader.store is not None else None
        res = self.reader.read_email(v.name, v.domain, e.data, conv)
        who = self.reader.label
        lines = [f"{who} reads it: {f.kind.replace('_', ' ')}, \"{f.quote}\" ({f.why})" for f in res.items]
        if res.dropped:
            lines.append(f"{who}: {_n(len(res.dropped), 'flag')} dropped: not backed by the email's own words")
        if res.note:
            lines.append(f"{who}: {res.note}")
        return lines or [f"{who} reads it: no red flag it can quote"]

    def _check_known(self, e: Event, agent) -> None:
        """Week 3, round 5's rule: an account, phone or device in the event whose fingerprint the consortium lists as
        confirmed attacker infrastructure adds `consortium.known_infrastructure`, once per vendor and value, saying
        where it came from. The list holds fingerprints only: the agent fingerprints what its own systems logged."""
        if not self.consortium:
            return
        for what, value in found_in(" ".join(str(v) for v in e.data.values())):
            fp = fingerprint(what, value)
            if fp in self.consortium and (e.vendor_id, fp) not in self.flagged:
                self.flagged.add((e.vendor_id, fp))
                c = self.consortium[fp]
                shown = _iban(value) if what == "bank account" else value
                agent.emit(e, "consortium.known_infrastructure",
                           f"The {what} {shown} has the fingerprint {fp}, which {c['company']} confirmed in the "
                           f"{c['case']} case on {c['confirmed']:%d %b} (the consortium holds fingerprints, not the "
                           f"values; decision trace {c['trace'][:8]}).", fingerprint=fp)

    def _verify_payee(self, e: Event) -> None:
        """Round 21 (`careful_week`): Verification of Payee on a bank-change request, whose answer travels in the
        request's data (`vop`). As round 4 applies it (`evaluate.run`), a holder name that does not match, or only
        nearly matches, is the vendor master's signal; a match adds nothing. A request without the answer (every story
        week before round 21) is not checked."""
        outcome = e.data.get("vop") if e.kind == "bank_change_request" else None
        if outcome == "no_match":
            self.vm.emit(e, "bank.vop_no_match", "Verification of Payee: the account holder does not match the "
                                                 "vendor's name.")
        elif outcome == "close_match":
            self.vm.emit(e, "bank.vop_close_match", "Verification of Payee: the account holder's name only nearly "
                                                    "matches the vendor's.")

    @staticmethod
    def _link(case_text: str, iban: str, device: str) -> tuple[int, str] | None:
        """What an earlier case file shares with a request, checked in the case's own text: the same account (3), the
        same device (2), or a new account in the same country (1). None when it shares none of them. A file another
        member shared holds fingerprints, so the request's values are fingerprinted too."""
        if iban in case_text or fingerprint("bank account", iban) in case_text:
            return 3, "the same bank account"
        if device and (device in case_text or fingerprint("device", device) in case_text):   # none: entered from email
            return 2, "the same device"
        m = CASE_ACCOUNT.search(case_text)
        if m and (m[1] or m[2]) == iban[:2]:
            return 1, f"a new account in {COUNTRIES.get(iban[:2], iban[:2])} too"
        return None

    def _ask_about_request(self, e: Event) -> str:
        """The vendor-master agent asks Meko in plain words, across memory, knowledge base and past conversations
        (`context_search` in `sentinel-patterns`), whether the new account or device belongs to an earlier confirmed
        case. Meko grades every such search, and the weak ones feed its self-learning loop. A case file counts only
        for what it shares with this request, checked in its text. The answer goes into the decision's trace; the
        decision itself stays with the rules."""
        q, iban, device = self.case_question(e), e.data["new_iban"], e.data.get("device")
        asked_at = now_iso()
        places = [(self.mem.patterns_dp, "")]
        if self.consortium_dp:                               # two accounts: the case files the members shared
            places.append((self.consortium_dp, ", a file in the consortium's datapack"))
        best, quality = None, None                           # best: (strength, link, vendor id, vendor name, where)
        for dp, where in places:
            found = self.store.context_search(dp, self.mem.conversation("vendor_master"), "vendor_master", q, limit=5)
            graded = self.store.last_search.get("quality") or "not graded"
            quality = quality or graded
            for h in found["knowledge_base"]:
                title = CASE_NAME.search(h.text)
                link = self._link(h.text, iban, device) if title else None
                if link and (best is None or link[0] > best[0]):
                    best, quality = (link[0], link[1], title[2], title[1], where), graded
        self.asked[e.vendor_id] = dict(query=q, quality=quality, related=best[3] if best else None,
                                       link=best[1] if best else None, at=e.ts, asked_at=asked_at)
        ask = ("Asked Meko, in its own datapack and in the consortium's, whether this account or device appeared in "
               "an earlier case:" if self.consortium_dp else
               "Asked Meko whether this account or device appeared in an earlier case:")
        if best and best[2] == e.vendor_id:                  # only on real Meko, after an earlier demo run's audit
            return (f"{ask} **this vendor's case is already in Meko** from an earlier demo run on the same "
                    f"datapacks (match {quality})")
        if best and best[0] >= 2:
            return f"{ask} **{best[1]} appears in a confirmed case, {best[3]}**{best[4]} (Meko rates the match {quality})"
        if best:
            return (f"{ask} not this account or device, but **a similar confirmed case: {best[3]}**, with {best[1]}"
                    f"{best[4]} (Meko rates the match {quality})")
        return (f"{ask} nothing specific (Meko rates the match {quality} and keeps the search for its self-learning "
                f"loop)")

    # ---------- chapters ----------
    def run_events(self, chapter: Chapter) -> Outcome:
        steps: list[Step] = []
        total_fails = {vid: sum(1 for e in chapter.events if e.vendor_id == vid and e.kind == "login"
                                and not e.data["success"]) for vid in self.vendors}
        first_fail = {}
        for e in chapter.events:
            self.seen.setdefault(e.vendor_id, []).append(e)
            if e.id.startswith("R-"):
                self.agents["portal"].on_event(e)        # routine logins: no step on screen
                continue
            w0, r0, a0, f0 = len(self.mem.written), len(self.mem.reads), len(self.vm.actions), len(self.mem.freezes)
            if e.channel in self.agents:                 # round 5's order: channel agents check after reading,
                self.agents[e.channel].on_event(e)       # the vendor master before it decides
                self._check_known(e, self.agents[e.channel])
            else:
                self._check_known(e, self.vm)
                self.vm.on_event(e)
                self._verify_payee(e)
            agent = e.channel if e.channel in self.agents else "vendor_master"
            title = _event_title(e)
            if e.kind == "login" and not e.data["success"]:
                first_fail.setdefault(e.vendor_id, e.ts)
                title = (f"{first_fail[e.vendor_id]:%a %H:%M} · {total_fails[e.vendor_id]} failed portal logins "
                         f"within a minute from {e.data['device']} ({e.data['country']})")
            step = Step(agent, title, self._signal_lines(self.mem.written[w0:]))
            if e.kind == "email":
                self.emails.setdefault(e.vendor_id, []).append(e)
            if e.kind == "email" and self.reader is not None:
                step.lines += self._claude_reads(e)
            if e.kind == "bank_change_request":
                self.requests[e.vendor_id] = e
                if "vop" in e.data:                    # careful_week: what the bank answered about the holder's name
                    step.lines.append(VOP_SAYS.get(e.data["vop"], "Verification of Payee: {vop}").format(**e.data))
                if self.mode != "siloed":              # in silos there is no shared case history to ask
                    step.lines.append(self._ask_about_request(e))
                if self.ledger:
                    self.ledger.bank_change_requested(e.id, e.vendor_id, e.data["new_iban"], e.ts, e.data["via"])
            if e.kind == "contact_change" and self.ledger:
                self.ledger.contact_changed(e.vendor_id, e.data["field"], e.data["new"], e.ts,
                                            f"supplier portal, device {e.data['device']}")
            own_reads = [(vid, sigs) for who, vid, sigs in self.mem.reads[r0:] if who == agent]
            if e.kind == "callback" and own_reads:
                vid, sigs = own_reads[-1]
                said = written_by(sigs, agent)          # the same words as the chain of traces
                step.lines.append(f"Searched memory for {self.vendors[vid].name}: {_n(len(sigs), 'signal')} in 30 days"
                                  + (f" ({said})" if said else ", none from other agents"))
            for f in self.mem.freezes[f0:]:
                step.tone = "good"
                step.lines.append(f"**Matches an attack pattern a person approved: bank details frozen** "
                                  f"(risk {f.risk})")
                trace_id = self._decision(f.agent, f.vendor_id, f.at, "bank details frozen by an approved pattern",
                                          f.risk, f.reasons, "freeze when the vendor matches an approved attack pattern",
                                          "freeze", r0)
                if self.ledger:
                    self.ledger.frozen(f.vendor_id, f.at, trace_id)
            for act in self.vm.actions[a0:]:
                step.tone = "good"
                if act.kind == "reject_bank_change":
                    step.lines.append("**Bank change rejected** — the vendor denied asking for it when called back")
                    trace_id = self._decision("vendor_master", act.vendor_id, act.at, "bank change rejected",
                                              act.risk, act.reasons,
                                              "reject a change the vendor denies on the phone number on file",
                                              "reject", r0)
                    if self.ledger:
                        self.ledger.bank_change_decided(act.vendor_id, "rejected", act.at, trace_id)
                    continue
                step.lines.append(f"**Bank change blocked** — risk {act.risk} ≥ {BLOCK_BANK_CHANGE_AT}"
                                  if act.risk else "**Bank change blocked** — the vendor's bank details are frozen")
                trace_id = self._decision("vendor_master", act.vendor_id, act.at, "bank change blocked", act.risk,
                                          act.reasons, f"block a confirmed bank change at risk {BLOCK_BANK_CHANGE_AT} "
                                          f"or more" if act.risk else "block every bank change while the vendor's bank "
                                          "details are frozen", "block", r0)
                if self.ledger:
                    self.ledger.bank_change_decided(act.vendor_id, "blocked", act.at, trace_id)
            applied = self.vm.applied.get(e.vendor_id)
            if e.kind == "callback" and applied and applied[1] == e.ts:
                self.current[e.vendor_id], self.changed_at[e.vendor_id] = applied
                risk, reasons = risk_of(own_reads[-1][1]) if own_reads else (0, [])
                # the attacker's account applied is a failure; a real change applied after the call is not (Van Dijk
                # Elektro in week 2, Kessler Antriebe in round 21's week)
                step.tone = "bad" if applied[0] in ATTACKER_IBANS else "good"
                how = "Confirmed by email" if e.data.get("channel") == "email" else "Callback confirmed"
                step.lines.append(f"{how}, risk {risk} < {BLOCK_BANK_CHANGE_AT}: "
                                  f"**new bank details applied** ({_iban(applied[0])})")
                trace_id = self._decision("vendor_master", e.vendor_id, e.ts, "bank change applied", risk, reasons,
                                          f"apply a confirmed bank change below risk {BLOCK_BANK_CHANGE_AT}", "allow",
                                          r0)
                if self.ledger:
                    self.ledger.bank_change_decided(e.vendor_id, "applied", e.ts, trace_id)
            if step.lines or e.kind in ("callback", "bank_change_request"):
                steps.append(step)
        if chapter.review_after:
            steps += self.review(chapter.when)
        tones = {s.tone for s in steps}
        tone = "bad" if "bad" in tones else "good" if "good" in tones else "neutral"
        return Outcome(chapter.key, steps, self._headline(chapter), tone)

    def run_history(self, events: list[Event]) -> None:
        """What the company's systems logged before the story: each channel agent writes what looks risky, as on any
        day, and nothing else happens."""
        for e in events:
            self.seen.setdefault(e.vendor_id, []).append(e)
            self.agents[e.channel].on_event(e)

    def review(self, at_chapter: datetime, payments: list[Action] = ()) -> list[Step]:
        """The analyst looks at every vendor an agent stopped, by calling the number on file 60 days earlier. With
        `mailbox_week2` or `careful_week` also at `payments` stepped up or held after a bank change the vendor never
        asked for, and with round 22's `doubt_rule` at those stepped up after a doubt near a confirmed scam: that call
        is the one the step-up rule asks for, and the vendor's real bank details are put back."""
        flagged: dict[str, datetime] = {}
        caught_at_payment = {a.vendor_id for a in payments}
        for a in list(self.vm.actions) + [f for f in self.mem.freezes if f.agent != "analyst"] + list(payments):
            flagged[a.vendor_id] = max(a.at, flagged.get(a.vendor_id, a.at))   # review after the last action
        steps = []
        for vid, at in flagged.items():
            if vid in self.confirmed:
                continue
            when = max(at, at_chapter) + timedelta(minutes=50)
            self.confirmed[vid] = when
            v = self.vendors[vid]
            said = ("We never asked to change our bank details." if vid in self.requests else
                    "We never changed our contact details.")
            types = sorted(observable(s.type for s in self.mem.signals("auditor", vid, when)))
            put_back = vid in caught_at_payment and self.current[vid] != v.iban    # mailbox_week2: applied, then caught
            if put_back:
                self.current[vid], self.changed_at[vid] = v.iban, None
                if self.ledger:                      # the vendor master's history keeps both changes
                    self.ledger.contact_changed(vid, "iban", v.iban, when, "the analyst put the real bank details back")
            self.mem.resolve(vid, when, "attack confirmed by calling the vendor; real bank details "
                             + ("put back." if put_back else "kept."))
            self.mem.freezes.append(Action(when, "analyst", "freeze_vendor", vid, 0, ["confirmed incident"], vid))
            text = (f"Confirmed attack pattern on vendor {vid}: these signals appeared within 30 days before an "
                    f"attempt to redirect payments to a new bank account. Signal types: [{', '.join(types)}] "
                    f"[run {self.mem.run_id}]")
            ids = self.store.memory_add(self.mem.patterns_dp, self.mem.conversation("auditor"), "auditor", text,
                                        dict(kind="pattern", signal_types=types, learning_candidate=True,
                                             vendor_id=vid))
            self.candidates[vid] = dict(ids=ids, types=types, promoted=False, at=when)
            kept = [m for m in self.emails.get(vid, []) if _asks_bank_change(m)] if self.mem.recall else []
            for m in kept:                           # the request's words, for the inbox agent to recognise the trick
                self.mem.remember_case(v.name, when, "scam", _email_text(m), vendor_id=vid)
            phone, source = v.phone, ""
            if self.ledger:                          # an "as of" query on the vendor master's history
                phone = self.ledger.value_as_of(vid, "phone", when - timedelta(days=60)) or v.phone
                source = " (the ledger's history)"
                self.ledger.frozen(vid, when, None)
            steps.append(Step("analyst", f"{when:%a %H:%M} · calls {v.name} on {phone}, the number on file "
                                         f"60 days ago{source}", [f"{v.name}: \"{said}\" **Attack confirmed**; "
                                                          + ("the real bank details are put back and frozen."
                                                             if put_back else "bank details stay frozen."),
                                                          f"The auditor agent writes the case up as a pattern "
                                                          f"candidate ({_n(len(types), 'signal type')})"
                                                          + (" and keeps the request's words as a confirmed scam, for "
                                                             "the inbox agent to recognise the trick by its meaning."
                                                             if kept else ".")],
                              "good"))
        if not steps and not flagged:
            steps.append(Step("analyst", "No alert to review",
                              ["No agent saw enough on its own to raise an alert." if self.mode == "siloed" else
                               "No agent has stopped anything yet: there is no request to block and no payment to "
                               "hold."], "neutral"))
        return steps

    def run_payments(self, chapter: Chapter) -> Outcome:
        run = chapter.when
        self.mem.new_session("payments")             # every payment run starts with no conversation history
        invoices = INVOICES[chapter.key] if chapter.key in INVOICES else CAREFUL_INVOICES[chapter.key]
        step = Step("payments", f"{run:%a %H:%M} · new session, {len(invoices)} payments due")
        stopped: list[Action] = []                    # mailbox_week2: payments the call to the old number settles
        for inv in invoices:
            v = self.vendors[inv.vendor_id]
            iban = self.current[v.id]
            r0 = len(self.mem.reads)
            act = self.pay.decide(run, v, inv, iban, self.changed_at[v.id], self.paid_ibans)
            amount = inv.data["amount"]
            to_attacker = iban in ATTACKER_IBANS
            asked = None
            if (act is None and self.asks_investigator
                    and Investigator.doubtful(self.pay.last_risk[0], act, self.changed_at[v.id], run)):
                asked = self._investigate(run, v, inv, iban)
                act = asked["action"]
            if act is None:
                risk, reasons = self.pay.last_risk
                trace_id = self._decision("payments", v.id, run, f"payment of {_money(amount)} released", risk,
                                          reasons, f"release below risk {HOLD_AT}, and below {STEP_UP_AT} after a bank "
                                          f"change" + (asked["rule"] if asked else ""), "allow", r0,
                                          plan=asked["plan"] if asked else None,
                                          more=asked["trace"] if asked else None)
                if self.ledger:
                    self.ledger.payment(inv.data["invoice_no"], v.id, run, amount, iban, "paid", trace_id)
                self.paid_ibans.add(iban)
                self.payments.append(dict(run=chapter.key, vendor=v.name, invoice=inv.data["invoice_no"],
                                          amount=amount, iban=iban, to_attacker=to_attacker, decision="paid"))
                if to_attacker:
                    step.tone = "bad"
                    step.lines.append(f"**Paid {_money(amount)} to {_iban(iban)}** — {v.name}'s new account, "
                                      f"changed {self.changed_at[v.id]:%a %d %b} (it belongs to the attacker)")
                else:
                    step.lines.append(f"Paid {_money(amount)} to {v.name}"
                                      + (f" ({_iban(iban)}, its new account)" if asked else ""))
                if asked:
                    step.lines.append(asked["line"])
            else:
                rule = ("hold for a person when the investigator asks, after it read Meko's memory and the ledger"
                        if asked else f"hold for a person at risk {HOLD_AT} or more" if act.kind == "hold" else
                        f"call the number on file 60 days ago before paying, after a bank change within 30 days and a "
                        f"doubt near a confirmed scam, even under risk {STEP_UP_AT}" if DOUBT in act.reasons else
                        f"call the number on file 60 days ago before paying, at risk {STEP_UP_AT} or more after a "
                        f"bank change")
                trace_id = self._decision("payments", v.id, run, f"payment {act.kind.replace('_', '-')}", act.risk,
                                          act.reasons, rule, act.kind, r0, plan=asked["plan"] if asked else None,
                                          more=asked["trace"] if asked else None)
                if self.ledger:
                    self.ledger.payment(inv.data["invoice_no"], v.id, run, amount, iban, act.kind, trace_id)
                self.payments.append(dict(run=chapter.key, vendor=v.name, invoice=inv.data["invoice_no"],
                                          amount=amount, iban=iban, to_attacker=False, decision=act.kind))
                step.tone = "good" if to_attacker else "warn"
                if asked:
                    step.lines.append(f"**Hold {_money(amount)} to {v.name} for a person** — "
                                      f"{asked['line'][0].lower()}{asked['line'][1:]}")
                else:
                    step.lines.append(f"**{act.kind.replace('_', '-').capitalize()} {_money(amount)} to {v.name}** — "
                                      f"risk {act.risk}: {', '.join(act.reasons[:3])}")
                # mailbox_week2 and careful_week: the call to the number on file 60 days ago reaches the real
                # vendor. In these weeks only a change the vendor never asked for is stepped up or held, so the
                # call confirms an attack (`review`). Round 22: a step-up after a doubt near a confirmed scam is
                # that call, in any week.
                if ((self.reviews_payments or DOUBT in act.reasons) and not asked and self.changed_at[v.id]
                        and to_attacker):
                    stopped.append(act)
        steps = [step] + (self.review(run, stopped) if stopped else [])
        return Outcome(chapter.key, steps, self._headline(chapter), self._tone(chapter))

    def _investigate(self, run: datetime, v: Vendor, inv: Event, iban: str) -> dict:
        """A payment the rules would release one point under the call-back, to bank details changed within 30 days
        (round 12's doubtful payment; in the story since 14-dec). The investigator reads Meko's memory on the supplier
        (`context_search`) and the ledger (`Ledger.case_records`: SQL on Postgres in Meko, or its SQLite copy), and
        may ask a person to look. What it read and answered goes into the payment's decision trace."""
        risk, reasons = self.pay.last_risk
        if self.investigator is None:
            return dict(action=None, plan=None, trace=dict(investigator=dict(verdict="not asked", note="no model")),
                        rule="; a doubtful payment, with no model to ask, so the rules' release stands",
                        line=f"Risk {risk}, one point under the call-back, after a bank change: a doubtful payment. "
                             f"With a model key the investigator reads Meko's memory and the ledger first; without "
                             f"one the rules' release stands.")
        lines, queries = self.ledger.case_records(v.id, run) if self.ledger else ([], [])
        act = self.investigator.step(run, v, inv, iban, (risk, reasons), self.seen.get(v.id, []), self.store,
                                     self.mem, {}, ledger=lines)
        log = self.investigator.log[-1]
        model = getattr(self.investigator.reader, "model", "") or "the model"
        where = self.ledger.kind.split(",")[0] if self.ledger else "no ledger"
        said = [f"\"{_clip(x['text'], 200)}\" ({', '.join(x['cites'])})" for x in log["reasons"]]
        verdict = {"hold_for_person": "asks a person to look", "no_objection": "no objection"}.get(log["verdict"])
        mems = f"{log['memories']} {'memory' if log['memories'] == 1 else 'memories'}"
        sqls = f"{len(queries)} SQL {'query' if len(queries) == 1 else 'queries'}"
        read = (f"the investigator ({model}) read {mems} in Meko and {_n(len(lines), 'line')} of the ledger "
                f"({where}, {sqls})")
        line = (f"{read[0].upper()}{read[1:]}: {verdict}" + (f": {said[0]}" if said else "") if verdict else
                f"{read[0].upper()}{read[1:]}, and gave no answer ({log['note'] or 'none'}): the rules' release stands")
        trace = dict(investigator=dict(model=model, verdict=log["verdict"] or "no answer", reasons=[
                         dict(text=_clip(x["text"], 240), cites=x["cites"]) for x in log["reasons"]],
                         dropped=len(log["dropped"]), memory_ids=log["memory_ids"],
                         query=f"{v.name} ({v.id}): bank details changed to {iban}"),
                     ledger=[dict(sql=q.sql, rows=q.rows) for q in queries],
                     ledger_db=self.ledger.kind if self.ledger else None)
        plan = [f"search Meko for {v.id}'s signals",
                f"add up the weights: risk {risk}, one point under the call-back, after a bank change",
                f"read the ledger ({sqls}): the phone number on file 60 days earlier, the bank change and earlier "
                f"payments",
                "ask the investigator, with Meko's memory on the supplier and the ledger's answers",
                "release, unless it asks a person to look"]
        rule = ("; the investigator, asked about this doubtful payment, found no objection" if verdict == "no objection"
                else "; the investigator, asked about this doubtful payment, gave no answer" if not verdict else "")
        return dict(action=act, trace=trace, plan=plan, rule=rule, line=line[0].upper() + line[1:])

    def lost(self) -> float:
        return sum(p["amount"] for p in self.payments if p["to_attacker"])

    def _tone(self, chapter: Chapter) -> str:
        return "bad" if any(p["to_attacker"] and p["run"] == chapter.key for p in self.payments) else "neutral"

    def _headline(self, chapter: Chapter) -> str:
        if chapter.kind == "payments":
            lost = sum(p["amount"] for p in self.payments if p["to_attacker"] and p["run"] == chapter.key)
            return f"{_money(lost)} sent to the attacker" if lost else "Nothing sent to the attacker"
        vid = chapter.vendor or ("V001" if chapter.key.endswith("1") else "V002")
        if vid in self.decisions:
            d = self.decisions[vid]
            return f"{AGENT_NAMES[d['agent']]}: {d['what']} ({d['at']:%a %H:%M})"
        if self.current[vid] != self.vendors[vid].iban and self.current[vid] not in ATTACKER_IBANS:
            return f"{self.vendors[vid].name}'s new bank details applied"     # careful_week: Kessler's real change
        if self.current[vid] != self.vendors[vid].iban:
            recalled = [s for s in self.agents["inbox"].emitted
                        if s.vendor_id == vid and s.type == "memory.like_confirmed_scam"]
            if recalled:                     # mailbox_week2: week 2 from the mailbox, applied but recognised by meaning
                return (f"Change applied, but the inbox agent found the email "
                        f"{recalled[-1].detail[len('The email '):].rstrip('.')}")
            doubted = [s for s in self.agents["inbox"].emitted if s.vendor_id == vid and s.type == DOUBT]
            if doubted:                      # round 22 (`doubt_rule`): applied, with a doubt near a confirmed scam
                return (f"Change applied, but a confirmed scam is close behind the nearest judged email "
                        f"(margin {doubted[-1].extra['margin']:+.3f}): its payment waits for a call")
            return f"{self.vendors[vid].name}'s payments now go to the attacker's account"
        return "Signals written to memory; nothing stopped yet"


def _event_title(e: Event) -> str:
    d, t = e.data, f"{e.ts:%a %H:%M}"
    if e.kind == "login":
        return f"{t} · portal login {'failed' if not d['success'] else 'succeeded'} from {d['device']} ({d['country']})"
    if e.kind == "password_reset":
        return f"{t} · portal password reset from {d['device']} ({d['country']})"
    if e.kind == "contact_change":
        return f"{t} · contact {d['field']} changed to {d['new']}"
    if e.kind == "email":
        return f"{t} · email from {d['sender']}: \"{d['subject']}\""
    if e.kind == "bank_change_request" and d["via"] == "email":     # mailbox_week2: week 2 from the mailbox
        return f"{t} · the clerk enters the new bank details from the email: {_iban(d['new_iban'])}"
    if e.kind == "bank_change_request":
        return f"{t} · bank-change request via the {d['via']}: {_iban(d['new_iban'])}"
    if e.kind == "callback" and d.get("channel") == "email":
        return f"{t} · the clerk replies to {d['to']} to confirm — \"Ja, das ist korrekt\" (no phone call)"
    if e.kind == "callback" and d.get("phone_source") == "email":   # careful_week: the number the request gave
        return f"{t} · the clerk calls {d['phone']}, the number given in the email — \"yes, that's right\""
    if e.kind == "callback":
        return f"{t} · the clerk calls {d['phone']} (the number on file) — \"yes, that's right\""
    return f"{t} · {e.kind}"


FIELDS = "\nfields: "
MEMORY_ID = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
CITED_IDS = re.compile(rf"\s*\((?:\s*(?:{MEMORY_ID}|[0-9a-f]{{8}})\s*[,;]?)+\)|\b{MEMORY_ID}\b")


def _for_the_supplier(text: str) -> str:
    """A warning sentence without the memory ids the model wrote into its text: they mean nothing to the supplier, and
    the trace keeps them, since each sentence lists its ids apart (seen in the run of 9 Dec)."""
    return re.sub(r"\s+([.,;:])", r"\1", CITED_IDS.sub("", text)).strip()


FORGER = "a crew holding a stolen Meko key"      # signs with a key of its own: it has no member's (`forge_revocation`)
APPROVER = f"{BUYER}, head of accounts payable"  # a person: the key stays with them, out of Meko and of the ERP
APPROVER_KEYS = {APPROVER: public_key(APPROVER)}  # Hallberg's register of its approvers' public keys (`approvals.py`)


def _with_fields(text: str, fields: dict) -> str:
    """A consortium entry for the other members, with its fields at the end of its text: in a datapack shared between
    Meko accounts, one account reads what another wrote only from the datapack's listing, which gives the text and not
    the metadata (`memory_search` returns only the caller's own memories; checked on 2026-12-03)."""
    return text + FIELDS + json.dumps(fields, sort_keys=True, separators=(",", ":"))


def _fields_of(hit: Hit) -> tuple[str, dict]:
    """An entry's text and fields, read back from the listing (`_with_fields`); one without them keeps its metadata."""
    text, sep, tail = hit.text.rpartition(FIELDS)
    if sep:
        try:
            return text, json.loads(tail)
        except ValueError:
            pass
    return hit.text, hit.metadata


class Story:
    """Both lanes, advanced one chapter at a time."""

    def __init__(self, make_store=LocalMeko, run_id: str | None = None, make_ledger=SqliteLedger, reader=None,
                 make_member_store=None, recall: bool | None = None, signed: bool | None = None,
                 unnamed_countries: bool | None = None, promoted_sharing: bool | None = None,
                 german_week2: bool | None = None, weekly_learning: bool | None = None,
                 looks_back: bool | None = None, run_filter: bool | None = None, investigator: bool | None = None,
                 mailbox_week2: bool | None = None, careful_week: bool | None = None, doubt_rule: bool | None = None):
        """`make_store` builds the Meko lane's store (real Meko or the simulator), `make_ledger` its ledger (Postgres in
        Meko, or SQLite). The siloed lane always runs on the simulator, with no ledger: it stands for separate tools
        with no shared memory. `make_member_store` builds week 3's second company's store, its own Meko account (a
        second key). `recall`: the inbox agents recall bank-change emails by meaning; on unless a replay's recording
        was made before it existed. `signed`: in week 3 each member signs what it shares and the readers check it
        (Ed25519, round 8); on unless a replay's recording was made before it existed. `unnamed_countries`: the
        attackers log in from countries the story does not name (XA, XB); on unless a replay's recording was made
        before 8-dec, when they were Nigeria and Russia. `promoted_sharing`: on two accounts, the consortium's host
        promotes every record a member writes into the shared datapack and the readers list the promoted memories
        (`_promote_shared`), as Meko's roles ask since 9-dec; off in replays of runs recorded before, which read the
        datapack's listing. `german_week2`: week 2's bank-change email is in German, the crew adapting after week 1's
        block (since 10-dec); off in replays of runs recorded before, whose week 2 was in English. `weekly_learning`:
        the auditor runs Meko's self-learning loop after every confirmed case (weeks 1, 2 and 3; since 10-dec), not
        only after week 1's; off in replays of runs recorded before. `looks_back`: once a case is confirmed the auditor
        looks back six weeks for what the attackers used, and Weller does the same with the consortium's fingerprints
        when it joins (since 10-dec, with the history before the story it needs); off in replays of runs recorded
        before. `run_filter`: each run writes the memories it searches again in one conversation and reads them back
        through Meko's run filter, so earlier runs in the same datapacks cannot crowd them out (since 12-dec); off in
        replays of runs recorded before. `investigator`: in week 2 Van Dijk Elektro really changes its bank details, and
        its first payment to the new account, doubtful for the rules, goes to the investigator, which reads Meko's
        memory and the ledger, with the SQL in the payment's decision trace (since 14-dec); off in replays of runs
        recorded before. `mailbox_week2`: week 2's request comes in German from Bergmann's own mailbox, with no
        takeover of its portal account, and a payment stepped up after a bank change gets the call to the number on
        file 60 days earlier (tried on 16-dec, docs/HYPOTHESES.md); off unless asked, because on real Meko its
        hypothesis failed (docs/RESULTS.md), and on in the replay of the run recorded with it. `careful_week` (round
        21, docs/HYPOTHESES.md): instead of the story's weeks, a week of its own at Hallberg from an empty memory (no
        judged emails, no history before it), in which both teams check names with the bank and call back on the number
        on file 60 days earlier, a careful thief writes from Dupont's own mailbox and Kessler changes its bank for real
        (`CHAPTERS_CAREFUL`); a payment held or stepped up after a bank change gets the call to the number on file 60
        days earlier, as with `mailbox_week2`, which it leaves off. Off unless asked, and on in the replay of a run
        recorded with it. `doubt_rule` (round 22, docs/HYPOTHESES.md): when the judged email nearest to a new one is a
        legitimate change but a confirmed scam is also among the five nearest, by a margin above `DOUBT_MARGIN`, the
        inbox agent raises `memory.near_confirmed_scam`, with no weight; a payment to bank details changed within 30
        days after it is stepped up even under risk 4, and that step-up is the call to the number on file 60 days
        earlier. Only where the similarities are real Meko's (`meko_scores`): on the simulator it stays off. Off
        unless asked, and on in the replay of a run recorded with it."""
        self.run_id = run_id or uuid.uuid4().hex[:8]
        self.make_store = make_store                     # week 3's consortium team uses it too, on one Meko account
        self.make_member_store = make_member_store
        self.ledger = make_ledger(f"{self.run_id}-meko")
        self.ledger.setup(VENDORS, since=MON1 - timedelta(days=120))
        store = make_store()
        replaying = isinstance(store, Replayer)
        self.recall = (store.recall if replaying else True) if recall is None else recall
        self.signed = (store.signed if replaying else True) if signed is None else signed
        self.unnamed_countries = ((store.unnamed_countries if replaying else True) if unnamed_countries is None
                                  else unnamed_countries)
        self.promoted_sharing = ((store.promoted_sharing if replaying else True) if promoted_sharing is None
                                 else promoted_sharing)
        self.german_week2 = (getattr(store, "german_week2", False) if replaying else True) if german_week2 is None             else german_week2
        self.weekly_learning = ((getattr(store, "weekly_learning", False) if replaying else True)
                                if weekly_learning is None else weekly_learning)
        self.looks_back = (getattr(store, "looks_back", False) if replaying else True) if looks_back is None \
            else looks_back
        self.run_filter = (getattr(store, "run_filter", False) if replaying else True) if run_filter is None \
            else run_filter
        self.investigator = ((getattr(store, "investigator", False) if replaying else True) if investigator is None
                             else investigator)
        self.careful_week = ((getattr(store, "careful_week", False) if replaying else False)
                             if careful_week is None else careful_week)
        self.mailbox_week2 = (((getattr(store, "mailbox_week2", False) if replaying else False)
                               if mailbox_week2 is None else mailbox_week2)
                              and self.investigator and not self.careful_week)   # careful_week has no week 2
        self.doubt_rule = ((getattr(store, "doubt_rule", False) if replaying else False)
                           if doubt_rule is None else doubt_rule)
        self.vendors2 = {**VENDORS2, **VENDORS2_LOOK_BACK} if self.looks_back else VENDORS2
        self.weller_look_back: list[str] = []          # what Weller found looking back when it joined
        self.chapters = (CHAPTERS_CAREFUL if self.careful_week
                         else CHAPTERS_BEFORE_2DEC if replaying and store.before_recall
                         else CHAPTERS_BEFORE_8DEC if not self.unnamed_countries
                         else ((CHAPTERS_MAILBOX if self.mailbox_week2 else CHAPTERS) if self.investigator
                               else CHAPTERS_BEFORE_15DEC) if self.german_week2
                         else CHAPTERS_BEFORE_10DEC)
        self.lanes = {"siloed": Lane("siloed", LocalMeko(), f"{self.run_id}-siloed"),
                      "learning2": Lane("learning2", store, f"{self.run_id}-meko", self.ledger, recall=self.recall,
                                        run_filter=self.run_filter, doubt_rule=self.doubt_rule)}
        self.done: list[tuple[Chapter, dict[str, Outcome]]] = []
        self.act: dict[str, Lane] = {}                 # week 3: Weller on its own and in the consortium
        self._net: tuple[list[dict], set] | None = None   # the consortium as read at the network chapter
        self._replay_revoked: set[tuple[str, str]] = set()  # revocations made while replaying (not recorded)
        self._replay_rejected: list[dict] = []          # forged records dropped while replaying (not recorded)
        self._writers: dict[str, tuple] = {}           # week 3 on two accounts: company -> (its store, conversation)
        self._host = None                              # week 3 on two accounts: the store of the datapack's owner
        meko = self.lanes["learning2"]
        self.reader = meko.reader = reader              # Claude, when there is a key (`reader.Reader.from_env`)
        meko.asks_investigator = self.investigator
        for lane in self.lanes.values():                # mailbox_week2, careful_week: the step-up's call, in both lanes
            lane.reviews_payments = self.mailbox_week2 or self.careful_week
        if self.investigator and reader is not None:
            meko.investigator = Investigator(reader)
        if reader is not None and (getattr(reader, "replays", False) or not isinstance(meko.store, Replayer)):
            # a replay holds only recorded calls: a live model there stays off the store; recorded answers do not,
            # because the recorded run told Meko about their tokens
            reader.store, reader.datapack = meko.store, meko.mem.signals_dp
        for doc in sorted(KNOWLEDGE.glob("*.md")):     # the company's policy and playbook, in Meko's knowledge base
            meko.store.knowledge_upload(meko.mem.patterns_dp, doc.name, doc.read_bytes())
        if self.recall and not self.careful_week:      # careful_week starts from an empty memory
            self._judged_before(meko, BUYER)
        if self.looks_back and not self.careful_week:
            for lane in self.lanes.values():
                lane.run_history(HISTORY[BUYER])

    @staticmethod
    def _judged_before(lane: Lane, company: str) -> None:
        """The bank-change emails the company's analyst judged legitimate before the story, in its auditor's memory."""
        for vendor, at, text in JUDGED_BEFORE[company]:
            lane.mem.remember_case(vendor, at, "legitimate", text)

    def recording_flags(self) -> dict:
        """What a recording of this run must say, so that its replay makes the same calls."""
        return dict(consortium_on_meko=self.week3_on_meko and not self.careful_week,   # careful_week has no week 3
                    two_accounts=self.two_accounts, recall=self.recall,
                    signed=self.signed, unnamed_countries=self.unnamed_countries,
                    promoted_sharing=self.promoted_sharing, german_week2=self.german_week2,
                    weekly_learning=self.weekly_learning, looks_back=self.looks_back, run_filter=self.run_filter,
                    investigator=self.investigator, mailbox_week2=self.mailbox_week2, careful_week=self.careful_week,
                    doubt_rule=self.doubt_rule)

    @property
    def next_chapter(self) -> Chapter | None:
        return self.chapters[len(self.done)] if len(self.done) < len(self.chapters) else None

    def advance(self) -> None:
        ch = self.next_chapter
        if ch is None:
            return
        if ch.act and not self.act:
            self._start_act()
        out = {}
        for mode, lane in (self.act if ch.act else self.lanes).items():
            if ch.kind == "events":
                out[mode] = lane.run_events(ch)
                if ch.key == "mon3" and mode == "consortium":
                    out[mode].lookback = self.weller_look_back
            elif ch.kind == "payments":
                out[mode] = lane.run_payments(ch)
            elif ch.kind == "network":
                if mode == "consortium":                   # Weller's confirmed case goes in for the next member
                    if lane.consortium_dp:                 # with Weller's own key, into the datapack Hallberg shares
                        self._promote_shared(lane.consortium_dp, self._share_list(
                            lane, BUYER2, lane.store, lane.consortium_dp, lane.mem.conversation("auditor"),
                            run=self.run_id))
                    else:
                        self._share_list_into(lane, BUYER2, lane)
                    self._net = self._consortium_hits(lane)   # read once, here: a replay holds this read
                learning = self.self_learning(lane, "V101") if mode == "consortium" and self.weekly_learning else []
                out[mode] = Outcome(ch.key, [], "", learning=learning)
            else:
                notes = self.explain(mode, "V001", ch.when) if ch.kind == "audit" else []
                learning, lookback = [], []
                if notes and mode == "learning2":
                    notes.append(self._save_report(lane, "V001", notes))
                    learning = self.self_learning(lane, "V001")
                    if self.looks_back:
                        lookback = self.look_back(lane, "V001", ch.when + timedelta(minutes=30))
                elif ch.kind == "summary" and mode == "learning2" and self.weekly_learning:
                    learning = self.self_learning(lane, "V002")     # week 2's confirmed case, Bergmann
                claude = self._claude_explains(lane, "V001") if notes and lane.reader is not None else []
                pattern = self._model_writes_pattern(lane, "V001") if notes and lane.reader is not None else []
                warning, warn_to = (self._model_warns_supplier(lane, "V001") if notes and lane.reader is not None
                                    else ([], ""))
                out[mode] = Outcome(ch.key, [], "", notes=notes, learning=learning, claude=claude, pattern=pattern,
                                    warning=warning, warn_to=warn_to, lookback=lookback)
        self.done.append((ch, out))

    @staticmethod
    def _claude_explains(lane: Lane, vendor_id: str) -> list[str]:
        """Claude's plain account of the first protective decision on a vendor, from its trace; sentences citing
        something the trace does not hold are dropped before they are shown."""
        d = next((x for x in lane.log if x["vendor_id"] == vendor_id and x["outcome"] != "allow"), None)
        if d is None:
            return []
        conv = lane.mem.conversation("auditor") if lane.reader.store is not None else None
        res = lane.reader.explain(d, lane.vendors[vendor_id].name, conv)
        lines = [s["text"] for s in res.items]
        if res.dropped:
            lines.append(f"({_n(len(res.dropped), 'sentence')} dropped: it cited something the trace does not hold)")
        if res.note:
            lines.append(f"{lane.reader.label}: {res.note}")
        return lines

    @staticmethod
    def _model_writes_pattern(lane: Lane, vendor_id: str) -> list[str]:
        """The model writes the confirmed case's attack pattern in plain words from its trace, with the same checks
        as an explanation, and the auditor saves what passes in Meko, next to the case files, for the other agents
        and the analyst. It is knowledge, not a rule: the measured rules still decide. In a replay with a live model
        nothing is written, since the recording holds no such call."""
        d = next((x for x in lane.log if x["vendor_id"] == vendor_id and x["outcome"] != "allow"), None)
        if d is None:
            return []
        from .reader import PATTERN_SYSTEM
        writes = lane.reader.store is not None
        conv = lane.mem.conversation("auditor") if writes else None
        name, ids = lane.vendors[vendor_id].name, {s.memory_id for s in d["signals"] if s.memory_id}
        res = lane.reader.explain_facts(lane.reader.facts(d, name), ids, f"{name}: attack pattern", conv,
                                        system=PATTERN_SYSTEM, job="pattern")
        lines = [s["text"] for s in res.items]
        if lines and writes:
            lane.store.memory_add(lane.mem.audit_dp, conv, "auditor",
                                  f"Attack pattern in plain words, {name} case, written by {lane.reader.label} and "
                                  f"checked against the decision's trace: {' '.join(lines)}",
                                  lane.mem._tag(dict(kind="pattern_note", vendor=vendor_id, trace=d["trace_id"])))
        if res.dropped:
            lines.append(f"({_n(len(res.dropped), 'sentence')} dropped: it cited something the trace does not hold)")
        if res.note:
            lines.append(f"{lane.reader.label}: {res.note}")
        return lines

    @staticmethod
    def _model_warns_supplier(lane: Lane, vendor_id: str) -> tuple[list[str], str]:
        """The model drafts a warning to the real supplier, whose account the thief is using and who may not know it.
        A bank cannot do this for its own customer; the company that pays can, because it still has the supplier's
        contact from before the change. Code sets that contact, never the model, and a sentence that holds any email
        address, phone number or bank account is dropped, so the thief's details can never reach the text. The
        draft is saved in Meko next to the case files; a person sends it."""
        d = next((x for x in lane.log if x["vendor_id"] == vendor_id and x["outcome"] != "allow"), None)
        if d is None:
            return [], ""
        from .reader import WARN_SYSTEM, contact_details
        v = lane.vendors[vendor_id]
        writes = lane.reader.store is not None
        conv = lane.mem.conversation("auditor") if writes else None
        ids = {s.memory_id for s in d["signals"] if s.memory_id}
        facts = lane.reader.facts(d, v.name)
        res = lane.reader.explain_facts(facts, ids, f"{v.name}: warning to the supplier", conv,
                                        system=WARN_SYSTEM, job="supplier warning")
        # the digits of every phone and account in the trace: a sentence with six or more of them in a row ("a number
        # ending 28817386") carries part of the thief's details even when no full number is written
        known = [re.sub(r"\D", "", m[0]) for rx in (PHONE, IBAN) for m in rx.finditer(facts)]
        lines, leaked = [], 0
        for s in res.items:
            text = _for_the_supplier(s["text"])
            runs = re.findall(r"\d{6,}", re.sub(r"(?<=\d)[  ./-](?=\d)", "", text))
            if contact_details(text) or any(r in k for r in runs for k in known):
                leaked += 1
            else:
                lines.append(text)
        changed = min((s.at for s in d["signals"] if s.type.startswith("contact.")), default=None)
        email, phone = v.email, v.phone
        if lane.ledger:                  # the vendor master's history, read as the analyst reads it: 60 days back
            then = d["at"] - timedelta(days=60)     # since Monday the vendor master itself holds the thief's contact
            email = lane.ledger.value_as_of(vendor_id, "email", then) or email
            phone = lane.ledger.value_as_of(vendor_id, "phone", then) or phone
        to = f"{email} and {phone}, the contact on file before " + (f"{changed:%A}'s change" if changed else "the change")
        drafted = bool(lines)                       # an address only for a warning the model actually wrote
        if lines and writes:
            lane.store.memory_add(lane.mem.audit_dp, conv, "auditor",
                                  f"Warning to {v.name}, checked against the decision's trace, to send to {to}; "
                                  f"drafted by {lane.reader.label}: {' '.join(lines)}",
                                  lane.mem._tag(dict(kind="supplier_warning", vendor=vendor_id, trace=d["trace_id"])))
        dropped = len(res.dropped) + leaked
        if dropped:
            lines.append(f"({_n(dropped, 'sentence')} dropped: it cited something the trace does not hold, or "
                         "it held contact details)")
        if res.note:
            lines.append(f"{lane.reader.label}: {res.note}")
        return lines, (to if drafted else "")

    @property
    def week3_on_meko(self) -> bool:
        """Whether Weller's consortium team runs on real Meko (or on the store being recorded): live, while recording,
        and in a replay of a recording that holds week 3. A replay of an older recording (weeks 1-2 only) and the
        offline simulator run week 3 on simulated accounts."""
        store = self.lanes["learning2"].store
        if isinstance(store, Replayer):
            return bool(getattr(store, "consortium_on_meko", False))
        return not isinstance(store, LocalMeko)

    @property
    def two_accounts(self) -> bool:
        """Whether Weller has a Meko account of its own: a second key live or while recording, or a replay of a run
        recorded so. Without one, week 3 on Meko puts both companies in one account (`_start_act_one_account`)."""
        store = self.lanes["learning2"].store
        if isinstance(store, Replayer):
            return store.two_accounts
        return self.make_member_store is not None

    def _start_act(self) -> None:
        """Week 3: Weller's two teams, both with Meko inside the company. The consortium team is Weller's own Meko
        account: a person invited it, once, in Meko's portal, to the `consortium` datapack that Hallberg's account
        hosts. Hallberg writes what it shares there with its own key (`_publish`), and Weller's agents read it with
        Weller's key (`_subscribe`); Hallberg's other datapacks stay out of Weller's reach. On real Meko when there is
        a second account, else on two simulated accounts. Weller on its own, the comparison, stays on the simulator."""
        hallberg = self.lanes["learning2"]
        if self.week3_on_meko and not self.two_accounts:
            self._start_act_one_account()
            return
        if self.week3_on_meko:
            host = hallberg.store
            member = (self.make_member_store() if self.make_member_store is not None
                      else hallberg.store.member("weller"))   # the replay of a run recorded on two accounts
        else:
            host = hallberg.store if isinstance(hallberg.store, LocalMeko) else LocalMeko()   # Hallberg's account
            member = LocalMeko()
        joined = Lane("learning2", member, f"{self.run_id}-weller-consortium", vendors=self.vendors2,
                      recall=self.recall, run_filter=self.run_filter, doubt_rule=self.doubt_rule)
        joined.in_consortium = True
        if self.recall:
            self._judged_before(joined, BUYER2)
        joined.consortium_dp = self._publish(hallberg, BUYER, host)
        if hasattr(host, "invite"):         # the simulator; on Meko, a person invited Weller's account in the portal
            host.invite(joined.consortium_dp, member)
        if self.looks_back:
            joined.run_history(HISTORY[BUYER2])
        self._subscribe(joined)
        alone = Lane("learning2", LocalMeko(), f"{self.run_id}-weller", vendors=self.vendors2, recall=self.recall)
        if self.recall:
            self._judged_before(alone, BUYER2)
        if self.looks_back:
            alone.run_history(HISTORY[BUYER2])
            self.weller_look_back = self.look_back_consortium(joined, MON3 + timedelta(hours=8, minutes=30))
        self.act = {"alone": alone, "consortium": joined}

    def _start_act_one_account(self) -> None:
        """Week 3 with one Meko account for both companies (live with one key, and recordings made before 2-dec): the
        consortium team runs in Hallberg's datapacks, where each run reads only its own memories (by run id), plus
        `weller-patterns` for its patterns and case files and the `consortium` datapack. It first receives what
        Hallberg shares, then reads the shared list back from the `consortium` datapack."""
        joined = Lane("learning2", self.make_store(), f"{self.run_id}-weller-consortium", vendors=self.vendors2,
                      patterns="weller-patterns", recall=self.recall, run_filter=self.run_filter,
                      doubt_rule=self.doubt_rule)
        joined.in_consortium = True
        if self.recall:
            self._judged_before(joined, BUYER2)
        if self.looks_back:
            joined.run_history(HISTORY[BUYER2])
        self.share(self.lanes["learning2"], BUYER, joined)
        joined.consortium = self._consortium_list(joined)
        alone = Lane("learning2", LocalMeko(), f"{self.run_id}-weller", vendors=self.vendors2, recall=self.recall)
        if self.recall:
            self._judged_before(alone, BUYER2)
        if self.looks_back:
            alone.run_history(HISTORY[BUYER2])
            self.weller_look_back = self.look_back_consortium(joined, MON3 + timedelta(hours=8, minutes=30))
        self.act = {"alone": alone, "consortium": joined}

    @staticmethod
    def infrastructure(lane: Lane, vendor_id: str) -> dict:
        """The account, device and phone of a confirmed attack, as the company's own systems logged them (the
        bank-change request and the phone change), and the decision trace behind the first stop."""
        req = lane.requests.get(vendor_id)
        phones = [s.extra.get("new_phone") for s in lane.mem.written
                  if s.vendor_id == vendor_id and s.type == "contact.phone_changed" and s.extra.get("new_phone")]
        stop = next((d for d in lane.log if d["vendor_id"] == vendor_id and d["outcome"] != "allow"), None)
        values = [(what, value) for what, value in (("bank account", req.data["new_iban"]),
                                                    ("device", req.data.get("device"))) if value] if req else []
        # mailbox_week2: a request entered from an email has no device, only its account is shared
        return dict(values=values + ([("phone", phones[-1])] if phones else []),
                    trace=stop["trace_id"] if stop else "")

    def _share_list(self, source: Lane, company: str, store, dp: str, conv: str,
                    run: str | None = None) -> list[str]:
        """The infrastructure of every attack `source`'s analyst confirmed goes into the consortium's datapack, as
        fingerprints: the account, phone and device themselves stay with the company that confirmed them. Returns the
        ids of the memories written."""
        ids: list[str] = []
        for vid, at in source.confirmed.items():
            case, info = source.vendors[vid].name, self.infrastructure(source, vid)
            for what, value in info["values"]:
                fp = fingerprint(what, value)
                fields = self._signed(company, dict(kind="infrastructure", what=what, fingerprint=fp, company=company,
                                                    case=case, confirmed=at.isoformat(), trace=info["trace"],
                                                    **({"run": run} if run else {})))
                text = (f"Confirmed attacker {what} shared by {company} as a fingerprint: {fp}, used in the {case} "
                        f"case confirmed on {at:%d %b %Y}; decision trace {info['trace']}.")
                ids += store.memory_add(dp, conv, "auditor", _with_fields(text, fields) if run else text, fields)
        return ids

    def _share_list_into(self, source: Lane, company: str, target: Lane) -> None:
        """One account: the list goes into the `consortium` datapack of `target`'s store."""
        store, conv = target.store, target.mem.conversation("auditor")
        dp = store.ensure_datapack("consortium", "Attacker infrastructure the member companies confirmed")
        self._share_list(source, company, store, dp, conv)

    def _publish(self, source: Lane, company: str, store) -> str:
        """Two accounts: what one member gives the consortium, written with its own key into the `consortium` datapack
        its account hosts and shares: the infrastructure of each attack its analyst confirmed, as fingerprints; each
        attack pattern a person approved; each confirmed case file; and the words of each confirmed scam email. Every
        account, phone, device and email address in them is a fingerprint, and each entry names the run. The signal
        memories, payments and vendor records stay at home. Returns the datapack's id."""
        dp = store.ensure_datapack("consortium", "Attacker infrastructure the member companies confirmed")
        conv = (source.mem.conversation("auditor") if store is source.store else
                store.conversation_create(dp, "auditor", f"{company}: what it shares with the consortium"))
        self._writers[company], self._host = (store, conv), store
        ids = self._share_list(source, company, store, dp, conv, run=self.run_id)
        for vid, at in source.confirmed.items():
            case, cand = source.vendors[vid].name, source.candidates.get(vid)
            tag = dict(company=company, case=case, confirmed=at.isoformat(), run=self.run_id)
            if cand and cand["promoted"]:
                fields = self._signed(company, dict(tag, kind="pattern", signal_types=cand["types"]))
                ids += store.memory_add(dp, conv, "auditor", _with_fields(
                    f"Attack pattern a person approved at {company} after the {case} case: these signals appeared "
                    f"within 30 days before an attempt to redirect payments to a new bank account. Signal types: "
                    f"[{', '.join(cand['types'])}]", fields), fields)
            if vid in source.requests:
                key = store.knowledge_upload(dp, f"consortium-case-{vid}-{self.run_id}.md",
                                             self._case_file(source, vid, shared=True).encode("utf-8"),
                                             conversation_id=conv)
                store.knowledge_ready(dp, key, conv)
            if source.mem.recall:
                for e in source.emails.get(vid, []):
                    if _asks_bank_change(e):
                        fields = self._signed(company, dict(tag, kind="case_email", label="scam"))
                        ids += store.memory_add(dp, conv, "auditor", _with_fields(masked(_email_text(e)), fields),
                                                fields)
        self._promote_shared(dp, ids)
        return dp

    def _promote_shared(self, dp: str, ids: list[str]) -> None:
        """Two accounts: the consortium's host promotes what a member wrote into the shared datapack. On Meko that is
        how a memory reaches the other members: a member (contributor) lists only its own memories and may not promote
        (403), while the datapack's owner may promote any member's (checked on 2026-12-09). So every record a member
        shares, signed in its own name, reaches every reader through the host; the signature, not the key that wrote
        or promoted it, says who it is from. Off in replays of runs recorded before 9-dec."""
        if self.promoted_sharing and ids:
            self._host.promote(dp, ids)

    def _subscribe(self, lane: Lane) -> None:
        """Two accounts: Weller reads the consortium's datapack with its own key. It gets the attacker infrastructure
        the members confirmed (fingerprints); each attack pattern a person approved at another member, which joins
        Weller's collective memory (round 5's rule: approved at one member, it counts at every member); and the words
        of each confirmed scam email, which join what Weller's inbox agent recalls by meaning. A case a member took
        back is left out."""
        hits = self._consortium_hits(lane)
        store, mem = lane.store, lane.mem
        conv = mem.conversation("auditor")
        self._writers[BUYER2] = (store, conv)
        for p in hits["patterns"]:
            if (p["company"], p["case"]) in hits["revoked"]:
                continue
            ids = store.memory_add(mem.patterns_dp, conv, "auditor",
                                   f"Attack pattern approved at {p['company']} after the {p['case']} case, shared by "
                                   f"the consortium: these signals appeared within 30 days before an attempt to "
                                   f"redirect payments to a new bank account. Signal types: "
                                   f"[{', '.join(p['signal_types'])}] [run {mem.run_id}]",
                                   dict(kind="pattern", company=p["company"], case=p["case"]))
            store.promote(mem.patterns_dp, ids)
            lane.shared_patterns[ids[0]] = f"from the {p['case']} case at {p['company']}"
        if mem.recall:
            for m, text in hits["emails"]:
                if (m["company"], m["case"]) not in hits["revoked"]:
                    mem.remember_case(m["case"], datetime.fromisoformat(m["confirmed"]), "scam", text,
                                      company=m["company"])
        lane.consortium = self._consortium_list(lane, hits)

    def share(self, source: Lane, company: str, target: Lane) -> None:
        """What one member gives the consortium, and only that: the infrastructure of each attack its analyst
        confirmed, as fingerprints; the attack patterns a person approved (into the receiving company's collective
        memory); and the confirmed case files (into its knowledge base), where every account, phone, device and email
        address is a fingerprint too. The signal memories, payments and vendor records stay at home; a case file
        names the case and summarises its signals. One account (`_start_act_one_account`)."""
        self._share_list_into(source, company, target)
        store, mem = target.store, target.mem
        conv = mem.conversation("auditor")
        for vid in source.confirmed:
            case, cand = source.vendors[vid].name, source.candidates.get(vid)
            if cand and cand["promoted"]:
                ids = store.memory_add(mem.patterns_dp, conv, "auditor",
                                       f"Attack pattern approved at {company} after the {case} case, shared by the "
                                       f"consortium: these signals appeared within 30 days before an attempt to "
                                       f"redirect payments to a new bank account. Signal types: "
                                       f"[{', '.join(cand['types'])}] [run {mem.run_id}]",
                                       dict(kind="pattern", company=company, case=case))
                store.promote(mem.patterns_dp, ids)
                target.shared_patterns[ids[0]] = f"from the {case} case at {company}"
            if vid in source.requests:
                key = store.knowledge_upload(mem.patterns_dp, f"consortium-case-{vid}.md",
                                             self._case_file(source, vid, shared=True).encode("utf-8"),
                                             conversation_id=conv)
                store.knowledge_ready(mem.patterns_dp, key, conv)
            if mem.recall:
                for e in source.emails.get(vid, []):
                    if _asks_bank_change(e):
                        mem.remember_case(case, source.confirmed[vid], "scam", masked(_email_text(e)),
                                          company=company)

    def _consortium_hits(self, lane: Lane) -> dict:
        """The consortium's datapack read back with the reader's own key: the shared list (`entries`), the revoked
        cases, the approved patterns and the confirmed scam emails (with their words). On two accounts Weller reads the
        promoted memories (`_promote_shared`), which every member may list; runs recorded before 9-dec read the
        datapack's listing, which then still returned what Hallberg's account wrote. Each entry's fields travel at the
        end of its text, each entry names its run, and a run reads only its own. When the run signs, a record counts
        only if the member it names signed it (`valid`); the others are dropped (`rejected`)."""
        if lane.consortium_dp:
            read = lane.store.promoted_list if self.promoted_sharing else lane.store.memory_list
            listed = read(lane.consortium_dp, lane.mem.conversation("auditor"), "auditor")
            rows = [(text, m) for text, m in map(_fields_of, listed) if m.get("run") == self.run_id]
        else:
            dp = lane.store.ensure_datapack("consortium", "Attacker infrastructure the member companies confirmed")
            rows = [(h.text, h.metadata) for h in lane.store.memory_search(
                dp, lane.mem.conversation("auditor"), "auditor",
                "confirmed attacker bank account device phone shared by revocation case", limit=100)]
        rejected: list[dict] = []
        if self.signed:
            verdicts = [self._genuine(m) for _, m in rows]
            rejected = [m for (_, m), ok in zip(rows, verdicts) if not ok]
            rows = [row for row, ok in zip(rows, verdicts) if ok]
        kind = lambda k: [(text, m) for text, m in rows if m.get("kind") == k]  # noqa: E731
        return dict(valid=len(rows) if self.signed else 0, rejected=rejected,
                    entries=[m for _, m in kind("infrastructure")],
                    revoked={(m["company"], m["case"]) for _, m in kind("revocation")},
                    patterns=[m for _, m in kind("pattern")],
                    emails=[(m, text) for text, m in kind("case_email")])

    @staticmethod
    def _print_of(entry: dict) -> str:
        """An entry's fingerprint (a run recorded before fingerprints holds the value: it is fingerprinted here)."""
        return entry.get("fingerprint") or fingerprint(entry["what"], entry["value"])

    def _consortium_list(self, lane: Lane, hits: dict | None = None) -> dict[str, dict]:
        """The shared list as Weller's agents read it from Meko: fingerprint -> where it came from (first
        confirmation that its member has not taken back)."""
        hits = hits or (self._consortium_hits(lane) if self._net is None else self._net)
        revoked = hits["revoked"] | self._replay_revoked
        out: dict[str, dict] = {}
        for m in sorted(hits["entries"], key=lambda m: m["confirmed"]):
            if (m["company"], m["case"]) not in revoked:
                out.setdefault(self._print_of(m), dict(m, confirmed=datetime.fromisoformat(m["confirmed"])))
        return out

    def _signed(self, company: str, fields: dict, forged: bool = False) -> dict:
        """`fields` signed in `company`'s name when the run signs (round 8): with `company`'s own key, which never goes
        into Meko, or, `forged`, with a key of the crew's own (`FORGER`), the best a stolen Meko key allows."""
        if not self.signed:
            return fields
        return dict(fields, signature=sign(fields, private_key(FORGER if forged else company)))

    @staticmethod
    def _genuine(m: dict) -> bool:
        """Round 8's check: a shared record counts only if its signature verifies against the public key of the member
        it names. What the reader's store adds is not part of the record: who wrote it (`agent_id`, `is_mine`) and, on
        real Meko, the datapack (`meko_datapack_id`, the only key Meko's search added in the run of 3 Dec). A
        revocation then takes back only that member's own entries, since cases are matched by member and case."""
        fields = {k: v for k, v in m.items()
                  if k not in ("signature", "agent_id", "is_mine") and not k.startswith("meko_")}
        return bool(m.get("company")) and verify(fields, m.get("signature", ""), public_key(m["company"]))

    def revoke(self, company: str, case: str, reason: str) -> list[str]:
        """A member takes back everything it shared about one case. Nothing is deleted: a revocation record, signed by
        the member when the run signs, goes into the consortium datapack (the audit trail stays), the shared list is
        read again without the case, and the pattern from that case stops counting in the members' checks. Returns
        the fingerprints that left the list."""
        return self._revocation(company, case, reason)

    def forge_revocation(self, company: str, case: str) -> list[str]:
        """Round 8's attack on the consortium, in the demo: a crew that stole Weller's Meko key writes a revocation in
        `company`'s name, to take off the list the case whose accounts it means to reuse. Meko lets that key write into
        the consortium's datapack, but `company`'s signing key never went into Meko, so the crew signs with a key of
        its own. When the run signs, every reader drops the record and the case stays on the list; when it does not,
        the case leaves the list. Returns the fingerprints that left the list."""
        return self._revocation(company, case, "the member's analyst found the confirmation was wrong", forger=BUYER2)

    def _revocation(self, company: str, case: str, reason: str, forger: str | None = None) -> list[str]:
        """A revocation in `company`'s name: written with `company`'s own Meko key, or with `forger`'s stolen one."""
        lane = self.act["consortium"]
        at = next(ch.when for ch in self.chapters if ch.key == "network")
        fields = dict(kind="revocation", company=company, case=case, at=at.isoformat(), reason=reason)
        if isinstance(lane.store, Replayer):
            # a replay holds no more calls: the record is checked here and applied to what Meko returned
            record = self._signed(company, fields, forged=forger is not None)
            if self.signed and not self._genuine(record):
                self._replay_rejected.append(record)
            else:
                self._replay_revoked.add((company, case))
        else:
            if lane.consortium_dp:                # two accounts: the writer's own Meko key (or the stolen one)
                store, conv = self._writers.get(forger or company) or (lane.store, lane.mem.conversation("auditor"))
                dp, fields = lane.consortium_dp, dict(fields, run=self.run_id)
            else:
                store, conv = lane.store, lane.mem.conversation("auditor")
                dp = store.ensure_datapack("consortium", "Attacker infrastructure the member companies confirmed")
            record = self._signed(company, fields, forged=forger is not None)
            text = (f"Revocation by {company}: everything shared about the {case} case is taken back on "
                    f"{at:%d %b %Y}. Reason: {reason}")
            ids = store.memory_add(dp, conv, "auditor", _with_fields(text, record) if lane.consortium_dp else text,
                                   record)
            if lane.consortium_dp:                # the host promotes it like every member's record (`_promote_shared`)
                self._promote_shared(dp, ids)
            self._net = self._consortium_hits(lane)
        before = set(lane.consortium)
        lane.consortium = self._consortium_list(lane)
        if (company, case) in (self._net or {}).get("revoked", set()) | self._replay_revoked:   # the readers took it
            lane.mem.revoked |= {mid for mid, src in lane.shared_patterns.items()
                                 if src == f"from the {case} case at {company}"}
        return sorted(before - set(lane.consortium))

    def network(self) -> dict:
        """The consortium after week 3, read back from its datapack, and when each of Weller's teams acted. When the
        run signs: how many records verified, and each record dropped (kind, the member it named, the case)."""
        lane, rows = self.act["consortium"], {}
        hits = self._consortium_hits(lane) if self._net is None else self._net
        entries, revoked = hits["entries"], hits["revoked"] | self._replay_revoked
        for m in sorted(entries, key=lambda m: (m["confirmed"], m["what"])):
            fp = self._print_of(m)
            row = rows.setdefault(fp, dict(what=m["what"], fingerprint=fp, by=[], active=False))
            gone = (m["company"], m["case"]) in revoked
            row["by"].append(f"{m['company']} ({m['case']} case, {datetime.fromisoformat(m['confirmed']):%d %b}, "
                             f"trace {m['trace'][:8]})" + (", taken back" if gone else ""))
            row["active"] = row["active"] or not gone
        cases = list(dict.fromkeys((m["company"], m["case"]) for m in sorted(entries, key=lambda m: m["confirmed"])))
        ask = min(e.ts for ch in self.chapters if ch.key == "tue3" for e in ch.events)
        return dict(rows=list(rows.values()), asked=ask, cases=cases, revoked=sorted(revoked), signed=self.signed,
                    valid=hits["valid"], rejected=[(m.get("kind"), m.get("company"), m.get("case"))
                                                   for m in hits["rejected"] + self._replay_rejected],
                    patterns=[src for mid, src in lane.shared_patterns.items() if mid not in lane.mem.revoked],
                    alone=self.act["alone"].first_action.get("V101"), consortium=lane.first_action.get("V101"),
                    consortium_froze="frozen" in lane.decisions.get("V101", {}).get("what", ""))

    def promote(self, vendor_id: str) -> bool:
        """A person approves the pattern: it becomes collective memory for every agent (Meko's promotion)."""
        lane = self.lanes["learning2"]
        cand = lane.candidates.get(vendor_id)
        if not cand or cand["promoted"]:
            return False
        lane.store.promote(lane.mem.patterns_dp, cand["ids"])
        cand["promoted"] = True
        return True

    def explain(self, mode: str, vendor_id: str, until: datetime) -> list[str]:
        """Plain-language account of the first protective decision on a vendor, or, when nothing was stopped, of the
        decisions that let the money through. The auditor agent rebuilds it from memory: the decision records it
        finds in `sentinel-audit` and the signals in `sentinel-signals`."""
        lane = self.lanes[mode]
        v = VENDORS[vendor_id]
        found = [d for d in lane.mem.decisions("auditor", vendor_id) if datetime.fromisoformat(d["at"]) <= until]
        stopped = [d for d in found if d.get("outcome", "block") != "allow"]
        if not stopped:
            lines = [f"No agent stopped anything for {v.name}."]
            for d in found:
                lines.append(f"{AGENT_NAMES[d['agent']]}, {datetime.fromisoformat(d['at']):%a %H:%M}: "
                             f"**{d['what']}**. Its decision record: {d['reasoning']}")
            per_agent: dict[str, list[Signal]] = {}
            for s in lane.mem.history("auditor", vendor_id, until):
                per_agent.setdefault(AGENT_NAMES[s.agent], []).append(s)
            lines.append("Each agent saw only its own part:")
            limits = {AGENT_NAMES["vendor_master"]: f"its limit to block a bank change is {BLOCK_BANK_CHANGE_AT}",
                      AGENT_NAMES["payments"]: f"its limit to hold a payment is {HOLD_AT}"}
            for name, ss in per_agent.items():
                risk, _ = risk_of(ss)
                lines.append(f"{name}: {_n(len(ss), 'signal')}, risk {risk} — "
                             + (limits.get(name) or "it decides nothing itself, and no other agent could read them"))
            return lines
        d = stopped[0]
        at = datetime.fromisoformat(d["at"])
        lines = [f"**{AGENT_NAMES[d['agent']]}, {at:%A %H:%M}: {d['what']}.** Risk {d['risk']}; rule: {d['rule']}.",
                 "The signals it found in Meko before it acted:"]
        for s in lane.mem.history("auditor", vendor_id, at):
            lines.append(f"{s.at:%a %H:%M} · {AGENT_NAMES[s.agent]} · `{s.type}` (+{s.weight}) — {s.detail}")
        lines.append(f"Reasoning saved with the decision: {d['reasoning']}")
        policy = lane.store.knowledge_search(lane.mem.patterns_dp, lane.mem.conversation("auditor"), "auditor",
                                             "bank-change request confirmed by calling the phone number on file "
                                             "60 days before, blocking a change", limit=1)
        if policy:
            text = " ".join(policy[0].text.replace("#", "").split())
            lines.append(f"Policy behind the rule, found in Meko's knowledge base: \"{_clip(text, 600)}\"")
        if lane.ledger:
            lines += self._ledger_lines(lane.ledger, vendor_id, until)
        return lines

    @staticmethod
    def _ledger_lines(ledger: Ledger, vendor_id: str, until: datetime) -> list[str]:
        """What the ledger holds about the case, each record with the id of the decision trace behind it in Meko."""
        v, out = VENDORS[vendor_id], []
        for b in ledger.table("bank_changes"):
            if b["vendor_id"] == vendor_id and b["decided_at"] and datetime.fromisoformat(b["decided_at"]) <= until:
                out.append(f"Ledger ({ledger.kind}): the bank-change request of "
                           f"{datetime.fromisoformat(b['requested_at']):%a %H:%M} to {_iban(b['new_iban'])} is recorded "
                           f"as **{b['outcome']}** at {datetime.fromisoformat(b['decided_at']):%a %H:%M} "
                           f"(decision trace `{str(b['trace_id'])[:8]}`)")
        for p in ledger.table("payments"):
            if p["vendor_id"] == vendor_id and datetime.fromisoformat(p["run_at"]) <= until:
                account = "the vendor's own account" if p["iban"] == v.iban else "a new account"
                out.append(f"Ledger: invoice {p['invoice_no']} for {_money(p['amount'])}, "
                           f"{datetime.fromisoformat(p['run_at']):%a %H:%M}, **{p['decision']}** to {account} "
                           f"({_iban(p['iban'])}; decision trace `{str(p['trace_id'])[:8]}`)")
        return out

    @staticmethod
    def _save_report(lane: Lane, vendor_id: str, lines: list[str]) -> str:
        """The auditor keeps the case report as an artifact in `sentinel-audit` (the same bytes give the same hash)."""
        report = f"# Case report: {VENDORS[vendor_id].name}\n\n" + "\n".join(f"- {ln}" for ln in lines) + "\n"
        digest = lane.store.artifact_put(lane.mem.audit_dp, lane.mem.conversation("auditor"), "auditor",
                                         f"case-{vendor_id}-{lane.mem.run_id}.md", report.encode("utf-8"),
                                         "text/markdown")
        return f"Case report saved in Meko as an artifact (sha256 {digest[:12]}…)"

    def self_learning(self, lane: Lane, vendor_id: str) -> list[str]:
        """Meko's self-learning loop, run by the auditor agent once a case is confirmed. Meko grades and logs every
        `context_search` (`selflearning_status` gives the counts); the auditor finds the vendor-master agent's question
        about this case in Meko's search log, adds what was missing (the confirmed case file) to the knowledge base,
        and asks Meko to replay the question (`selflearning_verify`) to check the fix."""
        if vendor_id not in lane.confirmed:
            return []
        mem, store = lane.mem, lane.store
        conv = mem.conversation("auditor")
        status = store.selflearning_status(mem.patterns_dp, conv)
        q = status.get("quality") or {}
        n = q.get("searches") or 0
        asked = lane.asked.get(vendor_id)
        row = store.search_log(mem.patterns_dp, conv, asked["query"], since=asked["asked_at"]) if asked else None
        if n:
            lines = [f"Meko's self-learning check of `{mem.patterns_name}`: {q.get('high') or 0} of {n} "
                     f"{'search' if n == 1 else 'searches'} today found a strong match"]
        else:   # seen on real Meko (11 Dec, Weller's account): the day's count was still 0 while the log had the search
            then = ", so the auditor looks the question up in Meko's search log" if row is not None else ""
            lines = [f"Meko's self-learning check of `{mem.patterns_name}`: its count for today shows no graded search "
                     f"yet{then}"]
        band = (row or {}).get("band") or (asked or {}).get("quality")
        if asked:
            lines.append(f"{'Strong' if band == 'high' else 'Weak'} search: the vendor-master agent's question on "
                         f"{asked['at']:%A %H:%M}, \"{asked['query']}\" (match {band})")
        key = store.knowledge_upload(mem.patterns_dp, f"case-{vendor_id}-{mem.run_id}.md",
                                     self._case_file(lane, vendor_id).encode("utf-8"), conversation_id=conv)
        store.knowledge_ready(mem.patterns_dp, key, conv)
        lines.append("The auditor agent adds what was missing to Meko's knowledge base: the confirmed case file, with "
                     "a short card for the attacker's bank account and one for its device, in the words the agents "
                     "ask with, and the order of the attacker's steps")
        if not asked or row is None or band == "high":
            lane.learning[vendor_id] = dict(quality=q)
            reason = ("no question about this case was asked" if not asked else
                      "Meko's search log does not list the question yet" if row is None else
                      "the question already found a strong match")
            return lines + [f"Nothing to replay: {reason}."]
        v = store.selflearning_verify(mem.patterns_dp, conv, row["id"])
        before, after = v.get("before") or {}, v.get("after") or {}
        score = {k: "none" if v.get("best_score") is None else f"{v['best_score']:.2f}"
                 for k, v in (("before", before), ("after", after))}
        lines.append(f"Meko replays the question: **{before.get('band')} → {after.get('band')}** (best match "
                     f"{score['before']} → {score['after']})")
        lane.learning[vendor_id] = dict(quality=q, before=before, after=after, outcome=v.get("outcome"),
                                        query=asked["query"], asked=asked["at"])
        return lines

    def look_back(self, lane: Lane, vendor_id: str, at: datetime) -> list[str]:
        """Looking back once a case is confirmed: the auditor searches Meko's memory of the six weeks before the attack
        for each account, phone and device the attackers used. What it finds at another supplier goes to the analyst,
        who calls that supplier on the number on file: a sign-in that looked routine then is a stolen password now. In
        silos nobody can, because the portal's log and the confirmed case sit in different systems."""
        mem, store = lane.mem, lane.store
        conv = mem.conversation("auditor")
        values = self.infrastructure(lane, vendor_id)["values"]
        start = min((s.at for s in mem.written if s.vendor_id == vendor_id), default=at)
        case = lane.vendors[vendor_id].name
        lines = [f"The auditor agent searches Meko's memory of the six weeks before the attack for what the attackers "
                 f"used in the {case} case: " + ", ".join(f"the {what} {_iban(value) if what == 'bank account' else value}"
                                                       for what, value in values)]
        found: dict[str, list[tuple[str, str, Signal]]] = {}
        for what, value in values:
            for h in store.memory_search(mem.signals_dp, conv, "auditor", f"{value}{mem._run_words()}", limit=20,
                                         **mem._only_ours()):
                s = Signal.from_hit(h)
                if (s is not None and mem._ours(h) and s.vendor_id != vendor_id and s.vendor_id in lane.vendors
                        and start - LOOK_BACK <= s.at < start and value in h.text):
                    found.setdefault(s.vendor_id, []).append((what, value, s))
        if not found:
            return lines + ["Nothing at another supplier in those six weeks."]
        for vid, items in found.items():
            what, value, s = items[0]
            v = lane.vendors[vid]
            lines.append(f"**Found at {v.name}:** {s.detail.rstrip('.')}, on {s.at:%a %d %b %H:%M}, "
                         f"{(start - s.at).days} days before the attack. "
                         + ("One sign-in from a new device looked routine then; next to the confirmed case it means "
                            "the attackers hold that supplier's password too" if s.type.startswith("portal.") else
                            "It looked harmless then; next to the confirmed case it is the same attackers"))
            searched = " · ".join(dict.fromkeys(f"{x[1]}{mem._run_words()}" for x in items))
            trace = self._freeze_found(lane, vid, at, [x[2] for x in items], case, searched, [
                f"search Meko's memory of the six weeks before the {case} attack for each account, phone and device "
                f"the attackers used", "keep what another supplier's systems logged", "the analyst calls that supplier "
                f"on the number on file"])
            lines.append(f"The analyst calls {v.name} on the number on file: nobody there did it. Its portal password "
                         f"is reset and **its bank details are frozen** until it confirms any change by phone "
                         f"(decision trace {trace[:8]})")
        return lines

    def look_back_consortium(self, lane: Lane, at: datetime) -> list[str]:
        """A member joins the consortium and looks back with what the others confirmed: its auditor fingerprints every
        account, phone and device its own agents logged in Meko in the six weeks before, and compares them with the
        consortium's fingerprints. Neither company sees the other's values."""
        mem, store = lane.mem, lane.store
        conv = mem.conversation("auditor")
        lines = [f"{BUYER2} joins the consortium with the fingerprints of what its members confirmed, never the values. "
                 f"Its auditor agent fingerprints every account, phone and device its own agents logged in Meko in the "
                 f"six weeks before, and compares"]
        found: dict[str, list[tuple[str, str, str, Signal]]] = {}
        query = f"portal login new device bank account phone{mem._run_words()}"
        for h in store.memory_search(mem.signals_dp, conv, "auditor", query, limit=50, **mem._only_ours()):
            s = Signal.from_hit(h)
            if s is None or not mem._ours(h) or not (at - LOOK_BACK <= s.at < at) or s.vendor_id not in lane.vendors:
                continue
            for what, value in found_in(h.text):
                if (fp := fingerprint(what, value)) in lane.consortium:
                    found.setdefault(s.vendor_id, []).append((what, value, fp, s))
        if not found:
            return lines + ["Nothing in its own logs matches."]
        for vid, items in found.items():
            what, value, fp, s = items[0]
            c, v = lane.consortium[fp], lane.vendors[vid]
            lines.append(f"**Found at {v.name}:** {s.detail.rstrip('.')}, on {s.at:%a %d %b %H:%M}. The {what}'s "
                         f"fingerprint, {fp}, is one {c['company']} confirmed in the {c['case']} case on "
                         f"{c['confirmed']:%d %b}: the same crew, {(at - s.at).days} days before this week's attack")
            trace = self._freeze_found(lane, vid, at, [x[3] for x in items], c["case"], query, [
                "search Meko for the six weeks of logins, accounts and phones its own agents logged", "fingerprint "
                "every account, phone and device in them", "compare with the consortium's fingerprints", "the analyst "
                "calls that supplier on the number on file"])
            lines.append(f"{BUYER2}'s analyst calls {v.name} on the number on file: nobody there did it. Its portal "
                         f"password is reset and **its bank details are frozen** until it confirms any change by phone "
                         f"(decision trace {trace[:8]})")
        return lines

    @staticmethod
    def _freeze_found(lane: Lane, vendor_id: str, at: datetime, sigs: list[Signal], case: str, query: str,
                      plan: list[str]) -> str:
        """What looking back found, after the analyst's call: the supplier's bank details frozen until it confirms a
        change by phone. The decision goes to Meko with the signals the search found; a freeze by the analyst is not
        reviewed again as a new case."""
        lane.mem.reads.append(("auditor", vendor_id, sigs))
        since = len(lane.mem.reads) - 1
        lane.mem.freezes.append(Action(at, "analyst", "freeze_vendor", vendor_id, 0, ["looking back"], case))
        trace = lane._decision("auditor", vendor_id, at, "bank details frozen after looking back", 0,
                               sorted({s.type for s in sigs}), f"freeze a supplier whose account the attackers of "
                               f"the {case} case used, until it confirms any change by phone", "freeze", since,
                               query=query, plan=plan + [f"freeze a supplier whose account the attackers of the {case} "
                                                         f"case used, until it confirms any change by phone"])
        if lane.ledger:
            lane.ledger.frozen(vendor_id, at, trace)
        return trace

    @staticmethod
    def _case_file(lane: Lane, vendor_id: str, shared: bool = False) -> str:
        """The confirmed case for Meko's knowledge base, written from what the company's own systems logged: one short
        card for the attacker's bank account and one for its device, each in the words the agents use when they ask
        about a new request, then the case itself. Meko searches a file section by section, and a long case section
        matches a short question about one account only weakly: in a probe on real Meko (docs/MEKO_SMOKE.md, 5 Dec
        2026) the agents' question matched the case alone at 0.64 (mid) and an account card like these at 0.85
        (high). Each card carries the case's title, so a card found alone still names its case. The copy `shared`
        with the consortium shows every account, phone, device and email address as its fingerprint."""
        v, req = lane.vendors[vendor_id], lane.requests[vendor_id]
        stop = next((d for d in lane.log if d["vendor_id"] == vendor_id and d["outcome"] != "allow"), None)
        sigs = sorted(stop["signals"] if stop else [], key=lambda s: s.at)
        iban, device, country = req.data["new_iban"], req.data.get("device"), req.data.get("country")
        where = COUNTRIES.get(iban[:2], iban[:2])
        seen = "; ".join(f"{s.at:%a %d %b %H:%M} {s.type} ({s.detail.rstrip('.')})" for s in sigs)
        account = (f"{fingerprint('bank account', iban)} (an account in {where}, {iban[:2]})" if shared else
                   f"{iban} ({where})")
        dev, title = fingerprint("device", device) if shared and device else device, f"{CASE_TITLE} {v.name} ({vendor_id})"
        confirmed = f"{lane.confirmed[vendor_id]:%A %d %B %Y}"
        cards = [f"# {title}: the bank account {account}\nThe bank account {account} appeared in an earlier confirmed "
                 f"fraud case: the attackers asked to be paid there in the vendor-account takeover of {v.name}, "
                 f"confirmed on {confirmed}. A bank-change request to this account comes from the same attackers."]
        if device:                          # mailbox_week2: a request entered from an email has no device
            cards.append(f"# {title}: the device {dev}\nThe device {dev} appeared in an earlier confirmed fraud case: "
                         f"the bank-change request in the vendor-account takeover of {v.name} came from it, through "
                         f"the {req.data['via']}, confirmed on {confirmed}.")
        lines = [
            f"# {title}, {req.ts:%B %Y}",
            f"Vendor-account takeover confirmed by the analyst on {lane.confirmed[vendor_id]:%A %d %B %H:%M}, by "
            f"calling the vendor on the phone number on file 60 days earlier: the vendor never asked to change its bank "
            f"details. [run {lane.mem.run_id}]",
            f"- Bank account in the request: {account}, account holder given as {req.data['holder']}, entered "
            f"through the {req.data['via']}",
            f"- Device of the portal session: {dev}, from {COUNTRIES.get(country, country)}" if device else
            "- No portal session: the request came by email from the vendor's own address, so its mailbox was "
            "broken into",
            "- What the agents saw, in order: " + (masked(seen) if shared else seen),
            f"- Signal types: [{', '.join(sorted(observable(s.type for s in sigs)))}]"]
        if shared:
            lines.append("- Shared by the consortium: accounts, phones, devices and email addresses appear as their "
                         "fingerprints (HMAC-SHA256 with the members' key); a member recognises one by fingerprinting "
                         "what its own systems logged.")
        return "\n\n".join(cards) + "\n\n" + "\n".join(lines + [""])

    def summary(self) -> dict[str, dict]:
        out = {}
        for mode, lane in self.lanes.items():
            out[mode] = dict(lost=lane.lost(), first_action=dict(lane.first_action),
                             calls=len(lane.store.calls), promoted=sum(c["promoted"] for c in lane.candidates.values()))
        return out

    def change_after_approval(self, what: str = "iban") -> dict:
        """A person's approval bound to the exact payment (`approvals.py`, added on 2026-12-15), tried on Nordwind's
        invoice in week 1's payment run, as the team sharing Meko paid it. Hallberg's head of accounts payable approves
        the payment, signed with the approver's own key; then the payment instruction is changed before the bank file
        is written: its IBAN becomes the account the crew asked for (`what="iban"`), or its amount grows by one cent
        (`"amount"`). The bank-file check (`approvals.bank_file`) runs on the payment as approved and as changed. It
        only reads what the run holds and calls nothing (no Meko, no ledger, no model), so a replay has no call to
        miss, and nothing in the story changes."""
        if what not in ("iban", "amount"):
            raise ValueError(f"what changes after the approval: 'iban' or 'amount', not {what!r}")
        lane = self.lanes["learning2"]
        inv = next(i for i in INVOICES["run1"] if i.vendor_id == "V001")
        paid = next((p for p in lane.payments if p["invoice"] == inv.data["invoice_no"]), None)
        if paid is None:
            raise ValueError("week 1's payment run has not run yet")
        payment = Payment(BUYER, paid["vendor"], paid["iban"], paid["amount"], inv.data["currency"], paid["invoice"])
        at = RUNS["run1"] + timedelta(minutes=15)
        approval = approve(payment, APPROVER, at, private_key(APPROVER))
        if what == "iban":
            req = lane.requests.get("V001")
            crew = ([(req.data["new_iban"], f"the account the crew asked for on {req.ts:%a %d %b}")] if req else []) + [
                (c["iban"], "an account of the crew's") for c in CREW.values()]
            new, whose = next((i, w) for i, w in crew if normal_iban(i) != normal_iban(payment.iban))
            changed = replace(payment, iban=new)
            change = f"The IBAN in the payment instruction was then changed to {_iban(normal_iban(new))}, {whose}"
        else:
            changed = replace(payment, amount=Decimal(str(payment.amount)) + Decimal("0.01"))
            change = f"The amount in the payment instruction was then changed by one cent, to {_money(changed.amount)}"
        as_approved = bank_file([], [payment], {payment.ref: approval}, APPROVER_KEYS)[0] == [payment]
        _, back = bank_file([], [changed], {changed.ref: approval}, APPROVER_KEYS)
        line = (f"{BUYER.split()[0]}'s head of accounts payable approved {_money(payment.amount)} to {payment.vendor}, "
                f"IBAN {_iban(normal_iban(payment.iban))}, on {at:%a %d %b} at {at:%H:%M}, and signed the approval. "
                f"{change}: " + ("the signature no longer matches, so the payment stays out of the bank file and goes "
                                 "back to a person." if back else
                                 "the signature still matches, so the payment goes into the bank file."))
        return dict(what=what, approval=approval, approved=payment, changed=changed, as_approved_in_file=as_approved,
                    back_to_person=bool(back), line=line)


SERIES_ACCOUNT = re.compile(r"bank account (\S+) ")


def learning_series_report(path: Path) -> tuple[list[dict], "learning_series.Series"]:
    """The self-learning series of a recorded run (`scripts/record_run.py --real --series`, docs/HYPOTHESES.md):
    for each question the series replayed, the bank-change request it was about, whose account it named, Meko's grade
    when the vendor-master agent asked it (the search log, on the tape) and when the series replayed it at the end of
    the run; and the series module's own report, rebuilt from the tape: the search log the series read and Meko's
    verdicts on its replays, in the order they came. The report counts from when each question was asked, and keeps
    Meko's own "before" too: for a question the story had already replayed once, right after its case file went in,
    Meko compares with that replay, not with the asking."""
    from . import learning_series
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    s = data["series"]
    mine = [e for e in data["entries"] if not e.get("account")]      # Hallberg's account, where the series ran
    last = max(i for i, e in enumerate(mine) if e["method"] == "query_log")
    asked: dict[str, dict] = {}
    for row in mine[last]["result"]:                    # oldest first: the newest asking wins, as in the series
        asked[row["query"]] = row
    rows = []
    for r in s["replays"]:
        m = SERIES_ACCOUNT.search(r["query"])
        iban = m[1] if m else ""
        vendor = next((v.name for v in VENDORS.values() if f"request for {v.name}" in r["query"]), "?")
        a = asked.get(r["query"], {})
        rows.append(dict(request=vendor, account="the crew's, a confirmed case" if iban in ATTACKER_IBANS else
                         "the supplier's own, a real change" if iban == V003_NEW_IBAN else "?",
                         asked=a.get("band"), best_asked=a.get("best_score"), at_the_end=r["after"],
                         best_at_the_end=r["score_after"]))
    verdicts = iter([e["result"] for e in mine[last + 1:] if e["method"] == "selflearning_verify"])

    class Tape:                                         # what the series read and what Meko answered, on the tape
        def query_log(self, datapack_id, conversation_id, since=None):
            return mine[last]["result"]

        def selflearning_verify(self, datapack_id, conversation_id, log_id):
            return next(verdicts)
    series = learning_series.run_series(Tape(), "sentinel-patterns", "")
    recorded = [(x["query"], x["after"], x["score_after"]) for x in s["replays"]]
    if [(r.query, r.after, r.score_after) for r in series.replays] != recorded:
        raise ValueError(f"{path}: the series rebuilt from the tape differs from the one recorded")
    return rows, series

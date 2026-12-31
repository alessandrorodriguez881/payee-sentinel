"""The demo's world: Hallberg's and Weller's suppliers, the crew's accounts, phones and devices, and the chapters of
each week with their events (`story.py` plays them, one chapter a step). Everything is invented."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
import json
from pathlib import Path
import random
import re

from .agents import BANK_WORDS
from .fingerprint import IBAN
from .scenario import Event, Vendor, _bank_change_email, fictional_iban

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


def _invoice(vid: str, no: str, amount: float, due: datetime, vendors: dict[str, Vendor] = VENDORS) -> Event:
    v = vendors[vid]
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

# Until 8-dec the attackers logged in from named countries (Nigeria, and Russia in week 2), a stereotype.
# Since then the story names none: XA and XB, codes ISO 3166 leaves to its users, stand for countries the vendor has
# never logged in from, which is all the agents check. A recording made before replays the story as it ran.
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
            "account. A payment the rules hold after a bank change waits for a call to the number on file 60 days "
            "earlier.",
            kind="payments"),
]
assert all(e.data["vop"] == "match" for ch in CHAPTERS_CAREFUL for e in ch.events if e.kind == "bank_change_request")

# Round 28 (docs/HYPOTHESES.md, "the same thief signs up at a second company as a new supplier"): the Monday and the
# Thursday after round 21's week, at Weller Maschinenbau, another member of the consortium. Hallberg's call reached the
# real Dupont, which closed its mailbox; the thief, who does not know his account is burnt, had seen Weller's first
# order to Dupont there, and sends Weller the new-supplier form himself: Dupont's name, an address of his own and the
# same account. Weller has never dealt with Dupont, so it has no number on file 60 days earlier to call and no earlier
# account to compare. Both of Weller's teams share Meko inside the company (`ACT_LANES`); the one in the consortium also
# reads what Hallberg shares. It runs only with `Story(careful_week=True, second_company=True)` and in the replay of its
# recording.
MON_D = datetime(2026, 12, 14)
NEW_AT_WELLER = {"V103": Vendor("V103", VENDORS["V005"].name, "FR", "dupont-emballages-sas.example",
                                "accounts@dupont-emballages-sas.example", "", "", VENDORS["V005"].name, ["FR"], [],
                                30, 18940.0, 30)}       # no number and no account on file: only what the form says
CAREFUL_INVOICES["second_run"] = [
    _invoice("V103", "DE-2026-001", 18940.00, MON_D + timedelta(days=4), NEW_AT_WELLER),
    _invoice("V101", "BS-40718", 12480.00, MON_D + timedelta(days=4), VENDORS2),
    _invoice("V102", "LH-7731", 7310.50, MON_D + timedelta(days=7), VENDORS2_LOOK_BACK)]
CHAPTERS_SECOND = [
    Chapter("second_mon", MON_D + timedelta(hours=9, minutes=40), "Monday 14 Dec · a second company, a new supplier",
            "Weller Maschinenbau, another company, has just placed its first order with Dupont. The thief saw it in "
            "Dupont's mailbox, before Dupont shut him out. He sends Weller the new-supplier form himself: Dupont's name, "
            "and the account he used at Hallberg. The bank says the name matches, and Weller has no old number to call: "
            "Dupont is new to it. One of its two teams also reads the Meko datapack where Hallberg shares its confirmed "
            "case.",
            events=[Event("V103-N1", MON_D + timedelta(hours=9, minutes=40), "vendor_master", "new_supplier", "V103",
                          dict(via="form", new_iban=CAREFUL_CREW["V005"]["iban"], holder=VENDORS["V005"].name,
                               device=None, country=None, vop="match"))],
            review_after=True, act=True, vendor="V103"),
    Chapter("second_run", MON_D + timedelta(days=3, hours=8), "Thursday 17 Dec · Weller's payment run",
            "Weller's payments agent starts a new session with three payments due. One is the first invoice in "
            "Dupont's name, €18,940: the thief sent it. Nobody at Weller has met him before.",
            kind="payments", act=True),
]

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

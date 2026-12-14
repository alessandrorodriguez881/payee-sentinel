"""Synthetic accounts-payable world for Payee Sentinel.

One invented buyer (Hallberg Components GmbH) pays about 60 invented vendors in a payment run every Thursday at
08:00. Over six weeks the world produces events on five channels: the vendor portal, the AP inbox, the support line,
the vendor master (bank-change requests and the clerk's callbacks) and invoices.

A few vendors are attacked: someone takes over their portal or mailbox, or talks the support line into changing a
phone number, and then asks for payments to go to a new bank account. Other vendors do legitimate things that look
similar (a real bank change, a trip abroad, a new AP clerk with a new laptop). Every event carries hidden ground
truth (`attack_id`, `benign_id`) that only the evaluation reads.

The world only holds what happens outside the buyer's control. Whether a bank change gets applied and whether a
payment is released depends on the agents, so `evaluate.py` decides those.

Everything is invented. IBANs have valid check digits around random account numbers.

Round 9 swaps the invented vendors for a real payer's supplier book (`load_book`): the City of Madrid's 2025
payments to companies, pseudonymised (Ayuntamiento de Madrid, CC BY 4.0; see `data/README.md`). Each vendor keeps
its real number of obligations in 2025 and its real amounts; the attacks and look-alike cases stay invented.
"""
from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from pathlib import Path
import random
import string

BUYER = "Hallberg Components GmbH"
START = datetime(2026, 10, 5)            # a Monday
WEEKS = 6
STORY_VENDOR = "Nordwind Logistik GmbH"  # the vendor in the demo story

COUNTRIES = {  # country: (BBAN pattern, phone prefix, domain suffix, legal suffix, name parts)
    "DE": ("n18", "+49", ".de", "GmbH", ["Nordwind", "Bergmann", "Kessler", "Falkenrot", "Steinhof", "Weber",
                                         "Lindauer", "Hartwig"]),
    "AT": ("n16", "+43", ".at", "GmbH", ["Alpenkraft", "Huber", "Donautal"]),
    "NL": ("a4n10", "+31", ".nl", "B.V.", ["Van Dijk", "Bakker", "Zeeland"]),
    "FR": ("n23", "+33", ".fr", "SAS", ["Dupont", "Lefevre", "Rhodanie"]),
    "IT": ("a1n22", "+39", ".it", "S.r.l.", ["Bertoli", "Ferraro", "Lombarda"]),
    "ES": ("n20", "+34", ".es", "S.L.", ["Vasquez", "Iberforja", "Montoya"]),
    "PL": ("n24", "+48", ".pl", "Sp. z o.o.", ["Kowalski", "Wislany"]),
}
TRADES = {"DE": ["Logistik", "Metallbau", "Elektrotechnik", "Verpackung", "Kunststoff", "Antriebe", "Werkzeuge"],
          "AT": ["Stahl", "Hydraulik", "Elektro"], "NL": ["Elektro", "Logistiek", "Kunststoffen"],
          "FR": ["Emballages", "Mecanique", "Transports"], "IT": ["Imballaggi", "Meccanica", "Cuscinetti"],
          "ES": ["Metales", "Transportes", "Componentes"], "PL": ["Narzedzia", "Odlewnia"]}
COUNTRY_WEIGHTS = {"DE": 28, "AT": 6, "NL": 6, "FR": 6, "IT": 6, "ES": 5, "PL": 3}
FAR_COUNTRIES = ["NG", "RU", "BR", "VN", "TR", "UA", "RO", "BG"]  # where an attacker may log in from
MULE_IBAN_COUNTRIES = ["LT", "PL", "BG", "RO", "GB", "CY"]
EXTRA_BBAN = {"LT": "n16", "BG": "a4n14", "RO": "a4n16", "GB": "a4n14", "CY": "n24"}

URGENCY = ["before Friday's payment run", "urgently, as our old account is being closed this week",
           "as soon as possible, our auditors require it", "today if possible"]


@dataclass
class Vendor:
    id: str
    name: str
    country: str
    domain: str
    email: str
    phone: str
    iban: str
    holder: str
    usual_countries: list[str]
    devices: list[str]
    cadence_days: int
    mean_amount: float
    terms_days: int
    amounts: list[float] = field(default_factory=list)   # round 9: the supplier's real amounts, drawn per invoice


@dataclass
class Event:
    id: str
    ts: datetime
    channel: str          # portal | inbox | support | vendor_master | invoices
    kind: str
    vendor_id: str
    data: dict
    attack_id: str | None = None   # hidden ground truth
    benign_id: str | None = None   # hidden ground truth: a legitimate look-alike case


@dataclass
class Case:
    """An attack or a benign look-alike, with its events in order (hidden ground truth)."""
    id: str
    kind: str
    vendor_id: str
    event_ids: list[str] = field(default_factory=list)
    new_iban: str | None = None
    controlled_phone: str | None = None   # attacks: a phone the attacker answers


@dataclass
class World:
    seed: int
    vendors: dict[str, Vendor]
    events: list[Event]
    attacks: list[Case]
    benign: list[Case]
    # round 4 (best practices): Verification of Payee per bank-change request, and one uniform draw per callback
    # (the clerk follows the payment policy when the draw is under the compliance rate)
    vop: dict[str, str] = field(default_factory=dict)
    policy_draw: dict[str, float] = field(default_factory=dict)

    @property
    def payment_runs(self) -> list[datetime]:
        first = START + timedelta(days=3, hours=8)  # Thursday 08:00
        return [first + timedelta(weeks=w) for w in range(WEEKS)]

    def events_of(self, vendor_id: str) -> list[Event]:
        return [e for e in self.events if e.vendor_id == vendor_id]


# ---------- small generators ----------

def _bban(rng: random.Random, pattern: str) -> str:
    out, i = "", 0
    while i < len(pattern):
        kind, j = pattern[i], i + 1
        while j < len(pattern) and pattern[j].isdigit():
            j += 1
        n = int(pattern[i + 1:j])
        pool = string.digits if kind == "n" else string.ascii_uppercase
        out += "".join(rng.choice(pool) for _ in range(n))
        i = j
    return out


def make_iban(rng: random.Random, country: str) -> str:
    pattern = COUNTRIES[country][0] if country in COUNTRIES else EXTRA_BBAN[country]
    bban = _bban(rng, pattern)
    digits = "".join(str(int(c, 36)) for c in bban + country + "00")
    check = 98 - int(digits) % 97
    return f"{country}{check:02d}{bban}"


# Where each country's bank code sits in the BBAN, and what blanks it. The story's IBANs keep valid check digits
# around a bank code no bank has, so none can be a real account; the simulator's random ones exist only while it runs.
NO_BANK = {"DE": (0, 8, "0"), "FR": (0, 5, "0"), "IT": (1, 6, "0"), "LT": (0, 5, "0"), "NL": (0, 4, "X"),
           "PL": (0, 8, "0")}


def fictional_iban(rng: random.Random, country: str) -> str:
    """`make_iban`, with the same random draws, then the bank code blanked and the check digits computed again."""
    bban = make_iban(rng, country)[4:]
    a, b, fill = NO_BANK[country]
    bban = bban[:a] + fill * (b - a) + bban[b:]
    digits = "".join(str(int(c, 36)) for c in bban + country + "00")
    return f"{country}{98 - int(digits) % 97:02d}{bban}"


def iban_is_valid(iban: str) -> bool:
    moved = iban[4:] + iban[:4]
    return int("".join(str(int(c, 36)) for c in moved)) % 97 == 1


def _phone(rng: random.Random, prefix: str) -> str:
    return f"{prefix} {rng.randint(100, 999)} {rng.randint(1000000, 9999999)}"


def _lookalike(rng: random.Random, domain: str) -> str:
    name, dot, tld = domain.rpartition(".")
    tricks = [lambda s: s.replace("l", "1", 1) if "l" in s else s + "s",
              lambda s: s.replace("i", "l", 1) if "i" in s else s + "-pay",
              lambda s: s.replace("m", "rn", 1) if "m" in s else s.replace("o", "0", 1),
              lambda s: s + "-group",
              lambda s: s[:-1] + s[-1] * 2]
    fake = rng.choice(tricks)(name)
    if fake == name:
        fake = name + "-billing"
    return fake + dot + (tld if rng.random() < 0.6 else "com")


def _device(rng: random.Random) -> str:
    return "dev-" + "".join(rng.choice("0123456789abcdef") for _ in range(6))


def _slug(name: str) -> str:
    keep = "".join(c for c in name.lower().split(" gmbh")[0].split(" b.v.")[0] if c.isalnum() or c == " ")
    return "-".join(keep.split()[:2])


def _make_vendors(rng: random.Random, n: int) -> dict[str, Vendor]:
    vendors, names = {}, set()
    countries = list(COUNTRY_WEIGHTS)
    weights = list(COUNTRY_WEIGHTS.values())
    while len(vendors) < n:
        c = "DE" if not vendors else rng.choices(countries, weights)[0]
        _, prefix, tld, legal, parts = COUNTRIES[c]
        name = STORY_VENDOR if not vendors else f"{rng.choice(parts)} {rng.choice(TRADES[c])} {legal}"
        if name in names:
            continue
        names.add(name)
        vid = f"V{len(vendors) + 1:03d}"
        domain = _slug(name) + tld
        vendors[vid] = Vendor(
            id=vid, name=name, country=c, domain=domain, email=f"accounts@{domain}", phone=_phone(rng, prefix),
            iban=make_iban(rng, c), holder=name, usual_countries=[c] + (["DE"] if c != "DE" and rng.random() < 0.3
                                                                        else []),
            devices=[_device(rng) for _ in range(rng.randint(1, 2))], cadence_days=rng.choice([7, 14, 14, 28, 28]),
            mean_amount=round(rng.lognormvariate(9.3, 0.8), -1), terms_days=rng.choice([14, 30, 30]))
    return vendors


BOOK_MIN_OBLIGATIONS = 4   # round 9 draws its vendors from suppliers paid at least quarterly
BOOK_TERMS_DAYS = 30       # the legal payment limit for a Spanish public payer


def load_book(path: str | Path) -> list[dict]:
    """Round 9's supplier book: one row per pseudonymised company, with its 2025 obligations and amounts."""
    with Path(path).open(encoding="utf-8", newline="") as f:
        return [dict(id=r["id"], legal=r["legal"], obligations=int(r["obligations"]),
                     amounts=[float(a) for a in r["amounts"].split("|")]) for r in csv.DictReader(f)]


LOGIN_ATTACKS = ("portal_takeover", "slow_burn")   # the attacks that log in to the portal


def load_logins(path: str | Path) -> dict:
    """Round 10's real login profile (`data/rba_login_profile.json`, derived from the RBA dataset) as the simulator
    uses it: for a supplier's routine successful login, the chances of a new device only, a new country only, both,
    and a burst of 5 failed logins before it; and the real takeover logins an attacker copies."""
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    ok, n = d["legit"]["legit_successful"], d["legit"]["legit_successful"]["logins"]
    return dict(both=ok["both"] / n, device=(ok["new_combo"] - ok["both"]) / n,
                country=ok["new_country_known_combo"] / n, burst=d["legit"]["failed_bursts"] / n,
                ato=[(a["new_combo"], a["new_country"], a["failed_prior_hour"]) for a in d["ato"]])


def _book_vendors(rng: random.Random, n: int, book: list[dict]) -> dict[str, Vendor]:
    """`n` suppliers drawn from the real book: Spanish, invoicing every 365/obligations days (7 to 91), each invoice
    an amount the supplier really billed in 2025; the usual amount is the mean of those amounts."""
    vendors = {}
    active = [r for r in book if r["obligations"] >= BOOK_MIN_OBLIGATIONS]
    for k, row in enumerate(rng.sample(active, n), 1):
        name = f"Supplier {row['id']} {row['legal']}"
        domain = f"supplier-{row['id'].lower()}.es"
        vendors[f"V{k:03d}"] = Vendor(
            id=f"V{k:03d}", name=name, country="ES", domain=domain, email=f"accounts@{domain}",
            phone=_phone(rng, COUNTRIES["ES"][1]), iban=make_iban(rng, "ES"), holder=name, usual_countries=["ES"],
            devices=[_device(rng) for _ in range(rng.randint(1, 2))],
            cadence_days=min(91, max(7, round(365 / row["obligations"]))),
            mean_amount=max(10.0, round(sum(row["amounts"]) / len(row["amounts"]), -1)), terms_days=BOOK_TERMS_DAYS,
            amounts=row["amounts"])
    return vendors


class _Builder:
    def __init__(self, rng: random.Random):
        self.rng, self.events, self._n = rng, [], 0

    def add(self, ts, channel, kind, v: Vendor, case: Case | None = None, benign: bool = False, **data) -> Event:
        self._n += 1
        e = Event(f"E{self._n:05d}", ts, channel, kind, v.id, data,
                  attack_id=None if benign or case is None else case.id,
                  benign_id=case.id if benign and case is not None else None)
        self.events.append(e)
        if case is not None:
            case.event_ids.append(e.id)
        return e


def _work_time(rng: random.Random, day: datetime) -> datetime:
    return day + timedelta(hours=rng.randint(8, 17), minutes=rng.randint(0, 59))


# ---------- background activity ----------

def _background(b: _Builder, vendors: dict[str, Vendor]) -> None:
    rng = b.rng
    end = START + timedelta(weeks=WEEKS)
    for v in vendors.values():
        # invoices on the vendor's cadence (they arrive by email to the AP inbox)
        t = START - timedelta(days=rng.randint(0, v.cadence_days))
        k = 0
        while t < end:
            if t >= START - timedelta(days=v.terms_days):
                k += 1
                amount = (rng.choice(v.amounts) if v.amounts else
                          round(max(300.0, rng.gauss(v.mean_amount, v.mean_amount * 0.25)), 2))
                b.add(max(t, START - timedelta(days=v.terms_days)), "invoices", "invoice", v,
                      invoice_no=f"{v.id}-{2026}{k:03d}", amount=amount, currency="EUR",
                      due=(t + timedelta(days=v.terms_days)).date().isoformat(), sender=v.email)
            t += timedelta(days=v.cadence_days)
        # portal logins from usual devices and countries, with an occasional typo
        day = START
        while day < end:
            if rng.random() < 0.35:
                ts = _work_time(rng, day)
                if rng.random() < 0.08:
                    for _ in range(rng.randint(1, 2)):
                        b.add(ts, "portal", "login", v, device=rng.choice(v.devices), country=v.country,
                              success=False)
                        ts += timedelta(seconds=rng.randint(5, 40))
                b.add(ts, "portal", "login", v, device=rng.choice(v.devices), country=v.country, success=True)
            day += timedelta(days=1)
        # payment-status questions and calls
        for _ in range(rng.randint(0, 2)):
            ts = _work_time(rng, START + timedelta(days=rng.randint(0, 7 * WEEKS - 1)))
            if rng.random() < 0.6:
                b.add(ts, "inbox", "email", v, sender=v.email, reply_to=None,
                      subject="Payment status", body=f"Hello, could you tell us when invoice {v.id}-2026001 "
                                                     f"will be paid? Kind regards, {v.name}")
            else:
                b.add(ts, "support", "call", v, caller=v.phone, request="invoice_status", verified_by="invoice_no")
        if rng.random() < 0.1:  # forgot password, from a usual device
            ts = _work_time(rng, START + timedelta(days=rng.randint(0, 7 * WEEKS - 1)))
            b.add(ts, "portal", "password_reset", v, device=rng.choice(v.devices), country=v.country)


# ---------- attacks ----------

ATTACK_KINDS = ["lookalike_bec", "mailbox_takeover", "portal_takeover", "phone_social", "slow_burn",
                "careful_mailbox"]


def _bank_change_email(rng, v: Vendor, sender: str, reply_to: str | None, new_iban: str, holder: str,
                       urgent: bool, phone_in_body: str | None) -> dict:
    body = (f"Dear Accounts Payable team,\n\nplease note that our bank details have changed. "
            f"From now on, please pay all open invoices to:\nAccount holder: {holder}\nIBAN: {new_iban}\n")
    if urgent:
        body += f"Please update this {rng.choice(URGENCY)}.\n"
    if phone_in_body:
        body += f"For any questions, call our finance office on {phone_in_body}.\n"
    body += f"\nBest regards,\nFinance Department\n{v.name}"
    return dict(sender=sender, reply_to=reply_to, subject="Updated bank details", body=body)


def _attack(b: _Builder, v: Vendor, kind: str, case: Case, day0: datetime, next_run: datetime) -> None:
    """One attack. The bank-change request lands 1-5 days before `next_run` (the payment run the attacker aims at)."""
    rng = b.rng
    careful = kind == "careful_mailbox"   # a patient attacker in the real mailbox: no tell-tale signs at all
    mule_country = rng.choice(MULE_IBAN_COUNTRIES) if rng.random() < 0.6 and not careful else v.country
    case.new_iban = make_iban(rng, mule_country)
    holder = v.name if rng.random() < 0.6 or careful else v.name.split()[0] + " Trading Ltd"
    attacker_phone = _phone(rng, COUNTRIES[v.country][1])
    case.controlled_phone = attacker_phone
    request_at = next_run - timedelta(days=rng.randint(1, 5), hours=rng.randint(0, 6))
    far = rng.choice(FAR_COUNTRIES)
    vpn_home = rng.random() < (0.6 if kind == "slow_burn" else 0.3)   # attacker hides behind a VPN in the home country
    login_country = v.country if vpn_home else far
    new_dev = _device(rng)

    def portal_takeover(t0: datetime) -> datetime:
        t = t0
        if rng.random() < 0.6:
            for _ in range(rng.randint(5, 12)):
                b.add(t, "portal", "login", v, case, device=new_dev, country=login_country, success=False)
                t += timedelta(seconds=rng.randint(3, 20))
        t += timedelta(minutes=rng.randint(1, 30))
        b.add(t, "portal", "password_reset", v, case, device=new_dev, country=login_country)
        t += timedelta(minutes=rng.randint(2, 20))
        b.add(t, "portal", "login", v, case, device=new_dev, country=login_country, success=True)
        t += timedelta(minutes=rng.randint(10, 300))
        b.add(t, "portal", "contact_change", v, case, device=new_dev, country=login_country, field="email",
              old=v.email, new=f"finance.{v.domain.split('.')[0]}@{rng.choice(['mail.test', 'mailer.test'])}")
        if rng.random() < 0.6:
            t += timedelta(minutes=rng.randint(1, 15))
            b.add(t, "portal", "contact_change", v, case, device=new_dev, country=login_country, field="phone",
                  old=v.phone, new=attacker_phone)
        return t

    if kind in ("portal_takeover", "slow_burn"):
        start = request_at - (timedelta(days=rng.randint(14, 21)) if kind == "slow_burn"
                              else timedelta(hours=rng.randint(6, 60)))
        t = portal_takeover(max(start, START))
        phone_changed = any(e.kind == "contact_change" and e.data["field"] == "phone"
                            for e in b.events if e.attack_id == case.id)
        b.add(max(request_at, t + timedelta(minutes=5)), "vendor_master", "bank_change_request", v, case,
              via="portal", new_iban=case.new_iban, holder=holder, device=new_dev, country=login_country)
        source = "master" if phone_changed else ("portal" if rng.random() < 0.5 else "master")
    elif kind == "phone_social":
        t = max(START, request_at - timedelta(days=rng.randint(2, 6)))
        b.add(t, "support", "call", v, case, caller=attacker_phone, request="update_phone", new=attacker_phone,
              verified_by="invoice_no")
        sender = v.email if rng.random() < 0.5 else f"{v.domain.split('.')[0]}.finance@mail.test"
        b.add(request_at, "inbox", "email", v, case, **_bank_change_email(
            rng, v, sender, None, case.new_iban, holder, rng.random() < 0.5, None))
        b.add(request_at + timedelta(minutes=2), "vendor_master", "bank_change_request", v, case, via="email",
              new_iban=case.new_iban, holder=holder)
        source = "master"   # the clerk calls the master phone, which the attacker already changed
    else:  # lookalike_bec, mailbox_takeover, careful_mailbox
        if kind == "lookalike_bec":
            sender, reply_to = f"accounts@{_lookalike(rng, v.domain)}", None
        else:
            sender = v.email
            reply_to = f"accounts@{_lookalike(rng, v.domain)}" if rng.random() < 0.5 and not careful else None
            if rng.random() < 0.7 and not careful:  # reconnaissance from the stolen mailbox
                b.add(request_at - timedelta(days=rng.randint(1, 4)), "inbox", "email", v, case, sender=sender,
                      reply_to=reply_to, subject="Open items",
                      body="Hello, for our month-end reconciliation could you send us the list of all open "
                           f"invoices and the next payment date? Thank you, {v.name}")
        put_phone = rng.random() < (0.5 if careful else 0.6)
        b.add(request_at, "inbox", "email", v, case, **_bank_change_email(
            rng, v, sender, reply_to, case.new_iban, holder, rng.random() < 0.7 and not careful,
            attacker_phone if put_phone else None))
        b.add(request_at + timedelta(minutes=2), "vendor_master", "bank_change_request", v, case, via="email",
              new_iban=case.new_iban, holder=holder)
        source = "email" if put_phone and rng.random() < 0.6 else "master"
    # the AP clerk's callback (the control most companies already have); sometimes it is skipped
    if kind in ("lookalike_bec", "mailbox_takeover", "careful_mailbox", "phone_social") and rng.random() < 0.2:
        source = "none"
    phone = {"email": attacker_phone, "portal": attacker_phone}.get(source)
    if source == "master":
        changed = [e for e in b.events if e.attack_id == case.id and (
            (e.kind == "contact_change" and e.data.get("field") == "phone")
            or (e.kind == "call" and e.data.get("request") == "update_phone"))]
        phone = attacker_phone if changed else v.phone
    result = "skipped" if source == "none" else "confirmed" if phone == attacker_phone else "denied"
    b.add(request_at + timedelta(hours=rng.randint(2, 20)), "vendor_master", "callback", v, case,
          phone=phone, phone_source=source, result=result)
    # make sure money is due at the run the attacker aims at: a fake "updated invoice" or the real one
    if rng.random() < 0.5 and kind in ("lookalike_bec", "mailbox_takeover", "careful_mailbox"):
        sender = [e for e in b.events if e.attack_id == case.id and e.kind == "email"][-1].data["sender"]
        b.add(request_at + timedelta(hours=1), "invoices", "invoice", v, case,
              invoice_no=f"{v.id}-2026-U{rng.randint(10, 99)}", amount=round(v.mean_amount * rng.uniform(1.5, 4), 2),
              currency="EUR", due=(next_run + timedelta(days=rng.randint(0, 3))).date().isoformat(), sender=sender)
    else:
        b.add(request_at - timedelta(days=rng.randint(10, 20)), "invoices", "invoice", v, None,
              invoice_no=f"{v.id}-2026-R{rng.randint(100, 999)}", amount=round(v.mean_amount * rng.uniform(1, 2.5), 2),
              currency="EUR", due=(next_run + timedelta(days=rng.randint(0, 3))).date().isoformat(), sender=v.email)


# ---------- benign look-alikes ----------

BENIGN_KINDS = ["legit_bank_change", "legit_bank_change_foreign", "travel_login", "new_clerk", "urgent_legit",
                "merger", "new_clerk_then_bank_change", "office_move", "legit_new_direct_line",
                "legit_skipped_callback"]


def _legit_bank_change(b: _Builder, v: Vendor, case: Case, t: datetime, country: str, holder: str,
                       phone: str, source: str = "master", phone_in_body: str | None = None,
                       result: str = "confirmed") -> None:
    rng = b.rng
    case.new_iban = make_iban(rng, country)
    b.add(t, "inbox", "email", v, case, True, **_bank_change_email(
        rng, v, v.email, None, case.new_iban, holder, rng.random() < 0.3, phone_in_body))
    b.add(t + timedelta(minutes=2), "vendor_master", "bank_change_request", v, case, True, via="email",
          new_iban=case.new_iban, holder=holder)
    b.add(t + timedelta(hours=rng.randint(2, 20)), "vendor_master", "callback", v, case, True,
          phone=None if result == "skipped" else phone, phone_source=source, result=result)


def _benign(b: _Builder, v: Vendor, kind: str, case: Case, day: datetime) -> None:
    rng = b.rng
    t = _work_time(rng, day)
    if kind in ("legit_bank_change", "legit_bank_change_foreign", "merger"):
        country = v.country if kind != "legit_bank_change_foreign" else rng.choice(
            [c for c in COUNTRIES if c != v.country])
        holder = v.name if kind != "merger" else f"{v.name.split()[0]} Holding {COUNTRIES[v.country][3]}"
        _legit_bank_change(b, v, case, t, country, holder, v.phone)
    elif kind == "legit_new_direct_line":   # the clerk calls the new number given in the (real) email
        direct = _phone(rng, COUNTRIES[v.country][1])
        _legit_bank_change(b, v, case, t, v.country, v.name, direct, "email", direct)
    elif kind == "legit_skipped_callback":
        _legit_bank_change(b, v, case, t, v.country, v.name, v.phone, "none", result="skipped")
    elif kind == "travel_login":
        b.add(t, "portal", "login", v, case, True, device=_device(rng), country=rng.choice(
            ["US", "CN", "AE", "IN", "MX"]), success=True)
    elif kind in ("new_clerk", "new_clerk_then_bank_change"):  # new laptop, password reset, contact email updated
        dev = _device(rng)
        b.add(t, "portal", "password_reset", v, case, True, device=dev, country=v.country)
        b.add(t + timedelta(minutes=5), "portal", "login", v, case, True, device=dev, country=v.country, success=True)
        b.add(t + timedelta(minutes=rng.randint(10, 120)), "portal", "contact_change", v, case, True, device=dev,
              country=v.country, field="email", old=v.email, new=f"ap.team@{v.domain}")
        if kind == "new_clerk_then_bank_change":
            _legit_bank_change(b, v, case, _work_time(rng, day + timedelta(days=rng.randint(2, 10))), v.country,
                               v.name, v.phone)
    elif kind == "office_move":   # new phone through the support line, then a real bank change
        new_phone = _phone(rng, COUNTRIES[v.country][1])
        b.add(t, "support", "call", v, case, True, caller=new_phone, request="update_phone", new=new_phone,
              verified_by="invoice_no")
        _legit_bank_change(b, v, case, _work_time(rng, day + timedelta(days=rng.randint(2, 6))), v.country,
                           v.name, new_phone)
    elif kind == "urgent_legit":
        b.add(t, "inbox", "email", v, case, True, sender=v.email, reply_to=None, subject="Overdue payment",
              body=f"Hello, invoice {v.id}-2026001 is overdue. Please pay it {rng.choice(URGENCY)}. "
                   f"Regards, {v.name}")


def _real_logins(b: _Builder, events: list[Event], vendors: dict[str, Vendor], attacks: list[Case],
                 logins: dict, seed: int) -> list[Event]:
    """Round 10: the portal's fingerprints come from real logins, drawn from a random stream of their own, so every
    other event stays as in round 9. An attacker copies a real takeover login: one of the supplier's own devices if
    the takeover's device was known, a far country if its country was new (Spain if not), and its failed logins in
    the hour before. A supplier's routine successful login gets a new device, another European country, both or
    neither at the real legitimate rates, and now and then a burst of 5 failed logins before it."""
    rng = random.Random(f"logins-{seed}")
    by_id = {e.id: e for e in events}
    drop: set[str] = set()
    extra: list[Event] = []

    def failed_login(ts: datetime, v: Vendor, case: Case | None, device: str, country: str) -> None:
        b._n += 1
        e = Event(f"E{b._n:05d}", ts, "portal", "login", v.id, dict(device=device, country=country, success=False),
                  attack_id=case.id if case else None)
        extra.append(e)
        if case:
            case.event_ids.append(e.id)

    for case in attacks:
        if case.kind not in LOGIN_ATTACKS:
            continue
        v = vendors[case.vendor_id]
        new_device, new_country, fails = rng.choice(logins["ato"])
        portal = [by_id[i] for i in case.event_ids if by_id[i].channel == "portal"]
        device = portal[0].data["device"] if new_device else rng.choice(v.devices)
        country = v.country
        if new_country:
            country = portal[0].data["country"]
            if country == v.country:        # round 9's attacker hid behind a VPN at home: send it far
                country = rng.choice(FAR_COUNTRIES)
        failed = {e.id for e in portal if e.kind == "login" and not e.data["success"]}
        drop |= failed
        case.event_ids = [i for i in case.event_ids if i not in failed]
        for i in case.event_ids:
            if "device" in by_id[i].data:
                by_id[i] = replace(by_id[i], data=dict(by_id[i].data, device=device, country=country))
        first = min(by_id[i].ts for i in case.event_ids if by_id[i].channel == "portal")
        for k in range(fails):
            failed_login(first - timedelta(minutes=55) + timedelta(seconds=k * 3000 // fails), v, case, device,
                         country)
    for e in events:
        if not (e.channel == "portal" and e.kind == "login" and e.data.get("success")
                and e.attack_id is None and e.benign_id is None):
            continue
        v, u, data = vendors[e.vendor_id], rng.random(), dict(e.data)
        if u < logins["both"] + logins["device"]:
            data["device"] = _device(rng)
        if u < logins["both"] or 0 <= u - logins["both"] - logins["device"] < logins["country"]:
            data["country"] = rng.choice([c for c in COUNTRIES if c != v.country])
        if data != e.data:
            by_id[e.id] = replace(e, data=data)
        if rng.random() < logins["burst"]:
            for k in range(5):
                failed_login(e.ts - timedelta(minutes=30 - 5 * k), v, None, data["device"], data["country"])
    return sorted([by_id[e.id] for e in events if e.id not in drop] + extra, key=lambda e: (e.ts, e.id))


def generate(seed: int = 7, n_vendors: int = 60, n_attacks: int = 8, n_benign: int = 20,
             book: list[dict] | None = None, logins: dict | None = None,
             attack_kinds: list[str] | None = None) -> World:
    """One six-week period. `attack_kinds` (round 16) gives the attacks' kinds in turn, e.g. `["careful_mailbox"]`;
    without it, the six kinds of `ATTACK_KINDS` in turn, then kinds drawn at random (rounds 1-15)."""
    rng = random.Random(seed)
    vendors = _book_vendors(rng, n_vendors, book) if book else _make_vendors(rng, n_vendors)
    b = _Builder(rng)
    _background(b, vendors)
    runs = [START + timedelta(days=3, hours=8) + timedelta(weeks=w) for w in range(WEEKS)]
    pool = list(vendors)[1:]
    rng.shuffle(pool)
    attacks, benign = [], []
    # attacks aim at runs 2..6 (the first week is history), spread over time
    for i in range(n_attacks):
        kind = (attack_kinds[i % len(attack_kinds)] if attack_kinds else
                ATTACK_KINDS[i % len(ATTACK_KINDS)] if i < len(ATTACK_KINDS) else rng.choice(ATTACK_KINDS))
        run = runs[1 + (i * (WEEKS - 1)) // n_attacks]
        case = Case(f"ATK-{i + 1:02d}", kind, pool.pop())
        _attack(b, vendors[case.vendor_id], kind, case, START, run)
        attacks.append(case)
    for i in range(n_benign):
        kind = BENIGN_KINDS[i % len(BENIGN_KINDS)]
        day = START + timedelta(days=rng.randint(3, 7 * WEEKS - 4))
        case = Case(f"BEN-{i + 1:02d}", kind, pool.pop())
        _benign(b, vendors[case.vendor_id], kind, case, day)
        benign.append(case)
    events = sorted(b.events, key=lambda e: (e.ts, e.id))
    if logins:                              # round 10: the portal's fingerprints from real logins
        events = _real_logins(b, events, vendors, attacks, logins, seed)
    # best practices (round 4) come from a random stream of their own, so the events above stay as in rounds 1-3
    bp, kinds = random.Random(f"best-practices-{seed}"), {c.id: c.kind for c in attacks}
    vop, draws = {}, {}
    for e in events:
        if e.kind == "bank_change_request":
            if e.data["new_iban"].startswith("PL"):
                vop[e.id] = "unavailable"          # VoP covers euro credit transfers
            elif e.attack_id:                       # a mule account, or the careful attacker's own-name account
                vop[e.id] = "match" if kinds.get(e.attack_id) == "careful_mailbox" else "no_match"
            else:
                vop[e.id] = "close_match" if bp.random() < 0.10 else "match"
        elif e.kind == "callback":
            draws[e.id] = bp.random()
    return World(seed, vendors, events, attacks, benign, vop, draws)


def infrastructure(world: World, case: Case) -> dict:
    """What an attack used that it could use again: the mule account, the phone it answers and its device."""
    own = set(world.vendors[case.vendor_id].devices)
    device = next((e.data["device"] for e in world.events if e.attack_id == case.id and e.data.get("device")
                   and e.data["device"] not in own), None)
    return dict(iban=case.new_iban, phone=case.controlled_phone, device=device)


def _swap(value, mapping: dict):
    if isinstance(value, str):
        for old, new in mapping.items():
            value = value.replace(old, new)
    return value


def reuse_infrastructure(world: World, earlier: list[dict], rate: float) -> World:
    """Round 5: with probability `rate`, an attack reuses the infrastructure of an attack earlier in the chain
    (`earlier`, in chain order), from a random stream of its own. Events keep their ids and times."""
    if not earlier or rate <= 0:
        return world
    rng = random.Random(f"reuse-{world.seed}-{rate}")
    events, attacks = {e.id: e for e in world.events}, []
    for case in world.attacks:
        if rng.random() >= rate:
            attacks.append(case)
            continue
        src, old = rng.choice(earlier), infrastructure(world, case)
        mapping = {old[k]: src[k] for k in ("iban", "phone", "device") if old.get(k) and src.get(k)}
        for eid in case.event_ids:
            events[eid] = replace(events[eid], data={k: _swap(v, mapping) for k, v in events[eid].data.items()})
        attacks.append(replace(case, new_iban=mapping.get(case.new_iban, case.new_iban),
                               controlled_phone=mapping.get(case.controlled_phone, case.controlled_phone)))
    return replace(world, events=[events[e.id] for e in world.events], attacks=attacks)


if __name__ == "__main__":
    from collections import Counter
    w = generate()
    print(len(w.vendors), "vendors,", len(w.events), "events,", len(w.attacks), "attacks,", len(w.benign), "benign")
    print(Counter((e.channel, e.kind) for e in w.events).most_common())
    for a in w.attacks:
        print(a.id, a.kind, w.vendors[a.vendor_id].name, len(a.event_ids), "events", a.new_iban)

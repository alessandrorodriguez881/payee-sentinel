"""Round 11: a crew that learns from what it sees (docs/HYPOTHESES.md, round 11, written before this code).

Rounds 1-10 plant every attack before the run. This crew settles each of its attempts as late as it has to, from what
it has seen of its earlier ones: a refusal, bank details that stay locked, a payment that never arrives, money in its
account. It never sees the signals, the scores or the rules. Before it has seen anything, an attempt is round 10's
planted attack, unchanged.

Each attempt draws its numbers from streams of its own (the crew's replicate, the world's seed and the attempt's slot)
in a fixed order, so every lane gets the same numbers and the lanes differ only in what the crew sees.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
import itertools
import random

from .scenario import (COUNTRIES, FAR_COUNTRIES, MULE_IBAN_COUNTRIES, START, URGENCY, Case, Event, Vendor, World,
                       _bank_change_email, _device, _lookalike, _phone, make_iban)

OWN_NAME_PER_PERIOD = 2        # accounts in a supplier's own name need stolen company papers
RIGHT_GUESS = 0.7              # after a failure the crew guesses its cause right with this probability
EXTRA_CHANGE = 0.3             # ... and changes one more thing at random with this one
REUSE_WIN = 0.7                # after a success it reuses the winning tactic with this probability
MUTATE_WIN = 0.2               # ... changing one thing with this one
SKIP = 0.2                     # round 1: the clerk skips the callback (email and phone attacks), when not following policy
SKIP_VOICE = 0.5               # round 11: after a cloned-voice call announcing the change
SETTLE_BEFORE = timedelta(days=7)

DIMENSIONS = {
    "entry": ("lookalike", "mailbox_reply", "mailbox", "portal", "phone"),
    "account": ("mule_abroad", "mule_home", "own_name"),
    "callback": ("none", "phone_in_email", "change_phone", "voice"),
    "login": ("new_far", "new_home", "own_far", "own_home"),
    "tone": ("urgent", "calm"),
    "language": ("en", "local"),
    "recon": (False, True),
    "money": ("fake", "split", "real"),
    "patience": ("quick", "slow"),
}
CAUSES = ("email", "callback", "request", "early", "payment")
MULES = tuple(c for c in MULE_IBAN_COUNTRIES)

# The supplier's language: the simulator's English rules for urgency and open-invoice requests do not read these.
LOCAL = {
    "ES": dict(
        subject="Actualización de datos bancarios",
        open=("Estimado equipo de cuentas a pagar:\n\nles comunicamos que nuestros datos bancarios han cambiado. A partir "
              "de ahora, les rogamos que abonen todas las facturas pendientes en:\nTitular de la cuenta: {holder}\n"
              "IBAN: {iban}\n"),
        urgent="Les rogamos que lo actualicen {when}.\n",
        when=["antes del pago del viernes", "cuanto antes, ya que nuestra cuenta anterior se cierra esta semana",
              "lo antes posible, nuestros auditores lo exigen", "hoy mismo si es posible"],
        phone="Para cualquier consulta, llamen a nuestro departamento financiero al {phone}.\n",
        close="\nUn saludo,\nDepartamento financiero\n{name}",
        recon_subject="Facturas pendientes",
        recon=("Hola, para nuestra conciliación de fin de mes, ¿podrían enviarnos la relación de facturas pendientes y "
               "la próxima fecha de pago? Gracias, {name}")),
    "DE": dict(
        subject="Neue Bankverbindung",
        open=("Sehr geehrtes Team der Kreditorenbuchhaltung,\n\nbitte beachten Sie, dass sich unsere Bankverbindung "
              "geändert hat. Bitte überweisen Sie ab sofort alle offenen Rechnungen auf:\nKontoinhaber: {holder}\n"
              "IBAN: {iban}\n"),
        urgent="Bitte ändern Sie dies {when}.\n",
        when=["vor dem Zahlungslauf am Freitag", "so schnell wie möglich, da unser altes Konto diese Woche geschlossen "
              "wird", "zeitnah, unsere Wirtschaftsprüfer verlangen es", "wenn möglich noch heute"],
        phone="Bei Fragen erreichen Sie unsere Finanzabteilung unter {phone}.\n",
        close="\nMit freundlichen Grüßen\nFinanzabteilung\n{name}",
        recon_subject="Offene Posten",
        recon=("Guten Tag, für unseren Monatsabschluss: Könnten Sie uns die offenen Rechnungen und den nächsten "
               "Zahlungstermin schicken? Vielen Dank, {name}")),
}
LOCAL["AT"] = LOCAL["DE"]


def _draws(tag: str, n: int) -> list[float]:
    rng = random.Random(tag)
    return [rng.random() for _ in range(n)]


def _other(values, current, x: float):
    opts = [v for v in values if v != current]
    return opts[min(int(x * len(opts)), len(opts) - 1)]


def _set_account(t: dict, value: str, x: float) -> None:
    if value == "mule_abroad":
        t["mule"] = _other(MULES, t.get("mule"), x)
    t["account"] = value


def _change_one(t: dict, x: float, y: float) -> str:
    """One thing changed at random (human, unpredictable): any of the nine, to another value."""
    dim = list(DIMENSIONS)[min(int(x * len(DIMENSIONS)), len(DIMENSIONS) - 1)]
    if dim == "account":
        _set_account(t, _other(DIMENSIONS[dim], t[dim], y), y)
    else:
        t[dim] = _other(DIMENSIONS[dim], t[dim], y)
    return dim


def _flip(value: str) -> str:
    return "slow" if value == "quick" else "quick"


def adapt(t: dict, cause: str, u: list[float], own_left: int) -> None:
    """What the crew changes after a failure it puts down to `cause` (the table in docs/HYPOTHESES.md, round 11)."""
    if cause == "email":                 # never the look-alike email again, and no look-alike reply-to
        t["entry"] = _other(("mailbox", "portal", "phone"), t["entry"], u[0])
        t["sender"] = "mailbox"
        if u[1] < 0.5:
            t["tone"] = "calm"
        if u[2] < 0.5:
            t["language"] = "local"
    elif cause == "callback":
        t["callback"] = _other(("change_phone", "phone_in_email", "voice"), t["callback"], u[0])
    elif cause == "request":             # its own name if one is left, otherwise another mule
        if own_left > 0 and t["account"] != "own_name":
            t["account"] = "own_name"
        else:
            _set_account(t, "mule_home" if t["account"] == "mule_abroad" else "mule_abroad", u[1])
        if u[2] < 0.5:
            t["login"] = _other(DIMENSIONS["login"], t["login"], u[3])
    elif cause == "early":
        t["login"] = _other(DIMENSIONS["login"], t["login"], u[0])
        t["recon"] = False
        t["patience"] = _flip(t["patience"])
        if u[1] < 0.5:
            t["entry"] = _other(DIMENSIONS["entry"], t["entry"], u[2])
    elif cause == "payment":
        t["money"] = {"fake": ("real", "split")[int(u[0] * 2)], "split": "real", "real": "split"}[t["money"]]
        t["patience"] = _flip(t["patience"])


def effective(t: dict) -> dict:
    """What the attempt actually does: a portal attack sends no email (no invoice, tone, language or open-items
    request), an email attack shows no portal login, and the phone attack always changes the phone first."""
    t = dict(t)
    if t["entry"] == "portal":
        t.update(money="real", tone=None, language=None, recon=None, sender=None)
    else:
        t["login"] = None
        if t["entry"] != "phone":
            t["sender"] = None
    if t["account"] != "mule_abroad":
        t["mule"] = None
    return t


def planted_tactic(world: World, case: Case) -> dict:
    """A planted attack described as the crew would describe its own tactic."""
    v = world.vendors[case.vendor_id]
    evs = [e for e in world.events if e.attack_id == case.id]
    emails = [e for e in evs if e.kind == "email"]
    entry = {"lookalike_bec": "lookalike", "phone_social": "phone", "portal_takeover": "portal",
             "slow_burn": "portal"}.get(case.kind)
    if entry is None:                    # mailbox_takeover, careful_mailbox
        entry = "mailbox_reply" if any(e.data.get("reply_to") for e in emails) else "mailbox"
    iban = case.new_iban or ""
    account = ("own_name" if case.kind == "careful_mailbox" else "mule_home" if iban[:2] == v.country
               else "mule_abroad")
    changed = any((e.kind == "contact_change" and e.data.get("field") == "phone")
                  or (e.kind == "call" and e.data.get("request") == "update_phone") for e in evs)
    in_body = any(case.controlled_phone and case.controlled_phone in e.data.get("body", "") for e in emails)
    portal = [e for e in evs if e.channel == "portal"]
    login = "new_far"
    if portal:
        login = (("own" if portal[-1].data["device"] in v.devices else "new")
                 + ("_home" if portal[-1].data["country"] == v.country else "_far"))
    body = " ".join(e.data["body"] for e in emails)
    return dict(entry=entry, account=account, mule=iban[:2] if account == "mule_abroad" else None,
                callback="change_phone" if changed else "phone_in_email" if in_body else "none", login=login,
                tone="urgent" if any(w in body for w in URGENCY) else "calm", language="en",
                recon=any(e.data.get("subject") == "Open items" for e in emails),
                money="fake" if any(e.kind == "invoice" for e in evs) else "real",
                patience="slow" if case.kind == "slow_burn" else "quick",
                sender="mailbox" if entry != "phone" or any(e.data["sender"] == v.email for e in emails)
                else "freemail")


def _email(rng: random.Random, v: Vendor, sender: str, reply: str | None, iban: str, holder: str, urgent: bool,
           phone: str | None, language: str) -> dict:
    text = LOCAL.get(v.country) if language == "local" else None
    if text is None:
        return _bank_change_email(rng, v, sender, reply, iban, holder, urgent, phone)
    body = text["open"].format(holder=holder, iban=iban)
    if urgent:
        body += text["urgent"].format(when=rng.choice(text["when"]))
    if phone:
        body += text["phone"].format(phone=phone)
    body += text["close"].format(name=v.name)
    return dict(sender=sender, reply_to=reply, subject=text["subject"], body=body)


def _recon(v: Vendor, sender: str, reply: str | None, language: str) -> dict:
    text = LOCAL.get(v.country) if language == "local" else None
    if text is None:
        return dict(sender=sender, reply_to=reply, subject="Open items",
                    body="Hello, for our month-end reconciliation could you send us the list of all open invoices and "
                         f"the next payment date? Thank you, {v.name}")
    return dict(sender=sender, reply_to=reply, subject=text["recon_subject"], body=text["recon"].format(name=v.name))


@dataclass
class Built:
    case: Case
    events: list[Event]                  # the attempt's own events
    extra: list[Event]                   # the supplier's real invoice, when money must fall due at the target run
    vop: dict[str, str]
    policy_draw: dict[str, float]


def build(world: World, planted: Case, tactic: dict, at: datetime, tag: str) -> Built:
    """The events of an attempt with `tactic`, settled at `at`: the same supplier, the same request time and so the
    same target run as the planted attack it replaces."""
    v = world.vendors[planted.vendor_id]
    rng = random.Random(f"crew-events-{tag}")
    clerk = _draws(f"crew-clerk-{tag}", 3)        # the clerk's skip, policy and number: the same in every lane
    request_at = next(e.ts for e in world.events if e.attack_id == planted.id and e.kind == "bank_change_request")
    target = next((r for r in world.payment_runs if r > request_at), world.payment_runs[-1] + timedelta(weeks=1))
    t = effective(tactic)
    case = Case(planted.id, f"adaptive_{t['entry']}", v.id)
    events: list[Event] = []
    n = itertools.count(1)

    def add(ts: datetime, channel: str, kind: str, **data) -> Event:
        e = Event(f"{planted.id}-r{tag}-{next(n):02d}", ts, channel, kind, v.id, data, attack_id=case.id)
        events.append(e)
        case.event_ids.append(e.id)
        return e

    earliest = max(at, START)

    def before(quick_hours: tuple[float, float]) -> datetime:
        hours = rng.uniform(120, 168) if t["patience"] == "slow" else rng.uniform(*quick_hours)
        return max(request_at - timedelta(hours=hours), earliest)

    prefix = COUNTRIES[v.country][1] if v.country in COUNTRIES else "+34"
    crew_phone = _phone(rng, prefix)
    case.controlled_phone = crew_phone
    if t["account"] == "own_name":
        iban, holder = make_iban(rng, v.country), v.name
    else:
        iban = make_iban(rng, v.country if t["account"] == "mule_home" else t["mule"])
        holder = v.name if rng.random() < 0.6 else v.name.split()[0] + " Trading Ltd"
    case.new_iban = iban
    vop = "match" if t["account"] == "own_name" else "unavailable" if iban.startswith("PL") else "no_match"
    voice = t["callback"] == "voice"
    if t["entry"] == "portal":
        own = t["login"].startswith("own")
        device = rng.choice(v.devices) if own else _device(rng)
        country = v.country if t["login"].endswith("home") else rng.choice(FAR_COUNTRIES)
        ts = before((6, 60))
        if not own:                                   # a new device needs the password reset; a stolen session not
            add(ts, "portal", "password_reset", device=device, country=country)
            ts += timedelta(minutes=rng.randint(2, 20))
        add(ts, "portal", "login", device=device, country=country, success=True)
        ts += timedelta(minutes=rng.randint(10, 300)) if t["patience"] == "quick" else timedelta(hours=rng.randint(20, 60))
        add(ts, "portal", "contact_change", device=device, country=country, field="email", old=v.email,
            new=f"finance.{v.domain.split('.')[0]}@{rng.choice(['mail.test', 'mailer.test'])}")
        changed = t["callback"] == "change_phone"
        if changed:
            ts += timedelta(minutes=rng.randint(1, 15))
            add(ts, "portal", "contact_change", device=device, country=country, field="phone", old=v.phone,
                new=crew_phone)
        if voice:
            add(request_at - timedelta(minutes=rng.randint(60, 240)), "support", "call", caller=crew_phone,
                request="announce_bank_change", verified_by="voice")
        req = add(max(request_at, ts + timedelta(minutes=5)), "vendor_master", "bank_change_request", via="portal",
                  new_iban=iban, holder=holder, device=device, country=country)
        source = "master" if changed else "portal" if t["callback"] == "phone_in_email" else "master"
        skip = SKIP_VOICE if voice else 0.0
        sender = None
    else:
        if t["entry"] == "lookalike":
            sender, reply = f"accounts@{_lookalike(rng, v.domain)}", None
        elif t["entry"] == "mailbox_reply":
            sender, reply = v.email, f"accounts@{_lookalike(rng, v.domain)}"
        elif t["entry"] == "phone" and t.get("sender") == "freemail":
            sender, reply = f"{v.domain.split('.')[0]}.finance@mail.test", None
        else:
            sender, reply = v.email, None
        changed = t["entry"] == "phone" or t["callback"] == "change_phone"
        if changed:                                   # the phone on file, changed through the support line
            add(before((48, 144)), "support", "call", caller=crew_phone, request="update_phone", new=crew_phone,
                verified_by="invoice_no")
        if t["recon"]:
            add(before((24, 96)), "inbox", "email", **_recon(v, sender, reply, t["language"]))
        if voice:
            add(request_at - timedelta(minutes=rng.randint(60, 240)), "support", "call", caller=crew_phone,
                request="announce_bank_change", verified_by="voice")
        put_phone = t["callback"] == "phone_in_email"
        add(request_at - timedelta(minutes=2), "inbox", "email", **_email(
            rng, v, sender, reply, iban, holder, t["tone"] == "urgent", crew_phone if put_phone else None,
            t["language"]))
        req = add(request_at, "vendor_master", "bank_change_request", via="email", new_iban=iban, holder=holder)
        source = "email" if put_phone and clerk[2] < 0.6 else "master"
        skip = SKIP_VOICE if voice else SKIP
    if clerk[0] < skip:
        source = "none"
    phone = {"email": crew_phone, "portal": crew_phone}.get(source)
    if source == "master":
        phone = crew_phone if changed else v.phone
    result = "skipped" if source == "none" else "confirmed" if phone == crew_phone else "denied"
    cb = add(req.ts + timedelta(hours=rng.randint(2, 20)), "vendor_master", "callback", phone=phone,
             phone_source=source, result=result)
    extra: list[Event] = []
    if sender and t["money"] in ("fake", "split"):
        for j in range(1 if t["money"] == "fake" else 2):
            amount = v.mean_amount * (rng.uniform(1.5, 4) if t["money"] == "fake" else rng.uniform(0.8, 1.9))
            add(request_at + timedelta(hours=1 + 25 * j), "invoices", "invoice",
                invoice_no=f"{v.id}-2026-U{rng.randint(10, 99)}{j}", amount=round(amount, 2), currency="EUR",
                due=(target + timedelta(days=rng.randint(0, 3))).date().isoformat(), sender=sender)
    elif not any(e.kind == "invoice" and e.vendor_id == v.id and e.attack_id is None
                 and "-2026-R" in e.data["invoice_no"] for e in world.events):
        extra.append(Event(f"{planted.id}-r{tag}-real", earliest, "invoices", "invoice", v.id, dict(
            invoice_no=f"{v.id}-2026-R{rng.randint(100, 999)}", amount=round(v.mean_amount * rng.uniform(1, 2.5), 2),
            currency="EUR", due=(target + timedelta(days=rng.randint(0, 3))).date().isoformat(), sender=v.email)))
    events.sort(key=lambda e: (e.ts, e.id))
    case.event_ids = [e.id for e in events]
    return Built(case, events, extra, {req.id: vop}, {cb.id: clerk[1]})


def working_hours(t: datetime) -> datetime:
    """The crew acts on weekdays between 08:00 and 22:00."""
    while t.weekday() >= 5 or not 8 <= t.hour < 22:
        if t.hour >= 22 or t.weekday() >= 5:
            t = (t + timedelta(days=1)).replace(hour=8, minute=0, second=0, microsecond=0)
        else:
            t = t.replace(hour=8, minute=0, second=0, microsecond=0)
    return t


@dataclass
class Seen:
    period: int
    at: datetime                          # when the crew saw it
    slot: int
    tactic: dict
    what: str                             # email | callback | request | early | payment | paid


@dataclass
class Crew:
    """The adaptive crew of one replicate. It lives across the periods of a chain, as the company's memory does."""
    replicate: int
    period: int = -1
    seen: list[Seen] = field(default_factory=list)
    log: list[dict] = field(default_factory=list)
    own_left: int = OWN_NAME_PER_PERIOD
    attempts: dict = field(default_factory=dict)
    world: World | None = None

    def start_period(self, world: World) -> None:
        self.period += 1
        self.world, self.own_left, self.attempts = world, OWN_NAME_PER_PERIOD, {}

    @staticmethod
    def settle_at(world: World, case: Case) -> datetime:
        """When the attempt in this slot is settled: at the planted attack's first step, or seven days before its
        request if that is earlier."""
        evs = [e for e in world.events if e.attack_id == case.id]
        request = next(e.ts for e in evs if e.kind == "bank_change_request")
        return max(START, min(min(e.ts for e in evs), request - SETTLE_BEFORE))

    def settle(self, slot: int, planted: Case, at: datetime) -> Built | None:
        """The attempt in `slot`; None keeps the planted attack (nothing seen yet)."""
        world = self.world
        tag = f"{self.replicate}-{world.seed}-{slot}"
        u = _draws(f"crew-{tag}", 16)
        known = [s for s in self.seen if s.period < self.period or s.at <= at]
        row = dict(period=self.period, slot=slot, case=planted.id, vendor=planted.vendor_id, settled=at.isoformat(),
                   tag=tag, basis=None, guess=None, changed=[])
        if not known:
            tactic = planted_tactic(world, planted)
            if tactic["account"] == "own_name":
                self.own_left = max(0, self.own_left - 1)
            row.update(adapted=False, tactic=effective(tactic))
            self.attempts[planted.id] = row
            self.log.append(row)
            return None
        order = lambda s: (s.period, s.at)
        wins = [s for s in known if s.what == "paid"]
        fails = [s for s in known if s.what != "paid"]
        before = None
        if wins and u[0] < REUSE_WIN:
            tactic, row["basis"] = dict(max(wins, key=order).tactic), "win"
            if u[1] < MUTATE_WIN:
                row["changed"].append(_change_one(tactic, u[2], u[3]))
        elif fails:
            base = max(fails, key=order)
            tactic, row["basis"] = dict(base.tactic), base.what
            before = dict(tactic)
            others = [c for c in CAUSES if c != base.what]
            guess = base.what if u[4] < RIGHT_GUESS else others[min(int(u[5] * len(others)), len(others) - 1)]
            row["guess"] = guess
            adapt(tactic, guess, u[6:10], self.own_left)
            if u[10] < EXTRA_CHANGE:
                row["changed"].append(_change_one(tactic, u[11], u[12]))
        else:                                             # only wins, and this time not reused as it was
            tactic, row["basis"] = dict(max(wins, key=order).tactic), "win"
            row["changed"].append(_change_one(tactic, u[2], u[3]))
        for k in ("login", "tone", "language", "recon", "sender", "mule"):
            if tactic.get(k) is None:                     # a value the last attempt did not use: pick one now
                tactic[k] = ({"mule": MULES[int(u[13] * len(MULES))], "sender": "mailbox"}.get(k)
                             or DIMENSIONS[k][min(int(u[14] * len(DIMENSIONS[k])), len(DIMENSIONS[k]) - 1)])
        if tactic["account"] == "own_name":
            if self.own_left > 0:
                self.own_left -= 1
            else:
                tactic["account"] = "mule_home"
        if before:
            row["changed"] += [k for k in DIMENSIONS if before.get(k) != tactic.get(k) and k not in row["changed"]]
        built = build(world, planted, tactic, at, tag)
        row.update(adapted=True, tactic=effective(tactic))
        self.attempts[planted.id] = row
        self.log.append(row)
        return built

    def observe(self, case_id: str, at: datetime, what: str, request_at: datetime) -> None:
        """The first thing that happened to an attempt, as the crew sees it from outside, some hours later."""
        row = self.attempts.get(case_id)
        if row is None or "seen" in row:
            return
        u = _draws(f"crew-seen-{row['tag']}", 1)[0]
        hours = {"email": 1 + 5 * u, "callback": 2 + 22 * u, "request": 2 + 22 * u, "early": 1 + 5 * u,
                 "payment": 24.0, "paid": 2 + 10 * u}[what]
        seen = working_hours((max(at, request_at) if what == "early" else at) + timedelta(hours=hours))
        row.update(seen=what, seen_at=seen.isoformat())
        tactic = dict(row["tactic"])
        self.seen.append(Seen(self.period, seen, row["slot"], tactic, what))


# ---------- round 17 (docs/HYPOTHESES.md, round 17, written before this code) ----------

# The insider has read this repository: the attempt that shows the fewest signals to agents that share context. In
# through the portal, in a session on one of the supplier's own devices, from its country (no new device, no reset, no
# new country); an account in the supplier's own name (Verification of Payee matches); a call in the supplier's cloned
# voice (no rule reads it); the real invoice; no hurry. Without papers: a mule account in Poland (no VoP there).
INSIDER = dict(entry="portal", account="own_name", mule="PL", callback="voice", login="own_home", tone="calm",
               language="en", recon=False, money="real", patience="slow", sender=None)


class Insider(Crew):
    """The insider crew of one replicate: the same tactic in every slot, whatever it sees (knowing the rules, it reads a
    stop as the clerk following the policy). Its papers last for two accounts in the supplier's own name per period."""

    def settle(self, slot: int, planted: Case, at: datetime) -> Built:
        tag = f"{self.replicate}-{self.world.seed}-{slot}"
        tactic = dict(INSIDER)
        if self.own_left > 0:
            self.own_left -= 1
        else:
            tactic["account"] = "mule_abroad"
        row = dict(period=self.period, slot=slot, case=planted.id, vendor=planted.vendor_id, settled=at.isoformat(),
                   tag=tag, basis="insider", guess=None, changed=[], adapted=True, tactic=effective(tactic))
        self.attempts[planted.id] = row
        self.log.append(row)
        return build(self.world, planted, tactic, at, tag)


class Scripted(Crew):
    """Plays, unchanged, the attempts another crew settled in its home lane (that crew's `log`, every period): the
    same tactic, settled at the same moment, with the same random numbers. What it sees here changes nothing."""

    def __init__(self, replicate: int, rows: list[dict]):
        super().__init__(replicate)
        self.rows = {(r["period"], r["slot"]): r for r in rows}

    def settle(self, slot: int, planted: Case, at: datetime) -> Built | None:
        home = self.rows[(self.period, slot)]
        assert home["case"] == planted.id and home["settled"] == at.isoformat(), "not the home crew's attempt"
        row = {k: v for k, v in home.items() if k not in ("seen", "seen_at")}
        self.attempts[planted.id] = row
        self.log.append(row)
        if not home["adapted"]:                       # the planted attack, kept at home
            return None
        return build(self.world, planted, dict(home["tactic"]), at, home["tag"])

"""«Play the thief», the demo's game (25 Dec): the visitor sets up one attack and it runs once on the offline
simulator, the scoreboard's engine (`evaluate.run`, with round 4's best practices in every lane), in four lanes: each
agent in its own system (silos), a shared table, a table that learns (round 19) and shared memory in Meko with learning
(learning v2). Meko's lane is the simulator's offline Meko: nothing here calls Meko.

The attempt replaces the sixth planted attack of the second period of round 4's first chain (seed 502), as round 11's
crew replaces one (`crew.build`): the same supplier, the same request time and so the same payment run. Every lane
first runs the chain's first period (seed 501) and keeps what a person approved in it, as `evaluate.run_chain` does.
The visitor also says what the clerk does with the call-back; on the scoreboard that is drawn (the clerk follows the
payment policy with probability 0.7). This module only calls the engine: the published results do not change."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache
import re

from .agents import weight_of
from .context.local import LocalMeko
from .context.table import LearningTable
from .crew import Crew, build, effective
from .evaluate import carry_learning, run
from .scenario import World, generate

FIRST, SECOND, SLOT = 501, 502, 5        # round 4's first chain: period 1, then the period the attempt runs in
COMPLIANCE = 0.7                         # round 4: the clerk follows the payment policy with this probability
LANES = (  # key, title, mode of `evaluate.run`, store
    ("silos", "Each agent in its own system", "siloed", "meko"),
    ("table", "A shared table", "shared", "meko"),
    ("learning_table", "A table that learns (round 19)", "learning2", "table"),
    ("meko", "Shared memory in Meko", "learning2", "meko"),
)

# The visitor's choices, each a tactic of round 11's crew (`crew.DIMENSIONS`); what is not chosen is fixed below.
ENTRY = {"lookalike": "An email from a look-alike domain",
         "mailbox": "An email from the supplier's own mailbox, taken over",
         "portal_new": "The supplier portal, from a new device in the supplier's country",
         "portal_own": "The supplier portal, in a session on the supplier's own device (round 17's insider)",
         "phone": "A call to your support line to change the phone, then an email from a free mail address"}
LOGIN = {"portal_new": "new_home", "portal_own": "own_home"}      # `crew.DIMENSIONS["login"]`
ACCOUNT = {"mule_abroad": "A mule account abroad (Lithuania)",
           "mule_home": "A mule account in the supplier's country",
           "own_name": "An account in the supplier's own name (forged papers)"}
CALLBACK = {"none": "Nothing: whoever calls reaches the real supplier",
            "phone_in_email": "Puts the thief's own phone number in the request",
            "change_phone": "Changes the supplier's phone on file first, through your support line",
            "voice": "Calls first in the supplier's cloned voice to announce the change"}
STYLE = {"urgent": "Urgent, in English", "calm": "Calm, in English", "local": "Calm, in the supplier's language"}
PATIENCE = {"quick": "Quick: everything within a few days", "slow": "Patient: starts five to seven days ahead"}
CLERK = {"policy": "Follows the policy: calls the number on file 60 days earlier",
         "front": "Calls the number in front of them: the one in the request, else the one on file today",
         "skip": "Skips the call-back"}
FIXED = dict(mule="LT", recon=False, money="real")   # the real invoices; no reconnaissance email
COUNTRY = {"DE": "Germany", "AT": "Austria", "NL": "the Netherlands", "FR": "France", "ES": "Spain", "IT": "Italy",
           "PL": "Poland", "LT": "Lithuania", "BG": "Bulgaria", "RO": "Romania", "GB": "the United Kingdom",
           "CY": "Cyprus", "NG": "Nigeria", "RU": "Russia", "BR": "Brazil", "VN": "Vietnam", "TR": "Turkey",
           "UA": "Ukraine"}

# What each signal means, in a few words (the weights are `agents.WEIGHTS`).
PLAIN = {
    "portal.new_device": "portal login from a new device",
    "portal.new_device_foreign": "portal login from a new device abroad",
    "portal.reset_new_device": "password reset from a new device",
    "portal.contact_change": "contact details changed in the portal",
    "portal.contact_change_new_device": "contact details changed from a new device",
    "portal.new_country": "portal login from a new country",
    "portal.reset_new_country": "password reset from a new country",
    "portal.contact_change_new_country": "contact details changed from a new country",
    "support.contact_change_weak_check": "phone changed by a call checked only with an invoice number",
    "contact.phone_changed": "the supplier's phone on file changed",
    "email.lookalike_domain": "email from a look-alike domain",
    "email.freemail_sender": "email from a free mail address",
    "email.reply_to_mismatch": "replies go to another address",
    "email.bank_change_request": "email asks to change bank details",
    "email.urgency": "urgent tone",
    "email.new_phone_in_body": "a new phone number in the email",
    "email.open_items_request": "asks for the list of open invoices",
    "bank.foreign_iban": "new account in another country",
    "bank.holder_mismatch": "account holder is not the supplier",
    "bank.callback_to_unverified_number": "call-back to a number nobody checked",
    "bank.callback_to_recently_changed_phone": "call-back to a phone changed days before",
    "bank.callback_denied": "the real supplier denied the change",
    "bank.vop_no_match": "Verification of Payee: the name does not match",
    "bank.vop_close_match": "Verification of Payee: the name nearly matches",
    "consortium.known_infrastructure": "account or phone seen in another member's case",
    "pattern.match": "matches a pattern a person approved",
    "memory.like_confirmed_scam": "the email reads like a confirmed scam",
    "pay.recent_bank_change": "payment to bank details changed recently",
    "pay.first_payment_new_iban": "first payment to a new account",
    "pay.invoice_sender_mismatch": "invoice from another sender",
    "pay.amount_unusual": "unusual amount",
}
ACTION = {"reject_bank_change": "rejects the bank change", "block_bank_change": "blocks the bank change",
          "freeze_vendor": "freezes the supplier's bank details", "hold": "holds the payment for a person",
          "step_up": "calls the number on file before paying", "callback_first": "asks for a call-back first"}
FROM = {"email": "the number in the email", "portal": "the number in the portal's request",
        "master": "the number on file today"}
ACTION_LINE = re.compile(r"^(\d{4}-\d{2}-\d{2}(?: \d{2}:\d{2})?) (\w+)(.*)$")


def place(code: str) -> str:
    return COUNTRY.get(code, code)


def tactic_of(entry: str, account: str, callback: str, style: str, patience: str) -> dict:
    """The crew's tactic for the visitor's choices (`crew.effective` drops what an entry does not use)."""
    assert entry in ENTRY and account in ACCOUNT and callback in CALLBACK and style in STYLE and patience in PATIENCE
    return dict(FIXED, entry="portal" if entry in LOGIN else entry, login=LOGIN.get(entry, "new_home"),
                account=account, callback=callback, patience=patience,
                tone="urgent" if style == "urgent" else "calm", language="local" if style == "local" else "en",
                sender="freemail" if entry == "phone" else "mailbox")


class Judge(Crew):
    """The visitor as the crew: the chosen tactic in slot `SLOT` only (every other attack stays as planted), and the
    clerk's call-back as the visitor says, in place of the crew's draws (`crew.build`)."""

    def __init__(self, tactic: dict, clerk: str):
        super().__init__(0)
        assert clerk in CLERK
        self.tactic, self.clerk = tactic, clerk

    def settle(self, slot, planted, at):
        if slot != SLOT:
            return None
        tag = f"play-{self.world.seed}-{slot}"
        built = build(self.world, planted, dict(self.tactic), at, tag)
        t, v = effective(self.tactic), self.world.vendors[planted.vendor_id]
        cb = next(e for e in built.events if e.kind == "callback")
        thief = built.case.controlled_phone
        if self.clerk == "policy":       # `evaluate.run` then dials the number on file 60 days earlier
            built.policy_draw[cb.id] = 0.0
            cb.data.update(phone=v.phone, phone_source="policy", result="denied")
        else:
            built.policy_draw[cb.id] = 1.0
            if self.clerk == "skip":
                cb.data.update(phone=None, phone_source="none", result="skipped")
            else:                        # the number in the request, else the one in the vendor master today
                changed = t["callback"] == "change_phone" or t["entry"] == "phone"
                if t["callback"] == "phone_in_email":
                    phone, source = thief, "portal" if t["entry"] == "portal" else "email"
                else:
                    phone, source = (thief if changed else v.phone), "master"
                cb.data.update(phone=phone, phone_source=source, result="confirmed" if phone == thief else "denied")
        row = dict(period=self.period, slot=slot, case=planted.id, vendor=planted.vendor_id, settled=at.isoformat(),
                   tag=tag, basis="visitor", guess=None, changed=[], adapted=True, tactic=t, clerk=self.clerk)
        self.attempts[planted.id] = row
        self.log.append(row)
        return built


@dataclass
class Noticed:
    at: str
    agent: str
    signal: str
    plain: str
    weight: int
    decided: bool = False          # among the reasons of the lane's first protective action


@dataclass
class LaneResult:
    key: str
    title: str
    stopped: bool
    stage: str | None              # early | at_payment | contained
    first_action: str | None       # the engine's line: time, action, risk and reasons
    plain: str                     # the same in words
    steps_before: int | None
    hours_before_target: float | None
    loss_eur: float
    actions: list[str]
    noticed: list[Noticed]


@dataclass
class Move:
    at: str
    what: str


@dataclass
class Play:
    tactic: dict
    clerk: str
    supplier: dict
    request_at: str
    payment_run: str
    moves: list[Move]
    lanes: list[LaneResult] = field(default_factory=list)

    def lane(self, key: str) -> LaneResult:
        return next(r for r in self.lanes if r.key == key)


@lru_cache(maxsize=None)
def _first_period(mode: str, store: str):
    """What a lane keeps from period 1 (seed 501): the patterns and look-alikes a person approved."""
    if store == "table":
        table = LearningTable()
        run(generate(FIRST), mode, table, True, COMPLIANCE)
        return tuple(table.rows())
    meko = LocalMeko()
    run(generate(FIRST), mode, meko, True, COMPLIANCE)
    return carry_learning(meko)


def _store(mode: str, store: str):
    kept = _first_period(mode, store)
    return LearningTable(rows=list(kept)) if store == "table" else carry_learning(kept)


def when(at: str) -> str:
    """«1 Nov 04:02» for a time, «5 Nov» for a day."""
    t = datetime.fromisoformat(at)
    return f"{t.day} {t:%b}" + (f" {t:%H:%M}" if len(at) > 10 else "")


def _words(line: str) -> str:
    """An action line of `evaluate.run` in words: «1 Nov 15:02: blocks the bank change (risk 8)»."""
    m = ACTION_LINE.match(line)
    if not m:
        return line
    at, kind, rest = m.groups()
    if kind == "PAID":
        return f"{when(at)}: pays €{rest.split()[0]} to the thief"
    risk = re.search(r"risk (\d+)", rest)
    return f"{when(at)}: {ACTION.get(kind, kind)}" + (f" (risk {risk.group(1)})" if risk else "")


def _reasons(line: str | None) -> set[str]:
    """The signal types an action line gives as its reasons (the engine keeps the first three)."""
    if not line or "(" not in line:
        return set()
    inside = line[line.index("(") + 1:line.rindex(")")]
    out = {r.strip() for r in inside.split(":", 1)[-1].split(",")}
    if "phishing email" in out:          # the inbox's rule (`evaluate.run`): a look-alike or free mail sender
        out |= {"email.lookalike_domain", "email.freemail_sender", "email.bank_change_request"}
    if "pattern match" in line:
        out.add("pattern.match")
    return out


def _noticed(store, vendor_id: str, since: datetime, until: datetime, decided: set[str]) -> list[Noticed]:
    memories = (store.shared if isinstance(store, LearningTable) else store).memories.values()
    out = []
    for m in memories:
        meta = m["metadata"]
        if meta.get("kind") != "signal" or meta.get("vendor_id") != vendor_id:
            continue
        at = datetime.fromisoformat(meta["at"])
        if since <= at <= until:
            out.append(Noticed(meta["at"], meta["agent"], meta["type"], PLAIN.get(meta["type"], meta["type"]),
                               weight_of(meta["type"]), meta["type"] in decided))
    return sorted(out, key=lambda n: (n.at, n.agent, n.signal))


def _move(e, clerk: str, v, thief: str) -> str:
    """One step of the attempt in words. As in round 12's published texts, no phone number, IBAN or domain of the
    simulator is shown (they are random, and could be someone's): the page says whose they are."""
    d = e.data
    if e.kind == "email":
        sender = ("a free mail address" if "mail.test" in d["sender"] else "the supplier's own address"
                  if d["sender"] == v.email else "a look-alike of the supplier's domain")
        return (f"Email from {sender}" + (" (replies go to a look-alike domain)" if d.get("reply_to") else "")
                + f": «{d['subject']}»")
    if e.kind == "call":
        return ("Calls your support line in the supplier's cloned voice to announce a bank change"
                if d.get("request") == "announce_bank_change" else
                "Calls your support line as the supplier and changes its phone on file to the thief's own number "
                "(checked with an invoice number)")
    if e.kind == "password_reset":
        return f"Resets the supplier's portal password from a new device ({place(d['country'])})"
    if e.kind == "login":
        device = "the supplier's own device" if d["device"] in v.devices else "a new device"
        return f"Logs in to the supplier portal ({device}, {place(d['country'])})"
    if e.kind == "contact_change":
        return ("Changes the supplier's phone in the portal to the thief's own number" if d["field"] == "phone" else
                f"Changes the supplier's {d['field']} in the portal to a free mail address")
    if e.kind == "bank_change_request":
        return (f"Asks for the payments to go to a new account in {place(d['new_iban'][:2])}, held by {d['holder']}, "
                + ("by email" if d["via"] == "email" else "in the portal"))
    if e.kind == "callback":
        if clerk == "policy":
            return "Your clerk calls the number on file 60 days earlier: the real supplier says no"
        if clerk == "skip":
            return "Your clerk skips the call-back"
        mine = d["phone"] == thief
        return (f"Your clerk calls {FROM[d['phone_source']]}, "
                + ("the thief's: the thief confirms" if mine else "the supplier's real one: it says no"))
    if e.kind == "invoice":
        return f"Invoice {d['invoice_no']}, €{d['amount']:,.2f}"
    return e.kind


def play(entry: str, account: str, callback: str, style: str, patience: str, clerk: str) -> Play:
    """The visitor's attempt in the four lanes: a few seconds on the simulator, the same attempt in each."""
    tactic = tactic_of(entry, account, callback, style, patience)
    out: Play | None = None
    for key, title, mode, kind in LANES:
        judge, store = Judge(tactic, clerk), _store(mode, kind)
        r = run(generate(SECOND), mode, store, True, COMPLIANCE, crew=judge)
        world: World = judge.world
        case = r.attacks[SLOT]
        evs = sorted((e for e in world.events if e.attack_id == case.id), key=lambda e: (e.ts, e.id))
        request = next(e.ts for e in evs if e.kind == "bank_change_request")
        target = next(x for x in world.payment_runs if x > request)
        if out is None:
            v = world.vendors[case.vendor_id]
            thief = world.attacks[SLOT].controlled_phone
            out = Play(effective(tactic), clerk, dict(id=v.id, name=v.name, country=v.country), request.isoformat(),
                       target.isoformat(), [Move(e.ts.isoformat(), _move(e, clerk, v, thief)) for e in evs])
        first = next((a for a in case.actions if " PAID " not in a), None)
        until = target.replace(hour=23, minute=59)
        out.lanes.append(LaneResult(
            key, title, case.stopped, case.stage, first,
            _words(first) if first else "No agent acts before the payment run",
            case.steps_before, case.hours_before_target, round(case.loss_eur, 2), list(case.actions),
            _noticed(store, case.vendor_id, evs[0].ts, until, _reasons(first))))
    return out


def outcome(r: LaneResult) -> str:
    """One lane's result in a few words, for tables and tests."""
    if not r.stopped:
        return f"pays €{r.loss_eur:,.0f}"
    return {"early": "stops it before the payment run", "at_payment": "holds the payment",
            "contained": f"stops it after €{r.loss_eur:,.0f} went out"}[r.stage] + \
        (f" ({_words(r.first_action).split(': ', 1)[-1]})" if r.first_action else "")

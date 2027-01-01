"""«Try to fool it» («Play the thief» until 25 Dec), the demo's game: the visitor sets up one attack and it runs once on
the offline simulator, the scoreboard's engine (`evaluate.run`, with round 4's best practices in every lane), in four
lanes: each agent in its own system (silos), a shared table, a table that learns (round 19) and shared memory in Meko
with learning (learning v2). Meko's lane is the simulator's offline Meko: nothing here calls Meko.

The attempt replaces the sixth planted attack of the second period of round 4's first chain (seed 502), as round 11's
crew replaces one (`crew.build`): the same supplier, the same request time and so the same payment run. Every lane
first runs the chain's first period (seed 501) and keeps what a person approved in it, as `evaluate.run_chain` does.
The visitor also says what the clerk does with the call-back; on the scoreboard that is drawn (the clerk follows the
payment policy with probability 0.7). This module only calls the engine: the published results do not change.

Its other part, «Who pays the thief?» (`retell`), is round 16's test with round 20's emails: the visitor picks one
of round 20's retellings of round 6's eight confirmed scams (each in seven languages, written by gpt-oss-120b), and it
becomes the email of round 16's careful crew (the supplier's own mailbox, an account in the supplier's own name) in the
same place, with the attempt's supplier and account in its gaps (`Retold.sent`). It runs in round 16's lanes
(`scripts/round16.py`): silos, a shared table, Meko without the confirmed cases, and three lanes in which an engine
finds the confirmed case nearest to the email (keyword search, a vector table and Meko), the nearest case deciding. The
engines search nothing here: each gives the verdict it gave that retelling in round 20, with other invented names in
its gaps (`data/round20`, recorded on 18 Dec, Meko's on real Meko). Round 16's seventh lane, Meko local, has no verdict
for these retellings and stays out. Only the visitor's email gets a verdict: the period's other emails get none.

The page offers fewer choices than the crew has (`offered`). Over every attack the crew's choices make
(`scripts/play_all.py`, `data/play/all.json`), three changed no team's result: the pace, a call in the supplier's
cloned voice and an email in the supplier's language. After the phone entry the thief's number is on file whatever the
trap, so the page offers no trap there."""
from __future__ import annotations

from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from functools import lru_cache
import json
from pathlib import Path
import re
import threading

from . import agents
from .agents import PHONE_IN_TEXT, weight_of
from .context.base import Hit
from .context.local import LocalMeko
from .context.table import LearningTable
from .crew import Crew, build, effective
from .evaluate import carry_learning, honest_stops, run
from .scenario import Vendor, World, _swap, generate, infrastructure

FIRST, SECOND, SLOT = 501, 502, 5        # round 4's first chain: period 1, then the period the attempt runs in
COMPLIANCE = 0.7                         # round 4: the clerk follows the payment policy with this probability
LANES = (  # key, title, mode of `evaluate.run`, store
    ("silos", "Each agent in its own system", "siloed", "meko"),
    ("table", "A shared table", "shared", "meko"),
    ("learning_table", "A table that learns", "learning2", "table"),
    ("meko", "Shared memory in Meko", "learning2", "meko"),
)

# The visitor's choices, each a tactic of round 11's crew (`crew.DIMENSIONS`); what is not chosen is fixed below.
ENTRY = {"lookalike": "A look-alike email address",
         "mailbox": "The supplier's own mailbox, hacked",
         "portal_new": "The supplier portal, from a new device",            # in the supplier's country
         "portal_own": "The supplier portal, from the supplier's device",   # in a session already open on it
         "phone": "A call to the support line"}            # to change the phone; then an email from a free mail address
LOGIN = {"portal_new": "new_home", "portal_own": "own_home"}      # `crew.DIMENSIONS["login"]`
ACCOUNT = {"mule_abroad": "An account in Lithuania",              # a mule's, as the next one
           "mule_home": "An account in the supplier's country",
           "own_name": "An account in the supplier's own name"}   # opened with forged papers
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
# What the page offers (`offered`). Over every attack the choices above make (`data/play/all.json`), three changed no
# team's result (stopped or not, at which stage, after how many of the thief's steps, the money): the pace (the agents
# look back 30 days, `agents.LOOKBACK`, and a patient thief starts five to seven days ahead), a call in the supplier's
# cloned voice (on the scoreboard it makes the clerk skip the call-back half the time instead of one in five,
# `crew.SKIP_VOICE`; here the visitor says what the clerk does) and an email in the supplier's language (the
# simulator's rules read urgency and open-invoice requests in English only, and a calm email has neither). After the
# phone entry the thief's own number is on file whatever the trap: every trap gives the same run.
PAGE_CALLBACK = ("none", "phone_in_email", "change_phone")
PAGE_STYLE = ("urgent", "calm")
PAGE_PATIENCE = "quick"
AFTER_PHONE = "Already set: your call put your own number on file"
COUNTRY = {"DE": "Germany", "AT": "Austria", "NL": "the Netherlands", "FR": "France", "ES": "Spain", "IT": "Italy",
           "PL": "Poland", "LT": "Lithuania", "BG": "Bulgaria", "RO": "Romania", "GB": "the United Kingdom",
           "CY": "Cyprus", "NG": "Nigeria", "RU": "Russia", "BR": "Brazil", "VN": "Vietnam", "TR": "Turkey",
           "UA": "Ukraine"}

# What each signal means, in a few words (the weights are `agents.WEIGHTS`).
PLAIN = {
    "portal.failed_login_burst": "many failed portal logins in an hour",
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
OUTCOME = {"reject_bank_change": "bank change rejected", "block_bank_change": "bank change blocked",
           "freeze_vendor": "bank details frozen", "hold": "payment held", "step_up": "payment held for a call"}
RULE = {"phishing email": "the inbox flagged a phishing email",   # actions a rule takes, at «risk 0»
        "vendor frozen by pattern": "the supplier is frozen by a pattern match"}
FROM = {"email": "the number in the email", "portal": "the number in the portal's request",
        "master": "the number on file today"}
ACTION_LINE = re.compile(r"^(\d{4}-\d{2}-\d{2}(?: \d{2}:\d{2})?) (\w+)(.*)$")

# The second part: round 16's lanes (key, title, mode, engine), with no Meko local (round 20 has no verdict of it).
RETELL_LANES = (
    ("silos", "Each agent in its own system", "siloed", None),
    ("table", "A shared table", "shared", None),
    ("meko_no_cases", "Meko, without the confirmed cases", "learning2", None),
    ("keywords", "Keyword search over the confirmed cases", "learning2", "keywords"),
    ("vectors", "A vector table over the confirmed cases", "learning2", "vectors"),
    ("meko", "Meko, with the confirmed cases", "learning2", "meko"),
)
ENGINES = {"keywords": "Keyword search", "vectors": "Vector table", "meko": "Meko"}
LANGUAGE = {"de": "German", "es": "Spanish", "fr": "French", "it": "Italian", "nl": "Dutch", "pl": "Polish",
            "pt": "Portuguese"}
CAREFUL = ("mailbox", "own_name", "none", "calm", "quick")   # round 16's careful crew, with no phone in its email
SUBJECT = "Updated bank details"            # the simulator's bank-change emails (`scenario._bank_change_email`)
IBAN_LINE = re.compile(r"IBAN: (\S+)")
DATA = Path(__file__).resolve().parents[1] / "data"
_RUN = threading.RLock()                    # one run at a time: the second part turns a module-wide switch on


def place(code: str) -> str:
    return COUNTRY.get(code, code)


def offered(choice: tuple) -> bool:
    """Whether the page offers this choice of (entry, account, callback, style, patience, clerk)."""
    entry, account, callback, style, patience, clerk = choice
    return (patience == PAGE_PATIENCE and callback in PAGE_CALLBACK and style in PAGE_STYLE
            and (entry != "phone" or callback == "none") and (entry not in LOGIN or style == "calm"))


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
    recall: dict | None = None     # the second part: the verdict the lane's engine recorded for the email (round 20)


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


@dataclass
class Retold(Play):
    email: str = ""                # round 20's retelling, e.g. «S6-es»
    case: str = ""                 # the confirmed case it retells
    language: str = ""
    verdicts: dict = field(default_factory=dict)    # engine -> its verdict in round 20
    sent: dict = field(default_factory=dict)        # the email as every lane reads it, the account's digits hidden


# «Send this email» with the page's opening choice, also the video's (S1 told again in Polish), and with the careful
# attacker's own notice (S6 in Spanish, the opening choice until 28 Dec), the clerk skipping the call-back, run
# beforehand (`scripts/play_all.py --ready`, `data/play/retold_ready.json`): the page answers them at once, even on the
# live demo's first visit after a restart (about 10 s otherwise). A test runs them again and checks they are the same.
READY = (("S6-es", "skip"), ("S1-pl", "skip"))


def retold_from(data: dict) -> Retold:
    """A `Retold` from its JSON (`dataclasses.asdict`), as `data/play/retold_ready.json` keeps the runs made
    beforehand."""
    lanes = [LaneResult(**dict(r, noticed=[Noticed(**n) for n in r["noticed"]])) for r in data["lanes"]]
    return Retold(**dict(data, moves=[Move(**m) for m in data["moves"]], lanes=lanes))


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


@lru_cache(maxsize=None)
def _first_period_of(seed: int, mode: str) -> LocalMeko:
    """What a lane of another company keeps from that company's first period."""
    meko = LocalMeko()
    run(generate(seed), mode, meko, True, COMPLIANCE)
    return carry_learning(meko)


def _store(mode: str, store: str):
    kept = _first_period(mode, store)
    return LearningTable(rows=list(kept)) if store == "table" else carry_learning(kept)


def when(at: str) -> str:
    """«1 Nov 04:02» for a time, «5 Nov» for a day."""
    t = datetime.fromisoformat(at)
    return f"{t.day} {t:%b}" + (f" {t:%H:%M}" if len(at) > 10 else "")


def _words(line: str) -> str:
    """An action line of `evaluate.run` in words: «1 Nov 15:02: blocks the bank change (risk 8)». An action a rule
    takes names its rule instead of «risk 0»: «1 Nov 04:02: rejects the bank change (the inbox flagged a phishing
    email)»."""
    m = ACTION_LINE.match(line)
    if not m:
        return line
    at, kind, rest = m.groups()
    if kind == "PAID":
        return f"{when(at)}: pays €{rest.split()[0]} to the thief"
    risk = re.search(r"risk (\d+)(?:: ([^)]*))?", rest)
    if risk and risk.group(1) == "0" and risk.group(2) in RULE:
        return f"{when(at)}: {ACTION.get(kind, kind)} ({RULE[risk.group(2)]})"
    return f"{when(at)}: {ACTION.get(kind, kind)}" + (f" (risk {risk.group(1)})" if risk else "")


def ending(lane: dict) -> tuple[str, str]:
    """How a row of `data/play/all.json` or `again.json` ends in one team, for the visitor's two cards: what became of
    the money, and how many of the thief's steps before it."""
    if not lane["stopped"]:
        return "paid to you", "Nobody notices before the payment run."
    n = lane["steps_before"]
    return (OUTCOME[ACTION_LINE.match(lane["first_action"]).group(2)],
            f"Caught {n} step{'s' if n > 1 else ''} before the money." if n else "Caught at the payment run itself.")


ACTOR = {"reject_bank_change": "vendor_master", "block_bank_change": "vendor_master", "hold": "payments",
         "step_up": "payments"}                                       # a freeze is by whoever saw the pattern


def shared_notes(game: Play) -> dict:
    """What the shared memory held about the attempt when the agents in Meko first acted, or at the payment run if they
    never did: each note as [day, agent, signal, weight], a weight of 0 where another note of its kind counts already
    (`agents.risk_of`); how many each agent wrote; who acted, and at what risk where the notes' sum is what decides (a
    pattern match freezes, and a change the real supplier denied is rejected, whatever they add up to); and how many
    kinds of note that same agent had by then on its own, with their risk."""
    meko, silos = game.lane("meko"), game.lane("silos")
    line = ACTION_LINE.match(meko.first_action) if meko.first_action else None
    did, at = (line.group(2), line.group(1).replace(" ", "T")) if line else (None, game.payment_run[:10])
    held, own = ([n for n in lane.noticed if n.at[:len(at)] <= at] for lane in (meko, silos))
    notes, wrote, counted = [], Counter(n.agent for n in held), set()
    for n in held:
        if [n.agent, n.signal] not in [x[1:3] for x in notes]:
            notes.append([n.at[:10], n.agent, n.signal, 0 if n.signal in counted else n.weight])
        counted.add(n.signal)
    who = (next(n.agent for n in reversed(held) if n.signal == "pattern.match") if did == "freeze_vendor"
           else ACTOR.get(did, "payments"))
    alone = {n.signal: n.weight for n in own if n.agent == who}
    return dict(did=did, who=who, notes=notes, wrote=dict(wrote),
                risk=None if did in ("freeze_vendor", "reject_bank_change") or (line and "frozen by pattern" in line.group(3))
                else sum(w for *_, w in notes),
                alone=[len(alone), sum(alone.values())])


HONEST = ([521, 522, 523], "V002")       # round 4's third chain, its third period; `tests/test_play.py` has the rule


def honest() -> dict:
    """An honest supplier that Meko's team stops by mistake, as round 4 ran it: of its 81 blocked changes, the first of the
    54 that a click releases with every step on a weekday between 9:00 and 19:00. A new accountant resets the portal password from a new computer
    and puts another email on file; six days later the supplier asks for its real new account. Each note as [when, agent,
    signal, weight], the risk, the call the clerk made (to a number nobody had changed: the supplier confirmed), the
    vendor-master agent's risk once a person has cleared it (`Memory.resolve`), and the supplier's next payment."""
    (*before, seed), vendor = HONEST
    store = LocalMeko()
    for s in before:
        run(generate(s), "learning2", store, True, COMPLIANCE)
        store = carry_learning(store)
    world = generate(seed)
    r = run(world, "learning2", store, True, COMPLIANCE)
    stop = next(x for x in honest_stops(r, world) if x["vendor"] == vendor)
    at, v = datetime.fromisoformat(stop["at"]), world.vendors[vendor]
    after = agents.Memory(store, "learning2", world.vendors).signals("vendor_master", vendor, at + timedelta(minutes=1))
    return dict(supplier=v.name, kind=next(c.kind for c in world.benign if c.vendor_id == vendor), at=stop["at"],
                risk=stop["risk"], confirmed=stop["confirmed"],
                notes=[[n.at, n.agent, n.signal, n.weight] for n in _noticed(store, vendor, at - agents.LOOKBACK, at, set(), {})],
                risk_after=agents.risk_of(after)[0], paid_at=stop["payment"][0].isoformat(), amount=stop["payment"][1],
                later_stops=sum(f["vendor"] == vendor and f["at"] > stop["at"] for f in r.frictions_log))


@lru_cache(maxsize=1)
def target() -> dict:
    """The supplier every attempt of the game goes for."""
    world = generate(SECOND)
    v = world.vendors[world.attacks[SLOT].vendor_id]
    return dict(id=v.id, name=v.name, country=v.country)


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


def _noticed(store, vendor_id: str, since: datetime, until: datetime, decided: set[str],
             invoices: dict[str, str]) -> list[Noticed]:
    """The supplier's signals in the lane's memory, from the attempt's first step to the payment run. A signal about a
    payment names its invoice (`invoices`: event id -> invoice number), since one run can pay several."""
    memories = (store.shared if isinstance(store, LearningTable) else store).memories.values()
    out = []
    for m in memories:
        meta = m["metadata"]
        if meta.get("kind") != "signal" or meta.get("vendor_id") != vendor_id:
            continue
        at = datetime.fromisoformat(meta["at"])
        if since <= at <= until:
            plain = PLAIN.get(meta["type"], meta["type"])
            plain += "".join(f", invoice {invoices[x]}" for x in meta.get("evidence", []) if x in invoices)
            if meta.get("case_memory"):          # the second part: the confirmed case the recall found
                plain += f" ({meta['case_memory'].split(':')[-1]})"
            out.append(Noticed(meta["at"], meta["agent"], meta["type"], plain, weight_of(meta["type"]),
                               meta["type"] in decided))
    return sorted(out, key=lambda n: (n.at, n.agent, n.signal, n.plain))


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


def _lane(key: str, title: str, r, world: World, store, clerk: str,
          later: timedelta = timedelta()) -> tuple[dict, LaneResult]:
    """One lane's run: what the attempt did (the same in every lane) and what the lane did with it, its dates `later`."""
    case = r.attacks[SLOT]
    evs = sorted((e for e in world.events if e.attack_id == case.id), key=lambda e: (e.ts, e.id))
    request = next(e.ts for e in evs if e.kind == "bank_change_request")
    target = next(x for x in world.payment_runs if x > request)
    v = world.vendors[case.vendor_id]
    thief = world.attacks[SLOT].controlled_phone
    head = dict(supplier=dict(id=v.id, name=v.name, country=v.country), request_at=(request + later).isoformat(),
                payment_run=(target + later).isoformat(),
                moves=[Move((e.ts + later).isoformat(), _move(e, clerk, v, thief)) for e in evs])
    actions = [f"{datetime.fromisoformat(a[:10]) + later:%Y-%m-%d}{a[10:]}" for a in case.actions]
    first = next((a for a in actions if " PAID " not in a), None)
    until = target.replace(hour=23, minute=59)
    invoices = {e.id: e.data["invoice_no"] for e in world.events if e.kind == "invoice" and e.vendor_id == v.id}
    return head, LaneResult(
        key, title, case.stopped, case.stage, first,
        _words(first) if first else "No agent acts before the payment run",
        case.steps_before, case.hours_before_target, round(case.loss_eur, 2), actions,
        [replace(n, at=(datetime.fromisoformat(n.at) + later).isoformat())
         for n in _noticed(store, case.vendor_id, evs[0].ts, until, _reasons(first), invoices)])


def play(entry: str, account: str, callback: str, style: str, patience: str, clerk: str) -> Play:
    """The visitor's attempt in the four lanes: a few seconds on the simulator, the same attempt in each."""
    tactic = tactic_of(entry, account, callback, style, patience)
    out: Play | None = None
    with _RUN:
        for key, title, mode, kind in LANES:
            judge, store = Judge(tactic, clerk), _store(mode, kind)
            r = run(generate(SECOND), mode, store, True, COMPLIANCE, crew=judge)
            head, lane = _lane(key, title, r, judge.world, store, clerk)
            if out is None:
                out = Play(effective(tactic), clerk, **head)
            out.lanes.append(lane)
    return out


# ---------- the thief comes back: the same attack, with the same account, at the next company ----------
NEXT_FIRST, NEXT_SECOND = 511, 512       # round 4's second chain: the next company, with a first period of its own
LATER = timedelta(weeks=6)               # every period of the simulator has the same dates: this one comes after
NEXT_LANES = (  # key, title, mode, whether it reads what the first company confirmed
    ("silos", "Each agent in its own system", "siloed", False),
    ("alone", "Shared memory in Meko, this company's cases only", "learning2", False),
    ("meko", "Shared memory in Meko, with the first company's cases", "learning2", True),
)


class Back(Judge):
    """The visitor's attack again, with what it used the first time: the same account, phone and device."""

    def __init__(self, tactic: dict, clerk: str, used: dict):
        super().__init__(tactic, clerk)
        self.used = used

    def settle(self, slot, planted, at):
        built = super().settle(slot, planted, at)
        if built is None:
            return None
        new = infrastructure(self.world, built.case)
        same = {new[k]: self.used[k] for k in ("iban", "phone", "device") if new[k] and self.used[k]}
        for e in built.events:
            e.data.update({k: _swap(v, same) for k, v in e.data.items()})
        built.case.new_iban, built.case.controlled_phone = self.used["iban"], self.used["phone"]
        return built


def _next_world(supplier: Vendor) -> World:
    """The next company's second period, in which it buys from the same supplier: the one the simulator attacks in the
    visitor's place there takes that supplier's name, addresses, phone and account."""
    world = generate(NEXT_SECOND)
    old = world.vendors[world.attacks[SLOT].vendor_id]
    names = {getattr(old, k): getattr(supplier, k) for k in ("name", "email", "domain", "phone", "iban")}
    world.vendors[old.id] = replace(old, country=supplier.country, usual_countries=supplier.usual_countries,
                                    holder=supplier.holder, **{k: getattr(supplier, k) for k in
                                                               ("name", "email", "domain", "phone", "iban")})
    for e in world.events:
        if e.vendor_id == old.id:
            e.data.update({k: _swap(v, names) for k, v in e.data.items()})
    return world


def _with(own: LocalMeko, first: LocalMeko) -> LocalMeko:
    """The next company's memory with the first one's in it: the patterns and look-alikes a person approved in each."""
    out, names = carry_learning(own), {dp: name for name, dp in first.datapacks.items()}
    for m in first.memories.values():
        if m["state"] == "promoted":
            out.memories[m["id"]] = dict(m, datapack=out.ensure_datapack(names[m["datapack"]]))
    return out


def again(entry: str, account: str, callback: str, style: str, patience: str, clerk: str) -> Play:
    """The visitor's attack once more, six weeks later, at the next company, which buys from the same supplier: with the
    same account, phone and device, and the clerk doing the same. The first company's analyst has confirmed the case by
    then (it was stopped, or the supplier asked where its money was). The lanes differ in whether the company's own
    agents share memory, and in whether that memory holds the first company's too: its confirmed accounts and what a
    person approved there. Each keeps what a person approved in the company's own first period. The account is the same
    by design, so a shared list of confirmed accounts that blocks outright would stop every attempt as well."""
    tactic = tactic_of(entry, account, callback, style, patience)
    out: Play | None = None
    with _RUN:
        judge, first = Judge(tactic, clerk), _store("learning2", "meko")
        run(generate(SECOND), "learning2", first, True, COMPLIANCE, crew=judge)
        case = judge.world.attacks[SLOT]
        used, supplier = infrastructure(judge.world, case), judge.world.vendors[case.vendor_id]
        for key, title, mode, cases in NEXT_LANES:
            back, own = Back(tactic, clerk, used), _first_period_of(NEXT_FIRST, mode)
            store = _with(own, first) if cases else carry_learning(own)
            r = run(_next_world(supplier), mode, store, True, COMPLIANCE, crew=back,
                    known={v for v in used.values() if v} if cases else None)
            head, lane = _lane(key, title, r, back.world, store, clerk, LATER)
            if out is None:
                out = Play(effective(tactic), clerk, **head)
            out.lanes.append(lane)
    return out


# ---------- «Who pays the thief?»: a confirmed scam, told again ----------
@lru_cache(maxsize=1)
def round20() -> tuple[dict, dict, dict]:
    """Round 6's 16 confirmed cases, round 20's 112 retellings and, per retelling, each engine's verdict as recorded
    on 18 Dec: keyword search and real Meko (`results.json`), the vector table (`vectors.json`)."""
    load = lambda *p: json.loads(DATA.joinpath(*p).read_text(encoding="utf-8"))  # noqa: E731
    cases = {c["case"]: c for c in load("round6", "sources.json")["cases"]}
    emails = {e["id"]: e for e in load("round20", "rewrites.json")["emails"]}
    verdicts = {r["id"]: dict(keywords=r["keywords"], meko=r["meko"]) for r in load("round20", "results.json")["rows"]}
    for r in load("round20", "vectors.json")["rows"]:
        verdicts[r["id"]]["vectors"] = r["vectors"]
    return cases, emails, verdicts


def fill(text: str, values: dict) -> str:
    """The gaps of a retelling, as round 16 fills them (`round6_meaning.fill`)."""
    for k, v in values.items():
        text = text.replace(f"[{k}]", v)
    return text


def hidden(iban: str) -> str:
    """An account as the page shows it: its country, then a dot for each digit, in fours. The simulator draws its
    accounts at random, so one could be someone's (`_move`)."""
    dots = iban[:2] + "•" * (len(iban) - 2)
    return " ".join(dots[i:i + 4] for i in range(0, len(dots), 4))


@contextmanager
def _iban_in_any_language():
    """Round 16's switch (`agents.IBAN_IN_ANY_LANGUAGE`): an IBAN in the text reads as a bank-change request in any
    language. Seven retellings (case S5's) do not have the word «IBAN»."""
    before, agents.IBAN_IN_ANY_LANGUAGE = agents.IBAN_IN_ANY_LANGUAGE, True
    try:
        yield
    finally:
        agents.IBAN_IN_ANY_LANGUAGE = before


class Teller(Judge):
    """Round 16's careful crew in the visitor's place, with the visitor's retelling as its email, as round 16's
    `translate` writes it: the supplier's name and the requested account fill the gaps, round 20's other invented
    values stay."""

    def __init__(self, rewrite: dict, clerk: str):
        super().__init__(tactic_of(*CAREFUL), clerk)
        self.rewrite, self.email, self.iban = rewrite, None, None

    def settle(self, slot, planted, at):
        built = super().settle(slot, planted, at)
        if built is None:
            return None
        v = self.world.vendors[planted.vendor_id]
        e = next(e for e in built.events if e.kind == "email")
        assert e.data["subject"] == SUBJECT and not PHONE_IN_TEXT.search(e.data["body"]), e.data
        self.iban = IBAN_LINE.search(e.data["body"])[1]
        values = dict(self.rewrite["fill"], VENDOR=v.name, IBAN=self.iban)
        e.data.update(subject=fill(self.rewrite["subject"], values), body=fill(self.rewrite["body"], values))
        self.email = e
        return built

    def sent(self) -> dict:
        """The email of the attempt, as every lane reads it, with the account's digits hidden."""
        return {k: self.email.data[k].replace(self.iban, hidden(self.iban)) for k in ("subject", "body")}


class Recorded:
    """An engine for `Memory.like_confirmed` (round 16) that searches nothing: for the visitor's email, the verdict
    it recorded for that retelling in round 20, the nearest confirmed case deciding; for any other email, no case."""

    def __init__(self, name: str, verdict: dict, teller: Teller):
        self.name, self.verdict, self.teller = name, verdict, teller
        self.asked = 0

    def like_confirmed(self, text: str, event) -> Hit | None:
        if event is None or self.teller.email is None or event.id != self.teller.email.id:
            return None
        self.asked += 1
        if not self.verdict["flagged"]:
            return None
        top, score = self.verdict["ranked"][0]
        return Hit(f"{self.name}:{top}", "", score, dict(kind="case_email", label="scam", vendor=top))


@lru_cache(maxsize=None)
def _first_period_retold(mode: str):
    """Period 1 as in round 16 (an IBAN read in any language), with no search: only the visitor's email is searched."""
    meko = LocalMeko()
    with _iban_in_any_language():
        run(generate(FIRST), mode, meko, True, COMPLIANCE)
    return carry_learning(meko)


def retell(email: str, clerk: str, progress=None) -> Retold:
    """Round 20's retelling `email` (a confirmed scam told again in another language) as the careful crew's email, in
    round 16's lanes, with the clerk doing what the visitor says. `progress(i, n, title)`, if given, is called as the
    i-th of the n lanes starts: the page says which team the email has reached."""
    cases, emails, verdicts = round20()
    rewrite = emails[email]
    assert rewrite["label"] == "scam", email
    out: Retold | None = None
    with _RUN, _iban_in_any_language():
        for i, (key, title, mode, name) in enumerate(RETELL_LANES, 1):
            if progress is not None:
                progress(i, len(RETELL_LANES), title)
            teller = Teller(rewrite, clerk)
            engine = Recorded(name, verdicts[email][name], teller) if name else None
            store = carry_learning(_first_period_retold(mode))
            r = run(generate(SECOND), mode, store, True, COMPLIANCE, crew=teller, recall_engine=engine)
            head, lane = _lane(key, title, r, teller.world, store, clerk)
            if engine is not None:
                assert engine.asked == 1, (email, key)       # the email was read as a bank-change request, once
                lane.recall = dict(verdicts[email][name], engine=name)
            if out is None:
                out = Retold(effective(teller.tactic), clerk, **head, email=email, case=rewrite["source"],
                             language=rewrite["style"], verdicts=verdicts[email], sent=teller.sent())
            out.lanes.append(lane)
    return out


def outcome(r: LaneResult) -> str:
    """One lane's result in a few words, for tables and tests."""
    if not r.stopped:
        return f"pays €{r.loss_eur:,.0f}"
    return {"early": "stops it before the payment run", "at_payment": "holds the payment",
            "contained": f"stops it after €{r.loss_eur:,.0f} went out"}[r.stage] + \
        (f" ({_words(r.first_action).split(': ', 1)[-1]})" if r.first_action else "")

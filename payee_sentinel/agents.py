"""The agents of Payee Sentinel and the rules they decide with.

Each agent watches one channel and writes what looks risky as a *signal* in Meko (`memory_add` in the
`sentinel-signals` datapack). Before an agent does something that matters (apply a bank change, release a payment)
it searches Meko for the vendor's signals. How much it can see depends on the mode:

- `siloed`:   each agent reads only the signals it wrote itself (today's tools: one system per channel);
- `shared`:   every agent reads every agent's signals (Meko's shared memory);
- `learning`: `shared`, plus attack patterns that a person approved after earlier incidents (promoted to collective
              memory in `sentinel-patterns`). A match freezes the vendor's bank details before anyone asks to change
              them.
- `learning2`: `learning`, but it also remembers the legitimate look-alikes the analyst confirmed (promoted to
              collective memory in `sentinel-legit`). A pattern match freezes the vendor only if it shows something no
              confirmed legitimate case has shown. What it learns can only add a freeze, never remove a check.

Money decisions are rules in code (weights and thresholds below: the first ones fixed on 8-nov-2026, and each later one
before the first run that used it, with its date beside it; see `docs/HYPOTHESES.md`). A model may read emails and write explanations, never decide a payment. Since round 12, an
investigator (`investigator.py`) reads the doubtful payments after these rules and may only turn a release into a hold
for a person.

Assumption stated in docs/DETAILS.md (honest notes): the vendor master keeps only the current contact values. The
history of who changed a phone number, and from where, lives in the portal and the support line.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
import re

from .context.base import ContextStore, Hit
from .scenario import Event, Vendor

# ---------- rules (fixed before evaluating) ----------
WEIGHTS = {
    "portal.failed_login_burst": 1,
    "portal.new_device": 1,
    "portal.new_device_foreign": 2,
    "portal.reset_new_device": 2,
    "portal.contact_change": 1,
    "portal.contact_change_new_device": 3,
    "portal.new_country": 2,                     # round 10, fixed on 5-dec before any code (docs/HYPOTHESES.md)
    "portal.reset_new_country": 2,
    "portal.contact_change_new_country": 3,
    "support.contact_change_weak_check": 2,
    "contact.phone_changed": 1,
    "email.lookalike_domain": 3,
    "email.freemail_sender": 2,
    "email.reply_to_mismatch": 2,
    "email.bank_change_request": 1,
    "email.urgency": 1,
    "email.new_phone_in_body": 1,
    "email.open_items_request": 1,
    "bank.foreign_iban": 2,
    "bank.holder_mismatch": 2,
    "bank.callback_to_unverified_number": 3,
    "bank.callback_to_recently_changed_phone": 4,
    "bank.callback_denied": 6,
    "bank.vop_no_match": 6,           # round 4: Verification of Payee, fixed on 10-nov before any run
    "bank.vop_close_match": 2,
    "consortium.known_infrastructure": 6,   # round 5, fixed on 10-nov before any run
    "pattern.match": 4,
    "memory.like_confirmed_scam": 3,   # round 6, fixed on 1-dec before any run (docs/HYPOTHESES.md)
    "pay.recent_bank_change": 1,
    "pay.first_payment_new_iban": 1,
    "pay.invoice_sender_mismatch": 2,
    "pay.amount_unusual": 1,
    # Round 18 (docs/HYPOTHESES.md, written on 14-dec before any code): a call to the support line announced a bank
    # change. A note with no score of its own, read only by the rule it was written for (`VendorMasterAgent.announced`):
    # it adds nothing to a risk, is no reason, takes no part in a pattern and is never learned (`NOTES`).
    "support.bank_change_announced": 0,
}
ANNOUNCED = "support.bank_change_announced"
NOTES = frozenset({ANNOUNCED})   # round 18: types with no weight that only their own rule reads
# Round 22 (docs/HYPOTHESES.md, written on 18-dec before any code): a doubt near a confirmed scam. When the judged email
# nearest to a bank-change email is a legitimate change, but a confirmed scam is also among the five nearest and the
# margin (the nearest scam's similarity minus the nearest legitimate change's) is above DOUBT_MARGIN, the inbox agent
# leaves this note (`InboxAgent.on_event`). It carries no risk points, so it never blocks a change or holds a payment,
# alone or with other signals, and takes no part in a pattern. Its one reader is the payments agent: a payment to bank
# details changed within 30 days that carries it is stepped up, even under STEP_UP_AT, to the call to the number on file
# 60 days earlier (`PaymentAgent.decide`). Off unless a run asks for it (`Memory.doubt`). It stays out of WEIGHTS and
# NOTES, the tables round 18's checks hold as they were; `weight_of` gives it 0 and `UNSCORED` lists it.
DOUBT = "memory.near_confirmed_scam"
DOUBT_MARGIN = -0.0620         # round 20's highest margin on a legitimate change was -0.0624 (real Meko, 18-dec)
DOUBT_AMONG = 5                # the nearest judged emails it reads: Meko's top 5, as rounds 20 and 22 measured them
UNSCORED = NOTES | {DOUBT}     # no weight: they add nothing to a risk, are no reason and take no part in a pattern
# Round 25: the consortium's witness. A payment to new bank details that no other member of the consortium has
# been told of is stepped up, as DOUBT steps one up; the reason is not a signal and adds no risk (`Memory.witness`,
# which only a run that asks for the witness sets).
SEEN_ONLY_HERE = "consortium.seen_only_here"
LOOKBACK = timedelta(days=30)
NEW_DEVICE_WINDOW = timedelta(hours=72)
COUNTRY_MEMORY = True          # round 10: the portal remembers each supplier's login countries (False: as built)
BLOCK_BANK_CHANGE_AT = 6       # vendor master: block a confirmed change at this risk or more
HOLD_AT = 7                    # payments: hold for a person at this risk or more
STEP_UP_AT = 4                 # payments: call the phone on file 60+ days ago, if the bank details changed recently
PATTERN_MIN_SHARED = 3         # a pattern matches when 3+ of its signal types appear and cover 60 % of it
PATTERN_MIN_COVER = 0.6
# Round 26 (docs/HYPOTHESES.md, written on 19-dec before any code): with `Memory.freeze_needs_evidence`, a pattern match
# freezes the vendor only if its signals also hold one of these, a fingerprint of a confirmed case or an email that
# reads like a confirmed scam. Otherwise the vendor's next bank change waits for a call to the number on file 60 days
# earlier (`Memory.callback_first`, which `evaluate.run` reads). Off unless a run asks for it.
FREEZE_EVIDENCE = frozenset({"consortium.known_infrastructure", "memory.like_confirmed_scam"})
# The invented data writes from mail.test and mailer.test: names reserved by RFC 2606, so no real mailbox has them.
FREEMAIL = ("gmail.com", "outlook.com", "yahoo.com", "gmx.net", "proton.me", "mail.test", "mailer.test")
BANK_WORDS = re.compile(r"bank details|IBAN|account details|new account", re.I)
URGENT_WORDS = re.compile(r"urgent|as soon as possible|today if possible|before friday|being closed", re.I)
RECON_WORDS = re.compile(r"list of (all )?open invoices|next payment date", re.I)
PHONE_IN_TEXT = re.compile(r"\+\d{2} \d{3} \d{7}")
# Round 16 (docs/HYPOTHESES.md): an IBAN in the text is read as a bank-change request, in any language, so a German or
# Spanish email without the English words above is read as one too. Off in rounds 1-15 (scripts/round16.py turns it on).
IBAN_IN_ANY_LANGUAGE = False
IBAN_IN_TEXT = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]){10,30}\b")
PATTERN_TYPES = re.compile(r"Signal types: \[([^\]]+)\]")
MODES = ("siloed", "shared", "learning", "learning2")
# silos on real Meko (26 Dec, `Memory.own`): the agents with a memory of their own, each one system; the analyst is a
# person, whose resolution of a case reaches them all
OWN_AGENTS = ("portal", "support", "inbox", "vendor_master", "payments", "auditor")
LEARNING_MODES = ("learning", "learning2")
OWN_REACTION = ("pay.", "pattern.", "memory.")   # our own reaction or memory, not what the vendor showed
# round 24 (docs/HYPOTHESES.md): with `change_log`, an agent in silos also reads these signals, whoever wrote them: the
# vendor master's own change log shows that the phone on file changed, when and to what, but not who changed it or how
CHANGE_LOG = {"vendor_master": {"contact.phone_changed"}}


def observable(types) -> set[str]:
    """What the vendor showed, as patterns learn it: not our own reaction or memory, and not a note that only its own
    rule reads (round 18)."""
    return {t for t in types if not t.startswith(OWN_REACTION) and t not in NOTES}


def weight_of(type_: str) -> int:
    """A signal type's weight, from WEIGHTS; 0 for round 22's doubt, which stays out of that table."""
    return 0 if type_ == DOUBT else WEIGHTS[type_]


def doubt(nearest) -> tuple[bool, float | None]:
    """Round 22's rule on the judged emails nearest to a new one, given as (label, similarity) in the order the search
    ranked them. Among the first DOUBT_AMONG, the margin is the nearest confirmed scam's similarity minus the nearest
    legitimate change's, on similarities rounded to four places as rounds 20 and 22 keep them; None unless both kinds
    are there. The email is doubtful when the nearest is legitimate and the margin is above DOUBT_MARGIN. Returns
    (doubtful, margin)."""
    top = [(label, round(score, 4)) for label, score in list(nearest)[:DOUBT_AMONG]]
    scam = next((s for label, s in top if label == "scam"), None)
    legit = next((s for label, s in top if label == "legitimate"), None)
    if scam is None or legit is None:
        return False, None
    margin = round(scam - legit, 4)
    return top[0][0] == "legitimate" and margin > DOUBT_MARGIN, margin


@dataclass
class Signal:
    type: str
    vendor_id: str
    at: datetime
    agent: str
    evidence: list[str]
    detail: str
    extra: dict = field(default_factory=dict)
    memory_id: str = ""            # set when the signal was read back from Meko

    @property
    def weight(self) -> int:
        return weight_of(self.type)

    def text(self, vendor: Vendor) -> str:
        return (f"Risk signal {self.type} for vendor {self.vendor_id} {vendor.name} at {self.at:%Y-%m-%d %H:%M}, "
                f"weight {self.weight}, seen by the {self.agent} agent. {self.detail} "
                f"Evidence: {', '.join(self.evidence)}.")

    def metadata(self) -> dict:
        return dict(kind="signal", type=self.type, vendor_id=self.vendor_id, at=self.at.isoformat(),
                    weight=self.weight, agent=self.agent, evidence=self.evidence, detail=self.detail, **self.extra)

    @classmethod
    def from_hit(cls, hit: Hit) -> "Signal | None":
        m = hit.metadata
        if m.get("kind") != "signal":
            return None
        extra = {k: v for k, v in m.items() if k not in ("kind", "type", "vendor_id", "at", "weight", "agent",
                                                          "evidence", "agent_id", "detail", "run",
                                                          "meko_datapack_id")}
        return cls(m["type"], m["vendor_id"], datetime.fromisoformat(m["at"]), m["agent"], list(m["evidence"]),
                   m.get("detail", hit.text), extra, hit.id)


@dataclass
class Action:
    """Something an agent did that protects money (or slows a legitimate vendor)."""
    at: datetime
    agent: str
    kind: str              # reject_bank_change | block_bank_change | freeze_vendor | hold | step_up | callback_first
    vendor_id: str
    risk: int
    reasons: list[str]
    ref: str = ""          # event or invoice the action is about


class Memory:
    """What the agents share through Meko, seen through the mode of the run."""

    def __init__(self, store: ContextStore, mode: str, vendors: dict[str, Vendor], run_id: str | None = None,
                 patterns: str = "sentinel-patterns", recall: bool = False, run_filter: bool = False,
                 datapacks: dict[str, str] | None = None, case_files: bool = False, recall_engine=None,
                 doubt: bool = False, change_log: bool = False, freeze_needs_evidence: bool = False,
                 own_memory: bool = False):
        assert mode in MODES                  # `patterns`: another company's patterns and case files stay apart
        self.store, self.mode, self.vendors = store, mode, vendors
        self.recall = recall or recall_engine is not None   # round 6: recognise a bank-change email by its meaning
        # round 16: where the nearest confirmed case is found, when not in Meko's audit datapack (`like_confirmed`)
        self.recall_engine = recall_engine
        # round 22: after a recall, the doubt near a confirmed scam (`near_confirmed`); the story turns it on only where
        # the similarities are real Meko's (`story.meko_scores`)
        self.doubt = doubt
        self.change_log = change_log          # round 24: in silos, the vendor master reads its own change log
        # silos on real Meko (26 Dec): each agent writes in a conversation of its own and reads back only that one,
        # through Meko's run filter, so the silo is Meko's own, not a filter of ours (`own`)
        self.own_memory = own_memory
        if own_memory and (mode != "siloed" or run_id is None or self.recall or change_log):
            raise ValueError("own_memory is for silos with a run id, with no recall by meaning and no change log")
        self._own: dict[tuple[str, str], str] = {}            # (datapack, agent) -> the agent's own conversation
        self._own_about: dict[tuple[str, str], set[str]] = {}   # (signals or decisions, vendor) -> agents who wrote
        self.nearest: list[Hit] = []          # the judged emails the last recall found, nearest first (at most 5)
        self.run_id = run_id    # on real Meko, keeps one demo run from reading the signals of earlier runs
        self.run_filter = run_filter and run_id is not None     # see `run_conversation` (since 12-dec)
        self._run_conv: str | None = None
        # `datapacks` renames them (round 13: each period on real Meko writes into datapacks of its own)
        names = {**dict(signals="sentinel-signals", patterns=patterns, legit="sentinel-legit", audit="sentinel-audit"),
                 **(datapacks or {})}
        self.signals_dp = store.ensure_datapack(names["signals"], "Raw risk signals from every channel agent")
        self.patterns_dp = store.ensure_datapack(names["patterns"], "Confirmed attack patterns and playbooks")
        self.patterns_name = names["patterns"]
        self.legit_dp = store.ensure_datapack(names["legit"], "Legitimate look-alikes confirmed by the analyst")
        self.audit_dp = store.ensure_datapack(names["audit"], "Audit reports and case files")
        self._conv: dict[str, str] = {}
        self.case_files = case_files          # see `case_file`
        self._case_conv: dict[tuple[str, str], str] = {}
        self.freezes: list[Action] = []   # vendors whose bank details a pattern match froze
        # round 26: a pattern match freezes only with `FREEZE_EVIDENCE`; without it, the vendor's next bank change waits
        # for the call-back (vendor -> the match's action, until a call to the number on file confirms the change)
        self.freeze_needs_evidence = freeze_needs_evidence
        self.callback_first: dict[str, Action] = {}
        self.witness = None               # round 25: what the other members were told (`evaluate.Witness`)
        self.flags: list[Action] = []     # every call-back first the rule asked, in order
        self.written: list[Signal] = []   # what this run wrote and read, for the demo screen
        self.reads: list[tuple[str, str, list[Signal]]] = []

    def frozen(self, vendor_id: str) -> bool:
        return any(a.vendor_id == vendor_id for a in self.freezes)

    def conversation(self, agent: str) -> str:
        if agent not in self._conv:
            self._conv[agent] = self.store.conversation_create(self.signals_dp, agent, f"{agent} agent session")
        return self._conv[agent]

    def new_session(self, agent: str) -> str:
        """A fresh conversation: the agent starts with no history, only what it finds in memory."""
        self._conv.pop(agent, None)
        return self.conversation(agent)

    def _tag(self, meta: dict) -> dict:
        return dict(meta, run=self.run_id) if self.run_id else meta

    def _ours(self, hit: Hit) -> bool:
        return self.run_id is None or hit.metadata.get("run") == self.run_id

    def _run_words(self) -> str:
        """Demo runs on real Meko share datapacks with earlier runs; the run id in the text and the query keeps a
        run's own memories at the top of the ranking (the metadata filter alone works only on what comes back)."""
        return f" Run {self.run_id}." if self.run_id else ""

    def case_file(self, datapack_id: str, vendor_id: str) -> str | None:
        """With `case_files` (round 13, real Meko), each supplier has a conversation of its own in each datapack, its
        case file. Every agent writes that supplier's signals, the analyst's resolutions and the decisions into it, and
        the reads pass it to Meko as `run_id`, so they get exactly that supplier's memories. On real Meko a search is
        ranked by meaning, so "risk signals for vendor V042" is no lookup: on the development chain the first 30
        results held 2 of V042's signals (docs/RESULTS.md, round 13). The offline simulator ranks by shared words, which
        puts the supplier's own memories first, so there the case files change nothing (tests/test_round13.py)."""
        if not self.case_files:
            return None
        key = (datapack_id, vendor_id)
        if key not in self._case_conv:
            self._case_conv[key] = self.store.conversation_create(datapack_id, "sentinel",
                                                                  f"case file of vendor {vendor_id}")
        return self._case_conv[key]

    def run_conversation(self) -> str | None:
        """With `run_filter`, the memories this run reads back by search (its signals, the analyst's resolutions, its
        decisions and the emails a person judged) are written in one conversation, and those searches pass it to Meko
        as `run_id`. Meko then searches only what that conversation wrote, so the near-identical memories of earlier
        runs cannot push this run's out of the results, as they did on 9 Nov (docs/MEKO_SMOKE.md). Without it (runs
        recorded before 12 Dec), each agent writes in its own conversation and the results are filtered afterwards."""
        if not self.run_filter:
            return None
        if self._run_conv is None:
            self._run_conv = self.store.conversation_create(self.signals_dp, "sentinel",
                                                            f"run {self.run_id}: what this run's agents remember")
        return self._run_conv

    def own(self, agent: str, datapack_id: str | None = None) -> str:
        """With `own_memory`, the agent's own conversation in a datapack (the signals' unless another is named), as a
        case file is one (`case_file`): what the agent writes there goes in it, and its searches pass it to Meko as
        `run_id`, so they return what that agent wrote and nothing else, as one system per channel would. A person's
        resolution of a case reaches every agent's own memory (`resolve`), as it reaches each system."""
        key = (datapack_id or self.signals_dp, agent)
        if key not in self._own:
            self._own[key] = self.store.conversation_create(key[0], agent,
                                                            f"run {self.run_id}: what the {agent} agent alone keeps")
        return self._own[key]

    def _writes_in(self, agent: str, datapack_id: str | None = None) -> str:
        if self.own_memory:
            return self.own(agent, datapack_id)
        return self.run_conversation() or self.conversation(agent)

    def _each_own(self, kind: str, vendor_id: str, datapack_id: str, reader: str, query: str) -> list[Hit]:
        """With `own_memory`, what an auditor reads across the silos: each agent's own memory searched on its own,
        only those of the agents that wrote something of that `kind` about the vendor (asking the others would find
        nothing about it), in the order of their names."""
        return [h for agent in sorted(self._own_about.get((kind, vendor_id), ()))
                for h in self.store.memory_search(datapack_id, self.conversation(reader), reader, query, limit=50,
                                                  run_id=self.own(agent, datapack_id)) if self._ours(h)]

    def _only_ours(self) -> dict:
        """The keyword argument that makes a `memory_search` read only this run's memories, when there is a filter."""
        conv = self.run_conversation()
        return {"run_id": conv} if conv else {}

    def write(self, sig: Signal) -> None:
        if self.own_memory:
            self._own_about.setdefault(("signals", sig.vendor_id), set()).add(sig.agent)
        self.store.memory_add(self.signals_dp, self.case_file(self.signals_dp, sig.vendor_id) or
                              self._writes_in(sig.agent), sig.agent,
                              sig.text(self.vendors[sig.vendor_id]) + self._run_words(), self._tag(sig.metadata()))
        self.written.append(sig)

    def resolve(self, vendor_id: str, at: datetime, verdict: str) -> None:
        """A person reviewed the vendor (attack confirmed or activity found legitimate). Signals up to now are
        closed: they stay in memory for the audit, but no longer count towards new decisions."""
        v = self.vendors[vendor_id]
        where = ([self.own(agent) for agent in OWN_AGENTS] if self.own_memory    # each system is told of it
                 else [self.case_file(self.signals_dp, vendor_id) or self._writes_in("analyst")])
        for conversation in where:
            self.store.memory_add(self.signals_dp, conversation, "analyst",
                                  f"Risk signals for vendor {vendor_id} {v.name} reviewed by the analyst at "
                                  f"{at:%Y-%m-%d %H:%M}: {verdict} Earlier signals are closed." + self._run_words(),
                                  self._tag(dict(kind="resolution", vendor_id=vendor_id, at=at.isoformat(),
                                                 verdict=verdict)))

    def remember_case(self, case: str, at: datetime, label: str, text: str, **meta) -> None:
        """A person judged a bank-change email, a scam or a legitimate change: the auditor keeps its words, so the inbox
        agent can recognise the same trick later by its meaning, in other words or another language (rounds 6-7).
        `case` names the supplier whose email it was; `meta` may say which consortium member shared it (`company`)."""
        self.store.memory_add(self.audit_dp, self._writes_in("auditor", self.audit_dp), "auditor",
                              text + self._run_words(),
                              self._tag(dict(meta, kind="case_email", label=label, vendor=case, at=at.isoformat())))

    def like_confirmed(self, agent: str, text: str, event: Event | None = None) -> Hit | None:
        """The judged email nearest to `text` by meaning; returned only when it was a confirmed scam (the nearest
        confirmed case decides, as in rounds 6-7). A case with nothing in common (score 0: the offline simulator
        matches by shared words, so an email in another language shares none) is not a nearest case. Round 16: with
        a `recall_engine`, that engine finds the nearest case instead (keyword search, a vector table, Meko local, or
        hosted Meko's verdicts from round 7), with the same rule. The judged emails it found, nearest first, stay in
        `nearest` for round 22's doubt, which makes no search of its own."""
        self.nearest = []
        if self.recall_engine is not None:
            return self.recall_engine.like_confirmed(text, event)
        hits = self.store.context_search(self.audit_dp, self.conversation(agent), agent, text, limit=10)["memory"]
        if self.run_filter and any(h.metadata.get("kind") == "case_email" and not self._ours(h) for h in hits):
            # earlier runs' copies of the same emails share the datapack, and `context_search` has no run filter:
            # the nearest case then comes from this run's memories only (since 12-dec)
            hits = self.store.memory_search(self.audit_dp, self.conversation(agent), agent, text, limit=10,
                                            **self._only_ours())
        cases = [h for h in hits if h.metadata.get("kind") == "case_email" and self._ours(h) and h.score > 0]
        self.nearest = cases[:DOUBT_AMONG]
        return cases[0] if cases and cases[0].metadata.get("label") == "scam" else None

    def near_confirmed(self) -> tuple[Hit, Hit, float] | None:
        """Round 22, with `doubt` on: after a recall whose nearest judged email is a legitimate change, that email, the
        nearest confirmed scam among the five nearest and the margin between them, when the margin is above
        DOUBT_MARGIN (`doubt`); else None. It reads what the recall found and searches nothing."""
        if not self.doubt:
            return None
        doubtful, margin = doubt((h.metadata.get("label"), h.score) for h in self.nearest)
        if not doubtful:
            return None
        scam = next(h for h in self.nearest if h.metadata.get("label") == "scam")
        return self.nearest[0], scam, margin

    def query(self, vendor_id: str) -> str:
        """The search an agent runs for a vendor's signals; each decision's trace keeps it."""
        v = self.vendors[vendor_id]
        return f"risk signals for vendor {vendor_id} {v.name}" + (f" run {self.run_id}" if self.run_id else "")

    def _vendor_hits(self, agent: str, vendor_id: str) -> list[Hit]:
        if self.own_memory:
            return [h for h in self.store.memory_search(self.signals_dp, self.conversation(agent), agent,
                                                        self.query(vendor_id), limit=50, run_id=self.own(agent))
                    if self._ours(h)]
        case = self.case_file(self.signals_dp, vendor_id)
        if case:
            return self.store.memory_search(self.signals_dp, self.conversation(agent), agent, self.query(vendor_id),
                                            limit=100, run_id=case)
        limit = 50 if self.run_id else 30     # demo runs share datapacks with earlier rehearsals
        return [h for h in self.store.memory_search(self.signals_dp, self.conversation(agent), agent,
                                                    self.query(vendor_id), limit=limit, **self._only_ours())
                if self._ours(h)]

    def history(self, agent: str, vendor_id: str, until: datetime) -> list[Signal]:
        """Every signal about the vendor up to `until`, closed cases included: what an auditor reads. With
        `own_memory`, it reads each agent's own memory in turn (`_each_own`)."""
        hits = (self._each_own("signals", vendor_id, self.signals_dp, agent, self.query(vendor_id)) if self.own_memory
                else self._vendor_hits(agent, vendor_id))
        sigs = [s for h in hits if (s := Signal.from_hit(h))
                and s.vendor_id == vendor_id and s.at <= until]
        return sorted(sigs, key=lambda s: s.at)

    def record_decision(self, agent: str, vendor_id: str, at: datetime, what: str, risk: int, rule: str,
                        reasoning: str, outcome: str = "block", memory_ids: list[str] | None = None) -> None:
        """Keep the decision itself as a memory in `sentinel-audit`, so an auditor can find it later, with the ids
        of the signal memories it was based on."""
        v = self.vendors[vendor_id]
        if self.own_memory:
            self._own_about.setdefault(("decisions", vendor_id), set()).add(agent)
        self.store.memory_add(self.audit_dp,
                              self.case_file(self.audit_dp, vendor_id) or self._writes_in(agent, self.audit_dp), agent,
                              f"Decision on vendor {vendor_id} {v.name} by the {agent} agent at {at:%Y-%m-%d %H:%M}: "
                              f"{what}. Risk {risk}; rule: {rule}. {reasoning}" + self._run_words(),
                              self._tag(dict(kind="decision", vendor_id=vendor_id, at=at.isoformat(), agent=agent,
                                             what=what, outcome=outcome, risk=risk, rule=rule, reasoning=reasoning,
                                             memory_ids=memory_ids or [])))

    def decisions(self, agent: str, vendor_id: str) -> list[dict]:
        v = self.vendors[vendor_id]
        query = f"decision on vendor {vendor_id} {v.name}" + (f" run {self.run_id}" if self.run_id else "")
        case = self.case_file(self.audit_dp, vendor_id)
        hits = self._each_own("decisions", vendor_id, self.audit_dp, agent, query) if self.own_memory else \
            self.store.memory_search(self.audit_dp, self.conversation(agent), agent, query, limit=100 if case else 20,
                                     **({"run_id": case} if case else self._only_ours()))
        found = [h.metadata for h in hits if self._ours(h) and h.metadata.get("kind") == "decision"
                 and h.metadata.get("vendor_id") == vendor_id]
        return sorted(found, key=lambda d: d["at"])

    def signals(self, agent: str, vendor_id: str, now: datetime) -> list[Signal]:
        hits = self._vendor_hits(agent, vendor_id)
        closed = max((datetime.fromisoformat(h.metadata["at"]) for h in hits
                      if h.metadata.get("kind") == "resolution" and h.metadata.get("vendor_id") == vendor_id
                      and datetime.fromisoformat(h.metadata["at"]) <= now), default=datetime.min)
        out = []
        for h in hits:
            s = Signal.from_hit(h)
            if s is None or s.vendor_id != vendor_id or not (max(now - LOOKBACK, closed) < s.at <= now):
                continue
            if self.mode == "siloed" and s.agent != agent and not (self.change_log
                                                                  and s.type in CHANGE_LOG.get(agent, ())):
                continue
            out.append(s)
        self.reads.append((agent, vendor_id, out))
        return out

    def _promoted_patterns(self, datapack_id: str, agent: str, kind: str) -> list[Hit]:
        """Promotion drops the metadata, so the signal types are read back from the text (`Signal types: [a, b]`).
        With a run id (demo runs on real Meko), only patterns tagged `[run <id>]` count, so earlier runs' collective
        memory does not change the story."""
        out = []
        for h in self.store.collective(datapack_id, self.conversation(agent), agent):
            if self.run_id and f"[run {self.run_id}]" not in h.text:
                continue
            m = PATTERN_TYPES.search(h.text)
            if m:
                out.append(Hit(h.id, h.text, h.score, dict(h.metadata, kind=kind,
                                                            signal_types=[t.strip() for t in m[1].split(",")]),
                               h.source))
        return out

    def patterns(self, agent: str) -> list[Hit]:
        """Attack patterns a person approved: the collective memory of `sentinel-patterns`."""
        return self._promoted_patterns(self.patterns_dp, agent, "pattern") if self.mode in LEARNING_MODES else []

    def legit_patterns(self, agent: str) -> list[Hit]:
        """Legitimate look-alikes a person confirmed (learning v2 only): the collective memory of `sentinel-legit`."""
        return self._promoted_patterns(self.legit_dp, agent, "legit") if self.mode == "learning2" else []

    def learned_match(self, types: set[str], agent: str, patterns: list[Hit] | None = None) -> Hit | None:
        """The approved attack pattern the vendor's signals match, if any. In learning v2 a match does not count when
        everything the vendor shows was also shown by a legitimate case the analyst confirmed."""
        hit = pattern_match(types, self.patterns(agent) if patterns is None else patterns)
        if hit and self.mode == "learning2":
            seen = observable(types)
            if any(seen <= set(lp.metadata["signal_types"]) for lp in self.legit_patterns(agent)):
                return None
        return hit


def risk_of(signals: list[Signal]) -> tuple[int, list[str]]:
    """Sum of weights, counting each signal type once (repeats of the same thing do not add up). A note with no weight
    (round 18's, and round 22's doubt) adds nothing and is no reason."""
    best: dict[str, Signal] = {}
    for s in signals:
        best.setdefault(s.type, s)
    reasons = sorted((t for t in best if t not in UNSCORED), key=lambda t: -WEIGHTS[t])
    return sum(WEIGHTS[t] for t in reasons), reasons


def pattern_match(types: set[str], patterns: list[Hit]) -> Hit | None:
    types = set(types) - UNSCORED                # rounds 18 and 22: a note takes no part in a match, on either side
    for p in patterns:
        ptypes = set(p.metadata.get("signal_types", [])) - UNSCORED
        shared = types & ptypes
        if ptypes and len(shared) >= PATTERN_MIN_SHARED and len(shared) / len(ptypes) >= PATTERN_MIN_COVER:
            return p
    return None


# Round 11, the red team from Meko's own memory (fixed on 11-dec before any code, docs/HYPOTHESES.md): after a confirmed
# case, the crew's likeliest next moves, judged from how the case was stopped, as variants of its pattern.
MOVE_DROPS = {
    "email": {"email.lookalike_domain", "email.freemail_sender", "email.reply_to_mismatch", "email.urgency",
              "email.open_items_request"},
    "callback": {"bank.callback_denied", "bank.callback_to_unverified_number"},
    "request": {"bank.vop_no_match", "bank.foreign_iban", "bank.holder_mismatch"},
    "early": {"portal.failed_login_burst", "portal.new_device", "portal.new_device_foreign", "portal.new_country",
              "portal.reset_new_device", "portal.reset_new_country"},
}
MOVE_TEXT = {
    "email": "the supplier's real mailbox, calm, without asking for the open invoices",
    "callback": "a callback it controls",
    "request": "an account in the supplier's own name, at home",
    "early": "a login that looks like the supplier's own",
}
REDTEAM_MOVES = {"email": ("email", "early"), "callback": ("callback", "request"), "request": ("request", "early"),
                 "early": ("early", "email"), "payment": ("request", "email"), "paid": ("request", "email")}


def red_team_variants(types, how: str) -> list[tuple[str, list[str]]]:
    """The two variants of a confirmed pattern that a crew stopped by `how` is likeliest to show next."""
    out = []
    for move in REDTEAM_MOVES[how]:
        v = set(types) - MOVE_DROPS[move]
        if move == "early" and v & {"portal.contact_change_new_device", "portal.contact_change_new_country"}:
            v -= {"portal.contact_change_new_device", "portal.contact_change_new_country"}
            v.add("portal.contact_change")
        out.append((move, sorted(v)))
    return out


def _domain(addr: str | None) -> str:
    return (addr or "").rpartition("@")[2].lower()


def _similar(a: str, b: str) -> bool:
    """Look-alike domain: different, but close by edit distance or one contains the other's name."""
    if a == b:
        return False
    na, nb = a.rpartition(".")[0], b.rpartition(".")[0]
    if na == nb or na.startswith(nb) or nb.startswith(na):
        return True
    prev = list(range(len(nb) + 1))
    for i, ca in enumerate(na, 1):
        cur = [i]
        for j, cb in enumerate(nb, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1] <= 2


# ---------- channel agents ----------

class Agent:
    name = "agent"

    def __init__(self, memory: Memory):
        self.mem = memory
        self.actions: list[Action] = []
        self.emitted: list[Signal] = []      # what this agent wrote, for the counts in the results

    def emit(self, e: Event, type_: str, detail: str, **extra) -> Signal:
        sig = Signal(type_, e.vendor_id, e.ts, self.name, [e.id], detail, extra)
        self.mem.write(sig)
        self.emitted.append(sig)
        if self.mem.mode in LEARNING_MODES:
            self._check_patterns(e)
        return sig

    def note(self, e: Event, type_: str, detail: str, **extra) -> Signal:
        """Round 18: a note with no weight (`NOTES`, and round 22's doubt), for the one rule that reads it. It is written
        to memory like a signal, but no pattern check follows it, since a note takes no part in any pattern."""
        assert type_ in UNSCORED and weight_of(type_) == 0, type_
        sig = Signal(type_, e.vendor_id, e.ts, self.name, [e.id], detail, extra)
        self.mem.write(sig)
        self.emitted.append(sig)
        return sig

    def _check_patterns(self, e: Event) -> None:
        """Learning modes: after writing a signal, compare the vendor's signals with approved attack patterns.
        A match freezes the vendor's bank details until a person clears them. Round 26, with
        `freeze_needs_evidence`: only a match that also holds `FREEZE_EVIDENCE` freezes; any other asks that the
        vendor's next bank change wait for a call to the number on file 60 days earlier."""
        if self.mem.frozen(e.vendor_id):
            return
        patterns = self.mem.patterns(self.name)
        if not patterns:                 # nothing approved yet: skip the (slow, on real Meko) signal search
            return
        sigs = self.mem.signals(self.name, e.vendor_id, e.ts)
        hit = self.mem.learned_match({s.type for s in sigs}, self.name, patterns)
        if not hit:
            return
        risk, reasons = risk_of(sigs)
        if self.mem.freeze_needs_evidence and not FREEZE_EVIDENCE & {s.type for s in sigs}:
            if e.vendor_id in self.mem.callback_first:
                return                   # already waiting for its call-back
            sig = Signal("pattern.match", e.vendor_id, e.ts, self.name, [e.id],
                         f"The vendor's signals match approved attack pattern {hit.id[:8]}; its next bank change "
                         f"waits for a call to the number on file 60 days earlier.", dict(pattern_id=hit.id))
            self.mem.write(sig)
            act = Action(e.ts, self.name, "callback_first", e.vendor_id, risk + WEIGHTS["pattern.match"],
                         ["pattern.match"] + reasons, hit.id)
            self.mem.callback_first[e.vendor_id] = act
            self.mem.flags.append(act)
            return
        sig = Signal("pattern.match", e.vendor_id, e.ts, self.name, [e.id],
                     f"The vendor's signals match approved attack pattern {hit.id[:8]}; bank details frozen.",
                     dict(pattern_id=hit.id))
        self.mem.write(sig)
        self.mem.freezes.append(Action(e.ts, self.name, "freeze_vendor", e.vendor_id,
                                       risk + WEIGHTS["pattern.match"], ["pattern.match"] + reasons, hit.id))


class PortalAgent(Agent):
    name = "portal"

    def __init__(self, memory: Memory):
        super().__init__(memory)
        self.first_seen: dict[tuple[str, str], datetime] = {}   # (vendor, device) -> first activity
        self.logged_in: set[tuple[str, str]] = set()
        self.fails: dict[str, list[datetime]] = {}
        self.country_seen: dict[tuple[str, str], datetime] = {}   # (vendor, country) -> first activity
        self.login_countries: set[tuple[str, str]] = set()         # (vendor, country) with a successful login
        for v in memory.vendors.values():
            for d in v.devices:
                self.first_seen[(v.id, d)] = datetime.min
                self.logged_in.add((v.id, d))
            for c in v.usual_countries:
                self.country_seen[(v.id, c)] = datetime.min
                self.login_countries.add((v.id, c))

    def on_event(self, e: Event) -> None:
        v = self.mem.vendors[e.vendor_id]
        dev, country = e.data.get("device"), e.data.get("country")
        key = (e.vendor_id, dev)
        first = self.first_seen.setdefault(key, e.ts)
        new = e.ts - first <= NEW_DEVICE_WINDOW
        # round 10: a session from a country new for the supplier counts like one from a new device
        ckey = (e.vendor_id, country)
        new_country = (COUNTRY_MEMORY and country is not None
                       and e.ts - self.country_seen.setdefault(ckey, e.ts) <= NEW_DEVICE_WINDOW)
        if e.kind == "login" and not e.data["success"]:
            recent = [t for t in self.fails.get(e.vendor_id, []) if e.ts - t <= timedelta(hours=1)] + [e.ts]
            self.fails[e.vendor_id] = recent
            if len(recent) == 5:
                self.emit(e, "portal.failed_login_burst", f"At least {len(recent)} failed portal logins within an hour.")
            return
        if e.kind == "login" and key not in self.logged_in:
            self.logged_in.add(key)
            if country not in v.usual_countries:
                self.emit(e, "portal.new_device_foreign", f"Portal login from new device {dev} in {country}.",
                          country=country)
            else:
                self.emit(e, "portal.new_device", f"Portal login from new device {dev}.")
        elif e.kind == "login" and COUNTRY_MEMORY and country is not None and ckey not in self.login_countries:
            self.emit(e, "portal.new_country", f"Portal login from {country} on known device {dev}: this supplier "
                                               f"has never logged in from {country}.", country=country)
        elif e.kind == "password_reset" and new:
            self.emit(e, "portal.reset_new_device", f"Portal password reset from new device {dev} in {country}.")
        elif e.kind == "password_reset" and new_country:
            self.emit(e, "portal.reset_new_country", f"Portal password reset from {country}, a country first seen "
                                                     f"for this supplier in the last 72 hours (known device {dev}).")
        elif e.kind == "contact_change":
            field_, newval = e.data["field"], e.data["new"]
            if new:
                self.emit(e, "portal.contact_change_new_device",
                          f"Contact {field_} changed to {newval} from a device first seen in the last 72 hours.")
            elif new_country:
                self.emit(e, "portal.contact_change_new_country",
                          f"Contact {field_} changed to {newval} from {country}, a country first seen for this "
                          f"supplier in the last 72 hours.")
            else:
                self.emit(e, "portal.contact_change", f"Contact {field_} changed to {newval}.")
            if field_ == "phone":
                self.emit(e, "contact.phone_changed", f"Phone number on file changed to {newval} via the portal.",
                          new_phone=newval)
        if e.kind == "login":
            self.login_countries.add(ckey)


class SupportAgent(Agent):
    name = "support"

    def __init__(self, memory: Memory, announce_rule: bool = False):
        super().__init__(memory)
        # round 18 (docs/HYPOTHESES.md): a call announcing a bank change leaves a note in memory; off in rounds 1-17
        self.announce_rule = announce_rule

    def on_event(self, e: Event) -> None:
        if e.kind == "call" and e.data["request"] in ("update_phone", "update_email"):
            self.emit(e, "support.contact_change_weak_check",
                      f"Caller {e.data['caller']} changed the {e.data['request'][7:]} on file; identity checked only "
                      f"with an invoice number.")
            if e.data["request"] == "update_phone":
                self.emit(e, "contact.phone_changed", f"Phone number on file changed to {e.data['new']} by phone.",
                          new_phone=e.data["new"])
        elif self.announce_rule and e.kind == "call" and e.data["request"] == "announce_bank_change":
            self.note(e, ANNOUNCED, f"Caller {e.data['caller']} announced new bank details for the supplier; identity "
                                    f"checked by {e.data.get('verified_by') or 'nothing'}.")


class InboxAgent(Agent):
    name = "inbox"

    def on_event(self, e: Event) -> list[Signal]:
        v = self.mem.vendors[e.vendor_id]
        d = e.data
        sender, reply = _domain(d["sender"]), _domain(d.get("reply_to"))
        body = d["subject"] + "\n" + d["body"]
        out = []
        if sender != v.domain and _similar(sender, v.domain):
            out.append(self.emit(e, "email.lookalike_domain", f"Email from {sender}, which imitates {v.domain}."))
        elif sender in FREEMAIL:
            out.append(self.emit(e, "email.freemail_sender", f"Email claiming to be {v.name} from {sender}."))
        if reply and reply != sender:
            out.append(self.emit(e, "email.reply_to_mismatch", f"Replies would go to {reply}, not {sender}."))
        bank = BANK_WORDS.search(body) or (IBAN_IN_ANY_LANGUAGE and IBAN_IN_TEXT.search(body))
        if bank:
            out.append(self.emit(e, "email.bank_change_request", "Email asks to pay to new bank details."))
            if URGENT_WORDS.search(body):
                out.append(self.emit(e, "email.urgency", "The bank-change request pushes for speed."))
            for phone in PHONE_IN_TEXT.findall(body):
                if phone != v.phone:
                    out.append(self.emit(e, "email.new_phone_in_body", f"Email gives a new phone number {phone}.",
                                         phone=phone))
            if self.mem.recall and (hit := self.mem.like_confirmed(self.name, body, e)):
                shared = hit.metadata.get("company")
                out.append(self.emit(e, "memory.like_confirmed_scam",
                                     f"The email reads like the confirmed scam in the {hit.metadata.get('vendor')} case"
                                     + (f", shared by {shared} through the consortium" if shared else "")
                                     + f" (similarity {hit.score:.2f}).", case_memory=hit.id))
            elif self.mem.recall and (near := self.mem.near_confirmed()):     # round 22, off unless asked
                legit, scam, margin = near
                shared = scam.metadata.get("company")
                out.append(self.note(e, DOUBT,
                                     f"The nearest judged email is the legitimate change in the "
                                     f"{legit.metadata.get('vendor')} case (similarity {legit.score:.2f}), but the "
                                     f"confirmed scam in the {scam.metadata.get('vendor')} case"
                                     + (f", shared by {shared} through the consortium" if shared else "")
                                     + f", is close behind ({scam.score:.2f}, a margin of {margin:+.3f}, above "
                                       f"{DOUBT_MARGIN:+.3f}): no risk points, but a payment to new bank details waits "
                                       f"for a call to the number on file 60 days earlier.",
                                     case_memory=scam.id, legitimate_memory=legit.id, margin=margin))
        if RECON_WORDS.search(body):
            out.append(self.emit(e, "email.open_items_request", "Email asks for the list of open invoices."))
        return out


class VendorMasterAgent(Agent):
    name = "vendor_master"

    def __init__(self, memory: Memory):
        super().__init__(memory)
        self.pending: dict[str, Event] = {}        # vendor -> request waiting for its callback
        self.rejected: set[str] = set()            # request event ids rejected (e.g. phishing email)
        self.applied: dict[str, tuple[str, datetime]] = {}   # vendor -> (iban, applied at)

    def on_event(self, e: Event) -> None:
        v = self.mem.vendors[e.vendor_id]
        if e.kind in ("bank_change_request", "new_supplier"):
            if not e.data["new_iban"].startswith(v.country):
                self.emit(e, "bank.foreign_iban", f"New IBAN is in {e.data['new_iban'][:2]}, vendor is in {v.country}.")
            if e.data["holder"] != v.name:
                self.emit(e, "bank.holder_mismatch", f"Account holder '{e.data['holder']}' is not '{v.name}'.")
            if e.kind == "bank_change_request":
                self.pending[e.vendor_id] = e
            else:
                self._new_supplier(e, v)
            return
        req = self.pending.pop(e.vendor_id, None)   # a callback
        if req is None or req.id in self.rejected:
            return
        if e.data["result"] == "denied":
            self.emit(e, "bank.callback_denied", "The vendor denied asking for the change when called back.")
            self.actions.append(Action(e.ts, self.name, "reject_bank_change", v.id, WEIGHTS["bank.callback_denied"],
                                       ["bank.callback_denied"], req.id))
            return
        if e.data["phone_source"] not in ("master", "none", "policy"):   # "none": skipped; "policy": on file 60 days ago
            self.emit(e, "bank.callback_to_unverified_number",
                      f"The callback went to {e.data['phone']}, a number taken from the request itself.")
        changed = [s for s in self.mem.signals(self.name, v.id, e.ts)
                   if s.type == "contact.phone_changed" and s.extra.get("new_phone") == e.data["phone"]]
        if changed:
            self.emit(e, "bank.callback_to_recently_changed_phone",
                      f"The callback went to {e.data['phone']}, which was put on file {changed[0].at:%d %b}.")
        if self.mem.frozen(v.id):
            self.actions.append(Action(e.ts, self.name, "block_bank_change", v.id, 0, ["vendor frozen by pattern"],
                                       req.id))
            return
        risk, reasons = risk_of(self.mem.signals(self.name, v.id, e.ts))
        if risk >= BLOCK_BANK_CHANGE_AT:
            self.actions.append(Action(e.ts, self.name, "block_bank_change", v.id, risk, reasons, req.id))
            return
        self.applied[v.id] = (req.data["new_iban"], e.ts)

    def _new_supplier(self, e: Event, v: Vendor) -> None:
        """Round 28 (docs/HYPOTHESES.md): a new supplier's form. No number was on file 60 days earlier, so there is no
        call-back to wait for: the signals in memory decide, with the block of a confirmed bank change. A blocked form
        puts no account on file."""
        risk, reasons = risk_of(self.mem.signals(self.name, v.id, e.ts))
        if risk >= BLOCK_BANK_CHANGE_AT:
            self.actions.append(Action(e.ts, self.name, "block_new_supplier", v.id, risk, reasons, e.id))
        else:
            self.applied[v.id] = (e.data["new_iban"], e.ts)

    def announced(self, vendor_id: str, at: datetime) -> Signal | None:
        """Round 18 (docs/HYPOTHESES.md): the support line's note that a call announced this supplier's bank change,
        if this agent can read it. With it, a bank change whose call-back was skipped is not applied: the agent asks
        for the call-back the payment policy requires (`evaluate.run`, `announce_rule`). Agents in silos cannot read
        it: the note stays with the support line."""
        return next((s for s in self.mem.signals(self.name, vendor_id, at) if s.type == ANNOUNCED), None)


class PaymentAgent(Agent):
    name = "payments"
    last_risk: tuple[int, list[str]] = (0, [])     # risk and reasons behind the latest decision, a payment included

    def decide(self, run: datetime, v: Vendor, invoice: Event, iban: str, changed_at: datetime | None,
               paid_ibans: set[str]) -> Action | None:
        own = []
        if changed_at and run - changed_at <= LOOKBACK:
            own.append(Signal("pay.recent_bank_change", v.id, run, self.name, [invoice.id],
                              f"Bank details changed on {changed_at:%d %b}."))
        if iban not in paid_ibans:
            own.append(Signal("pay.first_payment_new_iban", v.id, run, self.name, [invoice.id],
                              f"First payment ever to {iban}."))
        if _domain(invoice.data.get("sender")) != v.domain:
            own.append(Signal("pay.invoice_sender_mismatch", v.id, run, self.name, [invoice.id],
                              f"Invoice came from {invoice.data.get('sender')}."))
        if invoice.data["amount"] > 2 * v.mean_amount:
            own.append(Signal("pay.amount_unusual", v.id, run, self.name, [invoice.id],
                              f"Amount {invoice.data['amount']:,.2f} EUR is over twice the usual."))
        for s in own:
            self.mem.write(s)
        sigs = self.mem.signals(self.name, v.id, run)
        types = {s.type for s in sigs}
        if (self.mem.mode in LEARNING_MODES and "pattern.match" not in types
                and (hit := self.mem.learned_match(types, self.name))):
            own.append(Signal("pattern.match", v.id, run, self.name, [invoice.id],
                              f"The vendor's signals match approved attack pattern {hit.id[:8]}.",
                              dict(pattern_id=hit.id)))
            self.mem.write(own[-1])
        risk, reasons = risk_of(sigs + own)
        self.last_risk = (risk, reasons)
        ref = invoice.data["invoice_no"]
        if risk >= HOLD_AT:
            return Action(run, self.name, "hold", v.id, risk, reasons, ref)
        if risk >= STEP_UP_AT and changed_at is not None:
            return Action(run, self.name, "step_up", v.id, risk, reasons, ref)
        if DOUBT in types and changed_at is not None and run - changed_at <= LOOKBACK:
            # round 22: a payment to recently changed bank details, after a doubt near a confirmed scam, is stepped up
            # even under STEP_UP_AT; the doubt adds no risk, so it never holds a payment
            return Action(run, self.name, "step_up", v.id, risk, [DOUBT] + reasons, ref)
        if (self.mem.witness is not None and changed_at is not None and run - changed_at <= LOOKBACK
                and self.mem.witness.seen_only_here(v.id, iban, run)):
            # round 25: no other member of the consortium has been told of this new IBAN; the payment waits for a
            # call to the number on file, as after a doubt, and never holds
            return Action(run, self.name, "step_up", v.id, risk, [SEEN_ONLY_HERE] + reasons, ref)
        return None

"""One team of agents in the demo (`Lane`): the portal, inbox, support, vendor-master and payment agents, their memory,
siloed or shared through Meko, the decisions they write as traces, and what each step shows (`Step`, `Outcome`).
`story.py` runs two of them side by side."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
import json
import re

from .agents import (BLOCK_BANK_CHANGE_AT, DOUBT, HOLD_AT, STEP_UP_AT, Action, InboxAgent, Memory, PaymentAgent,
                     PortalAgent, Signal, SupportAgent, VendorMasterAgent, observable, risk_of)
from .context.base import Hit, now_iso
from .fingerprint import fingerprint, found_in
from .investigator import Investigator
from .ledger import Ledger
from .scenario import Event, Vendor
from .signing import public_key
from .world import (AGENT_NAMES, ATTACKER_IBANS, BUYER, CAREFUL_INVOICES, CASE_ACCOUNT, CASE_NAME, COUNTRIES, INVOICES,
                    VENDORS, VOP_SAYS, Chapter, _asks_bank_change, _email_text)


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
                 run_filter: bool = False, doubt_rule: bool = False, datapacks: dict[str, str] | None = None,
                 own_memory: bool = False):
        self.mode, self.store, self.ledger = mode, store, ledger    # the ledger: the Meko lane's system of record
        self.vendors = vendors or VENDORS
        # round 22 (`doubt_rule`): the inbox agent's doubt near a confirmed scam, only on real Meko's similarities;
        # `datapacks` and `own_memory`: the silos on real Meko (26 Dec, `Memory.own`)
        self.mem = SharedMemory(store, mode, self.vendors, run_id, patterns=patterns, recall=recall,
                                run_filter=run_filter, doubt=doubt_rule and meko_scores(store), datapacks=datapacks,
                                own_memory=own_memory)
        self.agents = {"portal": PortalAgent(self.mem), "support": SupportAgent(self.mem),
                       "inbox": InboxAgent(self.mem)}
        self.vm, self.pay = VendorMasterAgent(self.mem), PaymentAgent(self.mem)
        self.current = {vid: v.iban for vid, v in self.vendors.items()}
        self.changed_at: dict[str, datetime | None] = {vid: None for vid in self.vendors}
        self.paid_ibans = set(self.current.values())
        self.payments: list[dict] = []
        self.kept: dict[str, float] = {}           # payment run -> what it held of the money going to the attacker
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
            asks = ("New-supplier form in the name of {}." if e.kind == "new_supplier" else       # round 28: nor a form
                    "Bank-change request for {}, entered from an email.")
            question = (f"Has the bank account {iban} ({COUNTRIES.get(iban[:2], iban[:2])}) appeared in an earlier "
                        f"confirmed fraud case? {asks.format(self.vendors[e.vendor_id].name)}")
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
        week before round 21) is not checked. Round 28's new-supplier form is checked the same way."""
        outcome = e.data.get("vop") if e.kind in ("bank_change_request", "new_supplier") else None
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
        graded = quality != "not graded"                     # Meko local, Meko's open-source engine, grades no match
        rated = f" (Meko rates the match {quality})" if graded else ""
        if best and best[0] >= 2:
            return f"{ask} **{best[1]} appears in a confirmed case, {best[3]}**{best[4]}{rated}"
        if best:
            return (f"{ask} not this account or device, but **a similar confirmed case: {best[3]}**, with {best[1]}"
                    f"{best[4]}{rated}")
        return (f"{ask} nothing specific" + (f" (Meko rates the match {quality} and keeps the search for its "
                                             "self-learning loop)" if graded else ""))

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
            elif e.kind == "new_supplier":               # round 28: decided at once, so the name check comes first
                self._check_known(e, self.vm)
                self._verify_payee(e)
                self.vm.on_event(e)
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
            if e.kind in ("bank_change_request", "new_supplier"):
                self.requests[e.vendor_id] = e
                if "vop" in e.data:                    # careful_week: what the bank answered about the holder's name
                    step.lines.append(VOP_SAYS.get(e.data["vop"], "Verification of Payee: {vop}").format(**e.data))
                if self.mode != "siloed":              # in silos there is no shared case history to ask
                    step.lines.append(self._ask_about_request(e))
                if self.ledger and e.kind == "bank_change_request":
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
            if e.kind == "new_supplier" and own_reads and not own_reads[-1][1]:
                step.lines.append(f"Searched memory for {self.vendors[e.vendor_id].name}: nothing, a supplier it has "
                                  f"never dealt with")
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
                if act.kind == "block_new_supplier":         # round 28: the form stops here, with no account on file
                    step.lines.append(f"**New supplier blocked** — risk {act.risk} ≥ {BLOCK_BANK_CHANGE_AT}: no account "
                                      f"goes on file")
                    self._decision("vendor_master", act.vendor_id, act.at, "new supplier blocked", act.risk,
                                   act.reasons, f"block a new supplier's form at risk {BLOCK_BANK_CHANGE_AT} or more",
                                   "block", r0)
                    continue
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
            if e.kind == "new_supplier" and applied and applied[1] == e.ts:
                self.current[e.vendor_id] = applied[0]       # a first account: no change of bank details (`changed_at`)
                risk, reasons = risk_of(own_reads[-1][1]) if own_reads else (0, [])
                step.tone = "bad" if applied[0] in ATTACKER_IBANS else "good"
                step.lines.append(f"Risk {risk} < {BLOCK_BANK_CHANGE_AT}: **new supplier on file** ({_iban(applied[0])})")
                self._decision("vendor_master", e.vendor_id, e.ts, "new supplier on file", risk, reasons,
                               f"put a new supplier on file below risk {BLOCK_BANK_CHANGE_AT}", "allow", r0)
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
            if vid in self.requests and self.requests[vid].kind == "new_supplier":
                # round 28: no number on file to call and nothing the supplier showed here to learn a pattern from
                self.mem.resolve(vid, when, "attack confirmed by calling the supplier on the number in the company "
                                            "register; no account goes on file.")
                self.mem.freezes.append(Action(when, "analyst", "freeze_vendor", vid, 0, ["confirmed incident"], vid))
                steps.append(Step("analyst", f"{when:%a %H:%M} · calls {v.name} on the number in the company register, "
                                             f"not one from the form",
                                  [f"{v.name}: \"We never sent you that form.\" **Attack confirmed**; no account goes "
                                   f"on file."], "good"))
                continue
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
                               "No agent had anything against the new supplier." if any(       # round 28
                                   r.kind == "new_supplier" for r in self.requests.values()) else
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
            if not iban:                              # round 28: a blocked form left the supplier with no account
                self._not_paid(chapter, v, inv, step, r0)
                continue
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
                    since = self.changed_at[v.id]             # None for a new supplier's first account (round 28)
                    step.lines.append(f"**Paid {_money(amount)} to {_iban(iban)}** — "
                                      + (f"{v.name}'s new account, changed {since:%a %d %b}" if since else
                                         f"the account on {v.name}'s form")
                                      + " (it belongs to the attacker)")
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
                if to_attacker:
                    self.kept[chapter.key] = self.kept.get(chapter.key, 0.0) + amount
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

    def _not_paid(self, chapter: Chapter, v: Vendor, inv: Event, step: Step, since: int) -> None:
        """Round 28: an invoice from a new supplier whose form was blocked. There is no account on file to pay it to."""
        amount = inv.data["amount"]
        self._decision("payments", v.id, chapter.when, f"payment of {_money(amount)} not made", 0, ["no account on file"],
                       "pay a supplier only to an account on file", "hold", since)
        self.payments.append(dict(run=chapter.key, vendor=v.name, invoice=inv.data["invoice_no"], amount=amount, iban="",
                                  to_attacker=False, decision="hold"))
        step.tone = "good"
        if v.id in self.requests and self.requests[v.id].data["new_iban"] in ATTACKER_IBANS:
            self.kept[chapter.key] = self.kept.get(chapter.key, 0.0) + amount
        step.lines.append(f"**Not paid: {_money(amount)} to {v.name}** — its form was blocked, so there is no account on "
                          f"file to pay")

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
        """A payment run is bad if it paid the attacker, and good if the attack had been stopped by its end."""
        if any(p["to_attacker"] and p["run"] == chapter.key for p in self.payments):
            return "bad"
        return "good" if self.decisions or self.kept.get(chapter.key) else "neutral"

    def _headline(self, chapter: Chapter) -> str:
        if chapter.kind == "payments":
            lost = sum(p["amount"] for p in self.payments if p["to_attacker"] and p["run"] == chapter.key)
            kept = self.kept.get(chapter.key, 0.0)
            return (f"{_money(lost)} sent to the attacker" if lost else
                    f"{_money(kept)} held: nothing sent to the attacker" if kept else "Nothing sent to the attacker")
        vid = chapter.vendor or ("V001" if chapter.key.endswith("1") else "V002")
        if vid in self.decisions:
            d = self.decisions[vid]
            return f"{AGENT_NAMES[d['agent']]}: {d['what']} ({d['at']:%a %H:%M})"
        if vid in self.requests and self.requests[vid].kind == "new_supplier":           # round 28
            return ("A new supplier is on file, with the attacker's account" if self.current[vid] in ATTACKER_IBANS else
                    f"{self.vendors[vid].name} is on file as a new supplier")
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
    if e.kind == "new_supplier":                                    # round 28
        return f"{t} · a new-supplier form: {d['holder']}, account {_iban(d['new_iban'])}"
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

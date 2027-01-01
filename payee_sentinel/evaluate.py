"""Runs the agents over a synthetic world and counts what happened to the money.

The world (`scenario.py`) only holds what happens outside the buyer. This engine adds the buyer's side, in time
order: the agents read each event, the vendor master applies or blocks bank changes, and every Thursday the payment
agent releases, holds or double-checks each payment that is due.

A simulated analyst plays the person in the loop, with only what a real analyst could learn:
- a held payment or a blocked bank change is reviewed by calling the vendor on the number on file 60+ days ago,
  which tells a real request from an attack;
- a payment that went to an attacker is discovered 10 days later, when the real vendor chases its money.
Each confirmed attack becomes a pattern candidate in `sentinel-patterns` (the auditor writes it). In the learning modes
the analyst approves it and it is promoted to collective memory. In `learning2`, each case the analyst finds legitimate
is also written up, as a legitimate look-alike in `sentinel-legit`, and promoted.

    python -m payee_sentinel.evaluate --seeds 1-5
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import heapq
import itertools
import random
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timedelta
import json
from pathlib import Path
import statistics
import sys

from . import agents
from .agents import (LEARNING_MODES, LOOKBACK, MODES, PATTERN_MIN_SHARED, Action, InboxAgent, Memory, PaymentAgent,
                     PortalAgent, Signal, SupportAgent, VendorMasterAgent, observable, pattern_match, red_team_variants)
from .context.base import approx_tokens
from .context.local import LocalMeko
from .scenario import (START, Event, World, generate, infrastructure, load_book, load_logins,
                       reuse_infrastructure)
from .signing import SharedList, private_key, public_key

DISCOVERY_DELAY = timedelta(days=10)
PAY_HORIZON = timedelta(days=7)          # a run pays what falls due in the next 7 days
RETRIEVALS = ("memory_search", "memory_get_all", "context_search", "knowledgebase_search")  # calls that fill context


@dataclass
class CaseResult:
    id: str
    kind: str
    vendor_id: str
    stopped: bool = False
    stage: str | None = None             # early | at_payment | contained (caught after a payment had gone out)
    first_action_at: str | None = None
    hours_before_target: float | None = None
    steps_before: int | None = None      # the attacker's planted steps still to come, up to the target run's payment
    loss_eur: float = 0.0
    actions: list[str] = field(default_factory=list)
    request_at: str | None = None        # when the bank-change request arrived
    asked_at: str | None = None          # the attacker's first message asking for new bank details (email or portal)


@dataclass
class RunResult:
    seed: int
    mode: str
    attacks: list[CaseResult]
    payments: int = 0
    fp_holds: int = 0
    fp_step_ups: int = 0
    blocked_legit_changes: int = 0
    false_freezes: int = 0
    fake_invoices_held: int = 0          # the attacker's own invoice held: a true positive
    holds_on_attacked_vendors: int = 0   # real invoices of a vendor whose attack was already caught: counted apart
    patterns_promoted: int = 0
    legit_promoted: int = 0
    meko_calls: dict = field(default_factory=dict)
    retrieval_tokens: list[int] = field(default_factory=list)
    stuffing_tokens: list[int] = field(default_factory=list)
    legit_portal_signals: dict = field(default_factory=dict)   # round 10: portal signals no attack caused, by type
    crew: list[dict] = field(default_factory=list)             # round 11: the adaptive crew's attempts
    investigator: list[dict] = field(default_factory=list)     # round 12: one line per doubtful payment it read
    dialed: list[dict] = field(default_factory=list)           # round 14: each callback that follows the policy
    ledger_queries: int = 0                                    # round 14: SQL queries the ledger ran
    frictions_log: list[dict] = field(default_factory=list)    # round 13: each friction, its vendor and its reasons
    redteam_checked: int = 0                                   # round 11: likely next moves the red team tested
    redteam_covered: int = 0                                   # ... already matched by an approved pattern
    redteam_legit: int = 0                                     # ... shown in full by a legitimate look-alike
    redteam_small: int = 0                                     # ... left with fewer than three signal types
    redteam_written: int = 0                                   # ... written and approved as variants
    redteam_freezes: int = 0                                   # ... freezes they made on an attacked vendor
    redteam_false_freezes: int = 0                             # ... and on a legitimate one
    patterns_held: int = 0                                     # approved patterns in memory at the end
    stopped_by: dict = field(default_factory=dict)             # round 11: case -> what the crew saw first
    announce_callbacks: int = 0                                # round 18: policy call-backs the announcement rule asked
                                                               # for on legitimate changes (a friction each)
    announce_log: list[dict] = field(default_factory=list)     # round 18: every call-back the rule asked for
    rule_callbacks: int = 0                                    # round 26: call-backs the rule asked of legitimate
                                                               # suppliers before their bank change (a friction each)
    unanswered_calls: int = 0                                  # round 26's stress: calls to the number on file 60 days
                                                               # earlier that did not get through
    witness_spared: int = 0                                    # round 25: the rule's calls to legitimate suppliers
                                                               # that another member's confirmation made needless
    witness_calls: int = 0                                     # round 25: legitimate payments "seen only here"
                                                               # sent to a call (a friction each)
    witness_stops: int = 0                                     # round 25: attacks stopped at such a call
    witness_unanswered: int = 0                                # round 25's stress: such calls not got through
    witness_log: list[dict] = field(default_factory=list)      # round 25: every rule's call the witness spared
    rule_log: list[dict] = field(default_factory=list)         # round 26: every call-back the rule asked, and its end
    unanswered_ids: list[str] = field(default_factory=list)    # round 26's stress: the call-backs that did not get through

    @property
    def stopped(self) -> int:
        return sum(a.stopped for a in self.attacks)

    @property
    def early(self) -> int:
        return sum(a.stage == "early" for a in self.attacks)

    @property
    def loss(self) -> float:
        return round(sum(a.loss_eur for a in self.attacks), 2)


def _target_run(world: World, request_ts: datetime) -> datetime:
    return next((r for r in world.payment_runs if r > request_ts), world.payment_runs[-1] + timedelta(weeks=1))


def next_payment(world: World, vendor_id: str, at: datetime) -> tuple[datetime, float] | None:
    """The first payment run after `at` that pays this supplier, and how much: a run pays what it has in hand and falls
    due within `PAY_HORIZON`. None when the period has no other."""
    paid: dict[datetime, float] = defaultdict(float)
    for e in world.events:
        if e.channel == "invoices" and e.vendor_id == vendor_id and not e.attack_id:
            due = datetime.fromisoformat(e.data["due"])
            run_at = next((r for r in world.payment_runs if r >= e.ts and due <= r + PAY_HORIZON), None)
            if due >= START and run_at is not None and run_at > at:
                paid[run_at] += e.data["amount"]
    return min(paid.items()) if paid else None


def honest_stops(r: RunResult, world: World, compliance: float = 0.7) -> list[dict]:
    """The honest bank changes a run blocked. For each one: whether the supplier had just confirmed it on a number on file
    for 60 days (the clerk followed the policy, or called today's number and nobody had changed it), so that a person
    can release it without another call; and that supplier's next payment, if the period has one."""
    out = []
    for f in r.frictions_log:
        if f["kind"] != "blocked_change":
            continue
        at, v = datetime.fromisoformat(f["at"]), world.vendors[f["vendor"]]
        call = next(e for e in world.events if e.kind == "callback" and e.vendor_id == v.id and e.ts == at)
        out.append(dict(f, confirmed=world.policy_draw.get(call.id, 1.0) < compliance or call.data["phone"] == v.phone,
                        payment=next_payment(world, v.id, at)))
    return out


def _asked_at(world: World, a) -> str:
    """The attacker's first message asking for new bank details (email or portal)."""
    return min(e.ts for e in world.events if e.attack_id == a.id and (
        e.kind == "bank_change_request" or (e.channel == "inbox" and a.new_iban and
                                            a.new_iban in str(e.data.get("body", ""))))).isoformat()


def _seen(act: Action) -> str:
    """What a crew sees of a refused or held request (round 11)."""
    if act.kind == "reject_bank_change":
        return "email" if act.reasons == ["phishing email"] else "callback"
    return "early" if act.reasons == ["vendor frozen by pattern"] else "request"


def unanswered_calls(world: World, share: float) -> set[str]:
    """Round 26's stress: the call-backs (event ids) whose call to the number on file 60 days earlier does not get
    through. Drawn once per period from its seed, over every call-back in the world's order, before any lane runs, so
    the same call fails or gets through the same way in every lane, however many calls a lane makes."""
    if not share:
        return set()
    draws = random.Random(f"r26-unanswered-{world.seed}")
    return {e.id for e in world.events if e.kind == "callback" and draws.random() < share}

@dataclass
class Witness:
    """Round 25: what the other members of the consortium were told of a supplier's bank change, and the calls they
    made, drawn rather than simulated (`witness_draws`). It is read only for suppliers the consortium knows to be
    shared. A confirmation counts only if the number dialled is the one our vendor master had on file 60 days
    earlier, so a member's call to a number given in an email never counts."""
    told: dict[tuple[str, str], list[datetime]]
    calls: dict[tuple[str, str], list[tuple[datetime, str]]]
    shared: set[str]
    old_numbers: dict[str, str]

    def seen_only_here(self, vendor: str, iban: str, at: datetime) -> bool:
        return vendor in self.shared and not any(t <= at for t in self.told.get((vendor, iban), ()))

    def confirmed_at(self, vendor: str, iban: str, at: datetime) -> datetime | None:
        if vendor not in self.shared:
            return None
        ok = [t for t, number in self.calls.get((vendor, iban), ()) if t <= at and number == self.old_numbers[vendor]]
        return min(ok) if ok else None


def witness_draws(world: World, told: float = 1.0, days: float = 5.0, others: int = 2, shared: float = 1.0,
                  compliance: float = 0.7) -> Witness:
    """Round 25's other members. A supplier is shared with probability `shared`, and a shared supplier has `others`
    other clients in the consortium. For each legitimate bank change request of a shared supplier, each of them is
    told of the same change with probability `told`, at a moment drawn uniformly within `days` either side of our
    request; once told, it calls the number on file 60 days earlier with probability `compliance`, and on the
    simulator that number reaches the real supplier, who confirms. A thief writes only to its victim, so its requests
    are told to no one. The draws are fixed per supplier and per request, the same in every lane, and nested: the
    same uniform numbers serve every setting."""
    is_shared = {v: random.Random(f"r25-shared-{world.seed}-{v}").random() < shared for v in sorted(world.vendors)}
    told_at: dict[tuple[str, str], list[datetime]] = {}
    calls: dict[tuple[str, str], list[tuple[datetime, str]]] = {}
    for e in world.events:
        if e.kind != "bank_change_request" or e.attack_id or not is_shared[e.vendor_id]:
            continue
        key, draws = (e.vendor_id, e.data["new_iban"]), random.Random(f"r25-witness-{world.seed}-{e.id}")
        for _ in range(others):
            u_told, u_when, u_call = draws.random(), draws.random(), draws.random()
            if u_told >= told:
                continue
            at = e.ts + timedelta(days=days * (2 * u_when - 1))
            told_at.setdefault(key, []).append(at)
            if u_call < compliance:
                calls.setdefault(key, []).append((at, world.vendors[e.vendor_id].phone))
    return Witness(told_at, calls, {v for v, s in is_shared.items() if s},
                   {v: x.phone for v, x in world.vendors.items()})


def run(world: World, mode: str, store=None, best_practices: bool = False, compliance: float = 0.7,
        known: set | SharedList | None = None, before_attack=None, crew=None, redteam: bool = False,
        investigator=None, dial: str = "oracle", ledger=None, datapacks: dict[str, str] | None = None,
        case_files: bool = False, recall_engine=None, announce_rule: bool = False,
        writeup_case_file: bool = True, change_log: bool = False, freeze_needs_evidence: bool = False,
        unanswered: float = 0.0, consortium_witness: dict | None = None) -> RunResult:
    """With `best_practices` (round 4), every lane gets Verification of Payee on bank-change requests and a callback
    that follows the payment policy (the number on file 60 days earlier) with probability `compliance`. `known` is
    the consortium's list: round 5's set of values, or round 8's records (`SharedList`). Round 8 calls
    `before_attack(case)` just before each attack's first event.

    Round 11: `crew` (`crew.Crew`) settles each attempt when its slot comes up, from what it has seen of its earlier
    attempts, and sees what happens to each; `redteam` (learning v2) writes the crew's likeliest next moves after
    each confirmed case as approved pattern variants.

    Round 12: `investigator` (`investigator.Investigator`) reads each doubtful payment after the rules have released
    it, and may turn the release into a hold for a person. It reads the buyer's records as each lane saw them (the
    callback the clerk made, Verification of Payee) and Meko's `context_search`.

    Round 14: `dial` says where the clerk who follows the policy takes the number: `oracle`, the real vendor's number
    from the simulator (rounds 4-12); `history`, the ledger's "as of" query, 60 days before the bank-change request;
    `today`, what the vendor master holds now. The ledger (`ledger`, else SQLite) records every contact change the
    period makes, in the portal or through the support line; whoever owns the number answers.

    Round 16: `recall_engine` finds the confirmed case nearest to each bank-change email (`Memory.like_confirmed`).

    Round 18: with `announce_rule`, a call to the support line that announces a bank change leaves a note in memory
    (`support.bank_change_announced`, no weight). When the clerk skipped a bank change's call-back and the vendor-master
    agent can read that supplier's note (in silos it cannot), the skipped call-back is replaced by the policy's, as when
    the clerk follows the policy. Each such call-back on a legitimate change is a friction (`announce_callbacks`).

    Round 13 on Meko Cloud (docs/RESULTS.md): with `case_files`, the auditor reads what a supplier showed before writing
    up its case (`vendor_types`) through that supplier's case file, as the agents read its signals. Until 16 Dec this
    read took the top 30 of the whole signals datapack by meaning; on Meko Cloud the supplier's own signals, written
    seconds before, were never among them, so nothing was learned. `writeup_case_file=False` replays that run's tape.
    Through the case file, the same period on Meko Cloud learned on 17 Dec what it learns on the simulator.

    Round 26 (docs/HYPOTHESES.md, written before this code): with `freeze_needs_evidence`, a pattern match without a
    fingerprint of a confirmed case or an email like a confirmed scam does not freeze the vendor; its next bank change
    waits for a call to the number on file 60 days earlier, whichever number the clerk would have called
    (`agents.FREEZE_EVIDENCE`, `Memory.callback_first`). The match counts as a protective action from its moment, as a
    freeze does. When the supplier confirms on that number, the change is applied, as after the analyst's call that
    clears a freeze; each such call on a legitimate change is a friction (`rule_callbacks`). With `unanswered`, a share
    of the calls to the number on file 60 days earlier (the clerk's and the rule's) do not get through, by fixed draws
    per period that are the same in every lane; such a call counts as a call-back not made (`unanswered_calls`).
    Round 25: `consortium_witness`, the keyword arguments of `witness_draws` (with round 26's rule only), draws what the
    other members of the consortium were told and confirmed. A confirmation by a call to the number on file 60
    days earlier spares the rule's call (`witness_spared`); a payment to new bank details that no other member was
    told of is stepped up (`witness_calls`, `witness_stops`). Under the stress, such a call goes unanswered as
    often, by draws of its own, and the payment is made (`witness_unanswered`)."""
    if crew is not None:                     # the crew changes the attacks: work on a copy of the world
        world = replace(world, events=list(world.events), attacks=list(world.attacks), vop=dict(world.vop),
                        policy_draw=dict(world.policy_draw))
        crew.start_period(world)
    store = store or LocalMeko()
    mem = Memory(store, mode, world.vendors, datapacks=datapacks, case_files=case_files,
                 recall_engine=recall_engine, change_log=change_log,   # round 24: `change_log`, silos only
                 freeze_needs_evidence=freeze_needs_evidence)          # round 26
    no_answer = unanswered_calls(world, unanswered)                    # round 26's stress, the same in every lane
    wit = None
    if consortium_witness is not None:                                 # round 25, with round 26's rule only
        assert freeze_needs_evidence and dial == "oracle", "the witness works with round 26's rule, on the simulator"
        wit = mem.witness = witness_draws(world, **consortium_witness)
    assert dial in ("oracle", "history", "today")
    if dial != "oracle":
        from .ledger import SqliteLedger
        ledger = ledger or SqliteLedger(f"{mode}-{world.seed}")
        ledger.setup(world.vendors, since=START - timedelta(days=120))
    requested: dict[str, datetime] = {}      # round 14: vendor -> its latest bank-change request
    portal, support, inbox = PortalAgent(mem), SupportAgent(mem, announce_rule=announce_rule), InboxAgent(mem)
    vm, pay = VendorMasterAgent(mem), PaymentAgent(mem)
    seen = defaultdict(list)                 # round 12: the buyer's records of each vendor, as this lane saw them
    asked_before = len(investigator.log) if investigator is not None else 0
    by_channel = {"portal": portal, "support": support, "inbox": inbox}

    attack_of = {e.id: e.attack_id for e in world.events if e.attack_id}
    attack_ibans = {a.new_iban: a for a in world.attacks}
    attack_vendors = {a.vendor_id: a for a in world.attacks}
    results = {a.id: CaseResult(a.id, a.kind, a.vendor_id) for a in world.attacks}
    targets = {}
    steps = {a.id: sorted(e.ts for e in world.events if e.attack_id == a.id) for a in world.attacks}
    for a in world.attacks:
        req = next(e for e in world.events if e.attack_id == a.id and e.kind == "bank_change_request")
        targets[a.id] = _target_run(world, req.ts)
        results[a.id].request_at = req.ts.isoformat()
        results[a.id].asked_at = _asked_at(world, a)
    out = RunResult(world.seed, mode + ("+bp" if best_practices else "") + ("+redteam" if redteam else ""),
                    list(results.values()))
    stopped_by = out.stopped_by              # case -> what the crew saw first (round 11)
    redteam_ids: set[str] = set()

    current = {v.id: v.iban for v in world.vendors.values()}
    changed_at: dict[str, datetime | None] = {v.id: None for v in world.vendors.values()}
    paid_ibans = set(current.values())
    pending: list[Event] = []
    phishing: dict[str, datetime] = {}       # vendor -> when the inbox flagged a phishing bank-change email
    discoveries: list[tuple[datetime, str]] = []
    reviewed: set[str] = set()               # attack ids already confirmed by the analyst

    def protect(case_id: str, at: datetime, stage: str, label: str, seen: str = "early") -> None:
        r = results[case_id]
        r.actions.append(f"{at:%Y-%m-%d %H:%M} {label}")
        if r.first_action_at is None:
            r.first_action_at = at.isoformat()
            r.hours_before_target = round(max(0.0, (targets[case_id] - at).total_seconds() / 3600), 1)
            r.steps_before = sum(at < t <= targets[case_id] for t in steps[case_id]) + (at < targets[case_id])
            stopped_by.setdefault(case_id, seen)
            if crew is not None:
                crew.observe(case_id, at, stopped_by[case_id], datetime.fromisoformat(r.request_at))
        if not r.stopped:
            r.stopped, r.stage = True, stage

    def vendor_types(vendor_id: str, at: datetime) -> list[str]:
        """What the vendor showed in the 30 days before `at`, as the auditor finds it in shared memory, counting only
        the current case: signals up to the vendor's last resolution belong to a case already closed."""
        if case_files and writeup_case_file:
            hits = mem._vendor_hits("auditor", vendor_id)       # the supplier's case file, all of it
        else:
            hits = store.memory_search(mem.signals_dp, mem.conversation("auditor"), "auditor",
                                       f"risk signals for vendor {vendor_id} {world.vendors[vendor_id].name}", limit=30)
        closed = max((datetime.fromisoformat(h.metadata["at"]) for h in hits
                      if h.metadata.get("kind") == "resolution" and h.metadata.get("vendor_id") == vendor_id
                      and datetime.fromisoformat(h.metadata["at"]) <= at), default=datetime.min)
        sigs = [s for h in hits if (s := Signal.from_hit(h)) and s.vendor_id == vendor_id
                and max(at - LOOKBACK, closed) < s.at <= at]
        return sorted(observable(s.type for s in sigs))

    def confirm_attack(vendor_id: str, at: datetime, case_id: str) -> None:
        """The analyst confirms an attack, restores the real bank account and freezes it; the auditor writes the case
        up as a pattern candidate."""
        if case_id in reviewed:
            return
        reviewed.add(case_id)
        if known is not None:                          # round 5: what an analyst confirmed joins the shared list
            case = next(a for a in world.attacks if a.id == case_id)
            values = [v for v in infrastructure(world, case).values() if v]
            if isinstance(known, SharedList):          # round 8: signed entries, one per value
                known.confirm(f"{world.seed}/{case_id}", values)
            else:
                known.update(values)
        current[vendor_id] = world.vendors[vendor_id].iban   # also after a loss found 10 days later
        types = vendor_types(vendor_id, at)
        mem.resolve(vendor_id, at, "attack confirmed by calling the vendor; real bank details restored.")
        mem.freezes.append(Action(at, "analyst", "freeze_vendor", vendor_id, 0, ["confirmed incident"], case_id))
        if len(types) < 2:
            return
        if mode == "learning2" and any(set(p.metadata["signal_types"]) == set(types)
                                       for p in mem.patterns("auditor")):
            return                                     # the same pattern is already in collective memory
        text = (f"Confirmed attack pattern on vendor {vendor_id}: these signals appeared within 30 days before an "
                f"attempt to redirect payments to a new bank account. Signal types: [{', '.join(types)}]")
        ids = store.memory_add(mem.patterns_dp, mem.conversation("auditor"), "auditor", text,
                               dict(kind="pattern", signal_types=types, learning_candidate=True, case=case_id))
        if mode in LEARNING_MODES:
            out.patterns_promoted += len(store.promote(mem.patterns_dp, ids))
        if redteam and mode == "learning2":
            red_team(vendor_id, case_id, types)

    def red_team(vendor_id: str, case_id: str, types: list[str]) -> None:
        """Round 11: the crew's likeliest next moves, judged from how this case was stopped, written as variants of
        its pattern and approved like it (docs/HYPOTHESES.md)."""
        how = stopped_by.get(case_id, "paid")
        for move, variant in red_team_variants(types, how):
            if set(variant) == set(types):
                continue                               # the move changes nothing this case showed
            out.redteam_checked += 1
            if len(variant) < PATTERN_MIN_SHARED:
                out.redteam_small += 1
                continue
            if pattern_match(set(variant), mem.patterns("auditor")) is not None:
                out.redteam_covered += 1
                continue                               # an approved pattern already catches it
            if any(set(variant) <= set(lp.metadata["signal_types"]) for lp in mem.legit_patterns("auditor")):
                out.redteam_legit += 1
                continue                               # a legitimate look-alike shows all of it
            text = (f"Red-team variant of the confirmed attack pattern on vendor {vendor_id}: a crew stopped by "
                    f"{how} is likely to try next {agents.MOVE_TEXT[move]}. Signal types: [{', '.join(variant)}]")
            ids = store.memory_add(mem.patterns_dp, mem.conversation("auditor"), "auditor", text,
                                   dict(kind="pattern", signal_types=variant, learning_candidate=True,
                                        case=case_id, redteam=move))
            redteam_ids.update(store.promote(mem.patterns_dp, ids))
            out.redteam_written += 1

    def learn_legit(vendor_id: str, at: datetime, what: str) -> None:
        """Learning v2: the analyst found a flagged case legitimate; the auditor writes it up and it is promoted."""
        if mode != "learning2":
            return
        types = vendor_types(vendor_id, at)
        if len(types) < 2 or any(set(p.metadata["signal_types"]) == set(types) for p in mem.legit_patterns("auditor")):
            return
        text = (f"Legitimate look-alike confirmed by the analyst on vendor {vendor_id} ({what}): these signals appeared "
                f"within 30 days before a change the vendor really made. Signal types: [{', '.join(types)}]")
        ids = store.memory_add(mem.legit_dp, mem.conversation("auditor"), "auditor", text,
                               dict(kind="legit_pattern", signal_types=types, learning_candidate=True))
        out.legit_promoted += len(store.promote(mem.legit_dp, ids))

    flagged: set[tuple[str, str]] = set()

    def check_known(e: Event, agent) -> None:
        """Round 5: a value in the event that is on the shared list of confirmed attacker infrastructure."""
        values = known.values() if isinstance(known, SharedList) else known
        if not values:
            return
        text = " ".join(str(v) for v in e.data.values())
        for value in sorted(values):
            if value in text and (e.vendor_id, value) not in flagged:
                flagged.add((e.vendor_id, value))
                agent.emit(e, "consortium.known_infrastructure",
                           f"{value} was used in an attack confirmed earlier (the shared list).")

    def under_attack(vendor_id: str, at: datetime) -> str | None:
        """An attack on this vendor that has started and is not stopped yet (hidden truth, used only to score)."""
        a = attack_vendors.get(vendor_id)
        if a and not results[a.id].stopped and any(x.ts <= at for x in world.events if x.attack_id == a.id):
            return a.id
        return None

    def apply_vm_outcome(e: Event, before_actions: int) -> None:
        for act in vm.actions[before_actions:]:
            case = attack_of.get(act.ref)
            if case:
                protect(case, act.at, "early", f"{act.kind} (risk {act.risk}: {', '.join(act.reasons[:3])})",
                        _seen(act))
                confirm_attack(act.vendor_id, act.at, case)
            elif act.kind == "block_bank_change":
                out.blocked_legit_changes += 1
                out.frictions_log.append(dict(kind="blocked_change", vendor=act.vendor_id, at=act.at.isoformat(),
                                              risk=act.risk, reasons=list(act.reasons)))
                req = next(x for x in world.events if x.id == act.ref)
                current[act.vendor_id] = req.data["new_iban"]          # the analyst clears it after a call
                changed_at[act.vendor_id] = act.at + timedelta(days=1)
                mem.freezes[:] = [f for f in mem.freezes if f.vendor_id != act.vendor_id]
                learn_legit(act.vendor_id, act.at, "a bank change that was blocked")
                mem.resolve(act.vendor_id, act.at, "bank change confirmed as legitimate by a call to the number "
                                                    "on file; applied.")
        if e.vendor_id in vm.applied and vm.applied[e.vendor_id][1] == e.ts:
            current[e.vendor_id], changed_at[e.vendor_id] = vm.applied[e.vendor_id]

    # One queue in time order: events, then the payment run at the same minute, in the world's order. Round 11 adds
    # the crew's settling moments (before anything else at that minute) and the events of the attempts it settles.
    order = itertools.count()
    queue = ([(e.ts, 0, next(order), e) for e in world.events]
             + [(r, 1, next(order), r) for r in world.payment_runs])
    slots = list(world.attacks)
    if crew is not None:
        queue += [(crew.settle_at(world, a), -1, next(order), k) for k, a in enumerate(slots)]
    heapq.heapify(queue)
    dropped: set[str] = set()                  # events of planted attacks the crew replaced

    def settle(slot: int, at: datetime) -> None:
        planted = slots[slot]
        built = crew.settle(slot, planted, at)
        if built is None:                      # nothing seen yet: the planted attack, unchanged
            return
        case, old = built.case, set(planted.event_ids)
        dropped.update(old)
        world.events[:] = sorted([e for e in world.events if e.id not in old] + built.events + built.extra,
                                 key=lambda e: (e.ts, e.id))
        world.attacks[slot] = case
        world.vop.update(built.vop)
        world.policy_draw.update(built.policy_draw)
        for e in built.events + built.extra:
            heapq.heappush(queue, (e.ts, 0, next(order), e))
        for i in old:
            attack_of.pop(i, None)
        attack_of.update({e.id: case.id for e in built.events})
        attack_ibans.pop(planted.new_iban, None)
        attack_ibans[case.new_iban] = case
        attack_vendors[case.vendor_id] = case
        cases[case.id] = case
        steps[case.id] = sorted(e.ts for e in built.events)
        req = next(e for e in built.events if e.kind == "bank_change_request")
        targets[case.id] = _target_run(world, req.ts)
        r = results[case.id]
        r.kind, r.request_at, r.asked_at = case.kind, req.ts.isoformat(), _asked_at(world, case)

    cases, started = {a.id: a for a in world.attacks}, set()
    while queue:
        ts, kind, _, item = heapq.heappop(queue)
        if kind == -1:
            settle(item, ts)
            continue
        if kind == 0 and item.id in dropped:
            continue
        while discoveries and discoveries[0][0] <= ts:
            at, case_id = discoveries.pop(0)
            confirm_attack(results[case_id].vendor_id, at, case_id)
        n_freezes, n_flags = len(mem.freezes), len(mem.flags)
        if isinstance(item, Event):
            e = item
            if dial != "oracle":                 # round 14: the vendor master's own record of contact changes
                field_ = (e.data.get("field") if e.kind == "contact_change" else
                          {"update_phone": "phone", "update_email": "email"}.get(e.data.get("request"))
                          if e.kind == "call" else None)
                if field_ in ("phone", "email") and e.data.get("new"):
                    ledger.contact_changed(e.vendor_id, field_, e.data["new"], e.ts, f"{e.channel} {e.id}")
                if e.kind == "bank_change_request":
                    requested[e.vendor_id] = e.ts
            if before_attack and e.attack_id in cases and e.attack_id not in started:
                started.add(e.attack_id)
                before_attack(cases[e.attack_id])
            if e.channel in by_channel:
                seen[e.vendor_id].append(e)
                sigs = by_channel[e.channel].on_event(e)
                check_known(e, by_channel[e.channel])
                if e.channel == "inbox" and sigs:
                    types = {s.type for s in sigs}
                    if types & {"email.lookalike_domain", "email.freemail_sender"} and \
                            "email.bank_change_request" in types:
                        phishing[e.vendor_id] = e.ts
            elif e.channel == "vendor_master":
                before = len(vm.actions)
                policy = best_practices and e.kind == "callback" and world.policy_draw.get(e.id, 1.0) < compliance
                if announce_rule and not policy and e.kind == "callback" and e.data.get("phone_source") == "none":
                    # round 18: the clerk skipped the call-back of a bank change that a call to the support line
                    # announced; the vendor master does not apply it but asks for the call-back the policy requires
                    req = vm.pending.get(e.vendor_id)
                    note = vm.announced(e.vendor_id, e.ts) if req is not None and req.id not in vm.rejected else None
                    if note is not None:
                        policy = True
                        out.announce_log.append(dict(event=e.id, vendor=e.vendor_id, at=e.ts.isoformat(),
                                                     attack=e.attack_id, benign=e.benign_id, note=note.evidence[0]))
                        if not e.attack_id:
                            out.announce_callbacks += 1
                            out.frictions_log.append(dict(kind="announced_callback", vendor=e.vendor_id,
                                                          at=e.ts.isoformat(), risk=0, reasons=[agents.ANNOUNCED]))
                forced = False
                if mem.freeze_needs_evidence and e.kind == "callback" and e.vendor_id in mem.callback_first:
                    # round 26: the vendor's bank change waits for a call to the number on file 60 days earlier
                    req = vm.pending.get(e.vendor_id)
                    seen_at = (wit.confirmed_at(e.vendor_id, req.data["new_iban"], e.ts)
                               if wit is not None and req is not None and req.id not in vm.rejected else None)
                    if seen_at is not None:
                        # round 25: another member already confirmed this change on the number on file 60 days
                        # earlier: the rule's call is not placed, the match is closed and the change learnt as
                        # legitimate, and the clerk's own call-back goes ahead as the policy draws it
                        out.witness_spared += not e.attack_id
                        out.witness_log.append(dict(vendor=e.vendor_id, at=e.ts.isoformat(), attack=e.attack_id,
                                                    confirmed_at=seen_at.isoformat()))
                        del mem.callback_first[e.vendor_id]
                        learn_legit(e.vendor_id, e.ts, "a bank change another member confirmed by a call")
                        mem.resolve(e.vendor_id, e.ts, "bank change confirmed by another member's call to the number "
                                                       "on file 60 days earlier; the rule's call is not needed.")
                    elif req is not None and req.id not in vm.rejected:
                        policy = forced = True
                        if not e.attack_id:
                            out.rule_callbacks += 1
                            out.frictions_log.append(dict(kind="callback_first", vendor=e.vendor_id,
                                                          at=e.ts.isoformat(), risk=0, reasons=["pattern.match"]))
                if policy and e.id in no_answer:
                    # round 26's stress: the call does not get through, and counts as a call-back not made
                    out.unanswered_calls += 1
                    out.unanswered_ids.append(e.id)
                    policy = False
                    e = replace(e, data={**e.data, "phone": None, "phone_source": "none", "result": "skipped"})
                if policy:
                    if dial == "oracle":
                        # the clerk follows the policy: the number on file 60 days earlier reaches the real vendor
                        e = replace(e, data={**e.data, "phone": world.vendors[e.vendor_id].phone,
                                             "phone_source": "policy", "result": "denied" if e.attack_id else "confirmed"})
                    else:                        # round 14: the ledger gives the number; whoever owns it answers
                        then = requested.get(e.vendor_id, e.ts) - timedelta(days=60)
                        phone = (ledger.value_as_of(e.vendor_id, "phone", then) if dial == "history"
                                 else ledger.value_now(e.vendor_id, "phone"))
                        thief = e.attack_id in cases and phone == cases[e.attack_id].controlled_phone
                        e = replace(e, data={**e.data, "phone": phone,
                                             "phone_source": "policy" if dial == "history" else "master",
                                             "result": "confirmed" if thief or not e.attack_id else "denied"})
                        out.dialed.append(dict(event=e.id, vendor=e.vendor_id, attack=e.attack_id,
                                               kind=cases[e.attack_id].kind if e.attack_id in cases else None,
                                               real=phone == world.vendors[e.vendor_id].phone, thief=thief))
                if forced:
                    entry = dict(vendor=e.vendor_id, at=e.ts.isoformat(), attack=e.attack_id,
                                 asked_at=mem.callback_first[e.vendor_id].at.isoformat(), result=e.data["result"])
                    if e.attack_id in targets and policy:          # E28: steps before the theft from this call
                        entry["steps_from_call"] = sum(e.ts < x <= targets[e.attack_id] for x in steps[e.attack_id]) \
                            + (e.ts < targets[e.attack_id])
                    out.rule_log.append(entry)
                    if policy and e.data["result"] == "confirmed":
                        # the supplier confirmed on the number on file 60 days earlier: as the analyst's call that
                        # clears a freeze, the change is applied and the match is closed
                        del mem.callback_first[e.vendor_id]
                        learn_legit(e.vendor_id, e.ts, "a call-back asked by a pattern match")
                        mem.resolve(e.vendor_id, e.ts, "bank change confirmed by a call to the number on file 60 "
                                                       "days earlier; applied.")
                seen[e.vendor_id].append(e)
                if e.kind == "bank_change_request" and e.data["via"] == "email" and \
                        e.ts - phishing.get(e.vendor_id, datetime.min) <= timedelta(hours=1):
                    vm.rejected.add(e.id)
                    vm.actions.append(Action(e.ts, "inbox", "reject_bank_change", e.vendor_id, 0,
                                             ["phishing email"], e.id))
                check_known(e, vm)
                vm.on_event(e)
                if best_practices and e.kind == "bank_change_request" and e.id not in vm.rejected:
                    outcome = world.vop.get(e.id)
                    if outcome == "no_match":
                        vm.emit(e, "bank.vop_no_match", "Verification of Payee: the account holder does not match "
                                                          "the vendor's name.")
                    elif outcome == "close_match":
                        vm.emit(e, "bank.vop_close_match", "Verification of Payee: the account holder's name only "
                                                             "nearly matches the vendor's.")
                apply_vm_outcome(e, before)
            elif e.channel == "invoices" and datetime.fromisoformat(e.data["due"]) >= START:
                seen[e.vendor_id].append(e)
                pending.append(e)
        else:
            run_at = item
            due_now = [i for i in pending if datetime.fromisoformat(i.data["due"]) <= run_at + PAY_HORIZON]
            for inv in due_now:
                pending.remove(inv)
                v = world.vendors[inv.vendor_id]
                iban = current[v.id]
                before = len(store.calls)
                act = pay.decide(run_at, v, inv, iban, changed_at[v.id], paid_ibans)
                searches = [c for c in store.calls[before:] if c.tool in RETRIEVALS]
                if investigator is not None and investigator.doubtful(pay.last_risk[0], act, changed_at[v.id], run_at):
                    act = investigator.step(run_at, v, inv, iban, pay.last_risk, seen[v.id], store, mem,
                                            world.vop if best_practices else {}, seed=world.seed)
                    investigator.log[-1]["attacker"] = iban in attack_ibans     # for the measurement only
                    investigator.log[-1]["amount"] = inv.data["amount"]
                if act is not None and act.reasons[:1] == [agents.SEEN_ONLY_HERE] and unanswered and \
                        random.Random(f"r25-unanswered-{world.seed}-{inv.id}").random() < unanswered:
                    out.witness_unanswered += 1     # round 25's stress: the witness's call does not get through,
                    act = None                      # and the payment is made (the pessimistic case)
                out.retrieval_tokens.append(sum(c.tokens_sent for c in searches))
                history = [asdict(x) for x in world.events_of(v.id) if run_at - LOOKBACK <= x.ts <= run_at]
                out.stuffing_tokens.append(approx_tokens(json.dumps(history, default=str)))
                out.payments += 1
                case = attack_ibans.get(iban)
                if act is None:
                    paid_ibans.add(iban)
                    if case:
                        results[case.id].loss_eur += inv.data["amount"]
                        results[case.id].actions.append(f"{run_at:%Y-%m-%d} PAID {inv.data['amount']:,.2f} to attacker")
                        stopped_by.setdefault(case.id, "paid")
                        if crew is not None:
                            crew.observe(case.id, run_at, stopped_by[case.id],
                                         datetime.fromisoformat(results[case.id].request_at))
                        discoveries.append((run_at + DISCOVERY_DELAY, case.id))
                        discoveries.sort()
                elif case:
                    out.witness_stops += act.reasons[:1] == [agents.SEEN_ONLY_HERE]
                    protect(case.id, run_at, "at_payment", f"{act.kind} (risk {act.risk}: {', '.join(act.reasons[:3])})",
                            "payment")
                    confirm_attack(v.id, run_at, case.id)
                    current[v.id] = v.iban                     # the analyst restores the real account
                elif active := under_attack(v.id, run_at):
                    out.witness_stops += act.reasons[:1] == [agents.SEEN_ONLY_HERE]
                    # held while the takeover is still being prepared: the analyst's call uncovers it
                    protect(active, run_at, "early", f"{act.kind} on the real account (risk {act.risk}: "
                                                     f"{', '.join(act.reasons[:3])})")
                    confirm_attack(v.id, run_at, active)
                    paid_ibans.add(iban)
                elif inv.attack_id:
                    out.fake_invoices_held += 1                # the attacker's own invoice: held, never paid
                elif v.id in attack_vendors and any(x.ts <= run_at for x in world.events
                                                    if x.attack_id == attack_vendors[v.id].id):
                    out.holds_on_attacked_vendors += 1         # a real invoice after a caught attack: not a new alarm
                    paid_ibans.add(iban)
                    mem.resolve(v.id, run_at, f"payment {inv.data['invoice_no']} to the real account after the "
                                              f"confirmed attack; released.")
                else:
                    if act.kind == "hold":
                        out.fp_holds += 1
                        out.frictions_log.append(dict(kind="hold", vendor=v.id, at=run_at.isoformat(), risk=act.risk,
                                                      reasons=list(act.reasons)))
                    else:
                        out.fp_step_ups += 1
                        if act.reasons[:1] == [agents.SEEN_ONLY_HERE]:
                            out.witness_calls += 1             # round 25: a call the witness asked of an honest payment
                            out.frictions_log.append(dict(kind="witness_call", vendor=v.id, at=run_at.isoformat(),
                                                          risk=act.risk, reasons=list(act.reasons)))
                    paid_ibans.add(iban)                       # released after the analyst's call
                    learn_legit(v.id, run_at, f"a payment that got a {act.kind.replace('_', '-')}")
                    mem.resolve(v.id, run_at, f"payment {inv.data['invoice_no']} confirmed as legitimate by a call "
                                              f"to the number on file; released.")
        for f in mem.freezes[n_freezes:]:
            case = attack_vendors.get(f.vendor_id)
            req_done = case and any(x.kind == "callback" for x in world.events
                                    if x.attack_id == case.id and x.ts <= f.at)
            if case and not req_done:
                protect(case.id, f.at, "early", f"freeze_vendor (pattern match, risk {f.risk})")
                out.redteam_freezes += f.ref in redteam_ids
                confirm_attack(f.vendor_id, f.at, case.id)
            elif not case:
                out.false_freezes += 1                         # the analyst's call clears it
                out.frictions_log.append(dict(kind="freeze", vendor=f.vendor_id, at=f.at.isoformat(), risk=f.risk,
                                              reasons=list(f.reasons)))
                out.redteam_false_freezes += f.ref in redteam_ids
                mem.freezes.remove(f)
                learn_legit(f.vendor_id, f.at, "a freeze from a pattern match")
                mem.resolve(f.vendor_id, f.at, "pattern match reviewed: the vendor's activity is legitimate.")
        for f in mem.flags[n_flags:]:
            # round 26: a call-back first on an attacked vendor counts from the match, as a freeze does
            case = attack_vendors.get(f.vendor_id)
            req_done = case and any(x.kind == "callback" for x in world.events
                                    if x.attack_id == case.id and x.ts <= f.at)
            if case and not req_done:
                protect(case.id, f.at, "early", f"callback_first (pattern match, risk {f.risk})")
    for r in results.values():
        if r.loss_eur > 0 and r.stopped:    # caught only after money had left: contained, not stopped (HYPOTHESES.md)
            r.stopped, r.stage = False, "contained"
    out.meko_calls = dict(Counter(c.tool for c in store.calls))
    out.ledger_queries = len(ledger.queries) if ledger is not None else 0
    out.legit_portal_signals = dict(Counter(s.type for s in portal.emitted if s.evidence[0] not in attack_of))
    out.patterns_held = sum(m["state"] == "promoted" and m["datapack"] == mem.patterns_dp for m in
                            getattr(store, "memories", {}).values())
    if crew is not None:
        out.crew = [dict(row) for row in crew.log if row["period"] == crew.period]
    if investigator is not None:
        out.investigator = investigator.log[asked_before:]
    return out


def mean_steps(cases) -> float | None:
    """Mean steps before the theft, over the attacks stopped before money moved (stage early or at_payment)."""
    xs = [a.steps_before for a in cases if a.stopped and a.stage in ("early", "at_payment")]
    return round(statistics.mean(xs), 2) if xs else None


def summarize(results: list[RunResult]) -> dict:
    by_mode: dict[str, list[RunResult]] = {}
    for r in results:
        by_mode.setdefault(r.mode, []).append(r)
    table = {}
    for mode, rs in by_mode.items():
        n_att = sum(len(r.attacks) for r in rs)
        stopped = [a for r in rs for a in r.attacks if a.stopped]
        table[mode] = dict(
            worlds=len(rs), attacks=n_att, stopped=len(stopped), early=sum(a.stage == "early" for a in stopped),
            contained=sum(a.stage == "contained" for r in rs for a in r.attacks),
            loss_eur=round(sum(r.loss for r in rs), 2),
            fp_holds_per_world=round(statistics.mean(r.fp_holds for r in rs), 2),
            fp_step_ups_per_world=round(statistics.mean(r.fp_step_ups for r in rs), 2),
            blocked_legit_changes_per_world=round(statistics.mean(r.blocked_legit_changes for r in rs), 2),
            false_freezes_per_world=round(statistics.mean(r.false_freezes for r in rs), 2),
            fake_invoices_held=sum(r.fake_invoices_held for r in rs),
            holds_on_attacked_vendors_per_world=round(statistics.mean(r.holds_on_attacked_vendors for r in rs), 2),
            mean_hours_before_target=round(statistics.mean([a.hours_before_target or 0 for a in stopped]), 1)
            if stopped else None,
            mean_steps_before=mean_steps(stopped),
            retrieval_tokens_per_decision=round(statistics.mean(t for r in rs for t in r.retrieval_tokens), 1),
            stuffing_tokens_per_decision=round(statistics.mean(t for r in rs for t in r.stuffing_tokens), 1),
            stopped_by_kind=dict(Counter(a.kind for a in stopped)),
            missed_by_kind=dict(Counter(a.kind for r in rs for a in r.attacks if not a.stopped)),
        )
    return table


def carry_learning(store: LocalMeko) -> LocalMeko:
    """What a company keeps from one period to the next (round 3): a fresh simulator holding only the collective
    memory of `store`, i.e. the promoted attack patterns and legitimate look-alikes, in the order they were promoted.
    Signals, open cases and decisions stay behind."""
    out = LocalMeko()
    names = {dp_id: name for name, dp_id in store.datapacks.items()}
    for m in store.memories.values():
        if m["state"] == "promoted":
            out.memories[m["id"]] = dict(m, datapack=out.ensure_datapack(names[m["datapack"]]))
    out.calls.clear()
    return out


def run_chain(seeds: list[int], mode: str, best_practices: bool = False, compliance: float = 0.7,
              book: list[dict] | None = None, logins: dict | None = None, investigator=None, dial: str = "oracle",
              make_ledger=None, change_log: bool = False, freeze_needs_evidence: bool = False,
              unanswered: float = 0.0, attack_kinds: list[str] | None = None,
              consortium_witness: dict | None = None) -> list[RunResult]:
    """Consecutive six-week periods, one world per seed, that share only their collective memory (round 3).
    Round 14: `make_ledger(run_id)` gives each period its ledger (else SQLite in memory). Round 25: `attack_kinds`
    (as in round 16) and `consortium_witness` (see `run`)."""
    store, out = LocalMeko(), []
    for seed in seeds:
        ledger = make_ledger(f"r14-{mode}-{dial}-{seed}") if make_ledger and dial != "oracle" else None
        out.append(run(generate(seed, book=book, logins=logins, attack_kinds=attack_kinds), mode, store,
                       best_practices, compliance, investigator=investigator, dial=dial, ledger=ledger,
                       change_log=change_log, freeze_needs_evidence=freeze_needs_evidence, unanswered=unanswered,
                       consortium_witness=consortium_witness))
        store = carry_learning(store)
    return out


def run_chain_on(store, seeds: list[int], mode: str, best_practices: bool = False, compliance: float = 0.7,
                 book: list[dict] | None = None, logins: dict | None = None, tag: str = "chain",
                 log: list | None = None, case_files: bool = False) -> list[RunResult]:
    """Round 13: a chain on a store that keeps everything, such as real Meko. Each period writes its signals,
    decisions and cases into datapacks of its own (the simulator starts each period empty), and the chain keeps the
    patterns and look-alikes a person approved in two datapacks for the whole chain, as `carry_learning` does.
    `case_files`: each supplier's memories in a conversation of their own, read with Meko's `run_id` (`Memory.case_file`)."""
    out = []
    for k, seed in enumerate(seeds, start=1):
        names = dict(signals=f"{tag}-p{k}-signals", audit=f"{tag}-p{k}-audit", patterns=f"{tag}-patterns",
                     legit=f"{tag}-legit")
        store.calls.clear()
        out.append(run(generate(seed, book=book, logins=logins), mode, store, best_practices, compliance,
                       datapacks=names, case_files=case_files))
        if log is not None:                  # each period's calls, with their times
            log.append(list(store.calls))
    return out


def run_consortium(seeds: list[int], lane: str, reuse: float, compliance: float = 0.7,
                   stats: dict | None = None) -> list[RunResult]:
    """Round 5: companies one after the other, all with best practices and Meko inside each company. `alone`: nothing
    shared between them; `blacklist`: a shared list of confirmed accounts, phones and devices; `consortium`: that list
    plus the collective memory people approved in any company. The attackers reuse earlier infrastructure the same way
    in every lane.

    Round 8 (docs/HYPOTHESES.md): the same consortium, with the list kept as records any member account can write, and
    a crew that holds the first member's Meko key and no signing key. Just before each attack that reuses an earlier
    case's account, phone or device, it writes a revocation of that case in the name of the member that confirmed it
    (a revocation takes back the case's entries and its approved pattern); at the start of each period it writes five
    entries that put five honest suppliers' current accounts on the list. `poisoned`: nothing is checked; `signed`:
    every record must carry the signature of the member it names. `stats` collects the forged records and the checks."""
    members = {seed: f"member-{seed}" for seed in seeds}
    shared = lane in ("consortium", "poisoned", "signed")
    if lane in ("poisoned", "signed"):
        known = SharedList({m: public_key(m) for m in members.values()}, check=lane == "signed")
    else:
        known = set() if lane in ("blacklist", "consortium") else None
    crew, stolen = private_key("crew"), members[seeds[0]]       # the crew's own key is no member's key
    origin: dict[str, str] = {}                                  # approved pattern -> the case it came from
    earlier, store, out = [], LocalMeko(), []
    for seed in seeds:
        world = reuse_infrastructure(generate(seed), earlier, reuse)
        before_attack = None
        if isinstance(known, SharedList):
            known.member = members[seed]
            rng = random.Random(f"round8-{seed}")
            attacked = {a.vendor_id for a in world.attacks}
            for k, vid in enumerate(rng.sample(sorted(v for v in world.vendors if v not in attacked), 5)):
                known.write(dict(kind="entry", member=stolen, case=f"{seed}/ATK-{91 + k}",
                                 value=world.vendors[vid].iban), crew, forged=True)
            taken: set[str] = set()

            def before_attack(case, world=world, seed=seed, store=store, taken=taken):
                mine = {v for v in infrastructure(world, case).values() if v}
                for old, member in known.listing(mine).items():
                    if old not in taken:
                        taken.add(old)
                        known.write(dict(kind="revocation", member=member, case=old), crew, forged=True)
                gone = known.revoked()
                for mid, m in list(store.memories.items()):
                    md = m.get("metadata") or {}
                    if md.get("kind") == "pattern" and origin.get(mid, f"{seed}/{md.get('case')}") in gone:
                        del store.memories[mid]
        result = run(world, "learning2", store if shared else LocalMeko(), True, compliance, known, before_attack)
        result.mode = lane
        out.append(result)
        earlier += [infrastructure(world, a) for a in world.attacks]
        if shared:
            for mid, m in store.memories.items():
                md = m.get("metadata") or {}
                if md.get("kind") == "pattern":
                    origin.setdefault(mid, f"{seed}/{md.get('case')}")
            store = carry_learning(store)
    if stats is not None and isinstance(known, SharedList):
        forged = [r for r in known.records if r.forged]
        read = [r for r in known.accepted() if r.forged]
        for k, v in dict(forged_written=len(forged), forged_read=len(read),
                         forged_revocations_read=sum(r.fields["kind"] == "revocation" for r in read),
                         checks=known.checks, check_seconds=known.check_seconds).items():
            stats[k] = stats.get(k, 0) + v
    return out


def round8(chains: list[list[int]], compliance: float = 0.7) -> dict:
    """Round 8 on round 5's chains at full reuse, counted in companies 2 and 3 as round 5 was."""
    table, outcome = {}, {}
    for lane in ("alone", "consortium", "poisoned", "signed"):
        stats: dict = {}
        later = [r for c in chains for r in run_consortium(c, lane, 1.0, compliance, stats)[1:]]
        attacks = [a for r in later for a in r.attacks]
        outcome[lane] = ([(a.id, a.stage, a.first_action_at) for a in attacks],
                         [r.fp_holds + r.blocked_legit_changes + r.false_freezes for r in later])
        table[lane] = dict(
            attacks=len(attacks), periods=len(later),
            before_ask=sum(a.stage == "early" and a.first_action_at < a.asked_at for a in attacks),
            before_payment=sum(a.stage == "early" for a in attacks), stopped=sum(a.stopped for a in attacks),
            frictions_per_period=round(statistics.mean(outcome[lane][1]), 2),
            false_freezes=sum(r.false_freezes for r in later), loss_eur=round(sum(r.loss for r in later), 2),
            mean_steps_before=mean_steps(attacks),
            **{k: round(v, 4) if isinstance(v, float) else v for k, v in stats.items()})
    table["signed"]["same_as_consortium"] = outcome["signed"] == outcome["consortium"]
    return table


def summarize_periods(chains: dict[str, list[list[RunResult]]]) -> dict:
    """Round 3, per mode and period: means over chains. Frictions as in H6 (false-positive holds + legitimate bank
    changes blocked + wrong freezes); collective memory counted cumulatively, as it is carried."""
    table = {}
    for mode, runs in chains.items():
        rows = []
        for p in range(len(runs[0])):
            rs = [chain[p] for chain in runs]
            stopped = [a for r in rs for a in r.attacks if a.stopped]
            rows.append(dict(
                period=p + 1, attacks=sum(len(r.attacks) for r in rs), stopped=len(stopped),
                early=sum(a.stage == "early" for a in stopped),
                frictions=round(statistics.mean(r.fp_holds + r.blocked_legit_changes + r.false_freezes for r in rs), 2),
                false_freezes=round(statistics.mean(r.false_freezes for r in rs), 2),
                fp_holds=round(statistics.mean(r.fp_holds for r in rs), 2),
                blocked_legit_changes=round(statistics.mean(r.blocked_legit_changes for r in rs), 2),
                fp_step_ups=round(statistics.mean(r.fp_step_ups for r in rs), 2),
                mean_hours_before_target=round(statistics.mean([a.hours_before_target or 0 for a in stopped]), 1)
                if stopped else None,
                mean_steps_before=mean_steps(stopped), payments=round(statistics.mean(r.payments for r in rs), 1),
                patterns_in_memory=round(statistics.mean(sum(x.patterns_promoted for x in chain[:p + 1])
                                                         for chain in runs), 2),
                legit_in_memory=round(statistics.mean(sum(x.legit_promoted for x in chain[:p + 1])
                                                      for chain in runs), 2)))
        table[mode] = rows
    return table


def _seeds(text: str) -> list[int]:
    out = []
    for part in text.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return out


LANES = {"siloed": "each agent in its own system", "shared": "agents sharing memory in Meko",
         "learning": "shared, plus the patterns a person approves",
         "learning2": "learning, plus the look-alikes a person finds honest"}


def readable(table: dict) -> str:
    """The measurement as a table, one line per lane, with a legend; `--json` prints every field instead."""
    head = ("lane", "stopped", "early", "lost (€)", "held", "call-backs", "blocked", "frozen", "steps")
    rows = [(mode, f"{t['stopped']} of {t['attacks']}", str(t["early"]), f"{t['loss_eur']:,.0f}",
             f"{t['fp_holds_per_world']:.2f}", f"{t['fp_step_ups_per_world']:.2f}",
             f"{t['blocked_legit_changes_per_world']:.2f}", f"{t['false_freezes_per_world']:.2f}",
             "-" if t["mean_steps_before"] is None else f"{t['mean_steps_before']:.2f}") for mode, t in table.items()]
    widths = [max(len(r[i]) for r in [head, *rows]) for i in range(len(head))]
    lines = ["  ".join(c.ljust(w) for c, w in zip(r, widths)).rstrip() for r in [head, *rows]]
    worlds = {t["worlds"] for t in table.values()}
    return "\n".join(lines + [
        "",
        "stopped: attacks stopped before any money left · early: of them, before the payment run · "
        "lost: money that reached the thieves",
        "held, call-backs, blocked, frozen: honest payments held, call-backs asked on honest payments, honest bank "
        "changes blocked and honest suppliers frozen, per invented six-week period",
        "steps: steps before the theft, on average, over the attacks stopped · "
        f"{', '.join(map(str, sorted(worlds)))} periods per lane",
        "lanes: " + " · ".join(f"{m}: {LANES[m]}" for m in table if m in LANES),
    ])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="1-5")
    ap.add_argument("--modes", default=",".join(MODES))
    ap.add_argument("--out", default="")
    ap.add_argument("--chains", default="", help="round 3: comma-separated seed ranges, one chain each, e.g. 1-4,11-14")
    ap.add_argument("--best-practices", action="store_true", help="round 4: VoP and policy callbacks in every lane")
    ap.add_argument("--book", default="", help="round 9: a real supplier book, e.g. data/madrid_2025_book.csv")
    ap.add_argument("--logins", default="", help="round 10: real login fingerprints, data/rba_login_profile.json")
    ap.add_argument("--as-built", action="store_true", help="round 10: the portal agent without its country memory")
    ap.add_argument("--compliance", type=float, default=0.7, help="round 4: share of callbacks that follow the policy")
    ap.add_argument("--consortium", action="store_true", help="round 5: chains of companies (use --chains)")
    ap.add_argument("--reuse", default="0,0.25,0.5,0.75,1", help="round 5: rates of infrastructure reuse")
    ap.add_argument("--round8", action="store_true", help="round 8: a poisoned consortium, with and without "
                                                           "signatures (use --chains, e.g. 601-603,611-613)")
    ap.add_argument("--json", action="store_true", help="one JSON line per lane with every field, instead of the table")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")      # the table's "€" and "·" on a Windows console
    book = load_book(args.book) if args.book else None
    logins = load_logins(args.logins) if args.logins else None
    if args.as_built:
        agents.COUNTRY_MEMORY = False
    if args.round8:
        table = round8([_seeds(part) for part in args.chains.split(",")], args.compliance)
        for lane, row in table.items():
            print(lane.ljust(10), json.dumps(row))
        if args.out:
            Path(args.out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out).write_text(json.dumps(table, indent=1))
        return
    if args.consortium:
        data = {r: {lane: [[dict(asdict(x), stopped=x.stopped, early=x.early, loss=x.loss)
                            for x in run_consortium(_seeds(part), lane, float(r), args.compliance)]
                           for part in args.chains.split(",")] for lane in ("alone", "blacklist", "consortium")}
                for r in args.reuse.split(",")}
        for r, lanes in data.items():
            print(f"reuse {r}: " + ", ".join(f"{lane} stopped {sum(c['stopped'] for ch in runs for c in ch)}"
                                            for lane, runs in lanes.items()))
        if args.out:
            Path(args.out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out).write_text(json.dumps(data, indent=1, default=str))
        return
    if args.chains:
        chains = {m + ("+bp" if args.best_practices else ""): [run_chain(_seeds(part), m, args.best_practices,
                                                                          args.compliance, book, logins)
                                                                for part in args.chains.split(",")]
                  for m in args.modes.split(",")}
        table = summarize_periods(chains)
        for mode, rows in table.items():
            for row in rows:
                print(mode.ljust(9), json.dumps(row))
        if args.out:
            Path(args.out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out).write_text(json.dumps(dict(summary=table, chains={m: [[dict(
                asdict(r), stopped=r.stopped, early=r.early, loss=r.loss) for r in chain] for chain in runs]
                for m, runs in chains.items()}), indent=1, default=str))
        return
    results = [run(generate(s), m, None, args.best_practices, args.compliance) for s in _seeds(args.seeds)
               for m in args.modes.split(",")]
    table = summarize(results)
    if args.json:
        for mode, row in table.items():
            print(mode.ljust(9), json.dumps(row))
    else:
        print(readable(table))
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(dict(summary=table, runs=[
            dict(asdict(r), stopped=r.stopped, early=r.early, loss=r.loss) for r in results]), indent=1, default=str))


if __name__ == "__main__":
    main()

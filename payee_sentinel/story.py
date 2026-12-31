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

The world (suppliers, crews, chapters) is in `world.py` and a team of agents (`Lane`) in `lane.py`; their names
are importable from here too.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta
from decimal import Decimal
import json
from pathlib import Path
import re
import uuid

from .agents import BLOCK_BANK_CHANGE_AT, HOLD_AT, Action, Signal, observable, risk_of
from .approvals import Payment, approve, bank_file, normal_iban
from .context.local import LocalMeko
from .context.replay import Replayer
from .fingerprint import IBAN, PHONE, fingerprint, found_in, masked
from .investigator import Investigator
from .ledger import Ledger, SqliteLedger
from .signing import private_key, public_key, sign, verify

# Every name of lane.py and world.py, as when they were part of this file: callers import them from here.
from .lane import (APPROVER, APPROVER_KEYS, CITED_IDS, FIELDS, FORGER, MEMORY_ID, Lane, Outcome,  # noqa: F401
                   SharedMemory, Step, _clip, _event_title, _fields_of, _for_the_supplier, _iban, _money, _n,
                   _with_fields, meko_scores, written_by)
from .world import (ACT_LANES, AGENT_NAMES, ATTACKER_IBANS, BUYER, BUYER2, CAREFUL_CREW, CAREFUL_INVOICES,  # noqa: F401
                    CASE_ACCOUNT, CASE_NAME, CASE_TITLE, CHAPTERS, CHAPTERS_BEFORE_10DEC, CHAPTERS_BEFORE_15DEC,
                    CHAPTERS_BEFORE_2DEC, CHAPTERS_BEFORE_8DEC, CHAPTERS_CAREFUL, CHAPTERS_MAILBOX, CHAPTERS_SECOND,
                    COUNTRIES, CREW, HISTORY, INVOICES, JUDGED_BEFORE, KNOWLEDGE, LANES, LOOK_BACK, MAILBOX_CREW, MON1,
                    MON2, MON3, MON_C, MON_D, NAMED_COUNTRIES, NEW_AT_WELLER, ROUND6, RUNS, V003_NEW_IBAN,
                    V006_NEW_IBAN, VENDORS, VENDORS2,
                    VENDORS2_LOOK_BACK, VOP_SAYS, _DE2, _EN, _INVESTIGATOR, _MAILBOX, _REAL_CHANGE, _UNNAMED_STORY,
                    Chapter, _asks_bank_change, _bank_change, _careful_change, _email_text, _invoice, _judged_before,
                    _mailbox_change, _merger_change, _open_items, _real_change, _rng, _routine, _takeover, _unnamed,
                    _vendors)


# The silos on real Meko (26 Dec): four datapacks of Hallberg's account the demo does not read, as round 13 on Meko
# Cloud used them (`scripts/round13_cloud.py`); the Free plan allows 10 datapacks and the account has them all, so
# none is created. Each agent's own conversation keeps their older memories out of its searches (`Memory.own`).
SILO_DATAPACKS = dict(signals="sentinel-smoke", audit="weller-patterns", patterns="sl-probe-a_case",
                      legit="sl-probe-b_cards")


class Story:
    """Both lanes, advanced one chapter at a time."""

    def __init__(self, make_store=LocalMeko, run_id: str | None = None, make_ledger=SqliteLedger, reader=None,
                 make_member_store=None, recall: bool | None = None, signed: bool | None = None,
                 unnamed_countries: bool | None = None, promoted_sharing: bool | None = None,
                 german_week2: bool | None = None, weekly_learning: bool | None = None,
                 looks_back: bool | None = None, run_filter: bool | None = None, investigator: bool | None = None,
                 mailbox_week2: bool | None = None, careful_week: bool | None = None,
                 second_company: bool | None = None, doubt_rule: bool | None = None, make_silo_store=None, silos_on_meko: bool | None = None,
                 make_alone_store=None, weller_alone_on_meko: bool | None = None):
        """`make_store` builds the Meko lane's store (real Meko or the simulator), `make_ledger` its ledger (Postgres in
        Meko, or SQLite). The siloed lane runs on the simulator, with no ledger: it stands for separate tools with no
        shared memory. With `make_silo_store` (since 26 Dec, so that neither side of the comparison is simulated), or in
        the replay of a run recorded with it (`silos_on_meko`), it runs on a store of its own, real Meko's, where each
        agent writes in a conversation of its own and reads back only that one (`Memory.own`), in four datapacks the
        demo does not read (`SILO_DATAPACKS`); the rules, the weights and the events stay the same. `make_alone_store`
        and `weller_alone_on_meko` do the same for Weller on its own, week 3's comparison (`_alone`).
        `make_member_store` builds week 3's second company's store, its own Meko account (a second key). `recall`: the
        inbox agents recall bank-change emails by meaning; on unless a replay's recording was made before it existed.
        `signed`: in week 3 each member signs what it shares and the readers check it (Ed25519, round 8); on unless a
        replay's recording was made before it existed. `unnamed_countries`: the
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
        recorded with it. `second_company` (round 28, docs/HYPOTHESES.md): after that week the same thief sends Weller a
        new-supplier form with the account Hallberg confirmed (`CHAPTERS_SECOND`), and Weller's two teams, on its own and
        in the consortium, take it. Only with `careful_week`; off unless asked, and on in the replay of a run recorded
        with it. `doubt_rule` (round 22, docs/HYPOTHESES.md): when the judged email nearest to a new one is a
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
        self.second_company = (self.careful_week and ((getattr(store, "second_company", False) if replaying else False)
                                                      if second_company is None else second_company))
        self.mailbox_week2 = (((getattr(store, "mailbox_week2", False) if replaying else False)
                               if mailbox_week2 is None else mailbox_week2)
                              and self.investigator and not self.careful_week)   # careful_week has no week 2
        self.doubt_rule = ((getattr(store, "doubt_rule", False) if replaying else False)
                           if doubt_rule is None else doubt_rule)
        self.silos_on_meko = ((make_silo_store is not None or (replaying and getattr(store, "silos_on_meko", False)))
                              if silos_on_meko is None else silos_on_meko)     # a store for them, or a tape with them
        if self.silos_on_meko and make_silo_store is None and not replaying:
            raise ValueError("silos_on_meko needs a store for the silos (make_silo_store) or a replay recorded so")
        self.make_alone_store = make_alone_store
        self.weller_alone_on_meko = ((make_alone_store is not None
                                      or (replaying and getattr(store, "weller_alone_on_meko", False)))
                                     if weller_alone_on_meko is None else weller_alone_on_meko)
        if self.weller_alone_on_meko and make_alone_store is None and not replaying:
            raise ValueError("weller_alone_on_meko needs a store for Weller on its own (make_alone_store) or a replay "
                             "recorded so")
        self.vendors2 = ({**VENDORS2, **VENDORS2_LOOK_BACK, **NEW_AT_WELLER} if self.second_company
                         else {**VENDORS2, **VENDORS2_LOOK_BACK} if self.looks_back else VENDORS2)
        self.weller_look_back: list[str] = []          # what Weller found looking back when it joined
        self.chapters = (CHAPTERS_CAREFUL + CHAPTERS_SECOND if self.second_company
                         else CHAPTERS_CAREFUL if self.careful_week
                         else CHAPTERS_BEFORE_2DEC if replaying and store.before_recall
                         else CHAPTERS_BEFORE_8DEC if not self.unnamed_countries
                         else ((CHAPTERS_MAILBOX if self.mailbox_week2 else CHAPTERS) if self.investigator
                               else CHAPTERS_BEFORE_15DEC) if self.german_week2
                         else CHAPTERS_BEFORE_10DEC)
        silo_store = ((make_silo_store() if make_silo_store is not None else store.member("silos"))
                      if self.silos_on_meko else LocalMeko())
        self.lanes = {"siloed": Lane("siloed", silo_store, f"{self.run_id}-siloed",
                                     datapacks=SILO_DATAPACKS if self.silos_on_meko else None,
                                     own_memory=self.silos_on_meko),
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
        return dict(consortium_on_meko=(self.week3_on_meko                 # careful_week has no week 3, only round 28's
                                        and (not self.careful_week or self.second_company)),      # second company, if any
                    two_accounts=self.two_accounts, recall=self.recall,
                    signed=self.signed, unnamed_countries=self.unnamed_countries,
                    promoted_sharing=self.promoted_sharing, german_week2=self.german_week2,
                    weekly_learning=self.weekly_learning, looks_back=self.looks_back, run_filter=self.run_filter,
                    investigator=self.investigator, mailbox_week2=self.mailbox_week2, careful_week=self.careful_week,
                    **(dict(second_company=True) if self.second_company else {}),
                    doubt_rule=self.doubt_rule, silos_on_meko=self.silos_on_meko,
                    weller_alone_on_meko=self.weller_alone_on_meko)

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
        a second account, else on two simulated accounts. Weller on its own, the comparison, stays on the simulator
        unless it runs on Meko too (`_alone`). Round 28's Weller (`second_company`) is built the same way, with no
        history before it and no look back: the only attack Hallberg shares is the careful week's."""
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
        if self.looks_back and not self.careful_week:
            joined.run_history(HISTORY[BUYER2])
        self._subscribe(joined)
        alone = self._alone()
        if self.looks_back and not self.careful_week:
            self.weller_look_back = self.look_back_consortium(joined, MON3 + timedelta(hours=8, minutes=30))
        self.act = {"alone": alone, "consortium": joined}

    def _alone(self) -> Lane:
        """Weller on its own in week 3, the comparison: Meko inside the company, outside the consortium. On the
        simulator, or (26 Dec, `weller_alone_on_meko`) on a store of its own, real Meko's, in the silos' four datapacks
        (`SILO_DATAPACKS`), where Meko's run filter keeps its reads to its own run (`run_filter`). Its one recall by
        meaning can find only the two emails it judged legitimate before the story, so the silos' memories in the same
        datapacks cannot change its decisions. The emails it judged and its history come first, as before."""
        if self.weller_alone_on_meko:
            store = (self.make_alone_store() if self.make_alone_store is not None
                     else self.lanes["learning2"].store.member("weller-alone"))    # the replay of a run recorded so
            alone = Lane("learning2", store, f"{self.run_id}-weller", vendors=self.vendors2, recall=self.recall,
                         run_filter=True, datapacks=SILO_DATAPACKS)
        else:
            alone = Lane("learning2", LocalMeko(), f"{self.run_id}-weller", vendors=self.vendors2, recall=self.recall)
        if self.recall:
            self._judged_before(alone, BUYER2)
        if self.looks_back and not self.careful_week:
            alone.run_history(HISTORY[BUYER2])
        return alone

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
        if self.looks_back and not self.careful_week:
            joined.run_history(HISTORY[BUYER2])
        self.share(self.lanes["learning2"], BUYER, joined)
        joined.consortium = self._consortium_list(joined)
        alone = self._alone()
        if self.looks_back and not self.careful_week:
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

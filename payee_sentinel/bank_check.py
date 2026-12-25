"""Ask before applying new bank details: the agents' fixed rule, as one question an assistant or an ERP can ask.

`check_bank_change` answers what Payee Sentinel's agents would do with a supplier's new bank details, from what they
remember in Meko: **block** the change, **hold** the payment for a person, **call back first** (the supplier, on the
number it had on file 60 days earlier, as the payment policy asks), or **apply** it. It runs the agents' own code,
`VendorMasterAgent.on_event` and `PaymentAgent.decide` (`agents.py`), on a read-only view of their memory
(`CheckMemory`): what they would write stays in this process, and no memory goes to Meko. The answer gives the rule,
the risk, each signal behind it and the id of the memory each one came from. A model may ask the question; the rule
answers it. `mcp_server.py` serves it over MCP, to an assistant such as Claude Desktop or to an ERP.

    python -m payee_sentinel.bank_check "Nordwind Logistik" LT320000081590830166 --as-of "2026-11-17 16:40" \\
        --callback confirmed --number "+49 152 28817386"

Where the memories come from (`open_world`):
- `recording`, the default without a key: what real Meko returned to Hallberg's agents in the run the public demo
  replays (`recordings/real-meko-2026-12-10-0df69c53.json`), with the memories' real ids;
- `simulator`: the demo's story played again on the offline simulator of Meko (about 3 seconds);
- `meko`: real Meko, when `MEKO_API_KEY` is set (in the environment or in `.env`), in the demo's datapacks. Each check
  then makes a few memory searches on that account, in one conversation the session opens for them.

The story's clock: the recording and the simulator answer as of the end of the story's two weeks at Hallberg (Thu 26
Nov 2026, 09:00) unless `as_of` says otherwise; real Meko answers as of now. Asked as of an earlier moment, the agents
see only what had happened by then: a supplier's signals of the 30 days before (`agents.LOOKBACK`), the cases a person
had confirmed, and the attack patterns of those cases (a pattern counts from when its case was confirmed; the demo's
person approves it a little later).

`view="siloed"` asks the same question of agents that each keep to their own system: the vendor-master agent reads
only what it wrote itself, as the siloed lane of the scoreboard does, and the vendor master keeps only the current
contact values (no phone history, so no number "on file 60 days earlier"). Shared memory is the default.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import re
import sys

from .agents import (BLOCK_BANK_CHANGE_AT, HOLD_AT, LOOKBACK, STEP_UP_AT, WEIGHTS, Action, Memory, PaymentAgent,
                     Signal, VendorMasterAgent, risk_of)
from .approvals import normal_iban
from .context import load_env
from .context.base import Hit
from .context.local import LocalMeko
from .context.replay import latest_recording
from .pilot import CALLBACK_AS_OF
from .scenario import Event, Vendor, iban_is_valid
from .story import AGENT_NAMES, RUNS, VENDORS, Story

SOURCES = ("recording", "simulator", "meko")
VIEWS = ("shared", "siloed")
CALLBACKS = ("not_done", "confirmed", "denied")
DECISIONS = ("block", "hold", "call_back_first", "apply")    # the strictest first
END = RUNS["run2"] + timedelta(hours=1)    # "Two weeks later": the end of the story's two weeks at Hallberg
DATAPACKS = ("sentinel-signals", "sentinel-patterns", "sentinel-legit", "sentinel-audit")
CONFIRMED = "attack confirmed"            # the analyst's verdict on a confirmed case (`story.Lane.review`)
PATTERN_CASE = re.compile(r"Confirmed attack pattern on vendor (V\d{3})")
ROOT = Path(__file__).resolve().parents[1]
LEARNED = ("pattern.", "memory.", "consortium.")              # what agents learn from each other or from a person
SILO_BLIND = {"bank.callback_to_recently_changed_phone"}      # needs the portal's or the support line's signals
RULES = "payee_sentinel/agents.py"


def _plain(text: str) -> str:
    return "".join(ch for ch in str(text).casefold() if ch.isalnum())


def _digits(text: str) -> str:
    return re.sub(r"\D", "", str(text))


def _when(at: datetime) -> str:
    return f"{at:%a %d %b %Y %H:%M}"


def _euros(x: float) -> str:
    return f"€{x:,.2f}".replace(".00", "")


@dataclass
class World:
    """What a check reads: a store of memories (the simulator, a recording loaded into it, or real Meko), the suppliers
    the agents know, the run whose memories count (None: every memory in the datapacks), and the default moment."""
    store: object
    vendors: dict[str, Vendor]
    run_id: str | None
    source: str                    # recording | simulator | meko
    described: str                 # where the memories come from, in plain words
    short: str                     # the same, in a few words, for the summary
    now: datetime | None           # the default moment of a check (None: the clock)
    _conv: str | None = None
    run_conversation: str | None = None   # real Meko: the conversation the run wrote what it searches in (run filter)

    def conversation(self, datapack_id: str) -> str:
        """One conversation for every check of a session: their searches are made in it, and nothing is written."""
        if self._conv is None:
            self._conv = self.store.conversation_create(datapack_id, "check_bank_change",
                                                         "check_bank_change: questions from an assistant or an ERP")
        return self._conv


def recording_world(path: Path | None = None) -> World:
    """The memories real Meko returned to Hallberg's agents in a recorded run (by default the one the public demo
    replays), loaded with their real ids into the offline simulator so that any question can be asked of them. A
    recording keeps what came back from each search, not what was written, so this is what the agents read in that
    run: every signal they searched for, the analyst's resolutions, the decisions the auditor read back and the attack
    patterns in collective memory. Week 3's second company (Weller) stays out: this is Hallberg's assistant."""
    path = Path(path or latest_recording())
    data = json.loads(path.read_text(encoding="utf-8"))
    store = LocalMeko()
    dps = {name: store.ensure_datapack(name) for name in DATAPACKS}
    conv = store.conversation_create(dps["sentinel-signals"], "recording", f"memories of the run recorded in {path.name}")
    seen: set[str] = set()

    def keep(hit: dict, datapack: str, promoted: bool = False) -> None:
        if hit["id"] in seen:
            return
        seen.add(hit["id"])
        meta = {k: v for k, v in hit["metadata"].items() if k != "agent_id"}
        store.memories[hit["id"]] = dict(id=hit["id"], datapack=dps[datapack], conversation_id=conv,
                                         agent_id=hit["metadata"].get("agent_id", "recording"), text=hit["text"],
                                         metadata=meta, state="promoted" if promoted else "private",
                                         at=data["recorded_at"], by=store.account_id)

    for e in data["entries"]:
        if e.get("account", "") or e["method"] not in ("memory_search", "context_search", "collective"):
            continue
        result = e["result"]
        hits = [h for bucket in result.values() for h in bucket] if isinstance(result, dict) else result or []
        for h in (h["__hit__"] for h in hits if isinstance(h, dict) and "__hit__" in h):
            kind = h["metadata"].get("kind")
            if e["method"] == "collective":
                if h["text"].startswith("Confirmed attack pattern"):
                    keep(h, "sentinel-patterns", promoted=True)
                elif "legitimate" in h["text"].lower():
                    keep(h, "sentinel-legit", promoted=True)
            elif kind in ("signal", "resolution"):
                keep(h, "sentinel-signals")
            elif kind == "decision":
                keep(h, "sentinel-audit")
    day = datetime.fromisoformat(data["recorded_at"][:10])
    return World(store, dict(VENDORS), f"{data['run_id']}-meko", "recording",
                 f"what real Meko returned to Hallberg's agents in the run recorded on {data['recorded_at'][:10]} "
                 f"({path.name}), with the memories' real ids",
                 f"what real Meko returned in the run recorded on {day.day} {day:%b %Y}", END)


def play_story() -> Story:
    """The demo's story on the offline simulator of Meko, to its end, with the person approving week 1's pattern, as
    the demo's button does."""
    story = Story(LocalMeko)
    for ch in story.chapters:
        story.advance()
        if ch.key == "audit":
            story.promote("V001")
    return story


def simulator_world(story: Story | None = None) -> World:
    """The demo's story played again on the offline simulator of Meko (`play_story`, or a story already played on it):
    the Meko lane's memory is the one a check reads."""
    lane = (story or play_story()).lanes["learning2"]
    return World(lane.store, dict(VENDORS), lane.mem.run_id, "simulator",
                 "the demo's story played again on the offline simulator of Meko",
                 "the demo's story, played again on the offline simulator of Meko", END)


def run_conversation_of(run_id: str, root: Path = ROOT / "recordings") -> str | None:
    """The conversation in which a run recorded with the run filter (since 12 Dec) wrote the memories it searches,
    read from its tape under `recordings/`: the `sentinel-signals` conversation most of its memories went to. Passed to
    Meko as `run_id`, it makes a search read that run's memories alone. None for a run recorded before the filter, whose
    agents each wrote in a conversation of their own, or for a run with no tape here."""
    for path in sorted(root.rglob(f"real-meko-*-{run_id.split('-')[0]}.json")):
        tape = json.loads(path.read_text(encoding="utf-8"))
        if not tape.get("run_filter"):
            continue
        signals = next((e["result"] for e in tape["entries"] if e["method"] == "ensure_datapack"
                        and e["key"] == "sentinel-signals"), None)
        written = Counter(c["conversation_id"] for e in tape["entries"] if e["method"] == "memory_add"
                          for c in e["calls"] or [] if c.get("datapack") == signals and c.get("conversation_id"))
        if written:
            return written.most_common(1)[0][0]
    return None


def meko_world(run_id: str | None = None) -> World:
    """Real Meko, with the key in `MEKO_API_KEY` (environment or `.env`), in the datapacks the demo's runs write to.
    `run_id` (or `PAYEE_SENTINEL_RUN`) keeps one run's memories: a run recorded with the run filter, such as
    `8b5db54b-meko` (14 Dec), whose conversation Meko then searches alone. A run recorded before the filter is refused:
    later runs wrote near-identical memories to the same datapacks, and the most similar ones Meko returns can all be
    theirs (on 18 Dec a check of the 10 Dec run read none of Nordwind's signals; docs/MEKO_SMOKE.md). Without a run,
    every memory in the datapacks counts, as in a company's own account."""
    from .context.meko import MekoClient
    run_id = run_id or os.environ.get("PAYEE_SENTINEL_RUN") or None
    conversation = run_conversation_of(run_id) if run_id else None
    if run_id and conversation is None:
        raise ValueError(f"run {run_id} has no tape recorded with the run filter in recordings/: Meko could not search "
                         f"its memories alone, and later runs' copies can crowd them out. Use a run recorded since 12 "
                         f"Dec, such as 8b5db54b-meko, or no run")
    return World(MekoClient(), dict(VENDORS), run_id, "meko",
                 "real Meko" + (f", run {run_id}" if run_id else ", every run in the demo's datapacks"), "real Meko",
                 None, run_conversation=conversation)


def open_world(source: str = "auto") -> World:
    """`auto`: real Meko when a Meko key is set, else the recording."""
    load_env()
    if source == "auto":
        source = "meko" if os.environ.get("MEKO_API_KEY", "").startswith("mko_tkn_") else "recording"
    if source not in SOURCES:
        raise ValueError(f"source must be one of {', '.join(SOURCES)} or auto")
    return {"recording": recording_world, "simulator": simulator_world, "meko": meko_world}[source]()


class CheckMemory(Memory):
    """The agents' memory as of one moment, read-only. Searches go to the store (once per supplier and check); what the
    agents write while they decide stays in `local`, and the searches return it with the rest, as Meko would."""

    def __init__(self, world: World, mode: str, as_of: datetime):
        super().__init__(world.store, mode, world.vendors, world.run_id)
        if world.run_conversation:          # the run filter: Meko searches only what the run wrote in it
            self.run_filter, self._run_conv = True, world.run_conversation
        self.world, self.as_of = world, as_of
        self.local: list[Signal] = []
        self._stored: dict[str, list[Hit]] = {}
        self._promoted: dict[tuple[str, str], list[Hit]] = {}

    def conversation(self, agent: str) -> str:
        return self.world.conversation(self.signals_dp)

    def write(self, sig: Signal) -> None:                # never to the store
        self.local.append(sig)
        self.written.append(sig)

    def stored(self, vendor_id: str) -> list[Hit]:
        """The supplier's memories in the store, searched as the agents search them (`Memory._vendor_hits`)."""
        if vendor_id not in self._stored:
            self._stored[vendor_id] = super()._vendor_hits("vendor_master", vendor_id)
        return self._stored[vendor_id]

    def _vendor_hits(self, agent: str, vendor_id: str) -> list[Hit]:
        tag = {"run": self.run_id} if self.run_id else {}
        return self.stored(vendor_id) + [Hit("", s.text(self.vendors[vendor_id]), 1.0, dict(s.metadata(), **tag))
                                         for s in self.local if s.vendor_id == vendor_id]

    def signals(self, agent: str, vendor_id: str, now: datetime) -> list[Signal]:
        out = super().signals(agent, vendor_id, now)
        if self.mode == "siloed":       # an agent in a silo learns nothing from the others, nor reads their signals
            out = [s for s in out if not s.type.startswith(LEARNED) and s.type not in SILO_BLIND]
            self.reads[-1] = (agent, vendor_id, out)
        return out

    def _promoted_patterns(self, datapack_id: str, agent: str, kind: str) -> list[Hit]:
        key = (datapack_id, kind)
        if key not in self._promoted:
            self._promoted[key] = super()._promoted_patterns(datapack_id, agent, kind)
        return [p for p in self._promoted[key] if self._known(p)]

    def _known(self, pattern: Hit) -> bool:
        """A pattern counts from when a person confirmed the case it came from (the story's patterns name it)."""
        m = PATTERN_CASE.search(pattern.text)
        return m is None or m[1] not in self.vendors or bool(self.confirmations(m[1]))

    def confirmations(self, vendor_id: str) -> list[Hit]:
        """The analyst's resolutions that confirmed an attack on the supplier, by the check's moment, oldest first."""
        found = [h for h in self.stored(vendor_id) if h.metadata.get("kind") == "resolution"
                 and h.metadata.get("vendor_id") == vendor_id and CONFIRMED in h.metadata.get("verdict", "")
                 and datetime.fromisoformat(h.metadata["at"]) <= self.as_of]
        return sorted(found, key=lambda h: h.metadata["at"])

    def load_freezes(self, vendor_id: str) -> list[dict]:
        """Whether the supplier's bank details were frozen by the check's moment, as the memory shows it: a person
        confirmed an attack on it, its signals matched an attack pattern a person approved, or looking back after
        another case found the attackers in its account. The agents keep a freeze until a person clears it, so each
        one goes into `freezes`, where `VendorMasterAgent` looks. In silos there is none: no agent reads another's."""
        if self.mode == "siloed":
            return []
        out = [dict(at=h.metadata["at"], why="a person confirmed an attack on this supplier", memory_id=h.id,
                    datapack="sentinel-signals") for h in self.confirmations(vendor_id)]
        out += [dict(at=h.metadata["at"], why="its signals matched an attack pattern a person approved", memory_id=h.id,
                     datapack="sentinel-signals") for h in self.stored(vendor_id)
                if h.metadata.get("kind") == "signal" and h.metadata.get("type") == "pattern.match"
                and h.metadata.get("vendor_id") == vendor_id and datetime.fromisoformat(h.metadata["at"]) <= self.as_of]
        v = self.vendors[vendor_id]
        query = f"decision on vendor {vendor_id} {v.name}" + (f" run {self.run_id}" if self.run_id else "")
        for h in self.store.memory_search(self.audit_dp, self.conversation("auditor"), "auditor", query, limit=20,
                                          **self._only_ours()):
            m = h.metadata
            if (self._ours(h) and m.get("kind") == "decision" and m.get("vendor_id") == vendor_id
                    and m.get("outcome") == "freeze" and datetime.fromisoformat(m["at"]) <= self.as_of):
                out.append(dict(at=m["at"], why=m.get("what", "bank details frozen"), memory_id=h.id,
                                datapack="sentinel-audit"))
        for f in out:                                 # one spelling of a moment: to the minute
            f["at"] = datetime.fromisoformat(f["at"]).isoformat(timespec="minutes")
        out.sort(key=lambda f: f["at"])
        for f in out:
            self.freezes.append(Action(datetime.fromisoformat(f["at"]), "analyst", "freeze_vendor", vendor_id, 0,
                                       [f["why"]], f["memory_id"]))
        return out

    def phones(self, vendor_id: str) -> dict:
        """The supplier's phone on file at the check's moment and 60 days earlier, from the phone changes in memory,
        and when it last changed. In silos the vendor master keeps only the current number (docs/DETAILS.md, honest
        notes)."""
        v = self.vendors[vendor_id]
        changes = sorted((datetime.fromisoformat(h.metadata["at"]), h.metadata["new_phone"]) for h in self.stored(vendor_id)
                         if h.metadata.get("kind") == "signal" and h.metadata.get("type") == "contact.phone_changed"
                         and h.metadata.get("vendor_id") == vendor_id and h.metadata.get("new_phone")
                         and datetime.fromisoformat(h.metadata["at"]) <= self.as_of)

        def on_file(t: datetime) -> str:
            return ([p for at, p in changes if at <= t] or [v.phone])[-1]

        now, earlier = on_file(self.as_of), on_file(self.as_of - CALLBACK_AS_OF)
        known = {_digits(p): p for p in [v.phone] + [p for _, p in changes]}
        if self.mode == "siloed":
            return dict(now=now, earlier=None, changed_at=None, known=known)
        return dict(now=now, earlier=earlier, changed_at=changes[-1][0] if changes else None, known=known)


def _same_holder(given: str, v: Vendor) -> bool:
    """The holder named is the supplier itself, written as people write it ("Nordwind Logistik" for "Nordwind Logistik
    GmbH"): the agents compare the holder with the supplier's name in the vendor master, so a paraphrase is read back
    into that name first. Any other name goes to the rule as given (`bank.holder_mismatch`)."""
    g = _plain(given)
    return any(g == _plain(name) or (len(g) >= 6 and _plain(name).startswith(g)) for name in (v.name, v.holder))


def find_supplier(world: World, text: str) -> Vendor:
    """A supplier by its id (V001) or by its name or part of it, in any case and spacing."""
    if not str(text or "").strip():
        raise ValueError("say which supplier: its id or its name")
    if text.strip().upper() in world.vendors:
        return world.vendors[text.strip().upper()]
    key = _plain(text)
    found = [v for v in world.vendors.values() if key and (key in _plain(v.name) or _plain(v.name) in key)]
    if len(found) == 1:
        return found[0]
    known = "; ".join(f"{v.id} {v.name}" for v in world.vendors.values())
    raise ValueError(f"{'several suppliers match' if found else 'no supplier matches'} {text!r}. The suppliers "
                     f"are: {known}")


def moment(world: World, as_of: str | datetime | None) -> datetime:
    """The check's moment: a date and time (ISO, such as 2026-11-17T16:40), read as the clock on the wall."""
    if as_of is None or (isinstance(as_of, str) and not as_of.strip()):
        return world.now or datetime.now().replace(microsecond=0)
    if isinstance(as_of, datetime):
        return as_of.replace(tzinfo=None)
    try:
        return datetime.fromisoformat(as_of.strip().replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        raise ValueError(f"as_of is a date and time such as 2026-11-17T16:40, not {as_of!r}") from None


def _signals(sigs: list[Signal]) -> list[dict]:
    """Each signal type that counts, once (as `risk_of` counts it), heaviest first, with the memory it came from
    (`memory_id`, None for what this check's request or call-back added) and every memory of that type it read."""
    best: dict[str, Signal] = {}
    for s in sigs:
        best.setdefault(s.type, s)
    _, reasons = risk_of(sigs)
    return [dict(type=t, weight=WEIGHTS[t], seen_by=AGENT_NAMES.get(best[t].agent, best[t].agent),
                 at=best[t].at.isoformat(timespec="minutes"), detail=best[t].detail,
                 memory_id=best[t].memory_id or None,
                 memory_ids=list(dict.fromkeys(s.memory_id for s in sigs if s.type == t and s.memory_id)))
            for t in reasons]


def _n(count: int, word: str, words: str | None = None) -> str:
    return f"{count} {word if count == 1 else words or word + 's'}"


def _agents(signals: list[dict]) -> str:
    names = sorted({s["seen_by"] for s in signals})
    return ", ".join(names[:-1]) + (" and " if len(names) > 1 else "") + names[-1] if names else "nobody"


def check_bank_change(world: World, supplier: str, new_iban: str, account_holder: str | None = None,
                      amount_eur: float | None = None, callback: str = "not_done", callback_number: str | None = None,
                      as_of: str | datetime | None = None, view: str = "shared") -> dict:
    """What the agents' fixed rule does with new bank details for a supplier, and why.

    `callback`: whether someone already called the supplier back about this change (`not_done`, `confirmed` or
    `denied`), and `callback_number` the number called (by default the one the policy names). `amount_eur`: the next
    payment to the new account, if there is one. Raises ValueError for an unknown supplier, an IBAN that is not one,
    or a moment that is not a date."""
    view, callback = view or "shared", callback or "not_done"     # an assistant may send null for "the default"
    if view not in VIEWS:
        raise ValueError(f"view must be one of {', '.join(VIEWS)}")
    if callback not in CALLBACKS:
        raise ValueError(f"callback must be one of {', '.join(CALLBACKS)}")
    if amount_eur is not None and not (isinstance(amount_eur, (int, float)) and not isinstance(amount_eur, bool)
                                       and amount_eur > 0):
        raise ValueError("amount_eur is a positive number of euros")
    v = find_supplier(world, supplier)
    try:
        iban = normal_iban(new_iban)
    except ValueError:
        raise ValueError(f"new_iban: {new_iban!r} is not an IBAN (two letters, two check digits, then the account)") \
            from None
    at = moment(world, as_of)
    mem = CheckMemory(world, "learning2" if view == "shared" else "siloed", at)
    frozen = mem.load_freezes(v.id)
    phones = mem.phones(v.id)
    unchanged = iban == normal_iban(v.iban)
    holder = v.name if account_holder is None or _same_holder(account_holder, v) else account_holder.strip()
    vm = VendorMasterAgent(mem)
    if not unchanged:
        vm.on_event(Event("check-request", at, "vendor_master", "bank_change_request", v.id,
                          dict(via="check_bank_change", new_iban=iban, holder=holder)))
    number = None
    if callback != "not_done" and not unchanged:
        number = callback_number.strip() if callback_number and callback_number.strip() else (
            phones["earlier"] or phones["now"])
        number = phones["known"].get(_digits(number), number)
        source = ("policy" if phones["earlier"] and _digits(number) == _digits(phones["earlier"]) else
                  "master" if _digits(number) == _digits(phones["now"]) else "request")
        vm.on_event(Event("check-callback", at, "vendor_master", "callback", v.id,
                          dict(phone=number, phone_source=source, result=callback)))
    sigs = mem.signals("vendor_master", v.id, at)
    risk, _ = risk_of(sigs)
    act = next((a for a in vm.actions if a.vendor_id == v.id), None)
    froze = next((f for f in mem.freezes if f.vendor_id == v.id), None)
    if unchanged:
        change = dict(decision="apply", rule="this is the IBAN on file: no bank change to check")
    elif act and act.kind == "reject_bank_change":
        change = dict(decision="block", rule="reject a change the supplier denies when called back")
    elif froze:
        change = dict(decision="block", rule="block every bank change while the supplier's bank details are frozen")
    elif act:
        risk = act.risk
        change = dict(decision="block", rule=f"block a confirmed bank change at risk {BLOCK_BANK_CHANGE_AT} or more")
    elif v.id in vm.applied:
        change = dict(decision="apply", rule=f"apply a confirmed bank change below risk {BLOCK_BANK_CHANGE_AT}")
    elif risk >= BLOCK_BANK_CHANGE_AT:          # a call-back can only add signals: the change will be blocked
        change = dict(decision="block", rule=f"block a confirmed bank change at risk {BLOCK_BANK_CHANGE_AT} or more")
    else:
        change = dict(decision="call_back_first", rule=f"the vendor-master agent decides when the supplier is called "
                      f"back: it applies the change if the supplier confirms and the risk stays below "
                      f"{BLOCK_BANK_CHANGE_AT}")
    if frozen:
        change.update(frozen=frozen[0])
    elif froze:                                  # this request made the supplier's signals match an approved pattern
        change.update(frozen=dict(at=froze.at.isoformat(timespec="minutes"), why="with this request, its signals match "
                                  "an attack pattern a person approved", memory_id=froze.ref,
                                  datapack="sentinel-patterns", by_this_check=True))
    else:
        change.update(frozen=None)
    change.update(risk=risk, block_at=BLOCK_BANK_CHANGE_AT)
    signals = _signals(sigs)

    payment, pay_signals = None, []
    if amount_eur is not None and change["decision"] != "block":
        pay = PaymentAgent(mem)
        invoice = Event("check-invoice", at, "invoices", "invoice", v.id,
                        dict(invoice_no="the next invoice", amount=float(amount_eur), currency="EUR", sender=v.email))
        done = pay.decide(at, v, invoice, iban, None if unchanged else at, {normal_iban(v.iban)})
        prisk, _ = pay.last_risk
        pay_signals = _signals(mem.reads[-1][2] + [s for s in mem.local if s.agent == "payments"])
        kind = done.kind if done else "release"
        payment = dict(decision={"hold": "hold", "step_up": "call_back_first"}.get(kind, "release"),
                       amount_eur=float(amount_eur), risk=prisk, hold_at=HOLD_AT, step_up_at=STEP_UP_AT,
                       rule={"hold": f"hold a payment for a person at risk {HOLD_AT} or more",
                             "step_up": f"at risk {STEP_UP_AT} or more, with bank details changed in the last "
                                        f"{LOOKBACK.days} days, call the supplier back on the number on file 60 days "
                                        f"earlier before paying"}.get(kind, f"release below risk {STEP_UP_AT} (or "
                                                                            f"{HOLD_AT} without a recent change)"))
    steps = [change["decision"]] + ([payment["decision"]] if payment else [])
    decision = next(d for d in DECISIONS if d in steps)
    memories = list(dict.fromkeys([m for s in signals + pay_signals for m in s["memory_ids"]]
                                  + ([change["frozen"]["memory_id"]] if change["frozen"] else [])))
    result = dict(
        decision=decision, summary="", supplier=dict(id=v.id, name=v.name, country=v.country, iban_on_file=v.iban),
        new_iban=dict(iban=iban, country=iban[:2], check_digits_ok=iban_is_valid(iban), account_holder=holder,
                      is_on_file=unchanged),
        as_of=at.isoformat(timespec="minutes"), view=view, bank_change=change, payment=payment, signals=signals,
        payment_signals=pay_signals, memories=memories,
        call_back=dict(number_on_file_60_days_earlier=phones["earlier"], number_on_file_now=phones["now"],
                       number_changed_at=phones["changed_at"].isoformat(timespec="minutes") if phones["changed_at"]
                       else None, called=number, result=None if callback == "not_done" else callback),
        source=dict(kind=world.source, described=world.described, short=world.short, run=world.run_id),
        decided_by=f"the fixed rule in {RULES} (each weight and threshold fixed before the first evaluation that used it): "
                   f"no model decides")
    result["summary"] = _summary(result, v)
    return result


def _summary(r: dict, v: Vendor) -> str:
    """The answer in plain words, for the person who asked: the decision first, then why and what to do."""
    change, payment, call = r["bank_change"], r["payment"], r["call_back"]
    earlier, now = call["number_on_file_60_days_earlier"], call["number_on_file_now"]
    ask = (f"calling {v.name} on the number it had on file 60 days earlier ({earlier}), as the payment policy asks"
           if earlier else f"calling {v.name} on the number on file ({now})")
    where = "in the simulator of Meko" if r["source"]["kind"] == "simulator" else "in Meko"
    stored = sum(len(s["memory_ids"]) for s in r["signals"])
    found = (f"{_n(len(r['signals']), 'signal type')} from the {LOOKBACK.days} days before, seen by "
             f"{_agents(r['signals'])}" + (f", from {_n(stored, 'memory', 'memories')} {where}" if stored else ""))
    if r["new_iban"]["is_on_file"]:
        text = f"No change: {r['new_iban']['iban']} is the IBAN already on file for {v.name}."
        if change["frozen"]:
            text += (f" Its bank details have been frozen since "
                     f"{_when(datetime.fromisoformat(change['frozen']['at']))} ({change['frozen']['why']}): no new "
                     f"account can be added until a person clears them.")
    elif change["frozen"] and change["frozen"].get("by_this_check"):
        f = change["frozen"]
        text = (f"Block: with this request, {v.name}'s signals match an attack pattern a person approved (memory "
                f"{f['memory_id'][:8]}), so the agents freeze its bank details and block every change until a person "
                f"clears them, after {ask}. Behind it: {found}.")
    elif change["frozen"]:
        f = change["frozen"]
        text = (f"Block: {v.name}'s bank details have been frozen since {_when(datetime.fromisoformat(f['at']))} "
                f"({f['why']}; memory {f['memory_id'][:8]}). The vendor-master agent blocks every bank change while "
                f"they are frozen, until a person clears the supplier after {ask}.")
    elif change["decision"] == "block" and call["result"] == "denied":
        text = f"Block: {v.name} denied asking for this change when called back on {call['called']}."
    elif change["decision"] == "block":
        text = (f"Block: risk {change['risk']} is at or above {BLOCK_BANK_CHANGE_AT}, where the vendor-master agent "
                f"blocks a bank change. Behind it: {found}. A person reviews it next, {ask}.")
    elif change["decision"] == "call_back_first":
        text = (f"Call back first: apply the change only after {ask}, and only if {v.name} confirms it. Risk now "
                f"{change['risk']}, below {BLOCK_BANK_CHANGE_AT}" + (f" ({found})" if r["signals"] else "") + ".")
        if earlier and now != earlier:
            text += (f" The number on file now, {now}, was put on file on "
                     f"{_when(datetime.fromisoformat(call['number_changed_at']))}: a call to it confirms nothing.")
    else:
        text = (f"Apply: {v.name} confirmed it on {call['called']}" + (", the number it had on file 60 days earlier"
                if earlier and _digits(call["called"]) == _digits(earlier) else "")
                + f", and the risk is {change['risk']}, below {BLOCK_BANK_CHANGE_AT}" + (f" ({found})" if r["signals"]
                                                                                       else "") + ".")
    if payment:
        amount = _euros(payment["amount_eur"])
        said = {"hold": f"Hold the payment of {amount} for a person: risk {payment['risk']}, at or above {HOLD_AT}.",
                "call_back_first": f"Before paying {amount} to the new account, call the supplier back on the number "
                                   f"it had on file 60 days earlier: risk {payment['risk']}, at or above {STEP_UP_AT}, "
                                   f"with new bank details.",
                "release": f"The payment of {amount} can go: risk {payment['risk']}."}[payment["decision"]]
        if r["decision"] != change["decision"]:          # the payment's rule is the stricter: it goes first
            text = f"{said} For the bank change itself: {text[0].lower()}{text[1:]}"
        else:
            text += f" {said}"
    if r["view"] == "siloed":
        text += " (Agents in silos: each agent read only its own signals.)"
    return text + f" Decided by the fixed rule in {RULES}, not by a model. Read from: {r['source']['short']}."


def list_suppliers(world: World) -> list[dict]:
    """The suppliers a check knows, with what the vendor master holds for each."""
    return [dict(id=v.id, name=v.name, country=v.country, iban_on_file=v.iban, phone_on_file=v.phone,
                 email_domain=v.domain) for v in world.vendors.values()]


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Ask the agents' fixed rule about a supplier's new bank details.")
    p.add_argument("supplier", help="the supplier's id (V001) or name")
    p.add_argument("iban", help="the new IBAN")
    p.add_argument("--holder", help="the account holder named for the new account, if it is not the supplier itself")
    p.add_argument("--amount", type=float, help="the next payment to the new account, in euros")
    p.add_argument("--callback", choices=CALLBACKS, default="not_done")
    p.add_argument("--number", help="the number called back")
    p.add_argument("--as-of", help="the moment of the check, such as 2026-11-17T16:40")
    p.add_argument("--view", choices=VIEWS, default="shared")
    p.add_argument("--source", choices=("auto",) + SOURCES, default="auto")
    p.add_argument("--json", action="store_true", help="print the whole answer as JSON")
    a = p.parse_args(argv)
    r = check_bank_change(open_world(a.source), a.supplier, a.iban, a.holder, a.amount, a.callback, a.number, a.as_of,
                          a.view)
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(r, indent=1, ensure_ascii=False) if a.json else f"{r['decision'].upper()}\n{r['summary']}")


if __name__ == "__main__":
    main()

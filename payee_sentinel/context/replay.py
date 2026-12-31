"""Record one run of the demo against a context store, and replay it later without a key.

The public demo cannot spend the Meko account's quota on every visitor, and judges have no key. So one clean run on
real Meko is recorded call by call (`Recorder`), and the demo replays it (`Replayer`): the same calls, in the same
order, get the answers real Meko gave, with their original latencies, and the screen says it is a replay. The story is
deterministic, so a replay that receives a different call from the one recorded stops with `ReplayMismatch` instead of
making an answer up.

Only the parsed results the agents use are kept (memories, hits, ids, grades), never Meko's raw replies, which carry
the account's name and e-mail.

Week 3 can run in two Meko accounts (Hallberg's, which hosts the consortium's datapack, and Weller's own): both stores
are recorded on one tape, each call marked with its account, so the replay keeps their order. The silos can run on real
Meko too (26 Dec): their store's calls are marked `silos` on the same tape, which says so (`silos_on_meko`), and a
`Relay` lets them be recorded next to a recorded run of Meko's lane without calling Meko for that lane again. Weller on
its own, week 3's comparison, can join them, its calls marked `weller-alone` (`weller_alone_on_meko`). Since 27 Dec
the demo opens on such a tape (`demo_recording`): the run of 10 Dec, with the silos and Weller on its own recorded next to
it on real Meko.
"""
from __future__ import annotations

from dataclasses import asdict
from functools import lru_cache
import json
from pathlib import Path
from typing import Any

from .base import Call, Hit, now_iso, searched

METHODS = ("ensure_datapack", "conversation_create", "add_message", "memory_add", "memory_search", "memory_list",
           "promoted_list", "context_search",
           "collective", "list_learnings", "promote", "knowledge_upload", "knowledge_ready", "knowledge_search",
           "artifact_put", "track_tokens", "selflearning_status", "search_log", "query_log",
           "selflearning_verify")
KEEP = {"selflearning_status": ("quality",),                    # what the story reads from each raw reply
        "search_log": ("id", "band", "query", "searched_at", "at", "best_score"),
        "query_log": ("id", "band", "query", "searched_at", "best_score", "agent_id"),   # of every row
        "selflearning_verify": ("before", "after", "outcome")}
RECORDINGS = Path(__file__).resolve().parents[2] / "recordings"


class ReplayMismatch(RuntimeError):
    pass


def _dump(x: Any) -> Any:
    if isinstance(x, Hit):
        return {"__hit__": asdict(x)}
    if isinstance(x, (list, tuple)):
        return [_dump(i) for i in x]
    if isinstance(x, dict):
        return {k: _dump(v) for k, v in x.items()}
    return x


def _load(x: Any) -> Any:
    if isinstance(x, dict) and "__hit__" in x:
        return Hit(**x["__hit__"])
    if isinstance(x, list):
        return [_load(i) for i in x]
    if isinstance(x, dict):
        return {k: _load(v) for k, v in x.items()}
    return x


def _key(method: str, args: tuple, kwargs: dict) -> str:
    """A fingerprint of the call, enough to notice a replay going off script: the query of a search, the start of a
    memory's text, a datapack's name."""
    if method == "search_log":                        # (datapack_id, conversation_id, query, since=...)
        return str(kwargs.get("query", args[2] if len(args) > 2 else ""))
    named = dict(zip(("datapack_id", "conversation_id", "agent_id", "query"), args)) | kwargs
    if method in ("memory_search", "context_search", "knowledge_search"):
        return str(named.get("query", ""))
    if method == "memory_add":
        text = kwargs.get("text", args[3] if len(args) > 3 else "")
        return str(text)[:80]
    if method == "ensure_datapack":
        return str(kwargs.get("name", args[0] if args else ""))
    return ""


def _trim(method: str, result: Any) -> Any:
    if method == "knowledge_upload" and isinstance(result, str):
        return result.rsplit("/", 1)[-1]          # the storage key starts with the account's id: keep the file name
    keep = KEEP.get(method)
    if keep and isinstance(result, dict):
        return {k: v for k, v in result.items() if k in keep}
    if keep and isinstance(result, list):
        return [{k: v for k, v in r.items() if k in keep} if isinstance(r, dict) else r for r in result]
    return result


class Recorder:
    """Wraps a store (real Meko, or the simulator in tests) and keeps every call the story makes."""

    def __init__(self, inner, engine: str, account: str = "", entries: list | None = None):
        self.inner, self.engine, self.account = inner, engine, account
        self.entries = [] if entries is None else entries

    def member(self, inner, account: str) -> Recorder:
        """Another account's store, recorded on the same tape: week 3's second company, with its own key."""
        return Recorder(inner, self.engine, account, self.entries)

    def __getattr__(self, name: str):
        attr = getattr(self.inner, name)
        if name not in METHODS:
            return attr

        def call(*args, **kwargs):
            before = len(self.inner.calls)
            result = attr(*args, **kwargs)
            self.entries.append(dict(
                method=name, key=_key(name, args, kwargs), result=_dump(_trim(name, result)),
                calls=[asdict(c) for c in self.inner.calls[before:]],
                last_search=dict(getattr(self.inner, "last_search", None) or {}) if name == "context_search" else None,
                **({"account": self.account} if self.account else {})))
            return result
        return call

    def save(self, path: Path, run_id: str, **extra) -> Path:
        """`extra` goes in the file too: the model's recorded answers, under `llm`."""
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(dict(engine=self.engine, run_id=run_id, recorded_at=now_iso(),
                                        entries=self.entries, **extra), indent=1, default=str), encoding="utf-8",
                        newline="\n")                       # LF on Windows too, as the repository's text test asks
        return path


class Replayer:
    """Answers the story's calls with a recording, in order, and refuses any call that was not recorded next."""

    def __init__(self, path: Path):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        self.engine, self.run_id, self.recorded_at = data["engine"], data["run_id"], data["recorded_at"]
        self.consortium_on_meko = bool(data.get("consortium_on_meko"))   # week 3 is in the recording too
        self.two_accounts = bool(data.get("two_accounts"))   # week 3 in Weller's own Meko account (from 2-dec)
        self.before_recall = "recall" not in data             # recorded before the inbox agent recalled by meaning
        self.recall = bool(data.get("recall"))
        self.signed = bool(data.get("signed"))               # week 3's shared records signed (from 5-dec)
        self.unnamed_countries = bool(data.get("unnamed_countries"))   # attackers' countries not named (from 8-dec)
        self.promoted_sharing = bool(data.get("promoted_sharing"))     # week 3's records travel by promotion (9-dec)
        self.german_week2 = bool(data.get("german_week2"))             # week 2's email in German (from 10-dec)
        self.weekly_learning = bool(data.get("weekly_learning"))       # self-learning after every case (10-dec)
        self.looks_back = bool(data.get("looks_back"))                 # looking back once a case is confirmed (10-dec)
        self.run_filter = bool(data.get("run_filter"))                 # read back through Meko's run filter (12-dec)
        self.investigator = bool(data.get("investigator"))             # the investigator in week 2's payment run (14-dec)
        self.mailbox_week2 = bool(data.get("mailbox_week2"))           # week 2 from Bergmann's own mailbox (16-dec)
        self.careful_week = bool(data.get("careful_week"))             # round 21's week of its own (18-dec)
        self.second_company = bool(data.get("second_company"))         # round 28: then the same thief at Weller (31-dec)
        self.doubt_rule = bool(data.get("doubt_rule"))                 # round 22's doubt near a confirmed scam (18-dec)
        self.silos_on_meko = bool(data.get("silos_on_meko"))           # the silos on real Meko too (26-dec)
        self.weller_alone_on_meko = bool(data.get("weller_alone_on_meko"))   # and Weller on its own (26-dec)
        # on a tape with the silos (27-dec), Meko's lane keeps the date it was recorded on, before the silos' own
        self.meko_lane_recorded_at = data.get("meko_lane_recorded_at", self.recorded_at)
        self.account = ""
        self.tape = dict(entries=data["entries"], pos=0)      # one tape, shared with the second account's replayer
        self.calls: list[Call] = []
        self.last_search: dict = {}
        self.context_searches: list[dict] = []
        self.datapacks: dict[str, str] = {}

    @property
    def entries(self) -> list[dict]:
        return self.tape["entries"]

    @property
    def pos(self) -> int:
        return self.tape["pos"]

    def member(self, account: str) -> Replayer:
        """The second account's store in a recording of two (`Recorder.member`): the same tape, its own calls."""
        twin = object.__new__(Replayer)
        twin.__dict__.update(self.__dict__)
        twin.account, twin.calls, twin.last_search, twin.datapacks = account, [], {}, {}
        twin.context_searches = []
        return twin

    def __getattr__(self, name: str):
        if name not in METHODS:
            raise AttributeError(name)

        def call(*args, **kwargs):
            key, tape = _key(name, args, kwargs), self.tape
            if tape["pos"] >= len(tape["entries"]):
                raise ReplayMismatch(f"the recording ended before {name}({key!r})")
            e = tape["entries"][tape["pos"]]
            if (e["method"], e["key"], e.get("account", "")) != (name, key, self.account):
                who = lambda a: f"{a}: " if a else ""  # noqa: E731
                raise ReplayMismatch(f"call {tape['pos'] + 1}: recorded {who(e.get('account', ''))}{e['method']}"
                                     f"({e['key']!r}), got {who(self.account)}{name}({key!r})")
            tape["pos"] += 1
            self.calls += [Call(**c) for c in e["calls"]]
            if e["last_search"] is not None:
                self.last_search = e["last_search"]
                if name == "context_search" and self.calls:
                    self.context_searches.append(searched(self.calls[-1], self.last_search))
            result = _load(e["result"])
            if name == "ensure_datapack":
                self.datapacks[key] = result
            return result
        return call


class Relay(Replayer):
    """A recording replayed into a new one: each call is answered from the old tape, as a `Replayer` answers it, and its
    entry is copied, untouched, onto the new tape (`out`), where a `Recorder` of another store adds its own calls in
    the order they come. So a store can be added to a recorded run without calling Meko again for the stores already
    recorded: the silos on real Meko next to Meko's lane as it was recorded (26 Dec). The old tape is not changed."""

    def __init__(self, path: Path, out: list | None = None):
        super().__init__(path)
        self.out = [] if out is None else out

    def member(self, account: str) -> Relay:
        twin = object.__new__(Relay)
        twin.__dict__.update(self.__dict__)      # the same tape and the same new one
        twin.account, twin.calls, twin.last_search, twin.datapacks = account, [], {}, {}
        twin.context_searches = []
        return twin

    def __getattr__(self, name: str):
        call = Replayer.__getattr__(self, name)            # AttributeError for anything that is not a store's method

        def relayed(*args, **kwargs):
            pos = self.tape["pos"]
            result = call(*args, **kwargs)
            self.out.append(self.tape["entries"][pos])
            return result
        return relayed


def latest_recording(engine: str = "real Meko") -> Path | None:
    """The newest recording of the given engine in `recordings/`, if any."""
    found = []
    for p in RECORDINGS.glob("*.json"):
        try:
            head = json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if head.get("engine") == engine:
            found.append((head.get("recorded_at", ""), p))
    return max(found)[1] if found else None


def demo_recording() -> Path | None:
    """The run the demo opens on: the newest recording on real Meko (`latest_recording`), or, since 27 Dec, the same run
    with the agents in silos and Weller on its own recorded next to it on real Meko, each agent in a Meko conversation
    of its own (`recordings/silos/`, `scripts/record_run.py --silos --weller-alone --real`): the newest such tape that
    ran to the end."""
    latest = latest_recording()
    if latest is None:
        return None
    found = []
    for p in (RECORDINGS / "silos").glob("real-meko-*.json"):
        head = json.loads(p.read_text(encoding="utf-8"))
        if (head.get("silos_on_meko") and head.get("silos_engine") == "real Meko" and head.get("stopped") is None
                and (RECORDINGS / str(head.get("meko_lane_from"))).resolve() == Path(latest).resolve()):
            found.append((head.get("recorded_at", ""), p))
    return max(found)[1] if found else latest


@lru_cache(maxsize=16)
def meko_lane_tape(path: Path) -> Path:
    """The tape Meko's lane comes from: `path` itself, or, for the silos recorded next to a run (`Relay`, 26 Dec), that
    run's tape (`meko_lane_from`), whose ledger on Postgres in Meko and portal screenshots are Meko's lane's."""
    name = json.loads(Path(path).read_text(encoding="utf-8")).get("meko_lane_from")
    return RECORDINGS / name if name else Path(path)

"""Round 13 on Meko Cloud (`docs/HYPOTHESES.md`, H72-H73 and E22; on the second account, H74-H75 and E23): one
period of round 4, seed 501, the first of chain 1, on Meko Cloud instead of Meko local.

    python scripts/round13_cloud.py             # reads MEKO_API_KEY from .env; prints no key
    python scripts/round13_cloud.py --account 2 # the same period on the second account (MEKO_API_KEY_2), H74-H75
    python scripts/round13_cloud.py --account 2 --period 2   # seed 502 after what seed 501 approved there, H104-H107
    python scripts/round13_cloud.py --world 511 # seed 511 on the first account, with the read cache, H108-H111

The Free plan gives an account 1,000 memory searches for its life and the period makes about 252, so it runs once. The
account holds the 10 datapacks the plan allows, so the period writes into four of the account's datapacks that the demo
does not read (`DATAPACKS`); it stops before any search if the two it reads approved memories from are not empty. On
the second account (`DATAPACKS_2`) all four must be empty. Either way it creates no datapack and deletes nothing: it
stops if one is missing. The brakes: it stops at once if Meko answers 402 or 429 or with an error about a limit or a
quota, and before a 321st memory search (`BRAKE`); then there is no summary, only the tape.
Recorded with the `Recorder` (`recordings/round13_cloud/`, which the demo does not pick from) and compared with the
simulator on the same world. The simulator's worlds use IBANs, phones and domains that could be someone's, so the tape
is kept as round 12 publishes them (`round12.public`): numbered placeholders and `.example` domains, numbered in a
fixed order from the world itself, so that `restored` puts them back from the seed alone and the tape replays. Out: `data/round13/cloud_501.json`, with every decision that differs, the case-file reads
that missed a memory the run had written or returned one it had not (E22), and Meko's calls with their times.
The third world (`WORLD`, 23 Dec) runs on the first account, whose searches left do not cover a period, so a read cache
sits in front of the client (`Cached`): a search through a case file that repeats an earlier one, with nothing written
into that case file or promoted in its datapack since, gets what Meko returned then, and is not a memory search.
"""
from __future__ import annotations

import argparse
from collections import Counter
import copy
from dataclasses import asdict
import importlib.util
import json
import os
from pathlib import Path
import re
import statistics
import sys
import time

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from payee_sentinel.context import load_env  # noqa: E402
from payee_sentinel.context import meko  # noqa: E402
from payee_sentinel.context.replay import Recorder  # noqa: E402
from payee_sentinel.evaluate import mean_steps, run, run_chain  # noqa: E402
from payee_sentinel.scenario import generate  # noqa: E402

SEED = 501
DATAPACKS = dict(signals="sentinel-smoke", audit="weller-patterns", patterns="sl-probe-a_case", legit="sl-probe-b_cards")
DATAPACKS_2 = dict(signals="sl-probe-e_shared", audit="meko_default_datapack", patterns="sl-probe-c_code",
                   legit="sl-probe-d_ids")       # the second account's, all four empty when listed on 17 Dec at 12:19
ACCOUNTS = {1: dict(key="MEKO_API_KEY", datapacks=DATAPACKS, empty=("patterns", "legit"), tag="r13cloud",
                    out=f"cloud_{SEED}.json"),
            2: dict(key="MEKO_API_KEY_2", datapacks=DATAPACKS_2, empty=tuple(DATAPACKS_2), tag="r13cloud2",
                    out=f"cloud_{SEED}_account2.json")}
SIMULATOR = dict(stopped=8, money=0.0, frictions=4)        # worked out before the run (docs/HYPOTHESES.md)
LEARNED = dict(patterns_approved=8, lookalikes_approved=4)  # the same, for H74
# Round 4's second period (docs/HYPOTHESES.md H104-H107 and E30, 21 Dec): seed 502 on the second account, whose two
# datapacks of approved memories still hold what seed 501 approved there on 17 Dec, the 8 patterns and 4 look-alikes
# that `carry_learning` carries to the simulator's second period. Worked out before the run, with 292 memory searches.
PERIOD2 = dict(seed=502, after=[501], tag="r13cloud2p2", out="cloud_502_after_501_account2.json", brake=320,
               carried=dict(patterns=8, legit=4),
               simulator=dict(stopped=8, money=0.0, frictions=5, patterns_approved=6, lookalikes_approved=7,
                              mean_steps=2.5))
# A third world (docs/HYPOTHESES.md H108-H111 and E31, 23 Dec): seed 511, the first period of round 4's second chain, on
# the first account, whose two datapacks of approved memories are empty (nothing was approved there on 16 Dec), with
# the read cache (`Cached`). The account has about 241 memory searches left and keeps 50 for January, so the run stops
# before a 191st. Worked out before the run, with 286 memory searches without the cache and 165 with it.
WORLD = dict(seed=511, account=1, tag="r13cloud1w511", out="cloud_511_account1.json", brake=190,
             simulator=dict(stopped=8, money=0.0, frictions=4, patterns_approved=7, lookalikes_approved=9,
                            mean_steps=2.5),
             memory_searches=dict(without_cache=286, with_cache=165, answered_by_cache=121))
BRAKE = 320                     # the most memory searches a run may make (the simulator counts 252 for the period)
TRANSIENT = (500, 502, 503, 504)
STOP = (402, 429)               # a limit or a quota: the searches are for the account's life, so never tried again
# an error about a limit or a quota, `free_tier_limit_reached` among them (docs.mekodata.ai, 28 Dec), but not ?limit=100
QUOTA = re.compile(r"quota|allowance|exceeded|upgrade|limit_reached|(?<![?&\"'\w])limit(?![=\"'\w])", re.I)
PLACEHOLDER = re.compile(r"\[(?:IBAN|phone) \d+, [^\]]+\]")      # as `round12.public` writes them


class Brake(RuntimeError):
    """The run stops: Meko answered with a limit or a quota, or the run has made the most memory searches it may."""


class Patient(meko.MekoClient):
    """Meko Cloud, with up to three more tries of a request that failed in transit or with 5xx (the period makes about
    700 calls; a story run about 200), the brakes (`Brake`), and a note of what each case-file read asked for and got
    back (E22, E23). Until 17 Dec a 429 was tried again too."""
    WAITS = (5, 15, 45)                     # seconds before each new try

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.retries: list[dict] = []
        self.writes: list[dict] = []       # each memory written: datapack, conversation, ids, when
        self.reads: list[dict] = []        # each memory search: datapack, the run_id it passed, the ids it got
        self.brake: int | None = None      # the most memory searches this client may make

    def _again(self, fn, *a, **kw):
        for wait in (*self.WAITS, None):
            try:
                return fn(*a, **kw)
            except (httpx.TransportError, httpx.HTTPStatusError, meko.MekoError) as e:
                status = getattr(getattr(e, "response", None), "status_code", None)
                if status is None and isinstance(e, meko.MekoError):
                    m = re.search(r": (\d{3}) ", str(e))
                    status = int(m[1]) if m else None
                if status in STOP or QUOTA.search(str(e)):
                    raise Brake(f"Meko answered {status}: {str(e)[:200]}") from e
                if wait is None or not (isinstance(e, httpx.TransportError) or status in TRANSIENT):
                    raise
                self.retries.append(dict(at=meko.now_iso(), error=type(e).__name__, status=status))
                time.sleep(wait)

    def _rpc(self, method, params=None):
        return self._again(super()._rpc, method, params)

    def _rest(self, method, path, **kw):
        return self._again(super()._rest, method, path, **kw)

    def _tool(self, agent_id, name, args, summary=""):
        try:
            return super()._tool(agent_id, name, args, summary)
        except meko.MekoError as e:             # a tool's own error comes inside a normal reply, after `_rpc`
            if QUOTA.search(str(e)):
                raise Brake(f"Meko answered: {str(e)[:200]}") from e
            raise

    def memory_add(self, datapack_id, conversation_id, agent_id, text, metadata=None):
        ids = super().memory_add(datapack_id, conversation_id, agent_id, text, metadata)
        self.writes.append(dict(datapack=datapack_id, conversation=conversation_id, ids=ids, t=time.time()))
        return ids

    def memory_search(self, datapack_id, conversation_id, agent_id, query, limit=10, run_id=None):
        if self.brake is not None and len(self.reads) >= self.brake:
            raise Brake(f"{len(self.reads)} memory searches made, the most this run may make")
        hits = super().memory_search(datapack_id, conversation_id, agent_id, query, limit, run_id)
        self.reads.append(dict(datapack=datapack_id, run_id=run_id, query=query, limit=limit,
                               ids=[h.id for h in hits], t=time.time()))
        return hits


class Cache:
    """The third world's read cache (docs/HYPOTHESES.md H108-H111, 23 Dec). A memory search through a case file
    (`run_id`) that repeats an earlier one exactly, the same datapack, case file, query and limit, gets what Meko
    returned then, provided nothing has been written into that case file and nothing promoted in that datapack since.
    Meko returns every memory of a case file each time (E22, E23, E30: 709 reads), so this is the answer it would give
    again; the agents are not changed. A search outside a case file is never kept."""

    def __init__(self):
        self.held: dict[tuple, list] = {}
        self.answered: list[dict] = []     # each read the cache answered: datapack, case file, query, limit, ids, when

    def get(self, datapack_id, run_id, query, limit):
        hits = self.held.get((datapack_id, run_id, query, limit)) if run_id else None
        if hits is None:
            return None
        self.answered.append(dict(datapack=datapack_id, run_id=run_id, query=query, limit=limit,
                                  ids=[h.id for h in hits], t=time.time()))
        return copy.deepcopy(hits)

    def keep(self, datapack_id, run_id, query, limit, hits) -> None:
        if run_id:
            self.held[(datapack_id, run_id, query, limit)] = copy.deepcopy(hits)

    def written(self, datapack_id, conversation_id) -> None:
        for k in [k for k in self.held if k[0] == datapack_id and k[1] == conversation_id]:
            del self.held[k]

    def promoted(self, datapack_id) -> None:
        for k in [k for k in self.held if k[0] == datapack_id]:
            del self.held[k]


class Cached:
    """A store with the read cache (`Cache`) in front of it: `CachedPatient` on Meko Cloud, the simulator in the tests.
    The cache comes before the brake, so a read it answers is no memory search and asks Meko nothing."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.cache = Cache()

    def memory_add(self, datapack_id, conversation_id, agent_id, text, metadata=None):
        self.cache.written(datapack_id, conversation_id)
        return super().memory_add(datapack_id, conversation_id, agent_id, text, metadata)

    def promote(self, datapack_id, memory_ids):
        self.cache.promoted(datapack_id)
        return super().promote(datapack_id, memory_ids)

    def memory_search(self, datapack_id, conversation_id, agent_id, query, limit=10, run_id=None):
        hits = self.cache.get(datapack_id, run_id, query, limit)
        if hits is None:
            hits = super().memory_search(datapack_id, conversation_id, agent_id, query, limit, run_id)
            self.cache.keep(datapack_id, run_id, query, limit, hits)
        return hits


class CachedPatient(Cached, Patient):
    """`Patient` with the read cache in front: the third world's client (`--world 511`)."""


def case_file_reads(writes: list[dict], reads: list[dict]) -> dict:
    """E22: for each read through a case file (`run_id`), the memories written in that case file before it that it did
    not return, and the memories it returned that this run did not write."""
    ours = {i for w in writes for i in w["ids"]}
    missed, foreign, n = [], [], 0
    for r in reads:
        if not r["run_id"]:
            continue
        n += 1
        before = [(i, w["t"]) for w in writes if w["datapack"] == r["datapack"] and w["conversation"] == r["run_id"]
                  and w["t"] < r["t"] for i in w["ids"]]
        got = set(r["ids"])
        lost = [(i, t) for i, t in before if i not in got]
        if lost and len(r["ids"]) < r["limit"]:
            missed.append(dict(query=r["query"], written_before=len(before), returned=len(r["ids"]), missed=len(lost),
                               seconds_since_write=sorted(round(r["t"] - t, 1) for _, t in lost)))
        if got - ours:
            foreign.append(dict(query=r["query"], not_written_by_this_run=len(got - ours)))
    return dict(case_file_reads=n, reads_that_missed=missed, reads_with_foreign_memories=foreign)


def _public():
    spec = importlib.util.spec_from_file_location("round12", ROOT / "scripts" / "round12.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def world_names(world) -> tuple[dict[str, str], list[str]]:
    """The placeholders `round12.public` gives the world's IBANs and phones, in the order they appear in the world's
    own dump (its suppliers, then its events), and the world's domains, longest first."""
    public, names = _public(), {}
    dump = json.dumps([asdict(v) for v in world.vendors.values()] + [e.data for e in world.events], sort_keys=True,
                      default=str, ensure_ascii=False)
    public.public(dump, names)
    return names, sorted({m.group(1) for m in public.HOST.finditer(dump)}, key=len, reverse=True)


def _each_text(x, f):
    if isinstance(x, dict):
        return {k: _each_text(v, f) for k, v in x.items()}
    if isinstance(x, list):
        return [_each_text(v, f) for v in x]
    return f(x) if isinstance(x, str) else x


def published(tape: dict, world) -> dict:
    """The tape as it goes into the repository: what Meko returned and the calls' notes, with the world's IBANs and
    phones numbered and its domains ending in `.example`. The keys the replay compares hold none of them."""
    public, (names, _) = _public(), world_names(world)
    out, known = copy.deepcopy(tape), len(names)
    for e in out["entries"]:
        e["result"] = _each_text(e["result"], lambda t: public.public(t, names))
        e["calls"] = _each_text(e["calls"], lambda t: public.public(t, names))
    assert len(names) == known, "a number that is not the world's: it could not be put back"
    return out


def restored(tape: dict, world) -> dict:
    """`published` undone, from the seed alone: the tape as Meko returned it, for the replay."""
    names, hosts = world_names(world)
    back = {v: k for k, v in names.items()}

    def undo(t: str) -> str:
        t = PLACEHOLDER.sub(lambda m: back.get(m.group(0), m.group(0)), t)
        for h in hosts:
            t = t.replace(h + ".example", h)
        return t
    out = copy.deepcopy(tape)
    for e in out["entries"]:
        e["result"], e["calls"] = _each_text(e["result"], undo), _each_text(e["calls"], undo)
    return out


def writeup_reads(entries: list[dict]) -> dict:
    """E22, worked out after the run from its tape: the searches that were not case-file reads. A case file holds one
    supplier, so these are the reads whose results name more than one: the auditor's, before writing up a confirmed
    case (`vendor_types` in `evaluate.run`, the top 30 of the signals datapack by meaning until 16 Dec). For each, how
    many results were about the supplier asked for, and how many were written before the run."""
    ours = {i for e in entries if e["method"] == "memory_add" for i in e["result"] or []}
    out = []
    for e in entries:
        if e["method"] != "memory_search":
            continue
        hits = [h["__hit__"] for h in e["result"] or []]
        if len({(h.get("metadata") or {}).get("vendor_id") for h in hits}) < 2:
            continue
        vendor = re.search(r"vendor (V\d+)", e["key"])[1]
        out.append(dict(vendor=vendor, agent=e["calls"][0]["agent_id"] if e["calls"] else None, results=len(hits),
                        about_the_supplier=sum((h.get("metadata") or {}).get("vendor_id") == vendor for h in hits),
                        written_before_the_run=sum(h["id"] not in ours for h in hits)))
    return dict(reads=len(out), results=sum(r["results"] for r in out),
                about_the_supplier=sum(r["about_the_supplier"] for r in out),
                written_before_the_run=sum(r["written_before_the_run"] for r in out), each=out)


def frictions(r) -> int:
    return r.fp_holds + r.blocked_legit_changes + r.false_freezes


def outcome(r) -> dict:
    return dict(attacks=len(r.attacks), stopped=sum(a.stopped for a in r.attacks), money=round(r.loss, 2),
                frictions=frictions(r), patterns_approved=r.patterns_promoted, lookalikes_approved=r.legit_promoted,
                cases=[dict(case=a.id, kind=a.kind, stage=a.stage, stopped=a.stopped, loss=round(a.loss_eur, 2),
                            hours_before_target=a.hours_before_target, steps_before=a.steps_before,
                            first=a.actions[:1]) for a in r.attacks])


def compare(sim, real) -> dict:
    keys = lambda r: {(f["kind"], f["vendor"], f["at"]): f for f in r.frictions_log}  # noqa: E731
    a, b = keys(sim), keys(real)
    return dict(attacks=[dict(case=x.id, kind=x.kind, simulator=x.stage, meko_cloud=y.stage,
                              simulator_loss=round(x.loss_eur, 2), meko_cloud_loss=round(y.loss_eur, 2),
                              simulator_first=x.actions[:1], meko_cloud_first=y.actions[:1])
                         for x, y in zip(sim.attacks, real.attacks)
                         if (x.stage, x.stopped, round(x.loss_eur, 2)) != (y.stage, y.stopped, round(y.loss_eur, 2))],
                only_on_meko_cloud=[b[k] for k in sorted(b.keys() - a.keys())],
                only_on_simulator=[a[k] for k in sorted(a.keys() - b.keys())])


def verdicts(sim: dict, real: dict) -> dict:
    same = [(c["case"], c["stage"], c["stopped"]) for c in sim["cases"]] == \
           [(c["case"], c["stage"], c["stopped"]) for c in real["cases"]]
    return {"H72": dict(holds=same and real["stopped"] == sim["stopped"] and real["money"] == 0,
                        stopped=real["stopped"], money=real["money"]),
            "H73": dict(holds=abs(real["frictions"] - sim["frictions"]) <= 1, frictions=real["frictions"])}


def verdicts_2(sim: dict, real: dict) -> dict:
    """H74 and H75 (docs/HYPOTHESES.md), for the second account's run: it learns as the simulator does, within one
    pattern and one look-alike, and H72 and H73 hold again."""
    v = verdicts(sim, real)
    p, lk = real["patterns_approved"], real["lookalikes_approved"]
    return {"H74": dict(holds=LEARNED["patterns_approved"] - 1 <= p <= LEARNED["patterns_approved"]
                        and LEARNED["lookalikes_approved"] - 1 <= lk <= LEARNED["lookalikes_approved"],
                        patterns=p, lookalikes=lk),
            "H75": dict(holds=v["H72"]["holds"] and v["H73"]["holds"], stopped=real["stopped"], money=real["money"],
                        frictions=real["frictions"])}


def steps(r) -> dict:
    """Steps before the theft, attack by attack, and their mean over the attacks stopped before money moved (H107)."""
    return dict(per_attack={a.id: a.steps_before for a in r.attacks}, mean=mean_steps(r.attacks))


def verdicts_p2(sim: dict, real: dict, real_steps: dict, want: dict | None = None) -> dict:
    """H104-H107 (docs/HYPOTHESES.md): the second period against the simulator's. H104 is H72's test and H105 is H73's;
    H106 allows one pattern and one look-alike fewer than the simulator; H107 asks for a mean at most a quarter of a
    step below the simulator's. `want`: what the simulator gives, worked out before the run."""
    v, want = verdicts(sim, real), want or PERIOD2["simulator"]
    p, lk, mean = real["patterns_approved"], real["lookalikes_approved"], real_steps["mean"]
    return {"H104": dict(holds=v["H72"]["holds"], stopped=real["stopped"], money=real["money"]),
            "H105": dict(holds=v["H73"]["holds"], frictions=real["frictions"]),
            "H106": dict(holds=want["patterns_approved"] - 1 <= p <= want["patterns_approved"]
                         and want["lookalikes_approved"] - 1 <= lk <= want["lookalikes_approved"],
                         patterns=p, lookalikes=lk),
            "H107": dict(holds=mean is not None and mean >= want["mean_steps"] - 0.25, mean_steps=mean)}


def verdicts_world(sim: dict, real: dict, real_steps: dict) -> dict:
    """H108-H111 (docs/HYPOTHESES.md): the third world against the simulator's, with H104-H107's tests and the figures
    worked out for seed 511 (`WORLD`)."""
    v = verdicts_p2(sim, real, real_steps, WORLD["simulator"])
    return {new: v[old] for new, old in (("H108", "H104"), ("H109", "H105"), ("H110", "H106"), ("H111", "H107"))}


def first_collective_reads(entries: list[dict], ids: dict[str, str]) -> dict:
    """E30, from the tape: how many approved memories the period's first read of the collective memory returned in
    the datapacks of patterns and of look-alikes (the 8 and 4 of 17 Dec, if they carried over)."""
    out = {}
    for k in ("patterns", "legit"):
        for e in entries:
            calls = e.get("calls") or []
            calls = json.loads(calls) if isinstance(calls, str) else calls
            if e["method"] == "collective" and calls and calls[0].get("datapack") == ids[k]:
                res = json.loads(e["result"]) if isinstance(e["result"], str) else e["result"]
                out[k] = len(res or [])
                break
    return out


def ready(inner, datapacks: dict[str, str], empty, carried: dict[str, int] | None = None) -> dict[str, str]:
    """The datapacks' ids, before anything is written or searched. The run stops if one is missing (it creates no
    datapack), if one of those that must be empty holds a memory, approved or not, or, for the second period, if a
    datapack of approved memories does not hold exactly what the first period approved there (`carried`)."""
    listed = inner._rest("GET", "/datapacks?limit=100")
    items = listed.get("items", []) if isinstance(listed, dict) else listed or []
    missing = sorted(set(datapacks.values()) - {i.get("datapack_name") for i in items})
    if missing:
        sys.exit(f"not in this account: {', '.join(missing)}: stop, no datapack is created")
    ids = {k: inner.ensure_datapack(name) for k, name in datapacks.items()}
    for k in empty:
        if inner.promoted_list(ids[k]) or inner.memory_list(ids[k]):
            sys.exit(f"{datapacks[k]} is not empty: stop before any search")
    for k, n in (carried or {}).items():
        held = len(inner.promoted_list(ids[k]))
        if held != n:
            sys.exit(f"{datapacks[k]} holds {held} approved memories, not the {n} the first period approved: stop "
                     f"before any search")
    return ids


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Round 13 on Meko Cloud: one period of round 4")
    parser.add_argument("--account", type=int, choices=sorted(ACCOUNTS), default=1)
    parser.add_argument("--period", type=int, choices=(1, 2), default=1,
                        help="2: seed 502 after what seed 501 approved on the second account (H104-H107)")
    parser.add_argument("--world", type=int, choices=(WORLD["seed"],),
                        help="511: the first period of round 4's second chain, on the first account, with the read "
                             "cache (H108-H111)")
    args = parser.parse_args(argv)
    n, p2, w = args.account, args.period == 2, args.world is not None
    if p2 and n != 2:
        sys.exit("the second period runs on the second account, which holds what the first one approved")
    if w and (p2 or n != WORLD["account"]):
        sys.exit("world 511 runs on its own, on the first account, whose datapacks of approved memories are empty")
    seed, after = (PERIOD2["seed"], PERIOD2["after"]) if p2 else (WORLD["seed"], []) if w else (SEED, [])
    account = ACCOUNTS[n]
    datapacks = account["datapacks"]
    load_env()
    assert not meko.LOCAL, "this is the Meko Cloud run: unset MEKO_MCP_URL and MEKO_API_URL"
    key = os.environ.get(account["key"], "")
    if not key.startswith("mko_tkn_"):
        sys.exit(f"{account['key']} is not in .env (it starts with mko_tkn_)")
    inner = (CachedPatient if w else Patient)(api_key=key, timeout=120.0, collective_window=20)
    ids = ready(inner, datapacks, () if p2 else account["empty"],     # approved memories are read from patterns
                PERIOD2["carried"] if p2 else None)                      # and legit
    before = {k: len(inner.memory_list(ids[k])) for k in ("signals", "audit")}
    inner.calls.clear()
    inner.brake = PERIOD2["brake"] if p2 else WORLD["brake"] if w else BRAKE
    name = PERIOD2["tag"] if p2 else WORLD["tag"] if w else account["tag"]
    began, tag = time.strftime("%Y-%m-%d %H:%M"), f"{name}-{int(time.time())}"
    store, real, crashed = Recorder(inner, "real Meko"), None, None
    try:
        real = run(generate(seed), "learning2", store, True, 0.7, datapacks=datapacks, case_files=True)
    except Exception as e:                     # keep the tape and say where it stopped
        crashed = f"{type(e).__name__}: {str(e)[:300]}"
        raise
    finally:
        tape = store.save(ROOT / "recordings" / "round13_cloud" / f"real-meko-{time.strftime('%Y-%m-%d')}-{tag}.json",
                          tag, round13_cloud=dict(seed=seed, after=after, mode="learning2", best_practices=True,
                                                  compliance=0.7, case_files=True, collective_window=20,
                                                  datapacks=datapacks, account=n, brake=inner.brake, read_cache=w),
                          crashed=crashed, retries=inner.retries, memory_searches=len(inner.reads),
                          **({"answered_by_cache": len(inner.cache.answered)} if w else {}))
        raw = json.loads(tape.read_text(encoding="utf-8"))
        tape.write_text(json.dumps(published(raw, generate(seed)), indent=1, default=str), encoding="utf-8",
                        newline="\n")
        print(f"tape: {tape.relative_to(ROOT)} ({len(store.entries)} calls; {len(inner.reads)} memory searches; "
              + (f"{len(inner.cache.answered)} reads answered by the cache; " if w else "")
              + f"crashed: {crashed})", flush=True)
    sim = run_chain(after + [seed], "learning2", True, 0.7)[-1]
    ms = [c.latency_ms for c in inner.calls if c.latency_ms is not None]
    by_tool = Counter(c.tool for c in inner.calls)
    rows = dict(meko_cloud=outcome(real), simulator=outcome(sim))
    summary = dict(began=began, ended=time.strftime("%Y-%m-%d %H:%M"), seed=seed, engine="Meko Cloud (mcp.mekodata.ai)",
                   account=n, tape=str(tape.relative_to(ROOT)).replace("\\", "/"), datapacks=datapacks,
                   memories_already_there=before, rows=rows, worked_out_before=SIMULATOR,
                   verdicts=(verdicts_p2(rows["simulator"], rows["meko_cloud"], steps(real)) if p2 else
                             verdicts_world(rows["simulator"], rows["meko_cloud"], steps(real)) if w else
                             (verdicts_2 if n == 2 else verdicts)(rows["simulator"], rows["meko_cloud"])),
                   differences=compare(sim, real), e22=case_file_reads(inner.writes, inner.reads),
                   reads_naming_more_than_one_supplier=writeup_reads(raw["entries"]), retries=inner.retries,
                   memory_searches=by_tool.get("memory_search", 0), calls=sum(by_tool.values()),
                   calls_by_tool=dict(by_tool),
                   call_ms=dict(median=statistics.median(ms), p95=sorted(ms)[int(0.95 * len(ms)) - 1], max=max(ms))
                   if ms else None)
    if n == 2:
        summary["worked_out_before"] = dict(SIMULATOR, **LEARNED)
    if p2:                                     # H104-H107 and E30
        summary.update(after=after, worked_out_before=PERIOD2["simulator"], datapack_ids=ids,
                       steps=dict(meko_cloud=steps(real), simulator=steps(sim)),
                       e30_first_collective_reads=first_collective_reads(raw["entries"], ids))
    if w:                                      # H108-H111 and E31
        summary.update(worked_out_before=WORLD["simulator"], datapack_ids=ids,
                       steps=dict(meko_cloud=steps(real), simulator=steps(sim)),
                       read_cache=dict(memory_searches=len(inner.reads), answered_by_cache=len(inner.cache.answered),
                                       worked_out_before=WORLD["memory_searches"]))
    out = ROOT / "data" / "round13" / (PERIOD2["out"] if p2 else WORLD["out"] if w else account["out"])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=1, default=str), encoding="utf-8", newline="\n")
    print(json.dumps({k: summary[k] for k in ("verdicts", "differences", "e22", "retries", "memory_searches", "calls",
                                              "call_ms", "read_cache") if k in summary}, indent=1, default=str)[:4000])


if __name__ == "__main__":
    main()

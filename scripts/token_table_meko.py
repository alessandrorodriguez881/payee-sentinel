"""Tokens on real Meko (docs/HYPOTHESES.md, "Tokens on real Meko", H115-H118 and E33): the demo's five stops, each read
back from Meko Cloud by the agent's own search, and the trace built from Meko's reply, billed by Groq.

    python scripts/token_table_meko.py --dry-run   # the simulator in Meko's place: the plan and the counts; no key
    python scripts/token_table_meko.py             # Meko Cloud's second account (MEKO_API_KEY_2) and Groq

What a live run does, in this order:
1. Before writing anything, it lists the second account's datapacks and finds `sl-probe-e_shared`, one the demo does not
   read (it creates no datapack and deletes nothing). It reads Meko's own metrics for each of the account's datapacks
   (`GET /datapacks/{id}/metrics`, the numbers Meko Cloud's datapack page leads with), and stops if, counting every
   search those metrics show against the account's 1,000, fewer than 60 could be left.
2. The demo story on the offline simulator, as `tokens.demo_items` runs it, keeping what each company's agents write in
   their run's conversation (the memories they read back by search) and the search behind each of the five stops.
3. For each company, a new conversation in `sl-probe-e_shared` that receives those memories in the same order, with the
   same text and metadata; at each stop, once, the agent's own search: its query, limit 50, the conversation as
   `run_id`, as the demo searches on real Meko since 12 Dec.
4. The demo's own code filters Meko's reply (`Memory.signals`), `Reader.facts` writes the trace, and gpt-oss-120b on
   Groq (GROQ_API_KEY) explains each trace once, as `scripts/token_table.py --groq` did on 23 Dec at 02:37: the input
   tokens are what Groq bills.
5. Meko's metrics again. It writes `data/tokens/meko_cloud.json`, the tape of its Meko calls (`recordings/tokens/`,
   replayed by `tests/test_tokens_meko.py` with no key) and the section of `docs/TOKENS.md` on real Meko.

The brakes: 5 memory searches at most, one per stop, none tried again; it stops at once if Meko answers 402 or 429 or
with an error about a limit or a quota. It prints no key.
"""
from __future__ import annotations

import argparse
import copy
from datetime import datetime
import json
import os
from pathlib import Path
import re
import sys
import time
from unittest import mock

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from payee_sentinel import tokens  # noqa: E402
from payee_sentinel.agents import Memory  # noqa: E402
from payee_sentinel.context import load_env  # noqa: E402
from payee_sentinel.context.local import LocalMeko  # noqa: E402
from payee_sentinel.context.replay import Recorder  # noqa: E402
from payee_sentinel.reader import EXPLAIN_SYSTEM, Reader  # noqa: E402
from payee_sentinel.story import BUYER, BUYER2, CHAPTERS, Story  # noqa: E402

RUN_ID = "tokens23"                 # the story's run id, fixed so that the tape replays
DATAPACK = "sl-probe-e_shared"      # the second account's; the demo does not read it
SEARCHES = 5                        # one per stop, none tried again
ACCOUNT_SEARCHES = 1000             # what the Free plan gave the account, for its life
KEEP = 50 + SEARCHES + 5            # 50 kept for January, this run's 5 and 5 to spare
STOP = (402, 429)                   # a limit or a quota: the searches are for the account's life, so never tried again
QUOTA = re.compile(r"quota|allowance|exceeded|upgrade|(?<![?&\"'\w])limit(?![=\"'\w])", re.I)   # not ?limit=100
JSON_OUT = ROOT / "data" / "tokens" / "meko_cloud.json"
TAPES = ROOT / "recordings" / "tokens"
METRICS = ("total_requests", "tokens_saved_total", "tokens_if_raw_total", "savings_pct", "score_high_total",
           "score_mid_total", "score_low_total", "memory_chunk_count", "memory_bytes", "kb_chunk_count",
           "kb_file_count", "conversation_count")
SECTION = "## On real Meko"         # where docs/TOKENS.md's section on this run starts

TAPE: list[dict] = []               # the story's memory writes and searches on the simulator, in order


class Tap(LocalMeko):
    """The simulator, keeping in order every memory the story writes and every memory search it makes."""

    def memory_add(self, datapack_id, conversation_id, agent_id, text, metadata=None):
        ids = super().memory_add(datapack_id, conversation_id, agent_id, text, metadata)
        TAPE.append(dict(op="add", store=id(self), datapack=datapack_id, conversation=conversation_id, agent=agent_id,
                         text=text, metadata=copy.deepcopy(metadata), ids=list(ids)))
        return ids

    def memory_search(self, datapack_id, conversation_id, agent_id, query, limit=10, run_id=None):
        hits = super().memory_search(datapack_id, conversation_id, agent_id, query, limit=limit, run_id=run_id)
        TAPE.append(dict(op="search", store=id(self), datapack=datapack_id, agent=agent_id, query=query, limit=limit,
                         run_id=run_id, hits=copy.deepcopy(hits)))
        return hits


class Reply:
    """A store that answers a search with a given reply, so that the demo's own code (`Memory.signals`) filters it."""

    def __init__(self, hits):
        self.hits = hits

    def ensure_datapack(self, name, description=""):
        return name

    def conversation_create(self, datapack_id, agent_id, title, metadata=None):
        return "run"

    def memory_search(self, *args, **kwargs):
        return list(self.hits)


def agent_reads(hits, lane, agent: str, vendor_id: str, now: datetime) -> list:
    """What the agent keeps of a search's reply: the demo's own filter (the run's memories, the supplier's signals in
    the look-back window and since its last closed case)."""
    mem = Memory(Reply(hits), lane.mem.mode, lane.vendors, lane.mem.run_id, run_filter=True)
    return mem.signals(agent, vendor_id, now)


def plan() -> list[dict]:
    """The demo story on the simulator, as `tokens.demo_items` runs it. For each company: the memories its run's
    conversation received, in order, and for each of its stops the decision and the search behind it."""
    TAPE.clear()
    with mock.patch("payee_sentinel.story.LocalMeko", Tap):   # week 3's simulated accounts, tapped too
        story = Story(Tap, run_id=RUN_ID)
        for ch in CHAPTERS:
            story.advance()
            if ch.key == "audit":
                story.promote("V001")
    companies = []
    for company, lane in ((BUYER, story.lanes["learning2"]), (BUYER2, story.act["consortium"])):
        mem, me = lane.mem, id(lane.store)
        conv = mem._run_conv
        assert conv, f"{company}: no run conversation"
        writes = [dict(seq=i, agent=t["agent"], text=t["text"], metadata=t["metadata"], sim_id=t["ids"][0])
                  for i, t in enumerate(TAPE) if t["op"] == "add" and t["store"] == me
                  and t["datapack"] == mem.signals_dp and t["conversation"] == conv]
        stops = []
        for d in lane.log:
            if d["outcome"] == "allow" or d["agent"] == "auditor":   # as tokens.demo_items
                continue
            wrote = next(i for i, t in enumerate(TAPE) if t["op"] == "add" and t["store"] == me
                         and t["datapack"] == mem.audit_dp and (t["metadata"] or {}).get("kind") == "decision"
                         and t["metadata"]["vendor_id"] == d["vendor_id"] and t["metadata"]["at"] == d["at"].isoformat()
                         and t["metadata"]["what"] == d["what"])
            want = {s.memory_id for s in d["signals"]}
            query = mem.query(d["vendor_id"])
            seq = max(i for i, t in enumerate(TAPE[:wrote]) if t["op"] == "search" and t["store"] == me
                      and t["datapack"] == mem.signals_dp and t["agent"] == d["agent"] and t["query"] == query
                      and want <= {h.id for h in t["hits"]})
            found = TAPE[seq]
            kept = agent_reads(found["hits"], lane, d["agent"], d["vendor_id"], d["at"])
            assert [s.memory_id for s in kept] == [s.memory_id for s in d["signals"]], \
                f"{company} {d['at']}: the demo's filter on the simulator's reply does not give the decision's signals"
            vendor = lane.vendors[d["vendor_id"]].name
            stops.append(dict(seq=seq, decision=d, vendor=vendor, agent=d["agent"], query=query, limit=found["limit"],
                              label=f"{company.split()[0]}, {d['at']:%a %d %b %H:%M}: {d['what']} ({vendor})",
                              sim_hits=found["hits"], sim_facts=Reader.facts(d, vendor)))
        last = max(s["seq"] for s in stops)
        companies.append(dict(company=company, lane=lane, conversation=conv, stops=stops,
                              writes=[w for w in writes if w["seq"] < last]))
    return companies


class Brake(Exception):
    """Meko answered with a limit or a quota, or the run reached its searches."""


class Braked:
    """The client with the brakes: at most `limit` memory searches, and a stop at a quota error."""

    def __init__(self, inner, limit: int):
        self.inner, self.limit, self.searches = inner, limit, 0

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def _guard(self, call, *args, **kwargs):
        try:
            return call(*args, **kwargs)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in STOP:
                raise Brake(f"Meko answered {exc.response.status_code}") from None
            raise
        except Exception as exc:
            if QUOTA.search(str(exc)):
                raise Brake(f"Meko said: {str(exc)[:200]}") from None
            raise

    def conversation_create(self, *args, **kwargs):
        return self._guard(self.inner.conversation_create, *args, **kwargs)

    def memory_add(self, *args, **kwargs):
        return self._guard(self.inner.memory_add, *args, **kwargs)

    def memory_search(self, *args, **kwargs):
        if self.searches >= self.limit:
            raise Brake(f"the run has made its {self.limit} memory searches")
        self.searches += 1
        return self._guard(self.inner.memory_search, *args, **kwargs)


def replay(store, companies: list[dict], datapack_id: str, title: str) -> list[dict]:
    """Each company's run conversation, written again in `datapack_id` through `store`, and each stop's search on it."""
    out = []
    for c in companies:
        conv = store.conversation_create(datapack_id, "sentinel", f"{title}: {c['company']}, the run's conversation")
        pending = list(c["writes"])
        meko_ids: dict[str, str] = {}
        for stop in c["stops"]:
            while pending and pending[0]["seq"] < stop["seq"]:
                w = pending.pop(0)
                ids = store.memory_add(datapack_id, conv, w["agent"], w["text"], w["metadata"])
                meko_ids[w["sim_id"]] = ids[0] if ids else ""
            t0 = time.perf_counter()
            hits = store.memory_search(datapack_id, conv, stop["agent"], stop["query"], limit=stop["limit"],
                                       run_id=conv)
            ms = round((time.perf_counter() - t0) * 1000)
            d = stop["decision"]
            kept = agent_reads(hits, c["lane"], d["agent"], d["vendor_id"], d["at"])
            out.append(dict(stop=stop, company=c["company"], conversation=conv, held=len(meko_ids), hits=hits, ms=ms,
                            kept=kept, facts=Reader.facts(dict(d, signals=kept), stop["vendor"]),
                            written=dict(meko_ids)))
    return out


def same_signals(a: list, b: list) -> bool:
    key = lambda s: (s.type, s.vendor_id, s.at, s.agent, s.detail, tuple(s.evidence))   # noqa: E731
    return sorted(map(key, a)) == sorted(map(key, b))


def metrics(client, datapacks: list[dict]) -> dict:
    """Meko's own numbers for each datapack (`GET /datapacks/{id}/metrics`), the fields its datapack page leads with."""
    out = {}
    for dp in datapacks:
        res = client._http.get(f"{client_api()}/datapacks/{dp['datapack_id']}/metrics", headers=client._headers(False))
        res.raise_for_status()
        data = res.json().get("data") or {}
        activity = {}
        for day in data.get("daily_activity") or []:
            activity[day["date"]] = {k: day.get(k, 0) for k in ("memory", "hybrid", "kb")}
        out[dp["datapack_name"]] = dict({k: data.get(k) for k in METRICS}, grant=dp.get("grant"),
                                        datapack_id=dp["datapack_id"], daily_activity=activity)
    return out


def client_api() -> str:
    from payee_sentinel.context.meko import API_URL
    return API_URL


def searches_counted(m: dict) -> int:
    """Every search Meko's metrics show on the account's own datapacks, plus those in datapacks shared with it (where
    another account's count too: an upper bound)."""
    return sum(n for dp in m.values() for day in dp["daily_activity"].values() for n in day.values())


def tokenizer_count():
    enc = tokens.tokenizer()
    return (lambda text: len(enc.encode(text))) if enc else (lambda text: None), (enc.name if enc else None)


def summary(companies, replies, count) -> list[dict]:
    rows = []
    for r in replies:
        stop = r["stop"]
        rows.append(dict(label=stop["label"], company=r["company"], query=stop["query"], limit=stop["limit"],
                         held=r["held"], returned=len(r["hits"]), ms=r["ms"],
                         returned_text_tokens=count("\n".join(h.text for h in r["hits"])),
                         kept=len(r["kept"]), sim_kept=len(stop["decision"]["signals"]),
                         same_as_simulator=same_signals(r["kept"], stop["decision"]["signals"]),
                         every_memory_returned=sorted(h.id for h in r["hits"]) == sorted(
                             m for m in r["written"].values()),
                         memory_ids=[s.memory_id for s in r["kept"]],
                         trace_text_tokens=count(r["facts"]), sim_trace_text_tokens=count(stop["sim_facts"]),
                         facts=r["facts"]))
    return rows


def measure(store, datapack_id: str, reader, old: dict, title: str, pause: float = tokens.GROQ_PAUSE,
            wait=time.sleep, companies: list[dict] | None = None) -> tuple[dict, list[dict]]:
    """The memories written again, the five searches, the traces and Groq's bill for each: the measure itself, the same
    on Meko Cloud (live), on the simulator (dry run, tests) and from the tape (tests). `old` is the run of 23 Dec at
    02:37 (`data/tokens/groq.json`), whose figures each row keeps."""
    companies = companies if companies is not None else plan()
    count, enc = tokenizer_count()
    replies = replay(store, companies, datapack_id, title)
    rows = summary(companies, replies, count)
    before = {it["label"]: it["tokens"] for it in old["items"]}
    for r in rows:
        r["at_0237"] = before.get(r["label"])
    runs = explain(rows, replies, reader, pause, wait) if reader is not None else []
    return dict(model=getattr(reader, "model", None), tokenizer=enc, run_id=RUN_ID, rows=rows, runs=runs,
                memories_written=sum(len(c["writes"]) for c in companies), memory_searches=len(replies),
                verdicts=verdicts(rows, runs, old) if runs else {}, groq_0237=old["when"],
                spent_at_list_price=round(sum(r.get("cost", 0) for r in runs), 6)), replies


def dry_run() -> int:
    """On the simulator, no key and no call: what a live run would write and search, and the tokenizer's counts."""
    store = LocalMeko()
    old = json.loads(tokens.GROQ_JSON.read_text(encoding="utf-8"))
    m, _ = measure(store, store.ensure_datapack(DATAPACK), None, old, "token measure (dry run)")
    print(f"{m['memories_written']} memories to write, {m['memory_searches']} memory searches "
          f"(tokenizer: {m['tokenizer']})")
    for r in m["rows"]:
        print(f"- {r['label']}: held {r['held']}, returned {r['returned']} ({r['returned_text_tokens']} tokens of "
              f"text), kept {r['kept']} (simulator {r['sim_kept']}, same {r['same_as_simulator']}, every memory "
              f"returned {r['every_memory_returned']}); trace {r['trace_text_tokens']} tokens of text "
              f"(simulator's trace {r['sim_trace_text_tokens']}; billed at 02:37 {r['at_0237']['meko']})")
    return 0


def explain(rows: list[dict], replies: list[dict], reader, pause: float, wait=time.sleep) -> list[dict]:
    """gpt-oss-120b on Groq explains each trace once, as the demo's auditor asks (`GroqReader.explain_facts`)."""
    runs = []
    for i, (row, r) in enumerate(zip(rows, replies)):
        if i:
            wait(pause)
        stop = r["stop"]
        ids = {s.memory_id for s in r["kept"] if s.memory_id}
        t0 = time.perf_counter()
        res = reader.explain_facts(r["facts"], ids, f"{stop['vendor']}: {stop['decision']['what']}",
                                   system=EXPLAIN_SYSTEM)
        run = dict(item=row["label"], seconds=round(time.perf_counter() - t0, 1), note=res.note)
        billed = res.usage.get("input_tokens")
        if billed:
            run.update(input_tokens=billed, output_tokens=res.usage.get("output_tokens", 0),
                       cost=round(tokens.groq_cost(res.usage), 6), kept=len(res.items), dropped=len(res.dropped),
                       sentences=res.items, dropped_why=[why for _, why in res.dropped])
            if row["trace_text_tokens"] is not None:
                run["overhead"] = billed - row["trace_text_tokens"]
        runs.append(run)
    return runs


def verdicts(rows: list[dict], runs: list[dict], before: dict) -> dict:
    """H115-H118 (docs/HYPOTHESES.md, "Tokens on real Meko"), against the run of 23 Dec at 02:37
    (`data/tokens/groq.json`) for the simulator's traces and the records, whose text has not changed."""
    billed = [r.get("input_tokens") for r in runs]
    old = {it["label"]: it["tokens"] for it in before["items"]}
    every = all(billed) and all(r["label"] in old for r in rows)
    out = dict(H115=all(r["every_memory_returned"] for r in rows),
               H116=all(r["same_as_simulator"] for r in rows),
               H117=(all(abs(b - old[r["label"]]["meko"]) <= 0.03 * old[r["label"]]["meko"]
                         for b, r in zip(billed, rows)) if every else None))
    if every:
        meko = sum(billed)
        vendor = sum(old[r["label"]]["vendor"] for r in rows)
        every_record = sum(old[r["label"]]["all"] for r in rows)
        out["H118"] = (all(b < old[r["label"]]["vendor"] < old[r["label"]]["all"] for b, r in zip(billed, rows))
                       and every_record >= 2 * meko and vendor >= 1.25 * meko)
        out["sums"] = dict(meko=meko, vendor=vendor, all=every_record,
                           simulator=sum(old[r["label"]]["meko"] for r in rows))
    else:
        out["H118"] = None
    return out


def listed(client) -> list[dict]:
    got = client._rest("GET", "/datapacks?limit=100")
    if isinstance(got, list):
        return got
    for key in ("items", "datapacks", "data"):
        if isinstance((got or {}).get(key), list):
            return got[key]
    return next((v for v in (got or {}).values() if isinstance(v, list)), [])


def live(args, client=None, groq_client=None) -> int:
    """`client` and `groq_client` stand in for Meko Cloud and Groq in the tests."""
    if client is None:
        load_env()
        os.environ.pop("MEKO_API_KEY", None)       # the first account is not used here
        key = os.environ.get("MEKO_API_KEY_2", "")
        if not key.startswith("mko_tkn_"):
            print("This needs MEKO_API_KEY_2, the second account's key (in .env). Nothing was run.")
            return 2
        if not os.environ.get("GROQ_API_KEY"):
            print("This needs GROQ_API_KEY (in .env). Nothing was run.")
            return 2
    if tokens.tokenizer() is None:
        print("This needs tiktoken with gpt-oss's tokenizer (o200k_harmony). Nothing was run.")
        return 2
    from payee_sentinel.reader import GroqReader
    if client is None:
        from payee_sentinel.context.meko import MekoClient
        client = MekoClient(api_key=key)
    datapacks = listed(client)
    mine = next((d for d in datapacks if d.get("datapack_name") == DATAPACK and d.get("grant") == "owner"), None)
    if mine is None:
        print(f"The second account has no datapack named {DATAPACK}; this run creates none. Nothing was written.")
        return 2
    before = metrics(client, datapacks)
    counted = searches_counted(before)
    left = ACCOUNT_SEARCHES - counted
    print(f"Meko's metrics show {counted} searches in the account's datapacks (the shared one included): at most "
          f"{left} of its {ACCOUNT_SEARCHES:,} left")
    if left < KEEP:
        print(f"Fewer than {KEEP} could be left: the run stops before writing anything.")
        return 2
    companies = plan()
    stamp = datetime.now()
    tape = Recorder(client, "real Meko", "second")
    braked = Braked(tape, SEARCHES)
    tape_path = args.tapes / f"real-meko-{stamp:%Y-%m-%d}-tokens.json"
    groq_client = groq_client or httpx.Client(timeout=120)
    limits: dict[str, str] = {}
    groq_client.event_hooks = {"response": [lambda res: limits.update(
        {k: res.headers[k] for k in tokens.LIMIT_HEADERS if k in res.headers})]}
    reader = GroqReader(client=groq_client)
    old = json.loads(tokens.GROQ_JSON.read_text(encoding="utf-8"))
    try:
        m, _ = measure(braked, mine["datapack_id"], reader, old, f"token measure {stamp:%d %b %Y %H:%M}",
                       pause=args.pause, companies=companies)
    except Brake as exc:
        tape.save(tape_path, RUN_ID, tokens_meko=dict(crashed=str(exc), searches=braked.searches))
        print(f"Stopped: {exc}. The tape so far: {tape_path}")
        return 3
    tape.save(tape_path, RUN_ID, tokens_meko=dict(datapack=DATAPACK, account=2, searches=braked.searches))
    after = metrics(client, datapacks)
    m.update(when=stamp.strftime("%d %b %Y %H:%M"), engine="Meko Cloud and Groq", account=2, datapack=DATAPACK,
             datapack_id=mine["datapack_id"], memory_searches=braked.searches, tape=_shown(tape_path),
             limits=limits, searches_counted_before=counted, metrics_before=before, metrics_after=after)
    args.json.parent.mkdir(parents=True, exist_ok=True)
    args.json.write_text(json.dumps(m, indent=1, ensure_ascii=False, default=str) + "\n", encoding="utf-8",
                         newline="\n")
    args.out.write_text(tokens.markdown_groq(old) + "\n" + tokens.markdown_meko(m), encoding="utf-8", newline="\n")
    print(tokens.markdown_meko(m))
    print(f"Written: {_shown(args.json)}, {_shown(tape_path)} and {_shown(args.out)}")
    return 0


def _shown(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.name


def main(argv: list[str] | None = None, client=None, groq_client=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="the simulator in Meko's place; no key, no call")
    ap.add_argument("--pause", type=float, default=tokens.GROQ_PAUSE, help="seconds between Groq requests")
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "TOKENS.md")
    ap.add_argument("--json", type=Path, default=JSON_OUT)
    ap.add_argument("--tapes", type=Path, default=TAPES)
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    return dry_run() if args.dry_run else live(args, client, groq_client)


if __name__ == "__main__":
    sys.exit(main())

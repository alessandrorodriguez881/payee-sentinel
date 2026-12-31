"""Record one run of the demo story, call by call, so the demo can replay it without a key.

    python scripts/record_run.py --real      # real Meko: run once, on empty demo datapacks (see docs/MEKO_SMOKE.md)
    python scripts/record_run.py             # the offline simulator, to check the mechanism

Week 3 runs on two Meko accounts: `MEKO_API_KEY`'s (Hallberg's), which hosts the `consortium` datapack, and
`MEKO_API_KEY_2`'s (Weller's), which a person invited to that datapack as a contributor in Meko's portal. Both are
recorded on one tape. `--one-account` puts both companies in the first account, as recordings did before 2-dec.

With a model key in `.env` (`GROQ_API_KEY`, free, or `ANTHROPIC_API_KEY`), the model reads the emails and explains
the decisions during the run, and its answers are saved in the recording too, so the demo replays them with no key.
Since 14-dec it is also the investigator of week 2's doubtful payment.

With `--real` the ledger is Postgres in Meko (AMP) when its details are in `.env` (MEKO_PG_*) and it answers, as in the
demo (`ledger.open_ledger`); else SQLite. The investigator reads it, and the payment's decision trace keeps the SQL.

The real recording goes to `recordings/real-meko-<date>.json`, which the demo offers as "replay of a real Meko run".
A person promotes the Nordwind pattern at the audit chapter, as in the demo. Prints no personal data.

    python scripts/record_run.py --real --series   # since 15-dec: then the self-learning series, once

With `--series`, once the story has run, `learning_series.run_series` replays every weak search of Meko's lane
(`learning2`, Hallberg's patterns datapack) logged since the run started, once each, by the module's fixed rules
(docs/HYPOTHESES.md, "The self-learning series on real Meko"). Its calls go on the same tape, after the story's, and
the result goes in the file under `series`. The recording goes to `recordings/series/`, so that the demo still opens on
the run it opened on before.

    python scripts/record_run.py --real --careful-week   # since 18-dec: round 21's week, once, on the second account

With `--careful-week` (docs/HYPOTHESES.md, round 21) it records the week of its own in which both teams check names
with the bank and call back on the number on file 60 days earlier, and a careful thief writes from Dupont's own mailbox
(`Story(careful_week=True)`). Meko's lane runs on the second account, `MEKO_API_KEY_2`'s (the one that plays Weller in
week 3), so that the first keeps its memory searches for the demo; the siloed lane runs on the simulator, as in every
run. Before anything is written it lists the account's datapacks and stops if one of the four Meko's lane uses is
missing; it creates none and deletes none, and the tape names the ones it wrote to. The brakes are round 20's
(`careful_client`): at most 150 memory searches, every try counted, the run stops before a 151st and at once if Meko
answers 402 or 429 or with an error about a limit or a quota; a request that fails in transit or with 5xx is tried
again up to twice, and counted. The ledger is SQLite on this computer, and `--no-model` leaves the model out (no
reading of the emails, no investigator). The tape goes to `recordings/careful/`, so the demo still opens on the run it
opened on; it is kept when a brake stops the run, and says where it stopped.

    python scripts/record_run.py --real --mailbox-doubt   # round 22's H85: week 2 from the mailbox again, once

With `--mailbox-doubt` (docs/HYPOTHESES.md, round 22, H85) it records week 2 from Bergmann's own mailbox again, as on
16 Dec, with round 22's doubt near a confirmed scam on (`Story(mailbox_week2=True, doubt_rule=True)`): Hallberg on the
first account (`MEKO_API_KEY`), Weller on the second (`MEKO_API_KEY_2`), the ledger on Postgres in Meko when it answers,
the investigator and the model. It runs on real Meko only from Fri 18 Dec and only if round 22's rule stayed (H83 and
H84 held in `data/round22/results.json`). Before anything is written it lists each account's datapacks and stops if one
the run uses is missing; it creates none and deletes none, and the tape names the ones it wrote to. The brakes are the
careful week's, on both accounts together: at most 60 memory searches in all, every try counted, the run stopping
before a 61st and at once if Meko answers 402 or 429 or with an error about a limit or a quota; a request that fails in
transit or with 5xx is tried again up to twice, and counted. The tape goes to `recordings/mailbox/`, kept apart from the
demo's, and is kept when a brake stops the run, with where it stopped.

    python scripts/record_run.py --silos          # since 26-dec: the silos on the simulator, to check the mechanism
    python scripts/record_run.py --silos --real   # once, when the account has the memory searches (19, brake 40)
    python scripts/record_run.py --silos --real --brake 30   # a lower brake, so that 50 searches stay for January
    python scripts/record_run.py --silos --weller-alone --real   # Weller on its own too: 24 searches

With `--silos` (since 26 Dec) the siloed lane runs on real Meko as well, so that neither side of the comparison is
simulated, next to Meko's lane as the run of 10 Dec recorded it: that lane and week 3 replay the old tape call by call,
the model's answers too, and call nothing (`Relay`), while the silos run on `MEKO_API_KEY`'s account, each agent in a
conversation of its own that only it reads back through Meko's run filter (`Memory.own`), in four datapacks the demo
does not read (`story.SILO_DATAPACKS`). The rules, the weights and the events are the same. Before anything is written
it lists the account's datapacks and stops if one of the four is missing; it creates none and deletes none. The brakes
are the careful week's, with at most 40 memory searches (`--brake` lowers it; the run makes 19), every try counted. Both
lanes go on one new tape, the silos' calls marked `silos`, with `silos_on_meko`, under `recordings/silos/`; the old tape
is not changed, and the tape is kept when a brake stops the run, with where it stopped. With `--weller-alone`, Weller on
its own, week 3's comparison, runs on the same account too, in the same four datapacks, reading back only its own run
(Meko's run filter), its calls marked `weller-alone` (`weller_alone_on_meko`): 5 searches more, under the same brake.

    python scripts/record_run.py --second-company           # since 31-dec: round 28 on the simulator, the rehearsal
    python scripts/record_run.py --second-company --local   # once, on Meko local (MEKO_MCP_URL and MEKO_API_URL at it)
    python scripts/record_run.py --second-company --real    # once, on Meko Cloud, on the two accounts

With `--second-company` (docs/HYPOTHESES.md, round 28) it records round 21's week again and, after it, the same thief
signing up at Weller as a new supplier (`Story(careful_week=True, second_company=True)`). Every team runs on Meko: Hallberg's
agents sharing memory and Weller's in the consortium, the silos and Weller on its own (in the silos' four datapacks, as with
`--silos --weller-alone`). With `--real`, Hallberg, the silos and Weller on its own run on the first account, which hosts the
`consortium` datapack, and Weller in the consortium on the second; with `--local`, all on Meko local's one account, which
may create the datapacks it lacks. No language model runs, and the ledger is SQLite on this computer. The brakes are the
careful week's, one for both accounts (`SECOND_BRAKE`). The tape goes to `recordings/second/` and is kept when a brake
stops the run, with where it stopped.
"""
from __future__ import annotations

from datetime import date
import importlib.util
import json
import os
from pathlib import Path
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from payee_sentinel import learning_series  # noqa: E402
from payee_sentinel.context import load_env  # noqa: E402
from payee_sentinel.context.base import now_iso  # noqa: E402
from payee_sentinel.context.local import LocalMeko  # noqa: E402
from payee_sentinel.context.replay import RECORDINGS, Recorder, Relay  # noqa: E402
from payee_sentinel.ledger import SqliteLedger, open_ledger  # noqa: E402
from payee_sentinel.reader import AnswerRecorder, Reader, ReplayReader  # noqa: E402
from payee_sentinel.story import CHAPTERS, SILO_DATAPACKS, Story  # noqa: E402


def record(real: bool, out: Path | None = None, reader: Reader | None = None,
           one_account: bool = False, series: bool = False) -> tuple[Story, Path]:
    load_env()
    started = now_iso()                                   # the series replays what Meko logged from here on
    reader = reader or Reader.from_env()
    answers = AnswerRecorder(reader) if reader is not None else None
    member = None
    if real:
        from payee_sentinel.context.meko import MekoClient
        recorder = Recorder(MekoClient(), "real Meko")
        key2 = os.environ.get("MEKO_API_KEY_2", "")
        if not one_account and not key2.startswith("mko_tkn_"):
            raise SystemExit("MEKO_API_KEY_2 (Weller's account) is not in .env: add it, or pass --one-account")
        if not one_account:
            member = lambda: recorder.member(MekoClient(api_key=key2), "weller")  # noqa: E731
    else:
        recorder = Recorder(LocalMeko(), "simulator")
        if not one_account:
            member = lambda: recorder.member(LocalMeko(), "weller")  # noqa: E731
    story = Story(lambda: recorder, reader=reader, make_member_store=member,
                  make_ledger=open_ledger if real else SqliteLedger)
    for ch in CHAPTERS:
        story.advance()
        if ch.key == "audit":
            story.promote("V001")
    name = f"{'real-meko' if real else 'simulator'}-{date.today():%Y-%m-%d}-{story.run_id}.json"
    extra = story.recording_flags() | (dict(llm=answers.dump()) if answers is not None else {})
    if series:                                            # after the story, on the same tape (docs/HYPOTHESES.md)
        lane = story.lanes["learning2"]
        found = learning_series.run_series(lane.store, lane.mem.patterns_dp, lane.mem.conversation("auditor"),
                                           since=started)
        extra |= dict(series=found.as_dict(), series_since=started)
        out = out or RECORDINGS / "series" / name
    return story, recorder.save(out or RECORDINGS / name, story.run_id, **extra)


CAREFUL_BRAKE = 150             # round 21 (docs/HYPOTHESES.md): the most memory searches the run may make
CAREFUL_DATAPACKS = ("sentinel-signals", "sentinel-patterns", "sentinel-legit", "sentinel-audit")   # Meko's lane's
SEARCHES = ("memory_search", "context_search")      # what the brake counts, on the tape of a run on the simulator
WRITES = ("conversation_create", "add_message", "memory_add", "promote", "knowledge_upload", "artifact_put",
          "track_tokens")       # the calls that leave something in a datapack, the datapack's id first


def careful_client(key: str, brake: int = CAREFUL_BRAKE, transport=None):
    """Round 21's client, round 20's with its brakes (`round6_meaning.counted_client`, round 13's `Patient` under it):
    every try of a `memory_search` or a `context_search`, a try again included, counts, and the run stops before the
    one over `brake`, and at once if Meko answers 402 or 429 or with an error about a limit or a quota (`Brake`); a
    request that fails in transit or with 5xx is tried again up to twice, each try kept in `retries`. Returns the client
    and the module that defines `Brake`."""
    spec = importlib.util.spec_from_file_location("round6_meaning", ROOT / "scripts" / "round6_meaning.py")
    meaning = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(meaning)
    return meaning.counted_client(key, brake, transport)


def _datapacks(client) -> dict[str, str]:
    """The account's datapacks as its Datapack API lists them: name -> id."""
    listed = client._rest("GET", "/datapacks?limit=100")
    items = listed.get("items", []) if isinstance(listed, dict) else listed or []
    return {i.get("datapack_name"): i.get("datapack_id") for i in items}


def _guard(client, names, written: set, account: str = "", labels: dict | None = None) -> dict[str, str]:
    """Before anything is written: the account's datapacks, listed (name -> id, returned). The run stops (`SystemExit`)
    if one of `names` is missing; then the client can create none (`ensure_datapack` answers `names` only), and every
    call that writes notes its datapack's name in `written`, after the account's name when one is given. `labels`
    (id -> name), shared by both accounts' guards, names a datapack the other account lists, such as the consortium."""
    listed = _datapacks(client)
    missing = [name for name in names if name not in listed]
    if missing:
        raise SystemExit(f"not in the {account or 'second'} account: {', '.join(missing)}: stop before anything is "
                         f"written; no datapack is created")
    known = {name: listed[name] for name in names}

    def no_new_datapack(name: str, description: str = "") -> str:
        if name not in known:
            raise RuntimeError(f"the run asked for the datapack {name}, which it may not create")
        return known[name]
    client.ensure_datapack = no_new_datapack
    by_id = labels if labels is not None else {}
    by_id.update({i: name for name, i in listed.items()})
    for method in WRITES:           # the tape names the datapacks the run wrote to, not all it may write to
        def noted(datapack_id, *args, _call=getattr(client, method), **kwargs):
            name = by_id.get(datapack_id, str(datapack_id))
            written.add(f"{account}: {name}" if account else name)
            return _call(datapack_id, *args, **kwargs)
        setattr(client, method, noted)
    return listed


def record_careful_week(real: bool, out: Path | None = None, reader: Reader | None = None, model: bool = True,
                        brake: int = CAREFUL_BRAKE, client=None) -> tuple[Story | None, Path, str | None]:
    """Round 21's week (`Story(careful_week=True)`), recorded call by call. With `real`, Meko's lane runs on the second
    account (`MEKO_API_KEY_2`, or `client`, a `careful_client`) with the brakes; the siloed lane runs on the simulator,
    as in every run. Before anything is written the account's datapacks are listed: the run stops if one of the four
    Meko's lane uses is missing, and it can create none (`ensure_datapack` answers those four only). The ledger is
    SQLite on this computer; `model=False` leaves the model out. The tape is saved even when the run stops, with the
    brake, the datapacks listed and written to, the memory searches made, the tries again and where it stopped. Returns
    the story (None if it never started), the tape's path, and where it stopped (None when it ran to the end)."""
    if (real and client is None) or (model and reader is None):     # the keys come from .env only when needed
        load_env()
    reader = (reader or Reader.from_env()) if model else None
    answers = AnswerRecorder(reader) if reader is not None else None
    run_id, listed, store, written = uuid.uuid4().hex[:8], {}, None, set()
    if real:
        if client is None:
            key = os.environ.get("MEKO_API_KEY_2", "")
            if not key.startswith("mko_tkn_") or key == os.environ.get("MEKO_API_KEY"):
                raise SystemExit("MEKO_API_KEY_2 (the second account, Weller's in week 3) is not in .env")
            client = careful_client(key, brake)[0]
        store, listed = client, _guard(client, CAREFUL_DATAPACKS, written)
        recorder = Recorder(store, "real Meko")
    else:
        recorder = Recorder(LocalMeko(), "simulator")
    story, stopped = None, "interrupted"
    try:
        story = Story(lambda: recorder, run_id=run_id, reader=reader, make_ledger=SqliteLedger, careful_week=True)
        while story.next_chapter is not None:
            story.advance()
        stopped = None
    except Exception as e:      # a brake, or anything else: the tape is kept, with where the run stopped
        stopped = f"{type(e).__name__}: {str(e)[:300]}"
    finally:
        on_tape = sum(e["method"] in SEARCHES for e in recorder.entries)
        searches = getattr(store, "searches", on_tape)        # on Meko, every try the brake counted
        extra = (story.recording_flags() if story is not None else dict(careful_week=True)) | dict(
            brake=brake, memory_searches=searches, memory_searches_on_tape=on_tape,
            retries=list(getattr(store, "retries", [])), stopped=stopped,
            chapters_done=[ch.key for ch, _ in story.done] if story is not None else [],
            datapacks_listed=sorted(listed), datapacks_written=sorted(written))
        if answers is not None:
            extra["llm"] = answers.dump()
        name = f"{'real-meko' if real else 'simulator'}-{date.today():%Y-%m-%d}-{run_id}.json"
        path = recorder.save(out or RECORDINGS / "careful" / name, run_id, **extra)
    return story, path, stopped


SILO_BRAKE = 40                 # the silos' memory searches on real Meko, at most (`--silos`; `--brake` lowers it)
SILO_SEARCHES = 19              # what the run makes, counted on the simulator (tests/test_silos_meko.py)
ALONE_SEARCHES = 5              # and Weller on its own, with `--weller-alone`: 3 memory and 2 context searches
DEMO_TAPE = RECORDINGS / "real-meko-2026-12-10-0df69c53.json"     # the run of 10 Dec, which opens the demo


def record_silos(real: bool, tape: Path = DEMO_TAPE, out: Path | None = None, brake: int = SILO_BRAKE,
                 client=None, weller_alone: bool = False) -> tuple[Story | None, Path, str | None]:
    """The silos on real Meko next to Meko's lane as `tape` recorded it (`--silos`). Meko's lane and week 3 replay
    `tape` and call nothing; the siloed lane runs on `MEKO_API_KEY`'s account (or `client`, a `careful_client`) with
    the brakes, or, without `real`, on the simulator. With `weller_alone`, Weller on its own, week 3's comparison, runs
    there too, in the same four datapacks and under the same brake (`Story._alone`). Returns the story (None if it
    never started), the new tape's path and where the run stopped (None when it ran to the end)."""
    if real and client is None:                      # the key comes from .env only when needed
        load_env()
        key = os.environ.get("MEKO_API_KEY", "")
        if not key.startswith("mko_tkn_"):
            raise SystemExit("MEKO_API_KEY (Hallberg's account) is not in .env")
        client = careful_client(key, brake)[0]
    head = json.loads(Path(tape).read_text(encoding="utf-8"))
    relay, listed, written = Relay(tape), {}, set()
    if real:
        listed = _guard(client, SILO_DATAPACKS.values(), written, "first")
    inner = client if real else LocalMeko()          # one account for both, as on Meko
    silo = Recorder(inner, head["engine"], "silos", relay.out)
    alone = Recorder(inner, head["engine"], "weller-alone", relay.out) if weller_alone else None
    story, stopped = None, "interrupted"
    try:
        story = Story(lambda: relay, run_id=relay.run_id, make_ledger=SqliteLedger, make_silo_store=lambda: silo,
                      make_alone_store=(lambda: alone) if weller_alone else None,
                      reader=ReplayReader.from_recording(Path(tape)))      # the model's recorded answers, if any
        while story.next_chapter is not None:
            story.advance()
            if story.done[-1][0].kind == "audit" and not story.lanes["learning2"].candidates.get(
                    "V001", {}).get("promoted", True):
                story.promote("V001")                   # a person approves the pattern, as in the demo
        stopped = None
    except Exception as e:      # a brake, a call off the old tape or anything else: the tape is kept, and where
        stopped = f"{type(e).__name__}: {str(e)[:300]}"
    finally:
        silos, by_alone = (sum(e.get("account") == who and e["method"] in SEARCHES for e in relay.out)
                           for who in ("silos", "weller-alone"))
        counted = getattr(client, "searches", None) if real else None     # on Meko, every try the brake counted
        kept = {k: v for k, v in head.items() if k not in ("engine", "run_id", "recorded_at", "entries")}
        extra = kept | (story.recording_flags() if story is not None else {}) | dict(
            silos_on_meko=True, weller_alone_on_meko=weller_alone, meko_lane_from=Path(tape).name,
            meko_lane_recorded_at=head["recorded_at"], silos_engine="real Meko" if real else "simulator", brake=brake,
            memory_searches=counted if isinstance(counted, int) else silos + by_alone,
            silo_memory_searches_on_tape=silos, alone_memory_searches_on_tape=by_alone,
            retries=list(getattr(client, "retries", [])) if real else [], stopped=stopped,
            chapters_done=[ch.key for ch, _ in story.done] if story is not None else [],
            datapacks_listed=sorted(listed), datapacks_written=sorted(written))
        name = (f"{'real-meko' if real else 'simulator'}-silos{'-alone' if weller_alone else ''}-"
                f"{date.today():%Y-%m-%d}-{relay.run_id}.json")
        path = out or RECORDINGS / "silos" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(dict(engine=head["engine"], run_id=relay.run_id, recorded_at=now_iso(),
                                        entries=relay.out, **extra), indent=1, default=str),
                        encoding="utf-8", newline="\n")
    return story, path, stopped


SECOND_BRAKE = 60               # round 28: the most memory searches the run may make, on both accounts together
SECOND_DATAPACKS = {"hallberg": tuple(dict.fromkeys(CAREFUL_DATAPACKS + ("consortium",) + tuple(SILO_DATAPACKS.values()))),
                    "weller": CAREFUL_DATAPACKS}


def record_second_company(where: str = "simulator", out: Path | None = None, brake: int = SECOND_BRAKE,
                          clients: tuple | None = None) -> tuple[Story | None, Path, str | None]:
    """Round 28 (`--second-company`), recorded call by call. `where`: "simulator", "local" (Meko local, one account) or
    "cloud" (Meko Cloud, Hallberg on the first account and Weller in the consortium on the second, `clients` or two
    `careful_client`s under one brake; before anything is written each account's datapacks are listed, the run stops if
    one it uses is missing, and it can create none). The tape is saved even when the run stops, with the brake, the
    datapacks listed and written to, the memory searches, the tries again and where it stopped. Returns the story (None
    if it never started), the tape's path and where it stopped (None when it ran to the end)."""
    run_id, listed, written, accounts = uuid.uuid4().hex[:8], {}, set(), ()
    if where == "cloud":
        if clients is None:
            load_env()                               # the keys come from .env only when needed
            key1, key2 = os.environ.get("MEKO_API_KEY", ""), os.environ.get("MEKO_API_KEY_2", "")
            if not (key1.startswith("mko_tkn_") and key2.startswith("mko_tkn_")) or key1 == key2:
                raise SystemExit("MEKO_API_KEY and MEKO_API_KEY_2 (Hallberg's and Weller's accounts) are not in .env")
            (hallberg, cloud), (weller, _) = careful_client(key1, brake), careful_client(key2, brake)
            one_brake([hallberg, weller], brake, cloud)
        else:
            hallberg, weller = clients
        accounts, labels = (hallberg, weller), {}
        for account, client in zip(("hallberg", "weller"), accounts):
            listed[account] = sorted(_guard(client, SECOND_DATAPACKS[account], written, account, labels))
        engine = "real Meko"
    elif where == "local":
        from payee_sentinel.context import meko
        if clients is None and not meko.LOCAL:
            raise SystemExit("point MEKO_MCP_URL and MEKO_API_URL at Meko local first (scripts/round13.py)")
        hallberg = clients[0] if clients else careful_client(os.environ["MEKO_API_KEY"], brake)[0]
        weller, accounts, engine = None, (hallberg,), "Meko local"
    else:
        hallberg, weller, engine = LocalMeko(), LocalMeko(), "simulator"
    recorder = Recorder(hallberg, engine)
    story, stopped = None, "interrupted"
    try:
        story = Story(lambda: recorder, run_id=run_id, make_ledger=SqliteLedger, careful_week=True, second_company=True,
                      make_member_store=(lambda: recorder.member(weller, "weller")) if weller is not None else None,
                      make_silo_store=lambda: recorder.member(hallberg, "silos"),
                      make_alone_store=lambda: recorder.member(hallberg, "weller-alone"))
        while story.next_chapter is not None:
            story.advance()
        stopped = None
    except Exception as e:      # a brake, or anything else: the tape is kept, with where the run stopped
        stopped = f"{type(e).__name__}: {str(e)[:300]}"
    finally:
        on_tape = {who: sum(e.get("account", "") == who and e["method"] in SEARCHES for e in recorder.entries)
                   for who in ("", "weller", "silos", "weller-alone")}
        counted = [getattr(c, "searches", None) for c in accounts]      # on Meko, every try the brake counted
        extra = (story.recording_flags() if story is not None else dict(careful_week=True, second_company=True)) | dict(
            brake=brake, memory_searches=(sum(counted) if accounts and all(isinstance(n, int) for n in counted)
                                          else sum(on_tape.values())),
            memory_searches_on_tape={who or "hallberg": n for who, n in on_tape.items()},
            retries=[r for c in accounts for r in getattr(c, "retries", [])], stopped=stopped,
            chapters_done=[ch.key for ch, _ in story.done] if story is not None else [],
            datapacks_listed=listed, datapacks_written=sorted(written))
        name = f"{engine.lower().replace(' ', '-')}-{date.today():%Y-%m-%d}-{run_id}.json"
        path = recorder.save(out or RECORDINGS / "second" / name, run_id, **extra)
    return story, path, stopped


def second_main(where: str) -> int:
    """`--second-company`: the run, then what it did, with no key or personal data printed."""
    story, path, stopped = record_second_company(where)
    head = json.loads(path.read_text(encoding="utf-8"))
    print(f"saved {path}: run {head['run_id']}, {len(head['entries'])} calls recorded, {head['memory_searches']} memory "
          f"searches of the {head['brake']} allowed ({head['memory_searches_on_tape']}), {len(head['retries'])} tried "
          f"again")
    if stopped:
        print(f"STOPPED after {', '.join(head['chapters_done']) or 'no chapter'}: {stopped}")
        return 1
    for mode, lane in (story.lanes | story.act).items():
        print(f"{mode}: lost {lane.lost():,.2f}")
        for d in lane.log:
            print(f"  {d['at']:%a %d %H:%M} {d['agent']} {d['vendor_id']}: {d['what']}, risk {d['risk']} "
                  f"({', '.join(d['signal_types']) or 'no signal'})")
    print("Weller in the consortium asked Meko:", {k: story.act["consortium"].asked["V103"][k]
                                                   for k in ("related", "link", "quality")})
    return 0


def silos_main(real: bool, brake: int = SILO_BRAKE, weller_alone: bool = False) -> int:
    """`--silos`: the run, then what it did, with no key or personal data printed. A brake below the searches the run
    makes would stop it before the end, so it is refused before anything is asked."""
    needed = SILO_SEARCHES + (ALONE_SEARCHES if weller_alone else 0)
    if brake < needed:
        raise SystemExit(f"a brake of {brake} stops the run before the end: it makes {needed} memory searches")
    story, path, stopped = record_silos(real, brake=brake, weller_alone=weller_alone)
    head = json.loads(path.read_text(encoding="utf-8"))
    new = sum(e.get("account") in ("silos", "weller-alone") for e in head["entries"])
    replayed = len(head["entries"]) - new
    print(f"saved {path}: run {head['run_id']}, {new} calls recorded next to {replayed} replayed, "
          f"{head['memory_searches']} memory searches of the {head['brake']} allowed "
          f"({head['silo_memory_searches_on_tape']} by the silos, {head['alone_memory_searches_on_tape']} by Weller "
          f"on its own)")
    if real:
        print(f"datapacks written to: {', '.join(head['datapacks_written'])}")
    if stopped:
        print(f"STOPPED after {', '.join(head['chapters_done']) or 'no chapter'}: {stopped}")
        return 1
    for mode, lane in story.lanes.items():
        print(f"{mode}: lost {lane.lost():,.2f}")
    if weller_alone:
        print(f"Weller on its own: lost {story.act['alone'].lost():,.2f}")
    return 0


def careful_main(real: bool, model: bool) -> int:
    """`--careful-week`: the run, then what it did, with no key or personal data printed."""
    story, path, stopped = record_careful_week(real, model=model)
    head = json.loads(path.read_text(encoding="utf-8"))
    print(f"saved {path}: run {head['run_id']}, {len(head['entries'])} calls recorded, {head['memory_searches']} "
          f"memory searches of the {head['brake']} allowed, {len(head['retries'])} tried again")
    if real:
        print(f"datapacks listed: {', '.join(head['datapacks_listed'])}; written to: "
              f"{', '.join(head['datapacks_written'])}")
    if stopped:
        print(f"STOPPED after {', '.join(head['chapters_done']) or 'no chapter'}: {stopped}")
        return 1
    for mode, lane in story.lanes.items():
        print(f"{mode}: lost {lane.lost():,.2f}")
        for d in lane.log:
            print(f"  {d['at']:%a %H:%M} {d['agent']} {d['vendor_id']}: {d['what']}, risk {d['risk']} "
                  f"({', '.join(d['signal_types']) or 'no signal'})")
    return 0


MAILBOX_BRAKE = 60              # round 22's H85: the most memory searches week 2 again may make, both accounts together
MAILBOX_DATAPACKS = {"hallberg": CAREFUL_DATAPACKS + ("consortium",), "weller": CAREFUL_DATAPACKS}   # as on 16 Dec
ROUND22_RESULTS = ROOT / "data" / "round22" / "results.json"         # written once by scripts/round22_search.py
FIRST_DAY = date(2026, 12, 18)                         # nothing runs on Meko before Fri 18 Dec (moved from Wed 23 Dec)


def rule_stayed(path: Path = ROUND22_RESULTS) -> bool:
    """Whether round 22's doubt rule stayed: its run went to the end and H83 and H84 both held."""
    if not path.exists():
        return False
    found = json.loads(path.read_text(encoding="utf-8"))
    return found.get("stopped") is None and bool(found.get("verdicts", {}).get("rule_stays"))


def one_brake(clients: list, brake: int, cloud) -> None:
    """Round 22's H85: one brake for both accounts' clients (`careful_client`). Every try of a search on either counts,
    and the run stops before the one over `brake` (`cloud.Brake`); each client's other brakes stay as they are."""
    from payee_sentinel.context import meko

    for client in clients:
        def search_try(method, params, _client=client):
            made = sum(c.searches for c in clients)
            if made >= brake:
                raise cloud.Brake(f"{made} memory searches made on both accounts, the most this run may make")
            _client.searches += 1
            return meko.MekoClient._rpc(_client, method, params)
        client._search_try = search_try         # what the client's `_rpc` calls for each try of a search


def record_mailbox_doubt(real: bool, out: Path | None = None, reader: Reader | None = None, model: bool = True,
                         brake: int = MAILBOX_BRAKE, clients: tuple | None = None, today: date | None = None,
                         results: Path = ROUND22_RESULTS) -> tuple[Story | None, Path, str | None]:
    """Round 22's H85 (docs/HYPOTHESES.md): week 2 from Bergmann's own mailbox again, as on 16 Dec, with the doubt
    near a confirmed scam on (`Story(mailbox_week2=True, doubt_rule=True)`), recorded call by call. With `real`,
    Hallberg runs on the first account and Weller on the second (`clients`, or two `careful_client`s with one brake),
    only from Fri 18 Dec and only if round 22's rule stayed; before anything is written each account's datapacks are
    listed and the run stops if one it uses is missing, and it can create none. The ledger is Postgres in Meko when it
    answers, and the model reads as on 16 Dec (`model=False`, for the tests, leaves it out). Without `real`, the same
    run on the simulator, where the doubt stays off. The tape is saved even when the run stops, with the brake, the datapacks listed and written to, the memory
    searches made, the tries again and where it stopped. Returns the story (None if it never started), the tape's path
    and where it stopped (None when it ran to the end)."""
    if real and (today or date.today()) < FIRST_DAY:
        raise SystemExit("nothing runs on Meko before Fri 18 Dec (docs/HYPOTHESES.md, round 22, its date moved)")
    if real and not rule_stayed(results):
        raise SystemExit("round 22's rule did not stay, or round 22 has not run: H85 is not recorded")
    if (real and clients is None) or (model and reader is None):      # the keys come from .env only when needed
        load_env()
    reader = (reader or Reader.from_env()) if model else None
    if real and model and reader is None:
        raise SystemExit("the model reads the emails in week 2, as on 16 Dec: GROQ_API_KEY is not in .env")
    answers = AnswerRecorder(reader) if reader is not None else None
    run_id, listed, written, accounts = uuid.uuid4().hex[:8], {}, set(), ()
    if real:
        if clients is None:
            key1, key2 = os.environ.get("MEKO_API_KEY", ""), os.environ.get("MEKO_API_KEY_2", "")
            if not (key1.startswith("mko_tkn_") and key2.startswith("mko_tkn_")) or key1 == key2:
                raise SystemExit("MEKO_API_KEY and MEKO_API_KEY_2 (Hallberg's and Weller's accounts) are not in .env")
            (hallberg, cloud), (weller, _) = careful_client(key1, brake), careful_client(key2, brake)
            one_brake([hallberg, weller], brake, cloud)
        else:
            hallberg, weller = clients
        accounts, labels = (hallberg, weller), {}
        for account, client in zip(("hallberg", "weller"), accounts):
            listed[account] = sorted(_guard(client, MAILBOX_DATAPACKS[account], written, account, labels))
        recorder = Recorder(hallberg, "real Meko")
        member = lambda: recorder.member(weller, "weller")  # noqa: E731
    else:
        recorder = Recorder(LocalMeko(), "simulator")
        member = lambda: recorder.member(LocalMeko(), "weller")  # noqa: E731
    story, stopped = None, "interrupted"
    try:
        story = Story(lambda: recorder, run_id=run_id, reader=reader, make_member_store=member,
                      make_ledger=open_ledger if real else SqliteLedger, mailbox_week2=True, doubt_rule=True)
        while story.next_chapter is not None:
            chapter = story.next_chapter
            story.advance()
            if chapter.key == "audit":
                story.promote("V001")
        stopped = None
    except Exception as e:      # a brake, or anything else: the tape is kept, with where the run stopped
        stopped = f"{type(e).__name__}: {str(e)[:300]}"
    finally:
        on_tape = sum(e["method"] in SEARCHES for e in recorder.entries)
        counted = [getattr(c, "searches", None) for c in accounts]      # on Meko, every try the brake counted
        searches = sum(counted) if accounts and all(isinstance(n, int) for n in counted) else on_tape
        extra = (story.recording_flags() if story is not None else dict(mailbox_week2=True, doubt_rule=True)) | dict(
            brake=brake, memory_searches=searches, memory_searches_on_tape=on_tape,
            retries=[r for c in accounts for r in getattr(c, "retries", [])], stopped=stopped,
            chapters_done=[ch.key for ch, _ in story.done] if story is not None else [],
            datapacks_listed=listed, datapacks_written=sorted(written))
        if answers is not None:
            extra["llm"] = answers.dump()
        name = f"{'real-meko' if real else 'simulator'}-{date.today():%Y-%m-%d}-{run_id}.json"
        path = recorder.save(out or RECORDINGS / "mailbox" / name, run_id, **extra)
    return story, path, stopped


def mailbox_main(real: bool) -> int:
    """`--mailbox-doubt`: the run, then what it did, with no key or personal data printed."""
    story, path, stopped = record_mailbox_doubt(real)
    head = json.loads(path.read_text(encoding="utf-8"))
    print(f"saved {path}: run {head['run_id']}, {len(head['entries'])} calls recorded, {head['memory_searches']} "
          f"memory searches of the {head['brake']} allowed, {len(head['retries'])} tried again")
    if real:
        print(f"datapacks written to: {', '.join(head['datapacks_written'])}")
    if stopped:
        print(f"STOPPED after {', '.join(head['chapters_done']) or 'no chapter'}: {stopped}")
        return 1
    for mode, lane in story.lanes.items():
        print(f"{mode}: lost {lane.lost():,.2f}")
    return 0


if __name__ == "__main__":
    if "--silos" in sys.argv:
        brake = int(sys.argv[sys.argv.index("--brake") + 1]) if "--brake" in sys.argv else SILO_BRAKE
        sys.exit(silos_main("--real" in sys.argv, brake, weller_alone="--weller-alone" in sys.argv))
    if "--second-company" in sys.argv:
        sys.exit(second_main("cloud" if "--real" in sys.argv else "local" if "--local" in sys.argv else "simulator"))
    if "--careful-week" in sys.argv:
        sys.exit(careful_main("--real" in sys.argv, model="--no-model" not in sys.argv))
    if "--mailbox-doubt" in sys.argv:
        sys.exit(mailbox_main("--real" in sys.argv))
    story, path = record("--real" in sys.argv, one_account="--one-account" in sys.argv, series="--series" in sys.argv)
    s, entries = story.summary(), story.lanes["learning2"].store.entries
    weller = sum(e.get("account") == "weller" for e in entries)
    print(f"saved {path.relative_to(ROOT)}: run {story.run_id}, lost {s['siloed']['lost']:,.0f} (silos) vs "
          f"{s['learning2']['lost']:,.0f} (Meko), {len(entries)} calls recorded ({weller} by Weller's account); "
          f"ledger: {story.ledger.kind}")
    if "--series" in sys.argv:
        import json
        found = json.loads(path.read_text(encoding="utf-8"))["series"]
        print(f"series: {len(found['replays'])} replayed of {found['questions']} questions; {found['improved']} up, "
              f"{found['unchanged']} same, {found['worse']} down, {found['no_answer']} without a band")

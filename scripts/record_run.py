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
"""
from __future__ import annotations

from datetime import date
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from payee_sentinel import learning_series  # noqa: E402
from payee_sentinel.context import load_env  # noqa: E402
from payee_sentinel.context.base import now_iso  # noqa: E402
from payee_sentinel.context.local import LocalMeko  # noqa: E402
from payee_sentinel.context.replay import RECORDINGS, Recorder  # noqa: E402
from payee_sentinel.ledger import SqliteLedger, open_ledger  # noqa: E402
from payee_sentinel.reader import AnswerRecorder, Reader  # noqa: E402
from payee_sentinel.story import CHAPTERS, Story  # noqa: E402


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


if __name__ == "__main__":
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

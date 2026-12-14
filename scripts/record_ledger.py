"""Run the latest recorded real-Meko story again with its ledger on Postgres in Meko (AMP), and keep what the ledger did.

The Meko calls come from the recording, so no memory is written. The ledger's writes and reads go to the Postgres
cluster in Meko whose details are in `.env` (MEKO_PG_*). The ledger never changes a decision or a Meko call, so its
rows are the ones the recorded run makes. Out: `recordings/ledger/<recording's name>`, with every
query (its text, its time on the server and its row count), the four tables as Postgres returned them and the server
version. No host, user or password is written.

Since 14-dec the recorded run itself keeps its ledger on Postgres in Meko (`record_run.py --real`), so its rows are
already there under its run id. The tables written out are then those rows, read back, and the replay runs under a
ledger run id of its own (`<run>-meko-replay-<6 hex>`), only to time every query on the server.

    python scripts/record_ledger.py
"""
import json
import statistics
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from payee_sentinel.context import load_env  # noqa: E402
from payee_sentinel.context.replay import Replayer, latest_recording  # noqa: E402
from payee_sentinel.ledger import PgLedger  # noqa: E402
from payee_sentinel.reader import ReplayReader  # noqa: E402
from payee_sentinel.story import Story  # noqa: E402

TABLES = ("vendors", "vendor_history", "bank_changes", "payments")


def main() -> None:
    load_env()
    path = Path(latest_recording())
    rec = Replayer(path)
    probe = PgLedger(f"{rec.run_id}-meko")          # the live run's own ledger, if it ran on Postgres in Meko
    live = probe.q("SELECT count(*) FROM vendors WHERE run_id = %s", (probe.run_id,))[0][0] > 0
    live_tables = {name: probe.table(name) for name in TABLES} if live else None
    probe.close()
    suffix = f"-replay-{uuid.uuid4().hex[:6]}" if live else ""
    story = Story(lambda: rec, run_id=rec.run_id, make_ledger=lambda run: PgLedger(run + suffix),
                  reader=ReplayReader.from_recording(path))
    for ch in list(story.chapters):
        story.advance()
        if ch.key == "audit":
            story.promote("V001")
    queries = [dict(sql=q.sql, ms=q.ms, rows=q.rows) for q in story.ledger.queries]
    version = story.ledger._execute("select version()", ())[0][0]
    tables = live_tables or {name: story.ledger.table(name) for name in TABLES}
    out = dict(
        recorded_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        recording=path.name, run_id=rec.run_id, kind=PgLedger.kind, live_run_on_postgres=live,
        ledger_run_id=story.ledger.run_id,
        server=version.split(" on ")[0].replace(" ()", ""), cluster="payee-ledger",
        queries=queries, median_ms=round(statistics.median(q["ms"] for q in queries), 1),
        tables=tables)
    target = path.parent / "ledger" / path.name
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8", newline="\n")
    print(f"{len(queries)} queries on {out['server']}, median {out['median_ms']} ms; "
          f"rows: {', '.join(f'{k} {len(v)}' for k, v in tables.items())} -> {target.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

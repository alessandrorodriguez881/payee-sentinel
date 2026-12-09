"""The recorded run's ledger, as it ran on Postgres in Meko (AMP): the replay runs the very same queries."""
import json

from payee_sentinel.context.replay import Replayer, latest_recording
from payee_sentinel.ledger import SqliteLedger
from payee_sentinel.reader import ReplayReader
from payee_sentinel.story import Story

TABLES = ("vendors", "vendor_history", "bank_changes", "payments")


def test_the_replay_runs_the_queries_its_run_recorded_on_postgres_in_meko():
    path = latest_recording()
    kept = (path.parent / "ledger" / path.name).read_text(encoding="utf-8")
    amp = json.loads(kept)
    rec = Replayer(path)
    story = Story(lambda: rec, run_id=rec.run_id, make_ledger=SqliteLedger, reader=ReplayReader.from_recording(path))
    for ch in list(story.chapters):
        story.advance()
        if ch.key == "audit":
            story.promote("V001")
    assert amp["run_id"] == rec.run_id and amp["server"].startswith("PostgreSQL")
    assert [(q.sql, q.rows) for q in story.ledger.queries] == [(q["sql"], q["rows"]) for q in amp["queries"]]
    assert {k: len(v) for k, v in amp["tables"].items()} == {k: len(story.ledger.table(k)) for k in TABLES}
    assert "mekodata.ai" not in kept and "password" not in kept.lower()     # no host, no secret

"""The recorded run's ledger, as it ran on Postgres in Meko (AMP): the replay runs the very same queries."""
from datetime import datetime
import json
import re
import threading

from payee_sentinel.context.replay import Replayer, latest_recording
from payee_sentinel.ledger import SqliteLedger
from payee_sentinel.reader import ReplayReader
from payee_sentinel.story import VENDORS, Story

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


def test_the_amp_calls_that_made_the_cluster_keep_no_id_address_or_credential():
    kept = (latest_recording().parent / "ledger" / "amp_calls.json").read_text(encoding="utf-8")
    calls = [c["tool"] for run in json.loads(kept)["runs"] for c in run["calls"]]
    assert calls.count("amp_cluster_create") == 2 and "amp_cluster_delete" in calls
    assert "db.mekodata.ai" in kept                                          # Meko's domain, not the endpoint's name
    assert not re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-|\b\d{1,3}(\.\d{1,3}){3}\b|mekodata\.ai:\d|ep-[0-9a-f]|pass|secret|tailnet",
                         kept, re.I)


def test_visitors_can_read_the_same_ledger_at_the_same_moment():
    """The demo plays a recorded run once to its end, for everybody, and «What Meko recorded» draws its ledger. Two
    visitors who read it at once got an sqlite3 error in the page; and what the page draws is not the agents' reading."""
    ledger, broken = SqliteLedger("run"), []
    ledger.setup(VENDORS, since=datetime(2026, 1, 1))
    asked = len(ledger.queries)

    def visitor():
        try:
            for _ in range(150):
                assert len(ledger.table("vendors", shown=True)) == len(VENDORS)
                assert len(ledger.table("vendor_history", shown=True)) == 3 * len(VENDORS)
        except Exception as e:                                       # noqa: BLE001 (any error is the page's error)
            broken.append(repr(e))

    visitors = [threading.Thread(target=visitor) for _ in range(8)]
    for v in visitors:
        v.start()
    for v in visitors:
        v.join()
    assert not broken, broken[:3]
    assert len(ledger.queries) == asked

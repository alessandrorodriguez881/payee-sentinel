"""The self-learning series recorded on real Meko on 15 Dec (recordings/series/): the tape replays with no key, the
series replayed on it gives what real Meko gave, and the demo shows it as it came (docs/HYPOTHESES.md, H64 and H65)."""
import json
from pathlib import Path

from streamlit.testing.v1 import AppTest

from payee_sentinel import learning_series as ls
from payee_sentinel.context.replay import Replayer, latest_recording
from payee_sentinel.ledger import SqliteLedger
from payee_sentinel.reader import ReplayReader
from payee_sentinel.story import CHAPTERS, Story, learning_series_report

ROOT = Path(__file__).resolve().parents[1]
SERIES = ROOT / "recordings" / "series" / "real-meko-2026-12-15-9885dffb.json"
APP = str(ROOT / "app.py")


def test_the_series_tape_replays_the_story_then_the_series_as_real_meko_gave_it():
    data = json.loads(SERIES.read_text(encoding="utf-8"))
    replay = Replayer(SERIES)
    reader = ReplayReader.from_recording(SERIES)
    story = Story(lambda: replay, run_id=replay.run_id, make_ledger=SqliteLedger, reader=reader)
    for ch in CHAPTERS:
        story.advance()
        if ch.key == "audit":
            story.promote("V001")
    lane = story.lanes["learning2"]
    again = ls.run_series(lane.store, lane.mem.patterns_dp, lane.mem.conversation("auditor"),
                          since=data["series_since"])
    assert replay.pos == len(replay.entries)                        # every recorded call, the series' included
    now, then = again.as_dict(), data["series"]
    keep = ("improved", "unchanged", "worse", "no_answer", "mean_before", "mean_after")
    # the recording keeps the module's report as it was on 15 Dec, with Meko's own "before" only: that reading is
    # unchanged, replay for replay ...
    assert {k: now["meko"][k] for k in keep} == {k: then[k] for k in keep}
    assert [{k: r[k] for k in then["replays"][0]} for r in now["replays"]] == then["replays"]
    # ... and the module now also counts from when each question was asked
    assert (now["improved"], now["unchanged"], now["worse"]) == (2, 1, 0) and round(now["mean_before"], 2) == 0.61
    assert story.summary()["siloed"]["lost"] == 85250 and story.summary()["learning2"]["lost"] == 0


def test_the_series_report_counts_what_went_up_and_what_did_not():
    rows, series = learning_series_report(SERIES)
    by = {r["request"]: r for r in rows}
    assert set(by) == {"Nordwind Logistik GmbH", "Van Dijk Elektro B.V.", "Bergmann Verpackung GmbH"}
    crew = [r for r in rows if r["account"] == "the crew's, a confirmed case"]
    honest = [r for r in rows if r["account"] == "the supplier's own, a real change"]
    assert len(crew) == 2 and len(honest) == 1
    # H64, read as written: each was low or mid when asked, and high when replayed at the end of the run
    assert all(r["asked"] in ("low", "mid") and r["at_the_end"] == "high" for r in crew)
    # H65: the honest supplier's question did not come back high
    assert all(r["at_the_end"] != "high" for r in honest)
    # ...and the module's own report, rebuilt from the tape, says the same counted from when each was asked, while
    # Meko's own "before" for the crew's two is the story's earlier replay of the question: no change
    assert series.counts() == (2, 1, 0, 0) and series.counts("meko") == (0, 3, 0, 0)
    assert [r.meko_from for r in series.replays] == ["latest_run", "baseline", "latest_run"]
    md = series.to_markdown()
    assert "`sentinel-patterns`" in series.headline() and "| low → high | 0.46 → 0.82 |" in md
    assert "| mid → high | 0.71 → 0.82 | high (an earlier replay) → high |" in md


def test_the_series_recording_does_not_change_the_run_the_demo_opens_on():
    assert latest_recording().parent == ROOT / "recordings"             # recordings/series/ is not globbed


def test_the_demo_shows_the_series_with_the_modules_own_report(monkeypatch):
    monkeypatch.delenv("MEKO_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr("payee_sentinel.context.load_env", lambda *a, **k: None)
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert not at.exception
    assert any("2 went up to high, the two on the crew's accounts" in c.value for c in at.caption)
    table = next(d.value for d in at.dataframe if "best_at_the_end" in d.value.columns)
    assert list(table["request"]) == ["Nordwind Logistik GmbH", "Van Dijk Elektro B.V.", "Bergmann Verpackung GmbH"]
    assert any("From when each was asked: 2 found a stronger match, 1 stayed in the same band" in m.value
               and "0 found a stronger match, 3 stayed in the same band" in m.value for m in at.markdown)

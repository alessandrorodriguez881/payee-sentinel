"""The self-learning series: every weak search of a run replayed once, on the offline stand-in and on fakes."""
import random
import time

from payee_sentinel import learning_series as ls
from payee_sentinel.context.base import now_iso
from payee_sentinel.context.local import LocalMeko
from payee_sentinel.context.meko import MekoClient
from payee_sentinel.context.replay import Recorder, Replayer
from payee_sentinel.scenario import fictional_iban


def _offline_run(store):
    """A run on the given store: an old search, three new ones (one asked twice), the case file, then the series."""
    dp = store.ensure_datapack("patterns")
    conv = store.conversation_create(dp, "vendor_master", "series test")
    iban = fictional_iban(random.Random(5), "LT")
    store.context_search(dp, conv, "vendor_master", "an old question from before the run")
    time.sleep(0.01)
    start = now_iso()
    time.sleep(0.01)
    asked = f"Has the bank account {iban} appeared in an earlier confirmed fraud case?"
    other = "Is the quarterly maintenance invoice from the cleaning company due this week?"
    for q in (asked, other, asked):                     # the first question is asked twice: it counts once
        store.context_search(dp, conv, "vendor_master", q)
        time.sleep(0.01)
    key = store.knowledge_upload(dp, "case-V102.md",
                                 f"# Confirmed fraud case V102\nAttacker bank account {iban}, used after a portal "
                                 f"takeover.".encode("utf-8"), conversation_id=conv)
    store.knowledge_ready(dp, key, conv)
    return ls.run_series(store, dp, conv, since=start), asked, other


def test_offline_each_weak_search_is_replayed_once_after_the_case_file_is_added():
    series, asked, other = _offline_run(LocalMeko())
    assert series.questions == 2 and [r.query for r in series.replays] == [other, asked]   # by newest asking
    by_query = {r.query: r for r in series.replays}
    assert by_query[asked].before == "low" and by_query[asked].change > 0
    assert by_query[other].before == "low" and by_query[other].change == 0
    assert (series.improved(), series.unchanged(), series.worse(), series.no_answer()) == (1, 1, 0, 0)
    assert "an old question" not in series.to_markdown()


def test_a_recorded_series_replays_the_same(tmp_path):
    recorder = Recorder(LocalMeko(), "simulator")
    recorded, _, _ = _offline_run(recorder)
    assert any(e["method"] == "query_log" for e in recorder.entries)
    replayed, _, _ = _offline_run(Replayer(recorder.save(tmp_path / "series.json", run_id="series")))
    assert replayed.as_dict() == recorded.as_dict()


class Fake:
    def __init__(self, rows, verdicts):
        self.rows, self.verdicts, self.replayed = rows, verdicts, []

    def query_log(self, datapack_id, conversation_id, since=None):
        return list(self.rows)

    def selflearning_verify(self, datapack_id, conversation_id, log_id):
        self.replayed.append(log_id)
        return self.verdicts.get(log_id, {})


def _row(i, query, band, score=0.1):
    return dict(id=f"r{i}", query=query, band=band, best_score=score, agent_id="vendor_master",
                searched_at=f"2026-12-14T20:{i:02d}:00+00:00")


def test_the_limit_the_repeated_question_and_the_reasons_for_leaving_one_out():
    rows = [_row(i, f"q{i}", "low") for i in range(12)]
    rows += [_row(20, "strong", "high", 0.9), _row(21, "ungraded", None), _row(22, "q0", "mid", 0.3)]  # q0 again
    fake = Fake(rows, {})
    series = ls.run_series(fake, "patterns", "conv", limit=10)
    assert series.questions == 14
    assert fake.replayed == [f"r{i}" for i in range(1, 11)]       # oldest first; q0 counts at its newest asking
    assert dict(series.left_out) == {"strong": "high when asked", "ungraded": "no grade in the log",
                                     "q11": "over the limit of 10 replays", "q0": "over the limit of 10 replays"}
    assert series.no_answer() == 10 and series.improved() == series.worse() == 0     # no verdict is not "worse"
    assert "10 came back without a band" in series.headline()


def test_counts_means_and_the_report():
    rows = [_row(1, "a", "low", 0.1), _row(2, "b", "mid", 0.5), _row(3, "c", "low", 0.0)]
    verdicts = {"r1": dict(before=dict(band="low", best_score=0.1), after=dict(band="high", best_score=0.9)),
                "r2": dict(before=dict(band="mid", best_score=0.5), after=dict(band="mid", best_score=0.55)),
                "r3": dict(before=dict(band="low", best_score=0.0), after=dict(band="mid", best_score=0.4))}
    series = ls.run_series(Fake(rows, verdicts), "patterns", "conv")
    assert (series.improved(), series.unchanged(), series.worse(), series.no_answer()) == (2, 1, 0, 0)
    assert abs(series.mean("before") - 0.2) < 1e-9 and abs(series.mean("after") - 1.85 / 3) < 1e-9
    headline = series.headline()
    assert "3 weak searches" in headline and "2 found a stronger match" in headline and "0.20 → 0.62" in headline
    assert "| a | vendor_master | 2026-12-14T20:01:00+00:00 | low → high | 0.10 → 0.90 |" in series.to_markdown()
    assert series.as_dict()["improved"] == 2 and len(series.as_dict()["replays"]) == 3
    assert ls.run_series(Fake([], {}), "patterns", "conv").headline().startswith("No weak search to replay")


def test_a_question_meko_replayed_before_counts_from_when_it_was_asked_and_keeps_mekos_reading():
    """Meko compares a replay with the latest earlier replay of the question (`source: latest_run`): when the story
    already replayed it, Meko's own reading is high -> high. The series counts from the grade when asked."""
    rows = [_row(1, "crew", "low", 0.46), _row(2, "honest", "mid", 0.67)]
    verdicts = {"r1": dict(before=dict(run_no=1, band="high", best_score=0.82, source="latest_run"),
                           after=dict(run_no=2, band="high", best_score=0.82), outcome="no_change"),
                "r2": dict(before=dict(run_no=None, band="mid", best_score=0.67, source="baseline"),
                           after=dict(run_no=1, band="mid", best_score=0.67), outcome="no_change")}
    series = ls.run_series(Fake(rows, verdicts), "patterns", "conv")
    crew, honest = series.replays
    assert (crew.asked_band, crew.asked_score, crew.before, crew.score_before, crew.meko_from) == \
        ("low", 0.46, "high", 0.82, "latest_run")
    assert crew.change == 2 and crew.meko_change == 0 and honest.change == honest.meko_change == 0
    assert series.counts() == (1, 1, 0, 0) and series.counts("meko") == (0, 2, 0, 0)
    assert abs(series.mean("before") - 0.565) < 1e-9 and abs(series.mean("before", "meko") - 0.745) < 1e-9
    headline = series.headline()
    assert "From when each was asked: 1 found a stronger match, 1 stayed in the same band" in headline
    assert "for 1 of them starts from an earlier replay of the question: 0 found a stronger match" in headline
    md = series.to_markdown()
    assert "| crew | vendor_master | 2026-12-14T20:01:00+00:00 | low → high | 0.46 → 0.82 | high (an earlier replay) → high |" in md
    assert "| mid → mid | 0.67 → 0.67 | mid (the asking) → mid |" in md
    d = series.as_dict()
    assert (d["improved"], d["meko"]["improved"], d["replays"][0]["meko_from"]) == (1, 0, "latest_run")
    # when Meko's "before" is the asking, the two readings agree and the headline says it once
    same = ls.run_series(Fake(rows[1:], {"r2": verdicts["r2"]}), "patterns", "conv")
    assert "Meko's own comparison" not in same.headline()


def test_real_meko_query_log_keeps_the_runs_searches_oldest_first():
    client = object.__new__(MekoClient)
    seen = {}

    def tool(agent_id, name, args, summary=""):
        seen.update(name=name, args=args)
        return {"rows": [dict(id="b", searched_at="2026-12-14T20:10:00+00:00"),
                         dict(id="a", searched_at="2026-12-14T20:05:00+00:00"),
                         dict(id="old", searched_at="2026-12-14T19:50:00+00:00"),
                         dict(id="slack", searched_at="2026-12-14T19:59:00+00:00")]}
    client._tool = tool
    rows = client.query_log("dp", "conv", since="2026-12-14T20:00:00+00:00")
    assert seen["name"] == "selflearning_query_log" and seen["args"]["band"] == "all"
    assert [r["id"] for r in rows] == ["slack", "a", "b"]          # two minutes of slack, as in search_log

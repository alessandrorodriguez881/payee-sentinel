"""Round 13 on Meko Cloud (`scripts/round13_cloud.py`, docs/HYPOTHESES.md H72-H73): one period of round 4 recorded on
Meko Cloud. These tests need no key: the period is recorded on the simulator and replayed from its tape, as the run on
Meko Cloud is, and the E22 count is checked on a made-up log."""
import importlib.util
from pathlib import Path

import httpx
import pytest

from payee_sentinel.context.local import LocalMeko
from payee_sentinel.context.meko import MekoError
from payee_sentinel.context.replay import Recorder, Replayer
from payee_sentinel.evaluate import run, run_chain
from payee_sentinel.scenario import generate

ROOT = Path(__file__).resolve().parents[1]


def _script():
    spec = importlib.util.spec_from_file_location("round13_cloud", ROOT / "scripts" / "round13_cloud.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_period_replays_from_its_tape_and_matches_the_worked_out_figures(tmp_path):
    cloud = _script()
    store = Recorder(LocalMeko(), "simulator")
    recorded = run(generate(cloud.SEED), "learning2", store, True, 0.7, datapacks=cloud.DATAPACKS, case_files=True)
    tape = store.save(tmp_path / "tape.json", "test", round13_cloud=dict(seed=cloud.SEED))
    replayed = run(generate(cloud.SEED), "learning2", Replayer(tape), True, 0.7, datapacks=cloud.DATAPACKS,
                   case_files=True)
    sim = run_chain([cloud.SEED], "learning2", True, 0.7)[0]
    rows = [cloud.outcome(r) for r in (recorded, replayed, sim)]
    assert rows[0] == rows[1] == rows[2]
    assert {k: rows[0][k] for k in cloud.SIMULATOR} == cloud.SIMULATOR          # 8 of 8 stopped, €0, 4 frictions
    assert cloud.verdicts(rows[2], rows[1]) == {"H72": dict(holds=True, stopped=8, money=0.0),
                                                "H73": dict(holds=True, frictions=4)}
    assert cloud.compare(sim, replayed) == dict(attacks=[], only_on_meko_cloud=[], only_on_simulator=[])
    assert sum(e["method"] == "memory_search" for e in store.entries) == 252  # the memory searches the run spends


def test_case_file_reads_count_what_a_read_missed_and_what_it_should_not_have_seen():
    cloud = _script()
    writes = [dict(datapack="s", conversation="c1", ids=["a"], t=1.0), dict(datapack="s", conversation="c1",
                                                                         ids=["b"], t=2.0),
              dict(datapack="s", conversation="c2", ids=["c"], t=3.0)]
    reads = [dict(datapack="s", run_id="c1", query="q1", limit=100, ids=["a", "b"], t=4.0),    # all there
             dict(datapack="s", run_id="c1", query="q2", limit=100, ids=["a"], t=5.0),         # b missed, 3 s on
             dict(datapack="s", run_id="c2", query="q3", limit=100, ids=["c", "old"], t=6.0),  # one not ours
             dict(datapack="s", run_id=None, query="q4", limit=20, ids=[], t=7.0)]             # not a case file
    out = cloud.case_file_reads(writes, reads)
    assert out["case_file_reads"] == 3
    assert out["reads_that_missed"] == [dict(query="q2", written_before=2, returned=1, missed=1,
                                             seconds_since_write=[3.0])]
    assert out["reads_with_foreign_memories"] == [dict(query="q3", not_written_by_this_run=1)]


def test_a_request_that_fails_in_transit_or_with_5xx_is_tried_again_and_counted():
    cloud = _script()
    answers = iter([httpx.Response(503, text="busy"), httpx.Response(200, json={"data": {"items": [
        {"datapack_name": "sl-probe-a_case", "datapack_id": "dp-1"}]}}), httpx.Response(400, text="bad request")])
    client = type("Quick", (cloud.Patient,), {"WAITS": (0, 0, 0)})(
        api_key="mko_tkn_test", transport=httpx.MockTransport(lambda request: next(answers)))
    assert client.ensure_datapack("sl-probe-a_case") == "dp-1"                  # 503, then the answer
    assert [r["status"] for r in client.retries] == [503]
    with pytest.raises(MekoError):                                              # a 400 is not tried again
        client.ensure_datapack("sl-probe-b_cards")
    assert len(client.retries) == 1

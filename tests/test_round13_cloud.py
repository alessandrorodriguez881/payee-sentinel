"""Round 13 on Meko Cloud (`scripts/round13_cloud.py`, docs/HYPOTHESES.md H72-H73): one period of round 4 recorded on
Meko Cloud. These tests need no key: the period is recorded on the simulator and replayed from its tape, as the run on
Meko Cloud is, and the E22 count is checked on a made-up log."""
from datetime import datetime, timedelta
import importlib.util
import json
from pathlib import Path

import httpx
import pytest

from payee_sentinel.agents import Signal
from payee_sentinel.context.base import Hit
from payee_sentinel.context.local import LocalMeko
from payee_sentinel.context.meko import MekoError
from payee_sentinel.context.replay import Recorder, Replayer, latest_recording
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
    as_recorded = json.loads(tape.read_text(encoding="utf-8"))
    kept = cloud.published(as_recorded, generate(cloud.SEED))          # as it would go into the repository
    assert kept != as_recorded and cloud.restored(kept, generate(cloud.SEED)) == as_recorded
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


def test_the_cloud_run_replays_from_its_tape_as_its_summary_says(tmp_path):
    """The period recorded on Meko Cloud (`recordings/round13_cloud/`), replayed with no key: the same outcome as the
    summary in `data/round13/cloud_501.json`, and the same verdicts against the simulator."""
    cloud = _script()
    summary_path = ROOT / "data" / "round13" / f"cloud_{cloud.SEED}.json"
    if not summary_path.exists():
        pytest.skip("not run on Meko Cloud yet")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    kept = json.loads((ROOT / summary["tape"]).read_text(encoding="utf-8"))
    assert kept["engine"] == "real Meko" and kept["round13_cloud"]["datapacks"] == cloud.DATAPACKS
    assert not kept["crashed"]
    head = cloud.restored(kept, generate(cloud.SEED))          # the world's numbers and domains, put back from the seed
    assert not cloud.PLACEHOLDER.search(json.dumps(head))
    tape = tmp_path / "as_run.json"
    tape.write_text(json.dumps(head), encoding="utf-8")
    replayed = run(generate(cloud.SEED), "learning2", Replayer(tape), True, 0.7, datapacks=cloud.DATAPACKS,
                   case_files=True, writeup_case_file=False)      # the write-up read as it ran on 16 Dec
    real, sim = cloud.outcome(replayed), cloud.outcome(run_chain([cloud.SEED], "learning2", True, 0.7)[0])
    assert real == summary["rows"]["meko_cloud"] and sim == summary["rows"]["simulator"]
    assert cloud.verdicts(sim, real) == summary["verdicts"]
    assert sum(e["method"] == "memory_search" for e in head["entries"]) == summary["memory_searches"]
    writeups = cloud.writeup_reads(head["entries"])                             # E22, worked out from the tape
    assert writeups == summary["e22_writeup_reads"]
    assert summary["e22"]["case_file_reads"] + writeups["reads"] == summary["memory_searches"]
    assert latest_recording().name == "real-meko-2026-12-10-0df69c53.json"      # the demo does not pick it


# ---------- the second account (docs/HYPOTHESES.md H74-H75 and E23, 17 Dec) ----------

def test_the_period_on_the_second_accounts_datapacks_replays_and_matches_too(tmp_path):
    cloud = _script()
    store = Recorder(LocalMeko(), "simulator")
    recorded = run(generate(cloud.SEED), "learning2", store, True, 0.7, datapacks=cloud.DATAPACKS_2, case_files=True)
    tape = store.save(tmp_path / "tape.json", "test", round13_cloud=dict(seed=cloud.SEED))
    replayed = run(generate(cloud.SEED), "learning2", Replayer(tape), True, 0.7, datapacks=cloud.DATAPACKS_2,
                   case_files=True)
    sim = run_chain([cloud.SEED], "learning2", True, 0.7)[0]
    rows = [cloud.outcome(r) for r in (recorded, replayed, sim)]
    assert rows[0] == rows[1] == rows[2]
    assert {k: rows[0][k] for k in cloud.LEARNED} == cloud.LEARNED                 # 8 patterns and 4 look-alikes
    assert cloud.verdicts_2(rows[2], rows[1]) == {
        "H74": dict(holds=True, patterns=8, lookalikes=4),
        "H75": dict(holds=True, stopped=8, money=0.0, frictions=4)}
    searches = sum(e["method"] == "memory_search" for e in store.entries)
    assert searches == 252 < cloud.BRAKE
    assert cloud.writeup_reads(json.loads(tape.read_text(encoding="utf-8"))["entries"])["reads"] == 0


def test_h74_holds_only_if_the_period_learns_as_the_simulator_does():
    cloud = _script()
    sim = cloud.outcome(run_chain([cloud.SEED], "learning2", True, 0.7)[0])
    for patterns, lookalikes, holds in ((8, 4, True), (7, 3, True), (6, 4, False), (8, 2, False), (0, 0, False),
                                        (9, 4, False)):
        real = dict(sim, patterns_approved=patterns, lookalikes_approved=lookalikes)
        assert cloud.verdicts_2(sim, real)["H74"]["holds"] is holds


class _Datapacks:
    """A stand-in for the client in `ready`: the account's datapacks, and which of them hold a memory."""
    def __init__(self, names, full=()):
        self.names, self.full, self.made = list(names), set(full), []

    def _rest(self, method, path, **kw):
        assert (method, path) == ("GET", "/datapacks?limit=100")
        return {"items": [{"datapack_name": n, "datapack_id": f"id-{n}"} for n in self.names]}

    def ensure_datapack(self, name):
        if name not in self.names:
            self.made.append(name)
        return f"id-{name}"

    def promoted_list(self, datapack_id):
        return []

    def memory_list(self, datapack_id):
        return ["a memory"] if datapack_id.removeprefix("id-") in self.full else []


def test_the_run_creates_no_datapack_and_stops_on_one_that_is_not_empty():
    cloud = _script()
    names = list(cloud.DATAPACKS_2.values())
    assert cloud.ready(_Datapacks(names + ["sentinel-signals"]), cloud.DATAPACKS_2, cloud.DATAPACKS_2) == {
        k: f"id-{v}" for k, v in cloud.DATAPACKS_2.items()}
    short = _Datapacks(names[1:])
    with pytest.raises(SystemExit, match="no datapack is created"):
        cloud.ready(short, cloud.DATAPACKS_2, cloud.DATAPACKS_2)
    assert short.made == []
    with pytest.raises(SystemExit, match="is not empty"):
        cloud.ready(_Datapacks(names, full=[cloud.DATAPACKS_2["audit"]]), cloud.DATAPACKS_2, cloud.DATAPACKS_2)


def test_the_brakes_stop_the_run_at_once():
    cloud = _script()
    asked = []
    client = type("Quick", (cloud.Patient,), {"WAITS": (0, 0, 0)})(
        api_key="mko_tkn_test", transport=httpx.MockTransport(lambda request: asked.append(request) or
                                                              httpx.Response(500, text="no request expected")))
    client.brake, client.reads = 2, [{}, {}]
    with pytest.raises(cloud.Brake, match="2 memory searches made"):         # stopped before it asks Meko
        client.memory_search("dp", "conv", "agent", "a query")
    assert asked == []
    for answer in (httpx.Response(429, text="Too Many Requests"), httpx.Response(402, text="Payment Required"),
                   httpx.Response(503, text="memory search quota exceeded")):
        client = type("Quick", (cloud.Patient,), {"WAITS": (0, 0, 0)})(
            api_key="mko_tkn_test", transport=httpx.MockTransport(lambda request, a=answer: a))
        with pytest.raises(cloud.Brake):
            client.ensure_datapack("sl-probe-c_code")
        assert client.retries == []                                            # never tried again


def test_a_used_up_quota_inside_a_normal_reply_stops_the_run_too():
    """Meko names a used-up quota in the tool's reply, with HTTP 200 and `isError` false (docs.mekodata.ai, 28 Dec): a
    search, a memory to write or a read of the approved ones stops the run, and none passes for an empty answer."""
    cloud = _script()

    def handler(request):
        body = json.loads(request.content)
        out = {"error": "free_tier_limit_reached", "metric_name": "memory_searches"}
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body.get("id"), "result": {} if body["method"] ==
                              "initialize" else {"isError": False, "content": [{"type": "text",
                                                                               "text": json.dumps(out)}]}})
    for ask in (lambda c: c.memory_search("dp", "conv", "agent", "a query", run_id="case 1"),
                lambda c: c.memory_add("dp", "conv", "agent", "a signal"), lambda c: c.collective("dp", "conv", "agent")):
        client = cloud.CachedPatient(api_key="mko_tkn_test", transport=httpx.MockTransport(handler))
        with pytest.raises(cloud.Brake, match="free_tier_limit_reached"):
            ask(client)
        assert client.retries == client.reads == client.writes == [] and client.cache.held == {}


def test_the_second_accounts_run_replays_from_its_tape_as_its_summary_says(tmp_path):
    """The period recorded on the second account (`recordings/round13_cloud/`), replayed with no key: the same
    outcome as `data/round13/cloud_501_account2.json`, and the same verdicts against the simulator."""
    cloud = _script()
    summary_path = ROOT / "data" / "round13" / cloud.ACCOUNTS[2]["out"]
    if not summary_path.exists():
        pytest.skip("not run on the second account yet")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    kept = json.loads((ROOT / summary["tape"]).read_text(encoding="utf-8"))
    assert kept["engine"] == "real Meko" and kept["round13_cloud"]["datapacks"] == cloud.DATAPACKS_2
    assert kept["round13_cloud"]["account"] == summary["account"] == 2 and not kept["crashed"]
    head = cloud.restored(kept, generate(cloud.SEED))
    assert not cloud.PLACEHOLDER.search(json.dumps(head))
    tape = tmp_path / "as_run.json"
    tape.write_text(json.dumps(head), encoding="utf-8")
    replayed = run(generate(cloud.SEED), "learning2", Replayer(tape), True, 0.7, datapacks=cloud.DATAPACKS_2,
                   case_files=True)
    real, sim = cloud.outcome(replayed), cloud.outcome(run_chain([cloud.SEED], "learning2", True, 0.7)[0])
    assert real == summary["rows"]["meko_cloud"] and sim == summary["rows"]["simulator"]
    assert cloud.verdicts_2(sim, real) == summary["verdicts"]
    searches = sum(e["method"] == "memory_search" for e in head["entries"])
    assert searches == summary["memory_searches"] == kept["memory_searches"] <= cloud.BRAKE
    naming = cloud.writeup_reads(head["entries"])
    assert naming == summary["reads_naming_more_than_one_supplier"]
    assert summary["e22"]["case_file_reads"] + naming["reads"] == summary["memory_searches"]
    assert latest_recording().name == "real-meko-2026-12-10-0df69c53.json"      # the demo does not pick it


# ---------- round 4's second period on the second account (docs/HYPOTHESES.md H104-H107 and E30, 21 Dec) ----------

class _Approved(_Datapacks):
    """The second account's datapacks after the first period: how many approved memories each one holds."""
    def __init__(self, names, approved):
        super().__init__(names)
        self.approved = approved

    def promoted_list(self, datapack_id):
        return [object()] * self.approved.get(datapack_id.removeprefix("id-"), 0)


def test_the_second_period_stops_unless_it_finds_what_the_first_one_approved():
    cloud = _script()
    names, dp = list(cloud.DATAPACKS_2.values()), cloud.DATAPACKS_2
    as_left = {dp["patterns"]: 8, dp["legit"]: 4, dp["signals"]: 0}
    assert cloud.ready(_Approved(names, as_left), dp, (), cloud.PERIOD2["carried"]) == {
        k: f"id-{v}" for k, v in dp.items()}
    for wrong in ({**as_left, dp["patterns"]: 0}, {**as_left, dp["legit"]: 5}):
        with pytest.raises(SystemExit, match="not the .* the first period approved"):
            cloud.ready(_Approved(names, wrong), dp, (), cloud.PERIOD2["carried"])
    with pytest.raises(SystemExit, match="second account"):
        cloud.main(["--account", "1", "--period", "2"])


def test_the_second_period_starts_from_what_the_first_approved_and_follows_the_simulator(tmp_path):
    """Seed 502 on the second account's datapacks after seed 501 ran there, as on Meko Cloud since 17 Dec: recorded on
    the simulator and replayed, it is the simulator's second period (`carry_learning`), and H104-H107 hold."""
    cloud = _script()
    base = LocalMeko()
    run(generate(501), "learning2", base, True, 0.7, datapacks=cloud.DATAPACKS_2, case_files=True)
    ids = {k: base.ensure_datapack(name) for k, name in cloud.DATAPACKS_2.items()}
    assert {k: len(base.promoted_list(ids[k])) for k in cloud.PERIOD2["carried"]} == cloud.PERIOD2["carried"]
    store = Recorder(base, "simulator")
    recorded = run(generate(502), "learning2", store, True, 0.7, datapacks=cloud.DATAPACKS_2, case_files=True)
    tape = store.save(tmp_path / "tape.json", "test", round13_cloud=dict(seed=502, after=[501]))
    replayed = run(generate(502), "learning2", Replayer(tape), True, 0.7, datapacks=cloud.DATAPACKS_2,
                   case_files=True)
    sim = run_chain([501, 502], "learning2", True, 0.7)[1]
    rows = [cloud.outcome(r) for r in (recorded, replayed, sim)]
    assert rows[0] == rows[1] == rows[2]
    want = {k: v for k, v in cloud.PERIOD2["simulator"].items() if k != "mean_steps"}
    assert {k: rows[2][k] for k in want} == want                    # worked out before the run (H104-H106)
    assert cloud.steps(replayed) == cloud.steps(sim)
    assert cloud.steps(sim)["mean"] == cloud.PERIOD2["simulator"]["mean_steps"]         # H107
    assert all(v["holds"] for v in cloud.verdicts_p2(rows[2], rows[1], cloud.steps(replayed)).values())
    entries = json.loads(tape.read_text(encoding="utf-8"))["entries"]
    assert sum(e["method"] == "memory_search" for e in entries) == 292 < cloud.PERIOD2["brake"]
    assert cloud.first_collective_reads(entries, ids) == cloud.PERIOD2["carried"]      # E30: the 8 and 4 carried


def test_h104_to_h107_fail_as_written():
    cloud = _script()
    sim = cloud.outcome(run_chain([501, 502], "learning2", True, 0.7)[1])
    good = dict(mean=2.25)
    assert all(v["holds"] for v in cloud.verdicts_p2(sim, sim, good).values())
    assert not cloud.verdicts_p2(sim, sim, dict(mean=2.24))["H107"]["holds"]
    assert not cloud.verdicts_p2(sim, sim, dict(mean=None))["H107"]["holds"]
    assert not cloud.verdicts_p2(sim, dict(sim, patterns_approved=4), good)["H106"]["holds"]
    assert not cloud.verdicts_p2(sim, dict(sim, lookalikes_approved=8), good)["H106"]["holds"]
    assert not cloud.verdicts_p2(sim, dict(sim, frictions=7), good)["H105"]["holds"]
    assert cloud.verdicts_p2(sim, dict(sim, frictions=6), good)["H105"]["holds"]
    lost = dict(sim, money=100.0)
    assert not cloud.verdicts_p2(sim, lost, good)["H104"]["holds"]


def test_the_second_period_replays_from_its_tape_as_its_summary_says(tmp_path):
    """Round 4's second period recorded on the second account on 21 Dec, replayed with no key: the outcome and steps
    of `data/round13/cloud_502_after_501_account2.json`, its verdicts (H104-H107) and what its first reads of the
    collective memory returned (E30)."""
    cloud = _script()
    summary_path = ROOT / "data" / "round13" / cloud.PERIOD2["out"]
    if not summary_path.exists():
        pytest.skip("the second period has not run yet")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    kept = json.loads((ROOT / summary["tape"]).read_text(encoding="utf-8"))
    seed = cloud.PERIOD2["seed"]
    assert kept["engine"] == "real Meko" and kept["round13_cloud"]["datapacks"] == cloud.DATAPACKS_2
    assert kept["round13_cloud"]["seed"] == summary["seed"] == seed and kept["round13_cloud"]["after"] == [501]
    assert kept["round13_cloud"]["account"] == summary["account"] == 2 and not kept["crashed"]
    head = cloud.restored(kept, generate(seed))
    assert not cloud.PLACEHOLDER.search(json.dumps(head))
    tape = tmp_path / "as_run.json"
    tape.write_text(json.dumps(head), encoding="utf-8")
    replayed = run(generate(seed), "learning2", Replayer(tape), True, 0.7, datapacks=cloud.DATAPACKS_2,
                   case_files=True)
    simulated = run_chain([501, seed], "learning2", True, 0.7)[1]
    real, sim = cloud.outcome(replayed), cloud.outcome(simulated)
    assert real == summary["rows"]["meko_cloud"] and sim == summary["rows"]["simulator"]
    assert cloud.steps(replayed) == summary["steps"]["meko_cloud"] and cloud.steps(simulated) == summary["steps"]["simulator"]
    assert cloud.verdicts_p2(sim, real, cloud.steps(replayed)) == summary["verdicts"]
    searches = sum(e["method"] == "memory_search" for e in head["entries"])
    assert searches == summary["memory_searches"] == kept["memory_searches"] <= cloud.PERIOD2["brake"]
    assert cloud.first_collective_reads(head["entries"], summary["datapack_ids"]) == \
        summary["e30_first_collective_reads"] == cloud.PERIOD2["carried"]
    naming = cloud.writeup_reads(head["entries"])
    assert naming == summary["reads_naming_more_than_one_supplier"]
    assert summary["e22"]["case_file_reads"] + naming["reads"] == summary["memory_searches"]
    assert latest_recording().name == "real-meko-2026-12-10-0df69c53.json"      # the demo does not pick it


# ---------- a third world: seed 511 on the first account, with a read cache (docs/HYPOTHESES.md H108-H111) ----------

def _cached_simulator(cloud):
    return type("CachedLocal", (cloud.Cached, LocalMeko), {})()


def test_the_read_cache_changes_no_decision_and_world_511_fits_the_brake():
    """On the simulator, world 511 with the read cache makes every decision it makes without it, with 165 memory
    searches instead of 286 (the cache answers 121), and gives the figures worked out before the run."""
    cloud = _script()
    plain, cached = LocalMeko(), _cached_simulator(cloud)
    seed, want = cloud.WORLD["seed"], cloud.WORLD["simulator"]
    a = run(generate(seed), "learning2", plain, True, 0.7, datapacks=cloud.DATAPACKS, case_files=True)
    b = run(generate(seed), "learning2", cached, True, 0.7, datapacks=cloud.DATAPACKS, case_files=True)
    assert cloud.outcome(a) == cloud.outcome(b) and cloud.steps(a) == cloud.steps(b)
    assert cloud.compare(a, b) == dict(attacks=[], only_on_meko_cloud=[], only_on_simulator=[])
    searches = lambda store: sum(c.tool == "memory_search" for c in store.calls)  # noqa: E731
    assert dict(without_cache=searches(plain), with_cache=searches(cached),
                answered_by_cache=len(cached.cache.answered)) == cloud.WORLD["memory_searches"]
    assert searches(cached) < cloud.WORLD["brake"] < searches(plain)
    sim = run_chain([seed], "learning2", True, 0.7)[0]
    row = cloud.outcome(sim)
    assert row == cloud.outcome(a) and {k: row[k] for k in want if k != "mean_steps"} == {
        k: v for k, v in want.items() if k != "mean_steps"}
    assert cloud.steps(sim)["mean"] == want["mean_steps"]
    assert cloud.verdicts_world(row, cloud.outcome(b), cloud.steps(b)) == {
        "H108": dict(holds=True, stopped=8, money=0.0), "H109": dict(holds=True, frictions=4),
        "H110": dict(holds=True, patterns=7, lookalikes=9), "H111": dict(holds=True, mean_steps=2.5)}


def test_the_memories_already_in_the_signals_datapack_change_nothing():
    """`sentinel-smoke` holds 69 memories of the smoke tests of 8 Nov and the 135 that the period of 16 Dec wrote. Every
    read of world 511 goes through a supplier's case file, so on the simulator, with that datapack filled first in the
    same way, it makes the same decisions, and no read returns a memory written before the run."""
    cloud = _script()

    class Watched(cloud.Cached, LocalMeko):
        outside = 0                                      # memory searches outside a case file

        def memory_search(self, datapack_id, conversation_id, agent_id, query, limit=10, run_id=None):
            self.outside += run_id is None
            return super().memory_search(datapack_id, conversation_id, agent_id, query, limit, run_id)

    filled = Watched()
    dp = filled.ensure_datapack(cloud.DATAPACKS["signals"], "smoke tests")
    conv = filled.conversation_create(dp, "smoke", "smoke test of 8 Nov")
    for i in range(69):
        v = f"V{i % 60 + 1:03d}"
        sig = Signal(("bank.foreign_iban", "email.bank_change_request", "contact.phone_changed")[i % 3], v,
                     datetime(2026, 10, 1) + timedelta(hours=17 * i), "smoke", ["smoke test"], "A smoke-test signal.")
        filled.memory_add(dp, conv, "smoke", f"Risk signal {sig.type} for vendor {v} at {sig.at:%Y-%m-%d %H:%M}. "
                          f"risk signals for vendor {v}", sig.metadata())
    run(generate(cloud.SEED), "learning2", filled, True, 0.7, case_files=True, writeup_case_file=False,
        datapacks=dict(cloud.DATAPACKS, patterns="patterns of 16 Dec", legit="look-alikes of 16 Dec"))
    there = set(filled.memories)
    assert len(there) > 69 + 100 and filled.outside > 0                  # 16 Dec's write-up read went by ranking
    filled.outside, seed = 0, cloud.WORLD["seed"]
    store = Recorder(filled, "simulator")
    after = run(generate(seed), "learning2", store, True, 0.7, datapacks=cloud.DATAPACKS, case_files=True)
    clean = run(generate(seed), "learning2", _cached_simulator(cloud), True, 0.7, datapacks=cloud.DATAPACKS,
                case_files=True)
    assert cloud.outcome(after) == cloud.outcome(clean) and cloud.steps(after) == cloud.steps(clean)
    assert filled.outside == 0 and not filled.context_searches
    reads = [e for e in store.entries if e["method"] == "memory_search"]
    assert len(reads) == cloud.WORLD["memory_searches"]["without_cache"]
    assert not [h for e in reads for h in e["result"] if h["__hit__"]["id"] in there]


def test_a_read_the_cache_answers_asks_meko_nothing_and_is_no_memory_search(monkeypatch):
    cloud = _script()
    asked = []

    def search(self, datapack_id, conversation_id, agent_id, query, limit=10, run_id=None):
        asked.append((datapack_id, run_id, query))
        return [Hit(f"m{len(asked)}", "a signal", 1.0, {"kind": "signal"})]

    monkeypatch.setattr(cloud.meko.MekoClient, "memory_search", search)
    monkeypatch.setattr(cloud.meko.MekoClient, "memory_add", lambda self, *a, **kw: ["new"])
    monkeypatch.setattr(cloud.meko.MekoClient, "promote", lambda self, datapack_id, ids: list(ids))
    client = cloud.CachedPatient(api_key="mko_tkn_test", transport=httpx.MockTransport(
        lambda request: httpx.Response(500, text="no request expected")))
    client.brake = 2
    first = client.memory_search("dp", "agent session", "payments", "q", 100, run_id="case 1")
    again = client.memory_search("dp", "another session", "auditor", "q", 100, run_id="case 1")
    assert again == first and again is not first and len(asked) == len(client.reads) == 1
    client.memory_add("dp", "case 2", "portal", "a signal of another supplier")
    assert client.memory_search("dp", "s", "payments", "q", 100, run_id="case 1") == first and len(asked) == 1
    client.memory_add("dp", "case 1", "portal", "a new signal of this supplier")       # its case file changed
    client.memory_search("dp", "s", "payments", "q", 100, run_id="case 1")
    assert len(asked) == len(client.reads) == 2
    with pytest.raises(cloud.Brake, match="2 memory searches made"):                 # only Meko's count
        client.memory_search("dp", "s", "payments", "another query", 100, run_id="case 1")
    assert client.memory_search("dp", "s", "payments", "q", 100, run_id="case 1")    # the cache still answers
    client.promote("dp", ["new"])                                                     # a promotion forgets the datapack
    with pytest.raises(cloud.Brake):
        client.memory_search("dp", "s", "payments", "q", 100, run_id="case 1")
    client.brake = None
    client.memory_search("dp", "s", "payments", "q", 20)                              # no case file: never kept
    client.memory_search("dp", "s", "payments", "q", 20)
    assert len(asked) == 4 and len(client.cache.answered) == 3


def test_world_511_runs_alone_on_the_first_account_and_needs_only_its_approved_memories_empty():
    cloud = _script()
    names, empty = list(cloud.DATAPACKS.values()), cloud.ACCOUNTS[cloud.WORLD["account"]]["empty"]
    smoke = [cloud.DATAPACKS["signals"]]                                 # sentinel-smoke holds 204 memories
    assert cloud.ready(_Datapacks(names, full=smoke), cloud.DATAPACKS, empty) == {
        k: f"id-{v}" for k, v in cloud.DATAPACKS.items()}
    for k in ("patterns", "legit"):
        with pytest.raises(SystemExit, match="is not empty"):
            cloud.ready(_Datapacks(names, full=smoke + [cloud.DATAPACKS[k]]), cloud.DATAPACKS, empty)
    for argv in (["--world", "511", "--account", "2"], ["--world", "511", "--account", "2", "--period", "2"]):
        with pytest.raises(SystemExit, match="first account"):
            cloud.main(argv)


def test_world_511_replays_from_its_tape_as_its_summary_says(tmp_path):
    """World 511 recorded on Meko Cloud on 23 Dec (`recordings/round13_cloud/`), replayed with no key: the outcome, the
    steps and the verdicts of `data/round13/cloud_511_account1.json` (H108-H111); the reads the cache answered are the
    tape's memory searches with no call to Meko, and no read Meko answered returned a memory the run did not write
    (E31)."""
    cloud = _script()
    summary_path = ROOT / "data" / "round13" / cloud.WORLD["out"]
    if not summary_path.exists():
        pytest.skip("world 511 has not run yet")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    kept = json.loads((ROOT / summary["tape"]).read_text(encoding="utf-8"))
    seed, how = cloud.WORLD["seed"], kept["round13_cloud"]
    assert kept["engine"] == "real Meko" and how["datapacks"] == cloud.DATAPACKS and how["read_cache"]
    assert how["seed"] == summary["seed"] == seed and how["after"] == [] and how["brake"] == cloud.WORLD["brake"]
    assert how["account"] == summary["account"] == cloud.WORLD["account"] and not kept["crashed"]
    head = cloud.restored(kept, generate(seed))
    assert not cloud.PLACEHOLDER.search(json.dumps(head))
    tape = tmp_path / "as_run.json"
    tape.write_text(json.dumps(head), encoding="utf-8")
    replayed = run(generate(seed), "learning2", Replayer(tape), True, 0.7, datapacks=cloud.DATAPACKS, case_files=True)
    simulated = run_chain([seed], "learning2", True, 0.7)[0]
    real, sim = cloud.outcome(replayed), cloud.outcome(simulated)
    assert real == summary["rows"]["meko_cloud"] and sim == summary["rows"]["simulator"]
    assert cloud.steps(replayed) == summary["steps"]["meko_cloud"]
    assert cloud.steps(simulated) == summary["steps"]["simulator"]
    assert cloud.verdicts_world(sim, real, cloud.steps(replayed)) == summary["verdicts"]
    reads = [e for e in head["entries"] if e["method"] == "memory_search"]
    asked = [e for e in reads if e["calls"]]
    assert len(asked) == summary["memory_searches"] == kept["memory_searches"] == \
        summary["read_cache"]["memory_searches"] <= cloud.WORLD["brake"]
    assert len(reads) - len(asked) == summary["read_cache"]["answered_by_cache"] == kept["answered_by_cache"]
    assert summary["e22"]["case_file_reads"] == len(asked) and not summary["e22"]["reads_with_foreign_memories"]
    assert latest_recording().name == "real-meko-2026-12-10-0df69c53.json"      # the demo does not pick it

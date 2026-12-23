"""Tokens on real Meko (`scripts/token_table_meko.py`, docs/HYPOTHESES.md H115-H118 and E33), tested without a key: the
simulator stands in for Meko Cloud and a fake for Groq, and the tape of the one run on Meko Cloud answers as it did."""
import importlib.util
import json
import re
from pathlib import Path

import httpx
import pytest

from payee_sentinel.context.local import LocalMeko
from payee_sentinel.context.meko import MekoError
from payee_sentinel.context.replay import Replayer
from payee_sentinel.reader import GroqReader
from payee_sentinel.tokens import GROQ_JSON, MEKO_JSON, markdown_groq, markdown_meko

ROOT = Path(__file__).resolve().parents[1]


def _script():
    spec = importlib.util.spec_from_file_location("token_table_meko", ROOT / "scripts" / "token_table_meko.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def fake_groq():
    """A fake Groq: a token per four characters of the request plus 300 for the template, and one sentence."""
    seen = []

    def handler(request):
        body = json.loads(request.content)
        seen.append(body)
        system, user = body["messages"][0]["content"], body["messages"][1]["content"]
        answer = dict(sentences=[dict(text="The agent stopped it under its rule.", memory_ids=[])])
        return httpx.Response(
            200, headers={"x-ratelimit-limit-tokens": "8000", "x-ratelimit-limit-requests": "1000"},
            json={"model": body["model"], "usage": {"prompt_tokens": (len(system) + len(user)) // 4 + 300,
                                                    "completion_tokens": 150},
                  "choices": [{"message": {"content": json.dumps(answer)}, "finish_reason": "stop"}]})
    return httpx.Client(transport=httpx.MockTransport(handler)), seen


def _old() -> dict:
    return json.loads(GROQ_JSON.read_text(encoding="utf-8"))


def test_the_plan_writes_each_run_conversation_again_and_searches_once_per_stop():
    t = _script()
    companies = t.plan()
    assert [len(c["stops"]) for c in companies] == [3, 2]
    assert [len(c["writes"]) for c in companies] == [25, 15]
    stops = [s for c in companies for s in c["stops"]]
    assert [s["label"] for s in stops] == [it["label"] for it in _old()["items"]]   # the stops of 23 Dec, 02:37
    assert {s["limit"] for s in stops} == {50}
    assert [len(s["decision"]["signals"]) for s in stops] == [11, 7, 11, 7, 5]
    assert all(s["query"].startswith("risk signals for vendor ") and s["query"].endswith(f"run {t.RUN_ID}-meko")
               or s["query"].endswith(f"run {t.RUN_ID}-weller-consortium") for s in stops)


def test_on_the_simulator_the_search_returns_the_run_and_the_agent_keeps_the_simulators_signals():
    t = _script()
    store = LocalMeko()
    client, seen = fake_groq()
    m, replies = t.measure(store, store.ensure_datapack(t.DATAPACK), GroqReader(client=client), _old(), "test",
                           pause=0, wait=lambda s: None)
    assert m["memory_searches"] == 5 and m["memories_written"] == 40 and len(seen) == 5
    rows = m["rows"]
    assert [r["held"] for r in rows] == [12, 21, 25, 8, 15] == [r["returned"] for r in rows]
    assert [r["kept"] for r in rows] == [11, 7, 11, 7, 5]
    assert m["verdicts"]["H115"] is True and m["verdicts"]["H116"] is True
    assert all("Signals behind it" in b["messages"][1]["content"] for b in seen)       # the trace, as the demo sends it
    for r, reply in zip(rows, replies):                    # the trace cites the memory ids the search returned
        assert r["memory_ids"] and all(i in reply["facts"] for i in r["memory_ids"])
        assert set(r["memory_ids"]) <= {h.id for h in reply["hits"]}
        assert r["at_0237"] == next(it["tokens"] for it in _old()["items"] if it["label"] == r["label"])
    s = m["verdicts"]["sums"]
    assert s["meko"] == sum(run["input_tokens"] for run in m["runs"]) and s["simulator"] == _old()["sums"]["meko"]


def test_the_section_shows_each_stop_and_mekos_own_numbers():
    t = _script()
    store = LocalMeko()
    client, _ = fake_groq()
    m, _ = t.measure(store, store.ensure_datapack(t.DATAPACK), GroqReader(client=client), _old(), "test", pause=0,
                     wait=lambda s: None)
    metric = dict(total_requests=0, tokens_saved_total=0, tokens_if_raw_total=0, savings_pct=0, score_high_total=0,
                  score_mid_total=0, score_low_total=0, memory_chunk_count=303, daily_activity={})
    audit = dict(metric, total_requests=13, tokens_saved_total=111800, tokens_if_raw_total=130000, savings_pct=0.86,
                 score_high_total=15, score_mid_total=67, score_low_total=9)
    after = dict(metric, memory_chunk_count=343, daily_activity={"2026-12-23": {"memory": 5, "hybrid": 0, "kb": 0}})
    m.update(when="23 Dec 2026 23:59", datapack=t.DATAPACK, searches_counted_before=918,
             metrics_before={t.DATAPACK: metric, "sentinel-audit": audit},
             metrics_after={t.DATAPACK: after, "sentinel-audit": audit})
    md = markdown_meko(m)
    assert md.count("\n| Hallberg") == 3 + 3 and md.count("\n| Weller") == 2 + 2    # the table, then each answer
    assert "| **All five** |" in md and "H115 holds" in md and "H116 holds" in md
    assert "| `sentinel-audit` |" in md and "111,800 of 130,000 (86 %)" in md and "15 / 67 / 9" in md
    assert f"| `{t.DATAPACK}` |" not in md                  # no context search there: not in Meko's efficiency table
    assert "5 more memory searches after the run (5 on 2026-12-23" in md and "from 303 to 343 memories" in md


def test_without_the_second_key_nothing_runs(monkeypatch, capsys):
    t = _script()
    monkeypatch.setattr(t, "load_env", lambda *a, **k: None)
    monkeypatch.delenv("MEKO_API_KEY_2", raising=False)
    monkeypatch.setenv("MEKO_API_KEY", "mko_tkn_the_first_account")    # never a stand-in for the second
    assert t.main([]) == 2
    assert "needs MEKO_API_KEY_2" in capsys.readouterr().out


def test_the_brakes_stop_a_sixth_search_and_a_quota_error():
    t = _script()
    store = LocalMeko()
    dp = store.ensure_datapack("x")
    braked = t.Braked(store, 1)
    braked.memory_search(dp, "c", "inbox", "anything", limit=5)
    with pytest.raises(t.Brake):
        braked.memory_search(dp, "c", "inbox", "anything", limit=5)

    class Refusing:
        def memory_search(self, *args, **kwargs):
            raise MekoError("memory_search: monthly quota exceeded")

        def memory_add(self, *args, **kwargs):
            request = httpx.Request("POST", "https://example.invalid/mcp")
            raise httpx.HTTPStatusError("402", request=request, response=httpx.Response(402, request=request))
    with pytest.raises(t.Brake):
        t.Braked(Refusing(), 5).memory_search(dp, "c", "inbox", "anything")
    with pytest.raises(t.Brake):
        t.Braked(Refusing(), 5).memory_add(dp, "c", "inbox", "a memory")


def test_the_account_count_takes_every_search_meko_shows():
    t = _script()
    shown = {"a": dict(daily_activity={"2026-12-17": {"memory": 252, "hybrid": 0, "kb": 0}}),
             "b": dict(daily_activity={"2026-12-18": {"memory": 2, "hybrid": 166, "kb": 1}})}
    assert t.searches_counted(shown) == 421


def test_the_tape_of_the_run_on_meko_cloud_gives_back_its_traces():
    """The run on Meko Cloud, replayed from its tape (recordings/tokens/): the same writes and searches in the same
    order, and the same memories, signals kept and traces as data/tokens/meko_cloud.json says."""
    t = _script()
    m = json.loads(MEKO_JSON.read_text(encoding="utf-8"))
    store = Replayer(ROOT / m["tape"]).member("second")
    got, replies = t.measure(store, m["datapack_id"], None, _old(), f"token measure {m['when']}")
    assert store.pos == len(store.entries) == 2 + m["memories_written"] + m["memory_searches"]
    keys = ("label", "held", "returned", "kept", "every_memory_returned", "memory_ids", "facts")
    assert [{k: r[k] for k in keys} for r in got["rows"]] == [{k: r[k] for k in keys} for r in m["rows"]]
    # The simulator draws new ids for an approved pattern and a decision trace on every run, so a fresh plan names
    # them differently from the run's own (which H116 compared with): the same signals, those ids aside.
    masked = lambda s: (s.type, s.vendor_id, s.at, s.agent, re.sub(r"\b[0-9a-f]{8}\b", "id", s.detail),   # noqa: E731
                        tuple(s.evidence))
    for r in replies:
        assert sorted(map(masked, r["kept"])) == sorted(map(masked, r["stop"]["decision"]["signals"]))
    assert all(r["same_as_simulator"] for r in m["rows"]) and m["verdicts"]["H116"] is True


def test_tokens_md_is_what_the_two_runs_wrote():
    """docs/TOKENS.md is the two runs' numbers, rendered: the table of 02:37 on Groq, then the traces from Meko."""
    m = json.loads(MEKO_JSON.read_text(encoding="utf-8"))
    md = (ROOT / "docs" / "TOKENS.md").read_text(encoding="utf-8")
    assert md == markdown_groq(_old()) + "\n" + markdown_meko(m)

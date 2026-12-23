"""The token table (`payee_sentinel/tokens.py`), tested without a key: a fake client counts and answers."""
import json
from types import SimpleNamespace

import httpx

from payee_sentinel.tokens import demo_items, main


class CountingClient:
    """A token per four characters of the request, and a one-sentence explanation for every question."""

    def __init__(self):
        self.counts, self.created = [], []
        self.messages = SimpleNamespace(count_tokens=self._count)
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _count(self, **kwargs):
        self.counts.append(kwargs)
        text = kwargs["system"] + kwargs["messages"][0]["content"] + json.dumps(kwargs.get("output_config", {}))
        return SimpleNamespace(input_tokens=len(text) // 4)

    def _create(self, **kwargs):
        self.created.append(kwargs)
        answer = dict(sentences=[dict(text="The agent stopped it under its rule.", memory_ids=[])])
        return SimpleNamespace(model=kwargs["model"], stop_reason="end_turn",
                               content=[SimpleNamespace(type="text", text=json.dumps(answer))],
                               usage=SimpleNamespace(input_tokens=len(kwargs["messages"][0]["content"]) // 4,
                                                     output_tokens=200))


def test_without_a_key_nothing_runs(monkeypatch, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr("payee_sentinel.tokens.load_env", lambda *a, **k: None)
    assert main([]) == 2
    assert "needs ANTHROPIC_API_KEY" in capsys.readouterr().out


def test_with_meko_claude_reads_the_trace_and_without_it_the_raw_records():
    items = demo_items()
    assert [it["label"].split(":")[0] for it in items] == [
        "Hallberg, Tue 17 Nov 16", "Hallberg, Tue 24 Nov 09", "Hallberg, Tue 24 Nov 15",
        "Weller, Mon 30 Nov 13", "Weller, Tue 01 Dec 15"]
    block = items[0]                                     # week 1: the vendor-master agent blocks Nordwind's change
    assert "Signals behind it" in block["facts"]["meko"] and block["ids"]["meko"]
    assert all(m in block["facts"]["meko"] for m in block["ids"]["meko"])
    assert "Signals behind it" not in block["facts"]["vendor"] and "V001-P4" in block["facts"]["vendor"]
    assert block["ids"]["vendor"] < block["ids"]["all"]  # the vendor's records are some of the company's
    assert "V003" not in block["facts"]["vendor"] and "V003" in block["facts"]["all"]


def test_the_table_counts_each_stop_three_ways(tmp_path):
    client = CountingClient()
    assert main(["--out", str(tmp_path / "TOKENS.md"), "--json", str(tmp_path / "t.json")], client=client) == 0
    assert not client.created                            # counting only: nothing is generated, nothing is billed
    assert all(kw["output_config"]["format"]["type"] == "json_schema" for kw in client.counts)
    m = json.loads((tmp_path / "t.json").read_text(encoding="utf-8"))
    assert len(m["items"]) == 5 and m["schema_counted"] and not m["runs"]
    assert all(it["tokens"]["meko"] < it["tokens"]["vendor"] <= it["tokens"]["all"] for it in m["items"])
    # every company also logged another supplier before the story (`HISTORY`: the sign-in looking back finds), so
    # all records are always more than the vendor's own, Weller's included
    assert all(it["records"]["vendor"] < it["records"]["all"] for it in m["items"])
    # (in week 3 the demo's Weller has one supplier, so its records are all of the company's)
    assert m["scale"]["vendors"] == 60 and m["scale"]["records"] > m["items"][0]["records"]["all"]
    md = (tmp_path / "TOKENS.md").read_text(encoding="utf-8")
    assert md.count("\n| Hallberg") == 3 and md.count("\n| Weller") == 2 and "token counts only" in md
    assert "Real explanations" not in md


def test_run_explains_each_stop_with_and_without_meko_under_the_cap(tmp_path):
    client = CountingClient()
    args = ["--run", "--out", str(tmp_path / "TOKENS.md"), "--json", str(tmp_path / "t.json")]
    assert main(args, client=client) == 0
    assert len(client.created) == 10                     # 5 decisions x (with Meko, the vendor's records)
    assert {kw["system"][:40] for kw in client.created} == {"You explain one decision of an accounts-"}
    m = json.loads((tmp_path / "t.json").read_text(encoding="utf-8"))
    assert [r["kept"] for r in m["runs"]] == [1] * 10 and m["spent"] > 0
    assert "## Real explanations" in (tmp_path / "TOKENS.md").read_text(encoding="utf-8")
    capped = CountingClient()
    assert main(args + ["--max-dollars", "0"], client=capped) == 0
    assert not capped.created
    runs = json.loads((tmp_path / "t.json").read_text(encoding="utf-8"))["runs"]
    assert len(runs) == 10 and all(r["note"].startswith("skipped") for r in runs)


# ---------- gpt-oss-120b on Groq: the tokens Groq bills (docs/HYPOTHESES.md H112-H114, E32) ----------

def fake_groq(refuse: str | None = None, busy: str | None = None):
    """A fake Groq: it bills a token per four characters of the request plus 300 for the template, answers one
    sentence, refuses with 413 a request whose text holds `refuse` (in the words Groq uses, which name the account)
    and answers 429 to every try of a request whose text holds `busy`."""
    seen = []

    def handler(request):
        body = json.loads(request.content)
        seen.append(body)
        system, user = body["messages"][0]["content"], body["messages"][1]["content"]
        if refuse and refuse in user:
            return httpx.Response(413, json={"error": {
                "message": "Request too large for model `openai/gpt-oss-120b` in organization `org_test123` service "
                           "tier `on_demand` on tokens per minute (TPM): Limit 8000, Requested 9001, please reduce "
                           "your message size and try again.", "type": "tokens", "code": "rate_limit_exceeded"}})
        if busy and busy in user:
            return httpx.Response(429, headers={"retry-after": "0"}, json={"error": {"message": "Rate limit"}})
        answer = dict(sentences=[dict(text="The agent stopped it under its rule.", memory_ids=[])])
        return httpx.Response(
            200, headers={"x-ratelimit-limit-tokens": "8000", "x-ratelimit-limit-requests": "1000"},
            json={"model": body["model"], "usage": {"prompt_tokens": (len(system) + len(user)) // 4 + 300,
                                                    "completion_tokens": 150},
                  "choices": [{"message": {"content": json.dumps(answer)}, "finish_reason": "stop"}]})
    return httpx.Client(transport=httpx.MockTransport(handler)), seen


def test_without_a_groq_key_nothing_runs(monkeypatch, capsys):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr("payee_sentinel.tokens.load_env", lambda *a, **k: None)
    assert main(["--groq"]) == 2
    assert "needs GROQ_API_KEY" in capsys.readouterr().out


def test_groq_explains_each_stop_three_ways_and_the_table_shows_what_it_billed(tmp_path):
    client, seen = fake_groq()
    out, raw = tmp_path / "TOKENS.md", tmp_path / "groq.json"
    assert main(["--groq", "--pause", "0", "--out", str(out), "--json", str(raw)], groq_client=client) == 0
    assert len(seen) == 15                               # 5 stops x (the trace, the supplier's records, all records)
    assert {b["model"] for b in seen} == {"openai/gpt-oss-120b"} and {b["temperature"] for b in seen} == {0}
    assert [b["messages"][0]["content"][:40] for b in seen[:3]] == [
        "You explain one decision of an accounts-", "You explain one decision of an accounts-",
        "You explain one decision of an accounts-"]
    assert "Signals behind it" in seen[0]["messages"][1]["content"]                    # the trace, as the demo sends it
    assert "Signals behind it" not in seen[1]["messages"][1]["content"]               # raw records, no trace
    m = json.loads(raw.read_text(encoding="utf-8"))
    assert m["engine"] == "Groq" and m["limits"] == {"x-ratelimit-limit-tokens": "8000",
                                                       "x-ratelimit-limit-requests": "1000"}
    assert all(it["tokens"]["meko"] < it["tokens"]["vendor"] < it["tokens"]["all"] for it in m["items"])
    s = m["sums"]
    assert s["meko"] == sum(it["tokens"]["meko"] for it in m["items"])
    assert m["verdicts"] == {"H112": True, "H113": s["all"] >= 2 * s["meko"], "H114": s["vendor"] >= 1.25 * s["meko"]}
    assert [r["kept"] for r in m["runs"]] == [1] * 15 and m["spent_at_list_price"] > 0
    md = out.read_text(encoding="utf-8")
    assert md.count("\n| Hallberg") == 3 + 9 and md.count("\n| Weller") == 2 + 6     # the table, then each answer
    assert "| **All five** |" in md and "H112 holds" in md and "x-ratelimit-limit-tokens" in md


def test_a_request_groq_refuses_as_too_large_is_not_sent_again_and_its_sum_is_not_tested(tmp_path):
    client, seen = fake_groq(refuse="(45;")             # all 45 records of Hallberg on 24 Nov at 09:05
    raw = tmp_path / "groq.json"
    assert main(["--groq", "--pause", "0", "--out", str(tmp_path / "TOKENS.md"), "--json", str(raw)],
                groq_client=client) == 0
    assert len(seen) == 15                               # refused once, not tried again
    m = json.loads(raw.read_text(encoding="utf-8"))
    refused = [r for r in m["runs"] if r["too_large"]]
    assert len(refused) == 1 and refused[0]["condition"] == "all" and "413" in refused[0]["note"]
    assert m["sums"]["all"] is None and m["verdicts"]["H112"] is None and m["verdicts"]["H113"] is None
    assert m["verdicts"]["H114"] is not None             # the trace and the supplier's records are complete
    assert (refused[0]["limit"], refused[0]["requested"]) == (8000, 9001)
    md = (tmp_path / "TOKENS.md").read_text(encoding="utf-8")
    assert "too large for the free key (Groq counted 9,001 tokens against the key's 8,000 a minute)" in md
    assert "org_test123" not in md and "org_test123" not in raw.read_text(encoding="utf-8")


def test_a_request_groq_keeps_answering_429_ends_empty_and_says_why(tmp_path):
    client, seen = fake_groq(busy="(12;")               # the 12 records of Brenner, for Weller on 30 Nov at 13:20
    raw = tmp_path / "groq.json"
    assert main(["--groq", "--pause", "0", "--out", str(tmp_path / "TOKENS.md"), "--json", str(raw)],
                groq_client=client) == 0
    assert len(seen) == 15 + 3                           # the busy one tried four times, as GroqReader does
    m = json.loads(raw.read_text(encoding="utf-8"))
    empty = [r for r in m["runs"] if "input_tokens" not in r]
    assert len(empty) == 1 and empty[0]["condition"] == "vendor" and not empty[0]["too_large"]
    assert m["sums"]["vendor"] is None and m["verdicts"]["H114"] is None and m["verdicts"]["H112"] is None
    assert m["verdicts"]["H113"] is not None             # the trace and all records are complete
    assert "no answer (Groq's free rate limit was reached)" in (tmp_path / "TOKENS.md").read_text(encoding="utf-8")

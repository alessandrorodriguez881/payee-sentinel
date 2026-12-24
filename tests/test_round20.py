"""Round 20 (docs/HYPOTHESES.md, H76-H79): round 6's cases and 112 new emails in seven languages, on Meko Cloud's
second account. These tests need no key: the prompt, the invented values, the brakes (on a made-up Meko) and the bars
written before the run; once the emails and the run exist, that they are what the scripts say."""
import importlib.util
import json
from pathlib import Path

import httpx
import pytest

from test_text import _drama_number

ROOT = Path(__file__).resolve().parents[1]
REWRITES = ROOT / "data" / "round20" / "rewrites.json"
RESULTS = ROOT / "data" / "round20" / "results.json"


def _script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _cases():
    return json.loads((ROOT / "data" / "round6" / "sources.json").read_text(encoding="utf-8"))["cases"]


def test_the_prompt_is_round_7s_asking_for_one_version_instead_of_two():
    r7, r20 = _script("round7_rewrite"), _script("round20_rewrite")
    assert r20.MODEL == r7.MODEL == "openai/gpt-oss-120b" and r20.SYSTEM == r7.SYSTEM
    assert r20.PROMPT == r7.PROMPT.replace("in {language}, twice, as two different people would write it.",
                                           "in {language}.").replace("Give each version a subject line.",
                                                                     "Give it a subject line.")
    assert "twice" not in r20.PROMPT and r20.PROMPT != r7.PROMPT
    assert list(r20.LANGUAGES) == ["de", "es", "fr", "it", "nl", "pl", "pt"]


def test_each_new_email_gets_values_of_its_own_that_no_one_has():
    r20, meaning = _script("round20_rewrite"), _script("round6_meaning")
    from payee_sentinel.scenario import NO_BANK, iban_is_valid
    values = r20.fills(_cases())
    assert len(values) == 112 and values == r20.fills(_cases())               # fixed by the seed alone
    for k in ("VENDOR", "SIGNER", "IBAN", "PHONE"):
        assert len({v[k] for v in values.values()}) == 112, k                    # none repeats
    confirmed = {v for c in meaning.confirmed_cases() for v in c["fill"].values()}
    assert not confirmed & {v for f in values.values() for v in f.values()}      # the exact lane can find nothing
    for v in values.values():
        assert _drama_number(v["PHONE"]), v["PHONE"]                            # a number never given to anyone
        a, b, blank = NO_BANK[v["IBAN"][:2]]
        assert iban_is_valid(v["IBAN"]) and v["IBAN"][4:][a:b] == blank * (b - a)   # a bank code no bank has


def _meko(search_answers):
    """A made-up Meko Cloud: the MCP handshake, then each search answered by the next of `search_answers`."""
    asked = []
    answers = iter(search_answers)

    def handler(request):
        body = json.loads(request.content or b"{}")
        if body.get("method") == "initialize":
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {}})
        if body.get("method") == "notifications/initialized":
            return httpx.Response(202)
        asked.append(body["params"]["name"])
        answer = next(answers)
        if answer == "ok":
            text = json.dumps({"results": {"memory": []}, "match_quality": "high"})
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"],
                                             "result": {"content": [{"type": "text", "text": text}]}})
        if isinstance(answer, str):                   # a tool's own error
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {
                "isError": True, "content": [{"type": "text", "text": answer}]}})
        return answer
    return httpx.MockTransport(handler), asked


def _client(meaning, brake, answers):
    transport, asked = _meko(answers)
    client, cloud = meaning.counted_client("mko_tkn_test", brake, transport)
    client.WAITS = (0, 0)
    return client, cloud, asked


def test_every_try_of_a_search_counts_and_the_run_stops_before_the_one_over_the_brake():
    meaning = _script("round6_meaning")
    client, cloud, asked = _client(meaning, 3, ["ok"] * 3)
    for _ in range(3):
        client.context_search("dp", "conv", "inbox", "an email")
    with pytest.raises(cloud.Brake, match="3 memory searches made"):
        client.context_search("dp", "conv", "inbox", "one more")
    assert client.searches == 3 and len(asked) == 3                            # stopped before it asked Meko
    busy = httpx.Response(503, text="busy")
    client, cloud, asked = _client(meaning, 3, [busy, busy, "ok"])
    client.context_search("dp", "conv", "inbox", "an email")                   # tried again twice, each try counted
    assert client.searches == 3 and [r["status"] for r in client.retries] == [503, 503]
    with pytest.raises(cloud.Brake):
        client.context_search("dp", "conv", "inbox", "one more")
    client, cloud, asked = _client(meaning, 120, [busy, busy, busy])
    with pytest.raises(httpx.HTTPStatusError):                                 # not a third time
        client.context_search("dp", "conv", "inbox", "an email")
    assert client.searches == 3


def test_keyword_search_finds_41_as_recorded_and_52_with_13_false_alarms_without_one_letter_words():
    """H78's note (docs/RESULTS.md): the keyword lane ran as pre-registered, keeping one-letter words, which match
    the company form "Sp. z o.o." in one legitimate case; run again offline without them it flags 52 scams, with 13
    false alarms. The README, the demo and DETAILS give both, and verify.py checks them."""
    meaning = _script("round6_meaning")
    rows = json.loads(RESULTS.read_text(encoding="utf-8"))["rows"]
    recorded = {lab: sum(r["keywords"]["flagged"] for r in rows if r["label"] == lab) for lab in ("scam", "legitimate")}
    assert recorded == meaning.keyword_flags(20) == {"scam": 41, "legitimate": 9}
    assert meaning.keyword_flags(20, min_len=2) == {"scam": 52, "legitimate": 13}


def test_a_limit_or_a_quota_stops_the_run_at_once():
    meaning = _script("round6_meaning")
    for answer in (httpx.Response(429, text="Too Many Requests"), httpx.Response(402, text="Payment Required"),
                   "Memory search quota exceeded for this plan"):
        client, cloud, asked = _client(meaning, 120, [answer])
        with pytest.raises(cloud.Brake):
            client.context_search("dp", "conv", "inbox", "an email")
        assert client.retries == [] and client.searches == 1


def _rows(meko_scams, meko_legit, keyword_scams, vector_scams=None, vector_legit=None):
    rows = []
    for label, m, k, v in (("scam", meko_scams, keyword_scams, vector_scams),
                           ("legitimate", meko_legit, 0, vector_legit)):
        for i in range(56):
            row = dict(id=f"{label}-{i}", label=label, meko=dict(flagged=i < m), keywords=dict(flagged=i < k))
            if v is not None:
                row["vectors"] = dict(flagged=i < v)
            rows.append(row)
    return rows


def test_the_verdicts_follow_the_bars_written_before_the_run():
    meaning = _script("round6_meaning")
    holds = lambda rows: {h: v["holds"] for h, v in meaning.verdicts_20(rows).items()}  # noqa: E731
    assert holds(_rows(50, 3, 40)) == {"H76": True, "H77": True, "H78": True}
    assert holds(_rows(49, 3, 39)) == {"H76": False, "H77": True, "H78": True}
    assert holds(_rows(56, 4, 40)) == {"H76": True, "H77": False, "H78": True}
    assert holds(_rows(52, 0, 43)) == {"H76": True, "H77": True, "H78": False}
    assert meaning.verdicts_20(_rows(53, 1, 30, 50, 4))["H79"]["holds"]
    assert not meaning.verdicts_20(_rows(53, 1, 30, 49, 4))["H79"]["holds"]
    assert not meaning.verdicts_20(_rows(53, 1, 30, 50, 5))["H79"]["holds"]
    meko_run = _rows(53, 1, 30)
    vector_run = [dict(id=r["id"], label=r["label"], vectors=v["vectors"])     # the vector lane after the Meko run
                  for r, v in zip(meko_run, _rows(53, 1, 30, 51, 2))]
    assert meaning.verdicts_20(vector_run, meko_run) == {"H79": dict(holds=True, vectors=dict(scams=51, legitimate=2),
                                                                     meko=dict(scams=53, legitimate=1))}


@pytest.mark.skipif(not REWRITES.exists(), reason="the emails are written once, before the run")
def test_the_emails_are_those_the_script_asked_for():
    r20 = _script("round20_rewrite")
    d = json.loads(REWRITES.read_text(encoding="utf-8"))
    assert d["model"] == r20.MODEL and d["prompts"] == dict(system=r20.SYSTEM, prompt=r20.PROMPT)
    cases = _cases()
    assert [e["id"] for e in d["emails"]] == [f"{c['case']}-{lang}" for c in cases for lang in r20.LANGUAGES]
    values = r20.fills(cases)
    label = {c["case"]: c["label"] for c in cases}
    for e in d["emails"]:
        assert e["fill"] == values[e["id"]] and e["label"] == label[e["source"]] and e["style"] in r20.LANGUAGES
        assert e["subject"].strip() and e["body"].strip()


@pytest.mark.skipif(not RESULTS.exists(), reason="round 20 runs once on Meko Cloud")
def test_the_run_is_what_its_summary_says():
    meaning = _script("round6_meaning")
    d = json.loads(RESULTS.read_text(encoding="utf-8"))
    assert d["account"] == 2 and d["datapack"] == "meko_default_datapack"
    assert d["memory_searches"] <= meaning.BRAKE_20
    assert d["verdicts"] == meaning.verdicts_20(d["rows"])


class _FakeMeko:
    """A made-up Meko Cloud for the whole lane: conversations, one memory per text written, and searches that return
    the memories nearest by shared words; until `ready` searches have been made, only the first `partly` memories
    come back (not indexed yet)."""

    def __init__(self, ready=0, partly=10):
        self.memories, self.searched, self.ready, self.partly = [], 0, ready, partly

    def __call__(self, request):
        body = json.loads(request.content or b"{}")
        if body.get("method") == "initialize":
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {}})
        if body.get("method") == "notifications/initialized":
            return httpx.Response(202)
        name, args = body["params"]["name"], body["params"]["arguments"]
        if name == "conversation_create":
            out = {"conversation_id": f"conv-{args['agent_id']}"}
        elif name == "memory_add":
            self.memories.append((f"m{len(self.memories)}", args["text"]))
            out = {"results": [{"id": self.memories[-1][0]}]}
        else:
            assert name == "context_search"
            self.searched += 1
            seen = self.memories if self.searched > self.ready else self.memories[:self.partly]
            words = set(args["query"].lower().split())
            near = sorted(seen, key=lambda m: -len(words & set(m[1].lower().split())))[:args["limit"]]
            out = {"results": {"memory": [{"id": i, "data": t, "score": 0.9} for i, t in near]},
                   "match_quality": "high"}
        text = json.dumps(out)
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"],
                                         "result": {"content": [{"type": "text", "text": text}]}})


@pytest.mark.parametrize("ready, checks", [(0, 1), (1, 2), (99, 3)])
def test_the_lane_checks_the_cases_are_indexed_within_three_searches_then_searches(monkeypatch, ready, checks):
    meaning = _script("round6_meaning")
    monkeypatch.setattr(meaning.time, "sleep", lambda s: None)
    fake = _FakeMeko(ready=ready)
    client, cloud = meaning.counted_client("mko_tkn_test", meaning.BRAKE_20, httpx.MockTransport(fake))
    cases, log = meaning.confirmed_cases(), []
    search, store = meaning.meko_lane(cases, "meko_default_datapack", log, store=client, dp="dp", round_=20)
    assert len(fake.memories) == 16 and client.searches == checks       # at most three searches before the emails
    assert [e["check"] for e in log] == list(range(1, checks + 1))
    assert log[-1]["ours"] == (16 if ready < 99 else 10)                 # never all: the run goes on, and says so
    ranked, extra = search(cases[3]["text"])
    assert ranked[0][0] == cases[3]["case"] and client.searches == checks + 1

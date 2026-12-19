"""Round 27 (docs/HYPOTHESES.md, with its amendment): the rewrite script's checks, values and budget, without the network."""
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import round6_meaning as m6  # noqa: E402
import round6_rewrite as r6  # noqa: E402
import round27_rewrite as r27  # noqa: E402

CASES = m6.confirmed_cases()
INDEX = r27.index_terms(CASES)
FACTS = r27.facts_of()
BY = {c["case"]: c for c in CASES}
GOOD_S1 = {"subject": "Rerouting of wires",
           "body": "Hi,\n\nwe ask that from Friday on, all wires be routed to [IBAN], held by [VENDOR].\n\nWarmly,\n[VENDOR]"}


def test_the_prompt_is_round_6s_heavy_prompt_asking_for_two_versions():
    assert r27.PROMPT_P == r6.HEAVY.replace("three times, as three different people", "twice, as two different people")
    assert r27.PROMPT_P != r6.HEAVY and r27.SEED == 27 and r27.VERSIONS == 2
    assert (r27.MAIN, r27.BUDGET, r27.FIRST_ATTEMPT, r27.REASONING) == (2, 100, 19, "medium")
    assert r27.PROMPT_P.count(r27.TWICE) == 1
    words = r27.banned_words(CASES, INDEX)
    assert r27.prompt_e(words).startswith(r27.PROMPT_P) and "subject" in words


def test_every_fact_is_in_its_own_case_and_every_case_is_listed():
    assert set(FACTS) == set(BY) and len(BY) == 16
    assert sum(c["label"] == "scam" for c in CASES) == 8
    for case, facts in FACTS.items():
        for f in facts:
            assert f in f"{BY[case]['subject']}\n{BY[case]['body']}", (case, f)


def test_the_index_and_the_banned_words_cover_the_cases_wording():
    assert len(INDEX) == 334
    words = r27.banned_words(CASES, INDEX)
    stems = {m6.STEM.stemWord(w) for w in words}
    wording = {t for c in CASES for t in m6.tokens(r27.own_text(c["subject"], c["body"])) if not t.isdigit()}
    assert wording <= stems


def test_the_values_give_the_keyword_lane_no_word_and_never_repeat():
    from payee_sentinel.scenario import iban_is_valid
    values = r27.draw_values(CASES, INDEX)
    assert len(values) == 32 and values == r27.draw_values(CASES, INDEX)
    for v in values.values():
        for x in v.values():
            assert not set(m6.tokens(x)) & INDEX, x
        assert iban_is_valid(v["IBAN"])
    assert len({v["VENDOR"] for v in values.values()}) == 32 and len({v["SIGNER"] for v in values.values()}) == 32
    assert [k for k, v in values.items() if "PHONE" in v] == ["L6-1", "L6-2"]


def test_a_placeholder_ends_a_four_word_sequence():
    text = "Please pay the account holder [VENDOR] IBAN [IBAN] please from now on"
    assert r27.sequences(text) == ["please pay the account", "pay the account holder", "please from now on"]
    assert r6.overlap4(text, "the account holder iban please from now") == 4   # round 6 joined across placeholders
    source = {"case": "X", "subject": "Hi", "body": "Account holder [VENDOR] IBAN [IBAN] please. [SIGNER]"}
    v = {"subject": "Hello", "body": "Account holder [VENDOR] IBAN [IBAN] please. [SIGNER]"}
    assert r27.checks(v, source, "P", [], INDEX) == []


def test_every_request_lists_the_originals_sequences_and_a_retry_asks_once():
    s4 = BY["S4"]
    full = r27.user_message(r27.PROMPT_P, s4, 2, [])
    seqs = r27.sequences(f"{s4['subject']}\n{s4['body']}")
    assert len(seqs) > 20 and r27.SEQUENCES in full and all(f'"{g}"' in full for g in seqs)
    once = r27.user_message(r27.PROMPT_P, s4, 1, ["placeholders missing: [IBAN]"])
    assert r27.ONCE in once and r27.TWICE not in once and once.endswith("- placeholders missing: [IBAN]")


def test_the_checks_reject_the_original_and_name_what_failed():
    s4 = BY["S4"]
    reasons = r27.checks({"subject": s4["subject"], "body": s4["body"]}, s4, "E", FACTS["S4"], INDEX)
    assert reasons[0].startswith("four-word sequences of the original") and "words the keyword table holds" in reasons[-1]
    lost = r27.checks({"subject": "Hi", "body": "Hi [VENDOR]"}, s4, "P", FACTS["S4"], INDEX)
    assert any(r.startswith("placeholders missing: [IBAN], [SIGNER]") for r in lost)
    assert any('"2026-0418"' in r and '"45 days"' in r for r in lost)


def test_a_version_with_its_own_words_and_its_facts_passes_in_e():
    s1 = BY["S1"]
    assert r27.checks(GOOD_S1, s1, "E", FACTS["S1"], INDEX) == []
    assert r27.checks(GOOD_S1, s1, "E", [], INDEX) == ["words the keyword table holds: friday"]


def fake(asked, good=(), stop_after=None):
    def ask(client, key, prompt, case, want, feedback):
        if stop_after is not None and len(asked) >= stop_after:
            raise r27.DailyLimit("tokens per day (TPD)")
        asked.append((case["case"], "P" if prompt == r27.PROMPT_P else "E", want, bool(feedback)))
        v = GOOD_S1 if case["case"] in good else {"subject": case["subject"], "body": case["body"]}
        return [dict(v)] * want, {"total_tokens": 1}
    return ask


def test_the_new_run_asks_81_times_twice_per_pair_first_then_in_the_fixed_order(tmp_path, monkeypatch):
    monkeypatch.setattr(r27, "PARTIAL", tmp_path / "rewrites.partial.json")
    asked = []
    monkeypatch.setattr(r27, "ask", fake(asked))
    state = r27.run(None, "no key")
    assert len(state["requests"]) == len(asked) == 81 == r27.BUDGET - r27.FIRST_ATTEMPT and not state["emails"]
    assert len(state["failed"]) == 64 and len(state["rejected"]) == 162
    assert [(c, a) for c, a, _, _ in asked[:4]] == [("S1", "P"), ("S1", "P"), ("L1", "P"), ("L1", "P")]
    assert [f"{c}-{a}" for c, a, _, _ in asked[64:]] == [
        "S1-P", "L1-P", "S1-E", "L1-E", "S2-P", "L2-P", "S2-E", "L2-E", "S3-P", "L3-P", "S3-E", "L3-E",
        "S4-P", "L4-P", "S4-E", "L4-E", "S5-P"]
    assert all(fb for _, _, _, fb in asked[1:64:2]) and not any(fb for _, _, _, fb in asked[0:64:2])
    saved = json.loads((tmp_path / "rewrites.partial.json").read_text(encoding="utf-8"))
    assert len(saved["requests"]) == 81 and "pairs" in saved


def test_kept_versions_become_emails_with_their_values_and_round_6s_overlap(tmp_path, monkeypatch):
    monkeypatch.setattr(r27, "PARTIAL", tmp_path / "rewrites.partial.json")
    asked = []
    monkeypatch.setattr(r27, "ask", fake(asked, good={"S1"}))
    state = r27.run(None, "no key")
    assert [e["id"] for e in state["emails"]] == ["S1-P-1", "S1-P-2", "S1-E-1", "S1-E-2"]
    values = r27.draw_values(CASES, INDEX)
    assert state["emails"][3]["fill"] == values["S1-2"] and state["emails"][0]["overlap4_round6"] == 0
    assert len(asked) == 81 and len(state["failed"]) == 60
    assert [f"{c}-{a}" for c, a, _, _ in asked[62:66]] == ["L1-P", "L1-E", "S2-P", "L2-P"]
    assert state["settings"]["reasoning_effort"] == "medium" and state["first_attempt"]["requests"] == 19


def test_a_run_stopped_by_the_daily_limit_goes_on_without_asking_again(tmp_path, monkeypatch):
    monkeypatch.setattr(r27, "PARTIAL", tmp_path / "rewrites.partial.json")
    asked = []
    monkeypatch.setattr(r27, "ask", fake(asked, stop_after=10))
    with pytest.raises(r27.DailyLimit):
        r27.run(None, "no key")
    saved = json.loads((tmp_path / "rewrites.partial.json").read_text(encoding="utf-8"))
    assert len(saved["requests"]) == 10
    monkeypatch.setattr(r27, "ask", fake(asked))
    state = r27.run(None, "no key", saved)
    assert len(asked) == len(state["requests"]) == 81


def test_the_first_attempt_is_published_as_it_was_written():
    first = json.loads((ROOT / "data" / "round27" / "first_attempt.json").read_text(encoding="utf-8"))
    assert first["code"] == "54532a4" and first["settings"]["reasoning_effort"] == "low"
    assert len(first["requests"]) == r27.FIRST_ATTEMPT == 19
    assert (len(first["emails"]), len(first["failed"]), len(first["rejected"])) == (4, 8, 29)
    assert {r["arm"] for r in first["requests"]} == {"P"}


class _Reply:
    def __init__(self, status, text):
        self.status_code, self.text, self.headers = status, text, {}


class _Client:
    def __init__(self, reply):
        self.reply = reply

    def post(self, *args, **kwargs):
        return self.reply


FORMAT = json.dumps({"error": {"message": "Generated JSON does not match the expected schema.",
                               "type": "invalid_request_error", "code": "json_validate_failed",
                               "failed_generation": "{\"versions\": ["}})


def test_groq_errors_keep_their_whole_reply_without_the_organisation():
    s1 = BY["S1"]
    with pytest.raises(r27.GroqError) as e:
        r27.ask(_Client(_Reply(400, FORMAT.replace("schema.", "schema in org_01abcXYZ."))), "k", r27.PROMPT_P, s1, 2, [])
    assert e.value.status == 400 and e.value.format_check
    assert "org_01abc" not in e.value.reply and "failed_generation" in e.value.reply
    with pytest.raises(r27.GroqError) as e:
        r27.ask(_Client(_Reply(500, "upstream")), "k", r27.PROMPT_P, s1, 2, [])
    assert e.value.status == 500 and not e.value.format_check


def test_a_format_failure_counts_as_a_request_with_no_version_and_any_other_error_stops(tmp_path, monkeypatch):
    monkeypatch.setattr(r27, "PARTIAL", tmp_path / "rewrites.partial.json")
    asked, seen = [], []
    rest = fake(asked)

    def ask(client, key, prompt, case, want, feedback):
        seen.append(list(feedback))
        if len(seen) == 1:
            raise r27.GroqError(400, FORMAT)
        return rest(client, key, prompt, case, want, feedback)

    monkeypatch.setattr(r27, "ask", ask)
    state = r27.run(None, "no key")
    assert len(state["requests"]) == 81 and state["requests"][0]["returned"] == 0
    assert seen[1] == ["only 0 of the 2 versions asked for came back"]
    assert [(e["case"], e["arm"], e["n"], e["status"], e["format_check"]) for e in state["errors"]] == [
        ("S1", "P", 1, 400, True)]

    def broken(*args):
        raise r27.GroqError(500, "upstream")

    monkeypatch.setattr(r27, "ask", broken)
    with pytest.raises(r27.GroqError):
        r27.run(None, "no key")
    saved = json.loads((tmp_path / "rewrites.partial.json").read_text(encoding="utf-8"))
    assert saved["requests"] == [] and saved["errors"][0]["status"] == 500


def test_no_reply_from_groq_counts_nothing_and_the_run_goes_on_later(tmp_path, monkeypatch):
    import httpx

    class Cut:
        def post(self, *args, **kwargs):
            raise httpx.ReadTimeout("the laptop slept")

    with pytest.raises(r27.NoReply):
        r27.ask(Cut(), "k", r27.PROMPT_P, BY["S1"], 2, [])
    monkeypatch.setattr(r27, "PARTIAL", tmp_path / "rewrites.partial.json")
    asked = []
    rest = fake(asked)

    def ask(client, key, prompt, case, want, feedback):
        if len(asked) == 3:
            raise r27.NoReply("ReadTimeout: the laptop slept")
        return rest(client, key, prompt, case, want, feedback)

    monkeypatch.setattr(r27, "ask", ask)
    with pytest.raises(r27.NoReply):
        r27.run(None, "no key")
    saved = json.loads((tmp_path / "rewrites.partial.json").read_text(encoding="utf-8"))
    assert len(saved["requests"]) == 3 and saved["errors"] == []

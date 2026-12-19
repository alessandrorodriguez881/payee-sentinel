"""Round 27 (docs/HYPOTHESES.md): the rewrite script's checks, values and budget, without the network."""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import round6_meaning as m6  # noqa: E402
import round6_rewrite as r6  # noqa: E402
import round27_rewrite as r27  # noqa: E402

CASES = m6.confirmed_cases()
INDEX = r27.index_terms(CASES)
FACTS = r27.facts_of()
BY = {c["case"]: c for c in CASES}


def test_the_prompt_is_round_6s_heavy_prompt_asking_for_two_versions():
    assert r27.PROMPT_P == r6.HEAVY.replace("three times, as three different people", "twice, as two different people")
    assert r27.PROMPT_P != r6.HEAVY and r27.SEED == 27 and r27.REQUESTS == 3 and r27.VERSIONS == 2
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


def test_the_checks_reject_the_original_and_name_what_failed():
    s4 = BY["S4"]
    reasons = r27.checks({"subject": s4["subject"], "body": s4["body"]}, s4, "E", FACTS["S4"], INDEX)
    assert reasons[0].startswith("four-word sequences of the original") and "words the keyword table holds" in reasons[-1]
    lost = r27.checks({"subject": "Hi", "body": "Hi [VENDOR]"}, s4, "P", FACTS["S4"], INDEX)
    assert any(r.startswith("placeholders missing: [IBAN], [SIGNER]") for r in lost)
    assert any('"2026-0418"' in r and '"45 days"' in r for r in lost)


def test_a_version_with_its_own_words_and_its_facts_passes_in_e():
    s1 = BY["S1"]
    v = {"subject": "Rerouting of wires",
         "body": "Hi,\n\nwe ask that from Friday on, all wires be routed to [IBAN], held by [VENDOR].\n\nWarmly,\n[VENDOR]"}
    assert r27.checks(v, s1, "E", FACTS["S1"], INDEX) == []
    assert r27.checks(v, s1, "E", [], INDEX) == ["words the keyword table holds: friday"]


def test_a_run_never_asks_more_than_three_times_per_case_and_arm(tmp_path, monkeypatch):
    monkeypatch.setattr(r27, "PARTIAL", tmp_path / "rewrites.partial.json")
    asked = []

    def fake_ask(client, key, prompt, case, want, feedback):
        asked.append((case["case"], want, bool(feedback)))
        return [{"subject": case["subject"], "body": case["body"]}] * want, {"total_tokens": 1}
    monkeypatch.setattr(r27, "ask", fake_ask)
    state = r27.run(None, "no key")
    assert len(state["requests"]) == len(asked) == 96 and not state["emails"]
    assert len(state["failed"]) == 64 and len(state["rejected"]) == 192
    assert all(fb for _, _, fb in asked[1::3]) and state["pending"] is None
    saved = json.loads((tmp_path / "rewrites.partial.json").read_text(encoding="utf-8"))
    assert len(saved["failed"]) == 64

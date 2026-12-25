"""Round 27, step 2 (docs/HYPOTHESES.md, round 27): the search script on a faked second account, without the network."""
import hashlib
import importlib.util
import json
import pathlib

import pytest

from test_round22 import SecondAccount

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


s27 = _script("round27_search")
r27 = _script("round27_rewrite")
CASES = s27.meaning.confirmed_cases()
BY = {c["case"]: c for c in CASES}


def data_for(ids, marked=()):
    values = r27.draw_values(CASES, r27.index_terms(CASES))
    emails = []
    for i in ids:
        case, arm, n = i.split("-")
        c = BY[case]
        emails.append(dict(id=i, case=case, label=c["label"], kind=c["kind"], arm=arm, version=int(n),
                           subject=c["subject"], body=c["body"], overlap4_round6=0, fill=values[f"{case}-{n}"]))
    return dict(emails=emails, failed=[], rejected=[], requests=[{"arm": "P", "usage": {"total_tokens": 7}}],
                read_through=dict(failed={m: "no longer asks to pay [IBAN]" for m in marked}))


def test_the_search_stops_unless_the_file_is_the_frozen_one(tmp_path, monkeypatch):
    emails = tmp_path / "rewrites.json"
    emails.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(s27, "OUT", tmp_path / "results.json")
    monkeypatch.setattr(s27, "EMAILS", emails)
    for frozen in (None, "0" * 64):
        monkeypatch.setattr(s27, "FROZEN", frozen)
        with pytest.raises(SystemExit, match="not the frozen file"):
            s27.main([])
    monkeypatch.setattr(s27, "FROZEN", hashlib.sha256(emails.read_bytes()).hexdigest())
    monkeypatch.setattr(s27, "VECTORS", tmp_path / "no-model")
    with pytest.raises(SystemExit, match="no model.onnx"):
        s27.main([])


def test_the_read_throughs_failures_are_not_searched_and_values_are_filled_in():
    data = data_for(["S1-P-1", "S1-P-2", "L1-E-1"], marked=["S1-P-2"])
    emails = s27.emails_to_search(data)
    assert [e["id"] for e in emails] == ["S1-P-1", "L1-E-1"]
    assert emails[0]["text"].startswith(f"Subject: {BY['S1']['subject']}\n\n")
    assert data["emails"][0]["fill"]["VENDOR"] in emails[0]["text"] and "[VENDOR]" not in emails[0]["text"]
    assert s27.fact_cases() == {"S1", "S4", "S7", "S8", "L1", "L3", "L5", "L7"}


def test_on_the_label_alone_the_keyword_table_answers_s1_and_without_it_nothing():
    kw = s27.meaning.keyword_lane(CASES)
    assert kw("Subject: Zqx vrolk\n\nPlimb trosk")[0][0] == "S1" and BY["S1"]["label"] == "scam"
    assert kw("Subject: Zqx vrolk\n\nPlimb trosk".removeprefix("Subject: ")) == []


def rows_for(arm, scams, legit, meko_scams, meko_legit, kw_scams=0, kw_legit=0):
    lane = lambda flagged: dict(flagged=flagged, own_first=flagged)  # noqa: E731
    return ([dict(style=arm, label="scam", source="S1", meko=lane(i < meko_scams), keywords=lane(i < kw_scams))
             for i in range(scams)] +
            [dict(style=arm, label="legitimate", source="L1", meko=lane(i < meko_legit), keywords=lane(i < kw_legit))
             for i in range(legit)])


def test_the_verdicts_follow_the_registered_rules():
    v = s27.verdicts(rows_for("P", 16, 16, 14, 1) + rows_for("E", 13, 16, 13, 0))
    assert v["H101"] == dict(tested=True, holds=True, lane="meko", scams_flagged=14, of_scams=16,
                             legitimate_flagged=1, of_legitimate=16)
    assert v["H102"] == dict(tested=False, valid_scams=13, valid_legitimate=16) and not v["H103"]["tested"]
    v = s27.verdicts(rows_for("P", 15, 14, 12, 0) + rows_for("E", 16, 16, 13, 2, kw_scams=16, kw_legit=8))
    assert not v["H101"]["holds"] and v["H101"]["of_scams"] == 15          # 12 of 15: more than 2 missed
    assert not v["H102"]["holds"] and v["H103"]["holds"]
    assert not s27.verdicts(rows_for("E", 16, 16, 16, 0, kw_scams=16, kw_legit=5))["H103"]["holds"]


def test_the_run_searches_each_valid_version_once_in_every_lane(monkeypatch):
    data = data_for(["S1-P-1", "S4-P-1", "L1-E-1", "L2-E-2", "S2-E-1"], marked=["S2-E-1"])
    emails = s27.emails_to_search(data)
    answers = {e["text"]: [(e["source"], 0.70), ("L8" if e["label"] == "scam" else "S8", 0.60)] for e in emails}
    monkeypatch.setattr(s27.meaning, "vector_lane", lambda cases, folder: (lambda text: [("S3", 0.9), ("L3", 0.8)]))
    client = SecondAccount(CASES, answers)
    out = s27.run(client, data)
    assert out["stopped"] is None and out["emails_searched"] == 4 and client.searches == 4
    assert set(client.asked) == {("c-inbox", "inbox", 5)} and out["conversation"] == "c-inbox"
    assert [r["id"] for r in out["rows"]] == ["S1-P-1", "S4-P-1", "L1-E-1", "L2-E-2"]
    assert all(set(s27.LANES) <= set(r) for r in out["rows"])
    assert out["rows"][0]["meko"]["flagged"] and not out["rows"][2]["meko"]["flagged"]
    assert out["rows"][0]["vectors"]["top"] == "S3" and out["e27"]["groq"]["tokens"] == 7
    split = out["e27"]["split"]
    assert split["P"]["keeps_facts"]["scam"]["meko"]["n"] == 2 and split["E"]["keeps_none"]["legitimate"]["meko"]["n"] == 1
    assert not out["verdicts"]["H101"]["tested"] and json.dumps(out)


def test_the_committed_run_is_reported_as_it_came_out():
    """data/round27/results.json, the frozen file's run: no arm measured; the honest note (docs/DETAILS.md) and docs/RESULTS.md
    quote its counts."""
    d = json.loads((ROOT / "data" / "round27" / "results.json").read_text(encoding="utf-8"))
    rw = json.loads(s27.EMAILS.read_text(encoding="utf-8"))
    assert d["rewrites_sha256"] == s27.FROZEN == hashlib.sha256(s27.EMAILS.read_bytes()).hexdigest()
    assert d["stopped"] is None and d["memory_searches"] == d["emails_searched"] == len(rw["emails"]) == 29
    assert rw["read_through"]["failed"] == {} and sorted(rw["read_through"]["read"]) == sorted(e["id"] for e in rw["emails"])
    v = d["verdicts"]
    assert not any(h["tested"] for h in v.values())
    ns, nl = v["H101"]["valid_scams"], v["H101"]["valid_legitimate"]
    assert (ns, nl) == (16, 13) and v["H102"]["valid_scams"] == v["H102"]["valid_legitimate"] == 0
    assert len(d["e27"]["failed"]["E"]) == 32
    lanes = d["e27"]["lanes"]["P"]
    own = {lane: lanes["scam"][lane]["own_first"] + lanes["legitimate"][lane]["own_first"]
           for lane in ("meko", "keywords", "vectors")}
    for lane in own:
        assert lanes["scam"][lane]["flagged"] == ns and lanes["legitimate"][lane]["flagged"] == 0
    assert own["meko"] == ns + nl and own["keywords"] == own["vectors"] == 27
    from payee_sentinel.verify import pages             # the honest notes are in docs/DETAILS.md
    note = pages()
    assert "the model wrote no version without the table's words (0 of 32 valid)" in note
    assert f"in the first arm {nl} of the 16 versions of legitimate changes passed the checks (14 were needed)" in note
    assert (f"Meko, keywords and a vector table each flagged all {ns} scam versions and none of the {nl} legitimate "
            f"changes, as in round 6; Meko put the source case first for all {ns + nl}, the other two for "
            f"{own['keywords']}.") in note
    results = " ".join((ROOT / "docs" / "RESULTS.md").read_text(encoding="utf-8").split())
    assert f"**{d['memory_searches']} memory searches of the {d['brake']} allowed**" in results
    assert f"| **Meko** (real, second account) | {ns} | 0 | {own['meko']} |" in results

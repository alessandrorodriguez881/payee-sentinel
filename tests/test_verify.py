"""`python -m payee_sentinel.verify`: the README's headline numbers, recomputed. The CI runs the whole of it (rounds 4
and 8 run again); here, the quick part and the intervals."""
from payee_sentinel import verify


def test_the_quick_check_finds_every_number_it_reads_in_the_readme(capsys):
    assert verify.main(["--quick"]) == 0
    out = capsys.readouterr().out
    assert "❌" not in out and "numbers match README.md and docs/DETAILS.md." in out


def test_exact_intervals_match_the_published_bounds():
    lo, hi = verify.exact_interval(31, 32)
    assert (round(100 * lo, 2), round(100 * hi, 2)) == (83.78, 99.92)
    lo, hi = verify.exact_interval(319, 320)
    assert (round(100 * lo, 2), round(100 * hi, 3)) == (98.27, 99.992)
    assert verify.exact_interval(0, 373)[0] == 0 and round(100 * verify.exact_interval(0, 373)[1], 3) == 0.984


def test_a_number_the_readme_does_not_say_is_reported(capsys):
    c = verify.Checks()
    c.says("Meko stops **318**", "a test")
    c.interval("| 320 attacks, with best practices in every team (round 4) |", 300, 320, "a test")
    assert c.report() == 1
    assert capsys.readouterr().out.count("❌") == 2


def test_a_figure_the_demo_does_not_say_is_reported(capsys):
    c = verify.Checks()
    c.says_in("app.py", "keyword search found 4 to 5", "a test")
    assert c.report() == 1
    out = capsys.readouterr().out
    assert out.count("❌") == 1 and "NOT IN app.py" in out


def test_half_up_rounding_as_written():
    assert verify.fixed(1.455, 2) == "1.46" and verify.fixed(0.984 * 100, 0) == "98"


def test_the_criteria_table_points_at_proofs_that_exist():
    """Each «See it for yourself» of «Where each judging criterion is answered» (docs/DETAILS.md, since the README is one
    page) opens something, and names something that is there."""
    import re
    details = (verify.ROOT / "docs" / "DETAILS.md").read_text(encoding="utf-8")
    start = details.index("## Where each judging criterion is answered")
    table = details[start:details.index("\n## ", start)]
    rows = [line.split("|") for line in table.splitlines() if line.startswith("| ") and "| See it for" not in line]
    assert len(rows) == 6 and all("](" in row[3] for row in rows)
    tape = (verify.ROOT / "recordings" / "real-meko-2026-12-10-0df69c53.json").read_text(encoding="utf-8")
    traces = (verify.ROOT / "docs" / "TRACES.md").read_text(encoding="utf-8")
    for trace in ("bd17ce0b", "fdd1ed02", "8d7f57b1"):
        assert f"`{trace}`" in table and trace in tape and f"trace `{trace}`" in traces
    for path in re.findall(r"`((?:data|recordings)/[^`]+)`", table):
        assert (verify.ROOT / path).exists(), path
    assert (verify.ROOT / "data" / "pilot_example").is_dir()


def test_the_portal_labels_a_decision_with_its_conversations_id():
    """docs/TRACES.md: a decision's id is its message's in Meko, and the `trace_id` beside it in Meko's portal
    (docs/media/meko_portal_trace.png shows 7ea6290aa605…) is its conversation's. Both, as the tape has them."""
    import json
    tape = json.loads((verify.ROOT / "recordings" / "real-meko-2026-12-10-0df69c53.json").read_text(encoding="utf-8"))
    block = next(e for e in tape["entries"] if e["method"] == "add_message" and e["result"].startswith("bd17ce0b"))
    conversation = block["calls"][0]["conversation_id"]
    assert conversation.startswith("7ea6290aa605")
    assert any(e["method"] == "conversation_create" and e["result"] == conversation for e in tape["entries"])
    traces = (verify.ROOT / "docs" / "TRACES.md").read_text(encoding="utf-8")
    assert f"`{conversation[:8]}…` for `{block['result'][:8]}`" in traces


def test_the_attack_bank_counts_every_attack_once_per_family():
    from payee_sentinel.verify import FAMILIES, by_family, run_family_lanes
    lanes = by_family(run_family_lanes([[501, 502]]))
    for lane in lanes.values():
        fam = lane["by_family"]
        assert set(fam) == set(FAMILIES)
        assert sum(f["attacks"] for f in fam.values()) == lane["attacks"] == 16
        assert sum(f["stopped"] for f in fam.values()) == lane["stopped"]
        assert abs(sum(f["money"] for f in fam.values()) - lane["money"]) < 0.05
        later = lane["later_periods"]
        assert later["periods"] == 1
        # of how many honest bank changes: every period's suppliers ask for 14, whatever the lane
        assert later["honest_changes"] == 14 and 0 <= later["honest_changes_blocked"] <= 14
        assert 0 <= later["honest_payments_held"] + later["honest_payments_called"] < later["payments"]
    # with each system alone no honest payment waits for a call; with shared memory some do
    assert lanes["silos"]["later_periods"]["honest_payments_called"] == 0
    assert lanes["shared_table"]["later_periods"]["honest_payments_called"] > 0
    assert lanes["meko"]["later_periods"]["honest_payments_called"] > 0


def test_each_call_to_real_meko_on_tape_counts_once():
    """The README's count of the calls on tape: the silos' tape of 27 Dec carries the run of 10 Dec's calls unchanged,
    and they count once; every call has the time it was made, so no two calls are taken for one."""
    import json
    tapes = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((verify.ROOT / "recordings").rglob("*.json"))]
    tapes = [t for t in tapes if isinstance(t, dict) and t.get("engine") == "real Meko" and t.get("entries")]
    calls = lambda t: [x for e in t["entries"] for x in e.get("calls") or []]     # noqa: E731
    assert all(x.get("at") and x.get("tool") for t in tapes for x in calls(t))
    ten = next(t for t in tapes if t["run_id"] == "0df69c53" and not t.get("silos_on_meko"))
    silos = next(t for t in tapes if t.get("silos_on_meko"))
    assert {x["at"] for x in calls(ten)} <= {x["at"] for x in calls(silos)}
    n = verify.meko_calls()
    assert n["calls"] == sum(len(calls(t)) for t in tapes) - len(calls(ten))
    assert n["searches"] == sum(x["tool"] in verify.SEARCHES for t in tapes for x in calls(t)) - sum(
        x["tool"] in verify.SEARCHES for x in calls(ten))
    assert n["runs"] == len(tapes) and (n["first"], n["last"]) == ("2026-11-09", "2026-12-27")

"""Round 13's three worlds on Meko Cloud, every lane on the simulator (docs/HYPOTHESES.md H119-H122 and E34, written
before this code; `scripts/round13_cloud_lanes.py`; docs/RESULTS.md)."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import round13_cloud_lanes  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "data" / "round13" / "cloud_worlds_lanes.json"


def test_the_summary_is_what_the_simulator_gives_now():
    saved = json.loads(DATA.read_text(encoding="utf-8"))
    for k in ("ran_at", "finished_at"):
        saved.pop(k)
    assert json.loads(json.dumps(round13_cloud_lanes.measure())) == saved


def test_mekos_lane_here_is_what_meko_cloud_gave_attack_by_attack():
    saved = json.loads(DATA.read_text(encoding="utf-8"))
    assert saved["meko_as_on_meko_cloud"] == {"501": True, "502": True, "511": True}
    assert [len(w) for w in saved["worlds"].values()] == [3, 3, 3]
    assert saved["totals"]["meko"]["attacks"] == 24


def test_the_verdicts_follow_from_the_rows():
    saved = json.loads(DATA.read_text(encoding="utf-8"))
    t, v = saved["totals"], saved["verdicts"]
    assert v["H119"]["holds"] == (t["shared_table"]["stopped"] == 24 and t["shared_table"]["money"] == 0)
    assert v["H120"]["holds"] == (t["silos"]["stopped"] >= 21)
    assert v["H121"]["holds"] == (t["meko"]["mean_steps"] - t["shared_table"]["mean_steps"] >= 0.5
                                  and t["shared_table"]["mean_steps"] >= t["silos"]["mean_steps"])
    gaps = [a["meko"]["hours_before_target"] - a["shared_table"]["hours_before_target"] for a in saved["attacks"]
            if a["meko"]["stopped"] and a["shared_table"]["stopped"]]
    assert v["H122"]["holds"] == (sum(gaps) / len(gaps) >= 24)
    # as docs/RESULTS.md reports them: three held, the one on hours failed
    assert [v[h]["holds"] for h in ("H119", "H120", "H121", "H122")] == [True, True, True, False]


def test_each_attack_lists_the_lanes_that_act_first_and_no_lane_acts_before_mekos():
    saved = json.loads(DATA.read_text(encoding="utf-8"))
    assert len(saved["attacks"]) == 24
    for a in saved["attacks"]:
        assert "meko" in a["first"]
        assert all(a[lane]["hours_before_target"] <= a["meko"]["hours_before_target"]
                   for lane in ("silos", "shared_table"))

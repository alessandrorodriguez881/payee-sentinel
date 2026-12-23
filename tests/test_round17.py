"""Round 17 (docs/HYPOTHESES.md, written before this code; `scripts/round17.py`): the insider, and the same attempts in
every lane."""
from dataclasses import asdict
from pathlib import Path
import random
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from payee_sentinel.context.local import LocalMeko  # noqa: E402
from payee_sentinel.crew import DIMENSIONS, INSIDER, MULES, Crew, Insider, Scripted, build, effective  # noqa: E402
from payee_sentinel.evaluate import carry_learning, run  # noqa: E402
from payee_sentinel.scenario import generate, load_book, load_logins  # noqa: E402
import round17  # noqa: E402

BOOK = load_book("data/madrid_2025_book.csv")
LOGINS = load_logins("data/rba_login_profile.json")


@pytest.fixture(scope="module")
def worlds():
    return [generate(s, book=BOOK, logins=LOGINS) for s in (1, 2)]


def _chain(worlds, mode, crew):
    store, out = LocalMeko(), []
    for w in worlds:
        out.append(run(w, mode, store, True, 0.7, crew=crew))
        store = carry_learning(store)
    return out


def _outcome(results):
    keep = ("id", "kind", "stopped", "stage", "steps_before", "hours_before_target", "loss_eur", "first_action_at")
    return [(r.loss, r.fp_holds, r.blocked_legit_changes, r.false_freezes,
             [{k: v for k, v in asdict(a).items() if k in keep} for a in r.attacks]) for r in results]


def test_an_attempt_built_from_what_it_actually_does_is_the_same_attempt(worlds):
    """The replay stores each tactic as `effective` leaves it; building from that gives the very same events."""
    w, rng = worlds[0], random.Random(17)
    for slot, planted in enumerate(w.attacks):
        at = Crew.settle_at(w, planted)
        for i in range(12):
            t = {dim: rng.choice(values) for dim, values in DIMENSIONS.items()}
            t.update(mule=rng.choice(MULES), sender=rng.choice(("mailbox", "freemail")))
            a, b = (build(w, planted, x, at, f"9-{w.seed}-{slot}-{i}") for x in (t, effective(t)))
            assert [(e.id, e.ts, e.kind, e.data) for e in a.events] == [(e.id, e.ts, e.kind, e.data) for e in b.events]
            assert [(e.id, e.data) for e in a.extra] == [(e.id, e.data) for e in b.extra]
            assert (a.vop, a.policy_draw, a.case.new_iban) == (b.vop, b.policy_draw, b.case.new_iban)


@pytest.mark.parametrize("mode", ["siloed", "learning2"])
def test_the_learners_attempts_replayed_in_its_home_lane_end_the_same(worlds, mode):
    home = Crew(1)
    at_home = _chain(worlds, mode, home)
    again = _chain(worlds, mode, Scripted(1, home.log))
    assert _outcome(again) == _outcome(at_home)
    assert any(row["adapted"] for row in home.log), "the learner changed some attempts"


def test_the_insider_runs_its_one_tactic(worlds):
    crew = Insider(2)
    _chain(worlds[:1], "shared", crew)
    rows = crew.log
    assert len(rows) == len(worlds[0].attacks) and all(row["adapted"] for row in rows)
    for i, row in enumerate(rows):                       # in the order it settled them
        t = row["tactic"]
        assert (t["entry"], t["callback"], t["login"], t["patience"], t["money"]) == ("portal", "voice", "own_home",
                                                                                     "slow", "real")
        assert t["account"] == ("own_name" if i < 2 else "mule_abroad")      # its papers last for two per period
        assert t["mule"] == (None if i < 2 else "PL")
    assert INSIDER["account"] == "own_name"


def test_an_insider_attempt_shows_one_signal_at_the_request_where_context_is_shared(worlds):
    """By the rules (the arithmetic in docs/HYPOTHESES.md, round 17): portal contact change, nothing else."""
    w = worlds[0]
    planted = w.attacks[0]
    b = build(w, planted, dict(INSIDER), Crew.settle_at(w, planted), f"1-{w.seed}-0")
    kinds = [e.kind for e in b.events]
    assert "password_reset" not in kinds and kinds.count("contact_change") == 1
    assert any(e.kind == "call" and e.data["request"] == "announce_bank_change" for e in b.events)
    assert list(b.vop.values()) == ["match"]


def test_on_two_periods_meko_never_lets_out_more_than_the_table():
    data = round17.collect([[1, 2]], BOOK, LOGINS)
    pairs = list(round17._pairs(data, round17.WHO, "meko", "table", [0], periods=range(2)))
    assert len(pairs) == 2 * 8 * (1 + 3 + 3 * 3)        # 2 periods, 8 slots: static, insider and learner replicates
    assert all(x["loss_eur"] <= y["loss_eur"] + 0.005 for _, _, x, y in pairs)
    for lane in round17.NAMES:                          # every lane met the same attempts, slot by slot
        ids = {who: [a["id"] for rep in round17._series(data, who, lane, 0) for p in rep for a in p["attacks"]]
               for who in round17.WHO}
        assert all(len(v) == len(ids["static"]) * (1 if who == "static" else 3) for who, v in ids.items())

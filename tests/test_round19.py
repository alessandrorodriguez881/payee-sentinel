"""Round 19's shared table that also learns (payee_sentinel/context/table.py) and its lane (scripts/round19.py)."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from payee_sentinel.context.table import LearningTable  # noqa: E402
from round19 import analyze, collect  # noqa: E402


def test_the_table_keeps_what_a_person_approves_and_gives_every_row():
    t = LearningTable()
    patterns, signals = t.ensure_datapack("sentinel-patterns"), t.ensure_datapack("sentinel-signals")
    assert patterns.startswith("table:") and not signals.startswith("table:")   # signals stay in the shared table
    conv = t.conversation_create(signals, "auditor", "auditor agent session")
    ids = [t.memory_add(patterns, conv, "auditor", f"pattern {k}. Signal types: [a, b, c]")[0] for k in range(25)]
    assert t.collective(patterns, conv, "auditor") == []                        # nothing approved yet
    assert t.promote(patterns, ids) == ids and t.promote(patterns, ids) == []
    rows = t.collective(patterns, conv, "auditor")
    assert len(rows) == 25 and rows[0].text.startswith("pattern 24")            # every row, newest first: no page of 20
    carried = LearningTable(rows=t.rows())                                      # the next period keeps only these
    assert [h.text for h in carried.collective(patterns, conv, "auditor")] == [h.text for h in rows]
    assert carried.count("sentinel-patterns") == 25 and carried.count("sentinel-legit") == 0


def test_off_round_4s_chains_the_learning_table_and_meko_give_the_same():
    s = analyze(collect([[1, 2]]))
    assert s["lanes"]["learning_table"] == s["lanes"]["meko"]
    assert s["leads"]["meko_over_learning_table"]["steps"] == 0

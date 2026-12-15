"""Round 19: a shared table that also learns what a person approves (docs/HYPOTHESES.md, round 19, written before
this code).

Round 4's shared table does not learn; Meko's lane does (learning v2). This store gives the table the same learning
without Meko. The signals, conversations and case files go to the shared table of round 4's table lane (the offline
store). What the analyst approves, the confirmed attack patterns (`sentinel-patterns`) and the legitimate look-alikes
(`sentinel-legit`), goes to a plain SQL table: one row each, read back whole at every check, newest first, with no
ranking and no search by meaning. The engine and the agents are those of Meko's lane (`evaluate.run`, mode
`learning2`), so they match the rows by their signal types with the same rule; only where the approved rows live
changes. One difference is known: our Meko lane reads collective memory as Meko's `memory_get_all(promoted=True)`
gives it, the 20 newest promoted memories (`LocalMeko.collective`), and the table gives every row.
"""
from __future__ import annotations

import itertools
import sqlite3

from .base import Hit
from .local import LocalMeko

APPROVED = ("sentinel-patterns", "sentinel-legit")     # the two datapacks of what a person approves
PREFIX = "table:"


class LearningTable:
    """`rows`: approved rows carried from an earlier period, oldest first, as `rows()` gives them."""

    def __init__(self, shared: LocalMeko | None = None, rows: list[tuple[str, str]] | None = None) -> None:
        self.shared = shared or LocalMeko()
        self.db = sqlite3.connect(":memory:")
        self.db.execute("CREATE TABLE approved (n INTEGER PRIMARY KEY, id TEXT UNIQUE NOT NULL, tab TEXT NOT NULL, "
                        "text TEXT NOT NULL, approved INTEGER NOT NULL DEFAULT 0)")
        self._ids = itertools.count(1)
        for tab, text in rows or []:
            self._insert(tab, text, approved=1)

    def __getattr__(self, name):
        """Everything else (signals, conversations, case files, the call log) is the shared table's."""
        return getattr(self.shared, name)

    def ensure_datapack(self, name: str, description: str = "") -> str:
        return PREFIX + name if name in APPROVED else self.shared.ensure_datapack(name, description)

    def _insert(self, tab: str, text: str, approved: int = 0) -> str:
        rid = f"row-{next(self._ids)}"
        self.db.execute("INSERT INTO approved (id, tab, text, approved) VALUES (?, ?, ?, ?)",
                        (rid, tab, text, approved))
        return rid

    def memory_add(self, datapack_id, conversation_id, agent_id, text, metadata=None) -> list[str]:
        """A pattern or look-alike written up by the auditor: a row waiting for a person's approval."""
        if not datapack_id.startswith(PREFIX):
            return self.shared.memory_add(datapack_id, conversation_id, agent_id, text, metadata)
        return [self._insert(datapack_id, text)]

    def promote(self, datapack_id, memory_ids) -> list[str]:
        """A person approves the rows."""
        if not datapack_id.startswith(PREFIX):
            return self.shared.promote(datapack_id, memory_ids)
        return [mid for mid in memory_ids if self.db.execute(
            "UPDATE approved SET approved = 1 WHERE id = ? AND tab = ? AND approved = 0", (mid, datapack_id)).rowcount]

    def collective(self, datapack_id, conversation_id, agent_id) -> list[Hit]:
        """Every approved row of the table, newest first: no limit, no ranking, no search by meaning."""
        if not datapack_id.startswith(PREFIX):
            return self.shared.collective(datapack_id, conversation_id, agent_id)
        return [Hit(rid, text, 1.0, {}, "table") for rid, text in self.db.execute(
            "SELECT id, text FROM approved WHERE tab = ? AND approved = 1 ORDER BY n DESC", (datapack_id,))]

    def rows(self) -> list[tuple[str, str]]:
        """The approved rows, oldest first: what a chain carries to its next period, as `carry_learning` does."""
        return list(self.db.execute("SELECT tab, text FROM approved WHERE approved = 1 ORDER BY n"))

    def count(self, name: str) -> int:
        """Approved rows in one of the two datapacks (`sentinel-patterns` or `sentinel-legit`)."""
        return self.db.execute("SELECT COUNT(*) FROM approved WHERE tab = ? AND approved = 1",
                               (PREFIX + name,)).fetchone()[0]

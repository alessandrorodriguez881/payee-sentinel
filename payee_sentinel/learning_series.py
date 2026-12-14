"""Meko's self-learning, measured on a series of questions instead of one.

The story's loop (`Story.self_learning`) replays one question per confirmed case: the vendor-master agent's question
about it, before and after the auditor adds the confirmed case file to Meko's knowledge base. This replays every weak
search of a run the same way, so the result is a count over many questions, not one example.

The procedure is fixed before any run, so a run cannot pick its best questions:
- the rows are Meko's own search log for the datapack (`selflearning_query_log`), from the start of the run on;
- a question asked more than once counts once, at its newest asking;
- only searches graded weak (low or mid) when they were asked are replayed; strong ones are counted, not replayed;
- at most `limit` questions (10 by default), oldest first, since every replay counts as a search on Meko's free plan;
  the ones left out are listed with the reason;
- each question is replayed once (`selflearning_verify`), after the run has added what it learned, and every replay is
  reported, unchanged and weaker ones included.
It runs on any store of `payee_sentinel.context`: real Meko, the offline stand-in, or a recording being replayed.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

BANDS = ("low", "mid", "high")
WEAK = ("low", "mid")
LIMIT = 10


@dataclass
class Replay:
    query: str
    agent: str | None
    asked_at: str
    before: str | None
    after: str | None
    score_before: float | None
    score_after: float | None
    outcome: str | None

    @property
    def change(self) -> int | None:
        """Above 0 if the replay found a stronger match, 0 if it stayed in its band, below 0 if it got weaker; None if
        Meko gave no band before or after."""
        if self.before not in BANDS or self.after not in BANDS:
            return None
        return BANDS.index(self.after) - BANDS.index(self.before)


@dataclass
class Series:
    datapack: str
    questions: int                                                  # distinct questions logged since the start
    replays: list[Replay] = field(default_factory=list)
    left_out: list[tuple[str, str]] = field(default_factory=list)   # (question, why it was not replayed)

    def improved(self) -> int:
        return sum(r.change is not None and r.change > 0 for r in self.replays)

    def unchanged(self) -> int:
        return sum(r.change == 0 for r in self.replays)

    def worse(self) -> int:
        return sum(r.change is not None and r.change < 0 for r in self.replays)

    def no_answer(self) -> int:
        return sum(r.change is None for r in self.replays)

    def mean(self, which: str) -> float | None:
        """Mean best match before or after, over the replays that have both."""
        pairs = [(r.score_before, r.score_after) for r in self.replays
                 if r.score_before is not None and r.score_after is not None]
        return sum(p[which == "after"] for p in pairs) / len(pairs) if pairs else None

    def headline(self) -> str:
        n = len(self.replays)
        if not n:
            return f"No weak search to replay in `{self.datapack}` ({self.questions} questions logged)."
        line = (f"Meko replayed {n} weak {'search' if n == 1 else 'searches'} of `{self.datapack}` after the run "
                f"added what it learned: {self.improved()} found a stronger match, {self.unchanged()} stayed in the "
                f"same band, {self.worse()} got weaker")
        if self.no_answer():
            line += f", {self.no_answer()} came back without a band"
        before, after = self.mean("before"), self.mean("after")
        return line + (f"; best match {before:.2f} → {after:.2f} on average." if before is not None else ".")

    def to_markdown(self) -> str:
        def score(x):
            return "none" if x is None else f"{x:.2f}"
        rows = ["| Question | Asked by | Asked at | Before → after | Best match |", "|---|---|---|---|---|"]
        rows += [f"| {r.query} | {r.agent or '?'} | {r.asked_at} | {r.before} → {r.after} | "
                 f"{score(r.score_before)} → {score(r.score_after)} |" for r in self.replays]
        out = [self.headline(), ""] + (rows if self.replays else [])
        if self.left_out:
            out += ["", "Not replayed: " + "; ".join(f"\"{q}\" ({why})" for q, why in self.left_out) + "."]
        return "\n".join(out) + "\n"

    def as_dict(self) -> dict:
        return dict(datapack=self.datapack, questions=self.questions, replays=[asdict(r) for r in self.replays],
                    left_out=[list(x) for x in self.left_out], improved=self.improved(), unchanged=self.unchanged(),
                    worse=self.worse(), no_answer=self.no_answer(), mean_before=self.mean("before"),
                    mean_after=self.mean("after"))


def weak_questions(rows: list[dict], limit: int = LIMIT) -> tuple[list[dict], list[tuple[str, str]], int]:
    """The rows to replay, the questions left out with the reason, and how many distinct questions there were."""
    newest: dict[str, dict] = {}
    for row in sorted(rows, key=lambda r: str(r.get("searched_at") or "")):
        newest[row.get("query")] = row                      # a later asking of the same question replaces it
    weak, left_out = [], []
    for row in sorted(newest.values(), key=lambda r: str(r.get("searched_at") or "")):
        band = row.get("band")
        if band in WEAK:
            weak.append(row)
        else:
            why = f"{band} when asked" if band in BANDS else "no grade in the log"
            left_out.append((row.get("query"), why))
    left_out += [(row.get("query"), f"over the limit of {limit} replays") for row in weak[limit:]]
    return weak[:limit], left_out, len(newest)


def run_series(store, datapack_id: str, conversation_id: str, since: str | None = None,
               limit: int = LIMIT) -> Series:
    """Replay the run's weak searches once each (see the module's notes); call it after the run added what it
    learned, for instance after the auditor uploaded the confirmed case files."""
    chosen, left_out, questions = weak_questions(store.query_log(datapack_id, conversation_id, since=since), limit)
    series = Series(datapack_id, questions, left_out=left_out)
    for row in chosen:
        v = store.selflearning_verify(datapack_id, conversation_id, row["id"]) or {}
        before, after = v.get("before") or {}, v.get("after") or {}
        score = before.get("best_score")
        series.replays.append(Replay(
            query=row.get("query"), agent=row.get("agent_id"), asked_at=str(row.get("searched_at")),
            before=before.get("band") or row.get("band"), after=after.get("band"),
            score_before=row.get("best_score") if score is None else score,
            score_after=after.get("best_score"), outcome=v.get("outcome")))
    return series

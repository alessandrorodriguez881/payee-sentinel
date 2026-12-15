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

Two readings of each replay are kept (since 15 Dec, after the series run on real Meko). The change is counted from the
grade the question had when it was asked (the search log's `band` and `best_score`). Meko's own "before" is kept too:
Meko compares a replay with the latest earlier replay of the same question (`source: latest_run`), and only with the
asking when there was none (`source: baseline`). In a run whose story already replayed a question once, right after
its case file went in, Meko's own reading of the series' replay is high → high, while from the asking it is low → high.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

BANDS = ("low", "mid", "high")
WEAK = ("low", "mid")
LIMIT = 10


def _steps(start: str | None, end: str | None) -> int | None:
    if start not in BANDS or end not in BANDS:
        return None
    return BANDS.index(end) - BANDS.index(start)


@dataclass
class Replay:
    query: str
    agent: str | None
    asked_at: str
    before: str | None                  # Meko's own "before" (the asking's grade if Meko gave none)
    after: str | None
    score_before: float | None          # Meko's own "before" best match
    score_after: float | None
    outcome: str | None                 # Meko's own verdict, as it came
    asked_band: str | None = None       # the grade when the question was asked (the search log's row)
    asked_score: float | None = None
    meko_from: str | None = None        # what Meko's "before" is: "baseline" (the asking) or "latest_run" (a replay)

    @property
    def start(self) -> str | None:
        return self.asked_band if self.asked_band in BANDS else self.before

    @property
    def start_score(self) -> float | None:
        return self.asked_score if self.asked_band in BANDS else self.score_before

    @property
    def change(self) -> int | None:
        """Counted from when the question was asked: above 0 if the replay found a stronger match, 0 if it stayed in
        its band, below 0 if it got weaker; None if there is no band at either end."""
        return _steps(self.start, self.after)

    @property
    def meko_change(self) -> int | None:
        """The same, counted from Meko's own "before" (for a question replayed earlier, that earlier replay)."""
        return _steps(self.before, self.after)

    @property
    def readings_differ(self) -> bool:
        return (self.start, self.start_score) != (self.before, self.score_before)


@dataclass
class Series:
    datapack: str
    questions: int                                                  # distinct questions logged since the start
    replays: list[Replay] = field(default_factory=list)
    left_out: list[tuple[str, str]] = field(default_factory=list)   # (question, why it was not replayed)

    def counts(self, reading: str = "asked") -> tuple[int, int, int, int]:
        """Stronger, same band, weaker and without a band: counted from when each question was asked, or with
        `reading="meko"` from Meko's own "before"."""
        ch = [r.change if reading == "asked" else r.meko_change for r in self.replays]
        return (sum(c is not None and c > 0 for c in ch), sum(c == 0 for c in ch),
                sum(c is not None and c < 0 for c in ch), sum(c is None for c in ch))

    def improved(self) -> int:
        return self.counts()[0]

    def unchanged(self) -> int:
        return self.counts()[1]

    def worse(self) -> int:
        return self.counts()[2]

    def no_answer(self) -> int:
        return self.counts()[3]

    def mean(self, which: str, reading: str = "asked") -> float | None:
        """Mean best match before (when asked, or Meko's own "before") or after, over the replays that have both."""
        pairs = [(r.start_score if reading == "asked" else r.score_before, r.score_after) for r in self.replays]
        pairs = [p for p in pairs if p[0] is not None and p[1] is not None]
        return sum(p[which == "after"] for p in pairs) / len(pairs) if pairs else None

    def _summary(self, reading: str) -> str:
        up, same, down, none = self.counts(reading)
        line = f"{up} found a stronger match, {same} stayed in the same band, {down} got weaker"
        if none:
            line += f", {none} came back without a band"
        before, after = self.mean("before", reading), self.mean("after", reading)
        return line + (f"; best match {before:.2f} → {after:.2f} on average" if before is not None else "")

    def headline(self) -> str:
        n = len(self.replays)
        if not n:
            return f"No weak search to replay in `{self.datapack}` ({self.questions} questions logged)."
        line = (f"Meko replayed {n} weak {'search' if n == 1 else 'searches'} of `{self.datapack}` after the run "
                f"added what it learned. From when each was asked: {self._summary('asked')}.")
        earlier = sum(r.readings_differ for r in self.replays)
        if earlier:
            line += (f" Meko's own comparison, which for {earlier} of them starts from an earlier replay of the "
                     f"question: {self._summary('meko')}.")
        return line

    def to_markdown(self) -> str:
        def score(x):
            return "none" if x is None else f"{x:.2f}"

        def meko(r):
            source = {"latest_run": "an earlier replay", "baseline": "the asking"}.get(r.meko_from or "", "")
            return f"{r.before}{f' ({source})' if source else ''} → {r.after}"
        rows = ["| Question | Asked by | Asked at | When asked → at the end | Best match | Meko's own before → after |",
                "|---|---|---|---|---|---|"]
        rows += [f"| {r.query} | {r.agent or '?'} | {r.asked_at} | {r.start} → {r.after} | "
                 f"{score(r.start_score)} → {score(r.score_after)} | {meko(r)} |" for r in self.replays]
        out = [self.headline(), ""] + (rows if self.replays else [])
        if self.left_out:
            out += ["", "Not replayed: " + "; ".join(f"\"{q}\" ({why})" for q, why in self.left_out) + "."]
        return "\n".join(out) + "\n"

    def as_dict(self) -> dict:
        def reading(which: str) -> dict:
            up, same, down, none = self.counts(which)
            return dict(improved=up, unchanged=same, worse=down, no_answer=none,
                        mean_before=self.mean("before", which), mean_after=self.mean("after", which))
        return dict(datapack=self.datapack, questions=self.questions, replays=[asdict(r) for r in self.replays],
                    left_out=[list(x) for x in self.left_out], **reading("asked"), meko=reading("meko"))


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
            score_after=after.get("best_score"), outcome=v.get("outcome"),
            asked_band=row.get("band"), asked_score=row.get("best_score"), meko_from=before.get("source")))
    return series

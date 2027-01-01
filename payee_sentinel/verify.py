"""Every headline number of the README and of its long form, docs/DETAILS.md, checked against what produces it, with
no key and no network:

    python -m payee_sentinel.verify            # about a minute: reruns rounds 4 and 8 on the offline simulator
    python -m payee_sentinel.verify --quick    # reads only data/ and recordings/, in a few seconds

Each line gives what the README or DETAILS says, where this check took it from, and ✅ or ❌. Theme 03's scoreboard (round 4) and
round 8 are run again from scratch on the offline simulator, with the commands `docs/RESULTS.md` gives; the size of
each period's event stream comes from the generator; the rounds on real Meko and the long ones come from what they
wrote (`data/`, `recordings/`), and their 95 % intervals are recomputed here; the demo's run is replayed from its
recording, call by call, with no key; the token figures come from what Groq billed in the one run of the token table
(`data/tokens/groq.json`); the calls to real Meko are counted again on every tape in `recordings/`. It exits with 1 if
any number differs.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
import json
from math import comb
import re
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
ROUND4_CHAINS = [[500 + 10 * k + i for i in range(1, 5)] for k in range(10)]
PAGES = ("README.md", "docs/DETAILS.md")      # the README and its long form, where the checks look
WORDS = {2: "two", 3: "three", 5: "five", 7: "seven", 8: "eight", 16: "sixteen", 40: "forty"}     # as the README writes them
ROUND8_CHAINS = [[600 + 10 * k + i for i in range(1, 4)] for k in range(10)]
SEARCHES = ("memory_search", "context_search", "knowledgebase_search")    # the calls that search Meko
# round 4's lanes, as docs/RESULTS.md names them -> (the engine's mode, best practices)
FAMILY_LANES = {"silos_no_best_practices": ("siloed", False), "silos": ("siloed", True),
                "shared_table": ("shared", True), "meko": ("learning2", True)}
# the attack families of payee_sentinel/scenario.py (ATTACK_KINDS), as the README names them
FAMILIES = {"lookalike_bec": "Email from a look-alike domain",
            "mailbox_takeover": "Email from the supplier's own mailbox, taken over",
            "portal_takeover": "Supplier-portal account taken over",
            "phone_social": "A call to the support line changes the phone on file",
            "slow_burn": "Slow portal takeover, over two to three weeks",
            "careful_mailbox": "Careful thief in the real mailbox, account in the supplier's own name"}


def fixed(x: float, places: int) -> str:
    """Rounded half up, as the README writes it (Python's round() would give 1.45 for 1.455)."""
    return str(Decimal(str(x)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


def euros(x: float) -> str:
    """An amount rounded half up to the euro, with thousands separators, as the README writes it."""
    return f"€{int(Decimal(str(x)).quantize(Decimal(1), rounding=ROUND_HALF_UP)):,}"


def run_family_lanes(chains: list[list[int]] = ROUND4_CHAINS, compliance: float = 0.7) -> dict:
    """Round 4 run again: every lane of FAMILY_LANES on every chain (about a minute on the offline simulator)."""
    from .evaluate import run_chain
    return {lane: [run_chain(chain, mode, best, compliance) for chain in chains]
            for lane, (mode, best) in FAMILY_LANES.items()}


def honest_changes(seed: int) -> int:
    """The bank changes a period's honest suppliers ask for, as its generator makes them (payee_sentinel/scenario.py)."""
    from .scenario import generate
    return sum(e.kind == "bank_change_request" and not e.attack_id for e in generate(seed).events)


def by_family(runs: dict) -> dict:
    """Per lane: what it stopped before any money moved and what got through, per attack family over the 40 periods,
    and the honest payments, bank changes and suppliers it stopped by mistake in periods 2-4 of each chain; with them,
    how many honest bank changes there were in all, and the honest payments that waited for an analyst's call before
    they were paid (the rounds' step-up calls), which the false positives leave out. Of the honest bank changes blocked:
    the ones the supplier had just confirmed on a number on file for 60 days, and the ones with a payment to that supplier
    due within a day (`evaluate.honest_stops`)."""
    from .evaluate import honest_stops
    from .scenario import generate
    out = {}
    asked = {r.seed: honest_changes(r.seed) for chain in next(iter(runs.values())) for r in chain[1:]}
    worlds = {seed: generate(seed) for seed in asked}
    for lane, chains in runs.items():
        every = [r for chain in chains for r in chain]
        later = [r for chain in chains for r in chain[1:]]
        cases = [a for r in every for a in r.attacks]
        stops = [x for r in later for x in honest_stops(r, worlds[r.seed])]
        fam = {k: dict(attacks=sum(a.kind == k for a in cases), stopped=sum(a.kind == k and a.stopped for a in cases),
                       money=round(sum(a.loss_eur for a in cases if a.kind == k), 2)) for k in FAMILIES}
        out[lane] = dict(by_family=fam, attacks=len(cases), stopped=sum(a.stopped for a in cases),
                         money=round(sum(r.loss for r in every), 2),
                         later_periods=dict(periods=len(later), payments=sum(r.payments for r in later),
                                            honest_payments_held=sum(r.fp_holds for r in later),
                                            honest_changes=sum(asked[r.seed] for r in later),
                                            honest_changes_blocked=sum(r.blocked_legit_changes for r in later),
                                            honest_changes_confirmed=sum(x["confirmed"] for x in stops),
                                            honest_changes_rushed=sum(
                                                x["payment"] is not None and x["payment"][0]
                                                - datetime.fromisoformat(x["at"]) < timedelta(days=1) for x in stops),
                                            honest_suppliers_frozen=sum(r.false_freezes for r in later),
                                            honest_payments_called=sum(r.fp_step_ups for r in later)))
    return out


def family_rows(lanes: dict) -> list[str]:
    """DETAILS' attack bank: one row per family, then the totals, the money, the honest ones stopped by mistake and the
    honest payments that waited for a call, in the order of FAMILY_LANES."""
    order = list(FAMILY_LANES)

    def row(label: str, cells: list[str]) -> str:
        return f"| {label} | " + " | ".join(cells) + " |"

    rows = []
    for k, name in FAMILIES.items():
        n = {lanes[lane]["by_family"][k]["attacks"] for lane in order}
        assert len(n) == 1, f"the lanes faced different attacks of {k}"
        rows.append(row(f"{name} ({n.pop()})", [str(lanes[lane]["by_family"][k]["stopped"]) for lane in order]))
    rows.append(row(f"**All {lanes['meko']['attacks']} attacks**", [str(lanes[lane]["stopped"]) for lane in order]))
    rows.append(row("Money that reached the thieves", [euros(lanes[lane]["money"]) for lane in order]))
    asked = {lanes[lane]["later_periods"]["honest_changes"] for lane in order}
    assert len(asked) == 1, "the lanes saw different honest bank changes"
    for key, label in (("honest_payments_held", "Honest payments held by mistake"),
                       ("honest_changes_blocked", f"Honest bank changes blocked by mistake, of {asked.pop()}"),
                       ("honest_suppliers_frozen", "Honest suppliers frozen by mistake"),
                       ("honest_payments_called", "Honest payments that waited for an analyst's call")):
        rows.append(row(label, [str(lanes[lane]["later_periods"][key]) for lane in order]))
    return rows


def families(c: "Checks", lanes: dict, src: str) -> None:
    rows = family_rows(lanes)
    for text in rows:
        c.says(text, src)
    for text in (rows[-3], rows[-1]):         # the honest bank changes and the calls, in the round's own section too
        c.says_in("docs/RESULTS.md", text, src)
    later = lanes["meko"]["later_periods"]
    c.says(f"periods 2-4 of each chain: {later['periods']} periods and {later['payments']:,} payments", src)
    # the limits: every lane over all forty, after the same lanes in the three worlds on Meko Cloud; and the
    # same parity in one clause under «Why Meko, and not a shared table?»
    meko, table, alone = lanes["meko"], lanes["shared_table"], lanes["silos"]
    periods = sum(len(chain) for chain in ROUND4_CHAINS)
    lanes_stop = (f"a table, like Meko, {meko['stopped']}" if table["stopped"] == meko["stopped"]
                  else f"a table {table['stopped']} and Meko {meko['stopped']}")
    c.says(f"over the {WORDS.get(periods, periods)} worlds on our simulator, silos stop {alone['stopped']} of "
           f"{alone['attacks']}, and {lanes_stop} (round 4)", src + " (the limits)")
    c.rows.append((table["stopped"] == meko["stopped"] and " ".join(
        f"a shared table stops as many attacks as Meko ({meko['stopped']} of {meko['attacks']}, round 4)".split())
        in c.flat, f"a shared table stops as many attacks as Meko ({meko['stopped']} of {meko['attacks']}, round 4)",
        src + f"; the table stops {table['stopped']} (Why Meko, and not a shared table?)"))

    def per_period(lane: dict) -> float:
        later = lane["later_periods"]
        return sum(later[k] for k in ("honest_payments_held", "honest_changes_blocked", "honest_suppliers_frozen")) \
            / later["periods"]
    payments = int(Decimal(str(later["payments"] / later["periods"])).quantize(Decimal("1E1"), rounding=ROUND_HALF_UP))
    c.says_in("README.md", f"| False positives per six-week period of about {payments} payments: honest payments held, "
                           f"changes blocked, suppliers frozen | **{fixed(per_period(alone), 0)}** | "
                           f"{fixed(per_period(table), 1)} | {fixed(per_period(meko), 1)} |",
              src + "; honest payments held, changes blocked and suppliers frozen, periods 2-4")
    c.says_in("README.md", f"A shared table also stops {table['stopped']} of the {table['attacks']}", src + " (the limits)")
    # the rest of the price, the same sentence in DETAILS and the demo, and a short one in the README: the blocked
    # changes are among those false positives, and the payments that wait for a call are not
    s, t, m = (lane["later_periods"] for lane in (alone, table, meko))
    changes, blocked = m["honest_changes"], m["honest_changes_blocked"]
    quiet = not s["honest_changes_blocked"] and not s["honest_payments_called"]
    calls = (f"About one honest bank change in {WORDS[round(changes / blocked)]} waits for an analyst's call ({blocked} "
             f"of {changes}; a table, {t['honest_changes_blocked']}), and so do "
             f"{fixed(m['honest_payments_called'] / m['periods'], 1)} honest payments a period, not counted in the "
             f"{fixed(per_period(meko), 1)} (a table, {fixed(t['honest_payments_called'] / t['periods'], 1)}); "
             f"in silos, {'none' if quiet else 'some'}.")
    for path in ("docs/DETAILS.md", "app.py"):
        c.says_in(path, calls, src + f"; periods 2-4: {m['honest_payments_called']} calls in {m['periods']} periods "
                                     f"(a table, {t['honest_payments_called']})")
    c.says_in("README.md", f"Every six weeks, that is the {fixed(per_period(meko), 1)} false positives above and "
                           f"{fixed(m['honest_payments_called'] / m['periods'], 1)} payments that wait for a call.",
              src + "; the price's two parts, periods 2-4 (the limits)")
    c.says_in("README.md", f"About one honest bank change in {WORDS[round(changes / blocked)]} is blocked until a person "
                           f"releases it ({blocked} of {changes}; a table, {t['honest_changes_blocked']}; silos, "
                           f"{'none' if not s['honest_changes_blocked'] else s['honest_changes_blocked']})",
              src + "; honest bank changes blocked, periods 2-4 (the limits)")
    # the price in one figure, the same words in the story, the results, the README and the film: everything a person has
    # to look at, a week; the changes a supplier had just confirmed on an old number need a click, not a call
    weekly = [n / (6 * x["periods"]) for x in (m, t) for everything in [sum(x[k] for k in (
        "honest_payments_held", "honest_changes_blocked", "honest_suppliers_frozen", "honest_payments_called"))]
        for n in (everything, everything - x["honest_changes_confirmed"])]
    price = "one or two calls a week to honest suppliers" if all(1 <= n <= 2 for n in weekly) else f"{max(weekly):.1f} calls a week"
    c.says_in("README.md", f"The price: {price}, for some {m['payments'] / (6 * m['periods']):.0f} payments, as with a table.",
              src + f"; periods 2-4, {min(weekly):.1f} to {max(weekly):.1f} a week in Meko and in the table")
    for path in ("app.py", "scenes.py", "docs/DETAILS.md"):
        c.says_in(path, price, src + "; the same words as the README")
    # how those are released: one click where the supplier has just confirmed on an old number, and a call if not
    sure, rushed = m["honest_changes_confirmed"], m["honest_changes_rushed"]
    c.says_in("README.md", f"In {sure} of the {blocked} the supplier had just confirmed it on a number on file for 60 days, "
                           f"and one click releases it", src + "; `evaluate.honest_stops` (the limits)")
    for path in ("docs/DETAILS.md", "docs/RESULTS.md"):
        c.says_in(path, f"In {sure} of the {blocked}, the supplier had just confirmed the change on a number on file for 60 "
                        f"days, so a person releases it with one click; the other {blocked - sure} need that call. In "
                        f"{rushed} of the {blocked}, a payment to that supplier was due within a day (a table: "
                        f"{t['honest_changes_confirmed']} of {t['honest_changes_blocked']}, and {t['honest_changes_rushed']}).",
                  src + "; `evaluate.honest_stops`, periods 2-4")
    # the same false positives as a share of the same periods' events
    from .scenario import generate
    events = statistics.mean(len(generate(seed).events) for chain in ROUND4_CHAINS for seed in chain[1:])
    c.says_in("docs/DETAILS.md", f"Meko's {fixed(per_period(meko), 1)} false positives a period are "
                                 f"{fixed(100 * per_period(meko) / events, 1)} % of them",
              src + f"; periods 2-4, {events:,.1f} events each on average (payee_sentinel/scenario.py)")
    silos, careful = lanes["silos"], lanes["silos"]["by_family"]["careful_mailbox"]
    c.says(f"of the {silos['attacks'] - silos['stopped']} attacks that silos with Verification of Payee and policy "
           f"call-backs still missed in round 4, {careful['attacks'] - careful['stopped']} came this way",
           src + "; the careful thief's account is in the supplier's own name")


def exact_interval(k: int, n: int, level: float = 0.95) -> tuple[float, float]:
    """Clopper-Pearson interval for k successes in n, by bisection on the binomial tail (no SciPy needed)."""
    a = (1 - level) / 2

    def tail_at_least(p):          # P(X >= k)
        return sum(comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k, n + 1))

    def tail_at_most(p):           # P(X <= k)
        return sum(comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(0, k + 1))

    def solve(f, rising):
        lo, hi = 0.0, 1.0
        for _ in range(80):
            mid = (lo + hi) / 2
            if (f(mid) < a) == rising:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2
    lower = 0.0 if k == 0 else solve(tail_at_least, True)
    upper = 1.0 if k == n else solve(tail_at_most, False)
    return lower, upper


def pages() -> str:
    """The README and docs/DETAILS.md, each folded to single spaces, as the checks read them (and the tests that quote
    them): a sentence that moved from the README to DETAILS is still found."""
    return " ¶ ".join(" ".join((ROOT / path).read_text(encoding="utf-8").split()) for path in PAGES)


class Checks:
    def __init__(self) -> None:
        # the README is one page since 25 Dec: what it said besides moved, with its headings, to its long
        # form, docs/DETAILS.md, so a figure is found in either; line breaks inside a sentence do not matter
        self.flat = pages()
        self.rows: list[tuple[bool, str, str]] = []
        self.others: dict[str, str] = {}               # the demo and DETAILS, folded the same way

    def says(self, text: str, source: str) -> None:
        self.rows.append((" ".join(text.split()) in self.flat, text, source))

    def says_in(self, path: str, text: str, source: str) -> None:
        """The same figure where the demo or DETAILS says it (`path`, from the repository's root), so they cannot
        drift from the README. `text` must sit inside one string of the code: the folding keeps the quotes."""
        if path not in self.others:
            self.others[path] = " ".join((ROOT / path).read_text(encoding="utf-8").split())
        self.rows.append((" ".join(text.split()) in self.others[path], f"[{path}] {text}", source))

    def interval(self, row: str, k: int, n: int, source: str) -> None:
        """The 95 % interval in the README's row that starts with `row`: each bound must be the exact binomial
        bound, rounded to the decimals the README shows."""
        lo, hi = exact_interval(k, n)
        m = re.search(re.escape(" ".join(row.split())) + r"[^|]*\| ([\d.]+) % to ([\d.]+) % \|", self.flat)
        ok = bool(m) and all(fixed(100 * v, len(t.partition(".")[2])) == t for v, t in zip((lo, hi), m.groups()))
        shown = f"{m.group(1)} % to {m.group(2)} %" if m else "no interval found"
        self.rows.append((ok, f"{row} … {shown}", f"{source}: exact binomial interval for {k} of {n}, "
                                                  f"{100 * lo:.3f} % to {100 * hi:.3f} %"))

    def report(self) -> int:
        bad = 0
        for ok, text, source in self.rows:
            bad += not ok
            where = text[1:text.index("]")] if text.startswith("[") else " or ".join(PAGES)
            print(f"{'✅' if ok else '❌'} {text}\n     from {source}" + ("" if ok else f"\n     NOT IN {where}"))
        others = sorted({text[1:text.index("]")] for _, text, _ in self.rows if text.startswith("[")})
        if others:
            print(f"\nA line that starts with [a file] is checked in that file ({', '.join(others)}) alone.")
        print(f"\n{len(self.rows) - bad} of {len(self.rows)} numbers match {' and '.join(PAGES)}."
              + (" Differences above." if bad else ""))
        return 1 if bad else 0


def stream_size(c: Checks) -> None:
    from .scenario import generate
    sizes = [len(generate(seed).events) for chain in ROUND4_CHAINS for seed in chain]
    c.says(f"about {round(statistics.mean(sizes), -2):,.0f} events ({min(sizes):,} to {max(sizes):,})",
           f"the generator: the events of round 4's {len(sizes)} periods (payee_sentinel/scenario.py)")
    c.says_in("docs/DETAILS.md", f"{WORDS[len(sizes)]} six-week periods of about "
                                 f"{round(statistics.mean(sizes), -2):,.0f} events each (the theme asks for up to about "
                                 f"2,000)", f"the generator: the events of round 4's {len(sizes)} periods")


def meko_calls() -> dict:
    """Every call to real Meko the tapes in recordings/ keep, each counted once: the silos' tape of 27 Dec carries the
    run of 10 Dec's calls unchanged, and a datapack found in the account's listing made no call. A call is told apart
    by its time, tool, datapack, conversation and query."""
    seen: set[tuple] = set()
    runs: list[str] = []
    for path in sorted((ROOT / "recordings").rglob("*.json")):
        tape = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(tape, dict) or tape.get("engine") != "real Meko" or not tape.get("entries"):
            continue
        calls = {(x["at"], x["tool"], x.get("datapack"), x.get("conversation_id"), x.get("summary"))
                 for entry in tape["entries"] for x in entry.get("calls") or []}
        if calls - seen:
            runs.append(tape["recorded_at"][:10])
        seen |= calls
    return dict(calls=len(seen), searches=sum(call[1] in SEARCHES for call in seen), runs=len(runs),
                first=min(runs), last=max(runs))


def recorded_calls(c: Checks) -> None:
    """How many calls to real Meko are on tape, under the README's «How Meko is used» and in DETAILS' row for the use of
    Meko; and how many the demo's own run made, in the README and under MEKO_USAGE's table."""
    from datetime import date
    n = meko_calls()
    first, last = (date.fromisoformat(n[k]) for k in ("first", "last"))
    said = (f"hold {n['calls']:,} calls to real Meko, {n['searches']:,} of them searches, from {n['runs']} runs between "
            f"{first.day} {first:%b} and {last.day} {last:%b}")
    src = (f"every tape in recordings/ on real Meko, each call once ({', '.join(SEARCHES)} as searches), "
           f"recorded from {n['first']} to {n['last']}")
    c.says_in("README.md", f"The tapes in `recordings/` {said}.", src)
    c.says_in("docs/DETAILS.md", f"the tapes in `recordings/` {said}", src)
    demo = ROOT / "recordings" / "real-meko-2026-12-10-0df69c53.json"
    tools = [x["tool"] for entry in json.loads(demo.read_text(encoding="utf-8"))["entries"] for x in entry["calls"]]
    for path, verb in (("docs/MEKO_USAGE.md", "made"), ("README.md", "makes")):
        c.says_in(path, f"{verb} {len(tools)} calls to {len(set(tools))} of Meko's tools and endpoints",
                  f"every call on the tape the demo replays, recordings/{demo.name}")


def round4(c: Checks) -> None:
    from .evaluate import mean_steps
    runs = run_family_lanes()
    lanes = {"siloed": runs["silos"], "shared": runs["shared_table"], "learning2": runs["meko"]}
    src = "round 4 run again now on the offline simulator: 10 chains of four periods, seeds 501-594, best practices"
    out = {}
    for lane, chains in lanes.items():
        every = [r for chain in chains for r in chain]
        later = [r for chain in chains for r in chain[1:]]
        out[lane] = dict(
            stopped=sum(a.stopped for r in every for a in r.attacks), attacks=sum(len(r.attacks) for r in every),
            money=round(sum(r.loss for r in every)),
            frictions=statistics.mean(r.fp_holds + r.blocked_legit_changes + r.false_freezes for r in later),
            steps=mean_steps([a for r in later for a in r.attacks]))
    s, t, m = out["siloed"], out["shared"], out["learning2"]
    n = m["attacks"]
    c.says(f"| Attacks stopped before the theft | {s['stopped']} of {n} | {t['stopped']} of {n} | "
           f"**{m['stopped']} of {n}** |", src)
    c.says(f"| Money that reached the thieves | €{s['money']:,} | €{t['money']:,} | **€{m['money']:,}** |", src)
    c.says(f"suppliers frozen | **{fixed(s['frictions'], 0)}** | {fixed(t['frictions'], 1)} | "
           f"{fixed(m['frictions'], 1)} |", src + "; false positives per period, periods 2-4")
    c.says(f"| Steps before the theft, on average | {fixed(s['steps'], 2)} | {fixed(t['steps'], 2)} | "
           f"**{fixed(m['steps'], 2)}** |", src + "; steps before the theft, periods 2-4")
    # the attacks the table and Meko both stop before money moves, in periods 2-4: how much earlier Meko acts
    pairs = [(a, b) for ct, cm in zip(lanes["shared"], lanes["learning2"]) for rt, rm in zip(ct[1:], cm[1:])
             for a, b in zip(rt.attacks, rm.attacks)
             if a.stopped and b.stopped and a.stage in ("early", "at_payment") and b.stage in ("early", "at_payment")]
    lead = statistics.mean(b.steps_before - a.steps_before for a, b in pairs)
    c.says(f"On the same {len(pairs)} attacks the table and Meko both stop, Meko acts {fixed(lead, 2)} steps earlier, "
           "because it learns the patterns a person approves",
           src + "; the attacks both stop before money moves, periods 2-4")
    both = [(a, b) for ct, cm in zip(lanes["shared"], lanes["learning2"]) for rt, rm in zip(ct[1:], cm[1:])
            for a, b in zip(rt.attacks, rm.attacks) if a.stopped and b.stopped]
    gaps = [(b.hours_before_target or 0) - (a.hours_before_target or 0) for a, b in both]
    hours, median = statistics.mean(gaps), statistics.median(gaps)     # a long tail: the median is said too
    in_hours = f"(in hours: a median of {fixed(median, 0)}, a mean of {fixed(hours, 0)})"
    c.says(f"Meko stops **{m['stopped']}** and lets €{m['money']:,} through; so does a shared table, later {in_hours} "
           f"unless it also learns what a person approves (round 19); silos stop {s['stopped']} and lose "
           f"€{s['money']:,}", src)
    c.says(f"acts earlier, from what a person approved: {fixed(m['steps'], 2)} steps before the theft on average, "
           f"against {fixed(t['steps'], 2)} {in_hours}", src + "; what Meko adds over a shared table, the hours "
           f"over the {len(gaps)} attacks both stop in periods 2-4")
    c.says(f"The cost: {fixed(m['frictions'], 1)} false positives per six-week period, against "
           f"{fixed(t['frictions'], 1)} for a table and {fixed(s['frictions'], 0)} in silos.", src)
    c.interval("| 320 attacks, with best practices in every team (round 4) |", m["stopped"], n, src)
    later = [r for chain in lanes["learning2"] for r in chain[1:]]
    tens = int(Decimal(str(statistics.mean(r.payments for r in later))).quantize(Decimal("1E1"), rounding=ROUND_HALF_UP))
    c.says(f"False positives per six-week period of about {tens} payments", src + "; the payments of periods 2-4")
    families(c, by_family(runs), src + ", and the reference lane without best practices; per attack family")


def round4_families(c: Checks) -> None:
    """--quick: the attack bank as data/round4/families.json has it (scripts/round4_families.py wrote it)."""
    lanes = json.loads((ROOT / "data" / "round4" / "families.json").read_text(encoding="utf-8"))["lanes"]
    families(c, lanes, "data/round4/families.json, round 4 by attack family (scripts/round4_families.py)")


ROUND20_LANGUAGES = ("de", "es", "fr", "it", "nl", "pl", "pt")


def keywords_without_one_letter_words() -> tuple[int, int]:
    """Round 20's keyword lane run again now, offline, without one-letter words (H78's note in docs/RESULTS.md):
    scams flagged and legitimate changes flagged. As pre-registered it keeps them (data/round20/results.json)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("round6_meaning", ROOT / "scripts" / "round6_meaning.py")
    meaning = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(meaning)
    flagged = meaning.keyword_flags(20, min_len=2)
    return flagged["scam"], flagged["legitimate"]


def round20(c: Checks) -> None:
    """Recall by meaning in seven languages (round 20, on real Meko), which replaced round 7's figure on 18 Dec 2026 as
    pre-registered (docs/HYPOTHESES.md, round 20); round 7 stays in docs/RESULTS.md as history. The figure always comes
    with where it comes from (the cases, rewritten once by another model), its exact interval and keyword search's."""
    data = json.loads((ROOT / "data" / "round20" / "results.json").read_text(encoding="utf-8"))
    d, cases = data["summary"], len(data["cases"])
    total = lambda lane, label, k="flagged": sum(d[f"{lane}/{lang}/{label}"][k] for lang in ROUND20_LANGUAGES)  # noqa: E731
    hit = {e: total(e, "scam") for e in ("meko", "keywords", "exact")}
    n, n_legit = total("meko", "scam", "n"), total("meko", "legitimate", "n")
    false = {e: total(e, "legitimate") for e in ("meko", "keywords")}
    none = "none" if hit["exact"] == 0 else str(hit["exact"])
    meko_false = "no false alarm" if false["meko"] == 0 else f"{false['meko']} false alarms"
    pct = lambda v: f"{100 * v:.1f}".removesuffix(".0")  # noqa: E731
    lo, hi = exact_interval(hit["meko"], n)
    iv = f"[{pct(lo)}-{pct(hi)} %]"
    # counted by scam: the 56 versions come from 8 scams, each recognised in every language or not
    scams = {r["source"] for r in data["rows"] if r["label"] == "scam"}
    by_scam = sum(all(r["meko"]["flagged"] for r in data["rows"] if r["source"] == s) for s in scams)
    lo8, hi8 = exact_interval(by_scam, len(scams))
    per_scam = f"(by scam, {by_scam} of {len(scams)} [{pct(lo8)}-{pct(hi8)} %])"
    legit = len({r["source"] for r in data["rows"] if r["label"] != "scam"})
    # keyword search as pre-registered (one-letter words kept), then run again without them: the README gives both
    k2, k2_false = keywords_without_one_letter_words()
    kw = f"{hit['keywords']} to {k2}, with {false['keywords']} to {k2_false} false alarms"
    kw_table = f"{hit['keywords']}-{k2} ({false['keywords']}-{k2_false} false alarms)"
    iv_both = f"[{pct(lo)}-{pct(hi)} %; by scam, {pct(lo8)}-{pct(hi8)} %]"
    source = (f"{cases} invented cases in English standing for ones an analyst confirmed ({len(scams)} scams and "
              f"{legit} legitimate changes), each rewritten once by another model (gpt-oss-120b) in seven languages")
    src = ("data/round20/results.json, real Meko's verdicts of 18 Dec on the emails in seven languages; keyword "
           "search without one-letter words run again now (scripts/round6_meaning.py, offline)")
    c.says(f"| A known scam rewritten by another model in seven languages ({cases} cases: "
           f"{len(scams)} scams and {legit} legitimate changes): recognised, of {n} | — | "
           f"keyword search {kw_table}, an exact table {none} | "
           f"**{hit['meko']}** {iv_both}, {meko_false} |", src)
    c.says(f"{source}: Meko recognises **{hit['meko']} of {n}** rewrites of the scams, with {meko_false} on the "
           f"{n_legit} of legitimate changes; keyword search {kw}; an exact table of accounts, phones and names, "
           f"{none}", src)
    c.says(f"On real Meko, {hit['meko']} of {n} rewrites of known scams were recognised {iv} {per_scam}, with "
           f"{meko_false} on "
           f"{n_legit} rewrites of legitimate changes (keyword search {kw}; an exact table {none}; round 20): "
           f"{source}.", src)
    c.interval("| Known scams sent again in seven languages, on real Meko (round 20) |", hit["meko"], n, src)
    vec = json.loads((ROOT / "data" / "round20" / "vectors.json").read_text(encoding="utf-8"))["summary"]
    v_hit, v_false = (sum(vec[f"vectors/{lang}/{label}"]["flagged"] for lang in ROUND20_LANGUAGES)
                      for label in ("scam", "legitimate"))
    c.says(f"a vector table finds {v_hit}, with {v_false} false alarm{'' if v_false == 1 else 's'})",
           "data/round20/vectors.json: H79, in what Meko adds over a shared table")
    c.says(f"plain vector table comes close on rows 1 and 2 and on round 7's emails (row 1: {v_hit} of {n}, with "
           f"{v_false} false alarm{'' if v_false == 1 else 's'})",
           "data/round20/vectors.json: H79, the vector table (multilingual-e5-small) on the same emails, offline")
    # what Meko adds, in the README's own table, with how small the test is
    c.says_in("README.md", f"{WORDS[len(scams)].capitalize()} invented scams and {WORDS[legit]} honest bank changes, each "
                           f"rewritten by another model in {WORDS[len(ROUND20_LANGUAGES)]} languages (round 20, a small "
                           f"test): | | Scams recognised, of {n} | False alarms, of {n_legit} |", src)
    for row in (f"| **Meko**, the live service | **{hit['meko']}** | **{false['meko']}** |",
                f"| A plain vector table | {v_hit} | {v_false} |",
                f"| Keyword search | {hit['keywords']} to {k2} | {false['keywords']} to {k2_false} |"):
        c.says_in("README.md", row, f"{src}, and data/round20/vectors.json")
    # the same figures where the demo and DETAILS say them (each text inside one string of the code)
    k1, f1 = hit["keywords"], false["keywords"]
    for path, text in (("app.py", f"Real Meko: {hit['meko']} of {n}, {meko_false}. A vector table: {v_hit}, with {v_false}."),
                       ("app.py", f"Keyword search: {k1} to {k2}, with {f1} to {k2_false} (a small test)."),  # the first
                       # screen's box (31 Dec)
                       ("app.py", f"against {k1} to {k2} with {f1} to {k2_false} false alarms for keyword search"),
                       ("app.py", f"keyword search {kw_table}, an exact table {none}"),
                       ("app.py", f"{hit['meko']} {iv_both}, {meko_false}"),
                       ("app.py", f"keyword search finds {k1} to {k2}, with {f1} to {k2_false} "),
                       ("app.py", f"run again offline without them, it finds {k2}, with {k2_false} "),
                       ("app.py", f"(keyword search {kw}; an exact "),
                       ("docs/DETAILS.md", f"against {k1} to {k2} with {f1} to {k2_false} false alarms for keyword "
                                           f"search"),
                       ("docs/DETAILS.md", f"keyword search (a full-text table) {kw} ({k1} and {f1} as "
                                           f"pre-registered"),
                       ("docs/DETAILS.md", f"{k2} and {k2_false} without them")):
        c.says_in(path, text, src)


def rounds15_16(c: Checks) -> None:
    """The paragraph above the scoreboard: the same verdicts in euros (round 16) and a plain vector table (round 15)."""
    lanes = json.loads((ROOT / "data" / "round16" / "test.json").read_text(encoding="utf-8"))["lanes"]
    table, meko, vectors = lanes["shared_table"], lanes["meko_hosted"], lanes["vectors"]
    c.says(f"a shared table lets **€{table['money']:,.0f}** through and Meko **€{meko['money']:,.0f}**, at the same "
           f"friction ({fixed(table['frictions_per_period'], 2)} and {fixed(meko['frictions_per_period'], 2)} per "
           f"period; round 16)", "data/round16/test.json: 600 careful attacks in German and Spanish, periods 2-4 of "
                                 "25 chains, with hosted Meko's verdicts of round 7")
    same = round(abs(table["frictions_per_period"] - meko["frictions_per_period"]), 2) <= 0.01
    c.says(f"Against a crew that keeps retelling known scams, a shared table let €{table['money']:,.0f} through in "
           f"{meko['periods']} periods and Meko €{meko['money']:,.0f}, "
           f"{'at the same friction' if same else 'at a different friction'} (round 16, on our simulator with real "
           f"Meko's verdicts; a vector table €{vectors['money']:,.0f}"
           f"{' too' if vectors['money'] == meko['money'] else ''}).",
           "data/round16/test.json, in the README under the 56 of 56: the shared table, Meko with round 7's "
           "verdicts and the vector table")
    d = json.loads((ROOT / "data" / "round15" / "results.json").read_text(encoding="utf-8"))["summary"]
    other = ("de", "es")
    hit = sum(d[f"vectors/{lang}/scam"]["flagged"] for lang in other)
    n = sum(d[f"vectors/{lang}/scam"]["n"] for lang in other)
    false = sum(d[f"vectors/{lang}/legitimate"]["flagged"] for lang in other)
    r7 = json.loads((ROOT / "data" / "round7" / "results.json").read_text(encoding="utf-8"))
    r7 = r7.get("summary", r7)
    meko_hit = sum(r7[f"meko/{lang}/scam"]["flagged"] for lang in other)
    meko_false = sum(r7[f"meko/{lang}/legitimate"]["flagged"] for lang in other)
    near = ("came within one email of Meko" if abs(meko_hit - hit) <= 1 and abs(meko_false - false) <= 1
            else "did not come within one email of Meko")
    let_through = "also let nothing through" if vectors["money"] == 0 else f"let €{vectors['money']:,.0f} through"
    c.says(f"On round 7's emails, a plain vector table {near}: {hit} of {n} scams, with {false} false "
           f"alarm{'' if false == 1 else 's'} (round 15); in round 16 it {let_through}.",
           "data/round15/results.json (the vector table on round 7's German and Spanish emails), "
           "data/round7/results.json (real Meko on the same emails) and data/round16/test.json")


def round8(c: Checks) -> None:
    from .evaluate import round8 as run8
    signed = run8(ROUND8_CHAINS)["signed"]
    forged, acted = signed["forged_written"], signed["forged_read"]     # written by the crew; read by the members
    src = "round 8 run again now on the offline simulator (seeds 601-693, `signed`)"
    c.says(f"**{acted} of {forged}** forged records are acted on", src)
    c.interval("| A consortium member's Meko key is stolen and used to forge records (round 8) |", acted, forged, src)


def round17(c: Checks) -> None:
    h = json.loads((ROOT / "data" / "round17" / "test.json").read_text(encoding="utf-8"))["summary"]["H58"]
    lo, hi = h["interval"]
    # H58 counts the learner's attempts in periods 2-4 only (`LATER` in scripts/round17.py), as RESULTS says
    c.says(f"on the {h['attempts']:,} attempts in periods 2-4 that both stop before any money moves, Meko acts "
           f"**{fixed(h['lead_steps'], 2)} steps** ({fixed(h['lead_hours'], 0)} hours) earlier than a table that does "
           f"not learn (one that learns what a person approves was not run against this crew) | {fixed(lo, 2)} to "
           f"{fixed(hi, 2)} steps |",
           "data/round17/test.json (H58, periods 2-4; the bootstrap over the ten chains ran with the round, ~25 min)")


def round13(c: Checks) -> None:
    from .agents import LOOKBACK
    r = json.loads((ROOT / "data" / "round13" / "round4.json").read_text(encoding="utf-8"))["rows"]["meko_local"]
    c.says(f"round 13 ran it again on Meko local, with the same {r['stopped']} stopped",
           "data/round13/round4.json, Meko's lane of round 4 on Meko local (Meko's own engine)")
    # the scoreboard's footer gives that run's figures, so that Meko's column does not read as the simulator's alone,
    # and so do DETAILS and the demo
    local = json.loads((ROOT / "data" / "round13" / "round4.json").read_text(encoding="utf-8"))
    m, sim, calls = local["rows"]["meko_local"], local["rows"]["simulator"], local["calls_by_tool"]
    same = all(m[k] == sim[k] for k in ("attacks", "stopped", "money"))
    fp, fp_sim = (f"{x['frictions_per_period_2_4']:.2f}" for x in (m, sim))
    src = "data/round13/round4.json, Meko's lane of round 4's forty periods on Meko local (H42-H44), and its calls"
    c.says(f"Meko's column then ran all {WORDS[sum(len(chain) for chain in ROUND4_CHAINS)]} periods again on Meko's own "
           f"open-source engine, on the author's laptop ([Meko local](https://github.com/yugabyte/meko) "
           f"{local['engine'].split()[2]}; {sum(calls.values()):,} calls, {calls['memory_search']:,} of them searches): "
           f"{'the same ' if same else ''}{m['stopped']} of {m['attacks']} and {euros(m['money'])}, and {fp} false "
           f"positives a period", src)
    c.says_in("docs/DETAILS.md", f"{fp} false positives a period, against {fp_sim} on the simulator (round 13;", src)
    c.says_in("app.py", f"{'the same ' if same else ''}{m['stopped']} and {euros(m['money'])}, and {fp} false positives",
              src)
    # the README says it attack by attack: `differences` compares when each one was stopped and the money it took
    # (scripts/round13.py), and lists the attack (`case`) if either changes; and what the silos' agents remember
    moved = [d for d in local["differences"] if "case" in d]
    c.says_in("README.md", f"{'each' if not moved else 'not each'} of the {m['attacks']} attacks ended the same way "
                           f"({sum(calls.values()):,} calls, round 13)", src)
    c.says_in("README.md", f"the agents in silos remember their own clues for the same {LOOKBACK.days} days",
              "payee_sentinel/agents.py, LOOKBACK: the window every agent reads, in silos and sharing")
    first, again = (json.loads((ROOT / "data" / "round13" / f).read_text(encoding="utf-8"))
                    for f in ("cloud_501.json", "cloud_501_account2.json"))
    r, sim = again["rows"]["meko_cloud"], again["rows"]["simulator"]
    every = all(again["verdicts"][h]["holds"] for h in ("H74", "H75")) and not any(again["differences"].values()) \
        and all(r[k] == sim[k] for k in ("stopped", "money", "frictions", "patterns_approved", "lookalikes_approved"))
    second = json.loads((ROOT / "data" / "round13" / "cloud_502_after_501_account2.json").read_text(encoding="utf-8"))
    r2, sim2, steps2 = second["rows"]["meko_cloud"], second["rows"]["simulator"], second["steps"]
    same = all(second["verdicts"][h]["holds"] for h in ("H104", "H105", "H106", "H107")) \
        and not any(second["differences"].values()) and steps2["meko_cloud"] == steps2["simulator"] \
        and all(r2[k] == sim2[k] for k in ("stopped", "money", "frictions", "patterns_approved", "lookalikes_approved"))
    third = json.loads((ROOT / "data" / "round13" / "cloud_511_account1.json").read_text(encoding="utf-8"))
    r3, sim3, steps3 = third["rows"]["meko_cloud"], third["rows"]["simulator"], third["steps"]
    world = all(third["verdicts"][h]["holds"] for h in ("H108", "H109", "H110", "H111")) \
        and not any(third["differences"].values()) and steps3["meko_cloud"] == steps3["simulator"] \
        and all(r3[k] == sim3[k] for k in ("stopped", "money", "frictions", "patterns_approved", "lookalikes_approved"))
    # the three periods, attack by attack: stopped early, as on our simulator (the submission text says it the same way)
    rows = (r, r2, r3)
    early = [sum(x["stopped"] and x["stage"] == "early" for x in row["cases"]) for row in rows]
    each = (f"{early[0]} of {r['attacks']}" if len(set(early)) == 1 and len({row["attacks"] for row in rows}) == 1
            else ", ".join(f"{e} of {row['attacks']}" for e, row in zip(early, rows)))
    alike = every and same and world
    src = ("data/round13/cloud_501_account2.json, cloud_502_after_501_account2.json and cloud_511_account1.json, "
           "periods 1 and 2 of round 4's first chain and period 1 of its second (seeds 501, 502 and 511) on Meko "
           "Cloud, recorded on 17, 21 and 23 Dec")
    c.says(f"three periods also ran on Meko Cloud and "
           f"{'gave the simulator' + chr(39) + 's result attack by attack' if alike else 'differed from the simulator'}, "
           f"{each} stopped early in each", src)
    # DETAILS, under the scoreboard: the three periods on Meko Cloud together; and in one line in the README
    def span(values: list) -> str:
        lo, hi = min(values), max(values)
        return str(lo) if lo == hi else f"{lo} or {hi}" if hi - lo == 1 else f"{lo} to {hi}"
    accounts = {d["account"] for d in (again, second, third)}
    none = not (first["rows"]["meko_cloud"]["patterns_approved"] or first["rows"]["meko_cloud"]["lookalikes_approved"])
    c.says(f"**It runs for real on Meko Cloud.** {WORDS[len(rows)].capitalize()} of the measurement's "
           f"{WORDS[sum(len(chain) for chain in ROUND4_CHAINS)]} six-week periods ran on Meko Cloud, on "
           f"{WORDS[len(accounts)]} Meko accounts (both the author's), and each "
           f"{'gave our simulator' + chr(39) + 's result attack by attack' if alike else 'differed from our simulator'}"
           f": {sum(early)} of {sum(row['attacks'] for row in rows)} attacks stopped before the payment run, "
           f"{euros(sum(row['money'] for row in rows))} lost, {span([row['frictions'] for row in rows])} false "
           f"positives, and {span([row['patterns_approved'] for row in rows])} attack patterns learned from what a "
           f"person approved (round 13; an earlier run of the first period, on 16 Dec, learned "
           f"{'none' if none else 'some'}).",
           f"{src}; the earlier run of the first period, data/round13/cloud_501.json, recorded on 16 Dec")
    periods = sum(len(chain) for chain in ROUND4_CHAINS)
    c.says_in("README.md", f"{WORDS[len(rows)]} of the {WORDS[periods]} periods {'did too' if alike else 'did not'}: "
                           f"{sum(early)} of {sum(row['attacks'] for row in rows)} stopped, "
                           f"{euros(sum(row['money'] for row in rows))} lost", src)
    c.says_in("app.py", f"On Meko Cloud itself, {sum(early)} of {sum(row['attacks'] for row in rows)} attacks were "
                        "stopped.", src)                                               # the first screen's box (31 Dec)
    c.says(f"Three periods also ran on Meko Cloud, {each} attacks stopped early in each"
           f"{', every one as on our simulator' if alike else ''}", src)
    c.says(f"The first: {euros(r['money'])} lost, {r['frictions']} false positives and {r['patterns_approved']} "
           "patterns learned, once one read stopped relying on Meko's ranking",
           "data/round13/cloud_501_account2.json, one period of round 4 (seed 501) on Meko Cloud, recorded on 17 Dec")
    c.says(f"starting from what the first one approved: {euros(r2['money'])} lost, {r2['frictions']} false positives, "
           f"{r2['patterns_approved']} patterns learned and {steps2['meko_cloud']['mean']:.2f} steps before the theft",
           "data/round13/cloud_502_after_501_account2.json, the next period of round 4 (seed 502) on Meko Cloud, "
           "recorded on 21 Dec")
    c.says(f"The third ran on 23 Dec on the first account, the first period of another chain: {euros(r3['money'])} "
           f"lost, {r3['frictions']} false positives, {r3['patterns_approved']} patterns learned and "
           f"{steps3['meko_cloud']['mean']:.2f} steps before the theft",
           "data/round13/cloud_511_account1.json, the first period of round 4's second chain (seed 511) on Meko Cloud, "
           "recorded on 23 Dec")
    c.says(f"(the first run, on 16 Dec, learned {'none' if none else 'some'}:",
           "data/round13/cloud_501.json, the same period on Meko Cloud on 16 Dec, recorded")
    # the other lanes in the same three worlds, on the simulator (H119-H122), in the limits
    lanes = json.loads((ROOT / "data" / "round13" / "cloud_worlds_lanes.json").read_text(encoding="utf-8"))
    t = lanes["totals"]
    silos, table, meko = t["silos"], t["shared_table"], t["meko"]
    alike = all(lanes["meko_as_on_meko_cloud"].values()) and meko["early"] == sum(early)
    stop = (f"also stop all {silos['attacks']}" if silos["early"] == table["early"] == silos["attacks"]
            else f"stop {silos['early']} and {table['early']} of the {silos['attacks']} before the payment run")
    c.says(f"In the {WORDS[len(rows)]} worlds on Meko Cloud, our simulator's silos and shared table, with the same "
           f"name checks and "
           f"call-backs, {stop}" + ("" if alike else " (and Meko's lane differs from Meko Cloud)"),
           "data/round13/cloud_worlds_lanes.json, seeds 501, 502 and 511 on the simulator with round 4's best practices "
           "in every lane (H119-H122); Meko's lane there as recorded on Meko Cloud")


def round18(c: Checks) -> None:
    h = json.loads((ROOT / "data" / "round18" / "test_s50.json").read_text(encoding="utf-8"))["summary"]["H59"]
    table, meko = h["table"], h["meko"]
    assert table["loss"] == meko["loss"]
    c.says(f"and Meko then let that crew out €{table['loss']:,.0f} instead of €{table['round17']:,.0f} per replicate",
           "data/round18/test_s50.json (H59), the table's and Meko's lanes")


def round19(c: Checks) -> None:
    s = json.loads((ROOT / "data" / "round19" / "test.json").read_text(encoding="utf-8"))["summary"]
    lead, diffs = s["leads"]["meko_over_learning_table"], s["E20"]["differences"]["attacks"]
    assert all(h["holds"] for h in s["hypotheses"].values()) and all(all(v.values()) for v in s["round4_again"].values())
    other = lead["attacks"] - lead["same_step"]
    assert other == len(diffs) == 1 and diffs[0]["table"]["steps"] - diffs[0]["meko"]["steps"] == 1
    c.says(f"acts at the same step on {lead['same_step']} of these {lead['attacks']} attacks and one step earlier on "
           "the other", "data/round19/test.json, the learning table against Meko on the attacks both stop before "
                        "money moves, periods 2-4")


def demo(c: Checks) -> None:
    from .context.replay import Replayer, demo_recording
    from .ledger import SqliteLedger
    from .reader import ReplayReader
    from .story import CHAPTERS, Story
    path = demo_recording()             # since 27 Dec, the run of 10 Dec with the silos recorded on real Meko too
    replay = Replayer(path)
    story = Story(lambda: replay, run_id=replay.run_id, make_ledger=SqliteLedger,
                  reader=ReplayReader.from_recording(path))
    for ch in CHAPTERS:
        story.advance()
        if ch.key == "audit":
            story.promote("V001")
    lost = story.summary()
    src = f"{path.relative_to(ROOT).as_posix()}, the run on real Meko the demo opens on, replayed call by call"
    c.says(f"send **€{lost['siloed']['lost']:,.0f}** to the thieves; the same agents sharing memory in Meko send "
           f"**€{lost['learning2']['lost']:,.0f}**", src)
    # week 3's hours, where «What the demo shows» says them, and the README's table of the story
    net = story.network()
    hours = round((net["asked"] - net["consortium"]).total_seconds() / 3600)
    c.says(f"it freezes that supplier **{hours} hours before**", f"{src}: week 3, from the consortium's freeze to the ask")
    c.says_in("README.md", f"| **Money sent to the thieves** | **€{lost['siloed']['lost']:,.0f}** | "
                           f"**€{lost['learning2']['lost']:,.0f}** |", src)
    c.rows.append((net["consortium"] < net["asked"] < net["alone"] and " ".join(
        f"| That company, alone, stops it once the request arrives | Frozen {hours} hours before the request, by what the "
        f"first company shared |".split()) in c.flat,
        f"That company, alone, stops it once the request arrives | Frozen {hours} hours before the request",
        f"{src}: week 3, the freeze ({net['consortium']:%a %H:%M}), the ask ({net['asked']:%a %H:%M}) and the company on "
        f"its own ({net['alone']:%a %H:%M})"))
    days = [f"{int(d[8:10])} Dec" for d in (replay.meko_lane_recorded_at, replay.recorded_at) if d[5:7] == "12"]
    c.rows.append((story.silos_on_meko and len(days) == 2 and
                   f"Weeks 1 to 3 ran on real Meko on both sides (sharing on {days[0]}, silos on {days[-1]})" in c.flat,
                   f"Weeks 1 to 3 ran on real Meko on both sides (sharing on {', silos on '.join(days)})", src))
    # Meko's own count in each context_search answer (`token_savings`), in both companies' accounts, as the demo's
    # tab «What Meko recorded» adds it up
    lane, weller = story.lanes["learning2"], story.act.get("consortium")
    stores = [lane.store] + ([weller.store] if weller is not None and story.week3_on_meko
                             and weller.store is not lane.store else [])
    counts = [s["token_savings"] for st in stores for s in st.context_searches if s["token_savings"]]
    counted = sum(t.get("total_tokens") or 0 for t in counts)
    sent = sum((t.get(b) or {}).get("tokens_sent") or 0 for t in counts for b in ("memory", "knowledge_base"))
    c.says(f"the agents' {len(counts)} context searches got back {sent:,} of the {counted:,} tokens Meko estimated, "
           f"{fixed(100 * (1 - sent / counted), 0)} % fewer",
           f"{path.relative_to(ROOT).as_posix()}, Meko's `token_savings` in each context_search answer on the tape")


def mcp_tool(c: Checks) -> None:
    """The MCP tool's answer on the recording the demo replays, against walkthrough 3 in docs/TRACES.md: the same
    decision and risk, from the same memories (by their ids), and the siloed lane's answer."""
    from .bank_check import check_bank_change, recording_world
    from .story import CREW
    traces = (ROOT / "docs" / "TRACES.md").read_text(encoding="utf-8")
    walk = traces[traces.index("## 3."):traces.index("## 4.")]
    world = recording_world()
    ask = dict(as_of="2026-11-17T16:40", callback="confirmed", callback_number=CREW["V001"]["phone"])
    shared = check_bank_change(world, "V001", CREW["V001"]["iban"], **ask)
    silos = check_bank_change(world, "V001", CREW["V001"]["iban"], view="siloed", **ask)
    same = ({m[:8] for m in shared["memories"]} == set(re.findall(r"\| `([0-9a-f]{8})` \|", walk))
            and f"risk {shared['bank_change']['risk']}, decision trace `bd17ce0b`" in walk)
    c.says(f"it answers **{shared['decision']}**, risk {shared['bank_change']['risk']}, from the "
           f"{'same ' if same else ''}{len(shared['memories'])} memories as the demo's decision trace `bd17ce0b`; "
           f"agents in silos answer **{silos['decision']}**, risk {silos['bank_change']['risk']}",
           "payee_sentinel/bank_check.py on the recording the demo replays, against walkthrough 3 in docs/TRACES.md")


def series(c: Checks) -> None:
    from .story import learning_series_report
    path = ROOT / "recordings" / "series" / "real-meko-2026-12-15-9885dffb.json"
    rows, s = learning_series_report(path)
    by = {r["request"].split()[0]: r for r in rows}
    up = sum(r.change is not None and r.change > 0 for r in s.replays)
    c.says(f"the two on the crew's accounts went from {by['Nordwind']['asked']} ({fixed(by['Nordwind']['best_asked'], 2)}) "
           f"and {by['Bergmann']['asked']} ({fixed(by['Bergmann']['best_asked'], 2)}) when asked to "
           f"{by['Nordwind']['at_the_end']} ({fixed(by['Nordwind']['best_at_the_end'], 2)})",
           f"{path.relative_to(ROOT).as_posix()}, Meko's search log and its replays on the tape")
    c.says(f"the one on Van Dijk Elektro's real new account stayed {by['Van']['at_the_end']} "
           f"({fixed(by['Van']['best_at_the_end'], 2)})", "the same tape")
    c.says(f"from when each was asked, {up} of {len(s.replays)} went up (best match {fixed(s.mean('before'), 2)} → "
           f"{fixed(s.mean('after'), 2)} on average)", "the same tape, through payee_sentinel/learning_series.py")


def careful_week(c: Checks) -> None:
    """Round 21's week on real Meko, replayed call by call with no key and no model: what each team sends the thief."""
    from .context.replay import Replayer
    from .ledger import SqliteLedger
    from .story import Story
    path = ROOT / "recordings" / "careful" / "real-meko-2026-12-18-e47b5bb2.json"
    replay = Replayer(path)
    story = Story(lambda: replay, run_id=replay.run_id, make_ledger=SqliteLedger)
    while story.next_chapter is not None:
        story.advance()
    lost = story.summary()
    c.says(f"Agents in silos pay the thief **€{lost['siloed']['lost']:,.0f}**; sharing memory in Meko pays "
           f"**€{lost['learning2']['lost']:,.0f}**",
           f"{path.relative_to(ROOT).as_posix()}, round 21's week on real Meko, replayed call by call")
    c.says_in("README.md", f"| **€{lost['siloed']['lost']:,.0f}** sent to the thief | "
              f"**€{lost['learning2']['lost']:,.0f}**: the payment is held |", f"{path.relative_to(ROOT).as_posix()}")
    c.says_in("app.py", f'"Agents in silos", "€{lost['siloed']['lost']:,.0f}", "paid to the thief on Thursday"), '
              f'("Sharing memory in Meko", "€{lost['learning2']['lost']:,.0f}", "the payment is held for a person")',
              f"{path.relative_to(ROOT).as_posix()} («Measured results», and that week's first screen)")
    c.says_in("app.py", f"a careful thief still gets €{lost['siloed']['lost']:,.0f} from agents in silos",
              f"{path.relative_to(ROOT).as_posix()} (the line that opens)")
    second_company(c)
    log = json.loads((ROOT / "data" / "round24" / "results.json").read_text(encoding="utf-8"))["part_a"]["round4"][
        "silos_change_log"]
    c.says_in("README.md", f"With a change log too, the silos stop {log['stopped']} and lose €{log['money']:,.0f} (round 24)",
              "data/round24/results.json, part A")


def second_company(c: Checks) -> None:
    """Round 28's run on Meko local, replayed call by call with no key: what the second company sends the same thief."""
    from .context.replay import Replayer
    from .ledger import SqliteLedger
    from .story import Story
    path = ROOT / "recordings" / "second" / "meko-local-2026-12-31-4b9bca3e.json"
    replay = Replayer(path)
    story = Story(lambda: replay, run_id=replay.run_id, make_ledger=SqliteLedger)
    while story.next_chapter is not None:
        story.advance()
    alone, sharing = (f"€{story.act[team].lost():,.0f}" for team in ("alone", "consortium"))
    source = f"{path.relative_to(ROOT).as_posix()}, round 28's run on Meko local, replayed call by call"
    c.says_in("README.md", f"| That company, alone, sends him **{alone}** | **{sharing}**: his new-supplier form is blocked", source)
    c.says_in("docs/DETAILS.md", f"nothing to compare him with and sends him **{alone}**; sharing Meko with the first, "
              f"which confirmed his account, it blocks the form and sends **{sharing}**", source)
    c.says_in("app.py", f'("Then, a second company", "{alone} → {sharing}"', source + " (the careful week's first screen)")


def tokens(c: Checks) -> None:
    """What gpt-oss-120b on Groq read to explain the demo's five stops, with the trace and with raw records, as Groq
    billed it (docs/TOKENS.md, run once on 23 Dec 2026 as pre-registered: docs/HYPOTHESES.md, H112-H114 and E32), and
    the same traces written from Meko Cloud's answers (run once the same day: H115-H118 and E33)."""
    m = json.loads((ROOT / "data" / "tokens" / "groq.json").read_text(encoding="utf-8"))
    s, sc = m["sums"], m["scale"]
    c.says(f"explaining the demo's five stops, gpt-oss-120b read **{s['meko']:,} tokens** from the decisions' traces, "
           f"the form the demo gives a model with Meko, against {s['vendor']:,} from each supplier's raw records and "
           f"{s['all']:,} from all records",
           "data/tokens/groq.json, the input tokens Groq billed, summed over the stops")
    k = json.loads((ROOT / "data" / "tokens" / "meko_cloud.json").read_text(encoding="utf-8"))
    v, rows = k["verdicts"], k["rows"]
    held = all(v[h] is True for h in ("H115", "H116", "H117", "H118")) and len(rows) == 5 and all(
        r["every_memory_returned"] and r["same_as_simulator"] for r in rows)
    meko = (f"so on {' '.join(k['when'].split()[:2])} the five stops ran again on Meko Cloud, as pre-registered "
            f"(H115-H118): each memory search gave back every memory of its run, {sum(r['returned'] for r in rows)} in "
            f"all, the agent kept the same {sum(r['kept'] for r in rows)} signals, and Groq billed "
            f"**{v['sums']['meko']:,} tokens** for the traces from Meko")
    c.rows.append((held and " ".join(meko.split()) in c.flat, meko,
                   f"data/tokens/meko_cloud.json: the run on Meko Cloud's second account ({k['when']}), H115-H118 "
                   "held; the input tokens Groq billed for the five traces, summed"))
    cost = {k: sum(r.get("cost", 0) for r in m["runs"] if r["condition"] == k) for k in ("meko", "vendor")}
    same = "so in dollars the traces cost as much as the supplier's records"
    c.rows.append((abs(cost["meko"] - cost["vendor"]) <= 0.05 * cost["vendor"] and same in c.flat, same,
                   f"data/tokens/groq.json: ${cost['meko']:.5f} and ${cost['vendor']:.5f} at Groq's list price, "
                   f"within 5 % of each other"))
    minute = int(m["limits"]["x-ratelimit-limit-tokens"])
    big = (f"With {sc['vendors']} suppliers, as in the measured worlds, {sc['days']} days of a company's records are "
           f"{sc['text_tokens']:,} tokens of text, more than the free key carries in a minute")
    c.rows.append((sc["text_tokens"] > minute and big in c.flat, big,
                   f"data/tokens/groq.json: the tokenizer's count of seed {sc['seed']}'s records, against the key's "
                   f"{minute:,} tokens a minute as Groq reported it"))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--quick", action="store_true", help="skip the reruns of rounds 4 and 8 (data/ and recordings/ only)")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    c = Checks()
    steps = [stream_size, round4_families, round20, rounds15_16, round13, round17, round18, round19, demo,
             careful_week, mcp_tool, series, tokens, recorded_calls]
    if not args.quick:
        steps = [stream_size, round4, round20, rounds15_16, round8, round13, round17, round18, round19, demo,
                 careful_week, mcp_tool, series, tokens, recorded_calls]
    for step in steps:
        step(c)
    return c.report()


if __name__ == "__main__":
    sys.exit(main())

"""Every headline number of the README, checked against what produces it, with no key and no network:

    python -m payee_sentinel.verify            # about a minute: reruns rounds 4 and 8 on the offline simulator
    python -m payee_sentinel.verify --quick    # reads only data/ and recordings/, in a few seconds

Each line gives what the README says, where this check took it from, and ✅ or ❌. Theme 03's scoreboard (round 4) and
round 8 are run again from scratch on the offline simulator, with the commands `docs/RESULTS.md` gives; the size of
each period's event stream comes from the generator; the rounds on real Meko and the long ones come from what they
wrote (`data/`, `recordings/`), and their 95 % intervals are recomputed here; the demo's run is replayed from its
recording, call by call, with no key. It exits with 1 if any number differs.
"""
from __future__ import annotations

import argparse
from decimal import ROUND_HALF_UP, Decimal
import json
from math import comb
import re
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
ROUND4_CHAINS = [[500 + 10 * k + i for i in range(1, 5)] for k in range(10)]
ROUND8_CHAINS = [[600 + 10 * k + i for i in range(1, 4)] for k in range(10)]


def fixed(x: float, places: int) -> str:
    """Rounded half up, as the README writes it (Python's round() would give 1.45 for 1.455)."""
    return str(Decimal(str(x)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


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


class Checks:
    def __init__(self) -> None:
        self.readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.flat = " ".join(self.readme.split())      # line breaks inside a sentence do not matter
        self.rows: list[tuple[bool, str, str]] = []

    def says(self, text: str, source: str) -> None:
        self.rows.append((" ".join(text.split()) in self.flat, text, source))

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
            print(f"{'✅' if ok else '❌'} {text}\n     from {source}" + ("" if ok else "\n     NOT IN README.md"))
        print(f"\n{len(self.rows) - bad} of {len(self.rows)} numbers match README.md." + (" Differences above." if bad
                                                                                           else ""))
        return 1 if bad else 0


def stream_size(c: Checks) -> None:
    from .scenario import generate
    sizes = [len(generate(seed).events) for chain in ROUND4_CHAINS for seed in chain]
    c.says(f"about {round(statistics.mean(sizes), -2):,.0f} events ({min(sizes):,} to {max(sizes):,})",
           f"the generator: the events of round 4's {len(sizes)} periods (payee_sentinel/scenario.py)")


def round4(c: Checks) -> None:
    from .evaluate import mean_steps, run_chain
    lanes = {lane: [run_chain(chain, lane, True, 0.7) for chain in ROUND4_CHAINS]
             for lane in ("siloed", "shared", "learning2")}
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
    c.says(f"on average | {fixed(s['steps'], 2)} | {fixed(t['steps'], 2)} | **{fixed(m['steps'], 2)}** |",
           src + "; steps before the theft, periods 2-4")
    # the attacks the table and Meko both stop before money moves, in periods 2-4: how much earlier Meko acts
    pairs = [(a, b) for ct, cm in zip(lanes["shared"], lanes["learning2"]) for rt, rm in zip(ct[1:], cm[1:])
             for a, b in zip(rt.attacks, rm.attacks)
             if a.stopped and b.stopped and a.stage in ("early", "at_payment") and b.stage in ("early", "at_payment")]
    lead = statistics.mean(b.steps_before - a.steps_before for a, b in pairs)
    c.says(f"On the same {len(pairs)} attacks the table and Meko both stop, Meko acts {fixed(lead, 2)} steps earlier.",
           src + "; the attacks both stop before money moves, periods 2-4")
    both = [(a, b) for ct, cm in zip(lanes["shared"], lanes["learning2"]) for rt, rm in zip(ct[1:], cm[1:])
            for a, b in zip(rt.attacks, rm.attacks) if a.stopped and b.stopped]
    hours = statistics.mean((b.hours_before_target or 0) - (a.hours_before_target or 0) for a, b in both)
    c.says(f"Meko stops **{m['stopped']}** and lets €{m['money']:,} through; a shared table does the same, but about "
           f"{fixed(hours, 0)} hours later; silos stop {s['stopped']} and lose €{s['money']:,}", src)
    c.interval("| 320 attacks, with best practices in every team (round 4) |", m["stopped"], n, src)


def round7(c: Checks) -> None:
    d = json.loads((ROOT / "data" / "round7" / "results.json").read_text(encoding="utf-8"))["summary"]
    other = ("de", "es")
    hit = {e: sum(d[f"{e}/{lang}/scam"]["flagged"] for lang in other) for e in ("meko", "keywords", "exact")}
    n = sum(d[f"meko/{lang}/scam"]["n"] for lang in other)
    false = sum(d[f"meko/{lang}/legitimate"]["flagged"] for lang in other)
    none = "none" if hit["exact"] == 0 else str(hit["exact"])
    src = "data/round7/results.json, real Meko's verdicts of 1 Dec on the German and Spanish emails"
    c.says(f"Meko recognises **{hit['meko']} of {n}** from cases confirmed in English, with "
           f"{'no false alarm' if false == 0 else f'{false} false alarms'}; keyword search {hit['keywords']}; an exact "
           f"table of accounts, phones and names, {none}", src)
    c.says(f"On real Meko, {hit['meko']} of {n} German and Spanish rewrites of scams confirmed in English were "
           f"recognised, with {'no false alarm' if false == 0 else f'{false} false alarms'} (keyword search "
           f"{hit['keywords']}, an exact table {none}; round 7)", src)
    c.interval("| Known scams sent again in German or Spanish, on real Meko (rounds 6-7) |", hit["meko"], n, src)


def rounds15_16(c: Checks) -> None:
    """The paragraph above the scoreboard: the same verdicts in euros (round 16) and a plain vector table (round 15)."""
    lanes = json.loads((ROOT / "data" / "round16" / "test.json").read_text(encoding="utf-8"))["lanes"]
    table, meko, vectors = lanes["shared_table"], lanes["meko_hosted"], lanes["vectors"]
    c.says(f"a shared table lets **€{table['money']:,.0f}** through and Meko **€{meko['money']:,.0f}**, at the same "
           f"friction ({fixed(table['frictions_per_period'], 2)} and {fixed(meko['frictions_per_period'], 2)} per "
           f"period; round 16)", "data/round16/test.json: 600 careful attacks in German and Spanish, periods 2-4 of "
                                 "25 chains, with hosted Meko's verdicts of round 7")
    d = json.loads((ROOT / "data" / "round15" / "results.json").read_text(encoding="utf-8"))["summary"]
    other = ("de", "es")
    hit = sum(d[f"vectors/{lang}/scam"]["flagged"] for lang in other)
    n = sum(d[f"vectors/{lang}/scam"]["n"] for lang in other)
    false = sum(d[f"vectors/{lang}/legitimate"]["flagged"] for lang in other)
    let_through = "nothing let through" if vectors["money"] == 0 else f"€{vectors['money']:,.0f} let through"
    c.says(f"A plain vector table comes close: {hit} of {n}, with {false} false alarm{'' if false == 1 else 's'} "
           f"(round 15), and {let_through} at "
           f"{fixed(vectors['frictions_per_period'] - meko['frictions_per_period'], 1)} more frictions per period",
           "data/round15/results.json (the vector table on round 7's emails) and data/round16/test.json")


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
    c.says(f"on the {h['attempts']:,} attempts both stop before any money moves, Meko acts **{fixed(h['lead_steps'], 2)} "
           f"steps** ({fixed(h['lead_hours'], 0)} hours) earlier | {fixed(lo, 2)} to {fixed(hi, 2)} steps |",
           "data/round17/test.json (H58; the bootstrap over the ten chains was run with the round, ~25 min)")


def round13(c: Checks) -> None:
    r = json.loads((ROOT / "data" / "round13" / "round4.json").read_text(encoding="utf-8"))["rows"]["meko_local"]
    c.says(f"round 13 ran it again on Meko local, with the same {r['stopped']} stopped",
           "data/round13/round4.json, Meko's lane of round 4 on Meko local (Meko's own engine)")


def round18(c: Checks) -> None:
    h = json.loads((ROOT / "data" / "round18" / "test_s50.json").read_text(encoding="utf-8"))["summary"]["H59"]
    table, meko = h["table"], h["meko"]
    assert table["loss"] == meko["loss"]
    c.says(f"and Meko then let that crew out €{table['loss']:,.0f} instead of €{table['round17']:,.0f} per replicate",
           "data/round18/test_s50.json (H59), the table's and Meko's lanes")


def demo(c: Checks) -> None:
    from .context.replay import Replayer, latest_recording
    from .ledger import SqliteLedger
    from .reader import ReplayReader
    from .story import CHAPTERS, Story
    path = latest_recording()
    replay = Replayer(path)
    story = Story(lambda: replay, run_id=replay.run_id, make_ledger=SqliteLedger,
                  reader=ReplayReader.from_recording(path))
    for ch in CHAPTERS:
        story.advance()
        if ch.key == "audit":
            story.promote("V001")
    lost = story.summary()
    c.says(f"send **€{lost['siloed']['lost']:,.0f}** to the thieves; the same agents sharing memory in Meko send "
           f"**€{lost['learning2']['lost']:,.0f}**",
           f"{path.relative_to(ROOT).as_posix()}, the run on real Meko the demo opens on, replayed call by call")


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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--quick", action="store_true", help="skip the reruns of rounds 4 and 8 (data/ and recordings/ only)")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    c = Checks()
    steps = [stream_size, round7, rounds15_16, round13, round17, round18, demo, series]
    if not args.quick:
        steps = [stream_size, round4, round7, rounds15_16, round8, round13, round17, round18, demo, series]
    for step in steps:
        step(c)
    return c.report()


if __name__ == "__main__":
    sys.exit(main())

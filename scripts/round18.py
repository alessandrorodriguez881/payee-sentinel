"""Round 18: the fix round 17 points to, on the same attempts (docs/HYPOTHESES.md, round 18, written before this code).

In round 17 the insider got money out of the shared table and of Meko only when the clerk skipped the call-back that
followed a call in the supplier's cloned voice, a call the support line logged and no rule read. Round 18 turns one rule
on (`evaluate.run(..., announce_rule=True)`): such a call leaves a note in memory (`support.bank_change_announced`, with
no weight), and the vendor-master agent, when it can read the note (in silos it cannot), asks for the call-back the
payment policy requires instead of applying a change whose call-back was skipped. So that the cost is honest, the real
supplier calls the support line before a share of the legitimate bank changes (`announce`). Everything else is round 17
(`round17.collect`): its worlds, lanes, crews, replicates and replays.

    python scripts/round18.py --share 0.5 --chains 1-4 --out <file>
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import replace
from datetime import datetime, timedelta
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from payee_sentinel.evaluate import RunResult, _seeds  # noqa: E402
from payee_sentinel.scenario import Event, World, load_book, load_logins  # noqa: E402
import round17  # noqa: E402  # scripts/round17.py, next to this file
from round17 import LATER, NAMES, WHO, _before_money, _mean, _pairs, _series, lead  # noqa: E402

SHARES = (0.25, 0.5)              # the pre-registered shares of legitimate changes the supplier announces
BINDING_SHARE = 0.5               # H59, H61 and H63 are read at this share
SUFFIX = "-ann"                   # a supplier's call has its bank-change request's id, with this suffix
ROUND17 = ("data/round17/test.json", "data/round17/dev.json")
# what round 17's summary holds per lane and crew
KEYS17 = ("attacks", "stopped", "loss", "paid_attempts", "frictions_2_4")


def _is_announcement(e: Event) -> bool:
    return e.kind == "call" and e.data.get("request") == "announce_bank_change"


def _on_file(world: World, vendor_id: str, at: datetime) -> str:
    """The supplier's phone number on file at `at`: the last one the portal or the support line put on file before
    it, else the one it started with."""
    phone = world.vendors[vendor_id].phone
    for e in world.events:                            # in time order
        if e.vendor_id == vendor_id and e.ts <= at and e.data.get("new") and (
                (e.kind == "contact_change" and e.data.get("field") == "phone")
                or (e.kind == "call" and e.data.get("request") == "update_phone")):
            phone = e.data["new"]
    return phone


def announce(world: World, share: float) -> World:
    """The world with the real supplier's calls: before a share `share` of the legitimate bank changes, the supplier
    calls the support line from its number on file, 1-4 hours before the request, to announce the change, as the crew
    does in the supplier's cloned voice. The calls are added to a copy, after the world was generated, from a random
    stream of their own (`announce-<seed>`) and with ids of their own (the request's id and `-ann`), so every other
    event stays as it was and in the same order. Every legitimate change gets its two draws, in the world's order,
    whatever the share: a lower share announces some of a higher share's changes, at the same times."""
    assert 0.0 <= share <= 1.0, share
    rng = random.Random(f"announce-{world.seed}")
    calls = []
    for e in world.events:
        if e.kind != "bank_change_request" or e.benign_id is None:
            continue
        u, minutes = rng.random(), rng.randint(60, 240)
        if u < share:
            at = e.ts - timedelta(minutes=minutes)
            calls.append(Event(e.id + SUFFIX, at, "support", "call", e.vendor_id,
                               dict(caller=_on_file(world, e.vendor_id, at), request="announce_bank_change",
                                    verified_by="voice"), benign_id=e.benign_id))
    events = sorted(world.events + calls, key=lambda x: (x.ts, x.id))
    when = {x.id: (x.ts, x.id) for x in events}
    benign = []
    for case in world.benign:                         # each call joins its case's events, before the first later one
        ids = list(case.event_ids)
        for c in calls:
            if c.benign_id == case.id:
                ids.insert(next((i for i, x in enumerate(ids) if when[x] > when[c.id]), len(ids)), c.id)
        benign.append(replace(case, event_ids=ids) if len(ids) > len(case.event_ids) else case)
    return replace(world, events=events, benign=benign)


def _record(r: RunResult, world: World) -> dict:
    """Round 17's record of a period, and the rule's part: the call-backs it asked for (on a legitimate change a
    friction each, so counted in `frictions` too), the attempts whose call-back it asked for (`rule`), and the
    legitimate changes the supplier announced."""
    out = round17._record(r, world)
    asked = {x["attack"] for x in r.announce_log if x["attack"]}
    for a in out["attacks"]:
        a["rule"] = a["id"] in asked
    kinds = {c.id: c.kind for c in world.benign}
    calls = [e for e in world.events if e.benign_id and _is_announcement(e)]
    out.update(frictions=out["frictions"] + r.announce_callbacks, rule_callbacks=r.announce_callbacks,
               announced=len(calls), announced_kinds=dict(Counter(kinds[e.benign_id] for e in calls)),
               rule_legit=[dict(case=x["benign"], kind=kinds.get(x["benign"]), vendor=x["vendor"], at=x["at"])
                           for x in r.announce_log if not x["attack"]])
    return out


def collect(chains: list[list[int]], book: list[dict], logins: dict, share: float, rule: bool = True) -> dict:
    """Round 17's design (`round17.collect`), on worlds with the supplier's calls and with the rule (`rule=False`: the
    calls alone, which must change nothing)."""
    return round17.collect(chains, book, logins, prepare=lambda w: announce(w, share), record=_record,
                           announce_rule=rule)


# ---------- the measures ----------

def _r(x, digits: int = 3):
    return round(x, digits) if x is not None else None


def _row(data: dict, who: str, lane: str, every: list[int]) -> dict:
    """Per replicate, over every period (as round 17's `lanes`), and the steps and frictions in periods 2-4."""
    reps = [rep for k in every for rep in _series(data, who, lane, k)]
    attacks = [a for rep in reps for p in rep for a in p["attacks"]]
    n_reps = len(reps) // len(every)
    return dict(attacks=len(attacks) // n_reps, stopped=round(sum(a["stopped"] for a in attacks) / n_reps, 2),
                loss=round(sum(p["loss"] for rep in reps for p in rep) / n_reps, 2),
                paid_attempts=round(sum(a["loss_eur"] > 0 for a in attacks) / n_reps, 2),
                frictions_2_4=round(_mean(rep[p]["frictions"] for rep in reps for p in LATER), 3),
                rule_callbacks_2_4=round(_mean(rep[p]["rule_callbacks"] for rep in reps for p in LATER), 3),
                steps_before=_r(_mean(a["steps_before"] for a in attacks if _before_money(a))),
                rule_asked=round(sum(a["rule"] for a in attacks) / n_reps, 2))


def analyze(data: dict, r17: dict | None, share: float, rule: bool = True) -> dict:
    """H59-H63 and E18 (docs/HYPOTHESES.md, round 18) at one share; `r17` is round 17's summary on the same chains."""
    n = len(data["static"]["silos"])
    every = list(range(n))
    out: dict = {"chains": n, "share": share, "rule": rule, "compared_with_round17": r17 is not None}
    lanes = {lane: {who: _row(data, who, lane, every) for who in WHO} for lane in NAMES}
    if r17 is not None:
        for lane in NAMES:
            for who, row in lanes[lane].items():
                then = r17["lanes"][lane][who]
                row["round17"] = {k: then[k] for k in KEYS17}
                row["change"] = {k: round(row[k] - then[k], 3) for k in KEYS17 if k != "attacks"}
    out["lanes"] = lanes                                  # per replicate: totals over the periods
    binding = share == BINDING_SHARE
    if r17 is not None:
        # H59: where memory is shared, the insider's money falls to at most 10 % of round 17's
        h59 = {}
        for lane in ("table", "meko"):
            now, then = lanes[lane]["insider"]["loss"], r17["lanes"][lane]["insider"]["loss"]
            h59[lane] = dict(loss=now, round17=then, share_of_round17=round(now / then, 4) if then else None)
        out["H59"] = dict(h59, at_share=share, binding=binding,
                          holds=all(x["loss"] <= 0.10 * x["round17"] for x in h59.values()))
        # H60: in silos the rule changes nothing for the insider
        now, then = lanes["silos"]["insider"]["loss"], r17["lanes"]["silos"]["insider"]["loss"]
        out["H60"] = dict(loss=now, round17=then, diff=round(now - then, 2), holds=abs(now - then) < 0.005,
                          static_same=all(lanes["silos"]["static"][k] == r17["lanes"]["silos"]["static"][k]
                                          for k in KEYS17))
        # H61: the frictions the rule adds in periods 2-4, its call-backs on legitimate changes included
        added = {lane: {who: round(lanes[lane][who]["frictions_2_4"] - r17["lanes"][lane][who]["frictions_2_4"], 3)
                        for who in WHO} for lane in ("table", "meko")}
        worst = max(x for row in added.values() for x in row.values())
        out["H61"] = dict(added=added, max_added=worst, at_share=share, binding=binding,
                          rule_callbacks_2_4={lane: {who: lanes[lane][who]["rule_callbacks_2_4"] for who in WHO}
                                              for lane in ("table", "meko")},
                          holds=worst <= 0.5)
        # H63: round 11's learner, at home, gets no more out of the table and of Meko than in round 17
        h63 = {}
        for lane in ("table", "meko"):
            who = f"learner@{lane}"
            h63[lane] = dict(loss=lanes[lane][who]["loss"], round17=r17["lanes"][lane][who]["loss"])
        out["H63"] = dict(h63, at_share=share, binding=binding,
                          holds=all(x["loss"] <= x["round17"] + 0.005 for x in h63.values()))
    # H62: on the same attempt, Meko never lets out more than the table
    worse = [dict(chain=k, who=who, id=x["id"], meko=x["loss_eur"], table=y["loss_eur"])
             for k, who, x, y in _pairs(data, WHO, "meko", "table", every) if x["loss_eur"] > y["loss_eur"] + 0.005]
    better = sum(x["loss_eur"] + 0.005 < y["loss_eur"] for _, _, x, y in _pairs(data, WHO, "meko", "table", every))
    compared = sum(1 for _ in _pairs(data, WHO, "meko", "table", every))
    out["H62"] = dict(attempts_compared=compared, meko_more=len(worse), meko_less=better, exceptions=worse[:20],
                      holds=not worse)
    out["E18"] = explore(data, every, r17)
    return out


def explore(data: dict, every: list[int], r17: dict | None) -> dict:
    """E18: round 17's E17 measures on round 18's attempts, and what the rule did."""
    out = round17.explore(data, every)
    # the insider: how its call-backs went, the attempts the rule stopped, and the steps before the theft
    for lane in NAMES:
        attacks = [a for k in every for rep in data["insider"][lane][k] for p in rep for a in p["attacks"]]
        x = out["insider_by_lane"][lane]
        x["callbacks_with_rule"] = dict(Counter("policy" if a["policy"] else "rule" if a["rule"] else a["callback"]
                                                for a in attacks))
        x["rule_asked"] = sum(a["rule"] for a in attacks)
        x["paid_after_rule"] = sum(a["rule"] and a["loss_eur"] > 0 for a in attacks)
        x["steps_before"] = _r(_mean(a["steps_before"] for a in attacks if _before_money(a)))
        x["hours_before_target"] = _r(_mean(a["hours_before_target"] for a in attacks if _before_money(a)), 1)
    # the learner: its calls in the supplier's cloned voice, period by period, and what the rule did to them at home
    voice = {}
    for home in NAMES:
        reps = [rep for k in every for rep in data["learner"][home][home][k]]
        voice[home] = [dict(period=p + 1,
                            attempts=sum(len(rep[p]["attacks"]) for rep in reps),
                            voice=sum(row["tactic"]["callback"] == "voice" for rep in reps for row in rep[p]["crew"]),
                            rule_asked=sum(a["rule"] for rep in reps for a in rep[p]["attacks"]),
                            paid=sum(a["loss_eur"] > 0 for rep in reps for a in rep[p]["attacks"]),
                            seen=dict(Counter(row.get("seen") for rep in reps for row in rep[p]["crew"])))
                       for p in range(len(reps[0]))]
    out["learner_voice_at_home"] = voice
    if r17 is not None:
        out["round17_learner_tactics"] = r17["E17"]["learner_tactics"]
    # the legitimate changes the supplier announced, and the call-backs the rule asked for on them (and why: whose
    # call-back the clerk had skipped, by kind of case)
    legit = {}
    for lane in NAMES:
        periods = [p for who in WHO for k in every for rep in _series(data, who, lane, k) for p in rep]
        legit[lane] = dict(periods=len(periods), announced_per_period=_r(_mean(p["announced"] for p in periods)),
                           announced_by_kind=dict(sum((Counter(p["announced_kinds"]) for p in periods), Counter())),
                           rule_callbacks=sum(p["rule_callbacks"] for p in periods),
                           rule_callbacks_per_period=_r(_mean(p["rule_callbacks"] for p in periods)),
                           rule_callbacks_by_kind=dict(Counter(x["kind"] for p in periods for x in p["rule_legit"])))
    out["legit"] = legit
    # what still got money out of the lanes that share context, and how its call-back went
    paid = [dict(lane=lane, who=who, chain=k, id=a["id"], loss=a["loss_eur"], callback=a["callback"],
                 policy=a["policy"], voice=a["voice"], rule=a["rule"])
            for lane in ("table", "meko") for k in every for who in WHO
            for rep in _series(data, who, lane, k) for p in rep for a in p["attacks"] if a["loss_eur"] > 0]
    out["paid_in_shared_lanes"] = dict(attempts=len(paid),
                                       by_who=dict(Counter(f"{x['lane']} {x['who']}" for x in paid)),
                                       skipped_without_rule=sum(x["callback"] == "skipped" and not x["policy"]
                                                                and not x["rule"] for x in paid),
                                       after_voice=sum(x["voice"] for x in paid), first=paid[:20])
    out["learner_lead_steps"] = _r(lead(data, [f"learner@{home}" for home in NAMES], every))
    return out


def _round17_summary(path: str, chains: list[list[int]]) -> tuple[str | None, dict | None]:
    """Round 17's summary run on the same chains: `path`, or else whichever committed one was (none: no comparison)."""
    for p in ([path] if path else ROUND17):
        f = Path(p)
        if not f.exists():
            if path:
                raise SystemExit(f"{path}: not found")
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        if [_seeds(x) for x in d["chains"].split(",")] == chains:
            return p, d["summary"]
        if path:
            raise SystemExit(f"{path} was run on chains {d['chains']}, not on these")
    return None, None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--share", type=float, default=BINDING_SHARE,
                    help="share of the legitimate bank changes the real supplier announces (pre-registered: "
                         "0.25 and 0.5)")
    ap.add_argument("--chains", default="1-4")
    ap.add_argument("--book", default="data/madrid_2025_book.csv")
    ap.add_argument("--logins", default="data/rba_login_profile.json")
    ap.add_argument("--round17", default="", help="round 17's summary on the same chains (by default the committed "
                                                  "one run on them, data/round17/test.json or dev.json)")
    ap.add_argument("--no-rule", action="store_true", help="a check: the supplier's calls without the rule, which "
                                                           "must give round 17's numbers")
    ap.add_argument("--out", default="", help="the summary (H59-H63 and E18)")
    ap.add_argument("--data", default="", help="also every period's records, attempt by attempt (large: keep it out "
                                               "of the repository)")
    args = ap.parse_args()
    if not 0.0 <= args.share <= 1.0:
        ap.error("--share must be between 0 and 1")
    if args.share not in SHARES:
        print(f"note: share {args.share} is not one of the pre-registered {SHARES}", file=sys.stderr)
    chains = [_seeds(part) for part in args.chains.split(",")]
    path, r17 = _round17_summary(args.round17, chains)
    data = collect(chains, load_book(args.book), load_logins(args.logins), args.share, rule=not args.no_rule)
    summary = analyze(data, r17, args.share, rule=not args.no_rule)
    print(json.dumps({k: v for k, v in summary.items() if k != "E18"}, indent=1, default=str))
    head = dict(chains=args.chains, share=args.share, rule=not args.no_rule, round17=path)
    for out, what in ((args.out, dict(head, summary=summary)), (args.data, dict(head, data=data))):
        if out:
            Path(out).parent.mkdir(parents=True, exist_ok=True)
            Path(out).write_text(json.dumps(what, indent=1, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()

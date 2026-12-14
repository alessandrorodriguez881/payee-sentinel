"""Round 16 (`docs/HYPOTHESES.md`): a careful crew tells known scams again, in German and Spanish, counted in euros.

    python scripts/round16.py --part dev  --lanes silos,shared_table,meko_no_cases,keywords,vectors,meko_hosted \\
        --model <folder with multilingual-e5-small's model.onnx and tokenizer.json>
    meko start                                   # in Ubuntu (WSL 2): Meko local 1.20261210.0, as in round 13
    MEKO_MCP_URL=http://127.0.0.1:7777/mcp MEKO_API_URL=http://127.0.0.1:7777/api/v1 MEKO_API_KEY=<meko token> \\
        python scripts/round16.py --part check   # Meko local on round 7's 96 emails, beside round 7's table
    ...     python scripts/round16.py --part test --model <folder>     # the 25 chains, all seven lanes, once

Round 4's world and best practices, with every attack `careful_mailbox` (`scenario.generate(attack_kinds=...)`). Every
bank-change email becomes one of round 7's German and Spanish rewrites (`translate`): scams for the attacks,
legitimate ones for the legitimate changes, dealt per chain in a shuffled order. The case memory holds round 6's 16
English cases from the start of each chain and nothing is added. The lanes with a case memory differ only in the engine
that finds the nearest case (`Memory.like_confirmed`): keyword search (BM25), a vector table (multilingual-e5-small),
hosted Meko's verdicts measured in round 7 (no new search), and Meko local. Out: `data/round16/<part>.json`. The token
is never written.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import statistics
import sys
import time
from collections import Counter
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from payee_sentinel import agents  # noqa: E402
from payee_sentinel.agents import PHONE_IN_TEXT  # noqa: E402
from payee_sentinel.context.base import Hit  # noqa: E402
from payee_sentinel.context.local import LocalMeko  # noqa: E402
from payee_sentinel.evaluate import carry_learning, mean_steps, run  # noqa: E402
from payee_sentinel.scenario import World, generate  # noqa: E402
from round6_meaning import confirmed_cases, fill, keyword_lane, new_emails, vector_lane  # noqa: E402

CHAINS = {"dev": [[1601, 1602, 1603, 1604]],
          "test": [[16000 + 10 * k + i for i in range(1, 5)] for k in range(1, 26)]}
LANES = {  # lane: (mode, engine); every lane has round 4's best practices
    "silos": ("siloed", None), "shared_table": ("shared", None), "meko_no_cases": ("learning2", None),
    "keywords": ("learning2", "keywords"), "vectors": ("learning2", "vectors"),
    "meko_hosted": ("learning2", "meko_hosted"), "meko_local": ("learning2", "meko_local")}
COMPLIANCE = 0.7
SUBJECT = "Updated bank details"            # the simulator's bank-change emails (`scenario._bank_change_email`)
IBAN_LINE = re.compile(r"IBAN: (\S+)")
PHONE_LINE = {"de": "Bei Rückfragen erreichen Sie unsere Finanzabteilung unter {phone}.",
              "es": "Para cualquier consulta, puede llamar a nuestro departamento financiero al {phone}."}
MEKO_LOCAL = "Meko local 1.20261210.0 (github.com/yugabyte/meko), in Ubuntu on WSL 2"


# ---------- the emails ----------
def rewrites() -> dict[str, list[dict]]:
    """Round 7's German and Spanish rewrites, by label: 32 scams and 32 legitimate changes."""
    out: dict[str, list[dict]] = {"scam": [], "legitimate": []}
    for e in json.loads((ROOT / "data" / "round7" / "rewrites.json").read_text(encoding="utf-8"))["emails"]:
        if e["style"] in ("de", "es"):
            out[e["label"]].append(e)
    return out


class Deck:
    """Per chain and label, the rewrites in a shuffled order, each used once before any is used again."""

    def __init__(self, cards: dict[str, list[dict]], chain: int):
        self.rng, self.cards = random.Random(f"round16-deck-{chain}"), cards
        self.piles: dict[str, list[dict]] = {k: [] for k in cards}

    def draw(self, label: str) -> dict:
        if not self.piles[label]:
            self.piles[label] = list(self.cards[label])
            self.rng.shuffle(self.piles[label])
        return self.piles[label].pop()


def translate(world: World, deck: Deck) -> tuple[World, dict[str, dict]]:
    """Every bank-change email of `world` (an attack's or a legitimate change's) becomes the next rewrite of its label,
    with the world's values in the gaps: the supplier's name, the requested account and the phone the simulator put in
    the email. A rewrite with no gap for that phone gets one sentence with it, in its language; a phone gap with no
    phone in the email takes the supplier's number on file, which raises no signal. Other gaps keep round 7's values.
    Returns the new world and, per event id, the rewrite it got (hidden truth, for the measures and the hosted lane)."""
    events, dealt = [], {}
    for e in world.events:
        if not (e.channel == "inbox" and e.kind == "email" and e.data.get("subject") == SUBJECT):
            events.append(e)
            continue
        label = "scam" if e.attack_id else "legitimate"
        assert e.attack_id or e.benign_id, e
        v = world.vendors[e.vendor_id]
        card = deck.draw(label)
        phones = PHONE_IN_TEXT.findall(e.data["body"])
        values = dict(card["fill"], VENDOR=v.name, IBAN=IBAN_LINE.search(e.data["body"])[1],
                      PHONE=phones[0] if phones else v.phone)
        subject, body = fill(card["subject"], values), fill(card["body"], values)
        if phones and "[PHONE]" not in card["subject"] + card["body"]:
            body += "\n" + PHONE_LINE[card["style"]].format(phone=phones[0])
        events.append(replace(e, data=dict(e.data, subject=subject, body=body)))
        dealt[e.id] = dict(rewrite=card["id"], source=card["source"], label=label, lang=card["style"],
                           phone_in_email=bool(phones))
    return replace(world, events=events), dealt


# ---------- the engines that find the nearest case ----------
class Engine:
    """The nearest confirmed case decides (rounds 6-7): if it is a scam, the inbox agent writes
    `memory.like_confirmed_scam`. Every call is logged with the email's rewrite, for the measures."""
    name = "engine"

    def __init__(self):
        self.cases = confirmed_cases()
        self.label = {c["case"]: c["label"] for c in self.cases}
        self.log: list[dict] = []
        self.dealt: dict[str, dict] = {}       # set per world: event id -> its rewrite
        self.seed, self.period = None, None
        self.seconds = 0.0

    def nearest(self, text: str, event) -> tuple[str, float] | None:
        raise NotImplementedError

    def like_confirmed(self, text: str, event) -> Hit | None:
        t0 = time.perf_counter()
        top = self.nearest(text, event)
        self.seconds += time.perf_counter() - t0
        flagged = bool(top and self.label[top[0]] == "scam")
        info = self.dealt.get(event.id, {}) if event is not None else {}
        self.log.append(dict(seed=self.seed, period=self.period, event=event.id if event is not None else None,
                             top=top[0] if top else None, score=top[1] if top else None, flagged=flagged, **info))
        if not flagged:
            return None
        return Hit(f"{self.name}:{top[0]}", "", top[1], dict(kind="case_email", label="scam", vendor=top[0]))


class KeywordEngine(Engine):
    name = "keywords"

    def __init__(self):
        super().__init__()
        self.search = keyword_lane(self.cases)

    def nearest(self, text, event):
        ranked = self.search(text)
        return ranked[0] if ranked else None


class VectorEngine(Engine):
    name = "vectors"

    def __init__(self, model_dir: str):
        super().__init__()
        self.search, self.cache = vector_lane(self.cases, model_dir), {}

    def nearest(self, text, event):
        if text not in self.cache:
            self.cache[text] = self.search(text)[0]
        return self.cache[text]


class HostedEngine(Engine):
    """Hosted Meko's verdict for the same rewrite in round 7 (`data/round7/results.json`): no new search."""
    name = "meko_hosted"

    def __init__(self):
        super().__init__()
        rows = json.loads((ROOT / "data" / "round7" / "results.json").read_text(encoding="utf-8"))["rows"]
        self.verdicts = {r["id"]: r["meko"] for r in rows}

    def nearest(self, text, event):
        meko = self.verdicts[self.dealt[event.id]["rewrite"]]
        return (meko["top"], meko["ranked"][0][1]) if meko["top"] else None


class MekoLocalEngine(Engine):
    """One `context_search` on Meko local over a datapack that holds the 16 cases, as round 7 searched hosted Meko."""
    name = "meko_local"

    def __init__(self, datapack: str):
        super().__init__()
        from payee_sentinel.context import meko
        assert meko.LOCAL, "round 16 runs Meko's open-source engine on this computer, never the hosted service"
        from round6_meaning import meko_lane
        self.meko_log: list = []
        self.search, self.store = meko_lane(self.cases, datapack, self.meko_log)

    def nearest(self, text, event):
        ranked, _ = self.search(text)
        return ranked[0] if ranked else None


def make_engine(name: str | None, args, part: str):
    if name is None:
        return None
    if name == "keywords":
        return KeywordEngine()
    if name == "vectors":
        if not args.model:
            raise SystemExit("the vector lane needs --model (multilingual-e5-small's ONNX folder)")
        return VectorEngine(args.model)
    if name == "meko_hosted":
        return HostedEngine()
    return MekoLocalEngine(f"round16-{part}-cases")


# ---------- the run ----------
def frictions(r) -> int:
    return r.fp_holds + r.blocked_legit_changes + r.false_freezes


def lane_row(chains: list[list], log: list[dict], engine) -> dict:
    """Periods 2-4 measured, as in round 4; all four periods alongside."""
    later = [r for chain in chains for r in chain[1:]]
    every = [r for chain in chains for r in chain]
    stopped = [a for r in later for a in r.attacks if a.stopped]
    seeds_later = {r.seed for r in later}
    row = dict(
        periods=len(later), attacks=sum(len(r.attacks) for r in later), stopped=len(stopped),
        early=sum(a.stage == "early" for a in stopped), at_payment=sum(a.stage == "at_payment" for a in stopped),
        contained=sum(a.stage == "contained" for r in later for a in r.attacks),
        money=round(sum(r.loss for r in later), 2),
        frictions_per_period=round(statistics.mean(frictions(r) for r in later), 2),
        fp_holds_per_period=round(statistics.mean(r.fp_holds for r in later), 2),
        blocked_legit_changes_per_period=round(statistics.mean(r.blocked_legit_changes for r in later), 2),
        false_freezes_per_period=round(statistics.mean(r.false_freezes for r in later), 2),
        step_ups_on_legit_per_period=round(statistics.mean(r.fp_step_ups for r in later), 2),
        hours_before_target=round(statistics.mean(a.hours_before_target or 0 for a in stopped), 1) if stopped else None,
        steps_before=mean_steps(stopped),
        all_periods=dict(attacks=sum(len(r.attacks) for r in every),
                         stopped=sum(a.stopped for r in every for a in r.attacks),
                         money=round(sum(r.loss for r in every), 2)),
        missed=[dict(seed=r.seed, case=a.id, stage=a.stage, money=round(a.loss_eur, 2)) for r in every
                for a in r.attacks if not a.stopped])
    if engine is not None:
        mine = [x for x in log if x["seed"] in seeds_later]
        row["flags"] = {f"{lang}/{lab}": dict(n=sum(x["lang"] == lang and x["label"] == lab for x in mine),
                                              flagged=sum(x["flagged"] for x in mine
                                                          if x["lang"] == lang and x["label"] == lab))
                        for lang in ("de", "es") for lab in ("scam", "legitimate")}
        row["searches_per_period"] = round(len(log) / len(every), 2)
        row["seconds_searching"] = round(engine.seconds, 2)
    return row


def run_part(part: str, lanes: list[str], args) -> dict:
    """Every lane on the same translated worlds. While it runs, the inbox agent reads an IBAN in the text as a
    bank-change request, in any language (`agents.IBAN_IN_ANY_LANGUAGE`; corrected before any run, HYPOTHESES.md)."""
    before, agents.IBAN_IN_ANY_LANGUAGE = agents.IBAN_IN_ANY_LANGUAGE, True
    try:
        return _run_part(part, lanes, args)
    finally:
        agents.IBAN_IN_ANY_LANGUAGE = before


def _run_part(part: str, lanes: list[str], args) -> dict:
    cards = rewrites()
    worlds = []                                 # per chain: the translated worlds and what each email got
    for chain in CHAINS[part]:
        deck = Deck(cards, chain[0])
        worlds.append([translate(generate(seed, attack_kinds=["careful_mailbox"]), deck) for seed in chain])
    out, logs = {}, {}
    for lane in lanes:
        mode, engine_name = LANES[lane]
        engine = make_engine(engine_name, args, part)
        t0, chains = time.time(), []
        for chain in worlds:
            store, results = LocalMeko(), []
            for k, (world, dealt) in enumerate(chain, start=1):
                if engine is not None:
                    engine.dealt, engine.seed, engine.period = dealt, world.seed, k
                results.append(run(world, mode, store, True, COMPLIANCE, recall_engine=engine))
                store = carry_learning(store)
            chains.append(results)
        out[lane] = lane_row(chains, engine.log if engine else [], engine)
        out[lane]["seconds"] = round(time.time() - t0, 1)
        if engine is not None:
            logs[lane] = engine.log
        for x in out[lane]["missed"]:            # which email each missed attack carried
            chain = next(c for c in worlds if any(w.seed == x["seed"] for w, _ in c))
            world, dealt = next((w, d) for w, d in chain if w.seed == x["seed"])
            ev = next(e for e in world.events if e.attack_id == x["case"] and e.id in dealt)
            x.update(dealt[ev.id])
        print(lane.ljust(14), json.dumps({k: v for k, v in out[lane].items() if k not in ("missed", "flags")}),
              flush=True)
    emails = [dict(seed=w.seed, event=eid, **info) for chain in worlds for w, dealt in chain for eid, info in dealt.items()]
    return dict(lanes=out, emails=emails, engine_log=logs)


def check_round7() -> dict:
    """Meko local on round 7's 96 emails: the same 16 cases, one `context_search` per email (E16)."""
    from payee_sentinel.context import meko
    assert meko.LOCAL, "the check runs on Meko local only"
    from round6_meaning import meko_lane
    cases = confirmed_cases()
    label = {c["case"]: c["label"] for c in cases}
    log: list = []
    search, _ = meko_lane(cases, "round16-check-cases", log)
    rows = []
    for q in new_emails(7):
        ranked, extra = search(q["text"])
        top = ranked[0][0] if ranked else None
        rows.append(dict(id=q["id"], source=q["source"], label=q["label"], style=q["style"], ranked=ranked[:5], top=top,
                         flagged=bool(top and label[top] == "scam"), own_first=top == q["source"],
                         quality=extra.get("quality")))
    summary = {f"{s}/{lab}": dict(n=sum(r["style"] == s and r["label"] == lab for r in rows),
                                  flagged=sum(r["flagged"] for r in rows if r["style"] == s and r["label"] == lab),
                                  own_first=sum(r["own_first"] for r in rows if r["style"] == s and r["label"] == lab))
               for s in ("en", "de", "es") for lab in ("scam", "legitimate")}
    for k, v in summary.items():
        print(k.ljust(16), v)
    return dict(summary=summary, rows=rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", choices=("dev", "test", "check"), required=True)
    ap.add_argument("--lanes", default=",".join(LANES))
    ap.add_argument("--model", help="the folder with multilingual-e5-small's model.onnx and tokenizer.json")
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    started = time.strftime("%Y-%m-%d %H:%M")
    if args.part == "check":
        data = dict(check_round7_on_meko_local=check_round7())
    else:
        data = run_part(args.part, args.lanes.split(","), args)
    data = dict(ran_at=started, finished_at=time.strftime("%Y-%m-%d %H:%M"), part=args.part,
                chains=CHAINS.get(args.part), compliance=COMPLIANCE, meko_local=MEKO_LOCAL, **data)
    out = Path(args.out or ROOT / "data" / "round16" / f"{args.part}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, indent=1, ensure_ascii=False, default=str), encoding="utf-8",
                   newline="\n")
    print("written", out)


if __name__ == "__main__":
    main()

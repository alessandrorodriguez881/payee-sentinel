"""Tokens with and without Meko: what a model has to read to explain the same decision.

The auditor agent asks a model "why did the agent do that?" about every decision of the demo that stopped something
(Hallberg's Meko lane in weeks 1-2, Weller's consortium lane in week 3). The model gets what it needs in one of three
ways:

- **With Meko:** the decision's trace, that is its rule, its risk and the signals the agent found in Meko, each with its
  memory id. This is exactly what the demo sends (`Reader.facts`).
- **Without Meko, the vendor's records:** there are no signals and no traces, only each system's own records. The
  model reads the decision and its rule, plus every record of that vendor from every channel up to the decision, as if
  someone had joined the logs by vendor.
- **Without Meko, all records:** the same with nothing to filter by: every record of the company up to the decision.

Two ways to measure. With `--groq`, the demo's own model, gpt-oss-120b on Groq with a free key (`GROQ_API_KEY`),
explains each decision once per condition, and the tokens are the ones Groq bills: Groq has no endpoint that counts a
request without running it (docs/HYPOTHESES.md, "Tokens with and without Meko, billed by Groq"). With Claude
(`ANTHROPIC_API_KEY`), input tokens come from Anthropic's token-counting endpoint, which generates nothing, and with
`--run` Claude Opus 5.5 also explains each decision once per condition, under a spending cap. Either way the table adds
the tokens billed, the time, the cost and how many sentences passed the code's checks (`Reader.explain_facts`). The
demo's world is small (six suppliers), so the script also counts what 30 days of records weigh at the size of the
measured worlds (60 suppliers, `scenario.generate`): with Groq, with gpt-oss's own tokenizer (tiktoken, optional),
because one request of the free tier cannot carry them.

Each stops before doing anything without its key. It writes `docs/TOKENS.md` and a JSON copy (`data/tokens/groq.json`
with Groq, `runs/` with Claude):

    python scripts/token_table.py --groq       # gpt-oss-120b on Groq: one real explanation per decision and condition
    python scripts/token_table.py              # Claude: token counts only
    python scripts/token_table.py --run        # Claude: plus one real explanation per decision, with Meko and without
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import re
import sys
import time

import httpx

from .context import load_env
from .context.local import LocalMeko
from .context.replay import latest_recording
from .reader import EXPLAIN_SCHEMA, EXPLAIN_SYSTEM, MAX_TOKENS, MODEL, RECORDS_SYSTEM, GroqReader, Reader
from .scenario import START, Event, generate
from .story import BUYER, BUYER2, CHAPTERS, HISTORY, INVOICES, VENDORS, VENDORS2, Story

ROOT = Path(__file__).resolve().parents[1]
PRICE = {"input": 4.0, "output": 20.0}            # $ per million tokens, Claude Opus 5.5 (Nov 2026)
CONDITIONS = {"meko": "With Meko: the trace", "vendor": "Without Meko: the vendor's records",
              "all": "Without Meko: all records"}
SCHEMA = {"format": {"type": "json_schema", "schema": EXPLAIN_SCHEMA}}
WORLD_SEED, WORLD_DAYS = 101, 30                  # the first world of round 1, its first 30 days


def record_line(e: Event) -> str:
    return (f"- {e.id} | {e.ts:%a %d %b %Y %H:%M} | {e.channel} | {e.kind} | vendor {e.vendor_id} | "
            f"{json.dumps(e.data, ensure_ascii=False, default=str)}")


def records_facts(d: dict, vendor: str, vendors: dict, records: list[Event]) -> str:
    """What the auditor could hand Claude without Meko: the decision, its rule and the raw records."""
    lines = [f"Decision: {d['what']} (outcome {d['outcome']}) by the {d['agent']} agent on "
             f"{d['at']:%A %d %B %Y %H:%M}, about the supplier {vendor}.",
             f"Rule: {d['rule']}.",
             "Suppliers: " + "; ".join(f"{vid} = {v.name}" for vid, v in vendors.items()) + ".",
             f"Records from the company's systems up to the decision ({len(records)}; record id | when | channel | "
             f"what | vendor | details):"]
    return "\n".join(lines + [record_line(e) for e in records])


def company_records(week3: bool) -> list[Event]:
    """Every record of the company in the demo: Hallberg's in weeks 1-2 (with the invoices it received), Weller's in
    week 3, each with what its portal logged before the story (`HISTORY`)."""
    events = [e for c in CHAPTERS if c.act == week3 for e in c.events] + HISTORY[BUYER2 if week3 else BUYER]
    if not week3:
        events += [e for run in INVOICES.values() for e in run]
    return sorted(events, key=lambda e: e.ts)


def demo_items() -> list[dict]:
    """The demo's decisions that stopped something, each with the three versions of what Claude would read. The story
    runs on the offline simulator with no reader, so the decisions are the measured ones."""
    story = Story(LocalMeko)
    for ch in CHAPTERS:
        story.advance()
        if ch.key == "audit":
            story.promote("V001")
    items = []
    for company, lane, week3 in ((BUYER, story.lanes["learning2"], False), (BUYER2, story.act["consortium"], True)):
        vendors = lane.vendors
        records = company_records(week3)
        for d in lane.log:
            if d["outcome"] == "allow" or d["agent"] == "auditor":   # the auditor's own freezes, from looking back
                continue
            vendor = vendors[d["vendor_id"]].name
            upto = [e for e in records if e.ts <= d["at"]]
            mine = [e for e in upto if e.vendor_id == d["vendor_id"]]
            items.append(dict(
                label=f"{company.split()[0]}, {d['at']:%a %d %b %H:%M}: {d['what']} ({vendor})",
                facts={"meko": Reader.facts(d, vendor),
                       "vendor": records_facts(d, vendor, {d["vendor_id"]: vendors[d["vendor_id"]]}, mine),
                       "all": records_facts(d, vendor, vendors, upto)},
                ids={"meko": {s.memory_id for s in d["signals"] if s.memory_id},
                     "vendor": {e.id for e in mine}, "all": {e.id for e in upto}},
                records={"vendor": len(mine), "all": len(upto)}, signals=len(d["signals"]),
                about=f"{vendor}: {d['what']}"))
    return items


def count(client, system: str, user: str) -> tuple[int, bool]:
    """Input tokens of one request as Reader would send it; False when the answer's schema could not be counted."""
    kwargs = dict(model=MODEL, system=system, messages=[{"role": "user", "content": user}])
    try:
        return client.messages.count_tokens(**kwargs, output_config=SCHEMA).input_tokens, True
    except Exception as exc:                        # an endpoint that refuses output_config: count without it
        if getattr(exc, "status_code", None) != 400:
            raise
        return client.messages.count_tokens(**kwargs).input_tokens, False


def world_scale(client) -> dict:
    """30 days of records at the size of the measured worlds, all suppliers and channels together."""
    world = generate(WORLD_SEED)
    until = START + timedelta(days=WORLD_DAYS)
    records = [e for e in world.events if START <= e.ts < until]
    text = (f"Records from the company's systems ({len(records)}; record id | when | channel | what | vendor | "
            f"details):\n" + "\n".join(record_line(e) for e in records))
    tokens, _ = count(client, RECORDS_SYSTEM, text)
    return dict(seed=WORLD_SEED, days=WORLD_DAYS, vendors=len(world.vendors), records=len(records), tokens=tokens)


def meko_estimate() -> list[dict]:
    """Meko's own `token_savings`, as its context_search returned them in the run recorded on real Meko."""
    path = latest_recording()
    if path is None:
        return []
    entries = json.loads(path.read_text(encoding="utf-8"))["entries"]
    return [e["last_search"]["token_savings"] for e in entries
            if (e.get("last_search") or {}).get("token_savings")]


def cost(usage: dict) -> float:
    return (usage.get("input_tokens", 0) * PRICE["input"] + usage.get("output_tokens", 0) * PRICE["output"]) / 1e6


def measure(client, run: bool, everything: bool, max_dollars: float) -> dict:
    items, schema_counted = demo_items(), True
    for it in items:
        it["tokens"] = {}
        for cond, facts in it["facts"].items():
            n, ok = count(client, EXPLAIN_SYSTEM if cond == "meko" else RECORDS_SYSTEM, facts)
            it["tokens"][cond], schema_counted = n, schema_counted and ok
    runs, spent = [], 0.0
    if run:
        reader = Reader(client)                     # no store: this script writes nothing to Meko
        for it in items:
            for cond in ("meko", "vendor") + (("all",) if everything else ()):
                worst = (it["tokens"][cond] * PRICE["input"] + MAX_TOKENS * PRICE["output"]) / 1e6
                row = dict(item=it["label"], condition=cond)
                if spent + worst > max_dollars:
                    runs.append(dict(row, note=f"skipped: it could take the spending over ${max_dollars:.2f}"))
                    continue
                t0 = time.perf_counter()
                res = reader.explain_facts(it["facts"][cond], it["ids"][cond], it["about"],
                                           system=EXPLAIN_SYSTEM if cond == "meko" else RECORDS_SYSTEM,
                                           exact_ids=cond != "meko")
                seconds = time.perf_counter() - t0
                spent += cost(res.usage)
                runs.append(dict(row, seconds=round(seconds, 1), cost=round(cost(res.usage), 4), kept=len(res.items),
                                 dropped=len(res.dropped), note=res.note, sentences=res.items, **res.usage))
    return dict(when=datetime.now().strftime("%d %b %Y %H:%M"), model=MODEL, schema_counted=schema_counted,
                items=[{k: v for k, v in it.items() if k not in ("facts", "ids")} for it in items],
                scale=world_scale(client), meko_estimate=meko_estimate(), runs=runs, spent=round(spent, 4))


def markdown(m: dict) -> str:
    lines = ["# Tokens with and without Meko", "",
             f"Generated by `scripts/token_table.py` on {m['when']} (local time), with `{m['model']}`"
             + (", including one real explanation per decision and condition." if m["runs"] else
                ": token counts only."), "",
             "What Claude reads when the auditor agent asks it why an agent stopped something in the demo. Input "
             "tokens from Anthropic's token-counting endpoint, instructions "
             + ("and the answer's schema included." if m["schema_counted"] else
                "included (the answer's schema could not be counted, the same for every condition)."), "",
             f"| Decision | {CONDITIONS['meko']} | {CONDITIONS['vendor']} | {CONDITIONS['all']} |", "|---|---|---|---|"]
    for it in m["items"]:
        t, r = it["tokens"], it["records"]
        lines.append(f"| {it['label']} | {t['meko']:,} ({it['signals']} signals) | {t['vendor']:,} ({r['vendor']} "
                     f"records, {t['vendor'] / t['meko']:.1f}×) | {t['all']:,} ({r['all']} records, "
                     f"{t['all'] / t['meko']:.1f}×) |")
    s = m["scale"]
    lines += ["", f"The demo's companies are small: six suppliers and a few dozen records. At the size of the measured "
                  f"worlds ({s['vendors']} suppliers, seed {s['seed']}), {s['days']} days of records from every "
                  f"channel are {s['records']:,} records and **{s['tokens']:,} tokens**. The trace Meko returns holds "
                  f"one vendor's signals, whatever the size of the company."]
    if m["runs"]:
        lines += ["", "## Real explanations", "",
                  "Each decision explained once per condition. Kept: sentences that passed the code's checks (every id "
                  "and number they use is in what Claude was given).", "",
                  "| Decision | Condition | Input tokens | Output tokens | Seconds | Cost | Sentences kept / dropped |",
                  "|---|---|---|---|---|---|---|"]
        for r in m["runs"]:
            if "input_tokens" not in r:
                lines.append(f"| {r['item']} | {CONDITIONS[r['condition']]} | | | | | {r['note']} |")
                continue
            lines.append(f"| {r['item']} | {CONDITIONS[r['condition']]} | {r['input_tokens']:,} | "
                         f"{r['output_tokens']:,} | {r['seconds']} | ${r['cost']:.4f} | {r['kept']} / {r['dropped']}"
                         + (f" ({r['note']})" if r["note"] else "") + " |")
        lines += ["", f"Spent: ${m['spent']:.2f} at ${PRICE['input']:g} per million input tokens and "
                      f"${PRICE['output']:g} per million output tokens (output includes thinking)."]
    if m["meko_estimate"]:
        lines += ["", "Meko's own estimate, as its `context_search` returned it in the run recorded on real Meko "
                      "(field `token_savings`): " + "; ".join(json.dumps(x) for x in m["meko_estimate"]) + "."]
    lines += ["", "## How to read it", "",
              "- *With Meko* is what the demo sends: the decision's trace with the signals the agent found.",
              "- *Without Meko* there is no trace: Claude gets the decision, its rule and raw records, as if the logs "
              "had been joined by vendor (the vendor's records) or not at all (all records).",
              "- Meko's own work (writing, extracting and searching memories) runs on Meko's side and is not counted "
              "here. All data is invented; the demo's decisions are those of the offline simulator.", ""]
    return "\n".join(lines)


# gpt-oss-120b on Groq (docs/HYPOTHESES.md, "Tokens with and without Meko, billed by Groq"): Groq has no endpoint that
# counts a request without running it, so each decision is explained once per condition and the tokens are the ones
# Groq bills. Its list price, $ per million tokens read and written (console.groq.com/docs/model/openai/gpt-oss-120b,
# read on 13 and 14 Dec 2026, as app.py's GROQ_PRICE); the key is a free one.
GROQ_PRICE = {"input": 0.33, "output": 0.71}
GROQ_PAUSE = 65.0              # seconds between requests: the free tier counts tokens a minute
GROQ_JSON = ROOT / "data" / "tokens" / "groq.json"
LIMIT_HEADERS = ("x-ratelimit-limit-tokens", "x-ratelimit-limit-requests")


def tokenizer():
    """gpt-oss's own tokenizer (`o200k_harmony` in tiktoken), or None when tiktoken is not installed: it counts the text
    only, without the chat template, the instructions and the schema Groq adds to every request."""
    try:
        import tiktoken
        return tiktoken.get_encoding("o200k_harmony")
    except Exception:                               # not installed, or its vocabulary cannot be fetched
        return None


def groq_cost(usage: dict) -> float:
    return (usage.get("input_tokens", 0) * GROQ_PRICE["input"]
            + usage.get("output_tokens", 0) * GROQ_PRICE["output"]) / 1e6


def world_records_text() -> tuple[int, int, str]:
    """30 days of records at the size of the measured worlds, all suppliers and channels together."""
    world = generate(WORLD_SEED)
    until = START + timedelta(days=WORLD_DAYS)
    records = [e for e in world.events if START <= e.ts < until]
    text = (f"Records from the company's systems ({len(records)}; record id | when | channel | what | vendor | "
            f"details):\n" + "\n".join(record_line(e) for e in records))
    return len(world.vendors), len(records), text


def measure_groq(reader, pause: float = GROQ_PAUSE, wait=time.sleep, refused: dict | None = None) -> dict:
    """One real explanation per decision and condition, one request at a time; the tokens are what Groq billed. A
    request Groq refuses as too large keeps the tokenizer's count of its text and is not tried again; `refused` is
    where the caller leaves what Groq said it counted against the key's limit, when it says it."""
    enc = tokenizer()
    count_text = (lambda text: len(enc.encode(text))) if enc else (lambda text: None)
    items, runs, first = demo_items(), [], True
    for it in items:
        it["text_tokens"] = {cond: count_text(facts) for cond, facts in it["facts"].items()}
        it["tokens"] = {}
        for cond in CONDITIONS:
            if not first:
                wait(pause)
            first = False
            t0 = time.perf_counter()
            res = reader.explain_facts(it["facts"][cond], it["ids"][cond], it["about"],
                                       system=EXPLAIN_SYSTEM if cond == "meko" else RECORDS_SYSTEM,
                                       exact_ids=cond != "meko")
            billed = res.usage.get("input_tokens") or None
            it["tokens"][cond] = billed
            row = dict(item=it["label"], condition=cond, seconds=round(time.perf_counter() - t0, 1),
                       text_tokens=it["text_tokens"][cond], note=res.note,
                       too_large="(413)" in res.note)
            if refused:
                if row["too_large"]:
                    row.update(refused)
                refused.clear()
            if billed:
                row.update(input_tokens=billed, output_tokens=res.usage.get("output_tokens", 0),
                           cost=round(groq_cost(res.usage), 6), kept=len(res.items), dropped=len(res.dropped),
                           sentences=res.items, dropped_why=[why for _, why in res.dropped])
                if row["text_tokens"] is not None:
                    row["overhead"] = billed - row["text_tokens"]
            runs.append(row)
    sums = {cond: (sum(it["tokens"][cond] for it in items) if all(it["tokens"][cond] for it in items) else None)
            for cond in CONDITIONS}
    every = all(all(it["tokens"].values()) for it in items)
    verdicts = dict(H112=(all(it["tokens"]["meko"] < it["tokens"]["vendor"] < it["tokens"]["all"] for it in items)
                          if every else None),
                    H113=sums["all"] >= 2 * sums["meko"] if sums["all"] and sums["meko"] else None,
                    H114=sums["vendor"] >= 1.25 * sums["meko"] if sums["vendor"] and sums["meko"] else None)
    vendors, records, text = world_records_text()
    over = sorted(r["overhead"] for r in runs if r.get("overhead") is not None and r["condition"] != "meko")
    scale = dict(seed=WORLD_SEED, days=WORLD_DAYS, vendors=vendors, records=records, text_tokens=count_text(text),
                 overhead=over[len(over) // 2] if over else None)
    return dict(when=datetime.now().strftime("%d %b %Y %H:%M"), model=reader.model, engine="Groq",
                tokenizer=enc.name if enc else None, pause=pause,
                items=[{k: v for k, v in it.items() if k not in ("facts", "ids")} for it in items], runs=runs,
                sums=sums, verdicts=verdicts, scale=scale, meko_estimate=meko_estimate(),
                spent_at_list_price=round(sum(r.get("cost", 0) for r in runs), 6))


def _ratio(a, b) -> str:
    return f", {a / b:.1f}×" if a and b else ""


def _counted(r: dict) -> str:
    """What Groq said it counted when it refused a request as too large, if it said it."""
    return (f"Groq counted {r['requested']:,} tokens against the key's {r['limit']:,} a minute"
            if r.get("requested") else "")


def markdown_groq(m: dict) -> str:
    rows = {(r["item"], r["condition"]): r for r in m["runs"]}

    def cell(it, cond, what):
        t = it["tokens"][cond]
        if t:
            return f"{t:,} ({what}{_ratio(t, it['tokens']['meko']) if cond != 'meko' else ''})"
        r, text = rows[(it["label"], cond)], it["text_tokens"][cond]
        counted = f"; {text:,} tokens of text by the tokenizer" if text else ""
        if r["too_large"]:
            return f"too large for the free key ({_counted(r) or r['note']}){counted}"
        return f"no answer ({r['note']}){counted}"

    held = {True: "holds", False: "fails", None: "not tested"}
    lines = ["# Tokens with and without Meko", "",
             f"Generated by `scripts/token_table.py --groq` on {m['when']} (local time), with `{m['model']}` on Groq "
             f"and a free key: each of the demo's five stops explained once from each of three versions of what the "
             f"model could read. The tokens are the ones Groq billed for each request, instructions, chat template "
             f"and the answer's schema included. Hypotheses written before the run: `docs/HYPOTHESES.md` (H112-H114, "
             f"E32).", "",
             f"| Decision | {CONDITIONS['meko']} | {CONDITIONS['vendor']} | {CONDITIONS['all']} |", "|---|---|---|---|"]
    for it in m["items"]:
        r = it["records"]
        lines.append(f"| {it['label']} | {cell(it, 'meko', str(it['signals']) + ' signals')} | "
                     f"{cell(it, 'vendor', str(r['vendor']) + ' records')} | "
                     f"{cell(it, 'all', str(r['all']) + ' records')} |")
    s = m["sums"]
    if any(s.values()):
        lines.append("| **All five** | " + " | ".join(
            (f"**{s[c]:,}**" + (_ratio(s[c], s["meko"]) if c != "meko" else "")) if s[c] else "no sum"
            for c in CONDITIONS) + " |")
    v = m["verdicts"]
    lines += ["", f"- **H112 {held[v['H112']]}:** in each stop, fewer tokens for the trace than for the supplier's "
                  f"records, and fewer for those than for all records.",
              f"- **H113 {held[v['H113']]}:** all records cost at least twice the trace, summed over the five stops.",
              f"- **H114 {held[v['H114']]}:** the supplier's records cost at least 1.25 times the trace, summed."]
    lines += ["", "## What the model answered", "",
              "Kept: sentences that passed the code's checks (every id and number a sentence uses is in what the model "
              "read). Output tokens include the model's reasoning.", "",
              "| Decision | Condition | Input tokens | Of which text | Output tokens | Seconds | At list price | "
              "Sentences kept / dropped |", "|---|---|---|---|---|---|---|---|"]
    for r in m["runs"]:
        if "input_tokens" not in r:
            text = f"{r['text_tokens']:,}" if r["text_tokens"] is not None else ""
            lines.append(f"| {r['item']} | {CONDITIONS[r['condition']]} | | {text} | | {r['seconds']} | | "
                         + "; ".join(filter(None, (r["note"], _counted(r)))) + " |")
            continue
        text = f"{r['text_tokens']:,}" if r["text_tokens"] is not None else ""
        lines.append(f"| {r['item']} | {CONDITIONS[r['condition']]} | {r['input_tokens']:,} | {text} | "
                     f"{r['output_tokens']:,} | {r['seconds']} | ${r['cost']:.5f} | {r['kept']} / {r['dropped']}"
                     + (f" ({r['note']})" if r["note"] else "") + " |")
    over = [r["overhead"] for r in m["runs"] if r.get("overhead") is not None]
    lines += ["", f"At Groq's list price for the model (${GROQ_PRICE['input']:g} per million tokens read and "
                  f"${GROQ_PRICE['output']:g} written, read on 13 and 14 Dec 2026), the {len(m['runs'])} requests "
                  f"come to ${m['spent_at_list_price']:.4f}; the key is a free one."]
    if over:
        lines += ["", f"On top of the text (counted with gpt-oss's own tokenizer, `{m['tokenizer']}`), Groq billed "
                      f"{min(over):,} to {max(over):,} tokens per request: the instructions, the chat template and the "
                      f"answer's schema."]
    if m.get("limits"):
        lines += ["", "What the key allows, as Groq reported it: " + ", ".join(
            f"`{k}` {val}" for k, val in sorted(m["limits"].items())) + "."]
    sc = m["scale"]
    if sc["text_tokens"]:
        extra = f", about {sc['text_tokens'] + sc['overhead']:,} with what Groq adds" if sc["overhead"] else ""
        lines += ["", "## At the size of the measured worlds", "",
                  f"The demo's companies are small. At the size of the measured worlds ({sc['vendors']} suppliers, "
                  f"seed {sc['seed']}), the first {sc['days']} days of records from every channel are "
                  f"{sc['records']:,} records and **{sc['text_tokens']:,} tokens** of text by the tokenizer{extra}: "
                  f"counted, not sent, because one request of the free tier cannot carry them. The trace Meko returns "
                  f"holds one supplier's signals, whatever the size of the company."]
    if m["meko_estimate"]:
        lines += ["", "Meko's own estimate, as its `context_search` returned it in the run recorded on real Meko "
                      "(field `token_savings`): " + "; ".join(json.dumps(x) for x in m["meko_estimate"]) + "."]
    lines += ["", "## How to read it", "",
              "- *With Meko* is what the demo sends: the decision's trace with the signals the agent found, each with "
              "its memory id.",
              "- *Without Meko* there is no trace: the model gets the decision, its rule and raw records, as if the "
              "logs had been joined by supplier (the supplier's records) or not at all (all records).",
              "- Meko's own work (writing, extracting and searching memories) runs on Meko's side and is not counted "
              "here. All data is invented; the demo's decisions are those of the offline simulator, and nothing was "
              "written to Meko or searched in it for this table (`scripts/token_table_meko.py` reads the same traces "
              "back from Meko Cloud).", ""]
    return "\n".join(lines)


# Tokens on real Meko (`scripts/token_table_meko.py`, docs/HYPOTHESES.md H115-H118 and E33): the same five traces,
# each read back from Meko Cloud by the agent's own search, billed by Groq; its section of docs/TOKENS.md follows the
# Groq run's.
MEKO_JSON = ROOT / "data" / "tokens" / "meko_cloud.json"
MEKO_SECTION = "## On real Meko: the five traces, read back from Meko Cloud"
# What each of the second account's datapacks with context searches holds in Payee Sentinel (docs/MEKO_SMOKE.md)
MEKO_DATAPACKS = {
    "sentinel-audit": "Weller's, week 3's live runs: the inbox agent's question about each bank-change email",
    "sentinel-patterns": "Weller's, week 3's live runs: the vendor-master agent's question about a new account or "
                         "device, with the payment policy and the fraud playbook in its knowledge base",
    "consortium": "the first account's, shared with Weller: the same question to the consortium (both accounts' "
                  "searches)",
    "meko_default_datapack": "rounds 20, 22 and 27: the inbox agent's question about each email",
    "sl-probe-c_code": "the probe of Meko's grade, 5 Dec",
    "sl-probe-d_ids": "the probe of Meko's grade, 5 Dec",
    "sl-probe-e_shared": "the probe of Meko's grade, 5 Dec; this run's searches are memory searches",
}


def _held(value) -> str:
    return "holds" if value else "fails" if value is not None else "is not tested (a stop has no answer)"


def _num(x) -> str:
    """A count, or a dash where the tokenizer (tiktoken, optional) was not there to count."""
    return f"{x:,}" if x is not None else "–"


def markdown_meko(m: dict) -> str:
    """docs/TOKENS.md's section on real Meko: what Meko returned at each stop, the trace written from it and what Groq
    billed for it, against the run of 23 Dec at 02:37 (each row keeps that run's figures), and Meko's own metrics."""
    runs = {r["item"]: r for r in m["runs"]}
    v, rows = m["verdicts"], m["rows"]
    lines = [MEKO_SECTION, "",
             f"Generated by `scripts/token_table_meko.py` on {m['when']} (local time), on Meko Cloud's second account "
             f"and with `{m['model']}` on Groq. Hypotheses written before the run: `docs/HYPOTHESES.md` (H115-H118, "
             f"E33).", "",
             f"For each company, a new conversation in the second account's datapack `{m['datapack']}`, which the demo "
             f"does not read, received the memories its run's conversation held, in the same order and with the same "
             f"text and metadata ({m['memories_written']} memories in all). At each stop the agent's own search ran "
             f"once on Meko Cloud: its query, limit 50 and the conversation as `run_id`, as the demo searches since "
             f"12 Dec ({m['memory_searches']} memory searches in all). The demo's own code kept the supplier's signals "
             f"from Meko's reply (`Memory.signals`), `Reader.facts` wrote the trace with Meko's memory ids, and the "
             f"model explained it once: the tokens are the ones Groq billed. The records' columns are those of the run "
             f"of {m['groq_0237']}: their text has not changed.", "",
             "| Decision | Meko held | Meko returned (tokens of text) | The agent kept | The trace from Meko, billed "
             "by Groq | The simulator's trace, billed | The supplier's records | All records |",
             "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        billed, old = runs.get(r["label"], {}).get("input_tokens"), r["at_0237"]
        same = "as on the simulator" if r["same_as_simulator"] else "not the simulator's"
        lines.append(f"| {r['label']} | {r['held']} | {r['returned']} ({_num(r['returned_text_tokens'])}) | "
                     f"{r['kept']} signals, {same} | {f'{billed:,}' if billed else 'no answer'} | {old['meko']:,} | "
                     f"{old['vendor']:,}{_ratio(old['vendor'], billed)} | {old['all']:,}{_ratio(old['all'], billed)} |")
    s = v.get("sums")
    if s:
        text = sum(r["returned_text_tokens"] or 0 for r in rows) or None
        lines.append(f"| **All five** | | {sum(r['returned'] for r in rows)} ({_num(text)}) | "
                     f"{sum(r['kept'] for r in rows)} signals | "
                     f"**{s['meko']:,}** | {s['simulator']:,} | **{s['vendor']:,}**{_ratio(s['vendor'], s['meko'])} | "
                     f"**{s['all']:,}**{_ratio(s['all'], s['meko'])} |")
    gaps = [(abs(runs[r["label"]]["input_tokens"] - r["at_0237"]["meko"]), r["at_0237"]["meko"]) for r in rows
            if runs.get(r["label"], {}).get("input_tokens")]
    widest = max(gaps, key=lambda g: g[0] / g[1]) if gaps else None
    lines += ["",
              f"- **H115 {_held(v['H115'])}:** "
              + ("at each stop Meko returned every memory the run's conversation held, and nothing else."
                 if v["H115"] else "at " + ", ".join(r["label"] for r in rows if not r["every_memory_returned"])
                 + ", Meko's reply was not every memory the run's conversation held, and only those."),
              f"- **H116 {_held(v['H116'])}:** "
              + ("at each stop the agent kept the same signals as on the simulator (type, supplier, time, agent, "
                 "detail and evidence)." if v["H116"] else
                 "the signals kept differ from the simulator's at " + ", ".join(
                     r["label"] for r in rows if not r["same_as_simulator"]) + "."),
              f"- **H117 {_held(v['H117'])}:** each trace from Meko billed within 3 % of the simulator's trace"
              + (f" (the widest gap: {widest[0]} tokens, {100 * widest[0] / widest[1]:.1f} %)." if widest else "."),
              f"- **H118 {_held(v['H118'])}:** with the traces from Meko, fewer tokens at each stop than for the "
              f"supplier's records, and, summed, the supplier's records at least 1.25 times the traces and all records "
              f"at least twice" + (f" ({s['vendor'] / s['meko']:.2f} and {s['all'] / s['meko']:.2f} times)." if s
                                   else "."),
              "", "### What the model answered", "",
              "Kept: sentences that passed the code's checks (every id and number a sentence uses is in what the model "
              "read). Output tokens include the model's reasoning.", "",
              "| Decision | Input tokens | Of which text | Output tokens | Seconds | At list price | "
              "Sentences kept / dropped |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        run = runs.get(r["label"], {})
        if not run.get("input_tokens"):
            lines.append(f"| {r['label']} | | {_num(r['trace_text_tokens'])} | | {run.get('seconds', '')} | | "
                         f"{run.get('note') or 'no answer'} |")
            continue
        lines.append(f"| {r['label']} | {run['input_tokens']:,} | {_num(r['trace_text_tokens'])} | "
                     f"{run['output_tokens']:,} | {run['seconds']} | ${run['cost']:.5f} | {run['kept']} / "
                     f"{run['dropped']} |")
    lines += ["", f"At Groq's list price, the {len(m['runs'])} requests come to ${m['spent_at_list_price']:.4f}; the "
                  f"key is a free one."]
    lines += ["", "### Meko's own numbers", "",
              "`GET /datapacks/{id}/metrics` on Meko Cloud's REST API, read with the second account's key before and "
              "after the run (no search, no portal session): the numbers Meko Cloud's datapack page leads with. Meko "
              "Cloud's MCP server lists no `datapack_metrics`; Meko local's tool of that name gives the same tiles. "
              "Meko estimates what a context search sends at 1,000 tokens a knowledge-base result, 200 a memory and "
              "1,000 for past conversations, against the datapack's whole knowledge base at 1,000 tokens a chunk, or "
              "10,000 when it has none: an estimate, not a count (the formula as Meko local documents Cloud's: "
              "github.com/yugabyte/meko, `src/meko/docs/api.md`). Memory searches, this run's included, add nothing "
              "to it.", "",
              "| The second account's datapack | Its context searches in Payee Sentinel | Context searches Meko "
              "counted | Tokens Meko estimates saved, of its baseline | Results high / mid / low |",
              "|---|---|---|---|---|"]
    after = m["metrics_after"]
    for name, d in sorted(after.items(), key=lambda kv: -(kv[1]["tokens_if_raw_total"] or 0)):
        if not d["total_requests"]:
            continue
        lines.append(f"| `{name}` | {MEKO_DATAPACKS.get(name, '')} | {d['total_requests']:,} | "
                     f"{d['tokens_saved_total']:,} of {d['tokens_if_raw_total']:,} ({100 * d['savings_pct']:.0f} %) | "
                     f"{d['score_high_total']} / {d['score_mid_total']} / {d['score_low_total']} |")
    mine_before, mine_after = m["metrics_before"][m["datapack"]], after[m["datapack"]]
    searched = {day: n["memory"] - mine_before["daily_activity"].get(day, {}).get("memory", 0)
                for day, n in mine_after["daily_activity"].items()}
    days = ", ".join(f"{n} on {day}" for day, n in searched.items() if n)
    lines += ["",
              f"In `{m['datapack']}`, Meko's daily activity counted {sum(searched.values())} more memory searches "
              f"after the run ({days}; Meko's dates), and the datapack went from {mine_before['memory_chunk_count']} "
              f"to {mine_after['memory_chunk_count']} memories. Before the run, Meko's metrics showed "
              f"{m['searches_counted_before']:,} searches in all the second account's datapacks, the shared one "
              f"included.", "",
              "### How to read it", "",
              "- *Meko held* is how many memories the run's conversation held when the agent searched; *Meko returned* "
              "is what Meko sent back. The search returns the run's memories of every supplier: the agent keeps the "
              "supplier's own signals, within 30 days and since its last closed case.",
              "- The other agents' work on Meko (writing, their other searches, the decisions) is not part of this "
              "measure; the demo's live runs do it all.", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None, client=None, groq_client=None) -> int:
    ap = argparse.ArgumentParser(description="Tokens a model reads to explain a decision, with and without Meko.")
    ap.add_argument("--groq", action="store_true", help="gpt-oss-120b on Groq (GROQ_API_KEY, a free key): one real "
                                                        "explanation per decision and condition, the tokens Groq bills")
    ap.add_argument("--pause", type=float, default=GROQ_PAUSE, help="with --groq, seconds between requests")
    ap.add_argument("--run", action="store_true", help="also ask Claude for each explanation (costs money)")
    ap.add_argument("--everything", action="store_true", help="with --run, also explain from all records")
    ap.add_argument("--max-dollars", type=float, default=1.0, help="spending cap for --run (default 1.00)")
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "TOKENS.md")
    ap.add_argument("--json", type=Path, default=None, help="where to keep the raw numbers (default runs/, or "
                                                            "data/tokens/groq.json with --groq)")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")    # a console that cannot show "×" prints "?" instead of failing
    if args.groq:
        return main_groq(args, groq_client)
    if client is None:
        load_env()
        if not os.environ.get("ANTHROPIC_API_KEY"):
            print("This script needs ANTHROPIC_API_KEY (in .env or in the environment). Nothing was run.")
            return 2
        import anthropic
        client = anthropic.Anthropic()
    m = measure(client, args.run, args.everything, args.max_dollars)
    args.out.write_text(markdown(m), encoding="utf-8", newline="\n")
    raw = args.json or ROOT / "runs" / f"tokens-{datetime.now():%Y%m%d-%H%M}.json"
    raw.parent.mkdir(parents=True, exist_ok=True)
    raw.write_text(json.dumps(m, indent=1, ensure_ascii=False, default=str), encoding="utf-8", newline="\n")
    print(markdown(m))
    print(f"Written: {args.out} and {raw}")
    return 0


def main_groq(args, groq_client=None) -> int:
    if groq_client is None:
        load_env()
        if not os.environ.get("GROQ_API_KEY"):
            print("This needs GROQ_API_KEY (in .env or in the environment). Nothing was run.")
            return 2
        groq_client = httpx.Client(timeout=120)
    limits: dict[str, str] = {}
    refused: dict[str, int] = {}

    def keep_limits(response) -> None:
        limits.update({k: response.headers[k] for k in LIMIT_HEADERS if k in response.headers})
        if response.status_code == 413:             # keep the two numbers only: the rest of the message names the
            response.read()                         # account
            found = re.search(r"Limit (\d+), Requested (\d+)", response.text)
            if found:
                refused.update(limit=int(found[1]), requested=int(found[2]))
    groq_client.event_hooks = {"response": [keep_limits]}
    reader = GroqReader(client=groq_client)
    m = measure_groq(reader, pause=args.pause, refused=refused)
    m["limits"] = limits
    doc = args.out.resolve() == (ROOT / "docs" / "TOKENS.md").resolve()     # the page keeps its section on real Meko
    meko = "\n" + markdown_meko(json.loads(MEKO_JSON.read_text(encoding="utf-8"))) if doc and MEKO_JSON.exists() else ""
    args.out.write_text(markdown_groq(m) + meko, encoding="utf-8", newline="\n")
    raw = args.json or GROQ_JSON
    raw.parent.mkdir(parents=True, exist_ok=True)
    raw.write_text(json.dumps(m, indent=1, ensure_ascii=False, default=str) + "\n", encoding="utf-8", newline="\n")
    print(markdown_groq(m))
    print(f"Written: {args.out} and {raw}")
    return 0

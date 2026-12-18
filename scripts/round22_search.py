"""Round 22, step 2: the nearest rule and the doubt rule on the same answers (docs/HYPOTHESES.md, round 22).

    python scripts/round22_search.py      # once, from Fri 18 Dec, on Meko Cloud's second account

The 48 emails of `data/round22/rewrites.json` (`round22_rewrite.py`), each searched once by the inbox agent with one
`context_search` (`limit=5`) on the second account's `meko_default_datapack` (MEKO_API_KEY_2, read from .env; no key is
printed), which holds round 20's 16 confirmed cases. Before any search the script lists the account's datapacks and
stops if that one is missing or holds anything but those 16 memories: the Datapack API's listing must give round 20's
16 texts, each once and nothing else, and no memory may be promoted. It creates, writes and deletes nothing. Meko's
tools need a conversation, so the searches run in one that already exists in that datapack: round 20's inbox agent's
("Round 20: the new emails"), which Meko's `conversation_list` finds and which only reads, or the one `--conversation`
names; the script opens none.

The brakes are round 20's (`round6_meaning.counted_client`, round 13's `Patient` under it): at most 54 memory searches,
the 48 and up to 2 tries again each, every try counted; the run stops before a 55th, and at once if Meko answers 402 or
429 or with an error about a limit or a quota; a request that fails in transit or with 5xx is tried again up to twice.
If the run stops there is no figure: the file says where it stopped.

Both rules read Meko's same answers, with the story's rule (`agents.doubt`): the nearest rule, round 20's, flags an
email when the nearest case is a confirmed scam; the doubt rule flags it too when it is doubtful: the nearest is a
legitimate change, a confirmed scam is also in the top 5, and the margin (the nearest scam's similarity minus the
nearest legitimate change's) is above -0.0620. The local lanes, `exact` and `keywords`, search the same emails at no
Meko cost with the nearest rule (the doubt's threshold is on Meko's scale). The script writes
`data/round22/results.json`: each email's top 5 and margin, both rules' verdicts, H83 and H84 with their counts and
exact 95 % intervals (Clopper-Pearson), E25, the memory searches made and the tries again.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
import importlib.util
import json
import os
import pathlib
import statistics
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from payee_sentinel.agents import DOUBT_AMONG, DOUBT_MARGIN, doubt  # noqa: E402
from payee_sentinel.verify import exact_interval  # noqa: E402

EMAILS = ROOT / "data" / "round22" / "rewrites.json"
OUT = ROOT / "data" / "round22" / "results.json"
ROUND20 = ROOT / "data" / "round20" / "results.json"
DATAPACK = "meko_default_datapack"      # the second account's, where round 20 wrote its 16 cases
CONVERSATION = "Round 20: the new emails"   # where round 20's inbox agent searched (`round6_meaning.meko_lane`)
BRAKE = 54                              # the most memory searches the run may make: 48, and up to 2 tries again each
LIMIT = 5                               # one context_search per email, Meko's top 5
LANGUAGES = ("de", "fr", "it")
KINDS = ("scam", "legitimate")
FIRST_DAY = date(2026, 12, 18)          # nothing runs on Meko before Fri 18 Dec (moved from Wed 23 Dec)


def _script(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


meaning = _script("round6_meaning")     # round 6's cases and lanes, round 20's client with its brakes


def existing_conversation(client, dp: str) -> str:
    """The conversation round 20's inbox agent searched in (`CONVERSATION`), as Meko's `conversation_list` lists the
    datapack's conversations: a read, so the run opens none. Stops (`SystemExit`) when Meko lists none of that title
    or the tool fails; `--conversation` then names one that already exists there."""
    from payee_sentinel.context.meko import MekoError
    try:
        out = client._tool("inbox", "conversation_list", dict(datapack_id=dp), "round 20's conversation")
    except MekoError as e:
        raise SystemExit(f"Meko's conversation_list failed ({str(e)[:200]}): pass --conversation, one that already "
                         f"exists in {DATAPACK}") from e
    if isinstance(out, dict):           # the list, under whichever key Meko gives it
        out = next((out[k] for k in ("conversations", "items", "results", "data") if isinstance(out.get(k), list)), [])
    found = [c for c in (out if isinstance(out, list) else []) if isinstance(c, dict) and c.get("title") == CONVERSATION
             and (c.get("conversation_id") or c.get("id"))]
    if not found:
        raise SystemExit(f"Meko lists no conversation titled {CONVERSATION!r} in {DATAPACK}: pass --conversation, one "
                         f"that already exists there")
    return str(found[0].get("conversation_id") or found[0].get("id"))


def check_datapack(client, cases: list[dict], conversation: str | None = None
                   ) -> tuple[str, str, dict[str, str], dict]:
    """Before any search: the account's datapacks, listed; `DATAPACK` must be there and hold round 20's 16 cases and
    nothing else (each case's text once in the Datapack API's listing, no other memory, none promoted). Stops
    (`SystemExit`) otherwise, having searched nothing. Without `conversation`, the one round 20's inbox agent searched
    in (`existing_conversation`). Returns the datapack's id, the conversation, memory id -> case, and what was
    listed."""
    listed = client._rest("GET", "/datapacks?limit=100")
    items = listed.get("items", []) if isinstance(listed, dict) else listed or []
    datapacks = {i.get("datapack_name"): i.get("datapack_id") for i in items}
    if DATAPACK not in datapacks:
        raise SystemExit(f"{DATAPACK} is not in the second account: stop before any search; no datapack is created")
    dp = datapacks[DATAPACK]
    conversation = conversation or existing_conversation(client, dp)
    by_text = {c["text"]: c["case"] for c in cases}
    memories = client.memory_list(dp, conversation, "inbox")
    ids = {m.id: by_text[m.text] for m in memories if m.text in by_text}
    others = len(memories) - len(ids)
    if others or len(memories) != len(cases) or sorted(ids.values()) != sorted(by_text.values()):
        raise SystemExit(f"{DATAPACK} holds {len(memories)} memories, {len(set(ids.values()))} of round 20's "
                         f"{len(cases)} cases and {others} other: stop before any search")
    promoted = client.promoted_list(dp, conversation, "inbox")
    if promoted:
        raise SystemExit(f"{DATAPACK} holds {len(promoted)} promoted memories: stop before any search")
    return dp, conversation, ids, dict(datapacks=len(datapacks), memories=len(memories), cases=len(set(ids.values())),
                                       promoted=len(promoted))


def meko_lane(client, dp: str, conversation: str, ids: dict[str, str], log: list):
    """Round 20's search, unchanged but for the conversation, which already exists: one `context_search` per email
    by the inbox agent, Meko's top 5, each case once, its similarity to four places."""
    def search(text: str) -> tuple[list[tuple[str, float]], dict]:
        res = client.context_search(dp, conversation, "inbox", text, limit=LIMIT)
        ranked, seen = [], set()
        for h in res["memory"]:
            case = ids.get(h.id) or (h.metadata or {}).get("case")
            if case and case not in seen:
                seen.add(case)
                ranked.append((case, round(h.score, 4)))
        extra = dict(client.last_search, foreign=[h.id for h in res["memory"]
                                                  if not (ids.get(h.id) or (h.metadata or {}).get("case"))])
        log.append(dict(query=text[:80], ranked=ranked, **extra))
        return ranked, extra
    return search


def margin_of(ranked: list, label: dict[str, str]) -> tuple[bool, float | None]:
    """The doubt rule on one answer (`agents.doubt`): whether it is doubtful, and its margin (None when the top 5 lack
    a confirmed scam or a legitimate change)."""
    return doubt((label[case], score) for case, score in ranked)


def row_of(q: dict, lanes: dict, label: dict[str, str]) -> dict:
    """One email: each lane's top 5 and the nearest rule (round 20's row), and in Meko's lane the margin, whether it is
    doubtful and the doubt rule's verdict (flagged or doubtful)."""
    row = {k: q.get(k) for k in ("id", "source", "label", "style", "overlap4")}
    for name, search in lanes.items():
        out = search(q["text"])
        ranked, extra = out if isinstance(out, tuple) and len(out) == 2 and isinstance(out[1], dict) else (out, {})
        top = ranked[0][0] if ranked else None
        row[name] = dict(ranked=ranked[:DOUBT_AMONG], top=top, flagged=bool(top and label[top] == "scam"),
                         own_first=top == q["source"], **({"quality": extra.get("quality")} if extra else {}))
        if name == "meko":
            doubtful, margin = margin_of(ranked, label)
            row[name].update(margin=margin, doubtful=doubtful, doubt_rule=row[name]["flagged"] or doubtful)
    return row


def share(k: int, n: int) -> dict:
    """k of n, with its exact 95 % interval (Clopper-Pearson), to four places."""
    low, high = exact_interval(k, n)
    return dict(k=k, n=n, low=round(low, 4), high=round(high, 4))


def counts(rows: list[dict]) -> dict:
    """Round 22's counts on Meko's lane: the doubt on the legitimate changes, the nearest rule's false alarms (counted
    apart, as in round 20), and the scams each rule stops."""
    legit = [r for r in rows if r["label"] == "legitimate"]
    scams = [r for r in rows if r["label"] == "scam"]
    return dict(doubt_on_legitimate=share(sum(r["meko"]["doubtful"] for r in legit), len(legit)),
                false_alarms_nearest=share(sum(r["meko"]["flagged"] for r in legit), len(legit)),
                scams_nearest=share(sum(r["meko"]["flagged"] for r in scams), len(scams)),
                scams_doubt_rule=share(sum(r["meko"]["doubt_rule"] for r in scams), len(scams)))


def verdicts(rows: list[dict]) -> dict:
    """H83 (the doubt fires on at most 1 of the 24 legitimate changes) and H84 (the doubt rule stops more of the 24
    scam versions than the nearest rule alone); the rule stays only if both hold."""
    assert Counter(r["label"] for r in rows) == {"scam": 24, "legitimate": 24}
    c = counts(rows)
    h83 = c["doubt_on_legitimate"]["k"] <= 1
    h84 = c["scams_doubt_rule"]["k"] > c["scams_nearest"]["k"]
    return {"H83": dict(holds=h83, doubt_on_legitimate=c["doubt_on_legitimate"]["k"], of=24,
                        false_alarms_nearest=c["false_alarms_nearest"]["k"]),
            "H84": dict(holds=h84, nearest=c["scams_nearest"]["k"], doubt_rule=c["scams_doubt_rule"]["k"], of=24),
            "rule_stays": h83 and h84}


def e25(rows: list[dict], label: dict[str, str], round20: list[dict]) -> dict:
    """E25 (exploratory): every email's margin per language and kind; each rule per language; the margins of the same
    cases in round 20, with their channel, against round 22, without it; the keywords lane."""
    before = {r["id"]: r for r in round20}
    by = lambda lang, kind: [r for r in rows if r["style"] == lang and r["label"] == kind]  # noqa: E731
    return dict(
        margins={f"{lang}/{kind}": {r["id"]: r["meko"]["margin"] for r in by(lang, kind)}
                 for lang in LANGUAGES for kind in KINDS},
        rules={lang: {kind: dict(n=len(by(lang, kind)), nearest=sum(r["meko"]["flagged"] for r in by(lang, kind)),
                                 doubtful=sum(r["meko"]["doubtful"] for r in by(lang, kind)),
                                 doubt_rule=sum(r["meko"]["doubt_rule"] for r in by(lang, kind)))
                      for kind in KINDS} for lang in LANGUAGES},
        round20={r["id"]: dict(round20=margin_of(before[r["id"]]["meko"]["ranked"], label)[1] if r["id"] in before
                               else None, round22=r["meko"]["margin"]) for r in rows},
        keywords={kind: dict(n=sum(r["label"] == kind for r in rows),
                             flagged=sum(r["keywords"]["flagged"] for r in rows if r["label"] == kind),
                             own_first=sum(r["keywords"]["own_first"] for r in rows if r["label"] == kind))
                  for kind in KINDS})


def run(client, conversation: str | None = None, emails: list[dict] | None = None) -> dict:
    """Round 22 on `client` (round 20's counted client of the second account): the datapack's check, then one search
    per email in each lane. Returns what goes in the results file; when a brake or an error stops the run, it says
    where, with no figure."""
    cases = meaning.confirmed_cases()
    label = {c["case"]: c["label"] for c in cases}
    emails = meaning.new_emails(22) if emails is None else emails
    lanes = {"exact": meaning.exact_lane(cases), "keywords": meaning.keyword_lane(cases)}
    dp, conversation, ids, listed = check_datapack(client, cases, conversation)   # stops here if it is not as written
    log, rows, stopped = [], [], None
    lanes["meko"] = meko_lane(client, dp, conversation, ids, log)
    try:
        for q in emails:
            rows.append(row_of(q, lanes, label))
            print(q["id"], "meko:", rows[-1]["meko"]["top"], rows[-1]["meko"]["margin"], flush=True)
    except Exception as e:      # a brake, or anything else: no figure; keep what was asked and answered
        stopped = f"{type(e).__name__}: {str(e)[:300]}"
    out = dict(ran_at=time.strftime("%Y-%m-%d %H:%M %Z"), account=2, datapack=DATAPACK, conversation=conversation,
               listed=listed, brake=BRAKE,
               limit=LIMIT, threshold=DOUBT_MARGIN, memory_searches=client.searches, retries=list(client.retries))
    if stopped:
        return dict(out, stopped=stopped, emails_searched=len(rows), rows=rows, meko_log=log)
    lat = [c.latency_ms for c in client.calls if c.tool == "context_search"]
    round20 = json.loads(ROUND20.read_text(encoding="utf-8"))["rows"]
    return dict(out, stopped=None, emails_searched=len(rows), verdicts=verdicts(rows), counts=counts(rows),
                e25=e25(rows, label, round20), meko_calls=Counter(c.tool for c in client.calls),
                context_search_ms=dict(median=statistics.median(lat), max=max(lat)) if lat else None,
                cases={c["case"]: dict(label=c["label"], kind=c["kind"], text=c["text"]) for c in cases},
                rows=rows, meko_log=log)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Round 22 on Meko Cloud's second account, once")
    ap.add_argument("--conversation", help="a conversation that already exists in meko_default_datapack, when Meko "
                    "lists none of round 20's: the run opens none")
    args = ap.parse_args(argv)
    if OUT.exists():
        sys.exit(f"{OUT.name} exists: round 22 runs once")
    if date.today() < FIRST_DAY:
        sys.exit("nothing runs on Meko before Fri 18 Dec (docs/HYPOTHESES.md, round 22, its date moved)")
    if not EMAILS.exists():
        sys.exit(f"{EMAILS.relative_to(ROOT)} is missing: scripts/round22_rewrite.py writes it, before any search")
    emails = meaning.new_emails(22)            # data/round22/rewrites.json, committed before any search
    if sorted(Counter((e["label"], e["style"]) for e in emails).values()) != [8] * 6:
        sys.exit("data/round22/rewrites.json should hold 8 scams and 8 legitimate changes in each of de, fr and it")
    from payee_sentinel.context import load_env, meko
    load_env()
    assert not meko.LOCAL, "round 22 runs on Meko Cloud: unset MEKO_MCP_URL and MEKO_API_URL"
    key = os.environ.get("MEKO_API_KEY_2", "")
    if not key.startswith("mko_tkn_") or key == os.environ.get("MEKO_API_KEY"):
        sys.exit("MEKO_API_KEY_2 (the second account) is not in .env (it starts with mko_tkn_)")
    client, _ = meaning.counted_client(key, BRAKE)
    out = run(client, args.conversation, emails)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(f"written {OUT.relative_to(ROOT)}: {out['emails_searched']} emails, {out['memory_searches']} memory searches "
          f"of the {BRAKE} allowed, {len(out['retries'])} tried again")
    if out["stopped"]:
        print(f"STOPPED: {out['stopped']}: no figure")
        return 1
    print(json.dumps(out["verdicts"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Round 27, step 2: the searches (docs/HYPOTHESES.md, round 27, and its amendment of 19 Dec).

    python scripts/round27_search.py      # once, from the clone that holds the keys, after the freeze

The valid versions of `data/round27/rewrites.json` (`round27_rewrite.py`), less those the read-through marked as
failed, are each searched once in every lane. Each is read as rounds 6 and 20 read an email: "Subject: " and the
subject, then the body, with its values filled in. The file is frozen: the script stops if its SHA-256 is not `FROZEN`,
the hash given in the freeze's commit message.

The lanes are untouched:
- `exact`: a table looked up by IBAN, phone or supplier name;
- `keywords`: round 6's BM25 over the 16 cases;
- `meko`: one `context_search` with `limit=5` by the inbox agent, on the second account's `meko_default_datapack`, with
  round 22's check of the datapack and round 20's conversation (MEKO_API_KEY_2, read from .env; no key is printed);
- `vectors`: multilingual-e5-small with exact cosine, from runs/e5-small (downloaded on 18 Dec; not in the repo).
The nearest confirmed case decides, and no threshold is tuned. E27 also reads `keywords` without the "Subject" label
on the email, and round 22's doubt rule on Meko's answers.

The brakes are round 20's counted client: at most 80 memory searches, every try counted. The run stops before an 81st,
and at once if Meko answers 402 or 429 or with an error about a limit or a quota. A request that fails in transit or
with 5xx is tried again up to twice. If the run stops there is no figure, and the file says where it stopped. The
script writes `data/round27/results.json`.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import importlib.util
import json
import os
import pathlib
import statistics
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

EMAILS = ROOT / "data" / "round27" / "rewrites.json"
FACTS = ROOT / "data" / "round27" / "facts.json"
OUT = ROOT / "data" / "round27" / "results.json"
VECTORS = ROOT / "runs" / "e5-small"
# the SHA-256 of rewrites.json at the freeze, as its commit message gives it (frozen on 20 Dec)
FROZEN = "7dd6a68c97a123e32851017c7a8a9455c2e19c9ea25ff0b3d1fdf8ab44650b5c"
BRAKE = 80                        # the most memory searches the run may make
ARMS = ("P", "E")
KINDS = ("scam", "legitimate")
MIN_VALID = 14                    # an arm is measured with at least 14 valid versions of each kind
LANES = ("exact", "keywords", "keywords_no_label", "vectors", "meko")


def _script(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


meaning = _script("round6_meaning")     # round 6's cases and lanes, round 20's client with its brakes
r22 = _script("round22_search")         # round 22's check of the datapack, its conversation, Meko's lane and the doubt


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def emails_to_search(data: dict) -> list[dict]:
    """The valid versions, less those the read-through marked as failed, as each lane reads them."""
    marked = data.get("read_through", {}).get("failed", {})
    return [dict(id=e["id"], source=e["case"], label=e["label"], style=e["arm"], overlap4=e["overlap4_round6"],
                 text=f"Subject: {e['subject']}\n\n{meaning.fill(e['body'], e['fill'])}")
            for e in data["emails"] if e["id"] not in marked]


def fact_cases() -> set[str]:
    """The cases that keep facts (S1, S4, S7, S8, L1, L3, L5, L7): E27's split."""
    return {k for k, v in json.loads(FACTS.read_text(encoding="utf-8"))["facts"].items() if v}


def tally(rows: list[dict], lane: str) -> dict:
    return dict(n=len(rows), flagged=sum(r[lane]["flagged"] for r in rows),
                own_first=sum(r[lane]["own_first"] for r in rows))


def verdicts(rows: list[dict]) -> dict:
    """H101 (P) and H102 (E): Meko flags all but at most 2 of the arm's valid versions of scams and at most 1 of its
    legitimate changes. H103: in E, `keywords` flags at least 14 versions of scams and at least 6 of legitimate changes.
    An arm with fewer than 14 valid versions of either kind is not tested."""
    n = Counter((r["style"], r["label"]) for r in rows)
    pick = lambda arm, kind: [r for r in rows if r["style"] == arm and r["label"] == kind]  # noqa: E731
    out = {}
    for arm, h in (("P", "H101"), ("E", "H102"), ("E", "H103")):
        ns, nl = n[(arm, "scam")], n[(arm, "legitimate")]
        if ns < MIN_VALID or nl < MIN_VALID:
            out[h] = dict(tested=False, valid_scams=ns, valid_legitimate=nl)
            continue
        lane = "keywords" if h == "H103" else "meko"
        fs, fl = tally(pick(arm, "scam"), lane)["flagged"], tally(pick(arm, "legitimate"), lane)["flagged"]
        holds = (fs >= 14 and fl >= 6) if h == "H103" else (fs >= ns - 2 and fl <= 1)
        out[h] = dict(tested=True, holds=holds, lane=lane, scams_flagged=fs, of_scams=ns, legitimate_flagged=fl,
                      of_legitimate=nl)
    return out


def e27(rows: list[dict], data: dict, client) -> dict:
    """E27 (exploratory): every lane per arm and kind, and split between the cases that keep facts and those that keep
    none; Meko's match_quality, margins and doubt rule; the failed and rejected versions with their reasons; round 6's
    overlap4; the Groq requests and tokens and Meko's times."""
    facts = fact_cases()
    pick = lambda arm, kind, group=None: [r for r in rows if r["style"] == arm and r["label"] == kind and (  # noqa: E731
        group is None or (r["source"] in facts) == (group == "keeps_facts"))]
    lat = [c.latency_ms for c in client.calls if c.tool == "context_search"]
    per_arm = lambda items, arm: [x for x in items if x["arm"] == arm]  # noqa: E731
    return dict(
        lanes={arm: {kind: {lane: tally(pick(arm, kind), lane) for lane in LANES} for kind in KINDS} for arm in ARMS},
        split={arm: {group: {kind: {lane: tally(pick(arm, kind, group), lane) for lane in LANES} for kind in KINDS}
                     for group in ("keeps_facts", "keeps_none")} for arm in ARMS},
        meko=dict(quality={arm: {kind: dict(Counter(str(r["meko"].get("quality")) for r in pick(arm, kind)))
                                 for kind in KINDS} for arm in ARMS},
                  margins={r["id"]: r["meko"]["margin"] for r in rows},
                  doubt_rule={arm: {kind: dict(doubtful=sum(r["meko"]["doubtful"] for r in pick(arm, kind)),
                                               flagged=sum(r["meko"]["doubt_rule"] for r in pick(arm, kind)))
                                    for kind in KINDS} for arm in ARMS},
                  context_search_ms=dict(median=statistics.median(lat), max=max(lat)) if lat else None),
        overlap4_round6={r["id"]: r["overlap4"] for r in rows},
        failed={arm: per_arm(data["failed"], arm) for arm in ARMS},
        read_through=data.get("read_through"),
        rejected={arm: dict(n=len(per_arm(data["rejected"], arm)),
                            reasons=dict(Counter(x.split(":")[0] for r in per_arm(data["rejected"], arm)
                                                 for x in r["reasons"]))) for arm in ARMS},
        groq=dict(requests={arm: sum(r["arm"] == arm for r in data["requests"]) for arm in ARMS},
                  tokens=sum((r.get("usage") or {}).get("total_tokens", 0) for r in data["requests"]),
                  first_attempt=data.get("first_attempt")))


def run(client, data: dict, conversation: str | None = None) -> dict:
    """Round 27 on `client` (round 20's counted client of the second account): the datapack's check, then one search
    per email in each lane. Returns what goes in the results file; when a brake or an error stops the run, it says
    where, with no figure."""
    cases = meaning.confirmed_cases()
    label = {c["case"]: c["label"] for c in cases}
    emails = emails_to_search(data)
    kw = meaning.keyword_lane(cases)
    lanes = {"exact": meaning.exact_lane(cases), "keywords": kw,
             "keywords_no_label": lambda text: kw(text.removeprefix("Subject: ")),
             "vectors": meaning.vector_lane(cases, str(VECTORS))}
    dp, conversation, ids, listed = r22.check_datapack(client, cases, conversation)   # stops here if not as written
    log, rows, stopped = [], [], None
    lanes["meko"] = r22.meko_lane(client, dp, conversation, ids, log)
    try:
        for q in emails:
            rows.append(r22.row_of(q, lanes, label))
            print(q["id"], "meko:", rows[-1]["meko"]["top"], rows[-1]["meko"]["margin"], flush=True)
    except Exception as e:      # a brake, or anything else: no figure; keep what was asked and answered
        stopped = f"{type(e).__name__}: {str(e)[:300]}"
    out = dict(ran_at=time.strftime("%Y-%m-%d %H:%M %Z"), account=2, datapack=r22.DATAPACK, conversation=conversation,
               listed=listed, brake=BRAKE, limit=r22.LIMIT, threshold=r22.DOUBT_MARGIN, rewrites_sha256=FROZEN,
               memory_searches=client.searches, retries=list(client.retries))
    if stopped:
        return dict(out, stopped=stopped, emails_searched=len(rows), rows=rows, meko_log=log)
    return dict(out, stopped=None, emails_searched=len(rows), verdicts=verdicts(rows), e27=e27(rows, data, client),
                meko_calls=Counter(c.tool for c in client.calls), rows=rows, meko_log=log)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Round 27 on Meko Cloud's second account, once")
    ap.add_argument("--conversation", help="a conversation that already exists in meko_default_datapack, when Meko "
                    "lists none of round 20's: the run opens none")
    args = ap.parse_args(argv)
    if OUT.exists():
        sys.exit(f"{OUT.name} exists: round 27 runs once")
    if not FROZEN or not EMAILS.exists() or sha256(EMAILS) != FROZEN:
        sys.exit(f"data/round27/{EMAILS.name} is not the frozen file (SHA-256 {FROZEN}): no search")
    if not (VECTORS / "model.onnx").exists():
        sys.exit(f"{VECTORS} holds no model.onnx: the vector lane is missing, no search")
    data = json.loads(EMAILS.read_text(encoding="utf-8"))
    emails = emails_to_search(data)
    if len(emails) > BRAKE:
        sys.exit(f"{len(emails)} emails to search, more than the brake of {BRAKE}")
    from payee_sentinel.context import load_env, meko
    load_env()
    assert not meko.LOCAL, "round 27 runs on Meko Cloud: unset MEKO_MCP_URL and MEKO_API_URL"
    key = os.environ.get("MEKO_API_KEY_2", "")
    if not key.startswith("mko_tkn_") or key == os.environ.get("MEKO_API_KEY"):
        sys.exit("MEKO_API_KEY_2 (the second account) is not in .env (it starts with mko_tkn_)")
    client, _ = meaning.counted_client(key, BRAKE)
    out = run(client, data, args.conversation)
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

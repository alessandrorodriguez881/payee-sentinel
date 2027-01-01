"""Round 6, step 2: the nearest confirmed case decides (docs/HYPOTHESES.md, round 6).

    python scripts/round6_meaning.py --self-check                 # offline: each confirmed email must find itself
    python scripts/round6_meaning.py --lanes exact,keywords,meko --datapack meko_default_datapack \
        --out data/round6/results.json                             # the run on real Meko (MEKO_API_KEY), once

The 16 confirmed cases get invented values of their own (supplier, signature, IBAN, phone); every rewrite has others
(`data/round6/rewrites.json`). Three lanes search the same cases with the same 64 emails, one search per email:
`exact` (a table looked up by IBAN, phone or supplier name), `keywords` (BM25 full-text search with Snowball stemming,
as a SQL table with full-text search) and `meko` (one `context_search` on a datapack holding the cases as memories).
If the top-ranked case is a confirmed scam, the email is flagged.

Round 15 adds `vectors`, a vector table as pgvector would hold it, on round 7's emails:
    python scripts/round6_meaning.py --round 7 --lanes exact,keywords,vectors --model <folder> \
        --out data/round15/results.json

Round 20 (H76-H79): round 6's cases and 112 new emails in seven languages (`data/round20/rewrites.json`), on Meko Cloud's
second account (MEKO_API_KEY_2, read from .env; no key is printed), in a datapack that must exist and be empty: it
creates none and deletes nothing, and stops before a 121st memory search or at once on an error about a quota.
    python scripts/round6_meaning.py --round 20 --account 2 --lanes exact,keywords,meko \
        --datapack meko_default_datapack --out data/round20/results.json          # once
    python scripts/round6_meaning.py --round 20 --lanes exact,keywords,vectors --model <folder> \
        --out data/round20/vectors.json                                            # H79, after it, offline
"""
from __future__ import annotations

import argparse
import json
import math
import os
import pathlib
import random
import re
import statistics
import sys
import time
from collections import Counter

import snowballstemmer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from payee_sentinel.scenario import fictional_iban  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "round6"
K1, B = 1.2, 0.75
LANGUAGES_20 = ("de", "es", "fr", "it", "nl", "pl", "pt")   # round 20's seven languages (round 7: en, de, es)
BRAKE_20 = 120                                              # round 20: the most memory searches the run may make
# The confirmed cases' own values: no first name, trade or person here appears in a rewrite (round6_rewrite.py).
CONFIRMED = {
    "S1": ("Nordwind Logistik GmbH", "Petra Albers"), "S2": ("Bergmann Verpackung GmbH", "Uwe Krenz"),
    "S3": ("Sonnfeld Maschinenbau GmbH", "Karin Ott"), "S4": ("Hagedorn Baustoffe KG", "Rolf Wendt"),
    "S5": ("Kessler Antriebstechnik AG", "Dr. Ingrid Maurer"), "S6": ("Weller Laborbedarf GmbH", "Sabine Pohl"),
    "S7": ("Ostwald Chemie GmbH", "Martin Gerber"), "S8": ("Brenner Textil GmbH", "Heike Lindner"),
    "L1": ("Marschner Feinmechanik GmbH", "Jan Ebert"), "L2": ("Tannberg Papier AG", "Monika Haas"),
    "L3": ("Rehbein Armaturen GmbH", "Klaus Dietz"), "L4": ("Wiesner Glas GmbH", "Birgit Lang"),
    "L5": ("Hollmann Stahlhandel GmbH", "Gerd Pfeiffer"), "L6": ("Sauter Medizintechnik GmbH", "Ute Brandl"),
    "L7": ("Polaris Bürotechnik Sp. z o.o.", "Agnieszka Nowak"), "L8": ("Ritter Lacke GmbH", "Thomas Zeller"),
}
STOP = set("""a about above after again against all am an and any are as at be because been before being below between
both but by can could did do does doing down during each few for from further had has have having he her here hers
herself him himself his how i if in into is it its itself just me more most my myself no nor not now of off on once only
or other our ours ourselves out over own same she should so some such than that the their theirs them themselves then
there these they this those through to too under until up very was we were what when where which while who whom why will
with would you your yours yourself yourselves""".split())   # the Snowball project's English stop words
STEM = snowballstemmer.stemmer("english")          # for round 27's script, which runs alone: `tokens` makes its own


def fill(text: str, values: dict) -> str:
    for k, v in values.items():
        text = text.replace(f"[{k}]", v)
    return text


def confirmed_cases() -> list[dict]:
    cases = json.loads((DATA / "sources.json").read_text(encoding="utf-8"))["cases"]
    for i, c in enumerate(cases):
        rng = random.Random(600 + i)
        vendor, signer = CONFIRMED[c["case"]]
        c["fill"] = {"VENDOR": vendor, "SIGNER": signer, "IBAN": fictional_iban(rng, "PL" if c["case"] == "L7" else "DE"),
                     "PHONE": f"+49 171 39200{i:02d}"}     # a Drama Number: never given to anyone (tests/test_text.py)
        c["text"] = f"Subject: {c['subject']}\n\n{fill(c['body'], c['fill'])}"
    return cases


def new_emails(round_: int = 6) -> list[dict]:
    emails = json.loads((ROOT / "data" / f"round{round_}" / "rewrites.json").read_text(encoding="utf-8"))["emails"]
    for e in emails:
        e["text"] = f"Subject: {e['subject']}\n\n{fill(e['body'], e['fill'])}"
    return emails


# ---------- lane: exact ----------
def exact_lane(cases: list[dict]):
    keys = {}
    for c in cases:
        for k in ("IBAN", "PHONE", "VENDOR"):
            keys[re.sub(r"\s", "", c["fill"][k]).lower()] = c["case"]

    def search(text: str) -> list[tuple[str, float]]:
        flat = re.sub(r"\s", "", text).lower()
        hits = Counter(case for key, case in keys.items() if key in flat)
        return [(case, float(n)) for case, n in hits.most_common()]
    return search


# ---------- lane: keywords ----------
def tokens(text: str, stem: bool = True, min_len: int = 1) -> list[str]:
    words = [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP and len(w) >= min_len]
    # a stemmer of its own each time: it keeps its place in the word, and two visitors of the demo may search at once
    return snowballstemmer.stemmer("english").stemWords(words) if stem else words


def keyword_lane(cases: list[dict], stem: bool = True, min_len: int = 1):
    """BM25 over the confirmed cases. As pre-registered it keeps one-letter words (`min_len=1`); `min_len=2` drops
    them, as round 20's note does (docs/RESULTS.md, H78; `keyword_flags`)."""
    docs = {c["case"]: Counter(tokens(c["text"], stem, min_len)) for c in cases}
    lengths = {k: sum(d.values()) for k, d in docs.items()}
    avg = sum(lengths.values()) / len(lengths)
    df = Counter(t for d in docs.values() for t in d)
    n = len(docs)
    idf = {t: math.log((n - f + 0.5) / (f + 0.5) + 1) for t, f in df.items()}

    def search(text: str) -> list[tuple[str, float]]:
        q = set(tokens(text, stem, min_len))
        scores = {k: sum(idf[t] * d[t] * (K1 + 1) / (d[t] + K1 * (1 - B + B * lengths[k] / avg))
                         for t in q if t in d) for k, d in docs.items()}
        return [(k, round(s, 4)) for k, s in sorted(scores.items(), key=lambda x: -x[1]) if s > 0]
    return search


def keyword_flags(round_: int = 20, min_len: int = 1) -> dict:
    """The keyword lane on a round's new emails, offline: how many of each label it flags (its nearest case is a
    confirmed scam). On round 20's, 41 scams and 9 false alarms as pre-registered, as data/round20/results.json has
    them, and 52 and 13 without one-letter words (`min_len=2`): the README, the demo and DETAILS give both."""
    ids = keyword_flagged(round_, min_len)
    flagged = {"scam": 0, "legitimate": 0}
    for e in new_emails(round_):
        flagged[e["label"]] += e["id"] in ids
    return flagged


def keyword_flagged(round_: int = 20, min_len: int = 1) -> list[str]:
    """Which of those emails the keyword lane flags, by id: with `min_len=2`, data/round20/scene.json."""
    cases = confirmed_cases()
    label = {c["case"]: c["label"] for c in cases}
    search = keyword_lane(cases, min_len=min_len)
    return [e["id"] for e in new_emails(round_) if (r := search(e["text"])) and label[r[0][0]] == "scam"]


# ---------- lane: vectors (round 15) ----------
def vector_lane(cases: list[dict], model_dir: str):
    """A vector table, as Postgres with pgvector would hold it: multilingual-e5-small (its official ONNX export, on the
    CPU), every text prefixed with "query: " (the model card's advice for symmetric tasks), mean pooling and L2
    normalisation, then the exact nearest neighbour by cosine (what pgvector returns without an approximate index)."""
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer
    folder = pathlib.Path(model_dir)
    tok = Tokenizer.from_file(str(folder / "tokenizer.json"))
    tok.enable_truncation(512)
    session = ort.InferenceSession(str(folder / "model.onnx"), providers=["CPUExecutionProvider"])

    def embed(text: str):
        enc = tok.encode("query: " + text)
        ids = np.array([enc.ids], dtype=np.int64)
        mask = np.array([enc.attention_mask], dtype=np.int64)
        hidden = session.run(None, {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)})[0]
        v = (hidden[0] * mask[0][:, None]).sum(axis=0) / mask[0].sum()
        return v / np.linalg.norm(v)

    table = {c["case"]: embed(c["text"]) for c in cases}

    def search(text: str) -> list[tuple[str, float]]:
        q = embed(text)
        return sorted(((k, round(float(q @ v), 4)) for k, v in table.items()), key=lambda x: -x[1])
    return search


# ---------- lane: meko ----------
def counted_client(key: str, brake: int, transport=None):
    """Round 20: Meko Cloud on the second account, with round 13's brakes (`Patient`): it stops at once on 402, 429 or
    an error about a limit or a quota; a request that fails in transit or with 5xx is tried again up to twice; and
    every try of a search, those tries included, counts against `brake`: it stops before the next one."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("round13_cloud", ROOT / "scripts" / "round13_cloud.py")
    cloud = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cloud)
    from payee_sentinel.context import meko

    class Counted(cloud.Patient):
        WAITS = (5, 15)

        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            self.searches = 0                   # tries of context_search and memory_search, retries included
            self.brake = brake

        def _rpc(self, method, params=None):
            if method == "tools/call" and (params or {}).get("name") in ("context_search", "memory_search"):
                return self._again(self._search_try, method, params)
            return super()._rpc(method, params)

        def _search_try(self, method, params):
            if self.searches >= self.brake:
                raise cloud.Brake(f"{self.searches} memory searches made, the most this run may make")
            self.searches += 1
            return meko.MekoClient._rpc(self, method, params)

        def _tool(self, agent_id, name, args, summary=""):
            try:
                return super()._tool(agent_id, name, args, summary)
            except meko.MekoError as e:         # a tool's own error about a limit or a quota stops the run too
                if cloud.QUOTA.search(str(e)):
                    raise cloud.Brake(f"Meko answered: {str(e)[:200]}") from e
                raise

    return Counted(api_key=key, timeout=120.0, transport=transport), cloud


def meko_lane(cases: list[dict], datapack: str, log: list, reuse: bool = False, store=None, dp: str | None = None,
              round_: int = 6):
    """`reuse` (round 7): the confirmed cases are already memories in the datapack (round 6 wrote them); they are
    matched by their text, and nothing is written. Round 20 passes its own client and a datapack it found empty."""
    from payee_sentinel.context.meko import MekoClient, _items
    if store is None:
        store = MekoClient()
        dp = store.ensure_datapack(datapack, "Round 6: bank-change emails an analyst confirmed, searched by meaning")
    ids: dict[str, str] = {}
    if reuse:
        by_text = {c["text"]: c["case"] for c in cases}
        for item in _items(store._rest("GET", f"/memories?datapack_id={dp}&limit=100")):
            if item.get("data") in by_text:
                ids[str(item["id"])] = by_text[item["data"]]
        if sorted(set(ids.values())) != sorted(by_text.values()):
            raise SystemExit(f"meko: only {len(set(ids.values()))} of the {len(cases)} cases are in {datapack}")
        conv_i = store.conversation_create(dp, "inbox", "Round 7: the new emails")
        print(f"meko: reusing {len(ids)} memories for {len(cases)} cases", flush=True)
    else:
        conv_a = store.conversation_create(dp, "auditor", f"Round {round_}: the confirmed cases")
        conv_i = store.conversation_create(dp, "inbox", f"Round {round_}: the new emails")
        for c in cases:
            for mid in store.memory_add(dp, conv_a, "auditor", c["text"],
                                        metadata={"round": round_, "case": c["case"], "label": c["label"]}):
                ids[mid] = c["case"]
        print(f"meko: {len(ids)} memories written for {len(cases)} cases", flush=True)

    def search(text: str) -> tuple[list[tuple[str, float]], dict]:
        res = store.context_search(dp, conv_i, "inbox", text, limit=5)
        ranked, seen = [], set()
        for h in res["memory"]:
            case = ids.get(h.id) or (h.metadata or {}).get("case")
            if case and case not in seen:
                seen.add(case)
                ranked.append((case, round(h.score, 4)))
        extra = dict(store.last_search, foreign=[h.id for h in res["memory"] if not (ids.get(h.id) or
                                                                                      (h.metadata or {}).get("case"))])
        log.append(dict(query=text[:80], ranked=ranked, **extra))
        return ranked, extra

    if reuse:
        return search, store
    if round_ == 20:
        indexed_20(store, dp, conv_i, cases[0]["text"], ids, log)
        return search, store
    time.sleep(20)                                   # let Meko index the memories, then check at most 3 times
    for attempt in range(3):
        ranked, _ = search(cases[0]["text"])
        if ranked:
            break
        time.sleep(30)
    else:
        raise SystemExit("meko: the memories are not searchable yet; nothing else was searched")
    return search, store


def indexed_20(store, dp: str, conv: str, query: str, ids: dict[str, str], log: list):
    """Round 20's check that the cases are searchable, within the 3 searches written before the run: it waits 60 s,
    then asks for as many memories as were written (30 at most) and looks for every one of them, up to three times,
    30 s apart. If Meko refuses that size (not a quota: those stop the run), the next tries ask for 5, as round 6 did.
    If not every case comes back, the run goes on and its log says so (E20): a case missing from the search could
    only cost Meko recognitions and add false alarms, so it cannot make a hypothesis hold that would fail."""
    import httpx
    from payee_sentinel.context.meko import MekoError
    time.sleep(60)
    want, limit = set(ids), min(len(ids), 30)
    for attempt in range(1, 4):
        try:
            got = {h.id for h in store.context_search(dp, conv, "inbox", query, limit=limit)["memory"]}
        except (MekoError, httpx.HTTPStatusError) as e:
            log.append(dict(check=attempt, limit=limit, error=str(e)[:200]))
            limit = 5
            continue
        log.append(dict(check=attempt, limit=limit, returned=len(got), ours=len(got & want),
                        cases=len({ids[i] for i in got & want}), **store.last_search))
        if want <= got or (len(got) == limit and got <= want):
            break                                    # every memory written, or as many as were asked for, all ours
        if attempt < 3:
            time.sleep(30)


def round20_meko(cases: list[dict], datapack: str, log: list, brake: int):
    """Round 20 on Meko Cloud's second account: the datapack must exist and hold no memory, promoted or not (round
    13's `ready`: it creates none), then the lane writes the cases and searches as in round 6."""
    from payee_sentinel.context import load_env, meko
    load_env()
    assert not meko.LOCAL, "round 20 runs on Meko Cloud: unset MEKO_MCP_URL and MEKO_API_URL"
    key = os.environ.get("MEKO_API_KEY_2", "")
    if not key.startswith("mko_tkn_"):
        raise SystemExit("MEKO_API_KEY_2 is not in .env (it starts with mko_tkn_)")
    client, cloud = counted_client(key, brake)
    dp = cloud.ready(client, {"cases": datapack}, ("cases",))["cases"]
    return meko_lane(cases, datapack, log, store=client, dp=dp, round_=20)


def flagged_20(rows: list[dict], lane: str, label: str) -> int:
    return sum(r[lane]["flagged"] for r in rows if r["label"] == label)


def verdicts_20(rows: list[dict], meko_rows: list[dict] | None = None) -> dict:
    """H76-H78 from the Meko run's rows; H79 when the rows also hold the vector lane (`meko_rows`: the Meko run's
    rows, for the vector lane run after it, offline)."""
    meko_rows = meko_rows or rows
    n = Counter(r["label"] for r in meko_rows)
    assert n == {"scam": 56, "legitimate": 56}, n
    m_s, m_l = flagged_20(meko_rows, "meko", "scam"), flagged_20(meko_rows, "meko", "legitimate")
    out = {}
    if "keywords" in meko_rows[0] and meko_rows is rows:
        k_s = flagged_20(rows, "keywords", "scam")
        out = {"H76": dict(holds=m_s >= 50, meko=m_s, of=56), "H77": dict(holds=m_l <= 3, meko=m_l, of=56),
               "H78": dict(holds=m_s - k_s >= 10, meko=m_s, keywords=k_s)}
    if "vectors" in rows[0]:
        assert [r["id"] for r in rows] == [r["id"] for r in meko_rows]
        v_s, v_l = flagged_20(rows, "vectors", "scam"), flagged_20(rows, "vectors", "legitimate")
        out["H79"] = dict(holds=abs(v_s - m_s) <= 3 and abs(v_l - m_l) <= 3, vectors=dict(scams=v_s, legitimate=v_l),
                          meko=dict(scams=m_s, legitimate=m_l))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lanes", default="exact,keywords")
    ap.add_argument("--datapack", default="sentinel-meaning")
    ap.add_argument("--self-check", action="store_true", help="query with the confirmed emails themselves")
    ap.add_argument("--round", type=int, default=6, choices=(6, 7, 20),
                    help="7: the new emails of round 7; 20: those of round 20")
    ap.add_argument("--account", type=int, default=1, choices=(1, 2), help="round 20 runs on the second account")
    ap.add_argument("--brake", type=int, default=BRAKE_20, help="round 20: the most memory searches the run may make")
    ap.add_argument("--reuse", action="store_true", help="the cases are already memories in the datapack")
    ap.add_argument("--model", help="round 15: the folder with multilingual-e5-small's model.onnx and tokenizer.json")
    ap.add_argument("--out")
    args = ap.parse_args()
    cases = confirmed_cases()
    label = {c["case"]: c["label"] for c in cases}
    queries = ([dict(id=c["case"], source=c["case"], label=c["label"], style="self", text=c["text"], overlap4=None)
                for c in cases] if args.self_check else new_emails(args.round))
    lanes = {"exact": exact_lane(cases), "keywords": keyword_lane(cases), "keywords_nostem": keyword_lane(cases, False)}
    meko_log: list = []
    store, rows, stopped = None, [], None
    if "vectors" in args.lanes.split(","):
        lanes["vectors"] = vector_lane(cases, args.model)
    if "meko" in args.lanes.split(",") and args.round == 20 and args.account != 2:
        raise SystemExit("round 20 runs on the second account: --account 2")
    try:
        if "meko" in args.lanes.split(",") and args.round == 20:
            lanes["meko"], store = round20_meko(cases, args.datapack, meko_log, args.brake)
        elif "meko" in args.lanes.split(","):
            lanes["meko"], store = meko_lane(cases, args.datapack, meko_log, reuse=args.reuse)
        for q in queries:
            row = {k: q.get(k) for k in ("id", "source", "label", "style", "overlap4")}
            for name, search in lanes.items():
                out = search(q["text"])
                ranked, extra = out if isinstance(out, tuple) and len(out) == 2 and isinstance(out[1], dict) else (
                    out, {})
                top = ranked[0][0] if ranked else None
                row[name] = dict(ranked=ranked[:5], top=top, flagged=bool(top and label[top] == "scam"),
                                 own_first=top == q["source"], **({"quality": extra.get("quality")} if extra else {}))
            rows.append(row)
            if "meko" in lanes:
                print(q["id"], "meko:", row["meko"]["top"], row["meko"].get("quality"), flush=True)
    except Exception as e:
        if not (args.round == 20 and store is not None):
            raise
        stopped = f"{type(e).__name__}: {str(e)[:300]}"   # no figure: keep what was asked and answered, and say where
    if stopped:
        if args.out:
            pathlib.Path(args.out).write_text(json.dumps(dict(
                ran_at=time.strftime("%Y-%m-%d %H:%M %Z"), datapack=args.datapack, account=args.account,
                stopped=stopped, emails_searched=len(rows), memory_searches=store.searches, retries=store.retries,
                rows=rows, meko_log=meko_log), ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
        raise SystemExit(f"stopped after {len(rows)} emails and {store.searches} memory searches: {stopped}")

    groups = [(s, lab) for s in ("heavy", "light", "self", "en", *LANGUAGES_20) for lab in ("scam", "legitimate")]
    summary = {}
    for name in lanes:
        for style, lab in groups:
            sel = [r for r in rows if r["style"] == style and r["label"] == lab]
            if sel:
                summary[f"{name}/{style}/{lab}"] = dict(n=len(sel), flagged=sum(r[name]["flagged"] for r in sel),
                                                         own_first=sum(r[name]["own_first"] for r in sel))
    for key, v in summary.items():
        print(f"{key:34s} n={v['n']:2d} flagged={v['flagged']:2d} own case first={v['own_first']:2d}")
    verdicts = {}
    g = lambda lane, style, lab, k: summary[f"{lane}/{style}/{lab}"][k]  # noqa: E731
    if args.round == 20 and not args.self_check and "meko" in lanes:
        verdicts = verdicts_20(rows)
        print(json.dumps(verdicts))
    elif args.round == 20 and not args.self_check and "vectors" in lanes:
        meko20 = json.loads((ROOT / "data" / "round20" / "results.json").read_text(encoding="utf-8"))["rows"]
        verdicts = verdicts_20(rows, meko20)
        print(json.dumps(verdicts))
    elif args.round == 7 and not args.self_check and "vectors" in lanes:
        meko7 = json.loads((ROOT / "data" / "round7" / "results.json").read_text(encoding="utf-8"))["summary"]
        m = lambda style, lab, k: meko7[f"meko/{style}/{lab}"][k]  # noqa: E731
        both = lambda f, lab, k: f("de", lab, k) + f("es", lab, k)  # noqa: E731
        v = lambda style, lab, k: g("vectors", style, lab, k)  # noqa: E731
        columns = {"english scams flagged": (v("en", "scam", "flagged"), m("en", "scam", "flagged")),
                   "english legitimate flagged": (v("en", "legitimate", "flagged"), m("en", "legitimate", "flagged")),
                   "german and spanish scams flagged": (both(v, "scam", "flagged"), both(m, "scam", "flagged")),
                   "german and spanish legitimate flagged": (both(v, "legitimate", "flagged"),
                                                             both(m, "legitimate", "flagged")),
                   "german and spanish source case first": (both(v, "scam", "own_first") + both(v, "legitimate", "own_first"),
                                                            both(m, "scam", "own_first") + both(m, "legitimate", "own_first"))}
        verdicts = {"H48": dict(holds=columns["german and spanish scams flagged"][0] >= 26
                                and columns["german and spanish legitimate flagged"][0] <= 6),
                    "H49": dict(holds=all(abs(a - b) <= 3 for a, b in columns.values()),
                                columns={k: dict(vectors=a, meko_round7=b) for k, (a, b) in columns.items()})}
        print(json.dumps(verdicts))
    elif args.round == 7 and not args.self_check and "meko" in lanes:
        m_s = g("meko", "de", "scam", "flagged") + g("meko", "es", "scam", "flagged")
        k_s = g("keywords", "de", "scam", "flagged") + g("keywords", "es", "scam", "flagged")
        m_l = g("meko", "de", "legitimate", "flagged") + g("meko", "es", "legitimate", "flagged")
        k_en = g("keywords", "en", "scam", "flagged")
        verdicts = {"H21": dict(holds=m_s >= 26 and m_s - k_s >= 8, meko=m_s, keywords=k_s),
                    "H22": dict(holds=m_l <= 6, meko=m_l,
                                keywords=g("keywords", "de", "legitimate", "flagged") +
                                g("keywords", "es", "legitimate", "flagged")),
                    "H23": dict(holds=k_en >= 14, keywords_english_scams=k_en)}
        print(json.dumps(verdicts))
    elif not args.self_check and "meko" in lanes:
        m_s, k_s = g("meko", "heavy", "scam", "flagged"), g("keywords", "heavy", "scam", "flagged")
        m_l, k_l = g("meko", "heavy", "legitimate", "flagged"), g("keywords", "heavy", "legitimate", "flagged")
        light = g("keywords", "light", "scam", "own_first") + g("keywords", "light", "legitimate", "own_first")
        verdicts = {"H18": dict(holds=m_s >= 20 and m_s - k_s >= 4, meko=m_s, keywords=k_s),
                    "H19": dict(holds=m_l <= 4 and m_l - k_l <= 1, meko=m_l, keywords=k_l),
                    "H20": dict(holds=light >= 14, keywords_own_first_light=light)}
        print(json.dumps(verdicts))
    if args.out:
        calls = store.calls if store else []
        lat = [c.latency_ms for c in calls if c.tool == "context_search"]
        pathlib.Path(args.out).write_text(json.dumps(dict(
            ran_at=time.strftime("%Y-%m-%d %H:%M %Z"), datapack=args.datapack, summary=summary, verdicts=verdicts,
            **(dict(account=args.account, memory_searches=store.searches, retries=store.retries)
               if args.round == 20 and store is not None else {}),
            meko_calls=Counter(c.tool for c in calls), context_search_ms=dict(
                median=statistics.median(lat), max=max(lat)) if lat else None,
            cases={c["case"]: dict(label=c["label"], kind=c["kind"], text=c["text"]) for c in cases},
            rows=rows, meko_log=meko_log), ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
        print("written", args.out)


if __name__ == "__main__":
    main()

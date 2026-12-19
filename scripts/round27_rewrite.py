"""Round 27, step 1: known scams told again in English without their phrasing (docs/HYPOTHESES.md, round 27, with its
amendment of 19 Dec).

Run once, from the clone that holds the keys:  python scripts/round27_rewrite.py
(reads GROQ_API_KEY from .env through load_env; prints no key; writes data/round27/rewrites.json)

Two arms on round 6's 16 confirmed cases, two versions of each case in each arm, asked for in one request as round 6
did. Arm P is round 6's heavy prompt asking for two versions instead of three. Arm E is the same prompt, and also none
of the words the `keywords` lane indexes for the 16 cases (the list is in the prompt). Since the amendment, every
request also lists the four-word sequences of its case. Every version is checked here, before any search:
  1. no four-word sequence shared with its case (subject and body; a placeholder ends a sequence);
  2. every placeholder of its case and every fact of data/round27/facts.json, as written;
  3. in E only, no token of its own text (placeholders taken out; the `keywords` lane's tokenizer) in the lane's index
     of the 16 cases, except the tokens of its own case's facts.
A version that fails is asked for again, and the new request names the check it failed and what failed it. Each case
and arm gets up to two requests first, each asking only for the versions still missing. The requests left of the 100
(the first attempt used 19) go to third requests, in the order S1-P, L1-P, S1-E, L1-E, S2-P and so on. A request that
Groq refuses for a rate limit is sent again after the wait; only answered requests count. A version still missing at
the end is a failed rewrite, published in its arm. Every rejected version is kept with its reasons.

Each new email gets its own values: a supplier (a name of round 6's list, a trade word of round 6's list without its
legal form, and one of four legal forms no case uses), a signer of round 6's lists, an IBAN with a bank code no bank has
and, in L6, a Drama Number of the Frankfurt block in national form. A draw is repeated until none of its tokens is in
the keyword index. Both arms get the same values for the same case and version.

If Groq's daily limit stops the run, what was written is kept in rewrites.partial.json and the next run goes on from
there. Since the operational note of 19 Dec, every reply Groq gives with another error is kept under `errors`, with
organisation ids hidden: an answer that fails Groq's own format check counts as a request that returned no version,
and any other error stops the run. A request that gets no reply at all (the connection fails or is cut, as when the
laptop sleeps) counts nothing: the run stops as after a daily limit, and the relauncher asks again 15 minutes later. The read-through and the freeze come after this script (docs/HYPOTHESES.md, round 27).
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import random
import re
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from payee_sentinel.scenario import fictional_iban  # noqa: E402
import round6_meaning as m6  # noqa: E402
import round6_rewrite as r6  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "round27"
OUT = DATA / "rewrites.json"
PARTIAL = OUT.with_suffix(".partial.json")
FIRST = DATA / "first_attempt.json"   # the first attempt, stopped by hand after 19 requests (the amendment)
URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = r6.MODEL
SEED = 27
VERSIONS = 2
MAIN = 2                         # requests for each case and arm before any third request
BUDGET = 100                     # Groq requests in all, the first attempt's included
FIRST_ATTEMPT = 19
REASONING = "medium"             # low in the first attempt
ARMS = ("P", "E")
FORMS = ("OHG", "SE", "UG", "KGaA")   # legal forms no confirmed case uses
PHONE_BLOCK = "069 90009 "       # the Frankfurt Drama Number block (+49 69 90009 000-999), in national form

TWICE = "Rewrite the email below twice, as two different people from the same company would write it."
ONCE = "Rewrite the email below once, as one more person from the same company would write it."
TWO = (("Rewrite the email below three times, as three different people from the same company would write it. Each "
        "version", "Rewrite the email below twice, as two different people from the same company would write it. Each "
        "version"),)
SEQUENCES = ("None of these four-word sequences of the original may appear in your versions, in the subject or the "
             "body (a placeholder such as [VENDOR] ends a sequence): ")


def heavy_twice() -> str:
    """Round 6's heavy prompt, asking for two versions instead of three: the only change."""
    prompt = r6.HEAVY
    for old, new in TWO:
        assert prompt.count(old) == 1, old
        prompt = prompt.replace(old, new)
    return prompt


PROMPT_P = heavy_twice()


def index_terms(cases: list[dict]) -> set[str]:
    """The `keywords` lane's index of the 16 cases: every stem it holds (round 6's tokenizer, on the texts it reads)."""
    return set().union(*(set(m6.tokens(c["text"])) for c in cases))


def own_text(subject: str, body: str) -> str:
    """A version's own words: its subject and body, with its placeholders taken out."""
    return f"{subject}\n{r6.PLACEHOLDER.sub(' ', body)}"


def sequences(text: str) -> list[str]:
    """The four-word sequences of a text in reading order, as round 6's `words` reads words, except that a placeholder
    ends a sequence: the words on either side of [VENDOR] are not a phrase copied from the case (the amendment)."""
    out: list[str] = []
    for part in r6.PLACEHOLDER.split(text):
        w = re.findall(r"[a-z0-9']+", part.lower())
        out += [" ".join(w[i:i + 4]) for i in range(len(w) - 3)]
    return list(dict.fromkeys(out))


def banned_words(cases: list[dict], index: set[str]) -> list[str]:
    """The words given to the model in arm E: every word of the cases' own wording whose stem is in the index, and
    "subject" (the label the lane reads on every email). Numbers are left to the prompt's own sentence."""
    seen = set()
    for c in cases:
        for w in re.findall(r"[a-z]+", own_text(c["subject"], c["body"]).lower()):
            if w not in m6.STOP and m6.STEM.stemWord(w) in index:
                seen.add(w)
    return sorted(seen | {"subject"})


def prompt_e(words: list[str]) -> str:
    return (PROMPT_P + " Do not use any of these words, in any form (other forms of the same word count too): "
            + ", ".join(words) + ". Do not write any number other than those of the original.")


def facts_of() -> dict[str, list[str]]:
    return json.loads((DATA / "facts.json").read_text(encoding="utf-8"))["facts"]


def checks(v: dict, case: dict, arm: str, facts: list[str], index: set[str]) -> list[str]:
    """What a version fails: an empty list when it passes."""
    reasons = []
    source = f"{case['subject']}\n{case['body']}"
    text = f"{v['subject']}\n{v['body']}"
    mine = set(sequences(text))
    shared = [g for g in sequences(source) if g in mine]
    if shared:
        reasons.append("four-word sequences of the original: " + "; ".join(f'"{g}"' for g in shared))
    missing = [p for p in sorted(set(r6.PLACEHOLDER.findall(case["body"]))) if p not in v["body"]]
    if missing:
        reasons.append("placeholders missing: " + ", ".join(missing))
    lost = [f for f in facts if f not in text]
    if lost:
        reasons.append("facts not kept as written: " + "; ".join(f'"{f}"' for f in lost))
    if arm == "E":
        allowed = set().union(*(set(m6.tokens(f)) for f in facts)) if facts else set()
        used = sorted({t for t in m6.tokens(own_text(v["subject"], v["body"])) if t in index and t not in allowed})
        if used:
            words = sorted({w for w in re.findall(r"[a-z0-9]+", own_text(v["subject"], v["body"]).lower())
                            if w not in m6.STOP and m6.STEM.stemWord(w) in used})
            reasons.append("words the keyword table holds: " + ", ".join(words))
    return reasons


def draw_values(cases: list[dict], index: set[str]) -> dict[str, dict]:
    """The invented values of each new email, fixed by the seed alone, the same in both arms."""
    rng = random.Random(SEED)
    trades = [t.rsplit(" ", 1)[0] for t in r6.TRADE]
    used_v, used_s, out, phone = set(), set(), {}, 0
    clean = lambda s: not (set(m6.tokens(s)) & index)  # noqa: E731
    for c in cases:
        for n in range(1, VERSIONS + 1):
            while True:
                vendor = f"{rng.choice(r6.FIRST)} {rng.choice(trades)} {rng.choice(FORMS)}"
                if vendor not in used_v and clean(vendor):
                    break
            while True:
                signer = f"{rng.choice(r6.GIVEN)} {rng.choice(r6.FAMILY)}"
                if signer not in used_s and clean(signer):
                    break
            while True:
                iban = fictional_iban(rng, "PL" if c["case"] == "L7" else "DE")
                if clean(iban):
                    break
            used_v.add(vendor)
            used_s.add(signer)
            values = {"VENDOR": vendor, "SIGNER": signer, "IBAN": iban}
            if "[PHONE]" in c["body"]:
                values["PHONE"] = f"{PHONE_BLOCK}{phone:03d}"
                phone += 1
                assert clean(values["PHONE"])
            out[f"{c['case']}-{n}"] = values
    return out


def pair_order(cases: list[dict]) -> list[tuple[dict, str]]:
    """S1-P, L1-P, S1-E, L1-E, S2-P and so on: if the requests run out, scams and legitimate changes and both arms
    lose alike."""
    scams = [c for c in cases if c["label"] == "scam"]
    legit = [c for c in cases if c["label"] != "scam"]
    assert len(scams) == len(legit)
    return [(c, arm) for s, l in zip(scams, legit) for arm in ARMS for c in (s, l)]


def user_message(prompt: str, case: dict, want: int, feedback: list[str]) -> str:
    ask_for = prompt if want == VERSIONS else prompt.replace(TWICE, ONCE)
    source = f"{case['subject']}\n{case['body']}"
    user = (f"{ask_for}\n\nSubject: {case['subject']}\n\n{case['body']}\n\n"
            + SEQUENCES + "; ".join(f'"{g}"' for g in sequences(source)) + ".")
    if feedback:
        user += ("\n\nEarlier versions were rejected for these reasons; avoid them:\n" + "\n".join(f"- {f}" for f in feedback))
    return user


def ask(client, key: str, prompt: str, case: dict, want: int, feedback: list[str]) -> tuple[list[dict], dict]:
    payload = dict(model=MODEL, temperature=1, seed=SEED, max_completion_tokens=6000, reasoning_effort=REASONING,
                   messages=[{"role": "system", "content": r6.SYSTEM},
                             {"role": "user", "content": user_message(prompt, case, want, feedback)}],
                   response_format={"type": "json_schema",
                                    "json_schema": {"name": "rewrites", "strict": True, "schema": r6.SCHEMA}})
    import httpx
    while True:
        try:
            r = client.post(URL, json=payload, headers={"Authorization": f"Bearer {key}"})
        except httpx.TransportError as e:     # no reply from Groq: nothing to count (the note of 19 Dec, item 5)
            raise NoReply(f"{type(e).__name__}: {str(e)[:200]}") from e
        if r.status_code == 429:
            text = r.text.lower()
            if "per day" in text or "tokens per day" in text or "(tpd)" in text or "(rpd)" in text:
                raise DailyLimit(r.text[:300])
            time.sleep(min(90.0, float(r.headers.get("retry-after") or 15)))
            continue
        if r.status_code >= 400:
            raise GroqError(r.status_code, ORG.sub("org_[hidden]", r.text))
        body = r.json()
        return json.loads(body["choices"][0]["message"]["content"])["versions"], body.get("usage", {})


class DailyLimit(RuntimeError):
    pass


class NoReply(RuntimeError):
    pass


ORG = re.compile(r"org_[A-Za-z0-9]+")


class GroqError(RuntimeError):
    """Groq answered with an error other than a rate limit; `reply` is its whole reply, organisation ids hidden."""

    def __init__(self, status: int, reply: str):
        super().__init__(f"{status}: {reply[:300]}")
        self.status, self.reply = status, reply

    @property
    def format_check(self) -> bool:
        """Groq's own check of structured output failed: the model answered, but not in the schema asked for."""
        try:
            return json.loads(self.reply)["error"]["code"] == "json_validate_failed"
        except (ValueError, KeyError, TypeError):
            return False


def run(client, key: str, state: dict | None = None) -> dict:
    cases = m6.confirmed_cases()
    index = index_terms(cases)
    words = banned_words(cases, index)
    facts = facts_of()
    values = draw_values(cases, index)
    prompts = {"P": PROMPT_P, "E": prompt_e(words)}
    order = pair_order(cases)
    state = state or {"pairs": {}, "rejected": [], "requests": []}
    state.setdefault("errors", [])
    budget = BUDGET - FIRST_ATTEMPT

    def turn(c: dict, arm: str, upto: int) -> None:
        pair = state["pairs"].setdefault(f"{c['case']}-{arm}", {"kept": [], "feedback": [], "n": 0})
        while len(pair["kept"]) < VERSIONS and pair["n"] < upto and len(state["requests"]) < budget:
            want = VERSIONS - len(pair["kept"])
            try:
                versions, usage = ask(client, key, prompts[arm], c, want, pair["feedback"])
            except GroqError as e:      # the operational note of 19 Dec: every such reply is kept
                state["errors"].append({"case": c["case"], "arm": arm, "n": pair["n"] + 1, "status": e.status,
                                        "format_check": e.format_check, "reply": e.reply})
                PARTIAL.write_text(json.dumps(state, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
                if not e.format_check:
                    raise
                versions, usage = [], {}
            pair["n"] += 1
            n = pair["n"]
            state["requests"].append({"case": c["case"], "arm": arm, "n": n, "asked": want,
                                      "returned": len(versions), "usage": usage})
            feedback = []
            for v in versions:
                reasons = checks(v, c, arm, facts[c["case"]], index)
                if not reasons and len(pair["kept"]) < VERSIONS:
                    pair["kept"].append({"subject": v["subject"], "body": v["body"], "request": n})
                else:
                    reasons = reasons or ["more versions than asked for"]
                    state["rejected"].append({"case": c["case"], "arm": arm, "request": n,
                                              "subject": v["subject"], "body": v["body"], "reasons": reasons})
                    feedback += reasons
            if len(versions) < want and not feedback:
                feedback = [f"only {len(versions)} of the {want} versions asked for came back"]
            pair["feedback"] = feedback
            PARTIAL.write_text(json.dumps(state, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    for c, arm in order:            # the main pass: up to MAIN requests for each case and arm
        turn(c, arm, MAIN)
    for c, arm in order:            # then third requests, in the same order, while the budget lasts
        turn(c, arm, MAIN + 1)
    by = {c["case"]: c for c in cases}
    state["emails"], state["failed"] = [], []
    for arm in ARMS:
        for c in cases:
            pair = state["pairs"][f"{c['case']}-{arm}"]
            source = f"{c['subject']}\n{c['body']}"
            for i, v in enumerate(pair["kept"], 1):
                state["emails"].append({"id": f"{c['case']}-{arm}-{i}", "case": c["case"], "label": c["label"],
                                        "kind": c["kind"], "arm": arm, "version": i, **v,
                                        "overlap4_round6": r6.overlap4(f"{v['subject']}\n{v['body']}", source),
                                        "fill": values[f"{c['case']}-{i}"]})
            for i in range(len(pair["kept"]) + 1, VERSIONS + 1):
                state["failed"].append({"case": c["case"], "arm": arm, "version": i,
                                        "reason": f"no version passed the checks in {pair['n']} requests"})
    assert set(by) == {e["case"] for e in state["emails"]} | {f["case"] for f in state["failed"]}
    first = FIRST.read_bytes() if FIRST.exists() else b""
    state.update({
        "about": ("Round 27 (docs/HYPOTHESES.md, with its amendment of 19 Dec): round 6's 16 cases told again in "
                  "English by gpt-oss-120b on Groq, in two arms (P: no four-word sequence of the original; E: also "
                  "none of the keyword lane's words), two versions per case and arm, checked before any search. "
                  "Rejected versions and failed rewrites are kept. The read-through's marks are added before the file "
                  "is frozen. The first attempt, stopped after 19 requests, is in first_attempt.json; none of its "
                  "versions is used here. Replies Groq gave with an error are kept under errors (operational note "
                  "of 19 Dec): an answer that failed Groq's format check counts as a request with no version, and "
                  "the request of 19 Dec at 20:16, answered 400 before replies were kept, counts as S5-E's first."),
        "model": MODEL,
        "settings": {"temperature": 1, "seed": SEED, "reasoning_effort": REASONING, "max_completion_tokens": 6000,
                     "requests_per_case_and_arm_first": MAIN, "requests_per_case_and_arm_at_most": MAIN + 1,
                     "requests_in_all_with_the_first_attempt": BUDGET},
        "first_attempt": {"file": "data/round27/first_attempt.json", "requests": FIRST_ATTEMPT,
                          "sha256": hashlib.sha256(first).hexdigest() if first else None},
        "prompts": prompts, "sequences_sentence": SEQUENCES, "system": r6.SYSTEM, "index_terms": len(index),
        "banned_words": words,
    })
    return state


def main() -> int:
    import httpx
    import os
    from payee_sentinel.context import load_env
    load_env()
    key = os.environ.get("GROQ_API_KEY", "")
    if not key:
        print("No GROQ_API_KEY in the environment (.env): nothing asked.")
        return 1
    if not FIRST.exists():
        print(f"{FIRST.relative_to(ROOT)} is missing: the amended run starts only after the first attempt is published.")
        return 1
    DATA.mkdir(parents=True, exist_ok=True)
    state = json.loads(PARTIAL.read_text(encoding="utf-8")) if PARTIAL.exists() else None
    if state is not None and "pairs" not in state:
        print(f"{PARTIAL.name} is from the first attempt (published as {FIRST.name}): move it away; nothing asked.")
        return 1
    with httpx.Client(timeout=180) as client:
        try:
            state = run(client, key, state)
        except DailyLimit as e:
            print(f"Groq's daily limit stopped the run; what was written is in {PARTIAL.name}. {e}")
            return 2
        except NoReply as e:
            print(f"No reply from Groq ({e}): nothing is counted, and the next run asks again from {PARTIAL.name}.")
            return 2
        except GroqError as e:
            print(f"Groq answered {e.status}; its reply is kept in {PARTIAL.name}, under errors, and the run stops. "
                  f"{e.reply[:300]}")
            return 1
    OUT.write_text(json.dumps(state, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    PARTIAL.unlink(missing_ok=True)
    valid = {a: sum(1 for e in state["emails"] if e["arm"] == a) for a in ARMS}
    print(f"Wrote {OUT.relative_to(ROOT)}: valid versions {valid}, failed {len(state['failed'])}, rejected "
          f"{len(state['rejected'])}, requests {len(state['requests'])} (+{FIRST_ATTEMPT} in the first attempt).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

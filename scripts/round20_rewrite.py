"""Round 20, step 1: the same trick in seven languages (docs/HYPOTHESES.md, round 20).

Run once:  python scripts/round20_rewrite.py   (reads GROQ_API_KEY from .env; prints no key;
                                                writes data/round20/rewrites.json)

For every confirmed email of round 6 and each of seven languages of the SEPA area (German, Spanish, French, Italian,
Dutch, Polish and Portuguese), OpenAI's gpt-oss-120b on Groq writes one version for a new victim of the same trick,
with round 7's prompt asking for one version instead of two: the same request and tone, new invoice numbers, dates,
deadlines, amounts, bank and partner names. Placeholders in square brackets stay; each new email then gets invented
values of its own (supplier, signature, an IBAN with a bank code no bank has, and a Drama Number as its phone). The
versions are kept as written. If Groq stops the run with its daily limit, the versions written so far are kept in
`rewrites.partial.json` and the next run asks only for the rest.
"""
from __future__ import annotations

import json
import os
import pathlib
import random
import sys
import time

import httpx

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from payee_sentinel.context import load_env  # noqa: E402
from payee_sentinel.scenario import fictional_iban  # noqa: E402
from round6_rewrite import FAMILY, GIVEN, PLACEHOLDER, overlap4  # noqa: E402
import round7_rewrite as r7  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
SOURCES = ROOT / "data" / "round6" / "sources.json"
OUT = ROOT / "data" / "round20" / "rewrites.json"
PARTIAL = OUT.with_suffix(".partial.json")
MODEL = r7.MODEL
LANGUAGES = {"de": "German", "es": "Spanish", "fr": "French", "it": "Italian", "nl": "Dutch", "pl": "Polish",
             "pt": "Portuguese"}
IBAN_COUNTRY = {"de": "DE", "es": "LT", "fr": "FR", "it": "IT", "nl": "NL", "pl": "PL", "pt": "LT"}  # round 7: es LT
SYSTEM = r7.SYSTEM
ONE_VERSION = (("in {language}, twice, as two different people would write it.", "in {language}."),
               ("Give each version a subject line.", "Give it a subject line."))


def one_version(prompt: str) -> str:
    """Round 7's prompt, asking for one version instead of two: the only change."""
    for old, new in ONE_VERSION:
        assert prompt.count(old) == 1, old
        prompt = prompt.replace(old, new)
    return prompt


PROMPT = one_version(r7.PROMPT)


def fills(cases: list[dict]) -> dict[str, dict]:
    """The invented values of each new email, fixed by the seed alone: a supplier and a signer drawn without
    replacement, an IBAN with a bank code no bank has, and a Drama Number from the Berlin landline block (the first of
    `DRAMA_LANDLINE` in tests/test_text.py), which no other round uses."""
    rng = random.Random(20)
    keys = [(c["case"], lang) for c in cases for lang in LANGUAGES]
    vendors = rng.sample([f"{f} {t}" for f in r7.FIRST for t in r7.TRADE], len(keys))
    signers = rng.sample([f"{g} {f}" for g in GIVEN for f in FAMILY], len(keys))
    out = {}
    for i, (case, lang) in enumerate(keys):
        country = "PL" if case == "L7" else IBAN_COUNTRY[lang]
        out[f"{case}-{lang}"] = {"VENDOR": vendors[i], "SIGNER": signers[i], "IBAN": fictional_iban(rng, country),
                                 "PHONE": f"+49 30 23125{i:03d}"}
    return out


def ask(client: httpx.Client, key: str, prompt: str, subject: str, body: str) -> list[dict]:
    payload = dict(model=MODEL, temperature=1, seed=20, max_completion_tokens=6000, reasoning_effort="low",
                   messages=[{"role": "system", "content": SYSTEM},
                             {"role": "user", "content": f"{prompt}\n\nSubject: {subject}\n\n{body}"}],
                   response_format={"type": "json_schema",
                                    "json_schema": {"name": "rewrites", "strict": True, "schema": r7.SCHEMA}})
    for _ in range(8):
        r = client.post(r7.URL, json=payload, headers={"Authorization": f"Bearer {key}"})
        if r.status_code == 429:
            wait = float(r.headers.get("retry-after") or 10)
            if wait > 120:                          # the daily limit: keep what is written and stop
                raise RuntimeError(f"Groq asks to wait {wait:.0f} s: run again later for the rest")
            time.sleep(wait)
            continue
        r.raise_for_status()
        return json.loads(r.json()["choices"][0]["message"]["content"])["versions"]
    raise RuntimeError("Groq rate limit: run again later for the rest")


def main() -> None:
    load_env()
    key = os.environ.get("GROQ_API_KEY", "")
    if not key:
        sys.exit("GROQ_API_KEY is missing")
    if OUT.exists():
        sys.exit(f"{OUT.name} exists: the versions are generated once")
    cases = json.loads(SOURCES.read_text(encoding="utf-8"))["cases"]
    values = fills(cases)
    done = json.loads(PARTIAL.read_text(encoding="utf-8"))["emails"] if PARTIAL.exists() else []
    have = {e["id"] for e in done}
    out, client = list(done), httpx.Client(timeout=180)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    try:
        for c in cases:
            for lang, language in LANGUAGES.items():
                eid = f"{c['case']}-{lang}"
                if eid in have:
                    continue
                versions: list[dict] = []
                for _ in range(3):                  # a call that returns no version is asked again
                    versions += ask(client, key, PROMPT.format(language=language), c["subject"], c["body"])
                    if versions:
                        break
                v = versions[0]
                out.append(dict(id=eid, source=c["case"], label=c["label"], style=lang, subject=v["subject"],
                                body=v["body"], fill=values[eid], versions_returned=len(versions),
                                placeholders_kept=sorted(set(PLACEHOLDER.findall(c["body"]))) ==
                                sorted(set(PLACEHOLDER.findall(v["body"]))),
                                overlap4=overlap4(f"{v['subject']}\n{v['body']}", f"{c['subject']}\n{c['body']}")))
                print(eid, len(versions), flush=True)
                time.sleep(2)
    finally:
        if len(out) < len(cases) * len(LANGUAGES):
            PARTIAL.write_text(json.dumps(dict(emails=out), ensure_ascii=False, indent=1), encoding="utf-8",
                               newline="\n")
            print(f"{len(out)} of {len(cases) * len(LANGUAGES)} kept in {PARTIAL.relative_to(ROOT)}")
    order = {f"{c['case']}-{lang}": i for i, (c, lang) in enumerate((c, lang) for c in cases for lang in LANGUAGES)}
    out.sort(key=lambda e: order[e["id"]])
    OUT.write_text(json.dumps(dict(model=MODEL, generated_at=time.strftime("%Y-%m-%d %H:%M"), prompts=dict(
        system=SYSTEM, prompt=PROMPT), emails=out), ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    PARTIAL.unlink(missing_ok=True)
    print(f"{len(out)} versions -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

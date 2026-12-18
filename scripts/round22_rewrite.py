"""Round 22, step 1: the same emails, told from the supplier's own mailbox (docs/HYPOTHESES.md, round 22).

Run once:  python scripts/round22_rewrite.py   (reads GROQ_API_KEY from .env; prints no key;
                                                writes data/round22/rewrites.json)

Round 20's rewrite (`round20_rewrite.py`) with the changes round 22 names, and nothing else:
- three languages instead of seven: German (the language of 16 Dec's email), French and Italian, the languages of the
  three largest euro-area economies;
- round 20's prompt with one change (`MAILBOX`): the email now comes from the supplier's own mailbox, as the careful
  thief of 16 Dec wrote it, so it leaves out any portal, link, other email address or phone number, and keeps the same
  reason, request and tone. The legitimate changes are told the same way: the prompt names no thief. The placeholders
  in square brackets stay, but for the phone's. Round 20's system message names [PHONE] among the placeholders to
  keep; round 22's names the other three only, so that the two messages agree (the same change);
- each new email's invented values are drawn as round 20's, with round 22's own seed and no phone, which the emails no
  longer have: a supplier and a signer of its own, drawn without replacement, and an IBAN with a bank code no bank has.
Everything else is round 20's: gpt-oss-120b on Groq, its seed and settings (`ask`), one version for each of round 6's 16
confirmed emails in each language, kept as written; a version that keeps [PHONE] or drops another placeholder is kept
too, and marked (`placeholders_kept`), as in round 20. That gives 48 new emails, 8 versions of scams and 8 of
legitimate changes in each language. If Groq stops the run with its daily limit, the versions written so far are kept
in `rewrites.partial.json` and the next run asks only for the rest.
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
import round20_rewrite as r20  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
SOURCES = r20.SOURCES
OUT = ROOT / "data" / "round22" / "rewrites.json"
PARTIAL = OUT.with_suffix(".partial.json")
MODEL = r20.MODEL
LANGUAGES = {"de": "German", "fr": "French", "it": "Italian"}
IBAN_COUNTRY = {lang: r20.IBAN_COUNTRY[lang] for lang in LANGUAGES}
LEFT_OUT = "[PHONE]"                    # the one placeholder the new emails leave out
SYSTEM_PHONE = ("such as [VENDOR], [IBAN], [SIGNER] or [PHONE],", "such as [VENDOR], [IBAN] or [SIGNER],")
MAILBOX = ("Keep every placeholder in square brackets.",
           "The email now comes from the supplier's own mailbox, so leave out any portal, link, other email address or "
           "phone number, the [PHONE] placeholder included, and keep the same reason, request and tone. Keep every "
           "other placeholder in square brackets.")


def from_the_mailbox(prompt: str) -> str:
    """Round 20's prompt, the email now told from the supplier's own mailbox: the only change."""
    old, new = MAILBOX
    assert prompt.count(old) == 1, old
    return prompt.replace(old, new)


def without_the_phone(system: str) -> str:
    """Round 20's system message, without [PHONE] among the placeholders it asks to keep, which the prompt now asks to
    leave out: the same change."""
    old, new = SYSTEM_PHONE
    assert system.count(old) == 1, old
    return system.replace(old, new)


PROMPT = from_the_mailbox(r20.PROMPT)
SYSTEM = without_the_phone(r20.SYSTEM)


def fills(cases: list[dict]) -> dict[str, dict]:
    """The invented values of each new email, fixed by the seed alone, drawn as in round 20 with round 22's own seed: a
    supplier and a signer drawn without replacement and an IBAN with a bank code no bank has (Polish for L7, as in
    rounds 6 and 20). No phone: the emails leave it out."""
    rng = random.Random(22)
    keys = [(c["case"], lang) for c in cases for lang in LANGUAGES]
    vendors = rng.sample([f"{f} {t}" for f in r7.FIRST for t in r7.TRADE], len(keys))
    signers = rng.sample([f"{g} {f}" for g in GIVEN for f in FAMILY], len(keys))
    out = {}
    for i, (case, lang) in enumerate(keys):
        country = "PL" if case == "L7" else IBAN_COUNTRY[lang]
        out[f"{case}-{lang}"] = {"VENDOR": vendors[i], "SIGNER": signers[i], "IBAN": fictional_iban(rng, country)}
    return out


def placeholders_kept(source: str, version: str) -> bool:
    """Round 20's check, less the phone: the version keeps every placeholder of its source but [PHONE], and no other."""
    return sorted(set(PLACEHOLDER.findall(source)) - {LEFT_OUT}) == sorted(set(PLACEHOLDER.findall(version)))


def ask(client: httpx.Client, key: str, prompt: str, subject: str, body: str) -> list[dict]:
    """Round 20's call to Groq (`round20_rewrite.ask`) with round 22's system message: the same model, seed, settings
    and schema, and the same waits on Groq's limits."""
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
                                placeholders_kept=placeholders_kept(c["body"], v["body"]),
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

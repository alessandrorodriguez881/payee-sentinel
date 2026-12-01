"""Round 7, step 1: the same trick on a new victim, in the victim's language (docs/HYPOTHESES.md, round 7).

Run once:  python scripts/round7_rewrite.py   (needs GROQ_API_KEY; writes data/round7/rewrites.json)

For every confirmed email of round 6 and every language (English, German, Spanish), OpenAI's gpt-oss-120b on Groq
writes two versions for a new victim of the same trick: the same request and tone, new invoice numbers, dates,
deadlines, amounts, bank and partner names. Placeholders in square brackets stay; each new email then gets invented
values of its own (supplier, signature, IBAN, phone). The versions are kept as written.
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
from payee_sentinel.scenario import fictional_iban  # noqa: E402
from round6_rewrite import FAMILY, GIVEN, PLACEHOLDER, SCHEMA, URL, overlap4  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
SOURCES = ROOT / "data" / "round6" / "sources.json"
OUT = ROOT / "data" / "round7" / "rewrites.json"
MODEL = "openai/gpt-oss-120b"
LANGUAGES = {"en": "English", "de": "German", "es": "Spanish"}

SYSTEM = ("You write business emails for a test of search systems. Keep every placeholder in square brackets, such as "
          "[VENDOR], [IBAN], [SIGNER] or [PHONE], exactly as written. Write in the language you are asked for. Answer "
          "only with the JSON asked for.")
PROMPT = ("The email below was sent to one company. Write it again for a new recipient of the same kind of email, in "
          "{language}, twice, as two different people would write it. Keep the same trick or reason, the same "
          "request and the same tone (pressure or reassurance). Change the details a new recipient would see: invoice "
          "numbers, dates, deadlines, amounts, and the names of banks and partner companies. Keep every placeholder in "
          "square brackets. Use your own words and sentence structure. Give each version a subject line.")
FIRST = ["Amsel", "Buche", "Dachs", "Erle", "Fasan", "Gemse", "Hirsch", "Igel", "Kiefer", "Lerche", "Marder", "Nerz",
         "Pappel", "Rabe", "Storch", "Tanne"]
TRADE = ["Logistik GmbH", "Metallbau AG", "Druckerei GmbH", "Elektrotechnik KG", "Verpackung GmbH", "Holzbau GmbH",
         "Kunststoffe AG", "Spedition GmbH"]


def ask(client: httpx.Client, key: str, prompt: str, subject: str, body: str) -> list[dict]:
    payload = dict(model=MODEL, temperature=1, seed=7, max_completion_tokens=6000, reasoning_effort="low",
                   messages=[{"role": "system", "content": SYSTEM},
                             {"role": "user", "content": f"{prompt}\n\nSubject: {subject}\n\n{body}"}],
                   response_format={"type": "json_schema",
                                    "json_schema": {"name": "rewrites", "strict": True, "schema": SCHEMA}})
    for _ in range(6):
        r = client.post(URL, json=payload, headers={"Authorization": f"Bearer {key}"})
        if r.status_code == 429:
            time.sleep(min(60.0, float(r.headers.get("retry-after") or 10)))
            continue
        r.raise_for_status()
        return json.loads(r.json()["choices"][0]["message"]["content"])["versions"]
    raise RuntimeError("Groq rate limit: try again later")


def main() -> None:
    key = os.environ.get("GROQ_API_KEY", "")
    if not key:
        sys.exit("GROQ_API_KEY is missing")
    if OUT.exists():
        sys.exit(f"{OUT.name} exists: the versions are generated once")
    cases = json.loads(SOURCES.read_text(encoding="utf-8"))["cases"]
    rng = random.Random(7)
    names = rng.sample([f"{f} {t}" for f in FIRST for t in TRADE], 96)
    out, client = [], httpx.Client(timeout=180)
    for c in cases:
        for lang, language in LANGUAGES.items():
            versions: list[dict] = []
            for _ in range(3):                      # a call that returns fewer versions is asked again for the rest
                versions += ask(client, key, PROMPT.format(language=language), c["subject"], c["body"])
                if len(versions) >= 2:
                    break
            for i, v in enumerate(versions[:2], 1):
                country = "PL" if c["case"] == "L7" else {"en": "NL", "de": "DE", "es": "LT"}[lang]
                fill = {"VENDOR": names.pop(), "SIGNER": f"{rng.choice(GIVEN)} {rng.choice(FAMILY)}",
                        "IBAN": fictional_iban(rng, country),
                        "PHONE": f"+49 15{rng.randint(1, 9)} {rng.randint(10**7, 10**8 - 1)}"}
                out.append(dict(id=f"{c['case']}-{lang}{i}", source=c["case"], label=c["label"], style=lang,
                                subject=v["subject"], body=v["body"], fill=fill,
                                placeholders_kept=sorted(set(PLACEHOLDER.findall(c["body"]))) ==
                                sorted(set(PLACEHOLDER.findall(v["body"]))),
                                overlap4=overlap4(f"{v['subject']}\n{v['body']}", f"{c['subject']}\n{c['body']}")))
            print(c["case"], lang, len(versions), flush=True)
            time.sleep(2)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(dict(model=MODEL, generated_at=time.strftime("%Y-%m-%d %H:%M"), prompts=dict(
        system=SYSTEM, prompt=PROMPT), emails=out), ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(f"{len(out)} versions -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

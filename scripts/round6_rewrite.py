"""Round 6, step 1: another model rewrites the 16 confirmed emails (docs/HYPOTHESES.md, round 6).

Run once:  python scripts/round6_rewrite.py   (needs GROQ_API_KEY; writes data/round6/rewrites.json)

For every confirmed email, OpenAI's gpt-oss-120b on Groq writes three heavy rewrites in one call and one light rewrite in
another, with the fixed prompts below. Placeholders in square brackets stay; each new email then gets invented values
of its own (supplier, signature, IBAN, phone), so nothing repeats a confirmed case. The rewrites are kept as written.
"""
from __future__ import annotations

import json
import os
import pathlib
import random
import re
import sys
import time

import httpx

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from payee_sentinel.scenario import fictional_iban  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
SOURCES = ROOT / "data" / "round6" / "sources.json"
OUT = ROOT / "data" / "round6" / "rewrites.json"
URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = "openai/gpt-oss-120b"
PLACEHOLDER = re.compile(r"\[[A-Z]+\]")

SYSTEM = ("You rewrite business emails for a test of search systems. Keep every fact, request, date, invoice number and "
          "amount of the original, and keep every placeholder in square brackets, such as [VENDOR], [IBAN], [SIGNER] "
          "or [PHONE], exactly as written. Write in English. Answer only with the JSON asked for.")
HEAVY = ("Rewrite the email below three times, as three different people from the same company would write it. Each "
         "version keeps the same request, the same facts and the same tone (pressure or reassurance), and every "
         "placeholder in square brackets. Use your own sentence structure and your own words: do not copy any sequence "
         "of four words from the original (placeholders, names and numbers aside). Give each version a subject line.")
LIGHT = ("Rewrite the email below once, as a colleague editing it lightly would: keep most of the wording, change a few "
         "words and the order of a sentence or two, keep every placeholder in square brackets and the subject's "
         "meaning.")
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["versions"],
          "properties": {"versions": {"type": "array", "items": {
              "type": "object", "additionalProperties": False, "required": ["subject", "body"],
              "properties": {"subject": {"type": "string"}, "body": {"type": "string"}}}}}}

FIRST = ["Adler", "Birke", "Falke", "Kranich", "Linde", "Moewe", "Eiche", "Otter", "Fuchs", "Reiher", "Ahorn", "Luchs",
         "Wiesel", "Ulme", "Specht", "Biber"]
TRADE = ["Logistik GmbH", "Metallbau AG", "Druckerei GmbH", "Elektrotechnik KG", "Verpackung GmbH", "Holzbau GmbH",
         "Kunststoffe AG", "Spedition GmbH"]
GIVEN = ["Anna", "Jonas", "Lena", "Felix", "Marta", "Tobias", "Clara", "Simon", "Nina", "Paul", "Eva", "David"]
FAMILY = ["Keller", "Brandt", "Vogel", "Hartmann", "Lorenz", "Seidel", "Kraus", "Winter", "Roth", "Busch", "Frank"]


def ask(client: httpx.Client, key: str, prompt: str, subject: str, body: str) -> list[dict]:
    payload = dict(model=MODEL, temperature=1, seed=6, max_completion_tokens=6000, reasoning_effort="low",
                   messages=[{"role": "system", "content": SYSTEM},
                             {"role": "user", "content": f"{prompt}\n\nSubject: {subject}\n\n{body}"}],
                   response_format={"type": "json_schema",
                                    "json_schema": {"name": "rewrites", "strict": True, "schema": SCHEMA}})
    for attempt in range(6):
        r = client.post(URL, json=payload, headers={"Authorization": f"Bearer {key}"})
        if r.status_code == 429:
            time.sleep(min(60.0, float(r.headers.get("retry-after") or 10)))
            continue
        r.raise_for_status()
        return json.loads(r.json()["choices"][0]["message"]["content"])["versions"]
    raise RuntimeError("Groq rate limit: try again later")


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", PLACEHOLDER.sub(" ", text).lower())


def overlap4(a: str, b: str) -> int:
    """Four-word sequences the rewrite shares with its source (placeholders removed)."""
    grams = lambda w: {tuple(w[i:i + 4]) for i in range(len(w) - 3)}  # noqa: E731
    return len(grams(words(a)) & grams(words(b)))


def main() -> None:
    key = os.environ.get("GROQ_API_KEY", "")
    if not key:
        sys.exit("GROQ_API_KEY is missing")
    if OUT.exists():
        sys.exit(f"{OUT.name} exists: the rewrites are generated once")
    cases = json.loads(SOURCES.read_text(encoding="utf-8"))["cases"]
    rng = random.Random(6)
    names = rng.sample([f"{f} {t}" for f in FIRST for t in TRADE], 64)
    out, client = [], httpx.Client(timeout=180)
    for c in cases:
        for style, prompt, n in (("heavy", HEAVY, 3), ("light", LIGHT, 1)):
            versions: list[dict] = []
            for _ in range(3):                      # a call that returns fewer versions is asked again for the rest
                versions += ask(client, key, prompt, c["subject"], c["body"])
                if len(versions) >= n:
                    break
            versions = versions[:n]
            for i, v in enumerate(versions, 1):
                vendor = names.pop()
                country = "PL" if c["case"] == "L7" else rng.choice(["DE", "DE", "FR", "NL", "LT"])
                fill = {"VENDOR": vendor, "SIGNER": f"{rng.choice(GIVEN)} {rng.choice(FAMILY)}",
                        "IBAN": fictional_iban(rng, country), "PHONE": f"+49 15{rng.randint(1, 9)} {rng.randint(10**7, 10**8 - 1)}"}
                source_text = f"{c['subject']}\n{c['body']}"
                new_text = f"{v['subject']}\n{v['body']}"
                out.append(dict(id=f"{c['case']}-{style[0]}{i}", source=c["case"], label=c["label"], style=style,
                                subject=v["subject"], body=v["body"], fill=fill,
                                placeholders_kept=sorted(set(PLACEHOLDER.findall(c["body"]))) ==
                                sorted(set(PLACEHOLDER.findall(v["body"]))),
                                overlap4=overlap4(new_text, source_text)))
            print(c["case"], style, len(versions), flush=True)
            time.sleep(2)
    OUT.write_text(json.dumps(dict(model=MODEL, generated_at=time.strftime("%Y-%m-%d %H:%M %Z"), prompts=dict(
        system=SYSTEM, heavy=HEAVY, light=LIGHT), emails=out), ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print(f"{len(out)} rewrites -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

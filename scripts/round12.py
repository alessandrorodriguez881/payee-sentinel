"""Round 12 (`docs/HYPOTHESES.md`): the investigator for the doubtful payments, measured on the simulator.

    python scripts/round12.py --part dev       # the development chain 1-4, to check the code
    python scripts/round12.py --part test      # the test: new seeds 1201-1204, ..., 1291-1294
    python scripts/round12.py --part check4    # round 4's chains (a check)
    python scripts/round12.py --part check9    # round 9's chains, on the City of Madrid's book (a check)

Each part runs Meko's lane (learning v2, best practices) twice on the same worlds: the rules alone, then the rules with
the investigator (gpt-oss-120b on Groq, `GROQ_API_KEY`). The model's answers are saved in
`data/round12/answers_<part>.json` as they come, with a copy of the case sheet each one answered, so a run that Groq's
daily limit cuts resumes where it stopped, and anyone can replay the round with no key (a missing answer stops the run
instead of counting it). The summary goes to `data/round12/<part>.json`.

The simulator's IBANs, phones and web domains are random, so any of them could belong to someone; they exist only while
it runs (`scenario.py`). What is saved here is published, so `public()` numbers each IBAN and phone («[IBAN 1, AT]»)
and ends each domain in `.example` (RFC 2606), in the sheets and in the model's answers. The key of an answer is taken
from the sheet as asked, so `--replay` rebuilds the exact text the model read.
"""
from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from payee_sentinel import evaluate  # noqa: E402
from payee_sentinel.context import load_env  # noqa: E402
from payee_sentinel.investigator import Investigator  # noqa: E402
from payee_sentinel.reader import GroqReader, _digest  # noqa: E402
from payee_sentinel.scenario import load_book  # noqa: E402

PARTS = {
    "dev": ([[1, 2, 3, 4]], None),
    "test": ([[1200 + 10 * k + i for i in range(1, 5)] for k in range(10)], None),
    "check4": ([[500 + 10 * k + i for i in range(1, 5)] for k in range(10)], None),
    "check9": ([[900 + 10 * k + i for i in range(1, 5)] for k in range(10)], "data/madrid_2025_book.csv"),
}
PAUSE = 12.0                      # seconds between new questions: about 5 a minute, under Groq's 8,000 tokens a minute
PATIENCE = 20                     # waits of a minute on a rate limit before the run stops (and resumes later)
RETRY_ON = ("rate limit", "could not be reached", "error (5")   # passing failures: ask the same question again


PATTERN_ID = re.compile(r"(approved attack pattern )[0-9a-f]{8}")


def _key(system: str, user: str) -> str:
    """The key of a saved answer. A memory that says which approved pattern matched quotes the pattern's id, which is
    random (a uuid) and changes from run to run, so it is left out of the key; the model saw it, and the saved case
    sheet keeps it."""
    return _digest(system, PATTERN_ID.sub(r"\1<id>", user))


# The simulator's random IBANs (valid check digits), phones (`scenario._phone`) and domains (a supplier's, or a lookalike
# of it), in its sheets and in what the model writes about them; `.test` addresses are reserved already.
IBAN = re.compile(r"\b([A-Z]{2})\d{2}[A-Z0-9]{11,30}\b")
# A phone may be written with any space between its groups: the model wrote one with narrow no-break spaces (U+202F).
PHONE = re.compile(r"(\+\d{1,3})[^\S\n]\d{3}[^\S\n]\d{7}\b")
HOST = re.compile(r"(?<![\w.\-\u2010\u2011])((?:[a-z0-9](?:[a-z0-9\-\u2010\u2011]*[a-z0-9])?\.)+(?:de|at|nl|fr|it|es|pl|com))"
                  r"(?![\w\-]|\.example)")


def public(text: str, names: dict[str, str] | None = None) -> str:
    """`text` as it is published: each IBAN and phone numbered in order of appearance, with its country («[IBAN 1, AT]»,
    «[phone 1, +43]»), and each domain, in an address or alone, ending in `.example`. Texts that share `names` share the
    numbers (a sheet and the answer to it). Applying it twice changes nothing."""
    names = {} if names is None else names

    def number(kind: str, m: re.Match) -> str:
        n = sum(v.startswith(f"[{kind} ") for v in names.values()) + 1
        return names.setdefault(" ".join(m.group(0).split()), f"[{kind} {n}, {m.group(1)}]")   # its spaces, plain

    text = IBAN.sub(lambda m: number("IBAN", m), text)
    text = PHONE.sub(lambda m: number("phone", m), text)
    return HOST.sub(lambda m: m.group(1) + ".example", text)


def _public_answer(data, names: dict[str, str]):
    """The model's answer with `public()` applied to each text in it, for a reason may quote an address."""
    if isinstance(data, dict):
        return {k: _public_answer(v, names) for k, v in data.items()}
    if isinstance(data, list):
        return [_public_answer(v, names) for v in data]
    return public(data, names) if isinstance(data, str) else data


class Missing(Exception):
    """An answer the round needs and does not have: the run stops, so no period is counted without it."""


class SavedAnswers:
    """The model's answers by request (a digest of the prompt and the case sheet). With a reader, a new request is
    asked and saved at once; without one, only saved answers are given."""

    def __init__(self, path: Path, reader=None):
        self.path, self.reader, self.new = path, reader, 0
        self.answers = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    def _ask(self, system, user, schema, conversation_id, name):
        key = _key(system, user)
        if key in self.answers:
            a = self.answers[key]
            return a["data"], a["usage"], a["note"]
        if self.reader is None:
            raise Missing("an answer that is not saved, and no GROQ_API_KEY to ask for it")
        for _ in range(PATIENCE):
            time.sleep(PAUSE if self.new else 0)
            data, usage, note = self.reader._ask(system, user, schema, conversation_id, name)
            if data is not None or not any(s in note for s in RETRY_ON):
                break
            time.sleep(60)
        if data is None:
            raise Missing(note or "no answer")
        names: dict[str, str] = {}
        sheet = public(user, names)
        data = _public_answer(data, names)    # as saved, so that a replay gives the run the same answer it gave live
        self.answers[key] = dict(data=data, usage=usage, note=note, sheet=sheet)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_bytes(json.dumps(self.answers, indent=1, ensure_ascii=False).encode("utf-8"))
        self.new += 1
        print(f"  answer {len(self.answers)}: {data.get('verdict')} ({usage.get('input_tokens')}+"
              f"{usage.get('output_tokens')} tokens)", flush=True)
        return data, usage, note


def period_row(base, withi) -> dict:
    log = withi.investigator
    return dict(seed=base.seed, attacks=len(base.attacks),
                loss_rules=base.loss, loss_investigator=withi.loss,
                stopped_rules=sum(a.stopped for a in base.attacks), stopped_investigator=sum(a.stopped for a in withi.attacks),
                fp_holds_rules=base.fp_holds, fp_holds_investigator=withi.fp_holds,
                asked=len(log), asked_attacker=sum(x["attacker"] for x in log),
                held_attacker=sum(x["held"] and x["attacker"] for x in log),
                held_legit=sum(x["held"] and not x["attacker"] for x in log),
                no_answer=sum(x["verdict"] is None for x in log),
                dropped=sum(len(x["dropped"]) for x in log),
                cites_memory=sum(x["cites_memory"] for x in log if x["held"]),
                input_tokens=sum(x["input_tokens"] for x in log), output_tokens=sum(x["output_tokens"] for x in log))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", choices=list(PARTS), required=True)
    ap.add_argument("--replay", action="store_true", help="use only the saved answers (no key needed)")
    args = ap.parse_args()
    chains, book_path = PARTS[args.part]
    book = load_book(ROOT / book_path) if book_path else None
    load_env()                                   # reads .env; prints no key
    key = os.environ.get("GROQ_API_KEY", "")
    answers = SavedAnswers(ROOT / "data" / "round12" / f"answers_{args.part}.json",
                           None if args.replay or not key else GroqReader())
    investigator = Investigator(answers)
    rows, cases = [], []
    try:
        for seeds in chains:
            base = evaluate.run_chain(seeds, "learning2", True, 0.7, book)
            withi = evaluate.run_chain(seeds, "learning2", True, 0.7, book, investigator=investigator)
            for b, w in zip(base, withi):
                rows.append(period_row(b, w))
                cases += [dict(x, period_seed=w.seed) for x in w.investigator]
                print(f"seed {w.seed}: loss {b.loss:,.0f} -> {w.loss:,.0f}; asked {rows[-1]['asked']}, held "
                      f"{rows[-1]['held_attacker']} to attackers and {rows[-1]['held_legit']} legitimate", flush=True)
    except Missing as stop:
        print(f"STOPPED, nothing counted for the unfinished chain: {stop}. Run the same command again later; "
              f"the {len(answers.answers)} saved answers are kept.", flush=True)
        sys.exit(2)
    n = len(rows)
    total = {k: round(sum(r[k] for r in rows), 2) for k in rows[0] if k != "seed"}
    asked_legit = total["asked"] - total["asked_attacker"]
    summary = dict(part=args.part, periods=n, model=answers.reader.model if answers.reader else next(
                       (a["usage"]["model"] for a in answers.answers.values() if a["usage"].get("model")), ""), totals=total,
                   share_attacker_held=(round(total["held_attacker"] / total["asked_attacker"], 3)
                                        if total["asked_attacker"] else None),
                   share_legit_held=round(total["held_legit"] / asked_legit, 3) if asked_legit else None,
                   legit_holds_per_period=round(total["held_legit"] / n, 3),
                   calls_per_period=round(total["asked"] / n, 3),
                   tokens_per_period=round((total["input_tokens"] + total["output_tokens"]) / n, 1))
    out = ROOT / "data" / "round12" / f"{args.part}.json"
    out.write_bytes(json.dumps(dict(summary=summary, periods=rows, cases=cases), indent=1, default=str,
                               ensure_ascii=False).encode("utf-8"))
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()

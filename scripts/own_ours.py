"""What real Meko answers to the demo's own three emails («Try to fool it», `own_email.OURS`), kept for when Meko Cloud
does not answer a visitor: the page then shows these, with their date (`live.recorded`).

The steps are the visitor's: our first email, searched among the 16 confirmed cases; the one that got through once; that
one stored as a scam a person confirmed; and the same trick in German, searched again. Then the stored email is deleted.
Three context searches on the demo's account, with the demo's key (`MEKO_PLAY_KEY`), and nothing is written to the file
unless Meko answers as the page tells it: held, got through, recognised.

python scripts/own_ours.py [--out data/play/own_ours.json]"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from payee_sentinel import live, own_email  # noqa: E402

WHAT = ("What real Meko (Meko Cloud) answered to the demo's own three emails, one context_search each among the 16 "
        "confirmed cases; before the third, the second was stored as a confirmed scam (Y1) and then deleted. The page "
        "shows these, dated, when Meko Cloud does not answer. scripts/own_ours.py made this file.")


def record() -> dict:
    visit: dict = {}
    live._recording = lambda: {}               # only live answers here
    emails = []
    try:
        for n, (subject, body) in enumerate(own_email.OURS):
            text = own_email.prepare(subject, body, turn=len(visit.get("yours", {}))).text
            got = live.ask(text, visit)
            if not got.verdict:
                sys.exit(f"Meko gave no answer to email {n + 1}: {got.note}")
            print(f"{subject}: {got.verdict['ranked'][0]}, flagged: {got.verdict['flagged']}")
            emails.append(dict(text=text, after=emails[1]["text"] if n == 2 else "", at=got.at.isoformat(timespec="seconds"),
                               **{k: got.verdict[k] for k in ("ranked", "top", "flagged", "quality")}))
            if n == 1 and (why_not := live.remember(text, visit)):
                sys.exit(f"Meko did not store it: {why_not}")
    finally:
        s = live._STATE
        for memory in list(s.stored):
            s.cloud.forget(s.datapack, memory)
    if [e["flagged"] for e in emails] != [True, False, True] or emails[2]["top"] != "Y1":
        sys.exit("Meko did not answer as the page tells it: nothing written")
    return dict(what=WHAT, emails=emails)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=live.RECORDING)
    out = ap.parse_args().out
    data = record()
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"written: {out}")

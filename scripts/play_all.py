"""Every attack the demo's game («Play the thief», `payee_sentinel/play.py`) can set up, run once in its four teams:
what each team does with it (stopped or not, at which stage, its first action, the money sent and the thief's steps
still to come). The scoreboard's engine on the offline simulator; no Meko. A portal attack sends no email, so it is
counted with one style of email only.

    python scripts/play_all.py --out data/play/all.json      # 792 attacks, about 25 minutes

The game's second part, «Retell a confirmed scam» (`play.retell`): each of round 20's 56 retold scams with each
choice of the clerk, run once in round 16's six lanes, the engines' verdicts as round 20 recorded them; and, for the
same engines, how many of round 20's 56 retold scams and 56 retold legitimate changes each one flags.

    python scripts/play_all.py --retold data/play/retold.json   # 168 runs, about seven minutes
"""
from __future__ import annotations

import argparse
from collections import Counter
import itertools
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from payee_sentinel import play  # noqa: E402

TEAMS = [key for key, *_ in play.LANES]
RETOLD_TEAMS = [key for key, *_ in play.RETELL_LANES]


def choices() -> list[tuple]:
    """The visitor's choices, in the page's order (a portal attack with one style of email)."""
    return [c for c in itertools.product(play.ENTRY, play.ACCOUNT, play.CALLBACK, play.STYLE, play.PATIENCE,
                                         play.CLERK) if c[0] not in play.LOGIN or c[3] == "calm"]


def row(c: tuple) -> dict:
    game = play.play(*c)
    return dict(choice=list(c), lanes={r.key: dict(stopped=r.stopped, stage=r.stage, first_action=r.first_action,
                                                   loss_eur=r.loss_eur, steps_before=r.steps_before)
                                       for r in game.lanes})


def summary(rows: list[dict]) -> dict:
    """Who pays, and how often the table that learns and the shared table do what Meko's team does."""
    def same(a: str, b: str, fields: tuple) -> int:
        return sum(all(r["lanes"][a][f] == r["lanes"][b][f] for f in fields) for r in rows)
    who = Counter(" ".join(k for k in TEAMS if not r["lanes"][k]["stopped"]) or "none" for r in rows)
    return dict(attacks=len(rows), who_pays=dict(sorted(who.items())),
                learning_table_as_meko=same("learning_table", "meko", ("stopped", "stage", "first_action", "loss_eur")),
                table_outcome_as_meko=same("table", "meko", ("stopped", "stage", "loss_eur")),
                table_first_action_as_meko=same("table", "meko", ("first_action",)))


def retold_choices() -> list[tuple]:
    """Round 20's retold scams (by case, then in the page's order of languages), each with every choice of the clerk."""
    _, emails, _ = play.round20()
    scams = sorted((i for i, e in emails.items() if e["label"] == "scam"),
                   key=lambda i: (emails[i]["source"], list(play.LANGUAGE).index(emails[i]["style"])))
    return [(i, clerk) for i in scams for clerk in play.CLERK]


def retold_row(c: tuple) -> dict:
    game = play.retell(*c)
    return dict(choice=list(c), lanes={r.key: dict(stopped=r.stopped, stage=r.stage, first_action=r.first_action,
                                                   loss_eur=r.loss_eur,
                                                   flagged=r.recall["flagged"] if r.recall else None)
                                       for r in game.lanes})


def retold_summary(rows: list[dict]) -> dict:
    """Per choice of the clerk, how many retellings each lane stops; and the engines' verdicts behind the lanes, on
    round 20's 56 retold scams and 56 retold legitimate changes."""
    _, emails, verdicts = play.round20()
    stops = {clerk: {k: sum(r["lanes"][k]["stopped"] for r in rows if r["choice"][1] == clerk) for k in RETOLD_TEAMS}
             for clerk in play.CLERK}
    flagged = {name: {label: sum(verdicts[i][name]["flagged"] for i, e in emails.items() if e["label"] == label)
                      for label in ("scam", "legitimate")} for name in play.ENGINES}
    return dict(retellings=len({r["choice"][0] for r in rows}), runs=len(rows), stops=stops, flagged=flagged)


def write(path: str, head: dict, rows: list[dict]) -> None:
    """The summary first, then one row per line."""
    text = (json.dumps(head, ensure_ascii=False, indent=1)[:-2]
            + ',\n "rows": [\n' + ",\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n ]\n}\n")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(text, encoding="utf-8", newline="\n")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out")
    ap.add_argument("--retold")
    args = ap.parse_args()
    if not (args.out or args.retold):
        ap.error("give --out, --retold or both")
    if args.out:
        rows = [row(c) for c in choices()]
        write(args.out, dict(summary=summary(rows), teams=TEAMS), rows)
        print(json.dumps(summary(rows), indent=1))
    if args.retold:
        rows = [retold_row(c) for c in retold_choices()]
        write(args.retold, dict(summary=retold_summary(rows), teams=RETOLD_TEAMS), rows)
        print(json.dumps(retold_summary(rows), indent=1))


if __name__ == "__main__":
    main()

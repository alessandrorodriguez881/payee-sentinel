"""Every attack the demo's game («Play the thief», `payee_sentinel/play.py`) can set up, run once in its four teams:
what each team does with it (stopped or not, at which stage, its first action, the money sent and the thief's steps
still to come). The scoreboard's engine on the offline simulator; no Meko. A portal attack sends no email, so it is
counted with one style of email only.

    python scripts/play_all.py --out data/play/all.json      # 792 attacks, about 25 minutes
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


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    rows = [row(c) for c in choices()]
    text = (json.dumps(dict(summary=summary(rows), teams=TEAMS), ensure_ascii=False, indent=1)[:-2]
            + ',\n "rows": [\n' + ",\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n ]\n}\n")
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(text, encoding="utf-8", newline="\n")
    print(json.dumps(summary(rows), indent=1))


if __name__ == "__main__":
    main()

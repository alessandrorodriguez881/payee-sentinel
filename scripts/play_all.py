"""Every attack the crew's choices in the demo's game («Try to fool it», `payee_sentinel/play.py`) make, run once
in its four teams: what each team does with it (stopped or not, at which stage, its first action, the money sent and
the thief's steps still to come). The scoreboard's engine on the offline simulator; no Meko. A portal attack sends no
email, so it is counted with one style of email only. The summary counts them all and the ones the page offers
(`play.offered`), and, for each choice the page leaves out, how often it changed a team's result.

    python scripts/play_all.py --out data/play/all.json      # 792 attacks, about 25 minutes; the page offers 180

The 180 the page offers, tried again at the next company with the same account (`play.again`), several at a time; its
summary also counts their first try, from all.json:

    python scripts/play_all.py --again data/play/again.json     # 180 attacks, about two minutes with 9 processes

What the shared memory held in those 180, at both companies, when an agent acted (`play.shared_notes`, the page's board):

    python scripts/play_all.py --notes data/play/notes.json     # about three minutes with 9 processes

The game's «Who pays the thief?» (`play.retell`): each of round 20's 56 retold scams with each
choice of the clerk, run once in round 16's six lanes, the engines' verdicts as round 20 recorded them; and, for the
same engines, how many of round 20's 56 retold scams and 56 retold legitimate changes each one flags.

    python scripts/play_all.py --retold data/play/retold.json   # 168 runs, about seven minutes

The runs «Send this email» answers at once (`play.READY`: the page's opening choice, also the video's, and the careful
attacker's own notice), whole, as the page shows them:

    python scripts/play_all.py --ready data/play/retold_ready.json   # 2 runs, a few seconds

The runs the page answers from when the visitor writes an email of their own (`payee_sentinel/own_email.py`): each set
of marks the inbox agent looks for, in silos and with a scam or another case nearest:

    python scripts/play_all.py --own data/play/own_ready.json   # 24 runs, about 15 seconds

The honest supplier that «Measured results» shows stopped by mistake, and how it is released (`play.honest`):

    python scripts/play_all.py --honest data/play/honest.json   # a few seconds
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import dataclasses
import itertools
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from payee_sentinel import play  # noqa: E402

TEAMS = [key for key, *_ in play.LANES]
RETOLD_TEAMS = [key for key, *_ in play.RETELL_LANES]
NEXT_TEAMS = [key for key, *_ in play.NEXT_LANES]
RESULT = ("stopped", "stage", "steps_before", "loss_eur")     # a team's result, as the page shows it


def choices() -> list[tuple]:
    """Every choice of the crew's, in the page's order (a portal attack with one style of email); the page offers the
    ones `play.offered` keeps."""
    return [c for c in itertools.product(play.ENTRY, play.ACCOUNT, play.CALLBACK, play.STYLE, play.PATIENCE,
                                         play.CLERK) if c[0] not in play.LOGIN or c[3] == "calm"]


def row(c: tuple) -> dict:
    game = play.play(*c)
    return dict(choice=list(c), lanes={r.key: dict(stopped=r.stopped, stage=r.stage, first_action=r.first_action,
                                                   loss_eur=r.loss_eur, steps_before=r.steps_before)
                                       for r in game.lanes})


def counts(rows: list[dict]) -> dict:
    """Who pays, and how often the table that learns and the shared table do what Meko's team does."""
    def same(a: str, b: str, fields: tuple) -> int:
        return sum(all(r["lanes"][a][f] == r["lanes"][b][f] for f in fields) for r in rows)
    who = Counter(" ".join(k for k in TEAMS if not r["lanes"][k]["stopped"]) or "none" for r in rows)
    return dict(attacks=len(rows), who_pays=dict(sorted(who.items())),
                learning_table_as_meko=same("learning_table", "meko", ("stopped", "stage", "first_action", "loss_eur")),
                table_outcome_as_meko=same("table", "meko", ("stopped", "stage", "loss_eur")),
                table_first_action_as_meko=same("table", "meko", ("first_action",)))


def unchanged(rows: list[dict], i: int, a: str, b: str, entry: str | None = None) -> dict:
    """The pairs of attacks that differ only in choice `i` (`a`, then `b`), within one way in if `entry` is given, and
    in how many of them a team's result changes."""
    by = {tuple(r["choice"]): r["lanes"] for r in rows}
    pairs = changed = 0
    for c, lanes in by.items():
        if c[i] != a or (entry and c[0] != entry):
            continue
        other = by.get(c[:i] + (b,) + c[i + 1:])
        if other is None:
            continue
        pairs += 1
        changed += any(tuple(lanes[t][f] for f in RESULT) != tuple(other[t][f] for f in RESULT) for t in lanes)
    return dict(pairs=pairs, changed=changed)


def summary(rows: list[dict]) -> dict:
    """The counts over every attack and over the ones the page offers; and, for each choice the page leaves out, the
    pairs of attacks that differ only in it and how many of them change a team's result (`play.PAGE_CALLBACK`)."""
    left_out = dict(pace=unchanged(rows, 4, "slow", "quick"), voice=unchanged(rows, 2, "voice", "none"),
                    language=unchanged(rows, 3, "local", "calm"),
                    trap_after_phone={c: unchanged(rows, 2, c, "none", "phone")
                                      for c in ("phone_in_email", "change_phone", "voice")})
    return dict(counts(rows), page=counts([r for r in rows if play.offered(tuple(r["choice"]))]), left_out=left_out)


def again_row(c: tuple) -> dict:
    game = play.again(*c)
    return dict(choice=list(c), lanes={r.key: dict(stopped=r.stopped, stage=r.stage, first_action=r.first_action,
                                                   loss_eur=r.loss_eur, steps_before=r.steps_before)
                                       for r in game.lanes})


def notes_row(c: tuple) -> dict:
    """Both tries' boards, their risk the one the engine gave in its action line."""
    out = dict(choice=list(c))
    for name, game in (("first", play.play(*c)), ("again", play.again(*c))):
        out[name] = board = play.shared_notes(game)
        line = game.lane("meko").first_action or ""
        said = re.search(r"risk (\d+)", line)
        if said and board["risk"] is not None:
            assert board["risk"] == int(said.group(1)), (c, name, board, line)
    return out


def again_summary(rows: list[dict], first: list[dict]) -> dict:
    """How many of the page's attacks each team pays, at the first company and at the next one, and how many of the
    thief's steps before the money it stops them, on average (0 for one it pays or stops at the payment run)."""
    def tries(rs: list[dict], teams: list[str]) -> dict:
        return dict(pays={k: sum(not r["lanes"][k]["stopped"] for r in rs) for k in teams},
                    steps={k: round(sum(r["lanes"][k]["steps_before"] or 0 for r in rs) / len(rs), 2) for k in teams})
    page = [r for r in first if play.offered(tuple(r["choice"]))]
    assert [r["choice"] for r in page] == [r["choice"] for r in rows]
    return dict(attacks=len(rows), first=tries(page, ["silos", "meko"]), again=tries(rows, NEXT_TEAMS))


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
    ap.add_argument("--again")
    ap.add_argument("--notes")
    ap.add_argument("--retold")
    ap.add_argument("--ready")
    ap.add_argument("--own")
    ap.add_argument("--honest")
    args = ap.parse_args()
    if not (args.out or args.again or args.notes or args.retold or args.ready or args.own or args.honest):
        ap.error("give --out, --again, --notes, --retold, --ready, --own, --honest or more than one")
    if args.honest:
        Path(args.honest).write_text(json.dumps(play.honest(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8",
                                     newline="\n")
        print(f"{args.honest}: {play.honest()['supplier']}")
    if args.own:
        from payee_sentinel import own_email
        made = own_email.make_ready()
        text = ('{\n "note": "The visitor\'s own email, run beforehand (scripts/play_all.py --own): marks (urgent, new '
                'phone, open invoices) and what its lane finds nearest",\n "head": '
                + json.dumps(made["head"], ensure_ascii=False) + ',\n "runs": {\n'
                + ",\n".join(f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in made["runs"].items())
                + "\n }\n}\n")
        Path(args.own).write_text(text, encoding="utf-8", newline="\n")
        print(f"{args.own}: {len(made['runs'])} runs")
    if args.ready:
        runs = {" ".join(c): dataclasses.asdict(play.retell(*c)) for c in play.READY}
        text = ('{\n "note": "play.READY, run beforehand (scripts/play_all.py --ready): the page answers them at once",'
                '\n "runs": {\n' + ",\n".join(f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}"
                                             for k, v in runs.items()) + "\n }\n}\n")
        Path(args.ready).write_text(text, encoding="utf-8", newline="\n")
        print(f"{args.ready}: {', '.join(runs)}")
    if args.out:
        rows = [row(c) for c in choices()]
        write(args.out, dict(summary=summary(rows), teams=TEAMS), rows)
        print(json.dumps(summary(rows), indent=1))
    if args.again:
        first = json.loads((ROOT / "data" / "play" / "all.json").read_text(encoding="utf-8"))["rows"]
        with ProcessPoolExecutor(9) as pool:
            rows = list(pool.map(again_row, [c for c in choices() if play.offered(c)], chunksize=4))
        write(args.again, dict(summary=again_summary(rows, first), teams=NEXT_TEAMS), rows)
        print(json.dumps(again_summary(rows, first), indent=1))
    if args.notes:
        with ProcessPoolExecutor(9) as pool:
            rows = list(pool.map(notes_row, [c for c in choices() if play.offered(c)], chunksize=2))
        write(args.notes, dict(attacks=len(rows)), rows)
    if args.retold:
        rows = [retold_row(c) for c in retold_choices()]
        write(args.retold, dict(summary=retold_summary(rows), teams=RETOLD_TEAMS), rows)
        print(json.dumps(retold_summary(rows), indent=1))


if __name__ == "__main__":
    main()

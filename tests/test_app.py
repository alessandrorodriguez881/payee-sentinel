"""Smoke test of the demo screen: click through the whole story offline, approve the pattern, read the summary."""
import ast
import importlib.util
import json
import re
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
APP = str(ROOT / "app.py")


def _constant(name: str):
    """A constant of app.py, read without running the page."""
    return ast.literal_eval(next(n.value for n in ast.parse(Path(APP).read_text(encoding="utf-8")).body
                                 if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == name))


def _button(at, starts):
    return next(b for b in at.button if b.label.startswith(starts))


def _engine(at):
    """The sidebar's choice of context engine (the page has other radios, e.g. the round in «Measured results»)."""
    return next(r for r in at.radio if r.label == "Which run to watch")


def _groq_cost(rec) -> float:
    """A recorded run's model calls at the price Groq lists for gpt-oss-120b: $0.33 per million tokens read and $0.71
    per million written (console.groq.com/docs/model/openai/gpt-oss-120b, read on 14 Dec 2026)."""
    answers = rec["llm"]["answers"]
    return (sum(a["usage"]["input_tokens"] for a in answers) * 0.33
            + sum(a["usage"]["output_tokens"] for a in answers) * 0.71) / 1e6


def _round4() -> dict:
    """Round 4 as docs/RESULTS.md reports it: per lane, attacks stopped, money, frictions per period and mean steps
    before the theft (periods 2-4)."""
    text = (ROOT / "docs" / "RESULTS.md").read_text(encoding="utf-8")
    section = text[text.index("## Round 4:"):text.index("## Round 5:")]
    steps = re.search(r"^\| 4 \(periods 2-4\) \| (.+) \|$", text, re.M).group(1).replace("*", "")
    out = {}
    for lane, name in (("silos", "Silos with best practices"), ("table", "Shared table"), ("meko", "Meko")):
        cells = re.search(rf"^\| \*\*{name}\*\*[^|]*\|([^|]+)\|([^|]+)\|([^|]+)\|", section, re.M).groups()
        stopped, money, frictions = (c.strip().strip("*") for c in cells)
        out[lane] = {"stopped": stopped, "money": money, "frictions": frictions,
                     "steps": re.search(rf"{name.lower()} (\d\.\d\d)", steps, re.I).group(1)}
    return out


def _tab(at, label: str):
    return next(t for t in at.tabs if t.label == label)



def test_the_theme_03_scoreboard_in_the_readme_is_round_4_as_reported():
    r4 = _round4()
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    s, t, m = r4["silos"], r4["table"], r4["meko"]
    assert (f"| Attacks stopped before the theft | {s['stopped']} of 320 | {t['stopped']} of 320 | "
            f"**{m['stopped']} of 320** |") in readme
    assert f"| Money that reached the thieves | {s['money']} | {t['money']} | **{m['money']}** |" in readme
    assert (f"suppliers frozen | **{float(s['frictions']):.0f}** | {float(t['frictions']):.1f} | "
            f"{float(m['frictions']):.1f} |") in readme
    assert f"| Steps before the theft, on average | {s['steps']} | {t['steps']} | **{m['steps']}** |" in readme


def test_madrids_row_in_the_readme_is_round_9_as_reported():
    """Round 4 again on the City of Madrid's real suppliers and amounts: the money each lane let through."""
    results = (ROOT / "docs" / "RESULTS.md").read_text(encoding="utf-8")
    start = results.index("\n## Round 9")
    nine = results[start:results.index("\n## ", start + 5)]
    money = [re.search(rf"^\| \*\*{lane}\*\* \| \**\d+\** \| (€[\d,]+) \|", nine, re.M).group(1)
             for lane in ("Silos with best practices", "Shared table", "Meko")]
    assert (f"| The same, with the City of Madrid's real suppliers and amounts | {money[0]} | {money[1]} | "
            f"**{money[2]}** |") in (ROOT / "README.md").read_text(encoding="utf-8")


# the scoreboard's rows in the README, docs/DETAILS.md and the demo (28 Dec): first the ones where Meko is ahead of a
# shared table, then the rest
ROWS = ("A known scam rewritten", "Money let through in 75 periods", "Steps before the theft",
        "Attacks stopped before the theft", "Money that reached the thieves", "False positives per")


def _rows(labels) -> list[str]:
    return [next(r for r in ROWS if label.startswith(r)) for label in labels]


def test_the_scoreboard_opens_with_the_rows_where_meko_is_ahead():
    """docs/DETAILS.md has the six rows in this order (the demo's are checked with the rest of its table), and the notes
    under them name each row's round by its new number. The README, since 30 Dec, says the first two on their own,
    before the table with the other four."""
    said, rows = {}, {}
    for page in ("README.md", "docs/DETAILS.md"):
        lines = (ROOT / page).read_text(encoding="utf-8").splitlines()
        first = next(i for i, line in enumerate(lines) if line.startswith("| What theme 03 asks for |")) + 2
        table = lines[first:next(i for i in range(first, len(lines)) if not lines[i].startswith("|"))]
        rows[page] = [line.split("|")[1].strip() for line in table]
        said[page] = " ".join(" ".join(lines).split())
    assert _rows(rows["docs/DETAILS.md"]) == list(ROWS)
    madrid = "The same, with the City of Madrid's real suppliers and amounts"      # round 9, under the money of round 4
    assert rows["README.md"].index(madrid) == 3
    assert _rows(r for r in rows["README.md"] if r != madrid) == list(ROWS[2:])
    top = said["README.md"]
    assert (top.index("| **Meko**, the live service | **56** | **0** |") < top.index("a shared table let €370,107 through")
            < top.index("| What theme 03 asks for |"))
    assert ("Every column has the same agents, name checks and call-backs, and the agents in silos remember their own "
            "clues for the same 30 days: all that changes is what they share. The table was measured on our simulator "
            "(rounds 4 and 9).") in top
    assert "once it learns what a person approves, acts as early as Meko (round 19)" in top
    assert ("**Notes.** Row 1 (round 20) ran on real Meko, rows 2 (round 16) and 3-6 (round 4) on our offline simulator "
            "of Meko.") in said["docs/DETAILS.md"]
    for number in ("Row 1 is [round 20](", "Row 2 is round 16,", "Rows 3-6 are [round 4]("):
        assert said["docs/DETAILS.md"].count(number) == 1, number


def test_the_scoreboard_counts_the_events_of_round_4s_forty_periods():
    """The theme asks for a stream of up to ~2,000 events: the README's long form, docs/DETAILS.md, gives the size of
    each of round 4's periods."""
    from payee_sentinel.scenario import generate
    from payee_sentinel.verify import pages
    sizes = [len(generate(seed).events) for seed in (501 + 10 * chain + i for chain in range(10) for i in range(4))]
    readme = pages()
    assert f"about {round(sum(sizes) / len(sizes), -2):,.0f} events ({min(sizes):,} to {max(sizes):,})" in readme


def _boards(at) -> list[str]:
    """The boards on the page, the story's first, each checked: its weights add up to its risk, or it says why not."""
    boards = [h.proto.body for h in at.get("html") if 'class="mb real' in h.proto.body]
    for b in boards:
        if 'class="mb real by"' in b:       # the tab's, at a glance: a mark for each clue, and no weight in sight
            assert b.count("<i title=") == sum(map(int, re.findall(r"<em>(\d+) clues?</em>", b))) and "counts once" not in b
            continue
        risk = re.search(r"Risk (\d+)", b)
        adds_up = not risk or sum(map(int, re.findall(r"<em>\+(\d+)</em>", b))) == int(risk[1])
        assert adds_up != ("counts once" in b or "The match adds" in b), b
    return boards


def test_a_step_in_which_both_teams_end_the_same_is_told_once():
    """Four of the fourteen recorded steps: one outcome for both teams, the page's short words, and what each team knew
    folded. The short words hold the chapter's own facts, and the chapter's text is still there, folded."""
    told, short = [], _constant("SHORT")
    for careful in (False, True):
        at = AppTest.from_file(APP, default_timeout=120).run()
        if careful:
            _button(at, "Watch that week, day by day").click()
            at.run()
        _button(at, "Start on Monday morning").click()
        at.run()
        while True:
            assert not at.exception
            chapter, outcomes = at.session_state["story"].done[-1]
            ends, alerts = list(outcomes.values()), [x.value for x in [*at.info, *at.success, *at.error, *at.warning]]
            if chapter.kind == "events" and ends[0].headline == ends[1].headline:
                told.append(chapter.key)
                assert alerts.count(f"**Both teams:** {ends[0].headline}") == 1 and ends[0].headline not in alerts
                assert [e.label for e in at.expander if e.label.startswith(("What each team knew: risk", "Step by step: what each"))] == [
                    {"careful_mon": "What each team knew: risk 0 on its own, risk 1 sharing memory",
                     "careful_wed": "What each team knew: risk 3 on its own, risk 5 sharing memory"}.get(
                         chapter.key, "Step by step: what each agent did")]
            shown = [m.value for m in at.markdown] + [c.value for c in at.caption]
            assert chapter.story in shown                       # on the page, or folded under the page's own words
            assert len(next(x for x in shown if x in (short.get(chapter.key), chapter.story)).split()) <= 50
            following = [b for b in at.button if b.key == "next_main"]
            if not following:
                break
            following[0].click()
            at.run()
    assert told == ["mon1", "mon2", "careful_mon", "careful_wed"]


def test_click_through_the_story_with_a_promotion(monkeypatch):
    monkeypatch.delenv("MEKO_API_KEY", raising=False)
    monkeypatch.setattr("payee_sentinel.context.load_env", lambda *a, **k: None)
    monkeypatch.setattr("payee_sentinel.context.replay.latest_recording", lambda *a, **k: None)   # the simulator
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert not at.exception
    ends = {"Agents in silos (today)": "€85,250", "Sharing memory in Meko": "€0",
            "Week 3: another company": "21 h early"}   # the first screen tells where the story ends: checked below
    assert {m.label: m.value for m in at.metric if m.label in ends} == ends
    for step in range(4):                                # Monday, Tuesday, payment run, audit
        _button(at, "Next:").click()
        at.run()
        assert not at.exception
        # each step's board (31 Dec): on Monday, who can read the notes; on Tuesday, what the agent that decides found
        boards = _boards(at)
        if step == 0:
            # both teams end the day the same: told once, with one board that says who can read the notes in each
            assert "Only the agent that wrote a note can read it, and the portal agent has no payment to stop." in boards[0]
            assert "Any agent can find them" in boards[0] and "both" in boards[0].split('"')[1]
            assert len([x for x in [*at.info, *at.success, *at.error, *at.warning] if x.value.startswith("**Both teams:** Signals")]) == 1
        if step == 1:                                    # Tuesday: the vendor-master agent blocks the change
            assert any("Bank change blocked" in m.value for m in at.markdown)
            silos, shared = boards[:2]
            assert all(x in silos for x in ("1 found", "Portal agent, 6 notes · Inbox agent, 3 notes",
                                            "Risk 2: it blocks from 6.", "Bank change applied"))
            assert all(x in shared for x in ("11 found", "Risk 19: it blocks from 6. Each kind of note counts once.",
                                             "Bank change blocked"))
            assert "Out of its reach" not in shared
    assert any("bank change blocked." in m.value for m in at.markdown)   # the auditor's explanation
    assert any("**mid → high**" in m.value for m in at.markdown)       # Meko's self-learning loop fixed a search
    assert any("**Found at Bertoli Imballaggi S.r.l.:**" in m.value for m in at.markdown)   # looking back, week 1
    assert any(s.label == "Open a decision's trace" for s in at.selectbox)   # in «What Meko recorded»
    _button(at, "Promote to collective memory").click()  # a person approves the pattern
    at.run()
    assert any("Promoted to Meko's collective memory" in s.value for s in at.success)
    while at.subheader[0].value != "Two weeks later":
        _button(at, "Next:").click()
        at.run()
        assert not at.exception
    metrics = {m.label + str(i): m.value for i, m in enumerate(at.metric) if m.label == "Sent to the attackers"}
    assert sorted(metrics.values()) == ["€0", "€85,250"]
    assert any("Bergmann Verpackung GmbH: stopped Tue 24 Nov 09:05" in m.value for m in at.markdown)
    assert any("after Bergmann's confirmed case" in m.value for m in at.markdown)   # the loop runs for week 2 too
    def real_case():                                     # the two companies one fake supplier robbed, each fact sourced
        return [c.value for c in at.caption if "more than $120 million from two companies" in c.value]
    assert not real_case()
    _button(at, "Next:").click()                         # week 3, Monday: another company in the consortium
    at.run()
    assert len(real_case()) == 1 and "justice.gov/usao-sdny" in real_case()[0] and "theregister.com" in real_case()[0]
    assert real_case()[0].count("$") == 1                # a pair of them would be drawn as a formula
    assert any("bank details frozen by an approved pattern (Mon 13:20)" in s.value for s in at.success)
    frozen = _boards(at)[1]                              # by the pattern a person approved, not by a limit of its own
    assert "Risk 15. Each kind of note counts once. The match adds 4." in frozen and "it blocks from" not in frozen
    assert any("**Found at Lerche Hydraulik GmbH:**" in m.value for m in at.markdown)  # Weller looks back by fingerprint
    for shown in (1, 0):                                 # Tuesday, then what the consortium shares
        _button(at, "Next:").click()
        at.run()
        assert not at.exception and len(real_case()) == shown
        assert not shown or "already frozen, and that blocks every change." in _boards(at)[1]     # since Monday
    assert any("frozen Mon 30 Nov 13:20, 21 hours before the attacker asked" in m.value for m in at.markdown)
    assert any("after Brenner's confirmed case" in e.label for e in at.expander)     # and in Weller's own account
    curve = next(d.value for d in at.dataframe if "best_after" in d.value.columns)  # one row per confirmed case
    assert list(curve["company"]) == ["Hallberg", "Hallberg", "Weller"] and set(curve["after"]) == {"high"}
    assert _button(at, "End of the story").disabled
    assert any("records verified." in c.value for c in at.caption)                     # every shared record signed
    _button(at, "Forge a revocation").click()            # a crew holding Weller's stolen Meko key
    at.run()
    assert not at.exception
    assert any("Dropped: a revocation in Hallberg Components GmbH's name for the Nordwind Logistik GmbH case" in s.value
               for s in at.success)
    assert any("dropped: a revocation in Hallberg Components GmbH's name" in c.value for c in at.caption)
    _button(at, "Take it back").click()                  # a member takes a case back
    at.run()
    assert not at.exception
    assert any("took back the Nordwind Logistik GmbH case: 2 fingerprints left the shared list" in i.value
               for i in at.info)


def test_on_the_simulator_next_promotes_too_so_week_3_ends_as_the_first_screen_says(monkeypatch):
    """A visitor who only presses the sidebar's main button sees the first screen's «21 h early»: after the audit
    it is «Promote and continue» on the simulator too, as in the replays (a plain Next would skip the person's
    approval, and week 3 would end 6 hours after the attacker asks)."""
    monkeypatch.delenv("MEKO_API_KEY", raising=False)
    monkeypatch.setattr("payee_sentinel.context.load_env", lambda *a, **k: None)
    monkeypatch.setattr("payee_sentinel.context.replay.latest_recording", lambda *a, **k: None)   # the simulator
    at = AppTest.from_file(APP, default_timeout=120).run()
    pressed = []
    while (go := at.sidebar.button[0]).label != "End of the story":
        pressed.append(go.label)
        go.click()
        at.run()
        assert not at.exception
    assert pressed.count("Promote and continue") == 1
    assert pressed[pressed.index("Promote and continue") - 1] == "Next: Thursday · why?"   # right after the audit
    assert any("frozen Mon 30 Nov 13:20, 21 hours before the attacker asked" in m.value for m in at.markdown)


def test_the_public_demo_opens_on_the_real_meko_recording(monkeypatch):
    """What a visitor without a key gets: the replay of the run recorded on real Meko, from the first screen's Start
    button to the end of week 3."""
    monkeypatch.delenv("MEKO_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr("payee_sentinel.context.load_env", lambda *a, **k: None)
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert not at.exception
    assert _engine(at).value == "Replay of a recorded run"
    # the first screen says what a check at payment time cannot see, as the README's top does
    assert any(m.value.startswith("**What a check at payment time cannot see:**") for m in at.markdown)
    # and, under Start, it says what Meko adds, as the README's top does, with the same first sentence
    adds = [m.value for m in at.markdown if m.value.startswith("**What Meko adds: it recognises")]
    readme = " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())
    assert len(adds) == 1 and f"**{adds[0].split('**')[1]}**" in readme
    from payee_sentinel.context.replay import latest_recording
    newest = json.loads(latest_recording().read_text(encoding="utf-8"))
    german_week2 = bool(newest.get("german_week2"))
    assert latest_recording().name.startswith("real-meko-2026-12-")     # the demo opens on a run on real Meko
    assert any(f"Replay of a real Meko run recorded {newest['recorded_at'][:10]}" in c.value for c in at.caption)
    # since 27 Dec the silos of that run were recorded on real Meko too, and the first screen and the sidebar say so
    assert any(c.value.startswith("You are watching a replay of real Meko: sharing recorded on 10 Dec, silos on 27 "
                                  "Dec, each agent in its own Meko conversation.") for c in at.caption)
    assert any(c.value.endswith("The agents in silos too, on real Meko, recorded 2026-12-27: each agent in its own "
                                "Meko conversation") for c in at.sidebar.caption)
    assert any("Ledger: a local SQLite copy" in c.value for c in at.caption)   # no Postgres details, no problem
    # «What Meko recorded» shows the run in Meko's own portal (docs/media, screenshots of 16 Dec)
    assert any(e.label.startswith("In Meko's own portal: the run recorded on 10 Dec") for e in at.expander)
    # «Measured results» keeps the paragraph on what Meko adds over a shared table, word for word (folded), as the
    # README's long form, docs/DETAILS.md, has it under «The scoreboard, row by row»
    from payee_sentinel.verify import pages
    readme = pages()
    adds = [m.value for m in at.markdown if m.value.startswith("**What Meko adds over a shared table:**")]
    assert len(adds) == 1 and " ".join(adds[0].split()) in readme
    recall = [m.value for m in at.markdown if m.value.startswith("**Recall by meaning:**")]
    assert len(recall) == 1 and " ".join(recall[0].split()) in readme
    # «Measured results» has round 4's attack bank by family, as data/round4/families.json counts it
    fam = json.loads((ROOT / "data" / "round4" / "families.json").read_text(encoding="utf-8"))["lanes"]
    bank = next(t.value for t in at.table if "Payee Sentinel (Meko)" in t.value.columns).set_index("")
    assert bank.loc["All 320 attacks", "Payee Sentinel (Meko)"] == str(fam["meko"]["stopped"])
    assert bank.loc["All 320 attacks", "Each system alone, no best practices"] == str(
        fam["silos_no_best_practices"]["stopped"])
    assert bank.loc["Honest suppliers frozen by mistake", "A shared table"] == str(
        fam["shared_table"]["later_periods"]["honest_suppliers_frozen"])
    assert bank.loc["Honest bank changes blocked by mistake, of 420", "Payee Sentinel (Meko)"] == str(
        fam["meko"]["later_periods"]["honest_changes_blocked"]) and fam["meko"]["later_periods"]["honest_changes"] == 420
    assert bank.loc["Honest payments that waited for an analyst's call", "Payee Sentinel (Meko)"] == str(
        fam["meko"]["later_periods"]["honest_payments_called"])
    # «Measured results» shows rounds 6, 7 and 20 as they came out of their runs on real Meko (data/round6, 7 and 20)
    s6, s7, s20 = (json.loads((ROOT / "data" / r / "results.json").read_text(encoding="utf-8"))["summary"]
                   for r in ("round6", "round7", "round20"))
    seven = ("de", "es", "fr", "it", "nl", "pl", "pt")
    n20 = lambda lane, kind: sum(s20[f"{lane}/{lang}/{kind}"]["flagged"] for lang in seven)  # noqa: E731
    rows20 = json.loads((ROOT / "data" / "round20" / "results.json").read_text(encoding="utf-8"))["rows"]
    by_scam = sum(all(r["meko"]["flagged"] for r in rows20 if r["source"] == s)       # counted by scam, of 8
                  for s in {r["source"] for r in rows20 if r["label"] == "scam"})
    spec = importlib.util.spec_from_file_location("round6_meaning", ROOT / "scripts" / "round6_meaning.py")
    r6 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(r6)
    k2 = r6.keyword_flags(20, min_len=2)     # keyword search run again without one-letter words (52 and 13)
    meaning = next(t.value for t in at.table if "Meko (by meaning)" in t.value.columns).set_index("")
    for lane, col in (("keywords", "Keyword search (full text)"), ("meko", "Meko (by meaning)")):
        f = lambda key: (s6 if key.startswith(("heavy", "light")) else s7)[f"{lane}/{key}"]["flagged"]  # noqa: E731
        assert meaning.loc["In English: scams recognised (of 40)", col] == str(f("heavy/scam") + f("en/scam"))
        assert meaning.loc["In English: legitimate changes flagged (of 40)", col] == str(
            f("heavy/legitimate") + f("en/legitimate"))
        assert meaning.loc["In seven other languages: scams recognised (of 56)", col] == str(n20(lane, "scam"))
        assert meaning.loc["In seven other languages: legitimate changes flagged (of 56)", col] == str(
            n20(lane, "legitimate"))
    # ... theme 03's scoreboard on top, round 4 as docs/RESULTS.md reports it
    board = next(t.value for t in at.table if "Shared memory in Meko" in t.value.columns).set_index("")
    assert _rows(board.index) == list(ROWS)
    assert any(c.value.startswith("Row 1: round 20, on real Meko (the next section). Row 2: round 16, on our simulator with "
                                  "real Meko's verdicts, at the same friction. Rows 3-6: round 4,") for c in at.caption)
    for lane, col in (("silos", "Each agent in its own system"), ("table", "A shared table"),
                      ("meko", "Shared memory in Meko")):
        r4 = _round4()[lane]
        assert board.loc["Attacks stopped before the theft (of 320)", col] == r4["stopped"]
        assert board.loc["Money that reached the thieves", col] == r4["money"]
        assert float(board.loc[next(i for i in board.index if i.startswith("False positives")), col]) == float(
            r4["frictions"])
        assert board.loc["Steps before the theft, on average", col] == r4["steps"]
    # ... and rows 1 and 2 as the scoreboard of docs/DETAILS.md has them
    top = " ".join((ROOT / "docs" / "DETAILS.md").read_text(encoding="utf-8").split())
    for label in ("A known scam rewritten by another model in seven languages (16 cases: 8 scams and 8 legitimate changes): recognised, of 56",
                  "Money let through in 75 periods by a crew that keeps telling scams again"):
        silos, table, meko = (board.loc[label, c] for c in ("Each agent in its own system", "A shared table",
                                                            "Shared memory in Meko"))
        first, _, rest = meko.partition(" ")       # DETAILS bolds Meko's number
        assert f"| {label} | {silos} | {table} | **{first}**{' ' + rest if rest else ''} |" in top
    # ... and round 11 as its one run came out (data/round11/summary.json)
    s11 = json.loads((ROOT / "data" / "round11" / "summary.json").read_text(encoding="utf-8"))["lanes"]
    learns = next(t.value for t in at.table if "" in t.value.columns
                  and "Steps before the theft (periods 2-4)" in set(t.value[""])).set_index("")
    assert learns.loc["Attacks stopped (of 320)", "Meko"] == "319 / 319" == (
        f"{s11['meko']['static']['stopped']} / {s11['meko']['adaptive_mean']['stopped']}")
    assert learns.loc["Money sent to attackers", "Shared table"] == "€0 / €0"
    assert learns.loc["Money sent to attackers", "Meko"] == f"€0 / €{s11['meko']['adaptive_mean']['loss']:,.0f}"
    assert learns.loc["Steps before the theft (periods 2-4)", "Meko"] == "2.71 / 2.62"
    # ... and round 17's crew that has read the code (data/round17/test.json)
    s17 = json.loads((ROOT / "data" / "round17" / "test.json").read_text(encoding="utf-8"))["summary"]
    insider = next(t.value for t in at.table if "" in t.value.columns
                   and "Attempts that got money out (of 320)" in set(t.value[""])).set_index("")
    assert insider.loc["Money sent to the crew", "Meko"] == insider.loc["Money sent to the crew", "Shared table"] == (
        f"€{s17['lanes']['meko']['insider']['loss']:,.0f}") == "€2,957,884"
    assert insider.loc["Attempts that got money out (of 320)", "Silos with best practices"] == "48.7"
    assert any("24 of its 960 attempts" in c.value and "On all 4,160 attempts" in c.value
               and "1.5 steps earlier" in c.value for c in at.caption)
    pick = next(s for s in at.selectbox if s.label == "A new email")          # the explorer opens on round 20
    assert pick.value == "S6-es" and len(pick.options) == len(set(pick.options)) == 112
    keywords, meko = (t.value.iloc[0, 0] for t in at.table if "Nearest confirmed cases" in t.value.columns)
    assert keywords.startswith("L1 ·") and meko.startswith("S6 ·")    # the careful thief, in Spanish: only Meko
    next(r for r in at.radio if r.label == "Round").set_value("Round 7 · German and Spanish (1 Dec)").run()
    assert not at.exception
    pick = next(s for s in at.selectbox if s.label == "A new email")          # round 7, as before
    assert pick.value == "S1-de1" and len(pick.options) == len(set(pick.options)) == 96   # each one tells apart
    keywords, meko = (t.value.iloc[0, 0] for t in at.table if "Nearest confirmed cases" in t.value.columns)
    assert keywords.startswith("L3 ·") and meko.startswith("S1 ·")    # the demo's trick in German: only Meko finds it
    # before the first step, «What Meko recorded» shows the whole run, not a tab that looks empty (31 Dec), and its
    # first table is a decision with the memories behind it
    whole = {m.label: m.value for m in _tab(at, "What Meko recorded").metric}
    said = [m.value for m in _tab(at, "What Meko recorded").markdown]
    # (1 Jan: the picture comes first, and the counts of the whole run under it)
    recorded = _tab(at, "What Meko recorded")
    assert [s.value for s in recorded.subheader] == ["Every decision leaves its trace in Meko"]
    assert said[0].startswith("- Reasoning saved in Meko: Risk 19")
    assert "**The whole recorded run, all 11 steps.** Play it in «Story», and this tab grows with each step." in said
    # each part of Meko the run used, in sight; the tables that prove them, folded (31 Dec: they were four screens)
    assert list(whole)[:8] == ["Memories written", "Searches", "Decision traces", "Promoted", "Fewer tokens",
                               "Questions fixed", "Model calls", "SQL queries"]
    assert (whole["Fewer tokens"], whole["Questions fixed"]) == ("79%", "3 of 3")
    folded = [e.label for e in _tab(at, "What Meko recorded").expander]
    assert folded == ["Each clue: who wrote it, when, its weight and its id in Meko",
                      "Also in this run · fewer tokens: 79% · questions fixed: 3 of 3 · model calls: \\$0.0030 · SQL queries: 35",
                      "All 13 decisions, one row each", "Tokens, by Meko's own count",
                      "Meko's self-learning, question by question",
                      "The ledger, in SQL: payments, bank changes and suppliers", "Every call to Meko: 172",
                      "In Meko's own portal: the run recorded on 10 Dec (screenshots of 16 Dec)"]
    # ... and the decision that stopped the thief, drawn with the eleven memories behind it and the id of its trace
    drawn, each = (next(h.proto.body for h in _tab(at, "What Meko recorded").get("html") if f'class="{kind}"' in h.proto.body)
                   for kind in ("mb real by", "mb real"))
    assert re.findall(r"<b>([^<]+ agent)</b><span>(?:<i [^>]*></i>)+</span><em>(\d+) clues</em>", drawn) == [
        ("Portal agent", "6"), ("Inbox agent", "3"), ("Vendor-master agent", "2")]
    assert drawn.count("<i title=") == each.count("<li ") == 11 and "Risk 19: it blocks from 6." in drawn and "bd17ce0b" in drawn
    # «Measured results» opens with three comparisons, their figures from the rounds' own files. The price and the
    # money lost to retold scams are two lines under them that open, each named by what it says (1 Jan: they were five)
    bars, price, retold = (h.proto.body for h in _tab(at, "Measured results").get("html") if 'class="rs"' in h.proto.body)
    assert [x.count("<section") for x in (bars, price, retold)] == [3, 1, 1]
    # what Meko adds comes first, and the largest; then the 320 attacks, where a shared table does as well, and says so
    assert re.findall(r'<section class="([^"]*)"><h4>([^<]+)</h4>', bars) == [
        ("big", "Scam emails recognised, of&nbsp;56"), ("lost", "Money that reached the thieves"), ("", "Steps before the money leaves")]
    assert "Here a shared table does as well as Meko: 319 of the 320 stopped." in bars
    assert all(x in bars for x in ("€710,176", "€12,535", "1.34", "1.51", "2.88", "41 to 52")) and "4.20" in price
    assert all(x in retold for x in ("€3,531,262", "€370,107", "€261,681"))
    assert [e.label for e in _tab(at, "Measured results").expander][:3] == [
        "**The price:** one or two calls a week to honest suppliers",
        "**Money lost to retold scams,** in 600 simulated attacks",
        "**With every check in place:** a careful thief still gets €24,615 from agents in silos"]
    # the price in calls: what was held, blocked or frozen by mistake and what waited, over the 30 periods of six weeks
    r4 = json.loads((ROOT / "data" / "round4" / "families.json").read_text(encoding="utf-8"))["lanes"]
    calls = {lane: sum(r4[lane]["later_periods"][k] for k in (
        "honest_payments_held", "honest_changes_blocked", "honest_suppliers_frozen", "honest_payments_called"))
        for lane in ("meko", "shared_table")}
    assert calls == {"meko": 319, "shared_table": 313}
    # (a change the supplier had just confirmed on an old number needs no call: a click)
    weeks = 6 * r4["meko"]["later_periods"]["periods"]
    assert all(1 < (n - r4[lane]["later_periods"]["honest_changes_confirmed"]) / weeks < 2 for lane, n in calls.items())
    assert "With the payments that wait for a call, that is one or two calls a week, as with a shared table." in price
    # ... and how an honest one is released: the board that blocked it, a person's button, and what happens then
    board = lambda: next(h.proto.body for h in at.get("html") if "memory holds about Bakker Elektro" in h.proto.body)  # noqa: E731
    assert "Risk 7: it blocks from 6." in board() and "<strong>Bank change blocked</strong>" in board()
    at.button(key="honest_button").click()
    at.run()
    assert not at.exception and "honest_button" not in [b.key for b in at.button]
    assert "Risk 0: a person closed these notes." in board() and "<strong>Bank change applied</strong>" in board()
    assert "€2,787 leaves on Thursday 29 Oct" in board() and board().count("<li ") == 4
    later = r4["meko"]["later_periods"]
    assert round(later["honest_changes"] / later["honest_changes_blocked"]) == 5      # «about one in five»
    assert any(m.value == f"**Released in time.** In this test, {later['honest_changes_blocked']} of {later['honest_changes']} honest "
               f"bank changes were stopped like this. In {later['honest_changes_confirmed']}, the supplier had just confirmed on an old "
               f"number: one click. The other {later['honest_changes_blocked'] - later['honest_changes_confirmed']} needed that call. Only "
               f"{later['honest_changes_rushed']} of the {later['honest_changes_blocked']} had a payment due within a day."
               for m in at.markdown)
    _button(at, "Start on Monday morning").click()
    at.run()
    assert not at.exception
    assert at.subheader[0].value == "Monday · the supplier portal"
    assert any(b.key == "next_main" for b in at.button)  # Next at the end of the step too: phones fold the sidebar
    for _ in range(3):                                   # Tuesday, payment run, audit
        _button(at, "Next:").click()
        at.run()
        assert not at.exception
    assert any("**low → high**" in m.value for m in at.markdown)       # what real Meko's self-learning loop did
    assert any("drafts a warning to the real supplier" in m.value for m in at.markdown)   # the model's, recorded
    assert any("writes the attack pattern for the other agents" in m.value for m in at.markdown)
    # no memory id in full on screen: since 11 Dec the model keeps ids out of its sentences, and an id in an older
    # recording's text shows by its first 8 characters
    assert not any(re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-", m.value) for m in at.markdown)
    # in the recorded run a person promoted the pattern here: Next is «Promote and continue», in the sidebar and at the
    # end of the step; «What Meko recorded» says its counts are the steps so far, and gives the whole run's
    assert not any(b.label.startswith("Next:") for b in at.button)
    assert sorted(b.key == "next_main" for b in at.button if b.label == "Promote and continue") == [False, True]
    so_far = next(m.value for m in at.markdown if m.value.startswith("**So far: step 4 of 11.**"))
    _button(at, "Promote to collective memory").click()
    at.run()
    while (b := next((b for b in at.button if b.label.startswith("Next:")), None)) and not b.disabled:
        b.click()
        at.run()
        assert not at.exception
        if at.subheader[0].value == "Two weeks later":
            assert sorted(m.value for m in at.metric if m.label == "Sent to the attackers") == ["€0", "€85,250"]
        if at.subheader[0].value == {True: "Week 2, Tuesday · the same request",       # why memory and not a table
                                     False: "Week 3, Tuesday · the same mule account"}[german_week2]:
            assert n20("meko", "legitimate") == 0 and any(
                f"recognised by meaning {n20('meko', 'scam')} times out of 56 [93.6-100 %] (by scam, {by_scam} of 8 "
                f"[63.1-100 %]), with no false alarm, against "
                f"{n20('keywords', 'scam')} to {k2['scam']} with {n20('keywords', 'legitimate')} to "
                f"{k2['legitimate']} false alarms for keyword search («Measured results»"
                in c.value for c in at.caption)
    assert at.subheader[0].value == "What the consortium shares"
    assert any("frozen Mon 30 Nov 13:20, 21 hours before the attacker asked" in m.value for m in at.markdown)
    table = next(d.value for d in at.dataframe if "fingerprint" in d.value.columns)   # fingerprints, not values
    assert "value" not in table.columns and table["fingerprint"].str.startswith("fp-").all()
    # one pattern a person promoted; the consortium's copy of it into Weller's datapacks is not a person's promotion
    assert {m.label: m.value for m in at.metric}["Promoted"] == "1"
    # the run was recorded signed: every record the members shared verifies, and a forged revocation is dropped here
    assert any("12 records verified." in c.value for c in at.caption)
    _button(at, "Forge a revocation").click()
    at.run()
    assert not at.exception
    assert any("In this replay the record is checked here" in s.value for s in at.success)
    assert any("dropped: a revocation in Hallberg Components GmbH's name" in c.value for c in at.caption)
    # «What Meko recorded»: Meko's own count of tokens, as its context searches returned it, and the model's tokens
    rec = json.loads(latest_recording().read_text(encoding="utf-8"))
    counts = [e["last_search"]["token_savings"] for e in rec["entries"]
              if (e.get("last_search") or {}).get("token_savings")]
    weighed = sum(t.get("total_tokens") or 0 for t in counts)
    sent = sum((t.get(b) or {}).get("tokens_sent") or 0 for t in counts for b in ("memory", "knowledge_base"))
    used = sum(a["usage"]["input_tokens"] + a["usage"]["output_tokens"] for a in rec["llm"]["answers"])
    tiles = {m.label: m.value for m in at.metric}
    assert tiles["Context Meko estimated"] == f"{weighed:,}" and tiles["Sent back to the agents"] == f"{sent:,}"
    assert tiles["Model tokens in Meko"] == f"{used:,}"
    assert any(f"Hallberg and Weller searched {len(counts)} times" in c.value for c in at.caption)
    # the whole run's counts, said at step 4 next to the steps so far, are the ones the tab shows at the end
    assert any(m.value == "**The whole run: step 11 of 11.**" for m in at.markdown)
    assert {k: tiles[k] for k in whole} == whole                       # what the tab showed before the first step
    assert so_far == ("**So far: step 4 of 11.** The counts below grow with each step; the whole recorded run: "
                      f"{tiles['Memories written']} memories written, {tiles['Searches']} searches, "
                      f"{tiles['Decision traces']} decision traces and {tiles['Promoted']} pattern promoted by a "
                      f"person; {len(counts)} context searches, in which Meko estimated {weighed:,} tokens and sent "
                      f"back {sent:,}, {1 - sent / weighed:.0%} fewer; {len(rec['llm']['answers'])} model calls, "
                      f"\\${_groq_cost(rec):.4f} at the price Groq lists.")
    # the money: every model call of the run at the price Groq lists for gpt-oss-120b ($0.33 and $0.71 per million)
    assert any(f"the run's {len(rec['llm']['answers'])} model calls cost **\\${_groq_cost(rec):.4f}**; the recording "
               "used a free key." in c.value for c in at.caption)
    assert len(next(d.value for d in at.dataframe if "sent_back" in d.value.columns)) == len(counts)


def test_the_demo_replays_a_run_recorded_on_two_accounts(monkeypatch, tmp_path):
    """Week 3 recorded on two accounts (simulated here, under the label the demo looks for): the replay says that
    Weller is a Meko account of its own, and where the shared case files are."""
    from payee_sentinel.context.local import LocalMeko
    from payee_sentinel.context.replay import Recorder
    from payee_sentinel.story import CHAPTERS, Story

    rec = Recorder(LocalMeko(), "real Meko")
    first = Story(lambda: rec, make_member_store=lambda: rec.member(LocalMeko(), "weller"))
    for ch in CHAPTERS:
        first.advance()
        if ch.key == "audit":
            first.promote("V001")
    path = rec.save(tmp_path / "run.json", first.run_id, **first.recording_flags())
    for key in ("MEKO_API_KEY", "MEKO_API_KEY_2", "ANTHROPIC_API_KEY", "GROQ_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr("payee_sentinel.context.load_env", lambda *a, **k: None)
    monkeypatch.setattr("payee_sentinel.context.replay.latest_recording", lambda *a, **k: path)
    at = AppTest.from_file(APP, default_timeout=120).run()
    # the first screen says how week 3 ran, under «The three days…» since 26 Dec (a caption under Start until then)
    assert any("the second company in a Meko account of its own" in m.value for m in at.markdown)
    _button(at, "Start on Monday morning").click()
    at.run()
    for _ in range(3):                                   # Tuesday, payment run, audit
        _button(at, "Next:").click()
        at.run()
    _button(at, "Promote to collective memory").click()
    at.run()
    while (b := next((b for b in at.button if b.label.startswith("Next:")), None)) and not b.disabled:
        b.click()
        at.run()
        assert not at.exception
        if at.subheader[0].value.startswith("Week 3"):
            assert any("Weller is a Meko account of its own" in c.value for c in at.caption)
    assert at.subheader[0].value == "What the consortium shares"
    assert any("Confirmed case files, in the consortium's datapack" in m.value for m in at.markdown)
    assert any("Weller's own account made" in c.value for c in at.caption)
    # the story's end is not the visit's: from there, one button to the game, in its tab (1 Jan)
    assert any(m.value.startswith("**That was the whole story.**") for m in at.markdown)
    _button(at, "Now try to fool it").click().run()
    assert not at.exception and at.session_state["open_tab"] == "Try to fool it"


def test_the_demo_replays_a_recorded_run(monkeypatch, tmp_path):
    from payee_sentinel.context.local import LocalMeko
    from payee_sentinel.context.replay import Recorder
    from payee_sentinel.story import CHAPTERS, Story

    rec = Recorder(LocalMeko(), "simulator")
    first = Story(lambda: rec)
    for ch in CHAPTERS:
        first.advance()
        if ch.key == "audit":
            first.promote("V001")
    path = rec.save(tmp_path / "run.json", first.run_id, **first.recording_flags())
    monkeypatch.delenv("MEKO_API_KEY", raising=False)
    monkeypatch.setattr("payee_sentinel.context.load_env", lambda *a, **k: None)
    monkeypatch.setattr("payee_sentinel.context.replay.latest_recording", lambda *a, **k: path)
    at = AppTest.from_file(APP, default_timeout=120).run()
    _engine(at).set_value("Replay of a recorded run").run()
    assert any("Replay of a simulator run recorded" in c.value for c in at.caption)
    for _ in range(4):                                   # Monday, Tuesday, payment run, audit
        _button(at, "Next:").click()
        at.run()
        assert not at.exception
    # the recorded run had a promotion here: the sidebar's «Promote and continue» promotes, as recorded, and goes on
    assert not any(b.label.startswith("Next:") for b in at.button)
    next(b for b in at.sidebar.button if b.label == "Promote and continue").click()
    at.run()
    assert not at.exception and at.subheader[0].value == CHAPTERS[4].title
    assert any("Promoted to Meko's collective memory, as in the recorded run" in s.value for s in at.success)
    assert {m.label: m.value for m in at.metric}["Promoted"] == "1"
    while at.subheader[0].value != "Two weeks later":
        _button(at, "Next:").click()
        at.run()
        assert not at.exception
    metrics = [m.value for m in at.metric if m.label == "Sent to the attackers"]
    assert sorted(metrics) == ["€0", "€85,250"]
    while (b := next((b for b in at.button if b.label.startswith("Next:")), None)) and not b.disabled:
        b.click()                                        # week 3 runs on the simulator after the replay
        at.run()
        assert not at.exception


def test_the_demo_offers_the_run_with_the_investigator_next_to_the_default_one(monkeypatch):
    """The demo opens on the 10 Dec run (its self-learning loop shows low → high) and offers the 14 Dec run, where
    week 2's doubtful payment goes to the investigator and its decision trace keeps the ledger's SQL."""
    monkeypatch.setattr("payee_sentinel.context.load_env", lambda *a, **k: None)
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert _engine(at).value == "Replay of a recorded run"
    assert "Replay with the investigator (14 Dec)" in _engine(at).options
    _engine(at).set_value("Replay with the investigator (14 Dec)").run()
    assert not at.exception
    for i in range(7):                                   # Monday to week 2's Thursday
        if i == 4:                                       # in the recorded run a person promoted the pattern here:
            go = next(b for b in at.button if b.key == "next_main")       # the button at the end of the step
            assert go.label == "Promote and continue"                     # promotes, as recorded, and goes on
        else:
            go = _button(at, "Next:")
        go.click()
        at.run()
        assert not at.exception
    assert at.subheader[0].value == "Week 2, Thursday · the payment run"
    said = " ".join(m.value for m in at.markdown)
    assert "the investigator (openai/gpt-oss-120b) read" in said.lower() and "no objection" in said
    while (b := next((b for b in at.button if b.label.startswith("Next:")), None)) and not b.disabled:
        b.click()
        at.run()
        assert not at.exception
    # «What Meko recorded»: the money counts the investigator's call too, though it is not tracked in Meko
    rec = json.loads((ROOT / "recordings" / "investigator" / "real-meko-2026-12-14-8b5db54b.json")
                     .read_text(encoding="utf-8"))
    n = len(rec["llm"]["answers"])
    assert any(f"the run's {n} model calls, the investigator's 1 included, cost **\\${_groq_cost(rec):.4f}**"
               in c.value for c in at.caption)
    # «Open a decision's trace» opens on the investigator's decision, this run's point, and not on week 1's block, with
    # what it read in Meko and the ledger's SQL
    trace = next(s for s in at.selectbox if s.label == "Open a decision's trace")
    assert trace.index == len(trace.options) - 1 == 13          # the run's last decision, 14 of 14
    assert any("so the investigator (openai/gpt-oss-120b) was asked: **no objection**" in m.value for m in at.markdown)
    assert any("The ledger's SQL behind this decision" in m.value for m in at.markdown)


def test_the_pilot_tab_runs_the_rules_on_the_example_before_the_payment_run():
    """«Try your own files» opens on the invented example, at the first run with something held back: the run of
    15 Oct sends 2 transfers to the bank and keeps the EUR 42,180 to Lithuania out of the file."""
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert not at.exception
    tab = next(t for t in at.tabs if t.label == "Try your own files")
    assert tab.selectbox[0].value.strftime("%Y-%m-%d") == "2026-10-15"
    text = " ".join(m.value for m in tab.markdown)
    assert "**2 transfers go in this run's bank file" in text and "1 stays out of it.**" in text
    # the three ways out, in red, amber and green, and the payment that waits, drawn: why, with each reason's weight, and
    # whom to call
    assert ":red[**1**] :red[**€42,180.00**]" in text and ":orange[**1**]" in text and ":green[**72**]" in text
    board, = (h.proto.body for h in tab.get("html"))
    assert "Lindqvist Kunststoff GmbH, invoice INV-1074" in board and "€42,180.00 held for a person" in board
    assert "LT370000083813256149" in board and "Call back <b>+49 69 90009 102</b>" in board
    weights = [int(w) for w in re.findall(r"<em>\+(\d+)</em>", board)]
    assert len(weights) == 8 and sum(weights) == 12 and "Risk 12: it holds a payment from 7." in board
    assert not tab.error


def test_the_demo_offers_the_careful_thiefs_week_recorded_on_real_meko(monkeypatch):
    """Round 21's one run on real Meko (docs/RESULTS.md), a week of its own with both best practices in both teams,
    replayed with no key and no model: silos pay the careful thief €24,615 and Meko's lane holds the payment. Its first
    screen gives the figure with its round and its limits (one week, one attack, the clerk's lapse included)."""
    monkeypatch.setattr("payee_sentinel.context.load_env", lambda *a, **k: None)
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert "Replay of a careful thief's week (18 Dec)" in _engine(at).options
    _engine(at).set_value("Replay of a careful thief's week (18 Dec)").run()
    assert not at.exception
    assert at.subheader[0].value == "And if both teams check everything?"
    said = " ".join(c.value for c in at.caption)
    assert "it is one week and one attack, chosen before the run by a rule" in said
    assert "the clerk's lapse, calling the number in the email, is part of it" in said
    assert "Language model off: this week was recorded with the rules alone" in said
    assert "recorded on real Meko on 2026-12-18, with the rules alone (the siloed team on our simulator). 3 steps, " \
           "then the second company in 2 more" in said
    assert [m.value for m in at.metric][:3] == ["€24,615", "€0", "€18,940 → €0"]
    assert "a shared list of accounts stops him at the second company" in said       # what else would stop him, in sight
    for title in ("Monday 7 Dec · Kessler Antriebe's real bank change", "Wednesday · from Dupont's own mailbox",
                  "Thursday · the payment run"):
        _button(at, "Next:").click()
        at.run()
        assert not at.exception and at.subheader[0].value == title
        assert _button(at, "Back to the three weeks").key == "back_main"       # the way out, at every step (31 Dec)
        if title.startswith("Wednesday"):       # both columns are red that day: the page says why, with each lane's risk
            assert any(i.value.startswith("Today both teams accept the change") and "at risk 5 of the 6" in i.value
                       and "the silos, at 3" in i.value for i in at.info)
            lines = " ".join(m.value for m in at.markdown)
            assert "Callback confirmed, risk 5 < 6" in lines and "Callback confirmed, risk 3 < 6" in lines
    assert "€24,615 held: nothing sent to the attacker" in [s.value for s in at.success]          # Meko's column, green
    assert "€24,615 sent to the attacker" in [e.value for e in at.error]
    said = " ".join(m.value for m in at.markdown)
    assert "**Paid €24,615 to FR81 0000 0793 3746 1823 6043 950**" in said
    assert "**Hold €24,615 to Dupont Emballages SAS** — risk 7" in said and "Paid €9,180 to Kessler Antriebe GmbH" in said
    # the week goes on at a second company, from the sidebar and from the end of the step (round 28)
    goes_on = [b for b in at.button if b.label == "Next: he tries a second company" and not b.disabled]
    assert len(goes_on) == 2 and "second_main" in [b.key for b in goes_on]
    _button(at, "Back to the three weeks").click().run()
    assert not at.exception and at.subheader[0].value == "The recorded run, step by step"


@pytest.mark.parametrize("where", [0, 1])                # the sidebar's button and the one at the end of the step
def test_the_careful_thief_goes_on_to_a_second_company(where, monkeypatch):
    """Round 28's run on Meko local (docs/RESULTS.md), opened where the careful week ends: on its own, the second company
    puts the thief on file as a new supplier and pays him; sharing Meko's memory with the first, it blocks the form. The
    page says where the run ran and what else would stop him."""
    monkeypatch.setattr("payee_sentinel.context.load_env", lambda *a, **k: None)
    at = AppTest.from_file(APP, default_timeout=120).run()
    _engine(at).set_value("Replay of a careful thief's week (18 Dec)").run()
    for _ in range(3):
        _button(at, "Next:").click().run()
    [b for b in at.button if b.label == "Next: he tries a second company"][where].click().run()
    assert not at.exception and at.subheader[0].value == "Monday 14 Dec · a second company, a new supplier"
    assert _engine(at).value == "Replay of the next company he tries (31 Dec)"
    said = " ".join(c.value for c in at.caption)
    assert "Recorded on 31 Dec on Meko's own open-source engine, on a laptop" in said
    assert "Replay of a run recorded on Meko's own open-source engine, on a laptop, 2026-12-31" in said
    assert "The agents in silos too, on the same engine: each agent in its own Meko conversation" in said
    assert "Weller on its own, the comparison, ran there too, in its own Meko conversation" in said
    assert "a person approved is shared" not in said                    # nobody approves a pattern in this week
    assert "The agents in silos made calls of their own on the same engine on 2026-12-31" in said
    assert "**Weller in the consortium (plus what Hallberg confirmed)**" in [m.value for m in at.markdown]
    assert "A new supplier is on file, with the attacker's account" in [e.value for e in at.error]
    assert "Vendor-master agent: new supplier blocked (Mon 09:40)" in [s.value for s in at.success]
    lines = " ".join(m.value for m in at.markdown)
    assert "Risk 0 < 6: **new supplier on file**" in lines and "**New supplier blocked** — risk 6 ≥ 6" in lines
    assert "**the same bank account appears in a confirmed case, Dupont Emballages SAS**" in lines
    assert "not graded" not in lines                                    # Meko local grades no match: the page leaves it out
    _button(at, "Next: Thursday 17 Dec").click().run()
    assert not at.exception and "€18,940 sent to the attacker" in [e.value for e in at.error]
    assert "€18,940 held: nothing sent to the attacker" in [s.value for s in at.success]
    said = " ".join(c.value for c in at.caption)
    assert "A shared list of confirmed accounts would stop him too" in said
    assert "With an account nobody has confirmed yet, both teams pay him" in said
    # «What Meko recorded»: both companies ran in Meko local's one account, so its counts, searches and decisions name
    # the second company's own, and the trace it opens is the one that stopped the thief there
    assert "one account for both companies" in said and "Here the agents of Hallberg and Weller searched 5 times" in said
    trace = next(s for s in at.selectbox if s.label == "Open a decision's trace")
    assert len(trace.options) == 10 == int(next(m.value for m in at.metric if m.label == "Decision traces"))
    assert trace.options[trace.index].endswith("Dupont Emballages SAS: new supplier blocked")
    assert "Earlier confirmed case Meko found for this request: Dupont Emballages SAS (the same bank account)" in " ".join(
        m.value for m in at.markdown)
    searches, decisions = (next(d.value for d in at.dataframe if set(cols) <= set(d.value.columns))
                           for cols in (("weighed", "sent_back"), ("decision", "related_case")))
    assert list(searches["company"]) == ["Hallberg"] * 4 + ["Weller"] and "match" not in searches    # it grades none
    assert list(decisions["company"]) == ["Hallberg"] * 6 + ["Weller"] * 4
    assert _button(at, "End of the story").disabled
    _button(at, "Back to the three weeks").click().run()
    assert not at.exception and at.subheader[0].value == "The recorded run, step by step"


def _in_sight(at) -> list[str]:
    """The captions a judge sees without opening anything: every caption but those inside an expander."""
    shown = [c.value for c in at.caption]
    for e in at.expander:
        for c in e.caption:
            shown.remove(c.value)
    return shown


def test_the_60_second_tour_tells_the_story_in_four_moments_and_jumps_in_any_order(monkeypatch):
    """«In 60 seconds»: the story in four moments, four buttons in a row, the one shown highlighted and its sentence,
    with its number, under them, on each of the four steps (the scene's «See the recorded run» opens the first one).
    Each button replays the recorded run up to that point, with the pattern promoted where a person promoted it, so a stop shows what Next shows there, in
    any order; «Next stop» goes on from each stop, and the last one draws the chain of traces with the ids
    docs/TRACES.md gives under «Who learned from whom». What proves a number or keeps it honest stays in sight."""
    from payee_sentinel.story import CHAPTERS
    monkeypatch.delenv("MEKO_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr("payee_sentinel.context.load_env", lambda *a, **k: None)
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert not at.exception
    stops = lambda: [b.key for b in at.button if (b.key or "").startswith("tour_") and b.key != "tour_next"]  # noqa: E731
    assert not stops() and not [i for i in at.info if i.icon == ":material/tour:"]     # none on the first screen (31 Dec)
    _from_the_scene(at)
    assert stops() == ["tour_tue1", "tour_tue2", "tour_tue3", "tour_network"]
    title = {c.key: c.title for c in CHAPTERS}
    figure = {"tue1": "16:40", "tue2": "09:05", "tue3": "13:20"}         # each moment's number, as its step shows it

    def tiles(at):
        return {m.label: m.value for m in at.metric}

    for key in ("tue3", "tue1", "network", "tue2"):          # out of order
        at.button(key=f"tour_{key}").click().run()
        assert not at.exception
        assert at.subheader[0].value == title[key]
        assert at.button(key=f"tour_{key}").proto.type == "primary"
        here = [i.value for i in at.info if i.icon == ":material/tour:"]
        assert len(here) == 1, key
        if key in figure:
            assert figure[key] in here[0] and any(figure[key] in s.value for s in at.success), key
        shown = _in_sight(at)
        if key == "tue2":                                     # round 20's number, with where it comes from
            assert any("56 times out of 56" in v and "«Measured results», under «Meko and the results»" in v for v in shown)
        if key in ("tue3", "network"):                        # where the comparison ran, and it says so
            assert any("Weller on its own, the comparison, ran on real Meko too (27 Dec)" in v for v in shown)
        # promoted after «Thursday — why?», as in the recorded run, and not before
        promoted = tiles(at).get("Promoted")
        assert promoted == ("0" if key == "tue1" else "1"), (key, promoted)
    # stop 2 is where Next lands after the promotion: the same step, the same counts
    by_tour = tiles(at)
    at = AppTest.from_file(APP, default_timeout=120).run()
    while not at.subheader or at.subheader[0].value != title["tue2"]:
        promote = [b for b in at.sidebar.button if b.label == "Promote and continue"]
        (promote[0] if promote else _button(at.sidebar, "Next:")).click().run()
        assert not at.exception
    assert tiles(at) == by_tour
    # «Next stop» goes on from each stop, and the last one has none
    at = AppTest.from_file(APP, default_timeout=120).run()
    _from_the_scene(at)
    said = [m.value for m in at.markdown if "Searched memory for Nordwind" in m.value and "11 signals" in m.value]
    assert said and "(6 from the portal agent, 3 from the inbox agent and 2 of its own)" in said[0]
    for key in ("tue2", "tue3", "network"):
        at.button(key="tour_next").click().run()
        assert not at.exception and at.subheader[0].value == title[key]
    assert not [b for b in at.button if b.key == "tour_next"]
    # stop 4: the chain of traces, every id from the run, as docs/TRACES.md draws it, with who is who
    chain = at.get("graphviz_chart")
    assert len(chain) == 1
    spec = chain[0].proto.spec
    who = (ROOT / "docs" / "TRACES.md").read_text(encoding="utf-8")
    who = who[who.index("## Who learned from whom"):]
    who = who[:who.index("```", who.index("```mermaid") + 3)]
    for trace in ("bd17ce0b", "09158c24", "fdd1ed02", "7b1bd6d5", "8d7f57b1"):   # 7b1bd6d5: Weller's copy
        assert trace in spec and trace in who, trace
    assert "6 from the portal agent, 3 from the inbox agent and 2 of its own" in spec      # as step 2 says it
    assert "21 h before the thief asks for new bank details" in spec and "21 h before" in who
    assert "both signed by the member that shares them" in spec
    assert any(c.value.startswith("Who is who: Hallberg Components GmbH and Weller Maschinenbau GmbH pay")
               for c in at.caption)
    # in sight: the round-5 table's condition, and the signatures with what they do not cover; the long explanations
    # fold under a label that says what they hold
    shown = _in_sight(at)
    assert "Every lane with Verification of Payee and policy callbacks." in shown
    assert any(v.startswith(":material/verified: Each member signs what it shares") and "not signed" in v
               and "records verified" in v for v in shown)
    labels = [e.label for e in at.expander]
    assert "Details and caveats" not in labels
    assert {"How the two Meko accounts share", "How the signatures are checked"} <= set(labels)
    # the investigator's replay (14 Dec) has the same four stops; its chain has its own ids, so it points to the 10 Dec one
    at = AppTest.from_file(APP, default_timeout=120).run()
    at.sidebar.radio[0].set_value("Replay with the investigator (14 Dec)").run()
    assert [b.key for b in at.button if (b.key or "").startswith("tour_")] == ["tour_tue1", "tour_tue2", "tour_tue3", "tour_network"]
    at.button(key="tour_network").click().run()
    assert not at.exception and len(at.get("graphviz_chart")) == 1
    assert any(m.value.startswith("**The chain of traces in this run**") for m in at.markdown)


def _from_the_scene(at) -> None:
    """The scene's «See the recorded run» (`leave_opening`), which AppTest cannot press: Tuesday at 16:40."""
    at.session_state["tour_goto"] = "tue1"
    at.run()


def test_under_the_scene_two_buttons_and_the_rest_folded(monkeypatch):
    """The scene tells weeks 1 and 3; under it, one sentence and two ways on (31 Dec: whoever came from the scene got
    lost among six buttons that told the same story again): the recorded run, and the week that answers «I would call
    the old number». Where the run ends, its one-line caveat and what Meko adds fold into the first box; the long caveat
    and week 3, into «The three days…». The week with every check in place is a line of «Measured results» too."""
    monkeypatch.delenv("MEKO_API_KEY", raising=False)
    monkeypatch.setattr("payee_sentinel.context.load_env", lambda *a, **k: None)
    at = AppTest.from_file(APP, default_timeout=120).run()
    story = at.tabs[0]
    inside = [x.value for e in story.expander for x in [*e.markdown, *e.caption]]
    sight = [m.value for m in story.markdown if m.value not in inside]
    assert len(sight) == 1 and len(sight[0].replace("**", "").split()) <= 40 and "recorded on real Meko" in sight[0]
    assert [b.label for b in story.button] == ["Start on Monday morning", "And if your rule is to call the old number?"]
    ends = next(e for e in story.expander if e.label == "Where it ends, and what it does not show")
    assert [(m.label, m.value) for m in ends.metric] == [
        ("Agents in silos (today)", "€85,250"), ("Sharing memory in Meko", "€0"), ("Week 3: another company", "21 h early")]
    said = [c.value for c in ends.caption]
    assert any(c.startswith("In these weeks neither team checks the payee's name with the bank")
               and c.endswith("With both: «Measured results», under «Meko and the results».") for c in said)
    assert any(c.startswith("You are watching a replay of real Meko") for c in said)
    adds = next(m.value for m in ends.markdown if m.value.startswith("**What Meko adds: it recognises"))
    assert "56 of 56" in adds and "a small test" in adds and not re.search(r"\bround \d", " ".join([*said, adds]))
    week = next(e for e in _tab(at, "Measured results").expander if e.label.startswith("**With every check in place:**"))
    assert [m.value for m in week.metric] == ["€24,615", "€0", "€18,940 → €0"]
    assert any("A shared table holds the same payment" in c.value for c in week.caption)
    assert any(m.value.endswith("The team that shares ran on real Meko; the silos, on our simulator.") for m in week.markdown)
    _button(at, "Watch that week, day by day").click().run()    # ... and its days, in the story's tab
    assert not at.exception and at.subheader[0].value == "And if both teams check everything?"
    assert at.session_state["open_tab"] == "Story" and _engine(at).value == "Replay of a careful thief's week (18 Dec)"
    # nobody is asked to approve a pattern in that week: «What Meko recorded» says which run it is, with no «Promoted 0»
    recorded = _tab(at, "What Meko recorded")
    assert "Promoted" not in [m.label for m in recorded.metric]
    assert any(m.value.startswith("**The careful thief's week. The whole recorded run") for m in recorded.markdown)
    _button(at, "Back to the three weeks").click().run()
    assert not at.exception and at.subheader[0].value == "The recorded run, step by step"
    assert _engine(at).value == "Replay of a recorded run"
    assert next(m.value for m in _tab(at, "What Meko recorded").metric if m.label == "Promoted") == "1"
    _button(at, "And if your rule is to call the old number?").click().run()           # the same week, from under the scene
    assert not at.exception and at.subheader[0].value == "And if both teams check everything?"
    _button(at, "Back to the three weeks").click().run()
    # both buttons open the other run at its title: on a phone the page had stayed halfway down (31 Dec)
    assert [h for h in at.get("html") if "scrollTo({top: 0})" in h.proto.body]
    three = next(e for e in at.expander if e.label.startswith("The three days"))
    assert any("the siloed vendor master keeps no change log" in c.value and "Verification of Payee" in c.value
               for c in three.caption)
    week3 = [m.value for m in three.markdown if m.value.startswith("**Week 3:**")]
    assert week3 and "21 hours before the attacker asks for new bank details" in week3[0]


def test_the_sidebar_labels_each_replay_short_and_explains_the_one_chosen(monkeypatch):
    """Under each engine, a label of a few words; the long text, with its caveats, only under the
    engine chosen, so that the sidebar's controls stay near the top."""
    monkeypatch.delenv("MEKO_API_KEY", raising=False)
    monkeypatch.setattr("payee_sentinel.context.load_env", lambda *a, **k: None)
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert [c for c in _engine(at).proto.captions if c] == [
        "Real Meko, 10 Dec: the self-learning loop", "Real Meko, 14 Dec: the investigator",
        "Real Meko, 18 Dec: a careful thief", "Meko's own engine, 31 Dec: a second company"]
    said = [c.value for c in at.sidebar.caption]
    assert any(c.startswith("Recorded on real Meko on 10 Dec: Meko's self-learning loop") for c in said)
    assert not any("this run shows no low → high" in c for c in said)
    _engine(at).set_value("Replay with the investigator (14 Dec)").run()
    said = [c.value for c in at.sidebar.caption]
    assert any("this run shows no low → high" in c for c in said)
    assert not any(c.startswith("Recorded on real Meko on 10 Dec") for c in said)


def game(at):
    return next(t for t in at.tabs if t.label == "Try to fool it")


def cards(tab, *titles):
    """The large cards under each title: the money, what became of it and the line under it."""
    said = [m.value for m in tab.markdown]
    at = [i for i, m in enumerate(said) if m.startswith("**") and m.strip("*") in titles]
    return [(said[i].strip("*"), *said[i + 1:i + 4]) for i in at if said[i + 1].startswith((":red[", ":green["))]


ALONE, SHARING, FIRST = "Each agent on its own", "Sharing memory in Meko", "Sharing it with the first company too"
TEAMS = ["**Each agent in its own system**", "**Shared memory in Meko**", "**A shared table**", "**A table that learns**"]


def test_try_to_fool_it_answers_the_visitors_attack_at_once_and_the_next_company_remembers():
    """«Try to fool it» (`payee_sentinel/play.py`; «Play the thief» until 25 Dec), the tab after the story: one path,
    the visitor's turn before the evidence (31 Dec). Its first part, «Plan an attack», runs nothing until «Run my
    attack», and then answers from the runs made beforehand, in a headline and two large cards. Its first attempt (the
    supplier's own mailbox, an account in its own name, its phone changed first, the clerk calls the number in front of
    them) is paid by the agents on their own and blocked by the ones sharing memory; six weeks later, at the next
    company, with the same account, the first company's cases catch it three steps before the money instead of one. The
    page says it is a simulation, and that a list of confirmed accounts would stop this too. The page offers no pace,
    no cloned voice and no email in the supplier's language."""
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert [t.label for t in at.tabs if t.label not in ("Plan an attack", "One scam, seven languages")] == [
        "Story", "Try to fool it", "Meko and the results", "What Meko recorded", "Measured results", "Try your own files"]
    tab = game(at)
    assert not tab.error and not tab.success and not cards(tab, ALONE, SHARING, FIRST)
    said = " ".join(m.value for m in tab.markdown)
    assert ("Three teams get the same email; only the engine that searches their memory changes.") in said
    assert "You are the thief. Steal the €201,424.02 this buyer owes Falkenrot Kunststoff GmbH (Germany)." in said
    assert tab.caption[-1].value == (
        "What each engine finds in the emails was recorded on 18 Dec, Meko's answers on real Meko. What each team does "
        "with it runs on our simulator, Meko's team included.")
    assert "Your attack runs on our simulator, Meko's team included." in [c.value for c in tab.caption]
    assert not any("nothing here calls" in x.value.lower() for x in [*tab.info, *tab.caption, *tab.markdown])
    assert not any(r.label == "Your pace" for r in tab.radio)
    assert next(r for r in tab.radio if r.label == "The email").options == ["Urgent, in English", "Calm, in English"]
    trap = next(r for r in tab.radio if r.label == "The call-back trap")
    assert len(trap.options) == 3 and not any("cloned voice" in o for o in trap.options) and not trap.disabled
    next(b for b in tab.button if b.label == "Run my attack").click().run()
    tab = game(at)
    paid = (":red[**€201,424.02**]", ":red[**paid to you**]", "Nobody notices before the payment run.")
    blocked = (":green[**€0**]", ":green[**bank change blocked**]", "Caught 1 step before the money.")
    assert not at.exception and cards(tab, ALONE, SHARING, FIRST) == [(ALONE, *paid), (SHARING, *blocked)]
    assert "The agents on their own paid you. The ones sharing memory caught you." in [h.value for h in tab.subheader]
    # on a laptop the cards start below the fold: pressing the button brings them into view, once
    shown = lambda key: any(f"'.st-key-{key}')?.scrollIntoView" in h.proto.body for h in at.get("html"))  # noqa: E731
    assert shown("play_cards") and not shown("again_cards")
    # and it waits until their place on the page holds still: they may be in a fold that is still opening
    assert any("if (at !== was && tries++ < 15)" in h.proto.body for h in at.get("html"))
    next(b for b in tab.button if b.label == "Six weeks later: try it on the next company").click().run()
    tab = game(at)
    assert not at.exception and shown("again_cards") and not shown("play_cards")
    assert "The next company, six weeks later. They remembered you." in [h.value for h in tab.subheader]
    assert cards(tab, ALONE, SHARING, FIRST)[2:] == [
        (ALONE, ":red[**€19,831.12**]", ":red[**paid to you**]", "Nobody notices before the payment run."),
        (SHARING, *blocked),
        (FIRST, ":green[**€0**]", ":green[**bank details frozen**]", "Caught 3 steps before the money.")]
    said = " ".join(m.value for m in tab.markdown)
    assert "You used the same account again, so a shared list of confirmed accounts that blocks outright would stop you too." in said
    assert any(c.value == (
        "These choices make 180 different attacks. The agents on their own pay 20 of them, and the ones sharing memory 3. At the "
        "next company: 20 on their own, 3 sharing memory, none with the first company's cases too. On average they catch "
        "you 1.29, 1.99 and 2.4 steps before the money.") for c in tab.caption)
    # under each try's cards, what the shared memory held about it and who acted (the board, `data/play/notes.json`)
    board = [h.proto.body for h in at.get("html") if 'class="mb"' in h.proto.body and "memory holds about" not in h.proto.body]
    assert len(board) == 2 and "What you left in their shared memory" in board[0] and "Risk 8: it blocks from 6." in board[0]
    assert "Without the others' notes: nothing, risk 0." in board[0] and "Bank details frozen" in board[1]
    assert "your account or phone, from the first company&#x27;s case" in board[1] and "memory_search" in board[1]
    # the attack no team stops, and the next company does
    next(r for r in tab.radio if r.label == "The call-back trap").set_value("none").run()
    next(r for r in game(at).radio if r.key == "play_clerk").set_value("skip").run()
    tab = game(at)
    assert any(c.value == "You changed your attack: press «Run my attack» to run it." for c in tab.caption)
    assert not cards(tab, ALONE, SHARING, FIRST)
    next(b for b in tab.button if b.label == "Run my attack").click().run()
    tab = game(at)
    assert cards(tab, ALONE, SHARING, FIRST) == [(ALONE, *paid), (SHARING, *paid)]
    assert "You got through both teams." in [h.value for h in tab.subheader]
    next(b for b in tab.button if b.label == "Six weeks later: try it on the next company").click().run()
    assert [c[1] for c in cards(game(at), ALONE, SHARING, FIRST)[2:]] == [
        ":red[**€19,831.12**]", ":red[**€19,831.12**]", ":green[**€0**]"]
    assert "and that is what stopped you." in " ".join(m.value for m in game(at).markdown)


def test_a_payment_released_with_no_memories_says_why():
    """«What Meko recorded»: «€48,300 released», with 0 memories, two days after the attack, needs its reason: the trace
    says that nothing was open on the supplier and that the money went to its usual account. It is so in every payment
    the page says it of: risk 0, so no change of its details in 30 days and an account paid before."""
    at = AppTest.from_file(APP, default_timeout=120).run()
    _from_the_scene(at)
    at.button(key="tour_tue2").click().run()
    story = at.session_state["story"]
    log = story.lanes["learning2"].log
    paid = [i for i, d in enumerate(log) if d["agent"] == "payments" and d["outcome"] == "allow" and not d["memory_ids"]]
    assert any(log[i]["what"] == "payment of €48,300 released" for i in paid) and all(log[i]["risk"] == 0 for i in paid)
    usual = {p["iban"] for p in story.lanes["learning2"].payments if p["to_attacker"]}
    assert not usual                                                              # the Meko lane never pays the thief
    tab = next(t for t in at.tabs if t.label == "What Meko recorded")
    pick = next(b for b in tab.selectbox if b.label == "Open a decision's trace")
    pick.set_value(next(i for i in paid if log[i]["what"] == "payment of €48,300 released")).run()
    tab = next(t for t in at.tabs if t.label == "What Meko recorded")
    assert not at.exception and any(m.value == (
        "- In other words: the search found nothing still open on this supplier, and the money goes to its usual account. "
        "A change that was blocked never reaches the file.") for m in tab.markdown)


def test_step_by_step_runs_the_visitors_attack_in_its_four_teams():
    """«Step by step» runs the attack when it is asked for: each team with what its agents noticed, silos and Meko
    first, and the two tables, which stop it too, under «Compare with a shared table», with what Meko adds first. After
    the phone entry the thief's number is on file and there is no trap to choose; the trap chosen before comes back with
    the email entry."""
    at = AppTest.from_file(APP, default_timeout=120).run()
    next(b for b in game(at).button if b.label == "Run my attack").click().run()
    assert not [m.value for m in game(at).markdown if m.value in TEAMS]                       # nothing has run yet
    next(t for t in game(at).toggle if t.key == "play_steps").set_value(True).run()
    tab = game(at)
    assert not at.exception and [m.value for m in tab.markdown if m.value in TEAMS] == TEAMS
    tables = next(e for e in tab.expander if e.label == "Compare with a shared table")
    assert [m.value for m in tables.markdown if m.value in TEAMS] == TEAMS[2:]
    assert [e.value for e in tab.error] == ["€201,424.02 sent to the attacker"]
    assert [e.value for e in tab.success] == ["Stopped before any money left"] * 3
    line = tables.info[0].value
    assert line.startswith("What Meko adds over a shared table is recognising a scam by its meaning")
    assert "a plain vector table comes close (54 of 56, with 1 false alarm)" in line and "try it" not in line
    assert line.endswith("In these attacks, both tables end as Meko does.")
    said = " ".join(c.value for c in tab.caption)
    assert ("Of the 180 attacks this page can set up, the agents in silos and the same agents sharing memory in Meko "
            "both stop 160; only the agents in silos pay for 17; both pay for 3") in said
    assert ("In all 180, the table that learns does what Meko does, and the shared table, which does not learn, ends "
            "as Meko does in all 180, in 111 of them with a different first action") in said
    next(r for r in tab.radio if r.label == "How you get in").set_value("phone").run()
    trap = next(r for r in game(at).radio if r.label == "The call-back trap")
    assert trap.disabled and trap.options == ["Already set: your call put your own number on file"]
    next(b for b in game(at).button if b.label == "Run my attack").click().run()
    assert not at.exception and len(cards(game(at), ALONE, SHARING)) == 2
    assert not [m.value for m in game(at).markdown if m.value in TEAMS]                       # a new attack: folded again
    next(r for r in game(at).radio if r.label == "How you get in").set_value("mailbox").run()
    trap = next(r for r in game(at).radio if r.label == "The call-back trap")
    assert trap.value == "change_phone" and not trap.disabled


def test_every_attacks_headline_says_what_its_teams_did():
    """The words over the cards, for each of the 180 attacks: «remembered» only where the first company's cases made
    the difference (65 of them), a hint only where the visitor has something left to try, and always another choice."""
    import ast
    import json
    tree = ast.parse(Path(APP).read_text(encoding="utf-8"))
    ns = {}
    exec(compile(ast.Module([n for n in tree.body if isinstance(n, ast.FunctionDef)
                             and n.name in ("ahead", "first_try", "second_try")], []), APP, "exec"), ns)
    data = Path(APP).resolve().parent / "data" / "play"
    first = {tuple(r["choice"]): r["lanes"] for r in json.loads((data / "all.json").read_text(encoding="utf-8"))["rows"]}
    again = {tuple(r["choice"]): r["lanes"] for r in json.loads((data / "again.json").read_text(encoding="utf-8"))["rows"]}
    heads, seconds = [], []
    for choice, lanes in again.items():
        head, line = ns["first_try"](choice, first[choice])
        paid = [k for k in ("silos", "meko") if not first[choice][k]["stopped"]]
        heads.append(head)
        assert head.startswith({0: "Both teams caught you", 1: "The agents on their own paid you", 2: "You got through both"}[len(paid)])
        assert paid != ["meko"] and ("Try " in line) == (not paid)
        head, _ = ns["second_try"](lanes)
        seconds.append(head)
        assert (head == "They remembered you.") == (ns["ahead"](lanes["meko"]) > ns["ahead"](lanes["alone"]))
        assert ns["ahead"](lanes["meko"]) >= ns["ahead"](lanes["alone"]) >= ns["ahead"](lanes["silos"])
    assert (len(heads), heads.count("You got through both teams."), seconds.count("They remembered you.")) == (180, 3, 65)


def test_the_call_back_trap_the_visitor_chose_survives_the_phone_entry_and_back():
    """Streamlit forgets a widget's value while it is not drawn, and the phone entry hides the call-back trap: left
    to itself, coming back from it sets the trap again to «Changes the supplier's phone on file first», and the
    visitor's attack changes under them. Each trap the page offers besides that one, through the phone entry and
    back to the other entries, hop after hop and without pressing «Run my attack», is still the trap chosen; and an
    attack run before the trip shows again on the way back, with no «You changed your attack»."""
    at = AppTest.from_file(APP, default_timeout=120).run()
    changed = "You changed your attack: press «Run my attack» to run it."
    teams = [f"**{ALONE}**", f"**{SHARING}**"]

    def tab():
        return next(t for t in at.tabs if t.label == "Try to fool it")

    def radio(label):
        return next(r for r in tab().radio if r.label == label)

    def also():                                 # what the folded tricks are set to, in words over the fold
        return next(m.value for m in tab().markdown if m.value.startswith("**Also:** "))

    assert radio("How you get in").value == "mailbox" and radio("The call-back trap").value == "change_phone"
    assert also() == "**Also:** the phone on file is now yours · a calm email · the clerk calls the number in front of them"
    for trap, entries in (("none", ["phone", "lookalike"]),
                          ("phone_in_email", ["phone", "portal_new", "phone", "portal_own"])):
        radio("The call-back trap").set_value(trap).run()
        for entry in entries:
            radio("How you get in").set_value(entry).run()
            assert not at.exception
            shown = radio("The call-back trap")
            if entry == "phone":
                assert shown.disabled and shown.options == ["Already set: your call put your own number on file"]
                assert "the phone on file is now yours, and you write from a free mail address" in also()
            else:
                assert (shown.value, shown.disabled) == (trap, False), entry
                assert {"none": "a call back reaches the real supplier",
                        "phone_in_email": "your request gives your own phone"}[trap] in also()
                assert ("a calm email" in also()) == (entry == "lookalike")      # a portal attack sends no email
                assert ("you sign in from the supplier's country" in also()) == (entry == "portal_new")
    # an attack run before the trip through the phone entry shows again on the way back
    radio("How you get in").set_value("mailbox").run()
    next(b for b in tab().button if b.label == "Run my attack").click().run()
    assert [m.value for m in tab().markdown if m.value in teams] == teams
    radio("How you get in").set_value("phone").run()
    assert any(c.value == changed for c in tab().caption)
    assert not any(m.value in teams for m in tab().markdown)
    radio("How you get in").set_value("mailbox").run()
    assert not at.exception and radio("The call-back trap").value == "phone_in_email"
    assert not any(c.value == changed for c in tab().caption)
    assert [m.value for m in tab().markdown if m.value in teams] == teams


def test_retell_a_confirmed_scam_runs_the_retelling_in_round_16s_lanes():
    """The game's second part (`play.retell`), under the scene with round 20's verdicts on every retelling (scenes.py):
    nothing runs until «Send this email». Its first email (28 Dec: the video's), S1 told again in Polish with the clerk
    skipping the call-back, is paid in the three lanes without the confirmed cases, shown
    in one card since they end the same, in keyword search's and in the vector table's (the nearest case of both is L7,
    a legitimate change); Meko's lane holds the payment. Three large cards say so before anything else (28 Dec). The
    email shown is the attempt's own: the supplier that signs it is the one the decision is about."""
    at = AppTest.from_file(APP, default_timeout=120).run()
    tab = next(t for t in at.tabs if t.label == "Try to fool it")
    assert not tab.error and not tab.success
    assert not [x for x in tab.table if "Verdict" in x.value.columns]                 # no verdicts before the run
    assert any("As registered before the run, keyword search keeps one-letter words and finds 41 of the 56 scams, with 9 "
               "false alarms; without them, its other setting, 52 with 13." in m.value for m in tab.markdown)
    assert next(s for s in tab.selectbox if s.label == "The confirmed scam").value == "S1"
    assert next(r for r in tab.radio if r.label == "Told again in").value == "pl"
    assert next(r for r in tab.radio if r.key == "retell_clerk").value == "skip"
    next(b for b in tab.button if b.label == "Send this email").click().run()
    assert not at.exception
    tab = next(t for t in at.tabs if t.label == "Try to fool it")
    assert [e.value for e in tab.error] == ["€201,424.02 sent to the attacker"] * 3
    assert [s.value for s in tab.success] == ["Payment held at the run"]
    cards = ["**Without the confirmed cases**", "**Keyword search over the confirmed cases**",
             "**A vector table over the confirmed cases**", "**Meko, with the confirmed cases**"]
    assert [m.value for m in tab.markdown if m.value in cards] == cards
    assert any(c.value.startswith("Each agent in its own system · A shared table · Meko, without the confirmed cases. "
                                  "The three end the same") for c in tab.caption)
    verdicts = next(t.value for t in tab.table if "Verdict" in t.value.columns)    # the retold scam's comes first
    assert list(verdicts["Verdict"]) == ["not flagged", "not flagged", "flagged as like a confirmed scam"]
    assert [case.split(" ·")[0] for case in verdicts["Nearest confirmed case"]] == ["L7", "L7", "S1"]
    assert verdicts["Nearest confirmed case"].iloc[2].endswith("(its own case)")
    # right under the cards, that this email is the exception and where the sum comes from; the rest, folded
    assert ("**This is the hardest of the 56 emails,** the only one that gets past both of the other engines. Of the 56, "
            "with the call skipped, the team on keyword search pays 15, the one on a vector table 2 and the one on Meko "
            "none. The €201,424.02 is what the buyer owes Falkenrot Kunststoff GmbH.") in [m.value for m in tab.markdown]
    steps = next(e for e in tab.expander if e.label.startswith("Step by step: the email"))
    assert not steps.proto.expanded and [m.value for m in steps.markdown if m.value in cards] == cards
    # the three cards, then the email as the thief sends it: signed by the supplier of the decision below, its account
    # without a digit
    heads = [m.value for m in tab.markdown]
    first = heads.index("**Keyword search**")
    paid = [":red[**€201,424.02**]", ":red[**paid to the thief**]", "Closest case it finds: **L7, a legitimate change**"]
    assert heads[first:first + 12] == [
        "**Keyword search**", *paid, "**Vector table**", *paid,
        "**Meko**", ":green[**€0**]", ":green[**payment held**]", "Closest case it finds: **S1, the known scam**"]
    assert "**S1, told again in Polish, as the thief sends it from Falkenrot Kunststoff GmbH's own mailbox:**" in heads
    assert any(h.startswith("**The careful thief's attack on Falkenrot Kunststoff GmbH (Germany)") for h in heads)
    assert "**Zaktualizowane dane bankowe**" in heads and any("«Zaktualizowane dane bankowe»" in h for h in heads)
    body = next(x.value for x in tab.text if "Szanowny" in x.value)
    assert body.count("Falkenrot Kunststoff GmbH") == 2 and "IBAN: DE•• •••• •••• •••• •••• ••\n" in body
    said = " ".join(c.value for c in tab.caption)
    assert ("The account's digits are hidden. Real Meko, keyword search and the vector table read this text on 18 Dec, "
            "with another invented supplier and account in it.") in said
    assert ("It opens on S1 in Polish, the only one of the 56 retold scams that gets past both keyword search's lane and "
            "the vector table; Meko recognises it. Without one-letter words, keyword search flags it too.") in said
    assert ("Of the 56 retold scams, with the clerk skipping the call-back, the three lanes without the confirmed "
            "cases stop none; keyword search's lane stops 41, the vector table's 54 and Meko's 56") in said
    next(r for r in tab.radio if r.label == "Told again in").set_value("es").run()
    tab = next(t for t in at.tabs if t.label == "Try to fool it")
    assert any(c.value == "You changed the email or the clerk: press «Send this email» to run it." for c in tab.caption)
    assert not tab.error and not tab.success


def test_no_variable_of_the_page_takes_the_name_of_one_of_its_functions():
    """«Try to fool it» reruns on its own, as a fragment, once the page has run to its end: a variable set further down
    with the name of a function it calls would break the next click. These tests run the whole page, and do not see it."""
    page = ast.parse(Path(APP).read_text(encoding="utf-8"))

    def names(node):                                 # set by the page itself: not in a function or a comprehension
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.ClassDef, ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp,
                                  ast.GeneratorExp)):
                continue
            if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Store):
                yield child.id
            yield from names(child)
    assert not {n.name for n in page.body if isinstance(n, ast.FunctionDef)} & set(names(page))


def test_who_pays_the_thief_sends_the_scenes_email_through_the_form():
    """The scene's «Who pays the thief?» (scenes.py, retell): its email goes into the form below and is sent, as if the
    visitor had chosen it there. A page test cannot press a button inside the scene, so it answers as the scene does."""
    at = AppTest.from_file(APP, default_timeout=120).run()
    at.session_state["retell_case"], at.session_state["retell_language"] = "S6", "es"
    at.session_state["retell_go"] = True
    at.run()
    assert not at.exception
    tab = next(t for t in at.tabs if t.label == "Try to fool it")
    assert next(s for s in tab.selectbox if s.label == "The confirmed scam").value == "S6"
    assert next(r for r in tab.radio if r.label == "Told again in").value == "es"
    assert [s.value for s in tab.success] == ["Payment held at the run"] * 2          # the vector table's and Meko's
    assert [m.value for m in tab.markdown if "told again in Spanish, as the thief sends it" in m.value]
    at.run()                                                                        # once: the answer does not stay on
    assert not at.session_state["retell_go"] and not at.exception


def test_send_this_email_answers_the_opening_choice_at_once(monkeypatch):
    """«Send this email» takes about 10 s on the live demo the first time, so the page's opening choice, also the
    video's (S1 in Polish, the clerk skipping the call-back), and S6 in Spanish come from the runs made beforehand
    (`play.READY`, `data/play/retold_ready.json`) without running the lanes. Another choice runs them,
    saying which team the email has reached, once for every visitor."""
    import streamlit as st

    from payee_sentinel import play
    real, ran = play.retell, []

    def counted(*args, **kwargs):
        ran.append((args, kwargs.get("progress") is not None))
        return real(*args, **kwargs)
    monkeypatch.setattr(play, "retell", counted)
    st.cache_resource.clear()
    at = AppTest.from_file(APP, default_timeout=120).run()
    tab = lambda: next(t for t in at.tabs if t.label == "Try to fool it")  # noqa: E731
    pick = lambda kind, label: next(w for w in getattr(tab(), kind) if w.label == label)  # noqa: E731
    send = lambda: pick("button", "Send this email").click().run()  # noqa: E731
    send()
    assert not at.exception and ran == []
    assert [s.value for s in tab().success] == ["Payment held at the run"]          # Meko's lane only
    assert [e.value for e in tab().error] == ["€201,424.02 sent to the attacker"] * 3
    pick("selectbox", "The confirmed scam").set_value("S6").run()
    pick("radio", "Told again in").set_value("es").run()
    send()
    assert not at.exception and ran == []
    assert [s.value for s in tab().success] == ["Payment held at the run"] * 2      # the vector table's and Meko's
    # the attack above asks the same about the clerk: this one is the second
    [r for r in tab().radio if r.label == "And the buyer's clerk, with the call-back…"][1].set_value("policy").run()
    send()
    assert not at.exception and ran == [(("S6-es", "policy"), True)]
    assert not tab().error and not any("team 6 of 6" in i.value for i in tab().info)
    # with the call-back made, the real supplier says no: every card is green, whatever its engine finds
    money = [m.value for m in tab().markdown if m.value.startswith((":red[**", ":green[**", "Closest case it finds: "))]
    rejected = [":green[**€0**]", ":green[**bank change rejected**]"]
    assert money == [*rejected, "Closest case it finds: **L1, a legitimate change**",
                     *rejected, "Closest case it finds: **S6, the known scam**",
                     *rejected, "Closest case it finds: **S6, the known scam**"]
    send()
    assert not at.exception and len(ran) == 1

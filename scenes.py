"""The demo's two scenes, drawn and answering at once, with no page run at each click: Streamlit components whose markup,
style and script are in `scenes/`.

`opening` is the first screen: the visitor pays the invoices, the thief answers the call, and then he tries another
company. What it says are weeks 1 and 3 of the run the demo opens on, recorded on real Meko
(`payee_sentinel.context.replay.demo_recording`), the totals of round 4 (`data/round4/families.json`) and, where the thief
tells known scams again, round 20's emails. The FBI's figure, on its first step, has its source in docs/DETAILS.md.
`retell` opens «Try to fool it»: a scam the agents know, told again in other words, and which engine still recognises it.
What it shows are round 20's emails and verdicts (`payee_sentinel.play.round20`, 18 Dec, Meko's on real Meko).
`tests/test_scenes.py` holds every figure, time and sentence below to those files.
"""
from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import streamlit as st

from payee_sentinel import play

HERE = Path(__file__).parent / "scenes"

SCENE = {
    "buyer": "Hallberg Components",
    "amount": "€48,300",
    "replay": "A one-minute story from a run recorded on real Meko. You, the supplier and the thief are invented.",
    # FBI IC3, 2025 Internet Crime Report: $3,046,598,558 in business email compromise (docs/DETAILS.md has the link)
    "fact": ["$3.05 billion", "lost to business email scams in 2025, as reported to the FBI"],
    "email": {
        "when": "Tuesday, 16:05", "from": "Nordwind Logistik GmbH", "address": "finance.nordwind@mail.test",
        "subject": "Updated bank details",
        "body": ["Dear Accounts Payable team,\n\nwe have updated our bank details in your supplier portal. ",
                 "From now on, please pay all open invoices to:",
                 "\nAccount holder: Nordwind Logistik GmbH\nIBAN: LT32 0000 0815 9083 0166\n"
                 "Please update this before Friday's payment run."],
        "due": "Open invoice: €48,300, due on Thursday"},
    "call": {"number": "+49 152 28817386", "says": "Yes, that's right."},
    "fraud": "Business email compromise, this fraud's family: $3.05 billion in losses reported to the FBI in 2025.",
    "portal": [["09:02", "six failed sign-ins, new device"], ["09:12", "password reset"],
               ["09:31", "new email address on file"], ["09:33", "new phone number on file"]],
    "inbox": [["16:05", "new bank details, from a free-mail address, in a hurry"]],
    "portal_signals": 6, "inbox_signals": 3,
    "decided": "Tuesday, 16:40", "blocks_at": 6,
    "silos": {"signals": 1, "risk": 2},
    "meko": {"signals": 11, "own": 2, "risk": 19, "trace": "bd17ce0b",
             "sees": "the account is abroad, and the portal's notes show it called a number put on file the day before"},
    "calls": {"write": "memory_add", "read": "memory_search", "save": "conversation_add_message"},
    "caveat": "This week has no name check at the bank and no call to the supplier's old number. The careful thief's "
              "week, below, has both.",
    # a branch of the blocked change, for whoever asks: an honest supplier that looks like a thief. The call is the recorded
    # one of 17:30, to the same old number; its answer is ours. The figures are round 4's (`evaluate.honest_stops`)
    "honest": {
        "ask": "What if it was really them?", "when": "Tuesday, 17:30, your call", "number": "+49 40 66969120, on file 60 days ago",
        "says": "Yes, it's us. We changed banks.",
        "call": ["You call", "the old number."],
        "why": "An honest supplier can look like a thief: a new computer, a new phone, a new bank. So you call the number "
               "that was on file 60 days ago.",
        "release": "It was them: release it", "released": ["Released.", "They get €48,300."],
        "done": "Bank change applied",
        "text": "One call and one click. The agents close their notes, Thursday's payment goes to the new account, and Meko "
                "remembers the case as an honest one.",
        "caveat": "A what-if: in the recorded run, this call uncovers the thief. In our test, 81 of 420 honest bank changes "
                  "were stopped. In 54 the supplier had just confirmed on an old number: one click. Only 4 had a payment "
                  "due within a day."},
    "next": {
        "when": "Monday 30 November, two weeks later", "buyer": "Weller Maschinenbau",
        "about": "its supplier Brenner Stahlbau", "hours": 21,
        "monday": [["09:02", "seven failed sign-ins, new device"], ["09:12", "password reset"],
                   ["09:33", "new email address and phone on file"], ["13:20", "asks for the list of open invoices"]],
        "frozen": "13:20, bank details frozen", "why": "His steps match the pattern you approved.",
        "tuesday": [["10:05", "asks to be paid to a new account: too late"],
                    ["15:40", "on its own, this company stops him only now"]],
        "caveat": "On its own, this company stops him too, on Tuesday at 15:40. Had he sent no email on Monday, sharing "
                  "would stop him as he asks, at 10:05: still first."},
    "total": {
        "attacks": 320, "when": "40 periods of six weeks, on our simulator",
        "title": "Money that reached the thieves",
        "silos": {"euros": 710176, "stopped": 305}, "meko": {"euros": 12535, "stopped": 319},
        "text": "The same agents and the same rules. The only difference is one shared memory in Meko.",
        "ask": "What if he changes his words?",
        "caveat": "Invented attacks; on Meko's own engine, the same 319. A shared table stops as many of these. The price: "
                  "about one honest bank change in five is blocked until someone calls.",
        # what Meko adds, on a screen of its own: round 20's emails, a square each (1 Jan; before, round 16's euros)
        "retold": {"emails": 56, "when": "Eight known scams, told again in seven languages",
                   "say": ["New words.", "The same thief."], "title": "His 56 emails, one square each: who recognises him?",
                   "text": "Meko recognises all 56, and flags none of 56 honest ones. It remembers what he meant, not his words.",
                   "engines": [{"name": "Keyword search", "found": [41, 52], "rest": "misses 4 to 15, and flags 9 to 13 honest emails"},
                               {"name": "Vector table", "found": [54], "rest": "misses 2, and flags 1 honest email"},
                               {"name": "Meko", "found": [56], "rest": "misses none, and flags no honest email"}],
                   "caveat": "A small test with invented emails, on real Meko. Around a vector table you would still build the "
                             "sharing, the approvals and the traces; Meko brings them."}}}

ENGINES = [{"key": "keywords", "name": "Keyword search", "the": "keyword search"},
           {"key": "vectors", "name": "Vector table", "the": "the vector table"},
           {"key": "meko", "name": "Meko", "the": "Meko"}]
RETELL_NOTE = ("A small test, recorded on 18 Dec, Meko's answers on real Meko. A plain vector table comes close. The first "
               "email is the hardest of the 56: the only one that both others miss, with keyword search as we set it "
               "before the test.")


@st.cache_data
def retold_emails() -> dict:
    """Round 20 as the scene shows it: the 16 confirmed cases, the 112 emails with their gaps filled and their accounts
    hidden, and what each engine made of each one: `flagged` as set before the test and, for keyword search, with its
    other setting too (`data/round20/scene.json`: no one-letter words)."""
    cases, emails, verdicts = play.round20()
    more = json.loads((play.DATA / "round20" / "scene.json").read_text(encoding="utf-8"))
    other = set(more["keywords_two_letters"])

    def hide(values: dict) -> dict:
        return {**values, "IBAN": play.hidden(values["IBAN"])}

    def verdict(i: str, engine: str) -> dict:
        v = verdicts[i][engine]
        return {"closest": v["top"], "flagged": [v["flagged"], i in other if engine == "keywords" else v["flagged"]]}

    return {"languages": play.LANGUAGE, "engines": ENGINES, "first": "S1-pl", "first_honest": "L2-es", "note": RETELL_NOTE,
            "cases": [{"id": c, "label": x["label"], "kind": x["kind"], "subject": x["subject"],
                       "body": play.fill(x["body"], more["confirmed"][c])} for c, x in cases.items()],
            "emails": [{"id": i, "case": e["source"], "lang": e["style"], "subject": play.fill(e["subject"], hide(e["fill"])),
                        "body": play.fill(e["body"], hide(e["fill"])), **{x["key"]: verdict(i, x["key"]) for x in ENGINES}}
                       for i, e in emails.items()]}


def _component(name: str):
    """One scene: its own markup, style and script, with the style both share before its own."""
    read = lambda file: (HERE / file).read_text(encoding="utf-8")  # noqa: E731
    return st.components.v2.component(f"payee_sentinel_{name}", html=read(f"{name}.html"),
                                      css=read("shared.css") + read(f"{name}.css"), js=read(f"{name}.js"))


_opening, _retell = _component("opening"), _component("retell")


def opening_data(own: bool = False) -> dict:
    """What the first screen shows. With `own`, the game lets the visitor write a scam that real Meko answers
    (`app.own_part`), and the last step says so."""
    total = SCENE["total"]
    if own:
        told = total["retold"]
        total = {**total, "retold": {**told, "text": told["text"] + " Write your own next: real Meko answers."}}
    return {**SCENE, "total": total}


def opening(on_go: Callable[[], None], key: str = "opening", own: bool = False) -> None:
    """Shows the first screen's scene. `on_go` runs when the visitor leaves it by one of its last two buttons;
    `ss[key].go` then says which: "watch" (the recorded run) or "fool" (the game)."""
    _opening(data=opening_data(own), key=key, on_go_change=on_go)


def retell(on_money: Callable[[], None], key: str = "retell", own: bool = False) -> None:
    """Shows the game's scene. `on_money` runs when the visitor asks who pays the thief; `ss[key].money` is then the
    retold scam they were on, "S1-pl" (what the part under the scene plays out in each team of agents). With `own`, the
    page has the visitor's own email in another part of the tab (`app.own_part`), and the scene leads to it."""
    _retell(data={**retold_emails(), "own": own}, key=key, on_money_change=on_money)

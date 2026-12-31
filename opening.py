"""The first screen's scene: the visitor pays the invoices, and the thief answers the call.

A Streamlit component of its own (`opening/`: markup, style and script), because the scene needs a drawn story that
answers at once, with no page run at each click. What it says is the first week of the run the demo opens on, recorded
on real Meko (`payee_sentinel.context.replay.demo_recording`): `tests/test_opening.py` plays that run and holds every
figure, time and sentence below to it.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import streamlit as st

HERE = Path(__file__).parent / "opening"

SCENE = {
    "buyer": "Hallberg Components",
    "amount": "€48,300",
    "replay": "A 30-second story from a run recorded on real Meko. You, the supplier and the thief are invented.",
    "email": {
        "when": "Tuesday, 16:05", "from": "Nordwind Logistik GmbH", "address": "finance.nordwind@mail.test",
        "subject": "Updated bank details",
        "body": ["Dear Accounts Payable team,\n\nwe have updated our bank details in your supplier portal. ",
                 "From now on, please pay all open invoices to:",
                 "\nAccount holder: Nordwind Logistik GmbH\nIBAN: LT32 0000 0815 9083 0166\n"
                 "Please update this before Friday's payment run."],
        "due": "Open invoice: €48,300, due on Thursday"},
    "call": {"number": "+49 152 28817386", "says": "Yes, that's right."},
    "portal": [["09:02", "six failed sign-ins, new device"], ["09:12", "password reset"],
               ["09:31", "new email address on file"], ["09:33", "new phone number on file"]],
    "inbox": [["16:05", "new bank details, from a free-mail address, in a hurry"]],
    "portal_signals": 6, "inbox_signals": 3,
    "decided": "Tuesday, 16:40", "blocks_at": 6,
    "silos": {"signals": 1, "risk": 2},
    "meko": {"signals": 11, "own": 2, "risk": 19},
    "caveat": "In this week neither team checks the payee's name with the bank or calls the phone number on file 60 days "
              "before. A week with both is below."}


def _read(name: str) -> str:
    return (HERE / name).read_text(encoding="utf-8")


_scene = st.components.v2.component("payee_sentinel_opening", html=_read("scene.html"), css=_read("scene.css"),
                                    js=_read("scene.js"))


def opening(on_go: Callable[[], None], key: str = "opening") -> None:
    """Shows the scene. `on_go` runs when the visitor leaves it by one of its last two buttons; `ss[key].go` then says
    which: "watch" (the recorded run) or "fool" (the game)."""
    _scene(data=SCENE, key=key, on_go_change=on_go)

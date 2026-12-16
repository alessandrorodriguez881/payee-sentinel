"""Since 2026-12-08 the story names no attacker country: XA and XB stand for countries the vendor has never logged in
from, which is all the agents check. Runs recorded before it (Nigeria, and Russia in week 2) replay as they ran."""
from pathlib import Path

from payee_sentinel.context.replay import Replayer
from payee_sentinel.story import CHAPTERS, CHAPTERS_BEFORE_8DEC, CHAPTERS_BEFORE_15DEC, CHAPTERS_BEFORE_16DEC, Story

ROOT = Path(__file__).resolve().parents[1]


def _countries(chapters) -> set[str]:
    return {e.data["country"] for ch in chapters for e in ch.events if "country" in e.data}


def test_the_story_names_no_attacker_country():
    told = " ".join(ch.story for ch in CHAPTERS)
    assert "Nigeria" not in told and "Russia" not in told
    assert {"NG", "RU"}.isdisjoint(_countries(CHAPTERS)) and "XA" in _countries(CHAPTERS)
    assert {"XA", "XB"} <= _countries(CHAPTERS_BEFORE_16DEC)        # since 16-dec week 2 has no portal session
    assert {"NG", "RU"} <= _countries(CHAPTERS_BEFORE_8DEC)          # what the runs recorded until 8-dec hold


def test_the_agents_see_the_same_story_either_way():
    """Only the label changes: each attacker logs in from a country its vendor has never used, in both versions.
    (Since 14-dec week 2 also holds Van Dijk Elektro's real change, so the story before it is the one compared.)"""
    for named, unnamed in zip(CHAPTERS_BEFORE_8DEC, CHAPTERS_BEFORE_15DEC):
        assert [(e.id, e.kind, e.vendor_id) for e in named.events] == [(e.id, e.kind, e.vendor_id) for e in unnamed.events]


def test_a_new_run_records_it_and_an_older_recording_replays_as_it_ran():
    assert Story().recording_flags()["unnamed_countries"] is True
    replay = Replayer(ROOT / "recordings" / "real-meko-2026-12-06-ccdb50e0.json")
    assert not replay.unnamed_countries
    old = Story(lambda: replay, run_id=replay.run_id)
    assert not old.unnamed_countries and old.chapters is CHAPTERS_BEFORE_8DEC

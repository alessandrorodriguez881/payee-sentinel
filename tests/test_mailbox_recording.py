"""The run recorded on real Meko on 16 Dec with week 2 from Bergmann's own mailbox (recordings/mailbox/). Its hypothesis
H69 was written and pushed before the run (docs/HYPOTHESES.md, "Week 2 from the supplier's own mailbox") and failed:
real Meko put a legitimate email closer to Bergmann's than the confirmed scam. As written there, the tape is kept apart
from the recordings the demo opens on, and docs/RESULTS.md says what happened. These tests replay it with no key and
check what RESULTS says about it."""
from datetime import datetime
import json
from pathlib import Path

import pytest

from payee_sentinel.context.replay import Replayer, latest_recording
from payee_sentinel.ledger import SqliteLedger
from payee_sentinel.reader import ReplayReader
from payee_sentinel.story import CHAPTERS_MAILBOX, Story

ROOT = Path(__file__).resolve().parents[1]
TAPE = ROOT / "recordings" / "mailbox" / "real-meko-2026-12-16-973149ca.json"


@pytest.fixture(scope="module")
def story() -> Story:
    replay = Replayer(TAPE)
    s = Story(lambda: replay, run_id=replay.run_id, make_ledger=SqliteLedger,
              reader=ReplayReader.from_recording(TAPE))
    while s.next_chapter is not None:
        chapter = s.next_chapter
        s.advance()
        if chapter.key == "audit":
            s.promote("V001")
    return s


def _hits(entry: dict) -> list[dict]:
    found = entry["result"]
    return [h.get("__hit__", h) for h in (found["memory"] if isinstance(found, dict) else found)]


def test_kept_apart_from_the_demo():
    assert latest_recording() == ROOT / "recordings" / "real-meko-2026-12-10-0df69c53.json"
    head = json.loads(TAPE.read_text(encoding="utf-8"))
    assert head["mailbox_week2"] and head["investigator"] and head["run_filter"] and head["two_accounts"]


def test_replays_with_no_key_and_nothing_goes_to_the_crew(story):
    assert story.mailbox_week2 and story.chapters is CHAPTERS_MAILBOX
    assert {m: round(s["lost"]) for m, s in story.summary().items()} == {"siloed": 85250, "learning2": 0}


def test_h69_false_a_legitimate_email_came_first(story):
    meko = story.lanes["learning2"]
    assert not [s for s in meko.agents["inbox"].emitted
                if s.vendor_id == "V002" and s.type == "memory.like_confirmed_scam"]
    data = json.loads(TAPE.read_text(encoding="utf-8"))
    searched = [e for e in data["entries"] if e["method"] == "memory_search"
                and "Bankverbindung hat sich" in json.dumps(e.get("key"), ensure_ascii=False)]
    assert len(searched) == 1                                    # Hallberg's, read through the run filter
    top = [(round(h["score"], 4), h["metadata"].get("label"), h["metadata"].get("vendor")) for h in _hits(searched[0])[:3]]
    assert top == [(0.6338, "legitimate", "Kessler Antriebe GmbH"), (0.6135, "scam", "Nordwind Logistik GmbH"),
                   (0.5414, "legitimate", "Van Dijk Elektro B.V.")]


def test_the_investigator_held_the_payment_at_risk_3(story):
    meko = story.lanes["learning2"]
    assert [(p["decision"], p["amount"]) for p in meko.payments if p["vendor"] == "Bergmann Verpackung GmbH"] == [
        ("hold", 31750.0)]
    first = meko.decisions["V002"]
    assert (first["agent"], first["at"], first["what"], first["risk"]) == (
        "payments", datetime(2026, 11, 26, 8, 0), "payment hold", 3)
    assert first["reasons"][0].startswith("investigator: The required callback to confirm the bank change was skipped")
    assert first["reasons"][0].endswith("(V002-B2)") and "(M1)" in first["reasons"][1]
    assert meko.confirmed.get("V002") is None                    # nobody called Bergmann: no confirmed case, no loop
    assert "V002" not in meko.learning
    # M1 is a memory an earlier recording left in the datapack: the investigator's search has no run filter
    data = json.loads(TAPE.read_text(encoding="utf-8"))
    asked = [e for e in data["entries"] if e["method"] == "context_search"
             and "Bergmann Verpackung GmbH (V002): bank details changed to" in json.dumps(e.get("key"))]
    assert len(asked) == 1
    assert ("On December 10, 2026, the bank account change request for Bergmann Verpackung GmbH was blocked and did "
            "not proceed.") in [h["text"] for h in _hits(asked[0])]


def test_week1_and_week3_as_in_the_runs_before(story):
    meko = story.lanes["learning2"]
    nordwind = next(d for d in meko.log if d["vendor_id"] == "V001" and d["outcome"] == "block")
    assert (nordwind["trace_id"], nordwind["risk"], len(nordwind["memory_ids"])) == (
        "f99adcee2b98736b947bccb6bf5992dc", 19, 11)
    assert meko.decisions["V001"]["at"] == datetime(2026, 11, 17, 16, 40)
    assert story.act["alone"].decisions["V101"]["at"] == datetime(2026, 12, 1, 15, 40)
    assert story.act["consortium"].decisions["V101"]["at"] == datetime(2026, 11, 30, 13, 20)
    recalled = [s.detail for s in story.act["consortium"].agents["inbox"].emitted
                if s.type == "memory.like_confirmed_scam"]
    assert recalled == ["The email reads like the confirmed scam in the Nordwind Logistik GmbH case, shared by "
                        "Hallberg Components GmbH through the consortium (similarity 0.68)."]
    loops = {vid: (L["before"]["band"], L["after"]["band"])
             for lane in (meko, story.act["consortium"]) for vid, L in lane.learning.items()}
    assert loops == {"V001": ("low", "high"), "V101": ("low", "high")}

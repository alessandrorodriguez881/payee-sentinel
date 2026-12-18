"""check_bank_change: the agents' fixed rule asked as one question, on the recording of real Meko and on the simulator.

The check runs the agents' own code on a read-only view of their memory, so it must give the decisions the agents gave
in the story, from the same memories, and write nothing.
"""
from datetime import datetime
from pathlib import Path
import random

import pytest

from payee_sentinel.bank_check import (World, check_bank_change, find_supplier, list_suppliers, meko_world, moment,
                                       play_story, recording_world, run_conversation_of, simulator_world)
from payee_sentinel.context.local import LocalMeko
from payee_sentinel.scenario import fictional_iban
from payee_sentinel.story import CREW, VENDORS

ROOT = Path(__file__).resolve().parents[1]

THIEF_IBAN = CREW["V001"]["iban"]            # the mule account in Nordwind's case (LT32 0000 0815 9083 0166)
THIEF_PHONE = CREW["V001"]["phone"]          # put on file from the portal on Monday 16 Nov, 09:33
# new accounts for honest suppliers, invented as the story's are: valid check digits, a bank code no bank has
FR_IBAN, IT_IBAN, DE_IBAN = (fictional_iban(random.Random(1216), c) for c in ("FR", "IT", "DE"))
# Walkthrough 3 (docs/TRACES.md): the vendor-master agent's block on Tuesday 17 Nov 16:40, decision trace bd17ce0b,
# risk 19, and the 11 memories its search found in the run recorded on real Meko on 10 Dec
TRACE_BD17CE0B = {"34e6ec80", "1e60202f", "fe2cd2bd", "2d9c1de3", "6fb680db", "b3ed866c", "1d440773", "d5b3a397",
                  "62b27265", "77f54812", "0414de35"}


@pytest.fixture(scope="module")
def recorded():
    return recording_world()


@pytest.fixture(scope="module")
def story():
    return play_story()


@pytest.fixture(scope="module")
def simulated(story):
    return simulator_world(story)


def test_on_the_recording_it_gives_the_demos_block_from_the_same_memories(recorded):
    r = check_bank_change(recorded, "Nordwind", THIEF_IBAN, as_of="2026-11-17T16:40", callback="confirmed",
                          callback_number=THIEF_PHONE)
    assert (r["decision"], r["bank_change"]["risk"]) == ("block", 19)
    assert {m[:8] for m in r["memories"]} == TRACE_BD17CE0B                    # real Meko's ids, as in the trace
    assert {s["seen_by"] for s in r["signals"]} == {"Portal agent", "Inbox agent", "Vendor-master agent"}
    assert r["call_back"]["number_on_file_now"] == THIEF_PHONE
    assert r["call_back"]["number_on_file_60_days_earlier"] == VENDORS["V001"].phone
    assert r["source"]["kind"] == "recording" and "no model decides" in r["decided_by"]
    assert r["summary"].startswith("Block: risk 19 is at or above 6")

    silos = check_bank_change(recorded, "Nordwind", THIEF_IBAN, as_of="2026-11-17T16:40", callback="confirmed",
                              callback_number=THIEF_PHONE, view="siloed")
    assert (silos["decision"], silos["bank_change"]["risk"]) == ("apply", 2)    # the siloed lane applied it too
    assert [s["type"] for s in silos["signals"]] == ["bank.foreign_iban"]


def test_it_gives_every_decision_the_story_agents_gave_in_both_lanes(story, simulated):
    """Each bank change of the story at its call-back: the same decision in the Meko lane and in the siloed lane, and
    the same risk where the risk decides (a block on a frozen supplier counts the call-back's signal too)."""
    asked = 0
    requests = {}
    for e in (e for ch in story.chapters if not ch.act for e in ch.events):
        if e.kind == "bank_change_request":
            requests[e.vendor_id] = e
        if e.kind != "callback":
            continue
        req = requests[e.vendor_id]
        for mode, view in (("learning2", "shared"), ("siloed", "siloed")):
            [logged] = [d for d in story.lanes[mode].log if d["agent"] == "vendor_master"
                        and d["vendor_id"] == e.vendor_id and d["at"] == e.ts]
            r = check_bank_change(simulated, e.vendor_id, req.data["new_iban"], req.data["holder"],
                                  callback=e.data["result"], callback_number=e.data["phone"], as_of=e.ts, view=view)
            assert r["decision"] == {"block": "block", "allow": "apply"}[logged["outcome"]], (e.vendor_id, view)
            if not r["bank_change"]["frozen"]:
                assert r["bank_change"]["risk"] == logged["risk"], (e.vendor_id, view)
            asked += 1
    assert asked == 6                    # Nordwind, Van Dijk's real change and Bergmann, in both lanes


def test_before_the_call_back_the_block_is_already_certain(recorded):
    r = check_bank_change(recorded, "V001", THIEF_IBAN, as_of="2026-11-17T16:10")
    assert (r["decision"], r["bank_change"]["risk"]) == ("block", 15)          # a call-back can only add signals
    assert "A person reviews it next, calling Nordwind Logistik GmbH on the number it had on file 60 days " \
           "earlier (+49 40 66969120)" in r["summary"]
    silos = check_bank_change(recorded, "V001", THIEF_IBAN, as_of="2026-11-17T16:10", view="siloed")
    assert silos["decision"] == "call_back_first"
    assert silos["call_back"]["number_on_file_60_days_earlier"] is None        # silos keep only the current number
    assert f"calling Nordwind Logistik GmbH on the number on file ({THIEF_PHONE})" in silos["summary"]


def test_after_the_story_a_confirmed_case_and_looking_back_keep_suppliers_frozen(recorded):
    nordwind = check_bank_change(recorded, "Nordwind", THIEF_IBAN)            # as of the end of the two weeks
    assert nordwind["as_of"] == "2026-11-26T09:00" and nordwind["decision"] == "block"
    assert nordwind["bank_change"]["frozen"]["memory_id"].startswith("4277152e")   # the analyst's resolution
    assert "a person confirmed an attack on this supplier" in nordwind["summary"]
    bertoli = check_bank_change(recorded, "Bertoli", IT_IBAN)
    assert bertoli["decision"] == "block"
    assert bertoli["bank_change"]["frozen"]["memory_id"].startswith("4184ef03")    # frozen after looking back
    paid = check_bank_change(recorded, "Nordwind", VENDORS["V001"].iban, amount_eur=5200)
    assert paid["decision"] == "apply" and paid["new_iban"]["is_on_file"] and paid["payment"]["decision"] == "release"


def test_a_pattern_counts_only_once_its_case_is_confirmed(recorded):
    """Bergmann's week-1 signals before Nordwind's case was confirmed match no pattern yet; in week 2, a request with
    Monday's signals matches the pattern a person approved after Nordwind, before the crew's email arrives."""
    before = check_bank_change(recorded, "Bergmann", THIEF_IBAN, as_of="2026-11-17T16:10")
    assert before["decision"] == "call_back_first" and before["bank_change"]["frozen"] is None
    week2 = check_bank_change(recorded, "Bergmann", THIEF_IBAN, as_of="2026-11-24T09:04")
    assert week2["decision"] == "block" and week2["bank_change"]["frozen"]["by_this_check"]
    assert "match an attack pattern a person approved" in week2["summary"]
    email = check_bank_change(recorded, "Bergmann", DE_IBAN, as_of="2026-11-24T09:06")
    assert email["bank_change"]["frozen"]["at"] == "2026-11-24T09:05"          # frozen at the email (walkthrough 5)


def test_an_honest_supplier_is_called_back_then_applied_and_the_payment_rule_holds_the_odd_one(recorded):
    first = check_bank_change(recorded, "Dupont", FR_IBAN)
    assert (first["decision"], first["bank_change"]["risk"]) == ("call_back_first", 0)
    assert "+49 69 90009880" in first["summary"] and first["memories"] == []
    applied = check_bank_change(recorded, "dupont emballages", FR_IBAN, account_holder="Dupont Emballages",
                                callback="confirmed", amount_eur=21060)
    assert applied["decision"] == "apply" and applied["new_iban"]["account_holder"] == "Dupont Emballages SAS"
    assert (applied["payment"]["decision"], applied["payment"]["risk"]) == ("release", 2)
    odd = check_bank_change(recorded, "V005", THIEF_IBAN, account_holder="Baltic Trade UAB", amount_eur=50000)
    assert (odd["decision"], odd["bank_change"]["decision"], odd["payment"]["risk"]) == ("hold", "call_back_first", 7)
    assert odd["summary"].startswith("Hold the payment of €50,000 for a person")
    assert {"bank.foreign_iban", "bank.holder_mismatch"} <= {s["type"] for s in odd["signals"]}
    denied = check_bank_change(recorded, "V005", FR_IBAN, callback="denied")
    assert denied["decision"] == "block" and "denied asking for this change" in denied["summary"]


def test_a_check_writes_nothing_to_the_memory(simulated):
    store = simulated.store
    memories, adds = dict(store.memories), sum(c.tool == "memory_add" for c in store.calls)
    check_bank_change(simulated, "V001", THIEF_IBAN, as_of="2026-11-17T16:40", callback="confirmed",
                      callback_number=THIEF_PHONE, amount_eur=48300)
    assert store.memories == memories and sum(c.tool == "memory_add" for c in store.calls) == adds


@pytest.mark.parametrize("args, says", [
    (dict(supplier="Acme", new_iban=THIEF_IBAN), "no supplier matches 'Acme'"),
    (dict(supplier="GmbH", new_iban=THIEF_IBAN), "several suppliers match"),
    (dict(supplier="V001", new_iban="12345"), "is not an IBAN"),
    (dict(supplier="V001", new_iban=THIEF_IBAN, as_of="yesterday"), "as_of is a date and time"),
    (dict(supplier="V001", new_iban=THIEF_IBAN, callback="maybe"), "callback must be one of"),
    (dict(supplier="V001", new_iban=THIEF_IBAN, amount_eur=-5), "amount_eur is a positive number"),
    (dict(supplier="V001", new_iban=THIEF_IBAN, view="table"), "view must be one of"),
])
def test_a_question_it_cannot_answer_says_why(recorded, args, says):
    with pytest.raises(ValueError, match=says):
        check_bank_change(recorded, **args)


def test_suppliers_and_moments_are_read_as_people_write_them(recorded):
    assert find_supplier(recorded, "nordwind logistik").id == "V001"
    assert find_supplier(recorded, "v003").id == "V003"
    assert moment(recorded, "2026-11-17 16:40") == datetime(2026, 11, 17, 16, 40)
    assert moment(recorded, "2026-11-17T16:40:00+01:00") == datetime(2026, 11, 17, 16, 40)
    assert [s["id"] for s in list_suppliers(recorded)] == list(VENDORS)


def test_a_live_check_of_one_run_searches_only_that_runs_conversation():
    """On real Meko, a check of one run must not read later runs' copies of its memories: on 18 Dec a check of the
    10 Dec run read none of Nordwind's signals, because four later runs' copies filled the 50 most similar memories
    (docs/MEKO_SMOKE.md). A run recorded with the run filter is searched in its own conversation; one recorded before
    the filter is refused. Offline, the 14 Dec run's memories give the 10 Dec run's answer."""
    assert run_conversation_of("8b5db54b-meko") == "e2b04b6f55ce470dac47d3cf5735ed1c"
    assert run_conversation_of("0df69c53-meko") is None
    with pytest.raises(ValueError, match="no tape recorded with the run filter"):
        meko_world("0df69c53-meko")

    class Store(LocalMeko):
        searched: list = []

        def memory_search(self, *args, run_id=None, **kwargs):
            self.searched.append(run_id)
            return super().memory_search(*args, run_id=run_id, **kwargs)

    world = World(Store(), dict(VENDORS), "8b5db54b-meko", "meko", "a stand-in for real Meko", "real Meko", None,
                  run_conversation="the run's conversation")
    check_bank_change(world, "Nordwind", "LT320000081590830166", callback="confirmed",
                      callback_number="+49 152 28817386", as_of="2026-11-17T16:40")
    assert Store.searched and set(Store.searched) == {"the run's conversation"}
    answer = check_bank_change(recording_world(ROOT / "recordings" / "investigator" /
                                               "real-meko-2026-12-14-8b5db54b.json"),
                               "Nordwind", "LT320000081590830166", callback="confirmed",
                               callback_number="+49 152 28817386", as_of="2026-11-17T16:40")
    assert answer["decision"] == "block" and len(answer["memories"]) == 11

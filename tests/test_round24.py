"""Round 24: silos whose vendor master reads its own change log, and the rules' numbers moved one at a time
(`scripts/round24.py`), on the offline simulator."""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import round24  # noqa: E402
from payee_sentinel import agents  # noqa: E402
from payee_sentinel.agents import Memory, Signal  # noqa: E402
from payee_sentinel.context.local import LocalMeko  # noqa: E402
from payee_sentinel.story import VENDORS  # noqa: E402

AT = datetime(2026, 11, 16, 10, 0)


def _memory(change_log: bool) -> Memory:
    mem = Memory(LocalMeko(), "siloed", VENDORS, change_log=change_log)
    for agent, type_ in (("portal", "contact.phone_changed"), ("portal", "portal.contact_change_new_device"),
                         ("support", "support.contact_change_weak_check"), ("vendor_master", "bank.foreign_iban")):
        mem.write(Signal(type_, "V001", AT, agent, ["E1"], f"{type_} for the test", {"new_phone": "+49 1"}))
    return mem


def test_the_change_log_is_off_unless_asked():
    assert Memory(LocalMeko(), "siloed", VENDORS).change_log is False
    seen = {s.type for s in _memory(False).signals("vendor_master", "V001", AT + timedelta(hours=1))}
    assert seen == {"bank.foreign_iban"}


def test_in_silos_the_change_log_shows_the_vendor_master_only_the_phone_change():
    mem = _memory(True)
    later = AT + timedelta(hours=1)
    seen = {s.type for s in mem.signals("vendor_master", "V001", later)}
    assert seen == {"bank.foreign_iban", "contact.phone_changed"}
    assert mem.signals("payments", "V001", later) == []
    assert {s.type for s in mem.signals("portal", "V001", later)} == {"contact.phone_changed",
                                                                         "portal.contact_change_new_device"}


def test_shared_memory_does_not_change_with_the_switch():
    for log in (False, True):
        mem = Memory(LocalMeko(), "shared", VENDORS, change_log=log)
        mem.write(Signal("portal.contact_change_new_device", "V001", AT, "portal", ["E1"], "x"))
        assert [s.type for s in mem.signals("vendor_master", "V001", AT + timedelta(hours=1))] == [
            "portal.contact_change_new_device"]


def test_a_moved_number_is_put_back_even_after_an_error():
    with round24.moved("HOLD_AT", 8):
        assert agents.HOLD_AT == 8
    assert agents.HOLD_AT == 7
    with pytest.raises(RuntimeError):
        with round24.moved(round24.CALLBACK, 3):
            assert agents.WEIGHTS[round24.CALLBACK] == 3
            raise RuntimeError("stop")
    assert agents.WEIGHTS[round24.CALLBACK] == 4


def test_two_periods_of_round_4_in_every_lane():
    runs = round24.run_lanes(chains=[[501, 502]], change_log_lane=True)
    assert set(runs) == {"silos", "shared_table", "meko", "silos_change_log"}
    got = {lane: round24.counts(chains) for lane, chains in runs.items()}
    assert all(set(c) == {"stopped", "attacks", "money", "frictions"} for c in got.values())
    assert got["silos_change_log"]["attacks"] == got["silos"]["attacks"] == 16


def test_the_verdicts():
    base = dict(silos=dict(stopped=305, frictions=0.0), silos_change_log=dict(stopped=309, frictions=0.3),
                meko=dict(stopped=319))
    week = dict(with_change_log=dict(siloed=dict(applied=False, paid_to_thief=0)),
                without=dict(siloed=dict(applied=True, paid_to_thief=48300.0)))
    row = dict(name="HOLD_AT", value=8, silos=dict(stopped=300), shared_table=dict(stopped=318), meko=dict(stopped=318))
    v = round24.verdicts(base, week, [row, dict(row, value=6, meko=dict(stopped=314))])
    assert v["H88"]["holds"] and v["H89"]["holds"] and v["H90"]["holds"]
    assert not v["H91"]["holds"] and v["H91"]["out_of_order"] == ["HOLD_AT=6"]
    base["silos_change_log"] = dict(stopped=312, frictions=0.6)
    v = round24.verdicts(base, week, [row])
    assert not v["H89"]["holds"] and not v["H90"]["holds"] and v["H91"]["holds"]


def test_with_its_own_change_log_a_siloed_vendor_master_blocks_week_2_too():
    """Checked after round 24, on 26 Dec, with no hypothesis registered before it: the demo's story on the simulator,
    weeks 1 and 2. With the change log, the siloed vendor master blocks Nordwind Logistik's change and Bergmann
    Verpackung's, each at risk 7, and silos send the thieves nothing; without it, €85,250. Sharing in Meko sends
    nothing either way."""
    from payee_sentinel.story import Story

    def weeks_1_and_2(change_log: bool) -> Story:
        story = Story()
        story.lanes["siloed"].mem.change_log = change_log
        while (chapter := story.next_chapter) is not None and chapter.key != "summary":
            story.advance()
        return story

    with_log, without = weeks_1_and_2(True), weeks_1_and_2(False)
    silos = with_log.lanes["siloed"]
    for vid in ("V001", "V002"):
        block = next(a for a in silos.vm.actions if a.vendor_id == vid and a.kind == "block_bank_change")
        assert vid not in silos.vm.applied and block.risk == 7
    assert silos.lost() == 0 and without.lanes["siloed"].lost() == 85250
    assert with_log.lanes["learning2"].lost() == without.lanes["learning2"].lost() == 0

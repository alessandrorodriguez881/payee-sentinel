"""The silos on real Meko (26 Dec), so that neither side of the comparison is simulated. The siloed lane can run on a
store of its own, where each agent writes in a conversation of its own and reads back only that one through Meko's run
filter (`Memory.own`), in four datapacks the demo does not read (`story.SILO_DATAPACKS`), recorded next to Meko's lane
as the run of 10 Dec recorded it (`record_run.record_silos`, `replay.Relay`). Weller on its own, week 3's comparison,
can run there too, behind a mark of its own (`weller_alone_on_meko`, `Story._alone`). The rules, the weights and the
events do not change, and neither do Meko's lane, week 3's consortium or their tapes.

These tests check, with no key and no call to Meko: that the old tapes replay as before, with the silos on the
simulator; that on the simulator the silos' own memories change no decision; that each agent then reads back only what
it wrote, with no filter of ours; that a run recorded so keeps the old tape's calls untouched and in order and replays
call by call with the same decisions; and that on a made-up Meko the recorder lists the account's datapacks, creates
none, writes only to two of the four, stops before anything is written if one is missing, and keeps the tape when a
brake stops it."""
import hashlib
import importlib.util
import json
from datetime import datetime
from pathlib import Path

import pytest

from payee_sentinel.agents import Memory
from payee_sentinel.context.local import LocalMeko
from payee_sentinel.context.replay import Relay, Replayer
from payee_sentinel.ledger import SqliteLedger
from payee_sentinel.reader import ReplayReader
from payee_sentinel.story import SILO_DATAPACKS, VENDORS, Story

ROOT = Path(__file__).resolve().parents[1]
DEMO_TAPE = ROOT / "recordings" / "real-meko-2026-12-10-0df69c53.json"     # the run of 10 Dec, Meko's lane
SILOS_TAPE = ROOT / "recordings" / "silos" / "real-meko-silos-alone-2026-12-27-0df69c53.json"   # the demo's, 27 Dec
LOST = {"siloed": 85250.0, "learning2": 0}      # silos, weeks 1-2: €48,300 + €31,750 + €5,200; Meko's lane: none
ALONE = [(datetime(2026, 12, 1, 15, 40), "vendor_master", "V101", "bank change blocked", 18)]   # Weller on its own


def _script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _play(story: Story) -> Story:
    """To the end, as the demo plays it: after the audit a person approves the pattern Meko's lane proposes."""
    while story.next_chapter is not None:
        story.advance()
        if story.done[-1][0].kind == "audit" and not story.lanes["learning2"].candidates.get(
                "V001", {}).get("promoted", True):
            story.promote("V001")
    return story


def _replay(path: Path) -> tuple[Story, Replayer]:
    replay = Replayer(path)
    story = Story(lambda: replay, run_id=replay.run_id, make_ledger=SqliteLedger,
                  reader=ReplayReader.from_recording(path))
    return _play(story), replay


def _decisions(story: Story) -> dict[str, list]:
    return {mode: [(d["at"], d["agent"], d["vendor_id"], d["what"], d["risk"], d["signal_types"]) for d in lane.log]
            for mode, lane in story.lanes.items()}


def _lost(story: Story) -> dict[str, float]:
    return {mode: s["lost"] for mode, s in story.summary().items()}


def _week3(story: Story) -> dict[str, list]:
    return {team: [(d["at"], d["agent"], d["vendor_id"], d["what"], d["risk"], d["signal_types"]) for d in lane.log]
            for team, lane in story.act.items()}


@pytest.fixture(scope="module")
def old_replay() -> tuple[Story, Replayer]:
    return _replay(DEMO_TAPE)


def test_the_old_tapes_have_no_mark_and_replay_with_the_silos_on_the_simulator(old_replay):
    for path in (ROOT / "recordings").rglob("*.json"):
        if path.parent == SILOS_TAPE.parent:            # recorded with them on real Meko (27 Dec): the tests below
            continue
        if path.parent.name == "second":                # round 28's, every team on Meko (test_second_company.py)
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        assert not (isinstance(data, dict) and {"silos_on_meko", "weller_alone_on_meko"} & set(data)), path.name
    story, replay = old_replay
    assert replay.silos_on_meko is False and story.silos_on_meko is False
    assert replay.weller_alone_on_meko is False and story.weller_alone_on_meko is False
    flags = story.recording_flags()
    assert flags["silos_on_meko"] is False and flags["weller_alone_on_meko"] is False
    assert isinstance(story.lanes["siloed"].store, LocalMeko) and not story.lanes["siloed"].mem.own_memory
    assert isinstance(story.act["alone"].store, LocalMeko) and not story.act["alone"].mem.run_filter
    assert replay.pos == len(replay.entries) and _lost(story) == LOST          # every call, as before
    assert [d[:5] for d in _week3(story)["alone"]] == ALONE and story.act["alone"].lost() == 0


def test_on_the_simulator_the_silos_own_memories_change_no_decision():
    usual, own = _play(Story()), _play(Story(make_silo_store=LocalMeko))
    assert own.silos_on_meko and not usual.silos_on_meko and own.recording_flags()["silos_on_meko"] is True
    assert own.lanes["siloed"].mem.own_memory and not own.lanes["learning2"].mem.own_memory
    assert _decisions(own) == _decisions(usual) and _lost(own) == _lost(usual) == LOST


def test_each_agent_in_silos_reads_back_only_what_it_wrote_with_no_filter_of_ours():
    """With its own memory, Meko's run filter keeps each silo: a search returns the agent's own signals and the
    analyst's resolutions, nothing another agent wrote. Without it, the same search returns other agents' signals, and
    only our filter in `Memory.signals` keeps them out."""
    own = _play(Story(make_silo_store=LocalMeko)).lanes["siloed"].mem
    about = {(vendor, agent) for (kind, vendor), agents in own._own_about.items() if kind == "signals"
             for agent in agents}
    assert len({agent for _, agent in about}) >= 3
    for vendor, agent in about:
        hits = own._vendor_hits(agent, vendor)
        assert any(h.metadata.get("agent") == agent for h in hits)
        assert {h.metadata.get("agent") for h in hits} <= {agent, "analyst"}
    shared = _play(Story()).lanes["siloed"].mem
    assert any({h.metadata.get("agent") for h in shared._vendor_hits(agent, vendor) if h.metadata.get("kind") ==
                "signal"} - {agent} for vendor, agent in about)


def test_on_the_simulator_weller_alone_on_a_store_of_its_own_changes_no_decision():
    usual, own = _play(Story()), _play(Story(make_alone_store=LocalMeko))
    assert own.weller_alone_on_meko and not own.silos_on_meko and own.recording_flags()["weller_alone_on_meko"] is True
    alone = own.act["alone"].mem
    assert alone.run_filter and alone.run_id.endswith("-weller")             # Meko's run filter keeps its reads
    assert {alone.store.datapacks[n] for n in SILO_DATAPACKS.values()} == {alone.signals_dp, alone.audit_dp,
                                                                            alone.patterns_dp, alone.legit_dp}
    assert _week3(own) == _week3(usual) and _decisions(own) == _decisions(usual) and _lost(own) == LOST
    assert [d[:5] for d in _week3(own)["alone"]] == ALONE


def test_own_memories_are_only_for_silos_with_a_run_id():
    for mode, run_id, extra in (("learning2", "r1", {}), ("siloed", None, {}), ("siloed", "r1", dict(recall=True)),
                                ("siloed", "r1", dict(change_log=True))):
        with pytest.raises(ValueError, match="own_memory"):
            Memory(LocalMeko(), mode, VENDORS, run_id, own_memory=True, **extra)
    with pytest.raises(ValueError, match="silos_on_meko"):
        Story(silos_on_meko=True)                       # on Meko, but no store for the silos and no tape with them
    with pytest.raises(ValueError, match="weller_alone_on_meko"):
        Story(weller_alone_on_meko=True)


def test_a_relay_answers_from_the_old_tape_and_copies_each_call_untouched():
    relay = Relay(DEMO_TAPE)
    story = Story(lambda: relay, run_id=relay.run_id, make_ledger=SqliteLedger,
                  reader=ReplayReader.from_recording(DEMO_TAPE))
    story.advance()
    story.advance()
    old = json.loads(DEMO_TAPE.read_text(encoding="utf-8"))["entries"]
    assert not story.silos_on_meko                  # no store for the silos: they stay on the simulator, off the tape
    assert 0 < relay.pos < len(old) and relay.out == old[:relay.pos]
    weller = relay.member("weller")
    assert weller.out is relay.out and weller.tape is relay.tape and weller.account == "weller"
    with pytest.raises(AttributeError):
        relay.not_a_store_method


def test_the_silos_recorded_next_to_the_run_of_10_dec_replay_call_by_call(tmp_path, old_replay):
    rr = _script("record_run")
    before = hashlib.sha256(DEMO_TAPE.read_bytes()).hexdigest()
    story, path, stopped = rr.record_silos(False, out=tmp_path / "silos.json")
    assert stopped is None and rr.DEMO_TAPE == DEMO_TAPE and _lost(story) == LOST
    assert hashlib.sha256(DEMO_TAPE.read_bytes()).hexdigest() == before          # the old tape is not changed
    old, new = (json.loads(p.read_text(encoding="utf-8")) for p in (DEMO_TAPE, path))
    assert new["silos_on_meko"] is True and new["silos_engine"] == "simulator"
    assert (new["engine"], new["run_id"], new["llm"]) == (old["engine"], old["run_id"], old["llm"])
    assert new["meko_lane_from"] == DEMO_TAPE.name and new["meko_lane_recorded_at"] == old["recorded_at"]
    assert all(new[k] == v for k, v in old.items() if k not in ("entries", "recorded_at"))      # the same flags
    assert [e for e in new["entries"] if e.get("account") != "silos"] == old["entries"]   # Meko's lane: untouched
    silos = [e for e in new["entries"] if e.get("account") == "silos"]
    assert {e["method"] for e in silos} == {"ensure_datapack", "conversation_create", "memory_add", "memory_search",
                                            "add_message"}
    searches = sum(e["method"] in rr.SEARCHES for e in silos)
    assert searches == new["memory_searches"] == new["silo_memory_searches_on_tape"] == 19 and rr.SILO_BRAKE == 40
    assert new["weller_alone_on_meko"] is False and new["alone_memory_searches_on_tape"] == 0
    assert new["chapters_done"][-1] == "network" and new["datapacks_written"] == []
    again, replay = _replay(path)
    assert again.silos_on_meko and replay.pos == len(replay.entries)                  # call by call, the silos too
    assert not isinstance(again.lanes["siloed"].store, LocalMeko) and again.lanes["siloed"].mem.own_memory
    assert isinstance(again.act["alone"].store, LocalMeko)                             # Weller alone: as before
    assert _decisions(again) == _decisions(old_replay[0]) and _lost(again) == LOST
    assert _week3(again) == _week3(old_replay[0])


def test_with_weller_alone_one_recording_does_both_and_replays_call_by_call(tmp_path, old_replay):
    rr = _script("record_run")
    story, path, stopped = rr.record_silos(False, out=tmp_path / "both.json", weller_alone=True)
    old, new = (json.loads(p.read_text(encoding="utf-8")) for p in (DEMO_TAPE, path))
    assert stopped is None and new["silos_on_meko"] is True and new["weller_alone_on_meko"] is True
    assert [e for e in new["entries"] if e.get("account") not in ("silos", "weller-alone")] == old["entries"]
    alone = [e for e in new["entries"] if e.get("account") == "weller-alone"]
    assert {e["method"] for e in alone} == {"ensure_datapack", "conversation_create", "memory_add", "collective",
                                            "context_search", "memory_search", "add_message"}     # no promotion
    assert sum(e["method"] in rr.SEARCHES for e in alone) == new["alone_memory_searches_on_tape"] == 5
    assert new["memory_searches"] == 24 == rr.SILO_SEARCHES + rr.ALONE_SEARCHES
    again, replay = _replay(path)
    assert again.weller_alone_on_meko and replay.pos == len(replay.entries) == len(old["entries"]) + 125
    assert not isinstance(again.act["alone"].store, LocalMeko) and again.act["alone"].mem.run_filter
    assert _week3(again) == _week3(old_replay[0]) and [d[:5] for d in _week3(again)["alone"]] == ALONE
    assert _decisions(again) == _decisions(old_replay[0]) and _lost(again) == LOST and again.act["alone"].lost() == 0


class _Account(LocalMeko):
    """Hallberg's account, played by the simulator: its Datapack API lists the four datapacks and others."""

    def __init__(self, names=(*SILO_DATAPACKS.values(), "sentinel-signals", "consortium"), stop_after=None):
        super().__init__()
        self.listed = [dict(datapack_name=n, datapack_id=LocalMeko.ensure_datapack(self, n)) for n in names]
        self.searched, self.stop_after, self.filters = 0, stop_after, []

    def _rest(self, method, path):
        return {"items": self.listed}

    def memory_search(self, *args, **kwargs):
        if self.stop_after is not None and self.searched >= self.stop_after:
            raise RuntimeError(f"brake: {self.searched} memory searches made")
        self.searched += 1
        self.filters.append(kwargs.get("run_id"))           # the conversation Meko's run filter keeps the search to
        return super().memory_search(*args, **kwargs)


def test_on_meko_it_creates_no_datapack_and_writes_only_to_two_of_the_four(tmp_path):
    rr = _script("record_run")
    account = _Account()
    story, path, stopped = rr.record_silos(True, out=tmp_path / "silos.json", client=account)
    head = json.loads(path.read_text(encoding="utf-8"))
    assert stopped is None and head["silos_engine"] == "real Meko" and _lost(story) == LOST
    assert head["datapacks_listed"] == sorted([*SILO_DATAPACKS.values(), "sentinel-signals", "consortium"])
    assert head["datapacks_written"] == ["first: sentinel-smoke", "first: weller-patterns"]     # signals, decisions
    assert account.searched == head["silo_memory_searches_on_tape"] == head["memory_searches"] == 19
    assert len(account.datapacks) == len(account.listed)                         # none created
    mem = story.lanes["siloed"].mem
    assert len(account.filters) == 19 and set(account.filters) <= set(mem._own.values())   # each read: one agent's
    assert sorted(a for dp, a in mem._own if dp == mem.signals_dp) == ["inbox", "payments", "portal", "vendor_master"]
    assert sorted(a for dp, a in mem._own if dp == mem.audit_dp) == ["payments", "vendor_master"]     # its decisions


def test_on_meko_weller_alone_reads_back_only_its_own_run_and_promotes_nothing(tmp_path):
    rr = _script("record_run")
    account = _Account()
    story, path, stopped = rr.record_silos(True, out=tmp_path / "both.json", client=account, weller_alone=True)
    head = json.loads(path.read_text(encoding="utf-8"))
    assert stopped is None and head["memory_searches"] == 24 and account.searched == 22      # 2 are context searches
    assert head["datapacks_written"] == ["first: sentinel-smoke", "first: sl-probe-a_case", "first: weller-patterns"]
    silos, alone = story.lanes["siloed"].mem, story.act["alone"].mem
    assert set(account.filters) <= set(silos._own.values()) | {alone.run_conversation()} and all(account.filters)
    assert account.filters.count(alone.run_conversation()) == 3
    assert len(account.datapacks) == len(account.listed) and not any(m.get("promoted") for m in
                                                                      account.memories.values())


def test_on_meko_it_stops_before_writing_if_one_of_the_four_is_missing(tmp_path):
    rr = _script("record_run")
    account = _Account(names=[n for n in SILO_DATAPACKS.values() if n != "weller-patterns"])
    with pytest.raises(SystemExit, match="weller-patterns"):
        rr.record_silos(True, out=tmp_path / "silos.json", client=account)
    assert not (tmp_path / "silos.json").exists() and account.searched == 0


def test_a_brake_keeps_the_tape_with_where_it_stopped(tmp_path):
    rr = _script("record_run")
    story, path, stopped = rr.record_silos(True, out=tmp_path / "silos.json", client=_Account(stop_after=5))
    head = json.loads(path.read_text(encoding="utf-8"))
    assert stopped.startswith("RuntimeError: brake: 5") and head["stopped"] == stopped
    assert head["silo_memory_searches_on_tape"] == 5 and "network" not in head["chapters_done"]


def test_the_command_line_saves_under_recordings_silos_and_refuses_a_brake_too_low(tmp_path, monkeypatch, capsys):
    rr = _script("record_run")
    monkeypatch.setattr(rr, "RECORDINGS", tmp_path)
    assert rr.silos_main(False) == 0 and rr.silos_main(False, brake=rr.SILO_SEARCHES) == 0
    saved = list((tmp_path / "silos").glob("simulator-silos-*-0df69c53.json"))
    out = capsys.readouterr().out
    assert len(saved) == 1 and "19 memory searches of the 40 allowed" in out and "siloed: lost 85,250.00" in out
    assert "19 memory searches of the 19 allowed" in out and rr.SILO_SEARCHES == 19
    with pytest.raises(SystemExit, match="makes 19 memory searches"):
        rr.silos_main(True, brake=18)                   # refused before the key is read or Meko is asked
    with pytest.raises(SystemExit, match="makes 24 memory searches"):
        rr.silos_main(True, brake=23, weller_alone=True)
    assert rr.silos_main(False, weller_alone=True) == 0
    out = capsys.readouterr().out
    assert "24 memory searches of the 40 allowed (19 by the silos, 5 by Weller on its own)" in out
    assert "Weller on its own: lost 0.00" in out
    assert len(list((tmp_path / "silos").glob("simulator-silos-alone-*-0df69c53.json"))) == 1


def test_the_run_recorded_on_real_meko_on_27_dec_replays_with_the_demos_decisions(old_replay):
    """The one run on Meko Cloud (docs/RESULTS.md, «The silos on real Meko»), with no key: Meko's lane and week 3 as on
    10 Dec, call by call (H125), the silos' decisions and €85,250 (H124), Weller on its own's one block (H126)."""
    new, old = (json.loads(p.read_text(encoding="utf-8")) for p in (SILOS_TAPE, DEMO_TAPE))
    assert (new["engine"], new["silos_engine"], new["silos_on_meko"], new["weller_alone_on_meko"]) == (
        "real Meko", "real Meko", True, True)
    assert new["stopped"] is None and new["retries"] == [] and new["memory_searches"] == 24 and new["brake"] == 26
    assert (new["silo_memory_searches_on_tape"], new["alone_memory_searches_on_tape"]) == (19, 5)
    assert new["datapacks_written"] == ["first: sentinel-smoke", "first: sl-probe-a_case", "first: weller-patterns"]
    assert new["meko_lane_from"] == DEMO_TAPE.name and new["meko_lane_recorded_at"] == old["recorded_at"]
    assert [e for e in new["entries"] if e.get("account") not in ("silos", "weller-alone")] == old["entries"]
    story, replay = _replay(SILOS_TAPE)
    assert replay.pos == len(replay.entries) == 360 and story.silos_on_meko and story.weller_alone_on_meko
    assert replay.meko_lane_recorded_at == old["recorded_at"] and replay.recorded_at > old["recorded_at"]
    assert _decisions(story) == _decisions(old_replay[0]) and _lost(story) == LOST
    assert _week3(story) == _week3(old_replay[0]) and story.act["alone"].lost() == 0
    assert [d[:5] for d in _week3(story)["alone"]] == ALONE and len(_week3(story)["alone"][0][5]) == 9


def test_on_real_meko_each_memory_search_returned_its_own_conversation_and_nothing_else(monkeypatch):
    """H123 and H127, from the tape: each memory search of the silos and of Weller on its own returned the memories
    written, before it, to the conversation it passed to Meko as `run_id`, in that datapack: all of them, and no other."""
    seen, plain = [], Replayer.__getattr__

    def watched(self, name):
        call = plain(self, name)

        def run(*args, **kwargs):
            pos = self.tape["pos"]
            result = call(*args, **kwargs)
            seen.append((pos, self.account, name, kwargs.get("run_id")))
            return result
        return run
    monkeypatch.setattr(Replayer, "__getattr__", watched)
    story, replay = _replay(SILOS_TAPE)
    held: dict[tuple, list] = {}
    for i, e in enumerate(replay.entries):
        if e.get("account") in ("silos", "weller-alone") and e["method"] == "memory_add":
            call = e["calls"][0]
            held.setdefault((call["datapack"], call["conversation_id"]), []).extend((i, m) for m in e["result"])
    searches = [s for s in seen if s[1] in ("silos", "weller-alone") and s[2] == "memory_search"]
    assert [s[1] for s in searches].count("silos") == 19 and [s[1] for s in searches].count("weller-alone") == 3
    own = set(story.lanes["siloed"].mem._own.values()) | {story.act["alone"].mem.run_conversation()}
    for pos, account, _, run_id in searches:
        e = replay.entries[pos]
        written = {m for i, m in held.get((e["calls"][0]["datapack"], run_id), []) if i < pos}
        assert run_id in own and written and {h["__hit__"]["id"] for h in e["result"]} == written, pos


def test_the_demo_opens_on_it_and_only_next_to_the_run_it_was_recorded_with(monkeypatch):
    from payee_sentinel.context import replay as rp
    assert rp.demo_recording() == SILOS_TAPE and rp.latest_recording() == DEMO_TAPE
    assert rp.meko_lane_tape(SILOS_TAPE) == DEMO_TAPE and rp.meko_lane_tape(DEMO_TAPE) == DEMO_TAPE
    monkeypatch.setattr(rp, "latest_recording", lambda *a, **k: None)
    assert rp.demo_recording() is None
    other = ROOT / "recordings" / "real-meko-2026-12-09-ebfa0e50.json"
    monkeypatch.setattr(rp, "latest_recording", lambda *a, **k: other)
    assert rp.demo_recording() == other

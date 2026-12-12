"""Since 12 Dec each run writes the memories it searches again in one conversation and reads them back through Meko's
run filter (`memory_search` with `run_id`), so earlier runs in the same datapacks can no longer push a run's own
memories out of the results, as they did on real Meko on 9 Nov (docs/MEKO_SMOKE.md)."""
from dataclasses import replace
from datetime import datetime, timedelta

from payee_sentinel.agents import Memory, Signal
from payee_sentinel.context.local import LocalMeko
from payee_sentinel.context.replay import RECORDINGS, Replayer
from payee_sentinel.story import VENDORS, Story

AT = datetime(2026, 11, 16, 9, 0)


class CrowdedMeko(LocalMeko):
    """The simulator, ranking as real Meko did on 9 Nov: a memory written after `fresh_from` counts at half its score
    (Meko had not finished processing it), so the older copies of the same signals come first."""

    fresh_from: int | None = None

    def _memory_hits(self, datapack_id, query, promoted=False, by=None):
        hits = super()._memory_hits(datapack_id, query, promoted, by)
        if self.fresh_from is None:
            return hits
        order = {mid: i for i, mid in enumerate(self.memories)}
        hits = [replace(h, score=h.score / 2) if order[h.id] >= self.fresh_from else h for h in hits]
        return sorted(hits, key=lambda h: -h.score)


def _signals(mem: Memory) -> None:
    mem.write(Signal("portal.reset_new_device", "V001", AT, "portal", ["new device"],
                     "Password reset from a device the account never used."))
    mem.write(Signal("portal.new_device_foreign", "V001", AT + timedelta(minutes=5), "portal", ["new device abroad"],
                     "Sign-in from that device, abroad."))


def test_the_simulator_filters_by_conversation_like_meko():
    store = LocalMeko()
    dp = store.ensure_datapack("sentinel-signals")
    a, b = (store.conversation_create(dp, "portal", title) for title in ("run a", "run b"))
    store.memory_add(dp, a, "portal", "Password reset for vendor V001 from a new device. Copy a.")
    store.memory_add(dp, b, "portal", "Password reset for vendor V001 from a new device. Copy b.")
    query = "password reset vendor V001 new device"
    assert len(store.memory_search(dp, a, "vendor_master", query)) == 2
    assert [h.text[-7:] for h in store.memory_search(dp, a, "vendor_master", query, run_id=b)] == ["Copy b."]


def test_the_meko_client_passes_the_run_filter_to_meko(monkeypatch):
    from payee_sentinel.context.meko import MekoClient
    client = MekoClient(api_key="mko_tkn_test")
    seen = []
    monkeypatch.setattr(client, "_tool", lambda agent, name, args, summary="": seen.append(args) or {"results": []})
    client.memory_search("dp", "conv", "vendor_master", "risk signals", limit=5, run_id="run-conv")
    client.memory_search("dp", "conv", "vendor_master", "risk signals", limit=5)
    assert seen[0]["run_id"] == "run-conv" and seen[1]["run_id"] is None    # `_tool` drops what is None


def test_earlier_runs_no_longer_push_a_runs_own_signals_out():
    """Thirty earlier runs wrote the same two signals for Nordwind; the new run's copies count at half. Read the old way
    (fifty results, filtered afterwards) the new run sees none of its own signals, as on 9 Nov; through the run filter
    it sees both."""
    store = CrowdedMeko()
    for i in range(30):
        _signals(Memory(store, "learning2", VENDORS, run_id=f"old{i:02d}"))
    store.fresh_from = len(store.memories)
    seen = {}
    for run_filter in (False, True):
        mem = Memory(store, "learning2", VENDORS, run_id=f"new-{run_filter}", run_filter=run_filter)
        _signals(mem)
        seen[run_filter] = mem.signals("vendor_master", "V001", AT + timedelta(hours=1))
    assert seen[False] == []
    assert sorted(s.type for s in seen[True]) == ["portal.new_device_foreign", "portal.reset_new_device"]


def test_a_run_writes_what_it_searches_again_in_one_conversation():
    store = LocalMeko()
    mem = Memory(store, "learning2", VENDORS, run_id="r1", run_filter=True)
    _signals(mem)
    mem.record_decision("vendor_master", "V001", AT + timedelta(hours=1), "bank change blocked", 4, "rule", "why")
    assert {m["conversation_id"] for m in store.memories.values()} == {mem.run_conversation()}
    assert Memory(store, "learning2", VENDORS, run_filter=True).run_conversation() is None   # no run id, no filter


def test_older_recordings_replay_without_the_filter_and_new_runs_record_it():
    tapes = sorted(RECORDINGS.glob("*.json"))
    assert tapes and not any(Replayer(p).run_filter for p in tapes)     # all recorded before 12 Dec
    story = Story()
    assert story.run_filter and story.recording_flags()["run_filter"] is True
    assert story.lanes["learning2"].mem.run_conversation()


def test_a_judged_email_is_still_recognised_when_earlier_runs_judged_the_same_one():
    """`context_search` has no run filter: when its ten places hold earlier runs' copies, the run asks again through
    `memory_search` with its own conversation."""
    store = CrowdedMeko()
    scam = ("Please note our new bank details for all open invoices: account at Banca Esempio, IBAN on the attached "
            "letter, effective before Friday's payment run.")
    for i in range(12):
        Memory(store, "learning2", VENDORS, run_id=f"old{i:02d}").remember_case("V001", AT, "scam", scam)
    store.fresh_from = len(store.memories)
    found = {}
    for run_filter in (False, True):
        mem = Memory(store, "learning2", VENDORS, run_id=f"new-{run_filter}", run_filter=run_filter)
        mem.remember_case("V001", AT, "scam", scam)
        found[run_filter] = mem.like_confirmed("inbox", scam)
    assert found[False] is None
    assert found[True] is not None and found[True].metadata["run"] == "new-True"


def test_the_live_pass_of_12_dec_replays_and_ends_as_the_clean_run_of_10_dec():
    """Recorded on real Meko with the run filter, on datapacks that already held an earlier run's memories."""
    from payee_sentinel.ledger import SqliteLedger
    from payee_sentinel.reader import ReplayReader
    from payee_sentinel.story import CHAPTERS

    def play(path):
        replay = Replayer(path)
        story = Story(lambda: replay, run_id=replay.run_id, make_ledger=SqliteLedger,
                      reader=ReplayReader.from_recording(path))
        for ch in CHAPTERS:
            story.advance()
            if ch.key == "audit":
                story.promote("V001")
        assert replay.tape["pos"] == len(replay.tape["entries"])          # every recorded call, in order
        net, s = story.network(), story.summary()
        return replay.run_filter, s["siloed"]["lost"], s["learning2"]["lost"], net["consortium"], net["asked"]

    new = play(RECORDINGS / "run_filter" / "real-meko-2026-12-12-ff2ce559.json")
    old = play(RECORDINGS / "real-meko-2026-12-10-0df69c53.json")
    assert new[0] and not old[0]
    assert new[1:] == old[1:] and new[1] == 85250 and new[2] == 0

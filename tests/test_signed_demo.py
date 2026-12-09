"""Week 3 of the demo with signatures (added on 2026-12-05): each member signs what it shares, every reader checks it
against the public key of the member a record names, and a revocation forged with a stolen Meko key is dropped. Runs
recorded before it replay without the check."""
import json
from pathlib import Path

from payee_sentinel.context.local import LocalMeko
from payee_sentinel.context.replay import Recorder, Replayer
from payee_sentinel.signing import public_key, verify
from payee_sentinel.story import BUYER, BUYER2, CHAPTERS, FIELDS, Story

ROOT = Path(__file__).resolve().parents[1]
CASE = "Nordwind Logistik GmbH"


def _run(story: Story) -> Story:
    for ch in CHAPTERS:
        story.advance()
        if ch.key == "audit":
            story.promote("V001")
    return story


def test_week_three_signs_what_each_member_shares_and_every_reader_checks_it():
    s = _run(Story(LocalMeko))
    assert s.signed and s.recording_flags()["signed"]
    joined = s.act["consortium"]
    listed = joined.store.promoted_list(joined.consortium_dp, "c", "auditor")   # every record, promoted by the host
    shared = [r for r in (json.loads(h.text.rpartition(FIELDS)[2]) for h in listed if FIELDS in h.text)
              if r.get("run") == s.run_id]
    assert {r["kind"] for r in shared} >= {"infrastructure", "pattern", "case_email"}
    for r in shared:
        body = {k: v for k, v in r.items() if k != "signature"}
        assert verify(body, r["signature"], public_key(r["company"]))
        assert not verify(body, r["signature"], public_key(BUYER2 if r["company"] != BUYER2 else BUYER))
        assert not verify(dict(body, case="Another case"), r["signature"], public_key(r["company"]))
    net = s.network()
    assert net["signed"] and net["valid"] == len(shared) and net["rejected"] == []



def test_what_the_reader_s_store_adds_is_not_part_of_the_record():
    """With one account the readers check the metadata Meko's search returns, where real Meko adds `meko_datapack_id`
    (the run of 3 Dec) and the client adds `agent_id`."""
    s = Story(LocalMeko)
    fields = dict(kind="revocation", company=BUYER, case=CASE, at="2026-12-02T10:00:00", reason="a test")
    genuine, forged = s._signed(BUYER, fields), s._signed(BUYER, fields, forged=True)
    assert Story._genuine(dict(genuine, agent_id="auditor", meko_datapack_id="dp-1", is_mine=False))
    assert not Story._genuine(dict(genuine, case="Another case"))
    assert not Story._genuine(forged) and not Story._genuine(fields)

def test_a_revocation_forged_with_a_stolen_meko_key_is_dropped_and_the_case_stays():
    s = _run(Story(LocalMeko))
    joined = s.act["consortium"]
    before, patterns = dict(joined.consortium), set(joined.mem.revoked)
    assert s.forge_revocation(BUYER, CASE) == []
    assert set(before) <= set(joined.consortium) and joined.mem.revoked == patterns   # Weller's own case joins later
    net = s.network()
    assert net["rejected"] == [("revocation", BUYER, CASE)] and (BUYER, CASE) not in net["revoked"]
    written = [h for h in joined.store.promoted_list(joined.consortium_dp, "c", "auditor")
               if h.text.startswith(f"Revocation by {BUYER}")]           # the host promoted it, as all Weller shares
    host = s.lanes["learning2"].store
    assert len(written) == 1 and host.memories[written[0].id]["by"] == joined.store.account_id   # Weller's key
    gone = s.revoke(BUYER, CASE, "a test")                            # Hallberg itself still can
    assert len(gone) == 2 and (BUYER, CASE) in s.network()["revoked"]
    assert joined.mem.revoked > patterns                              # and its pattern stops counting


def test_without_signatures_the_same_forgery_takes_the_case_off_the_list():
    """Round 8's unsigned lane, in the demo: the forged revocation reads like Hallberg's own."""
    s = _run(Story(LocalMeko, signed=False))
    assert not s.recording_flags()["signed"] and s.network()["valid"] == 0
    assert len(s.forge_revocation(BUYER, CASE)) == 2
    assert (BUYER, CASE) in s.network()["revoked"] and s.network()["rejected"] == []


def test_a_signed_run_is_recorded_with_its_flag_and_its_replay_checks_the_records(tmp_path):
    recorder = Recorder(LocalMeko(), "simulator")
    s = _run(Story(lambda: recorder, make_member_store=lambda: recorder.member(LocalMeko(), "weller")))
    path = recorder.save(tmp_path / "run.json", s.run_id, **s.recording_flags())
    assert json.loads(path.read_text(encoding="utf-8"))["signed"] is True
    replay = Replayer(path)
    again = _run(Story(lambda: replay, run_id=replay.run_id))
    assert again.signed and replay.pos == len(replay.entries) and again.network() == s.network()
    at = replay.pos
    assert again.forge_revocation(BUYER, CASE) == [] and replay.pos == at     # checked here: no unrecorded call
    assert again.network()["rejected"] == [("revocation", BUYER, CASE)]
    assert len(again.revoke(BUYER, CASE, "a test")) == 2 and replay.pos == at


def test_the_run_recorded_on_3_dec_predates_the_signatures_and_replays_without_the_check():
    replay = Replayer(ROOT / "recordings" / "real-meko-2026-12-03-44a5e172.json")
    assert replay.two_accounts and not replay.signed
    assert not Story(lambda: replay, run_id=replay.run_id).signed

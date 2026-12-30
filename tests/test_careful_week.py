"""Round 21, a careful thief against both best practices (docs/HYPOTHESES.md, written before any code). It runs only
when asked, `Story(careful_week=True)`, and in the replay of its recording: a week of its own at Hallberg, Monday 7 to
Thursday 10 Dec 2026, from an empty memory, in which both teams check every new account's holder name with the bank
(Verification of Payee) and the policy is to call back on the number on file 60 days earlier. Kessler Antriebe changes
its bank for real and the clerk follows the policy; a careful thief writes from Dupont Emballages' own mailbox, with an
account in Dupont's own name at a French bank, and the day before the run the clerk calls the number its email gives.

On the simulator these tests check the numbers the spec worked out from the fixed weights: in silos Dupont's change is
applied at risk 3 and its invoice paid to the thief at risk 2 (H80); in Meko's lane the change is applied at risk 5, the
payment held at risk 7 with five signals, and the call to the number on file 60 days earlier confirms the attack (H81);
both teams apply Kessler's change and pay it, at risk 2 in silos and 3 in Meko's lane (H82). The recorder's brakes are
checked on a made-up Meko, with no key."""
import importlib.util
import json
from datetime import datetime, timedelta
from pathlib import Path

import httpx
import pytest

from payee_sentinel.agents import BLOCK_BANK_CHANGE_AT, HOLD_AT, STEP_UP_AT, WEIGHTS
from payee_sentinel.context.local import LocalMeko
from payee_sentinel.context.replay import Replayer
from payee_sentinel.ledger import SqliteLedger
from payee_sentinel.scenario import NO_BANK, Event, _bank_change_email, iban_is_valid
from payee_sentinel.story import (ATTACKER_IBANS, CAREFUL_CREW, CAREFUL_INVOICES, CHAPTERS, CHAPTERS_CAREFUL,
                                  INVOICES, V006_NEW_IBAN, VENDORS, Chapter, Lane, Story)
from test_text import _drama_number

ROOT = Path(__file__).resolve().parents[1]
DUPONT, KESSLER = VENDORS["V005"], VENDORS["V006"]
FIVE = {"email.bank_change_request", "email.new_phone_in_body", "bank.callback_to_unverified_number",
        "pay.recent_bank_change", "pay.first_payment_new_iban"}


@pytest.fixture(scope="module")
def story() -> Story:
    s = Story(careful_week=True)
    while s.next_chapter is not None:
        s.advance()
    return s


def _decisions(story: Story, mode: str, vendor_id: str, agent: str) -> list[tuple[str, int, set[str]]]:
    return [(d["what"], d["risk"], set(d["signal_types"])) for d in story.lanes[mode].log
            if d["vendor_id"] == vendor_id and d["agent"] == agent]


def _payments(story: Story, mode: str, vendor_id: str) -> list[tuple[str, bool, float, str]]:
    return [(p["decision"], p["to_attacker"], p["amount"], p["iban"]) for p in story.lanes[mode].payments
            if p["vendor"] == VENDORS[vendor_id].name]


def test_a_change_log_in_silos_does_not_stop_the_careful_thief():
    """Checked after round 21, on 30 Dec, with no hypothesis registered before it: the change log that blocks weeks 1
    and 2 in silos (round 24) has nothing to show here, because this thief changes no contact data. The siloed team
    still pays the invoice of €24,615 to the thief, and sharing in Meko still holds it."""
    s = Story(careful_week=True)
    s.lanes["siloed"].mem.change_log = True
    while s.next_chapter is not None:
        s.advance()
    thief = CAREFUL_CREW["V005"]["iban"]
    assert _payments(s, "siloed", "V005") == [("paid", True, 24615.0, thief)]
    assert _payments(s, "learning2", "V005") == [("hold", False, 24615.0, thief)]


def test_the_week_is_round_4s_careful_attack_on_dupont_and_a_real_change_at_kessler():
    assert [c.key for c in CHAPTERS_CAREFUL] == ["careful_mon", "careful_wed", "careful_run"]
    mon, wed, run = CHAPTERS_CAREFUL
    assert mon.when.date() == datetime(2026, 12, 7).date() and run.when == datetime(2026, 12, 10, 8, 0)
    assert run.kind == "payments" and wed.review_after
    iban, phone = CAREFUL_CREW["V005"]["iban"], CAREFUL_CREW["V005"]["phone"]
    email, request, call = wed.events
    assert DUPONT.email == "accounts@dupont-emballages.example"
    assert email.data == _bank_change_email(None, DUPONT, DUPONT.email, None, iban, DUPONT.name, False, phone)
    assert f"For any questions, call our finance office on {phone}." in email.data["body"]   # round 4's words
    assert "Please update this" not in email.data["body"]                                 # without the urgency line
    assert (email.ts, request.ts, call.ts) == (datetime(2026, 12, 9, 14, 10), datetime(2026, 12, 9, 14, 12),
                                               datetime(2026, 12, 9, 16, 30))
    assert request.data == dict(via="email", new_iban=iban, holder=DUPONT.name, device=None, country=None, vop="match")
    assert call.data == dict(phone=phone, phone_source="email", result="confirmed") and phone != DUPONT.phone
    assert _drama_number(phone) and iban.startswith(DUPONT.country) and ATTACKER_IBANS[iban] == "V005"
    k_email, k_request, k_call = [e for e in mon.events if e.vendor_id == "V006" and not e.id.startswith("R-")]
    assert k_email.data["sender"] == KESSLER.email and k_email.data["reply_to"] is None
    assert f"IBAN: {V006_NEW_IBAN}" in k_email.data["body"] and "merged" in k_email.data["body"]
    assert (k_email.ts, k_request.ts, k_call.ts) == (datetime(2026, 12, 7, 10, 20), datetime(2026, 12, 7, 10, 22),
                                                     datetime(2026, 12, 7, 15, 0))
    assert k_request.data == dict(via="email", new_iban=V006_NEW_IBAN, holder=KESSLER.name, device=None,
                                  country=None, vop="match")
    assert k_call.data == dict(phone=KESSLER.phone, phone_source="policy", result="confirmed")
    assert V006_NEW_IBAN.startswith(KESSLER.country) and V006_NEW_IBAN not in ATTACKER_IBANS
    for new in (iban, V006_NEW_IBAN):
        a, b, blank = NO_BANK[new[:2]]
        assert iban_is_valid(new) and new[4:][a:b] == blank * (b - a)     # a bank code no bank has
    due = {i.vendor_id: i for i in CAREFUL_INVOICES["careful_run"]}
    assert due["V005"].data["amount"] == 24615.00 < 2 * DUPONT.mean_amount
    assert due["V005"].data["sender"] == DUPONT.email                     # Dupont's real invoice, from its address
    assert due["V006"].data["amount"] == 9180.00 < 2 * KESSLER.mean_amount
    assert len(due) == 4


def test_the_week_starts_from_an_empty_memory():
    fresh = Story(careful_week=True)
    assert {mode: len(lane.store.memories) for mode, lane in fresh.lanes.items()} == {"siloed": 0, "learning2": 0}
    usual = Story()                     # the story's weeks start with the history and the judged emails
    assert all(lane.store.memories for lane in usual.lanes.values())


def test_both_teams_apply_duponts_change_on_wednesday(story):
    assert _decisions(story, "siloed", "V005", "vendor_master") == [
        ("bank change applied", 3, {"bank.callback_to_unverified_number"})]
    assert _decisions(story, "learning2", "V005", "vendor_master") == [
        ("bank change applied", 5, {"bank.callback_to_unverified_number", "email.bank_change_request",
                                    "email.new_phone_in_body"})]
    assert 5 < BLOCK_BANK_CHANGE_AT
    wed = next(out for ch, out in story.done if ch.key == "careful_wed")
    for mode, review in (("siloed", "No agent saw enough on its own"), ("learning2", "No agent has stopped anything")):
        lines = " ".join(line for step in wed[mode].steps for line in step.lines)
        assert "(**match**)" in lines and review in lines              # the bank's answer; nothing for the analyst
        assert any("the number given in the email" in step.title for step in wed[mode].steps)


def test_h80_the_silos_pay_duponts_invoice_to_the_thief(story):
    thief = CAREFUL_CREW["V005"]["iban"]
    assert _payments(story, "siloed", "V005") == [("paid", True, 24615.0, thief)]
    assert _decisions(story, "siloed", "V005", "payments") == [
        ("payment of €24,615 released", 2, {"pay.recent_bank_change", "pay.first_payment_new_iban"})]
    assert 2 < STEP_UP_AT
    silos = story.lanes["siloed"]
    assert silos.current["V005"] == thief and "V005" not in silos.confirmed


def test_h81_mekos_lane_holds_it_at_risk_7_and_the_call_confirms_the_attack(story):
    assert _payments(story, "learning2", "V005") == [("hold", False, 24615.0, CAREFUL_CREW["V005"]["iban"])]
    assert _decisions(story, "learning2", "V005", "payments") == [("payment hold", 7, FIVE)]
    assert sum(WEIGHTS[t] for t in FIVE) == 7 == HOLD_AT
    meko = story.lanes["learning2"]
    assert meko.confirmed["V005"] == datetime(2026, 12, 10, 8, 50)    # the call to the number on file 60 days ago
    assert meko.current["V005"] == DUPONT.iban and meko.mem.frozen("V005")
    run = next(out for ch, out in story.done if ch.key == "careful_run")["learning2"]
    assert "We never asked to change our bank details." in " ".join(run.steps[-1].lines)
    assert {mode: round(s["lost"]) for mode, s in story.summary().items()} == {"siloed": 24615, "learning2": 0}


def test_h82_both_teams_apply_kesslers_real_change_and_pay_it(story):
    assert _decisions(story, "siloed", "V006", "vendor_master") == [("bank change applied", 0, set())]
    assert _decisions(story, "learning2", "V006", "vendor_master") == [
        ("bank change applied", 1, {"email.bank_change_request"})]
    assert _decisions(story, "siloed", "V006", "payments") == [
        ("payment of €9,180 released", 2, {"pay.recent_bank_change", "pay.first_payment_new_iban"})]
    assert _decisions(story, "learning2", "V006", "payments") == [
        ("payment of €9,180 released", 3, {"email.bank_change_request", "pay.recent_bank_change",
                                           "pay.first_payment_new_iban"})]
    for mode, lane in story.lanes.items():
        assert _payments(story, mode, "V006") == [("paid", False, 9180.0, V006_NEW_IBAN)]
        assert lane.current["V006"] == V006_NEW_IBAN and "V006" not in lane.confirmed and not lane.mem.frozen("V006")
        mon = next(out for ch, out in story.done if ch.key == "careful_mon")[mode]
        assert mon.headline == "Kessler Antriebe GmbH's new bank details applied"
    # one point under the call-back: Meko's lane asks the investigator first; with no model the release stands
    run = next(out for ch, out in story.done if ch.key == "careful_run")["learning2"]
    assert "a doubtful payment" in " ".join(run.steps[0].lines)


def test_no_name_check_signal_no_recall_and_no_pattern_in_the_week(story):
    for mode, lane in story.lanes.items():
        assert {s.type for s in lane.mem.written} == FIVE, mode
        assert [f.agent for f in lane.mem.freezes] == (["analyst"] if mode == "learning2" else [])
    other = [p for mode, lane in story.lanes.items() for p in lane.payments if p["vendor"] not in
             (DUPONT.name, KESSLER.name)]
    assert [(p["decision"], p["to_attacker"]) for p in other] == [("paid", False)] * 4


@pytest.mark.parametrize("vop, signal", [("no_match", "bank.vop_no_match"), ("close_match", "bank.vop_close_match"),
                                          ("match", None)])
def test_the_name_check_is_read_as_round_4_reads_it(vop, signal):
    """Both of the week's requests match. A name the bank says does not match, or only nearly does, is the vendor
    master's signal, with round 4's weights: a no-match alone blocks the change."""
    lane = Lane("siloed", LocalMeko(), "vop-check")
    t = datetime(2026, 12, 9, 14, 12)
    events = [Event("X-B1", t, "vendor_master", "bank_change_request", "V005",
                    dict(via="email", new_iban=CAREFUL_CREW["V005"]["iban"], holder=DUPONT.name, device=None,
                         country=None, vop=vop)),
              Event("X-B2", t + timedelta(hours=2), "vendor_master", "callback", "V005",
                    dict(phone=DUPONT.phone, phone_source="policy", result="confirmed"))]
    out = lane.run_events(Chapter("check", t, "a check", "", events=events, vendor="V005"))
    assert [s.type for s in lane.mem.written] == ([signal] if signal else [])
    assert f"(**{vop.replace('_', ' ')}**)" in " ".join(out.steps[0].lines)
    blocked = [a for a in lane.vm.actions if a.kind == "block_bank_change"]
    assert [a.risk for a in blocked] == ([WEIGHTS["bank.vop_no_match"]] if vop == "no_match" else [])
    assert (lane.current["V005"] == DUPONT.iban) == (vop == "no_match")


def test_off_unless_asked_and_kept_in_the_recording_flags():
    usual = Story()
    assert usual.careful_week is False and usual.chapters is CHAPTERS
    assert usual.recording_flags()["careful_week"] is False
    assert not any(lane.reviews_payments for lane in usual.lanes.values())
    careful = Story(careful_week=True)
    assert careful.chapters is CHAPTERS_CAREFUL and careful.recording_flags()["careful_week"] is True
    assert careful.recording_flags()["consortium_on_meko"] is False                  # it has no week 3
    assert all(lane.reviews_payments for lane in careful.lanes.values())
    assert Story(careful_week=True, mailbox_week2=True).mailbox_week2 is False        # nor a week 2
    assert not {c.key for c in CHAPTERS} & {c.key for c in CHAPTERS_CAREFUL}
    assert "careful_run" not in INVOICES


def _script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_recorded_on_the_simulator_it_replays_with_the_same_decisions(tmp_path):
    rr = _script("record_run")
    story, path, stopped = rr.record_careful_week(False, out=tmp_path / "careful.json", model=False)
    head = json.loads(path.read_text(encoding="utf-8"))
    assert stopped is None and head["careful_week"] is True and head["stopped"] is None
    assert head["chapters_done"] == ["careful_mon", "careful_wed", "careful_run"] and head["brake"] == 150
    on_tape = sum(e["method"] in ("memory_search", "context_search") for e in head["entries"])
    assert head["memory_searches"] == head["memory_searches_on_tape"] == on_tape < 150
    replayer = Replayer(path)
    assert replayer.careful_week and not replayer.mailbox_week2
    again = Story(lambda: replayer, run_id=replayer.run_id, make_ledger=SqliteLedger)
    assert again.chapters is CHAPTERS_CAREFUL
    while again.next_chapter is not None:
        again.advance()
    for mode in story.lanes:
        assert [(d["at"], d["agent"], d["vendor_id"], d["what"], d["risk"], d["signal_types"])
                for d in again.lanes[mode].log] == [(d["at"], d["agent"], d["vendor_id"], d["what"], d["risk"],
                                                     d["signal_types"]) for d in story.lanes[mode].log]
    assert {mode: s["lost"] for mode, s in again.summary().items()} == {"siloed": 24615.0, "learning2": 0}


def _meko(listed=(), answers=()):
    """A made-up Meko Cloud: its Datapack API lists `listed`; then the MCP handshake, and each tool call answered by the
    next of `answers` ("ok", an exception raised in transit, or a response)."""
    asked, rest = [], []
    answers = iter(answers)

    def handler(request):
        if request.method == "GET":
            rest.append(request.url.path)
            items = [dict(datapack_name=name, datapack_id=f"dp-{name}") for name in listed]
            return httpx.Response(200, json={"data": {"items": items}})
        body = json.loads(request.content or b"{}")
        if body.get("method") == "initialize":
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {}})
        if body.get("method") == "notifications/initialized":
            return httpx.Response(202)
        asked.append(body["params"]["name"])
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        if answer == "ok":
            text = json.dumps({"results": {"memory": []}, "match_quality": "high"})
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"],
                                             "result": {"content": [{"type": "text", "text": text}]}})
        if isinstance(answer, str):                   # a tool's own error
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {
                "isError": True, "content": [{"type": "text", "text": answer}]}})
        return answer
    return httpx.MockTransport(handler), asked, rest


def test_the_recorders_brakes_are_round_20s():
    rr = _script("record_run")
    transport, asked, _ = _meko()
    client, cloud = rr.careful_client("mko_tkn_test", transport=transport)
    assert client.brake == rr.CAREFUL_BRAKE == 150 and client.WAITS == (5, 15)    # two tries again at most
    transport, asked, _ = _meko(answers=["ok"] * 3)
    client, cloud = rr.careful_client("mko_tkn_test", brake=2, transport=transport)
    client.WAITS = (0, 0)
    for _ in range(2):
        client.memory_search("dp", "conv", "inbox", "risk signals", run_id="run")
    with pytest.raises(cloud.Brake, match="2 memory searches made"):
        client.context_search("dp", "conv", "inbox", "one more")
    assert client.searches == 2 and len(asked) == 2                            # stopped before it asked Meko
    lost = httpx.ConnectError("connection lost")
    transport, asked, _ = _meko(answers=[lost, lost, "ok"])
    client, cloud = rr.careful_client("mko_tkn_test", transport=transport)
    client.WAITS = (0, 0)
    client.context_search("dp", "conv", "inbox", "an email")                   # tried again twice, each try counted
    assert client.searches == 3 and [r["error"] for r in client.retries] == ["ConnectError"] * 2
    for answer in (httpx.Response(429, text="Too Many Requests"), httpx.Response(402, text="Payment Required"),
                   "Memory search quota exceeded for this plan"):
        transport, asked, _ = _meko(answers=[answer])
        client, cloud = rr.careful_client("mko_tkn_test", transport=transport)
        client.WAITS = (0, 0)
        with pytest.raises(cloud.Brake):
            client.context_search("dp", "conv", "inbox", "an email")
        assert client.retries == [] and client.searches == 1


def test_on_meko_it_stops_before_writing_if_a_datapack_is_missing(tmp_path):
    rr = _script("record_run")
    listed = ["sentinel-signals", "sentinel-patterns", "sentinel-legit", "sl-probe-c_code"]     # no sentinel-audit
    transport, asked, rest = _meko(listed=listed)
    client, _ = rr.careful_client("mko_tkn_test", transport=transport)
    with pytest.raises(SystemExit, match="sentinel-audit"):
        rr.record_careful_week(True, out=tmp_path / "careful.json", model=False, client=client)
    assert len(rest) == 1 and rest[0].endswith("/datapacks") and asked == []      # it listed, and asked nothing else
    assert not (tmp_path / "careful.json").exists()


def test_a_real_change_applied_after_the_call_is_not_shown_as_a_failure(story):
    """18-dic: a legitimate change applied after a call that follows the policy is not a failure on screen: Kessler
    Antriebe's on Monday of this week, and Van Dijk Elektro's in the story's week 2, are shown as good."""
    from payee_sentinel.story import V003_NEW_IBAN, _iban
    for mode in story.lanes:
        mon = next(out for ch, out in story.done if ch.key == "careful_mon")[mode]
        applied = [s for s in mon.steps if any("new bank details applied" in line for line in s.lines)]
        assert applied and all(s.tone == "good" for s in applied) and mon.tone != "bad"
    usual = Story()
    while usual.next_chapter is not None:
        usual.advance()
    steps = [s for _, outs in usual.done for out in outs.values() for s in out.steps
             if any("new bank details applied" in line for line in s.lines)]
    real = [s for s in steps if any(_iban(V003_NEW_IBAN) in line for line in s.lines)]
    assert real and all(s.tone == "good" for s in real)
    assert all(s.tone == "bad" for s in steps if s not in real)      # the attacker's account applied stays a failure


def test_on_meko_the_tape_names_only_the_datapacks_it_wrote_to(tmp_path):
    """Round 21's amendment: new memories in sentinel-signals, sentinel-patterns and sentinel-audit, the company's
    policy and playbook in sentinel-patterns' knowledge base, and sentinel-legit only checked; the tape says so."""
    rr = _script("record_run")

    class SecondAccount(LocalMeko):     # the second account, played by the simulator, with its four datapacks
        def __init__(self):
            super().__init__()
            self.listed = [dict(datapack_name=name, datapack_id=LocalMeko.ensure_datapack(self, name))
                           for name in rr.CAREFUL_DATAPACKS]

        def _rest(self, method, path):
            return {"items": self.listed}

    story, path, stopped = rr.record_careful_week(True, out=tmp_path / "careful.json", model=False,
                                                  client=SecondAccount())
    head = json.loads(path.read_text(encoding="utf-8"))
    assert stopped is None and head["engine"] == "real Meko"
    assert head["datapacks_listed"] == sorted(rr.CAREFUL_DATAPACKS)
    assert head["datapacks_written"] == ["sentinel-audit", "sentinel-patterns", "sentinel-signals"]
    assert not any(e["method"] == "promote" for e in head["entries"])         # nothing promoted, nothing deleted


REAL_TAPE = ROOT / "recordings" / "careful" / "real-meko-2026-12-18-e47b5bb2.json"   # round 21's one run (18 Dec)


def test_the_run_on_real_meko_replays_with_no_key_and_the_simulators_decisions(story):
    """Round 21's one run on real Meko, on the second account (docs/RESULTS.md): replayed with no key, every decision
    of both teams, with its risk and signals, is the simulator's (H82 as registered), and the thief gets €24,615 from
    the silos and nothing from Meko's lane (H80, H81). The tape names the three datapacks it wrote to."""
    head = json.loads(REAL_TAPE.read_text(encoding="utf-8"))
    assert head["engine"] == "real Meko" and head["careful_week"] is True and head["stopped"] is None
    assert head["memory_searches"] == head["memory_searches_on_tape"] == 15 and not head["retries"]
    assert head["datapacks_written"] == ["sentinel-audit", "sentinel-patterns", "sentinel-signals"]
    replayer = Replayer(REAL_TAPE)
    again = Story(lambda: replayer, run_id=replayer.run_id, make_ledger=SqliteLedger)
    assert again.careful_week and again.chapters is CHAPTERS_CAREFUL
    while again.next_chapter is not None:
        again.advance()
    for mode in story.lanes:
        assert [(d["at"], d["agent"], d["vendor_id"], d["what"], d["risk"], d["signal_types"])
                for d in again.lanes[mode].log] == [(d["at"], d["agent"], d["vendor_id"], d["what"], d["risk"],
                                                     d["signal_types"]) for d in story.lanes[mode].log]
    assert {mode: s["lost"] for mode, s in again.summary().items()} == {"siloed": 24615.0, "learning2": 0}

"""Checks that need no network: the world, the Meko simulator's rules, the memory modes and the real client's parsing."""
from datetime import datetime, timedelta
import json
import random

import httpx
import pytest

from payee_sentinel.agents import Memory, Signal, pattern_match, risk_of
from payee_sentinel.context.base import Hit
from payee_sentinel.context.local import LocalMeko
from payee_sentinel.context.meko import MekoClient, MekoError
from payee_sentinel.context.replay import Recorder, Replayer, ReplayMismatch, latest_recording
from payee_sentinel.reader import ReplayReader
from payee_sentinel.evaluate import carry_learning, run, run_chain, run_consortium, summarize
from payee_sentinel.fingerprint import fingerprint
from payee_sentinel.scenario import generate, iban_is_valid, infrastructure, reuse_infrastructure
from payee_sentinel.ledger import SqliteLedger
from payee_sentinel.scenario import Event, make_iban
from payee_sentinel.story import CHAPTERS, CREW, INVOICES, VENDORS, Chapter, Lane, Story


@pytest.fixture(scope="module")
def world():
    return generate(1)


@pytest.fixture(scope="module")
def story():
    s = Story(LocalMeko)
    for ch in CHAPTERS:
        s.advance()
        if ch.key == "audit":
            s.promote("V001")
    return s


def test_world_ibans_are_valid_and_cases_have_events(world):
    ibans = [v.iban for v in world.vendors.values()] + [c.new_iban for c in world.attacks + world.benign if c.new_iban]
    assert all(iban_is_valid(i) for i in ibans)
    assert len(world.attacks) == 8 and len(world.benign) == 20
    assert all(c.event_ids for c in world.attacks + world.benign)
    assert world.events == sorted(world.events, key=lambda e: (e.ts, e.id))


def test_world_is_reproducible():
    a, b = generate(5), generate(5)
    assert [(e.id, e.kind, e.vendor_id) for e in a.events] == [(e.id, e.kind, e.vendor_id) for e in b.events]


def test_local_meko_promotion_is_one_way_and_stays_in_its_datapack():
    m = LocalMeko()
    a, b = m.ensure_datapack("a"), m.ensure_datapack("b")
    cid = m.conversation_create(a, "x", "t")
    [mid] = m.memory_add(a, cid, "x", "vendor V001 asked for a new IBAN", {"kind": "signal"})
    assert m.memory_search(b, cid, "y", "vendor V001 IBAN") == []
    assert m.promote(a, [mid]) == [mid]
    assert m.promote(a, [mid]) == []                      # already moved
    hits = m.context_search(a, cid, "y", "vendor V001 IBAN")
    assert hits["memory"] == []                           # like real Meko: promoted memories leave memory_search
    assert hits["knowledge_base"][0].id == mid           # ...and join the shared knowledge side
    [c] = m.collective(a, cid, "y")
    assert (c.id, c.source, c.metadata) == (mid, "collective", {})   # listed without metadata, as in Meko


def test_local_meko_free_plan_datapack_cap():
    m = LocalMeko()
    for i in range(10):
        m.ensure_datapack(f"dp{i}")
    with pytest.raises(RuntimeError, match="FREE_TIER_DATAPACK_LIMIT"):
        m.ensure_datapack("one-too-many")


def _signal(t, vendor, agent, at):
    return Signal(t, vendor, at, agent, ["E00001"], "test")


def test_siloed_agents_only_read_their_own_signals_and_resolutions_close_cases(world):
    now = datetime(2026, 10, 20, 12)
    for mode, expected in (("siloed", {"portal.new_device"}), ("shared", {"portal.new_device", "email.urgency"})):
        mem = Memory(LocalMeko(), mode, world.vendors)
        mem.write(_signal("portal.new_device", "V002", "portal", now - timedelta(days=1)))
        mem.write(_signal("email.urgency", "V002", "inbox", now - timedelta(days=1)))
        assert {s.type for s in mem.signals("portal", "V002", now)} == expected
        mem.resolve("V002", now - timedelta(hours=1), "legitimate.")
        assert mem.signals("portal", "V002", now) == []


def test_risk_counts_each_signal_type_once():
    at = datetime(2026, 10, 20)
    sigs = [_signal("email.lookalike_domain", "V001", "inbox", at)] * 3 + [_signal("bank.foreign_iban", "V001",
                                                                                   "vendor_master", at)]
    assert risk_of(sigs)[0] == 5


def test_pattern_needs_three_shared_types_covering_most_of_it():
    p = Hit("p1", "", 1, {"kind": "pattern", "signal_types": ["a", "b", "c", "d"]}, "collective")
    assert pattern_match({"a", "b", "c"}, [p]) is p
    assert pattern_match({"a", "b", "x"}, [p]) is None


def test_evaluation_is_deterministic_and_sharing_never_loses_to_silos():
    w = generate(2)
    first = summarize([run(w, "siloed"), run(w, "shared")])
    again = summarize([run(generate(2), "siloed"), run(generate(2), "shared")])
    assert first == again
    assert first["shared"]["stopped"] >= first["siloed"]["stopped"]


def test_round_five_reuse_is_lane_independent_and_the_shared_list_fires():
    first, second = generate(1), generate(2)
    earlier = [infrastructure(first, a) for a in first.attacks]
    reused = reuse_infrastructure(second, earlier, 1.0)
    assert all(a.new_iban in {i["iban"] for i in earlier} for a in reused.attacks)
    assert [e.id for e in reused.events] == [e.id for e in second.events]           # same events, same times
    assert reuse_infrastructure(second, earlier, 0.0) is second
    alone = run_consortium([1, 2], "alone", 1.0)
    shared = run_consortium([1, 2], "blacklist", 1.0)
    assert [r.mode for r in shared] == ["blacklist", "blacklist"]
    assert shared[1].stopped >= alone[1].stopped
    assert summarize([run_consortium([1, 2], "consortium", 0.5)[1]]) == summarize([run_consortium([1, 2], "consortium", 0.5)[1]])


def test_round_four_best_practices_come_from_their_own_stream(world):
    assert set(world.vop.values()) <= {"match", "close_match", "no_match", "unavailable"}
    requests = {e.id: e for e in world.events if e.kind == "bank_change_request"}
    assert set(world.vop) == set(requests) and len(world.policy_draw) == sum(e.kind == "callback" for e in world.events)
    kinds = {c.id: c.kind for c in world.attacks}
    for rid, outcome in world.vop.items():
        e = requests[rid]
        if e.attack_id and not e.data["new_iban"].startswith("PL"):
            assert outcome == ("match" if kinds[e.attack_id] == "careful_mailbox" else "no_match")
    plain, bp = run(world, "siloed"), run(world, "siloed", best_practices=True)
    assert bp.mode == "siloed+bp" and bp.stopped >= plain.stopped
    assert run(world, "siloed", best_practices=True, compliance=0.0).stopped <= bp.stopped


def test_round_three_carries_only_the_collective_memory():
    store = LocalMeko()
    run(generate(1), "learning2", store)
    carried = carry_learning(store)
    promoted = [m["id"] for m in store.memories.values() if m["state"] == "promoted"]
    assert promoted and list(carried.memories) == promoted        # only promoted memories, in promotion order
    assert set(carried.datapacks) <= set(store.datapacks)
    # nothing is promoted in `shared`, so a period in a chain is the same as the world run alone
    assert summarize([run_chain([1, 2], "shared")[1]]) == summarize([run(generate(2), "shared")])


def test_every_decision_is_traced_with_the_memories_behind_it(story):
    n_invoices = sum(len(v) for v in INVOICES.values())
    for mode, lane in story.lanes.items():
        payments = [d for d in lane.log if d["agent"] == "payments"]
        assert len(payments) == n_invoices                      # released ones too, not only holds
        turns = [m for c in lane.store.conversations.values() for m in c["messages"]]
        assert len(turns) == len(lane.log) and all(m["metadata"]["outcome"] for m in turns)
        for d in lane.log:
            assert set(d["memory_ids"]) <= set(lane.store.memories)   # each id is a memory the search returned
    silo, meko = story.lanes["siloed"], story.lanes["learning2"]
    applied = [d for d in silo.log if d["what"] == "bank change applied"]
    assert [d["vendor_id"] for d in applied] == ["V001", "V003", "V002"] and silo.first_action == {}   # V003: a real
    # change (since 14-dec), applied in both lanes
    block = next(d for d in meko.log if d["vendor_id"] == "V001" and d["outcome"] == "block")
    assert len(block["memory_ids"]) >= 10 and {"portal", "inbox"} <= {s.agent for s in block["signals"]}
    assert block["query"] == meko.mem.query("V001")


def test_self_learning_loop_fixes_the_weak_search_and_week_two_finds_a_similar_case(story):
    meko = story.lanes["learning2"]
    assert meko.asked["V001"]["related"] is None                # week 1: no earlier case to find
    assert meko.learning["V001"]["before"]["band"] != "high" and meko.learning["V001"]["after"]["band"] == "high"
    assert meko.learning["V001"]["outcome"] == "improved"
    # week 2: another account and device, so only a similar case (a new account in the same country)
    assert (meko.asked["V002"]["related"], meko.asked["V002"]["link"]) == ("Nordwind Logistik GmbH",
                                                                          "a new account in Lithuania too")
    block = next(d for d in meko.log if d["vendor_id"] == "V002" and d["outcome"] == "block")
    assert block["related_case"] == "Nordwind Logistik GmbH (a new account in Lithuania too)"
    assert block["risk"] == sum(s.weight for s in {s.type: s for s in block["signals"]}.values())  # no placeholder 0
    assert "siloed" not in [m for m, lane in story.lanes.items() if lane.asked]   # silos have no case history
    # a request that shares nothing with the case (a German account, a device never seen) gets no case at all
    other = Event("X-B1", datetime(2026, 11, 25, 10), "vendor_master", "bank_change_request", "V005",
                  dict(via="portal", new_iban=make_iban(random.Random(1), "DE"),
                       holder=VENDORS["V005"].name, device="dev-000000", country="FR"))
    assert "nothing specific" in meko._ask_about_request(other) and meko.asked["V005"]["related"] is None


def test_the_case_file_has_a_card_for_the_account_and_one_for_the_device_each_naming_its_case(story):
    """Meko searches a knowledge file section by section, so the attacker's account and device each get a short card
    in the words of the agents' question; a card found alone must still name its case and carry its value, and the
    copy shared with the consortium must carry fingerprints only."""
    from payee_sentinel.story import CASE_NAME
    meko = story.lanes["learning2"]
    iban, device = meko.requests["V001"].data["new_iban"], meko.requests["V001"].data["device"]
    for shared in (False, True):
        text = Story._case_file(meko, "V001", shared=shared)
        account_card, device_card, case = text.split("\n\n")
        assert account_card.startswith("# Confirmed fraud case:") and "\n# " not in case
        assert all(CASE_NAME.search(s).groups() == ("Nordwind Logistik GmbH", "V001")
                   for s in (account_card, device_card, case))
        assert Lane._link(account_card, iban, device) == (3, "the same bank account")
        assert Lane._link(device_card, iban, device) == (2, "the same device")
        assert "appeared in an earlier confirmed fraud case" in account_card + device_card
        assert (iban in text and device in text) != shared
    # Bergmann's request (another account and device) is no match for Nordwind's cards: only the case is similar
    other = meko.requests["V002"].data
    assert Lane._link(account_card, other["new_iban"], other["device"]) is None


def test_a_recorded_run_replays_exactly_and_stops_when_it_goes_off_script(tmp_path):
    rec = Recorder(LocalMeko(), "simulator")
    first = Story(lambda: rec)
    for ch in CHAPTERS:
        first.advance()
        if ch.key == "audit":
            first.promote("V001")
    path = rec.save(tmp_path / "run.json", first.run_id, **first.recording_flags())
    raw = path.read_text(encoding="utf-8")
    assert "user_email" not in raw and "user_name" not in raw          # only parsed results are kept

    replay = Replayer(path)
    again = Story(lambda: replay, run_id=replay.run_id)
    for ch in CHAPTERS:
        again.advance()
        if ch.key == "audit":
            again.promote("V001")
    meko_a, meko_b = first.lanes["learning2"], again.lanes["learning2"]
    assert again.summary()["learning2"]["lost"] == first.summary()["learning2"]["lost"] == 0
    assert [(d["what"], d["outcome"], d["risk"], d["memory_ids"]) for d in meko_b.log] == \
        [(d["what"], d["outcome"], d["risk"], d["memory_ids"]) for d in meko_a.log]
    assert meko_b.learning == meko_a.learning and len(replay.calls) == len(rec.inner.calls)

    off = Story(lambda: Replayer(path), run_id=replay.run_id)
    with pytest.raises(ReplayMismatch):
        for ch in CHAPTERS:                                         # no promotion this time: week 2 differs
            off.advance()


def test_the_ledger_answers_as_of_queries_and_links_records_to_meko_traces(story):
    ledger = SqliteLedger("t")
    ledger.setup({"V001": VENDORS["V001"]}, since=datetime(2026, 7, 1))
    ledger.contact_changed("V001", "phone", "+49 152 28817386", datetime(2026, 11, 16, 9, 33), "portal")
    assert ledger.value_as_of("V001", "phone", datetime(2026, 11, 16)) == VENDORS["V001"].phone
    assert ledger.value_as_of("V001", "phone", datetime(2026, 11, 17)) == "+49 152 28817386"

    meko = story.lanes["learning2"]
    traces = {d["trace_id"] for d in meko.log}
    payments, changes = story.ledger.table("payments"), story.ledger.table("bank_changes")
    assert len(payments) == sum(len(v) for v in INVOICES.values()) and all(p["trace_id"] in traces for p in payments)
    assert [(c["vendor_id"], c["outcome"]) for c in changes] == [("V001", "blocked"), ("V003", "applied"),
                                                                  ("V002", "blocked")]
    assert all(c["trace_id"] in traces for c in changes)
    master = {v["vendor_id"]: v for v in story.ledger.table("vendors")}
    assert master["V001"]["phone"] == "+49 152 28817386"             # the attacker's number is the current one...
    analyst = [st.title for c, out in story.done if not c.act for st in out["learning2"].steps
               if st.agent == "analyst"]
    assert any(VENDORS["V001"].phone in t and "ledger" in t for t in analyst)   # ...the analyst calls the old one


def test_the_committed_real_meko_recording_still_replays():
    """The public demo replays `recordings/`, with the model's recorded answers when the run had a model, as the app
    does. If a change to the story alters its calls, this fails: record again."""
    path = latest_recording()
    if path is None:
        pytest.skip("no real-Meko recording in recordings/")
    replay = Replayer(path)
    reader = ReplayReader.from_recording(path)
    story = Story(lambda: replay, run_id=replay.run_id, reader=reader)
    for ch in CHAPTERS:
        story.advance()
        if ch.key == "audit":
            story.promote("V001")
    assert replay.pos == len(replay.entries)
    assert reader is None or reader.pos == len(reader.answers)        # every recorded answer, in order
    assert story.summary()["learning2"]["lost"] == 0 and story.summary()["siloed"]["lost"] == 85250
    net = story.network()                                   # week 3: in the recording, or on the simulator after it
    assert net["consortium"] < net["asked"] < net["alone"]


def test_week_three_the_consortium_freezes_before_the_crew_asks():
    s = Story(LocalMeko)
    while s.next_chapter.key != "mon3":
        ch = s.next_chapter
        s.advance()
        if ch.key == "audit":
            s.promote("V001")
    before, hallberg = s.summary(), s.lanes["learning2"].store
    calls = len(hallberg.calls)
    while s.next_chapter:
        s.advance()
    after = s.summary()                                             # weeks 1-2 untouched...
    assert {m: {k: v for k, v in x.items() if k != "calls"} for m, x in after.items()} == \
        {m: {k: v for k, v in x.items() if k != "calls"} for m, x in before.items()}
    dp = s.act["consortium"].consortium_dp                          # ...and Hallberg's account writes only into the
    assert dp == hallberg.datapacks["consortium"]                   # consortium's datapack, which it hosts, and
    assert {(c.tool, c.datapack) for c in hallberg.calls[calls:]} == {   # promotes what each member shares there
        ("datapack_create", "consortium"), ("memory_add", dp), ("knowledgebase_upload", dp), ("promote_memories", dp)}
    net = s.network()
    assert net["consortium"] == datetime(2026, 11, 30, 13, 20) < net["asked"] == datetime(2026, 12, 1, 10, 5)
    assert net["alone"] == datetime(2026, 12, 1, 15, 40)            # on its own: at the callback, after the ask
    joined, alone = s.act["consortium"], s.act["alone"]
    monday = [ln for st in s.done[-3][1]["consortium"].steps for ln in st.lines]
    assert any("pattern from the Nordwind Logistik GmbH case at Hallberg Components GmbH" in ln for ln in monday)
    known = [w for w in joined.mem.written if w.type == "consortium.known_infrastructure"]
    assert [(w.at, w.agent) for w in known] == [(datetime(2026, 12, 1, 10, 5), "inbox")]   # the mule account
    mule = fingerprint("bank account", CREW["V001"]["iban"])     # the consortium knows it by its fingerprint only
    assert "LT32 0000" in known[0].detail and mule in known[0].detail and "Hallberg Components GmbH" in known[0].detail
    assert not [w for w in alone.mem.written if w.type.startswith("consortium.")]
    assert joined.asked["V101"]["related"] == "Nordwind Logistik GmbH"   # the case file shared by Hallberg
    assert joined.asked["V101"]["link"] == "the same bank account"       # matched by fingerprint in that file
    shared = {r["fingerprint"]: r["by"] for r in net["rows"]}
    assert len(shared[mule]) == 2 and fingerprint("device", CREW["V101"]["device"]) in shared   # Weller's case too

    gone = s.revoke("Hallberg Components GmbH", "Nordwind Logistik GmbH", "test")   # taken back, nothing deleted
    assert gone == sorted([fingerprint("phone", CREW["V001"]["phone"]), fingerprint("device", CREW["V001"]["device"])])
    assert mule in joined.consortium and not joined.mem.patterns("inbox")   # the account stays: Weller confirmed it
    rows = {r["fingerprint"]: r for r in s.network()["rows"]}
    assert not rows[fingerprint("device", CREW["V001"]["device"])]["active"] and rows[mule]["active"]
    assert s.network()["patterns"] == [] and len(s.network()["rows"]) == len(net["rows"])


def test_a_denied_callback_is_traced_as_a_rejection_without_an_older_search():
    lane, t = Lane("learning2", LocalMeko(), "t"), datetime(2026, 11, 18, 10)
    v = VENDORS["V003"]

    def change(tag, at, result):
        return [Event(f"{tag}1", at, "vendor_master", "bank_change_request", v.id,
                      dict(via="portal", new_iban=make_iban(random.Random(tag), "NL"), holder=v.name,
                           device=v.devices[0], country=v.country)),
                Event(f"{tag}2", at + timedelta(minutes=30), "vendor_master", "callback", v.id,
                      dict(phone=v.phone, phone_source="master", result=result))]

    lane.run_events(Chapter("a", t, "", "", events=change("A", t, "confirmed")))      # searches memory, applies
    lane.run_events(Chapter("b", t, "", "", events=change("B", t + timedelta(days=2), "denied")))
    d = lane.log[-1]
    assert (d["outcome"], d["what"], d["memory_ids"]) == ("reject", "bank change rejected", [])
    assert d["reasoning"].startswith("No memory search for this decision; risk 6")


def _sse(rid, result):
    return f"event: message\ndata: {json.dumps({'jsonrpc': '2.0', 'id': rid, 'result': result})}\n\n"


def test_meko_client_speaks_mcp_and_parses_search_results():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer mko_tkn_test"
        assert request.headers["user-agent"].startswith("payee-sentinel")
        body = json.loads(request.content)
        seen.append(body.get("method"))
        if body.get("method") == "initialize":
            return httpx.Response(200, headers={"mcp-session-id": "s1", "content-type": "text/event-stream"},
                                  text=_sse(body["id"], {"protocolVersion": "2025-06-18"}))
        if "id" not in body:
            return httpx.Response(202)
        assert request.headers["mcp-session-id"] == "s1"
        name = body["params"]["name"]
        if name == "memory_search":
            payload = {"results": [{"id": "m1", "memory": "vendor V001 changed IBAN", "score": 0.9,
                                    "metadata": {"kind": "signal"}}]}
            text = json.dumps(json.dumps(payload))          # double-encoded, as some Meko tools do
            return httpx.Response(200, headers={"content-type": "text/event-stream"},
                                  text=_sse(body["id"], {"content": [{"type": "text", "text": text}]}))
        if name in ("memory_add", "memory_get_all"):
            args = body["params"]["arguments"]
            if name == "memory_add":
                assert isinstance(args["metadata"], str)       # real Meko rejects an object here (8-nov)
                payload = {"results": [{"id": "m2", "memory": args["text"], "event": "ADD"}]}
            else:
                payload = {"promoted_memories": [{"id": "p1", "data": "Signal types: [a, b, c]",
                                                  "promoted_to_kb_at": "2026-11-08T18:21:36Z"}]}
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {
                "content": [{"type": "text", "text": json.dumps(payload)}]}})
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {
            "isError": True, "content": [{"type": "text", "text": "conversation_id Missing required argument"}]}})

    client = MekoClient("mko_tkn_test", transport=httpx.MockTransport(handler))
    hits = client.memory_search("dp", "c1", "payments", "vendor V001")
    assert [(h.id, h.text, h.metadata["kind"]) for h in hits] == [("m1", "vendor V001 changed IBAN", "signal")]
    assert seen[:2] == ["initialize", "notifications/initialized"]
    assert client.memory_add("dp", "c1", "inbox", "signal text", {"kind": "signal"}) == ["m2"]
    [p] = client.collective("dp", "c1", "payments")
    assert (p.id, p.text, p.source) == ("p1", "Signal types: [a, b, c]", "collective")
    logged = client.calls[-1]                         # the audit view counts what the read brought back
    assert (logged.tool, logged.summary, logged.found) == ("memory_get_all", "collective memory", 1)
    assert logged.tokens_sent > 0
    with pytest.raises(MekoError, match="conversation_id"):
        client.knowledge_search("dp", "c1", "payments", "policy")


def test_meko_client_sends_trace_metadata_as_text_and_keeps_the_search_grade():
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if body.get("method") == "initialize":
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {}})
        if "id" not in body:
            return httpx.Response(202)
        name, args = body["params"]["name"], body["params"]["arguments"]
        if name == "conversation_add_message":
            assert isinstance(args["metadata"], str) and json.loads(args["metadata"])["outcome"] == "block"
            payload = {"message_id": "msg1"}
        else:
            payload = {"results": {"memory": [], "knowledge_base": [{"id": "k1", "chunk_text": "case file",
                                                                     "rerank_score": 0.97}],
                                   "conversation": {"hits": [], "thread": []}},
                       "match_quality": "mid", "agent_hint": "Partial match: use these results.",
                       "token_savings": {"tokens_saved": 12400}}
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {
            "content": [{"type": "text", "text": json.dumps(payload)}]}})

    client = MekoClient("mko_tkn_test", transport=httpx.MockTransport(handler))
    assert client.add_message("dp", "c1", "vendor_master", "in", "out", "why", ["a", "b"],
                              metadata={"outcome": "block", "memory_ids": ["m1"]}) == "msg1"
    found = client.context_search("dp", "c1", "vendor_master", "earlier case?")
    assert [h.text for h in found["knowledge_base"]] == ["case file"] and found["memory"] == []
    assert client.last_search["quality"] == "mid" and client.last_search["token_savings"]["tokens_saved"] == 12400


@pytest.mark.parametrize("reply", [
    {"error": "free_tier_limit_reached", "metric_name": "memory_searches", "detail": "The limit is used up."},
    {"detail": "datapack not found"}, "Error: metadata must be a valid JSON string."], ids=["quota", "detail", "text"])
def test_meko_client_raises_a_tools_own_error_instead_of_reading_it_as_nothing(reply):
    """Meko answers a call a tool cannot do with a normal result (`isError` false) that holds the error. Until 28 Dec
    only `memory_search` looked for it: elsewhere it read as an empty search, a memory with no id or no approved
    pattern (none of our recordings holds one). The self-learning tools still give their reply as it is."""
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if "id" not in body:
            return httpx.Response(202)
        text = reply if isinstance(reply, str) else json.dumps(reply)
        result = {} if body["method"] == "initialize" else {"isError": False,
                                                            "content": [{"type": "text", "text": text}]}
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": result})

    client = MekoClient("mko_tkn_test", transport=httpx.MockTransport(handler))
    for ask in (lambda: client.memory_search("dp", "c1", "inbox", "q"),
                lambda: client.context_search("dp", "c1", "inbox", "q"),
                lambda: client.knowledge_search("dp", "c1", "inbox", "q"),
                lambda: client.collective("dp", "c1", "inbox"),
                lambda: client.memory_add("dp", "c1", "inbox", "a signal"),
                lambda: client.add_message("dp", "c1", "inbox", "in", "out")):
        with pytest.raises(MekoError):
            ask()
    assert client.calls == []                         # the audit view lists no call that brought nothing back
    assert client.selflearning_status("dp", "c1") == reply


def test_meko_client_refuses_a_missing_key(monkeypatch):
    monkeypatch.delenv("MEKO_API_KEY", raising=False)
    with pytest.raises(MekoError):
        MekoClient("")


def test_without_a_promotion_week_three_reports_a_stop_not_a_freeze():
    """Night review, 28-nov: in the simulator a judge may skip Promote. Weller's consortium team then stops the attack
    at the callback, after the ask, and the network chapter must not call that a freeze. Week 2's bank change is still
    blocked, six hours later than with the pattern approved: what the app says next to the approval (31 Dec)."""
    s = Story(LocalMeko)
    while s.next_chapter:
        s.advance()                                                  # nobody promotes the pattern
    net = s.network()
    assert not net["consortium_froze"] and net["consortium"] > net["asked"]
    approved = Story(LocalMeko)
    while approved.next_chapter:
        approved.advance()
        if approved.done[-1][0].kind == "audit":
            approved.promote("V001")
    late, early = (x.lanes["learning2"].decisions["V002"]["at"] for x in (s, approved))
    assert (early, late) == (datetime(2026, 11, 24, 9, 5), datetime(2026, 11, 24, 15, 20))
    assert s.lanes["learning2"].lost() == approved.lanes["learning2"].lost() == 0


def test_week_three_runs_on_the_same_meko_when_recorded_and_replays_exactly(tmp_path):
    """B1: while recording (here on the simulator), Weller's consortium team uses the same store as Hallberg's, with
    its own patterns datapack and the shared one; the replay goes through week 3 call by call and ends the same way."""
    from payee_sentinel.context.replay import Recorder, Replayer

    def run(story):
        for ch in CHAPTERS:
            story.advance()
            if ch.key == "audit":
                story.promote("V001")
        return story

    recorder = Recorder(LocalMeko(), "simulator")
    story = run(Story(lambda: recorder))
    assert story.week3_on_meko and story.act["consortium"].store is recorder
    assert not isinstance(story.act["alone"].store, Recorder)                 # the comparison stays apart
    made = {e["key"] for e in recorder.entries if e["method"] == "ensure_datapack"}
    assert {"consortium", "weller-patterns", "sentinel-signals"} <= made
    net = story.network()
    assert net["consortium"] == datetime(2026, 11, 30, 13, 20) < net["asked"] == datetime(2026, 12, 1, 10, 5)
    path = recorder.save(tmp_path / "run.json", story.run_id, **story.recording_flags())
    replay = Replayer(path)
    again = run(Story(lambda: replay, run_id=replay.run_id))
    assert again.week3_on_meko and replay.pos == len(replay.entries)
    assert again.network() == net and again.summary() == story.summary()
    at = replay.pos
    gone = again.revoke("Hallberg Components GmbH", "Nordwind Logistik GmbH", "a test")
    assert gone and replay.pos == at                     # applied to what Meko returned: no unrecorded calls
    assert any("taken back" in by for row in again.network()["rows"] for by in row["by"])


def test_week_three_on_two_accounts_hallberg_hosts_the_consortium_and_weller_reads_it_with_its_own_key():
    """Two (simulated) Meko accounts: the consortium's datapack is Hallberg's, shared with Weller's account by
    invitation. Weller reaches it by its id with its own store, never Hallberg's other datapacks; what a person approved
    at Hallberg joins Weller's own collective memory, and the confirmed scam emails join what its inbox agent recalls,
    masked. Weller on its own has judged only legitimate changes, so its inbox agent recalls no scam."""
    s = Story(LocalMeko)
    for ch in CHAPTERS:
        s.advance()
        if ch.key == "audit":
            s.promote("V001")
    hallberg, joined, alone = s.lanes["learning2"].store, s.act["consortium"], s.act["alone"]
    weller = joined.store
    assert weller is not hallberg and joined.consortium_dp == hallberg.datapacks["consortium"]
    assert "consortium" not in weller.datapacks and weller.shared[joined.consortium_dp][1] == "contributor"
    for name in ("sentinel-signals", "sentinel-patterns", "sentinel-audit"):     # out of Weller's reach
        with pytest.raises(KeyError):
            weller.memory_search(hallberg.datapacks[name], "c", "auditor", "risk signals Nordwind")
    approved = weller.collective(weller.datapacks["sentinel-patterns"], "c", "inbox")
    assert [h.text.split(",")[0] for h in approved] == [
        "Attack pattern approved at Hallberg Components GmbH after the Nordwind Logistik GmbH case"]
    kept = [m for m in weller.memories.values() if m["metadata"].get("kind") == "case_email"]
    assert sorted((m["metadata"]["label"], m["metadata"]["vendor"], m["metadata"].get("company")) for m in kept) == [
        ("legitimate", "Lerche Hydraulik GmbH", None), ("legitimate", "Ulme Zerspanung GmbH", None),
        ("scam", "Bergmann Verpackung GmbH", "Hallberg Components GmbH"),
        ("scam", "Nordwind Logistik GmbH", "Hallberg Components GmbH")]
    assert not [m for m in kept if CREW["V001"]["iban"] in m["text"] or CREW["V002"]["iban"] in m["text"]]
    assert not [w for w in alone.mem.written if w.type == "memory.like_confirmed_scam"]
    week2 = [w for w in s.lanes["learning2"].mem.written if w.type == "memory.like_confirmed_scam"]
    assert [(w.vendor_id, "Nordwind Logistik GmbH case" in w.detail) for w in week2] == [("V002", True)]


def test_on_two_accounts_a_member_lists_only_its_own_memories_and_reads_what_the_host_promoted():
    """Real Meko (checked on 2026-12-09, as its tools document): in a datapack shared between accounts,
    `memory_search` and the datapack's listing give a member (contributor) only what its own account wrote, a member
    may not promote, and the owner may promote any member's memory, which every member then reads. So Hallberg's
    account, the consortium's host, promotes every record a member shares, Weller reads the promoted memories, where
    each entry carries its fields at the end of its text, and week 3 still freezes the crew's request before they ask."""
    from payee_sentinel.story import BUYER, BUYER2
    s = Story(LocalMeko)
    for ch in CHAPTERS:
        s.advance()
        if ch.key == "audit":
            s.promote("V001")
    joined = s.act["consortium"]
    dp, weller, hallberg = joined.consortium_dp, joined.store, s.lanes["learning2"].store
    assert s.promoted_sharing and s.recording_flags()["promoted_sharing"]
    assert weller.memory_search(dp, "c", "auditor", "confirmed attacker bank account device phone shared", 100) == []
    assert weller.memory_list(dp, "c", "auditor") == []          # everything shared was promoted: none left to list
    shared = weller.promoted_list(dp, "c", "auditor")
    assert {BUYER, BUYER2} <= {h.text.split(" shared by ")[-1].split(" as ")[0] for h in shared
                                if h.text.startswith("Confirmed attacker")}
    assert all("\nfields: {" in h.text and h.source == "collective" for h in shared)
    net = s.network()
    assert net["valid"] == len(shared) == 12 and not net["rejected"]
    assert net["consortium_froze"] and net["consortium"] < net["asked"]
    mine = weller.memory_add(dp, "c", "auditor", "a member's own note")
    assert [h.text for h in weller.memory_list(dp, "c", "auditor")] == ["a member's own note"]
    assert len(hallberg.memory_list(dp, "c", "auditor")) == 1      # the owner lists every member's memories
    with pytest.raises(PermissionError):                         # a member may not promote, not even its own
        weller.promote(dp, mine)
    assert hallberg.promote(dp, mine) == mine                    # the owner may promote any member's memory


def test_meko_client_reads_every_page_of_the_collective_memory_without_the_window():
    """The agents read the approved patterns with `collective`. Meko local's `memory_get_all` answers the first 20
    whatever page is asked for. Without the 20-memory window (round 13's check), when Meko says there are more, the
    client reads them all from the REST listing, page by page."""
    rows = [{"id": f"p{i}", "data": f"Signal types: [a{i}, b{i}]", "promoted_to_kb_at": "2026-12-13"} for i in range(130)]
    asked = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.path.endswith("/promoted-memories"):
            page, size = int(request.url.params["page"]), int(request.url.params["page_size"])
            asked.append(("rest", page, size))
            return httpx.Response(200, json={"data": {"promoted_memories": rows[(page - 1) * size:page * size],
                                                      "total": 130, "page": page, "page_size": size, "total_pages": 2}})
        body = json.loads(request.content)
        if body.get("method") == "initialize":
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {}})
        if "id" not in body:
            return httpx.Response(202)
        args = body["params"]["arguments"]
        assert body["params"]["name"] == "memory_get_all" and args["promoted"] is True
        asked.append(("mcp", args["page"], args["page_size"]))
        payload = {"promoted_memories": rows[:20], "total": 130, "page": 1, "page_size": 20, "total_pages": 7}
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {
            "content": [{"type": "text", "text": json.dumps(payload)}]}})

    client = MekoClient("mko_tkn_test", transport=httpx.MockTransport(handler), collective_window=None)
    hits = client.collective("dp", "c1", "payments")
    assert asked == [("mcp", 1, 100), ("rest", 1, 100), ("rest", 2, 100)]
    assert len(hits) == 130 and len({h.id for h in hits}) == 130 and hits[-1].text == "Signal types: [a129, b129]"
    assert [c.tool for c in client.calls] == ["memory_get_all"] and client.calls[0].found == 130


def test_meko_client_reads_the_newest_20_by_default_as_the_simulator_does():
    """By default the agents see the first page of the collective memory, the newest 20, as on the offline simulator
    (`LocalMeko.collective`, the 20-memory window of round 3): one MCP call, no page asked for, no REST listing."""
    rows = [{"id": f"p{i}", "data": f"Signal types: [a{i}]"} for i in range(30)]
    asked = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            asked.append("rest")
            return httpx.Response(500)
        body = json.loads(request.content)
        if body.get("method") == "initialize":
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {}})
        if "id" not in body:
            return httpx.Response(202)
        asked.append(("mcp", sorted(body["params"]["arguments"])))
        payload = {"promoted_memories": rows, "total": 30, "page": 1, "page_size": 30, "total_pages": 1}
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {
            "content": [{"type": "text", "text": json.dumps(payload)}]}})

    client = MekoClient("mko_tkn_test", transport=httpx.MockTransport(handler))
    assert [h.id for h in client.collective("dp", "c1", "payments")] == [f"p{i}" for i in range(20)]
    assert asked == [("mcp", ["agent_id", "conversation_id", "datapack_id", "promoted"])]
    assert client.calls[-1].found == 20


def test_meko_client_keeps_the_first_page_where_the_rest_listing_is_missing():
    """The REST listing was checked on Meko local only: where it answers 404, `collective` keeps what MCP gave."""
    rows = [{"id": f"p{i}", "data": f"Signal types: [a{i}]"} for i in range(20)]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.path.endswith("/promoted-memories"):
            return httpx.Response(404, json={"detail": "not found"})
        body = json.loads(request.content)
        if body.get("method") == "initialize":
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {}})
        if "id" not in body:
            return httpx.Response(202)
        payload = {"promoted_memories": rows, "total": 25, "page": 1, "page_size": 20, "total_pages": 2}
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {
            "content": [{"type": "text", "text": json.dumps(payload)}]}})

    client = MekoClient("mko_tkn_test", transport=httpx.MockTransport(handler), collective_window=None)
    assert [h.id for h in client.collective("dp", "c1", "payments")] == [f"p{i}" for i in range(20)]


def test_meko_client_lists_every_page_of_promoted_memories():
    """`memory_get_all(promoted=True)` answers one page at a time (at most 100 rows); the client reads them all and
    keeps who promoted each memory out of what it returns."""
    pages = {1: [{"id": f"p{i}", "data": f"record {i}", "agent_id": "auditor", "promoted_to_kb_at": "2026-12-09",
                  "promoted_by_email": "someone@example.com", "promoted_by_name": "Someone"} for i in range(100)],
             2: [{"id": "p100", "data": "record 100", "promoted_to_kb_at": "2026-12-09"}]}
    asked = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if body.get("method") == "initialize":
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {}})
        if "id" not in body:
            return httpx.Response(202)
        args = body["params"]["arguments"]
        assert body["params"]["name"] == "memory_get_all" and args["promoted"] is True
        asked.append((args["page"], args["page_size"]))
        payload = {"promoted_memories": pages[args["page"]], "total": "101", "page": str(args["page"]),
                   "page_size": "100", "total_pages": "2"}
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {
            "content": [{"type": "text", "text": json.dumps(payload)}]}})

    client = MekoClient("mko_tkn_test", transport=httpx.MockTransport(handler))
    hits = client.promoted_list("dp", "c1")
    assert asked == [(1, 100), (2, 100)] and len(hits) == 101 and hits[-1].text == "record 100"
    assert "someone" not in json.dumps([h.metadata for h in hits]).lower()
    assert [c.tool for c in client.calls] == ["memory_get_all"] and client.calls[0].found == 101


def test_week_three_on_two_accounts_is_recorded_on_one_tape_and_replays_exactly(tmp_path):
    """While recording two accounts, each call is marked with its account; the replay hands each account's calls to
    its own store, in the recorded order, and ends the same way."""
    from payee_sentinel.context.replay import Recorder, Replayer

    def run(story):
        for ch in CHAPTERS:
            story.advance()
            if ch.key == "audit":
                story.promote("V001")
        return story

    recorder = Recorder(LocalMeko(), "simulator")
    story = run(Story(lambda: recorder, make_member_store=lambda: recorder.member(LocalMeko(), "weller")))
    assert story.two_accounts and story.week3_on_meko and story.recording_flags()["two_accounts"]
    made = {(e.get("account", ""), e["key"]) for e in recorder.entries if e["method"] == "ensure_datapack"}
    assert ("", "consortium") in made and ("weller", "consortium") not in made    # Weller uses the shared id
    assert ("weller", "sentinel-patterns") in made and ("", "weller-patterns") not in made
    path = recorder.save(tmp_path / "run.json", story.run_id, **story.recording_flags())
    replay = Replayer(path)
    again = run(Story(lambda: replay, run_id=replay.run_id))
    assert again.two_accounts and replay.pos == len(replay.entries)
    assert again.network() == story.network() and again.summary() == story.summary()
    assert len(again.act["consortium"].store.calls) == len(story.act["consortium"].store.calls)
    at = replay.pos
    assert again.revoke("Hallberg Components GmbH", "Nordwind Logistik GmbH", "a test") and replay.pos == at
    other = Replayer(path)
    with pytest.raises(ReplayMismatch):                  # Weller's calls handed to a store marked as another account
        run(Story(lambda: other, run_id=other.run_id, make_member_store=lambda: other.member("hallberg")))



def test_the_inbox_recalls_a_confirmed_scam_only_when_recall_is_on():
    """Round 6's signal: a bank-change email that reads like a confirmed scam adds `memory.like_confirmed_scam` (3).
    Off by default, so rounds 1-5 run as registered; the offline simulator matches by shared words, real Meko by
    meaning (rounds 6-7)."""
    from payee_sentinel.agents import InboxAgent
    at = datetime(2026, 11, 24, 9, 5)
    scam = ("Updated bank details. Dear Accounts Payable team, we have updated our bank details in your supplier "
            "portal. Please pay all open invoices to the new account before Friday's payment run.")
    email = lambda vid: Event(f"{vid}-M9", at, "inbox", "email", vid, dict(  # noqa: E731
        sender=VENDORS[vid].email, reply_to=None, subject="Updated bank details",
        body="We have updated our bank details in your supplier portal: please pay all open invoices to the new "
             "account before Friday's payment run."))
    for recall, expected in ((False, set()), (True, {"memory.like_confirmed_scam"})):
        mem = Memory(LocalMeko(), "learning2", VENDORS, recall=recall)
        mem.remember_case("V001", at - timedelta(days=7), "scam", scam)
        found = {s.type for s in InboxAgent(mem).on_event(email("V002"))} & {"memory.like_confirmed_scam"}
        assert found == expected
    mem = Memory(LocalMeko(), "learning2", VENDORS, recall=True)     # the nearest case was legitimate: no signal
    mem.remember_case("V001", at - timedelta(days=7), "legitimate", scam)
    assert "memory.like_confirmed_scam" not in {s.type for s in InboxAgent(mem).on_event(email("V002"))}


def test_week_two_is_in_german_since_10_dec_and_older_recordings_replay_it_in_english():
    """The crew adapts after week 1's block and writes week 2's request in German (since 10-dec), the trick rounds 6-7
    measured. The Meko team still freezes Bergmann the moment the email arrives, by the pattern a person approved after
    week 1, and nothing reaches the attackers. A run recorded before replays week 2 in English, call for call."""
    from payee_sentinel.context.replay import RECORDINGS
    from payee_sentinel.story import CHAPTERS_BEFORE_10DEC
    s = Story(LocalMeko)
    assert s.german_week2 and s.recording_flags()["german_week2"] and s.chapters is CHAPTERS
    tue2 = next(ch for ch in s.chapters if ch.key == "tue2")
    email, request = (next(e for e in tue2.events if e.kind == k) for k in ("email", "bank_change_request"))
    assert email.data["subject"] == "Neue Bankverbindung" and request.data["country"] == "XB"   # no country named
    assert "in German now" in tue2.story and "in German again" in next(c for c in CHAPTERS if c.key == "mon3").story
    for ch in CHAPTERS:
        s.advance()
        if ch.key == "audit":
            s.promote("V001")
    frozen = [d for d in s.lanes["learning2"].log if d["vendor_id"] == "V002" and d["outcome"] == "freeze"]
    assert frozen and frozen[0]["at"] == email.ts
    assert s.summary()["learning2"]["lost"] == 0 and s.summary()["siloed"]["lost"] == 85250
    old = Replayer(RECORDINGS / "real-meko-2026-12-09-ebfa0e50.json")
    assert not old.german_week2
    replay = Story(lambda: old, run_id=old.run_id)
    assert replay.chapters is CHAPTERS_BEFORE_10DEC and not replay.recording_flags()["german_week2"]
    assert next(e for ch in replay.chapters if ch.key == "tue2" for e in ch.events
                if e.kind == "email").data["subject"] == "Updated bank details"


def test_the_auditor_runs_meko_self_learning_after_every_confirmed_case_since_10_dec():
    """Weeks 1, 2 and 3: after each confirmed case the auditor adds the case file and Meko replays the agent's weak
    question, in Hallberg's datapacks for Nordwind and Bergmann and in Weller's own for Brenner. A run recorded before
    replays only week 1's loop."""
    from payee_sentinel.context.replay import RECORDINGS
    s = Story(LocalMeko)
    assert s.weekly_learning and s.recording_flags()["weekly_learning"]
    for ch in CHAPTERS:
        s.advance()
        if ch.key == "audit":
            s.promote("V001")
    hallberg, weller = s.lanes["learning2"].learning, s.act["consortium"].learning
    assert sorted(hallberg) == ["V001", "V002"] and sorted(weller) == ["V101"]
    for case in (hallberg["V001"], hallberg["V002"], weller["V101"]):
        assert case["before"]["band"] != "high" and case["after"]["band"] == "high" and case["outcome"] == "improved"
    lines = {ch.key: out for ch, out in s.done}
    assert "Bergmann Verpackung GmbH" in " ".join(lines["summary"]["learning2"].learning)
    assert "Brenner Stahlbau GmbH" in " ".join(lines["network"]["consortium"].learning)
    old = Replayer(RECORDINGS / "real-meko-2026-12-09-ebfa0e50.json")
    assert not old.weekly_learning and not Story(lambda: old, run_id=old.run_id).weekly_learning


def test_looking_back_finds_what_the_crew_did_before_and_weller_finds_it_by_fingerprint():
    """Since 10-dec. Before the story the week-1 crew signed in, from its own laptop, to Bertoli's portal account at
    Hallberg and, during week 1, to Lerche's at Weller, and left. Once Nordwind is confirmed, Hallberg's auditor looks
    six weeks back in Meko for the case's account, device and phone and finds Bertoli; when Weller joins the
    consortium it fingerprints what its own agents logged and finds Lerche, never seeing Hallberg's values. The
    analyst freezes both; nothing else in the story moves, and in silos nobody looks back. A run recorded before
    replays without the history or the look-back."""
    from payee_sentinel.context.replay import RECORDINGS
    from payee_sentinel.story import VENDORS2_LOOK_BACK
    s = Story(LocalMeko)
    assert s.looks_back and s.recording_flags()["looks_back"]
    for ch in CHAPTERS:
        s.advance()
        if ch.key == "audit":
            s.promote("V001")
    hallberg, weller, silo = s.lanes["learning2"], s.act["consortium"], s.lanes["siloed"]
    found = {ch.key: out for ch, out in s.done}
    assert any("**Found at Bertoli Imballaggi S.r.l.:**" in line and "12 days before the attack" in line
               for line in found["audit"]["learning2"].lookback)
    assert not found["audit"]["siloed"].lookback
    lerche = [line for line in found["mon3"]["consortium"].lookback if "**Found at Lerche Hydraulik GmbH:**" in line]
    assert lerche and "fp-" in lerche[0] and CREW["V001"]["device"] in lerche[0]   # Weller's own log, matched by fp
    frozen = lambda lane: [(d["vendor_id"], d["agent"]) for d in lane.log  # noqa: E731
                           if d["what"] == "bank details frozen after looking back"]
    assert frozen(hallberg) == [("V004", "auditor")] and frozen(weller) == [("V102", "auditor")] and not frozen(silo)
    assert hallberg.mem.frozen("V004") and "V004" not in hallberg.confirmed   # frozen by the analyst, not a new case
    assert s.summary()["learning2"]["lost"] == 0 and s.summary()["siloed"]["lost"] == 85250
    net = s.network()
    assert (net["asked"] - net["consortium"]).total_seconds() / 3600 == 20.75             # still 21 hours early
    assert "V102" in weller.vendors and "V102" in VENDORS2_LOOK_BACK
    old = Replayer(RECORDINGS / "real-meko-2026-12-09-ebfa0e50.json")
    assert not old.looks_back and not Story(lambda: old, run_id=old.run_id).looks_back

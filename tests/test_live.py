"""«Try to fool it», live (`payee_sentinel/live.py`): Meko's verdict on the visitor's own email from one
`context_search` on Meko Cloud among the 16 confirmed cases, with its brakes. Nothing here reaches Meko: a made-up
account, or the demo's own client over a made-up transport."""
from datetime import datetime, timedelta, timezone
import json
from types import SimpleNamespace

import httpx
import pytest

from payee_sentinel import live, own_email, play

KEY = {"MEKO_PLAY_KEY": "mko_tkn_test"}
NOW = datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc)
STOPPED = "Meko Cloud asked the demo to stop for today"
BUSY = "Meko Cloud asked the demo to wait a few minutes"
MISSING = "the 16 confirmed cases were not all found on Meko Cloud"
TEXT = own_email.prepare("Our phones", "Our lines are down this week, please confirm the new account by email.").text
OURS = [own_email.prepare(*mail, turn=turn).text for mail, turn in zip(own_email.OURS, (0, 0, 1))]     # the demo's own


def _texts(n: int) -> list[str]:
    return [f"{TEXT} Copy {i}." for i in range(n)]


class Fake:
    """A made-up Meko Cloud account with the 16 confirmed cases in `meko_default_datapack`: `search` answers `hits`
    (case, score) or raises `fails`; `daily` is what Meko's metrics show; `left`: a visitor's memories still there."""

    def __init__(self, key, hits=(("S6", 0.72), ("L2", 0.64)), quality="mid", daily=(), missing=(), fails=None,
                 datapack="dp-1", left=()):
        self.key, self.hits, self.quality, self.daily = key, list(hits), quality, list(daily)
        self.missing, self.fails, self.dp = set(missing), fails, datapack
        self.asked, self.searched, self.stored, self.forgotten = [], [], {i: "…" for i in left}, []

    keeps = False                      # whether Meko fails to delete

    def datapack(self, name):
        self.asked.append("datapack")
        assert name == "meko_default_datapack"
        return self.dp

    def metrics(self, datapack_id):
        self.asked.append("metrics")
        return {"daily_activity": self.daily}

    def memories(self, datapack_id):
        self.asked.append("memories")
        return ([{"id": mid, "data": text, "agent_id": live.VISITOR} for mid, text in self.stored.items()]
                + [{"id": f"m-{case}", "data": c["text"], "agent_id": "auditor"}
                   for case, c in own_email.cases().items() if case not in self.missing])

    def conversation(self, datapack_id):
        self.asked.append("conversation")
        return "conv-1"

    def search(self, datapack_id, conversation_id, text):
        self.asked.append("search")
        if self.fails is not None:
            raise self.fails
        self.searched.append(text)
        return ([(mid, 0.9, {}) for mid in self.stored]
                + [(f"m-{case}", score, {}) for case, score in self.hits], self.quality)

    def remember(self, datapack_id, text):
        self.asked.append("remember")
        if self.fails is not None:
            raise self.fails
        self.stored[f"v-{self.asked.count('remember') - 1}"] = text
        return list(self.stored)[-1]

    def forget(self, datapack_id, memory_id):
        self.forgotten.append(memory_id)
        if self.keeps:
            raise RuntimeError("no")
        self.stored.pop(memory_id, None)


@pytest.fixture
def cloud(monkeypatch):
    """`live` from scratch, making `Fake` accounts (`cloud.kw` sets the next ones; `cloud.made` lists them)."""
    live.reset()
    made, kw = [], {}

    def factory(key):
        made.append(Fake(key, **kw))
        return made[-1]
    monkeypatch.setattr(live, "FACTORY", factory)
    monkeypatch.setattr(live, "_later", lambda: None)             # no timer left running after a test
    yield SimpleNamespace(made=made, kw=kw)
    live.reset()


def test_without_its_own_key_or_after_the_end_it_asks_nothing(cloud):
    """Only `MEKO_PLAY_KEY` turns it on: the key of the sidebar's «Real Meko, live» does not."""
    for env in ({}, {"MEKO_PLAY_KEY": "not-a-meko-key"}, {"MEKO_API_KEY": "mko_tkn_test"}):
        assert not live.available(NOW, env)
        assert live.ask(TEXT, {}, now=NOW, environ=env) == live.Answer(note="live searches are off")
    assert not live.available(live.END, KEY) and live.available(live.END - timedelta(seconds=1), KEY)
    until = dict(KEY, MEKO_PLAY_UNTIL="2027-01-02")
    assert live.available(datetime(2027, 1, 1, tzinfo=timezone.utc), until)
    assert live.ask(TEXT, {}, now=datetime(2027, 1, 2, tzinfo=timezone.utc), environ=until).verdict is None
    assert live.end(dict(MEKO_PLAY_UNTIL="soon")) == live.END and cloud.made == []


def test_a_search_ranks_the_confirmed_cases_and_the_nearest_decides(cloud):
    cloud.kw.update(hits=[("L1", 0.81), ("S6", 0.8), ("L1", 0.79)], quality="low")
    visit = {}
    got = live.ask(TEXT, visit, now=NOW, environ=KEY)
    assert got.verdict == dict(ranked=[["L1", 0.81], ["S6", 0.8]], top="L1", flagged=False, quality="low")
    assert got.at == NOW and got.note == "" and got.left == live.DAILY - 1 and visit == {"live": 1}
    assert cloud.made[0].searched == [TEXT]
    assert cloud.made[0].asked == ["datapack", "metrics", "memories", "conversation", "search"]     # nothing written


def test_the_confirmed_cases_are_the_ones_round_20_searched():
    kept = json.loads((own_email.ROOT / "data" / "round20" / "results.json").read_text(encoding="utf-8"))
    assert {k: (c["label"], c["text"]) for k, c in own_email.cases().items()} == {
        k: (c["label"], c["text"]) for k, c in kept["cases"].items()}
    lowest = min(v["meko"]["ranked"][0][1] for v in play.round20()[2].values())
    assert int(lowest * 100) / 100 == live.LOWEST
    hits = [("x", 0.9, {}), ("m", 0.8, {}), ("y", 0.7, {"case": "S2"})]
    assert live.ranked(hits, {"m": "S1"}) == [("S1", 0.8), ("S2", 0.7)]


def test_the_same_email_again_costs_no_search_and_its_text_is_not_kept(cloud):
    first = live.ask(TEXT, {}, now=NOW, environ=KEY)
    visit = {}
    assert live.ask(TEXT, visit, now=NOW + timedelta(hours=3), environ=KEY) is first and visit == {}
    assert cloud.made[0].asked.count("search") == 1
    assert "lines are down" not in repr(live._STATE)
    live._STATE.kept.update({str(i): first for i in range(live.KEPT)})
    live.ask(TEXT + " More.", {}, now=NOW, environ=KEY)
    assert len(live._STATE.kept) == live.KEPT


def test_the_day_and_the_budget_are_read_from_mekos_metrics(cloud):
    today = {"date": "2026-12-29", "hybrid": live.DAILY - 1}
    cloud.kw.update(daily=[today, {"date": "2026-12-01", "hybrid": 200}])          # before `SINCE`: not the game's
    assert live.closed(NOW) == ""
    assert live.ask(TEXT, {}, now=NOW, environ=KEY).left == 0
    today["hybrid"] = live.DAILY
    got = live.ask(TEXT + " Again.", {}, now=NOW, environ=KEY)
    assert got.verdict is None and got.note == live.USED_TODAY == live.closed(NOW)
    assert live.closed(NOW + timedelta(days=1)) == ""
    live.reset()
    cloud.kw.update(daily=[{"date": "2027-01-02", "hybrid": 150}, {"date": "2027-01-03", "hybrid": 50}])
    later = datetime(2027, 1, 5, tzinfo=timezone.utc)
    assert live.ask(TEXT, {}, now=later, environ=KEY).note == live.USED_UP == live.closed(later)
    live.reset()
    assert live.ask(TEXT, {}, now=later, environ=dict(KEY, MEKO_PLAY_BUDGET="1500")).verdict


def test_its_own_searches_count_while_the_metrics_lag(cloud):
    env = dict(KEY, MEKO_PLAY_DAILY="3")
    lefts = [live.ask(t, {}, now=NOW, environ=env).left for t in _texts(4)]
    assert lefts == [2, 1, 0, None] and cloud.made[0].asked.count("search") == 3


def test_one_visitor_cannot_use_up_the_day(cloud):
    visit = {}
    notes = [live.ask(t, visit, now=NOW, environ=KEY).note for t in _texts(live.PER_VISIT + 1)]
    assert notes == [""] * live.PER_VISIT + [f"this visit has made its {live.PER_VISIT} live searches"]
    more = [live.ask(t + " New visit.", {}, now=NOW, environ=KEY).note
            for t in _texts(live.HOURLY - live.PER_VISIT + 1)]
    assert more == [""] * (live.HOURLY - live.PER_VISIT) + [live.USED_HOUR] and live.closed(NOW) == live.USED_HOUR
    later = NOW + timedelta(hours=1)
    assert live.closed(later) == "" and live.ask(TEXT, {}, now=later, environ=KEY).verdict


@pytest.mark.parametrize("error, note, until", [
    (live.Stop("402"), STOPPED, datetime(2026, 12, 30, tzinfo=timezone.utc)),
    (live.Busy("429"), BUSY, NOW + live.PAUSE)])
def test_a_stop_lasts_until_tomorrow_and_a_429_five_minutes(cloud, error, note, until):
    cloud.kw.update(fails=error)
    visit = {}
    assert live.ask(TEXT, visit, now=NOW, environ=KEY) == live.Answer(note=note) and visit == {}
    assert live.ask(TEXT, {}, now=until - timedelta(seconds=1), environ=KEY).note == note == live.closed(NOW)
    assert cloud.made[0].asked.count("search") == 1
    cloud.made[0].fails = None
    assert live.closed(until) == "" and live.ask(TEXT, {}, now=until, environ=KEY).verdict and len(cloud.made) == 1


def test_a_search_with_none_of_the_cases_or_a_case_missing_is_a_fault_and_not_a_verdict(cloud):
    cloud.kw.update(hits=[])
    got = live.ask(TEXT, {}, now=NOW, environ=KEY)
    assert got.verdict is None and got.note == "Meko Cloud's search found none of the 16 confirmed cases"
    assert live._STATE.stop_until == NOW + live.PAUSE and not live._STATE.kept
    live.reset()
    cloud.kw.update(hits=[("S6", 0.7)], missing=["L8"])
    assert live.ask(TEXT, {}, now=NOW, environ=KEY).note == MISSING
    assert "search" not in cloud.made[-1].asked


def test_any_other_failure_tries_once_more_with_a_new_client_then_pauses(cloud):
    assert live.ask(TEXT, {}, now=NOW, environ=KEY).verdict
    cloud.made[0].fails = RuntimeError("session closed")
    assert live.ask(TEXT + " Again.", {}, now=NOW, environ=KEY).verdict and len(cloud.made) == 2
    cloud.made[1].fails = RuntimeError("session closed")
    cloud.kw.update(fails=RuntimeError("down"))
    got = live.ask(TEXT + " Once more.", {}, now=NOW, environ=KEY)
    assert got.note == "Meko Cloud did not answer" and len(cloud.made) == 3
    assert live._STATE.stop_until == NOW + live.PAUSE


def test_a_call_that_timed_out_is_not_made_twice(cloud):
    assert live.ask(TEXT, {}, now=NOW, environ=KEY).verdict                   # a client kept from before
    cloud.made[0].fails = httpx.ReadTimeout("20 s")
    assert live.ask(TEXT + " Again.", {}, now=NOW, environ=KEY).note == "Meko Cloud did not answer"
    assert len(cloud.made) == 1 and cloud.made[0].asked.count("search") == 2 and live.closed(NOW)


def test_without_a_live_answer_our_own_emails_have_the_recorded_one_and_no_other_email_has(cloud):
    cloud.kw.update(fails=live.Stop("402"))
    visit = {}
    got = live.ask(OURS[0], visit, now=NOW, environ=KEY)
    assert (got.recorded, got.note, got.left, got.verdict["top"]) == (True, STOPPED, None, "S3")
    assert got.at >= live.recorded_on() and "live" not in visit
    assert live.ask(TEXT, visit, now=NOW, environ=KEY) == live.Answer(note=STOPPED)
    assert not live.ask(OURS[2], visit, now=NOW, environ=KEY).verdict         # the retelling, only after what it retells
    assert live.ask(OURS[1], visit, now=NOW, environ=KEY).verdict["flagged"] is False
    assert live.remember(TEXT, {}, now=NOW, environ=KEY) == STOPPED           # a visitor's own email is not said to be stored
    assert live.remember(OURS[1], visit, now=NOW, environ=KEY) == "" and live.as_recorded(visit) == datetime.fromisoformat(
        live._recording()[OURS[1]]["at"])
    assert live.yours(visit) == {"Y1": OURS[1]} and live.ask(OURS[2], visit, now=NOW, environ=KEY).verdict["top"] == "Y1"
    # then an email of the visitor's own: Meko never got ours, so the visit no longer counts on it
    assert not live.ask(TEXT, visit, now=NOW, environ=KEY).verdict
    assert live.yours(visit) == {} and live.as_recorded(visit) is None


def test_with_the_days_searches_used_up_meko_still_stores_the_email_and_the_retelling_is_the_recorded_one(cloud):
    cloud.kw.update(daily=[dict(date="2026-12-29", hybrid=live.DAILY)])
    visit = {}
    assert live.ask(OURS[1], visit, now=NOW, environ=KEY).recorded and live.closed(NOW) == live.USED_TODAY
    assert live.remember(OURS[1], visit, now=NOW, environ=KEY) == "" and list(cloud.made[0].stored.values()) == [OURS[1]]
    got = live.ask(OURS[2], visit, now=NOW, environ=KEY)
    assert (got.recorded, got.note, got.verdict["top"]) == (True, live.USED_TODAY, "Y1") and live.as_recorded(visit) is None


def test_one_live_search_at_a_time(cloud, monkeypatch):
    monkeypatch.setattr(live, "WAIT", 0.01)
    with live._LOCK:
        assert live.ask(TEXT, {}, now=NOW, environ=KEY).note == "another visitor's search was still running"
        assert live.ask(OURS[0], {}, now=NOW, environ=KEY).recorded


# ---------- the demo's own client (`live.MekoCloud`) over a made-up transport ----------
class Seen(list):
    """The requests made, and the memory tools called with their arguments (`tools`)."""


def _transport(search=None, rest=200, metrics=200, left=()):
    """Meko Cloud made up over HTTP: the account's datapacks (one shared with it, one its own), the datapack's metrics
    and memories, the MCP handshake, a conversation and the `context_search`, answered by `search` (a result, a
    response, or a tool's own error). `left`: the ids of a visitor's memories still there."""
    seen, tools = Seen(), []
    seen.tools, seen.opened = tools, []

    def handler(request):
        path = request.url.path
        seen.append(f"{request.method} {path}")
        if request.method == "GET":
            if path.endswith("/metrics"):
                if metrics != 200:
                    return httpx.Response(metrics, text="No")
                return httpx.Response(200, json={"data": {"daily_activity": [{"date": "2026-12-29", "hybrid": 3}]}})
            if rest != 200:
                return httpx.Response(rest, text="Payment Required" if rest == 402 else "No")
            if path.endswith("/datapacks"):
                return httpx.Response(200, json={"data": {"items": [
                    dict(datapack_name="meko_default_datapack", datapack_id="dp-shared", grant="viewer"),
                    dict(datapack_name="meko_default_datapack", datapack_id="dp-own", grant="owner")]}})
            assert path.endswith("/memories") and request.url.params["datapack_id"] == "dp-own"
            return httpx.Response(200, json={"data": {"items": [
                *(dict(id=i, data="Subject: …", agent_id="visitor") for i in left),
                *(dict(id=f"mem-{case}", data=c["text"], agent_id="auditor")
                  for case, c in own_email.cases().items())]}})
        body = json.loads(request.content or b"{}")
        if body.get("method") == "initialize":
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {}})
        if body.get("method") == "notifications/initialized":
            return httpx.Response(202)
        name, args = body["params"]["name"], body["params"]["arguments"]
        if name == "conversation_create":
            seen.opened.append(args["agent_id"])
            out = {"conversation_id": "conv-7"}
        elif name.startswith("memory_"):
            tools.append((name, args))
            out = {"results": [{"id": "mem-visitor"}]} if name == "memory_add" else {"message": "Memory deleted"}
        else:
            out = search or {"results": {"memory": [dict(id="mem-S6", score=0.73, memory="…"),
                                                    dict(id="mem-L2", score=0.64, memory="…")]},
                             "match_quality": "mid"}
            if isinstance(out, httpx.Response):
                return out
            if isinstance(out, str):
                return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {
                    "isError": True, "content": [{"type": "text", "text": out}]}})
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"],
                                         "result": {"content": [{"type": "text", "text": json.dumps(out)}]}})
    return httpx.MockTransport(handler), seen


def _real(monkeypatch, **kw):
    transport, seen = _transport(**kw)
    monkeypatch.setattr(live, "FACTORY", lambda key: live.MekoCloud(key, transport=transport))
    return seen


def test_the_real_client_finds_the_cases_in_its_own_datapack_and_keeps_no_log(cloud, monkeypatch):
    seen = _real(monkeypatch)
    v = live.ask(TEXT, {}, now=NOW, environ=KEY)
    assert v.verdict == dict(ranked=[["S6", 0.73], ["L2", 0.64]], top="S6", flagged=True, quality="mid")
    assert v.at == NOW and v.left == live.DAILY - 3 - 1            # the metrics show 3 searches today
    assert [s.rsplit("/", 1)[-1] for s in seen if s.startswith("GET")] == ["datapacks", "metrics", "memories"]
    assert sum(s.startswith("POST") for s in seen) == 4         # the MCP handshake, the conversation, the search
    client = live._STATE.cloud.client
    assert client.calls == [] and client.context_searches == []


@pytest.mark.parametrize("kw", [dict(search=httpx.Response(402, text="Payment Required")),
                                dict(search="Context search quota exceeded for this plan"),
                                dict(search=dict(error="free_tier_limit_reached", metric_name="context_searches",
                                                 detail="You have used the context searches of your plan.")),
                                dict(rest=402), dict(metrics=402)],
                         ids=["search-402", "search-quota", "search-quota-in-a-reply", "rest-402", "metrics-402"])
def test_the_real_client_turns_a_402_or_a_quota_error_into_a_stop(cloud, monkeypatch, kw):
    _real(monkeypatch, **kw)
    v = live.ask(TEXT, {}, now=NOW, environ=KEY)
    assert v.verdict is None and v.note == STOPPED
    assert live._STATE.stop_until == datetime(2026, 12, 30, tzinfo=timezone.utc)


@pytest.mark.parametrize("kw", [dict(search=httpx.Response(429, text="Too Many Requests")),
                                dict(search=dict(error="RATE_LIMITED", detail="Rate limit exceeded: 60 a minute")),
                                dict(rest=429), dict(metrics=429)],
                         ids=["search-429", "search-429-in-a-reply", "rest-429", "metrics-429"])
def test_the_real_client_turns_a_429_into_a_pause(cloud, monkeypatch, kw):
    _real(monkeypatch, **kw)
    v = live.ask(TEXT, {}, now=NOW, environ=KEY)
    assert v.verdict is None and v.note == BUSY and live._STATE.stop_until == NOW + live.PAUSE


@pytest.mark.parametrize("kw", [dict(search=httpx.Response(500, text="Internal Server Error")), dict(rest=500),
                                dict(search=dict(error="search_failed", detail="context deadline exceeded"))],
                         ids=["search-500", "rest-500", "search-late-in-a-reply"])
def test_the_real_client_lets_other_errors_through_and_the_game_pauses(cloud, monkeypatch, kw):
    _real(monkeypatch, **kw)            # the listing's error names its own «limit=100»: no quota for all that
    v = live.ask(TEXT, {}, now=NOW, environ=KEY)
    assert v.verdict is None and v.note == "Meko Cloud did not answer" and live._STATE.stop_until == NOW + live.PAUSE


def test_what_a_visitor_won_with_is_a_confirmed_case_for_that_visit_only(cloud):
    cloud.kw.update(hits=[("L1", 0.7), ("S6", 0.6)])
    visit, other = {}, {}
    assert not live.ask(TEXT, visit, now=NOW, environ=KEY).verdict["flagged"]
    assert live.remember(TEXT, visit, now=NOW, environ=KEY) == "" == live.remember(TEXT, visit, now=NOW, environ=KEY)
    fake = cloud.made[0]
    assert list(fake.stored.values()) == [TEXT] and live.yours(visit) == {"Y1": TEXT}
    got = live.ask(TEXT + " Again.", visit, now=NOW, environ=KEY).verdict
    assert (got["top"], got["flagged"], got["ranked"][:2]) == ("Y1", True, [["Y1", 0.9], ["L1", 0.7]])
    for text in (TEXT, TEXT + " Again."):                         # another visitor's searches leave it out
        assert live.ask(text, other, now=NOW, environ=KEY).verdict["top"] == "L1"
    assert live.ask(TEXT, visit, now=NOW, environ=KEY).verdict["top"] == "Y1"      # the kept answer was from before


def test_the_visitors_emails_are_deleted_after_an_hour_and_only_so_many_are_stored(cloud):
    visit = {}
    live.ask(TEXT, visit, now=NOW, environ=KEY)
    assert [live.remember(t, visit, now=NOW, environ=KEY) for t in _texts(3)] == [
        "", "", "no more emails fit in its memory in this visit"]
    live.ask(TEXT + " Later.", {}, now=NOW + live.KEEP - timedelta(seconds=1), environ=KEY)
    fake = cloud.made[0]
    assert fake.forgotten == [] and len(live.yours(visit)) == live.STORED_VISIT
    live.ask(TEXT + " An hour later.", {}, now=NOW + live.KEEP, environ=KEY)
    assert fake.forgotten == ["v-0", "v-1"] and not fake.stored and live.yours(visit) == {}
    live._STATE.stored_day = (NOW.date().isoformat(), live.STORED_DAILY)
    assert live.remember(TEXT, {}, now=NOW, environ=KEY) == "no more emails fit in its memory today"
    assert live.remember(TEXT, {}, now=NOW + timedelta(days=1), environ=KEY) == ""


def test_what_an_earlier_process_left_is_deleted_and_nothing_else(cloud, monkeypatch):
    cloud.kw["left"] = ("v-old", "v-older")
    monkeypatch.setattr(Fake, "keeps", True)
    assert live.ask(TEXT, {}, now=NOW, environ=KEY).verdict["top"] == "S6"        # Meko fails to: the visitor goes on
    assert [f.forgotten for f in cloud.made] == [["v-old"], ["v-old"]]            # with a new client too
    monkeypatch.setattr(Fake, "keeps", False)
    assert live.ask(TEXT + " Next.", {}, now=NOW, environ=KEY).verdict["top"] == "S6"
    assert cloud.made[1].forgotten == ["v-old", "v-old", "v-older"] and not live._STATE.stored
    assert not {i for f in cloud.made for i in f.forgotten} & set(live._STATE.ids)


def test_meko_closing_the_session_keeps_no_email_from_being_stored_or_deleted(cloud, monkeypatch):
    visit = {}
    live.ask(TEXT, visit, now=NOW, environ=KEY)
    cloud.made[0].fails = RuntimeError("Session not found")
    assert live.remember(TEXT, visit, now=NOW, environ=KEY) == "" and len(cloud.made) == 2
    live._STATE.stored = {m: datetime.now(timezone.utc) - live.KEEP for m in live._STATE.stored}
    cloud.made[1].keeps = True                                    # an hour later, that session is closed too
    live.tidy()
    assert cloud.made[2].forgotten == ["v-0"] and live._STATE.stored == {}
    monkeypatch.setattr(Fake, "keeps", True)                   # what cannot be deleted does not stay for ever
    live._STATE.stored = {"v-9": datetime.now(timezone.utc) - 2 * live.KEEP}
    live.tidy()
    assert live._STATE.stored == {}


@pytest.mark.parametrize("fails, note", [(live.Stop("402"), STOPPED), (live.Busy("429"), BUSY),
                                         (RuntimeError("no"), "Meko Cloud did not answer")])
def test_when_meko_does_not_store_it_the_reason_comes_back(cloud, fails, note):
    visit = {}
    assert live.remember(TEXT, visit, now=NOW, environ={}) == "live searches are off"
    assert live.remember(TEXT, visit, now=NOW, environ=KEY) == "Meko Cloud did not answer"        # nobody asked it yet
    live.ask(TEXT, visit, now=NOW, environ=KEY)
    cloud.made[0].fails = cloud.kw["fails"] = fails               # with a new client too
    assert live.remember(TEXT, visit, now=NOW, environ=KEY) == note == live.closed(NOW)
    assert visit["yours"] == {} == live.yours(visit)


def test_the_real_client_writes_and_deletes_only_under_the_visitors_agent(cloud, monkeypatch):
    seen, visit = _real(monkeypatch, left=["mem-old"]), {}
    live.ask(TEXT, visit, now=NOW, environ=KEY)
    assert live.remember(TEXT, visit, now=NOW, environ=KEY) == ""
    live.ask(TEXT + " Later.", visit, now=NOW + live.KEEP, environ=KEY)
    assert [(name, a.get("memory_id")) for name, a in seen.tools] == [
        ("memory_delete_by_id", "mem-old"), ("memory_add", None), ("memory_delete_by_id", "mem-visitor")]
    assert all((a["agent_id"], a["datapack_id"]) == ("visitor", "dp-own") for _, a in seen.tools)
    assert seen.opened == ["inbox", "visitor"]                    # a conversation for each agent
    assert seen.tools[1][1]["text"] == TEXT


def test_a_case_is_found_with_the_phone_number_it_was_first_written_with():
    """Meko holds L6 as round 6 wrote it on 1 Dec; the repo changed its phone number on 13 Dec."""
    from payee_sentinel.own_email import cases
    items = [dict(id=f"m-{case}", data=c["text"].replace("+49 171 3920013", "+49 171 3920050")) for case, c in cases().items()]
    assert "+49 171 3920050" in next(i["data"] for i in items if i["id"] == "m-L6")
    assert live.matched(items) == {f"m-{case}": case for case in cases()}
    items[0]["data"] += " One word more."
    with pytest.raises(live.Missing):
        live.matched(items)

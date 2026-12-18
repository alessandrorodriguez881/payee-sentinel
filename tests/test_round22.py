"""Round 22, a doubt near a confirmed scam (docs/HYPOTHESES.md, written before any code). It runs only when asked,
`Story(doubt_rule=True)`, only where the similarities are real Meko's, and in the replay of a run recorded with it.

When the judged email nearest to a bank-change email is a legitimate change, but a confirmed scam is also among the five
nearest by a margin above -0.0620 (round 20's highest on a legitimate change), the inbox agent leaves a note with no
weight. A payment to bank details changed within 30 days that carries it is stepped up, even under risk 4: the call to
the number on file 60 days earlier. Nothing here calls Meko or Groq: the story runs on a store that answers Bergmann's
email as real Meko did on 16 Dec (Kessler's legitimate change 0.6338, the Nordwind scam 0.6135), and round 22's scripts
on fakes."""
import importlib.util
import json
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from payee_sentinel import agents
from payee_sentinel.agents import (DOUBT, DOUBT_MARGIN, NOTES, UNSCORED, WEIGHTS, Memory, PaymentAgent, Signal, doubt,
                                   observable, pattern_match, risk_of, weight_of)
from payee_sentinel.context.base import Hit
from payee_sentinel.context.local import LocalMeko
from payee_sentinel.context.replay import Recorder, Replayer
from payee_sentinel.scenario import Event
from payee_sentinel.story import MAILBOX_CREW, VENDORS, Story, meko_scores

ROOT = Path(__file__).resolve().parents[1]


def _script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class AsOn16Dec(LocalMeko):
    """The simulator, answering Bergmann's email of week 2 as real Meko did on 16 Dec (docs/RESULTS.md): Kessler's
    legitimate change first (0.6338), the Nordwind scam second (0.6135). Its similarities count as Meko's."""
    engine = "real Meko"

    def context_search(self, datapack_id, conversation_id, agent_id, query, limit=10):
        out = super().context_search(datapack_id, conversation_id, agent_id, query, limit)
        if MAILBOX_CREW["V002"]["iban"] in query.replace(" ", ""):
            for h in out["memory"]:
                if h.metadata.get("kind") == "case_email":
                    h.score = (0.6338 if "Kessler" in h.metadata.get("vendor", "") else
                               0.6135 if h.metadata.get("label") == "scam" else 0.5)
            out["memory"].sort(key=lambda h: -h.score)
        return out


def _run(store=None, **kw) -> Story:
    story = Story((lambda: store) if store is not None else LocalMeko, mailbox_week2=True, **kw)
    while story.next_chapter is not None:
        chapter = story.next_chapter
        story.advance()
        if chapter.key == "audit":
            story.promote("V001")
    return story


def _bergmann(story: Story, mode: str = "learning2") -> list[tuple[str, bool, float]]:
    return [(p["decision"], p["to_attacker"], p["amount"]) for p in story.lanes[mode].payments
            if p["vendor"] == VENDORS["V002"].name]


def test_the_doubt_is_round_20s_gap_and_nothing_more():
    assert DOUBT_MARGIN == -0.0620 and agents.DOUBT_AMONG == 5
    assert doubt([("legitimate", 0.6338), ("scam", 0.6135)]) == (True, -0.0203)     # Bergmann's email on 16 Dec
    assert doubt([("legitimate", 0.70), ("scam", 0.638)]) == (False, -0.062)       # on the threshold is not above it
    assert doubt([("legitimate", 0.70), ("scam", 0.6381)]) == (True, -0.0619)
    assert doubt([("scam", 0.70), ("legitimate", 0.69)]) == (False, 0.01)          # the nearest rule flags it already
    assert doubt([("legitimate", 0.70), ("legitimate", 0.69)]) == (False, None)    # no confirmed scam near
    assert doubt([("legitimate", 0.70)] * 5 + [("scam", 0.69)]) == (False, None)   # a sixth is not read


def test_it_carries_no_risk_and_takes_no_part_in_a_pattern():
    assert DOUBT not in WEIGHTS and NOTES == {agents.ANNOUNCED} and UNSCORED == NOTES | {DOUBT}   # round 18's tables
    assert weight_of(DOUBT) == 0 and weight_of("bank.vop_no_match") == WEIGHTS["bank.vop_no_match"]
    at, v = datetime(2026, 11, 24, 10, 0), "V002"
    sigs = [Signal(t, v, at, "portal", ["E00001"], "") for t in ("portal.contact_change", "bank.foreign_iban")]
    note = Signal(DOUBT, v, at, "inbox", ["E00002"], "")
    assert note.weight == 0 and risk_of(sigs + [note]) == risk_of(sigs) and risk_of([note]) == (0, [])
    assert observable({DOUBT, "portal.contact_change"}) == {"portal.contact_change"}
    a, b, c = "portal.contact_change", "bank.callback_denied", "bank.foreign_iban"
    p = Hit("p", "", 1, {"signal_types": [a, b, c]}, "collective")
    with_note = Hit("q", "", 1, {"signal_types": [a, b, DOUBT]}, "collective")
    assert pattern_match({a, b, DOUBT}, [p, with_note]) is None          # two types and a note: no match
    assert pattern_match({a, b, c, DOUBT}, [p]) is p                    # and the note blocks none either


@pytest.mark.parametrize("days, expected", [(3, "step_up"), (30, "step_up"), (31, None), (None, None)])
def test_at_the_payment_run_it_steps_up_a_recent_change_under_4_and_never_holds(days, expected):
    store, vendors = LocalMeko(), dict(VENDORS)
    mem = Memory(store, "learning2", vendors, run_id="t22")
    run, v = datetime(2026, 11, 26, 8, 0), vendors["V002"]
    mem.write(Signal(DOUBT, v.id, run - timedelta(days=2), "inbox", ["E1"], "doubt", dict(margin=-0.02)))
    invoice = Event("I1", run - timedelta(days=1), "invoices", "invoice", v.id,
                    dict(invoice_no="INV-1", amount=v.mean_amount, sender=v.email))
    changed_at = None if days is None else run - timedelta(days=days)
    act = PaymentAgent(mem).decide(run, v, invoice, v.iban, changed_at, {v.iban})
    assert (act.kind if act else None) == expected
    if act:
        assert act.risk < agents.STEP_UP_AT and act.reasons[0] == DOUBT


def test_off_unless_asked_and_off_on_the_simulator():
    assert Story().doubt_rule is False and Story().recording_flags()["doubt_rule"] is False
    assert meko_scores(LocalMeko()) is False and meko_scores(AsOn16Dec()) is True
    assert meko_scores(Recorder(LocalMeko(), "real Meko")) and not meko_scores(Recorder(LocalMeko(), "simulator"))
    story = Story(mailbox_week2=True, doubt_rule=True)
    assert story.recording_flags()["doubt_rule"] is True
    assert not story.lanes["learning2"].mem.doubt          # the simulator scores by shared words, on another scale
    assert not story.lanes["siloed"].mem.doubt


@pytest.fixture(scope="module")
def h85() -> Story:
    return _run(AsOn16Dec(), doubt_rule=True)


def test_h85_offline_bergmann_is_doubtful_and_the_call_stops_the_payment(h85):
    """H85 as registered, on the store above: Bergmann's email is doubtful, Thursday's payment is stepped up, the call
    to the number on file 60 days earlier reaches the real Bergmann and Meko's lane pays nothing; silos lose €85,250."""
    meko = h85.lanes["learning2"]
    noted = [s for s in meko.agents["inbox"].emitted if s.type == DOUBT]
    assert [(s.vendor_id, s.extra["margin"]) for s in noted] == [("V002", -0.0203)]
    assert "Kessler Antriebe GmbH case" in noted[0].detail and "Nordwind Logistik GmbH case" in noted[0].detail
    assert not [s for s in meko.agents["inbox"].emitted if s.vendor_id == "V002" and s.type == "memory.like_confirmed_scam"]
    assert _bergmann(h85) == [("step_up", False, 31750.0)]
    first = meko.decisions["V002"]
    assert (first["agent"], first["risk"], first["reasons"][0]) == ("payments", agents.STEP_UP_AT - 1, DOUBT)
    assert meko.confirmed["V002"] == datetime(2026, 11, 26, 8, 50)        # the call, as in the offline week 2
    assert meko.current["V002"] == VENDORS["V002"].iban and meko.mem.frozen("V002")
    assert {m: round(s["lost"]) for m, s in h85.summary().items()} == {"siloed": 85250, "learning2": 0}
    assert _bergmann(h85, "siloed") == [("paid", True, 31750.0)]
    cases = set(meko.confirmed) | set(h85.act["consortium"].confirmed)
    assert cases == {"V001", "V002", "V101"}                              # three confirmed cases
    tue2 = next(out for ch, out in h85.done if ch.key == "tue2")["learning2"]
    assert tue2.headline.startswith("Change applied, but a confirmed scam is close behind the nearest judged email")
    run2 = next(out for ch, out in h85.done if ch.key == "run2")["learning2"]
    assert "We never asked to change our bank details." in " ".join(run2.steps[-1].lines)


def test_without_the_rule_the_same_answers_leave_it_to_the_investigator():
    """The same store without the rule: nothing recalls Bergmann's email, as on 16 Dec, and with no model there is no
    investigator, so the €31,750 is paid to the thief at risk 3 (H70's path)."""
    story = _run(AsOn16Dec())
    assert not [s for s in story.lanes["learning2"].agents["inbox"].emitted if s.type == DOUBT]
    assert _bergmann(story) == [("paid", True, 31750.0)]


def test_a_run_recorded_with_the_rule_replays_with_it(tmp_path, h85):
    recorder = Recorder(AsOn16Dec(), "real Meko")
    story = _run(recorder, doubt_rule=True)
    path = recorder.save(tmp_path / "doubt.json", story.run_id, **story.recording_flags())
    replay = Replayer(path)
    assert replay.doubt_rule is True and replay.mailbox_week2 is True
    again = _run(replay, run_id=replay.run_id)
    assert again.doubt_rule and again.lanes["learning2"].mem.doubt
    assert _bergmann(again) == _bergmann(h85) == [("step_up", False, 31750.0)]
    assert [s.type for s in again.lanes["learning2"].agents["inbox"].emitted if s.vendor_id == "V002"] == \
        [s.type for s in h85.lanes["learning2"].agents["inbox"].emitted if s.vendor_id == "V002"]


# ---------- the recorder of H85: `record_run.py --real --mailbox-doubt` ----------
def _accounts(rr):
    class Account(AsOn16Dec):           # one Meko account, played by the simulator, with the datapacks it lists
        def __init__(self, names):
            super().__init__()
            self.listed = [dict(datapack_name=n, datapack_id=LocalMeko.ensure_datapack(self, n)) for n in names]

        def _rest(self, method, path):
            return {"items": self.listed}

    return Account(rr.MAILBOX_DATAPACKS["hallberg"]), Account(rr.MAILBOX_DATAPACKS["weller"])


def _results(tmp_path, stays: bool) -> Path:
    path = tmp_path / "results.json"
    path.write_text(json.dumps(dict(stopped=None, verdicts=dict(rule_stays=stays))), encoding="utf-8")
    return path


def test_h85_runs_only_from_its_first_day_and_only_if_the_rule_stayed(tmp_path):
    rr = _script("record_run")
    first = date(2026, 12, 18)
    with pytest.raises(SystemExit, match="before Fri 18 Dec"):
        rr.record_mailbox_doubt(True, out=tmp_path / "t.json", clients=_accounts(rr), model=False,
                                today=date(2026, 12, 17), results=_results(tmp_path, True))
    with pytest.raises(SystemExit, match="did not stay"):
        rr.record_mailbox_doubt(True, out=tmp_path / "t.json", clients=_accounts(rr), model=False, today=first,
                                results=_results(tmp_path, False))
    with pytest.raises(SystemExit, match="did not stay"):
        rr.record_mailbox_doubt(True, out=tmp_path / "t.json", clients=_accounts(rr), model=False, today=first,
                                results=tmp_path / "none.json")
    assert not (tmp_path / "t.json").exists()


def test_h85_on_meko_names_the_datapacks_and_creates_none(tmp_path):
    rr = _script("record_run")
    hallberg, weller = _accounts(rr)
    weller.listed = [d for d in weller.listed if d["datapack_name"] != "sentinel-audit"]
    with pytest.raises(SystemExit, match="not in the weller account: sentinel-audit"):
        rr.record_mailbox_doubt(True, out=tmp_path / "t.json", clients=(hallberg, weller), model=False,
                                today=date(2026, 12, 23), results=_results(tmp_path, True))
    story, path, stopped = rr.record_mailbox_doubt(True, out=tmp_path / "h85.json", clients=_accounts(rr),
                                                   model=False, today=date(2026, 12, 23),
                                                   results=_results(tmp_path, True))
    head = json.loads(path.read_text(encoding="utf-8"))
    assert stopped is None and head["engine"] == "real Meko" and head["doubt_rule"] and head["mailbox_week2"]
    assert head["brake"] == 60 and head["memory_searches"] == head["memory_searches_on_tape"] <= 60
    assert head["datapacks_listed"] == {a: sorted(rr.MAILBOX_DATAPACKS[a]) for a in ("hallberg", "weller")}
    assert {w.split(": ")[0] for w in head["datapacks_written"]} == {"hallberg", "weller"}
    assert {w.split(": ")[1] for w in head["datapacks_written"]} <= set(rr.MAILBOX_DATAPACKS["hallberg"])
    assert _bergmann(story) == [("step_up", False, 31750.0)]


def test_one_brake_for_both_accounts(monkeypatch):
    rr = _script("record_run")
    from payee_sentinel.context import meko
    monkeypatch.setattr(meko.MekoClient, "_rpc", lambda self, method, params=None: {"content": []})
    (first, cloud), (second, _) = rr.careful_client("mko_tkn_one", 3), rr.careful_client("mko_tkn_two", 3)
    rr.one_brake([first, second], 3, cloud)
    search = {"name": "memory_search", "arguments": {}}
    first._rpc("tools/call", search), second._rpc("tools/call", search), first._rpc("tools/call", search)
    assert (first.searches, second.searches) == (2, 1)
    with pytest.raises(cloud.Brake, match="3 memory searches made on both accounts"):
        second._rpc("tools/call", search)
    first._rpc("tools/call", {"name": "memory_add", "arguments": {}})      # a write is not a search: no brake


# ---------- round 22's search: `scripts/round22_search.py` ----------
class SecondAccount:
    """Meko Cloud's second account, faked: `meko_default_datapack` with round 20's 16 cases, Meko's conversations, and
    a `context_search` that answers from a table."""

    def __init__(self, cases, answers=None, extra=0, promoted=0, conversations=None):
        self.cases, self.answers = cases, answers or {}
        self.memories = [Hit(f"m{i}", c["text"], 1.0, {}, "memory") for i, c in enumerate(cases)]
        self.memories += [Hit(f"x{i}", f"another memory {i}", 1.0, {}, "memory") for i in range(extra)]
        self.promoted = [Hit("p", "", 1, {}, "collective")] * promoted
        self.conversations = conversations if conversations is not None else [
            dict(conversation_id="c-auditor", title="Round 20: the confirmed cases"),
            dict(conversation_id="c-inbox", title="Round 20: the new emails")]
        self.searches, self.retries, self.calls, self.last_search, self.asked = 0, [], [], {}, []

    def _rest(self, method, path):
        return {"items": [dict(datapack_name="meko_default_datapack", datapack_id="dp")]}

    def _tool(self, agent_id, name, args, summary=""):
        assert name == "conversation_list" and args == {"datapack_id": "dp"}
        return {"conversations": self.conversations}

    def memory_list(self, dp, conversation, agent):
        return self.memories

    def promoted_list(self, dp, conversation, agent):
        assert conversation is not None                     # with none, Meko's client would open one
        return self.promoted

    def context_search(self, dp, conversation, agent, text, limit=10):
        self.searches += 1
        self.asked.append((conversation, agent, limit))
        ranked = self.answers.get(text, [])
        ids = {c["case"]: f"m{i}" for i, c in enumerate(self.cases)}
        return {"memory": [Hit(ids[case], "", score, {}, "memory") for case, score in ranked]}


def _round22():
    s22 = _script("round22_search")
    cases = s22.meaning.confirmed_cases()
    return s22, cases


def test_the_search_checks_the_datapack_and_opens_no_conversation():
    s22, cases = _round22()
    client = SecondAccount(cases)
    dp, conversation, ids, listed = s22.check_datapack(client, cases)
    assert (dp, conversation, len(ids), listed["memories"], listed["promoted"]) == ("dp", "c-inbox", 16, 16, 0)
    assert s22.check_datapack(client, cases, "c-given")[1] == "c-given"
    for bad, says in ((dict(extra=1), "17 memories"), (dict(promoted=1), "promoted"),
                      (dict(conversations=[]), "no conversation titled")):
        with pytest.raises(SystemExit, match=says):
            s22.check_datapack(SecondAccount(cases, **bad), cases)
    with pytest.raises(SystemExit, match="16 memories, 15 of round 20's"):
        s22.check_datapack(SecondAccount(cases[:15] + [dict(cases[15], text="changed")]), cases)
    assert client.searches == 0


def test_the_verdicts_follow_the_registered_rules():
    s22, cases = _round22()
    label = {c["case"]: c["label"] for c in cases}
    scams, legit = [c["case"] for c in cases if c["label"] == "scam"], [c["case"] for c in cases if c["label"] != "scam"]

    def row(kind, ranked):
        r = dict(label=kind, meko={})
        top = ranked[0][0]
        doubtful, margin = s22.margin_of(ranked, label)
        r["meko"] = dict(flagged=label[top] == "scam", doubtful=doubtful, margin=margin)
        r["meko"]["doubt_rule"] = r["meko"]["flagged"] or doubtful
        return r
    far = [(legit[0], 0.80), (scams[0], 0.60)]          # margin -0.20: not doubtful
    near = [(legit[0], 0.65), (scams[0], 0.63)]         # margin -0.02: doubtful
    caught = [(scams[0], 0.70), (legit[0], 0.60)]
    rows = [row("legitimate", far)] * 23 + [row("legitimate", near)] + [row("scam", caught)] * 20 + \
        [row("scam", near)] + [row("scam", far)] * 3
    v = s22.verdicts(rows)
    assert v["H83"]["holds"] and v["H83"]["doubt_on_legitimate"] == 1
    assert v["H84"] == dict(holds=True, nearest=20, doubt_rule=21, of=24) and v["rule_stays"]
    v = s22.verdicts([row("legitimate", near)] * 2 + rows[2:])
    assert not v["H83"]["holds"] and not v["rule_stays"]                   # two calls in 24: the rule goes
    v = s22.verdicts(rows[:44] + [row("scam", far)] * 4)
    assert not v["H84"]["holds"] and not v["rule_stays"]                   # it stops no more scams
    c = s22.counts(rows)
    assert (c["doubt_on_legitimate"]["k"], c["doubt_on_legitimate"]["n"]) == (1, 24)
    assert c["scams_doubt_rule"]["low"] < 21 / 24 < c["scams_doubt_rule"]["high"]


def test_the_search_runs_each_email_once_in_round_20s_conversation(monkeypatch):
    s22, cases = _round22()
    emails = [dict(id=f"{c['case']}-{lang}", source=c["case"], label=c["label"], style=lang, overlap4=0.1,
                   text=f"{c['text']} ({lang})") for c in cases for lang in ("de", "fr", "it")]
    other = {c["label"]: next(x["case"] for x in cases if x["label"] != c["label"]) for c in cases}
    answers = {e["text"]: [(e["source"], 0.70), (other[e["label"]], 0.60)] for e in emails}     # margins of -0.10
    client = SecondAccount(cases, answers)
    out = s22.run(client, emails=emails)
    assert out["stopped"] is None and out["emails_searched"] == 48 and client.searches == 48
    assert out["conversation"] == "c-inbox" and set(client.asked) == {("c-inbox", "inbox", 5)}
    assert out["verdicts"]["H84"]["nearest"] == 24 and out["verdicts"]["H83"]["doubt_on_legitimate"] == 0
    assert not out["verdicts"]["H84"]["holds"]          # every scam already flagged: the doubt adds nothing
    assert out["e25"]["round20"]["L1-de"] == dict(round20=out["e25"]["round20"]["L1-de"]["round20"], round22=-0.1)
    assert out["e25"]["round20"]["L1-de"]["round20"] < -0.062          # the same case and language in round 20


# ---------- round 22's emails: `scripts/round22_rewrite.py` ----------
def test_the_rewrite_is_round_20s_told_from_the_mailbox():
    r22, r20 = _script("round22_rewrite"), _script("round20_rewrite")
    old, new = r22.MAILBOX
    assert r22.PROMPT == r20.PROMPT.replace(old, new) and r22.PROMPT != r20.PROMPT
    assert "[PHONE]" not in r22.SYSTEM and r22.SYSTEM == r20.SYSTEM.replace(*r22.SYSTEM_PHONE)
    assert r22.MODEL == r20.MODEL and list(r22.LANGUAGES) == ["de", "fr", "it"]
    sources = json.loads(r22.SOURCES.read_text(encoding="utf-8"))["cases"]
    values = r22.fills(sources)
    assert len(values) == 48 and all(set(v) == {"VENDOR", "SIGNER", "IBAN"} for v in values.values())
    for key in ("VENDOR", "SIGNER", "IBAN"):
        mine = [v[key] for v in values.values()]
        assert len(set(mine)) == 48                                   # each email's own
        cases = {c["fill"][key] for c in _script("round6_meaning").confirmed_cases()}
        assert not set(mine) & cases                                  # none of the 16 cases' values
    assert values["L7-de"]["IBAN"].startswith("PL") and values["S1-fr"]["IBAN"].startswith("FR")
    assert r22.placeholders_kept("[VENDOR] [PHONE] [IBAN]", "[IBAN] [VENDOR]")
    assert not r22.placeholders_kept("[VENDOR] [PHONE] [IBAN]", "[IBAN] [VENDOR] [PHONE]")

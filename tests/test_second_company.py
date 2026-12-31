"""Round 28 (docs/HYPOTHESES.md, written before any code): after the careful thief's week at Hallberg, the same thief signs
up at a second company, Weller Maschinenbau, as a new supplier: Dupont's name and the account Hallberg confirmed. It runs
only when asked, `Story(careful_week=True, second_company=True)`, and in the replay of its recording.

On the simulator these tests check the numbers the spec worked out from the fixed weights: on its own Weller puts the
supplier on file at risk 0 and pays his invoice at risk 1 (H128); in the consortium the form is blocked at risk 6, with
one signal, from what Hallberg shared (H129); Hallberg's three days stay as they were (H130). And its two limits: the real
Dupont's form goes through, and an account nobody has confirmed gets past both teams.

The recorder (`record_run.record_second_company`) is checked on made-up accounts, with no key: every team runs on Meko, on
Meko local's one account or on Meko Cloud's two, and the tape replays with the same decisions; on Meko Cloud it creates no
datapack and stops before anything is written if one is missing; and a brake keeps the tape."""
import importlib.util
import json
import random
from dataclasses import replace
from pathlib import Path

import pytest

from payee_sentinel.agents import BLOCK_BANK_CHANGE_AT, STEP_UP_AT, WEIGHTS
from payee_sentinel.context.local import LocalMeko
from payee_sentinel.context.replay import Recorder, Replayer
from payee_sentinel.fingerprint import fingerprint
from payee_sentinel.scenario import fictional_iban
from payee_sentinel.ledger import SqliteLedger
from payee_sentinel.story import (ATTACKER_IBANS, BUYER, CAREFUL_CREW, CAREFUL_INVOICES, CHAPTERS_CAREFUL, CHAPTERS_SECOND,
                                  NEW_AT_WELLER, SILO_DATAPACKS, VENDORS, Story)

THIEF = CAREFUL_CREW["V005"]["iban"]
NEW = NEW_AT_WELLER["V103"]


def _run(**kw) -> Story:
    s = Story(careful_week=True, second_company=True, **kw)
    while s.next_chapter is not None:
        s.advance()
    return s


def _log(lane) -> list[tuple]:
    return [(d["at"], d["agent"], d["vendor_id"], d["what"], d["risk"], d["outcome"], tuple(d["signal_types"]))
            for d in lane.log]


def _paid(lane) -> list[tuple]:
    return [(p["vendor"], p["decision"], p["to_attacker"], p["amount"], p["iban"]) for p in lane.payments]


@pytest.fixture(scope="module")
def story() -> Story:
    return _run()


def test_the_form_has_nothing_a_company_on_its_own_could_compare():
    """The same account as at Hallberg, held in the supplier's name; no number and no account on file; an invoice under
    twice the order's amount, so that nothing but the account is known, and only outside Weller."""
    mon, run = CHAPTERS_SECOND
    form, = mon.events
    assert mon.when > CHAPTERS_CAREFUL[-1].when and mon.act and run.act and run.kind == "payments"
    assert form.kind == "new_supplier" and form.data["new_iban"] == THIEF and form.data["vop"] == "match"
    assert form.data["holder"] == NEW.name == VENDORS["V005"].name and form.data["new_iban"][:2] == NEW.country
    assert NEW.phone == "" and NEW.iban == "" and NEW.domain != VENDORS["V005"].domain
    assert [(i.vendor_id, i.data["amount"]) for i in CAREFUL_INVOICES["second_run"]] == [
        ("V103", 18940.0), ("V101", 12480.0), ("V102", 7310.5)]


def test_h128_on_its_own_the_second_company_pays_the_thief(story):
    alone = story.act["alone"]
    assert [(d["agent"], d["what"], d["risk"], d["outcome"]) for d in alone.log if d["vendor_id"] == "V103"] == [
        ("vendor_master", "new supplier on file", 0, "allow"), ("payments", "payment of €18,940 released", 1, "allow")]
    assert _paid(alone)[0] == ("Dupont Emballages SAS", "paid", True, 18940.0, THIEF) and alone.lost() == 18940.0
    assert WEIGHTS["pay.first_payment_new_iban"] == 1 < STEP_UP_AT - 1       # not a doubtful payment (round 12) either
    assert [o["alone"].tone for ch, o in story.done if ch.act] == ["bad", "bad"]


def test_h129_in_the_consortium_the_form_stops_at_what_hallberg_shared(story):
    joined = story.act["consortium"]
    block = next(d for d in joined.log if d["vendor_id"] == "V103")
    assert (block["what"], block["risk"], block["signal_types"]) == (
        "new supplier blocked", BLOCK_BANK_CHANGE_AT, ["consortium.known_infrastructure"])
    known = joined.consortium[fingerprint("bank account", THIEF)]
    assert known["company"] == BUYER and known["case"] == VENDORS["V005"].name
    assert known["trace"] == story.lanes["learning2"].log[-1]["trace_id"] or known["trace"] in {
        d["trace_id"] for d in story.lanes["learning2"].log if d["vendor_id"] == "V005"}
    assert joined.asked["V103"]["related"] == VENDORS["V005"].name and "same bank account" in joined.asked["V103"]["link"]
    assert joined.lost() == 0 and joined.kept == {"second_run": 18940.0} and "V103" in joined.confirmed
    assert ("Dupont Emballages SAS", "hold", False, 18940.0, "") in _paid(joined)
    text = " ".join(line for ch, o in story.done if ch.act for st in o["consortium"].steps for line in st.lines)
    assert "which Hallberg Components GmbH confirmed in the Dupont Emballages SAS case on 10 Dec" in text


def test_both_teams_pay_the_two_routine_invoices(story):
    for lane in story.act.values():
        assert [(v, d) for v, d, *_ in _paid(lane)][1:] == [("Brenner Stahlbau GmbH", "paid"),
                                                             ("Lerche Hydraulik GmbH", "paid")]


def test_h130_hallbergs_three_days_stay_as_they_were(story):
    before = Story(careful_week=True)
    while before.next_chapter is not None:
        before.advance()
    assert before.chapters == CHAPTERS_CAREFUL and not before.second_company and not before.act
    for mode in ("siloed", "learning2"):
        assert _log(before.lanes[mode]) == _log(story.lanes[mode])
        assert _paid(before.lanes[mode]) == _paid(story.lanes[mode])
    assert "second_company" not in before.recording_flags() and story.recording_flags()["second_company"]
    assert not Story(second_company=True).second_company                     # only after the careful week


def _with_form(iban: str, monkeypatch) -> Story:
    form = CHAPTERS_SECOND[0].events[0]
    monkeypatch.setattr(CHAPTERS_SECOND[0], "events", [replace(form, data=dict(form.data, new_iban=iban))])
    return _run()


def test_the_real_duponts_own_form_goes_through(monkeypatch):
    """What Hallberg shares names the thief's account, not the supplier: the real Dupont can still sign up at Weller."""
    s = _with_form(VENDORS["V005"].iban, monkeypatch)
    for lane in s.act.values():
        assert next(d for d in lane.log if d["vendor_id"] == "V103")["what"] == "new supplier on file"
        assert _paid(lane)[0] == ("Dupont Emballages SAS", "paid", False, 18940.0, VENDORS["V005"].iban)


def test_an_account_nobody_has_confirmed_gets_past_both_teams(monkeypatch):
    """The limit the text states: a shared list holds only the accounts a member confirmed."""
    other = fictional_iban(random.Random(2033), "FR")
    monkeypatch.setitem(ATTACKER_IBANS, other, "V103")
    s = _with_form(other, monkeypatch)
    assert [lane.lost() for lane in s.act.values()] == [18940.0, 18940.0]


@pytest.mark.parametrize("accounts", [1, 2])
def test_recorded_on_one_account_or_two_it_replays_with_the_same_decisions(accounts, tmp_path):
    """Meko local has one account and Meko Cloud two: both ways the tape replays to its end with no key."""
    rec = Recorder(LocalMeko(), "made-up engine")        # not the simulator, so that Weller's calls go on the tape too
    member = (lambda: rec.member(LocalMeko(), "weller")) if accounts == 2 else None
    ran = _run_on(rec, member)
    path = rec.save(tmp_path / "tape.json", ran.run_id, **ran.recording_flags())
    tape = Replayer(path)
    again = Story(lambda: tape, run_id=tape.run_id)
    while again.next_chapter is not None:
        again.advance()
    assert again.second_company and again.two_accounts == (accounts == 2) and tape.pos == len(tape.entries)
    for mode in ("siloed", "learning2"):
        assert _log(again.lanes[mode]) == _log(ran.lanes[mode])
    for mode in ("alone", "consortium"):
        assert _log(again.act[mode]) == _log(ran.act[mode]) and _paid(again.act[mode]) == _paid(ran.act[mode])
    assert again.act["alone"].lost() == 18940.0 and again.act["consortium"].lost() == 0


def _run_on(rec, member) -> Story:
    s = Story(lambda: rec, make_member_store=member, careful_week=True, second_company=True)
    while s.next_chapter is not None:
        s.advance()
    return s


def _script(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).resolve().parents[1] / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _Account:
    """A Meko account, played by the simulator: its Datapack API lists `names`, and it counts its searches as the
    recorder's client does (`searches`), stopping before the one over `stop_after`."""

    def __init__(self, names=(), stop_after=None):
        self.meko = LocalMeko()
        self.listed = [dict(datapack_name=n, datapack_id=self.meko.ensure_datapack(n)) for n in names]
        self.searches, self.stop_after = 0, stop_after

    def __getattr__(self, name):                    # what it does not count goes to the simulator
        return getattr(self.meko, name)

    def _rest(self, method, path):
        return {"items": self.listed}

    def _count(self):
        if self.stop_after is not None and self.searches >= self.stop_after:
            raise RuntimeError(f"brake: {self.searches} memory searches made")
        self.searches += 1

    def memory_search(self, *args, **kwargs):
        self._count()
        return self.meko.memory_search(*args, **kwargs)

    def context_search(self, *args, **kwargs):
        self._count()
        return self.meko.context_search(*args, **kwargs)


def _cloud(rr, missing=(), stop_after=None) -> tuple[_Account, _Account]:
    """Meko Cloud's two accounts; the first, Hallberg's, hosts the `consortium` datapack."""
    return tuple(_Account([n for n in rr.SECOND_DATAPACKS[who] if n not in missing], stop_after)
                 for who in ("hallberg", "weller"))


def _replays(path: Path, ran: Story) -> Story:
    tape = Replayer(path)
    again = Story(lambda: tape, run_id=tape.run_id, make_ledger=SqliteLedger)
    while again.next_chapter is not None:
        again.advance()
    assert tape.pos == len(tape.entries) and again.silos_on_meko and again.weller_alone_on_meko
    for mode, lane in (again.lanes | again.act).items():
        was = (ran.lanes | ran.act)[mode]
        assert _log(lane) == _log(was) and _paid(lane) == _paid(was)
    return again


@pytest.mark.parametrize("where", ["local", "cloud"])
def test_the_recorder_runs_every_team_on_meko_and_its_tape_replays(where, tmp_path, story):
    rr = _script("record_run")
    clients = _cloud(rr) if where == "cloud" else (_Account(),)
    held = [len(c.datapacks) for c in clients]
    ran, path, stopped = rr.record_second_company(where, out=tmp_path / "tape.json", clients=clients)
    head = json.loads(path.read_text(encoding="utf-8"))
    assert stopped is None and head["stopped"] is None and head["second_company"] and head["careful_week"]
    assert head["engine"] == {"local": "Meko local", "cloud": "real Meko"}[where]
    first, second = {"local": (18, 0), "cloud": (13, 5)}[where]         # one account: Weller's calls are among Hallberg's
    assert head["memory_searches_on_tape"] == {"hallberg": first, "weller": second, "silos": 8, "weller-alone": 5}
    assert head["memory_searches"] == 31 == sum(c.searches for c in clients) and head["memory_searches"] < head["brake"]
    for mode, lane in (ran.lanes | ran.act).items():            # the decisions of the rehearsal on the simulator
        assert _log(lane) == _log((story.lanes | story.act)[mode])
    assert _replays(path, ran).two_accounts == (where == "cloud")
    if where == "cloud":
        assert [c.searches for c in clients] == [26, 5]         # Weller in the consortium asks from its own account
        assert head["datapacks_listed"] == {who: sorted(rr.SECOND_DATAPACKS[who]) for who in ("hallberg", "weller")}
        assert [len(c.datapacks) for c in clients] == held      # none created
        assert "weller: consortium" not in head["datapacks_listed"]["weller"]
        assert {n.split(": ")[1] for n in head["datapacks_written"] if n.startswith("weller")} <= {
            "consortium", *rr.CAREFUL_DATAPACKS}


@pytest.mark.parametrize("missing", ["consortium", "weller-patterns", "sentinel-audit"])
def test_on_meko_cloud_it_stops_before_writing_if_a_datapack_is_missing(missing, tmp_path):
    rr = _script("record_run")
    clients = _cloud(rr, missing={missing})
    with pytest.raises(SystemExit, match=missing):
        rr.record_second_company("cloud", out=tmp_path / "tape.json", clients=clients)
    assert not (tmp_path / "tape.json").exists() and not any(c.memories for c in clients)


def test_a_brake_keeps_the_tape_with_where_it_stopped(tmp_path):
    rr = _script("record_run")
    _, path, stopped = rr.record_second_company("cloud", out=tmp_path / "tape.json", clients=_cloud(rr, stop_after=22))
    head = json.loads(path.read_text(encoding="utf-8"))
    assert stopped.startswith("RuntimeError: brake: 22") and head["stopped"] == stopped
    assert head["chapters_done"] and "second_run" not in head["chapters_done"]


def test_the_command_line_saves_under_recordings_second(tmp_path, monkeypatch, capsys):
    rr = _script("record_run")
    monkeypatch.setattr(rr, "RECORDINGS", tmp_path)
    assert rr.second_main("simulator") == 0
    out = capsys.readouterr().out
    assert len(list((tmp_path / "second").glob("simulator-*.json"))) == 1
    assert "31 memory searches of the 60 allowed" in out and "alone: lost 18,940.00" in out
    assert "consortium: lost 0.00" in out and "'link': 'the same bank account'" in out

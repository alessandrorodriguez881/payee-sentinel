"""The pilot kit (`payee_sentinel.pilot`): the agents' rules in shadow mode on ERP exports, offline."""
import csv
import re
import shutil
from pathlib import Path

import pytest

from payee_sentinel import agents, pilot
from payee_sentinel.scenario import NO_BANK, iban_is_valid

EXAMPLE = Path(__file__).resolve().parents[1] / "data" / "pilot_example"


@pytest.fixture(scope="module")
def report():
    return pilot.run_shadow(EXAMPLE)


def test_the_example_holds_the_takeover_and_checks_one_legitimate_change(report):
    flagged = {d.invoice_no: d for d in report.decisions if d.decision != "release"}
    assert {(d.vendor_id, d.decision) for d in flagged.values()} == {("V102", "hold"), ("V106", "call back first")}
    hold = next(d for d in flagged.values() if d.decision == "hold")
    assert hold.amount == 42180.00 and hold.iban.startswith("LT")
    assert "bank.callback_to_recently_changed_phone" in hold.reasons and hold.risk >= agents.HOLD_AT
    assert report.count("release") == len(report.decisions) - 2 and report.warnings == []


def test_the_callback_number_is_the_one_on_file_60_days_before_the_run(report):
    hold = next(d for d in report.decisions if d.decision == "hold")
    vendors = {r["vendor_id"]: r for r in pilot.read(EXAMPLE, "vendors.csv")}
    assert hold.callback_number == "+49 69 90009 102" != vendors["V102"]["phone"]
    assert "not today's" in hold.callback_note
    check = next(d for d in report.decisions if d.decision == "call back first")
    assert check.callback_number == vendors["V106"]["phone"] and check.callback_note == ""


def test_only_the_takeover_bank_change_would_have_been_blocked(report):
    assert [(b["vendor_id"], b["risk"]) for b in report.blocked_changes] == [("V102", 9)]


def test_the_weights_and_thresholds_are_the_agents_own(report):
    assert (pilot.HOLD_AT, pilot.STEP_UP_AT, pilot.BLOCK_BANK_CHANGE_AT, pilot.LOOKBACK) == (
        agents.HOLD_AT, agents.STEP_UP_AT, agents.BLOCK_BANK_CHANGE_AT, agents.LOOKBACK)
    for d in report.decisions:
        assert d.risk == sum(agents.WEIGHTS[t] for t in d.reasons) and len(set(d.reasons)) == len(d.reasons)
        assert d.decision == ("hold" if d.risk >= agents.HOLD_AT else d.decision)


def test_a_missing_column_names_the_file_and_the_column(tmp_path):
    shutil.copytree(EXAMPLE, tmp_path / "x")
    path = tmp_path / "x" / "payments.csv"
    rows = list(csv.reader(path.open(encoding="utf-8")))
    with path.open("w", encoding="utf-8", newline="") as f:
        csv.writer(f, lineterminator="\n").writerows([r[:4] + r[5:] for r in rows])     # drop the iban column
    with pytest.raises(ValueError, match=r"payments\.csv: missing column\(s\) iban"):
        pilot.run_shadow(tmp_path / "x")


def test_a_change_log_that_does_not_explain_the_vendor_master_is_reported(tmp_path):
    shutil.copytree(EXAMPLE, tmp_path / "x")
    path = tmp_path / "x" / "vendors.csv"
    text = path.read_text(encoding="utf-8")                        # V102's phone, changed in the log, changed again
    path.write_text(text.replace("+49 172 9925904", "+49 172 9968532"), encoding="utf-8", newline="\n")
    rep = pilot.run_shadow(tmp_path / "x")
    assert rep.warnings == ["vendor V102: the change log does not explain today's phone in vendors.csv"]


def test_the_command_writes_the_report_and_the_decisions(tmp_path, capsys):
    assert pilot.main([str(EXAMPLE), "--out", str(tmp_path)]) == 0
    md = (tmp_path / "pilot_report.md").read_text(encoding="utf-8")
    assert "**hold**: invoice" in md and "Lindqvist Kunststoff GmbH" in md and "EUR 42,180.00" in md
    rows = list(csv.DictReader((tmp_path / "pilot_decisions.csv").open(encoding="utf-8")))
    assert len(rows) == len(pilot.run_shadow(EXAMPLE).decisions)
    assert {r["decision"] for r in rows} == {"hold", "call back first", "release"}


def test_the_example_data_cannot_reach_anyone():
    """As everywhere in the repo: IBANs with a bank code no bank has, Drama Numbers, addresses reserved by RFC 2606."""
    from test_text import _drama_number
    text = "\n".join(p.read_text(encoding="utf-8") for p in sorted(EXAMPLE.glob("*.csv")))
    ibans = set(re.findall(r"\b[A-Z]{2}\d{2}[A-Z0-9]{10,30}\b", text))
    assert len(ibans) >= 11
    for iban in ibans:
        a, b, fill = NO_BANK[iban[:2]]
        assert iban_is_valid(iban) and iban[4 + a:4 + b] == fill * (b - a), iban
    phones = set(re.findall(r"\+49[ 0-9]{8,14}\d", text))
    assert phones and [p for p in phones if not _drama_number(p)] == []
    hosts = {m.split("@")[1] for m in re.findall(r"[\w.+-]+@[\w.-]+", text)}
    assert hosts and all(h.endswith((".example", ".test")) for h in hosts)

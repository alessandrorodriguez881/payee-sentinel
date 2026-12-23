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
    assert len(list((tmp_path / "bank").glob("pain001_*.xml"))) == len(pilot.runs(pilot.run_shadow(EXAMPLE)))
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


def _bank(xml: str):
    import xml.etree.ElementTree as ET
    ns = {"p": "urn:iso:std:iso:20022:tech:xsd:pain.001.001.03"}
    root = ET.fromstring(xml)
    txs = root.findall(".//p:CdtTrfTxInf", ns)
    return root, ns, txs


def test_the_bank_file_leaves_out_the_held_payment(report):
    hold = next(d for d in report.decisions if d.decision == "hold")
    xml = pilot.bank_file(report, hold.run_at)
    root, ns, txs = _bank(xml)
    ids = [t.find("p:PmtId/p:EndToEndId", ns).text for t in txs]
    released = [d for d in report.decisions if d.run_at == hold.run_at and d.decision == "release"]
    assert hold.invoice_no not in ids and hold.iban not in xml and sorted(ids) == sorted(d.invoice_no for d in released)
    assert root.find(".//p:GrpHdr/p:NbOfTxs", ns).text == str(len(released))
    assert root.find(".//p:GrpHdr/p:CtrlSum", ns).text == f"{sum(d.amount for d in released):.2f}"
    assert [h.invoice_no for h in pilot.held_back(report, hold.run_at)] == [hold.invoice_no]


def test_a_payment_waiting_for_its_callback_is_not_in_the_bank_file_either(report):
    check = next(d for d in report.decisions if d.decision == "call back first")
    _, ns, txs = _bank(pilot.bank_file(report, check.run_at))
    assert check.invoice_no not in [t.find("p:PmtId/p:EndToEndId", ns).text for t in txs]


def test_the_bank_file_speaks_sepa(report):
    root, ns, txs = _bank(pilot.bank_file(report, debtor_iban="DE33 0000 0000 1987 5576 02"))
    assert root.find(".//p:PmtInf/p:PmtMtd", ns).text == "TRF" and root.find(".//p:SvcLvl/p:Cd", ns).text == "SEPA"
    assert root.find(".//p:DbtrAcct/p:Id/p:IBAN", ns).text == "DE33000000001987557602"
    names = [t.find("p:Cdtr/p:Nm", ns).text for t in txs]
    assert names and all(set(n) <= pilot.SEPA_CHARS for n in names)
    assert pilot.sepa_text("Altmann Präzisionsteile GmbH") == "Altmann Prazisionsteile GmbH"
    assert pilot.sepa_text("Petit Électronique SARL") == "Petit Electronique SARL"


def test_uploaded_files_give_the_same_run_as_the_folder(report):
    files = pilot.example_files()
    as_text = {k: v.decode("utf-8") for k, v in files.items()}
    import io
    rep = pilot.run_shadow_files(io.BytesIO(files["vendors.csv"]), as_text["changes.csv"], files["payments.csv"],
                                 callbacks=io.BytesIO(files["callbacks.csv"]))
    assert [(d.invoice_no, d.decision, d.risk) for d in rep.decisions] == [
        (d.invoice_no, d.decision, d.risk) for d in report.decisions]


def test_semicolons_and_decimal_commas_as_european_spreadsheets_save_them(report):
    files = {k: v.decode("utf-8") for k, v in pilot.example_files().items()}
    lines = files["payments.csv"].splitlines()
    rows = list(csv.reader(lines))
    euro = "\n".join(";".join(r[:3] + [r[3].replace(".", ",")] + r[4:]) if i else ";".join(r)
                     for i, r in enumerate(rows)) + "\n"
    rep = pilot.run_shadow_files(files["vendors.csv"], files["changes.csv"], euro, files["callbacks.csv"])
    assert [(d.invoice_no, d.amount, d.decision) for d in rep.decisions] == [
        (d.invoice_no, d.amount, d.decision) for d in report.decisions]
    assert pilot.to_amount("1.234,56") == pilot.to_amount("1,234.56") == 1234.56


def test_a_bad_date_or_amount_says_which(tmp_path):
    files = {k: v.decode("utf-8") for k, v in pilot.example_files().items()}
    with pytest.raises(ValueError, match="not a date"):
        pilot.run_shadow_files(files["vendors.csv"], files["changes.csv"].replace("2026-10-06 10:12", "06/10/2026"),
                               files["payments.csv"])
    with pytest.raises(ValueError, match="not an amount"):
        pilot.run_shadow_files(files["vendors.csv"], files["changes.csv"],
                               files["payments.csv"].replace(",42180.00,", ",42 180 EUR,"))


def test_exports_in_windows_1252_or_excel_unicode_text_give_the_same_run(report):
    files = {k: v.decode("utf-8") for k, v in pilot.example_files().items()}
    assert any(ord(c) > 127 for c in files["vendors.csv"])           # names with umlauts: the encoding matters
    cp1252 = {k: v.encode("cp1252") for k, v in files.items()}
    tabs = "\n".join("\t".join(r) for r in csv.reader(files["vendors.csv"].splitlines())) + "\n"
    rep = pilot.run_shadow_files(tabs.encode("utf-16"), cp1252["changes.csv"], cp1252["payments.csv"],
                                 cp1252["callbacks.csv"])
    assert [(d.invoice_no, d.decision, d.risk) for d in rep.decisions] == [
        (d.invoice_no, d.decision, d.risk) for d in report.decisions]
    assert pilot.rows_from("vendors.csv", cp1252["vendors.csv"]) == pilot.rows_from("vendors.csv", files["vendors.csv"])
    euro = "vendor_id,field,old_value,new_value,changed_at,channel\nV1,note,,Skonto 2 € ab 500 €,2026-10-06,erp\n"
    assert pilot.rows_from("changes.csv", euro.encode("cp1252"))[0]["new_value"] == "Skonto 2 € ab 500 €"


def test_a_workbook_or_a_binary_file_says_to_export_csv():
    with pytest.raises(ValueError, match=r"vendors.csv: this is an Excel workbook \(.xlsx\), not a CSV file"):
        pilot.rows_from("vendors.csv", b"PK\x03\x04" + bytes(40))
    with pytest.raises(ValueError, match="this is a PDF"):
        pilot.rows_from("payments.csv", b"%PDF-1.7\n")
    for junk in (bytes(range(256)), b"vendor_id,name\n\x81\x8d\x8f"):    # a NUL byte; bytes no code page has
        with pytest.raises(ValueError, match="not a text file in UTF-8, UTF-16 or Windows-1252: export it as CSV"):
            pilot.rows_from("vendors.csv", junk)


def test_a_date_with_a_time_zone_is_read_in_utc_and_runs(report):
    assert pilot.when("2026-06-04T08:00:00Z") == pilot.when("2026-06-04T10:00:00+02:00") == pilot.when("2026-06-04 08:00")
    files = {k: v.decode("utf-8") for k, v in pilot.example_files().items()}
    rep = pilot.run_shadow_files(files["vendors.csv"], files["changes.csv"],
                                 files["payments.csv"].replace("2026-06-04 08:00", "2026-06-04T08:00:00Z"),
                                 files["callbacks.csv"])
    assert [(d.invoice_no, d.decision) for d in rep.decisions] == [(d.invoice_no, d.decision) for d in report.decisions]


def test_an_amount_that_is_not_a_finite_number_is_refused():
    for text in ("nan", "inf", "-inf", "1e400"):
        with pytest.raises(ValueError, match="not an amount"):
            pilot.to_amount(text)


def test_a_date_or_an_amount_that_cannot_be_read_names_the_file_the_row_and_the_column():
    files = {k: v.decode("utf-8") for k, v in pilot.example_files().items()}

    def with_cell(name: str, row: int, column: str, text: str) -> str:      # row as a spreadsheet numbers it
        lines = files[name].splitlines()
        cells = lines[row - 1].split(",")
        cells[lines[0].split(",").index(column)] = text
        lines[row - 1] = ",".join(cells)
        return "\n".join(lines) + "\n"

    with pytest.raises(ValueError, match=r"^changes.csv, row 3, changed_at: not a date \(expected 2026-10-07 or "
                                         r"2026-10-07 14:05\): ''$"):
        pilot.run_shadow_files(files["vendors.csv"], with_cell("changes.csv", 3, "changed_at", ""),
                               files["payments.csv"], files["callbacks.csv"])
    with pytest.raises(ValueError, match=r"^payments.csv, row 4, amount: not an amount: 'n/a'$"):
        pilot.run_shadow_files(files["vendors.csv"], files["changes.csv"],
                               with_cell("payments.csv", 4, "amount", "n/a"), files["callbacks.csv"])
    with pytest.raises(ValueError, match=r"^callbacks.csv, row 2, at: not a date"):
        pilot.run_shadow_files(files["vendors.csv"], files["changes.csv"], files["payments.csv"],
                               with_cell("callbacks.csv", 2, "at", "07/10/2026"))


def test_credit_notes_bad_ibans_and_double_payments_are_warned_once_each(report):
    files = {k: v.decode("utf-8") for k, v in pilot.example_files().items()}
    lines = files["payments.csv"].splitlines()
    first = lines[1].split(",")
    credit = ",".join(["CN-1", first[1], first[2], "-120.00"] + first[4:])
    broken = ",".join(["INV-9", first[1], first[2], "100.00", "NL17 XXXX !!"] + first[5:])
    payments = "\n".join(lines + [credit, broken, lines[1], ""])
    rep = pilot.run_shadow_files(files["vendors.csv"], files["changes.csv"], payments, files["callbacks.csv"])
    assert len(rep.warnings) == 3
    assert "zero or less" in rep.warnings[0] and "CN-1" in rep.warnings[0]
    assert "IBAN(s) that a bank would refuse" in rep.warnings[1] and "NL17 XXXX !!" in rep.warnings[1]
    assert "paid more than once" in rep.warnings[2] and first[0] in rep.warnings[2]
    assert "CN-1" not in {d.invoice_no for d in rep.decisions}
    assert len(rep.decisions) == len(report.decisions) + 2       # the broken IBAN and the double payment are decided


def test_a_long_export_takes_seconds_and_one_too_long_says_so(monkeypatch):
    import time
    files = {k: v.decode("utf-8") for k, v in pilot.example_files().items()}
    lines = files["payments.csv"].splitlines()
    row = lines[1].split(",")
    many = [lines[0]] + [",".join([f"INV-{i}"] + row[1:]) for i in range(20_000)]
    t0 = time.perf_counter()
    rep = pilot.run_shadow_files(files["vendors.csv"], files["changes.csv"], "\n".join(many) + "\n")
    assert len(rep.decisions) == 20_000 and time.perf_counter() - t0 < 30
    monkeypatch.setattr(pilot, "MAX_ROWS", 100)
    with pytest.raises(ValueError, match=r"payments\.csv: 20,000 rows; a shadow run reads up to 100 rows per file"):
        pilot.run_shadow_files(files["vendors.csv"], files["changes.csv"], "\n".join(many) + "\n")

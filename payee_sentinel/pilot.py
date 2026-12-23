"""A pilot's first step, offline: the agents' rules in shadow mode on three exports from your ERP.

An accounts-payable team can try Payee Sentinel without connecting anything. Export the vendor master, its change log
and the payments of the last months as CSV files into one folder, then run

    python -m payee_sentinel.pilot data/pilot_example            # or your own folder; --out writes the report

and read which payments the agents would have released, sent to a call-back first, or held, and why. With `--out` it
also writes, for each payment run, the SEPA file for the bank (pain.001) with only the released payments: a held
payment is blocked, not just scored, because it is not in the file. Nothing leaves the machine: no Meko, no model, no
network. A demo can run the same on uploaded files (`run_shadow_files`). The weights and thresholds are the agents'
own (`agents.WEIGHTS`, `HOLD_AT`, `STEP_UP_AT`, `BLOCK_BANK_CHANGE_AT`, `LOOKBACK`), and the vendor history goes into
the agents' ledger (`ledger.SqliteLedger`), so the call-back number is the one on file 60 days before each payment
run, as the policy says.

An ERP export shows only part of what the agents see: no portal logins, no emails, no consortium, no shared memory. So
this is the vendor-master and payment agents reading each vendor's ERP history, a floor for what the full product
would catch, not a measurement of it. The pilot that follows, step by step: docs/PILOT.md.

The folder holds (column names in the first row; extra columns are ignored):
- `vendors.csv`: vendor_id, name, country, iban, phone, email (the vendor master today)
- `changes.csv`: vendor_id, field (iban, phone or email), old_value, new_value, changed_at, channel (portal, email,
  phone or erp); optional: holder (the account holder named in a bank change)
- `payments.csv`: invoice_no, vendor_id, run_at, amount, iban; optional: invoice_sender (the address the invoice came from)
- `callbacks.csv`, optional: vendor_id, at, number, result (confirmed, denied or no_answer); optional: number_source
  (file, policy or request: where the clerk took the number)
"""
from __future__ import annotations

import argparse
import csv
import io
import math
import random
import unicodedata
import xml.etree.ElementTree as ET
from bisect import bisect_right
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from .agents import BLOCK_BANK_CHANGE_AT, HOLD_AT, LOOKBACK, STEP_UP_AT, WEIGHTS
from .ledger import FIELDS, SqliteLedger
from .scenario import fictional_iban, iban_is_valid

COLUMNS = {
    "vendors.csv": ("vendor_id", "name", "country", "iban", "phone", "email"),
    "changes.csv": ("vendor_id", "field", "old_value", "new_value", "changed_at", "channel"),
    "payments.csv": ("invoice_no", "vendor_id", "run_at", "amount", "iban"),
    "callbacks.csv": ("vendor_id", "at", "number", "result"),
}
EXAMPLE = Path(__file__).resolve().parents[1] / "data" / "pilot_example"
EXAMPLE_DEBTOR_IBAN = fictional_iban(random.Random(1214), "DE")    # the example payer's: a bank code no bank has
CALLBACK_AS_OF = timedelta(days=60)     # the policy: call the number that was on file 60 days before
DECISIONS = ("hold", "call back first", "release")
MAX_ROWS = 50_000     # per file: a shadow run in the demo answers in seconds; a longer export goes a quarter at a time


NOT_CSV = {b"PK\x03\x04": "an Excel workbook (.xlsx)", b"\xd0\xcf\x11\xe0": "an old Excel workbook (.xls)",
           b"%PDF": "a PDF"}


def as_text(content: bytes, where: str) -> str:
    """An export's bytes as text: UTF-8 (with or without a byte-order mark), UTF-16 as Excel saves «Unicode text», or
    Windows-1252, the code page many Western European ERPs still export in (where a € is the byte 0x80, which is not
    UTF-8). A workbook, a PDF or another binary file gets a message that says what to do, not a decoding error."""
    for magic, what in NOT_CSV.items():
        if content.startswith(magic):
            raise ValueError(f"{where}: this is {what}, not a CSV file: save or export it as CSV")
    if content.startswith((b"\xff\xfe", b"\xfe\xff")):
        encodings = ("utf-16",)
    elif b"\x00" in content:
        encodings = ()                                  # a binary file, or UTF-16 without its byte-order mark
    else:
        encodings = ("utf-8-sig", "cp1252")
    for encoding in encodings:
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            pass
    raise ValueError(f"{where}: not a text file in UTF-8, UTF-16 or Windows-1252: export it as CSV")


def rows_from(name: str, content, where: str | None = None) -> list[dict]:
    """The rows of one export (text, bytes or an open file, such as an upload), every required column checked.

    Commas, semicolons or tabs between columns, as spreadsheets in different countries save them, in the encodings
    of `as_text`; a missing column names the file and the column."""
    if hasattr(content, "read"):
        content = content.read()
    if isinstance(content, bytes):
        content = as_text(content, where or name)
    text = content.lstrip("﻿")
    first = text.splitlines()[0] if text.strip() else ""
    delimiter = max(",;\t", key=first.count) if first else ","
    rows = [{(k or "").strip(): (v or "").strip() for k, v in row.items() if k is not None}
            for row in csv.DictReader(io.StringIO(text), delimiter=delimiter)]
    header = [h.strip() for h in next(csv.reader([first], delimiter=delimiter))] if first else []
    missing = [c for c in COLUMNS[name] if c not in header]
    if missing:
        raise ValueError(f"{where or name}: missing column(s) {', '.join(missing)}")
    return rows


def read(folder: Path, name: str, optional: bool = False) -> list[dict]:
    """The rows of one export in a folder (see `rows_from`)."""
    path = folder / name
    if not path.exists():
        if optional:
            return []
        raise FileNotFoundError(f"{path}: missing (needed: {', '.join(COLUMNS[name])})")
    return rows_from(name, path.read_bytes(), str(path))


def when(text: str) -> datetime:
    """ISO dates or date-times, as most ERPs export them (`2026-10-07` or `2026-10-07 14:05`). One with a time zone
    (`2026-10-07T14:05:00Z`, `+01:00`) is read in UTC, so that every date compares with every other."""
    try:
        t = datetime.fromisoformat(text.replace("T", " ").strip())
    except ValueError:
        raise ValueError(f"not a date (expected 2026-10-07 or 2026-10-07 14:05): {text!r}") from None
    return t.astimezone(timezone.utc).replace(tzinfo=None) if t.tzinfo is not None else t


def to_amount(text: str) -> float:
    """1234.56, 1234,56, 1,234.56 or 1.234,56: the last separator is the decimal one."""
    s = text.replace(" ", "").replace(" ", "")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        x = float(s)
    except ValueError:
        raise ValueError(f"not an amount: {text!r}") from None
    if not math.isfinite(x):
        raise ValueError(f"not an amount: {text!r}")
    return x


DATES = {"changes.csv": ("changed_at",), "payments.csv": ("run_at",), "callbacks.csv": ("at",)}
AMOUNTS = {"payments.csv": ("amount",)}


def readable(name: str, rows: list[dict]) -> None:
    """Every date and amount of one export, read before anything else, so that one that cannot be read names the file,
    the row (as a spreadsheet numbers it: the header is row 1) and the column."""
    columns = [(c, when) for c in DATES.get(name, ())] + [(c, to_amount) for c in AMOUNTS.get(name, ())]
    for row, r in enumerate(rows, start=2):
        for column, read_as in columns:
            try:
                read_as(r[column])
            except ValueError as e:
                raise ValueError(f"{name}, row {row}, {column}: {e}") from None


def iban_looks_valid(text: str) -> bool:
    """As a bank would take it: two letters, two check digits, then letters and digits, 15 to 34 in all, mod 97."""
    s = "".join(text.split()).upper()
    return (15 <= len(s) <= 34 and s.isascii() and s.isalnum() and s[:2].isalpha() and s[2:4].isdigit()
            and iban_is_valid(s))


def some(items: list[str], n: int = 3) -> str:
    """The first few of a list, for a warning: «A, B, C and 7 more»."""
    return ", ".join(items[:n]) + (f" and {len(items) - n} more" if len(items) > n else "")


def squash(s: str) -> str:
    return "".join(s.split()).upper()


@dataclass
class Signal:
    type: str
    at: datetime
    detail: str

    @property
    def weight(self) -> int:
        return WEIGHTS[self.type]


@dataclass
class Decision:
    invoice_no: str
    vendor_id: str
    vendor: str
    run_at: datetime
    amount: float
    iban: str
    decision: str
    risk: int
    reasons: list[str]
    details: list[str]
    callback_number: str | None = None
    callback_note: str = ""


@dataclass
class Report:
    decisions: list[Decision]
    blocked_changes: list[dict]
    warnings: list[str]
    vendors: int
    changes: int
    period: tuple[datetime, datetime] | None
    ledger_queries: int = 0
    by: dict = field(default_factory=dict)

    def count(self, decision: str) -> int:
        return sum(1 for d in self.decisions if d.decision == decision)

    def amount(self, decision: str) -> float:
        return sum(d.amount for d in self.decisions if d.decision == decision)


def risk_of(signals: list[Signal]) -> tuple[int, list[str]]:
    """The agents' sum (`agents.risk_of`): each signal type counts once, whatever the repeats."""
    types = sorted({s.type for s in signals}, key=lambda t: (-WEIGHTS[t], t))
    return sum(WEIGHTS[t] for t in types), types


def run_shadow(folder: Path | str) -> Report:
    """The shadow run on a folder of exports (`vendors.csv`, `changes.csv`, `payments.csv`, optional `callbacks.csv`)."""
    folder = Path(folder)
    return run_rows(read(folder, "vendors.csv"), read(folder, "changes.csv"), read(folder, "payments.csv"),
                    read(folder, "callbacks.csv", optional=True))


def run_shadow_files(vendors, changes, payments, callbacks=None) -> Report:
    """The same run on the exports' contents: text, bytes or open files, such as files uploaded to the demo.

    Raises ValueError, with a message to show as it is, when a column, a date or an amount cannot be read."""
    return run_rows(rows_from("vendors.csv", vendors), rows_from("changes.csv", changes),
                    rows_from("payments.csv", payments),
                    rows_from("callbacks.csv", callbacks) if callbacks is not None else [])


def example_files() -> dict[str, bytes]:
    """The invented example's four exports, by file name (for a demo that offers to try it)."""
    return {p.name: p.read_bytes() for p in sorted(EXAMPLE.glob("*.csv"))}


def run_rows(vendor_rows: list[dict], change_rows: list[dict], payment_rows: list[dict],
             callback_rows: list[dict]) -> Report:
    for name, rows in (("vendors.csv", vendor_rows), ("changes.csv", change_rows), ("payments.csv", payment_rows),
                       ("callbacks.csv", callback_rows)):
        if len(rows) > MAX_ROWS:
            raise ValueError(f"{name}: {len(rows):,} rows; a shadow run reads up to {MAX_ROWS:,} rows per file: "
                             f"export a quarter at a time")
        readable(name, rows)
    vendors = {r["vendor_id"]: r for r in vendor_rows}
    changes = sorted(change_rows, key=lambda r: when(r["changed_at"]))
    payments = sorted(payment_rows, key=lambda r: (when(r["run_at"]), r["invoice_no"]))
    callbacks = sorted(callback_rows, key=lambda r: when(r["at"]))
    warnings = []
    for r in changes + payments + callbacks:
        if r["vendor_id"] not in vendors:
            warnings.append(f"vendor {r['vendor_id']} is in the exports but not in vendors.csv: its rows are skipped")
    known = lambda rows: [r for r in rows if r["vendor_id"] in vendors]  # noqa: E731
    changes, payments, callbacks = known(changes), known(payments), known(callbacks)
    for r in changes:
        if r["field"] not in FIELDS:
            warnings.append(f"changes.csv: field {r['field']!r} for vendor {r['vendor_id']} is not one of "
                            f"{', '.join(FIELDS)}: skipped")
    changes = [r for r in changes if r["field"] in FIELDS]
    # What a bank would refuse, or a person should look at, before reading the rules' decisions.
    not_paid = [p for p in payments if to_amount(p["amount"]) <= 0]
    if not_paid:
        warnings.append(f"payments.csv: {len(not_paid)} row(s) with an amount of zero or less, such as credit notes, "
                        f"are not payments and are skipped: {some([p['invoice_no'] for p in not_paid])}")
        payments = [p for p in payments if to_amount(p["amount"]) > 0]
    for name, rows, key in (("vendors.csv", list(vendors.values()), "iban"),
                            ("changes.csv", [r for r in changes if r["field"] == "iban"], "new_value"),
                            ("payments.csv", payments, "iban")):
        bad = [r[key] for r in rows if not iban_looks_valid(r[key])]
        if bad:
            warnings.append(f"{name}: {len(bad)} IBAN(s) that a bank would refuse (letters, length or check digits): "
                            f"{some([repr(b) for b in bad])}")
    seen: dict[tuple[str, str], int] = {}
    for p in payments:
        seen[p["vendor_id"], p["invoice_no"]] = seen.get((p["vendor_id"], p["invoice_no"]), 0) + 1
    twice = [f"{inv} ({vid})" for (vid, inv), n in seen.items() if n > 1]
    if twice:
        warnings.append(f"payments.csv: {len(twice)} invoice(s) paid more than once to the same vendor; check for a "
                        f"double payment: {some(twice)}")

    # The vendor master as it was before the first change in the log, then every change in order, into the ledger.
    start = {vid: dict(v) for vid, v in vendors.items()}
    for r in reversed(changes):
        start[r["vendor_id"]][r["field"]] = r["old_value"]
    times = [when(r["changed_at"]) for r in changes] + [when(r["run_at"]) for r in payments]
    first = min(times) if times else datetime(2000, 1, 1)
    ledger = SqliteLedger("pilot")
    ledger.setup({vid: SimpleNamespace(id=vid, **{k: v[k] for k in ("name", "country", "iban", "phone", "email")})
                  for vid, v in start.items()}, first - timedelta(days=365))
    for r in changes:
        ledger.contact_changed(r["vendor_id"], r["field"], r["new_value"], when(r["changed_at"]),
                               f"change log ({r['channel'] or 'unknown channel'})")
    for vid, v in vendors.items():
        for f in FIELDS:
            if squash(ledger.value_now(vid, f) or "") != squash(v[f]):
                warnings.append(f"vendor {vid}: the change log does not explain today's {f} in vendors.csv")

    # What each vendor showed, as the agents' signal types.
    shown: dict[str, list[Signal]] = {vid: [] for vid in vendors}
    phone_set: dict[str, list[tuple[str, datetime]]] = {vid: [] for vid in vendors}
    for r in changes:
        vid, at, channel, new = r["vendor_id"], when(r["changed_at"]), r["channel"].lower(), r["new_value"]
        v, sig = vendors[vid], shown[vid]
        if r["field"] == "iban":
            if new[:2].upper() != v["country"].upper():
                sig.append(Signal("bank.foreign_iban", at, f"new IBAN in {new[:2].upper()}, vendor in {v['country']}"))
            if r.get("holder") and squash(r["holder"]) != squash(v["name"]):
                sig.append(Signal("bank.holder_mismatch", at, f"account holder {r['holder']!r}"))
            if channel == "email":
                sig.append(Signal("email.bank_change_request", at, "bank change asked for by email"))
        else:
            if r["field"] == "phone":
                sig.append(Signal("contact.phone_changed", at, f"phone changed to {new}"))
                phone_set[vid].append((squash(new), at))
            if channel == "portal":
                sig.append(Signal("portal.contact_change", at, f"{r['field']} changed in the supplier portal"))
    for r in callbacks:
        vid, at = r["vendor_id"], when(r["at"])
        if r["result"].lower() == "denied":
            shown[vid].append(Signal("bank.callback_denied", at, "the vendor denied the change when called back"))
        if r.get("number_source", "").lower() == "request":
            shown[vid].append(Signal("bank.callback_to_unverified_number", at,
                                     f"the call-back went to {r['number']}, taken from the request"))
        recent = [t for n, t in phone_set[vid] if n == squash(r["number"]) and at - LOOKBACK < t <= at]
        if recent:
            shown[vid].append(Signal("bank.callback_to_recently_changed_phone", at,
                                     f"the call-back went to {r['number']}, put on file on {recent[-1]:%d %b}"))

    def window(vid: str, now: datetime) -> list[Signal]:
        return [s for s in shown[vid] if now - LOOKBACK < s.at <= now]

    # The vendor-master agent: a bank change it would have blocked, judged when its call-back (or the change) came.
    blocked = []
    for r in [c for c in changes if c["field"] == "iban"]:
        vid, at = r["vendor_id"], when(r["changed_at"])
        later = [when(c["at"]) for c in callbacks if c["vendor_id"] == vid and at <= when(c["at"]) <= at + LOOKBACK]
        decided = later[0] if later else at
        risk, reasons = risk_of(window(vid, decided))
        if risk >= BLOCK_BANK_CHANGE_AT:
            blocked.append(dict(vendor_id=vid, vendor=vendors[vid]["name"], changed_at=at, new_iban=r["new_value"],
                                risk=risk, reasons=reasons))

    # The payment agent, run by run (each vendor's bank changes in date order, and a running total of its amounts, so
    # that a long export takes seconds, not minutes).
    decisions, paid = [], {vid: {squash(start[vid]["iban"])} for vid in vendors}
    totals: dict[str, list[float]] = {vid: [0.0, 0] for vid in vendors}
    bank_changed: dict[str, list[datetime]] = {vid: [] for vid in vendors}
    for c in changes:
        if c["field"] == "iban":
            bank_changed[c["vendor_id"]].append(when(c["changed_at"]))
    for p in payments:
        vid, run, iban, amount = p["vendor_id"], when(p["run_at"]), p["iban"], to_amount(p["amount"])
        v, own = vendors[vid], []
        before = bisect_right(bank_changed[vid], run)
        changed_at = bank_changed[vid][before - 1] if before else None
        if changed_at and run - changed_at <= LOOKBACK:
            own.append(Signal("pay.recent_bank_change", run, f"bank details changed on {changed_at:%d %b}"))
        if squash(iban) not in paid[vid]:
            own.append(Signal("pay.first_payment_new_iban", run, f"first payment to {iban}"))
        total, n = totals[vid]
        if n >= 3 and amount > 2 * total / n:
            own.append(Signal("pay.amount_unusual", run, f"{amount:,.2f} EUR is over twice the usual"))
        sender, on_file = p.get("invoice_sender", ""), ledger.value_as_of(vid, "email", run) or ""
        if sender and "@" in on_file and sender.split("@")[-1].lower() != on_file.split("@")[-1].lower():
            own.append(Signal("pay.invoice_sender_mismatch", run, f"invoice came from {sender}, not {on_file}"))
        risk, reasons = risk_of(window(vid, run) + own)
        recent_change = changed_at is not None and run - changed_at <= LOOKBACK
        verdict = "hold" if risk >= HOLD_AT else "call back first" if risk >= STEP_UP_AT and recent_change else "release"
        d = Decision(p["invoice_no"], vid, v["name"], run, amount, iban, verdict, risk, reasons,
                     [f"{s.type}: {s.detail}" for s in window(vid, run) + own])
        if verdict != "release":
            as_of = run - CALLBACK_AS_OF
            d.callback_number = ledger.value_as_of(vid, "phone", as_of)
            today = ledger.value_now(vid, "phone")
            if d.callback_number and today and squash(today) != squash(d.callback_number):
                d.callback_note = f"not today's {today}, put on file after {as_of:%d %b}"
        decisions.append(d)
        paid[vid].add(squash(iban))
        totals[vid][0] += amount
        totals[vid][1] += 1
    period = (min(d.run_at for d in decisions), max(d.run_at for d in decisions)) if decisions else None
    return Report(decisions, blocked, warnings, len(vendors), len(changes), period, len(ledger.queries))


def eur(x: float) -> str:
    return f"EUR {x:,.2f}"                  # not «€»: a Windows console may not print it


def to_markdown(rep: Report) -> str:
    lines = ["# Shadow run of Payee Sentinel's payment rules on your ERP exports", ""]
    if rep.period:
        lines.append(f"{len(rep.decisions)} payments to {rep.vendors} vendors, {rep.period[0]:%d %b %Y} to "
                     f"{rep.period[1]:%d %b %Y}; {rep.changes} vendor-master changes. Rules and weights: the agents' own "
                     f"(hold at risk {HOLD_AT}, call back at {STEP_UP_AT} after a bank change in the last "
                     f"{LOOKBACK.days} days). Nothing left this machine.")
    lines += ["", "| Decision | Payments | Amount |", "|---|---|---|"]
    lines += [f"| {d} | {rep.count(d)} | {eur(rep.amount(d))} |" for d in DECISIONS]
    flagged = [d for d in rep.decisions if d.decision != "release"]
    if flagged:
        lines += ["", "## Payments the agents would have stopped or checked first", ""]
        for d in flagged:
            lines.append(f"- **{d.decision}**: invoice {d.invoice_no}, {d.vendor} ({d.vendor_id}), run of "
                         f"{d.run_at:%d %b %Y}, {eur(d.amount)} to {d.iban}. Risk {d.risk}: {', '.join(d.reasons)}.")
            if d.callback_number:
                lines.append(f"  - Call back {d.callback_number}, the number on file 60 days before the run"
                             + (f" ({d.callback_note})." if d.callback_note else "."))
            lines += [f"  - {x}" for x in d.details]
    if rep.blocked_changes:
        lines += ["", "## Bank changes the vendor-master agent would have blocked", ""]
        lines += [f"- {b['vendor']} ({b['vendor_id']}), {b['changed_at']:%d %b %Y}: new IBAN {b['new_iban']}, risk "
                  f"{b['risk']} ({', '.join(b['reasons'])})." for b in rep.blocked_changes]
    if rep.warnings:
        lines += ["", "## Data to check", ""] + [f"- {w}" for w in rep.warnings]
    lines += ["", "What an ERP export cannot show (portal logins, emails, other companies' cases) is what the agents "
              "add through Meko's shared memory: this run is a floor, not a measurement. Next steps: docs/PILOT.md."]
    return "\n".join(lines) + "\n"


def runs(rep: Report) -> list[datetime]:
    return sorted({d.run_at for d in rep.decisions})


def held_back(rep: Report, run_at: datetime | None = None) -> list[Decision]:
    """The payments of a run (the latest by default) that stay out of the bank file: held, or waiting for a call-back."""
    run_at = run_at or max(runs(rep))
    return [d for d in rep.decisions if d.run_at == run_at and d.decision != "release"]


def decisions_table(rep: Report) -> list[dict]:
    """One row per payment, for a table on screen."""
    return [dict(run=f"{d.run_at:%Y-%m-%d}", invoice=d.invoice_no, vendor=d.vendor, amount=round(d.amount, 2),
                 iban=d.iban, decision=d.decision, risk=d.risk, reasons=", ".join(d.reasons),
                 call_back=d.callback_number or "") for d in rep.decisions]


SEPA_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789/-?:().,'+ ")


def sepa_text(s: str, limit: int = 70) -> str:
    """Names in the Latin characters every SEPA bank accepts (ß becomes ss, é becomes e), cut to the field's length."""
    s = unicodedata.normalize("NFKD", s.replace("ß", "ss").replace("Æ", "AE").replace("æ", "ae").replace("Ø", "O")
                              .replace("ø", "o").replace("&", "+"))
    return "".join(c for c in s if c in SEPA_CHARS)[:limit].strip()


def bank_file(rep: Report, run_at: datetime | None = None, debtor_name: str = "Hallberg Components GmbH",
              debtor_iban: str = "") -> str:
    """The SEPA credit-transfer file (ISO 20022 pain.001.001.03) for one payment run, the latest by default, with only
    the payments the agents released. A held payment, or one waiting for its call-back, is not in it: it cannot reach
    the bank by mistake. `debtor_iban` is the paying company's account (the example's has a bank code no bank has)."""
    run_at = run_at or max(runs(rep))
    paid = [d for d in rep.decisions if d.run_at == run_at and d.decision == "release"]
    total = f"{sum(round(d.amount, 2) for d in paid):.2f}"
    ns = "urn:iso:std:iso:20022:tech:xsd:pain.001.001.03"
    el = lambda parent, tag, text=None, **attrs: _el(parent, tag, text, attrs)  # noqa: E731
    doc = ET.Element("Document", xmlns=ns)
    root = el(doc, "CstmrCdtTrfInitn")
    hdr = el(root, "GrpHdr")
    el(hdr, "MsgId", f"PS-{run_at:%Y%m%d-%H%M}")
    el(hdr, "CreDtTm", f"{run_at:%Y-%m-%dT%H:%M:%S}")
    el(hdr, "NbOfTxs", str(len(paid)))
    el(hdr, "CtrlSum", total)
    el(el(hdr, "InitgPty"), "Nm", sepa_text(debtor_name))
    pmt = el(root, "PmtInf")
    el(pmt, "PmtInfId", f"RUN-{run_at:%Y%m%d}")
    el(pmt, "PmtMtd", "TRF")
    el(pmt, "NbOfTxs", str(len(paid)))
    el(pmt, "CtrlSum", total)
    el(el(el(pmt, "PmtTpInf"), "SvcLvl"), "Cd", "SEPA")
    el(pmt, "ReqdExctnDt", f"{run_at:%Y-%m-%d}")
    el(el(pmt, "Dbtr"), "Nm", sepa_text(debtor_name))
    el(el(el(pmt, "DbtrAcct"), "Id"), "IBAN", squash(debtor_iban or EXAMPLE_DEBTOR_IBAN))
    el(el(el(el(pmt, "DbtrAgt"), "FinInstnId"), "Othr"), "Id", "NOTPROVIDED")
    el(pmt, "ChrgBr", "SLEV")
    for d in paid:
        tx = el(pmt, "CdtTrfTxInf")
        el(el(tx, "PmtId"), "EndToEndId", sepa_text(d.invoice_no, 35))
        el(el(tx, "Amt"), "InstdAmt", f"{d.amount:.2f}", Ccy="EUR")
        el(el(tx, "Cdtr"), "Nm", sepa_text(d.vendor))
        el(el(el(tx, "CdtrAcct"), "Id"), "IBAN", squash(d.iban))
        el(el(tx, "RmtInf"), "Ustrd", sepa_text(f"Invoice {d.invoice_no}", 140))
    ET.indent(doc)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(doc, encoding="unicode") + "\n"


def _el(parent, tag, text, attrs):
    e = ET.SubElement(parent, tag, attrs)
    if text is not None:
        e.text = text
    return e


def write(rep: Report, out: Path, debtor_name: str = "Hallberg Components GmbH", debtor_iban: str = "") -> None:
    """The report, one row per payment, and for each payment run the bank file without the payments held back."""
    out.mkdir(parents=True, exist_ok=True)
    (out / "pilot_report.md").write_text(to_markdown(rep), encoding="utf-8", newline="\n")
    (out / "bank").mkdir(exist_ok=True)
    for run in runs(rep):
        (out / "bank" / f"pain001_{run:%Y-%m-%d}.xml").write_text(bank_file(rep, run, debtor_name, debtor_iban),
                                                                  encoding="utf-8", newline="\n")
    with (out / "held_back.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["run_at", "invoice_no", "vendor_id", "amount", "iban", "decision", "risk", "reasons",
                    "callback_number"])
        for run in runs(rep):
            for d in held_back(rep, run):
                w.writerow([d.run_at.isoformat(sep=" "), d.invoice_no, d.vendor_id, f"{d.amount:.2f}", d.iban,
                            d.decision, d.risk, " ".join(d.reasons), d.callback_number or ""])
    with (out / "pilot_decisions.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["invoice_no", "vendor_id", "run_at", "amount", "iban", "decision", "risk", "reasons",
                    "callback_number"])
        for d in rep.decisions:
            w.writerow([d.invoice_no, d.vendor_id, d.run_at.isoformat(sep=" "), f"{d.amount:.2f}", d.iban, d.decision,
                        d.risk, " ".join(d.reasons), d.callback_number or ""])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Shadow run of the payment agents' rules on ERP exports (offline).")
    ap.add_argument("folder", type=Path, help="folder with vendors.csv, changes.csv, payments.csv [, callbacks.csv]")
    ap.add_argument("--out", type=Path, help="write pilot_report.md, pilot_decisions.csv, held_back.csv and, per "
                                              "payment run, bank/pain001_<date>.xml here")
    ap.add_argument("--debtor-name", default="Hallberg Components GmbH", help="the paying company, for the bank files")
    ap.add_argument("--debtor-iban", default="", help="its account (default: the example's, which no bank has)")
    args = ap.parse_args(argv)
    rep = run_shadow(args.folder)
    if args.out:
        write(rep, args.out, args.debtor_name, args.debtor_iban)
        print(f"wrote the report, the decisions and {len(runs(rep))} bank files (without the payments held back) "
              f"to {args.out}")
    else:
        print(to_markdown(rep), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

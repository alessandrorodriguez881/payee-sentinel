"""A pilot's first step, offline: the agents' rules in shadow mode on three exports from your ERP.

An accounts-payable team can try Payee Sentinel without connecting anything. Export the vendor master, its change log
and the payments of the last months as CSV files into one folder, then run

    python -m payee_sentinel.pilot data/pilot_example            # or your own folder; --out writes the report

and read which payments the agents would have released, sent to a call-back first, or held, and why. Nothing leaves
the machine: no Meko, no model, no network. The weights and thresholds are the agents' own (`agents.WEIGHTS`,
`HOLD_AT`, `STEP_UP_AT`, `BLOCK_BANK_CHANGE_AT`, `LOOKBACK`), and the vendor history goes into the agents' ledger
(`ledger.SqliteLedger`), so the call-back number is the one on file 60 days before each payment run, as the policy says.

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
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean
from types import SimpleNamespace

from .agents import BLOCK_BANK_CHANGE_AT, HOLD_AT, LOOKBACK, STEP_UP_AT, WEIGHTS
from .ledger import FIELDS, SqliteLedger

COLUMNS = {
    "vendors.csv": ("vendor_id", "name", "country", "iban", "phone", "email"),
    "changes.csv": ("vendor_id", "field", "old_value", "new_value", "changed_at", "channel"),
    "payments.csv": ("invoice_no", "vendor_id", "run_at", "amount", "iban"),
    "callbacks.csv": ("vendor_id", "at", "number", "result"),
}
CALLBACK_AS_OF = timedelta(days=60)     # the policy: call the number that was on file 60 days before
DECISIONS = ("hold", "call back first", "release")


def read(folder: Path, name: str, optional: bool = False) -> list[dict]:
    """The rows of one export, with every required column checked; a missing column names the file and the column."""
    path = folder / name
    if not path.exists():
        if optional:
            return []
        raise FileNotFoundError(f"{path}: missing (needed: {', '.join(COLUMNS[name])})")
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = [{(k or "").strip(): (v or "").strip() for k, v in row.items()} for row in csv.DictReader(f)]
        header = rows[0].keys() if rows else set()
    missing = [c for c in COLUMNS[name] if rows and c not in header]
    if missing:
        raise ValueError(f"{path}: missing column(s) {', '.join(missing)}")
    return rows


def when(text: str) -> datetime:
    """ISO dates or date-times, as most ERPs export them (`2026-10-07` or `2026-10-07 14:05`)."""
    return datetime.fromisoformat(text.replace("T", " ").strip())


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
    folder = Path(folder)
    vendors = {r["vendor_id"]: r for r in read(folder, "vendors.csv")}
    changes = sorted(read(folder, "changes.csv"), key=lambda r: when(r["changed_at"]))
    payments = sorted(read(folder, "payments.csv"), key=lambda r: (when(r["run_at"]), r["invoice_no"]))
    callbacks = sorted(read(folder, "callbacks.csv", optional=True), key=lambda r: when(r["at"]))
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

    # The payment agent, run by run.
    decisions, paid = [], {vid: {squash(start[vid]["iban"])} for vid in vendors}
    amounts: dict[str, list[float]] = {vid: [] for vid in vendors}
    for p in payments:
        vid, run, iban, amount = p["vendor_id"], when(p["run_at"]), p["iban"], float(p["amount"])
        v, own = vendors[vid], []
        bank_changes = [when(c["changed_at"]) for c in changes
                        if c["vendor_id"] == vid and c["field"] == "iban" and when(c["changed_at"]) <= run]
        changed_at = bank_changes[-1] if bank_changes else None
        if changed_at and run - changed_at <= LOOKBACK:
            own.append(Signal("pay.recent_bank_change", run, f"bank details changed on {changed_at:%d %b}"))
        if squash(iban) not in paid[vid]:
            own.append(Signal("pay.first_payment_new_iban", run, f"first payment to {iban}"))
        if len(amounts[vid]) >= 3 and amount > 2 * mean(amounts[vid]):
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
        amounts[vid].append(amount)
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


def write(rep: Report, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "pilot_report.md").write_text(to_markdown(rep), encoding="utf-8", newline="\n")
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
    ap.add_argument("--out", type=Path, help="write pilot_report.md and pilot_decisions.csv here")
    args = ap.parse_args(argv)
    rep = run_shadow(args.folder)
    if args.out:
        write(rep, args.out)
        print(f"wrote {args.out / 'pilot_report.md'} and {args.out / 'pilot_decisions.csv'}")
    else:
        print(to_markdown(rep), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

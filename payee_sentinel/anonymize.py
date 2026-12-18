"""Anonymize a folder of ERP exports before a shadow run is shared: the same decisions, no real name, IBAN or contact.

    python -m payee_sentinel.anonymize <your folder> <out folder>      # then: python -m payee_sentinel.pilot <out folder>

It reads the files of `payee_sentinel/pilot.py` (`vendors.csv`, `changes.csv`, `payments.csv`, optional
`callbacks.csv`) and writes them again with every name, IBAN, phone number, e-mail address, vendor id and invoice
number replaced by a stand-in: the same stand-in in every file, so the rules see the same changes, call-backs and
senders. What the rules read stays as it is: the countries (and each IBAN's first two letters), the dates and times,
the channels, the call-back results and the amounts (or every amount times one factor, with `--scale`). A stand-in IBAN
keeps its country and length and has valid check digits around a bank code of zeros, which no bank has; one with bad
check digits stays bad, so the run still warns about it. Columns the pilot does not read are left out.

The key from each stand-in back to the real value is written next to the out folder, not in it: keep the key, share
only the folder. At the end the shadow run goes over both folders and must give every payment the same decision.
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

from . import pilot
from .scenario import iban_is_valid

OPTIONAL = {"changes.csv": ("holder",), "payments.csv": ("invoice_sender",), "callbacks.csv": ("number_source",)}


class StandIns:
    """One kind of value (IBANs, phones…): each distinct value, as the pilot compares it, gets the next stand-in."""

    def __init__(self, kind: str, make, key=pilot.squash):
        self.kind, self.make, self.key, self.seen = kind, make, key, {}

    def __call__(self, value: str) -> str:
        k = self.key(value)
        if not k:
            return value
        if k not in self.seen:
            self.seen[k] = (self.make(value, len(self.seen) + 1), value)
        return self.seen[k][0]


def iban_stand_in(iban: str, n: int) -> str:
    s = pilot.squash(iban)
    country, bban = s[:2], str(n).rjust(max(len(s), 15) - 4, "0")      # a bank code of zeros: no bank has one
    if not pilot.iban_looks_valid(s):
        return f"{country}00{bban}"                                       # check digits 00 are never valid
    check = 98 - int("".join(str(int(c, 36)) for c in bban + country + "00")) % 97
    stand_in = f"{country}{check:02d}{bban}"
    assert iban_is_valid(stand_in)
    return stand_in


def anonymize(folder: Path, out: Path, scale: float = 1.0) -> dict[str, StandIns]:
    files = {name: pilot.read(folder, name, optional=name == "callbacks.csv") for name in pilot.COLUMNS}
    maps = dict(vendor=StandIns("vendor_id", lambda v, n: f"V{n:04d}", key=str.strip),
                name=StandIns("name", lambda v, n: f"Supplier {n:04d}"),
                holder=StandIns("holder", lambda v, n: f"Account holder {n:04d}"),
                iban=StandIns("iban", iban_stand_in),
                phone=StandIns("phone", lambda v, n: f"PHONE-{n:04d}"),
                email=StandIns("email", lambda v, n: f"contact-{n:04d}@example.invalid"),
                invoice=StandIns("invoice_no", lambda v, n: f"INV-{n:06d}", key=str.strip),
                other=StandIns("other", lambda v, n: f"VALUE-{n:04d}"))
    for v in files["vendors.csv"]:                     # vendors first, so their stand-ins follow the vendor master
        maps["vendor"](v["vendor_id"])
        maps["name"](v["name"])

    def holder(text: str) -> str:                      # the vendor's own name keeps the vendor's stand-in
        return maps["name"](text) if pilot.squash(text) in maps["name"].seen else maps["holder"](text)

    def amount(text: str) -> str:
        return text if scale == 1 else f"{pilot.to_amount(text) * scale:.2f}"

    def field_value(field: str, text: str) -> str:
        return maps[field](text) if field in ("iban", "phone", "email") else maps["other"](text)

    rewrite = {
        "vendors.csv": lambda r: dict(r, vendor_id=maps["vendor"](r["vendor_id"]), name=maps["name"](r["name"]),
                                      iban=maps["iban"](r["iban"]), phone=maps["phone"](r["phone"]),
                                      email=maps["email"](r["email"])),
        "changes.csv": lambda r: dict(r, vendor_id=maps["vendor"](r["vendor_id"]),
                                      old_value=field_value(r["field"].strip().lower(), r["old_value"]),
                                      new_value=field_value(r["field"].strip().lower(), r["new_value"]),
                                      **({"holder": holder(r["holder"])} if r.get("holder") else {})),
        "payments.csv": lambda r: dict(r, invoice_no=maps["invoice"](r["invoice_no"]),
                                       vendor_id=maps["vendor"](r["vendor_id"]), amount=amount(r["amount"]),
                                       iban=maps["iban"](r["iban"]),
                                       **({"invoice_sender": maps["email"](r["invoice_sender"])}
                                          if r.get("invoice_sender") else {})),
        "callbacks.csv": lambda r: dict(r, vendor_id=maps["vendor"](r["vendor_id"]), number=maps["phone"](r["number"])),
    }
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in files.items():
        if name == "callbacks.csv" and not rows:
            continue
        columns = list(pilot.COLUMNS[name]) + [c for c in OPTIONAL.get(name, ()) if any(c in r for r in rows)]
        with open(out / name, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, columns, extrasaction="ignore")
            w.writeheader()
            w.writerows(rewrite[name](r) for r in rows)
    return maps


def write_key(maps: dict[str, StandIns], path: Path) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["kind", "stand_in", "real_value"])
        for m in maps.values():
            w.writerows([m.kind, stand_in, real] for stand_in, real in m.seen.values())


def same_decisions(folder: Path, out: Path, maps: dict[str, StandIns]) -> tuple[pilot.Report, list[str]]:
    """The shadow run on both folders: every payment, in the same order, with the same decision and risk."""
    a, b = pilot.run_shadow(folder), pilot.run_shadow(out)
    invoice = {k: v[0] for k, v in maps["invoice"].seen.items()}
    differ = [f"{x.invoice_no}: {x.decision} (risk {x.risk}) became {y.decision} (risk {y.risk})"
              for x, y in zip(a.decisions, b.decisions)
              if (invoice[x.invoice_no.strip()], x.decision, x.risk) != (y.invoice_no, y.decision, y.risk)]
    if len(a.decisions) != len(b.decisions) or len(a.blocked_changes) != len(b.blocked_changes):
        differ.append(f"{len(a.decisions)} payments and {len(a.blocked_changes)} blocked changes became "
                      f"{len(b.decisions)} and {len(b.blocked_changes)}")
    return b, differ


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folder", type=Path, help="the exports: vendors.csv, changes.csv, payments.csv, callbacks.csv")
    ap.add_argument("out", type=Path, help="a new folder for the anonymized copy (the one to share)")
    ap.add_argument("--scale", type=float, default=1.0, help="multiply every amount by this (default: keep them)")
    ap.add_argument("--key", type=Path, help="where the key goes (default: <out>_key.csv, next to the out folder)")
    args = ap.parse_args(argv)
    if args.out.exists() and any(args.out.iterdir()):
        ap.error(f"{args.out} is not empty: give a new folder")
    key = args.key or args.out.parent / f"{args.out.name}_key.csv"
    if key.resolve().parent == args.out.resolve():
        ap.error("the key must not go inside the folder you share")
    maps = anonymize(args.folder, args.out, args.scale)
    write_key(maps, key)
    rep, differ = same_decisions(args.folder, args.out, maps)
    print(f"Anonymized copy: {args.out} ({rep.vendors} vendors, {rep.changes} changes, {len(rep.decisions)} payments).")
    print(f"Key, to keep and not to share: {key}")
    if differ:
        print("The decisions differ, so do not use this copy:\n  " + "\n  ".join(differ[:10]))
        return 1
    print(f"Same decisions on all {len(rep.decisions)} payments: hold {rep.count('hold')}, call back first "
          f"{rep.count('call back first')}, release {rep.count('release')}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

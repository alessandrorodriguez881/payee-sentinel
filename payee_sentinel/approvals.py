"""A person's approval of a payment, bound to the exact payment it approves (added on 2026-12-15).

When a person approves a payment, the approval is signed with the approver's own Ed25519 key (`signing.py`) over these
fields and nothing else: `kind` ("payment_approval"), the company that pays, the supplier (`vendor`), the IBAN (in
capitals, without spaces), the amount in whole cents, the currency, the approver and the time of the approval (`at`).
Before the bank file is written, the signature is checked again, against the payment as it stands then (`approved`).
If the supplier, the IBAN, the amount, the currency or the company changed after the approval, or the signature is not
by the key the company registered for that approver, the check fails: the payment stays out of the bank file and goes
back to a person (`bank_file`).

The approver's key stays with the approver, out of Meko and out of the system that holds the payment instructions, so
whoever can edit an instruction cannot sign it again. The signature binds what the person approved: a bank change made
before the approval, which the person would approve unawares, is what the agents are for. Only the payments that needed
a person are checked here; the ones the rules released go into the bank file as they are. The demo's keys come from the
public seed in `signing.py`.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from fractions import Fraction
import re

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .signing import canonical, sign, verify

KIND = "payment_approval"
IBAN_FORM = re.compile(r"[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}")       # ISO 13616: 15 to 34 letters and digits
CURRENCY_FORM = re.compile(r"[A-Z]{3}")                           # ISO 4217


def normal_iban(value: str) -> str:
    """One spelling per IBAN: without spaces and in capitals. Anything else raises ValueError, including a letter or
    digit outside ASCII (a Turkish dotless «ı» would otherwise become «I»), so two different accounts never share
    one."""
    if not isinstance(value, str):
        raise ValueError(f"an IBAN is text, not {type(value).__name__}")
    text = re.sub(r"\s", "", value)
    if not text.isascii() or not IBAN_FORM.fullmatch(text.upper()):
        raise ValueError("not an IBAN")
    return text.upper()


def cents(amount: int | float | Decimal | str) -> int:
    """The amount in whole cents, computed exactly (a float is read as the decimal it prints as: 7915.4 is 791,540
    cents). An amount that is not a positive whole number of cents raises ValueError, since rounding it would let a
    different amount pass; so does one of ten trillion or more, or one written with more than twelve decimals."""
    if isinstance(amount, bool) or not isinstance(amount, (int, float, Decimal, str)):
        raise ValueError(f"not an amount: {amount!r}")
    try:
        exact = Decimal(str(amount)) if isinstance(amount, float) else Decimal(amount)
    except (InvalidOperation, ValueError):
        raise ValueError(f"not an amount: {amount!r}") from None
    if not exact.is_finite() or exact <= 0 or exact.adjusted() > 12 or exact.as_tuple().exponent < -12:
        raise ValueError(f"not an amount: {amount!r}")
    whole = Fraction(exact) * 100
    if whole.denominator != 1:
        raise ValueError(f"not a whole number of cents: {amount!r}")
    return whole.numerator


def currency_code(value: str) -> str:
    """The currency as its three capital letters (ISO 4217); anything else raises ValueError."""
    code = value.strip().upper() if isinstance(value, str) and value.isascii() else ""
    if not CURRENCY_FORM.fullmatch(code):
        raise ValueError(f"not a currency code: {value!r}")
    return code


def _text(value: str, what: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"an approval needs the {what}")
    return value


@dataclass(frozen=True)
class Payment:
    """A payment as its instruction stands: what the bank file would carry, and the reference its approval is filed
    under."""
    company: str                              # the company that pays
    vendor: str                               # the supplier, as the instruction names it
    iban: str
    amount: int | float | Decimal | str       # in the currency's units (euros), exact to the cent
    currency: str = "EUR"
    ref: str = ""                             # the invoice it pays: where its approval is filed (not signed)


def fields(payment: Payment, approver: str, at: datetime | str) -> dict:
    """The fields an approval signs, built from the payment: `kind`, `company`, `vendor`, `iban` (in capitals, without
    spaces), `amount_cents`, `currency`, `approver` and `at`, and nothing else. Each must be there and well formed, or
    ValueError."""
    return dict(kind=KIND, company=_text(payment.company, "company"), vendor=_text(payment.vendor, "supplier"),
                iban=normal_iban(payment.iban), amount_cents=cents(payment.amount),
                currency=currency_code(payment.currency), approver=_text(approver, "approver"),
                at=at.isoformat() if isinstance(at, datetime) else _text(at, "time of the approval"))


def approve(payment: Payment, approver: str, at: datetime | str, key: Ed25519PrivateKey) -> dict:
    """A person's approval of `payment`: the fields it signs (`fields`), and their signature by the approver's own
    key."""
    signed = fields(payment, approver, at)
    return dict(signed, signature=sign(signed, key))


def approved(approval: dict | None, payment: Payment, keys: dict[str, str]) -> bool:
    """True only if `approval` is the signature, by the key `keys` registers for the approver it names, of exactly this
    payment: its company, supplier, IBAN, amount and currency, with the approval's own approver and time. The fields
    are rebuilt from the payment as it stands, never read from the approval's copy of them, so a payment changed after
    the approval fails, even when the approval's copy was changed to match, and so does a signature by any other key."""
    if not isinstance(approval, dict) or not isinstance(approval.get("signature"), str):
        return False
    try:
        signed = fields(payment, approval.get("approver"), approval.get("at"))
    except ValueError:
        return False
    return verify(signed, approval["signature"], keys.get(signed["approver"]))


def bank_file(released: list[Payment], held: list[Payment], approvals: dict[str, dict],
              keys: dict[str, str]) -> tuple[list[Payment], list[Payment]]:
    """The check before a payment run's bank file is written. The payments the rules released go in as they are. A
    payment that needed a person goes in only if the approval filed under its reference is the approver's signature
    over exactly that payment as it stands now (`approved`). One approval lets one payment through, wherever it is
    filed, so a copy of an approved payment goes back to a person too. Returns (what goes into the bank file, what goes
    back to a person)."""
    into, back, used = list(released), [], set()
    for p in held:
        approval = approvals.get(p.ref)
        # an approval is known by what it signed, not by how its signature is spelt (hex in capitals reads the same)
        signed = canonical(fields(p, approval["approver"], approval["at"])) if approved(approval, p, keys) else None
        if signed is not None and signed not in used:
            used.add(signed)
            into.append(p)
        else:
            back.append(p)
    return into, back

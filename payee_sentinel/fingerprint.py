"""Fingerprints for what a consortium shares (week 3): a member recognises a confirmed attacker's bank account, phone
or device by its fingerprint, and the value itself never leaves the company that confirmed it.

A fingerprint is HMAC-SHA256 of the normalised value under a key the members agree on and keep out of Meko. The same
account gives the same fingerprint at every member, whether it was typed with spaces or without; without the key,
nobody (Meko included) can test a guess against it. The demo's key is invented and public (`DEMO_KEY`); a real
consortium sets its own in `CONSORTIUM_KEY`.

Round 5 measured the shared list with plain values. A fingerprint matches exactly when the value does, so the measured
figures hold for a list of fingerprints too.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re

DEMO_KEY = "payee-sentinel-demo-consortium-key"      # invented and public; a real consortium keeps its own key secret
IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,3})?\b")
PHONE = re.compile(r"\+\d[\d ]{6,18}\d")
DEVICE = re.compile(r"\bdev-[0-9a-f]{6}\b")
EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
MATCHED = (("bank account", IBAN), ("phone", PHONE), ("device", DEVICE))   # what the shared list holds
HIDDEN = MATCHED + (("email", EMAIL),)                                      # what a shared case file never shows


def normalise(what: str, value: str) -> str:
    """One spelling per value: an account without spaces and in capitals, a phone as + and its digits."""
    if what == "bank account":
        return re.sub(r"\s", "", value).upper()
    if what == "phone":
        return "+" + re.sub(r"\D", "", value)
    return value.strip().lower()


def fingerprint(what: str, value: str, key: str | None = None) -> str:
    """The fingerprint members share instead of the value: `fp-` and 16 hex characters of the HMAC."""
    secret = (key or os.environ.get("CONSORTIUM_KEY") or DEMO_KEY).encode("utf-8")
    digest = hmac.new(secret, f"{what}:{normalise(what, value)}".encode("utf-8"), hashlib.sha256).hexdigest()
    return f"fp-{digest[:16]}"


def found_in(text: str) -> list[tuple[str, str]]:
    """The bank accounts, phones and devices a text mentions, each once, as (what, value) in the order they appear."""
    hits = sorted((m.start(), what, normalise(what, m[0])) for what, rx in MATCHED for m in rx.finditer(text))
    return list(dict.fromkeys((what, value) for _, what, value in hits))


def masked(text: str) -> str:
    """The text with every bank account, phone, device and email address replaced by its fingerprint."""
    for what, rx in HIDDEN:
        text = rx.sub(lambda m, w=what: fingerprint(w, m[0]), text)
    return text

"""Signatures on what a consortium shares (round 8): a stolen Meko key gives write access to the shared datapack, not
the right to speak for a member.

Every member account the consortium's datapack is shared with can write into it, so a crew that steals one member's
Meko key can write there in any member's name: it can take back the cases whose accounts it is about to reuse, and it
can put honest suppliers' accounts on the list. Each member therefore signs what it shares (each entry of the list and
each revocation) with an Ed25519 key that stays out of Meko, like the fingerprint key, and the members exchange their
public keys once, outside Meko. A reader acts on a record only if its signature verifies against the public key of the
member it names, and on a revocation only if it names the member that confirmed the case.

The demo's keys are derived from an invented, public seed (`DEMO_SEED`) so that anyone can rerun it; a real member
makes its own key (`Ed25519PrivateKey.generate()`), keeps it in its own vault and hands out only the public one.
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

DEMO_SEED = "payee-sentinel-demo-signing-seed"      # invented and public; a real member keeps its own key secret


def private_key(member: str, seed: str = DEMO_SEED) -> Ed25519PrivateKey:
    """A member's signing key (the demo's: derived from the public seed, so the demo can be rerun anywhere)."""
    return Ed25519PrivateKey.from_private_bytes(hashlib.sha256(f"{seed}:{member}".encode("utf-8")).digest())


def public_key(member: str, seed: str = DEMO_SEED) -> str:
    """What a member hands the others once, outside Meko: its public key, as 64 hex characters."""
    return private_key(member, seed).public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()


def canonical(fields: dict) -> bytes:
    """The bytes that are signed: the record's fields as JSON with sorted keys, so their order does not matter."""
    return json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sign(fields: dict, key: Ed25519PrivateKey) -> str:
    return key.sign(canonical(fields)).hex()


def verify(fields: dict, signature: str, public_hex: str | None) -> bool:
    """True only if `signature` is the signature of exactly these fields by the key behind `public_hex`."""
    if not signature or not public_hex:
        return False
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_hex)).verify(bytes.fromhex(signature),
                                                                             canonical(fields))
        return True
    except (InvalidSignature, ValueError):
        return False


@dataclass
class Record:
    """One record in the consortium's datapack. `forged` is the hidden truth, used only to score round 8; no member
    ever reads it."""
    fields: dict
    signature: str = ""
    forged: bool = False


@dataclass
class SharedList:
    """The consortium's list of confirmed attacker infrastructure, as records any member account can write.

    Unchecked (round 8's `poisoned` lane) every record counts. Checked (`signed`), a record counts only if its
    signature verifies against the public key of the member it names. In both, a revocation takes a case back only if
    it names the member whose entry first put the case on the list, and a case taken back leaves the list. Each record
    is checked once, the first time it is read, as a member reading the datapack's listing would.
    """
    keys: dict[str, str]                       # member -> public key, exchanged once outside Meko
    check: bool = False
    member: str = ""                           # the member writing now (round 8: the company of the current period)
    records: list[Record] = field(default_factory=list)
    checks: int = 0
    check_seconds: float = 0.0
    _verdicts: list[bool] = field(default_factory=list, repr=False)
    _values: set[str] | None = field(default=None, repr=False)

    def write(self, fields: dict, key: Ed25519PrivateKey | None = None, forged: bool = False) -> None:
        self.records.append(Record(fields, sign(fields, key) if key else "", forged))
        self._values = None

    def confirm(self, case: str, values) -> None:
        """What the analyst of `self.member` confirmed: one signed entry per account, phone or device."""
        key = private_key(self.member)
        for value in values:
            self.write(dict(kind="entry", member=self.member, case=case, value=value), key)

    def revoke(self, case: str) -> None:
        """`self.member` takes back a case it confirmed (a revocation record; nothing is deleted)."""
        self.write(dict(kind="revocation", member=self.member, case=case), private_key(self.member))

    def _ok(self, i: int) -> bool:
        while len(self._verdicts) <= i:
            r = self.records[len(self._verdicts)]
            ok = True
            if self.check:
                t0 = time.perf_counter()
                ok = verify(r.fields, r.signature, self.keys.get(r.fields.get("member", "")))
                self.check_seconds += time.perf_counter() - t0
                self.checks += 1
            self._verdicts.append(ok)
        return self._verdicts[i]

    def accepted(self) -> list[Record]:
        return [r for i, r in enumerate(self.records) if self._ok(i)]

    def confirmed_by(self) -> dict[str, str]:
        """Case -> the member whose accepted entry first put it on the list."""
        out: dict[str, str] = {}
        for r in self.accepted():
            if r.fields["kind"] == "entry":
                out.setdefault(r.fields["case"], r.fields["member"])
        return out

    def revoked(self) -> set[str]:
        first = self.confirmed_by()
        return {r.fields["case"] for r in self.accepted()
                if r.fields["kind"] == "revocation" and first.get(r.fields["case"]) == r.fields["member"]}

    def values(self) -> set[str]:
        """The accounts, phones and devices on the list now, as a reader acts on them."""
        if self._values is None:
            gone = self.revoked()
            self._values = {r.fields["value"] for r in self.accepted()
                            if r.fields["kind"] == "entry" and r.fields["case"] not in gone}
        return self._values

    def listing(self, values) -> dict[str, str]:
        """What anyone with a member's Meko key reads in the datapack's listing, without checking anything: case ->
        the member named by the first entry holding any of `values`."""
        out: dict[str, str] = {}
        for r in self.records:
            if r.fields["kind"] == "entry" and r.fields["value"] in values:
                out.setdefault(r.fields["case"], r.fields["member"])
        return out

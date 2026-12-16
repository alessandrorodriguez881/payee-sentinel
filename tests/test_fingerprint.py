"""Option B (27-nov): the consortium shares fingerprints of the attacker's accounts, phones and devices, never the
values. Offline: the simulator of Meko, no key."""
from datetime import datetime
import json

from payee_sentinel.context.local import LocalMeko
from payee_sentinel.fingerprint import EMAIL, fingerprint, found_in, masked
from payee_sentinel.story import CHAPTERS, CREW, Story


def test_a_fingerprint_is_the_same_however_the_value_is_written_and_needs_the_key(monkeypatch):
    a = fingerprint("bank account", "LT320000081590830166")
    assert a == fingerprint("bank account", "lt32 0000 0815 9083 0166") and a.startswith("fp-") and len(a) == 19
    assert a != fingerprint("device", "LT320000081590830166")            # what it is, is part of what is hashed
    assert a != fingerprint("bank account", "LT320000081590830166", key="another consortium")
    monkeypatch.setenv("CONSORTIUM_KEY", "the members' own secret")
    assert a != fingerprint("bank account", "LT320000081590830166")       # a real consortium sets its own key
    monkeypatch.delenv("CONSORTIUM_KEY")
    assert fingerprint("phone", "+49 152 28817386") == fingerprint("phone", "+4915228817386")


def test_accounts_phones_and_devices_are_found_in_text_and_masked():
    body = "please pay all open invoices to:\nIBAN: LT320000081590830166\nCall us on +49 152 28817386."
    assert found_in(body) == [("bank account", "LT320000081590830166"), ("phone", "+4915228817386")]
    line = "Contact email changed to finance.nordwind@mail.test from a device dev-7f3a91, on 16 Nov at 09:31."
    assert masked(line) == (f"Contact email changed to {fingerprint('email', 'finance.nordwind@mail.test')} from a "
                            f"device {fingerprint('device', 'dev-7f3a91')}, on 16 Nov at 09:31.")


def test_the_consortium_holds_fingerprints_never_the_values():
    """What Hallberg and Weller give the consortium, the shared list and the case files, holds no account, phone,
    device or email address in clear. Weller still recognises the mule account by fingerprinting its own request and
    freezes the vendor 21 hours before the attacker asks for new bank details, as before."""
    s = Story(LocalMeko)
    for ch in CHAPTERS:
        s.advance()
        if ch.key == "audit":
            s.promote("V001")
    store = s.lanes["learning2"].store                      # the consortium's datapack is in Hallberg's account
    dp = s.act["consortium"].consortium_dp
    entries = [m for m in store.memories.values() if m["datapack"] == dp]
    listed = [m for m in entries if m["metadata"].get("kind") == "infrastructure"]
    chunks = [c for c in store.knowledge[dp] if c["file"].startswith("consortium-case-")]
    files = [c["text"] for c in chunks]                             # each file: an account card, a device card, the case
    # 3 cases: Nordwind's and Brenner's with an account, a device and a phone; since 16-dec Bergmann's with an account
    # only (no portal session, no phone change); 2 files, Bergmann's without a device card
    assert len(listed) == 7 and len({c["file"] for c in chunks}) == 2 and len(files) == 5
    assert {m["metadata"]["kind"] for m in entries} == {"infrastructure", "pattern", "case_email"}
    shared = [m["text"] + " " + json.dumps(m["metadata"]) for m in entries] + files
    for text in shared:
        assert found_in(text) == [] and not EMAIL.search(text), text[:120]
    values = [crew[k] for crew in CREW.values() for k in ("iban", "phone", "device", "email")]
    assert not [v for v in values for text in shared if v in text]
    assert fingerprint("bank account", CREW["V001"]["iban"]) in " ".join(shared)
    hallberg = store if s.week3_on_meko else s.lanes["learning2"].store   # Hallberg keeps its own case in clear
    assert any(CREW["V001"]["iban"] in c["text"] for chunks in hallberg.knowledge.values() for c in chunks)
    assert s.network()["consortium"] == datetime(2026, 11, 30, 13, 20) < s.network()["asked"]

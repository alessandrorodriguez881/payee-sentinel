"""Round 8: signatures on what the consortium shares (`payee_sentinel/signing.py`)."""
from payee_sentinel.evaluate import round8
from payee_sentinel.signing import SharedList, private_key, public_key, sign, verify

KEYS = {m: public_key(m) for m in ("hallberg", "weller")}
MULE, DEVICE, HONEST = "LT320000081590830166", "dev-7f3a91", "DE89370400440532013000"


def test_a_signature_holds_only_for_the_same_fields_signed_by_the_member_named():
    fields = dict(kind="entry", member="hallberg", case="H-1", value=MULE)
    sig = sign(fields, private_key("hallberg"))
    assert verify(fields, sig, KEYS["hallberg"])
    assert verify(dict(reversed(list(fields.items()))), sig, KEYS["hallberg"])     # the order of fields does not matter
    assert not verify(dict(fields, value=HONEST), sig, KEYS["hallberg"])
    assert not verify(fields, sig, KEYS["weller"])
    assert not verify(fields, "", KEYS["hallberg"]) and not verify(fields, "zz", KEYS["hallberg"])
    assert not verify(fields, sig, None)
    assert KEYS["hallberg"] != KEYS["weller"] and len(KEYS["hallberg"]) == 64


def _list(check: bool) -> SharedList:
    shared = SharedList(KEYS, check=check, member="hallberg")
    shared.confirm("H-1", [MULE, DEVICE])
    return shared


def test_a_forged_revocation_empties_the_unchecked_list_and_is_rejected_when_signed():
    for check in (False, True):
        shared = _list(check)
        shared.write(dict(kind="revocation", member="hallberg", case="H-1"), private_key("crew"), forged=True)
        assert shared.values() == ({MULE, DEVICE} if check else set())


def test_only_the_member_that_confirmed_a_case_takes_it_back():
    for check in (False, True):
        shared = _list(check)
        shared.member = "weller"
        shared.revoke("H-1")                     # signed by Weller, who did not confirm the case
        assert shared.values() == {MULE, DEVICE}
        shared.member = "hallberg"
        shared.revoke("H-1")
        assert shared.values() == set()


def test_a_forged_entry_puts_an_honest_account_on_the_unchecked_list_only():
    for check in (False, True):
        shared = _list(check)
        shared.write(dict(kind="entry", member="weller", case="W-9", value=HONEST), private_key("crew"), forged=True)
        assert (HONEST in shared.values()) is not check


def test_round8_on_the_development_chain_signed_equals_the_consortium_and_reads_no_forgery():
    table = round8([[1, 2, 3]])
    assert table["signed"]["same_as_consortium"]
    assert table["signed"]["forged_read"] == 0 < table["signed"]["forged_written"]
    assert table["poisoned"]["forged_read"] == table["poisoned"]["forged_written"] > 0
    assert table["poisoned"]["before_ask"] <= table["consortium"]["before_ask"]

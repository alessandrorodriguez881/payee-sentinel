"""The anonymized copy of the pilot's example gives the same decisions and keeps no real name, IBAN or contact."""
import csv
from pathlib import Path

from payee_sentinel import anonymize, pilot
from payee_sentinel.scenario import iban_is_valid

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "data" / "pilot_example"


def test_the_anonymized_example_gives_every_payment_the_same_decision(tmp_path):
    out, key = tmp_path / "shared", tmp_path / "shared_key.csv"
    assert anonymize.main([str(EXAMPLE), str(out), "--key", str(key)]) == 0
    rep, differ = anonymize.same_decisions(EXAMPLE, out, anonymize.anonymize(EXAMPLE, tmp_path / "again"))
    assert differ == [] and (rep.count("hold"), rep.count("call back first"), rep.count("release")) == (1, 1, 72)
    assert len(rep.warnings) == len(pilot.run_shadow(EXAMPLE).warnings)
    # no name, IBAN, phone, e-mail, vendor id or invoice number of the example is left in the shared folder
    shared = " ".join(p.read_text(encoding="utf-8") for p in out.iterdir())
    real = {r[c] for f in ("vendors.csv", "changes.csv", "payments.csv", "callbacks.csv")
            for r in pilot.read(EXAMPLE, f) for c in ("vendor_id", "name", "iban", "phone", "email", "old_value",
                                                       "new_value", "holder", "invoice_no", "invoice_sender", "number")
            if r.get(c)}
    assert sorted(v for v in real if v in shared) == []
    # every stand-in IBAN is well formed, around a bank code of zeros; the key, outside the folder, maps it back
    ibans = {r["iban"] for r in pilot.read(out, "vendors.csv")} | {r["iban"] for r in pilot.read(out, "payments.csv")}
    assert all(iban_is_valid(i) and set(i[4:-4]) == {"0"} for i in ibans)
    rows = list(csv.DictReader(open(key, encoding="utf-8")))
    assert {r["stand_in"] for r in rows if r["kind"] == "iban"} >= ibans and key.parent != out


def test_a_bad_iban_stays_bad_and_the_key_cannot_go_in_the_shared_folder(tmp_path):
    assert not iban_is_valid(anonymize.iban_stand_in("DE00 1234 5678 9012 3456 78", 1))
    assert iban_is_valid(anonymize.iban_stand_in("DE33000000001987557602", 2))
    try:
        anonymize.main([str(EXAMPLE), str(tmp_path / "x"), "--key", str(tmp_path / "x" / "key.csv")])
    except SystemExit as exc:
        assert exc.code == 2
    else:
        raise AssertionError("the key went inside the folder to share")

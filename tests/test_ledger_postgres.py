"""The ledger's SQL on a real Postgres, as on Meko's (AMP): the same answers as on SQLite, through the same code.

It runs only on a throwaway Postgres set up for it: the CI's `postgres` job sets PAYEE_SENTINEL_PG_TEST=1 and points
MEKO_PG_* at a local container with TLS, as Meko's database asks for (`sslmode=require`). Anywhere else it is skipped,
so it can never write to Meko's database by accident.
"""
import os
import random
import time
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from payee_sentinel import ledger as L
from payee_sentinel.scenario import fictional_iban

pytestmark = pytest.mark.skipif(
    os.environ.get("PAYEE_SENTINEL_PG_TEST") != "1" or os.environ.get("MEKO_PG_HOST") not in ("localhost", "127.0.0.1"),
    reason="needs the CI's throwaway Postgres (PAYEE_SENTINEL_PG_TEST=1 and MEKO_PG_HOST=localhost)")

T0 = datetime(2026, 11, 2, 9, 0)
_rng = random.Random(7)
IBAN1, IBAN2, NEW1, NEW2 = (fictional_iban(_rng, c) for c in ("DE", "NL", "LT", "NL"))   # no bank has these codes
VENDORS = {
    "V1": SimpleNamespace(id="V1", name="Nordwind Logistik GmbH", country="DE", iban=IBAN1,
                          phone="+49 30 23125 101", email="accounts@nordwind.example"),
    "V2": SimpleNamespace(id="V2", name="Van Dijk Elektro B.V.", country="NL", iban=IBAN2,
                          phone="+49 69 90009 102", email="accounts@vandijk.example"),
}


def play(led: L.Ledger) -> dict:
    """A short history, written and read through the ledger's own methods; returns every answer it gives."""
    led.setup(VENDORS, T0 - timedelta(days=400))
    led.contact_changed("V1", "phone", "+49 172 9925904", T0 + timedelta(days=1, hours=12), "supplier portal")
    led.bank_change_requested("R1", "V1", NEW1, T0 + timedelta(days=2), "email")
    led.bank_change_decided("V1", "blocked", T0 + timedelta(days=2, hours=6), "trace-1")
    led.bank_change_requested("R2", "V2", NEW2, T0 + timedelta(days=3), "portal")
    led.bank_change_decided("V2", "applied", T0 + timedelta(days=3, hours=2), "trace-2")
    led.frozen("V1", T0 + timedelta(days=2, hours=6), "trace-1")
    led.payment("INV-1", "V2", T0 + timedelta(days=10), 12883.60, NEW2, "released", "trace-3")
    led.payment("INV-2", "V1", T0 + timedelta(days=10), 42180.00, IBAN1, "held", "trace-4")
    run = T0 + timedelta(days=10)
    return dict(
        phone_then=led.value_as_of("V1", "phone", run - timedelta(days=60)),
        phone_now=led.value_now("V1", "phone"),
        iban_now=led.value_now("V2", "iban"),
        case=led.case_records("V1", run)[0],
        # rows compared as sets: ORDER BY leaves ties (a vendor's three fields on file since the same day) unordered
        tables={t: sorted(led.table(t), key=lambda r: [str(v) for v in r.values()])
                for t in ("vendors", "vendor_history", "bank_changes", "payments")},
    )


def test_postgres_answers_as_sqlite_does():
    run_id = f"ci-{os.getpid()}-{time.time_ns()}"       # a run of its own: nothing to clean, nothing shared
    pg = L.open_ledger(run_id)
    assert isinstance(pg, L.PgLedger), "open_ledger fell back to SQLite: the CI's Postgres did not answer"
    try:
        on_pg, on_sqlite = play(pg), play(L.SqliteLedger(run_id))
    finally:
        pg.close()
    assert on_pg == on_sqlite
    assert on_pg["phone_then"] == "+49 30 23125 101" != on_pg["phone_now"]
    assert on_pg["iban_now"] == NEW2
    assert len(on_pg["tables"]["payments"]) == 2 and on_pg["case"][0].startswith("L1 phone number on file on")

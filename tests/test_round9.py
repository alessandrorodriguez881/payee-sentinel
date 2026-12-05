"""Round 9 (a real payer's supplier book) and the steps before the theft (every round)."""
import re
from pathlib import Path

from payee_sentinel.evaluate import mean_steps, run
from payee_sentinel.scenario import BOOK_TERMS_DAYS, generate, load_book

BOOK_PATH = Path(__file__).resolve().parents[1] / "data" / "madrid_2025_book.csv"


def test_the_book_is_pseudonymised_and_holds_only_counts_and_amounts():
    text = BOOK_PATH.read_text(encoding="utf-8")
    assert text.splitlines()[0] == "id,legal,obligations,amounts"
    assert not re.search(r"\b[A-Z]\d{7,8}[0-9A-Z]?\b", text)            # no tax id
    assert set(re.findall(r"[A-Za-z]+", "\n".join(text.splitlines()[1:]))) <= {"M", "S", "A", "L"} | {
        f"M{k:04d}" for k in range(1, 4000)}
    book = load_book(BOOK_PATH)
    assert len(book) == 3272 and sum(r["obligations"] >= 4 for r in book) == 1123
    assert all(len(r["amounts"]) == min(24, r["obligations"]) and min(r["amounts"]) >= 10 for r in book)


def test_a_world_on_the_book_uses_the_real_amounts_and_rhythm():
    book = load_book(BOOK_PATH)
    by_name = {f"Supplier {r['id']} {r['legal']}": r for r in book}
    world = generate(901, book=book)
    assert len(world.vendors) == 60 and len(world.attacks) == 8 and len(world.benign) == 20
    for v in world.vendors.values():
        row = by_name[v.name]
        assert v.country == "ES" and v.iban.startswith("ES") and v.terms_days == BOOK_TERMS_DAYS
        assert 7 <= v.cadence_days <= 91 and row["obligations"] >= 4 and v.amounts == row["amounts"]
    real = {(e.vendor_id, e.data["amount"]) for e in world.events if e.kind == "invoice" and e.attack_id is None
            and "-2026-R" not in e.data["invoice_no"]}
    assert real and all(a in world.vendors[v].amounts for v, a in real)


def test_the_invented_worlds_keep_no_book_amounts():
    assert all(not v.amounts for v in generate(1).vendors.values())


def test_steps_before_the_theft():
    result = run(generate(1), "shared")
    stopped = [a for a in result.attacks if a.stopped and a.stage in ("early", "at_payment")]
    assert stopped
    for a in stopped:
        assert a.steps_before == 0 if a.stage == "at_payment" else a.steps_before >= 1
    assert mean_steps(result.attacks) == round(sum(a.steps_before for a in stopped) / len(stopped), 2)

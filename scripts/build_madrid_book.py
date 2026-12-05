"""Round 9: build a pseudonymised supplier book from the City of Madrid's 2025 payments to third parties.

Source: Ayuntamiento de Madrid, "Pagos a terceros" 2025 (areas and districts, and autonomous bodies), CC BY 4.0,
https://datos.gob.es/en/catalogo/l01280796-pagos-a-terceros1 . The two CSV files are downloaded by hand (no account
needed) and passed as arguments; they are not part of this repository.

What comes out (`data/madrid_2025_book.csv`): one row per company (tax id starting with A or B, i.e. S.A. or S.L.),
under a pseudonym, with how many positive obligations it had in 2025 and up to 24 of their amounts, rounded to 10
euros. No name, tax id or description is written: natural persons and public bodies are left out entirely. The
pseudonyms come from a shuffle with a fixed seed, so the file can be rebuilt, but they are not derived from the tax id.

Standard library only; run it isolated, since the input files are downloaded data:
    python -I scripts/build_madrid_book.py <folder with the two CSVs> data/madrid_2025_book.csv
"""
from __future__ import annotations

import csv
import hashlib
import io
import random
import sys
from pathlib import Path

FILES = ("pagos-a-terceros-001-2025.csv", "pagos-a-terceros-ooaa-2025.csv")
KEEP = 24          # amounts kept per supplier
SEED = "madrid-2025-book"


def _amount(text: str) -> float | None:
    s = (text or "").strip().replace(" ", "")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def load(folder: Path) -> tuple[dict[str, list[float]], dict]:
    """Tax id -> positive amounts of its 2025 obligations, for companies only; and counts for the provenance note."""
    book: dict[str, list[float]] = {}
    counts = dict(rows=0, company_rows=0, negative_or_zero=0)
    for name in FILES:
        raw = (folder / name).read_bytes()
        print(name, "sha256", hashlib.sha256(raw).hexdigest())
        rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig")), delimiter=";"))
        head = [h.strip() for h in rows[0]]
        i_year, i_id, i_amount = head.index("Ejercicio"), head.index("Nº ident.fis.1"), head.index("Importe mon.EnCP")
        for r in rows[1:]:
            if len(r) < len(head) - 2:
                continue
            counts["rows"] += 1
            tax_id = r[i_id].strip().upper()
            if r[i_year].strip() != "2025" or not tax_id or tax_id[0] not in "AB":
                continue
            counts["company_rows"] += 1
            a = _amount(r[i_amount])
            if a is None or a <= 0:
                counts["negative_or_zero"] += 1
                continue
            book.setdefault(tax_id, []).append(a)
    return book, counts


def main() -> None:
    folder, out = Path(sys.argv[1]), Path(sys.argv[2])
    book, counts = load(folder)
    rng = random.Random(SEED)
    ids = sorted(book)
    rng.shuffle(ids)
    rows, totals = [], []
    for k, tax_id in enumerate(ids, 1):
        amounts = book[tax_id]
        totals.append(sum(amounts))
        kept = amounts if len(amounts) <= KEEP else rng.sample(amounts, KEEP)
        rows.append(dict(id=f"M{k:04d}", legal="S.A." if tax_id[0] == "A" else "S.L.", obligations=len(amounts),
                         amounts="|".join(str(max(10, int(round(a, -1)))) for a in kept)))
    rows.sort(key=lambda r: r["id"])
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["id", "legal", "obligations", "amounts"], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    totals.sort(reverse=True)
    money = sum(totals)
    active = sum(1 for r in rows if r["obligations"] >= 4)
    print(f"{counts['rows']} obligations read, {counts['company_rows']} of companies "
          f"({counts['negative_or_zero']} negative or zero, left out)")
    print(f"{len(rows)} companies, {active} with at least 4 obligations; EUR {money:,.0f} paid to companies")
    print(f"share of the money: top 10 {100 * sum(totals[:10]) / money:.1f} %, top 100 {100 * sum(totals[:100]) / money:.1f} %")
    print("written", out, out.stat().st_size, "bytes")


if __name__ == "__main__":
    main()

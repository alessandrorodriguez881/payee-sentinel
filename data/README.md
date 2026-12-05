# Data

- `round6/`, `round7/`: the rewritten cases and search results of rounds 6 and 7 (invented text, see `docs/RESULTS.md`).
- `madrid_2025_book.csv`: round 9's supplier book, derived from real open data (below).

## `madrid_2025_book.csv` (round 9)

**Source.** Ayuntamiento de Madrid, *Pagos a terceros* 2025: the obligations the City of Madrid recognised to third
parties in 2025, in two files, areas and districts (`pagos-a-terceros-001-2025.csv`, SHA-256 `da36eefa…21e5`) and
autonomous bodies (`pagos-a-terceros-ooaa-2025.csv`, SHA-256 `f4c0b904…81dc`), 113,854 rows. Catalogue page:
https://datos.gob.es/en/catalogo/l01280796-pagos-a-terceros1 (files on datos.madrid.es). Downloaded on 2026-12-05.

**Licence.** Creative Commons Attribution 4.0 (CC BY 4.0, https://creativecommons.org/licenses/by/4.0/). Source:
Ayuntamiento de Madrid. The file here is an adaptation, and the original publisher does not endorse this project.

**What was changed.** Only companies are kept (tax ids starting with A or B: *S.A.* and *S.L.*); natural persons and
public bodies are left out entirely. Each company is replaced by a pseudonym (`M0001` to `M3272`, from a shuffle with a
fixed seed, not derived from its tax id), and no name, tax id or payment description is kept. Per company the file
holds how many positive obligations it had in 2025 and up to 24 of their amounts, rounded to 10 euros; negative or zero
amounts (618 corrections) are dropped. Result: 3,272 companies, 1,123 of them with at least 4 obligations, and
€3,073,233,531 paid to companies; the 100 largest received 88.6 % of it.

**Rebuild.** Download the two files by hand (no account needed) and run, isolated since they are downloaded data:

```
python -I scripts/build_madrid_book.py <folder with the two CSVs> data/madrid_2025_book.csv
```

**What it is used for.** Round 9 (`docs/HYPOTHESES.md`, `docs/RESULTS.md`): the simulator draws its vendors, their
invoice amounts and their invoicing rhythm from this book instead of inventing them. The attacks and the legitimate
look-alike cases stay invented: nothing here says that any of these companies was attacked.

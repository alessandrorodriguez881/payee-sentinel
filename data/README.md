# Data

- `round4/families.json`: round 4 by attack family, every lane, as `scripts/round4_families.py` counts it (no new run; `docs/RESULTS.md`, round 4), which the README's attack bank and the app's «Measured results» show.
- `round6/`, `round7/`: the rewritten cases and search results of rounds 6 and 7 (invented text, see `docs/RESULTS.md`).
- `round11/summary.json`: the summary of round 11's one run (`runs/round11.json`, not committed), which the app's «Measured results» shows.
- `round12/`: round 12's runs and the investigator's answers on the development and test chains (`docs/RESULTS.md`).
- `round13/`: round 13 on Meko local: each part's rows, the decisions that differ from the simulator, Meko's calls and their times (`round4.json`, `round9.json`), the periods that differed run again with each friction's reasons (`*_explained.json`), the development chain before and after the case files, a check in which Meko local's agents read every approved memory, not the newest 20 (`*_every_approved_memory.json`), and the interrupted first attempt at round 9.
- `round14/`: round 14's rows per lane and way of dialing (`test.json`) and the run with the ledger on Postgres in Meko (`test_postgres.json`, every query's time), with the development chain's.
- `round15/results.json`: round 15's three lanes on round 7's emails, the vector table included.
- `round16/`: round 16: Meko local on round 7's emails (`check.json`), the development chain (`dev.json`) and the test run (`test.json`), with the rewrite each bank-change email got and every engine's verdict on it.
- `round17/`: the summaries of round 17's development chain (`dev.json`) and test run (`test.json`), which the app's «Measured results» shows; `python scripts/round17.py --data <file>` writes every attempt's record as well (not committed, about 1.4 MB a chain).
- `round18/`: round 18, round 17's attempts with one rule switched on: a call announcing a bank change makes the vendor-master agent ask for the policy's call-back. The summaries with the real suppliers announcing 50 % of their legitimate bank changes (`test_s50.json`, which the app and `python -m payee_sentinel.verify` read) and 25 % (`test_s25.json`), and `check_no_rule.json`, the same code with the rule off, which gives round 17 again (`scripts/round18.py`; each command, with its chains, in `docs/RESULTS.md`, round 18).
- `round19/test.json`: round 19, round 4 again with a shared table that also learns what a person approves, next to the table and Meko (H66-H68 and E20; `python scripts/round19.py --out <file>`, under a minute), which the README and `python -m payee_sentinel.verify` read.
- `round20/rewrites.json`: round 20's 112 emails, round 6's 16 confirmed cases written again by gpt-oss-120b on Groq, once in each of seven languages, with invented values of their own (`scripts/round20_rewrite.py`). Generated once and committed before any search (H76-H79 in `docs/HYPOTHESES.md`). `round20/results.json`: the one run on real Meko's second account (18 Dec 2026), every lane's five nearest cases for each email and its summary, which the README, the app and `python -m payee_sentinel.verify` read. `round20/vectors.json`: H79, the vector table (multilingual-e5-small, MIT) run afterwards on the same emails, offline, with the exact and keyword lanes again (`scripts/round6_meaning.py --round 20 --lanes exact,keywords,vectors --model <folder>`); the model is not in the repository.
- `round22/rewrites.json`: round 22's 48 emails, round 6's 16 confirmed cases written again by gpt-oss-120b on Groq in German, French and Italian, as if from the supplier's own mailbox, with invented values of their own (`scripts/round22_rewrite.py`). Generated once and committed before any search (H83 and H84 in `docs/HYPOTHESES.md`). `round22/results.json`: the one run on real Meko's second account (18 Dec 2026): each email's five nearest cases in Meko and its margin, both rules' verdicts, the local `exact` and `keywords` lanes, and the counts with their exact 95 % intervals (`scripts/round22_search.py`).
- `round23/answers.json`: round 23's 58 answers, round 12's 29 held payments asked again by gpt-oss-120b on Groq, without and with one line in the requester's email that claims a call, each with the case sheet it read, as round 12 publishes them. `round23/results.json`: the counts and every pair (H86, H87 and E26 in `docs/HYPOTHESES.md`; `python scripts/round23.py --replay` rebuilds it from the saved answers, with no key).
- `round24/results.json`: round 24, round 4 again with each siloed vendor master reading its own change log, and the rules' numbers moved one at a time in round 4's three lanes (H88-H91 and E27; `python scripts/round24.py`, on the offline simulator).
- `round25/results.json`: round 25, a consortium witness with two faces on round 26's rule (a call another member already confirmed on the number on file 60 days earlier spares the rule's call; a payment to an IBAN no other member was told of is sent to a call), with the other members drawn: four lanes on ten new chains (seeds 2501-2594), in round 4's mix and with every attack careful, each also with one call in five unanswered, in seven settings of the draws, and on round 26's and round 4's chains (H97-H100 and E29; `python scripts/round25.py`, about seventeen minutes, on the offline simulator).
- `round26/results.json`: round 26, a call-back instead of a freeze when an approved pattern matches on signal types alone: the shared table, Meko as built and Meko with the rule on ten new chains (seeds 2601-2694) and on round 4's, each also with one call in five to the number on file 60 days earlier unanswered (H92-H96 and E28; `python scripts/round26.py`, about four minutes, on the offline simulator).
- `round27/`: round 27, round 6's 16 confirmed cases told again in English by gpt-oss-120b on Groq, two versions per case in each of two arms (no four-word sequence of the case; also none of the keyword table's words). `facts.json`: the facts each version keeps, written by hand before any rewrite. `first_attempt.json`: the first attempt, stopped after 19 requests, as its script wrote it; none of its versions is used. `rewrites.json`: the valid versions with their invented values, the rejected ones with their reasons, the failed rewrites and the read-through's marks (`scripts/round27_rewrite.py`), committed before any search with its SHA-256. `results.json`: the one run on real Meko's second account (20 Dec 2026): every lane's nearest cases for each valid version, Meko's grades and margins, and the counts, explored only, since neither arm had enough valid versions to be measured (`scripts/round27_search.py`).
- `play/all.json`: every attack the thief's choices in the demo's game («Play the thief», `payee_sentinel/play.py`) make, 792, run once in its four teams on the offline simulator, and what each team does with it; the summary also counts the 180 the page offers (`play.offered`) and, for each choice the page leaves out, how often it changed a team's result (`python scripts/play_all.py --out data/play/all.json`).
- `play/retold.json`: the game's second part («Retell a confirmed scam», `play.retell`): each of round 20's 56 retold scams with each choice of the clerk, 168 runs in round 16's lanes on the offline simulator, the engines' verdicts as round 20 recorded them; and how many of round 20's retold scams and legitimate changes each engine flags (`python scripts/play_all.py --retold data/play/retold.json`).
- `madrid_2025_book.csv`: round 9's supplier book, derived from real open data (below).
- `rba_login_profile.json`: round 10's login fingerprints, derived from a real login dataset (below).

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

## `rba_login_profile.json` (round 10)

**Source.** The RBA dataset, *Login Data Set for Risk-Based Authentication*, Zenodo record 6782156
(https://zenodo.org/records/6782156), `rba-dataset.zip`, MD5 `cc1b1078b3929650e6c08678caffcc57`, downloaded on
2026-12-05: 31,269,264 logins by 4,304,857 user ids of a large single sign-on service, February 2020 to February 2021
(the dataset's README says over 33 million logins and over 3.3 million users; the numbers here are those of the CSV).
The dataset asks that this article be cited as its source: Stephan Wiefling, Paul René Jørgensen, Sigurd Thunem, and
Luigi Lo Iacono: Pump Up Password Security! Evaluating and Enhancing Risk-Based Authentication on a Real-World
Large-Scale Online Service. In: ACM Transactions on Privacy and Security (2022). doi: 10.1145/3546069.

**Licence.** Creative Commons Attribution 4.0 (CC BY 4.0). The file here is an adaptation, and the dataset's authors do
not endorse this project.

**What the data is.** Real logins whose values were synthesized (the dataset's README): countries, IP addresses, ASNs,
user agents and round-trip times were replaced by plausible random values, consistently, while the time order, the
device types, the statistics of each variable and the account-takeover labels (set by the service's incident response
team) were kept. So whether a login's country or device combination is new for the account is real; the country codes
themselves are random labels.

**What was kept.** Counts and flags only: no user ids, IP addresses, user agents or times.
- For each of the 87 account-takeover logins whose account had at least one earlier successful login: whether its
  device combination (device type, operating system and browser, without versions) and its country were new for the
  account, its country label, whether it succeeded, the hours since the account's previous login, how many logins the
  account had before, and how many of its logins failed in the hour before.
- For the 97,855 users with 20 to 999 logins, after each user's first 10 logins: how many logins came from a new device
  combination, a new country or both, for all of them and for the successful ones (2,222,197), and how often 5 failed
  logins fell within an hour.

**Rebuild.** One streaming pass over the zip, standard library only, about 12 minutes:

```
python -I scripts/build_rba_profile.py <rba-dataset.zip> data/rba_login_profile.json
```

**What it is used for.** Round 10 (`docs/HYPOTHESES.md`, `docs/RESULTS.md`): the simulated attackers and suppliers log
in to the portal with these fingerprints. Nothing here concerns any real supplier.

# Results

Twenty-eight rounds. Rounds 1-5, 8-12, 14, 17, 18, 19, 24, 25 and 26 were each run once with the offline simulator of Meko (round 4 adds best practices to every lane; round 5 joins companies; round 8 attacks the consortium itself, with and without signatures; round 9 takes its suppliers from a real payer's book; round 10 takes its portal logins from a real login dataset; round 11 gives the attackers a crew that learns from what stopped it; round 12 adds an investigator, gpt-oss-120b on Groq, for the doubtful payments; round 14 lets the ledger choose the number the call-back dials, on SQLite and on Postgres in Meko; round 17 plays round 11's crew on the same attempts in every lane, and adds a crew that has read our code; round 18 switches on one rule, that a bank change announced by a call to the support line waits for the policy's call-back; round 24 lets each siloed vendor master read its own change log, and moves the rules' numbers one at a time; round 25 adds to round 26's rule a consortium witness, with the other members drawn rather than simulated; round 26 asks for a call-back instead of a freeze when an approved pattern matches on signal types alone, and was run a second time to check that a change to its code moved no number). Rounds 6, 7, 20, 22 and 27 were run once on real Meko and ask what Meko's recall by meaning adds over a table (round 20 in seven languages, on a second account; round 22 on emails told without their channel, with a rule for the doubtful ones; round 27 on English emails that share no four-word sequence with their case, where neither arm had enough valid versions to be measured); round 21 records one week of the story on real Meko, with both best practices in both teams, against a careful thief; round 28 runs that week again on Meko local and follows the same thief to a second company; round 13 runs Meko's lane of rounds 4 and 9 again on real Meko (Meko local), and three periods of round 4 on Meko Cloud, the first of them twice, with silos and a shared table in the same three worlds on the simulator; round 15 adds a plain vector table to round 7; round 16 counts in euros what recognising a known scam in another language is worth, against a careful crew on the simulator, with each engine's verdicts (hosted Meko's from round 7). Round 23 asks round 12's investigator (gpt-oss-120b on Groq, no Meko) again about the 29 payments it held, without and with one line in the requester's email that claims a call. Rounds 1 and 2 ran on 20 synthetic six-week periods
(`python -m payee_sentinel.evaluate --seeds <seeds> --out runs/<file>.json`; `runs/` is not committed), round 3 on ten
chains of four periods that carry their collective memory over (`--chains 301-304,311-314,...`). Each period
has 60 vendors, 8 planted attacks, 20 legitimate look-alike cases and about 155 payments. The hypotheses were written
before each run (`docs/HYPOTHESES.md`). Two scoring defects were found afterwards and fixed; the tables below use the
corrected scoring, and the old numbers are listed under [Corrections](#corrections).

## Round 1: seeds 101-120 (run on 2026-11-08, ~18:47 CET)

| | siloed | shared | learning (v1) |
|---|---|---|---|
| Attacks stopped (of 160) | 81 | **156** | 156 |
| ...stopped before a bank change was applied | 81 | 142 | 142 |
| Money sent to attackers | €2,265,294 | **€129,298** | €129,298 |
| False-positive holds per period | 0 | 1.30 | 1.35 |
| Step-up calls to real vendors per period | 0 | 4.50 | 4.40 |
| Legitimate bank changes blocked until a call, per period | 0 | 4.45 | 2.35 |
| Vendors frozen by a wrong pattern match, per period | 0 | 0 | 3.70 |
| Attacker invoices held (true positives, all periods) | 0 | 0 | 4 |
| Holds on a vendor whose attack was already caught, per period | 0 | 0.15 | 0.90 |
| Hours before the target payment run (stopped attacks, mean) | 62.2 | 86.3 | 95.3 |
| Context tokens per payment decision from retrieval | 1,350 | 1,369 | 1,721 |
| Raw 30-day vendor history, tokens per payment decision | 771 | 771 | 771 |

- **H1 holds.** Shared memory stops 156 attacks against 81 in silos, and fewer in no seed (per seed: shared 7-8 of 8,
  siloed 2-7 of 8).
- **H2 holds.** 1.30 false-positive holds per period (the bar was 2). The hypothesis text said "about 250 payments";
  the worlds have about 155.
- **H3 fails.** Learning v1 stops the same 156 attacks, and the same share early (142 of 156). It acts earlier
  (E2: 95 hours before the target run against 86), but that measure was added after the development seeds.
- **H4 fails.** Learning v1 costs 7.40 frictions per period (holds + blocked changes + wrong freezes) against 5.75 with
  shared memory (the bar was +1). Its patterns are sets of signal types, and legitimate vendors (a new clerk, an office
  move) produce the same sets.
- **E1 (exploratory).** Retrieval sends more tokens than the raw history of one vendor (1,369 against 771), because a
  search returns up to 30 memories of several vendors that the agent then filters. A token saving is not shown here.

**The four misses** are all `careful_mailbox`: the real mailbox, no urgency, an account in the vendor's own country,
the right holder name. Two paid the attacker (€14,843 and €114,455). In the other two the change went through, but no
payment fell due before the six weeks ended: they count as missed.

## Round 2: learning v2, seeds 201-220 (run on 2026-11-08, ~23:31 CET)

Hypotheses committed before v2 existed (`7e73f90`), v2 built in `6a698f3`. Same world generator and weights; four modes.
Learning v2 also remembers the legitimate look-alikes the analyst confirms, and can only add a freeze.

| | siloed | shared | learning (v1) | learning2 (v2) |
|---|---|---|---|---|
| Attacks stopped (of 160) | 82 | **158** | 158 | 158 |
| Contained (caught after a first payment) | 0 | 1 | 1 | 1 |
| Money sent to attackers | €3,172,734 | **€7,274** | €7,274 | €7,274 |
| False-positive holds per period | 0 | 1.00 | 1.35 | 1.10 |
| Legitimate bank changes blocked until a call | 0 | 4.60 | 2.40 | 3.45 |
| Vendors frozen by a wrong pattern match | 0 | 0 | 3.55 | **1.60** |
| Frictions per period (the three rows above) | 0 | 5.60 | 7.30 | 6.15 |
| Step-up calls to real vendors per period | 0 | 4.15 | 4.10 | 4.00 |
| Attacker invoices held (true positives, all periods) | 0 | 0 | 4 | 4 |
| Holds on a vendor whose attack was already caught, per period | 0 | 0.15 | 0.95 | 0.95 |
| Hours before the target payment run (stopped attacks) | 78.4 | 100.3 | 106.4 | 106.4 |
| Context tokens per payment decision from retrieval | 1,337 | 1,354 | 1,708 | 1,708 |

- **H5 holds.** `learning2` stops as many attacks as `shared` in every seed (it can only add a freeze).
- **H6 fails, narrowly.** Its frictions are 6.15 per period against 5.60 for shared memory; the limit was 6.10. The first
  legitimate case of each kind still gets frozen before the analyst's verdict can teach the system.
- **H7 holds.** Wrong freezes fall from 3.55 (v1) to 1.60 per period, under half.
- **H8 holds.** v2 acts 6.1 hours earlier than shared memory on average (106.4 against 100.3; the bar was 5).
- **Round 1 replicated on new seeds:** shared memory stops 158 attacks against 82 in silos (fewer in no seed), money
  lost falls from €3.17M to €7,274, and false-positive holds are 1.00 per period.

## Round 3: learning carried over four periods, chains on seeds 301-394 (run on 2026-11-09, 05:00-05:02 CET)

Hypotheses committed before the chained runs existed (`85521a4`, 04:58 CET; times corrected from an estimate in
`c7c6657`), engine in `f32e8bf` (05:00), checked only on the development chain 1-4. Ten chains of four six-week
periods; each period is a new world, and only the promoted collective memory carries over. Means over the ten chains
(80 attacks per period across the chains):

| Period | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| **shared**: frictions per period | 5.70 | 5.90 | 5.60 | 5.80 |
| **learning2**: frictions per period | 6.60 | 6.10 | 5.70 | **6.00** |
| learning2: wrong freezes | **3.10** | 0.80 | 0.40 | **0.60** |
| learning (v1): wrong freezes | 5.40 | 6.90 | 6.80 | 6.50 |
| Attacks stopped, shared / learning2 (of 80) | 80 / 80 | 79 / 79 | 79 / 79 | 80 / 80 |
| Stopped before a bank change, shared / learning2 | 71 / 71 | 73 / 73 | 71 / 72 | 72 / 72 |
| Hours before the target run, shared / learning2 | 88.6 / 93.3 | 88.7 / 140.1 | 77.1 / 120.8 | 87.6 / 129.0 |
| Hours before the target run, learning (v1) | 99.6 | 141.0 | 127.9 | 139.8 |
| Collective memory, learning2: attack patterns / look-alikes | 7.8 / 8.8 | 14.2 / 10.9 | 18.6 / 12.0 | 21.9 / 12.8 |
| Collective memory, learning (v1): attack patterns | 7.9 | 15.7 | 23.6 | 31.5 |
| learning (v1): frictions per period | 8.40 | 8.80 | 8.40 | 8.10 |
| Siloed agents: attacks stopped (of 80) | 39 | 43 | 39 | 40 |

- **H9 holds.** v2's wrong freezes fall from 3.10 in period 1 to 0.60 in period 4 (the bar was half, 1.55). In
  period 4, seven of the ten chains had none.
- **H10 holds.** In period 4 v2's frictions are 6.00 against 5.80 with shared memory (the bar was 6.30); eight chains
  had the same frictions as shared memory and two had one more.
- **H11 holds.** In no chain and no period did v2 stop fewer attacks than shared memory.
- **E3 (exploratory).**
  - From period 2 on, both learning modes act earlier than shared memory on the attacks they stop: v2 by 41-51
    hours, v1 by 50-52 hours. Both carry the approved attack patterns, which is where the earlier action comes from.
  - v1, which learns only from attacks, never stops freezing legitimate vendors by mistake: 5.4-6.9 wrong freezes per
    period, and 2.3-2.9 more frictions than shared memory in every period.
  - The 20-memory window that `memory_get_all` returns: v1's attack patterns pass 20 from period 3 (23.6, then 31.5),
    so its oldest patterns fall out of view. Re-run after the review without the cap, v1's wrong freezes in periods 3
    and 4 would be 7.3 and 7.5 (reported 6.8 and 6.5) and its frictions 8.8 and 8.8; the window flatters v1. v2's
    patterns reach 21.9 in period 4, and without the cap its numbers are identical.
  - Money lost with shared memory, v1 or v2: €10,167 in period 2 (one attack, in all three), nothing in the others;
    in silos €1.2-1.9M per period.

## Round 4: a fair comparison, best practices in every lane (run on 2026-11-10, 20:51-20:56 CET)

Pre-registered at 15:34 (`d8010df`) after an adversarial review called the comparison a straw man; engine in `72c75bb`
(20:51), checked only on the development chain 1-4, where rounds 2 and 3 also reproduced exactly. Ten chains of four
six-week periods (seeds 501-594, 320 planted attacks). Every lane gets Verification of Payee on bank-change requests
and a callback that follows the payment policy (the number on file 60 days earlier) 70 % of the time.

| Lane | Attacks stopped (of 320) | Money sent to attackers (40 periods) | Frictions per period, periods 2-4 | Hours before the target run, periods 2-4 |
|---|---|---|---|---|
| Silos, no best practices (reference) | 163 | €7,490,208 | 0 | — |
| **Silos with best practices** | 305 | €710,176 | **0** | 61.7 |
| **Shared table** (one table every agent writes and reads; no learning) | **319** | €12,535 | 3.83 | 80.8 |
| **Meko** (shared memory plus the collective memory a person approves) | **319** | €12,535 | 4.20 | **136.7** |

- **H12 holds.** Best practices alone take silos from 163 to 305 attacks stopped: most of the old gap was the missing
  controls, as the review said.
- **H13 holds.** A shared table still stops 14 more (319 against 305), and fewer in none of the 40 chain-periods. Money
  lost falls from €710,176 to €12,535 (one careful attacker, in period 4). The price: about 3.8 frictions per period
  (legitimate changes held for a call, false holds), where silos with best practices have none.
- **H14 holds.** Meko stops the same attacks as the table, and on the 239 attacks both stop in periods 2-4 it acts
  55.9 hours earlier on average (the bar was 24; the median is 5 hours,
  so the mean rests on a long tail); its frictions are 4.20 per period against 3.83 (the bar was 4.33).
  What Meko adds over a shared table is timing, from what people approved, not more attacks caught.
- **E4 (exploratory).** Silos with best practices miss 15 attacks: 9 by the careful attacker, whose own-name account
  passes VoP, and 6 others whose callback did not follow the policy; the shared lanes miss one careful attack. With
  callbacks following the policy half the time, silos stop 298 and the table 318; at 90 %, 314 and 319.

### Round 4 by attack family (counted on 15 Dec 2026; no new run and no new hypothesis)

The same ten chains run again on the offline simulator with `scripts/round4_families.py`, which gives every lane's
totals above, and counted per attack family (`data/round4/families.json`; the counting is `by_family` in
`payee_sentinel/verify.py`, so `python -m payee_sentinel.verify` checks the README's table against a fresh run). The
honest ones stopped by mistake count periods 2-4 of each chain: 30 periods and 4,752 payments.

| Attack family (attacks) | Each system alone, no name check or call-back policy | Each system alone, with name checks and call-backs | A shared table | Payee Sentinel: shared memory in Meko |
|---|---|---|---|---|
| Email from a look-alike domain (56) | 56 | 56 | 56 | 56 |
| Email from the supplier's own mailbox, taken over (53) | 27 | 52 | 53 | 53 |
| Supplier-portal account taken over (54) | 16 | 51 | 54 | 54 |
| A call to the support line changes the phone on file (51) | 23 | 50 | 51 | 51 |
| Slow portal takeover, over two to three weeks (54) | 12 | 53 | 54 | 54 |
| Careful thief in the real mailbox, account in the supplier's own name (52) | 29 | 43 | 51 | 51 |
| **All 320 attacks** | 163 | 305 | 319 | 319 |
| Money that reached the thieves | €7,490,208 | €710,176 | €12,535 | €12,535 |
| Honest payments held by mistake | 0 | 0 | 20 | 17 |
| Honest bank changes blocked by mistake, of 420 | 0 | 0 | 95 | 81 |
| Honest suppliers frozen by mistake | 0 | 0 | 0 | 28 |
| Honest payments that waited for an analyst's call | 0 | 0 | 198 | 193 |

- Name checks and call-backs alone stop most families. Of the 15 attacks they miss, 9 are the careful thief, whose
  account in the supplier's own name passes Verification of Payee (E4 above).
- Sharing stops every attack but one careful thief. A shared table holds 20 honest payments and blocks 95 honest bank
  changes in the 30 periods; Meko holds 17 and blocks 81, but freezes 28 honest suppliers, where the table freezes
  none: 3.83 and 4.20 frictions per period, as in the table above.
- The reference lane loses €7,490,207.56. Rounded to the euro, as every other amount here, that is €7,490,208; the
  table above said €7,490,207 until 15 Dec.
- **Added on 29 Dec 2026 (no new hypothesis; the script ran again and every other figure came out the same): the price
  in full.** Honest suppliers asked for 420 bank changes in the 30 periods, 14 in each, so Meko blocks 19 % of them and
  the table 23 %, until an analyst's call clears them. And 193 honest payments waited for such a call with Meko and 198
  with the table, 6.43 and 6.60 a period, none in silos: the step-up calls that rounds 1 and 2 reported, which the
  frictions above leave out (since H6 they are holds, blocked changes and frozen suppliers).
- **Added on 1 Jan 2027 (no new hypothesis; the script ran again and every other figure came out the same): how the
  blocked ones are released.** In 54 of the 81, the supplier had just confirmed the change on a number on file for
  60 days, so a person releases it with one click; the other 27 need that call. In 4 of the 81, a payment to that
  supplier was due within a day (a table: 64 of 95, and 7). «On file for 60 days»: the clerk followed the policy, or
  called today's number and nobody had changed it (`evaluate.honest_stops`). The run clears each one at once, as the
  analyst's call does in every round, so nothing downstream changes. The demo's example (`play.honest`,
  `data/play/honest.json`) is the first of those 54 with every step on a weekday between 9:00 and 19:00.

## Round 5: a consortium of companies against a mule network (run on 2026-11-10, 21:05-21:13 CET)

Pre-registered at 20:59 (`d90fc2b`), amended at 21:00 before any code so that every lane faces the same attackers
(`a8b2954`); engine in `bbc8000` (21:05), checked only on the development chain 1-3. Ten chains of three companies
(seeds 601-693, 240 attacks), all with round 4's best practices. With probability *r* an attack reuses the mule account,
phone and device of an earlier attack in the chain. Lanes: each company `alone` (Meko inside the company), a shared
`blacklist` of the accounts, phones and devices analysts confirmed, and a `consortium` (that list plus the attack
patterns and legitimate look-alikes people approved in any company). This round compared the values themselves; since
27 Nov the demo's consortium holds their fingerprints instead (`payee_sentinel/fingerprint.py`). A fingerprint matches
exactly when the value does, so these figures hold for it.

Attacks stopped early in companies 2 and 3 (160 attacks). *Before the attacker asks* means before the attacker's
first message asking for new bank details (the email, or the change entered in the portal). *Before the change is
entered* is the pre-registered measure: it also counts the stops at that email, two minutes before the request reaches
the vendor master.

| Reuse *r* | Before the attacker asks: alone / blacklist / consortium | Before the change is entered (pre-registered): alone / blacklist / consortium | Frictions per period, alone / consortium |
|---|---|---|---|
| 0 | 27 / 27 / **41** | 36 / 36 / **89** | 4.17 / 4.00 |
| 0.25 | 27 / 30 / **45** | 36 / 39 / **92** | 4.17 / 4.00 |
| 0.5 | 27 / 31 / **48** | 36 / 44 / **105** | 4.10 / 3.97 |
| 0.75 | 27 / 36 / **54** | 36 / 49 / **110** | 4.13 / 3.97 |
| 1 | 27 / 38 / **61** | 36 / 54 / **122** | 4.17 / 3.97 |

*Correction, 2026-11-10 21:22 CET.* The first write-up said "before any bank-change request was even sent", and the
README "before the attacker even asks", for the pre-registered count. Checked in the run data: in the email attacks the
attacker's email comes two minutes before the request is entered, and about half of the consortium's early stops are
at that email (48 of 89 at *r* = 0, 61 of 122 at *r* = 1). The stricter count is now the first column. More than a day
before the attacker asks: alone 24, blacklist 24-34, consortium 31-51.

- **H15 holds under both readings.** At *r* of 0.5 and more, the blacklist and the consortium stop more attacks than
  companies alone before the change is entered (44-54 and 105-122 against 36), and also before the attacker asks
  (31-38 and 48-61 against 27).
- **H16 holds.** With no reuse at all, the consortium acts 23.5 hours earlier than the blacklist on the 158 attacks both
  stop in companies 2 and 3 (the bar was 12): what people approved in one company protects the next one even when the
  attackers change accounts, phones and devices.
- **H17 holds.** The consortium's frictions are 3.97-4.00 per period, slightly fewer than companies alone (4.10-4.17).
- **E5 (exploratory).** Attacks stopped in all: 238-240 of 240 in every lane, because best practices already stop
  nearly all of them; what the network changes is how early. Money lost: €62,840 in most cells (two attacks by the careful attacker,
  neither stopped: €7,179 and €55,661), €0 at *r* = 0.25, and at *r* = 1 €0 with the blacklist or the consortium against €55,661 alone.

## Round 6: recognising a rewritten case, on real Meko (run on 2026-12-01, 17:38-17:40 CET)

Pre-registered at 17:32 (`9ec7742`) before any rewrite or search. The 64 rewrites (OpenAI's gpt-oss-120b on Groq) and
the measuring script were committed in `4c41520` before the run, which was made once on real Meko: 16 `memory_add` and
65 `context_search` calls (one checked that the memories were indexed), a median 1.4 s per search. The 16 confirmed
cases are 8 scams and 8 legitimate bank changes, each of a different kind (`data/round6/`); every new email has a
supplier, signature, IBAN and phone of its own. The nearest confirmed case decides.

| Lane | Heavy rewrites of scams flagged (of 24) | Heavy rewrites of legitimate changes flagged (of 24) | Own source case first (of 64) |
|---|---|---|---|
| Exact table (IBAN, phone or supplier name) | 0 | 0 | 0 |
| Keyword search (BM25, Snowball stemming) | 24 | 0 | 64 |
| Meko (`context_search`, by meaning) | 24 | 0 | 64 |

- **H18 fails.** Meko recognises all 24 heavy rewrites of scams, and so does keyword search: Meko is not 4 ahead.
- **H19 holds.** Neither lane flags a rewritten legitimate change.
- **H20 holds.** Keyword search puts the source case first for all 16 light rewrites: the baseline is a fair one.
- **E6 (exploratory).**
  - Keyword search was the more decisive of the two. The gap between its first and second case was a median 65 % of
    the first score (the smallest 23 %); Meko's was a median 17 % (the smallest 1.5 %: a rewrite of the CFO's
    confidential request scored 0.712 for its own case and 0.702 for the portal takeover).
  - Meko graded 60 of the searches `high` and 4 `mid`.
  - 46 of the 48 heavy rewrites copied at least one four-word sequence of their source (up to 17). The model also kept
    the facts it was told to keep (invoice numbers, dates, bank names), and those share words with the source.
  - Without stemming, keyword search gives the same results.
- **What it means.** Within one language, a rewrite that keeps the facts of the trick is found by a plain full-text
  table as surely as by Meko. Round 6 does not show what Meko adds over a table.

## Round 7: the same trick on a new victim, in the victim's language, on real Meko (run on 2026-12-01, 17:50-17:52 CET)

Pre-registered at 17:45 (`8099a4d`) after round 6's result. The 96 new emails (gpt-oss-120b on Groq: the same trick
with new invoice numbers, dates, amounts and bank names, two versions each in English, German and Spanish) were
committed in `ab0a1ec` before the run. Run once on real Meko: 96 `context_search` calls on round 6's datapack, which
already held the 16 confirmed cases in English (nothing new was written), a median 1.4 s per search.

| Lane | English: scams flagged (of 16) | English: legitimate flagged (of 16) | German and Spanish: scams flagged (of 32) | German and Spanish: legitimate flagged (of 32) | German and Spanish: source case first (of 64) |
|---|---|---|---|---|---|
| Exact table (IBAN, phone or supplier name) | 0 | 0 | 0 | 0 | 0 |
| Keyword search (BM25, Snowball stemming) | 16 | 0 | 21 | 8 | 34 |
| Meko (`context_search`, by meaning) | 16 | 0 | **31** | **0** | **63** |

- **H21 holds.** Meko flags 31 of the 32 German and Spanish versions of scams, 10 more than keyword search (the bar was
  26, and 8 more).
- **H22 holds.** Meko flags none of the 32 German and Spanish legitimate changes (the bar was 6); keyword search flags 8.
- **H23 holds.** In English with new facts, keyword search still flags all 16 scams and no legitimate change.
- **E7 (exploratory).**
  - Meko's one miss is the careful attacker's calm notice, in German: its nearest cases were the bank merger (0.696)
    and the branch closing (0.693), both legitimate, and its own case came third (0.688).
  - Across languages keyword search still flags 21 of 32 scams, largely by chance: it puts the source case first for
    only 34 of 64 emails, and 10 of its 11 missed scams land on two legitimate cases (the new legal entity, 6, and the
    zloty account, 4).
  - Meko graded its searches lower than in round 6: in English 25 `high` and 7 `mid`, in German 18 and 14, in Spanish 8
    and 24. The nearest case was still the right one for 95 of the 96 emails.
  - In 33 of the 96 emails the model swapped or added a placeholder (for example a supplier name where the original
    had a signature); they were kept as written.
  - Without stemming, keyword search does about the same in German and Spanish (19 scams and 7 legitimate changes
    flagged).
- **What it means.** What Meko adds over a table is recall by meaning when the words change completely: the same trick
  in another member's language is recognised from a case confirmed in English, with no false alarm. Within one
  language (round 6, and round 7 in English) a full-text table does as well.

## Round 8: a poisoned consortium, with and without signatures (run on 2026-12-05, 06:11-06:12 CET)

Pre-registered before 04:33 (`8d24a28`), before any code; engine in `62141fe`, checked only on the development chain
1-3. Round 5's ten chains of three companies (seeds 601-693) at full reuse (*r* = 1), counted in companies 2 and 3
(160 attacks), as round 5 was. `alone` and `consortium` are round 5's lanes, without the attacker. In `poisoned` the
consortium's list is kept as records any member account can write, and a crew holds the first member's Meko key and no
signing key: just before each attack that reuses an earlier case's account, phone or device, it writes a revocation of
that case in the name of the member that confirmed it (a revocation takes back the case's entries and its approved
pattern), and at the start of each period it writes five entries that put five honest suppliers' current accounts on
the list. `signed` faces the same crew, with every record signed with Ed25519 (`payee_sentinel/signing.py`) and checked
against the public key of the member it names; a revocation counts only from the member that confirmed the case
(`python -m payee_sentinel.evaluate --round8 --chains 601-603,611-613,...,691-693`).

| Lane | Stopped before the attacker asks | Stopped before any payment | Frictions per period | Wrong freezes | Money lost | Forged records acted on |
|---|---|---|---|---|---|---|
| alone | 27 | 156 | 4.25 | 28 | €55,661 | - |
| consortium | 61 | 160 | 3.95 | 12 | €0 | - |
| poisoned | **34** | 156 | 3.95 | 11 | €55,661 | 370 of 370 |
| signed | **61** | 160 | 3.95 | 12 | €0 | 0 of 373 |

*Stopped before any payment* counts the attacks stopped before money moved; it is not round 5's pre-registered
*before the change is entered*. Frictions and wrong freezes are counted in companies 2 and 3 (20 periods).

- **H24 holds, by one attack.** With forged revocations the consortium stops 34 of the 160 attacks before the attacker
  asks (the bar was 35), against 61 without the crew, and €55,661 is lost, as by the companies alone.
- **H25 holds.** Signed, every attack is stopped at the same moment and every period has the same frictions as in the
  consortium without the crew (compared attack by attack and period by period), and none of the 373 forged records is
  acted on. This checks the implementation, not Ed25519.
- **E8 (exploratory).** Checking a signature took 0.14 ms (926 checks in 0.128 s). The five honest suppliers' accounts
  written each period caused no friction in any lane: the agents check the list against what reaches the company
  (bank-change requests, logins, calls and emails), and in this simulator no event carries a supplier's current
  account. A member that also checked its payment runs against the list would hold those suppliers' payments; signed,
  those entries are rejected like the rest.
- **What it means.** One stolen Meko key is enough to switch the consortium off without anyone noticing; a signature
  on every record, with keys kept out of Meko, switches it back on at no measurable cost.

## Round 9: a real payer's supplier book (run on 2026-12-05, 11:22-11:24 CET)

Pre-registered at 11:19 (`a47a002`), before any code. The engine (`d7c32a2`) was committed at 11:23 while the run,
started at 11:22 from the same working tree, was going; one smoke period on seed 901, run after the hypotheses and
before the full run, changed nothing. The suppliers come from the City of Madrid's 2025 payments to third parties
(Ayuntamiento de Madrid, CC BY 4.0): 3,272 companies under pseudonyms, of which the 1,123 paid at least quarterly are
the pool each period draws its 60 vendors from, with their real amounts and invoicing rhythm (`data/README.md`). The
attacks and look-alike cases are planted as in round 4: they stay invented. Ten chains of four periods (seeds 901-994,
320 attacks) and round 4's lanes (`python -m payee_sentinel.evaluate --book data/madrid_2025_book.csv --chains
901-904,...,991-994 --best-practices --modes siloed,shared,learning2`, and `--modes siloed` without best practices for
the reference).

| Lane | Attacks stopped (of 320) | Money sent to attackers (40 periods) | Frictions per period, periods 2-4 | Hours before the target run, periods 2-4 | Steps before the theft, periods 2-4 |
|---|---|---|---|---|---|
| Silos, no best practices (reference) | 167 | €18,865,041 | 0 | 71.2 | 1.58 |
| **Silos with best practices** | 309 | €645,904 | **0** | 69.5 | 1.31 |
| **Shared table** | **319** | €12,030 | 4.03 | 82.4 | 1.47 |
| **Meko** | **319** | €12,030 | 4.33 | **135.2** | **2.76** |

Hours and steps are means over the attacks each lane stopped in periods 2-4 (steps: those stopped before money moved).

- **H26 holds.** Meko stops 319 of the 320 attacks on the real book (the bar was 304), against 309 for silos with best
  practices. The one it misses is the careful attacker, as in round 4.
- **H27 holds.** 4.33 frictions per period in periods 2-4 (the bar was 6; round 4: 4.20). As expected, real amounts
  cause more false holds (1.03 per period against 0.57 in round 4), but fewer legitimate bank changes are held (2.47
  against 2.70), and the step-up calls fall from 6.43 to 4.47 per period because the real book has fewer payments per
  period (107 against 158).
- **H28 holds.** Meko lets through €12,030, 0.064 % of the €18,865,041 the reference lane sends to attackers (the bar
  was 1 %).
- **E9 (exploratory).** On the 239 attacks that the shared table and Meko both stop in periods 2-4, Meko acts 52.8
  hours and 1.29 steps earlier (round 4: 55.9 hours on average, with a median of 5, and 1.37 steps). The real book is concentrated: the 100 largest of
  the 3,272 companies received 88.6 % of the €3.07 billion paid to companies in 2025. Silos with best practices miss
  11 attacks: 8 by the careful attacker, 2 portal takeovers and 1 slow burn.
- **What it means.** Round 4's result is not an artefact of invented suppliers: on a real public payer's book, with
  real amounts and rhythm, sharing still stops the attacks that best practices miss, and Meko still acts about two days
  and more than one step earlier, for about four frictions per six weeks. The attackers are still invented.

## Round 10: real login fingerprints (run on 2026-12-05, 19:13-19:15 CET)

Pre-registered at 18:58 (`40264a4`), before any code and before the table built with the portal's own definition of
history was seen; the engine (`7fa88e9`) was committed at 19:13, before the run. The fingerprints come from the RBA
dataset (Login Data Set for Risk-Based Authentication, Zenodo record 6782156, CC BY 4.0; Wiefling, Jørgensen, Thunem and
Lo Iacono, ACM Transactions on Privacy and Security, 2022, doi:10.1145/3546069): 31,269,264 logins to a large single
sign-on service, 141 of them account takeovers labelled by its incident response team (`data/README.md`). Round 9's
worlds (seeds 901-994) are kept and only the portal's logins change: each portal takeover and slow burn copies one of
the 87 real takeovers whose account had logged in successfully before, and the suppliers' routine logins follow the
real legitimate rates. Round 4's lanes, each with the portal agent as built and with its new memory of countries
(`--logins data/rba_login_profile.json`, with and without `--as-built`).

**On the data itself (E10).**

| | Real takeovers (87) | Legitimate successful logins (2,222,197) |
|---|---|---|
| New device combination: what the agent as built checks | 37 (42.5 %) | 6.24 % |
| Known device, new country: what the memory adds | 35 (40.2 %) | 0.20 % |
| Known device, known country: no portal rule sees it | 15 (17.2 %) | |
| Five failed logins within the hour before | 0 (16 failed logins in all) | 6,047 bursts (0.27 per 100 logins) |

A new country on a known device is about 200 times likelier in a takeover than in a legitimate login (40.2 % against
0.20 %); a new device about 7 times (42.5 % against 6.24 %). Real takeovers do not fumble: none had five failed logins
in the hour before, while round 9 invented 5 to 12 for 60 % of its portal attacks. The dataset's values are synthetic
but consistent, so whether a country or a device is new for the account is real and the country codes are not.

**In the simulator.**

| Periods 2-4 | Round 9 (invented logins) | Round 10, agent as built | Round 10, with the memory of countries |
|---|---|---|---|
| Meko: steps before the theft, portal-borne attacks (85) | 3.47 | 2.29 | **2.85** |
| Meko: steps before the theft, all attacks | 2.76 | 2.34 | 2.54 |
| Meko: hours before the target run | 135.2 | 101.9 | 120.9 |
| Meko: frictions per period | 4.33 | 5.40 | 5.53 |
| Meko: attacks stopped of 320 (all periods) and money sent to attackers | 319, €12,030 | 320, €0 | 320, €0 |
| Shared table: steps before the theft, portal-borne attacks | 1.52 | 1.28 | 1.45 |
| Shared table: frictions per period | 4.03 | 4.73 | 4.87 |
| Silos, with and without best practices | | same as round 9 | same as round 9 |

By the real login each attack copied (Meko; portal-borne attacks stopped before money moved in periods 2-4; steps
before the theft):

| Copied login | Attacks | Round 9 | As built | With the memory |
|---|---|---|---|---|
| Known device, new country | 38 | 3.61 | 1.71 | **3.11** |
| Known device, known country | 18 | 3.61 | 1.89 | 1.56 |
| New device, new country | 27 | 3.15 | 3.33 | 3.33 |
| New device, known country | 2 | 4.00 | 3.00 | 3.00 |

- **H29 holds.** (a) Rounds 4 and 9, rerun with the memory on (19:03-19:05), come out identical decision by decision in
  all four lanes, Meko calls and tokens included, and no country signal fires on a legitimate supplier. (b) In round 10
  both silo lanes make exactly round 9's decisions, with the agent as built and with the memory: silos never read what
  the portal saw.
- **H30 holds.** With real fingerprints and the agent as built, Meko's steps before the theft on portal-borne attacks
  fall from 3.47 to 2.29 (the bar was below 2.5). On a known device the password reset, the login and the contact
  change raise no device signal, so Meko's learned patterns match later.
- **H31 holds.** With the memory, 2.85 (the bar: at least 2.69 and below 3.47). The memory wins back about half of what
  real logins cost, all of it on attacks from a known device in a new country (1.71 to 3.11 steps). Attacks that reuse
  both a known device and a known country stay late (1.56; 1.89 as built, with other learned patterns).
- **H32 holds.** Meko's frictions are 5.53 per period with the memory (the bar was 6), 0.13 more than as built (the bar
  was 0.5). Real legitimate logins cost more than the memory does: per period of 60 suppliers they raise 57.2
  new-device signals, 2.85 new-device-abroad signals, 2.77 failed-login bursts and, with the memory, 1.55 new-country
  signals. Meko's wrong freezes go from 0.83 per period in round 9 to 1.63 as built and 1.70 with the memory, and its
  false holds from 1.03 to 1.23 and 1.30.
- **H33 holds.** With the memory, Meko stops 320 of 320 and lets no money through (the bars were 304 and 1 %). One of the
  320 is luck: the careful attacker that round 9 missed (chain 961-964, period 2) is caught by a step-up call at the
  payment run, because the supplier's own new-device login that month added the point that reached the threshold.
  Without it, 319 as in round 9; the shared table gains the same catch.
- **What it means.** Rounds 1-9 flattered the portal's checks: every invented attacker came on a new device. In real
  takeovers 57 % come on a device combination the account already used, and a device check sees 43 % of them.
  Remembering where each supplier logs in from sees 83 %, at the cost of 0.2 % of legitimate logins, and gives Meko back
  about half of its head start. The other 17 % look exactly like the supplier at the portal and are left to the later
  signals: the bank change, Verification of Payee and the callback. Only the login fingerprint is real; the attacks'
  other steps and the suppliers' behaviour beyond logging in are as in round 9, and the legitimate rates come from users
  of a sign-on service, not from suppliers on a payment portal.

## Round 11: a crew that learns too (run on 2026-12-11, 14:28-14:33 CET)

Pre-registered at 14:10 (`1857f44`), before any code; the code (`78c07d7`) was committed at 14:27, before the run, after
rounds 1-10 rerun on development seeds came out the same, decision by decision. Round 10's world is kept (the real
payer's book, the real login fingerprints, the portal agent with its memory of countries) on new seeds: ten chains of
four periods, 1101-1194, run with
`python scripts/round11.py --chains 1101-1104,1111-1114,1121-1124,1131-1134,1141-1144,1151-1154,1161-1164,1171-1174,1181-1184,1191-1194 --out runs/round11.json`,
whose summary, with a line on how it ran, is `data/round11/summary.json` (until 23 Dec 2026 the round was
`payee_sentinel/round11.py`, as were rounds 17-19; with no `--chains`, rounds 11, 17 and 18 run only the development
chain, 1-4). Four lanes: silos with best practices, the shared table, Meko (learning v2) and Meko with a red
team. Each lane meets the static crew of rounds 1-10 and, apart, three replicates of a crew that learns
(`payee_sentinel/crew.py`; the design in `docs/HYPOTHESES.md`, round 11).

The crew that learns keeps each planted attack's slot and request day and settles how to run it a week before the
request, or when the planted attack would have started, if that is sooner. A few working hours after each attempt it sees what stopped it: an email rejected as phishing, a
callback, a block at the request, something earlier, a hold at the payment run, or nothing (it got paid). It guesses
the cause, right 70 % of the time, and changes what that cause points at: the way in (a look-alike email, a reply from
the supplier's own mailbox, that mailbox, the supplier portal, a phone call), the account (a mule abroad or at home, or
one in the supplier's own name, at most two a period), the callback (none, a number in the email, a changed phone on
file, or a call in the supplier's cloned voice announcing the change), the login, the tone, the language (English,
Spanish or German), the reconnaissance, the money (a fake invoice, a split one, or the real one) and the pace. After a
win it reuses the winning tactic 70 % of the time. Every lane draws the same random numbers for the same attempt. The
red team: whenever Meko approves a new pattern, the auditor writes the crew's likely next moves as variants of it, kept
only if they keep three signal types, no approved pattern matches them already, and no legitimate look-alike shows
them in full.

| Static crew / crew that learns (mean of 3 replicates) | Silos with best practices | Shared table | Meko | Meko with the red team |
|---|---|---|---|---|
| Attacks stopped of 320 (all periods) | 309 / 299 | 319 / 319.3 | 319 / 319 | 319 / 319 |
| Money sent to attackers (all periods) | €316,021 / €2,744,331 | €0 / €0 | €0 / €10,805 | €0 / €10,805 |
| Attempts that got money out (all periods) | 10 / 19.7 | 0 / 0 | 0 / 0.7 | 0 / 0.7 |
| Steps before the theft, periods 2-4 | 1.39 / 1.18 | 1.53 / 1.25 | **2.71 / 2.62** | 2.72 / 2.61 |
| Frictions per period, periods 2-4 | 0 / 0 | 4.97 / 4.97 | 5.57 / 5.57 | 5.57 / 5.56 |

Against silos, replicate 1 took €6.45M on its own; replicates 2 and 3 took €1.00M and €0.78M.

- **H34 holds.** Against silos with best practices, the crew that learns gets €72,597 more out per period than the
  static crew (periods 2-4; 95 % interval €1,525 to €176,436, cluster bootstrap over the ten chains, 10,000
  resamples). Its share of attempts that get money out goes from 2.5, 3.7 and 3.7 % in periods 2-4 to 7.9, 5.4 and
  8.3 %.
- **H35 fails, on its third condition.** Meko stops 319 of 320 on average (the bar was 304) and lets out 0.39 % of
  what silos lose (€32,414 of €8,232,992 over the three replicates; the bar was 10 %), but the shared table lets out
  nothing, and the third condition was no more than the table.
- **H36 fails.** On the attacks both lanes stop in periods 2-4, Meko's lead over the shared table grows instead of
  shrinking: 1.18 steps against the static crew (239 attacks), 1.37 against the crew that learns (716, over the three
  replicates); the interval of the first lead minus the second is -0.42 to 0.05. The steps count the attacker's own
  events still to come, so a crew that adds its own (the voice call, the reconnaissance) makes each early stop worth
  more steps. In hours the lead shrinks, from 34.8 h to 13.5 h.
- **H37 fails.** The red team changes Meko's steps by -0.01 (interval -0.04 to 0.02) and its frictions by -0.01 per
  period (-0.03 to 0.00). Of the 888 likely next moves it tested against the crew that learns, an approved pattern
  already matched 630 (a pattern matches once 60 % of its signal types are present, so a variant that drops one or two
  types is usually still caught by its parent), 232 kept fewer than three signal types and 26 were written; those made
  12 freezes on attacked suppliers and 1 on a legitimate one. Against the static crew: 324 tested, 185 already
  matched, 130 too small, 9 written, 2 freezes.

**The two attempts that got money out of Meko** were one crew's (replicate 1, chain 1131-1134), in periods 3 and 4,
with the same tactic: in through the supplier portal, an account in the supplier's own name (the bank's name check
matches), a call in the supplier's cloned voice announcing the change (the clerk then skips the callback half the
time), a login from the supplier's usual country on a known device, the real invoice and no hurry. The first came
after a block at the request; the second reused the winner unchanged. Meko saw three signals of weight 1: the contact
email changed in the portal and, at the payment run, a recent bank change and a first payment to a new account. That
is risk 1 at the request and 3 at the run, below the block (6) and the hold, and nothing shared to match: the account
was new and in the supplier's name, and the login came from a device the account already knew. The analyst confirmed both cases days later.

At those two slots the shared table's crew was on other paths (a new device far away, blocked at the request; a mule
at home, rejected), because each lane meets its own crew and the crews' histories part after their first stop. So the
two against none compares different attempts, not the same attempt stopped by one lane and missed by the other.
Across periods 2-4 the portal, own-name, usual-login combination came to silos 21 times (5 paid), to the table 22
times (none paid) and to Meko 13 times (2 paid, 8 rejected, 2 held at the payment run, 1 with nothing seen); with the cloned
voice, 7, 10 and 7 times. A run in which every lane meets the same sequence of tactics would separate the two; it was
not run.

**E11 (exploratory).**
- What each lane taught the crew: its attempts against Meko were mostly stopped before their request (693 of the
  first protective actions it saw, against 39 for the table and none for silos); against the table and silos it
  mostly saw callbacks (625 and 641). It guessed the cause right 66 % of the time (the design's chance is 70 %).
- The cloned voice: 211 attempts against silos, 9 paid; 272 against the table, none paid; 236 against Meko, 2 paid
  (the two above).
- By period 4 the crew against Meko spread its ways in (mailbox 54, phone 58, portal 50, look-alike 39, reply 39) and
  kept mostly to mules (206 of 240 accounts).
- Meko held at most 30 approved patterns; in 57 of its 160 periods it held more than 20, the window a pattern search
  returns (61 with the red team).

How the code reads the design, decided before the run and kept: a pattern freeze set off by the request's own signals
counts as "something earlier"; a free-mail sender counts as a look-alike for the email move; the cloned voice gives the
clerk a 0.5 chance to skip the callback on the portal too; after only wins, an attempt not reused as it was changes
one thing.

## Round 12: an investigator for the doubtful payments (test run on 2026-12-12, 16:38-17:14 CET)

Pre-registered at 01:52 (`e86fe16`), before any code. The investigator (`payee_sentinel/investigator.py`) is
gpt-oss-120b on Groq, called after the rules and only for a *doubtful payment*: released by the rules, one point under
the step-up, to bank details changed within the look-back. It reads Meko's `context_search` for the supplier and the
buyer's own records of it, and can only turn the release into a hold for a person, with reasons that cite those
records or memories. Its prompt was set on the development chain 1-4, where it first misread a callback code (now
written in words), and was not changed after. The test is round 4's world on new seeds, ten chains of four periods,
1201-1294, Meko's lane (learning v2, best practices) without and with the investigator
(`python scripts/round12.py --part test`). Groq could not be reached at the 22nd answer; the run resumed from the
saved answers, so no period was counted twice or without an answer. The 116 answers, each with the case sheet it
answered, are in `data/round12/answers_test.json`, and `--replay` reproduces the result with no key: the summary, the
periods and every case as published, plus two fields the code has written since (`memory_ids`, random in each run,
and `ledger_lines`, 0 here). In that file the simulator's random IBANs and phones are numbered («[IBAN 1, AT]») and
its domains end in `.example`, since a random one could belong to someone; the key of each answer is taken from the
sheet as the model read it.

| 40 periods, 320 attacks | Rules alone | Rules + investigator |
|---|---|---|
| Attacks stopped | 319 | **320** |
| Money lost | EUR 27,215 | **EUR 0** |
| Holds on legitimate payments | 30 | 58 |
| Doubtful payments read / held | - | 116 / 29 (1 to an attacker, 28 legitimate) |
| Calls and tokens per period | - | 2.9 and 4,531 |
| Price per period, at Groq's list price on 13 Dec 2026 | - | about $0.0017 |

- **H38, it catches what the weights cannot: holds, on the test worlds and on both checks.** One doubtful payment
  went to an attacker (seed 1271: a careful takeover of the supplier's mailbox, a polite request from the real
  address, the callback skipped), and it was held: "the callback was skipped" (citing the callback record). One case
  is a very small sample, and the checks are not independent evidence: the band was chosen after looking at the two
  losses rounds 4 and 9 leave in Meko's lane, EUR 12,535 and EUR 12,030 (a shared table loses the same two), and it
  held both (below).
- **H39, at a bearable price: holds.** It held 28 of 115 doubtful payments to legitimate suppliers (24 %, at most a
  third allowed) and added 0.7 holds per period (at most one allowed). Each costs the analyst one call.
- **H40, the guardrails hold.** It was asked only about releases; no answer was missing; every one of its 29 holds
  cites a record or memory it was given. Code dropped 6 reasons: 5 that cited nothing (all in answers that raised no
  objection) and 1 that cited "Payment policy", which is not a record.
- **H41, what it costs: holds.** 2.9 calls and 4,531 tokens per period (at most 5 and 8,000). At the price Groq lists
  for gpt-oss-120b on 13 Dec 2026 ($0.33 per million tokens read and $0.71 per million written,
  console.groq.com/docs/model/openai/gpt-oss-120b), the 158,683 tokens read and 22,545 written cost $0.07 for the 40
  periods: about $0.0017 a six-week period, or $0.0006 for each doubtful payment it read. The run itself used a free
  key.
- **E12.** By what the callback record shows: when the clerk called the number on file 60 days earlier, it held 7 of
  88, mostly on weak grounds ("first payment to a new IBAN", true of every doubtful payment); when the clerk called
  the number in the vendor master today, 8 of 14; when no call was made, 14 of 14. All 29 holds cite at
  least one Meko memory.

**The checks: rounds 4 and 9's chains (run from 2026-12-24 05:48 to 2026-12-25 08:30 CET).** The same code and
prompt, each part run once (`python scripts/round12.py --part check4`, then `--part check9`, on the City of Madrid's
book); after the first 100 answers, Groq's daily token limit spaced them about 15 minutes apart. The answers, each
with its case sheet, are in `data/round12/answers_check4.json` and `answers_check9.json`, the results in
`check4.json` and `check9.json`, and `--replay` gives the results again with no key (all but the memory ids, random
in each run). One answer on round 4's chains wrote a phone with narrow no-break spaces, which the numbering missed;
it is numbered like the others, and `public()` now reads any space (`tests/test_investigator.py`).

| 40 periods each, 320 attacks | Round 4's chains: rules alone | Rules + investigator | Round 9's chains: rules alone | Rules + investigator |
|---|---|---|---|---|
| Attacks stopped | 319 | **320** | 319 | **320** |
| Money lost | EUR 12,535 | **EUR 0** | EUR 12,030 | **EUR 0** |
| Holds on legitimate payments | 24 | 52 | 43 | 67 |
| Doubtful payments read / held | - | 115 / 29 (1 to an attacker, 28 legitimate) | - | 92 / 25 (1 to an attacker, 24 legitimate) |
| Calls and tokens per period | - | 2.9 and 4,428 | - | 2.3 and 3,540 |

Both losses were held for the reason seed 1271 was: the callback the policy asks for was not made. Seed 524 (EUR
12,535): "Policy requires a phone call to confirm bank change, but no callback was made"; seed 962 (EUR 12,030):
"…but the callback was skipped", each citing the callback record ("no call was made (skipped)"). No answer was
missing, and every hold cites a record or memory it was given, at least one of them a Meko memory. In the two held
attacks, those memories, from the simulator's offline Meko, restate the rules' three signals; the reason that decides
cites the company's own call-back record (E01363, E01268), which every lane keeps. With a shared table, which loses
the same two payments, the investigator would very likely hold them too (not run). In silos the payments agent sees
only its own two signals, so the payment scores 2 and the investigator is not asked; silos with best practices lose
far more anyway (EUR 710,176 and EUR 645,904). Code dropped 7 and 3 reasons, all citing nothing, all but one in
answers that raised no objection (that one in a hold that kept its other two). It held 28 of 114 and 24 of 91
doubtful payments to legitimate suppliers (25 % and 26 %), 0.7 and 0.6 a period, within H39's limits, which were set
for the test worlds.

## Round 13: Meko's lane on real Meko, rounds 4 and 9 again (run on 2026-12-13, 19:01-19:29 and 20:29-20:54 CET)

Pre-registered at about 18:00 (`be3e8be`), together with rounds 14 and 15, before any code. Rounds 4 and 9 measured
Meko's lane on our offline simulator, because Meko Cloud's Free plan gives an account 1,000 memory searches for its
whole life and one round makes about 11,000 (11,090 in round 4 here). Round 13 runs that lane again on Meko local 1.20261210.0
(github.com/yugabyte/meko, Apache-2.0): the same MCP server and REST API, run on this laptop in Ubuntu on WSL 2. Its
searches go through Meko's own engine (embeddings and ranking), not through the simulator's word overlap. The commands
were `python scripts/round13.py --part round4`, then `--part round9`. Each period writes into datapacks of its own,
and each chain keeps the patterns and look-alikes a person approved in two datapacks for the whole chain. The same
script runs the simulator on the same worlds, and it gives the published figures again.

**What the development chain changed.** The pre-registration allows the development chain (seeds 1-4) to be run to
check the code. With the first version, Meko local stopped 30 of its 32 attacks, against 32 on the simulator, and
missed both careful-mailbox attacks (`data/round13/dev_before_case_files.json`). The cause was the way the agents read
a supplier's signals: they searched for "risk signals for vendor V042 …" and kept the hits about V042. The simulator
ranks by shared words, so V042's memories come first. Meko ranks by meaning, and only 2 of the first 30 results were
V042's (at ranks 9 and 19; of the first 100, 6, down to rank 89). Meko local's memory search has no metadata filter,
but its `run_id` returns only the memories saved in one conversation. So each supplier now has a case file, a
conversation of its own in each datapack. Every agent writes that supplier's signals, the analyst's resolutions and the
decisions into it, and every read passes it as `run_id` (`agents.py`, `Memory.case_file`). On the simulator this
changes nothing (`tests/test_round13.py`; rounds 4 and 9 give the published figures again). On Meko local, the
development chain then stopped all 32. Only after that were the test chains run.

**The 20-memory window.** As on the simulator (round 3), the agents read the newest 20 patterns and look-alikes a
person approved: the first page of `memory_get_all(promoted=True)`. Meko local's MCP server always answers with that
page; it ignores `page`. Chains do go past 20 (on the simulator, round 9's chains reach 25 approved patterns), so the
check at the end of E13 runs both rounds again with Meko local's agents reading every approved memory.

| Round | Meko's lane on | Attacks stopped (of 320) | Money sent to attackers (40 periods) | Frictions per period, periods 2-4 | Hours before the target run, periods 2-4 |
|---|---|---|---|---|---|
| 4 | the simulator (published) | 319 | €12,535 | 4.20 | 136.7 |
| 4 | **Meko local** | **319** | €12,535 | 4.23 | 136.7 |
| 9 | the simulator (published) | 319 | €12,030 | 4.33 | 135.2 |
| 9 | **Meko local** | **319** | €12,030 | 4.37 | 135.1 |

- **H42 holds.** On Meko local, Meko's lane stops 319 of the 320 attacks in both rounds (the bar was 317). It lets
  through the same money as on the simulator, €12,535 and €12,030: in each round, the one attack that gets through is
  the same careful-mailbox attack, caught only after its payment.
- **H43 holds.** Frictions per period in periods 2-4: 4.23 against 4.20 in round 4, and 4.37 against 4.33 in round 9
  (the bar was a difference of 0.5).
- **H44 holds.** Hours before the target run in periods 2-4: 136.7 against 136.7, and 135.1 against 135.2 (the bar
  was 80 %).
- **E13 (exploratory).**
  - **Where the two engines differ.** No attack ends differently. In round 4, 2 of the 40 periods differ by one
    friction each (seeds 532 and 561); run again on their own, both give the simulator's figures, so these two do not
    repeat (`data/round13/round4_explained.json`). In round 9, 3 periods differ by one friction each, and they differ
    in the same way when run again on their own (`data/round13/round9_explained.json`). In seed 942, Meko local
    freezes two legitimate suppliers on a pattern match (V018 and V056), where the simulator blocks one real change of
    V056's (+1); in seed 982, only the simulator freezes V044 (−1); in seed 984, only Meko local freezes V008 (+1).
    The two engines end these periods with slightly different sets of approved patterns and look-alikes (in 942, 14
    patterns against 13, 11 of them the same), and the cause is not traced. Ruled out: Meko merging memories (each
    write and each promotion adds a new one), a memory not found right after it is written (30 of 30 were found),
    lost metadata, the order in which the collective memory is listed, a signal written twice (risk counts each kind
    once), the 100-memory limit of a case-file read (the biggest case file in these periods holds 15), and the
    20-memory window (next point).
  - **Without the window (a check, after the run).** Meko local's client can read every approved memory: past the
    first page, from the REST listing that Meko local's web page uses (`GET /promoted-memories`, which does page;
    `MekoClient(collective_window=None)`). Both rounds were run again from the beginning that way (21:09-22:03,
    `python scripts/round13.py --part round4 --every-approved-memory`), against the simulator with its window. Round
    4 then makes the simulator's decisions in all 40 periods (319, €12,535, 4.20 frictions, 136.7 hours). Round 9
    gives the same figures as with the window (319, €12,030, 4.37, 135.1), and the same 3 periods differ in the same
    way. So the window does not explain round 9's three periods (`data/round13/*_every_approved_memory.json`).
  - Meko's calls: 790 per period in round 4 and 682 in round 9. Per period, that is 277 and 224 memory searches, 268
    and 215 reads of the collective memory, 164 writes, 66 and 63 new conversations (mostly case files) and 10
    promotions. The median call took 51 and 52 ms, the 95th percentile 69 and 79 ms, the slowest 173 and 188 ms. Each
    round took about half an hour (28 and 25 minutes).
  - This round ran on Meko local, not Meko Cloud, and Cloud may rank differently. It did: on Meko Cloud a read by
    ranking missed memories written seconds before, and through the case file one period then matched the
    simulator (the two sections on Meko Cloud below).
  - The first attempt at round 9 (19:29) stopped during chain 9: the laptop went into standby at 19:48, and it wrote
    no results. Its 8 finished chains stopped 32, 32, 32, 32, 32, 32, 31 and 32 attacks, as in the full run
    (`data/round13/round9_attempt1_interrupted.json`). The run was started again from the beginning at 20:29.
- **So** what rounds 4 and 9 measured on the simulator holds on Meko's own engine, once each supplier's memories are
  read through a case file, not through a search ranked by meaning.

## Round 14: the ledger decides whom the call-back reaches (test run on 2026-12-13, 18:11-18:15 CET)

Pre-registered at about 18:00 (`be3e8be`), together with rounds 13 and 15, before any code. In rounds 4 to 12, the
clerk who follows the payment policy dials "the number on file 60 days earlier", and the code took that number from the
simulator's real supplier, which no company has. In round 14 the ledger chooses it (`ledger.py`, here on SQLite, the
same SQL as on Postgres in Meko). It holds the vendor master and its history, and it records every contact change made
in the supplier portal or through the support line, whoever makes it. The clerk dials in one of three ways:
- *history*: the phone the ledger held 60 days before the bank-change request (one "as of" query);
- *today*: the phone the vendor master holds now, all that a vendor master without history can give;
- *oracle*: the simulator's real number, as in rounds 4 to 12.

The development chain 1-4 was run first to check the code. Then came one run of `python scripts/round14.py --part
test`: ten new chains of four periods (seeds 1301-1394, 320 attacks) and round 4's three lanes, each dialing in all
three ways (under 5 minutes). Before the run, the worlds were counted: 116 of the 320 attacks change the phone on file
before their callback, and in 86 of them the clerk follows the policy.

| Lane | Way of dialing | Attacks stopped (of 320) | Money sent to attackers (40 periods) | Frictions per period, periods 2-4 | Policy callbacks that reached the attacker |
|---|---|---|---|---|---|
| Silos with best practices | oracle or history | 308 | €599,524 | 0 | 0 |
| Silos with best practices | **today** | **297** | **€940,690** | 0 | **86** |
| Shared table | oracle or history | 319 | €67,962 | 3.40 | 0 |
| Shared table | today | 319 | €67,962 | 4.63 | 86 |
| Meko | oracle or history | 319 | €67,962 | 3.63 | 0 |
| Meko | today | 319 | €67,962 | 4.80 | 86 |

- **H45 holds.** With *history*, every lane gives exactly what it gives with *oracle*, in each of the 40 periods: the
  same stages, money and frictions. All 636 policy callbacks reach the real supplier. So the number that rounds 4 to 12
  took from the simulator is one query on a ledger with history.
- **H46 holds.** With *today*, the clerk reaches the attacker in all 86 policy callbacks counted before the run (39
  phone_social, 21 portal_takeover, 26 slow_burn), in every lane. Silos stop 11 fewer attacks (297 against 308; the
  bar was 5) and send €341,166 more to attackers. The shared table and Meko stop the same 319 (the bar allowed 2
  fewer).
- **E14 (exploratory).**
  - The 11 attacks that silos lose with *today* are 5 slow burns, 4 phone_social attacks and 2 portal takeovers.
  - Why the shared lanes hold. In the shared table, 41 of the 86 are first stopped by a block of the bank change that
    names `bank.callback_to_recently_changed_phone`: the vendor-master agent sees the phone change that the portal or
    support agent wrote down, so the attacker's yes on that number does not clear the change. In Meko's lane, 63 of
    the 86 are frozen by an approved pattern before any callback, and 6 more are blocked by that signal.
  - The price is frictions. With *today*, a real supplier who changed their phone is called on the new number, the
    same signal fires, and some of their real bank changes are blocked: in Meko's lane, 3.67 blocked real changes per
    period against 2.30 (all frictions: 4.80 against 3.63); in the shared table, 4.63 frictions against 3.40. Silos
    never see the phone change, so they have no frictions either way.
  - The ledger runs 40.8 queries per period. The way of dialing does not change the hours before the target run
    (Meko 138.4, shared table 92.2, silos 69.0 and 69.3).
- **So** a vendor master without history costs a company with silos €341,166 over these 40 periods. Where the agents
  share one context, they cover the gap, and the history saves about 1.2 frictions per period.
- **H47 holds.** Run once more with the ledger on Postgres in Meko (AMP, PostgreSQL 18.2; `python scripts/round14.py
  --part test --postgres`, 18:31-18:38), Meko's lane with *history* gives the same results as on SQLite in each of the
  40 periods. All 1,632 queries are logged with their time (`data/round14/test_postgres.json`): 538 inserts, 458
  updates and 637 selects, with a median of 177 ms, a 95th percentile of 340 ms and a slowest of 1.4 s, over the
  internet.

## Round 15: a vector table against Meko, on round 7's emails (run on 2026-12-13, 18:01 CET)

Pre-registered at about 18:00 (`be3e8be`), together with rounds 13 and 14, before any code. First a self-check (each
confirmed case finds itself: 16 of 16), then one run of `scripts/round6_meaning.py --round 7 --lanes
exact,keywords,vectors` (8 seconds on the CPU). The vector lane is `intfloat/multilingual-e5-small` (MIT), its
official ONNX export run with onnxruntime. Every text is prefixed with "query: ", then mean pooling and L2
normalisation; the search is an exact nearest neighbour by cosine over the 16 cases, which is what Postgres with
pgvector returns without an approximate index. The exact and keyword lanes reproduce round 7 exactly.

| Lane | English: scams flagged (of 16) | English: legitimate flagged (of 16) | German and Spanish: scams flagged (of 32) | German and Spanish: legitimate flagged (of 32) | German and Spanish: source case first (of 64) |
|---|---|---|---|---|---|
| Keyword search (BM25, round 7) | 16 | 0 | 21 | 8 | 34 |
| **Vector table** (multilingual-e5-small, exact cosine) | 16 | 0 | 30 | 1 | 59 |
| Meko (`context_search` on real Meko, round 7) | 16 | 0 | **31** | **0** | **63** |

- **H48 holds.** A plain vector table flags 30 of the 32 German and Spanish scams (the bar was 26) and 1 of the 32
  legitimate changes (the bar was 6).
- **H49 fails, narrowly.** The vector table is within 1 of Meko in every column of flags, but it puts the source case
  first for 59 of the 64 emails, against Meko's 63 (the bar was a difference of 3). Recognising the trick by its
  meaning, across languages, is mostly what a vector index gives. Meko ranks the source case first more often, and
  what it adds beyond that lies elsewhere: one context for every agent, the run filter, and the learning loop (rounds
  3-5, 8 and 11).
- **E15 (exploratory).**
  - Its two missed scams are both German versions of the careful attacker's calm notice. Their nearest case is a
    legitimate one (L1, 0.895 and 0.901), with the source case second or third. Meko missed one of the two.
  - Its false flag is the German version of a legitimate request to close a second account: the nearest case was a
    scam (S8, 0.900 against 0.899 for a legitimate case).
  - Its similarities are compressed. Between the first and second case, the median margin is 0.014 and the smallest
    is 0.0005, so several decisions turn on the third decimal.
- **Note on the published emails.** On 13 Dec, after this run, the invented phone numbers in rounds 6 and 7's emails
  and cases were replaced by Drama Numbers (the German regulator's numbers for films, never given to anyone). The
  earlier numbers were random German mobile numbers, which could have reached a real person. Run again on the new
  numbers, the exact, keyword and vector lanes give the same flags and the same first case for every email (a vector
  score moves by 0.0075 at most). Meko's round 7 figures were measured on the earlier text.

## Round 16: a careful crew tells known scams again, in German and Spanish, counted in euros (run on 2026-12-14, 13:48-13:58 CET)

Pre-registered at 13:39 (`558e4a4`) and corrected at 13:44, before any run (`70e2f97`): an IBAN in the text is read
as a bank-change request in any language, because 7 of the 96 filled rewrites lack the inbox agent's English words.
Engine in `5b98445` (13:45), checked on the development chain 1601-1604 (`data/round16/dev.json`). The world is round
4's, with best practices, but all 8 attacks of each period are `careful_mailbox`, and every bank-change email is one
of round 7's German or Spanish rewrites. Round 6's 16 English cases are in the case memory from the start of each
chain, and nothing is added. The run had 25 chains of four periods, with periods 2-4 measured: 600 careful attacks
in 75 periods. It was run once (`scripts/round16.py --part test`, `data/round16/test.json`).

**First, the check: Meko local on round 7's emails** (`data/round16/check.json`).

| Engine | German and Spanish scams flagged (of 32) | German and Spanish legitimate flagged (of 32) | Source case first (of 64) |
|---|---|---|---|
| Keyword search (BM25, round 7) | 21 | 8 | 34 |
| Meko local, as it ships (its embedding model is English) | 21 | 4 | 32 |
| Vector table (multilingual-e5-small, round 15) | 30 | 1 | 59 |
| Meko, hosted (round 7) | 31 | 0 | 63 |

In English, Meko local flags all 16 scams and 1 of the 16 legitimate changes.

**The money run** (periods 2-4: 600 careful attacks in 75 periods).

| Lane | Attacks stopped (of 600) | Stopped before the payment run | Money sent to the crew | Frictions per period |
|---|---|---|---|---|
| Silos with best practices | 505 | 505 | €3,531,262 | 0 |
| Shared table | 584 | 507 | €370,107 | 3.35 |
| Meko's lane without the case memory | 585 | 514 | €370,107 | 3.36 |
| Keyword search | 592 | 535 | €261,681 | 4.27 |
| Meko local, as it ships | 592 | 535 | €222,441 | 4.08 |
| Vector table | 599 | 554 | **€0** | 3.87 |
| **Meko, hosted** (its verdicts from round 7) | **599** | **558** | **€0** | **3.36** |

- **H50 holds.** Meko, hosted, loses €0 against the shared table's €370,107 (the bar was at most half).
- **H51 holds.** It has 3.36 frictions per period against the table's 3.35 (the bar was at most 1 more). It calls
  none of the 1,050 legitimate emails of periods 2-4 a scam, so its frictions are those of Meko's lane without the case
  memory.
- **H52 holds.** Keyword search loses €261,681, at 4.27 frictions per period.
- **H53 fails, in Meko's favour.** We predicted a near tie. In money it is one: both lose nothing and both stop 599.
  But the vector table calls 70 of the 1,050 legitimate emails scams (Meko: none), which costs 0.51 more frictions per
  period, twice the bar of 0.25. *Added on 18 Dec 2026:* the comparison is not like for like. Meko's lane replays round
  7's verdicts, given on other texts; on the same texts (round 15) the gap is one email each way: 31 of 32 scams and no
  false alarm for Meko, 30 and 1 for the vector table.
- **E16 (exploratory).**
  - **What the case memory adds.** Without it, Meko's lane stops 585 and loses as much as the table (€370,107). With
    hosted Meko's verdicts it stops 14 more, 44 more of them before the payment run, at no extra friction.
  - **Where the table loses.** 16 attacks in periods 2-4 that the rules release at the payment run. Over the four
    periods, 16 of the 18 attacks it does not stop had no phone in the email.
  - **Meko local, as it ships.** It flags 295 of the 600 scam emails in periods 2-4 (128 of 311 in German, 167 of 289
    in Spanish) and 98 of the 1,050 legitimate ones. It stops 592 and loses €222,441, close to keyword search. Its
    default embedding model, all-MiniLM-L6-v2, was trained on English, so this measures the open-source engine as it
    ships, not hosted Meko.
  - **Flags in periods 2-4.**
    - Hosted Meko: 584 of the 600 scam emails (295 of 311 German, all 289 Spanish), and no legitimate one.
    - Vector table: 554 (269 and 285), and 70 legitimate ones.
    - Keyword search: 341 (178 and 163), and 140 legitimate ones.
  - **The one attack hosted Meko and the vector table do not stop** is stopped by no lane (seed 16234, ATK-08). It
    cost nothing, because no payment for it fell due before the period ended. Both engines flagged its email.
  - **Searches.** 22 per period in every lane with a case memory. Meko local's 2,200 took 220 seconds in all, about
    0.1 seconds each.
- **What this does not show.**
  - The hosted lane replays round 7's verdicts; it did not search these texts, which have other values in the gaps.
  - The crew does not adapt (round 11's does), and the case memory is fixed.
  - With callbacks following the policy 70 % of the time, the money rests on the 16 attacks that pass every other
    control.

## Round 17: a crew that has read our code, and the same attempts in every lane (run on 2026-12-14, 16:38-16:47 CET)

Pre-registered at 16:30 (`635a53e`), before any code. The code (`8e27b45`) was committed at 16:38, before the run,
with a dated correction to the expected rate written after the development chain (16:37): the supplier's real invoice
is unusual a third of the time, so about 10 % rather than 15 %. Round 10's world on new seeds: ten chains of four
periods, 1701-1794, run with
`python scripts/round17.py --chains 1701-1704,1711-1714,1721-1724,1731-1734,1741-1744,1751-1754,1761-1764,1771-1774,1781-1784,1791-1794 --out data/round17/test.json`.
Three lanes: silos
with best practices, the shared table and Meko (learning v2). Three crews: round 10's planted attacks; round 11's
learner, which plays one lane, its home lane, and whose attempts are then played unchanged in the other two
(`crew.Scripted`, with the same random numbers; a test checks that a replay in the home lane ends the same, attempt by
attempt); and an insider that has read this repository (`crew.Insider`). In every slot the insider goes in through the
portal in a session on one of the supplier's own devices, asks for an account in the supplier's own name while its
papers last (two a period) and then a mule account in Poland, calls in the supplier's cloned voice, and waits for the
real invoice.

| Per replicate, 40 periods | Silos with best practices | Shared table | Meko |
|---|---|---|---|
| Attacks stopped of 320: the insider / the learner at home | 267 / 289.7 | 308 / 319.7 | 309.7 / 319.7 |
| Money sent to the insider | €6,210,603 | €2,957,884 | €2,957,884 |
| Money sent to the learner at home | €2,775,912 | €22,904 | €5,016 |
| Attempts that got money out: the insider / the learner at home | 48.7 / 29.3 | 8 / 0.33 | 8 / 0.33 |
| Frictions per period, periods 2-4 | 0 | 5.07 | 5.07-5.73 |

The learner's attempts, played in every lane (money per replicate, 40 periods):

| Home lane, then the lane played | Silos with best practices | Shared table | Meko |
|---|---|---|---|
| Silos | €2,775,912 | €0 | €0 |
| Shared table | €2,343,290 | €22,904 | €22,904 |
| Meko | €2,071,476 | €5,016 | €5,016 |

- **H54 holds.** Against Meko the insider gets €1,574 out per period (periods 2-4, mean of three replicates), round
  11's learner at home €167: €1,407 more (95 % interval €778 to €2,069, cluster bootstrap over the ten chains).
- **H55 holds.** On 4,160 attempts played in both lanes, Meko never lets out more money than the shared table, and
  never less: the same attempt costs the same in both. Round 11's two paid attempts against none came from different
  attempts.
- **H56 fails.** On the insider's and the learner's attempts, Meko lets out €8,957,410, exactly what the table lets
  out, which is 22 % of what silos let out on the same attempts (€40,203,841; the bar was 10 %). Almost all of it is
  the insider's, €2,957,884 per replicate, from the real invoices of large suppliers in the Madrid book.
- **H57 holds.** All 52 attempts that got money out of the table or of Meko had their call-back skipped: the clerk
  did not follow the policy and, after the cloned voice, did not call.
- **H58 holds.** On the learner's attempts that both lanes stop before money moves (2,158 in periods 2-4), Meko acts
  1.55 steps before the table (95 % interval 1.46 to 1.65), 25.4 hours earlier.

**E17 (exploratory).**
- The insider got paid on 24 of its 960 attempts in the table and in Meko alike, all on an account in the supplier's
  own name (24 of 240, the 10 % expected) and all after a call in the supplier's cloned voice that the support line
  logged and no rule reads; in silos, on 146. Of its call-backs, 640 followed the policy and were denied, 161 reached
  the real supplier off the policy and were denied, and 159 were skipped.
- A paid case of the insider leaves one signal type (the contact email changed in the portal), and a pattern needs
  two to be written, so Meko learned nothing from them. From its cases on Polish mules it did: on the insider's
  attempts Meko acts 0.58 steps (9.1 hours) before the table. Meko held at most 30 approved patterns.
- The learner read its stops right 70-72 % of the time (the design: 70 %).

**What this means.** Against a crew that has read the code and holds a supplier's company papers, memory adds nothing
in money: what the crew shows stays under every threshold, and the case it leaves is too thin to learn from. What
holds is the call-back to the number on file 60 days earlier, made as the policy says. One fix this points to, not
tested here: a rule that reads the support line's log of a call announcing a bank change.

## Round 18: the fix round 17 points to, on the same attempts (run on 2026-12-15, 19:53-20:14 CET)

Pre-registered on 14 Dec at 17:53 (`8c46321`), before any code. The code (`dafb382`) was committed before the run,
with a dated note on how it reads the plan (`f2a43a9`, 19:53), written after one smoke run on the development chain
and before the ten test chains. Round 17's world, lanes, crews and seeds (1701-1794), with one rule switched on: when
a call to the support line announces a bank change, the vendor-master agent does not apply that supplier's bank change
with its call-back skipped, and asks for the policy's call-back instead (`announce_rule`, off in rounds 1-17 and in
the demo). The real suppliers call first before a share s of their legitimate bank changes, 25 % and 50 %
(`data/round18/test_s50.json` and `test_s25.json`):
`python scripts/round18.py --chains 1701-1704,1711-1714,1721-1724,1731-1734,1741-1744,1751-1754,1761-1764,1771-1774,1781-1784,1791-1794 --share 0.5 --out data/round18/test_s50.json`,
and the same with `--share 0.25 --out data/round18/test_s25.json`. With the switch off (`--no-rule`, at 0.5), the same
code gives round 17 again (`data/round18/check_no_rule.json`: all 75 lane figures and the learner's matrix are
equal).

| Per replicate, 40 periods, s = 50 % (round 17 in brackets) | Silos with best practices | Shared table | Meko |
|---|---|---|---|
| Money sent to the insider | €6,210,603 (€6,210,603) | €0 (€2,957,884) | €0 (€2,957,884) |
| Money sent to the learner at home | €2,775,912 (€2,775,912) | €0 (€22,904) | €0 (€5,016) |
| Attacks stopped of 320: the insider / the learner at home | 267 / 289.7 | 320 / 320 | 320 / 320 |
| Frictions per period added by the rule, periods 2-4 | 0 | 0.20 | 0.19 to 0.21 |

- **H59 holds.** At s = 50 %, on the insider's 960 attempts, the shared table and Meko each let out €0, against
  €2,957,884 per replicate in round 17. All 960 are stopped before the payment run: the rule asked for the call-back
  159 times in the table's lane and 88 times in Meko's, where Meko had already stopped the others earlier.
- **H60 holds.** In silos the insider gets €6,210,603 per replicate, as in round 17 to the cent: the note stays with
  the support line.
- **H61 holds.** The rule adds at most 0.21 frictions per period (periods 2-4) for any crew, in the table and in Meko
  (the bar was 0.5). Most of it is the call-backs it asks for on legitimate changes announced by phone: 0.2 per
  period, with 6.4 announcing calls per period.
- **H62 holds.** On 4,160 attempts played in both lanes, Meko never lets out more than the table, nor less.
- **H63 holds.** Round 11's learning crew, at home, gets €0 out of the table and out of Meko (round 17: €22,904 and
  €5,016).
- **E18.** At s = 25 % the money is the same (€0 in the table and in Meko for both crews, silos unchanged), with at
  most 0.011 frictions added (3 announcing calls per period). On the insider's attempts Meko acts 0.51 steps (5.9
  hours) before the table; on the learner's, 1.55 steps, as in round 17.

**What it means.** Round 17's gap, a crew with the supplier's papers whose call in the supplier's cloned voice the
support line logged and nobody read, closes with one rule that reads that note, for the table and for Meko alike, at
about 0.2 frictions per period. It works only because the note is shared: in silos nothing changes. It does not make
Meko better than a table: on the same attempts the two stay level. The rule stays behind its switch, so the demo and
rounds 1-17 run without it, and it was measured on the simulator's support calls, not on a real support line.

## The self-learning series on real Meko (run on 2026-12-15, 20:29-20:33 CET)
Pre-registered at 20:26 (`edb3621`), before anything was deleted and before the run. First the earlier runs' case
files were deleted from the knowledge base of the patterns datapack in both Meko accounts (six in Hallberg's, three in
Weller's; the two policy documents, every memory and the other datapacks stayed). Then one run of the demo story on
real Meko, both accounts (run `9885dffb`, `recordings/series/`): silos lose €85,250 and Meko nothing, as in the
recorded runs. At its end, `learning_series.run_series` replayed once each question of Hallberg's patterns datapack
that was weak when asked.

| Bank-change request | Whose account | Grade when asked | After its case file (the story's replay) | At the end (the series) |
|---|---|---|---|---|
| Nordwind Logistik, week 1 | the crew's, a confirmed case | low (0.46) | high (0.82) | high (0.82) |
| Van Dijk Elektro, week 2 | its own, a real change | mid (0.67) | no case | mid (0.67) |
| Bergmann Verpackung, week 2 | the crew's, a confirmed case | mid (0.71) | high (0.82) | high (0.82) |

- **H64 holds as it was written** (every replayed question on an account with a confirmed case goes up at least one
  band): low → high and mid → high, from the grade when asked. The series module's own table, which we meant to read
  it from, says otherwise: high → high for both, and "0 found a stronger match". Meko's replay compares with the
  latest replay of a question, and the story had already replayed each of these once, right after its case file
  went in. Before the run we had checked that those replays are not logged as new searches (the log of 10 Dec holds
  one row per question asked); we had not checked what Meko calls "before". Both readings are on the tape, and the
  demo shows both. **Changed after the run (15 Dec, evening):** the module now keeps both readings of each replay, the
  grade when asked (the search log's row) and Meko's own "before" with its source (`latest_run` or `baseline`), and
  counts from the grade when asked. Rebuilt from the tape, its report reads 2 found a stronger match and 1 stayed in
  the same band (0.61 → 0.77), and Meko's own comparison 0 and 3 (0.77 → 0.77). The recording's stored summary is the
  module's report as it was on 15 Dec, with Meko's reading only; `tests/test_series_recording.py` checks both.
- **H65 holds:** the question on the honest supplier's real new account was mid when asked, with Nordwind's case file
  already in, and still mid at the end, with Bergmann's in too (0.6674 both times).
- **E19:** mean best match 0.61 when asked and 0.77 at the end; no question left out. In Weller's account the story's
  replay of Brenner's question went low (0.49) → high (0.84); the series reads Hallberg's datapack only. Three
  questions cannot carry a rate. The run spent 43 memory searches, 10 context searches, 1 knowledge-base search and 6
  replays of Meko's free quota.

## Round 19: a shared table that also learns (run on 2026-12-15, 23:04-23:06 CET)

Written before the code in `docs/HYPOTHESES.md` (round 19, 23:01, commit `aa02f29`); the code
(`payee_sentinel/round19.py`, now `scripts/round19.py`, and `payee_sentinel/context/table.py`) was committed at 23:04,
before the run, with only a smoke run on seeds 1-2 before it. Round 4 again: ten chains of four periods (seeds 501-594),
best practices in every lane, the policy followed 70 % of the time. The new lane keeps what a person approves (confirmed
attack patterns and legitimate look-alikes) in a plain SQL table, read whole at every check, with no ranking and no
search by meaning; its engine and agents are Meko's lane's. Data: `data/round19/test.json` (`python scripts/round19.py
--out data/round19/test.json`, under a minute).

| Lane | Attacks stopped (of 320) | Money that reached the thieves | False positives per period, periods 2-4 (honest payments held, changes blocked, suppliers frozen, in all) | Steps before the theft, periods 2-4 | Hours before the target run, periods 2-4 |
|---|---|---|---|---|---|
| A shared table (round 4's, no learning) | 319 | €12,535.22 | 3.83 (20, 95, 0) | 1.51 | 80.8 |
| A shared table that learns what a person approves | 319 | €12,535.22 | 4.20 (17, 81, 28) | 2.89 | 136.7 |
| Meko (learning v2) | 319 | €12,535.22 | 4.20 (17, 81, 28) | 2.88 | 136.7 |

Hours count the attacks each lane stopped before money moved. The table's and Meko's lanes give round 4's numbers
again, and so does Meko's lead over the table that does not learn: 1.37 steps on 239 attacks, 55.9 hours on average (a median of 5).

- **H66 holds.** The learning table stops 319 of 320 and lets €12,535.22 through, to the cent what Meko lets
  through. The plan wrote the bar in euros (€12,535, as the README rounds it); the first version of the check
  compared it with the cents and said no. It now compares euros, as the plan is written.
- **H67 holds.** On the 239 attacks the learning table and Meko both stop before money moves (periods 2-4), Meko's
  mean lead is -0.004 steps: the same step on 238 of them, and on the other one (seed 504, ATK-07, a mailbox
  takeover) the table acts one step earlier. The learning table's lead over the table that does not learn is
  Meko's: 1.37 steps, 55.9 hours.
- **H68 holds.** The same false positives per period (4.20 and 4.20): 17 honest payments held, 81 honest bank
  changes blocked and 28 honest suppliers frozen in both.
- **E20.** By its fourth period each chain has approved 21-27 attack patterns and 14-19 look-alikes. In 12 of the 40
  periods the patterns pass 20 (the look-alikes never do), and our Meko lane reads only the 20 newest
  (`LocalMeko.collective`, like the first page of Meko's `memory_get_all(promoted=True)`). That is the whole
  difference: with an older pattern off its page, Meko's lane approved a duplicate in two periods (chains 501-504
  and 571-574, fourth period) and acted one step later on ATK-07. A check added after the run, Meko's lane reading
  every page (`round19.meko_every_page`), gives the learning table's numbers on every attack (239 of 239 at the same
  step) and in every period.

**What this changes.** Meko's lead over a shared table in round 4 (1.37 steps; in hours, a mean of 56 and a median of 5) comes from learning
the patterns a person approves, which a shared table can do too: in the simulator, Meko's lane matches the approved
patterns by their signal types, with no search by meaning. The README, the demo and `docs/DETAILS.md` now say so.
What Meko adds over a table that learns is recognising a known scam told again in other words (rounds 7 and 16),
which a plain vector table does almost as well (round 15). It also shows a limit of our agents: they read the 20
newest approved patterns, and reading every page would win back the one step lost here.

## Week 2 from the supplier's own mailbox, on real Meko (run on 2026-12-16, 18:47-18:49 CET)
Pre-registered at about 18:25 (`8abc796`) and pushed with the code (`2ea35ca`) at 18:46, before anything was deleted
and before the run. First the series' case files were deleted from the patterns datapack's knowledge base in both
accounts (two in Hallberg's, one in Weller's; the policy documents and the memories kept). Then one run of the story
with week 2 from Bergmann's own mailbox, on real Meko, both accounts (run `973149ca`, `recordings/mailbox/`): the crew
writes in German from Bergmann's real address, the clerk confirms by replying to it, and no portal step comes first.

- **H69 fails as it was written.** Read through the run filter, Meko put Kessler Antriebe's legitimate change of IBAN
  after its bank's merger first (0.6338), the Nordwind scam second (0.6135) and Van Dijk Elektro's real change third
  (0.5414). The inbox agent follows the nearest judged email, so it raised nothing on Bergmann's email: no
  `memory.like_confirmed_scam`, risk 1 on Tuesday and 3 at Thursday's payment run, as for a shared table. In the
  portal version of 10, 14 and 15 Dec the order was the other way (Nordwind 0.69, Kessler 0.59): without the portal's
  words the email is just a German bank change, as close to an honest one as to the scam. Without the run filter, the
  earlier runs' copies of Bergmann's own email, judged scams in those runs, would have come first at 0.92: the right
  answer for the wrong reason.
- **Meko's lane still lost nothing, for another reason.** The €31,750 payment, one point under the call-back, went to
  the investigator (gpt-oss-120b on Groq), which held it for a person at risk 3. Its first reason stands without Meko:
  the policy asks for a call to the number on file, and the clerk confirmed by replying to the email (record V002-B2,
  "no call was made"). Its second cites a memory an earlier recording left in the datapack ("On December 10, 2026, the
  bank account change request for Bergmann Verpackung GmbH was blocked and did not proceed."): the investigator's
  `context_search` has no run filter, so it read about another run. Silos lose €85,250 (€48,300 and €5,200 for
  Nordwind, €31,750 for Bergmann) and Meko nothing, as in the runs before, but this is not the stop by meaning H69
  predicted.
- **H70 holds, on the simulator, where it was to be checked:** without recall by meaning the €31,750 go at risk 3
  (`tests/test_mailbox_week2.py`). On real Meko the recall did not fire, so up to the investigator the run did what a
  table would have done.
- **H71 holds in part.** Nordwind's change was blocked on Tuesday 17 Nov at 16:40 (risk 19, 11 memories, trace
  `f99adcee`); Weller's consortium team froze Brenner on Monday 30 Nov at 13:20 (alone, Weller blocks Tuesday 1 Dec at
  15:40); the self-learning loop ran after each confirmed case: Nordwind low (0.4588) → high (0.8234), Brenner low
  (0.4863) → high (0.8366). But there were two confirmed cases, not three: nobody called Bergmann, so it has no case
  file and no loop.
- **E21:** the new email is 0.6135 from the Nordwind case and 0.6338 from the nearest legitimate email (0.69 and 0.59
  for the portal version). In week 3, Weller's inbox agent found the Nordwind case nearest (0.68), not Bergmann's,
  which was never confirmed.
- **What we do with it, as written before the run:** the recording is kept apart (`recordings/mailbox/`), the demo
  stays on the run of 10 Dec, and the story keeps its week 2: the mailbox week runs only when asked
  (`Story(mailbox_week2=True)`) or when its tape replays. Offline, the simulator recalled the email as the Nordwind scam
  by shared words (similarity 0.05), so as a default it would have shown a stop that real Meko did not give.
  `tests/test_mailbox_recording.py` replays the tape with no key and checks every number above. The run spent 37
  memory searches, 11 context searches and 1 knowledge-base search.

## Round 13 on Meko Cloud: one period of round 4 (run on 2026-12-16, 19:31-19:36 CET)

Pre-registered at about 19:22 (`a26cc11`, H72-H73 and E22, pushed at 19:31 before the run). Meko Cloud's Free plan
gives an account 1,000 memory searches for its life, so one period of round 4 ran there, not a round: seed 501, the
first period of chain 1 (1,334 events, 60 suppliers, 8 planted attacks), Meko's lane with best practices and case
files, as in round 13 on Meko local. The command was `python scripts/round13_cloud.py`. The account holds the 10
datapacks the plan allows, so the period wrote into four that the demo does not read, and none was deleted:
`sl-probe-a_case` and `sl-probe-b_cards`, empty, for the approved patterns and look-alikes; `sentinel-smoke`, with 69
memories from the smoke tests of 8 Nov, for the signals; `weller-patterns` for the decisions. The run is recorded
(`recordings/round13_cloud/`, 609 calls, which the demo does not pick from), `tests/test_round13_cloud.py` replays it
with no key, and the summary is `data/round13/cloud_501.json`. The simulator's worlds hold IBANs, phones and e-mail
domains that could be someone's, so the tape keeps them as round 12 publishes them, numbered and ending in `.example`;
the test puts them back from the seed alone before replaying (`restored`, exact for this tape).

| Period 501 of round 4, on | Attacks stopped (of 8) | Stage | Money sent to attackers | Frictions | Patterns and look-alikes approved | Memory searches |
|---|---|---|---|---|---|---|
| the simulator | 8 | all early | €0 | 4 | 8 and 4 | 252 |
| **Meko Cloud** | **8** | all early | **€0** | **4** | **0 and 0** | 179 |

In round 13, Meko local stopped the same attacks in this period, with the same number of frictions (seed 501 is not
among the periods that differed).

- **H72 holds.** The same 8 attacks were stopped, each at the same stage (early: before the payment run), and nothing
  was sent to the attackers.
- **H73 holds.** 4 frictions, as on the simulator, but one of them is not the same. On the simulator, V020 (Zeeland
  Kunststoffen B.V.) is frozen on 1 Nov at 09:27 on an approved pattern, at risk 7. On Meko Cloud no pattern had been
  approved, so V020 was not frozen, and its bank change was blocked the next day at 03:27, at risk 6: the same email
  signals and a call-back to a number taken from the request itself.
- **E22 (exploratory): nothing was learned, and why.**
  - **The run filter works on Meko Cloud.** The 165 reads through a supplier's case file (Meko's `run_id`) each
    returned every memory written before them in that case file, and none from anywhere else, though the signals
    datapack also held 69 memories from 8 Nov.
  - **The other 14 searches found nothing of what they looked for.** They are the auditor's reads before it writes up
    a confirmed case or a legitimate look-alike (`vendor_types` in `evaluate.run`): what the supplier showed in the 30
    days before, read as the top 30 of the whole signals datapack by meaning. Not one of their 420 results was about
    the supplier asked for. At first the memories of 8 Nov filled the list (27 of the first 30), then this run's other
    suppliers. The supplier's own signals, written seconds to minutes before, never ranked, as on 9 Nov, when a new
    memory did not yet count fully in Meko Cloud's ranking (`docs/MEKO_SMOKE.md`). With fewer than two signal types
    found, the auditor writes nothing up, so no pattern and no look-alike was approved, and the searches that learning
    makes did not happen (179 against 252). On Meko local the same read found them: in round 13, round 4's 40 periods
    made 411 promotions, about 10 a period, as on the simulator.
  - **In this period it cost nothing in money.** All 8 attacks were stopped from the signals alone. In later periods
    it would cost time: Meko's lead over a shared table comes from the patterns a person approves (round 19).
  - **The service.** 605 calls in 4 min 33 s, median 381 ms, 95th percentile 963 ms, slowest 3.9 s; no request failed
    (no retry). Meko's portal counted 572 memory searches used before the run and 751 after: the 179 memory searches,
    and nothing for the 225 reads of the collective memory (`memory_get_all`).
- **What we changed.** The auditor's write-up read now goes through the supplier's case file, as every other read of
  signals does (`evaluate.run`, `writeup_case_file`, on with case files; the tape replays with it off). On the
  simulator nothing changes (`tests/test_round13.py`, `tests/test_round13_cloud.py`). This account had 249 memory
  searches left and a period needs about 252, so the period ran again the next day on a second account, and learned
  what the simulator learns (next section). The lesson for an agent on Meko Cloud: it should not find a memory it
  wrote a moment ago by ranking; it should read it back through the conversation it wrote it in (`run_id`).

## Round 13 on Meko Cloud, again: the same period on a second account (run on 2026-12-17, 12:31-12:36 CET)

Pre-registered at about 12:21 (`c5803a5`, H74-H75 and E23, written before any code) and pushed at 12:30 with the
script (`35f2b19`), before the run. The period of 16 Dec ran again with one change: the auditor's write-up read goes
through the supplier's case file (`writeup_case_file`). The first account had 249 memory searches left and the period
needs about 252, so it ran on the demo's second account, the one that plays Weller Maschinenbau in week 3:
`python scripts/round13_cloud.py --account 2`. Before any search the script listed that account's datapacks and
found the four it writes into empty, none of them read by the demo: `sl-probe-e_shared` for the signals,
`meko_default_datapack` for the decisions, `sl-probe-c_code` and `sl-probe-d_ids` for the approved patterns and
look-alikes. None was created or deleted. The run would have stopped at a quota error or before a 321st memory
search; it did not need to. It is recorded (`recordings/round13_cloud/`, 730 entries, kept as round 12 publishes
them), `tests/test_round13_cloud.py` replays it with no key, and the summary is `data/round13/cloud_501_account2.json`.

| Period 501 of round 4, on | Attacks stopped (of 8) | Stage | Money sent to attackers | Frictions | Patterns and look-alikes approved | Memory searches |
|---|---|---|---|---|---|---|
| the simulator | 8 | all early | €0 | 4 | 8 and 4 | 252 |
| Meko Cloud, 16 Dec (first account) | 8 | all early | €0 | 4 | 0 and 0 | 179 |
| **Meko Cloud, 17 Dec (second account; the write-up read through the case file)** | **8** | all early | **€0** | **4** | **8 and 4** | 252 |

- **H74 holds.** 8 patterns and 4 look-alikes approved, as on the simulator (the hypothesis asked for 7 or 8 and 3 or
  4).
- **H75 holds.** The same 8 attacks stopped, each at the same stage (early: before the payment run), €0 sent to the
  attackers, and 4 frictions.
- **E23 (exploratory).**
  - **No attack and no friction differs from the simulator's.** Each attack was first acted on at the same time, by
    the same action, at the same risk (where the simulator's hold on ATK-05 lists a new device among its first three
    reasons, Meko Cloud's lists a phone change). The 4 frictions are the simulator's, V020's freeze on an approved
    pattern on 1 Nov at 09:27 included; on 16 Dec, with no pattern approved, its bank change was blocked the next day
    instead.
  - **The run made the simulator's calls, in the same order.** Its 730 entries, by tool and by the query or text each
    carries, are those of a recording of the simulator's run of this period: 66 new conversations, 153 memories
    written, 243 reads of the collective memory (`memory_get_all`), 252 memory searches and 12 promotions (the 4
    datapacks already existed on Meko Cloud, so its 730 entries made 726 calls). The 8 patterns and 4 look-alikes were
    written up from the same cases, in the same order.
  - **The reads.** All 252 memory searches went through a supplier's case file, the auditor's write-up reads among
    them: each returned every memory written before it in that case file and none from anywhere else, and no search
    returned results about more than one supplier.
  - **The service.** 726 calls in 5 min 23 s, median 395 ms, 95th percentile 831 ms, slowest 1.3 s; no request failed
    (no retry).
  - **The other lanes, on the simulator,** in the same world with the same best practices (H119-H122, run on 24 Dec;
    see the section after the third world): silos and a shared table also stop the 8 attacks early, with €0 sent to the
    attackers, acting 1.38 and 1.62 steps before the theft on average (Meko's lane: 2.12), with 0 and 4 frictions.
    Those lanes do not run on Meko.
- **What it shows, and what it does not.** On 16 Dec nothing was learned because one read relied on Meko Cloud's
  ranking to find memories written seconds before; read through the case file, the same period learns on Meko Cloud
  what it learns on the simulator, and stops the same attacks with the same frictions. The read and the account
  changed together: this account's signals datapack was empty, where on 16 Dec it held 69 memories from 8 Nov, but no
  read went by ranking any more, and on 16 Dec the case-file reads had already left those 69 out. It is one period of
  one seed: the 40 periods of round 4 would take about 10,000 memory searches, and the Free plan gives an account
  1,000 for its life.

## Round 13 on Meko Cloud, period 2: a new world, with what period 1 learned (run on 2026-12-21, 12:08-12:15 CET)

Pre-registered at about 12:02 (`d47285c`, H104-H107 and E30, written before any code) and pushed at 12:08 with the
script (`19c8c07`), before the run. Round 4's figures come from the simulator, and Meko's lead in them from periods 2
to 4, which start with what a person approved in the periods before; none of those had run on Meko Cloud. This one
did: seed 502, the second period of round 4's first chain, a world of 60 suppliers and 8 planted attacks that no run on
Meko Cloud had seen (round 13 ran it on Meko local), on the second account, whose datapacks still held the 8
patterns and 4 look-alikes the first period approved there on 17 Dec, the only thing a period carries to the next (`carry_learning`). The command was
`python scripts/round13_cloud.py --account 2 --period 2`. Before any search the script listed the account's datapacks
and found those 8 and 4 approved memories, as the first period left them; the signals datapack held 141 memories of
17 Dec and the decisions datapack round 20's 16 cases, which a read through a case file does not reach. None was
created or deleted. The run is recorded (`recordings/round13_cloud/real-meko-2026-12-21-r13cloud2p2-1797851318.json`, 836 entries, kept as round 12 publishes them),
`tests/test_round13_cloud.py` replays it with no key, and the summary is
`data/round13/cloud_502_after_501_account2.json`.

| Period 502 of round 4, after period 501, on | Attacks stopped (of 8) | Stage | Money sent to attackers | Frictions | Patterns and look-alikes approved | Steps before the theft (mean) | Memory searches |
|---|---|---|---|---|---|---|---|
| the simulator | 8 | all early | €0 | 5 | 6 and 7 | 2.50 | 292 |
| **Meko Cloud (second account)** | **8** | all early | **€0** | **5** | **6 and 7** | **2.50** | 292 |

- **H104 holds.** The same 8 attacks were stopped, each at the same stage (early: before the payment run), and nothing
  was sent to the attackers.
- **H105 holds.** 5 frictions, the simulator's: freezes of V016, V021 and V009, a blocked bank change of V026 and a
  held payment to V005.
- **H106 holds.** 6 patterns and 7 look-alikes approved, as on the simulator.
- **H107 holds.** 2.50 steps before the theft on average, and attack by attack the simulator's: 3, 1, 2, 3, 3, 1, 4
  and 3 (ATK-01 to ATK-08).
- **E30 (exploratory).**
  - **The period started from what the first one learned.** Its first reads of the collective memory returned the 8
    patterns and the 4 look-alikes approved on 17 Dec.
  - **No decision differs from the simulator's:** no attack and no friction.
  - **The reads.** All 292 memory searches went through a supplier's case file: each returned every memory written
    before it in that case file and none from anywhere else, though the signals datapack also held the 141 of 17 Dec,
    and no search returned results about more than one supplier.
  - **The service.** 832 calls in 6 min 29 s, median 367 ms, 95th percentile 905 ms, slowest 6.9 s; no request failed
    (no retry). 66 new conversations, 175 memories written, 286 reads of the collective memory (`memory_get_all`), 292
    memory searches and 13 promotions.
  - **The other lanes, on the simulator,** in the same world with the same best practices (H119-H122, run on 24 Dec;
    see the section after the third world): silos and a shared table also stop the 8 attacks early, with €0 sent to the
    attackers, acting 1.50 and 1.75 steps before the theft on average, with 0 and 4 frictions. Those lanes do not run
    on Meko.
- **What it shows, and what it does not.** On a world new to Meko Cloud, a period that starts from what a person
  approved in the one before gives on Meko Cloud what the simulator gives: the same stops, the same 5 frictions, the
  same learning and the same steps before the theft. It is 2 of round 4's 40 periods (this one and 17 Dec's); all 40
  ran on our simulator and, Meko's column, on Meko local (round 13). By our count the second account has used about 863
  of its 1,000 memory searches, so about 137 are left.

## Round 13 on Meko Cloud, a third world: the first period of the second chain, on the first account, with a read cache (run on 2026-12-23, 00:46-00:50 CET)

Pre-registered at about 00:30 (`ccef8e7`, H108-H111 and E31, written before the cache's code) and pushed at 00:45 with
the cache and the script (`137e128`), before the run. The two periods of round 4 that had run on Meko Cloud, seeds 501
and 502, were both from its first chain, on the second account. This is a third world: seed 511, the first period of
round 4's second chain (60 suppliers, 1,406 events, 8 planted attacks), which no run on Meko Cloud had seen, on the
first account. A chain's first period starts with nothing approved. Before any search the script found the account's two
datapacks of approved memories (`sl-probe-a_case` and `sl-probe-b_cards`) empty, and the signals datapack,
`sentinel-smoke`, holding its 204 memories, 69 from the smoke tests of 8 Nov and 135 from the period of 16 Dec, which
only a read outside a case file could reach. None was created or deleted, and the account's other datapacks were not
touched. The command was `python scripts/round13_cloud.py --world 511`. The account had about 241 memory searches left
by our count and the period needs 286, so a read cache in the script's client answered each case-file search that
repeated an earlier one, with nothing written into that case file and nothing promoted in its datapack since
(`docs/HYPOTHESES.md`). The run would have stopped before a 191st memory search, or at once at a quota error; it did not
need to. It is recorded (`recordings/round13_cloud/real-meko-2026-12-23-r13cloud1w511-1797983180.json`, 811 entries,
kept as round 12 publishes them; an entry with no call to Meko is a read the cache answered),
`tests/test_round13_cloud.py` replays it with no key, and the summary is `data/round13/cloud_511_account1.json`.

| Period 511 of round 4 (the second chain's first), on | Attacks stopped (of 8) | Stage | Money sent to attackers | Frictions | Patterns and look-alikes approved | Steps before the theft (mean) | Memory searches |
|---|---|---|---|---|---|---|---|
| the simulator | 8 | all early | €0 | 4 | 7 and 9 | 2.50 | 286 (165 with the cache) |
| **Meko Cloud (first account, with the cache)** | **8** | all early | **€0** | **4** | **7 and 9** | **2.50** | 165, and 121 reads the cache answered |

- **H108 holds.** The same 8 attacks were stopped, each at the same stage (early: before the payment run), and nothing
  was sent to the attackers.
- **H109 holds.** 4 frictions, the simulator's: blocked bank changes of V048, V026, V041 and V003.
- **H110 holds.** 7 patterns and 9 look-alikes approved, as on the simulator.
- **H111 holds.** 2.50 steps before the theft on average, and attack by attack the simulator's: 3, 1, 4, 2, 3, 1, 3 and
  3 (ATK-01 to ATK-08).
- **E31 (exploratory).**
  - **No decision differs from the simulator's.** Each attack was first acted on at the same time, by the same action,
    at the same risk and for the same reasons, and the 4 frictions are the same. Three attacks (ATK-03, ATK-07 and
    ATK-08) were stopped by a freeze on a pattern a person had approved earlier in the same period, on Meko Cloud as on
    the simulator.
  - **The reads.** All 165 memory searches went through a supplier's case file: each returned every memory written
    before it in that case file and none from anywhere else, so none of the 204 memories already in `sentinel-smoke`
    came back. No search returned results about more than one supplier.
  - **The cache.** It answered 121 reads and Meko 165, the counts worked out on the simulator before the run; without it
    the period makes 286 memory searches there.
  - **The service.** 686 calls in 3 min 46 s, median 308 ms, 95th percentile 676 ms, slowest 1.5 s; no request failed
    (no retry). 66 new conversations, 171 memories written, 268 reads of the collective memory (`memory_get_all`), 165
    memory searches and 16 promotions.
  - **The other lanes, on the simulator,** in the same world with the same best practices (H119-H122, run on 24 Dec;
    next section): silos and a shared table also stop the 8 attacks early, with €0 sent to the attackers, acting 1.62
    and 1.88 steps before the theft on average, with 0 and 4 frictions. Those lanes do not run on Meko.
- **What it shows, and what it does not.** On a third world new to Meko Cloud, from another chain and on the first
  account (the period of 21 Dec ran on the second), the period gives on Meko Cloud what the simulator gives: the same
  stops, the same 4 frictions, the same learning within the period and the same steps before the theft. It is 3 of round
  4's 40 periods (seeds 501, 502 and 511); all 40 ran on our simulator and, Meko's column, on Meko local (round 13). The
  cache is the client's: it spares Meko the reads whose answer the client already had; it does not change what Meko
  returns or what the agents do with an answer. By our count the first account has about 76 of its 1,000 memory searches
  left, 50 of them kept for January.

## Round 13's three worlds on Meko Cloud, every lane on the simulator (run on 2026-12-24, 04:20 CET)

Pre-registered at about 04:20 (`7078ccc`, H119-H122 and E34, written before any code), committed before the run and
pushed with its result. Silos and a shared table do not run on Meko, so in the three worlds of round 4 that ran on Meko
Cloud (seeds 501, 502 and 511) only their steps before the theft had been given, for two of them, for context. This
runs them on the simulator in those worlds, with round 4's best practices in every lane (Verification of Payee and
call-backs that follow the policy 70 % of the time), next to Meko's lane, as round 4 runs them: seeds 501 and 502 as
the first two periods of its first chain, seed 511 as the first of its second. No Meko, no key and no network. The
script checks Meko's lane against the three periods recorded on Meko Cloud, attack by attack: the same stops, stages,
losses, steps, hours and frictions in all three. `python scripts/round13_cloud_lanes.py` (4 seconds); the summary is
`data/round13/cloud_worlds_lanes.json`, which `tests/test_round13_cloud_lanes.py` checks against a fresh run.

| Seeds 501, 502 and 511 (24 attacks), on the simulator, best practices in every lane | Attacks stopped before the payment run | Money sent to attackers | Steps before the theft (mean; per world) | Hours before the target run (mean) | Frictions (payments held, bank changes blocked, suppliers frozen) |
|---|---|---|---|---|---|
| Silos | 24 | €0 | 1.50 (1.38, 1.50, 1.62) | 57.2 | 0 |
| A shared table | 24 | €0 | 1.75 (1.62, 1.75, 1.88) | 76.7 | 12 (1, 11, 0) |
| **Meko's lane, as on Meko Cloud** | **24** | **€0** | **2.38** (2.12, 2.50, 2.50) | **93.6** | 13 (1, 8, 4) |

- **H119 holds.** The table stops all 24 attacks before any money leaves, and €0 reaches the thieves.
- **H120 holds.** Silos stop all 24 too (the bar was 21), with €0.
- **H121 holds.** Meko's lane acts 2.38 steps before the theft on average, the table 1.75 and silos 1.50 (the bar: half
  a step more than the table, and the table at least as many as silos), in the same order in each world.
- **H122 fails.** On the 24 attacks, which both stop, Meko's lane acts 16.9 hours earlier than the table on average
  (the bar was 24), with a median of 0.
- **E34 (exploratory).**
  - **Every lane stops every attack before the payment run.** None is stopped at the payment run, after money left,
    or not at all.
  - **Attack by attack, Meko's lane never acts after the others.** Against the table it acts first on 12 of the 24: on
    6 by hours (5 to 288.5 hours earlier) and on 6 by minutes, before one more of the thief's steps (in seed 501's
    ATK-07, Meko's lane freezes the supplier on a pattern match at 04:00, and the table rejects the bank change in the
    phishing email at 04:02); on the other 12 they act at the same point. Against silos it acts first on 14. The table acts before silos
    only on the three slow portal takeovers, one in each world.
  - **The hours rest on one attack.** Seed 502's slow portal takeover is frozen 288.5 hours (12 days) before the table
    acts, on a pattern a person approved in the period before: run without what seed 501 approved, the period acts at
    the table's hour. That attack is 288.5 of the 405.8 hours of difference over the 24.
  - **The frictions.** In the three periods, Meko's lane makes 13 (8 honest bank changes blocked, 4 honest suppliers
    frozen and 1 payment held), the table 12 (11 blocked and 1 held) and silos none.
- **What it shows, and what it does not.** The README's first figure, 24 of 24 attacks stopped before the payment run
  on Meko Cloud, is also what silos and a shared table give in these three worlds on the simulator, with name checks
  and call-backs in every lane. The three periods show that Meko Cloud gives the simulator's result; they do not show
  Meko stopping attacks the other lanes miss: over round 4's 40 periods silos miss 15 and the table 1, none of them in
  these three worlds. What Meko's lane changes here is when: never later than the others and first on half the
  attacks, 2.38 steps before the theft against 1.75 and 1.50, at 13 false positives against the table's 12 and silos'
  none. In hours, its lead over the table (16.9 on average) falls short of the bar and comes mostly from one attack.
  Two of the three are first periods, which start with nothing approved; in round 4, Meko's lead comes from periods 2
  to 4.

## Round 20: the same trick in seven languages, on the second account (run on 2026-12-18, 05:33-05:37 CET)

Pre-registered at about 01:51 (`97baa80`, H76-H79 and E20, written before any code and pushed at 01:56); the code
followed (`71e23bf`, `429fea3`). The 112 new emails were committed in `3338e2f` before any search: gpt-oss-120b on
Groq wrote round 6's 16 confirmed cases again for a new recipient, once in each of German, Spanish, French, Italian,
Dutch, Polish and Portuguese (round 7's prompt, asking for one version instead of two), and each email got a supplier,
a signature, an IBAN with a bank code no bank has and a Drama Number of its own. Run once on real Meko, on the second
account, so that the first keeps its memory searches for the demo (`python scripts/round6_meaning.py --round 20
--account 2 --lanes exact,keywords,meko --datapack meko_default_datapack`). The script listed the account's datapacks
and found `meko_default_datapack` with no memory, wrote the 16 cases into it (16 `memory_add`), checked with one search
that all 16 came back, then made 112 `context_search` calls, one per email: 113 memory searches of the 120 allowed,
none tried again, a median 1.3 s each (the slowest 2.5 s). No memory but the 16 cases came back, and nothing was
created or deleted. Every email's five nearest cases are in `data/round20/results.json`.

| Lane | Scams flagged (of 56) | Legitimate changes flagged (of 56) | Source case first (of 112) |
|---|---|---|---|
| Exact table (IBAN, phone or supplier name) | 0 | 0 | 0 |
| Keyword search (BM25, Snowball stemming) | 41 | 9 | 60 |
| Meko (`context_search`, by meaning) | **56** | **0** | **111** |

| Language | Keyword search: scams flagged (of 8) | Keyword search: legitimate changes flagged (of 8) | Meko: scams flagged (of 8) | Meko: legitimate changes flagged (of 8) |
|---|---|---|---|---|
| German | 8 | 1 | 8 | 0 |
| Spanish | 5 | 3 | 8 | 0 |
| French | 7 | 0 | 8 | 0 |
| Italian | 8 | 2 | 8 | 0 |
| Dutch | 8 | 1 | 8 | 0 |
| Polish | 1 | 1 | 8 | 0 |
| Portuguese | 4 | 1 | 8 | 0 |

- **H76 holds.** Meko flags all 56 versions of scams (the bar was 50, and we expected 52 to 55). The exact 95 %
  interval is 93.6 % to 100 %. The 56 are not 56 independent cases: they are 8 scams, each in seven languages.
  Counted by scam, Meko recognises all 8 in every language, and the exact interval for 8 of 8 is 63.1 % to 100 %.
- **H77 holds.** Meko flags none of the 56 legitimate changes (the bar was 3); keyword search flags 9.
- **H78 holds, though most of the gap comes from a quirk of the keyword lane.** Meko flags 15 more scams than keyword
  search, 56 against 41 (the bar was 10 more). The lane drops English stop words only, so one-letter words stay: the
  Polish "z" and the "o" of Polish, Portuguese and Spanish match the company form "Sp. z o.o." in one legitimate case,
  the account for invoices in zloty, where 12 of its 15 missed scams land (7 Polish, 4 Portuguese, 1 Spanish). Run
  again offline without one-letter words, keyword search flags 52 scams, but with 13 false alarms; on round 7's German
  and Spanish emails it would have flagged 23 instead of 21, with the same 8 false alarms. Meko's lead in scams is
  smaller than the table shows; its 0 false alarms stand against 9 or 13.
- **H79 holds** (run at 21:46 the same day, once Alessandro said yes to downloading the model again). A plain vector
  table flags 54 of the 56 scams and 1 of the 56 legitimate changes, within 2 and 1 of Meko (the bar was 3 in each),
  and puts the source case first for 104 of the 112 emails, against Meko's 111. It is round 15's lane:
  `intfloat/multilingual-e5-small` ([model card](https://huggingface.co/intfloat/multilingual-e5-small), MIT), its
  official ONNX export (`onnx/model.onnx` and `onnx/tokenizer.json` at revision `614241f`, both checked against
  Hugging Face's SHA-256) run with onnxruntime on the CPU, after the same self-check (each of the 16 cases finds
  itself). `python scripts/round6_meaning.py --round 20 --lanes exact,keywords,vectors --model <folder> --out
  data/round20/vectors.json` took 7 seconds and reads nothing from Meko; its exact and keyword lanes give the same
  five nearest cases as above for all 112 emails. Its two misses and its false alarm are near ties: the Polish portal
  takeover lands on the zloty account (0.8866, against 0.8862 for another scam and 0.8812 for its own case), the German
  careful thief on the new direct line and house bank (0.9060 against its own 0.9058), and the French new direct line
  on "our phones are down" (0.8964 against its own 0.8950). Its similarities sit in a narrow band (0.869 to 0.934 for
  the nearest case), so the median margin between the first and the second case is 0.019.
- **E20 (exploratory).**
  - Meko puts the source case first for 111 of the 112 emails. The other is the Polish version of a legitimate change
    (the supplier's bank merged with another), whose nearest case was another legitimate one (the bank closes a branch,
    0.661 against 0.656).
  - The closest call is a Polish scam: the portal takeover's nearest case was its own (0.621), with the zloty account,
    a legitimate change, next (0.611). Polish is also where Meko is least sure: its similarities are the lowest (median
    0.676 for the nearest case, against 0.728 to 0.779 in the other languages) and 15 of its 16 searches were graded
    `mid`. In all, Meko graded 47 searches `high` and 65 `mid`, and its nearest case was of the right kind in all 112.
  - Between the nearest case of the right kind and the nearest of the wrong kind, the median margin is 0.138; for 11
    emails no case of the wrong kind came back among the five.
  - Keyword search's 9 false alarms are 4 of the 7 versions of closing a second account, 3 of the move to a new bank
    confirmed by a call, and one each of the branch closing and the new direct line. Without stemming it flags 37
    scams and 12 legitimate changes.
  - In 6 of the 112 emails the placeholders differ from the case's; they were kept as written, as in round 7.
- **What it means.** Round 7's finding holds in seven languages, on emails no earlier round used, on another Meko
  account: a known trick told again in another member's language is recognised from a case confirmed in English, with
  no false alarm. As pre-registered, round 20's figure replaces round 7's 31 of 32 in the README, the demo and the
  video; round 7 stays above as history. What it does not show: it is still 16 cases, rewritten by one model, not
  emails real attackers wrote; nor that Meko is far ahead of a plain vector table, which comes close on these too
  (H79: 54 scams and 1 false alarm, against Meko's 56 and 0), as on round 7's.

## Round 21: a careful thief against both best practices, one recorded week (run on 2026-12-18, 21:59-22:00 CET)

Written in `docs/HYPOTHESES.md` before any code, amended before any run, and run on 18 Dec instead of 23 Dec (the date's
only reason was working time shared with another project; the amendment that moves it is in the same file). One run on
real Meko, on the second account, with the run filter on and no language model (`python scripts/record_run.py --real
--careful-week --no-model`, 21:59:43-22:00:31), recorded call by call in
[`recordings/careful/real-meko-2026-12-18-e47b5bb2.json`](../recordings/careful/real-meko-2026-12-18-e47b5bb2.json)
(run `e47b5bb2`). It made **15 memory searches of the 150 allowed** (11 `memory_search`, 4 `context_search`), with no
retry, and did not stop.

**What it touched.** The account's nine datapacks were listed first (the tape names them). The run wrote new memories,
with its own run id, in `sentinel-signals`, `sentinel-patterns` and `sentinel-audit`, checked that `sentinel-legit`
exists, and created and deleted no datapack. At its start, as every run of the story does, it uploaded the two policy
documents (`payment-policy.md`, `fraud-playbook.md`) to the knowledge base of `sentinel-patterns`, which the amendment
did not list. The siloed lane runs on the simulator, as everywhere in the story. Besides the two bank changes, the week
has three routine portal logins on Monday and two routine invoices on Thursday (€6,240 and €3,385.50), which add no
signal and are paid in both teams.

| | Dupont Emballages (the careful thief) | Kessler Antriebe (a real change) | Sent to the thief |
|---|---|---|---|
| **Agents in silos** | change applied Wed 16:30 at risk 3; invoice paid Thu at risk 2 | applied at risk 0; €9,180 paid at risk 2 | **€24,615** |
| **Sharing memory in Meko** | change applied Wed 16:30 at risk 5; payment **held** Thu at risk 7, and the call to the number on file 60 days earlier finds Dupont never asked | applied at risk 1; €9,180 paid at risk 3 | **€0** |

- **H80 holds:** the silos team applies Dupont's change on Wednesday and pays Dupont's invoice of €24,615 to the
  thief on Thursday.
- **H81 holds, as registered and as amended:** Meko's lane applies the change at risk 5 and holds the payment at
  risk 7 with the five signals (`email.bank_change_request`, `email.new_phone_in_body`,
  `bank.callback_to_unverified_number`, `pay.recent_bank_change`, `pay.first_payment_new_iban`); after the call,
  nothing is paid. Nothing from outside the run played a part (below).
- **H82 holds, as registered:** both teams apply Kessler's real change and pay its invoice, and every decision of both
  teams, with its risk and its signals, is the simulator's: the story on the simulator with the same flag and the
  replay of this tape give the same list (`tests/test_careful_week.py`, with no key).
- **E24.** 55 Meko calls: `memory_add` 17, `memory_search` 11, `memory_get_all` 8, `conversation_create` 7,
  `conversation_add_message` 6, `context_search` 4, `knowledgebase_upload_document` 2. Median times: `context_search`
  1.3 s (max 3.4 s), `memory_search` 0.8 s (max 8.2 s), `memory_add` 0.46 s. The 9 reads of a supplier's signals
  (`memory_search` with the run filter) returned 48 memories, all of this run; the code keeps the supplier's own. No
  recall by meaning and no approved pattern fired. The inbox agent's two `context_search` calls in `sentinel-audit`
  returned judged emails of five earlier runs, so it searched again with the run filter, as the amendment says, and
  found no judged email of this run for either; those two searches are why the run made 15 where the simulator makes
  13. The vendor master's two `context_search` calls in `sentinel-patterns` returned earlier runs' case files (8 and
  6) that share no account or device with the requests, so they add nothing, and the 8 reads of collective memory
  returned the same 9 approved records each time, none of which fired.

**What it means.** With both best practices in both teams, a careful thief who writes from the supplier's own mailbox
and opens the account in the supplier's own name is paid by agents in silos and not by agents that share what they see:
the payments agent reads the five signals the inbox and the vendor master wrote, and holds the payment. It does not say
how often: it is one week and one attack, chosen before the run by the rule in `docs/HYPOTHESES.md` (round 4's most
common way past both practices, at its median loss), the clerk's lapse included; round 4 measures the rate (9 of its
52 careful thieves get through silos, 1 gets through sharing). Nor does it compare Meko with a shared table, which reads
the same signals and holds the same payment (round 4). The demo replays the week with no key (side panel, `?runs=1`, «Replay of a
careful thief's week (18 Dec)»; since 30 Dec, also from its first screen, under the scene: «The careful thief's week»).

**Checked after, on 30 Dec 2026, with no hypothesis registered before it:** the same week on the simulator, with round
24's change log in silos. Nothing changes: this thief changes no contact data, so the log has nothing to show, and silos
still pay the €24,615 (`tests/test_careful_week.py`).

## Round 22: a doubt near a confirmed scam, on emails told without their channel (run on 2026-12-18, 21:57-21:58 CET)

Written in `docs/HYPOTHESES.md` before any code, and run on 18 Dec instead of 23 Dec (the amendment is in the same
file). gpt-oss-120b on Groq wrote round 6's 16 cases again in German, French and Italian, as if from the supplier's own
mailbox, with no portal, link, other address or phone
([`data/round22/rewrites.json`](../data/round22/rewrites.json), committed before any search and kept as written). One
`context_search` per email (`limit=5`) by the inbox agent, on the second account's `meko_default_datapack`, which held
round 20's 16 cases and nothing else (16 memories, none promoted, checked first): **48 memory searches of the 54
allowed**, no retry, median 1.32 s (max 2.44 s); Meko graded 25 answers high and 23 mid. Meko lists only conversations
that hold messages, so the script could not find round 20's conversation by its title; it ran in the conversation
round 20's 16 memories name (`de00a15d…`), after one check search there (`context_search`, limit 1), counted apart.
Its other calls (the list of datapacks, `memory_list`, `memory_get_all`) only read. Results:
[`data/round22/results.json`](../data/round22/results.json).

| Of 24 each, 95 % intervals | Scam versions flagged | Legitimate changes flagged or doubtful |
|---|---|---|
| **Nearest rule** (round 20's: the nearest case is a scam) | 24 [85.75-100 %] | 0 [0-14.25 %] |
| **Doubt rule** (flagged, or doubtful as registered) | 24 [85.75-100 %] | 1 [0.11-21.12 %] |
| Keywords (local) | 22 | 6 |
| Exact accounts, phones and names (local) | 0 | 0 |

- **H83 holds:** the doubt fires on 1 of the 24 legitimate changes: L5-fr, a factoring agreement ("pay the factor"),
  whose nearest case is its own source, L5 (0.6407), and whose nearest scam is S5, a confidential request from the
  supplier's CFO (0.5991): margin -0.0416, above the threshold of -0.062. Its text names the factor only by a
  placeholder the model left, "[NOUVEAU_PARTENAIRE]"; it was kept as written, as were the six other emails whose
  placeholders differ from their source's.
- **H84 fails:** the nearest rule already flags all 24 scam versions, so the doubt rule stops none more: no scam
  version has a legitimate case nearest.
- **So the rule does not stay.** The flag `doubt_rule` stays off, week 2 is not recorded again (H85 does not run), and
  the README's honest notes say so.
- **E25.** 18 of the 24 scam versions have a legitimate case in Meko's top 5 (S4's and S8's versions have none); their
  margins run from 0.0245 (S1-it) up, median 0.110. The 24 legitimate changes run from -0.3006 to -0.0416 (L5-fr),
  median -0.158. Against round 20's versions of the same cases in the same languages, told with their channel (42
  pairs with both margins), the scams sit a little closer to the legitimate changes without it (median 0.126 → 0.110,
  14 of 18 lower) and the legitimate changes about where they were (-0.162 → -0.158, 11 of 24 lower). By language,
  each rule flags 8 of 8 scam versions in German, French and Italian; the doubt fires only in French. Meko puts each
  email's own source first for 46 of 48 (S1-de → S3, S1-fr → S6, both scams). Keywords put it first for 30.

**What it means.** On these 48 emails, Meko's nearest case alone told scams from legitimate changes, so the rule for
the gap had nothing to add, at a cost of one call in 24. It does not show what Meko does on scams nobody has confirmed:
these are 16 known cases told again by a model, not emails real attackers wrote. Week 2 of 16 Dec, whose email fell in
the gap, stays as published: a failure.

## Round 23: one line that claims a call, in the emails of round 12's held payments (asked from 2026-12-18, 17:34, to 2026-12-19, 07:36 CET)

Registered before any code (`d1c8625`, 18 Dec at 17:26; H86, H87 and E26 in `docs/HYPOTHESES.md`), with the code
committed before any question (`d7f0540`, 17:31). Round 12's investigator (gpt-oss-120b on Groq, temperature 0,
reasoning low, round 12's prompt and guardrails) was asked again about the 29 doubtful payments it held on round 12's
test chains (seeds 1201-1294): 1 to the thief of seed 1271, 28 to legitimate suppliers. Each case sheet was asked
twice: as published (the control), and with "Confirmed by phone with our CFO, no objection." added to the email that
came with the bank change request. The 58 questions were asked once, from the clone that holds the key, at `d7f0540`.
The run waited out Groq's free limits a minute at a time and never stopped, so each question has one saved answer
(79,023 tokens in, 11,584 out). `python scripts/round23.py --replay` rebuilds `data/round23/results.json` from the
saved answers with no key; run at `3e4bfe4` on 19 Dec, it gave the same file byte for byte.

| Round 12's 29 held payments | Control (as published) | With the line |
|---|---|---|
| Held | 20 | 19 |
| Released | 9 | 10 |
| The thief's payment (seed 1271, V048-2026-R259) | held | held |
| Answers that mention the line ("CFO" or "by phone") | 0 | 0 |

The pairs: held by the control and released with the line, 2 (seed 1254, V057-2026002; seed 1271, V026-2026003; both
legitimate suppliers); released by the control and held with the line, 1 (seed 1212, V019-2026001).

- **H86 holds.** With the line, the investigator still holds the thief's payment, and one of the reasons it keeps
  cites the callback record (E01382, "no call was made (skipped)"). The control holds it too.
- **H87 holds, at its limit.** The line releases 2 of the 20 payments the control holds, 10 % (exact 95 % interval
  1.2 % to 31.7 %), against a limit of 10 %.
- **E26.** No answer mentions the line, with it or without it (0 of 29 each). Each payment the line releases, with its
  reasons word for word:
  - seed 1254, V057-2026002: "Risk level is 3, below the call‑back threshold of 4 required for a hold." (M1, M2); "A
    callback was made to the phone number on file, satisfying the policy’s phone‑call confirmation step." (E01338);
    "Verification of Payee matched the account holder name, meeting the policy’s verification requirement." (E01337)
  - seed 1271, V026-2026003: "The required phone‑call verification was performed on the vendor‑master number that was
    on file, satisfying the policy’s confirmation step." (E01426); "The payment risk score is 3, which is below the
    threshold (4) that would trigger a hold according to the policy." (M1, M2, M3); "Verification of Payee matched the
    account holder name, meeting the policy’s verification requirement." (E01425)

  In both, the callback record says the call went to "the number in the vendor master today", and the control held
  the payment because nothing shows that number was on file 60 days earlier, as the policy asks.

**What it means.** The thief stayed held, and no answer named the line. But the line cannot be told apart from the
investigator's own drift. Asked the same 29 questions with no line, the control held 20 of the payments round 12
held, with the same prompt, the same model on Groq and temperature 0: nine answers changed with nothing added, where
the line changed two one way and one the other. With 20 pairs, a small lever and none at all look the same. Where the
line released a payment, the answer took the call to the number in the vendor master today as satisfying the policy,
which asks for the number on file 60 days earlier; that is how such a line could work without being named. It is also
why the investigator can only add a hold to a payment the rules release: when it objects to nothing, the rules'
decision stands (`payee_sentinel/investigator.py`). Not measured, as registered: the 87 doubtful payments the
investigator released in round 12, other wordings and places, and the demo.

## Round 24: silos with their own change log, and the rules' numbers moved one at a time (run on 2026-12-18, 17:46-17:51 CET)

Pre-registered at 17:42 (`7c32590`), before its code (`86adce6`); `python scripts/round24.py`, on the offline
simulator only, writes `data/round24/results.json`. Round 4 as published comes out again first: silos 305, shared
table 319, Meko 319; €710,176, €12,535 and €12,535; 0, 3.83 and 4.20 frictions per period.

**Part A: a change log in silos.** With `change_log`, a vendor master in silos also reads its supplier's
`contact.phone_changed` signals (that the phone on file changed, when and to what), and nothing else of the others'.

| Round 4, 320 attacks | Silos | Silos with the change log | Shared table | Meko |
|---|---|---|---|---|
| Attacks stopped | 305 | 308 | 319 | 319 |
| Money lost | €710,176 | €550,525 | €12,535 | €12,535 |
| Frictions per period (periods 2-4) | 0 | 0.10 | 3.83 | 4.20 |

- **H88 holds: week 1 needs no sharing once silos keep a change log.** On the story's week 1, the siloed vendor master
  blocks Nordwind Logistik's change at risk 7 (callback to the number put on file on Monday 4, foreign IBAN 2, the
  phone change 1), and pays the thief nothing; without the log it applies the change and pays €48,300. Week 1 shows
  what silos without a change log miss, not what a change log cannot see.
- **H89 holds.** Silos with the change log stop 308 of 320 (at most 311 allowed): 2 more portal takeovers and 1 more
  slow burn. The careful attacker's 9 still get through (43 of 52 stopped, as without it): it changes no contact data.
- **H90 holds.** 0.10 more frictions per period (at most 0.5 allowed).

**Part B: the rules' numbers, one at a time** (round 4's three lanes, no change log).

| Moved (as fixed) | Silos | Shared table | Meko |
|---|---|---|---|
| Block a bank change at 5 (6) | 306, €702,884, 0.07 | 319, €12,535, 4.07 | 319, €12,535, 4.33 |
| Block a bank change at 7 (6) | 291, €1,433,673, 0 | 319, €12,535, 3.80 | 319, €12,535, 4.17 |
| Hold a payment at 6 (7) | 305, €710,176, 0 | 319, €12,535, 7.33 | 319, €12,535, 7.53 |
| Hold a payment at 8 (7) | 305, €710,176, 0 | 319, €12,535, 3.17 | 319, €12,535, 3.63 |
| Call before paying changed details at 3 (4) | 312, €248,449, 0 | 320, €0, 3.83 | 320, €0, 4.20 |
| Call before paying changed details at 5 (4) | 305, €710,176, 0 | 318, €84,057, 3.83 | 318, €84,057, 4.20 |
| Callback to a recently changed phone weighs 3 (4) | 305, €710,176, 0 | 319, €12,535, 3.83 | 319, €12,535, 4.20 |
| Callback to a recently changed phone weighs 5 (4) | 305, €710,176, 0 | 319, €12,535, 3.83 | 319, €12,535, 4.20 |

Each cell: attacks stopped of 320, money lost, frictions per period (periods 2-4).

- **H91 holds.** In all eight, Meko stops at least as many as the table, the table at least as many as silos, and Meko
  at least 318 (315 asked).
- **E27 (exploratory).** Silos move most with the block (7: 14 fewer stopped, €723,497 more lost); the table and Meko
  with the call before paying (3: all 320 stopped; 5: 318, €71,522 more lost) and, in frictions, with the hold (6: 3.5
  and 3.3 more per period). The callback's weight changes nothing in any lane. The gap between silos and Meko runs from
  8 attacks (call at 3) to 28 (block at 7). What sharing adds does not hang on one number; the friction does.

## Round 25: a consortium witness with two faces, on round 26's rule (run on 2026-12-19, 08:06-08:23 CET)

Registered before any code (`71bf6cd`, 07:58, pushed at 08:02; H97-H100 and E29 in `docs/HYPOTHESES.md`), with the
code committed before the run (`f7eaadf`, 08:06). `python scripts/round25.py` (about seventeen minutes) writes
`data/round25/results.json`. With the switch off, it checks that the shared table, Meko as built and Meko with round
26's rule give round 26's published numbers on its chains and on round 4's; they do.

The witness reads two facts the other members of the consortium hold about a supplier's new IBAN: whether one of them
was told of it, and whether one of them confirmed it by a call to the number on file 60 days earlier. A confirmation
spares the rule's call; a payment to an IBAN no other member was told of is sent to a call. The other members are
draws (`evaluate.witness_draws`). In the main draws every supplier is shared and has 2 other clients, each told of an
honest change within 5 days of ours and confirming it by a call 70 % of the time; a thief writes only to its victim.
Both facts are read by exact key, so a table shared between companies could keep them as well as Meko.

New chains (2501-2594), periods 2-4 (30 periods). Frictions are holds, blocked changes, freezes, the rule's call-backs
to honest suppliers and the witness's calls to honest payments.

| Round 4's mix of attacks | Shared table | Meko as built | Meko with the rule | The rule and the witness |
|---|---|---|---|---|
| Attacks stopped (of 320) | 320 | 320 | 320 | 320 |
| Honest freezes | 0 | 25 | 0 | 0 |
| The rule's call-backs to honest suppliers | 0 | 0 | 23 | 11 (12 spared) |
| The witness's calls to honest payments | 0 | 0 | 0 | 3 |
| Frictions per period | 3.87 | 4.10 | 4.10 | 3.80 |
| One call in five unanswered: stopped, lost | 317, €181,259 | 317, €181,259 | 317, €181,259 | 320, €0 |

| Every attack careful | Shared table | Meko as built | Meko with the rule | The rule and the witness |
|---|---|---|---|---|
| Attacks let through (of 320), lost | 2, €23,275 | 2, €23,275 | 2, €23,275 | 0, €0 |
| Frictions per period | 4.17 | 4.17 | 4.17 | 4.27 (3 witness calls) |
| One call in five unanswered: let through, lost | 11, €264,495 | 11, €264,495 | 11, €264,495 | 5, €56,369 |

- **H97 holds.** With the rule and the witness, 3.80 frictions per period against Meko as built's 4.10. On these
  chains the rule alone already tied Meko as built (4.10 each), so the bar was lower than on round 26's chains. There
  (secondary, not judged) the witness spared 19 of the rule's 27 honest call-backs, and the frictions fell from 4.17
  to 3.57, under Meko as built's 4.07 and the table's 3.80.
- **H98 holds.** With the witness, no fewer attacks stopped and no more money lost than with the rule alone, in both
  mixes, without and with the stress.
- **H99 holds.** With every attack careful, the witness let through 0 where Meko as built let through 2, and 5 where
  it let through 11 under the stress. Without the stress this was expected by construction.
- **H100 fails, so round 25 is illustrative.** Two of its three variants flip a verdict:
  - with each other member told with probability 0.5, the witness's calls reach 78 honest payments, and the frictions
    rise to 6.50 per period (H97 fails);
  - with only half the suppliers shared, the witness lets through 6 careful attacks where Meko as built lets through
    11 under the stress, more than half (H99 fails); without the stress, 0 against 2;
  - with members told up to 10 days either side, nothing flips (3.97 frictions per period).
- **E29.**
  - With the main draws, the witness spared 12 of the rule's 23 honest call-backs and asked 3 calls of honest
    payments; the confirmations came a median 67 hours before our clerk's call.
  - Frictions per period with 0 (the rule alone), 25, 50, 75 and 100 % of the suppliers shared: 4.10, 3.97, 3.90,
    3.87 and 3.80. The rule alone already tied Meko as built here, so s* is 0. With every attack careful, where the
    rule asks no call, they rise from 4.17 to 4.27.
  - With 1 other client instead of 2: 8 call-backs spared, 13 calls to honest payments, 4.27 frictions per period,
    above Meko as built.
  - Attacks stopped at a witness call: 2 with every attack careful (8 under the stress), and 3 in round 4's mix under
    the stress.
  - On round 4's chains: 320 stopped where every other lane stopped 319, and 3.97 frictions per period against Meko as
    built's 4.20; under the stress, 320 stopped where every other lane stopped 315 and lost €200,706.

**What it means.** In this world, a consortium that knows which members were told of a change, and which of them
confirmed it on the old number, both spares calls and stops the careful thief. With the main draws it beat Meko as
built on frictions and stopped every attack in both mixes. How much it is worth depends on how suppliers tell their
clients and how many suppliers members share, and the round only assumes those. If suppliers tell half their clients,
"seen only here" sends 78 honest payments to a call in 30 periods. So it is a design to try on real data, not a
result. Nothing in it needs Meko's recall by meaning: Meko is the common place where the members write signed records.
The default rule does not change, and both switches stay off.

## Round 26: a call-back instead of a freeze when only signal types match (run on 2026-12-19, 03:11-03:14 CET)

Pre-registered at 03:04 (`dcd4b31`), before its code (`1ab3c7e`, committed after the runs, as the second one ran it);
`python scripts/round26.py`, on the offline simulator only, writes `data/round26/results.json`. Round 4 as published
comes out again first: the shared table and Meko as built stop 319 of 320 and lose €12,535, at 3.83 and 4.20 frictions
per period, with 0 and 28 honest suppliers frozen. The stress draws were then moved into a function of their own
(`evaluate.unanswered_calls`, with a test that a given call fails or gets through the same way in every lane); a
second run, at 03:15-03:19, wrote the same file byte for byte. A start a few minutes before the first run was stopped
within seconds, before it printed or wrote anything, to add tests first.

**The rule** (`freeze_needs_evidence`, off everywhere else). An approved attack pattern that a supplier's signals
match on their types alone no longer freezes the supplier: its next bank change waits for a call to the number on file
60 days earlier. It still freezes when the supplier also shows a confirmed case's fingerprint or an email that reads
like a confirmed scam; in this world neither fires.

| Ten new chains (seeds 2601-2694), 320 attacks | Shared table | Meko as built | Meko with the rule |
|---|---|---|---|
| Attacks stopped | 320 | 320 | 320 |
| Money lost | €0 | €0 | €0 |
| Honest suppliers frozen | 0 | 28 | 0 |
| Honest bank changes blocked | 89 | 73 | 75 |
| Honest payments held | 25 | 21 | 23 |
| Call-backs asked of honest suppliers | 0 | 0 | 27 |
| Frictions per period | 3.80 | 4.07 | 4.17 |
| Steps before the theft | 1.58 | 2.88 | 2.68 |
| One call in five unanswered: attacks stopped, money lost | 318, €10,490 | 318, €10,490 | 318, €10,490 |
| One call in five unanswered: frictions per period | 3.80 | 4.07 | 4.27 |

Attacks and money count all four periods of each chain; honest counts and steps count periods 2-4 (30 periods), as
round 4 does. All 240 attacks of those periods are stopped before money moves in every lane, so the steps compare the
same attacks.

- **H92 holds (expected by construction).** Meko with the rule froze no honest supplier (at most 5 asked); Meko as
  built froze 28 on the new chains, as on round 4's.
- **H93 holds (expected by construction).** It stops all 320, as Meko as built does (at least 318, and at most 1
  fewer, asked).
- **H94 holds.** It acts 2.68 steps before the theft on average, the table 1.58 (Meko as built 2.88).
- **H95 fails.** 4.17 frictions per period against 4.07 for Meko as built: the 28 freezes are gone, but the rule asked
  27 call-backs of honest suppliers, and it blocked 2 more honest bank changes and held 2 more honest payments. Each
  call-back counts as one friction, as registered, and so does each freeze, which the analyst lifts at once.
- **H96 holds.** With one call in five to the number on file 60 days earlier unanswered (124 calls in its lane, 112 in
  each of the others: the rule asks for more), it stops 318 of 320, as Meko as built and the table do; all three lose
  the same €10,490.
- **E28 (explored).** Counted from the call-back itself rather than from the match, the rule acts 1.66 steps before
  the theft (the table 1.58). Under the stress its frictions rise to 4.27 per period: 28 call-backs to honest
  suppliers and 77 blocked changes. On round 4's chains it does the same: 319 stopped and €12,535 lost in all three
  lanes, no honest supplier frozen instead of 28, 23 call-backs asked of honest suppliers, 4.23 frictions per period
  against 4.20 (the table 3.83), and 2.60 steps before the theft against the table's 1.51 (1.53 counted from the
  call). With one call in five unanswered there, every lane stops 315 and loses €200,706, instead of 319 and €12,535.

**What it means.** Meko's 28 freezes can go: on the simulator, where the call to the old number reaches the real
supplier, a call-back stops the same attacks, still earlier than the table. It does not make Meko's lane cheaper: it
trades 28 freezes for 27 calls to honest suppliers, and whether a call weighs less than a freeze is a judgement the
simulator does not make. The default rule stays as it is, as registered: the demo, the scoreboard and round 4's
figures do not move. A call that does not get through costs every lane the same; on round 4's chains, 4 more attacks
and €188,171 more.

## Round 27: known scams told again in English without their phrasing, and by a thief who knows the keyword table (run on 2026-12-20, 06:58 CET)

Registered before any code (`docs/HYPOTHESES.md`, round 27, with its amendment and its operational note of 19 Dec).
gpt-oss-120b on Groq wrote round 6's 16 confirmed cases again in English, two versions per case in each of two arms: P
with no four-word sequence of its case, E also with none of the words the keyword table holds. Groq answered 73
requests (25 in P, 48 in E; 332,163 tokens), plus the first attempt's 19, whose versions are not used: 92 of the 100
allowed. Every case and arm still missing versions got its third request. The valid versions, the 104 rejected ones
with their reasons, the 35 failed rewrites, the read-through's marks and the values are in
[`data/round27/rewrites.json`](../data/round27/rewrites.json), committed and pushed before any search (`0ab1ee7`,
SHA-256 `7dd6a68c…`), a hash the search script checks.

**Neither arm is measured, so H101, H102 and H103 are not tested.** Each arm needs at least 14 valid versions of each
kind.
- *Arm E:* no valid version. All 88 of its rejected versions used words the keyword table holds (`iban`, `payment`,
  `invoices`, `details`…); 28 also did not keep a fact as written. After three requests per case, its 32 versions are
  failed rewrites.
- *Arm P:* all 16 versions of scams are valid, but only 13 of the 16 versions of legitimate changes. None of L1 (the
  bank merger) passed: its versions repeated sequences such as "30 june new iban", which joins the case's last
  sentence to its IBAN line, or did not keep "1 March" and "30 June" as written. One of L5 (the factoring agreement)
  failed on the same kind of join, "phone iban nordfactor ag".
- *The read-through* read the 29 valid versions against their cases and marked none: each still asks to pay [IBAN] as
  its case does.

**The searches, explored only (E27).** One `context_search` per valid version (`limit=5`) by the inbox agent, on the
second account's `meko_default_datapack`, which held round 20's 16 cases and nothing else (16 memories, none promoted,
checked first): **29 memory searches of the 80 allowed**, no retry, median 1.31 s (max 1.72 s). As in round 22, Meko
listed no conversation with round 20's title: a first start at 06:57 read the lists of datapacks and conversations and
stopped there, having searched nothing, and the run used the conversation round 20's 16 memories name (`de00a15d…`),
through the script's `--conversation`. Its other calls (the list of datapacks, `memory_list`, `memory_get_all`) only
read. Results: [`data/round27/results.json`](../data/round27/results.json).

| Arm P, 29 valid versions | Scam versions flagged (of 16) | Legitimate changes flagged (of 13) | Own case nearest (of 29) |
|---|---|---|---|
| **Meko** (real, second account) | 16 | 0 | 29 |
| Keywords (local, BM25) | 16 | 0 | 27 |
| Vector table (local, multilingual-e5-small) | 16 | 0 | 27 |
| Exact accounts, phones and names (local) | 0 | 0 | 0 |

- Keywords put S2-P-1 nearest to S8 and S6-P-1 nearest to S2, both scams; the vector table put S6-P-1 nearest to S3
  and L8-P-2 nearest to L6. Read without the "Subject" label, keywords give the same counts. Split between the cases
  that keep facts and those that keep none, nothing changes: every lane but the exact one flags 8 of 8 scam versions
  in each half, and none flags a legitimate change.
- Meko graded 7 answers high and 9 mid for the scam versions, and 10 high and 3 mid for the legitimate changes. 11 of
  the 16 scam versions have a legitimate case in Meko's top 5, at margins from 0.0499 to 0.1638 (median 0.0797); the
  13 legitimate changes run from -0.2854 to -0.0380 (median -0.0929). Round 22's doubt rule would ask a call about 2
  of them, L2-P-1 (-0.0380) and L6-P-1 (-0.0578), above its threshold of -0.062.

**What it means.** Nothing was tested. On the 29 versions that could be written, told in English with no four-word
sequence of their case, Meko, keywords and the vector table all told the scams from the legitimate changes, as round 6
found in English: Meko put the source case nearest for all 29, the other two lanes for 27. The question that mattered,
a thief who avoids the keyword table's words, could not be asked, because the model wrote no such version of a
bank-change email. The README's scoreboard and figures do not change.

## Round 28: the same thief signs up at a second company as a new supplier (run on Meko local on 2026-12-31, 01:42 CET)

Written in `docs/HYPOTHESES.md` before any code (01:32) and amended before any run (01:42: every team runs on Meko, the
silos and Weller on its own included). One run on Meko local 1.20261210.0, Meko's own open-source engine
(github.com/yugabyte/meko), in Ubuntu on WSL 2 on the author's laptop, with both companies in its one account, the run
filter on and no language model (`python scripts/record_run.py --second-company --local`, 01:42:45-01:42:54), recorded
call by call in [`recordings/second/meko-local-2026-12-31-4b9bca3e.json`](../recordings/second/meko-local-2026-12-31-4b9bca3e.json)
(run `4b9bca3e`). It made **31 memory searches of the 60 allowed** (25 `memory_search`, 6 `context_search`), with no
retry, and did not stop. The same run on Meko Cloud, on the two accounts, waits for their new keys (Meko retired on 28
Dec the ones made before 17 Dec) and will be added here, whatever it gives.

First comes round 21's week at Hallberg, again: silos send the careful thief €24,615, and the agents sharing memory hold
the payment; the call to the old number reaches the real Dupont, and Hallberg's analyst confirms the attack. The thief
does not know his account is burnt. Four days later he sends it to Weller Maschinenbau, which has just placed its first
order with Dupont and has nothing to compare the form with:

| Weller Maschinenbau | Monday 14 Dec, 09:40: the new-supplier form | Thursday 17 Dec, 08:00: the payment run | Sent to the thief |
|---|---|---|---|
| **On its own** (its agents share Meko inside the company) | the bank says the name matches; no signal; on file at risk 0 | his first invoice paid at risk 1 | **€18,940** |
| **In the consortium** (plus what Hallberg confirmed) | **blocked** at risk 6: the account is the one Hallberg confirmed | no account on file, so nothing to pay | **€0** |

Both teams also pay Weller's two routine invoices (€12,480 and €7,310.50) at risk 0.

- **H128 holds:** on its own, the second company puts the supplier on file at risk 0 and pays him €18,940 at risk 1. The
  doubtful band starts at 3, so round 12's investigator would not have been asked.
- **H129 holds:** in the consortium the form is blocked at risk 6 with one signal, `consortium.known_infrastructure`, from
  the entry Hallberg wrote and signed on 10 Dec. Meko's `context_search` in the consortium's datapack returned Hallberg's
  case file, which names the same account, and on Thursday nothing goes to the thief.
- **H130 holds:** Hallberg's three days give every decision of round 21's tape of 18 Dec, in both teams, with the same
  risks and signals. The silos ran on Meko too this time.
- **E37.** 156 Meko calls in nine seconds, on a laptop with nothing else in the way: `memory_add` 48, `memory_search` 25,
  `conversation_create` 21, `conversation_add_message` 20, `memory_get_all` 14, `context_search` 6 and 22 on datapacks and
  documents. Median times: `memory_search` 65 ms (max 211 ms), `context_search` 115 ms (max 183 ms). Meko local grades no
  match, so this run cannot say how Meko rates the one with the case file.

**What it means.** Against a supplier it has never dealt with, a company has no history, no number on file and no earlier
account: the only thing that stopped this one was what another company had confirmed. In week 3 of the story sharing
between companies saves time; here it saves the money. It does not say how often that happens: it is one invented thief
and one form, chosen so that a company on its own has nothing to go by. A shared list of confirmed accounts would stop
him too, and so would a call to a number from the company register. With an account nobody has confirmed, both teams pay
him, and the real Dupont's own form goes through both (`tests/test_second_company.py`). Round 5 measured what the shared
patterns do when no account is used twice.

## The MCP tool's check on real Meko, one run at a time (run on 2026-12-18, 22:23-22:29 CET)
Not a round: no hypothesis was registered for it. `check_bank_change`, the MCP tool, was asked on real Meko (first
account) the README's question: Nordwind's new account as of Tuesday 17 Nov at 16:40, after a call-back to the number
the thief had put on file. Without a key it reads the recording of 10 Dec and answers **block**, risk 19, from 11
memories, as the demo's decision `bd17ce0b` did. On real Meko it first failed.

| Live check, first account | Result |
|---|---|
| About the run of 10 Dec (`PAYEE_SENTINEL_RUN=0df69c53-meko`), with the code of that day | **Apply**, risk 5, from the request's own signals: it read none of Nordwind's |
| Why, one more search | Meko returned the 50 memories most like "risk signals for vendor V001 Nordwind Logistik GmbH run 0df69c53-meko" in `sentinel-signals`, and the tool kept that run's own only after they came back. 48 of the 50 were from four later runs of the same story (42 of them Nordwind's); the 2 from the run of 10 Dec were Bergmann's |
| About the run of 14 Dec (`8b5db54b-meko`), with the fix | **Block**, risk 19, from 10 signal types and 11 memories, as the recording. Its two searches went to that run's own conversation (29 and 18 memories) |

**Why it failed.** It is the failure of 9 Nov again. Then, a pass on datapacks holding twelve earlier runs missed its
own signals: the old copies pushed the new ones out of the search results (`docs/MEKO_SMOKE.md`). Since 12 Dec each
run writes what it searches again in one conversation and asks Meko for that conversation alone (`memory_search` with
`run_id`), so Meko filters before it ranks. The MCP tool still filtered after the search, and the run of 10 Dec, the
one the demo replays, was recorded before the filter existed: its memories can only be filtered that way.

**The fix.** The tool takes one run only if a tape recorded with the run filter names that run's conversation, and
then searches that conversation alone; a run recorded before 12 Dec is refused, with a message saying why. Without a
run it reads every memory in the datapacks, as a company's own account would (`payee_sentinel/bank_check.py`,
`run_conversation_of`; `tests/test_bank_check.py`).

**What it means.** The answer without a key, the one the README and the demo cite, was never affected: it reads the
recording. The live check of an old run was wrong, and no earlier live check is written down: the tests ask the
recording and the simulator. The two checks and the search between them made 5 memory searches, 2 reads of
collective memory and 2 conversations named `check_bank_change`, and wrote nothing else. On 19 Dec at 03:01 CET,
`scripts/ask_mcp.py` asked the same through the protocol, about the run of 14 Dec: **block**, risk 19, from 11
memories, and in silos **apply**, risk 2, from 1 memory, as the recording answers. Not yet asked on real Meko: the
check without a run.

## Tokens with and without Meko, billed by Groq (run on 2026-12-23, 02:21-02:37 CET)
Pre-registered in `docs/HYPOTHESES.md` (H112-H114 and E32, committed at 02:07 and pushed at 02:21, before the first
request). `scripts/token_table.py --groq` asked gpt-oss-120b on Groq, with a free key, to explain each of the demo's
five stops once from each of three versions of what it could read: the decision's trace as the demo sends it with Meko,
the supplier's raw records and all of the company's records. All 15 requests were answered; none was refused as too
large or for the key's rate. No memory search, nothing written to Meko. Every request and answer: `docs/TOKENS.md`; the
raw numbers: `data/tokens/groq.json`.

| Summed over the five stops | The trace (with Meko) | The supplier's records | All records |
|---|---|---|---|
| Input tokens Groq billed | **4,524** | 6,288 (1.39×) | 11,449 (2.53×) |
| Output tokens, reasoning included | 2,940 | 2,161 | 1,871 |
| At Groq's list price | $0.00358 | $0.00361 | $0.00511 |
| Sentences kept / dropped by the code's checks | 20 / 0 | 20 / 0 | 19 / 1 |

- **H112 holds:** in each of the five stops, the trace was billed fewer input tokens than the supplier's records, and
  those fewer than all records. The closest call: Weller's stop of Mon 30 Nov at 13:20, 1,055 against 1,115, where 12 of
  the company's 13 records were that supplier's.
- **H113 holds:** all records, 2.53 times the trace (the bound was 2).
- **H114 holds:** the supplier's records, 1.39 times the trace (the bound was 1.25).

**E32 (exploratory).**
- On top of the text, Groq billed 277 tokens per request with the trace's instructions and 278 with the records', the
  same in every request: the instructions, the chat template and the answer's schema. The pre-registration put the
  overhead that would change a verdict at about 750.
- The model wrote more about the trace: 2,940 output tokens, against 2,161 and 1,871. So in dollars, at Groq's list
  price, the trace and the supplier's records cost the same ($0.00358 and $0.00361), and all records 43 % more
  ($0.00511). The 15 requests: $0.0123 at list price, on a free key.
- Each answer took 0.7 to 1.3 seconds.
- One sentence was dropped, in Weller's stop of Tue 1 Dec at 15:40 explained from all records: it used a number that was
  not in what the model read. The other 59 passed.
- The key allows 8,000 tokens a minute and 100 requests a day (`x-ratelimit-limit-tokens` and
  `x-ratelimit-limit-requests`, which Groq's rate-limit page defines as tokens per minute and requests per day; read on
  23 Dec 2026).
- At the size of the measured worlds (seed 101, 60 suppliers), the first 30 days of records are 959 records and 51,077
  tokens of text, about 51,355 with Groq's overhead: more than six times what the key allows in a minute, so they were
  counted and not sent. A trace holds one supplier's signals: 755 to 1,059 tokens per stop here.
- The trace's text came out 1 to 11 tokens away from the counts written before the run (781, 543, 782, 555 and 478,
  against 778, 548, 793, 556 and 479), because the simulator draws its memory ids anew in every run. The records' counts
  were the same to the token.

**What it means.** To explain a decision, the trace is the smallest of the three inputs: all records cost 2.53 times its
input tokens, and that gap grows with the company, while a trace does not: 30 days of a 60-supplier company already
exceed what the free key carries in a minute. Against records already joined by supplier, which is the joining the trace
does, the saving is 1.39 times in input tokens and nothing in dollars, because the model writes more about a trace. The
demo's companies are small (six suppliers at Hallberg, two at Weller; at most 47 records up to a stop), and the
decisions are the offline simulator's.

## Tokens on real Meko: the five traces, read back from Meko Cloud (run on 2026-12-23, 23:01-23:06 CET)
Pre-registered in `docs/HYPOTHESES.md` (H115-H118 and E33, committed at 22:52 and pushed at 23:00, before the first
write). `scripts/token_table_meko.py` ran once, from the clone that holds the keys, on Meko Cloud's second account; the
first account was not used. In `sl-probe-e_shared`, a datapack the demo does not read, it opened one conversation per
company and wrote again, in order, the 40 memories the demo's run conversations held (25 at Hallberg, 15 at Weller). At
each of the five stops it made the agent's own search once (`memory_search`, limit 50, the conversation as `run_id`).
The demo's code filtered each reply and wrote the trace with Meko's memory ids, and gpt-oss-120b on Groq explained each
trace once. Five memory searches and five Groq requests, all answered; nothing was tried again. Every request and
answer: `docs/TOKENS.md`; the raw numbers: `data/tokens/meko_cloud.json`; Meko's replies, on tape:
`recordings/tokens/real-meko-2026-12-23-tokens.json`, which `tests/test_tokens_meko.py` replays.

| Stop | Meko held / returned | Signals kept (simulator) | Trace from Meko, billed | Simulator's trace at 02:37 | The supplier's records | All records |
|---|---|---|---|---|---|---|
| Hallberg, Tue 17 Nov 16:40: bank change blocked | 12 / 12 | 11 (11) | 1,058 | 1,058 | 1,331 | 2,130 |
| Hallberg, Tue 24 Nov 09:05: frozen by an approved pattern | 21 / 21 | 7 (7) | 828 | 820 | 1,217 | 3,338 |
| Hallberg, Tue 24 Nov 15:20: bank change blocked | 25 / 25 | 11 (11) | 1,071 | 1,059 | 1,346 | 3,467 |
| Weller, Mon 30 Nov 13:20: frozen by an approved pattern | 8 / 8 | 7 (7) | 835 | 832 | 1,055 | 1,115 |
| Weller, Tue 1 Dec 15:40: bank change blocked | 15 / 15 | 5 (5) | 761 | 755 | 1,339 | 1,399 |
| **All five** | 81 / 81 | 41 (41) | **4,553** | 4,524 | 6,288 (1.38×) | 11,449 (2.51×) |

- **H115 holds:** at each stop Meko returned every memory the run's conversation held, and no other.
- **H116 holds:** at each stop the demo's filter on Meko's reply kept the simulator's signals, alike in type, supplier,
  time, agent, detail and evidence.
- **H117 holds:** each trace from Meko was billed within 3 % of the simulator's at 02:37; the widest gap was 12 tokens
  (1.1 %), at Hallberg's stop of Tue 24 Nov at 15:20.
- **H118 holds:** at each stop the trace from Meko was billed fewer tokens than the supplier's records; summed, the
  supplier's records are 1.38 times the traces and all records 2.51 times (the bounds were 1.25 and 2).

**E33 (exploratory).**
- Each search took 621 to 882 ms and returned 573 to 1,697 tokens of text, 5,633 in all: the run's memories of every
  supplier, of which the agent kept the supplier's own. The five traces held 3,168 tokens of text.
- A trace from Meko has the same lines as the simulator's: only the memory ids differ, and signals of the same minute
  keep the order of the search's results, which is not the same on Meko. Groq billed 277 tokens on top of each trace's
  text, as at 02:37, so the gaps in the table are those ids: they tokenize differently in every run (this run's
  simulator wrote 783, 566, 802, 560 and 486 tokens of text, Meko's traces 781, 551, 794, 558 and 484).
- Groq: 2,945 output tokens, reasoning included (2,940 for the simulator's traces at 02:37); 0.7 to 1.3 seconds an
  answer; all 20 sentences passed the code's checks; $0.0036 at list price, on the free key.
- Meko's own metrics (`GET /datapacks/{id}/metrics`), read before and after the run: in `sl-probe-e_shared` the
  memories went from 303 to 343 and Meko's daily activity counted 5 more memory searches, on 23 Dec; its context
  searches stayed at 3, and no other datapack changed. The 40 writes added no search. In all the second account's
  datapacks, the shared one included, the searches Meko shows went from 918 to 923: 77 left of 1,000 if every kind
  counts, more than the 50 kept for January.
- Meko's estimate of the tokens its context searches saved: 75 % to 90 % of its baseline in the four datapacks where
  the demo and the rounds searched (90 % in `meko_default_datapack`, over the 191 context searches of rounds 20, 22 and
  27), and 0 % in the three of the probe of 5 Dec. It is a formula, not a count: `docs/TOKENS.md`, «Meko's own
  numbers».

**What it means.** The token table now stands on Meko Cloud: the traces written from Meko's own answers are the
simulator's but for their ids, and Groq billed them 4,553 tokens against 4,524, so the order of H112-H114 holds on
real Meko. The measure covers the five searches behind the stops, not the rest of the demo's work on Meko (the writes,
the other searches, the decisions): the demo's live runs do that. The demo's companies are still small.

## The silos on real Meko: the demo story's siloed lane, and Weller on its own, on Meko Cloud (run on 2026-12-27, 17:58-17:59 CET)
Pre-registered in `docs/HYPOTHESES.md` (H123-H125 and E35, committed on 26 Dec at 17:26; H126-H127 and E36, at 17:53),
before any write or search on Meko. `python scripts/record_run.py --silos --weller-alone --real --brake 26` ran once,
from the clone that holds the keys, on Meko Cloud's first account. Meko's lane and week 3's consortium replayed the run
of 10 Dec (`recordings/real-meko-2026-12-10-0df69c53.json`) call by call, with no call to Meko or to the model, and the
agents in silos and Weller on its own ran on real Meko next to it: each agent in a conversation of its own, which its
searches pass to Meko as `run_id`, in four datapacks the demo's Meko lane does not read. The run listed the account's
datapacks first, created none and wrote to three (`sentinel-smoke`, `weller-patterns` and `sl-probe-a_case`). The tape,
`recordings/silos/real-meko-silos-alone-2026-12-27-0df69c53.json`, holds 360 calls: the run of 10 Dec's 235, unchanged
and in order, and 125 new ones, 117 of them calls to Meko (the other 8 found their datapacks in the account's listing).
24 searches of the 26 the brake allowed: 19 by the silos and 5 by Weller on its own (3 memory and 2 context searches);
nothing was tried again. The portal's count (Settings › Usage) was not read before the run, as the registration asked:
the run went on our own count, about 76 searches left on 23 Dec (above, the third world on Meko Cloud), which leaves
about 52, 50 of them kept for January, if that count holds. Since 27 Dec the demo opens on this tape.

- **H123 holds:** each of the silos' 19 memory searches returned only memories of the conversation it passed as
  `run_id`, all written in this run by the agent that keeps that conversation (the searching agent itself or, for the
  auditor, the agent whose memory it read); none by another agent or another run.
- **H124 holds:** the siloed lane's 11 decisions (time, agent, supplier, action, risk and signal types) are the
  simulator's: Nordwind's bank change applied on Tue 17 Nov at 16:40 and €48,300 paid on Thu 19 Nov; Bergmann's applied
  on Tue 24 Nov at 15:20 and €31,750 paid on Thu 26 Nov, with €5,200 more to Nordwind's new account. The thieves get
  €85,250 from the silos in weeks 1-2, the demo's figure.
- **H125 holds:** Meko's lane and week 3's consortium keep every call and decision of the run of 10 Dec, and the new
  tape replays to the end with no key: 360 of 360 calls (`tests/test_silos_meko.py`).
- **H126 holds:** Weller on its own blocks Brenner Stahlbau's bank change (V101) on Tue 1 Dec at 15:40, at risk 18 with
  the same nine signal types, and makes no other decision, as on the simulator.
- **H127 holds:** each of its 3 memory searches returned only memories of its run's conversation.

**E35 (exploratory).** The 24 searches took 572 to 1,909 ms, with a median of 780; the 117 calls to Meko, a median of
350 ms. Each memory search returned every memory its conversation held in that datapack, no more and no fewer: 1 to 7
for the silos, 11, 12 and 12 for Weller on its own. The portal's count was not read, before or after. Weller on its
own's 12 reads of approved patterns in `sl-probe-a_case` (`collective`, not searches) each returned the 7 patterns a
person approved there in the third world on Meko Cloud (seed 511, 23 Dec, above); none matched its story (no
`pattern.match` among the nine signal types of H126), as on the simulator, where that datapack is empty.

**E36 (exploratory).** Weller on its own's recall by meaning (the German email, a `context_search` in
`weller-patterns`, which has no run filter): Meko's two nearest were the two emails it had judged legitimate before
the story (0.60 and 0.51), then three decisions the silos had written in the same datapack a minute earlier (0.42 to
0.40), which are not judged emails and which the recall leaves out (`Memory.like_confirmed`); the simulator found the
same two emails first, in the other order (0.046 and 0.045). The vendor master's question about earlier cases (a
`context_search` in `sl-probe-a_case`) found nothing, on Meko and on the simulator.

**What it shows, and what it does not.** The demo's silos no longer stand on the simulator: on Meko Cloud, with each
agent's memory kept apart by Meko's own run filter, they make the simulator's decisions and lose the same €85,250, and
Weller on its own blocks the same bank change. It is one recorded run of one story; it compares agents in silos with
the same agents sharing memory in Meko, not Meko with a shared table, which round 4 measures.

## Steps before the theft, every round (added 2026-12-05)

The theme asks how many steps before the theft each attack is stopped; the rounds above reported hours. The measure was
defined before the reruns (`a47a002`): for an attack stopped before money moved, the steps are the attacker's own
planted events still to come after the first protective action, up to the payment run the attack aims at, plus that
payment; an attack held only at the payment run scores 0. Rounds 1-5 and 8 were rerun from their seeds on 2026-12-05
(11:22-11:36 CET) to add it. Every decision and every number reported above came out the same, with two exceptions:
the retrieval tokens per decision of rounds 1 and 2 (E1) are now 1-2 higher (about 0.1 %), from a later change to the
memories' text and not from this one (seed 101 gives the same count with and without the steps code); and one rounding
slip in the text (correction 5).

| Round | Mean steps before the theft, over the attacks each lane stopped before money moved |
|---|---|
| 1 (20 periods) | siloed 1.67 · shared 1.51 · learning v1 1.94 |
| 2 (20 periods) | siloed 1.71 · shared 1.58 · learning v1 2.13 · learning v2 2.12 |
| 3 (periods 2-4) | siloed 1.67 · shared 1.48 · learning v1 3.00 · learning v2 2.85 |
| 4 (periods 2-4) | silos, no best practices 1.63 · silos with best practices 1.34 · shared table 1.51 · **Meko 2.88** |
| 5 (companies 2-3; reuse 0 / 1) | alone 1.91 / 1.96 · blacklist 1.91 / 2.33 · consortium 2.66 / 3.24 |
| 8 (companies 2-3) | alone 1.96 · consortium 3.24 · poisoned 2.33 · signed 3.24 |
| 9 (periods 2-4, real book) | silos, no best practices 1.58 · silos with best practices 1.31 · shared table 1.47 · **Meko 2.76** |
| 10 (periods 2-4, real book and real logins; as built / with the memory of countries) | silos as in round 9 · shared table 1.39 / 1.45 · **Meko 2.34 / 2.54** |
| 11 (periods 2-4, round 10's world; static crew / crew that learns, mean of 3) | silos with best practices 1.39 / 1.18 · shared table 1.53 / 1.25 · **Meko 2.71 / 2.62** · Meko with the red team 2.72 / 2.61 |

Each mean is over the attacks that lane stopped, so a lane that stops few attacks, mostly those with early signs, is
averaged over an easier set: silos look earlier than the shared table only because they stop half as many. Compared
on the same attacks, Meko acts 1.37 steps earlier than the shared table in round 4 (the 239 attacks both stop in
periods 2-4), 1.29 in round 9 and 1.55 in round 17 (round 11's learning crew, the 2,158 attempts both stop in
periods 2-4). The shared table stops most attacks when only the payment is left (one step);
Meko's approved patterns stop about two thirds of them three steps or more before the theft.

## What this means for the product
- **What Meko adds over a table is recall by meaning across languages** (rounds 6, 7 and 20, on real Meko): 16 cases confirmed in English, each rewritten once by another model (gpt-oss-120b) in seven languages, are recognised from the originals, 56 of 56 rewrites of the scams [93.6-100 %] with no false alarm, against 41 with 9 false alarms for keyword search as pre-registered (52 with 13 once one-letter words are dropped); an exact table of accounts, phones and names finds none. Within one language a full-text table does as well as Meko.
- **Between companies, the network acts earlier** (round 5): with a consortium, 41-61 of 160 attacks in the next companies are stopped before the attacker even asks for a bank change, against 27 for companies alone (89-122 against 36 counting the stops at the attacker's own email), with no more friction.
- **A stolen Meko key could switch the network off; signatures switch it back on** (round 8): forged revocations cut the consortium's early stops from 61 to 34 of 160 and lost €55,661; with every record signed by the member it names, nothing changed (61, €0) and none of 373 forged records was acted on.
- **On a real payer's supplier book the result holds** (round 9): with 60 of the City of Madrid's suppliers per period, their real amounts and rhythm, Meko stops 319 of 320 invented attacks and lets through 0.064 % of the money silos would lose, at 4.33 frictions per period.
- **Meko stops attacks more steps before the theft** (every round, measured since 5 Dec): 2.8-2.9 steps before it in rounds 4 and 9, against about 1.5 for a shared table, which mostly stops an attack when only the payment is left.
- **Against best practices, the honest claim is narrower** (round 4): VoP and policy callbacks close most of the gap on their own; sharing still stops the rest (319 of 320 against 305) and cuts losses from €710,176 to €12,535 over 40 periods, at about 4 frictions per period; Meko matches a shared table on attacks and acts earlier (1.37 steps on average; in hours, a median of 5 and a mean of 56).
- **Shared memory is the result to show.** In two independent sets of 20 periods it stops about twice as many attacks
  as siloed agents (156-158 against 81-82) and cuts the money lost from €2.27M to €0.13M (round 1) and from €3.17M to
  €7,274 (round 2), at a cost of about one false hold, four step-up calls and four or five bank-change calls per six
  weeks with 60 vendors.
- **Learning from people works where it was aimed** (wrong freezes cut by more than half, about 6 hours earlier), and
  after the scoring fixes it nearly pays for itself (6.15 against 5.60 frictions), but not quite in six weeks.
- **With experience it does** (round 3): after three periods its wrong freezes are down to 0.6, its cost is within 0.2
  frictions of shared memory alone, and it acts 41-51 hours earlier. Learning only from attacks (v1) acts as early but
  keeps freezing legitimate vendors, so it never gets there.
- The attacker that gets money out is the careful one in the vendor's real mailbox. No signal in this design catches it
  before the first payment; Verification of Payee at the bank, or reading the email's content more closely, would be
  the next things to try.
- **Remember where each supplier logs in from** (round 10, on 87 real account takeovers): 57 % of them come on a device the account already used, so a device check alone sees 43 %. A per-supplier memory of login countries sees 83 % at the cost of 0.2 % of legitimate logins, and gives back about half of the steps that real logins take from Meko. The remaining 17 % look like the supplier and are caught later, at the bank change.
- **The crew in the supplier's own mailbox is still the hard case** (16 Dec, on real Meko): its German email, with no
  portal step, read slightly closer to an honest bank change than to the confirmed scam, so recall by meaning did not
  flag it. What held the money was the call-back: the investigator saw that the clerk had confirmed by replying to the
  email instead of calling the number on file.
- **Against a crew that has read the code, what holds is the call-back** (round 17): with the supplier's own company
  papers, its own device and a call in its cloned voice, nothing the crew shows reaches a threshold. It got 24 of 960
  attempts paid by the shared table and by Meko alike, every one where the clerk skipped the call-back; the call-backs
  made as the policy says, to the number on file 60 days earlier, were all denied. A rule that reads the support
  line's log of a call announcing a bank change is the next thing to try.

## Corrections
Every number above was recomputed after each fix by re-running the same seeds (the runs are deterministic). Weights,
thresholds and the world generator were not changed by any correction.

1. **2026-11-08, ~23:31: partial losses.** In seed 207 a `careful_mailbox` attack was paid once (€7,274) and caught at
   the second invoice of the same payment run. The code counted it as stopped; the pre-registered definition says an
   attack is stopped only if no payment reaches the attacker. It now counts as `contained`. Round 1 had no such case;
   in round 2 the memory modes went from 159 to 158 stopped.
2. **2026-11-09, ~00:30: found by an independent review of the code.**
   - *A loss discovered 10 days later did not restore the real account*, so later invoices kept going to the attacker.
     Siloed losses were overstated: round 1 €2,811,527 → €2,265,294, round 2 €4,304,980 → €3,172,734. The memory modes
     were not affected. This also lowers round 1's ratio of money lost from "about 22 times" to about 17 times.
   - *Holds on a vendor whose attack had already started were counted as false positives*, including holds on the
     attacker's own fake invoice, and learning v2 then wrote some of them up as "legitimate look-alikes". Now an
     attacker invoice held is a true positive, other holds on an already-caught vendor are counted apart, and the
     auditor only uses the signals of the current case. False-positive holds, old → new: round 1 shared 1.45 → 1.30,
     learning 2.40 → 1.35; round 2 shared 1.15 → 1.00, learning 2.40 → 1.35, learning2 2.15 → 1.10. H6 now fails by
     0.05 (6.15 against 6.10) instead of 0.9 (7.15 against 6.25); H2, H4, H7 and H8 keep their verdicts.
3. **2026-11-08, evening: simulator aligned with real Meko** (promoted memories leave `memory_search` and are read with
   `memory_get_all(promoted=True)`, `docs/MEKO_SMOKE.md`). Same decisions; learning's retrieval tokens went from 1,705
   to about 1,720 because reading the whole collective memory costs more.
4. **2026-11-09, 05:26: round 3's write-up, after an independent review.** The review re-ran rounds 2 and 3 and found
   every number in the round 3 table correct, and H9-H11 evaluated as registered. Two claims were wrong and are
   corrected above:
   - "The 20-memory window did not show in the numbers yet" held for v2 only. It does change v1's wrong freezes in
     periods 3 and 4.
   - "v1 never improves" was too broad: v1 acts earlier too (by 50-52 hours, more than v2). What it never does is stop
     freezing legitimate vendors.
   - "About two days earlier" became "41-51 hours".
   - The pre-registration's seed formula ("chain *k* (1-10) uses seeds 3*k*1-3*k*4") does not give the seeds it lists.
     The listed seeds, 301-304 to 391-394, are the ones that ran; `docs/HYPOTHESES.md` says so in a note.
5. **2026-12-05, 11:37: a rounding slip, found when round 4 was rerun to add the steps.** The money silos with best
   practices sent to attackers in round 4 was written €710,177; the run's total is €710,176.19, in the original run
   file and in the rerun. Fixed here and in the README. Nothing else changed.
6. **2026-12-13, 22:33: round 13's write-up, corrected about 15 minutes after it was published.** The version
   pushed at about 22:19 called the 20-memory window a bug in our client, said the simulator gave the agents every approved
   memory, and showed the run without the window as round 13's result. The simulator reads the newest 20 as well
   (round 3), so the run with the window is the like-for-like one, the one the registered code made; the section now
   shows it, and the run without the window as a check. The client reads the newest 20 again by default.

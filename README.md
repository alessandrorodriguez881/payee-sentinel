# Payee Sentinel

**A thief takes over one of your suppliers' accounts and asks you to pay its next invoice into a new bank account.
Payee Sentinel stops that payment before the money leaves.** Each system of an accounts-payable team sees one clue (the
supplier portal, the inbox, the support line, the vendor master, the payment run); the agents share what each of them
sees through [Meko](https://mekodata.ai). Built for ContextCon: Remember Everything, theme 03 "Remember the Attacker"
(account takeover), from the side of the company that pays.

**What Meko adds: it recognises a confirmed scam told again in other words.** Eight invented scams standing for
ones an analyst confirmed, each rewritten by another model in seven languages: real Meko recognised 56 of 56, with no false alarm on 56 rewrites of
honest changes, where keyword search found 41 to 52, with 9 to 13 false alarms, and an exact table none (round 20). A
small test: Meko searched only those 16 cases, and a plain vector table came close (54, with 1 false alarm). Against a
crew that keeps retelling known scams, a shared table let €370,107 through in 75 periods and Meko €0, at the same
friction (round 16, on our simulator with real Meko's verdicts; a vector table €0 too).

**The idea: remember the attacker, not the words.** What one agent caught and a person confirmed, the other agents and
companies act on, with a trace back to the approval behind it. In the demo, a pattern a person approved matches the same
types of signal at the next supplier, and Meko also finds that its German email reads like the confirmed Nordwind scam
(similarity 0.69); in a larger test on real Meko, 56 of 56 (round 20).

**Why Meko:** one place for what would otherwise sit in separate stores: each agent's signals, the patterns a person
approved, every decision's trace, the payment ledger (Postgres inside a datapack, one of Meko's memory stores; the
public demo, with no key, runs the same schema on SQLite) and a datapack two companies share.

**It runs for real on Meko Cloud.** Three of the measurement's forty six-week periods ran on Meko Cloud, on two Meko
accounts (both the author's), and each gave our simulator's result attack by attack: 24 of 24 attacks stopped before the
payment run, €0 lost, 4 or 5 false positives, and 6 to 8 attack patterns learned from what a person approved (round 13;
an earlier run of the first period, on 16 Dec, learned none).

**Try it:** <https://payee-sentinel.streamlit.app>, no sign-in and no key (if it sleeps, press **Yes, get this app back
up!** and wait about a minute): a story in three weeks, recorded on real Meko, where the agents sharing memory in Meko
pay the thieves €0 and the same agents in silos, run on our simulator, pay €85,250 · **The slides:**
[docs/Payee_Sentinel_presentation.pdf](docs/Payee_Sentinel_presentation.pdf)

<a id="the-limits"></a>

> [!NOTE]
> **The limits.**
> - The attacks are invented, and most rounds ran on our simulator, which ranks memories by shared words, not meaning.
> - In the three worlds on Meko Cloud, our simulator's silos and shared table, with the same name checks and call-backs, also stop all 24; over the forty worlds on our simulator, silos stop 305 of 320, and a table, like Meko, 319 (round 4).
> - The cost: 4.2 false positives per six-week period of about 160 payments (3.8 for a table, 0 in silos).
>
> Each number with its round: [the scoreboard, row by row](#the-scoreboard-row-by-row) · every number in one table:
> [docs/DETAILS.md](docs/DETAILS.md#key-numbers).

![A 43-second tour of the public demo: weeks 1-3 and what Meko recorded](docs/media/demo_tour.gif)

## What the demo shows
**One story.** A thief takes over a supplier's account a piece at a time, and each clue lands in a different system:
the supplier portal, the inbox and the vendor master. The demo follows the crew for three weeks:
- **Week 1:** agents in silos pay the thief. With Meko, the vendor-master agent finds the portal's signals and blocks
  the bank change.
- **Week 2:** the crew tries the next supplier and now writes in German; the pattern a person approved after week 1
  freezes that supplier.
- **Week 3:** the crew moves to another company of a consortium, which freezes the supplier 21 hours before the thief
  asks for new bank details, with what the first company confirmed.

It replays, call by call, a run recorded on real Meko on 10 Dec 2026. In week 1, Nordwind Logistik's account is taken
over in pieces, and each piece reaches a different system:
- **Monday, the supplier portal:** sign-ins from a new device abroad, a password reset, a new contact email and phone.
- **Tuesday, the inbox and the vendor master:** an email asks to pay a new bank account before Friday. The clerk
  calls the number on file to confirm, and since Monday that number is the thief's.
- **Thursday, the payment run:** the money leaves. Each step looked routine to the one system that saw it.

In weeks 1 and 2, agents in silos send **€85,250** to the thieves; the same agents sharing memory in Meko send **€0**.
Here neither team checks the payee's name with the bank, the clerk calls today's number on file, not the one from 60
days earlier that payment policies ask for, and the siloed vendor master keeps no change log (with one, silos would
block week 1 too: round 24, which did not run week 2, under «Honest notes»); with the first two, silos stop 305 of
320 attacks and sharing 319 (round 4, at the top). In week 3 the crew tries Weller Maschinenbau, a second company of a
consortium, on a second, real Meko account.
Alone, Weller stops the attack only once the thief asks for new bank details; in the consortium, with what the first
company confirmed, it freezes that supplier **21 hours before** and recognises the thief's bank account from a
signed fingerprint, while the account itself never leaves the company that confirmed it.

**A second recording, with an investigator:** pick «Replay with the investigator (14 Dec)» in the sidebar. In week 2 an
investigator model reads a doubtful payment, and the payment's decision trace keeps its verdict, the memories it read in
Meko and the ledger's SQL ([More in the demo](#more-in-the-demo)).

**The same run in Meko's own portal** (screenshots of 16 Dec, from the account it was recorded on): week 1's block is a
decision trace with the vendor-master agent's reasoning and plan (the decision `bd17ce0b` the demo and the MCP tool
cite; the portal labels it with its conversation's id), and the consortium's datapack holds what its members promoted,
in a collective memory every member reads.

<img src="docs/media/meko_portal_trace.png" width="49%" alt="Meko's portal: the vendor-master agent's decision of 10 Dec to block Nordwind Logistik's bank change, kept as a decision trace with its reasoning (risk 19 from 10 signal types) and its three planned steps"> <img src="docs/media/meko_portal_consortium.png" width="49%" alt="Meko's portal: the consortium datapack, attacker infrastructure the member companies confirmed, with 82 memories in its collective memory">

## How it decides
**A fixed rule decides; the AI reads, explains and can ask a person to look.** Each agent writes what looks risky to
Meko, and Meko recognises a case it has seen, even when it is told again in another language (round 20, under «Four
numbers»). A fixed score, published in [`payee_sentinel/agents.py`](payee_sentinel/agents.py), then holds the payment,
asks for a call-back to the phone the supplier had on file 60 days earlier, or lets it go. A model may ask a person to
look at a doubtful payment, but it cannot release one, and it never sees a key. A person approves what becomes shared
memory, and every decision is kept in Meko with its reasons.

## Ask it from an assistant or an ERP (MCP)
Before new bank details are applied, an assistant, or an ERP through any MCP client, can ask the agents.
`check_bank_change`, an MCP
tool, answers **block**, **hold** the payment for a person, **call back first** or **apply**, with the risk, each
signal behind it and the id of each Meko memory it read. It runs the agents' own code (`VendorMasterAgent`,
`PaymentAgent`) on a read-only view of their memory, so it writes nothing, and the assistant explains the answer but
cannot change it. With no key it reads what real Meko returned in the run the demo replays (10 Dec). Asked about
Nordwind's new account as of Tuesday 17 November 16:40, after the call-back to the number the thief had put on file,
it answers **block**, risk 19, from the same 11 memories as the demo's decision trace `bd17ce0b`; agents in silos
answer **apply**, risk 2. With `MEKO_API_KEY` in `.env` it asks real Meko, about one run if `PAYEE_SENTINEL_RUN`
names a run recorded since 12 Dec: on 18 Dec, about the run of 14 Dec, it answered **block**, risk 19, from 11
memories. About the run of 10 Dec it first answered **apply**: that run was recorded before each run got a
conversation of its own, so it cannot be searched alone; later runs' copies filled the results, and the tool now
refuses such a run
([why](docs/RESULTS.md#the-mcp-tools-check-on-real-meko-one-run-at-a-time-run-on-2026-12-18-2223-2229-cet)).

In Claude Desktop (Settings › Developer › Edit Config), with the Python that has `requirements.txt` installed:
```json
{"mcpServers": {"payee-sentinel": {"command": "/path/to/python", "args": ["-m", "payee_sentinel.mcp_server"],
                                   "env": {"PYTHONPATH": "/path/to/payee-sentinel"}}}}
```
Then ask, for instance: *"It is Tuesday 17 November 2026, 16:40. Nordwind Logistik wants its invoices paid to LT32
0000 0815 9083 0166, and confirmed it when we called +49 152 28817386, the number on file. Do I apply it? And if our
agents did not share memory?"* In Claude Code: `claude mcp add payee-sentinel -- python -m payee_sentinel.mcp_server`,
from this folder. Any MCP client works: the server speaks JSON-RPC over stdio with nothing beyond the standard library
([`payee_sentinel/mcp_server.py`](payee_sentinel/mcp_server.py)). Without one, `python scripts/ask_mcp.py` starts
the server as a client would and asks it this through the protocol: block, and in silos, apply. With no MCP at all:
`python -m payee_sentinel.bank_check Nordwind LT320000081590830166 --as-of 2026-11-17T16:40`.

## The scoreboard, row by row
| What theme 03 asks for | Each agent in its own system | A shared table | Shared memory in Meko |
|---|---|---|---|
| Attacks stopped before the theft | 305 of 320 | 319 of 320 | **319 of 320** |
| Money that reached the thieves | €710,176 | €12,535 | **€12,535** |
| False positives per six-week period of about 160 payments: honest payments held, changes blocked, suppliers frozen | **0** | 3.8 | 4.2 |
| Steps before the theft, on average | 1.34 | 1.51 | **2.88** |
| A known scam rewritten by another model in seven languages (16 cases: 8 scams and 8 legitimate changes): recognised, of 56 | — | keyword search 41-52 (9-13 false alarms), an exact table none | **56** [93.6-100 %; by scam, 63.1-100 %], no false alarm |
| Money let through in 75 periods by a crew that keeps telling scams again | — | €370,107 | **€0** |

**What Meko adds over a shared table:** it recognises a scam retold by meaning (56 of 56; a vector table finds 54, with
1 false alarm), in the same service that holds every agent's signals, approvals and traces. It also acts earlier, from
what a person approved: 2.88 steps before the theft on average, against 1.51 (in hours: a median of 5, a mean of 56),
until the table also learns what a person approves; then the table acts as early (round 19). The cost: 4.2 false
positives per six-week period, against 3.8 for a table and 0 in silos.

**Tokens, as Meko estimates them:** in the run recorded on 10 Dec, the agents' 7 context searches got back 12,800 of
the 61,000 tokens Meko estimated, 79 % fewer (`token_savings`, the round figures Meko returns with each answer;
[docs/TOKENS.md](docs/TOKENS.md)).

**Tokens a model reads, billed by Groq:** explaining the demo's five stops, gpt-oss-120b read **4,524 tokens** from the
decisions' traces, the form the demo gives a model with Meko, against 6,288 from each supplier's raw records and 11,449
from all records; it wrote more about the traces, so in dollars the traces cost as much as the supplier's records.
Those traces came from our offline simulator, so on 23 Dec the five stops ran again on Meko Cloud, as pre-registered
(H115-H118): each memory search gave back every memory of its run, 81 in all, the agent kept the same 41 signals, and
Groq billed **4,553 tokens** for the traces from Meko. With 60 suppliers, as in the measured worlds, 30 days of a
company's records are 51,077 tokens of text, more than the free key carries in a minute
([docs/TOKENS.md](docs/TOKENS.md)).

**Notes.** Rows 1-4 (round 4) and 6 (round 16) ran on our offline simulator of Meko, row 5 (round 20) on real Meko;
three periods also ran on Meko Cloud and gave the simulator's result attack by attack, 8 of 8 stopped early in each
(the first on its second run; the second starting from what the first learned; the third from another chain, on the
first account). A plain vector
table comes close on rows 5 and 6 and on round 7's emails (row 5: 54 of 56, with 1 false alarm). How each row was
measured is just below.

<details>
<summary><b>How each row was measured</b></summary>

Rows 1-4 are [round 4](docs/RESULTS.md#round-4-a-fair-comparison-best-practices-in-every-lane-run-on-2026-11-10-2051-2056-cet), on our offline simulator of Meko: 320 planted attacks in forty
invented six-week periods, with the same agents and the same best practices in every column (round 13 ran Meko's
column again on Meko local: the same 319). Three periods also ran on Meko Cloud, 8 of 8 attacks stopped early in
each, every one as on our simulator. The first: €0 lost, 4 false positives and 8 patterns learned, once one read
stopped relying on Meko's ranking to find a memory
written seconds before (the first run, on 16 Dec, learned none: [round 13 on Meko Cloud](docs/RESULTS.md#round-13-on-meko-cloud-again-the-same-period-on-a-second-account-run-on-2026-12-17-1231-1236-cet)).
The second ran there on 21 Dec, on a world Meko Cloud had not seen, starting from what the first one approved: €0
lost, 5 false positives, 6 patterns learned and 2.50 steps before the theft ([period 2](docs/RESULTS.md#round-13-on-meko-cloud-period-2-a-new-world-with-what-period-1-learned-run-on-2026-12-21-1208-1215-cet)).
The third ran on 23 Dec on the first account, the first period of another chain: €0 lost, 4 false positives, 7 patterns
learned and 2.50 steps before the theft; a cache in our client answered the 121 reads that repeated an earlier one
with nothing new written since, so Meko answered 165 ([a third world](docs/RESULTS.md#round-13-on-meko-cloud-a-third-world-the-first-period-of-the-second-chain-on-the-first-account-with-a-read-cache-run-on-2026-12-23-0046-0050-cet)).
False positives and [steps](docs/RESULTS.md#steps-before-the-theft-every-round-added-2026-12-05) count periods 2-4 of each chain. On the same 239
attacks the table and Meko both stop, Meko acts 1.37 steps earlier, because it learns the patterns a person approves;
a shared table that also learns them acts at the same step on 238 of these 239 attacks and one step earlier on the
other ([round 19](docs/RESULTS.md#round-19-a-shared-table-that-also-learns-run-on-2026-12-15-2304-2306-cet)). Row 5 is [round 20](docs/RESULTS.md#round-20-the-same-trick-in-seven-languages-on-the-second-account-run-on-2026-12-18-0533-0537-cet), on real Meko: 16 invented cases in English standing for ones an analyst confirmed (8 scams and 8 legitimate
changes), each rewritten once by
another model (gpt-oss-120b) in German, Spanish, French, Italian, Dutch, Polish and Portuguese, with keyword search as
pre-registered: it keeps one-letter words, so the Polish "z" and the "o" of Polish, Portuguese
and Spanish match the company form "Sp. z o.o." in one legitimate case (without them it finds 52, with 13 false
alarms). On round 7's
German and Spanish emails a plain vector table came close, with 30 and 1 false alarm (round 15). Row 6 is round 16, on the simulator with real Meko's verdicts, at the same friction (3.35 and 3.36 per
period). Decisions explained from their traces: nine, in [docs/TRACES.md](docs/TRACES.md).

</details>

<details>
<summary><b>More:</b> what a check at payment time cannot see, recall by meaning, and round 4's world</summary>

**What a check at payment time cannot see:** it looks at one payment. Here the call-back reaches the thief, who changed
the supplier's phone on Monday, and a careful thief opens the new account in the supplier's own name. What gives the
takeover away is the pattern across days (a sign-in from a new device abroad, new contact details, then new bank
details) and across suppliers and companies (an account, phone or device already in a confirmed case). The agents
keep that pattern in a shared memory in Meko.

**Recall by meaning:** Meko recognises a known scam told again in other words. On real Meko, 56 of 56
rewrites of known scams were recognised [93.6-100 %] (by scam, 8 of 8 [63.1-100 %]), with no false alarm on 56
rewrites of legitimate changes (keyword search 41 to 52, with 9 to 13 false alarms; an exact table none; round 20): 16 invented
cases in English standing for ones an analyst confirmed (8 scams and 8 legitimate changes), each
rewritten once by another model (gpt-oss-120b) in seven languages. Against a crew that keeps doing it, over 75 periods on the simulator with round 7's
verdicts, a shared table lets **€370,107** through and Meko **€0**, at the same friction (3.35 and 3.36 per period;
round 16). On round 7's emails, a plain vector table came within one email of Meko: 30 of 32 scams, with 1 false
alarm (round 15); in round 16 it also let nothing through. In the scoreboard, sharing stops 319 of 320 attacks
before the theft,
against 305 alone.

**Theme 03's scoreboard:** forty six-week periods, each an invented stream of about 1,400 events (1,334 to 1,490) on
five channels: the supplier portal (logins, password resets, contact changes), the inbox, the support line, the vendor
master and invoices. 320 planted attacks in all, in ten chains of four periods, with the same agents and the same best
practices in every column ([round 4](docs/RESULTS.md#round-4-a-fair-comparison-best-practices-in-every-lane-run-on-2026-11-10-2051-2056-cet),
on our offline simulator of Meko; round 13 ran it again on Meko local, with the same 319 stopped). False positives
and steps count periods 2-4 of each chain.

</details>

## Four numbers
| What was tested | Result | 95 % interval |
|---|---|---|
| Known scams sent again in seven languages, on real Meko (round 20) | 16 invented cases in English standing for ones an analyst confirmed (8 scams and 8 legitimate changes), each rewritten once by another model (gpt-oss-120b) in seven languages: Meko recognises **56 of 56** rewrites of the scams, with no false alarm on the 56 of legitimate changes; keyword search 41 to 52, with 9 to 13 false alarms; an exact table of accounts, phones and names, none | 93.6 % to 100 % |
| 320 attacks, with best practices in every team (round 4) | Meko stops **319** and lets €12,535 through; so does a shared table, later (in hours: a median of 5, a mean of 56) unless it also learns what a person approves (round 19); silos stop 305 and lose €710,176 | 98.3 % to 99.99 % |
| A consortium member's Meko key is stolen and used to forge records (round 8) | With every shared record signed, **0 of 373** forged records are acted on | 0 % to 1 % |
| A crew that learns from what stopped it (round 17) | Meko and a shared table let out the same money; on the 2,158 attempts in periods 2-4 that both stop before any money moves, Meko acts **1.55 steps** (25 hours) earlier than a table that does not learn (one that learns what a person approves was not run against this crew) | 1.46 to 1.65 steps |

Rows 2-4 ran on our offline simulator of Meko; round 13 ran round 4 again on Meko local, with the same 319 stopped.
Exact binomial intervals for the counts (round 20's 56 versions come from 8 scams: counted by scam, all 8
are recognised in every language, 63.1 % to 100 %), and a bootstrap over the round's ten chains for the steps. To check them, and
the scoreboard above, with no key: `python -m payee_sentinel.verify` runs rounds 4 and 8 again from scratch and reads
the rest from `data/` and `recordings/` (about two minutes; the CI runs it on every push). **What still gets through:** a
patient thief inside the supplier's real mailbox, and a crew holding a supplier's own company papers whenever the clerk
skips the call-back (rounds 4 and 17). Round 18 tests the fix for the second on the simulator: one rule, behind a
switch the demo leaves off, reads the support line's note of the call that announced the bank change, and the table
and Meko then let that crew out €0 instead of €2,957,884 per replicate, at 0.2 more frictions per period. All the
attacks are invented; round 9's supplier book (the City of Madrid's) is real, and round 10's logins are real, with values
the dataset's authors synthesized (`data/README.md`). Twenty-seven rounds, each with its hypotheses written
before the run and the ones that failed: [docs/RESULTS.md](docs/RESULTS.md); every number in one table:
[docs/DETAILS.md](docs/DETAILS.md#key-numbers).

## The attack bank, by family
Round 4's 320 attacks by how the thief gets in, and what each lane stopped before any money moved, on our offline
simulator of Meko. The name checks and call-backs are Verification of Payee and a call-back that follows the payment
policy 70 % of the time. The honest ones stopped by mistake count periods 2-4 of each chain: 30 periods and 4,752
payments ([`scripts/round4_families.py`](scripts/round4_families.py), `data/round4/families.json`).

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
| Honest bank changes blocked by mistake | 0 | 0 | 95 | 81 |
| Honest suppliers frozen by mistake | 0 | 0 | 0 | 28 |

Name checks and call-backs alone stop most families; what they miss is mostly the careful thief, whose account in
the supplier's own name passes the name check (43 of 52 stopped). Sharing stops every attack but one careful thief,
at a price in honest bank changes held for a call. Meko holds fewer honest payments and bank changes than a table,
but freezes 28 honest suppliers that a table does not, and it acts earlier (the scoreboard above); a table that
learns what a person approves does the same on all three (round 19).

## Why Meko, and not a shared table?
What Meko adds:
- **It recognises a known scam told again in other words.** On real Meko, 56 of 56 retellings of eight confirmed scams
  in seven languages, with no false alarm on the 56 retellings of honest changes, where keyword search finds 41 to 52,
  with 9 to 13 false alarms, and a plain vector table 54, with 1 (round 20). Against a careful crew that tells English
  scams we had confirmed again in German and Spanish, over 75 periods (round 16), a shared table lets **€370,107**
  through, keyword search €261,681, and Meko **€0**, replaying the verdicts real Meko gave on those emails in round 7,
  at the same friction for honest suppliers (payments held, changes blocked and suppliers frozen by mistake); a plain
  vector table also lets nothing through (on the same emails, round 15, it is one email from Meko each way), and Meko
  local as it ships, with an English embedding model, lets €222,441 through.
- **In the same service that holds every agent's signals, the approvals and the decision traces,** so each decision
  leads back to the memories it used ([docs/TRACES.md](docs/TRACES.md)).
- **Its self-learning loop.** Once a case is confirmed, the auditor reads Meko's search log, adds what was missing and
  asks Meko to replay the question: in the run recorded on 10 Dec, the one the demo replays, Nordwind's question went
  from low to high (best match 0.82) ([docs/MEKO_USAGE.md](docs/MEKO_USAGE.md)).
- **A datapack two companies share.** In week 3, another company of the consortium, on its own Meko account, reads
  what the first one confirmed there and freezes a supplier 21 hours before the thief asks for new bank details.

With name checks and call-backs in every team, a shared table stops as many attacks as Meko (319 of 320, round 4),
and, once it also learns the patterns a person approves, acts as early (round 19): [the limits](#the-limits).

## More in the demo
A second recording, of 14 Dec, sits next to the first in the sidebar: in week 2 an investigator model reads a doubtful
payment, and the payment's decision trace keeps its verdict, the memories it read in Meko and the SQL the ledger ran on
Postgres in Meko ([that trace in Meko's portal](docs/media/meko_portal_ledger_trace.png): read the ledger with 3 SQL
queries, then ask the investigator). The tab «What Meko recorded» counts Meko's calls and tokens and prices the run's model calls at
Groq's list price: **$0.0030** for the five of 10 Dec.

**With both best practices, against a careful thief (round 21).** The sidebar also replays a week of its own,
recorded once on 18 Dec (the team sharing memory on real Meko, the siloed team on our simulator, as everywhere in the
story), in which both teams check the payee's name with the bank and call back on the
number on file 60 days earlier. A thief writes from a supplier's own mailbox and asks to pay an account it opened in
the supplier's own name, and the clerk calls the number in the email instead. Agents in silos pay the thief
**€24,615**; sharing memory in Meko pays **€0**: the payments agent reads the five signals the other agents wrote and
holds the payment. It is one week and one attack, chosen before the run by a rule (round 4's most common way past
both practices, at its median loss), the clerk's lapse included, and it compares sharing with silos, not Meko with a
shared table, which holds the same payment. How often such a thief gets through is round 4's measure: 9 times in 52
in silos, once with sharing.

A third run, recorded on 15 Dec after the earlier runs' case files were deleted from the knowledge base, replayed at its end every weak question it had asked Meko: the two on the crew's accounts went from low (0.46) and mid (0.71) when asked to high (0.82), and the one on Van Dijk Elektro's real new account stayed mid (0.67); the series module reports both readings: from when each was asked, 2 of 3 went up (best match 0.61 → 0.77 on average), and by Meko's own comparison, which starts from the story's earlier replay of the first two, high → high (tab «What Meko recorded»; rules written before the run in [docs/HYPOTHESES.md](docs/HYPOTHESES.md), H64 and H65).

A person's approval of a payment is signed with the approver's own key over the exact supplier, IBAN and amount, plus
the currency, company, approver and time (`payee_sentinel/approvals.py`). At «Two weeks later», change Nordwind's IBAN
or amount after its approval and the signature no longer matches: the payment stays out of the bank file and goes
back to a person.

**Try to fool it.** A tab of its own offers two ways. First, retell a confirmed scam: pick one of round 20's retold
scams (eight known scams, each told again in seven languages) and a careful thief sends it from the supplier's own
mailbox, in round 16's lanes, each engine with the verdict it recorded for that email in round 20 (Meko's on real
Meko; Meko local, round 16's seventh lane, has none and stays out). Of the 56 retold scams, with the clerk skipping the
call-back, the three lanes without the confirmed cases stop none, keyword search's lane stops 41, the vector table's 54
and Meko's 56; with the call-back made, every lane stops all 56 ([`data/play/retold.json`](data/play/retold.json)).
Keyword search finds 41 to 52, with 9 to 13 false alarms, depending on its settings (as registered before the run,
this lane's: 41 with 9; without one-letter words: 52 with 13). Then, plan an attack of your own (how the thief gets
in, where the money goes, the trap for the call-back and the email) and say what the buyer's clerk does with the
call-back, which the scoreboard draws. It runs offline: the attempt takes the place of one attack in round 4's second
period and runs once, in a few seconds, on our simulator, with round 4's best practices, in silos and with shared
memory in Meko (the simulator's offline Meko: nothing here calls Meko). Each team shows what its agents noticed and
where it stops the attempt or pays. Of the 180 attacks the page can set up, both stop 160, only silos pay for 17, and
both pay for 3, each with an account in the supplier's own name and a clerk who skips the call-back
([`data/play/all.json`](data/play/all.json)). Three of the thief's choices are left out because they changed no
team's result in any of the 792 attacks they make: the pace, a call in the supplier's cloned voice and an email in the
supplier's language. What Meko adds over a shared table is recall by meaning, in the same service that holds the
agents' signals: the first part, where a plain vector table comes close (54 of 56, with 1 false alarm). In these
attacks a shared table and a table that learns (round 19), one click away under «Compare with a shared table», end as
Meko does, the shared table in 111 of the 180 with a different first action.

## Why it matters
- **$2.77 billion** in business email compromise losses reported to the FBI's Internet Crime Complaint Center in
  2024 ([FBI IC3, *2024 Internet Crime Report*](https://www.ic3.gov/AnnualReport/Reports/2024_IC3Report.pdf)).
- **45 %** of 521 finance professionals cited vendor-imposter fraud, up 11 points
  ([AFP, *2025 Payments Fraud and Control Survey*](https://www.financialprofessionals.org/about/learn-more/press-releases/Details/survey-79-percent-of-organizations-were-victims-of-attempted-or-actual-payments-fraud-activity-in-2024)).
- **£450.7 million** lost to authorised push payment fraud in the UK in 2024
  ([UK Finance, *Annual Fraud Report 2025*](https://www.ukfinance.org.uk/news-and-insight/press-release/fraud-report-2025-press-release)).

These figures cover more than vendor takeovers: they show the scale of the problem, not the share this project would
prevent. Two real cases of the pattern, from U.S. Department of Justice press releases:
[docs/DETAILS.md](docs/DETAILS.md#why-it-matters).

## Who would pay, and what it works next to
- **Who pays:** the company that pays the suppliers (its finance team), as it pays for the account-verification
  services below. Each company runs it on its own side, with its own Meko account; a consortium's datapack is hosted by one member and
  shared with the others. The [pilot](docs/PILOT.md) starts with an offline shadow run on three ERP exports, so a team
  sees what it would have held before it decides anything.
- **Next to Verification of Payee:** since 9 October 2025 banks in the euro area must offer it before a credit
  transfer, and it checks the payee's name against the IBAN
  ([PwC Legal, 2025](https://legal.pwc.de/en/news/articles/verification-of-payee-requirements-vop-under-the-eus-instant-payments-regulation-ipr)).
  A business that sends its transfers as a batch file of more than one, such as a payment run's bank file, may opt out of it
  ([Commerzbank](https://www.commerzbank.com/research-insights/magazine/payments/vop/)).
  An account opened in the supplier's own name passes it: of the 15 attacks that silos with Verification of Payee and
  policy call-backs still missed in round 4, 9 came this way ([round 4](docs/RESULTS.md#round-4-a-fair-comparison-best-practices-in-every-lane-run-on-2026-11-10-2051-2056-cet)).
- **Next to account-verification services:** [Trustpair](https://trustpair.com/products/account-validation/) verifies
  bank accounts against a network of over 1,000 financial institutions, from onboarding to payment;
  [Eftsure](https://www.wa.gov.au/organisation/department-of-communities/eftsure-supplier-verification) validates a
  supplier's business number and bank details before it is paid. Neither page describes the logins, emails and calls
  around a change request, which are what Payee Sentinel reads, from every system and from other companies. They ask
  whether the account is the supplier's; Payee Sentinel asks whether the request comes from the supplier. It would
  sit next to them, not in their place.

## Where each judging criterion is answered
| Criterion | Where to look |
|---|---|
| Use of Meko (30 %) | [How Meko is used](docs/DETAILS.md#how-meko-is-used): every part of the context, from conversations to decision traces, the self-learning loop, Postgres inside a datapack, and a datapack shared by two Meko accounts. Feature by feature, with the code: [docs/MEKO_USAGE.md](docs/MEKO_USAGE.md) **Check it:** the demo's run on real Meko is on tape, every Meko call with its answer (`recordings/real-meko-2026-12-10-0df69c53.json`); the demo and `python -m pytest -q` replay it with no key, and the tab «What Meko recorded» lists the calls. |
| Impact and usefulness (25 %) | [Why it matters](#why-it-matters), [who would pay, and what it works next to](#who-would-pay-and-what-it-works-next-to), and where the product sits: with the company that pays, before the payment run. A pilot in three stages, starting with an offline shadow run on three ERP exports: [docs/PILOT.md](docs/PILOT.md). Before a bank change is applied, an assistant, or an ERP through any MCP client, asks the agents' rule through an MCP tool ([check_bank_change](#ask-it-from-an-assistant-or-an-erp-mcp)). **Check it:** `python -m payee_sentinel.pilot data/pilot_example`, or the demo's tab «Try your own files» with your own ERP exports. |
| Technical execution (20 %) | Twenty-seven rounds in [docs/RESULTS.md](docs/RESULTS.md), hypotheses written before each run, failures included. The public demo replays real Meko; the tests run on every push (GitHub Actions), and so does `python -m payee_sentinel.verify`, which recomputes every headline number of this README. How the pieces fit: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) **Check it:** `python -m payee_sentinel.verify` recomputes every headline number in about two minutes, rounds 4 and 8 from scratch. |
| Innovation (15 %) | [What is different](docs/DETAILS.md#what-is-different) **Check it:** a crew that learns from what stopped it, then the one rule that closes its gap (rounds 11, 17 and 18, `data/round17/`, `data/round18/`); a stolen Meko key against signed shared records (round 8, rerun by `verify`). |
| Presentation (10 %) | The slides: [docs/Payee_Sentinel_presentation.pdf](docs/Payee_Sentinel_presentation.pdf). The live demo, a guided story in three weeks ([The demo](docs/DETAILS.md#the-demo)); nine walkthroughs of decisions and of Meko's self-learning loop, rebuilt from their traces, in [docs/TRACES.md](docs/TRACES.md) **Check it:** <https://payee-sentinel.streamlit.app>, no sign-in. |
| Best use of shared memory (special prize) | Agents act on what other agents learned ([who learned from whom](docs/TRACES.md#who-learned-from-whom)), and each such decision is a trace that leads back to the memories it used: the vendor-master agent blocks a bank change on the portal's and the inbox's signals ([walkthrough 3](docs/TRACES.md#3-with-meko-the-same-agent-with-the-same-rule-blocks-the-change)); a pattern a person approved after week 1 freezes the next supplier at the thief's first email ([walkthrough 5](docs/TRACES.md#5-week-2-an-approved-pattern-freezes-bergmann-as-soon-as-the-bank-change-email-arrives-two-minutes-before-the-change-request-reaches-the-vendor-master)); and another company of the consortium, on its own Meko account, freezes a supplier from what the first one confirmed, 21 hours before the thief asks ([walkthrough 8](docs/TRACES.md#8-week-3-at-another-company-of-the-consortium-a-pattern-approved-at-hallberg-freezes-a-vendor-before-the-attacker-asks-for-new-bank-details)) **Check it:** the traces of walkthroughs 3, 5 and 8 (`bd17ce0b`, `fdd1ed02`, `8d7f57b1`) are in the recording the demo replays. |

## Run it
Python 3.12 (the versions in `requirements.txt` are the ones the tests ran on). No API key is needed: without one,
the demo replays the run recorded on real Meko and the measurement runs on the offline simulator.
```bash
python -m venv venv                                   # a virtual environment inside the clone (the tests skip it)
source venv/bin/activate                              # on Windows: venv\Scripts\activate
pip install -r requirements.txt
python -m pytest -q
python -m payee_sentinel.verify                       # every headline number of this README, recomputed (about two minutes)
streamlit run app.py                                  # the demo: siloed agents vs Meko, then a consortium
python -m payee_sentinel.evaluate --seeds 1-5         # a quick check on five invented periods, not the scoreboard
python -m payee_sentinel.pilot data/pilot_example     # the pilot's shadow run on three example ERP exports
python -m payee_sentinel.mcp_server                   # check_bank_change for an assistant or an ERP (MCP, stdio)
python scripts/ask_mcp.py                             # an MCP client asking it: block; in silos, apply
```
`evaluate --seeds 1-5` runs rounds 1-2's lanes, without best practices, on five invented periods: in silos, 22 of their
40 attacks are stopped. It is a quick check, not the scoreboard: the scoreboard's 320 attacks are round 4's forty
periods, with best practices in every team, and `verify` recomputes them.

How the public demo is deployed, and what must never go into its secrets: `docs/DEPLOY.md`.

## Honest notes
- The simulator is our offline stand-in for Meko: it ranks memories by shared words and exact entities, where real
  Meko adds semantic search. Round 13 ran Meko's side of rounds 4 and 9 on real Meko's engine (Meko local): the same
  attacks stopped and the same money lost, at almost the same friction.
- Hypotheses that failed, among others: round 1's learning loop did not beat plain shared memory; in English, keyword
  search does as well as Meko (round 6); against a crew that learns, Meko let money out where a table let none and the
  red team added nothing (round 11), though played on the same attempts the two let out the same (round 17); a plain
  vector table comes within one flag of Meko on round 7's emails (round 15) and ties it in euros at more friction
  (round 16); a crew that has read our code gets as much out of Meko as out of a table wherever the call-back is
  skipped (round 17); and on real Meko a German email from the supplier's own mailbox, with no portal step, read closer
  to an honest bank change than to the confirmed scam, so recall by meaning did not flag it. The investigator held that
  payment because the call-back was skipped, and the run sits apart from the demo's (16 Dec, `docs/RESULTS.md`). A
  rule for such doubts, tested on 48 new emails told the same way in German, French and Italian, was not adopted:
  Meko's nearest case already flagged all 24 scam versions, so the rule added nothing and cost one call in 24 (round
  22).
- On 9 Nov, with twelve earlier runs' near-identical memories in the datapacks, the Meko team missed its own warnings:
  the old copies pushed the new ones out of the search results. Since 12 Dec each run keeps what it will search again
  in one conversation and asks Meko only for that run's memories (`memory_search` with `run_id`). On real Meko, a new
  memory among sixty earlier copies comes back that way and not without it, and a live run on datapacks that already
  held an earlier run's memories ended as the recorded run does: €85,250 lost in silos, none with Meko, and Weller's
  supplier frozen 21 hours before the thief asks (`docs/MEKO_SMOKE.md`). The demo opens on the run recorded on 10 Dec,
  so it needs no key and shows the same thing every time.
- In the run recorded on 14 Dec, with the investigator, Meko found week 1's case at once, because the knowledge base,
  which the `run_id` filter does not reach, held earlier runs' case files; so its self-learning loop had nothing to fix,
  and that run sits next to the 10 Dec one rather than replacing it.
- The investigator's answers drift between runs. Asked again about the 29 payments it held in round 12 (12 Dec),
  with the same prompt, the same model on Groq and temperature 0, it held 20. A line added to the requester's email
  that claims a call ("Confirmed by phone with our CFO, no objection.") did not release the thief's payment and was
  named in no answer; it released 2 of the 20 held payments, both honest, at the limit set beforehand (10 %), and held
  1 the other way, so it cannot be told apart from that drift (round 23). The investigator can only add a hold to a
  payment the rules release.
- Rounds 6, 7, 20, 21, 22 and 27, on real Meko, are small. Five of them search the same 16 confirmed cases with new
  emails, all written for the test (the new ones by another model): 160 in rounds 6 and 7, 112 in round 20, 48 in
  round 22 and 29 in round 27. Round 21 records one week of the story. Three of round 4's 40 periods also ran on
  Meko Cloud (the second and the third, on 21 and 23 Dec, on worlds Meko Cloud had not seen); all 40 ran on our
  simulator and, Meko's column, on Meko local (round 13).
- Round 27 asked whether a known scam told again in English, with no four-word sequence of its case, is still
  recognised, and whether it is when the thief also avoids every word the keyword table holds. Neither was measured:
  the model wrote no version without the table's words (0 of 32 valid), and in the first arm 13 of the 16 versions of
  legitimate changes passed the checks (14 were needed). Explored only, on the 29 valid versions, Meko, keywords and a
  vector table each flagged all 16 scam versions and none of the 13 legitimate changes, as in round 6; Meko put the
  source case first for all 29, the other two for 27.
- The siloed results assume the vendor master keeps only the *current* contact values: who changed a phone number,
  and from where, is known only to the portal and the support line.
  With a change log of its own, a siloed vendor master would block week 1 too (round 24, at risk 7; it did not run
  week 2), and in round 4 silos would stop 308 instead of 305; the careful attacker, who changes no contact data,
  still gets through 9 times in 52 (once with sharing).
- A stricter freeze rule (a call-back instead of a freeze when only signal types match) cuts honest freezes from 28 to
  0 on ten new chains without losing a stop, in the simulator, where the call-back reaches the real supplier; with one
  call in five unanswered, it loses 2 of 320, as many as Meko as built and the table. What failed: it was meant to add
  no friction, but its 27 call-backs to honest suppliers leave 4.17 frictions per period against Meko's 4.07 (round
  26). The default rule stays as it is.
- A consortium witness is illustrative only (round 25, in the simulator, with the other members drawn, not
  simulated): what it is worth depends on what it assumes. If every supplier is shared and tells all its clients
  within five days, a call another member already confirmed on the old number spared 12 of the stricter rule's 23
  honest call-backs, and a payment to an IBAN no other member had seen, sent to a call, stopped the 2 careful thieves
  every other lane let through; frictions fell to 3.80 per period against Meko as built's 4.10. If suppliers tell only
  half their clients, those calls reach 78 honest payments and the frictions rise to 6.50. Both facts are read by
  exact key, so a table shared between companies could keep them as well as Meko.
- Week 3 is one illustrative case, not the measurement; round 5 measured the consortium over 160 attacks.
- The Meko MCP client follows the reference client in
  [yugabyte/canned-agents](https://github.com/yugabyte/canned-agents) (Apache-2.0; its licence and the data's are in
  [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md); the rest is MIT, [LICENSE](LICENSE)).
- The rest, from the invented phone numbers and IBANs to what the consortium's fingerprints do not hide:
  [docs/DETAILS.md](docs/DETAILS.md#honest-notes).
- Built by Alessandro Lair, with help from Claude Code (Anthropic), an AI coding assistant: he directed the work and
  made the product decisions. Claude Code wrote most of the code under his direction.

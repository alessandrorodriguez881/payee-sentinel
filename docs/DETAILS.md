# Payee Sentinel in detail

The [README](../README.md) is the short version, one page since 25 Dec 2026. This page keeps the rest of
what the README said, edited with the later rounds and corrections: the key numbers in full, where each judging
criterion is answered, how Meko is used and why, how it decides, the MCP tool, why it matters and who would pay, the
demo's story, the scoreboard row by row, every round, what is different, how to run all of it and all the honest
notes.

**In one line:** agents that remember across channels, and across companies, stop a supplier-account takeover before the payment run. In our test on real Meko, 16 invented cases in English standing for ones an analyst confirmed, each rewritten once by another model (gpt-oss-120b) in seven languages, are recognised from the originals: **56 of 56** rewrites of the scams [93.6-100 %], with no false alarm on the 56 of legitimate changes, against 41 to 52 with 9 to 13 false alarms for keyword search. Every record the companies share in memory is signed, so a stolen Meko key cannot forge one (the demo's last step tries). The other measurements are under [Key numbers](#key-numbers); what they do not prove yet, under [Honest notes](#honest-notes).

**The scam in one sentence:** a thief takes over a supplier's account on your supplier portal, changes its email and
phone, and asks you to pay a new bank account. You know the supplier, so nobody doubts it, and each clue lands in a
different system, so nobody sees the whole picture. Supplier impersonation happens for real: between 2013 and 2015,
Facebook and Google paid more than $120 million to a man posing as Quanta, one of their suppliers, with fake invoices
([US Department of Justice, 19 Dec 2019](https://www.justice.gov/usao-sdny/pr/lithuanian-man-sentenced-5-years-prison-theft-over-120-million-fraudulent-business),
which does not name the companies; [The Register, 2019](https://www.theregister.com/2019/12/20/facebook_google_hacker_five_years/),
which does).

**Where it sits:** on the side of the company that pays, not the bank. A bank sees a payment once it has left; Payee
Sentinel watches the supplier's account, the inbox and the vendor master, and stops a bank-detail change before the
payment run releases the money. With a model key it can also warn the real supplier, who may not know a thief is in
its account: the model drafts the warning, code addresses it to the contact on file from before the takeover, never to
the new one, and a person sends it.

**The idea: remember the attacker, not the words.** What one agent caught and a person confirmed, the other agents and
companies act on, with a trace back to the approval behind it. In the demo, a pattern a person approved matches the same
types of signal at the next supplier, and Meko also finds that its German email reads like the confirmed Nordwind scam
(similarity 0.69); in a larger test on real Meko, 56 of 56 (round 20).

**Why Meko:** one place for what would otherwise sit in separate stores: each agent's signals, the patterns a person
approved, every decision's trace, the payment ledger (Postgres inside a datapack, one of Meko's memory stores; the
public demo runs the same schema on SQLite) and a datapack two companies share.

## Key numbers
| What | Result | Source |
|---|---|---|
| The problem | **$3.05 billion** in business email compromise losses reported to the FBI's IC3 in 2025 | FBI IC3, *2025 Internet Crime Report* (link below) |
| A real payer's supplier book, 320 attacks (round 9) | The same comparison on 60 of the City of Madrid's real suppliers per period (their 2025 amounts and invoicing rhythm, pseudonymised; the attacks are invented): Meko stops **319**, lets through **0.064 %** of the money silos would lose, and acts **2.8 steps** before the theft against 1.5 for a shared table, at about 4.3 frictions per six-week period | `docs/RESULTS.md`; `data/README.md` |
| Real attackers' logins, 87 account takeovers (round 10) | In a real login dataset (31 million logins, takeovers labelled by the service's incident team), 57 % of takeovers come on a device the account already used: a device check sees 43 %, remembering each supplier's login countries **83 %**, at a cost of 0.2 % of legitimate logins. In the simulator the memory gives Meko back about half of the head start real logins take away (**2.85** steps before the theft on portal attacks, against 2.29 without it and 3.47 with invented logins) | `docs/RESULTS.md`; `data/README.md` |
| A crew that learns, 3 × 320 attacks (round 11) | A crew that changes its tactic after every stop (its way in, an account in the supplier's own name, a call in the supplier's cloned voice) gets **€72,597 more out per period** than the static crew from silos with best practices. Meko still stops 319 of 320, but lets €32,414 out over the three replicates, where the shared table lets out none: that hypothesis failed, and why is in the results. Played on the same attempts in every lane (round 17), the two let out exactly the same | `docs/RESULTS.md`, rounds 11 and 17 |
| An investigator for the doubtful payments, 320 attacks (round 12) | gpt-oss-120b on Groq reads the payments the rules release one point under a call-back: in 40 new periods it holds the one attack the rules let through (€27,215), at 0.7 more holds on legitimate payments per period; on rounds 4 and 9, whose two losses shaped it, it holds those too (€12,535 and €12,030); it can only ask a person to look | `docs/RESULTS.md` |
| Rounds 4 and 9 again, on real Meko's engine (round 13) | Meko local 1.20261210.0 stops **319 of 320** in both and lets through the same €12,535 and €12,030 as the simulator, at 4.23 and 4.37 frictions per period (simulator: 4.20 and 4.33). Each supplier's memories go in a case file of its own (a Meko conversation, read with `run_id`): a search ranked by meaning is no lookup | `docs/RESULTS.md` |
| The call-back's number from the ledger, 320 attacks (round 14) | With the ledger's history, every result equals the one with the simulator's real number; with today's vendor master only, the clerk reaches the attacker in all 86 exposed call-backs: silos stop 11 fewer and lose **€341,166** more, Meko and a shared table still stop 319. On Postgres in Meko, the same results as on SQLite | `docs/RESULTS.md` |
| A plain vector table on round 7's emails (round 15) | multilingual-e5-small flags 30 of 32 German and Spanish scams with 1 false alarm (Meko: 31 and 0) but ranks the source case first for 59 of 64 emails against Meko's 63: that hypothesis failed, narrowly | `docs/RESULTS.md` |
| The same vector table on round 20's emails in seven languages (H79) | multilingual-e5-small flags 54 of 56 scams with 1 false alarm (Meko: 56 and 0) and ranks the source case first for 104 of 112 emails against Meko's 111; its two misses and its false alarm are near ties | `docs/RESULTS.md` |
| A careful crew tells known scams again in German and Spanish, 600 attacks (round 16) | The shared table lets €370,107 through; Meko, with real Meko's verdicts from round 7, €0 at the same friction; a vector table €0 too (on the same emails, round 15, it is one email from Meko each way); keyword search €261,681; Meko local as it ships, with an English embedding model, €222,441 | `docs/RESULTS.md` |
| A crew that has read our code and holds a supplier's company papers, 960 attempts (round 17) | It gets paid on 24 of its 960 attempts by the shared table and by Meko alike, €2.96M per 40 periods (silos: €6.21M), each time the clerk skipped the call-back after a call in the supplier's cloned voice. Its paid cases leave one signal, too little to learn from, so Meko does no better than the table: that hypothesis failed. On round 11's crew, played on the same attempts in every lane, Meko never lets out more than the table and, on the 2,158 attempts in periods 2-4 that both stop before any money moves, acts **1.55 steps** earlier than a table that does not learn (one that learns what a person approves was not run against this crew) | `docs/RESULTS.md`, round 17 |
| The demo, weeks 1-2 | Agents in silos send **€85,250** to the attackers; the same agents sharing memory in Meko send **€0**. Neither lane checks the payee's name with the bank (Verification of Payee), the clerk calls today's number on file, not the one from 60 days earlier, and the siloed vendor master keeps no change log (with one, silos block both weeks too: round 24 for week 1, an offline check for week 2): the fair comparison, with the first two, is round 4 | the app; `tests/test_app.py`, also on the runs recorded on real Meko (9 Nov, 30 Nov, 3 Dec, 6 Dec, 9 Dec and 10 Dec 2026); since 27 Dec the agents in silos ran on real Meko too, each in a Meko conversation of its own, with the same €85,250 (`tests/test_silos_meko.py`) |
| The demo, week 3 | Another company of the consortium freezes the vendor **21 hours before** the attacker asks for new bank details | the app; `tests/test_app.py`, also on the runs recorded on two real Meko accounts (3, 6, 9 and 10 Dec 2026) |
| A careful thief against both best practices, one recorded week (round 21) | With Verification of Payee and call-backs to the number on file 60 days earlier in both teams, a thief writing from the supplier's own mailbox, with an account in the supplier's own name, gets **€24,615** from agents in silos (on our simulator) and **€0** from agents sharing memory in Meko (on real Meko), which hold the payment at risk 7; one week and one attack, chosen by a rule before the run, the clerk's lapse included (round 4 measures how often) | `docs/RESULTS.md`; the demo replays it (`recordings/careful/`) |
| The same thief at a second company, as a new supplier, one recorded week (round 28) | On its own, that company has nothing to compare him with and sends him **€18,940**; sharing Meko with the first, which confirmed his account, it blocks the form and sends **€0**. Every team on Meko's own open-source engine, on a laptop; one invented thief and one form, and a shared list of accounts would stop him too | `docs/RESULTS.md`; the demo replays it (`recordings/second/`) |
| A doubt near a confirmed scam, on emails told without their channel (round 22) | On 48 new emails in German, French and Italian, Meko's nearest case flags all 24 scam versions [85.75-100 %] with no false alarm [0-14.25 %], so a rule for the doubtful ones adds nothing and costs one call in 24: it failed and stays off | `docs/RESULTS.md` |
| What Meko adds over a table, on real Meko (round 20; in English, rounds 6-7) | 16 cases confirmed in English, each rewritten once by another model (gpt-oss-120b) in German, Spanish, French, Italian, Dutch, Polish and Portuguese: Meko recognises **56 of 56** rewrites of the scams [93.6-100 %], with no false alarm; keyword search (a full-text table) 41 to 52, with 9 to 13 false alarms (41 and 9 as pre-registered: it keeps one-letter words, which match a Polish company form in one legitimate case; 52 and 13 without them); an exact table of accounts, phones and names, none. In English, keyword search does as well as Meko | `docs/RESULTS.md` |
| A fair comparison, 320 attacks (round 4) | With best practices in every lane, silos stop 305; a shared table and Meko both stop 319, Meko 1.4 steps earlier on average (in hours: a median of 5, a mean of 56; a shared table that also learns what a person approves acts as early, round 19); money lost falls from €710,176 to **€12,535**, at about 4 frictions per six-week period | `docs/RESULTS.md` |
| A consortium, 160 attacks (round 5) | **41-61** stopped before the attacker asks for new bank details, against 27 for a company on its own | `docs/RESULTS.md` |
| The consortium under attack, 160 attacks (round 8) | With one member's Meko key stolen and nothing signed, forged revocations cut those early stops from 61 to **34** and €55,661 is lost; with every shared record signed (Ed25519, keys kept out of Meko): **61**, €0, and **0 of 373** forged records acted on | `docs/RESULTS.md` |

Rounds 1-5 and 8 use invented data on the offline simulator of Meko; round 9 runs the same simulator on a real payer's supplier book (the City of Madrid's 2025 payments, CC BY 4.0, pseudonymised); round 10 adds real login fingerprints (the RBA dataset, CC BY 4.0), round 11 gives the attackers a crew that learns from what stopped it, round 12 adds an investigator (gpt-oss-120b on Groq) and round 14 lets the ledger choose the call-back's number; rounds 6, 7 and 20 ran on real Meko (round 20 is round 7's test again, in seven languages), round 13 runs rounds 4 and 9 again on real Meko's engine (Meko local), round 28 follows round 21's thief to a second company on that same engine, round 15 sets a plain vector table against Meko on round 7's emails, round 16 counts that recognition in euros against a careful crew, with each engine's verdicts, and round 17 plays
round 11's crew on the same attempts in every lane, next to a crew that has read this repository. Hypotheses were
written before each run, and the ones that failed are reported too.

## Where each judging criterion is answered
| Criterion | The answer in short | See it for yourself |
|---|---|---|
| Use of Meko (30 %) | Conversations, memory, context search, datapacks, decision traces, patterns a person promotes, the self-learning loop, the knowledge base, artifacts, and Postgres inside a datapack: 242 calls to 16 tools and endpoints in one run of the demo's three weeks | [Part by part, with the code](MEKO_USAGE.md). Every call and its answer: the demo's tab «What Meko recorded», or `recordings/real-meko-2026-12-10-0df69c53.json`. In all, the tapes in `recordings/` hold 5,275 calls to real Meko, 1,364 of them searches, from 17 runs between 9 Nov and 27 Dec |
| Impact and usefulness (25 %) | $3.05 billion lost to business email compromise was reported to the FBI in 2025. In the demo's three weeks the thieves get €85,250 without sharing and €0 with it. It works at the company that pays, before the payment run | [Why it matters](#why-it-matters), [who would pay](#who-would-pay-and-what-it-works-next-to) and [the pilot](PILOT.md). The demo's tab «Try your own files» screens your own ERP exports |
| Technical execution (20 %) | 319 of 320 invented attacks stopped before the theft, on our simulator and again on Meko's own engine; 305 without sharing. Twenty-eight rounds, each hypothesis written before its run, failures included | [Every round](RESULTS.md) and [how the pieces fit](ARCHITECTURE.md). `python -m payee_sentinel.verify` recomputes every headline number in about two minutes, and so does GitHub on every push |
| Innovation (15 %) | Meko recognises a confirmed scam told again in seven languages: 56 of 56, with no false alarm. And what one company confirms freezes the next company's supplier 21 hours before the thief asks | [What is different](#what-is-different). The demo's tab «Try to fool it» |
| Presentation (10 %) | A guided demo with no sign-in, 14 slides, and nine decisions followed step by step | [The demo](https://payee-sentinel.streamlit.app), [the slides](Payee_Sentinel_presentation.pdf) and [the traces](TRACES.md) |
| Best use of shared memory (special prize) | Agents act on what other agents learned, and each decision's trace says from whom: from two other agents ([walkthrough 3](TRACES.md#3-with-meko-the-same-agent-with-the-same-rule-blocks-the-change)), from a pattern a person approved a week before ([5](TRACES.md#5-week-2-an-approved-pattern-freezes-bergmann-as-soon-as-the-bank-change-email-arrives-two-minutes-before-the-change-request-reaches-the-vendor-master)) and from another company, on its own Meko account ([8](TRACES.md#8-week-3-at-another-company-of-the-consortium-a-pattern-approved-at-hallberg-freezes-a-vendor-before-the-attacker-asks-for-new-bank-details)) | [Who learned from whom](TRACES.md#who-learned-from-whom). The traces `bd17ce0b`, `fdd1ed02` and `8d7f57b1` are in the recording the demo replays |

## How Meko is used
| Part of Meko | What Payee Sentinel keeps there |
|---|---|
| Datapacks | Kept apart as theme 03 suggests: raw signals in `sentinel-signals` and confirmed patterns in `sentinel-patterns`. Two more hold what the rest of the theme asks for: `sentinel-audit` keeps each decision's record, which the auditor agent rebuilds its explanations from, and the words of each judged bank-change email, which the inbox agent recalls by meaning; `sentinel-legit` keeps the legitimate look-alikes an analyst confirmed, so that a known pattern does not freeze an honest supplier |
| Conversations and memory | A conversation per agent; memory with metadata; hybrid search and `context_search` |
| Decision traces | One for every decision, allow included, each with the query and the memories behind it |
| Learnings and collective memory | After a confirmed attack the auditor writes a pattern candidate; a person presses "Promote" and it becomes collective memory (and, in learning v2, the legitimate look-alikes a person confirms) |
| Knowledge base and artifacts | The company's payment policy, quoted by the auditor, and the confirmed case files; one report per case as an artifact |
| Self-learning loop | Meko grades each open question an agent asks it; after a confirmed case the auditor adds the missing context, and Meko replays the weak question to check the fix. In the run recorded on 3 Dec it rose from low to mid (best match 0.63). A probe on 5 Dec found why: Meko scores a knowledge file section by section, and the case file was one long section. A short card for the attacker's account and one for its device took the same question to high (0.85), so the case file now starts with those cards, and in the run recorded on 6 Dec the same question rose from low to high (best match 0.82). Since 10 Dec the auditor runs the loop after every case the analyst confirms: in the run recorded that night, Nordwind's question went low to high (0.82), Bergmann's mid to high (0.71 to 0.82) and, at Weller, Brenner's low to high (0.48 to 0.84). In the probe, the code's own cards took the three weak questions of the run of 3 Dec low to high (0.82), low to mid in the consortium (0.69), and mid to mid for the one whose answer is no (0.71). Meko's grade measures meaning, not identity (another account at the same vendor also reached high), so the agents look for the account and device in the text themselves (`docs/MEKO_SMOKE.md`) |
| Postgres inside the context | The ledger (vendor master with its history, bank-change requests, payments) runs as a Postgres database in a Meko datapack (AMP), every record linked to the decision trace behind it. The recorded run's 35 ledger queries ran there on 11 Dec (`scripts/record_ledger.py`); the replay runs them again on a SQLite copy and shows both, side by side, under «SQL queries» (`payee_sentinel/ledger.py`, `recordings/ledger/`) |
| Sharing between companies | Week 3, on two Meko accounts in the recorded run: a `consortium` datapack with the fingerprints of the accounts, phones and devices each member's analyst confirmed, every entry with the decision trace behind it, while approved patterns and case files (fingerprints in place of every account, phone, device and email address) go into each member's collective memory and knowledge base. A member can take a case back with a revocation record, and nothing is deleted; each member signs the records it shares, so a revocation forged with a stolen Meko key is dropped (in the run recorded on 10 Dec, all 12 shared records verified) |
| Tokens | Every `context_search` answers with Meko's own estimate (`token_savings`, in round figures): in the run recorded on 10 Dec the agents of both companies searched 7 times, Meko estimated 61,000 tokens of context (`total_tokens`) and sent back 12,800 (`tokens_sent`), 79 % fewer. With a model key, the tokens of every model call go to Meko against the agent's conversation (`track_token_usage`): 5 calls in that run, 4,313 tokens read and 2,239 written by gpt-oss-120b: $0.0030 at the price Groq lists for it ($0.33 per million tokens read and $0.71 per million written, read on 14 Dec 2026); in the run of 14 Dec, 7 calls with the investigator's, $0.0039. The demo shows these figures under «What Meko recorded»; a replay holds only the recorded calls. Explaining the demo's five stops (`docs/TOKENS.md`, 23 Dec), gpt-oss-120b on Groq was billed 4,524 input tokens from the decisions' traces, 6,288 from each supplier's raw records and 11,449 from all records; it wrote more about the traces, so at list price the traces and the supplier's records cost the same ($0.0036) and all records $0.0051. The same day, on Meko Cloud's second account (`scripts/token_table_meko.py`), the traces written from Meko's own answers were billed 4,553 input tokens: each search gave back every memory of its run, and the agent kept the simulator's 41 signals |

Feature by feature, with the code that uses each: `docs/MEKO_USAGE.md`. How the pieces fit, with two diagrams:
`docs/ARCHITECTURE.md`. Nine walkthroughs rebuilt from the traces, the last two across two companies:
`docs/TRACES.md`. What the live service actually returned: `docs/MEKO_SMOKE.md`.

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
  leads back to the memories it used ([docs/TRACES.md](TRACES.md)).
- **Its self-learning loop.** Once a case is confirmed, the auditor reads Meko's search log, adds what was missing and
  asks Meko to replay the question: in the run recorded on 10 Dec, the one the demo replays, Nordwind's question went
  from low to high (best match 0.82) ([docs/MEKO_USAGE.md](MEKO_USAGE.md)).
- **A datapack two companies share.** In week 3, another company of the consortium, on a second Meko account (both the author's),
  reads what the first one confirmed there and freezes a supplier 21 hours before the thief asks for new bank details.

With name checks and call-backs in every team, a shared table stops as many attacks as Meko (319 of 320, round 4),
and, once it also learns the patterns a person approves, acts as early (round 19): [the honest notes](#honest-notes).

## How it decides
**A fixed rule decides; the AI reads, explains and can ask a person to look.** Each agent writes what looks risky to
Meko, and Meko recognises a case it has seen, even when it is told again in another language (round 20, under «Four
numbers»). A fixed score, published in [`payee_sentinel/agents.py`](../payee_sentinel/agents.py), then holds the payment,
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
([why](RESULTS.md#the-mcp-tools-check-on-real-meko-one-run-at-a-time-run-on-2026-12-18-2223-2229-cet)).

In Claude Desktop (Settings › Developer › Edit Config), with the Python that has `requirements.txt` installed:
```json
{"mcpServers": {"payee-sentinel": {"command": "/path/to/python", "args": ["-m", "payee_sentinel.mcp_server"],
                                   "env": {"PYTHONPATH": "/path/to/payee-sentinel"}}}}
```
Then ask, for instance: *"It is Tuesday 17 November 2026, 16:40. Nordwind Logistik wants its invoices paid to LT32
0000 0815 9083 0166, and confirmed it when we called +49 152 28817386, the number on file. Do I apply it? And if our
agents did not share memory?"* In Claude Code: `claude mcp add payee-sentinel -- python -m payee_sentinel.mcp_server`,
from this folder. Any MCP client works: the server speaks JSON-RPC over stdio with nothing beyond the standard library
([`payee_sentinel/mcp_server.py`](../payee_sentinel/mcp_server.py)). Without one, `python scripts/ask_mcp.py` starts
the server as a client would and asks it this through the protocol: block, and in silos, apply. With no MCP at all:
`python -m payee_sentinel.bank_check Nordwind LT320000081590830166 --as-of 2026-11-17T16:40`.

## Why it matters
Redirecting a supplier's payments is one of the costliest frauds companies face, and it is the case this project
models (a vendor's account taken over, then a request to pay a new IBAN):
- **$3.05 billion** in business email compromise losses reported to the FBI's Internet Crime Complaint Center in
  2025, across 24,768 complaints, up from $2.77 billion in 2024: the second-costliest crime type, after investment
  fraud (FBI IC3, *2025 Internet Crime Report*, pages 9, 25 and 26,
  https://www.ic3.gov/AnnualReport/Reports/2025_IC3Report.pdf). Its glossary describes a scam on those who work with
  suppliers or often pay by wire, through compromised email accounts, phone numbers and other channels (page 59).
- **74 %** of the US organisations surveyed met business email compromise in 2025, and 76 % attempted or actual
  payments fraud of any kind (AFP, *2026 Payments Fraud and Control Survey*, 465 treasury practitioners, press release of
  14 April 2026, https://www.financialprofessionals.org/about/learn-more/press-releases/Details/over-75-percent-of-us-firms-experienced-payments-fraud-in-2025-while-ai-adoption-for-fraud-mitigation-lags).
  The year before it was 63 %, and **vendor-imposter fraud** was cited by 45 %, up 11 points (AFP, *2025 Payments Fraud
  and Control Survey*, 521 respondents, press release of 15 April 2025, https://www.financialprofessionals.org/about/learn-more/press-releases/Details/survey-79-percent-of-organizations-were-victims-of-attempted-or-actual-payments-fraud-activity-in-2024).
- **£450.7 million** lost to authorised push payment fraud in the UK in 2024, £84.9 million of it by businesses and
  other non-personal accounts (UK Finance, *Annual Fraud Report 2025*, press release of 28 May 2025, https://www.ukfinance.org.uk/news-and-insight/press-release/fraud-report-2025-press-release).
- **Two real cases of the pattern this project models** (U.S. Department of Justice press releases, public domain):
  a school district's director of accounting got an email "falsely claiming to contain updated banking information"
  for a construction company the district did business with, and two wires totalling **$1,995,715.52** went to a
  personal account (according to the indictment, press release of 22 Feb 2019, https://www.justice.gov/usao-ndtx/pr/man-indicted-after-phishing-email-duped-crowley-isd-out-2-million);
  and a county, after a spoofed email purportedly from a legitimate vendor with falsified payment information and a
  phone number the scheme controlled, transferred **$447,372.89** over several months (press release of 25 Feb 2025,
  https://www.justice.gov/usao-nm/pr/us-attorneys-office-announces-sentencing-new-york-man-role-scheme-defrauding-bernalillo).

These figures cover more than vendor takeovers; they show the scale of the problem, not the share this project would
prevent. Each was checked at its source: the 2025 figures of the FBI and the AFP on 30 Dec 2026, the two cases on 6 Dec
2026 and the rest on 11 Nov 2026.

## Who would pay, and what it works next to
- **Who pays:** the company that pays the suppliers (its finance team), as it pays for the account-verification
  services below. Each company runs it on its own side, with its own Meko account; a consortium's datapack is hosted by one member and
  shared with the others. The [pilot](PILOT.md) starts with an offline shadow run on three ERP exports, so a team
  sees what it would have held before it decides anything.
- **Next to Verification of Payee:** since 9 October 2025 banks in the euro area must offer it before a credit
  transfer, and it checks the payee's name against the IBAN
  ([PwC Legal, 2025](https://legal.pwc.de/en/news/articles/verification-of-payee-requirements-vop-under-the-eus-instant-payments-regulation-ipr)).
  A business that sends its transfers as a batch file of more than one, such as a payment run's bank file, may opt out of it
  ([Commerzbank](https://www.commerzbank.com/research-insights/magazine/payments/vop/)).
  An account opened in the supplier's own name passes it: of the 15 attacks that silos with Verification of Payee and
  policy call-backs still missed in round 4, 9 came this way ([round 4](RESULTS.md#round-4-a-fair-comparison-best-practices-in-every-lane-run-on-2026-11-10-2051-2056-cet)).
- **Next to account-verification services:** [Trustpair](https://trustpair.com/products/account-validation/) verifies
  bank accounts against a network of over 1,000 financial institutions, from onboarding to payment;
  [Eftsure](https://www.wa.gov.au/organisation/department-of-communities/eftsure-supplier-verification) validates a
  supplier's business number and bank details before it is paid. Neither page describes the logins, emails and calls
  around a change request, which are what Payee Sentinel reads, from every system and from other companies. They ask
  whether the account is the supplier's; Payee Sentinel asks whether the request comes from the supplier. It would
  sit next to them, not in their place.

## What the demo shows
**One story.** A thief takes over a supplier's account a piece at a time, and each clue lands in a different system:
the supplier portal, the inbox and the vendor master. The demo follows the crew for three weeks:
- **Week 1:** agents in silos pay the thief. With Meko, the vendor-master agent finds the portal's signals and blocks
  the bank change.
- **Week 2:** the crew tries the next supplier and now writes in German; the pattern a person approved after week 1
  freezes that supplier.
- **Week 3:** the crew moves to another company of a consortium, which freezes the supplier 21 hours before the thief
  asks for new bank details, with what the first company confirmed.

It replays, call by call, a run recorded on real Meko on 10 Dec 2026, with the agents in silos, and Weller on its own,
recorded next to it on real Meko on 27 Dec, each agent in a Meko conversation of its own. In week 1, Nordwind Logistik's account is taken
over in pieces, and each piece reaches a different system:
- **Monday, the supplier portal:** sign-ins from a new device abroad, a password reset, a new contact email and phone.
- **Tuesday, the inbox and the vendor master:** an email asks to pay a new bank account before Friday. The clerk
  calls the number on file to confirm, and since Monday that number is the thief's.
- **Thursday, the payment run:** the money leaves. Each step looked routine to the one system that saw it.

In weeks 1 and 2, agents in silos send **€85,250** to the thieves; the same agents sharing memory in Meko send **€0**.
Here neither team checks the payee's name with the bank, the clerk calls today's number on file, not the one from 60
days earlier that payment policies ask for, and the siloed vendor master keeps no change log (with one, silos
block both weeks too: round 24 for week 1, an offline check for week 2, under «Honest notes»); with the first two, silos stop 305 of
320 attacks and sharing 319 ([round 4](#the-scoreboard-row-by-row)). In week 3 the crew tries Weller Maschinenbau, a second company of a
consortium, on a second, real Meko account.
Alone, Weller stops the attack only once the thief asks for new bank details; in the consortium, with what the first
company confirmed, it freezes that supplier **21 hours before** and recognises the thief's bank account from a
signed fingerprint, while the account itself never leaves the company that confirmed it.

**A second recording, with an investigator:** pick «Replay with the investigator (14 Dec)» in the side panel, which https://payee-sentinel.streamlit.app/?runs=1 shows. In week 2 an
investigator model reads a doubtful payment, and the payment's decision trace keeps its verdict, the memories it read in
Meko and the ledger's SQL ([More in the demo](#more-in-the-demo)).

**The same run in Meko's own portal** (screenshots of 16 Dec, from the account it was recorded on): week 1's block is a
decision trace with the vendor-master agent's reasoning and plan (the decision `bd17ce0b` the demo and the MCP tool
cite; the portal labels it with its conversation's id), and the consortium's datapack holds what its members promoted,
in a collective memory every member reads.

<img src="media/meko_portal_trace.png" width="49%" alt="Meko's portal: the vendor-master agent's decision of 10 Dec to block Nordwind Logistik's bank change, kept as a decision trace with its reasoning (risk 19 from 10 signal types) and its three planned steps"> <img src="media/meko_portal_consortium.png" width="49%" alt="Meko's portal: the consortium datapack, attacker infrastructure the member companies confirmed, with 82 memories in its collective memory">

## The demo
A supplier's account is taken over in pieces, and each piece reaches a different system:
- **Monday, the supplier portal:** logins from a new device abroad, a password reset, a new contact email and phone.
- **Tuesday, the inbox and the vendor master:** an email asks to pay a new IBAN before Friday. The clerk calls the
  number on file to confirm, and since Monday that number is the attacker's.
- **Thursday, the payment run:** the money leaves. Each step looked routine to the one system that saw it.

Here every channel has an agent that writes what looks risky to shared memory in Meko, and the agents that change bank
details or release payments search that memory first. Rules decide, a person approves what becomes collective memory,
and every decision is saved in Meko as a trace with its reasoning.

The demo plays the same weeks for two teams of agents with the same rules, one in silos and one sharing Meko. Week 1 is
a takeover of Nordwind Logistik's account; after it, a person can promote the confirmed attack pattern, and the
auditor looks back six weeks with what was just confirmed: the attackers' laptop had signed in to Bertoli Imballaggi's
portal account 12 days before the attack, which looked routine then, so the analyst calls Bertoli and its bank details
are frozen too. In week 2 the crew adapts and writes to Bergmann Verpackung in German now. In week 3 the crew comes
back at Weller Maschinenbau, another company of the consortium, with a new device, address and phone but the same
mule account: on its own Weller stops the attack after the request; in the consortium it freezes the vendor 21 hours
before the attacker asks, and recognises the mule account from a fingerprint, while the account itself never leaves
the company that confirmed it. Joining, Weller also looks back with the consortium's fingerprints and finds the same
laptop in one of its own suppliers' accounts, without either company seeing the other's values. After every
confirmed case, Meko's self-learning loop grades the question the agent asked and replays it once the auditor adds
what was missing. The run recorded on 10 Dec holds all three weeks, week 3 on two real Meko accounts with every shared
record signed.

Three engines answer the agents: the replay of that recorded run (the default), an offline simulator of Meko, and real
Meko live with a key. Next to the default replay, a run recorded on 14 Dec sends week 2's doubtful payment to an
investigator model, whose verdict, memories read and ledger SQL stay in the payment's decision trace
(`docs/MEKO_SMOKE.md`). With an optional model key (Groq or Anthropic), a model reads each email and explains each
decision in plain words; code drops any quote not in the email and any number not in the trace, and the model's flags
carry no weight. All of it, as it was here until 5 Dec and edited since: `docs/DEMO.md`.

## More in the demo
A second recording, of 14 Dec, sits next to the first in the side panel (`?runs=1`): in week 2 an investigator model reads a doubtful
payment, and the payment's decision trace keeps its verdict, the memories it read in Meko and the SQL the ledger ran on
Postgres in Meko ([that trace in Meko's portal](media/meko_portal_ledger_trace.png): read the ledger with 3 SQL
queries, then ask the investigator). «What Meko recorded», under «Meko and the results», counts Meko's calls and tokens and prices the run's model calls at
Groq's list price: **$0.0030** for the five of 10 Dec.

**With both best practices, against a careful thief (round 21).** The demo also replays a week of its own («Meko and the
results», «Measured results»: open «With every check in place»),
recorded once on 18 Dec (the team sharing memory on real Meko, the siloed team on our simulator), in which both teams check the payee's name with the bank and call back on the
number on file 60 days earlier. A thief writes from a supplier's own mailbox and asks to pay an account it opened in
the supplier's own name, and the clerk calls the number in the email instead. Agents in silos pay the thief
**€24,615**; sharing memory in Meko pays **€0**: the payments agent reads the five signals the other agents wrote and
holds the payment. It is one week and one attack, chosen before the run by a rule (round 4's most common way past
both practices, at its median loss), the clerk's lapse included, and it compares sharing with silos, not Meko with a
shared table, which holds the same payment. How often such a thief gets through is round 4's measure: 9 times in 52
in silos, once with sharing.

**Then he tries another company (round 28).** At the end of that week, «Next: he tries a second company» opens the run
of 31 Dec, recorded once with every team on Meko's own open-source engine (Meko local), on a laptop. The thief sends
Weller Maschinenbau the new-supplier form in the same name, with the same account. Weller on its own has nothing to
compare it with, puts him on file and pays him **€18,940**. Weller in the consortium reads that Hallberg confirmed that
account four days earlier, blocks the form and pays him **€0**. One invented thief and one form: a shared list of
confirmed accounts would stop him too, and so would a call to a number from the company register; with an account
nobody has confirmed, both teams pay him.

A third run, recorded on 15 Dec after the earlier runs' case files were deleted from the knowledge base, replayed at its end every weak question it had asked Meko: the two on the crew's accounts went from low (0.46) and mid (0.71) when asked to high (0.82), and the one on Van Dijk Elektro's real new account stayed mid (0.67); the series module reports both readings: from when each was asked, 2 of 3 went up (best match 0.61 → 0.77 on average), and by Meko's own comparison, which starts from the story's earlier replay of the first two, high → high (tab «What Meko recorded»; rules written before the run in [docs/HYPOTHESES.md](HYPOTHESES.md), H64 and H65).

A person's approval of a payment is signed with the approver's own key over the exact supplier, IBAN and amount, plus
the currency, company, approver and time (`payee_sentinel/approvals.py`). At «Two weeks later», change Nordwind's IBAN
or amount after its approval and the signature no longer matches: the payment stays out of the bank file and goes
back to a person.

**Try to fool it.** A tab that shows one part at a time. In «Plan an attack» you plan your own (how the thief gets in, where the money goes,
the trap for the call-back and the email) and say what the buyer's clerk does with the call-back, which the scoreboard
draws. The answer comes at once, in two large cards, because every attack the page can set up was run beforehand: the
attempt takes the place of one attack in round 4's second period, on our simulator, with round 4's best practices, in
silos and with shared memory in Meko (the simulator's offline Meko: nothing here calls Meko). Under the cards, a board
shows what each agent had written in the shared memory, the search that reads it all and what the agent that reads it
does ([`data/play/notes.json`](../data/play/notes.json)). «Step by step» runs it again and shows what each team's
agents noticed and where it stops the attempt or pays. Then the thief tries the same on the next company, six weeks
later, with the same account: at the next company the agents on their own pay 20 of the 180, the ones sharing memory
3, and with the first company's cases too, none ([`data/play/again.json`](../data/play/again.json)); on average they
stop him 1.29, 1.99 and 2.4 steps before the money. He uses the same account again by design, so a shared list of
confirmed accounts that blocks outright would stop him as well. Of the 180 attacks the page can set up, both stop 160,
only silos pay for 17, and both pay for 3, each with an account in the supplier's own name and a clerk who skips the
call-back ([`data/play/all.json`](../data/play/all.json)). Three of the thief's choices are left out because they
changed no team's result in any of the 792 attacks they make: the pace, a call in the supplier's cloned voice and an
email in the supplier's language. What Meko adds over a shared table is recall by meaning, in the same service that
holds the agents' signals: «One scam, seven languages», where a plain vector table comes close (54 of 56, with 1 false alarm). In
these attacks a shared table and a table that learns (round 19), one click away under «Compare with a shared table»,
end as Meko does, the shared table in 111 of the 180 with a different first action.

«One scam, seven languages» is a scene with round 20's emails: eight known scams, each told again in seven languages. Send one, or all 56,
and see which engine recognises each (keyword search with both its settings), then the same with the 56 honest bank
changes. «Who pays the thief?» sends the scam on: a careful thief writes it from the supplier's own mailbox, in round
16's lanes, each engine with the verdict it recorded for that email in round 20 (Meko's on real Meko; Meko local,
round 16's seventh lane, has none and stays out). Of the 56 retold scams, with the clerk skipping the call-back, the
three lanes without the confirmed cases stop none, keyword search's lane stops 41, the vector table's 54 and Meko's
56; with the call-back made, every lane stops all 56 ([`data/play/retold.json`](../data/play/retold.json)). «Who pays
the thief?» opens on S1 in Polish, with the clerk skipping the call-back: the only one of the 56 that gets past both
keyword search's lane and the vector table (without one-letter words, keyword search flags it too). It answers at
once, and so does S6 in Spanish: both were run beforehand
([`data/play/retold_ready.json`](../data/play/retold_ready.json)), and a test runs them again; any other choice runs
while the page says which team the email has reached. Three cards come first, one for each engine: the money the thief
gets in its lane, or €0, and the confirmed case it finds nearest. The page shows the email as the thief sends it in
this attempt, with that supplier's name and the account's digits hidden; the engines read the same text on 18 Dec with
other invented names in it. Keyword search finds 41 to 52, with 9 to 13 false alarms, depending on its settings (as
registered before the run, this lane's: 41 with 9; without one-letter words: 52 with 13).

When the demo has a Meko key of its own (`MEKO_PLAY_KEY`, [docs/DEPLOY.md](DEPLOY.md)), the tab opens on a
live part, «Write your own scam»: write an email, in any language, and Meko Cloud looks there
and then for the closest of the 16 confirmed cases (one `context_search`; the closest case decides, as in rounds 6, 7
and 20). The page shows what the thief gets with that email from silos, from basic keyword search and from Meko, with
the case Meko found next to the email. It says so when the visitor wins, when the payment is held for something else
in the email (hurry, a new phone number or a request for the open invoices), when even the closest case is far (below
0.58, the lowest over round 20's 112 emails: a guess), and when Meko does not answer, or the demo's searches for the day
are used up: what the visitor wrote then gets no verdict, and our own three emails show the ones real Meko gave them
before, dated and labelled as recorded ([`data/play/own_ours.json`](../data/play/own_ours.json), made by
`scripts/own_ours.py`). Before the email leaves, any
account, phone number, address or link in it is swapped for an invented one, and Meko keeps the search in its log. The
money comes from 24 runs made beforehand on our simulator
([`data/play/own_ready.json`](../data/play/own_ready.json), `payee_sentinel/own_email.py` and
`payee_sentinel/live.py`).

A visitor who gets through can press «Confirm it was a scam»: Meko stores that email as one more confirmed case, and
the visitor tries the same trick again, in other words or in another language, with a new account and phone, so that
only the words can give it away. Basic keyword search gets the stored email too. Only that visit sees it, and the demo
deletes it after an hour.

We tried it on Meko Cloud on 31 Dec with emails of our own, written as a visitor might: a check before opening it, not
a measured round ([`data/play/own_check.json`](../data/play/own_check.json)). The first time, Meko recognised 13 of 20
scams, no more than basic keyword search, and it also held one of 8 honest changes. Then we stored five of the seven
that had got past Meko, each in a visit of its own, and sent each again in other words, in English and in another
language: Meko held all ten, a second or two after storing them, and keyword search, with the same email stored, seven.
None of ten honest changes was taken for a stored scam. Of the first 20, Meko held three that keyword search missed, and
keyword search three that Meko missed. The form opens with one of Meko's three, and the page says that we picked it and
gives both engines' figures. The one the page offers next was chosen because it gets past all three teams the first time, and
because keyword search misses its German version.

## The scoreboard, row by row
| What theme 03 asks for | Each agent in its own system | A shared table | Shared memory in Meko (row 1 on real Meko, rows 2-6 on our simulator; 4-6 also on Meko local, below) |
|---|---|---|---|
| A known scam rewritten by another model in seven languages (16 cases: 8 scams and 8 legitimate changes): recognised, of 56 | — | keyword search 41-52 (9-13 false alarms), an exact table none | **56** [93.6-100 %; by scam, 63.1-100 %], no false alarm |
| Money let through in 75 periods by a crew that keeps telling scams again | — | €370,107 | **€0** |
| Steps before the theft, on average | 1.34 | 1.51 | **2.88** |
| Attacks stopped before the theft | 305 of 320 | 319 of 320 | **319 of 320** |
| Money that reached the thieves | €710,176 | €12,535 | **€12,535** |
| False positives per six-week period of about 160 payments: honest payments held, changes blocked, suppliers frozen | **0** | 3.8 | 4.2 |

**What Meko adds over a shared table:** it recognises a scam retold by meaning (56 of 56; a vector table finds 54, with
1 false alarm), in the same service that holds every agent's signals, approvals and traces. It also acts earlier, from
what a person approved: 2.88 steps before the theft on average, against 1.51 (in hours: a median of 5, a mean of 56),
until the table also learns what a person approves; then the table acts as early (round 19). The cost: 4.2 false
positives per six-week period, against 3.8 for a table and 0 in silos. About one honest bank change in five waits for
an analyst's call (81 of 420; a table, 95), and so do 6.4 honest payments a period, not counted in the 4.2 (a table,
6.6); in silos, none. In all, one or two calls a week to honest suppliers.
In 54 of the 81, the supplier had just confirmed the change on a number on file for 60 days, so a person releases it
with one click; the other 27 need that call. In 4 of the 81, a payment to that supplier was due within a day (a table:
64 of 95, and 7). The demo shows one of them released («Meko and the results», «Measured results»: open «The price»).

**Tokens, as Meko estimates them:** in the run recorded on 10 Dec, the agents' 7 context searches got back 12,800 of
the 61,000 tokens Meko estimated, 79 % fewer (`token_savings`, the round figures Meko returns with each answer;
[docs/TOKENS.md](TOKENS.md)).

**Tokens a model reads, billed by Groq:** explaining the demo's five stops, gpt-oss-120b read **4,524 tokens** from the
decisions' traces, the form the demo gives a model with Meko, against 6,288 from each supplier's raw records and 11,449
from all records; it wrote more about the traces, so in dollars the traces cost as much as the supplier's records.
Those traces came from our offline simulator, so on 23 Dec the five stops ran again on Meko Cloud, as pre-registered
(H115-H118): each memory search gave back every memory of its run, 81 in all, the agent kept the same 41 signals, and
Groq billed **4,553 tokens** for the traces from Meko. With 60 suppliers, as in the measured worlds, 30 days of a
company's records are 51,077 tokens of text, more than the free key carries in a minute
([docs/TOKENS.md](TOKENS.md)).

**Notes.** Row 1 (round 20) ran on real Meko, rows 2 (round 16) and 3-6 (round 4) on our offline simulator of Meko.
Meko's column then ran all forty periods again on Meko's own open-source engine, on the author's laptop
([Meko local](https://github.com/yugabyte/meko) 1.20261210.0; 31,606 calls, 11,090 of them searches): the same 319 of 320
and €12,535, and 4.23 false positives a period, against 4.20 on the simulator (round 13; that run did not count row 3's
steps before the theft); three periods also ran on Meko Cloud and gave the simulator's result attack by attack, 8 of 8
stopped early in each (the first on its second run; the second starting from what the first learned; the third from
another chain, on the first account). A plain vector table comes close on rows 1 and 2 and on round 7's emails (row 1:
54 of 56, with 1 false alarm). How each row was measured is just below.

**It runs for real on Meko Cloud.** Three of the measurement's forty six-week periods ran on Meko Cloud, on two Meko
accounts (both the author's), and each gave our simulator's result attack by attack: 24 of 24 attacks stopped before
the payment run, €0 lost, 4 or 5 false positives, and 6 to 8 attack patterns learned from what a person approved
(round 13; an earlier run of the first period, on 16 Dec, learned none).

<details>
<summary><b>How each row was measured</b></summary>

Row 1 is [round 20](RESULTS.md#round-20-the-same-trick-in-seven-languages-on-the-second-account-run-on-2026-12-18-0533-0537-cet), on real Meko: 16 invented cases in English standing for ones an analyst confirmed (8 scams and 8 legitimate
changes), each rewritten once by
another model (gpt-oss-120b) in German, Spanish, French, Italian, Dutch, Polish and Portuguese, with keyword search as
pre-registered: it keeps one-letter words, so the Polish "z" and the "o" of Polish, Portuguese
and Spanish match the company form "Sp. z o.o." in one legitimate case (without them it finds 52, with 13 false
alarms). On round 7's
German and Spanish emails a plain vector table came close, with 30 and 1 false alarm (round 15). Row 2 is round 16, on the simulator with real Meko's verdicts, at the same friction (3.35 and 3.36 per
period).

Rows 3-6 are [round 4](RESULTS.md#round-4-a-fair-comparison-best-practices-in-every-lane-run-on-2026-11-10-2051-2056-cet), on our offline simulator of Meko: 320 planted attacks in forty
invented six-week periods, with the same agents and the same best practices in every column (round 13 ran Meko's
column again on Meko local: the same 319). Three periods also ran on Meko Cloud, 8 of 8 attacks stopped early in
each, every one as on our simulator. The first: €0 lost, 4 false positives and 8 patterns learned, once one read
stopped relying on Meko's ranking to find a memory
written seconds before (the first run, on 16 Dec, learned none: [round 13 on Meko Cloud](RESULTS.md#round-13-on-meko-cloud-again-the-same-period-on-a-second-account-run-on-2026-12-17-1231-1236-cet)).
The second ran there on 21 Dec, on a world Meko Cloud had not seen, starting from what the first one approved: €0
lost, 5 false positives, 6 patterns learned and 2.50 steps before the theft ([period 2](RESULTS.md#round-13-on-meko-cloud-period-2-a-new-world-with-what-period-1-learned-run-on-2026-12-21-1208-1215-cet)).
The third ran on 23 Dec on the first account, the first period of another chain: €0 lost, 4 false positives, 7 patterns
learned and 2.50 steps before the theft; a cache in our client answered the 121 reads that repeated an earlier one
with nothing new written since, so Meko answered 165 ([a third world](RESULTS.md#round-13-on-meko-cloud-a-third-world-the-first-period-of-the-second-chain-on-the-first-account-with-a-read-cache-run-on-2026-12-23-0046-0050-cet)).
False positives and [steps](RESULTS.md#steps-before-the-theft-every-round-added-2026-12-05) count periods 2-4 of each chain. On the same 239
attacks the table and Meko both stop, Meko acts 1.37 steps earlier, because it learns the patterns a person approves;
a shared table that also learns them acts at the same step on 238 of these 239 attacks and one step earlier on the
other ([round 19](RESULTS.md#round-19-a-shared-table-that-also-learns-run-on-2026-12-15-2304-2306-cet)).
Decisions explained from their traces: nine, in [docs/TRACES.md](TRACES.md).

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
practices in every column ([round 4](RESULTS.md#round-4-a-fair-comparison-best-practices-in-every-lane-run-on-2026-11-10-2051-2056-cet),
on our offline simulator of Meko; round 13 ran it again on Meko local, with the same 319 stopped). False positives
and steps count periods 2-4 of each chain. These are forty six-week periods of about 1,400 events each (the theme asks
for up to about 2,000), and Meko's 4.2 false positives a period are 0.3 % of them.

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
the dataset's authors synthesized (`data/README.md`). Twenty-eight rounds, each with its hypotheses written
before the run and the ones that failed: [docs/RESULTS.md](RESULTS.md); every number in one table:
[Key numbers](#key-numbers).

## The attack bank, by family
Round 4's 320 attacks by how the thief gets in, and what each lane stopped before any money moved, on our offline
simulator of Meko. The name checks and call-backs are Verification of Payee and a call-back that follows the payment
policy 70 % of the time. The honest ones stopped by mistake count periods 2-4 of each chain: 30 periods and 4,752
payments ([`scripts/round4_families.py`](../scripts/round4_families.py), `data/round4/families.json`).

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

Name checks and call-backs alone stop most families; what they miss is mostly the careful thief, whose account in
the supplier's own name passes the name check (43 of 52 stopped). Sharing stops every attack but one careful thief,
at a price in honest bank changes held for a call. Meko holds fewer honest payments and bank changes than a table,
but freezes 28 honest suppliers that a table does not, and it acts earlier (the scoreboard above); a table that
learns what a person approves does the same on all three (round 19). The payments that waited for a call were released
after it, and the scoreboard's false positives leave them out.

## What is measured
Invented data, rounds 1-5 and 8 on the offline Meko simulator; round 9 on the same simulator with a real payer's suppliers, round 10 with real login fingerprints as well, round 11 with a crew that learns, round 12 with an investigator and round 14 with the ledger choosing the call-back's number; rounds 6-7 and 20 on real Meko, round 13 on real Meko's engine (Meko local), round 15 a vector table against round 7's Meko figures, round 16 the money that recognition saves, on the simulator with each engine's verdicts, round 17 round 11's crew on the same attempts in every lane, next to a crew that has read this repository. `docs/HYPOTHESES.md` was written
before each run; `docs/RESULTS.md` has everything, including what failed. Round 1: 20 six-week periods, 60 vendors
each, 160 planted attacks and 400 legitimate look-alike cases:

| | agents in silos | shared memory |
|---|---|---|
| Attacks stopped | 81 of 160 | 156 of 160 |
| Money sent to attackers | €2.27M | €0.13M |
| Cost per six weeks | none | 1.30 false holds, 4.5 step-up calls, 4.45 legitimate bank changes held for a call |

A second, independent set of 20 periods (seeds 201-220) repeats it: 158 of 160 stopped with shared memory against 82
in silos, and €7,274 lost against €3.17M.

| Round | The question | What came out |
|---|---|---|
| 1 | Does a learning loop (approved attack patterns promoted to collective memory) improve on shared memory? | **No**, and it raised the analysts' workload |
| 2 | Learning v2 also remembers the legitimate look-alikes the analyst confirms | Wrong freezes fall by more than half and it acts about 6 hours earlier; it nearly pays for itself, but not quite over six weeks (6.15 frictions per period against 5.60) |
| 3 | The collective memory carried over four consecutive periods | By the fourth, v2's wrong freezes are down from 3.1 to 0.6 per period, it costs 6.0 frictions against 5.8 for shared memory alone, and it acts 41-51 hours earlier. v1 acts as early but never stops freezing legitimate vendors by mistake |
| 4 | A fair comparison, after an adversarial review called it a straw man: every lane gets Verification of Payee and a callback that follows the payment policy, and a plain shared table runs as a lane of its own | Best practices alone take silos from 163 to 305 of 320 attacks stopped. A shared table stops 319 and cuts the money lost from €710,176 to €12,535 over 40 six-week periods, at about 4 frictions per period (silos with best practices have none). Meko stops the same 319 as the table and acts 1.37 steps earlier on average (in hours: a median of 5, a mean of 56); a table that also learns what a person approves acts as early (round 19) |
| 5 | Companies joined in a consortium: when one confirms an attack, the accounts, phones and devices it used and the patterns people approved are shared | In the next companies, 41 of 160 attacks are stopped before the attacker even asks for a bank change when the crew changes all its infrastructure, and 61 when it reuses it all, against 27 for companies alone, with no more friction (89 and 122 against 36 when the stops at the attacker's own email, two minutes before the change is entered, also count) |
| 6 | What Meko adds over a table, on real Meko: sixteen invented bank-change emails standing for ones an analyst confirmed (8 scams, 8 legitimate changes) are memories in Meko; a new crew sends the same tricks again, from a new account, phone and supplier, in emails another model wrote (gpt-oss-120b on Groq); the nearest confirmed case decides | In English, keyword search (a full-text table) recognises every rewritten scam, as Meko does, so the hypothesis that Meko would be ahead **failed** |
| 7 | The same, in German or Spanish | Meko recognises 31 of 32 scams and flags none of 32 legitimate changes; keyword search recognises 21 and flags 8; an exact table of accounts, phones and names finds nothing |
| 8 | A crew steals one member's Meko key: it takes back, in that member's name, the cases whose accounts it reuses, and puts honest suppliers' accounts on the list. Then the same with every shared record signed | Unsigned, the consortium stops 34 of 160 attacks before the attacker asks (61 without the crew) and €55,661 is lost; signed, exactly as without the crew, with none of 373 forged records acted on |
| 9 | Round 4 again on a real payer's supplier book: 60 of the City of Madrid's suppliers per period, with their real 2025 amounts and invoicing rhythm, under pseudonyms; the attacks stay invented | Meko stops 319 of 320 (silos with best practices, 309) and lets through €12,030 of the €18.9M the reference lane loses, at 4.33 frictions per period; it acts 2.76 steps before the theft, against 1.47 for a shared table |
| 10 | Round 9 again with real login fingerprints: each portal attacker copies one of 87 real account takeovers (57 % on a device the account already used) and suppliers log in at real legitimate rates; the portal agent as built against one that remembers each supplier's login countries | As built, Meko acts 2.29 steps before the theft on portal attacks (round 9: 3.47); with the memory, 2.85, for 0.13 more frictions per period; 320 of 320 stopped, one of them by luck |
| 11 | Round 10's world against a crew that learns from what stopped it (three replicates): it changes its way in, its account, its callback (a call in the supplier's cloned voice), its login and its language; and a red team that writes the crew's likely next moves from Meko's own patterns | Against silos it gets €72,597 more out per period than the static crew; Meko stops 319 of 320 but lets €32,414 out over the three replicates, the table none (fails); Meko's lead over the table grows in steps (1.18 to 1.37) and shrinks in hours (34.8 to 13.5); the red team adds nothing (fails). Played on the same attempts in every lane (round 17), Meko and the table let out exactly the same, and Meko acts 1.55 steps earlier than a table that does not learn (one that learns what a person approves was not run against this crew) |

All twenty-eight rounds, with their failed hypotheses and the corrections made after independent reviews, are in
`docs/RESULTS.md`.

## What is different
- **The payer's side.** It acts before the payment run, on the bank-detail change, and can warn the real supplier
  through the contact on file from before the takeover, which only the paying company holds.
- **Memory across companies without sharing the data.** Members share fingerprints of the attacker's accounts, phones
  and devices, not the values; another company recognises the mule account in its own request. Measured over 160
  attacks (round 5) and shown in week 3 on two real Meko accounts.
- **Shared memory that a stolen key cannot poison.** One stolen Meko key is enough to take cases back in another
  member's name. With every shared record signed by the member that wrote it (Ed25519, keys kept out of Meko), round 8
  keeps the consortium exactly as it was: none of 373 forged records acted on, at 0.14 ms per check
  (`payee_sentinel/signing.py`). Week 3 of the demo signs and checks the entries, patterns, scam emails and
  revocations its members share too (not the case files, uploaded as documents): in its last step, "Forge a revocation
  with a stolen key" writes one in Hallberg's name with Weller's Meko key, and every reader drops it. In the run
  recorded on real Meko on 10 Dec, all 12 records the members shared verified; its replay builds and checks the forged
  revocation in the app, with no new call to Meko.
- **Looking back with what was just confirmed, also across companies.** Once a case is confirmed, the auditor
  searches Meko's memory of the six weeks before for the attackers' account, device and phone, and finds the sign-in
  that looked routine at another supplier; the analyst calls that supplier and its bank details are frozen. A company
  that joins the consortium does it with fingerprints only: it fingerprints what its own agents logged and compares,
  so the same laptop shows up in one of its suppliers' accounts while neither company sees the other's values (week 3
  of the demo, on two real Meko accounts).
- **Checked against real attackers' logins.** On 87 real account takeovers (the RBA dataset), the device check the
  portal agent started with saw 43 %. The agent now also remembers where each supplier logs in from and sees 83 %,
  at 0.2 % of legitimate logins. Rerun with it on their own invented logins, rounds 4 and 9 make the same decisions,
  one by one (round 10).
- **Tested against attackers who learn.** A crew that changes its tactic after every stop, down to an account in the
  supplier's own name and a call in the supplier's cloned voice, gets €72,597 more per period out of silos with best
  practices. Against Meko it got 2 of 960 attempts through, and both are explained signal by signal (round 11); played
  on the same attempts, a shared table lets out exactly as much (round 17). A crew that has read this repository and
  holds a supplier's company papers got 24 of 960 attempts paid by the table and by Meko alike, each time the clerk
  skipped the call-back after a call in the supplier's cloned voice: against it, only the call-back holds (round 17).
- **Recall by meaning, measured where it matters.** On real Meko, Meko's search beats keyword search across languages
  and not within one (rounds 6, 7 and 20); both results are reported.
- **A self-learning loop that is checked, not assumed.** Meko grades the agent's question and replays it after the
  auditor adds a confirmed case; when the replay stopped at mid, a probe on real Meko found why and changed the case
  file (`docs/MEKO_SMOKE.md`).
- **A model that cannot add facts.** The optional model quotes the email and the trace; code drops what it cannot find
  there, and the decisions stay with the measured rules.

## Run it
Python 3.12 (the versions in `requirements.txt` are the ones the tests ran on). No API key is needed: without one,
the demo replays the run recorded on real Meko and the measurement runs on the offline simulator.
```bash
python -m venv venv                                   # a virtual environment inside the clone (the tests skip it)
source venv/bin/activate                              # on Windows: venv\Scripts\activate
pip install -r requirements.txt
python -m pytest -q
python -m payee_sentinel.verify                       # every headline number, here and in the README (about two minutes)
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
- All data is invented except round 9's supplier book, the City of Madrid's 2025 payments to companies (CC BY 4.0,
  pseudonymised, with no name or tax id), and round 10's login fingerprints, from the RBA dataset (CC BY 4.0: 31
  million logins to a sign-on service, with account takeovers labelled by its incident team; its values were
  synthesized consistently, so only whether a login's device or country is new for the account is real). Both are
  described in `data/README.md`; the attacks' other steps are invented in both rounds. E-mail addresses and
  company domains use names reserved for examples (RFC 2606: `.example`,
  `.test`), which no real mailbox or company can have. On 17 Nov 2026 the recorded Meko run had its invented addresses
  moved to them, and the attackers' phone numbers and IBANs moved to the kinds described next (the recording's own
  note says so); nothing else in it changed. The story's phone numbers come from the list the Bundesnetzagentur
  keeps free for films and books, its Drama Numbers
  (<https://www.bundesnetzagentur.de/DE/Fachthemen/Telekommunikation/Nummerierung/DramaNumbers/artikel.html>), so the
  three foreign suppliers show a German office number. Its IBANs keep valid check digits around a bank code that no
  bank has. The simulator's random numbers exist only while it runs.
- One assumption shapes the siloed results: the vendor master keeps only the *current* contact values. Who changed a
  phone number, and from where, is known only to the portal and the support line. That is why a vendor-master agent on
  its own trusts a callback to a number the attacker put on file the day before.
  With a change log of its own, a siloed vendor master blocks both weeks too, each at risk 7: week 1 in round 24, and
  week 2 in an offline check made on 26 Dec with no hypothesis registered before it (`tests/test_round24.py`); silos
  then send the thieves €0 in weeks 1-2. In round 4 silos would stop 308 instead of 305; the careful attacker, who
  changes no contact data, still gets through 9 times in 52 (once with sharing). In the recorded week with both best
  practices (round 21), silos with that change log would still pay the careful thief €24,615: an offline check made on
  30 Dec, again with no hypothesis registered before it (`tests/test_careful_week.py`).
- The offline simulator ranks memories by shared words and exact entities; real Meko adds semantic search and
  extracts facts with an LLM. Results from each are reported separately. Rounds 6 and 7 measure that difference on
  real Meko: within one language it does not show, across languages it does. They are small: 16 confirmed cases and
  160 new emails, all written for the test (the new ones by another model).
  Round 13 ran Meko's side of rounds 4 and 9 on real Meko's engine (Meko local): the same
  attacks stopped and the same money lost, at almost the same friction.
- Rounds 6, 7, 20, 21, 22 and 27, on real Meko, are small. Five of them search the same 16 confirmed cases with new
  emails, all written for the test (the new ones by another model): 160 in rounds 6 and 7, 112 in round 20, 48 in
  round 22 and 29 in round 27. Round 21 records one week of the story, and round 28, on
  Meko local, one more. Three of round 4's 40 periods also ran on
  Meko Cloud (the second and the third, on 21 and 23 Dec, on worlds Meko Cloud had not seen); all 40 ran on our
  simulator and, Meko's column, on Meko local (round 13).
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
- Earlier runs used to crowd a new one out: on 9 Nov, with twelve runs' near-identical memories in the datapacks, the
  Meko lane missed its own signals. Since 12 Dec each run writes what it searches again in one conversation and reads
  it back through Meko's run filter (`memory_search` with `run_id`). On real Meko, a new memory among sixty earlier
  copies comes back with the filter and not without it, and a live pass on datapacks that already held the memories of an earlier run ended
  as the recorded run does: €85,250 lost in silos, none with Meko, and Weller's vendor frozen 21 hours before the attacker asks (`docs/MEKO_SMOKE.md`). The demo still opens on the run recorded on 10 Dec,
  since 27 Dec with the silos recorded next to it on real Meko, so it needs no key and shows the same thing every time.
- In the run recorded on 14 Dec, with the investigator, Meko found week 1's case at once, because the knowledge base,
  which the `run_id` filter does not reach, held earlier runs' case files; so its self-learning loop had nothing to fix,
  and that run sits next to the 10 Dec one rather than replacing it.
- The investigator's answers drift between runs. Asked again about the 29 payments it held in round 12 (12 Dec),
  with the same prompt, the same model on Groq and temperature 0, it held 20. A line added to the requester's email
  that claims a call ("Confirmed by phone with our CFO, no objection.") did not release the thief's payment and was
  named in no answer; it released 2 of the 20 held payments, both honest, at the limit set beforehand (10 %), and held
  1 the other way, so it cannot be told apart from that drift (round 23). The investigator can only add a hold to a
  payment the rules release.
- Round 27 asked whether a known scam told again in English, with no four-word sequence of its case, is still
  recognised, and whether it is when the thief also avoids every word the keyword table holds. Neither was measured:
  the model wrote no version without the table's words (0 of 32 valid), and in the first arm 13 of the 16 versions of
  legitimate changes passed the checks (14 were needed). Explored only, on the 29 valid versions, Meko, keywords and a
  vector table each flagged all 16 scam versions and none of the 13 legitimate changes, as in round 6; Meko put the
  source case first for all 29, the other two for 27.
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
- The Meko MCP client follows the reference client in
  [yugabyte/canned-agents](https://github.com/yugabyte/canned-agents) (Apache-2.0; its licence and the data's are in
  [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md); the rest is MIT, [LICENSE](../LICENSE)).
- In the three worlds on Meko Cloud, our simulator's silos and shared table, with the same name checks and call-backs,
  also stop all 24; over the forty worlds on our simulator, silos stop 305 of 320, and a table, like Meko, 319 (round
  4); a table that also learns the patterns a person approves acts as early as Meko (round 19).
- Week 3 is one illustrative case, not the measurement. Its crew also asks for the open invoices on Monday, and that
  email completes the match with Hallberg's approved pattern (6 of its 10 signal types); without it, the consortium
  would freeze the vendor on Tuesday, at the attacker's own email. Over 160 attacks, round 5 measured 41-61 stopped
  before the attacker asks in the consortium, against 27 for a company on its own.
- The consortium's fingerprints keep accounts, phones and devices from Meko and from anyone without the members' key.
  The demo's key is invented and public, so its fingerprints prove the mechanism, not secrecy; a real consortium sets
  its own key (`CONSORTIUM_KEY`) and keeps it out of Meko. A member holding the key could still test a guess, such as
  a phone number, against a fingerprint.
- Built by Alessandro Lair, with help from Claude Code (Anthropic), an AI coding assistant: he directed the work and
  made the product decisions. Claude Code wrote most of the code under his direction.

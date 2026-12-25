# Payee Sentinel in detail

The [README](../README.md) is the short version. This page keeps the rest of what the README said until 12 Dec
2026, edited since with the later rounds and corrections: the key numbers in full, where each judging criterion is answered, how Meko is used, why it
matters, the demo's story, every round, what is different and all the honest notes. How to run it is in the README.

**In one line:** agents that remember across channels, and across companies, stop a supplier-account takeover before the payment run. In our test on real Meko, 16 invented cases in English standing for ones an analyst confirmed, each rewritten once by another model (gpt-oss-120b) in seven languages, are recognised from the originals: **56 of 56** rewrites of the scams [93.6-100 %], with no false alarm on the 56 of legitimate changes, against 41 to 52 with 9 to 13 false alarms for keyword search. Every record the companies share in memory is signed, so a stolen Meko key cannot forge one (the demo's last step tries). The other measurements are under [Key numbers](#key-numbers); what they do not prove yet, under [Honest notes](#honest-notes).

**The scam in one sentence:** a thief takes over a supplier's account on your supplier portal, changes its email and
phone, and asks you to pay a new bank account. You know the supplier, so nobody doubts it, and each clue lands in a
different system, so nobody sees the whole picture. Supplier impersonation happens for real: Facebook and Google paid
about $120 million to a man posing as Quanta, one of their suppliers, with fake invoices
([The Register, 2019](https://www.theregister.com/2019/12/20/facebook_google_hacker_five_years/)).

**Where it sits:** on the side of the company that pays, not the bank. A bank sees a payment once it has left; Payee
Sentinel watches the supplier's account, the inbox and the vendor master, and stops a bank-detail change before the
payment run releases the money. With a model key it can also warn the real supplier, who may not know a thief is in
its account: the model drafts the warning, code addresses it to the contact on file from before the takeover, never to
the new one, and a person sends it.

## Key numbers
| What | Result | Source |
|---|---|---|
| The problem | **$2.77 billion** in business email compromise losses reported to the FBI's IC3 in 2024 | FBI IC3, *2024 Internet Crime Report* (link below) |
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
| The demo, weeks 1-2 | Agents in silos send **€85,250** to the attackers; the same agents sharing memory in Meko send **€0**. Neither lane checks the payee's name with the bank (Verification of Payee), the clerk calls today's number on file, not the one from 60 days earlier, and the siloed vendor master keeps no change log (with one, silos would block week 1 too: round 24, which did not run week 2): the fair comparison, with the first two, is round 4 | the app; `tests/test_app.py`, also on the runs recorded on real Meko (9 Nov, 30 Nov, 3 Dec, 6 Dec, 9 Dec and 10 Dec 2026) |
| The demo, week 3 | Another company of the consortium freezes the vendor **21 hours before** the attacker asks for new bank details | the app; `tests/test_app.py`, also on the runs recorded on two real Meko accounts (3, 6, 9 and 10 Dec 2026) |
| A careful thief against both best practices, one recorded week (round 21) | With Verification of Payee and call-backs to the number on file 60 days earlier in both teams, a thief writing from the supplier's own mailbox, with an account in the supplier's own name, gets **€24,615** from agents in silos (on our simulator) and **€0** from agents sharing memory in Meko (on real Meko), which hold the payment at risk 7; one week and one attack, chosen by a rule before the run, the clerk's lapse included (round 4 measures how often) | `docs/RESULTS.md`; the demo replays it (`recordings/careful/`) |
| A doubt near a confirmed scam, on emails told without their channel (round 22) | On 48 new emails in German, French and Italian, Meko's nearest case flags all 24 scam versions [85.75-100 %] with no false alarm [0-14.25 %], so a rule for the doubtful ones adds nothing and costs one call in 24: it failed and stays off | `docs/RESULTS.md` |
| What Meko adds over a table, on real Meko (round 20; in English, rounds 6-7) | 16 cases confirmed in English, each rewritten once by another model (gpt-oss-120b) in German, Spanish, French, Italian, Dutch, Polish and Portuguese: Meko recognises **56 of 56** rewrites of the scams [93.6-100 %], with no false alarm; keyword search (a full-text table) 41 to 52, with 9 to 13 false alarms (41 and 9 as pre-registered: it keeps one-letter words, which match a Polish company form in one legitimate case; 52 and 13 without them); an exact table of accounts, phones and names, none. In English, keyword search does as well as Meko | `docs/RESULTS.md` |
| A fair comparison, 320 attacks (round 4) | With best practices in every lane, silos stop 305; a shared table and Meko both stop 319, Meko 1.4 steps earlier on average (in hours: a median of 5, a mean of 56; a shared table that also learns what a person approves acts as early, round 19); money lost falls from €710,176 to **€12,535**, at about 4 frictions per six-week period | `docs/RESULTS.md` |
| A consortium, 160 attacks (round 5) | **41-61** stopped before the attacker asks for new bank details, against 27 for a company on its own | `docs/RESULTS.md` |
| The consortium under attack, 160 attacks (round 8) | With one member's Meko key stolen and nothing signed, forged revocations cut those early stops from 61 to **34** and €55,661 is lost; with every shared record signed (Ed25519, keys kept out of Meko): **61**, €0, and **0 of 373** forged records acted on | `docs/RESULTS.md` |

Rounds 1-5 and 8 use invented data on the offline simulator of Meko; round 9 runs the same simulator on a real payer's supplier book (the City of Madrid's 2025 payments, CC BY 4.0, pseudonymised); round 10 adds real login fingerprints (the RBA dataset, CC BY 4.0), round 11 gives the attackers a crew that learns from what stopped it, round 12 adds an investigator (gpt-oss-120b on Groq) and round 14 lets the ledger choose the call-back's number; rounds 6, 7 and 20 ran on real Meko (round 20 is round 7's test again, in seven languages), round 13 runs rounds 4 and 9 again on real Meko's engine (Meko local), round 15 sets a plain vector table against Meko on round 7's emails, round 16 counts that recognition in euros against a careful crew, with each engine's verdicts, and round 17 plays
round 11's crew on the same attempts in every lane, next to a crew that has read this repository. Hypotheses were
written before each run, and the ones that failed are reported too.

## Where each judging criterion is answered
| Criterion | Where to look |
|---|---|
| Use of Meko (30 %) | [How Meko is used](#how-meko-is-used): every part of the context, from conversations to decision traces, the self-learning loop, Postgres inside a datapack, and a datapack shared by two Meko accounts. Feature by feature, with the code: `docs/MEKO_USAGE.md` |
| Impact and usefulness (25 %) | [Why it matters](#why-it-matters): the losses, and where the product sits (with the company that pays) |
| Technical execution (20 %) | [What is measured](#what-is-measured): twenty-seven rounds, hypotheses written before each run, failures included. The public demo replays real Meko; the tests run on every push (GitHub Actions). How the pieces fit: `docs/ARCHITECTURE.md` |
| Innovation (15 %) | [What is different](#what-is-different) |
| Presentation (10 %) | The slides: [docs/Payee_Sentinel_presentation.pdf](Payee_Sentinel_presentation.pdf). The live demo, a guided story in three weeks ([The demo](#the-demo)); nine walkthroughs of decisions and of Meko's self-learning loop, rebuilt from their traces, in `docs/TRACES.md` |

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

## Why it matters
Redirecting a supplier's payments is one of the costliest frauds companies face, and it is the case this project
models (a vendor's account taken over, then a request to pay a new IBAN):
- **$2.77 billion** in business email compromise losses reported to the FBI's Internet Crime Complaint Center in
  2024, across 21,442 complaints: the second-costliest crime type, after investment fraud (FBI IC3, *2024 Internet
  Crime Report*, https://www.ic3.gov/AnnualReport/Reports/2024_IC3Report.pdf).
- **79 %** of 521 respondents said their organisations were victims of attempted or actual payments fraud in 2024;
  business email compromise was the No. 1 avenue (63 %), and **vendor-imposter fraud** was cited by 45 %, up 11
  points (AFP, *2025 Payments Fraud and Control Survey*, press release of 15 April 2025, https://www.financialprofessionals.org/about/learn-more/press-releases/Details/survey-79-percent-of-organizations-were-victims-of-attempted-or-actual-payments-fraud-activity-in-2024).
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
prevent. Each was checked at its source on 11 Nov 2026, and the two cases on 6 Dec 2026.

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

All twenty-seven rounds, with their failed hypotheses and the corrections made after independent reviews, are in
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
- The offline simulator ranks memories by shared words and exact entities; real Meko adds semantic search and
  extracts facts with an LLM. Results from each are reported separately. Rounds 6 and 7 measure that difference on
  real Meko: within one language it does not show, across languages it does. They are small: 16 confirmed cases and
  160 new emails, all written for the test (the new ones by another model).
- Earlier runs used to crowd a new one out: on 9 Nov, with twelve runs' near-identical memories in the datapacks, the
  Meko lane missed its own signals. Since 12 Dec each run writes what it searches again in one conversation and reads
  it back through Meko's run filter (`memory_search` with `run_id`). On real Meko, a new memory among sixty earlier
  copies comes back with the filter and not without it, and a live pass on datapacks that already held the memories of an earlier run ended
  as the recorded run does: €85,250 lost in silos, none with Meko, and Weller's vendor frozen 21 hours before the attacker asks (`docs/MEKO_SMOKE.md`). The demo still opens on the run recorded on 10 Dec,
  so it needs no key and shows the same thing every time.
- The Meko MCP client follows the reference client in
  [yugabyte/canned-agents](https://github.com/yugabyte/canned-agents) (Apache-2.0).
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

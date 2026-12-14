# Payee Sentinel

Accounts-payable agents that share what they see through [Meko](https://mekodata.ai), so that a takeover of a
supplier's account is stopped before the money leaves. Built for ContextCon: Remember Everything (theme 03,
"Remember the Attacker").

**The scam:** a thief takes over a supplier's account on your supplier portal, changes its email and phone, and asks
you to pay a new bank account. You know the supplier, so nobody doubts it, and each clue lands in a different system,
so nobody sees the whole picture. Payee Sentinel works for the company that pays: every channel has an agent that
writes what looks risky to shared memory in Meko, and the agents that change bank details or release payments search
that memory first, so the change is stopped before the payment run releases the money.

**Live demo:** <https://payee-sentinel.streamlit.app>, no sign-in and no key. It replays, call by call, a run recorded
on real Meko on 10 Dec 2026: agents in silos send **€85,250** to the attackers and the same agents sharing memory in
Meko send **€0** (neither lane checks the payee's name with the bank; the fair comparison is round 4, below), and in
week 3 another company of the consortium freezes the vendor **21 hours before** the attacker asks for new bank
details. A second recording, of 14 Dec, sits next to it in the sidebar: in week 2 an investigator model reads a
doubtful payment, and the payment's decision trace keeps its verdict, the memories it read in Meko and the SQL the
ledger ran on Postgres in Meko. Its tab «What Meko recorded» counts Meko's calls and tokens and prices the run's
model calls at Groq's list price: **$0.0030** for the five of 10 Dec. If it shows Streamlit's sleeping page, press **Yes, get this app back up!** and give it about a minute.

**Why Meko, and not a shared table?** With best practices in every lane, a shared table stops as many attacks as Meko
(319 of 320, round 4); the one both miss is a careful thief in the supplier's real mailbox. Meko recognises a known
scam told again in another language (31 of 32 on real Meko, against 21 for keyword search and none for an exact table,
rounds 6-7). Against a careful crew that tells confirmed English scams again in German and Spanish, that is worth
money: in 75 periods the shared table lets **€370,107** through and Meko, with real Meko's verdicts on those emails,
**€0**, at the same friction (round 16). A plain vector table also lets nothing through, at 0.5 more frictions per
period; Meko local as it ships, with an English embedding model, lets €222,441 through. Meko also acts earlier: about
56 hours before the shared table in round 4.

## Key numbers
| What was tested | Result | Ran on |
|---|---|---|
| A known scam sent again by a new crew, in German or Spanish (rounds 6-7) | Meko recognises **31 of 32** from cases confirmed in English, with no false alarm; keyword search 21, with 8 false alarms; an exact table of accounts, phones and names, none. In English, keyword search does as well as Meko | real Meko |
| 320 attacks, with best practices in every lane (round 4) | Silos stop 305 and lose €710,176; a shared table and Meko both stop 319 and lose **€12,535**, Meko about 56 hours earlier, at about 4 frictions per six-week period | simulator |
| The City of Madrid's real 2025 suppliers, 320 invented attacks (round 9) | Meko stops **319** (silos with best practices, 309) and acts 2.8 steps before the theft, against 1.5 for a shared table | simulator |
| Rounds 4 and 9 again, with Meko's lane on real Meko's engine (round 13) | It stops **319 of 320** in both and lets through the same €12,535 and €12,030 as on the simulator, at 4.23 and 4.37 frictions per period (simulator: 4.20 and 4.33). It needed each supplier's memories in a case file of its own, a Meko conversation: a search ranked by meaning is no lookup | Meko local 1.20261210.0 |
| A consortium in which one member's Meko key is stolen (round 8) | Unsigned, the attacks stopped before the attacker asks fall from 61 to 34 of 160 and €55,661 is lost; with every shared record signed, **0 of 373** forged records are acted on and nothing is lost | simulator |
| A crew that learns from what stopped it (round 11) | Meko still stops 319 of 320 but lets €32,414 out over three replicates, where a shared table lets none: that hypothesis failed. Played on the same attempts in every lane (round 17), Meko and the table let out exactly the same, and Meko acts 1.5 steps earlier | simulator |
| A crew that has read our code and holds a supplier's company papers (round 17) | It gets paid whenever the clerk skips the call-back after a call in the supplier's cloned voice: 24 of 960 attempts and €2.96M per 40 periods, out of the shared table and Meko alike (silos: €6.21M). Its paid cases leave too little to learn from, so Meko does no better than the table: that hypothesis failed | simulator |
| An investigator, a model that reads the doubtful payments the rules release one point under a call-back (round 12) | In 40 new periods it holds the one attack the rules let through (€27,215), at 0.7 more holds on legitimate payments per period, for about $0.0017 of model time per period at Groq's list price; it can only ask a person to look | simulator + gpt-oss-120b |
| The number the clerk dials for the call-back, taken from the ledger instead of the simulator (round 14) | With the ledger's history, every result is the same as before. With today's vendor master only, the clerk reaches the attacker in all 86 exposed call-backs: silos stop 11 fewer and lose **€341,166** more, while Meko and a shared table still stop 319, at about 1.2 more frictions per period | simulator + ledger (SQLite, and Postgres in Meko for Meko's lane) |
| A plain vector table on round 7's emails (round 15) | multilingual-e5-small flags 30 of the 32 German and Spanish scams with 1 false alarm (Meko: 31 and 0), but puts the source case first for 59 of 64 emails against Meko's 63: that hypothesis failed, narrowly | ONNX on the CPU, against real Meko |
| A careful crew tells known scams again in German and Spanish, 600 attacks (round 16) | The shared table lets **€370,107** through; Meko, with the verdicts real Meko gave on those emails in round 7, **€0**, at the same 3.36 frictions per period. A vector table also €0, but at 0.51 more frictions per period (that hypothesis failed); keyword search €261,681; Meko local as it ships, with an English embedding model, €222,441 | simulator, with real Meko's verdicts, the vector table and Meko local |

All the attacks are invented; round 9's supplier book and round 10's login fingerprints are real data
(`data/README.md`). The simulator is our offline stand-in for Meko: it ranks memories by shared words and exact
entities, where real Meko adds semantic search; round 13 runs Meko's lane of rounds 4 and 9 on real Meko's engine (Meko local): the same attacks stopped and the same money lost, at almost the same frictions. The hypotheses that failed are reported too: round 1's learning loop
did not improve on shared memory, in English keyword search does as well as Meko (round 6), and against a crew that
learns Meko lets money out where a table lets none, while the red team adds nothing (round 11), and a plain vector
table comes within one flag of Meko on round 7's emails but ranks the source case first less often (round 15), and in
euros it ties Meko but at more frictions (round 16), and a crew that has read our code gets as much out of Meko as out
of a table, wherever the call-back is skipped (round 17). All seventeen rounds, with the hypotheses written before each
run:
[docs/RESULTS.md](docs/RESULTS.md).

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

## Where each judging criterion is answered
| Criterion | Where to look |
|---|---|
| Use of Meko (30 %) | [How Meko is used](docs/DETAILS.md#how-meko-is-used): every part of the context, from conversations to decision traces, the self-learning loop, Postgres inside a datapack, and a datapack shared by two Meko accounts. Feature by feature, with the code: [docs/MEKO_USAGE.md](docs/MEKO_USAGE.md) |
| Impact and usefulness (25 %) | [Why it matters](#why-it-matters), and where the product sits: with the company that pays, before the payment run |
| Technical execution (20 %) | Seventeen rounds in [docs/RESULTS.md](docs/RESULTS.md), hypotheses written before each run, failures included. The public demo replays real Meko; the tests run on every push (GitHub Actions). How the pieces fit: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| Innovation (15 %) | [What is different](docs/DETAILS.md#what-is-different) |
| Presentation (10 %) | The live demo, a guided story in three weeks ([The demo](docs/DETAILS.md#the-demo)); nine walkthroughs of decisions and of Meko's self-learning loop, rebuilt from their traces, in [docs/TRACES.md](docs/TRACES.md) |

## Run it
Python 3.12 (the versions in `requirements.txt` are the ones the tests ran on). No API key is needed: without one,
the demo replays the run recorded on real Meko and the measurement runs on the offline simulator.
```bash
pip install -r requirements.txt
python -m pytest -q
streamlit run app.py                                  # the demo: siloed agents vs Meko, then a consortium
python -m payee_sentinel.evaluate --seeds 1-5         # the measurement
```
How the public demo is deployed, and what must never go into its secrets: `docs/DEPLOY.md`.

## Honest notes
- Earlier runs used to crowd a new one out: on 9 Nov, with twelve runs' near-identical memories in the datapacks, the
  Meko lane missed its own signals. Since 12 Dec each run writes what it searches again in one conversation and reads
  it back through Meko's run filter (`memory_search` with `run_id`). On real Meko, a new memory among sixty earlier
  copies comes back with the filter and not without it, and a live pass on datapacks that already held the memories of an earlier run ended
  as the recorded run does: €85,250 lost in silos, none with Meko, and Weller's vendor frozen 21 hours before the attacker asks (`docs/MEKO_SMOKE.md`). The demo still opens on the run recorded on 10 Dec,
  so it needs no key and shows the same thing every time. In the run recorded on 14 Dec, with the investigator, Meko
  found week 1's case at once, because the knowledge base, which the run filter does not reach, held earlier runs' case
  files; so its self-learning loop had nothing to fix, and it sits next to the 10 Dec run rather than replacing it.
- Rounds 6 and 7, the ones on real Meko, are small: 16 confirmed cases and 160 new emails, all written for the test
  (the new ones by another model).
- The siloed results assume the vendor master keeps only the *current* contact values: who changed a phone number,
  and from where, is known only to the portal and the support line.
- Week 3 is one illustrative case, not the measurement; round 5 measured the consortium over 160 attacks.
- The Meko MCP client follows the reference client in
  [yugabyte/canned-agents](https://github.com/yugabyte/canned-agents) (Apache-2.0).
- The rest, from the invented phone numbers and IBANs to what the consortium's fingerprints do not hide:
  [docs/DETAILS.md](docs/DETAILS.md#honest-notes).
- Built by Alessandro Lair, with help from Claude Code (Anthropic), an AI coding assistant: he directed the work and
  made the product decisions.

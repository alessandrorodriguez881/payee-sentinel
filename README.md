# Payee Sentinel
**A thief takes over one of your suppliers' accounts and asks you to pay its next invoice into a new bank account. Payee Sentinel stops
that payment before the money leaves.** Each system of an accounts-payable team sees one clue (the supplier portal, the inbox, the
support line, the vendor master, the payment run); the agents share what each of them sees through [Meko](https://mekodata.ai). Built
for ContextCon: Remember Everything, theme 03 "Remember the Attacker" (account takeover), from the side of the company that pays.

**What Meko adds: it recognises a confirmed scam told again in other words.** Eight invented scams standing for
ones an analyst confirmed, each rewritten by another model in seven languages: real Meko recognised 56 of 56, with no false alarm on 56 rewrites of
honest changes, where keyword search found 41 to 52, with 9 to 13 false alarms, and an exact table none (round 20). A
small test: Meko searched only those 16 cases, and a plain vector table came close (54, with 1 false alarm). Against a
crew that keeps retelling known scams, a shared table let €370,107 through in 75 periods and Meko €0, at the same
friction (round 16, on our simulator with real Meko's verdicts; a vector table €0 too).

**Try it:** <https://payee-sentinel.streamlit.app>, no sign-in and no key (a scheduled job opens it about every 40 minutes; if
it ever sleeps, press **Yes, get this app back up!** and wait about a minute): a story in three weeks, recorded on real Meko,
where the agents sharing memory in Meko pay the thieves €0 and the same agents in silos, each in a Meko conversation of its own
(recorded on 27 Dec), pay €85,250 · **The slides:** [docs/Payee_Sentinel_presentation.pdf](docs/Payee_Sentinel_presentation.pdf)

![A 46-second tour, one idea per screen: Anna, who pays the invoices, calls to check new bank details, and the thief answers; every system gets an agent; Tuesday's bank change, paid in silos and blocked with shared memory; a person confirming the attack; the approved pattern freezing the next supplier, in German; a known scam retold in Polish, which basic keyword search and a vector table pay and Meko holds; 56 of 56 retold scams recognised; another company's supplier frozen 21 hours before the thief asks; the trace behind it; and what 320 invented attacks cost with and without sharing, with invented suppliers and with Madrid's real ones, and its price: about one honest bank change in five blocked until someone calls](docs/media/demo_tour.gif)
## The scoreboard
| What theme 03 asks for | Each agent in its own system | A shared table | Shared memory in Meko (row 1 on real Meko, rows 2-6 on our simulator; 4-6 also on Meko local, below) |
|---|---|---|---|
| A known scam rewritten by another model in seven languages (16 cases: 8 scams and 8 legitimate changes): recognised, of 56 | — | keyword search 41-52 (9-13 false alarms), an exact table none | **56** [93.6-100 %; by scam, 63.1-100 %], no false alarm |
| Money let through in 75 periods by a crew that keeps telling scams again | — | €370,107 | **€0** |
| Steps before the theft, on average | 1.34 | 1.51 | **2.88** |
| Attacks stopped before the theft | 305 of 320 | 319 of 320 | **319 of 320** |
| Money that reached the thieves | €710,176 | €12,535 | **€12,535** |
| False positives per six-week period of about 160 payments: honest payments held, changes blocked, suppliers frozen | **0** | 3.8 | 4.2 |

Row 1 ran on real Meko (round 20), and row 2 on our simulator with real Meko's verdicts (round 16). Rows 3-6 are round 4, on our offline
simulator of Meko: 320 invented attacks in forty six-week periods of about 1,400 events each (the theme asks for up to about 2,000;
Meko's 4.2 false positives a period are 0.3 % of them), with the same agents and the same name checks and call-backs (Verification of
Payee, and a call-back that follows the payment policy) in every column. Meko's column then ran all forty periods again on Meko's own
open-source engine, on the author's laptop ([Meko local](https://github.com/yugabyte/meko) 1.20261210.0; 31,606 calls, 11,090 of them
searches): the same 319 of 320 and €12,535, and 4.23 false positives a period (round 13). On row 3, a table that also learns what a
person approves acts as early (round 19). How each row was measured: [docs/DETAILS.md](docs/DETAILS.md#the-scoreboard-row-by-row).
## Why Meko, and not a shared table?
What Meko adds:
- **It recognises a known scam told again in other words:** 56 of 56 on real Meko, where keyword search finds 41 to
  52, with 9 to 13 false alarms, and a plain vector table 54, with 1 (round 20); in euros, round 16, above.
- **In the same service that holds every agent's signals, the approvals and the decision traces,** so each decision
  leads back to the memories it used ([docs/TRACES.md](docs/TRACES.md)).
- **Its self-learning loop.** Once a case is confirmed, the auditor reads Meko's search log, adds what was missing and
  asks Meko to replay the question: in the run recorded on 10 Dec, the one the demo replays, Nordwind's question went
  from low to high (best match 0.82) ([docs/MEKO_USAGE.md](docs/MEKO_USAGE.md)).
- **A datapack two companies share.** Thieves go from one company to the next: between 2013 and 2015, one fake supplier took more
  than $120 million from two ([US Department of Justice](https://www.justice.gov/usao-sdny/pr/lithuanian-man-sentenced-5-years-prison-theft-over-120-million-fraudulent-business)),
  Google and Facebook ([The Register](https://www.theregister.com/2019/12/20/facebook_google_hacker_five_years/)). In the demo's week 3, another company of the consortium,
  on a second Meko account (both the author's), reads what the first one confirmed there and freezes a supplier 21 hours before the thief asks for new bank details.
## How Meko is used
Meko is the one place for what would otherwise sit in separate stores: each agent's conversation and signals, the
patterns a person promoted to collective memory, every decision's trace, the confirmed case files in its knowledge
base, the payment ledger (Postgres inside a datapack; the public demo, with no key, runs the same schema on SQLite)
and a datapack two companies share. Feature by feature, with the code: [docs/MEKO_USAGE.md](docs/MEKO_USAGE.md).

**It runs for real on Meko Cloud.** Three of the measurement's forty six-week periods ran on Meko Cloud, on two Meko accounts (both the
author's), and each gave our simulator's result attack by attack: 24 of 24 attacks stopped before the payment run, €0 lost, 4 or 5 false
positives, and 6 to 8 attack patterns learned from what a person approved (round 13; an earlier run of the first period, on 16 Dec,
learned none). The tapes in `recordings/` hold 5,275 calls to real Meko, 1,364 of them searches, from 17 runs between 9 Nov and 27 Dec.
## Run it
Python 3.12 and no API key: without one, the demo replays the run recorded on real Meko and the measurement runs on our offline simulator.
In a virtual environment inside the clone (`python -m venv venv`, then `source venv/bin/activate`, or `venv\Scripts\activate` on Windows):
```bash
pip install -r requirements.txt
streamlit run app.py                     # the demo: agents in silos, then the same agents sharing memory in Meko
python -m payee_sentinel.verify          # every headline number, recomputed (about two minutes)
```
The tests, the MCP tool for an AI assistant (any MCP client), and the pilot's shadow run: [docs/DETAILS.md](docs/DETAILS.md#run-it).
## The limits
- The attacks are invented, and most rounds ran on our simulator, which ranks memories by shared words, not meaning.
- In the demo's story neither team checks the payee's name with the bank or calls the number from 60 days earlier, and the
  siloed vendor master keeps no change log; with one, silos block both weeks too.
- On real data: with the City of Madrid's 2025 suppliers (60 a period) and their real amounts (open data), on our simulator,
  silos stop 309 of 320 invented attacks and let €645,904 through; a table, like Meko, stops 319 and lets €12,030 through
  (round 9); on 87 real account takeovers (RBA login data, values synthesized), a device check sees 43 % and a memory of
  where each supplier logs in from sees 83 %, at 0.2 % of legitimate logins (round 10).
- In the three worlds on Meko Cloud, our simulator's silos and shared table, with the same name checks and call-backs,
  also stop all 24; over the forty worlds on our simulator, silos stop 305 of 320, and a table, like Meko, 319 (round 4);
  a table that also learns the patterns a person approves acts as early as Meko (round 19).
- The cost: 4.2 false positives per six-week period of about 160 payments (3.8 for a table, 0 in silos). About one
  honest bank change in five waits for an analyst's call (81 of 420; a table, 95), and so do 6.4 honest payments a
  period, not counted in the 4.2 (a table, 6.6); in silos, none.
- What still gets through: a patient thief inside the supplier's real mailbox, and a crew holding a supplier's own
  company papers whenever the clerk skips the call-back (rounds 4 and 17).

Every number in one table, where each judging criterion is answered, and all the honest notes: [docs/DETAILS.md](docs/DETAILS.md);
the twenty-seven rounds, with their hypotheses and the ones that failed: [docs/RESULTS.md](docs/RESULTS.md).

Built by Alessandro Lair, with help from Claude Code (Anthropic), an AI coding assistant: he directed the work and
made the product decisions. Claude Code wrote most of the code under his direction.

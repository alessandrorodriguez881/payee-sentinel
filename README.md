# Payee Sentinel
**A thief takes over one of your suppliers' accounts and asks you to pay its next invoice into a new bank account.
Payee Sentinel stops that payment before the money leaves.**

**[Open the demo](https://payee-sentinel.streamlit.app)** (in 30 seconds, the thief answers your call; then write your own scam, and real Meko answers) · **[Slides](docs/Payee_Sentinel_presentation.pdf)** ·
**[Meko, part by part, with its code](docs/MEKO_USAGE.md)** · **[Decisions, traced](docs/TRACES.md)** · **[Each judging criterion, answered](docs/DETAILS.md#where-each-judging-criterion-is-answered)**

![A 52-second tour, one idea per screen: Anna calls to check new bank details, and the thief answers; the same change, paid in silos and blocked with shared memory; the attack's pattern, approved by a person; a known scam retold in Polish, which Meko recognises; another company's supplier frozen 21 hours before the thief asks; a careful thief, and the next company he tries; and what 320 invented attacks cost, with the price of stopping them](docs/media/demo_tour.gif)

**The problem.** Anna pays the invoices. A supplier sends new bank details, so she calls to check, and the thief
answers: the phone number was changed the day before. The supplier portal and the inbox each saw part of it;
nobody saw it whole. Between 2013 and 2015, one fake supplier took more than $120 million from Google and Facebook
([US Department of Justice](https://www.justice.gov/usao-sdny/pr/lithuanian-man-sentenced-5-years-prison-theft-over-120-million-fraudulent-business);
names from [The Register](https://www.theregister.com/2019/12/20/facebook_google_hacker_five_years/)). In 2025, $3.05 billion lost to business email compromise, the category this fraud belongs to, was reported to the FBI ([its report](https://www.ic3.gov/AnnualReport/Reports/2025_IC3Report.pdf), page 26).

**The idea: remember the attacker, not the words.** Each accounts-payable system gets an agent, and the agents share
what they see through [Meko](https://mekodata.ai). What one catches and a person confirms, all remember, at this
company and the next. Built for ContextCon: Remember Everything, theme 03, "Remember the Attacker".
## The demo: three weeks, in silos and sharing
| What the thieves do | The same agents in silos | Sharing memory in Meko |
|---|---|---|
| **Week 1.** They change a supplier's phone number on Monday and its bank account on Tuesday | The change goes through | Blocked: the agents' clues add up |
| **Week 2.** They try another supplier, in German | The change goes through | Frozen at the first email, by the pattern a person approved |
| **Week 3.** They move on to another company | That company, alone, stops it once the request arrives | Frozen 21 hours before the request, by what the first company shared |
| **Money sent to the thieves** | **€85,250** | **€0** |
| **A week with every check in place.** Both teams check the payee's name and are told to call the old number. A careful thief writes from the supplier's own mailbox | **€24,615** sent to the thief | **€0**: the payment is held |
| **Then he tries another company,** as a new supplier with the same account. It has no history with him to check | That company, alone, sends him **€18,940** | **€0**: his new-supplier form is blocked, by what the first company confirmed |

Weeks 1 to 3 ran on real Meko on both sides (sharing on 10 Dec, silos on 27 Dec). The last two rows are a separate test, of
one invented thief. In the first, sharing ran on real Meko (18 Dec) and the silos on our simulator; the clerk calls the number
in his email, not the old one, and a change log would not help, because he changes no contact data. In the second, every team
ran on Meko's own open-source engine (31 Dec), and a shared list of accounts would stop him too. The demo replays every run,
with no sign-in and no key; if it sleeps, press **Yes, get this app back up!** and wait about a minute.
## Why Meko, and not a shared table?
**What Meko adds: it recognises a confirmed scam told again in other words.** Eight invented scams and eight honest
bank changes, each rewritten by another model in seven languages (round 20, a small test):

| | Scams recognised, of 56 | False alarms, of 56 |
|---|---|---|
| **Meko**, the live service | **56** | **0** |
| A plain vector table | 54 | 1 |
| Keyword search | 41 to 52 | 9 to 13 |

A vector table comes close; Meko does it in the same service that keeps every agent's signals, what a person approved, each
decision's trace and a datapack two companies share. Against a crew that keeps retelling known scams, a shared table let
€370,107 through in 75 periods and Meko €0, at the same friction (round 16, on our simulator with real Meko's verdicts; a
vector table €0 too).
## How Meko is used
| Part of Meko | What it does here |
|---|---|
| Conversations and memory | One conversation per agent; its signals are memories the others read before deciding |
| Datapacks | Signals, approved patterns, honest look-alikes and decision records, kept apart |
| Context search | Does this email read like a confirmed scam? Was this account in an earlier case? |
| Decision traces | One per decision, "allow" included, with the memories behind it |
| Learnings and collective memory | The auditor writes the attack's pattern, a person promotes it, every agent acts on it |
| Self-learning loop | The auditor adds what a weak question lacked, and Meko replays it: from low to high |
| Knowledge base and artifacts | The payment policy, the confirmed cases, a report per case |
| Postgres inside a datapack | The payment ledger (SQLite in the public demo) |
| A datapack two companies share | What one confirms protects the other, on two accounts, both the author's |

One run of the three weeks makes 242 calls to 16 of Meko's tools and endpoints, the ledger's queries apart. The tapes in
`recordings/` hold 5,275 calls to real Meko, 1,364 of them searches, from 17 runs between 9 Nov and 27 Dec. The pieces
in one diagram: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Who decides.** A fixed, published score lets a payment through, stops it or asks for a call. An AI model (gpt-oss-120b
on Groq) reads the emails and explains; it can ask a person to look, never release a payment.
## 320 invented attacks
| What theme 03 asks for | Each agent in its own system | A shared table | Shared memory in Meko |
|---|---|---|---|
| Steps before the theft, on average | 1.34 | 1.51 | **2.88** |
| Attacks stopped before the theft | 305 of 320 | 319 of 320 | **319 of 320** |
| Money that reached the thieves | €710,176 | €12,535 | **€12,535** |
| The same, with the City of Madrid's real suppliers and amounts | €645,904 | €12,030 | **€12,030** |
| False positives per six-week period of about 160 payments: honest payments held, changes blocked, suppliers frozen | **0** | 3.8 | 4.2 |

Every column has the same agents, name checks and call-backs, and the agents in silos remember their own clues for the same 30
days: all that changes is what they share. The table was measured on our simulator (rounds 4 and 9). **Then Meko's column ran on
Meko itself.** On its own open-source engine, each of the 320 attacks ended the same way (31,606 calls, round 13). **On Meko
Cloud**, three of the forty periods did too: 24 of 24 stopped, €0 lost. With a change log too, the silos stop 308 and lose
€550,525 (round 24).
## Run it
Python 3.12 and no API key: the demo replays recorded runs, and the measurement runs on our offline simulator. In a virtual environment inside the clone (`python -m venv venv`, then `source venv/bin/activate`, or `venv\Scripts\activate` on Windows):
```bash
pip install -r requirements.txt
streamlit run app.py               # the demo: agents in silos, then sharing memory in Meko
python -m payee_sentinel.verify    # every headline number, recomputed (about two minutes)
```
The tests, the MCP tool for an AI assistant and the pilot's shadow run: [docs/DETAILS.md](docs/DETAILS.md#run-it).
## The limits
- Anna, the attacks and the companies are invented, except Madrid's suppliers. Our simulator matches words, not meaning.
- In weeks 1 to 3 nobody checks the payee's name with the bank or calls the old number, and the silos keep no change
  log; with one, they block weeks 1 and 2 too. Without the thief's Monday email, week 3's freeze comes only when he asks.
- A shared table also stops 319 of the 320 and the careful thief's week and, once it learns what a person approves,
  acts as early as Meko (round 19). On our simulator, silos and a table also stop all 24 of Meko Cloud's attacks.
- The price: one or two calls a week to honest suppliers, for some 26 payments, as with a table. Every six weeks, that is the 4.2 false positives above and 6.4 payments that wait for a call. About one honest bank change in five is blocked until a person releases it (81 of 420; a table, 95; silos, none). In 54 of the 81 the supplier had just confirmed it on a number on file for 60 days, and one click releases it.
- Two thieves still get through: a patient one inside the supplier's real mailbox, and one with the supplier's own
  papers when the clerk skips the call-back (rounds 4 and 17).
- On real Meko, recall by meaning misses some scams the first time: 7 of our 20 test emails (keyword search, 7 too), and a German one from a supplier's own mailbox (16 Dec). It also held 1 of 8 honest emails. Confirmed once, it held all 10 retellings.

**Next:** a shadow run with an accounts-payable team ([the plan](docs/PILOT.md)); the demo's "Try your own files", under
"Meko and the results", already screens a company's own ERP exports. Every number, where each judging criterion is answered
and all the honest notes: [docs/DETAILS.md](docs/DETAILS.md). The twenty-eight rounds, failures included: [docs/RESULTS.md](docs/RESULTS.md).

Built by Alessandro Lair, with help from Claude Code (Anthropic), an AI coding assistant: he directed the work and
made the product decisions. Claude Code wrote most of the code under his direction.

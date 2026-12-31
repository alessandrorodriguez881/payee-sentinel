# The demo, in detail

docs/DETAILS.md keeps a short version of this page («What the demo shows»). This page began as the README's demo
text of 5 Dec 2026 and has been edited since, as the demo changed.

## The three weeks
The demo replays the same two weeks for two teams of agents with the same rules: week 1, a takeover of Nordwind
Logistik's supplier-portal account; week 2, the same crew on Bergmann Verpackung. After week 1 a person can promote
the confirmed attack pattern to Meko's collective memory, and week 2 shows what changes. Week 3 moves to Weller
Maschinenbau, another company of the same consortium: the crew comes back with a new device, address and phone but the
mule account of the Nordwind case. Weller runs the same agents twice, on its own and with what Hallberg's analyst
confirmed and a person approved (round 5's rule, the same weights). On its own it stops the attack at Tuesday's
callback, after the request; in the consortium, Hallberg's approved pattern freezes the vendor on Monday afternoon, 21
hours before the attacker asks for new bank details, and on Tuesday the mule account comes up with the trace of
Hallberg's decision. The consortium holds the patterns a person approved, the confirmed case files and the words of
each confirmed scam email, with fingerprints in place of every account, phone, device and email address, and the
fingerprints of the attacker's accounts, phones and devices (HMAC-SHA256 with a key the members keep out of Meko,
`payee_sentinel/fingerprint.py`): Weller fingerprints the account in its own request and finds it on the list, and the
account itself never leaves Hallberg. Week 3 runs on the same engine as weeks 1-2 when it is live or recorded, on two
Meko accounts (both the author's, made for the demo): Hallberg's account hosts the `consortium` datapack and shared it
with Weller's in Meko's portal (Share › Invite People, as a contributor), and Weller's consortium team works with
Weller's own key, in its own datapacks and in the shared one (Weller on its own, the comparison, stays on the
simulator, except in the replay the demo opens on, where it was recorded on real Meko on 27 Dec; see «Three engines»).
In a shared datapack a member's key lists and searches only what its own account wrote, and only the owner
may promote, which is how a memory reaches the other members on Meko. So each member writes what it shares with its
own key, Hallberg's account (the owner) promotes it, and Weller reads the promoted records, each with its fields at
the end of its text (`Story._promote_shared`, `Story._consortium_hits`); the runs of 3 and 6 Dec read the datapack's
listing, which then still returned every member's memories. The run recorded on 10 Dec holds all three weeks, so the
public replay shows week 3 as real Meko answered it: 69 of the 235 answers it recorded came from Weller's account.
Each member also signs each entry, pattern, scam email and revocation it shares with its own Ed25519 key, kept out of
Meko (`payee_sentinel/signing.py`), and a reader drops any whose signature does not verify against the public key of
the member it names (round 8's rule); the case files, uploaded as documents, are not signed. In the last step, "Forge
a revocation with a stolen key" writes a revocation in Hallberg's name with Weller's Meko key, as a crew that stole it
would, and the case stays on the list. The run recorded on 10 Dec is signed: on real Meko, all 12 records the members
shared verified, and its replay builds and checks the forged revocation in the app, with no new call to Meko.

## Three engines
Three engines answer the agents, and the side panel, which `?runs=1` at the end of the address shows, switches between them:
- **Replay of a recorded run** (the default when a recording exists): the answers real Meko gave in one run recorded
  on 10 Dec 2026 on emptied datapacks, call by call, with the model's answers too (gpt-oss-120b on Groq;
  `payee_sentinel/context/replay.py`). A visitor sees what real Meko and the model answered without a key and without
  spending the accounts' quota. That run had the same outcome as offline. After each confirmed case, once the auditor
  had added the case file, which starts with a card for the attacker's account and one for its device, Meko's
  self-learning loop replayed the agent's weak question: Nordwind's went low → high (best match 0.82), Bergmann's
  mid → high (0.71 → 0.82) and, in Weller's account, Brenner's low → high (0.48 → 0.84). The runs of 9 Nov and 3 Dec,
  with the case file as one long section, went low → mid; on 30 Nov, with an older case file still in the knowledge
  base, mid → mid. The side panel also offers the run recorded on 14 Dec, where an investigator model reads a doubtful
  payment, and two that follow a careful thief: his week against two teams that check the payee's name and call back,
  recorded on 18 Dec with the sharing team on real Meko and the siloed one on the simulator (round 21), and that week
  again followed by his try at a second company, as a new supplier, recorded on 31 Dec with every team on Meko local,
  Meko's own open-source engine, on a laptop (round 28). `docs/TRACES.md` is generated from the replay the demo opens
  on: the run of 10 Dec, with its silos of 27 Dec.
  Since 27 Dec the demo opens on the run of 10 Dec with the agents in silos, and Weller on its own, recorded next to it
  on real Meko (`recordings/silos/`, `python scripts/record_run.py --silos --weller-alone --real`, run once): the run of
  10 Dec's 235 recorded answers (242 calls to Meko) replay unchanged, and next to them the silos and Weller on its own made 117 calls to real Meko,
  each agent in a Meko conversation of its own that only it reads back, through Meko's run filter, in four datapacks
  the Meko lane does not read. The decisions are those of the simulator, €85,250 lost in silos and Weller on its own
  blocking the bank change on Tuesday 1 Dec at 15:40, and each of their 22 memory searches returned only its own
  conversation's memories (docs/RESULTS.md, «The silos on real Meko»).
- **Offline simulator** (`payee_sentinel/context/local.py`): the same calls in memory, with no key.
- **Real Meko, live**: with a `MEKO_API_KEY` in `.env` (see `.env.example`). `python scripts/meko_smoke.py` checks
  every Meko feature used here against the real service, and `python scripts/record_run.py --real` records a new run
  into `recordings/` (do it once, on empty datapacks).

## A language model (optional)
With a free Groq key (`GROQ_API_KEY`, model `openai/gpt-oss-120b`) or an Anthropic key (`ANTHROPIC_API_KEY`, Claude
Opus 5.5), the model reads each email for the Meko lane's inbox agent, quoting the words behind every red flag, and
explains the auditor's decision in plain words. Quotes not found in the email, flags whose reason adds an account,
amount or date the email does not give, and sentences citing a memory or a number the trace does not hold, are dropped
in code: a missing detail is rejected, never supplied. The model's flags carry no weight, so the decisions stay those
of the measured rules (`payee_sentinel/reader.py`). Without a key nothing changes. A run recorded with a key keeps the
model's answers next to Meko's, so the public replay shows them with no key: the run recorded on 10 Dec used
gpt-oss-120b on Groq. `python scripts/token_table.py --groq` measures what gpt-oss-120b on Groq reads to explain the
demo's decisions with and without Meko, and what Groq bills for it (`docs/TOKENS.md`, run once on 23 Dec); without
`--groq` it uses Claude and needs the Anthropic key. `python scripts/token_table_meko.py` writes the same traces from
Meko Cloud's own answers, with the second account's key (run once on 23 Dec; `--dry-run` uses the simulator).

How the public demo is deployed, and what must never go into its secrets: `docs/DEPLOY.md`.

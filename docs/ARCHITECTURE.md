# Architecture

Payee Sentinel is a team of accounts-payable agents that share what they see through Meko, so that a vendor-account
takeover is stopped before the money leaves. The money decisions are rules in code, each fixed before the first
evaluation that used it (`payee_sentinel/agents.py`). Meko holds everything the agents learn, why each decision was taken, and the company's
own records. Feature by feature, with the code that uses each: `docs/MEKO_USAGE.md`.

## The pieces

```mermaid
flowchart LR
    subgraph sources[What happens at the company]
        portal[Supplier portal: logins, resets, contact changes]
        mail[Emails to accounts payable]
        phone[Support line]
        bank[Bank-change requests and callbacks]
        run[Weekly payment run]
    end
    subgraph agents[Agents]
        PA[Portal agent]
        IA[Inbox agent]
        SA[Support agent]
        VM[Vendor-master agent]
        PAY[Payments agent]
        AUD[Auditor agent]
        AN((Analyst, a person))
    end
    subgraph meko[Meko]
        SIG[(sentinel-signals, the risk signals)]
        PAT[(sentinel-patterns)]
        LEG[(sentinel-legit)]
        AUDP[(sentinel-audit, decisions and traces)]
        PG[(Postgres ledger in AMP, records with trace ids)]
        CON[(consortium)]
    end
    portal --> PA
    mail --> IA
    phone --> SA
    bank --> VM
    run --> PAY
    PA & IA & SA & VM & PAY --> SIG
    SIG -- read before acting --> VM
    SIG -- read before acting --> PAY
    VM -- context_search --> PAT
    VM & PAY --> AUDP
    VM & PAY --> PG
    AN -- confirms a case --> AUD
    AUD -- pattern candidate, case file --> PAT
    AN -- promotes --> PAT
    AN -- legitimate look-alikes --> LEG
    AUD -- explains from traces --> AUDP
    CON -. week 3, what other members confirmed .-> VM
    SUP[The real supplier, at its contact on file before the takeover]
    AUD -. with a model key, a drafted warning a person sends .-> SUP
```

| Piece | What it does | Code |
|---|---|---|
| **Channel agents** | The portal, inbox, support and vendor-master agents each watch one channel and write what looks risky as a weighted signal (`memory_add` in `sentinel-signals`). | `agents.py` |
| **Decisions** | Before an action that matters, an agent searches Meko for the vendor's signals of the last 30 days and adds up their weights, each signal type once. The vendor-master agent blocks a confirmed bank change at risk 6 or more, and rejects one the vendor denies when called back. The payments agent holds a payment at risk 7 or more, and asks for a call to the number on file 60 days earlier at risk 4 or more after a recent bank change. | `agents.py` (`BLOCK_BANK_CHANGE_AT`, `HOLD_AT`, `STEP_UP_AT`) |
| **Approved patterns** | When the analyst confirms an attack, the auditor writes the signal types the vendor showed as a pattern candidate. A person promotes it (`POST /promote-memories`), and it becomes collective memory. A vendor whose signals then cover at least 60 % of an approved pattern, with 3 or more types in common, is frozen before anyone asks to change its bank details. Learning v2 also remembers the legitimate look-alikes the analyst confirmed (`sentinel-legit`) and does not freeze for them. | `agents.py` (`Agent._check_patterns`, `Memory.learned_match`) |
| **Decision traces** | Every decision, allow included, is a conversation turn in Meko with its reasoning, its plan and its metadata: the query, the datapack and the ids of the memories behind it. The same decision goes into `sentinel-audit` as a record the auditor can search. | `lane.py` (`Lane._decision`) |
| **The analyst** | A person. Confirms or clears what an agent stopped by calling the vendor on the number on file 60 days earlier, which is an *as of* query on the ledger. Closes the case in memory and decides what becomes collective memory. | `lane.py` (`Lane.review`), `story.py` (`Story.promote`) |
| **The auditor** | Explains a decision from its trace, quoting the policy behind the rule from the knowledge base. Saves the case report as an artifact. Runs Meko's self-learning loop: finds the vendor-master agent's weak question in Meko's search log, adds the confirmed case file to the knowledge base and asks Meko to replay the question. | `story.py` (`Story.explain`, `Story.self_learning`) |
| **The ledger** | The system of record, in a Postgres cluster inside `sentinel-audit` (Meko AMP): vendors, vendor_history, bank_changes and payments. Every record a decision writes carries that decision's trace id. Where the database cannot be reached, the same schema runs on SQLite. The replay runs on SQLite and shows the queries its run recorded on Meko's Postgres (`recordings/ledger/`, from `scripts/record_ledger.py`). | `ledger.py` |
| **The consortium** (week 3, round 5) | A `consortium` datapack in one member's Meko account (in the demo, Hallberg's), shared with the other members' accounts by invitation (Meko's Share › Invite People, as contributors). Each member writes what it shares with its own key, the member that hosts the datapack promotes it, and every member reads the promoted entries with its own key, each carrying its fields at the end of its text; its other datapacks stay out of the others' reach. On Meko a member (contributor) lists and searches only what its own account wrote and may not promote; promotion, by the datapack's owner or a maintainer, is how a memory reaches the others (since 9 Dec; the runs of 3 and 6 Dec read the datapack's listing, which then returned every member's memories). It holds the fingerprints (HMAC-SHA256 with a key the members keep out of Meko) of the account, phone and device of every attack an analyst confirmed, each with the trace of the decision behind it; the values themselves never leave the company that confirmed them. It also holds the attack patterns a person approved, which each member copies into its own collective memory; the confirmed case files, with fingerprints in place of every account, phone, device and email address (the member's and the supplier's names stay, so the reader can judge the case); and the words of each confirmed scam email, masked the same way, which each member's inbox agent recalls by meaning. When the fingerprint of a value its own systems logged is on the list, the agent that sees it adds `consortium.known_infrastructure` (+6). A member can take a case back with a revocation record; nothing is deleted. Each member signs each entry, pattern, scam email and revocation it shares with an Ed25519 key kept out of Meko (the case files, uploaded as documents, are not), and a reader drops any record whose signature does not verify against the public key of the member it names (round 8), so a stolen Meko key cannot speak for a member (`Story.forge_revocation`). In the demo, Weller is a Meko account of its own when live or recorded with a second key, and a second simulated account offline. | `story.py` (`Story._publish`, `Story._subscribe`, `Story._consortium_hits`), `lane.py` (`Lane._check_known`), `fingerprint.py`, `signing.py`, `evaluate.py` (`run_consortium`) |
| **Recall by meaning** (rounds 6, 7 and 20) | The auditor keeps the words of every bank-change email the analyst judged, legitimate changes and confirmed scams (`case_email` memories in `sentinel-audit`). When an email asks for new bank details, the inbox agent runs one `context_search` with the email as the query; if the nearest judged email is a confirmed scam, it adds `memory.like_confirmed_scam` (+3), naming the case. Measured on real Meko in round 20, on 16 cases confirmed in English, each rewritten once by another model (gpt-oss-120b) in seven languages: 56 of 56 rewrites of the scams recognised [93.6-100 %], with no false alarm on the 56 of legitimate changes (keyword search: 41 to 52, with 9 to 13 false alarms). | `agents.py` (`Memory.remember_case`, `Memory.like_confirmed`, `InboxAgent`) |
| **A language model** (optional) | With `GROQ_API_KEY` (gpt-oss on Groq, free) or `ANTHROPIC_API_KEY` (Claude Opus 5.5), the model reads each email for the Meko lane's inbox agent, quoting the words behind every red flag, and explains the auditor's decision in plain words. It also drafts a warning to the real supplier: code addresses it to the contact on file from before the takeover, never to the new one, drops any sentence holding an email, phone, web address or bank account, and a person sends it. Quotes not found in the email, flags whose reason adds an account, amount or date the email does not give, and sentences citing a memory or a number the trace does not hold, are dropped in code: a missing detail is rejected, never supplied. Claude's flags carry no weight, so the decisions stay those of the measured rules. Token use goes to Meko (`track_token_usage`). Without a key nothing changes. | `reader.py`; the warning, `story.py` (`_model_warns_supplier`) |
| **Asked from outside** (MCP) | An assistant, or an ERP through any MCP client, asks `check_bank_change` before new bank details are applied. The server (JSON-RPC over stdio) runs the vendor-master and payments agents' own code on a read-only view of their memory: the supplier's signals of the last 30 days, the analyst's resolutions, the freeze decisions in `sentinel-audit` and the approved patterns, as of the moment asked. It answers block, hold, call back first or apply, with the risk, the signals and the ids of the memories behind it, and writes nothing. Without a key it reads the memories real Meko returned in the recorded run; with one, real Meko. | `bank_check.py`, `mcp_server.py` |

## One decision, end to end

```mermaid
sequenceDiagram
    participant P as Portal agent
    participant I as Inbox agent
    participant V as Vendor-master agent
    participant M as Meko
    participant A as Analyst
    P->>M: memory_add (new device abroad, password reset, phone changed)
    I->>M: memory_add (freemail sender, bank-change email)
    V->>M: context_search ("has this account appeared in an earlier case?")
    V->>M: memory_search (the vendor's signals, 30 days)
    M-->>V: signals from every agent
    V->>V: at the callback, risk = sum of weights, block at 6 or more
    V->>M: conversation turn with reasoning, plan, query and memory ids (the trace)
    V->>M: decision record in sentinel-audit, ledger row with the trace id
    A->>M: attack confirmed (resolution), pattern candidate promoted to collective memory
```

The next time a vendor shows the same steps, the approved pattern freezes it as soon as the match is complete. In the
demo, in week 2 that is at the email that asks for new bank details, before the change reaches the vendor master. In
week 3, at another company of the consortium, it is at the reconnaissance email on Monday, 21 hours before the
attacker asks.

## Three ways to run it

| Engine | What answers the agents | When |
|---|---|---|
| Offline simulator | `context/local.py`: the same calls in memory, ranking by shared words and exact entities | No key; tests; the measurements |
| Replay | `context/replay.py`: the answers real Meko (or, in round 28's run, Meko local) gave in one recorded run, in order, refusing any call that was not recorded next | The public demo |
| Real Meko, live | `context/meko.py`: MCP (JSON-RPC over HTTP) for the tools, REST for datapacks, learnings, promotion and a datapack's memory listing | With `MEKO_API_KEY`, on empty datapacks |

Week 3, live or recorded with a second key (`MEKO_API_KEY_2`): Weller's consortium team runs in a Meko account of its
own and reaches the `consortium` datapack of Hallberg's account by its id (`Story.two_accounts`); both accounts' calls go
on one recording, each marked with its account. Hallberg's account, the datapack's owner, promotes every entry a member writes
there, and Weller reads the promoted entries (`promoted_list`), since on Meko a contributor lists and searches only its own memories and may not promote; the simulator follows the same roles. Recordings made before 9 Dec read the listing (`memory_list`), as they were recorded (`promoted_sharing`). With one key, both companies share one account, as recordings made
before 2-dec did. A recording says which (`consortium_on_meko`, `two_accounts`); one without week 3 keeps it on two
simulated accounts. `scripts/consortium_check.py` checks, before a recording, that the second key reaches the shared
datapack.

## Code map

| File | Role |
|---|---|
| `payee_sentinel/agents.py` | Signals, weights and thresholds; the channel agents; memory as seen through each mode. Since round 10 the portal agent also remembers the countries each supplier logs in from (`COUNTRY_MEMORY`; off for the as-built comparison) |
| `payee_sentinel/story.py` | The demo: three weeks, the lanes side by side, the analyst, the auditor and the consortium |
| `payee_sentinel/world.py` | The demo's invented world: the two companies' suppliers, the crew's accounts, phones and devices, and each week's chapters and events |
| `payee_sentinel/lane.py` | One team of agents (`Lane`): its memory, siloed or shared through Meko, its decisions and their traces, and what each step shows |
| `payee_sentinel/fingerprint.py` | What the consortium shares instead of accounts, phones and devices: their HMAC-SHA256 fingerprints |
| `payee_sentinel/scenario.py` | Synthetic worlds for the measurements: vendors, attacks and legitimate look-alikes. Round 9 draws the vendors, their amounts and their rhythm from a real payer's book instead (`load_book`, `data/madrid_2025_book.csv`, built by `scripts/build_madrid_book.py`). Round 10 gives the portal logins real fingerprints (`load_logins`, `data/rba_login_profile.json`, built by `scripts/build_rba_profile.py`) |
| `payee_sentinel/evaluate.py` | The measured rounds (pre-registered in `docs/HYPOTHESES.md`, results in `docs/RESULTS.md`), with hours and steps before the theft for every stopped attack; `--logins` and `--as-built` for round 10 |
| `payee_sentinel/ledger.py` | The ledger: Postgres in Meko AMP, or SQLite |
| `payee_sentinel/reader.py` | The model (gpt-oss on Groq, free, or Claude): reads emails and explains decisions, checked in code; records its answers for a replay |
| `payee_sentinel/play.py` | «Try to fool it», offline: a retold scam or an attack of the visitor's own, run in the measurements' lanes |
| `payee_sentinel/own_email.py`, `payee_sentinel/live.py` | «Try to fool it», live, only when the demo has a Meko key of its own: the visitor's email with every account, phone, address and link swapped for an invented one, Meko Cloud's verdict on it, and the email a visitor won with, remembered for that visit; with the limits that protect the account |
| `payee_sentinel/tokens.py` | The token table: what a model reads to explain the same decision with and without Meko, and what it is billed (gpt-oss-120b on Groq, run once on 23 Dec: `docs/TOKENS.md`; with Claude it needs an Anthropic key), and the same traces written from Meko Cloud's answers (`scripts/token_table_meko.py`, run once on 23 Dec) |
| `payee_sentinel/bank_check.py` | `check_bank_change`: the agents' rule asked as one question, on a read-only view of their memory (the recording, the simulator or real Meko), as of any moment of the story |
| `payee_sentinel/mcp_server.py` | The MCP server for an assistant or an ERP: `check_bank_change` and `list_suppliers` over stdio, with no dependency beyond the standard library |
| `payee_sentinel/context/` | The three engines behind one interface (`base.py`) |
| `payee_sentinel/knowledge/` | The company's payment policy and fraud playbook, uploaded to Meko's knowledge base (invented) |
| `app.py` | The Streamlit demo; it opens on the recorded real-Meko run (deployment: `docs/DEPLOY.md`) |
| `scenes.py`, `scenes/` | The demo's two scenes, Streamlit components: the first screen, where the visitor pays the invoices and the thief answers the call, and the one in «Try to fool it», where a known scam is told again in 56 emails. Every figure in them comes from the recordings, except the FBI's on the first screen (`tests/test_scenes.py`) |
| `scripts/` | Smoke test of real Meko, recording a real run, the trace walkthroughs of `docs/TRACES.md`, the token table, on Groq and on Meko Cloud, and the measured rounds that run as scripts (`scripts/round*.py`) |

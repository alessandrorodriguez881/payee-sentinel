# How Payee Sentinel uses Meko

**In short.**
- **Architecture:** the agents, Meko and the Postgres ledger inside it, in one diagram, with what each piece does:
  [ARCHITECTURE.md](ARCHITECTURE.md).
- **Tokens, as Meko estimates them:** in the run recorded on 10 Dec, the agents' 7 context searches got back 12,800 of
  the 61,000 tokens Meko estimated, 79 % fewer (`token_savings`), and each of the run's 5 model calls sent its tokens to
  Meko against the agent's conversation (`track_token_usage`; [DETAILS.md](DETAILS.md#key-numbers)).
- **Tokens a model reads, on Meko:** on 23 Dec the demo's five stops were read back from Meko Cloud: each search gave
  back every memory of its run, the agent kept the simulator's 41 signals, and Groq billed 4,553 input tokens for the
  five traces, against 6,288 for each supplier's raw records and 11,449 for all records ([TOKENS.md](TOKENS.md)).
- **Relevance:** on real Meko, 56 of 56 retellings (8 known scams × 7 languages, each rewritten by another model) were
  recognised, with no false alarm on the 56 retellings of honest changes, and Meko put the source case first for 111 of
  the 112 emails; a plain vector table found 54, with 1 false alarm (104 first), and keyword search 41, with 9 (52, with
  13, without one-letter words): [round 20](RESULTS.md#round-20-the-same-trick-in-seven-languages-on-the-second-account-run-on-2026-12-18-0533-0537-cet).

Meko is the only place the agents share anything. Each agent keeps its own conversation; what one agent learns reaches
another only through memory in a Meko datapack. This page maps every Meko feature to the code that uses it: the table
first, then a short section for each, with the dates, the figures and what did not go as planned. It says plainly what
the agents do not use themselves.

## Used by the agents today

| Meko feature | What Payee Sentinel does with it | Code |
|---|---|---|
| [Datapacks](#datapacks) | Four: signals, approved patterns, legitimate look-alikes, decision records. | [`agents.py`](../payee_sentinel/agents.py) |
| [Conversations](#conversations) | One per agent and one per run; each payment run starts with no history. | [`agents.py`](../payee_sentinel/agents.py) |
| [Decision traces](#decision-traces) | Each decision, allow included: reasoning, plan and the memories behind it. | [`lane.py`](../payee_sentinel/lane.py) |
| [Memory](#memory) | Each agent's risk signals, the analyst's verdicts and the decision records. | [`agents.py`](../payee_sentinel/agents.py) |
| [Memory search](#memory-search) | Before deciding, an agent reads what all agents saw about that supplier. | [`agents.py`](../payee_sentinel/agents.py) |
| [Learnings and promotion](#learnings-and-promotion) | The auditor writes the attack's pattern; a person promotes it. | [`story.py`](../payee_sentinel/story.py) |
| [Collective memory](#collective-memory) | A match with an approved pattern freezes bank details before any request. | [`agents.py`](../payee_sentinel/agents.py) |
| [Knowledge base](#knowledge-base) | The payment policy and fraud playbook the auditor quotes, and case files. | [`story.py`](../payee_sentinel/story.py) |
| [Artifacts](#artifacts) | Every case report; the same report gives the same hash. | [`story.py`](../payee_sentinel/story.py) |
| [Context search](#context-search) | In plain words: was this account or device in an earlier confirmed case? | [`lane.py`](../payee_sentinel/lane.py) |
| [Self-learning loop](#self-learning-loop) | After a case, the auditor adds what a question lacked; Meko replays it. | [`story.py`](../payee_sentinel/story.py) |
| [Postgres inside the context](#postgres-inside-the-context) | The payment ledger, with each decision's trace id. Public demo: SQLite. | [`ledger.py`](../payee_sentinel/ledger.py) |
| [Sharing context between companies](#sharing-context-between-companies) | Two accounts, one datapack: fingerprints, patterns, masked case files. | [`story.py`](../payee_sentinel/story.py) |
| [Memory, asked by the people's own tools](#memory-asked-by-the-peoples-own-tools) | Our own MCP tool: an assistant or ERP asks before bank details change. | [`mcp_server.py`](../payee_sentinel/mcp_server.py) |
| [Model tokens, counted in Meko](#model-tokens-counted-in-meko-run-on-real-meko) | Each model call's tokens go to Meko; a script reads Meko's own counts. | [`reader.py`](../payee_sentinel/reader.py) |

The run the demo replays, its three weeks on 10 Dec, made 242 calls to 16 of Meko's tools and endpoints
([its tape](../recordings/real-meko-2026-12-10-0df69c53.json)); the queries to Postgres are not among them.

The tools behind these features are on the live MCP server (57 tools on 9 Nov 2026, against 28 in the documentation we
read on 8 Nov). The self-learning ones were found by listing the server's tools; their descriptions say only
`context_search` calls count.

### Datapacks
**Meko:** REST `POST /datapacks`. **Code:** `agents.py`, `Memory.__init__`.

Four separate datapacks, as theme 03 suggests:
- `sentinel-signals`: raw risk signals and the analyst's resolutions;
- `sentinel-patterns`: attack patterns a person approved;
- `sentinel-legit`: legitimate look-alikes a person confirmed;
- `sentinel-audit`: decision records.

### Conversations
**Meko:** `conversation_create`. **Code:** `agents.py`, `Memory.conversation`, `Memory.new_session`;
`lane.py`, `Lane.run_payments`.

One conversation per agent. The payments agent starts a new one at every payment run, so it begins with no history and
must find what matters in memory.

Since 12 Dec, also one per run, holding what the run searches again (its signals, the analyst's resolutions, its
decisions and the emails a person judged), so that Meko's run filter can return that run's memories alone.

### Decision traces
**Meko:** `conversation_add_message` with `reasoning`, `plan` and `metadata`. **Code:** `lane.py`, `Lane._decision`;
`scripts/trace_walkthroughs.py`.

Every decision, allow included, is saved as a turn: a bank change applied, a payment released, a step-up call, a hold,
a block, a freeze. Each keeps its reasoning, its plan and the retrieval behind it: the query the agent ran, the
datapack and the ids of the memories it found.
- **In Meko's portal** these turns show as decision traces: opened on 16 Dec, the demo's week-1 block reads there with
  the agent's reasoning and its plan ([screenshot](media/meko_portal_trace.png)). The portal's own count, 23 memories
  gathered in its preprocessing, is not the 11 memory ids the agent's search returned, which the trace's metadata lists.
- **With the investigator model,** since 14 Dec, a payment it read also keeps its verdict, its reasons, the ids of the
  memories it read and the ledger's SQL with the rows each query returned (recorded on real Meko on 14 Dec,
  `recordings/investigator/`). The model can ask a person to look at a payment; it cannot release one.
- **Walkthroughs** of nine decisions, the last two across two companies: [TRACES.md](TRACES.md).

### Memory
**Meko:** `memory_add` with JSON metadata. **Code:** `agents.py`, `Memory.write`, `Memory.resolve`,
`Memory.record_decision`; `evaluate.py`, `lane.py`, `story.py`.

What goes in:
- each risk signal an agent sees (type, vendor, time, weight, evidence), the core of the shared memory;
- the analyst's verdicts ("attack confirmed", "legitimate"), so closed cases stop raising alarms;
- decision records, so the auditor can find them later;
- pattern candidates;
- in «Try to fool it», when the demo has a Meko key of its own: the email a visitor got through with, once the visitor
  confirms it was a scam, for that visit alone and for an hour (`live.py`).

Theme 03 asks to keep risk signals and confirmed patterns: the verdicts and decision records serve what else it asks,
closed cases that stop alarming and decisions the auditor can explain.

### Memory search
**Meko:** `memory_search`, hybrid. **Code:** `agents.py`, `Memory.signals`, `Memory.history`,
`Memory.decisions`; `story.py`, `Story.look_back`, `Story.look_back_consortium`.

Before every bank-change and payment decision an agent searches the vendor's signals from all agents; the auditor
searches decision records and signals to explain a case.
- **Only this run's memories.** Since 12 Dec these searches pass the run's own conversation as `run_id`, Meko's filter,
  so earlier runs in the same datapacks cannot crowd the run's memories out (`Memory.run_conversation`; checked live,
  [MEKO_SMOKE.md](MEKO_SMOKE.md), 12 Dec).
- **Through the supplier's case file, on Meko Cloud.** In one period of round 4 (16 Dec), the 165 reads through a
  supplier's case file returned exactly what it held, while the one read left to ranking never found the memories
  written seconds before. With that read through the case file too, the period ran again (17 Dec, on a second account)
  and learned the same 8 patterns and 4 look-alikes as on the simulator, with every stop and every friction the same
  ([RESULTS.md](RESULTS.md), round 13 on Meko Cloud).
- **Looking back.** Since 10 Dec, once a case is confirmed, the auditor searches the six weeks before the attack for each
  account, phone and device the attackers used, and an earlier sign-in at another supplier gets that supplier's bank
  details frozen after the analyst's call. A company joining the consortium searches its own agents' logs and compares
  their fingerprints with the consortium's. In the run recorded on 10 Dec: Bertoli Imballaggi 12 days before the attack,
  and Lerche Hydraulik at Weller.

### Learnings and promotion
**Meko:** REST `POST /promote-memories`. **Code:** `story.py`, `Story.promote`; `evaluate.py`; `context/meko.py`.

After a confirmed attack the auditor writes a pattern candidate; a person presses "Promote" and it becomes collective
memory. In learning v2, legitimate look-alikes a person confirms are promoted the same way.

### Collective memory
**Meko:** `memory_get_all` with `promoted=True`. **Code:** `agents.py`, `Memory.patterns`, `Memory.legit_patterns`,
`Agent._check_patterns`.

Before acting, agents check approved patterns; a match freezes a vendor's bank details before anyone asks to change
them.

### Knowledge base
**Meko:** `knowledgebase_upload_document`, `knowledgebase_search`. **Code:** `story.py`, `Story.__init__`,
`Story.explain`.

The company's payment policy and fraud playbook (`payee_sentinel/knowledge/`, invented) are uploaded to
`sentinel-patterns` when the demo starts; the auditor quotes the passage behind the rule it explains. The confirmed
case files go there too ([Self-learning loop](#self-learning-loop)).

### Artifacts
**Meko:** `artifact_put`. **Code:** `story.py`, `Story._save_report`.

The auditor keeps each case report as an artifact in `sentinel-audit` (content-addressed: the same report gives the
same hash).

### Context search
**Meko:** `context_search`. **Code:** `lane.py`, `Lane._ask_about_request`, `Lane._link`; `context/base.py`,
`searched`; `app.py`.

When a bank-change request arrives, the vendor-master agent asks Meko in plain words whether the new account or device
appeared in an earlier confirmed case, across memory, knowledge base and past conversations at once.
- **What Meko answers:** a grade (`match_quality`: high, mid or low) and a hint for the agent.
- **What counts:** a case file Meko returns counts only for what it shares with the request, checked in its text: the
  same account, the same device, or a new account in the same country (a similar case). The answer goes into the
  decision's trace, while the decision stays with the rules.
- **Live, for a visitor's own email:** when the demo has a Meko key of its own, «Try to fool it» asks Meko once for each
  email a visitor writes, and the closest of 16 confirmed cases decides (`live.py`, with its limits on searches).
- **Tokens:** Meko's own estimate comes with each answer (`token_savings`, in round figures); every store keeps it per
  search (`context_searches`), and the demo adds it up under «What Meko recorded». In the run recorded on 10 Dec, the one
  it replays: 61,000 tokens estimated (`total_tokens`) and 12,800 sent back (`tokens_sent`) over 7 searches.

### Self-learning loop
**Meko:** `selflearning_status`, `selflearning_query_log`, `selflearning_verify`. **Code:** `story.py`,
`Story.self_learning`, `Story._case_file`.

Meko logs and grades every `context_search`. Once a case is confirmed, the auditor agent reads Meko's self-learning
status, finds the vendor-master agent's question in Meko's search log, adds what was missing (the confirmed case file,
to the knowledge base) and asks Meko to replay the question. Since 10 Dec it does so after every confirmed case.

In the demo, on the simulator, the question goes from mid to high, and the next week the same question about Bergmann's
request points to the Nordwind case as a similar one. On real Meko, the demo's own question, Nordwind's, each time with
`outcome: improved`:

| Recorded on | Grade | Best match | Note |
|---|---|---|---|
| 9 Nov, the clean pass | low to mid, not to high | – | the case file was one long section (below) |
| 30 Nov | mid to mid | 0.66 → 0.67 | already mid: the knowledge base still held the case file of 9 Nov |
| 3 Dec, on emptied datapacks | low to mid again | 0.63 | still one long section |
| 6 Dec, on emptied datapacks | low to high | 0.82 | the case file now starts with two short cards (below) |
| 10 Dec | low to high | 0.82 | the run the demo replays |

- **The other cases.** On 30 Nov the week-2 question pointed to the Nordwind case as a similar one, as offline. On
  10 Dec Bergmann's question went from mid to high (0.71 to 0.82) and, in Weller's account, Brenner's from low to high
  (0.48 to 0.84), both `outcome: improved`.
- **Why only mid, until 3 Dec.** A probe with a similar question and a hand-written case file had gone from mid to high
  ([MEKO_SMOKE.md](MEKO_SMOKE.md)), but the code's case file was one long section, and Meko scores a file section by
  section. In a probe on 5 Dec, a short card for the attacker's account and one for its device took the same question to
  high (best match 0.85, against 0.64 for the case alone), and the same account at another vendor to high (0.77, against
  0.54), while a question with nothing in common stayed mid.
- **With the code's own cards.** A second probe the same morning tried them on the run's three weak questions: Nordwind's
  went low to high (0.82), Brenner's in the consortium low to mid (0.69, with Nordwind's account card as the top hit), and
  Bergmann's, whose answer is no, stayed mid (0.71).
- **What the grade cannot say.** It does not tell one account from another: Nordwind with another account also reached
  high (0.82), and the same account at another vendor stayed mid (0.69). So the agents do not go by it: they look for the
  account and the device, or their fingerprints, in the hit's own text.

### Postgres inside the context
**Meko:** AMP (`amp_core_budget`, `amp_cluster_create`, `amp_branch_list`, `amp_compute_list`). **Code:** `ledger.py`;
`lane.py`, `Lane.review`; `story.py`, `Story._ledger_lines`; `app.py`; `scripts/record_ledger.py`;
`recordings/ledger/amp_calls.json`.

The Meko lane's system of record lives in a Postgres cluster inside the `sentinel-audit` datapack: the vendor master
with every change on file, the bank-change requests and the payments.
- **A record and its reasoning point at each other:** every row a decision makes carries the id of that decision's trace
  in Meko. We found no page for AMP clusters in Meko's portal on 16 Dec; there, a payment's trace shows the ledger step in
  its plan ([screenshot](media/meko_portal_ledger_trace.png)).
- **The number on file 60 days ago:** the analyst calls it, read with an *as of* query on the vendor master's history.
  The current phone is the attacker's; the one on file 60 days earlier is the vendor's.
- **Without the database** (the public demo, a replay elsewhere, the tests) the same schema runs on SQLite in memory; the
  decisions never depend on which one runs. The replay shows the latest run's queries next to its SQLite copy.
- **Who makes it:** the cluster is made by those AMP calls, not by the code, which connects to it as to any Postgres
  (psycopg, `ledger.py`). The calls of 9 and 11 Dec, and a look at the cluster of 9 Nov, are in
  `recordings/ledger/amp_calls.json`, with every id, address and credential removed (the writer endpoint is on
  `db.mekodata.ai`).
- **Not on a free account for now:** on 31 Dec Yugabyte said in its Discord that it had temporarily disabled AMP access
  on Meko's Free and Standard tiers. The queries recorded there are in `recordings/ledger/`, and the replay shows them.

Its history, with Alessandro's yes to every creation and deletion:
- **9 Nov 2026:** created (`payee-ledger`, PostgreSQL 18.2, one writer endpoint of 0.5 vCPU and 4 GiB, the Free tier's
  whole budget, reachable over SSL from one IP only; the password went straight into `.env`). A full story ran 32
  queries then, about 0.12 s each.
- **9 Dec:** re-created. The first one's password stayed in the `.env` of a laptop that broke, and Meko keeps a root
  branch's original password for any new writer, so the old cluster was deleted. The 9 Dec run was replayed with its
  ledger there: 34 queries on PostgreSQL 18.2, median 162 ms from the laptop (`scripts/record_ledger.py`,
  `recordings/ledger/`).
- **11 Dec:** re-created once more, since the laptop's IP had changed and the cluster lets one IP in. The 10 Dec run
  (0df69c53) was replayed with its ledger there: 35 queries on PostgreSQL 18.2, median 120 ms.
- **14 Dec:** a run with the investigator in the story (8b5db54b) ran its ledger live there: 43 queries, median 114 ms,
  three of them read for the investigator and kept in the payment's decision trace.

### Sharing context between companies
**Meko:** a `consortium` datapack shared between two Meko accounts. **Code:** `story.py`, `Story._publish`,
`Story._subscribe`, `Story._consortium_hits`, `Story.share`, `Story._share_list`; `lane.py`, `Lane._check_known`;
`fingerprint.py`; `evaluate.py`, `run_consortium`.

Week 3 of the demo and round 5 of the measurement.

**What a member shares** when its analyst confirms an attack:
- the fingerprints of the account, phone and device its own systems logged (HMAC-SHA256 with a key the members keep out
  of Meko; the values never leave the company) go into the shared `consortium` datapack, each entry with the company, the
  case and the id of the decision trace behind the stop;
- the attack patterns a person approved go into every member's collective memory;
- the confirmed case files, with fingerprints in place of every account, phone, device and email address, go into their
  knowledge base.

**What the next member does with it.** Its agents read the list back from Meko, fingerprint what their own systems log,
and add `consortium.known_infrastructure` (+6, fixed before round 5 ran) when a fingerprint comes back. Its vendor-master
agent's `context_search`, with the request's fingerprints in the question, finds the other company's case file.

**What stays inside each company:** the signal memories, payments and vendor records. A shared case file names the case
and summarises its signals, with fingerprints in place of accounts, phones, devices and email addresses.

**Taking a case back.** A revocation record goes into the same datapack, nothing is deleted, the list is read again
without the case, and the agents skip the pattern from it (Meko cannot delete a promoted memory).

**On real Meko, on two accounts (both the author's).** In the run recorded on 3 Dec, Hallberg's account hosts the
datapack and shared it with Weller's (Share › Invite People, as a contributor), and Weller's agents use Weller's own key.
Who can read what, as we found it:
- `memory_search` returns only the caller's own memories, even in a shared datapack (checked on 3 Dec).
- On 3 and 6 Dec Weller read the list, the patterns and the masked emails from the datapack's listing (the Datapack
  API's `GET /memories`, `memory_list` here), which then returned every member's memories.
- On 9 Dec it returned a contributor only its own, as Meko's tools document the roles: the owner and maintainers list
  every member's memories and may promote any of them, a contributor may not promote (403), and promotion is how a memory
  becomes shared.
- Since then each member writes what it shares with its own key, Hallberg's account (the datapack's owner) promotes it,
  and Weller reads the promoted memories (`memory_get_all` with `promoted=True`, `promoted_list` here), each entry with
  its fields at the end of its text, byte for byte; the case files reach it through `context_search`, in the shared
  knowledge base.

### Memory, asked by the people's own tools
**Meko:** `memory_search` and `memory_get_all`, behind an MCP server of our own. **Code:** `bank_check.py`
(`CheckMemory`), `mcp_server.py`.

`check_bank_change` is an MCP tool for an assistant, or for an ERP through any MCP client: before new bank details are
applied, it runs the vendor-master and payments agents' own code on what they remember in Meko (the supplier's
signals, the analyst's resolutions, freeze decisions in `sentinel-audit`, approved patterns), read-only, and answers
block, hold, call back first or apply, with the ids of the memories behind it. The agents speak MCP to Meko; Payee
Sentinel speaks MCP to the assistant.
- **Without a key** it reads what real Meko returned in the recorded run of 10 Dec.
- **With one,** real Meko, one run at a time through that run's own conversation (`memory_search` with `run_id`): on
  18 Dec, about the run of 14 Dec, block, risk 19, from 11 memories ([the first try, about the run of 10 Dec,
  failed](RESULTS.md#the-mcp-tools-check-on-real-meko-one-run-at-a-time-run-on-2026-12-18-2223-2229-cet)).

## Model tokens, counted in Meko (run on real Meko)

### Token usage
**Meko:** `track_token_usage`. **Code:** `payee_sentinel/reader.py`.

With a model key (`GROQ_API_KEY` or `ANTHROPIC_API_KEY`), the tokens of every model call go to Meko against that
agent's conversation.
- **On real Meko,** in the runs recorded on 30 Nov, 3 Dec, 6 Dec, 9 Dec and 10 Dec, each of the 5 model calls (gpt-oss on
  Groq, 120b since 10 Dec: the inbox agent reading two emails, the auditor's explanation, the attack pattern and the
  warning to the supplier) sent its tokens to Meko. Also in the probe ([MEKO_SMOKE.md](MEKO_SMOKE.md)) and on the
  simulator (`tests/test_reader.py`).
- **What a model reads with and without Meko:** on 23 Dec, `scripts/token_table.py --groq` had gpt-oss-120b on Groq
  explain the demo's five stops from each decision's trace and from raw records, and Groq billed 4,524 input tokens with
  the traces, 6,288 with each supplier's records and 11,449 with all records ([TOKENS.md](TOKENS.md); those calls searched
  nothing in Meko and sent nothing to it).
- **The same, from Meko Cloud's own answers:** the same day `scripts/token_table_meko.py` wrote the five traces from them
  (the 40 memories written again and 5 memory searches, on the second account), and Groq billed 4,553 input tokens for
  the five ([TOKENS.md](TOKENS.md), «On real Meko»).

### Datapack metrics
**Meko:** REST `GET /datapacks/{id}/metrics`; `datapack_metrics` in Meko local. **Code:**
`scripts/token_table_meko.py`.

Read on real Meko by a script, not by the agents: on 23 Dec, `scripts/token_table_meko.py` read them for each of the
second account's datapacks, before and after its run, with the account's key (no portal session). Meko Cloud's MCP
server lists no `datapack_metrics`.

They are Meko's own counts per datapack: its searches by kind and by day, the memories it holds, and, for context
searches, its estimate of the tokens saved and the quality of the results: 90 % in `meko_default_datapack` over the 191
context searches of rounds 20, 22 and 27 ([TOKENS.md](TOKENS.md), «Meko's own numbers»).

## What we learned about Meko along the way
The live service and the offline simulator behave the same for everything above ([MEKO_SMOKE.md](MEKO_SMOKE.md)):
- metadata goes in as a JSON string;
- promoted memories leave `memory_search` and lose their metadata, so a pattern carries its signal types in its text;
- explicit `memory_add` text is stored as written, while memories extracted from conversations are rewritten by an
  LLM — and one was rewritten wrongly — so signals are always written explicitly;
- the whole demo story ran on real Meko in about a minute and reached the same decisions as offline — on a clean,
  quiet service. In nine rehearsals in a row right after it, new memories did not show up in searches in time, and
  the Meko lane lost like the siloed one. The cause, as far as we can measure it: a new memory is searchable at once,
  but for hours its score is about half its similarity, so near-identical copies from earlier runs outrank it
  ([MEKO_SMOKE.md](MEKO_SMOKE.md)). On empty datapacks this does not matter, and in December we no longer saw it: in
  the four runs recorded from 3 to 10 Dec ([recordings](../recordings)), `context_search` put a scam confirmed 14 to 41
  seconds earlier first, with a score of 0.69 to 0.86;
- what Meko learns stays learned: once a case file is in `sentinel-patterns`, a later demo run finds it in week 1
  too. A recording therefore needs a clean set of datapacks (clearing them deletes data, so it is Alessandro's call).

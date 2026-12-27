# Real Meko: what was checked

First run against the live service on 2026-11-08, 19:20-19:30 CET, Free plan, in a separate datapack
(`sentinel-smoke`), with `scripts/meko_smoke.py` and two smaller probes. About 25 calls in all. Personal details that
some replies include (account name and e-mail) are left out here.

| Feature | Result | What it changed in the code |
|---|---|---|
| Create a datapack (REST `POST /datapacks`) | Works, ~0.7 s | — |
| `conversation_create`, `conversation_add_message` with `reasoning` and `plan` | Work, 0.3-1 s | — |
| `memory_add` | Needs `metadata` as a JSON **string**; an object is rejected (`Input should be a valid string`). Explicit text is stored as written; replies `{"results": [{"id", "memory", "event": "ADD"}]}` | Client sends `json.dumps(metadata)` |
| `memory_search` | Returns `metadata` back as an object, plus `agent_id`, `score`, `raw_similarity_score`. **Took 12-16 s** per call in these first tests (but see below) | Agents search once per vendor and decision |
| Memories extracted from a saved conversation | Meko's LLM rewrites them, and got one wrong: an email *from* a vendor asking us to change *its* IBAN became "a change to the user's IBAN" | Signals are written with explicit `memory_add`, never left to extraction |
| `context_search` | `{"results": {"memory", "knowledge_base", "conversation": {"hits", "thread"}}, "token_savings": {...}, "match_quality", "agent_hint"}`, ~12 s | Parser fixed; Meko's own `token_savings` kept for the token measurements |
| Promote a memory (REST `POST /promote-memories`) | Works. The promoted memory **leaves `memory_search`**, is listed by `memory_get_all(promoted=True)` with `promoted_to_kb_at` and who promoted it, and **loses its metadata** | Patterns carry their signal types in the text; the simulator now behaves the same way |
| Knowledge upload, REST `POST /datapacks/{id}/knowledge-bases/upload` | 404 `Not Found`, although the documented path and the OpenAPI file match | Uploads go through MCP `knowledgebase_upload_document` (presigned S3 POST): indexed in ~10 s, then found by `knowledgebase_search` (`chunk_text`, `rerank_score`) |
| `artifact_put` | Works, returns the SHA-256 content hash | — |
| `track_token_usage` | Works (empty reply) | — |
| Traces | `memory_get_all` replies carry a Langfuse project id; the portal's Observe view was not opened yet | To check in the portal |

## The whole demo story on real Meko (2026-11-09, ~00:00 CET)
`Story(MekoClient)` run end to end (both weeks, one promotion by a person), the same code as the offline demo:

| | Result |
|---|---|
| Outcome | Identical to the offline simulator: siloed lane €85,250 to the attackers, Meko lane €0; Nordwind's change blocked Tue 16:40, Bergmann frozen Tue 09:05 by the promoted pattern |
| Total time | 73 s (setup 5.8 s; slowest step 16 s, the first payment run) |
| `memory_search` | 21 calls, median 1.7 s, max 5.3 s — much faster than the 12-16 s of the first tests three hours earlier |
| `memory_add` | 27 calls, median 0.4 s |
| `memory_get_all` (collective memory) | 28 calls, median 0.2 s |
| `conversation_add_message` (decisions with reasoning) | 3 calls, median 0.5 s |
| Promotion (REST) | 1 call, 2.6 s |

Search latency varies a lot from one hour to the next; both measurements are reported.

## Ten rehearsals in a row on real Meko (2026-11-09, 00:48-01:12 CET)
The same story run ten times in a row, each run writing into the same datapacks (as rehearsals before a recording would).

| Run | Meko lane | Search latency (median) |
|---|---|---|
| 1 | Same as offline: €0 lost, Nordwind blocked Tue 16:40, Bergmann frozen Tue 09:05; the vendor-master agent found 10-11 of the run's own signals | 1.8 s |
| 2-10 | **Found none of the run's own signals** and lost €85,250, like the siloed lane | 1.7-11.8 s (mostly about 11 s) |

What three more probes showed:
- `memory_add` always answered `ADD`, also for an identical text: Meko does not drop near-duplicates.
- `memory_search` returned the 50 results asked for, spread over 11 runs, 4-5 from each. The run id in the text and the
  query did not move a run's own memories up.
- Three memories added with an exact, known text did not appear in an exact-text search minutes later, while older
  memories with the same text came first (score 0.92). Our reading (not confirmed): after about 1,000 calls in 25
  minutes, new memories were not being indexed in time. Search latency rose from about 2 s to about 11 s at the same time.
- `memory_search` with `run_id` set returned nothing.

Checked again at 01:42, 25 minutes later: the memories written by rehearsals 2-10 now do appear in searches, so they
were indexed, only too late for the run that needed them. The three probe memories written at 01:14 still did not
appear, and a search still took about 12 s.

Checked again on 2026-11-09 at 04:28, three hours later, on a quiet service:
- the three probe memories are **stored** (`memory_get_all` lists them, written at 01:14, among 280 memories in
  `sentinel-signals`) but still **not searchable**: an exact-text search with a limit of 50 returned older memories
  with the same text (score 0.92) and none of the three. Searches took 1.7-4.4 s;
- two new memories written at 04:30 in the separate smoke datapack, one with a unique text and one with the probes'
  exact text, were both found by the first search, 17 s and 28 s after they were written (each search took 11.6 s).

Our reading at that point: on a quiet service new memories become searchable within seconds; a few written under
heavy load were stored but never indexed. The next pass corrected it.

## One more pass on real Meko, and the cause (2026-11-09, 04:48-04:53 CET)
The demo story with the new decision traces and the self-learning loop, run once on the same datapacks (run
`164ea90c`): it took 106 s and the Meko lane **lost €85,250 like the siloed one**. The vendor-master agent found none
of the run's own signals (risk 0), so nothing was blocked, no case was confirmed and the self-learning loop had nothing
to work on. Both `context_search` questions were graded `low` and took 14-16 s.

What three probes then showed, about ten minutes later:
- the pass's memories **are** indexed: its `portal.reset_new_device` signal for Nordwind came back at rank 37 of 50 for
  its exact text, behind copies written by earlier runs; for the agent's own query it was not in the top 100;
- with `limit` 400 Meko returned all 316 memories in the datapack (2 s), and the pass's 13 Nordwind signals came last
  among 157;
- **the score of a recent memory is about half its similarity**: in `sentinel-signals`, every copy of that signal
  (all written in the last six hours, the 01:14 probes included) had `score` 0.45 for `raw_similarity_score` 0.89;
  in the smoke datapack the copy written at 04:30 had score 0.50 for similarity 1.00, while one written on 8-Nov at
  19:22 had score 0.91 for similarity 0.91.

Our reading (not confirmed by Meko): a new memory is searchable at once, but only part of its hybrid score counts until
background processing completes, which took more than six hours here. Among near-identical memories, a new one then
ties with, or loses to, older copies, and with twelve runs' copies in one datapack the newest run's signals fall out of
the results. The midnight pass worked because its datapacks were nearly empty. Questions for Meko's Discord
(Alessandro asks; we only read there): how the score of a new memory is built, and how long until it is complete.

For the demo this means: run real Meko on datapacks with no earlier runs in them, once, for the recording. Clearing
the four demo datapacks deletes data, so it waits for Alessandro; no more passes on these datapacks until then.

So the real-Meko demo is reliable on a clean, quiet service (run 1), not under rehearsals run back to back: under that
load, new memories became searchable minutes (or more) after they were written. Open: ask Meko about indexing delays,
leave time between rehearsals, record with one clean pass, and decide with Alessandro whether to clear the demo
datapacks before recording (that deletes data, so it is his call). For the product, it means an agent cannot assume
that what another agent wrote a few seconds ago is already searchable.

## Tools the live server lists, and Meko's self-learning loop (2026-11-09, 04:30-04:45 CET)
`tools/list` on the MCP server returns **57 tools**, against the 28 in the documentation read on 8-Nov. New to us:
`selflearning_status`, `selflearning_shortfalls`, `selflearning_query_log`, `selflearning_verify`; `amp_*` (Postgres
clusters, compute and branches inside a datapack); `project_*`. The input schemas also settled two details:
`conversation_add_message` takes `metadata` as a JSON **string** (like `memory_add`), and `context_search` takes an
optional `prompt` and `verify`.

| Check | Result |
|---|---|
| `context_search` reply | Besides the buckets: `match_quality` (`high`, `mid`, `low`), `agent_hint` (for a mid match: "Partial match: use these results, and tell the user what is missing.") and `token_savings` per bucket |
| `selflearning_status` on the smoke datapack (read only) | Quality 0 %: our 3 searches of 8-Nov were all `mid`; to-dos `clarify_prompts` ("Nordwind IBAN change": too short) and `add_context` (a partial match) with their `log_id`s. The four demo datapacks had no logged searches: the agents had not used `context_search` yet |
| `amp_core_budget` (read only) | Free tier, 0.5 vCPU cap, 0 used; `amp_cluster_list` empty |
| The loop, in the smoke datapack | The vendor-master agent's question ("Has the bank account LT32… or the callback phone … appeared in an earlier confirmed fraud case?") was graded **mid** (0.69, `partial_match`, category `coverage`). After the confirmed case file was uploaded to the knowledge base (indexed in under 10 s), `selflearning_verify` replayed it: **mid → high (0.69 → 0.81)**, `outcome: improved`, top result the case file. The same question for Bergmann's request (another Lithuanian account and phone) put the Nordwind case first among knowledge results (rerank 0.97); Meko graded it mid (a partial match) |

This was a probe: the question asked about the callback phone, and the case file was written by hand. The demo now
runs the same loop with its own question (account and device) and a case file written from the run's records
(`docs/MEKO_USAGE.md`). On the simulator, thresholds are set so that the demo's questions get the bands real Meko gave
these similar ones. On real Meko the demo's own loop went from low to mid on 9 Nov, from mid to mid on 30 Nov,
when the knowledge base still held the case file of 9 Nov, from low to mid on 3 Dec, and from low to high on 6 Dec,
with the case file starting with the account and device cards (last sections).

## Clean pass on emptied datapacks, recorded (2026-11-09, 10:56-11:00 CET)
With Alessandro's yes («Sí, vacíalos»), the memories of the four demo datapacks were deleted with `memory_delete_all`,
agent by agent, after an inventory: 316 in `sentinel-signals`, 2 in `sentinel-patterns`, 14 in `sentinel-audit`, none in
`sentinel-legit` (332 in all, every reply `complete: true`; a recount showed 0). Kept: the datapacks themselves (deleting
one does not give the Free plan's slot back), the conversations (they do not affect memory searches), the knowledge
files (the policy and the playbook) and two promoted patterns from earlier runs, which no tool or API endpoint deletes;
the demo reads only its own run's patterns.

Then one run of the whole story, recorded call by call (`scripts/record_run.py --real`, run `97e9e5fc`):

| | Result |
|---|---|
| Outcome | The same as offline: siloed lane €85,250 to the attackers, Meko lane €0; Nordwind's bank change blocked Tue 16:40 (risk 19, 11 memories from three agents), Bergmann frozen Tue 09:05 by the promoted pattern |
| Self-learning loop | The vendor-master agent's question was graded `low` (nothing found). After the case file was uploaded, `selflearning_verify` replayed it: **low → mid** (best match 0.65), `outcome: improved`; not high, as on the simulator |
| Week 2 | The question about Bergmann's request (another account and device) pointed to the Nordwind case as a similar one (a new account in Lithuania too); graded mid |
| Calls and time | 128 calls in about 3 minutes; `memory_search` median 1.8 s (max 18.1 s), `context_search` about 12 s, `selflearning_verify` 14.7 s |
| Recording | 125 entries, 467 KB, no keys, no e-mail address other than the story's invented ones. Knowledge uploads return a storage key that starts with the account's id; only the file name is kept |

`docs/TRACES.md` is generated from this recording (`scripts/trace_walkthroughs.py --replay`), and the demo offers it as
"Replay of a recorded run". A change to the story that alters its calls breaks the replay; a test says so, and the run
has to be recorded again on emptied datapacks.

## Second clean pass, with the model and week 3, recorded (2026-11-30, 15:35-15:39 CET)
With the same yes («Sí, vácialos», 20 Nov), the memories of the four demo datapacks were deleted again with
`memory_delete_all`, agent by agent, after an inventory: 36 in `sentinel-signals`, 1 in `sentinel-patterns`, none in
`sentinel-legit` and 12 in `sentinel-audit` (49 in all, every reply `complete: true`; a recount showed 0). Kept, as on
9 Nov: the datapacks, the conversations, the knowledge files and the promoted patterns. The whole story had first run
once on the simulator with the model, to check it before deleting anything.

Then one run of the whole story with the free Groq key in `.env` (`scripts/record_run.py --real`, run `d73ecb5b`):

| | Result |
|---|---|
| Outcome | The same as offline: siloed lane €85,250 to the attackers, Meko lane €0; Nordwind's bank change blocked Tue 16:40 (risk 19), Bergmann frozen Tue 09:05 by the promoted pattern |
| Week 3 | On the same Meko, in its own run: Weller's consortium team freezes Brenner Mon 13:20, 21 hours before the attacker asks, through the shared `consortium` datapack (fingerprints only) and its own `weller-patterns` datapack, both created by this run |
| The model | gpt-oss-20b on Groq, 5 answers, none failed (6,004 tokens): two emails read with their red flags quoted, the explanation of the Nordwind block, the attack pattern, and the warning to the real supplier. They are saved in the recording, so the public replay shows them with no key |
| Self-learning loop | The vendor-master agent's question was graded `mid`, not `low` as on 9 Nov: the knowledge base still held Nordwind's case file from the run of 9 Nov, which no tool deletes (the demo says so at that step). After the new case file was added, `selflearning_verify` replayed it: **mid → mid** (best match 0.66 → 0.67), `outcome: improved` |
| Calls and time | 200 calls in 2 min 40 s; `memory_search` median 1.3 s (max 2.0 s), `context_search` 1.3 s median, `selflearning_verify` 1.8 s, `memory_add` 0.4 s: much faster than on 9 Nov |
| Recording | 200 entries, 837 KB, no keys and no personal data. In the text Meko returned from the case file of 9 Nov, written before the renaming of 17 Nov, the same renaming was applied, as the file's note says. The account now has 8 of the Free plan's 10 datapacks |

Until 3 Dec, `docs/TRACES.md` was generated from this recording and the demo replayed it by default. It stays in
`recordings/`, with the run of 9 Nov.

## Third clean pass, on two Meko accounts, recorded (2026-12-03, 04:24-04:26 CET)
Week 3 now runs on two accounts, both the author's: Hallberg's (`MEKO_API_KEY`), which hosts the `consortium` datapack,
and Weller's (`MEKO_API_KEY_2`), invited to it in the portal as a contributor (`scripts/consortium_check.py` passed on
2 Dec).

The first try, on 2 Dec (run `1f3c975e`), went as offline in weeks 1-2 but not in week 3: Weller's agents got nothing
from the consortium and acted on Tuesday at 15:40, as on their own. In a datapack shared between accounts, Meko's
`memory_search` returns only the memories the caller's own account wrote: the recording showed it, and a probe on 3 Dec
confirmed it for `memory_search` and `memory_get_all`, while the Datapack API's listing (`GET /memories?datapack_id=`)
returns every account's memories, as text without metadata. That run was discarded, and its 86 memories and 3 case
files were deleted, each account deleting its own. The fix: Weller reads the shared list, the approved pattern and the
masked emails from the listing (`memory_list`), each entry carrying its fields at the end of its text, and the
simulator now keeps each account's search to its own memories (with that, the week-3 test fails on the old code).

Then one run of the whole story with the Groq key (`scripts/record_run.py --real`, run `44a5e172`), on datapacks emptied
on 1 and 2 Dec (memories and earlier case files; the two policy files and the promoted patterns, which no tool
deletes, stay):

| | Result |
|---|---|
| Outcome | The same as offline: siloed lane €85,250 to the attackers, Meko lane €0; Nordwind's bank change blocked Tue 16:40 (risk 19), Bergmann frozen Tue 09:05 by the promoted pattern |
| Week 3 | Weller's first read of the listing returned 9 memories, none written by its own account: Hallberg's six fingerprints, its approved pattern and the masked emails of its two confirmed scams. Weller's consortium team freezes Brenner Mon 30 Nov 13:20, 21 hours before the attacker asks; on its own, Weller acts on Tuesday at 15:40. On Tuesday its inbox agent finds that the new email reads like the Bergmann scam Hallberg shared (similarity 0.70) |
| The model | gpt-oss-20b on Groq, 5 answers, each one's tokens sent to Meko (`track_token_usage`) |
| Self-learning loop | The vendor-master agent's question was graded `low`; after the case file was added, `selflearning_verify` replayed it: **low → mid** (best match 0.63), `outcome: improved` |
| Calls and time | 212 calls, 59 of them by Weller's account, in about 2 minutes; `memory_search` median 0.7 s (max 1.7 s), `context_search` 1.3 s, `selflearning_verify` 1.9 s, `memory_add` 0.4 s, the listing 0.6 s |
| Recording | 212 entries, 683 KB, no keys and no personal data: the listing's account names and e-mails are dropped before anything is recorded |

Until 6 Dec, `docs/TRACES.md` was generated from this recording and the demo replayed it by default. It stays in
`recordings/`.

## Self-learning probe: why the replay stopped at mid (2026-12-05, 00:05-00:15 CET)
In all three clean passes the replayed question rose only from low to mid (best match 0.63-0.65), while on the simulator
it reaches high. Hypothesis: Meko scores a knowledge file section by section, and the case file was one long section
(title, confirmation, account, device, timeline, signal types), while the question is short and about one account and
one device. Probe, outside the demo's datapacks: two new datapacks with one file each, the same questions asked in
both (8 `context_search` calls; band and best match from Meko's search log). Not pre-registered; run once.

| Question | The case file alone | An account card, a device card, then the case file |
|---|---|---|
| The demo's question: Nordwind's request, its account and device | mid, 0.64 | **high, 0.85** |
| The same account at another vendor, from a new device (Brenner in week 3) | mid, 0.54 | **high, 0.77** |
| Nordwind again, with another account and device | mid, 0.65 | high, 0.84 |
| Another vendor, another account and device (the control) | mid, 0.55 | mid, 0.72 |

Each section came back as a hit of its own, so Meko does search section by section. The cards lift the question about
the same account to high, also at another vendor, and a question with nothing in common stays mid. A question about the
same vendor with another account reaches high too: the band says that the vendor's own confirmed takeover is relevant,
not that the account is the same, which is why the agents check the account and the device in the card's own text
(`Lane._link`). Since then `Story._case_file` writes the two cards before the case, each with the case's title. The
probe's cards were written by hand, close to the code's but not word for word, and the recorded run of 3 Dec still
shows the old file: the next clean pass is the real check. A third variant, a section that answers the
question word for word, was not run: the Free plan allows 10 datapacks per account ("Upgrade to Standard to create a new
datapack"), and the two probe datapacks took the last two.

## Self-learning probe, part 2: the code's own cards on the run's three weak questions (2026-12-05, 09:24-09:32 CET)
Meko graded three questions of the run recorded on 3 Dec (`44a5e172`) weak: 34 (week 1, Nordwind's request; nothing
in the knowledge base yet), 113 (week 2, Bergmann's request, another account and device, so the right answer is no;
Meko found Nordwind's case file and graded it mid) and 203 (week 3, Brenner's request at Weller, with Nordwind's
account and the fingerprints; nothing found in the knowledge base). Probe on account 2, outside the demo's datapacks:
three new test datapacks with one file each, Nordwind's case file exactly as `Story._case_file` writes it now (C), the
same case with cards that lead with the identifier instead of the question's words (D), and the copy shared with the
consortium, with fingerprints (E). 16 `context_search` calls; band and best match from Meko's search log. Not
pre-registered; run once (Meko's server answered 502 after the second question, and the rest went on without
uploading again).

| Question | The same account? | Run of 3 Dec | C: the code's cards | D: identifier first |
|---|---|---|---|---|
| 34: Nordwind's request | yes | low (mid, 0.63, once the old case file was in) | **high, 0.82** | high, 0.81 |
| 113: Bergmann's request | no | mid | mid, 0.71 | mid, 0.72 |
| Nordwind with another account and device | no | - | high, 0.82 | high, 0.80 |
| Brenner with Nordwind's account and a new device | yes | - | mid, 0.69 | mid, 0.71 |
| Only the account and the device, as the whole question | yes | - | low, no hit | low, no hit |
| Only another account and device | no | - | low, no hit | low, no hit |

| In the consortium (E, fingerprints) | The same account? | Run of 3 Dec | E |
|---|---|---|---|
| 203: Brenner's request, with its fingerprints | yes | low | mid, 0.69 |
| Brenner with another account and device | no | - | mid, 0.68 |
| Bergmann's request | no | - | mid, 0.71 |

- The code's cards take the demo's weak question to high and question 203 from low to mid, with Nordwind's account
  card as the top hit, and they leave question 113, the run's one question with no match, at mid: no false high
  among the run's own questions. Brenner's question with the same account stays mid with the code's cards (0.69),
  where the hand-written cards of the first probe reached high (0.77).
- Meko's grade does not tell one account from another: Nordwind with another account reaches high, Nordwind's account
  at another vendor stays mid, and a question made only of the identifiers finds nothing. Leading the cards with the
  identifier moves the best match by 0.02 at most. The grade measures closeness of meaning (here mostly the vendor's
  name and the case's wording), not identity.
- So the agents never decide on the grade, and the cards stay as the code writes them. `Lane._link` looks for the
  account and the device, or in the consortium their fingerprints, in the hit's own text; the agent's answer says
  "the same bank account" only then, and otherwise "a similar confirmed case" or "nothing specific", with Meko's grade
  next to it (`Story._ask_about_request`; tests in `tests/test_core.py`). The three test datapacks of account 2
  (`sl-probe-c_code`, `sl-probe-d_ids`, `sl-probe-e_shared`) and the two of account 1 stay until the author deletes
  them.

## Fourth clean pass, signed, recorded (2026-12-06, 12:16-12:18 CET)
On datapacks emptied minutes before, in both accounts (the 73 memories and 3 case files of the run of 3 Dec; the two
policy files, the promoted patterns, `sentinel-smoke` and the probe datapacks stay), one run of the whole story with
the Groq key (`scripts/record_run.py --real`, run `ccdb50e0`), with week 3 signed (round 8's rule,
`payee_sentinel/signing.py`) and the case file starting with the account and device cards (5 Dec):

| | Result |
|---|---|
| Outcome | The same as offline and as on 3 Dec: siloed lane €85,250 to the attackers, Meko lane €0 |
| Week 3 | The same times as on 3 Dec: Weller's consortium team freezes Brenner Mon 30 Nov 13:20, 21 hours before the attacker asks; on its own, Weller acts on Tuesday at 15:40. Weller's first read of the listing returned 9 memories, its last 12 |
| Signatures | All 12 records in the consortium's listing at the end of week 3 verified against the public key of the member each names, after the keys Meko and the client add to the metadata are set aside; none was dropped. In the replay, "Forge a revocation with a stolen key" builds a revocation in Hallberg's name, signed with another key, and checks it in the app: it is dropped and the case stays on the list |
| Self-learning loop | The vendor-master agent's question was graded `low`; after the case file was added, `selflearning_verify` replayed it: **low → high** (best match 0.82), `outcome: improved`. In the three earlier clean passes it stopped at mid |
| The model | gpt-oss-20b on Groq, 5 answers, each one's tokens sent to Meko (`track_token_usage`) |
| Calls and time | 212 calls, 59 of them by Weller's account, in under 2 minutes |
| Recording | 212 entries, 710 KB, no keys and no personal data |

Until 9 Dec, `docs/TRACES.md` was generated from this recording and the demo replayed it by default. It stays in
`recordings/`.

## Fifth clean pass, two accounts by promotion, recorded (2026-12-09, 12:24-12:26 CET)
A run recorded at 12:01-12:03 the same day (`e3ea2bd5`, set aside, not in `recordings/`) went as before in weeks 1-2,
but in week 3 Weller's listing of the `consortium` datapack returned only Weller's own memories (0, then 3), so its
consortium team knew nothing Hallberg had shared and acted when Weller on its own did (Tuesday 15:40). Meko's tools
now document the roles (`memory_get_all`, `memory_promote`, `datapack_share` in `tools/list`): the owner and
maintainers list every member's memories and may promote any of them, a member (contributor) or viewer lists only its
own, and "promotion is how a memory becomes shared". Two probes with both keys (12:11-12:16) confirmed it: Weller
could search the consortium's case files but not list Hallberg's memories; Weller's own promotion was refused (403
`FORBIDDEN`, "only datapack owners and maintainers are allowed"); Hallberg promoted one memory written by each account,
and Weller then listed both with `memory_get_all(promoted=True)`, text byte for byte, signature included. Those two
probe memories (run `probe-09dec`) stay in the datapack, since no tool deletes a promoted memory; no run reads them.

So since 9 Dec each member writes what it shares with its own key, Hallberg's account, the datapack's owner, promotes
it (`Story._promote_shared`), and Weller reads the promoted memories (`promoted_list`); runs recorded before replay
from the listing as they were recorded (`promoted_sharing` in each recording). The offline simulator follows the same
roles, and the offline story came out the same step by step. Then, on datapacks emptied minutes before in both
accounts, one run of the whole story with the Groq key (`scripts/record_run.py --real`, run `ebfa0e50`), the first
with countries the story does not name (XA, XB):

| | Result |
|---|---|
| Outcome | The same as offline and as on 6 Dec: siloed lane €85,250 to the attackers, Meko lane €0 |
| Week 3 | The same times as on 6 Dec: Weller's consortium team freezes Brenner Mon 30 Nov 13:20, 21 hours before the attacker asks; on its own, Weller acts on Tuesday at 15:40. Weller's first read of the promoted memories returned 11 (Hallberg's 9 of this run and the 2 probes), its last 14; a run reads only its own |
| Signatures | All 12 records of this run verified against the public key of the member each names; none was dropped |
| Self-learning loop | **low → high** (best match 0.82), `outcome: improved`, as on 6 Dec |
| The model | gpt-oss-20b on Groq, 5 answers, each one's tokens sent to Meko (`track_token_usage`). In the warning to the supplier it also wrote the memory ids of its signals into the text; the code now takes them out of what the supplier would read (the trace keeps them) |
| Calls and time | 214 calls, 59 of them by Weller's account, in under 2 minutes; `context_search` median 1.4 s (max 1.5 s) |
| Recording | 214 entries, 759 KB, no keys and no personal data (who promoted each memory is dropped before anything is recorded) |

`docs/TRACES.md` was generated from this recording until 10 Dec, and the demo replayed it by default until then.

### 10 Dec 2026, night: week 2 in German, looking back, the loop after every case, gpt-oss-120b

Four changes to the story since 9 Dec, each behind a flag that the recording keeps, so that older recordings replay as
they were (`german_week2`, `weekly_learning`, `looks_back`). The model is now told to keep memory ids out of its
sentences; a replay of an older recording matches its requests with the earlier wording (`BEFORE_11DEC`,
`payee_sentinel/reader.py`). On datapacks emptied minutes before in both accounts, one run of the whole story with the
Groq key (`scripts/record_run.py --real`, run `0df69c53`, 23:19 UTC). It is the second take: the first, twelve minutes
earlier, came out the same, but the traces of its two look-back freezes kept the generic query of a vendor's signals
instead of the search that found them, so the code was changed, both accounts were emptied again and the run repeated.

| | Result |
|---|---|
| Outcome | The same as offline and as on 9 Dec: siloed lane €85,250 to the attackers, Meko lane €0. Week 2's email to Bergmann, in German now, meets the approved pattern: Bergmann is frozen on Tuesday at 09:05 |
| Looking back | Once the Nordwind case is confirmed, the auditor's search of the six weeks before finds the attackers' laptop (`dev-7f3a91`) signing in to Bertoli Imballaggi's portal account on 3 Nov, 12 days before the attack; the analyst's freeze is decision trace `469fa09b`. At Weller, joining the consortium, the fingerprint comparison finds the same laptop at Lerche Hydraulik on 19 Nov (`fp-b0ff08e362c3c44a`, decision trace `a5658a4d`) |
| Self-learning loop | After every confirmed case, all `outcome: improved`: Nordwind's question low → high (best match 0.82), Bergmann's mid → high (0.71 → 0.82) and, in Weller's account, Brenner's low → high (0.48 → 0.84) |
| Week 3 | The same times as on 9 Dec: Weller's consortium team freezes Brenner Mon 30 Nov 13:20, 21 hours before the attacker asks; on its own, Weller acts on Tuesday at 15:40 |
| Signatures | All 12 records of this run verified; none was dropped |
| Tokens | 7 `context_search` calls; Meko estimated 61,000 tokens of context and sent back 12,800, 79 % fewer |
| The model | gpt-oss-120b on Groq, 5 answers (4,313 tokens read, 2,239 written), each one's tokens sent to Meko; no memory id in any sentence, and its flags on the German email quote the German words exactly |
| Meko's count for the day | In the first take, Weller's `selflearning_status` counted no search that day while Meko's search log already held the agent's question; the auditor now says so and looks the question up in the log |
| Recording | 235 entries (69 by Weller's account), 941 KB, no keys and no personal data |

`docs/TRACES.md` is generated from this recording (`scripts/trace_walkthroughs.py --replay`), with two new
walkthroughs for the look-back freezes, and the demo replays it by default (the newest real-Meko recording in
`recordings/`). Since 27 Dec both use it with its agents in silos, and Weller on its own, recorded next to it on
real Meko (`recordings/silos/`; `docs/RESULTS.md`, «The silos on real Meko»).

## The run filter: earlier runs no longer crowd a run out (2026-12-12, 01:20-01:33 CET)
On 9 Nov a pass on datapacks holding twelve earlier runs missed its own signals (above). Meko's `memory_search` takes
`run_id`, which restricts the search to the memories written in one conversation (its `tools/list`, read on 12 Dec:
`memory_add` tags each memory with its `conversation_id`). Since 12 Dec a run writes the memories it searches again
(signals, the analyst's resolutions, decisions, judged emails) in one conversation of its own and passes it as
`run_id` (`Memory.run_conversation`, `payee_sentinel/agents.py`). `context_search` has no such filter, so the inbox
agent asks again through the filtered `memory_search` when it sees earlier runs' copies of a judged email. It sits
behind a recording flag, `run_filter`, off in every recording made before, and those replay as they did.

| Probe, in `sentinel-smoke` | Result |
|---|---|
| Two conversations, one memory each with the same words, searched 3 s later | Without `run_id`, both came back; with `run_id` = A, only A's; with B, only B's |
| Sixty near-identical copies written in one conversation, then one new copy, with fewer of the query's words, in another; `limit` 5 | Without `run_id`, the five results were earlier copies (score 0.43) and the new one was missing; with the new conversation as `run_id`, the new copy came back (0.76). Meko filters before it ranks |

| Live pass, run `ff2ce559` | Result |
|---|---|
| The datapacks before it | `sentinel-signals` held 38 memories from one earlier run in Hallberg's account and 17 in Weller's; nothing was emptied |
| Outcome | As in the run recorded on 10 Dec: silos lose €85,250 and Meko nothing; the same three vendors are frozen (V001, V002 and V004); Weller's vendor is frozen on 30 Nov at 13:20, before the attacker asks on 1 Dec at 10:05, and Weller's look-back finds the laptop at Lerche Hydraulik. Meko graded two of the four graded questions high where the 10 Dec run had them low and mid; our reading, not confirmed by Meko: the earlier run's case files were already in the knowledge base |
| Recording | `recordings/run_filter/real-meko-2026-12-12-ff2ce559.json`, 235 entries (69 by Weller's account), with `run_filter` on. It is kept apart from the recordings the demo picks from, so the demo still replays the 10 Dec run, whose ledger ran on Postgres in Meko |

## The investigator in the story, recorded (2026-12-14, 14:31-14:33 CET)
Since 14 Dec, week 2 has a real bank change: on Monday Van Dijk Elektro moves its account, as it announced in October,
and the clerk confirms it by calling the number on file. On Thursday its first payment to the new account is one the
rules release one point under the call-back, so it goes first to the investigator, round 12's model
(`payee_sentinel/investigator.py`). The investigator reads what Meko remembers about the vendor and what the ledger
returns for this payment (`Ledger.case_records`: the phone on file 60 days earlier, the bank-change requests and the
earlier payments), and it can only ask a person to look. The payment's decision trace keeps its verdict, its reasons
with what each cites, the ids of the memories it read and the ledger's SQL with its rows. A recording flag,
`investigator`, is off in every recording made before, and those replay as they did.

| Live pass, run `8b5db54b` | Result |
|---|---|
| Set-up | Both Meko accounts, the run filter on, the ledger on Postgres in Meko (AMP), gpt-oss-120b on Groq. Nothing was emptied: the datapacks held the earlier runs |
| The investigator | No objection, with three reasons, each citing what it read. The first cites the call-back and the ledger's phone number. The second says the request and the call-back came through the portal on the same device, but the call-back was a phone call. The third says "Risk score is 3, below the threshold (4) that would trigger a hold", but at 4 the rules ask for a call-back and a hold needs 7. The app shows the model's words as they came; the model can only ask a person to look, and the payment, the vendor's own, went out as the rules decided. 1,305 tokens in, 269 out |
| The ledger | 43 queries on PostgreSQL 18.2, median 114 ms. The investigator's three are in the payment's trace |
| Outcome | As in the runs of 10 and 12 Dec: silos lose €85,250 and Meko nothing; the same three vendors are frozen (V001, V002 and V004); Weller's vendor is frozen on 30 Nov at 13:20, before the attacker asks on 1 Dec at 10:05, and Weller's look-back finds the laptop at Lerche Hydraulik |
| Why the demo does not open on it | Meko graded the vendor-master agent's week-1 question high at once (best match 0.82), so the self-learning loop had nothing to replay. The knowledge base, which the run filter does not reach, already held earlier runs' case files: the question's top results were cards on the same attacker's account (0.999). This run's own case file comes later, and the story's invented accounts are the same in every run. The demo opens on the 10 Dec run, which shows low → high, and offers this one next to it, with that said in its caption |
| Recording | `recordings/investigator/real-meko-2026-12-14-8b5db54b.json`, 249 entries (69 by Weller's account), and what its ledger did on Postgres in `recordings/investigator/ledger/`. It spent 43 memory searches, 10 context searches and 1 knowledge-base search |

## The self-learning series, recorded (2026-12-15, 20:29-20:33 CET)
`scripts/record_run.py --real --series`: the demo story on both accounts, then `learning_series.run_series` once on
Hallberg's patterns datapack, on the same tape (pre-registered in `docs/HYPOTHESES.md`; results in `docs/RESULTS.md`).

| Live pass, run `9885dffb` | Result |
|---|---|
| Set-up | Before the run, the earlier runs' case files deleted from the patterns datapack's knowledge base in both accounts (six and three; `payment-policy.md`, `fraud-playbook.md`, the memories and the other datapacks kept). Run filter on, ledger on Postgres in Meko (AMP), gpt-oss-120b on Groq (7 answers) |
| Outcome | As in the runs of 10, 12 and 14 Dec: silos lose €85,250 and Meko nothing |
| The story's loop | Nordwind's question low (0.4576) → high (0.8234); Bergmann's mid (0.714) → high (0.8246); in Weller's account, Brenner's low (0.4854) → high (0.8366): each replayed once, right after its case file |
| The series | Three questions, all weak when asked, each replayed once at the end: Nordwind's and Bergmann's high → high, as Meko's replay compares with the latest replay of a question (`source: latest_run`); Van Dijk Elektro's real change mid (0.6674) → mid (0.6674) (`source: baseline`) |
| Recording | `recordings/series/real-meko-2026-12-15-9885dffb.json`, 256 entries (70 by Weller's account); the series' result under `series`. It spent 43 memory searches, 10 context searches, 1 knowledge-base search and 6 replays |

## Week 2 from the supplier's own mailbox, recorded (2026-12-16, 18:47-18:49 CET)
A test of where recall by meaning should decide alone (`docs/HYPOTHESES.md`, "Week 2 from the supplier's own
mailbox", pushed before the run). With the recording flag `mailbox_week2`, the crew skips Bergmann's portal account in
week 2 and writes in German from Bergmann's real address, to a German mule account; the clerk confirms by replying to
that address. It is off in the story and in every other recording.

| Live pass, run `973149ca` | Result |
|---|---|
| Set-up | Both Meko accounts, the run filter on, the ledger on Postgres in Meko (AMP), gpt-oss-120b on Groq (8 answers). Before the run the series' case files were deleted from the patterns datapack's knowledge base (two in Hallberg's account, one in Weller's) |
| The inbox agent | The run-filtered search for Bergmann's email put Kessler Antriebe's honest bank change first (0.6338) and the Nordwind scam second (0.6135), so it raised no `memory.like_confirmed_scam`: H69 fails. The first, unfiltered search had found earlier runs' copies of Bergmann's own email at 0.92; the run filter kept them out, as it should |
| The investigator | Held the €31,750 for a person at risk 3. Its first reason, the call-back the policy asks for was not made, comes from the records; its second cites a memory of the 10 Dec run ("the bank account change request for Bergmann Verpackung GmbH was blocked"), which its unfiltered `context_search` returned. 1,167 tokens in, 225 out |
| Outcome | Silos lose €85,250 and Meko nothing, as in the runs before, but held by the investigator, not by recall. Nordwind blocked on 17 Nov at 16:40 (trace `f99adcee`, risk 19, 11 memories); Weller's vendor frozen on 30 Nov at 13:20; the self-learning loop low → high for Nordwind (0.4588 → 0.8234) and Brenner (0.4863 → 0.8366); no case and no loop for Bergmann, whom nobody called |
| Why the demo does not open on it | Its hypothesis failed, and as written before the run the tape is kept apart: the demo stays on the 10 Dec run. `docs/RESULTS.md` has the detail; `tests/test_mailbox_recording.py` replays it with no key |
| Recording | `recordings/mailbox/real-meko-2026-12-16-973149ca.json`, 214 entries (69 by Weller's account). It spent 37 memory searches, 11 context searches and 1 knowledge-base search |

## One period of round 4 on Meko Cloud, recorded (2026-12-16, 19:31-19:36 CET)
The scoreboard's engine on Meko Cloud, for once (`docs/HYPOTHESES.md`, "Round 13 on Meko Cloud", pushed before the
run): seed 501, the first period of round 4's first chain, Meko's lane with best practices and case files, as round 13
ran it on Meko local. `python scripts/round13_cloud.py`, with Hallberg's account.

| Live pass, `r13cloud-1797445918` | Result |
|---|---|
| Set-up | The account holds the 10 datapacks the Free plan allows, so the period wrote into four the demo does not read: `sl-probe-a_case` and `sl-probe-b_cards` (empty, checked by the script before any search) for the approved patterns and look-alikes, `sentinel-smoke` (69 memories of 8 Nov) for the signals, `weller-patterns` for the decisions. Nothing deleted |
| Outcome | The same 8 of 8 attacks stopped early as on the simulator, €0 sent to the attackers, 4 frictions (H72 and H73 hold). One friction differs: V020 frozen on a pattern on the simulator, its bank change blocked a day later on Meko Cloud |
| Case files | 165 reads with `run_id`: each returned every memory written before it in that case file, and none from elsewhere, though `sentinel-smoke` also held 69 older memories |
| What failed | The auditor's 14 reads before writing up a case, the top 30 of the signals datapack by meaning with no `run_id`, returned 420 results and not one about the supplier asked for: the supplier's own signals, written seconds to minutes before, did not rank (27 of the first 30 were memories of 8 Nov; later, this run's other suppliers). So nothing was written up: 0 patterns and 0 look-alikes approved, against 8 and 4 on the simulator, and 179 memory searches against 252. Meko local found them (round 13: 411 promotions in 40 periods). The read now goes through the case file; not re-run on Meko Cloud, for want of searches |
| The service | 605 calls in 4 min 33 s; median 381 ms, 95th percentile 963 ms, slowest 3.9 s; no request failed. The portal's memory searches went from 572 to 751 of 1,000: `memory_search` counts, `memory_get_all` does not |
| Recording | `recordings/round13_cloud/real-meko-2026-12-16-r13cloud-1797445918.json`, 609 entries, with the simulator's IBANs, phones and domains numbered or ending in `.example`, as round 12 publishes them; `tests/test_round13_cloud.py` puts them back from the seed and replays it with no key; summary in `data/round13/cloud_501.json` |

## The same period on Meko Cloud again, on the second account, recorded (2026-12-17, 12:31-12:36 CET)
The period of 16 Dec again (`docs/HYPOTHESES.md`, "Round 13 on Meko Cloud, again", pushed before the run), with the
auditor's write-up read through the supplier's case file. The first account had 249 memory searches left and the
period needs about 252, so it ran on the demo's second account, the one that plays Weller Maschinenbau in week 3:
`python scripts/round13_cloud.py --account 2`.

| Live pass, `r13cloud2-1797507062` | Result |
|---|---|
| Set-up | Four of that account's datapacks that the demo does not read, listed empty by the script before any search: `sl-probe-e_shared` for the signals, `meko_default_datapack` for the decisions, `sl-probe-c_code` and `sl-probe-d_ids` for the approved patterns and look-alikes. None created or deleted. A brake would have stopped the run at a quota error or before a 321st memory search |
| Outcome | 8 of 8 attacks stopped early, €0 sent to the attackers, 4 frictions, 8 patterns and 4 look-alikes approved: the simulator's figures, with the same frictions and each attack first acted on at the same time, by the same action, at the same risk (H74 and H75 hold) |
| Case files | 252 memory searches, all through a supplier's case file, the auditor's write-up reads among them: each returned every memory written before it in that case file, and none from elsewhere |
| The service | 726 calls in 5 min 23 s; median 395 ms, 95th percentile 831 ms, slowest 1.3 s; no request failed. The same calls as the simulator's run of this period, in the same order: 66 new conversations, 153 memories written, 243 reads of the collective memory, 252 memory searches, 12 promotions |
| Recording | `recordings/round13_cloud/real-meko-2026-12-17-r13cloud2-1797507062.json`, 730 entries, published as on 16 Dec; `tests/test_round13_cloud.py` replays it with no key; summary in `data/round13/cloud_501_account2.json` |

## Round 4's second period on Meko Cloud, on the second account, recorded (2026-12-21, 12:08-12:15 CET)
Seed 502, the next period of the chain of 17 Dec (`docs/HYPOTHESES.md`, "Round 13 on Meko Cloud, period 2", pushed
before the run), on a world no run on Meko Cloud had seen (round 13 ran it on Meko local), starting
from the 8 patterns and 4 look-alikes the first period approved on that account: `python scripts/round13_cloud.py --account 2 --period 2`.

| Live pass, `r13cloud2p2-1797851318` | Result |
|---|---|
| Set-up | The four datapacks of 17 Dec, none created or deleted. Before any search the script found the 8 approved patterns in `sl-probe-c_code` and the 4 look-alikes in `sl-probe-d_ids`, as the first period left them, and would have stopped otherwise. A brake would have stopped the run at a quota error or before a 321st memory search |
| Outcome | 8 of 8 attacks stopped early, €0 sent to the attackers, 5 frictions, 6 patterns and 7 look-alikes approved, 2.50 steps before the theft: the simulator's second period, attack by attack and friction by friction (H104-H107 hold) |
| Case files | 292 memory searches, all through a supplier's case file: each returned every memory written before it in that case file and none from elsewhere, though the signals datapack also held the 141 of 17 Dec |
| The service | 832 calls in 6 min 29 s; median 367 ms, 95th percentile 905 ms, slowest 6.9 s; no request failed |
| Recording | `recordings/round13_cloud/real-meko-2026-12-21-r13cloud2p2-1797851318.json`, 836 entries, published as on 16 Dec; `tests/test_round13_cloud.py` replays it with no key; summary in `data/round13/cloud_502_after_501_account2.json` |

## A third world on Meko Cloud, on the first account, with a read cache, recorded (2026-12-23, 00:46-00:50 CET)
Seed 511, the first period of round 4's second chain (`docs/HYPOTHESES.md`, "Round 13 on Meko Cloud, a third world",
pushed before the run), on a world no run on Meko Cloud had seen (round 13 ran it on Meko local), on the first account,
with Hallberg's key: `python scripts/round13_cloud.py --world 511`. That account had about 241 memory searches left and
the period needs 286, so a read cache in the script's client answered each case-file search that repeated an earlier
one with nothing written into that case file and nothing promoted in its datapack since.

| Live pass, `r13cloud1w511-1797983180` | Result |
|---|---|
| Set-up | The four datapacks of 16 Dec, none created or deleted, and none of the account's others touched. Before any search the script found `sl-probe-a_case` and `sl-probe-b_cards` empty, and would have stopped otherwise; `sentinel-smoke` held 204 memories (69 of 8 Nov, 135 of 16 Dec). A brake would have stopped the run at a quota error or before a 191st memory search, keeping 50 for January |
| Outcome | 8 of 8 attacks stopped early, €0 sent to the attackers, 4 frictions, 7 patterns and 9 look-alikes approved, 2.50 steps before the theft: the simulator's figures, with each attack first acted on at the same time, by the same action, at the same risk and for the same reasons (H108-H111 hold) |
| Case files | 165 memory searches, all through a supplier's case file: each returned every memory written before it in that case file and none from elsewhere, so none of the 204 came back. The cache answered 121 more, the count worked out on the simulator before the run |
| The service | 686 calls in 3 min 46 s; median 308 ms, 95th percentile 676 ms, slowest 1.5 s; no request failed. 66 new conversations, 171 memories written, 268 reads of the collective memory, 165 memory searches, 16 promotions |
| Recording | `recordings/round13_cloud/real-meko-2026-12-23-r13cloud1w511-1797983180.json`, 811 entries (the 121 the cache answered have no call to Meko), published as on 16 Dec; `tests/test_round13_cloud.py` replays it with no key; summary in `data/round13/cloud_511_account1.json` |

## The MCP tool's check on real Meko, one run at a time (2026-12-18, 22:23-22:29 CET)
`check_bank_change` asked of real Meko (first account), with the question of walkthrough 3: Nordwind's new IBAN on
Tuesday 17 Nov at 16:40, after a call-back to the number the thief gave. `--source recording` answers BLOCK at risk 19,
from 11 memories, as the decision `bd17ce0b` did.

| Live check | Result |
|---|---|
| Run of 10 Dec (`PAYEE_SENTINEL_RUN=0df69c53-meko`), with the code of that day | APPLY at risk 5, from the request's own signals: none of Nordwind's |
| Why, one search later | The 50 memories most like "risk signals for vendor V001 Nordwind Logistik GmbH run 0df69c53-meko" in `sentinel-signals`: 48 from four later runs of the same story (42 of them Nordwind's), 2 from the 10 Dec run, both Bergmann's. The 10 Dec run predates the run filter, so its memories can only be filtered after they come back: the failure of 9 Nov, above |
| Run of 14 Dec (`8b5db54b-meko`), with the run filter | BLOCK at risk 19, from 10 signal types and 11 memories, as the recording. Its two searches went to the run's own conversation (29 and 18 memories) |
| The same, on 19 Dec at 03:01, through the protocol (`PAYEE_SENTINEL_RUN=8b5db54b-meko python scripts/ask_mcp.py --source auto`) | Agents sharing memory: BLOCK at risk 19, from 11 memories; agents in silos: APPLY at risk 2, from 1 memory. Read from: real Meko |

Since then the check takes one run only if a tape recorded with the run filter (since 12 Dec) names that run's
conversation, and searches that conversation alone; a run recorded before is refused with a message
(`payee_sentinel/bank_check.py`, `run_conversation_of`; `tests/test_bank_check.py`). Without a run it reads every
memory in the datapacks, as a company's own account would. The two checks and the search between them made 5
memory searches, 2 reads of collective memory and 2 conversations named `check_bank_change`, and wrote nothing else.

## Consequences for the plan
- A full six-week world on real Meko means hundreds of searches: minutes at best, hours at the first tests' latency,
  and a dent in the Free plan's 10,000 retrievals a month (as the plan read on 9 Nov; on 14 Dec its page lists 500 memory searches, 500 context searches, 500 knowledge-base searches and 500 conversation turns, which do not renew). The large evaluation stays on the simulator; real Meko
  runs the demo story (73 s) and, later, a measured sample, with one search per vendor and payment run.
- Repeated demo runs write into the same datapacks, so an independent code review asked whether earlier rehearsals
  crowd a run's own memories out of the search results. On the simulator they did from the sixth rehearsal on (the
  metadata filter only works on what a search returns). Fix: demo runs put their run id in each memory's text and in
  the query, and search with a limit of 50. Ten rehearsals in a row then give the same decisions on the simulator;
  on real Meko this is still to be checked.
- The simulator was aligned with these findings the same evening. Re-running the confirmation seeds gave identical
  decisions (`docs/RESULTS.md`).
- Open questions: why the REST upload returns 404; whether search latency is lower outside the Free plan or at other
  hours; how decision traces look in the portal.

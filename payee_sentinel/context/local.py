"""Offline stand-in for Meko, used when there is no API key and for the large evaluation runs.

It keeps Meko's rules that the agents depend on:
- memory belongs to the account and is searchable by all of its agents in the same datapack (`agent_id` is only for
  attribution); nothing crosses datapacks;
- in a datapack shared between accounts, `memory_search` returns only the memories the calling account wrote; the
  datapack's listing (`memory_list`, Meko's Datapack API) returns everyone's, as text without metadata (checked on real
  Meko on 2026-12-03). Here the memory bucket of `context_search` follows `memory_search`;
- promoting a memory is one-way: it leaves the private store (and `memory_search`), joins the shared knowledge side,
  and is listed by `collective()` without its metadata, as real Meko does (checked on 2026-11-08);
- `context_search` answers in separate buckets (memory, knowledge base, conversations), grades itself (high, mid or
  low) and is logged, so the self-learning loop can list weak searches and replay one after context was added;
- artifacts are content-addressed (same bytes, same hash); the Free plan allows 10 datapacks;
- an account reaches another account's datapack only when that account shared it (Meko's Share › Invite People): by its
  id, with its own key; a viewer reads, a contributor also writes. Its other datapacks stay out of reach.

What it does not copy: Meko ranks with embeddings plus keywords and entities, and extracts facts with an LLM. This
simulator stores text as given and ranks by shared words and exact entities (vendor ids, names, IBANs), so it is
stricter than the real service. The README says which numbers come from here and which from real Meko.
"""
from __future__ import annotations

import hashlib
import math
import re
import time
import uuid

from .base import Call, Hit, approx_tokens, now_iso, searched

FREE_DATAPACKS = 10
BANDS = ("low", "mid", "high")
HIGH, MID = 0.75, 0.2       # bands of the best score: the demo's questions get the bands real Meko gave similar
                            # questions in a probe (docs/MEKO_SMOKE.md); on real Meko the demo's own loop went low -> mid
HINTS = {"high": "Strong match: answer from these results.",
         "mid": "Partial match: use these results, and tell the user what is missing.",   # Meko's own wording
         "low": "Little or nothing found: say so rather than guess."}
_WORD = re.compile(r"[a-z0-9][a-z0-9_.\-]*")
_ENTITY = re.compile(r"\b(V\d{3}|E\d{5}|ATK-\d{2}|[A-Z]{2}\d{2}[A-Z0-9]{10,30})\b")


def _words(text: str) -> set[str]:
    return {w.strip(".-") for w in _WORD.findall(text.lower()) if len(w) > 2}


def _score(query: str, text: str) -> float:
    q, d = _words(query), _words(text)
    if not q or not d:
        return 0.0
    overlap = len(q & d) / math.sqrt(len(q) * len(d))
    entities = set(_ENTITY.findall(query)) & set(_ENTITY.findall(text))
    return round(overlap + 0.5 * len(entities), 4)


class LocalMeko:
    def __init__(self) -> None:
        self.calls: list[Call] = []
        self.datapacks: dict[str, str] = {}          # name -> id
        self.conversations: dict[str, dict] = {}
        self.memories: dict[str, dict] = {}
        self.knowledge: dict[str, list[dict]] = {}   # datapack id -> chunks
        self.artifacts: dict[str, bytes] = {}
        self.token_usage: list[dict] = []
        self.searches: list[dict] = []               # every context_search, graded like Meko's self-learning log
        self.last_search: dict = {}
        self.context_searches: list[dict] = []       # this account's own, as on Meko (no token count here)
        self.shared: dict[str, tuple[LocalMeko, str]] = {}   # datapack id -> (the account that shared it, role)
        self.account_id = str(uuid.uuid4())                  # who wrote each memory

    # ---------- bookkeeping ----------
    def _log(self, agent_id, tool, datapack, conversation_id, summary, t0, returned=None) -> None:
        self.calls.append(Call(now_iso(), agent_id, tool, datapack, conversation_id, summary,
                               round((time.perf_counter() - t0) * 1000, 2),
                               approx_tokens(returned) if returned is not None else 0,
                               len(returned) if isinstance(returned, list) else 0))

    def _check(self, datapack_id: str) -> None:
        if datapack_id not in self.datapacks.values():
            raise KeyError(f"datapack {datapack_id} not found")

    # ---------- sharing between accounts ----------
    def invite(self, datapack_id: str, guest: LocalMeko, role: str = "contributor") -> None:
        """Share one of this account's datapacks with another account, as a person does in Meko's portal (Share ›
        Invite People, with a role)."""
        self._check(datapack_id)
        guest.shared[datapack_id] = (self, role)

    def _at(self, datapack_id: str, write: bool = False) -> LocalMeko:
        """The account that holds the datapack: this one, or one that shared it with this one."""
        if datapack_id in self.shared:
            owner, role = self.shared[datapack_id]
            if write and role == "viewer":
                raise PermissionError(f"datapack {datapack_id}: shared with this account as a viewer")
            return owner
        self._check(datapack_id)
        return self

    def _conversation(self, conversation_id: str) -> dict:
        for owner in [self] + [o for o, _ in self.shared.values()]:
            if conversation_id in owner.conversations:
                return owner.conversations[conversation_id]
        raise KeyError(f"conversation {conversation_id} not found")

    # ---------- datapacks and conversations ----------
    def ensure_datapack(self, name: str, description: str = "") -> str:
        t0 = time.perf_counter()
        if name not in self.datapacks:
            if len(self.datapacks) >= FREE_DATAPACKS:
                raise RuntimeError("FREE_TIER_DATAPACK_LIMIT: a Free account has already created 10 datapacks")
            self.datapacks[name] = str(uuid.uuid4())
            self.knowledge[self.datapacks[name]] = []
        self._log("setup", "datapack_create", name, None, description, t0)
        return self.datapacks[name]

    def conversation_create(self, datapack_id, agent_id, title, metadata=None) -> str:
        t0 = time.perf_counter()
        owner = self._at(datapack_id, write=True)
        cid = str(uuid.uuid4())
        owner.conversations[cid] = dict(datapack=datapack_id, agent_id=agent_id, title=title,
                                       metadata=metadata or {}, messages=[])
        self._log(agent_id, "conversation_create", datapack_id, cid, title, t0)
        return cid

    def add_message(self, datapack_id, conversation_id, agent_id, input, output, reasoning=None, plan=None,
                    metadata=None) -> str:
        t0 = time.perf_counter()
        conv = self._conversation(conversation_id)
        mid = str(uuid.uuid4())
        conv["messages"].append(dict(id=mid, agent_id=agent_id, input=input, output=output, reasoning=reasoning,
                                     plan=plan or [], metadata=metadata or {}, at=now_iso()))
        self._log(agent_id, "conversation_add_message", datapack_id, conversation_id, output[:120], t0)
        return mid

    # ---------- memory ----------
    def memory_add(self, datapack_id, conversation_id, agent_id, text, metadata=None) -> list[str]:
        t0 = time.perf_counter()
        owner = self._at(datapack_id, write=True)
        mid = str(uuid.uuid4())
        owner.memories[mid] = dict(id=mid, datapack=datapack_id, conversation_id=conversation_id,
                                  agent_id=agent_id, text=text, metadata=metadata or {}, state="private",
                                  at=now_iso(), by=self.account_id)
        self._log(agent_id, "memory_add", datapack_id, conversation_id, text[:120], t0)
        return [mid]

    def _memory_hits(self, datapack_id: str, query: str, promoted: bool = False, by: str | None = None) -> list[Hit]:
        """Private memories (as real Meko: promoted ones leave `memory_search`); `promoted=True` for the knowledge
        side, where they live after promotion. `by`: only the memories that account wrote."""
        hits = []
        for m in self.memories.values():
            if m["datapack"] != datapack_id or (m["state"] == "promoted") != promoted or by not in (None, m["by"]):
                continue
            s = _score(query, m["text"])
            if s > 0:
                hits.append(Hit(m["id"], m["text"], s, dict(m["metadata"], agent_id=m["agent_id"]),
                                "collective" if m["state"] == "promoted" else "memory"))
        return sorted(hits, key=lambda h: -h.score)

    def memory_search(self, datapack_id, conversation_id, agent_id, query, limit=10, run_id=None) -> list[Hit]:
        """`run_id`, as on real Meko: only the memories written in that conversation."""
        t0 = time.perf_counter()
        owner = self._at(datapack_id)
        hits = [h for h in owner._memory_hits(datapack_id, query, by=self.account_id)
                if run_id is None or owner.memories[h.id]["conversation_id"] == run_id][:limit]
        self._log(agent_id, "memory_search", datapack_id, conversation_id, query, t0, [h.text for h in hits])
        return hits

    def _role(self, datapack_id: str) -> str:
        """This account's role in the datapack: `owner` of its own, else the role it was invited with."""
        return self.shared[datapack_id][1] if datapack_id in self.shared else "owner"

    def memory_list(self, datapack_id, conversation_id=None, agent_id="auditor") -> list[Hit]:
        """Meko's Datapack API listing, as Meko documents it and as it answered on 2026-12-09: the owner and
        maintainers get every member's memories, a member (contributor) or viewer only its own. Like Meko, it gives
        the text without the metadata; `is_mine` says whether the calling account wrote it."""
        t0 = time.perf_counter()
        everyone = self._role(datapack_id) in ("owner", "maintainer")
        out = [Hit(m["id"], m["text"], 1.0, dict(agent_id=m["agent_id"], is_mine=m["by"] == self.account_id), "memory")
               for m in self._at(datapack_id).memories.values()
               if m["datapack"] == datapack_id and m["state"] == "private" and (everyone or m["by"] == self.account_id)]
        self._log(agent_id, "memory_list", datapack_id, conversation_id, f"{len(out)} memories", t0,
                  [h.text for h in out])
        return out

    def _context_hits(self, datapack_id: str, query: str, limit: int, by: str | None = None) -> dict[str, list[Hit]]:
        conv = []
        for cid, c in self.conversations.items():
            if c["datapack"] != datapack_id:
                continue
            for msg in c["messages"]:
                text = f"{msg['input']}\n{msg['output']}\n{msg['reasoning'] or ''}"
                s = _score(query, text)
                if s > 0:
                    conv.append(Hit(msg["id"], msg["output"], s, dict(msg["metadata"], agent_id=msg["agent_id"],
                                                                      conversation_id=cid), "conversation"))
        return {"memory": self._memory_hits(datapack_id, query, by=by)[:limit],
                "knowledge_base": self._kb_hits(datapack_id, query)[:limit],
                "conversation": sorted(conv, key=lambda h: -h.score)[:limit]}

    @staticmethod
    def _band(out: dict[str, list[Hit]]) -> tuple[str, float]:
        best = max((h.score for b in out.values() for h in b), default=0.0)
        return ("high" if best >= HIGH else "mid" if best >= MID else "low"), best

    def context_search(self, datapack_id, conversation_id, agent_id, query, limit=10) -> dict[str, list[Hit]]:
        """Like Meko, grades the search (`last_search`) and logs it for the self-learning loop."""
        t0 = time.perf_counter()
        owner = self._at(datapack_id)                # the search log belongs to the datapack, so to its account
        out = owner._context_hits(datapack_id, query, limit, by=self.account_id)
        band, best = self._band(out)
        owner.searches.append(dict(id=str(uuid.uuid4()), datapack=datapack_id, query=query, agent_id=agent_id,
                                    band=band, best_score=best, at=now_iso(), by=self.account_id))
        self.last_search = dict(quality=band, hint=HINTS[band])
        self._log(agent_id, "context_search", datapack_id, conversation_id, query, t0,
                  [h.text for b in out.values() for h in b])
        self.context_searches.append(searched(self.calls[-1], self.last_search))
        return out

    # ---------- self-learning (Meko's to-do list of weak searches, and replays to check a fix) ----------
    def selflearning_status(self, datapack_id, conversation_id) -> dict:
        t0 = time.perf_counter()
        rows = [r for r in self._at(datapack_id).searches if r["datapack"] == datapack_id]
        weak = [r for r in rows if r["band"] != "high"]
        out = dict(quality=dict(pct=round(100 * (len(rows) - len(weak)) / len(rows)) if rows else None,
                                searches=len(rows), high=len(rows) - len(weak)),
                   open_fixes=["add_context"] if weak else [],
                   todos=[dict(id="add_context", searches=len(weak),
                               examples=[dict(log_id=r["id"], label=r["query"][:60]) for r in weak[-3:]])])
        self._log("auditor", "selflearning_status", datapack_id, conversation_id,
                  f"{len(rows) - len(weak)} of {len(rows)} searches strong", t0)
        return out

    def search_log(self, datapack_id, conversation_id, query, since=None) -> dict | None:
        """The newest logged search with exactly this query, made at `since` or later (an ISO time)."""
        t0 = time.perf_counter()
        row = next((r for r in reversed(self._at(datapack_id).searches) if r["datapack"] == datapack_id and r["query"] == query
                    and (since is None or r["at"] >= since)), None)
        self._log("auditor", "selflearning_query_log", datapack_id, conversation_id, query, t0)
        return row

    def query_log(self, datapack_id, conversation_id, since=None) -> list[dict]:
        """Every logged search of the datapack, oldest first, made at `since` or later (an ISO time), with Meko's
        field names."""
        t0 = time.perf_counter()
        rows = [dict(id=r["id"], query=r["query"], agent_id=r["agent_id"], band=r["band"], best_score=r["best_score"],
                     searched_at=r["at"]) for r in self._at(datapack_id).searches
                if r["datapack"] == datapack_id and (since is None or r["at"] >= since)]
        self._log("auditor", "selflearning_query_log", datapack_id, conversation_id, f"{len(rows)} searches", t0)
        return rows

    def selflearning_verify(self, datapack_id, conversation_id, log_id) -> dict:
        """Replay a logged search as it would run now; like Meko, the replay is not logged itself."""
        t0 = time.perf_counter()
        owner = self._at(datapack_id)
        row = next(r for r in owner.searches if r["id"] == log_id)
        band, best = self._band(owner._context_hits(datapack_id, row["query"], 10, by=row["by"]))
        out = dict(query=row["query"], before=dict(band=row["band"], best_score=row["best_score"]),
                   after=dict(band=band, best_score=best),
                   outcome="improved" if BANDS.index(band) > BANDS.index(row["band"]) else "unchanged")
        self._log("auditor", "selflearning_verify", datapack_id, conversation_id, f"{row['band']} -> {band}", t0)
        return out

    def collective(self, datapack_id, conversation_id, agent_id) -> list[Hit]:
        """Promoted memories, newest first, at most 20 (like Meko's `memory_get_all(promoted=True)`). As in Meko,
        they come back without their metadata."""
        t0 = time.perf_counter()
        out = [Hit(m["id"], m["text"], 1.0, {}, "collective")
               for m in reversed(list(self._at(datapack_id).memories.values()))
               if m["datapack"] == datapack_id and m["state"] == "promoted"][:20]
        self._log(agent_id, "memory_get_all", datapack_id, conversation_id, "collective memory", t0,
                  [h.text for h in out])
        return out

    def promoted_list(self, datapack_id, conversation_id=None, agent_id="auditor") -> list[Hit]:
        """Every promoted memory in the datapack, for any member whatever its role (Meko's `memory_get_all` with
        `promoted=True`, every page). As in Meko, the text without the metadata."""
        t0 = time.perf_counter()
        out = [Hit(m["id"], m["text"], 1.0, dict(agent_id=m["agent_id"]), "collective")
               for m in self._at(datapack_id).memories.values()
               if m["datapack"] == datapack_id and m["state"] == "promoted"]
        self._log(agent_id, "memory_get_all", datapack_id, conversation_id, f"{len(out)} promoted memories", t0,
                  [h.text for h in out])
        return out

    # ---------- learnings and promotion (Datapack API) ----------
    def list_learnings(self, datapack_id) -> list[Hit]:
        """Memories waiting for a promote-or-keep decision. Meko picks them itself; here, the ones an agent marked
        as candidates (`metadata.learning_candidate`), newest first, at most 5 like Meko."""
        t0 = time.perf_counter()
        out = [Hit(m["id"], m["text"], 1.0, m["metadata"], "memory")
               for m in reversed(list(self._at(datapack_id).memories.values()))
               if m["datapack"] == datapack_id and m["state"] == "private"
               and m["metadata"].get("learning_candidate")][:5]
        self._log("reviewer", "list_learnings", datapack_id, None, f"{len(out)} candidates", t0)
        return out

    def promote(self, datapack_id, memory_ids) -> list[str]:
        """Like Meko: only the datapack's owner and maintainers promote (a contributor or viewer is refused, 403 on
        Meko), and they may promote any member's memory in it."""
        t0 = time.perf_counter()
        if self._role(datapack_id) not in ("owner", "maintainer"):
            raise PermissionError(f"datapack {datapack_id}: only datapack owners and maintainers are allowed to promote")
        moved, owner = [], self._at(datapack_id, write=True)
        for mid in memory_ids:
            m = owner.memories.get(mid)
            if m and m["datapack"] == datapack_id and m["state"] == "private":
                m["state"] = "promoted"
                moved.append(mid)
        self._log("reviewer", "promote_memories", datapack_id, None, f"promoted {len(moved)}", t0)
        return moved

    # ---------- knowledge base ----------
    def knowledge_upload(self, datapack_id, filename, content: bytes, conversation_id=None) -> str:
        t0 = time.perf_counter()
        owner = self._at(datapack_id, write=True)
        text = content.decode("utf-8")
        doc_id = hashlib.sha256(content).hexdigest()[:16]
        chunks = [c.strip() for c in re.split(r"\n(?=#)|\n\s*\n", text) if c.strip()]
        owner.knowledge[datapack_id] = [c for c in owner.knowledge[datapack_id] if c["doc"] != doc_id]
        owner.knowledge[datapack_id] += [dict(doc=doc_id, file=filename, n=i, text=c) for i, c in enumerate(chunks)]
        self._log("setup", "knowledgebase_upload", datapack_id, None, f"{filename}: {len(chunks)} chunks", t0)
        return doc_id

    def knowledge_ready(self, datapack_id, key, conversation_id=None, timeout=60.0) -> str:
        return "completed"          # indexed at once here; real Meko takes a few seconds

    def _kb_hits(self, datapack_id: str, query: str) -> list[Hit]:
        hits = [Hit(f"{c['doc']}#{c['n']}", c["text"], _score(query, c["text"]), dict(file=c["file"]),
                    "knowledge_base") for c in self.knowledge.get(datapack_id, [])]
        hits += self._memory_hits(datapack_id, query, promoted=True)
        return sorted([h for h in hits if h.score > 0], key=lambda h: -h.score)

    def knowledge_search(self, datapack_id, conversation_id, agent_id, query, limit=5) -> list[Hit]:
        t0 = time.perf_counter()
        hits = self._at(datapack_id)._kb_hits(datapack_id, query)[:limit]
        self._log(agent_id, "knowledgebase_search", datapack_id, conversation_id, query, t0, [h.text for h in hits])
        return hits

    # ---------- artifacts and tokens ----------
    def artifact_put(self, datapack_id, conversation_id, agent_id, filename, content: bytes, content_type) -> str:
        t0 = time.perf_counter()
        h = hashlib.sha256(content).hexdigest()
        self.artifacts[h] = content
        self._log(agent_id, "artifact_put", datapack_id, conversation_id, f"{filename} ({len(content)} bytes)", t0)
        return h

    def artifact_get(self, datapack_id, conversation_id, agent_id, content_hash) -> bytes:
        t0 = time.perf_counter()
        data = self.artifacts[content_hash]
        self._log(agent_id, "artifact_get", datapack_id, conversation_id, content_hash[:12], t0)
        return data

    def track_tokens(self, datapack_id, conversation_id, name, input_tokens, output_tokens, model) -> None:
        t0 = time.perf_counter()
        self.token_usage.append(dict(conversation_id=conversation_id, name=name, input_tokens=input_tokens,
                                     output_tokens=output_tokens, model=model))
        self._log(name, "track_token_usage", datapack_id, conversation_id, f"{input_tokens}+{output_tokens}", t0)

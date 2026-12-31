"""Real Meko: the remote MCP server (`/mcp`, Streamable HTTP) plus the Datapack REST API.

Meko has no Python SDK yet, so this speaks JSON-RPC over HTTP directly. The MCP part follows the reference client in
yugabyte/canned-agents (`adlc-review-agent/src/adlc_review_agent/meko_client.py`, Apache-2.0): initialize once, keep
the `Mcp-Session-Id`, read SSE or JSON replies, unwrap double-encoded JSON. Rules from Meko's docs that matter here:
- every request needs `Authorization: Bearer mko_tkn_...` and a `User-Agent`;
- almost every tool needs a `conversation_id`, so agents call `conversation_create` first;
- listing learnings and promoting memories go through the REST API (`/memories?scope=learnings`,
  `/promote-memories`).

Checked against the real service on 2026-11-08 (`scripts/meko_smoke.py`, `docs/MEKO_SMOKE.md`):
- `memory_add` wants `metadata` as a JSON *string*; searches give it back as an object, and explicit text is stored
  as written (only memories extracted from saved conversations are rewritten by Meko's LLM);
- `context_search` answers `{"results": {"memory": [...], "knowledge_base": [...], "conversation": {"hits": [...]}},
  "token_savings": {...}, "match_quality": ...}`;
- the REST knowledge upload answered 404, so files go through `knowledgebase_upload_document` (a presigned S3 POST);
- searches took 12-16 s in the first tests (19:20) and 1.7 s median (5.3 s max) in a full demo run at midnight, so
  agents search once per vendor and decision, not per signal.
"""
from __future__ import annotations

import base64
from datetime import datetime, timedelta
import hashlib
import itertools
import json
import os
import time
from typing import Any

import httpx

from .base import Call, Hit, approx_tokens, now_iso, searched

MCP_URL = os.environ.get("MEKO_MCP_URL", "https://mcp.mekodata.ai/mcp")
API_URL = os.environ.get("MEKO_API_URL", "https://api.mekodata.ai/api/v1")
USER_AGENT = "payee-sentinel/0.1"
# Meko local (github.com/yugabyte/meko, on Linux or an Apple-silicon Mac) serves the same MCP server and REST API on
# this computer; its `meko token` is a plain token, not a Meko Cloud key.
LOCAL = MCP_URL.startswith(("http://127.0.0.1", "http://localhost"))


class MekoError(RuntimeError):
    pass


def _unwrap(text: str) -> Any:
    try:
        parsed: Any = json.loads(text)
    except ValueError:
        return text
    while isinstance(parsed, str):  # some tools double-encode their result
        try:
            parsed = json.loads(parsed)
        except ValueError:
            break
    return parsed


# These tools' callers read an error as «not known yet» (a file just uploaded, the search log) or only keep accounts:
# their reply comes back as it is. In any other tool's reply, an error is raised (`_failed`).
LENIENT = {"knowledgebase_document_status", "selflearning_status", "selflearning_query_log", "selflearning_verify",
           "track_token_usage"}


def _failed(out: Any) -> str | None:
    """What a tool's reply says went wrong, if it does. Meko answers a call a tool cannot do with a normal result
    (`isError` false) that holds `{"error": code, "detail": ...}`, a used-up quota among them
    (`free_tier_limit_reached`), or a text that starts with «Error». Read as data, that would be an empty search, a
    memory with no id or no approved pattern; Meko's docs say such a result is unknown, not empty (read on 28 Dec)."""
    if isinstance(out, dict) and (out.get("error") or set(out) == {"detail"}):
        return json.dumps(out, ensure_ascii=False)
    if isinstance(out, str) and out.startswith(("Error:", "Error calling tool")):
        return out
    return None


def _items(obj: Any) -> list[dict]:
    if isinstance(obj, list):
        return [x for x in obj if isinstance(x, dict)]
    if isinstance(obj, dict):
        for key in ("results", "items", "memories", "hits", "documents", "data"):
            if key in obj:
                return _items(obj[key])
    return []


def _text(item: dict) -> str:
    for key in ("memory", "text", "content", "chunk_text", "chunk", "output", "document", "data"):
        if isinstance(item.get(key), str):
            return item[key]
    return json.dumps(item)[:500]


def _hits(obj: Any, source: str) -> list[Hit]:
    out = []
    for i in _items(obj):
        meta = i.get("metadata") or {}
        if isinstance(meta, str):
            try:
                meta = json.loads(meta)
            except ValueError:
                meta = {"raw": meta}
        out.append(Hit(str(i.get("id") or i.get("memory_id") or i.get("document_id") or ""), _text(i),
                       float(i.get("score") or i.get("rerank_score") or 0.0), dict(meta, agent_id=i.get("agent_id")),
                       source))
    return out


class MekoClient:
    def __init__(self, api_key: str | None = None, timeout: float = 60.0,
                 transport: httpx.BaseTransport | None = None, collective_window: int | None = 20) -> None:
        self.collective_window = collective_window    # newest approved memories the agents read (None: all of them)
        self.api_key = api_key or os.environ.get("MEKO_API_KEY", "")
        if not (self.api_key.startswith("mko_tkn_") or (LOCAL and self.api_key)):
            raise MekoError("MEKO_API_KEY missing or not a Meko key (it starts with mko_tkn_; Meko local: `meko token`)")
        self.calls: list[Call] = []
        self._http = httpx.Client(timeout=timeout, transport=transport)
        self._session: str | None = None
        self._ids = itertools.count(1)
        self._ready = False
        self._datapacks: dict[str, str] = {}
        self.last_search: dict = {}
        self.context_searches: list[dict] = []        # every context_search: Meko's grade and its token count

    # ---------- transport ----------
    def _headers(self, json_body: bool = True) -> dict[str, str]:
        h = {"Authorization": f"Bearer {self.api_key}", "User-Agent": USER_AGENT}
        if json_body:
            h["Content-Type"] = "application/json"
        return h

    def _rpc(self, method: str, params: dict | None = None) -> Any:
        rid = next(self._ids)
        headers = dict(self._headers(), Accept="application/json, text/event-stream")
        if self._session:
            headers["Mcp-Session-Id"] = self._session
        res = self._http.post(MCP_URL, headers=headers,
                              json={"jsonrpc": "2.0", "id": rid, "method": method, "params": params})
        self._session = res.headers.get("mcp-session-id") or self._session
        res.raise_for_status()
        if "text/event-stream" in res.headers.get("content-type", ""):
            payload = None
            for line in res.text.splitlines():
                if line.startswith("data:"):
                    data = json.loads(line[5:].strip())
                    if str(data.get("id")) == str(rid):
                        payload = data
            if payload is None:
                raise MekoError("Meko MCP: no reply in the event stream")
        else:
            payload = res.json()
        if payload.get("error"):
            raise MekoError(f"Meko MCP error {payload['error'].get('code')}: {payload['error'].get('message')}")
        return payload.get("result")

    def _tool(self, agent_id: str, name: str, args: dict, summary: str = "") -> Any:
        if not self._ready:
            self._rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                     "clientInfo": {"name": "payee-sentinel", "version": "0.1"}})
            headers = dict(self._headers(), Accept="application/json, text/event-stream")
            if self._session:
                headers["Mcp-Session-Id"] = self._session
            self._http.post(MCP_URL, headers=headers, json={"jsonrpc": "2.0", "method": "notifications/initialized"})
            self._ready = True
        t0 = time.perf_counter()
        result = self._rpc("tools/call", {"name": name, "arguments": {k: v for k, v in args.items()
                                                                       if v is not None}})
        texts = [c.get("text", "") for c in (result or {}).get("content", []) if c.get("type") == "text"]
        if (result or {}).get("isError"):
            raise MekoError(f"{name}: " + ("\n".join(texts) or "failed"))
        out = _unwrap(texts[0]) if texts else result
        if name not in LENIENT and (why := _failed(out)):
            raise MekoError(f"{name}: {why}")
        returned, found = 0, 0
        if name.endswith("search"):
            body = out.get("results", out) if isinstance(out, dict) else out
            buckets = body.values() if isinstance(body, dict) else [body]
            hits = [h for b in buckets for h in _hits(b.get("hits", []) if isinstance(b, dict) else b, "")]
            returned, found = approx_tokens(" ".join(h.text for h in hits)), len(hits)
        self.calls.append(Call(now_iso(), agent_id, name, args.get("datapack_id", ""), args.get("conversation_id"),
                               summary or name, round((time.perf_counter() - t0) * 1000, 1), returned, found))
        return out

    def _rest(self, method: str, path: str, **kw) -> Any:
        t0 = time.perf_counter()
        res = self._http.request(method, API_URL + path, headers=self._headers("json" in kw), **kw)
        if res.status_code >= 400:
            raise MekoError(f"{method} {path}: {res.status_code} {res.text[:300]}")
        self.calls.append(Call(now_iso(), "rest", f"{method} {path.split('?')[0]}", "", None, "",
                               round((time.perf_counter() - t0) * 1000, 1)))
        return res.json().get("data")

    # ---------- datapacks and conversations ----------
    def ensure_datapack(self, name: str, description: str = "") -> str:
        if name in self._datapacks:
            return self._datapacks[name]
        found = self._rest("GET", f"/datapacks?limit=100&name={name}")
        items = found.get("items", []) if isinstance(found, dict) else found
        for item in items or []:
            if item.get("datapack_name") == name:
                self._datapacks[name] = item["datapack_id"]
                return item["datapack_id"]
        made = self._rest("POST", "/datapacks", json={"name": name, "description": description})
        self._datapacks[name] = made["datapack_id"]
        return made["datapack_id"]

    def conversation_create(self, datapack_id, agent_id, title, metadata=None) -> str:
        out = self._tool(agent_id, "conversation_create", dict(datapack_id=datapack_id, agent_id=agent_id,
                                                                title=title, metadata=metadata), title)
        cid = out.get("conversation_id") or out.get("id") if isinstance(out, dict) else None
        if not cid:
            raise MekoError(f"conversation_create: no id in {str(out)[:200]}")
        return cid

    def add_message(self, datapack_id, conversation_id, agent_id, input, output, reasoning=None, plan=None,
                    metadata=None) -> str:
        out = self._tool(agent_id, "conversation_add_message", dict(
            datapack_id=datapack_id, conversation_id=conversation_id, agent_id=agent_id, input=input, output=output,
            reasoning=reasoning, plan=plan, metadata=json.dumps(metadata) if metadata is not None else None),
            output[:120])
        return str(out.get("message_id") or out.get("id") or "") if isinstance(out, dict) else ""

    # ---------- memory ----------
    def memory_add(self, datapack_id, conversation_id, agent_id, text, metadata=None) -> list[str]:
        out = self._tool(agent_id, "memory_add", dict(
            datapack_id=datapack_id, conversation_id=conversation_id, agent_id=agent_id, text=text,
            metadata=json.dumps(metadata) if metadata is not None else None), text[:120])
        return [str(i.get("id")) for i in _items(out) if i.get("id")]

    def memory_search(self, datapack_id, conversation_id, agent_id, query, limit=10, run_id=None) -> list[Hit]:
        """`run_id`: Meko returns only the memories written in that conversation (`memory_add`'s `conversation_id`;
        `conversation_id` here only nests the trace). Checked live on 12 Dec (docs/MEKO_SMOKE.md)."""
        out = self._tool(agent_id, "memory_search", dict(datapack_id=datapack_id, conversation_id=conversation_id,
                                                          agent_id=agent_id, query=query, limit=limit, run_id=run_id),
                         query)
        if isinstance(out, dict) and (out.get("error") or isinstance(out.get("detail"), str)):
            raise MekoError(f"memory_search failed: {out}")
        return _hits(out, "memory")

    def memory_list(self, datapack_id, conversation_id=None, agent_id="auditor") -> list[Hit]:
        """The datapack's memories as the Datapack API lists them, page by page: each memory's text but not its
        metadata (the account names and e-mails it also returns are left out here). What it lists depends on the
        caller's role: the owner and maintainers get every member's memories, a member (contributor) or viewer only
        its own. On 2026-12-03 and 12-06 a contributor's listing still held every member's memories, and week 3 read
        the consortium from it; on 2026-12-09 it held only the caller's own, as Meko documents, so since then the
        consortium's records travel by promotion (`promoted_list`)."""
        t0, before, out, page = time.perf_counter(), len(self.calls), [], 1
        while True:
            body = self._rest("GET", f"/memories?datapack_id={datapack_id}&page={page}&page_size=100")
            items = _items(body)
            out += [Hit(str(i.get("id") or ""), str(i.get("data") or ""), 1.0,
                        dict(agent_id=i.get("agent_id"), is_mine=bool(i.get("is_mine"))), "memory") for i in items]
            pages = int(body.get("total_pages") or 1) if isinstance(body, dict) else 1
            if not items or page >= pages:
                break
            page += 1
        del self.calls[before:]                       # one entry in the audit view, as for an MCP tool
        self.calls.append(Call(now_iso(), agent_id, "memory_list", datapack_id, conversation_id,
                               f"{len(out)} memories", round((time.perf_counter() - t0) * 1000, 1),
                               approx_tokens(" ".join(h.text for h in out)), len(out)))
        return out

    def promoted_list(self, datapack_id, conversation_id=None, agent_id="auditor") -> list[Hit]:
        """Every promoted memory in a datapack, page by page (`memory_get_all` with `promoted=True`). Promotion is how
        a memory becomes shared on Meko: only the datapack's owner and maintainers may promote (a contributor's key
        gets 403), they may promote any member's memory, and every member reads the result, whatever its role
        (checked on 2026-12-09 with both keys: the text came back byte for byte). Like `collective`, it gives the text
        without the metadata; who promoted each memory is left out here."""
        t0, before, out, page = time.perf_counter(), len(self.calls), [], 1
        conv = conversation_id or self.conversation_create(datapack_id, agent_id, "promoted memories")
        while True:
            body = self._tool(agent_id, "memory_get_all", dict(datapack_id=datapack_id, conversation_id=conv,
                                                               agent_id=agent_id, promoted=True, page=page,
                                                               page_size=100))
            items = body.get("promoted_memories", []) if isinstance(body, dict) else []
            out += [Hit(str(i.get("id") or ""), str(i.get("data") or ""), 1.0,
                        dict(agent_id=i.get("agent_id"), promoted_at=i.get("promoted_to_kb_at")), "collective")
                    for i in items]
            if not items or page >= int(body.get("total_pages") or 1):
                break
            page += 1
        del self.calls[before:]                       # one entry in the audit view, as for an MCP tool
        self.calls.append(Call(now_iso(), agent_id, "memory_get_all", datapack_id, conv,
                               f"{len(out)} promoted memories", round((time.perf_counter() - t0) * 1000, 1),
                               approx_tokens(" ".join(h.text for h in out)), len(out)))
        return out

    def context_search(self, datapack_id, conversation_id, agent_id, query, limit=10) -> dict[str, list[Hit]]:
        """Meko grades every `context_search` (`match_quality`: high, mid or low, with a hint for the agent) and logs
        it for the self-learning loop; `last_search` keeps that verdict and Meko's `token_savings`."""
        out = self._tool(agent_id, "context_search", dict(datapack_id=datapack_id, conversation_id=conversation_id,
                                                           agent_id=agent_id, query=query, limit=limit), query)
        self.last_search = (dict(quality=out.get("match_quality"), hint=out.get("agent_hint"),
                                 token_savings=out.get("token_savings")) if isinstance(out, dict) else {})
        self.context_searches.append(searched(self.calls[-1], self.last_search))
        buckets = out.get("results", out) if isinstance(out, dict) else {}
        conv = buckets.get("conversation") or {}
        return {"memory": _hits(buckets.get("memory") or [], "memory"),
                "knowledge_base": _hits(buckets.get("knowledge_base") or [], "knowledge_base"),
                "conversation": _hits(conv.get("hits", []) if isinstance(conv, dict) else conv, "conversation")}

    def collective(self, datapack_id, conversation_id, agent_id) -> list[Hit]:
        """Promoted memories, newest first. They no longer appear in `memory_search` and lose their metadata, so
        callers read what they need from the text. By default this is the first page, the newest 20, as on the
        offline simulator (the "20-memory window", docs/RESULTS.md round 3). With `collective_window=None` it reads
        them all: Meko local's `memory_get_all` ignores `page`, so when it says there are more (`total`), the rest
        come from the REST listing its web UI uses, which pages (round 13's check without the window)."""
        t0, before = time.perf_counter(), len(self.calls)
        args = dict(datapack_id=datapack_id, conversation_id=conversation_id, agent_id=agent_id, promoted=True)
        if self.collective_window is None:
            args.update(page=1, page_size=100)
        body = self._tool(agent_id, "memory_get_all", args, "collective memory")
        items = body.get("promoted_memories", []) if isinstance(body, dict) else []
        total = int(body.get("total") or len(items)) if isinstance(body, dict) else len(items)
        if self.collective_window is not None:
            items = items[:self.collective_window]
        elif len(items) < total:
            listed, page = [], 1
            try:                                       # checked on Meko local only: elsewhere, keep the first page
                while True:
                    rest = self._rest("GET", f"/promoted-memories?datapack_id={datapack_id}&page={page}&page_size=100")
                    rows = rest.get("promoted_memories", []) if isinstance(rest, dict) else []
                    listed += rows
                    if not rows or page >= int(rest.get("total_pages") or 1):
                        break
                    page += 1
                items = listed if len(listed) >= len(items) else items
            except (MekoError, httpx.HTTPError):
                pass
        out = [Hit(str(i.get("id")), str(i.get("data", "")), 1.0, {"promoted_at": i.get("promoted_to_kb_at")},
                   "collective") for i in items]
        # One entry in the audit view, with what came back: the generic count looks for search hits, so until 13 Dec
        # every read of the collective memory was logged as finding 0 (the recordings up to 10 Dec show that)
        del self.calls[before:]
        self.calls.append(Call(now_iso(), agent_id, "memory_get_all", datapack_id, conversation_id,
                               "collective memory", round((time.perf_counter() - t0) * 1000, 1),
                               approx_tokens(" ".join(h.text for h in out)), len(out)))
        return out

    # ---------- learnings and promotion ----------
    def list_learnings(self, datapack_id) -> list[Hit]:
        return _hits(self._rest("GET", f"/memories?datapack_id={datapack_id}&scope=learnings"), "memory")

    def promote(self, datapack_id, memory_ids) -> list[str]:
        out = self._rest("POST", "/promote-memories", json={"datapack_id": datapack_id, "memory_ids": memory_ids})
        return list(out.get("inserted_ids", [])) + list(out.get("updated_ids", []))

    # ---------- knowledge base and artifacts ----------
    def knowledge_upload(self, datapack_id, filename, content: bytes, conversation_id: str | None = None) -> str:
        """Ask Meko for a presigned S3 POST, send the file there, and return the document key (indexing goes on in
        the background; `knowledgebase_document_status` reports it)."""
        cid = conversation_id or self.conversation_create(datapack_id, "setup", "knowledge upload")
        out = self._tool("setup", "knowledgebase_upload_document", dict(
            datapack_id=datapack_id, conversation_id=cid, filename=filename, size=len(content),
            content_hash=hashlib.sha256(content).hexdigest(),
            content_head_base64=base64.b64encode(content[:3072]).decode()), filename)
        if not out.get("already_uploaded"):
            res = httpx.post(out["url"], data=out.get("fields") or {}, files={"file": (filename, content)},
                             timeout=60)
            if res.status_code >= 300:
                raise MekoError(f"knowledge upload to storage failed: {res.status_code} {res.text[:200]}")
        return out.get("key", "")

    def knowledge_ready(self, datapack_id, key, conversation_id=None, timeout=60.0) -> str:
        """Wait until an uploaded document is indexed (about 10 s in our tests); returns its last state."""
        cid = conversation_id or self.conversation_create(datapack_id, "setup", "knowledge status")
        state, until = "unknown", time.monotonic() + timeout
        while time.monotonic() < until:
            out = self._tool("setup", "knowledgebase_document_status", dict(datapack_id=datapack_id,
                                                                             conversation_id=cid, document_key=key))
            state = out.get("state", "unknown") if isinstance(out, dict) else str(out)
            if state in ("completed", "failed", "abandoned", "oversized"):
                break
            time.sleep(3)
        return state

    # ---------- self-learning ----------
    def selflearning_status(self, datapack_id, conversation_id) -> dict:
        """Meko's to-do list for the datapack: how many recent searches found a strong match, and which to fix."""
        return self._tool("auditor", "selflearning_status", dict(datapack_id=datapack_id,
                                                                  conversation_id=conversation_id, last="1d"),
                          "self-learning status")

    def search_log(self, datapack_id, conversation_id, query, since=None) -> dict | None:
        """The newest logged search with exactly this query, made at `since` or later (an ISO time, with two minutes
        of slack for clock differences), so that an earlier run's identical question is not picked. Meko writes the
        log in the background, so this tries a few times."""
        floor = datetime.fromisoformat(since) - timedelta(minutes=2) if since else None
        for _ in range(4):
            out = self._tool("auditor", "selflearning_query_log", dict(datapack_id=datapack_id,
                                                                        conversation_id=conversation_id, band="all",
                                                                        last="1d"), "search log")
            row = next((r for r in out.get("rows", []) if r.get("query") == query and (
                floor is None or datetime.fromisoformat(str(r.get("searched_at"))) >= floor)), None) \
                if isinstance(out, dict) else None
            if row:
                return row
            time.sleep(3)
        return None

    def query_log(self, datapack_id, conversation_id, since=None) -> list[dict]:
        """Every search Meko logged for the datapack in the last day, oldest first, made at `since` or later (with
        two minutes of slack, as in `search_log`): the rows `payee_sentinel.learning_series` replays."""
        floor = datetime.fromisoformat(since) - timedelta(minutes=2) if since else None
        out = self._tool("auditor", "selflearning_query_log", dict(datapack_id=datapack_id,
                                                                    conversation_id=conversation_id, band="all",
                                                                    last="1d"), "search log")
        rows = [r for r in (out.get("rows", []) if isinstance(out, dict) else [])
                if floor is None or datetime.fromisoformat(str(r.get("searched_at"))) >= floor]
        return sorted(rows, key=lambda r: str(r.get("searched_at")))

    def selflearning_verify(self, datapack_id, conversation_id, log_id) -> dict:
        """Replay a logged search now, and get its band before and after (the replay counts as a search)."""
        return self._tool("auditor", "selflearning_verify", dict(datapack_id=datapack_id,
                                                                  conversation_id=conversation_id, log_id=log_id),
                          "replay a weak search")

    def knowledge_search(self, datapack_id, conversation_id, agent_id, query, limit=5) -> list[Hit]:
        out = self._tool(agent_id, "knowledgebase_search", dict(datapack_id=datapack_id,
                                                                 conversation_id=conversation_id, agent_id=agent_id,
                                                                 query=query, limit=limit), query)
        return _hits(out, "knowledge_base")

    def artifact_put(self, datapack_id, conversation_id, agent_id, filename, content: bytes, content_type) -> str:
        out = self._tool(agent_id, "artifact_put", dict(
            datapack_id=datapack_id, conversation_id=conversation_id, agent_id=agent_id, filename=filename,
            content_type=content_type, content_base64=base64.b64encode(content).decode()), filename)
        return out.get("content_hash", "") if isinstance(out, dict) else ""

    def artifact_get(self, datapack_id, conversation_id, agent_id, content_hash) -> bytes:
        out = self._tool(agent_id, "artifact_get", dict(datapack_id=datapack_id, conversation_id=conversation_id,
                                                         agent_id=agent_id, content_hash=content_hash), content_hash)
        data = out.get("content_base64") if isinstance(out, dict) else None
        return base64.b64decode(data) if data else b""

    def track_tokens(self, datapack_id, conversation_id, name, input_tokens, output_tokens, model) -> None:
        self._tool(name, "track_token_usage", dict(
            datapack_id=datapack_id, conversation_id=conversation_id, name=name, input_tokens=input_tokens,
            output_tokens=output_tokens, total_tokens=input_tokens + output_tokens, model=model))

"""Payee Sentinel as an MCP server: `check_bank_change`, for an assistant or an ERP, over stdio.

A clerk tells the assistant (Claude Desktop, or any MCP client, an ERP's included) that a supplier sent new bank
details, and the assistant calls `check_bank_change` before anything is applied or paid. The answer is the agents'
fixed rule (`bank_check.py`) on what they remember in Meko: block, hold, call back first or apply, with the risk, each
signal behind it and the ids of the memories it came from. The assistant explains the answer; it cannot change it.

    python -m payee_sentinel.mcp_server                       # the recording without a key, real Meko with one
    python -m payee_sentinel.mcp_server --source simulator

MCP's stdio transport is JSON-RPC 2.0, one message per line on stdin and stdout, so the server speaks it directly, as
`context/meko.py` speaks MCP to Meko as a client: nothing beyond the standard library and this package. It answers
`initialize`, `ping`, `tools/list` and `tools/call` (and empty lists of resources and prompts); everything it logs goes
to stderr, which the transport leaves free. Tools: `check_bank_change`, and `list_suppliers`, the suppliers it knows.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import sys
import traceback
from typing import Any

from .bank_check import CALLBACKS, DECISIONS, END, SOURCES, VIEWS, check_bank_change, list_suppliers, open_world
from .story import BUYER

NAME, VERSION = "payee-sentinel", "2026.12.25"    # the date of the code: never older than requirements.txt says
VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")    # newest first
FALLBACK = "2025-06-18"            # offered to a client that asks for a version not listed here
STRUCTURED = "2025-06-18"          # from this version on: tool titles, `outputSchema` and `structuredContent`
ANNOTATED = "2025-03-26"           # from this version on: tool annotations and the server's instructions
INSTRUCTIONS = (f"Payee Sentinel checks a supplier's new bank details with its agents' fixed rule and what they "
                f"remember in Meko. Call check_bank_change before new bank details are applied or paid to, and report "
                f"its decision and reasons as given: a model does not decide here. The suppliers are those of "
                f"{BUYER}, the demo's company (list_suppliers).")
OBJECT = {"type": "object"}

CHECK = dict(
    name="check_bank_change",
    title="Check a supplier's new bank details",
    description=(
        "Ask Payee Sentinel's agents what to do with a supplier's new bank details, before they are applied or paid "
        "to: block the change, hold the payment for a person, call the supplier back first (on the number it had on "
        "file 60 days earlier), or apply it. The answer comes from a fixed rule (payee_sentinel/agents.py) over what "
        "the agents remember in Meko, such as portal sign-ins, contact changes, emails and earlier confirmed cases, "
        "with the risk, each signal behind it and the ids of the Meko memories: report the decision as given and do "
        "not override it. The suppliers are those of the demo's company (list_suppliers). The demo's story happens "
        f"in November 2026: without as_of the answer is as of {END:%d %b %Y %H:%M}, after the story's two weeks; "
        "pass as_of to ask about an earlier moment, such as 2026-11-17T16:40, while Nordwind Logistik's account "
        "was being taken over. view='siloed' asks agents that each keep to their own system, to compare."),
    inputSchema=dict(
        type="object",
        properties=dict(
            supplier=dict(type="string", description="The supplier's id (V001) or name, or part of it (Nordwind)."),
            new_iban=dict(type="string", description="The IBAN the supplier, or someone writing as it, asked to be "
                                                     "paid to."),
            account_holder=dict(type="string", description="The account holder named for the new account. Leave it "
                                                           "out if it is the supplier itself."),
            amount_eur=dict(type="number", exclusiveMinimum=0, description="The next payment to the new account, in "
                                                                          "euros, if there is one."),
            callback=dict(type="string", enum=list(CALLBACKS), default="not_done",
                          description="Whether someone already called the supplier back about this change: not_done, "
                                      "confirmed (the supplier confirmed it) or denied (it never asked)."),
            callback_number=dict(type="string", description="The phone number that was called back, with callback "
                                                            "confirmed or denied. Leave it out if it was the number "
                                                            "the payment policy names."),
            as_of=dict(type="string", description="The moment of the question, as a date and time such as "
                                                  "2026-11-17T16:40. Leave it out for the default."),
            view=dict(type="string", enum=list(VIEWS), default="shared",
                      description="shared: the agents share their memory in Meko (Payee Sentinel). siloed: each agent "
                                  "keeps to its own system, as most companies work today."),
        ),
        required=["supplier", "new_iban"],
        additionalProperties=False),
    outputSchema=dict(
        type="object",
        properties=dict(
            decision=dict(type="string", enum=list(DECISIONS)),
            summary=dict(type="string"),
            supplier=OBJECT, new_iban=OBJECT, as_of=dict(type="string"), view=dict(type="string", enum=list(VIEWS)),
            bank_change=OBJECT, payment={"type": ["object", "null"]},
            signals=dict(type="array", items=OBJECT), payment_signals=dict(type="array", items=OBJECT),
            memories=dict(type="array", items=dict(type="string")), call_back=OBJECT, source=OBJECT,
            decided_by=dict(type="string")),
        required=["decision", "summary", "supplier", "new_iban", "as_of", "view", "bank_change", "signals",
                  "memories", "call_back", "source", "decided_by"]),
    annotations=dict(title="Check a supplier's new bank details", readOnlyHint=True, destructiveHint=False,
                     idempotentHint=True, openWorldHint=False))

SUPPLIERS = dict(
    name="list_suppliers",
    title="List the suppliers",
    description="The suppliers check_bank_change knows (the demo company's), with the IBAN and phone the vendor master "
                "holds for each, and where the agents' memories come from.",
    inputSchema=dict(type="object", properties={}, additionalProperties=False),
    outputSchema=dict(type="object", properties=dict(company=dict(type="string"),
                                                     suppliers=dict(type="array", items=OBJECT), source=OBJECT,
                                                     default_as_of={"type": ["string", "null"]}),
                      required=["company", "suppliers", "source"]),
    annotations=dict(title="List the suppliers", readOnlyHint=True, destructiveHint=False, idempotentHint=True,
                     openWorldHint=False))


class Server:
    """One MCP session: the protocol version agreed at `initialize`, and the world, opened at the first tool call."""

    def __init__(self, source: str = "auto"):
        self.source, self.version, self._world = source, VERSIONS[0], None

    @property
    def world(self):
        if self._world is None:
            with contextlib.redirect_stdout(sys.stderr):       # stdout carries the protocol only
                self._world = open_world(self.source)
            print(f"{NAME}: memories from {self._world.described}", file=sys.stderr)
        return self._world

    def tools(self) -> list[dict]:
        out = []
        for tool in (CHECK, SUPPLIERS):
            t = dict(tool)
            if self.version < STRUCTURED:
                t.pop("title"), t.pop("outputSchema")
            if self.version < ANNOTATED:
                t.pop("annotations")
            elif self._world is not None and self._world.source == "meko":
                t["annotations"] = dict(t["annotations"], openWorldHint=True)   # it reaches an outside service
            out.append(t)
        return out

    def call(self, name: str, args: dict) -> dict:
        """A tool's answer. A bad argument is the tool's error (`isError`), for the model to read and correct."""
        try:
            if name == "check_bank_change":
                with contextlib.redirect_stdout(sys.stderr):
                    result = check_bank_change(self.world, **args)
                texts = [result["summary"], json.dumps(result, ensure_ascii=False, indent=1)]
            else:
                w = self.world
                result = dict(company=BUYER, suppliers=list_suppliers(w),
                              source=dict(kind=w.source, described=w.described, run=w.run_id),
                              default_as_of=w.now.isoformat(timespec="minutes") if w.now else None)
                texts = [json.dumps(result, ensure_ascii=False, indent=1)]
        except (TypeError, ValueError) as exc:
            return dict(content=[dict(type="text", text=f"Not checked: {exc}")], isError=True)
        except Exception as exc:                                  # noqa: BLE001 - the session goes on
            traceback.print_exc(file=sys.stderr)
            return dict(content=[dict(type="text", text=f"Not checked, because of an error: {exc}")], isError=True)
        out = dict(content=[dict(type="text", text=t) for t in texts], isError=False)
        if self.version >= STRUCTURED:
            out["structuredContent"] = result
        return out

    def handle(self, msg: Any) -> dict | list | None:
        """The reply to one message (None for a notification or a reply), or to a batch of them."""
        if isinstance(msg, list):
            replies = [r for r in (self.handle(m) for m in msg) if r is not None]
            return replies or None
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
            if isinstance(msg, dict) and ("result" in msg or "error" in msg):
                return None                                       # a reply to a request this server never sends
            return _error(msg.get("id") if isinstance(msg, dict) else None, -32600, "Invalid Request")
        method, params, mid = msg["method"], msg.get("params") or {}, msg.get("id")
        if "id" not in msg:                                       # notifications: initialized, cancelled, ...
            return None
        if method == "initialize":
            asked = params.get("protocolVersion")
            self.version = asked if asked in VERSIONS else FALLBACK
            result = dict(protocolVersion=self.version, capabilities=dict(tools=dict(listChanged=False)),
                          serverInfo=dict(name=NAME, version=VERSION, title="Payee Sentinel"))
            if self.version >= ANNOTATED:
                result["instructions"] = INSTRUCTIONS
            return _ok(mid, result)
        if method == "ping":
            return _ok(mid, {})
        if method == "tools/list":
            return _ok(mid, dict(tools=self.tools()))
        if method == "tools/call":
            name, args = params.get("name"), params.get("arguments") or {}
            if name not in (CHECK["name"], SUPPLIERS["name"]):
                return _error(mid, -32602, f"Unknown tool: {name}")
            if not isinstance(args, dict):
                return _error(mid, -32602, "arguments must be an object")
            return _ok(mid, self.call(name, args))
        if method in ("resources/list", "resources/templates/list", "prompts/list"):
            key = {"resources/list": "resources", "resources/templates/list": "resourceTemplates"}.get(method, "prompts")
            return _ok(mid, {key: []})
        return _error(mid, -32601, f"Method not found: {method}")

    def handle_line(self, line: str) -> dict | list | None:
        try:
            msg = json.loads(line)
        except ValueError:
            return _error(None, -32700, "Parse error")
        return self.handle(msg)


def _ok(mid, result: dict) -> dict:
    return dict(jsonrpc="2.0", id=mid, result=result)


def _error(mid, code: int, message: str) -> dict:
    return dict(jsonrpc="2.0", id=mid, error=dict(code=code, message=message))


def serve(source: str = "auto", stdin=None, stdout=None) -> None:
    """Read one JSON-RPC message per line until stdin closes; write each reply on its own line, in UTF-8."""
    server = Server(source)
    inp, out = stdin or sys.stdin.buffer, stdout or sys.stdout.buffer
    print(f"{NAME} {VERSION}: MCP server on stdio, ready", file=sys.stderr)
    for raw in inp:
        line = raw.decode("utf-8", errors="replace").strip() if isinstance(raw, bytes) else raw.strip()
        if not line:
            continue
        reply = server.handle_line(line)
        if reply is not None:
            out.write((json.dumps(reply, ensure_ascii=False) + "\n").encode("utf-8"))
            out.flush()


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Payee Sentinel's check_bank_change as an MCP server on stdio.")
    p.add_argument("--source", choices=("auto",) + SOURCES, default="auto",
                   help="where the agents' memories come from: real Meko with a key (auto), else the recording of 10 "
                        "Dec 2026; or the simulator")
    serve(p.parse_args(argv).source)


if __name__ == "__main__":
    main()

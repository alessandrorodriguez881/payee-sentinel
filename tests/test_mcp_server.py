"""The MCP server: JSON-RPC over stdio, as an assistant such as Claude Desktop or an ERP speaks it."""
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

from payee_sentinel.mcp_server import CHECK, FALLBACK, SUPPLIERS, VERSION, VERSIONS, Server
from payee_sentinel.story import CREW

ROOT = Path(__file__).resolve().parents[1]
ASK = dict(supplier="Nordwind", new_iban="LT32 0000 0815 9083 0166", as_of="2026-11-17T16:40", callback="confirmed",
           callback_number=CREW["V001"]["phone"])


def _init(version: str) -> dict:
    return dict(jsonrpc="2.0", id=1, method="initialize",
                params=dict(protocolVersion=version, capabilities={}, clientInfo=dict(name="test", version="0")))


def _call(name: str, arguments: dict, mid: int = 3) -> dict:
    return dict(jsonrpc="2.0", id=mid, method="tools/call", params=dict(name=name, arguments=arguments))


@pytest.fixture(scope="module")
def server():
    s = Server("recording")
    assert s.handle(_init("2025-06-18"))["result"]["protocolVersion"] == "2025-06-18"
    return s


def test_it_announces_the_version_of_the_code_it_runs():
    """serverInfo.version is the code's date, never older than the last change requirements.txt records (each change
    to the package dates it, so that the public demo restarts): a client never sees a stale version."""
    head = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    m = re.search(r"Last changed on (\d{1,2} [A-Z][a-z]{2} \d{4})", head)
    assert m and datetime.strptime(VERSION, "%Y.%m.%d").date() >= datetime.strptime(m.group(1), "%d %b %Y").date()
    init = Server("recording").handle(_init(VERSIONS[0]))["result"]
    assert init["serverInfo"]["version"] == VERSION


def test_it_agrees_on_a_protocol_version_and_offers_two_tools():
    s = Server("recording")
    assert s.handle(_init("2099-01-01"))["result"]["protocolVersion"] == FALLBACK     # unknown: one it speaks
    init = s.handle(_init(VERSIONS[0]))["result"]
    assert init["protocolVersion"] == VERSIONS[0] and init["capabilities"] == {"tools": {"listChanged": False}}
    assert init["serverInfo"]["name"] == "payee-sentinel" and "a model does not decide" in init["instructions"]
    tools = s.handle(dict(jsonrpc="2.0", id=2, method="tools/list"))["result"]["tools"]
    assert [t["name"] for t in tools] == ["check_bank_change", "list_suppliers"]
    assert tools[0]["inputSchema"]["required"] == ["supplier", "new_iban"]
    assert tools[0]["annotations"]["readOnlyHint"] is True and "outputSchema" in tools[0]
    old = Server("recording")
    old.handle(_init("2024-11-05"))                    # before titles, output schemas and annotations
    assert all(set(t) == {"name", "description", "inputSchema"}
               for t in old.handle(dict(jsonrpc="2.0", id=2, method="tools/list"))["result"]["tools"])


def test_a_check_answers_in_words_and_in_data_that_match_its_schema(server):
    jsonschema = pytest.importorskip("jsonschema")
    out = server.handle(_call("check_bank_change", ASK))["result"]
    assert out["isError"] is False
    r = out["structuredContent"]
    jsonschema.validate(r, CHECK["outputSchema"])
    assert (r["decision"], r["bank_change"]["risk"], len(r["memories"])) == ("block", 19, 11)
    assert out["content"][0]["text"] == r["summary"] and json.loads(out["content"][1]["text"]) == r
    suppliers = server.handle(_call("list_suppliers", {}))["result"]["structuredContent"]
    jsonschema.validate(suppliers, SUPPLIERS["outputSchema"])
    assert suppliers["company"] == "Hallberg Components GmbH" and len(suppliers["suppliers"]) == 6


def test_a_bad_question_is_the_tools_error_and_a_bad_call_the_protocols(server):
    bad = server.handle(_call("check_bank_change", dict(supplier="Acme", new_iban="LT320000081590830166")))["result"]
    assert bad["isError"] is True and bad["content"][0]["text"].startswith("Not checked: no supplier matches 'Acme'")
    typo = server.handle(_call("check_bank_change", dict(supplier="V001", iban="LT320000081590830166")))["result"]
    assert typo["isError"] is True and "iban" in typo["content"][0]["text"]
    assert server.handle(_call("delete_supplier", {}))["error"]["code"] == -32602
    assert server.handle(dict(jsonrpc="2.0", id=9, method="sampling/createMessage"))["error"]["code"] == -32601
    assert server.handle_line("{not json")["error"]["code"] == -32700
    assert server.handle(dict(jsonrpc="2.0", method="notifications/initialized")) is None
    assert server.handle(dict(jsonrpc="2.0", id=10, method="ping")) == dict(jsonrpc="2.0", id=10, result={})


def test_over_stdio_every_line_out_is_a_reply_and_the_check_comes_back():
    """The server as a client starts it: a separate process, one JSON message per line each way."""
    lines = [_init("2025-06-18"), dict(jsonrpc="2.0", method="notifications/initialized"),
             dict(jsonrpc="2.0", id=2, method="tools/list"), _call("check_bank_change", ASK),
             _call("check_bank_change", dict(ASK, view="siloed"), mid=4)]
    done = subprocess.run([sys.executable, "-m", "payee_sentinel.mcp_server", "--source", "recording"], cwd=ROOT,
                          input="".join(json.dumps(m) + "\n" for m in lines).encode("utf-8"), capture_output=True,
                          timeout=300)
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    replies = {r["id"]: r for r in (json.loads(x) for x in done.stdout.decode("utf-8").splitlines())}
    assert sorted(replies) == [1, 2, 3, 4]                     # the notification gets no reply
    shared, silos = replies[3]["result"]["structuredContent"], replies[4]["result"]["structuredContent"]
    assert (shared["decision"], silos["decision"]) == ("block", "apply")
    assert "ready" in done.stderr.decode("utf-8")              # the log goes to stderr, never into the protocol

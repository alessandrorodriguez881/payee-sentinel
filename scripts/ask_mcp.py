"""Ask Payee Sentinel through MCP, as an assistant or an ERP would: `check_bank_change`, over the protocol itself.

    python scripts/ask_mcp.py                  # Nordwind's new account, Tuesday 17 November 2026 16:40
    python scripts/ask_mcp.py --source auto    # with MEKO_API_KEY in .env, real Meko (three memory searches)

It starts the MCP server (`python -m payee_sentinel.mcp_server`) as a process of its own, as Claude Desktop does, and
speaks JSON-RPC 2.0 to it over stdio, one message per line: `initialize`, then `tools/call` with `check_bank_change`,
once for the agents sharing memory in Meko and once for agents that each keep to their own system. It prints what it
sends and what comes back. The question is the README's: after the clerk called back the number the thief had put on
file on Monday, may Nordwind Logistik's invoices go to a new account? By default the server reads what real Meko
returned in the run the demo replays, so it needs no key and spends no Meko searches.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from payee_sentinel.mcp_server import STRUCTURED  # noqa: E402
from payee_sentinel.story import CREW  # noqa: E402

ASK = dict(supplier="Nordwind", new_iban="LT32 0000 0815 9083 0166", as_of="2026-11-17T16:40", callback="confirmed",
           callback_number=CREW["V001"]["phone"])
WIDTH = 100


def ask(source: str = "recording") -> list[dict]:
    """The server's replies, in order, to initialize and to the two checks (shared, then siloed)."""
    lines = [dict(jsonrpc="2.0", id=1, method="initialize",
                  params=dict(protocolVersion=STRUCTURED, capabilities={},
                              clientInfo=dict(name="ask_mcp", version="1"))),
             dict(jsonrpc="2.0", method="notifications/initialized"),
             dict(jsonrpc="2.0", id=2, method="tools/call", params=dict(name="check_bank_change", arguments=ASK)),
             dict(jsonrpc="2.0", id=3, method="tools/call",
                  params=dict(name="check_bank_change", arguments=dict(ASK, view="siloed")))]
    done = subprocess.run([sys.executable, "-m", "payee_sentinel.mcp_server", "--source", source], cwd=ROOT,
                          input="".join(json.dumps(m) + "\n" for m in lines).encode("utf-8"), capture_output=True,
                          timeout=600)
    if done.returncode:
        raise SystemExit(done.stderr.decode("utf-8", "replace"))
    replies = sorted((json.loads(x) for x in done.stdout.decode("utf-8").splitlines()), key=lambda r: r["id"])
    for r in replies:
        if "error" in r or r["result"].get("isError"):
            raise SystemExit(f"The server answered with an error: {json.dumps(r, ensure_ascii=False)}")
    return replies


def answer(result: dict) -> str:
    """One line for a check's answer: the decision, the risk against the rule's line, and what it read in Meko."""
    s = result["structuredContent"]
    change, n = s["bank_change"], len(s["memories"])
    lane = "agents sharing memory in Meko" if s["view"] == "shared" else "each agent reading only its own signals"
    return (f"← {s['decision'].upper()} · risk {change['risk']} (blocks at {change['block_at']}) · "
            f"{n} {'memory' if n == 1 else 'memories'} read in Meko · {lane}")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="An MCP client asking Payee Sentinel's check_bank_change over stdio.")
    p.add_argument("--source", choices=("recording", "auto"), default="recording",
                   help="recording (default): what real Meko returned in the run the demo replays; auto: real Meko "
                        "when MEKO_API_KEY is set")
    args = p.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    init, shared, siloed = ask(args.source)
    server = init["result"]["serverInfo"]
    print(f"→ initialize    MCP {init['result']['protocolVersion']}, JSON-RPC over stdio")
    print(f"← {server['title']} {server['version']}")
    print("→ tools/call check_bank_change")
    print(textwrap.fill(json.dumps(ASK, ensure_ascii=False), WIDTH, initial_indent="    ", subsequent_indent="     "))
    print(answer(shared["result"]))
    print(textwrap.fill(shared["result"]["structuredContent"]["summary"], WIDTH, initial_indent="    ",
                        subsequent_indent="    "))
    print('→ tools/call check_bank_change    the same, with "view": "siloed"')
    print(answer(siloed["result"]))


if __name__ == "__main__":
    main()

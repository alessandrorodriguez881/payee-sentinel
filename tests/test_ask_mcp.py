"""scripts/ask_mcp.py: an MCP client that starts the server and asks check_bank_change over stdio."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_client_asks_through_the_protocol_and_hears_block_then_apply():
    done = subprocess.run([sys.executable, str(ROOT / "scripts" / "ask_mcp.py")], cwd=ROOT, capture_output=True,
                          timeout=600)
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    out = done.stdout.decode("utf-8")
    assert out.startswith("→ initialize    MCP 2025-06-18, JSON-RPC over stdio")
    assert '"supplier": "Nordwind"' in out and '"as_of": "2026-11-17T16:40"' in out
    assert "← BLOCK · risk 19 (blocks at 6) · 11 memories read in Meko · agents sharing memory in Meko" in out
    assert "← APPLY · risk 2 (blocks at 6) · 1 memory read in Meko" in out

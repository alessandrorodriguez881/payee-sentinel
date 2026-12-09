"""Check, before recording, that the second Meko account reaches the consortium's datapack as week 3 needs.

    python scripts/consortium_check.py           # reads MEKO_API_KEY and MEKO_API_KEY_2 from .env; prints no key

Hallberg's account (`MEKO_API_KEY`) hosts the `consortium` datapack; a person invited Weller's account
(`MEKO_API_KEY_2`) to it as a contributor in Meko's portal (Share › Invite People). With Weller's key, this makes the
calls week 3 makes there, in the story's order: open a conversation in Weller's own `sentinel-signals` datapack, search
the shared datapack's memories and its knowledge base with that conversation, list its promoted memories (what week 3
reads), and write one memory into it (the network chapter does). The memory it writes is deleted at the end. It also checks that Weller's key cannot read
Hallberg's `sentinel-signals`. About a dozen calls on the Free plan's one-time allowance.
"""
from __future__ import annotations

import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from payee_sentinel.context import load_env  # noqa: E402
from payee_sentinel.context.meko import MekoClient, _items  # noqa: E402


def step(name: str, fn):
    try:
        out = fn()
        print(f"ok    {name}")
        return out
    except Exception as exc:                          # the message names the call, never a key
        print(f"FAIL  {name}: {type(exc).__name__}: {str(exc)[:200]}")
        return None


def main() -> None:
    load_env()
    key2 = os.environ.get("MEKO_API_KEY_2", "")
    if not key2.startswith("mko_tkn_"):
        sys.exit("MEKO_API_KEY_2 is not in .env (it starts with mko_tkn_)")
    hallberg, weller = MekoClient(), MekoClient(api_key=key2)
    mine = {d["datapack_name"]: d for d in _items(hallberg._rest("GET", "/datapacks?limit=100"))}
    if "consortium" not in mine:
        sys.exit("Hallberg's account has no datapack named consortium")
    dp = mine["consortium"]["datapack_id"]
    seen = step("Weller lists its datapacks", lambda: _items(weller._rest("GET", "/datapacks?limit=100")))
    if seen is not None:
        shared = [d for d in seen if d.get("datapack_id") == dp]
        print(f"      Weller sees {len(seen)} datapacks; the consortium's: "
              + (f"yes, grant {shared[0].get('grant')!r}" if shared else "no"))
    conv = step("Weller opens a conversation in its own sentinel-signals", lambda: weller.conversation_create(
        weller.ensure_datapack("sentinel-signals", "Raw risk signals from every channel agent"), "auditor",
        "consortium check"))
    if conv is None:
        sys.exit(1)
    step("Weller searches the consortium's memories", lambda: print(
        f"      {len(weller.memory_search(dp, conv, 'auditor', 'confirmed attacker bank account', limit=100))} hits"))
    step("Weller asks the consortium's knowledge base", lambda: print(
        f"      {sum(len(v) for v in weller.context_search(dp, conv, 'vendor_master', 'confirmed fraud case', 5).values())}"
        f" hits, match {weller.last_search.get('quality')}"))
    step("Weller lists the consortium's promoted memories (what week 3 reads)", lambda: print(
        f"      {len(weller.promoted_list(dp, conv, 'auditor'))} promoted memories"))
    ids = step("Weller writes one memory into the consortium", lambda: weller.memory_add(
        dp, conv, "auditor", "Consortium check: a contributor can write here. Delete me.", {"kind": "check"}))
    if ids:
        step("the check memory is deleted", lambda: [weller._tool("auditor", "memory_delete_by_id", dict(
            datapack_id=dp, conversation_id=conv, memory_id=i)) for i in ids])
    signals = mine.get("sentinel-signals", {}).get("datapack_id")
    if signals:
        try:
            hits = weller.memory_search(signals, conv, "auditor", "risk signals", limit=1)
            print("FAIL  Weller's key read Hallberg's sentinel-signals" if hits else
                  "ok    Weller's key gets nothing from Hallberg's sentinel-signals")
        except Exception as exc:                      # MekoError, or the HTTP error of a refused call
            print(f"ok    Weller's key cannot read Hallberg's sentinel-signals ({type(exc).__name__})")
    print(f"calls: Hallberg {len(hallberg.calls)}, Weller {len(weller.calls)}")


if __name__ == "__main__":
    main()

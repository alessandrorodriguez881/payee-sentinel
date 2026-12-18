"""Round 4's careful thief, one attack at a time: the ones the agents in silos let through with both best practices.

    python scripts/round4_careful.py          # about a minute on the offline simulator; prints, writes nothing

No new run and no new hypothesis: round 4 runs again as `python -m payee_sentinel.verify` runs it (ten chains of four
six-week periods, seeds 501-594, Verification of Payee and call-backs that follow the policy 70 % of the time), and
for every `careful_mailbox` attack that the silos lane does not stop it prints what the attacker did (the events
`payee_sentinel/scenario.py` planted), what the clerk's call-back did, and what each lane decided. Round 21
(`docs/HYPOTHESES.md`) takes its week from this list, by a rule written there before any code.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from payee_sentinel.evaluate import run_chain                   # noqa: E402
from payee_sentinel.scenario import generate                    # noqa: E402
from payee_sentinel.verify import FAMILY_LANES, ROUND4_CHAINS    # noqa: E402

LANES = ("silos", "shared_table", "meko")


def careful_attacks() -> list[dict]:
    """Every careful_mailbox attack of round 4, with each lane's outcome, in chain and seed order."""
    rows: dict[tuple, dict] = {}
    for lane in LANES:
        mode, best = FAMILY_LANES[lane]
        for c, chain in enumerate(ROUND4_CHAINS, start=1):
            for r in run_chain(chain, mode, best, 0.7):
                for a in r.attacks:
                    if a.kind == "careful_mailbox":
                        rows.setdefault((c, r.seed, a.id), dict(chain=c, seed=r.seed, attack=a.id,
                                                                 vendor=a.vendor_id))[lane] = a
    return [rows[k] for k in sorted(rows)]


def what_happened(seed: int, attack: str) -> list[str]:
    """The attacker's planted events, and the call-back as the policy draw turns it (round 4: compliance 0.7)."""
    world = generate(seed)
    lines = []
    for e in sorted((e for e in world.events if e.attack_id == attack), key=lambda e: e.ts):
        d = e.data
        if e.kind == "email":
            lines.append(f"{e.ts:%a %d %b %H:%M} email from {d['sender']}"
                         + (f", reply-to {d['reply_to']}" if d.get("reply_to") else "")
                         + f": {d['subject']!r}; " + " / ".join(x.strip() for x in d["body"].splitlines() if x.strip()))
        elif e.kind == "bank_change_request":
            lines.append(f"{e.ts:%a %d %b %H:%M} bank change via {d['via']}: {d['new_iban']}, holder {d['holder']!r}; "
                         f"Verification of Payee: {world.vop.get(e.id, '-')}")
        elif e.kind == "callback":
            follows = world.policy_draw.get(e.id, 1.0) < 0.7
            lines.append(f"{e.ts:%a %d %b %H:%M} call-back: "
                         + ("the clerk follows the policy (the number on file 60 days earlier)" if follows else
                            f"the clerk does not follow the policy: phone from {d['phone_source']}, {d['phone']}, "
                            f"{d['result']}"))
        elif e.kind == "invoice":
            lines.append(f"{e.ts:%a %d %b %H:%M} invoice {d['invoice_no']} for EUR {d['amount']:,.2f}, due {d['due']}, "
                         f"from {d['sender']}")
        else:
            lines.append(f"{e.ts:%a %d %b %H:%M} {e.channel} {e.kind}")
    return lines


def main() -> None:
    every = careful_attacks()
    missed = [r for r in every if not r["silos"].stopped]
    print(f"{len(every)} careful-thief attacks; the silos with both best practices let {len(missed)} through:\n")
    for r in missed:
        print(f"chain {r['chain']}, seed {r['seed']}, {r['attack']} on {r['vendor']}: "
              f"EUR {r['silos'].loss_eur:,.2f} to the thief in silos")
        for line in what_happened(r["seed"], r["attack"]):
            print("   ", line)
        for lane in ("shared_table", "meko"):
            a = r[lane]
            print(f"    {lane}: " + ("stopped" if a.stopped else f"not stopped, EUR {a.loss_eur:,.2f}")
                  + (f", {a.stage}" if a.stage else "") + "; " + " | ".join(a.actions[:2]))
        print()


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    main()

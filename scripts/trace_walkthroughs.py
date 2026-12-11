"""Write docs/TRACES.md: walkthroughs of decisions, rebuilt from the traces the agents saved.

    python scripts/trace_walkthroughs.py            # offline simulator (no key needed)
    python scripts/trace_walkthroughs.py --replay   # the recorded real-Meko run in recordings/ (no key, no calls)
    python scripts/trace_walkthroughs.py --real     # real Meko, live (writes to the demo datapacks)

Theme 03 asks for trace walkthroughs of at least three decisions; a judge should be able to explain each one from its
trace alone. Each walkthrough shows what the agent decided, the rule, the search it ran in Meko and every memory it
found, with the agent that wrote it.
"""
from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from payee_sentinel.context import load_env  # noqa: E402
from payee_sentinel.context.local import LocalMeko  # noqa: E402
from payee_sentinel.story import (ACT_LANES, AGENT_NAMES, CHAPTERS, LANES, VENDORS, VENDORS2,  # noqa: E402
                                   VENDORS2_LOOK_BACK, Story, _n)

ALL_VENDORS, ALL_LANES = {**VENDORS, **VENDORS2, **VENDORS2_LOOK_BACK}, {**LANES, **ACT_LANES}

PICKS = [  # (lane, vendor, outcome, why this one)
    ("siloed", "V001", "allow", "The siloed vendor-master agent lets the attacker's bank change through."),
    ("siloed", "V001", "allow", "The siloed payments agent pays the attacker."),
    ("learning2", "V001", "block", "With Meko, the same agent, with the same rule, blocks the change."),
    ("learning2", "V004", "freeze", "Looking back: once the Nordwind case is confirmed, the auditor searches Meko's "
                                    "memory of the six weeks before the attack for what the attackers used, and finds "
                                    "their laptop in another supplier's portal account."),
    ("learning2", "V002", "freeze", "Week 2: an approved pattern freezes Bergmann as soon as the bank-change email "
                                    "arrives, two minutes before the change request reaches the vendor master."),
    ("learning2", "V002", "block", "Week 2: the bank change is blocked, and Meko points to a similar earlier case."),
]


def walkthrough(n: int, lane_key: str, d: dict, why: str) -> list[str]:
    v = ALL_VENDORS[d["vendor_id"]]
    out = [f"## {n}. {why}", "",
           f"**{ALL_LANES[lane_key]} · {AGENT_NAMES[d['agent']]}, {d['at']:%A %d %B %H:%M}: {d['what']}** "
           f"(outcome `{d['outcome']}`, risk {d['risk']}, decision trace `{str(d['trace_id'])[:8]}`)", "",
           f"- **Rule:** {d['rule']}.",
           f"- **Reasoning saved with the decision:** {d['reasoning']}",
           f"- **Search behind it:** `{d['query']}` in `{d['datapack']}`, {_n(len(d['memory_ids']), 'memory').replace('memorys', 'memories')} found."]
    if d.get("related_case"):
        own = d["related_case"].startswith(v.name)       # on real Meko, a case file left by an earlier demo run
        out.append(f"- **Earlier case Meko pointed to for the request:** {d['related_case']} (knowledge base, "
                   f"`context_search`; what it shares was checked in the case file's text)."
                   + (" It is this vendor's case file from an earlier run of this demo on the same datapacks: Meko "
                      "keeps knowledge files when the memories are deleted. The rules decided, as always." if own
                      else ""))
    if d["signals"]:
        out += ["", "| Seen | Written by | Signal | Weight | Detail | Memory id |", "|---|---|---|---|---|---|"]
        for s in sorted(d["signals"], key=lambda s: s.at):
            out.append(f"| {s.at:%a %d %b %H:%M} | {AGENT_NAMES[s.agent]} | `{s.type}` | +{s.weight} | "
                       f"{s.detail.replace('|', '/')} | `{s.memory_id[:8]}` |")
    others = sorted({AGENT_NAMES[s.agent] for s in d["signals"]} - {AGENT_NAMES[d["agent"]]})
    own = any(s.agent == d["agent"] for s in d["signals"])
    out += ["", f"**Read in two minutes:** {AGENT_NAMES[d['agent']]} decided on {v.name} with "
                f"{_n(len(d['signals']), 'signal')}" + ((f", written by {', '.join(others)}"
                                                    + (" and itself." if own else ".")) if others
                                                   else ", all its own: no other agent's signals reached it.")]
    return out + [""]


def main() -> None:
    real, replay = "--real" in sys.argv, "--replay" in sys.argv
    if real:
        load_env()
        from payee_sentinel.context.meko import MekoClient
        story, source = Story(MekoClient), "real Meko"
    elif replay:
        from payee_sentinel.context.replay import Replayer, latest_recording
        from payee_sentinel.reader import ReplayReader
        rec = Replayer(latest_recording())          # with the model's recorded answers, as the demo replays it
        story = Story(lambda: rec, run_id=rec.run_id, reader=ReplayReader.from_recording(latest_recording()))
        source = f"a replay of the real-Meko run recorded on {rec.recorded_at[:10]}, `recordings/`"
    else:
        story, source = Story(LocalMeko), "offline simulator of Meko"
    for ch in CHAPTERS:
        story.advance()
        if ch.key == "audit":
            story.promote("V001")
    used: set[int] = set()
    lines = ["# Decision trace walkthroughs", "",
             f"Generated by `scripts/trace_walkthroughs.py` from one run of the demo story "
             f"({source}, run `{story.run_id}`). Every decision the "
             f"agents make, allow included, is saved in Meko as a conversation turn with its reasoning, its plan, the "
             f"query it ran and the ids of the memories it found (`payee_sentinel/story.py`, `Lane._decision`). "
             f"The siloed lane runs the same agents and rules on the simulator, each agent reading only its own "
             f"signals.", ""]
    n = 0
    for lane_key, vid, outcome, why in PICKS:
        lane = story.lanes[lane_key]
        d = next((d for i, d in enumerate(lane.log) if d["vendor_id"] == vid and d["outcome"] == outcome
                  and id(d) not in used), None)
        if d is None:
            continue
        used.add(id(d))
        n += 1
        lines += walkthrough(n, lane_key, d, why)
    meko = story.lanes["learning2"]
    first = meko.learning.get("V001", {})
    if first.get("after"):
        b, a = first["before"], first["after"]
        q = meko.asked["V001"]
        later = meko.asked.get("V002", {})
        score = {k: "none" if v.get("best_score") is None else f"{v['best_score']:.2f}" for k, v in (("b", b), ("a", a))}
        lines += [f"## {n + 1}. Meko's self-learning loop: a weak question, the missing context, a replay", "",
                  f"On {q['at']:%A %H:%M} the vendor-master agent asked Meko (`context_search` in `sentinel-patterns`): "
                  f"\"{q['query']}\" Meko graded the match **{b['band']}**"
                  + (" (it found this vendor's case file from an earlier run of this demo, still in the knowledge "
                     "base)" if q.get("related") == ALL_VENDORS["V001"].name else "")
                  + f". After the analyst confirmed the attack, "
                  f"the auditor agent read Meko's self-learning status, found the question in Meko's search log, "
                  f"added the confirmed case file to the knowledge base, and asked Meko to replay the question "
                  f"(`selflearning_verify`): **{b['band']} → {a['band']}** (best match {score['b']} → "
                  f"{score['a']}). A week later the same question about Bergmann's request, with another "
                  f"account and device, " + (f"pointed to {later['related']} as a similar case: {later['link']}."
                                             if later.get("related") else "found no related case.")
                  + loop_after_every_case(story), ""]
    week3 = week_three(story, n + (2 if first.get("after") else 1), n)
    lines += week3
    (ROOT / "docs" / "TRACES.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(f"docs/TRACES.md: {n} walkthroughs" + (" + the self-learning loop" if first.get("after") else "")
          + f" + week 3 ({sum(1 for x in week3 if x.startswith('## '))} sections)")


def loop_after_every_case(story: Story) -> str:
    """Runs since 11 Dec run the loop after every confirmed case: Bergmann's in week 2 and, at Weller, Brenner's."""
    runs = [(f"the question about {ALL_VENDORS[vid].name}", lane.learning.get(vid, {}))
            for lane, vid in ((story.lanes["learning2"], "V002"), (story.act.get("consortium"), "V101")) if lane]
    said = [f"{who} went {x['before']['band']} → {x['after']['band']} (best match "
            f"{'none' if x['before'].get('best_score') is None else format(x['before']['best_score'], '.2f')} → "
            f"{x['after']['best_score']:.2f})" for who, x in runs if x.get("after")]
    return (" The auditor runs the same loop after every case the analyst confirms: "
            + "; at Weller, ".join(said) + "."
            if said else "")


def week_three(story: Story, n: int, hallberg_walkthroughs: int) -> list[str]:
    """Week 3: Weller's freeze, then the chain of traces back to the Hallberg decision it rests on; and, in runs that
    look back (since 11 Dec), what Weller found in its own past with the consortium's fingerprints."""
    joined, hallberg = story.act.get("consortium"), story.lanes["learning2"]
    d = next((d for d in joined.log if d["outcome"] == "freeze" and d["vendor_id"] == "V101"), None) if joined else None
    stop = next((x for x in hallberg.log if x["vendor_id"] == "V001" and x["outcome"] != "allow"), None)
    if d is None or stop is None or not joined.shared_patterns:
        return []
    known = [w for w in joined.mem.written if w.type == "consortium.known_infrastructure"]
    asked = joined.asked.get("V101", {})
    out = walkthrough(n, "consortium", d, "Week 3: at another company of the consortium, a pattern approved at "
                                          "Hallberg freezes a vendor before the attacker asks for new bank details.")
    out += ["**The chain of traces, across two companies:**", "",
            f"1. The decision above matched the attack pattern {next(iter(joined.shared_patterns.values()))}. "
            f"Weller's agents read it from their collective memory in Meko.",
            f"2. At Hallberg, the auditor agent wrote that pattern after the analyst confirmed the Nordwind case "
            f"({hallberg.confirmed['V001']:%A %d %B %H:%M}), and a person promoted it. Only then could it be shared.",
            f"3. Hallberg's own stop on Nordwind is decision trace `{str(stop['trace_id'])[:8]}` (walkthrough 3): "
            f"{stop['what']}, {stop['at']:%A %d %B %H:%M}, risk {stop['risk']}.",
            "4. On Tuesday, Weller's inbox agent fingerprinted the account in the bank-change email and found the "
            "fingerprint on the consortium's list: "
            + (known[0].detail[0].lower() + known[0].detail[1:] if known else "no match."),
            f"5. Weller's vendor-master agent then asked Meko about the request (`context_search`) and found "
            + (f"the {asked['related']} case file ({asked['link']}; Meko rates the match {asked.get('quality')})."
               if asked.get("related") else "no related case file."), "",
            ("Week 3 ran on the same Meko as weeks 1-2 here." if story.week3_on_meko else
             "Week 3 ran on the offline simulator here: the recording holds weeks 1-2 only (a run recorded with week 3 "
             "replays it on the same Meko).") + " Hallberg's side of the chain comes from the same run as "
            f"walkthroughs 1-{hallberg_walkthroughs}.", ""]
    back = next((x for x in joined.log if x["agent"] == "auditor" and x["outcome"] == "freeze"), None)
    if back:
        out += walkthrough(n + 1, "consortium", back, "Looking back across companies: when Weller joins the consortium, "
                                                      "its auditor fingerprints what its own agents logged in the six "
                                                      "weeks before and finds one of the consortium's fingerprints, the "
                                                      "attackers' laptop, in one of its suppliers' accounts. Neither "
                                                      "company sees the other's values.")
    return out


if __name__ == "__main__":
    main()

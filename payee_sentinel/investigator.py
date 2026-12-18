"""The investigator of round 12 (`docs/HYPOTHESES.md`): a language model that reads, for the doubtful payments only,
and can ask a person to look before the money goes.

The rules decide every payment (`agents.py`, each weight fixed before the first run that used it). There is one kind of
payment they cannot tell apart: one point under the step-up, to bank details changed within the look-back. In rounds 4
and 9 the only attacks Meko's lane still pays sit there, next to 123 (round 4) and 83 (round 9) legitimate payments with
the same three signals. The investigator reads what Meko holds on the supplier (`context_search`) and the buyer's own
records of it, and answers `hold_for_person` or `no_objection`.

Its guardrails are in code, not in the prompt:
- it is asked only about a payment the rules release, so all it can do is add a hold for a person;
- each reason must cite a record id or memory label of the case sheet and use no number the sheet does not hold, or it
  is dropped; a hold with no reason left is ignored;
- with no answer (no key, a rate limit, an error) the rules' decision stands.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import re

from .agents import LOOKBACK, STEP_UP_AT, Action
from .reader import NUMBER

SCHEMA = {
    "type": "object",
    "properties": {"verdict": {"type": "string", "enum": ["hold_for_person", "no_objection"]},
                   "reasons": {"type": "array", "items": {
                       "type": "object",
                       "properties": {"text": {"type": "string"},
                                      "cites": {"type": "array", "items": {"type": "string"}}},
                       "required": ["text", "cites"], "additionalProperties": False}}},
    "required": ["verdict", "reasons"], "additionalProperties": False,
}
MAX_REASONS = 3
MAX_RECORDS = 24                  # lines of records in a case sheet: the bank change and the newest records first
MAX_MEMORIES = 5                  # Meko hits in a case sheet
TEXT_CHARS = 220                  # an email body or a memory, cut to this many characters

SYSTEM = """You investigate one payment for the accounts-payable team of a company. The payment rules would release \
it, but it goes to bank details the supplier changed recently: if the change was a fraud, the money is lost. You get a \
case sheet: the payment; the company's payment policy; the company's own records of the supplier over the last 30 days, \
each with an id (E...); and what the team's shared memory holds on the supplier, each with a label (M...). Decide whether \
a person should check this payment before it is made. Answer hold_for_person when something in the case sheet makes the \
bank change doubtful, for example a step of the policy that was not done, a request that came in an unusual way, or \
signs that someone else controls the supplier's mailbox or portal account; else answer no_objection. A hold costs the \
team one phone call; a payment to a fraudster loses the money. Give at most three short reasons, each with the ids or \
labels it rests on in cites. Use only facts from the case sheet, and write no number that is not in it."""

POLICY = ("Payment policy: a change of bank details is confirmed by a phone call to the supplier, made after the "
          "request, on a number the company already had on file 60 days before it, never on a number given in the "
          "request; Verification of Payee checks the account holder's name with the bank.")


@dataclass
class Review:
    verdict: str | None                                  # hold_for_person, no_objection, or None with no answer
    reasons: list[dict] = field(default_factory=list)    # the reasons that hold up: text and cites
    dropped: list[tuple[dict, str]] = field(default_factory=list)
    note: str = ""
    usage: dict = field(default_factory=dict)

    @property
    def holds(self) -> bool:
        return self.verdict == "hold_for_person" and bool(self.reasons)


def _one_line(text, chars: int = TEXT_CHARS) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= chars else text[:chars - 1] + "…"


CALLED = {"policy": "the number on file 60 days earlier, as the policy asks",
          "master": "the number in the vendor master today",
          "email": "a number taken from the request email",
          "portal": "a number taken from the supplier portal"}
ANSWERED = {"confirmed": "the person who answered confirmed the change",
            "denied": "the supplier said it had not asked for a change"}


def _callback(e) -> str:
    """A callback in words: a code such as `phone_source policy` was misread on the development chain."""
    d = e.data
    if d.get("phone_source") == "none" or d.get("result") == "skipped":
        return f"{e.id} {e.ts:%Y-%m-%d %H:%M} callback about the bank change: no call was made (skipped)"
    where = CALLED.get(d.get("phone_source"), f"a number from {d.get('phone_source')}")
    return (f"{e.id} {e.ts:%Y-%m-%d %H:%M} callback about the bank change: called {d.get('phone')}, {where}; "
            f"{ANSWERED.get(d.get('result'), d.get('result'))}")


def _record(e, vop: dict) -> str:
    if e.kind == "callback":
        return _callback(e)
    data = {k: v for k, v in e.data.items() if v not in (None, "", "None")}
    if "body" in data:
        data["body"] = f'"{_one_line(data["body"])}"'
    if "subject" in data:
        data["subject"] = f'"{_one_line(data["subject"], 80)}"'
    parts = [f"{k.replace('_', ' ')} {v}" for k, v in data.items()]
    if e.kind == "bank_change_request" and e.id in vop:
        parts.append(f"Verification of Payee: {str(vop[e.id]).replace('_', ' ')}")
    return f"{e.id} {e.ts:%Y-%m-%d %H:%M} {e.kind.replace('_', ' ')}: " + ", ".join(parts)


def records_sheet(events: list, run_at: datetime, vop: dict) -> list[str]:
    """The buyer's records of one supplier within the look-back, one line each. Logins from the same device, country
    and outcome are one line (the first one's id, how many, the last date), so a busy portal does not crowd out the
    bank change."""
    window = [e for e in events if run_at - LOOKBACK <= e.ts <= run_at]
    lines, logins = [], {}
    for e in window:
        if e.kind == "login":
            key = (e.data.get("device"), e.data.get("country"), bool(e.data.get("success")))
            if key in logins:
                logins[key][1] += 1
                logins[key][2] = e.ts
                continue
            logins[key] = [e, 1, e.ts]
        lines.append(e)
    out = []
    for e in lines:
        if e.kind == "login":
            first, n, last = logins[(e.data.get("device"), e.data.get("country"), bool(e.data.get("success")))]
            ok = "successful" if e.data.get("success") else "failed"
            out.append((e, f"{e.id} {e.ts:%Y-%m-%d %H:%M} portal login, {ok}, device {e.data.get('device')} "
                           f"({e.data.get('country')})" + (f"; {n} such logins, the last on {last:%Y-%m-%d}" if n > 1
                                                           else "")))
        else:
            out.append((e, _record(e, vop)))
    if len(out) > MAX_RECORDS:                           # keep the bank-change records, then the newest
        keep = [x for x in out if x[0].kind in ("bank_change_request", "callback")]
        rest = [x for x in out if x not in keep]
        room = max(0, MAX_RECORDS - len(keep))
        out = sorted(keep + (rest[len(rest) - room:] if room else []), key=lambda x: (x[0].ts, x[0].id))
    return [line for _, line in out]


def recall(store, mem, vendor, iban: str) -> list:
    """What Meko holds on the supplier and its new account: one `context_search`, its memory and knowledge hits."""
    found = store.context_search(mem.signals_dp, mem.conversation("payments"), "investigator",
                                 f"{vendor.name} ({vendor.id}): bank details changed to {iban}", limit=MAX_MEMORIES)
    hits = [h for part in ("memory", "knowledge_base", "collective") for h in found.get(part, [])]
    return sorted(hits, key=lambda h: (-round(h.score, 4), h.text))[:MAX_MEMORIES]


class Investigator:
    """Asks `reader` (a `reader.Reader`: gpt-oss on Groq, Claude, recorded answers or a fake) about the doubtful
    payments. `log` keeps one line per question for the measurement (round 12)."""

    name = "investigator"

    def __init__(self, reader):
        self.reader = reader
        self.log: list[dict] = []

    @staticmethod
    def doubtful(risk: int, act, changed_at: datetime | None, run_at: datetime) -> bool:
        """Released by the rules, one point under the step-up, to bank details changed within the look-back."""
        return (act is None and changed_at is not None and run_at - changed_at <= LOOKBACK
                and risk == STEP_UP_AT - 1)

    @staticmethod
    def sheet(run_at: datetime, vendor, invoice, iban: str, risk: int, reasons: list[str], records: list[str],
              hits: list, ledger: list[str] | None = None) -> tuple[str, dict[str, str]]:
        """The case sheet and the labels it hands out (record ids, ledger lines and memory labels, each to what it
        names). `ledger`: lines the company's ledger answered for this payment (`Ledger.case_records`, labels L1, L2,
        ...; in the story since 14-dec); without them the sheet is round 12's."""
        labels = {line.split(" ", 1)[0]: "record" for line in records}
        labels |= {line.split(" ", 1)[0]: "ledger" for line in ledger or []}
        memories = []
        for i, h in enumerate(hits, 1):
            labels[f"M{i}"] = h.id
            kind = h.metadata.get("kind") or h.metadata.get("type") or h.source
            memories.append(f"M{i} ({kind}) {_one_line(h.text)}")
        d = invoice.data
        text = "\n".join([
            f"Payment run of {run_at:%Y-%m-%d %H:%M}: invoice {d['invoice_no']} of {vendor.name} "
            f"({vendor.domain}), {float(d['amount']):,.2f} {d.get('currency', 'EUR')}, due {d['due']}, "
            f"to account {iban}.",
            f"The supplier's usual invoice is about {vendor.mean_amount:,.0f} EUR.",
            f"The rules give it risk {risk}; a call-back needs {STEP_UP_AT} and a hold more. Signals: "
            f"{', '.join(reasons) or 'none'}.",
            POLICY,
            "Records of the last 30 days:", *(records or ["(none)"]),
            *(["The company's ledger (its Postgres database), read for this payment:", *ledger] if ledger else []),
            "Shared memory (Meko):", *(memories or ["(nothing found)"])])
        return text, labels

    def review(self, sheet: str, labels: dict[str, str]) -> Review:
        """Ask once and keep only the reasons that hold up."""
        data, usage, note = self.reader._ask(SYSTEM, sheet, SCHEMA, None, "investigator: doubtful payment")
        if not data or data.get("verdict") not in ("hold_for_person", "no_objection"):
            return Review(None, note=note or "no verdict", usage=usage)
        out = Review(data["verdict"], note=note, usage=usage)
        known = {k.upper(): k for k in labels}
        numbers = _numbers(_strip(sheet, labels))
        for r in (data.get("reasons") or [])[:MAX_REASONS]:
            text = _one_line(r.get("text", ""), 400)
            cites = [str(c).strip() for c in r.get("cites", []) if str(c).strip()]
            unknown = [c for c in cites if c.upper() not in known]
            invented = [n for n in NUMBER.findall(_strip(text, labels)) if not _known_number(n, numbers)]
            if not text:
                continue
            if not cites or unknown:
                out.dropped.append((r, "cites nothing it was given" if not cites else
                                    f"cites what the case sheet does not hold: {', '.join(unknown)}"))
            elif invented:
                out.dropped.append((r, f"uses numbers the case sheet does not hold: {', '.join(invented)}"))
            else:
                out.reasons.append(dict(text=text, cites=[known[c.upper()] for c in cites]))
        return out

    def step(self, run_at: datetime, vendor, invoice, iban: str, risk: tuple[int, list[str]], events: list, store,
             mem, vop: dict, ledger: list[str] | None = None, **about) -> Action | None:
        """One doubtful payment: read, ask, and return a hold for a person or nothing (the rules' release stands)."""
        hits = recall(store, mem, vendor, iban)
        sheet, labels = self.sheet(run_at, vendor, invoice, iban, risk[0], risk[1],
                                   records_sheet(events, run_at, vop), hits, ledger)
        r = self.review(sheet, labels)
        self.log.append(dict(about, at=run_at.isoformat(), vendor=vendor.id, invoice=invoice.data["invoice_no"],
                             verdict=r.verdict, held=r.holds, reasons=r.reasons,
                             dropped=[dict(reason=d, why=w) for d, w in r.dropped], note=r.note,
                             cites_memory=any(c.startswith("M") for x in r.reasons for c in x["cites"]),
                             memories=len(hits), memory_ids=[h.id for h in hits], ledger_lines=len(ledger or []),
                             sheet_chars=len(sheet), **{f"{k}_tokens": r.usage.get(f"{k}_tokens", 0)
                                                        for k in ("input", "output")}))
        if not r.holds:
            return None
        why = [f"investigator: {x['text']} ({', '.join(x['cites'])})" for x in r.reasons]
        return Action(run_at, self.name, "hold", vendor.id, risk[0], why, invoice.data["invoice_no"])


def _strip(text: str, labels: dict[str, str]) -> str:
    """The text without its record ids and memory labels: they are names, and their digits prove nothing."""
    for k in sorted(labels, key=len, reverse=True):
        text = text.replace(k, " ")
    return text


def _numbers(text: str) -> set[str]:
    """Every number of a text in the forms a reason may write it: as written, without thousands separators, and each
    run of digits without leading zeros ("2026-11-01" holds 2026, 11 and 1; "12,535.22" holds 12535 and 22)."""
    out = set()
    for n in NUMBER.findall(text):
        out |= {n, n.replace(",", ""), n.lstrip("0") or "0"}
    for run in re.findall(r"\d+", text.replace(",", "")):
        out.add(run.lstrip("0") or "0")
    return out


def _known_number(n: str, numbers: set[str]) -> bool:
    return (n in numbers or n.replace(",", "") in numbers
            or all((run.lstrip("0") or "0") in numbers for run in re.findall(r"\d+", n.replace(",", ""))))

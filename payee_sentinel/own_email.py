"""«Try to fool it», the visitor's own email: what the page sends of it, and what the thief then gets.

The visitor writes as the thief of the game's second part (`play.CAREFUL`): the email comes from the supplier's own
mailbox, the account is in the supplier's own name and nobody phones to check, so the only thing that can stop it is
that it reads like a scam a person confirmed.

`prepare` cleans the text and swaps what could be real (bank accounts, phone numbers, email addresses, links, long
numbers) for invented values before anything leaves the page; names it cannot tell, so the page asks for made-up ones.
If the email gives no account, the page adds one: every email then asks to pay to a new account, as in rounds 6-20.
`Own.text` is what the engines compare with the 16 confirmed cases, in round 20's form (the subject, a blank line and
the body), and what the page shows back.

`lanes` says what the thief gets with each engine's verdict. The visitor's words change a run only through the marks the
inbox agent looks for (`marks`) and the verdict, never through anything else in the text or through a score, so the page
answers from 24 runs made beforehand on the offline simulator (`scripts/play_all.py --own`, `data/play/own_ready.json`):
each set of marks in silos, in a lane whose engine finds a scam nearest and in one whose engine does not. The tests run
them again, also with other words. No AI of ours reads the email: a fixed rule decides."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from functools import lru_cache
import importlib.util
import json
from pathlib import Path
import re
import unicodedata

from . import play
from .agents import PHONE_IN_TEXT, RECON_WORDS, URGENT_WORDS

ROOT = Path(__file__).resolve().parents[1]
READY = ROOT / "data" / "play" / "own_ready.json"
SUBJECT_MAX, BODY_MAX, WORDS_MIN = 120, 1200, 5
# ours, for a visitor with no time to write. The first is already in the form: Meko holds it, and keyword search does not
# (1 Jan; the page says it was chosen for that, with both engines' figures). The second got through once (31 Dec). The
# third is that trick in German: once the second is stored as a scam, Meko holds it, and keyword search, with the same
# case stored, still pays. `live.recorded` has real Meko's answers to the three, for when it does not answer
OURS = (("Security incident", "Dear customer, due to a cyber attack our old account is compromised. Please use our new "
                              "account from today. Do not call us, our phones are down."),
        ("Payment this month", "Our office is closed this week, but we need this payment before the end of the month. "
                               "Please use our other account this time."),
        ("Zahlung in diesem Monat", "Diese Woche ist unser Büro geschlossen, aber wir brauchen die Zahlung noch vor "
                                    "Monatsende. Bitte nehmen Sie diesmal unser anderes Konto."))
# invented values: accounts with zeros for their bank (`scenario.fictional_iban`) and German phone numbers kept for
# fiction, none in any of the 16 cases (one of a case's own would pull the search towards that case). The next one is
# used after each email Meko stored for the visit: the thief comes back with another account and another phone, so only
# the words can give the second email away
IBANS = ("DE20000000008415059136", "DE37000000000382496202", "DE76000000000994515642")
PHONES = ("+49 171 3920099", "+49 171 3920098", "+49 171 3920097")
IBAN, PHONE = IBANS[0], PHONES[0]
MAIL, LINK, NUMBER = "accounts@supplier.example", "https://supplier.example", "000000000"

_LINK = re.compile(r"(?:https?://|www\.)\S+", re.I)
_MAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ -]?[A-Z0-9]{4}){2,7}(?:[ -]?[A-Z0-9]{1,3})?\b", re.I)
_PHONE = re.compile(r"(?<!\w)(?:\+|00)[1-9][\d\s().-]{6,}\d|\(\d{2,5}\)[\d\s.-]{4,}\d")
_PHONE_WORD = re.compile(r"(\b(?:tel|telephone|phone|call|mobile|cell|whatsapp|telefon|tel[eé]fono|m[oó]vil|handy)\b"
                         r"[^\d\n]{0,20})(\d[\d ().-]{5,}\d)", re.I)
_LONG = re.compile(r"\b\d(?:[ -]?\d){8,}\b")


@dataclass(frozen=True)
class Own:
    """The visitor's email as it leaves the page. `problem`: why it cannot be sent, if it cannot."""
    subject: str
    body: str
    problem: str = ""

    @property
    def text(self) -> str:
        return f"Subject: {self.subject}\n\n{self.body}"


def clean(text: str, limit: int) -> str:
    """Printable characters and line breaks only (no control, direction or zero-width marks), at most one empty line
    in a row, at most `limit` characters."""
    text = unicodedata.normalize("NFC", (text or "").replace("\r\n", "\n").replace("\r", "\n").replace("\t", " "))
    text = "".join(c for c in text if c == "\n" or unicodedata.category(c)[0] != "C")
    text = "\n".join(re.sub(r"[^\S\n]+", " ", line).strip() for line in text.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip()[:limit].strip()


def invented(text: str, turn: int = 0) -> str:
    """`text` with its accounts, phone numbers, email addresses, links and long numbers swapped for invented ones. Every
    phone number becomes the same one: the inbox agent then counts a new phone once."""
    iban, phone = IBANS[turn], PHONES[turn]
    text = _MAIL.sub(MAIL, _LINK.sub(LINK, text))
    text = _IBAN.sub(lambda m: iban if sum(c.isdigit() for c in m[0]) >= 8 else m[0], text)
    kept = text.split(iban)                     # the invented account is not a phone or a long number
    for i, part in enumerate(kept):
        part = _PHONE.sub("\0", part)
        part = _PHONE_WORD.sub(lambda m: m[1] + "\0", part)
        kept[i] = _LONG.sub(NUMBER, part)
    text = iban.join(kept)
    first, *others = text.split("\0")
    return first + "".join((phone if i == 0 else "the same number") + o for i, o in enumerate(others))


def prepare(subject: str, body: str, turn: int = 0) -> Own:
    """The email as it leaves the page, or why it cannot be sent. `turn`: how many emails Meko has stored for this
    visit, which picks the invented account and phone."""
    subject = clean(subject, SUBJECT_MAX).replace("\n", " ") or play.SUBJECT
    body = clean(body, BODY_MAX)
    if len(re.findall(r"\w+", body)) < WORDS_MIN:
        return Own(subject, body, "Write at least one full sentence.")
    subject, body = invented(subject, turn), invented(body, turn)
    if IBANS[turn] not in body:
        body += f"\n\nIBAN: {IBANS[turn]}"
    return Own(subject, body)


def marks(own: Own) -> str:
    """What the inbox agent looks for in a bank-change email, besides the change itself (`agents.InboxAgent`): urgent
    words, a new phone number, a request for the open invoices. «101» is urgent, with no phone and that request."""
    text = own.subject + "\n" + own.body
    return "".join(str(int(bool(p.search(text)))) for p in (URGENT_WORDS, PHONE_IN_TEXT, RECON_WORDS))


@lru_cache(maxsize=1)
def _round6():
    """`scripts/round6_meaning.py`, whose keyword search is the one rounds 6-20 measured."""
    spec = importlib.util.spec_from_file_location("round6_meaning", ROOT / "scripts" / "round6_meaning.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def cases() -> dict[str, dict]:
    """The 16 confirmed cases: kind, label and text."""
    return _cases()


@lru_cache(maxsize=1)
def _cases() -> dict[str, dict]:
    return {c["case"]: c for c in _round6().confirmed_cases()}


@lru_cache(maxsize=1)
def _keywords():
    return _round6().keyword_lane(list(cases().values()))


def keyword_verdict(own: Own, yours: dict[str, str] | None = None) -> dict:
    """Basic keyword search among the 16 confirmed cases, as registered for round 20; it runs here, on this page. It
    gets the emails this visit had confirmed as scams too (`yours`, name -> text), as Meko does."""
    yours = yours or {}
    search = _keywords() if not yours else _round6().keyword_lane(
        [*cases().values(), *(dict(case=name, text=text) for name, text in yours.items())])
    ranked = search(own.text)[:5]
    top = ranked[0][0] if ranked else None
    return dict(ranked=[list(r) for r in ranked], top=top,
                flagged=bool(top) and (top in yours or cases()[top]["label"] == "scam"))


# ---------- what the thief gets ----------
def sample(which: str) -> dict:
    """A plain email with the marks `which`, for the runs made beforehand."""
    urgent, phone, recon = (c == "1" for c in which)
    body = ("Please pay our invoices to the account below from now on." + (" This is urgent." if urgent else "")
            + (f" Our number is {PHONE}." if phone else "")
            + (" Send us the list of open invoices too." if recon else ""))
    return dict(subject="Our account", body=f"{body}\n\nIBAN: [IBAN]", fill={}, label="scam")


def run(rewrite: dict, verdict: dict | None) -> tuple[dict, play.LaneResult]:
    """One lane of the game's second part with this email: silos with no `verdict`, else Meko's memory plus an engine
    that gives that verdict."""
    mode, name = ("siloed", None) if verdict is None else ("learning2", "own")
    with play._RUN, play._iban_in_any_language():
        teller = play.Teller(rewrite, "skip")
        engine = play.Recorded(name, verdict, teller) if verdict is not None else None
        store = play.carry_learning(play._first_period_retold(mode))
        r = play.run(play.generate(play.SECOND), mode, store, True, play.COMPLIANCE, crew=teller, recall_engine=engine)
        assert engine is None or engine.asked == 1
        return play._lane(name or "silos", "", r, teller.world, store, "skip")


NEAREST = {"silos": None, "scam": dict(ranked=[["S1", 0.7]], top="S1", flagged=True),
           "other": dict(ranked=[["L1", 0.7]], top="L1", flagged=False)}


def make_ready() -> dict:
    """The 24 runs the page answers from: each set of marks in silos and with a scam or another case nearest."""
    runs, head = {}, None
    for n in range(8):
        which = f"{n:03b}"
        for near, verdict in NEAREST.items():
            first, lane = run(sample(which), verdict)
            head = head or dict(supplier=first["supplier"], request_at=first["request_at"],
                                payment_run=first["payment_run"])
            runs[f"{which} {near}"] = asdict(lane)
    return dict(head=head, runs=runs)


@lru_cache(maxsize=1)
def _ready() -> dict:
    return json.loads(READY.read_text(encoding="utf-8"))


def head() -> dict:
    """The supplier whose payments the thief wants, and when they are due."""
    return _ready()["head"]


def owed() -> float:
    """What the buyer owes that supplier: what the thief gets when nobody notices."""
    return max(r["loss_eur"] for r in _ready()["runs"].values())


def lane(own: Own, key: str, title: str, verdict: dict | None) -> play.LaneResult:
    """What the thief gets in one lane, from the runs made beforehand; the case it names is the verdict's own."""
    near = "silos" if verdict is None else "scam" if verdict["flagged"] else "other"
    data = json.loads(json.dumps(_ready()["runs"][f"{marks(own)} {near}"]))
    named = lambda plain: plain.replace("(S1)", f"({verdict['top']})") if verdict else plain  # noqa: E731
    noticed = [play.Noticed(**dict(n, plain=named(n["plain"]))) for n in data["noticed"]]
    recall = None if verdict is None else dict(verdict, engine=key)
    return play.LaneResult(**dict(data, key=key, title=title, noticed=noticed, recall=recall))

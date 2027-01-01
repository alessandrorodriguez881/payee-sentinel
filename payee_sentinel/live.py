"""«Try to fool it», live: the email a visitor writes (`own_email`), compared by Meko Cloud with the 16 confirmed
cases in the first account's `meko_default_datapack` (round 6 wrote them on 1 Dec). One `context_search` per email; the
nearest confirmed case decides, as in rounds 6, 7 and 20. No datapack is made: it finds the datapack, lists its memories
once (Meko counts no search for that), opens one conversation and searches. Meko keeps each search in its own log, and
the page says so.

It writes only what a visitor who got through asks Meko to remember (`remember`): that email, as a scam a person
confirmed. From then on it is one more confirmed case, for that visit alone: its searches know the memory's id, and any
other visit's leave it out. Up to `STORED_VISIT` a visit and `STORED_DAILY` a day, under the agent `VISITOR`. The
demo deletes that agent's memories, one by one, and no others (Meko deletes a memory only for the agent that wrote it):
each after `KEEP`, and what a process that ended before then left behind, when the next one first asks.

It asks Meko Cloud only
- with the game's own key, `MEKO_PLAY_KEY`, in the environment (Streamlit puts the demo's secrets there); no other
  engine of the demo reads it, so it never turns on the sidebar's «Real Meko, live»;
- until `END` (`MEKO_PLAY_UNTIL`, a date, changes it);
- while Meko's own metrics for that datapack show fewer than `DAILY` context searches today and fewer than `BUDGET`
  since `SINCE` (`MEKO_PLAY_DAILY`, `MEKO_PLAY_BUDGET` and `MEKO_PLAY_SINCE` change them; the metrics go back 30 days),
  this process has made fewer than `HOURLY` in the last hour (so one visitor cannot use up the day) and the visit fewer
  than `PER_VISIT`.
An email searched before gets the answer it got, with its time, and costs no search: the process keeps a fingerprint of
the text, not the text.

When it does not ask, or Meko does not answer, `Answer.note` says why, and the page never makes a verdict up. For the
demo's own three emails (`own_email.OURS`) it has the one real Meko gave before (`recorded`), and the page shows it as
recorded, with its date; for a visitor's own email there is none. On a 402, or an error about a limit or a quota, it stops until the next day (UTC, as Meko counts). On a 429 (too
many calls in a minute: Meko's docs say to wait and ask again) it pauses for five minutes, and so it does when a search
brings back none of the 16 cases: in round 20 every search found five, so that would be a fault and not a verdict. On
any other failure it tries once more with a new client (Meko Cloud may have closed the MCP session), unless the call
timed out, and then pauses as long. One search runs at a time: a visit waits up to `WAIT` seconds for another's.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re
import threading
from typing import Callable, Protocol

from .own_email import cases

RECORDING = Path(__file__).resolve().parents[1] / "data" / "play" / "own_ours.json"     # `scripts/own_ours.py` made it
AS_RECORDED = "as recorded"     # the id, in a visit, of an email of ours that Meko stored in the recording and not now

KEY = "MEKO_PLAY_KEY"
DATAPACK = "meko_default_datapack"
END = datetime(2027, 3, 1, tzinfo=timezone.utc)                # past the judging (18-24 Jan) and the Demo Day
# the account had made about 320 context searches by 31 Dec, and Meko's documentation gives the Free plan 1,000 for its
# life (its pricing page, 500): 180 more stay under both
DAILY, HOURLY, BUDGET, PER_VISIT, SINCE = 40, 20, 180, 8, "2027-01-01"
PAUSE, WAIT, TIMEOUT, KEPT = timedelta(minutes=5), 40, 20.0, 200
VISITOR, STORED_VISIT, STORED_DAILY, KEEP = "visitor", 2, 20, timedelta(hours=1)
USED_HOUR, USED_TODAY, USED_UP = ("the last hour's live searches are used up",
                                    "today's live searches are used up", "the demo's live searches are used up")
LOWEST = 0.58          # the lowest score of a nearest case over round 20's 112 emails (L3 told again in Italian)
# a 429's words, if they come inside a tool's own reply; and those of a limit or a quota, as round 13's brakes have them
# (a «deadline exceeded» is a request that took too long)
RATE = re.compile(r"rate.?limit|too many requests", re.I)
QUOTA = re.compile(r"quota|allowance|(?<!deadline )exceeded|upgrade|limit_reached|"
                   r"(?<![?&\"'\w])limit(?![=\"'\w])", re.I)


class Stop(RuntimeError):
    """Meko Cloud answered 402, or with an error about a limit or a quota: no more live searches today."""


class Busy(RuntimeError):
    """Meko Cloud answered 429: too many calls in a minute, which waiting cures, and not a used-up quota."""


class Missing(LookupError):
    """The datapack, or one of the 16 confirmed cases in it, is not on Meko Cloud."""


class Cloud(Protocol):
    """The calls the game makes on Meko Cloud (`MekoCloud`; the tests use a fake)."""

    def datapack(self, name: str) -> str | None: ...
    def metrics(self, datapack_id: str) -> dict: ...
    def memories(self, datapack_id: str) -> list[dict]: ...
    def conversation(self, datapack_id: str) -> str: ...
    def search(self, datapack_id: str, conversation_id: str, text: str) -> tuple[list[tuple], str | None]: ...
    def remember(self, datapack_id: str, text: str) -> str: ...
    def forget(self, datapack_id: str, memory_id: str) -> None: ...


def brake(status: int, said: str = "") -> Exception | None:
    """What Meko Cloud's answer asks of the demo: `Busy` for a 429, `Stop` for a 402 or an error about a limit or a
    quota, nothing for any other."""
    kind = (Busy if status == 429 or RATE.search(said) else
            Stop if status == 402 or QUOTA.search(said) else None)
    return kind and kind(f"Meko Cloud answered: {said[:120] or status}")


class MekoCloud:
    """Those calls with the demo's own client (`context.meko.MekoClient`), with its errors as `brake` reads them."""

    def __init__(self, key: str, transport=None):
        from .context.meko import MekoClient
        self.client = MekoClient(api_key=key, timeout=TIMEOUT, transport=transport)
        self._visits: str | None = None                          # the conversation of the agent `VISITOR`

    def _call(self, fn, *args, **kw):
        import httpx
        from .context.meko import MekoError
        try:
            return fn(*args, **kw)
        except httpx.HTTPStatusError as e:                        # the MCP server's status
            if asked := brake(e.response.status_code):
                raise asked from e
            raise
        except MekoError as e:                                   # the API's status and text, or a tool's own error
            status = re.search(r": (\d{3}) ", str(e))
            if asked := brake(int(status.group(1)) if status else 0, str(e)):
                raise asked from e
            raise
        finally:
            del self.client.calls[:], self.client.context_searches[:]     # the demo keeps no log of these calls

    def datapack(self, name: str) -> str | None:
        got = self._call(self.client._rest, "GET", f"/datapacks?limit=100&name={name}")
        items = got if isinstance(got, list) else next(
            (got[k] for k in ("items", "datapacks", "data") if isinstance((got or {}).get(k), list)), [])
        named = [d for d in items if isinstance(d, dict) and d.get("datapack_name") == name]
        own = [d for d in named if d.get("grant", "owner") == "owner"]
        return (own or named or [{}])[0].get("datapack_id")

    def metrics(self, datapack_id: str) -> dict:
        from .context.meko import API_URL
        res = self._call(self.client._http.get, f"{API_URL}/datapacks/{datapack_id}/metrics",
                         headers=self.client._headers(False))
        if asked := brake(res.status_code):
            raise asked
        res.raise_for_status()
        return res.json().get("data") or {}

    def memories(self, datapack_id: str) -> list[dict]:
        return [dict(id=h.id, data=h.text, agent_id=h.metadata["agent_id"])
                for h in self._call(self.client.memory_list, datapack_id)]

    def conversation(self, datapack_id: str) -> str:
        return self._call(self.client.conversation_create, datapack_id, "inbox",
                          "Try to fool it: the visitors' own emails, live from the demo")

    def search(self, datapack_id: str, conversation_id: str, text: str) -> tuple[list[tuple], str | None]:
        res = self._call(self.client.context_search, datapack_id, conversation_id, "inbox", text, limit=10)
        return ([(h.id, h.score, h.metadata or {}) for h in res["memory"]],
                (self.client.last_search or {}).get("quality"))

    def _own(self, datapack_id: str) -> str:
        """The conversation of the agent `VISITOR`, opened when it first writes or deletes: every agent has its own."""
        if self._visits is None:
            self._visits = self._call(self.client.conversation_create, datapack_id, VISITOR,
                                      "Try to fool it: the emails visitors got through with")
        return self._visits

    def remember(self, datapack_id: str, text: str) -> str:
        ids = self._call(self.client.memory_add, datapack_id, self._own(datapack_id), VISITOR, text,
                         metadata=dict(label="scam", confirmed_by="a visitor of the demo"))
        if not ids:
            raise RuntimeError("Meko Cloud gave no id for the memory")
        return ids[0]

    def forget(self, datapack_id: str, memory_id: str) -> None:
        """Delete one memory of the agent `VISITOR`; Meko refuses if another agent wrote it."""
        self._call(self.client._tool, VISITOR, "memory_delete_by_id", dict(
            datapack_id=datapack_id, conversation_id=self._own(datapack_id), agent_id=VISITOR, memory_id=memory_id))


FACTORY: Callable[[str], Cloud] = MekoCloud       # the tests put a fake here


@dataclass(frozen=True)
class Answer:
    """What the game got for one email: Meko's `verdict`, in the shape of a recorded one (`play.round20`), or none and
    the reason in `note`. `at`: when Meko Cloud answered. `left`: the live searches left today, as far as is known.
    `recorded`: it is not live; `note` says why, and `at` when it was recorded."""
    verdict: dict | None = None
    note: str = ""
    at: datetime | None = None
    left: int | None = None
    recorded: bool = False


@dataclass
class _State:
    cloud: Cloud | None = None
    key: str = ""
    datapack: str | None = None
    ids: dict = field(default_factory=dict)           # memory id -> confirmed case
    conversation: str | None = None
    day: str = ""
    today: int = 0                                    # live searches this process made on `day` (UTC)
    spent: str = ""                                   # why no more fit on `day`, once the metrics say so
    times: list = field(default_factory=list)         # when it made those of the last hour
    kept: dict = field(default_factory=dict)          # fingerprint of an email -> its answer, the last `KEPT`
    stored: dict = field(default_factory=dict)        # memory id -> when it was stored, for the visitors' own emails
    stored_day: tuple = ("", 0)                       # the day (UTC) and how many were stored on it
    stop_until: datetime | None = None
    why: str = ""


_STATE, _LOCK = _State(), threading.Lock()


def reset() -> None:
    """Forget the datapack, the conversation, the counts and any stop (for tests)."""
    global _STATE
    with _LOCK:
        _STATE = _State()


def key(environ=None) -> str:
    k = (os.environ if environ is None else environ).get(KEY, "")
    return k if k.startswith("mko_tkn_") else ""


def end(environ=None) -> datetime:
    until = (os.environ if environ is None else environ).get("MEKO_PLAY_UNTIL", "")
    try:
        return datetime.fromisoformat(until).replace(tzinfo=timezone.utc) if until else END
    except ValueError:
        return END


def available(now: datetime | None = None, environ=None) -> bool:
    """Whether the game may ask Meko Cloud at all: its key is set and it is before `end`."""
    return bool(key(environ)) and (now or datetime.now(timezone.utc)) < end(environ)


def closed(now: datetime | None = None) -> str:
    """Why a search would not be made now, as far as this process knows without asking Meko (for the page to say so
    before anyone writes); empty if nothing stands in the way."""
    now = now or datetime.now(timezone.utc)
    if _STATE.stop_until and now < _STATE.stop_until:
        return _STATE.why
    if _STATE.spent and _STATE.day == now.date().isoformat():
        return _STATE.spent
    if sum(now - t < timedelta(hours=1) for t in _STATE.times) >= HOURLY:
        return USED_HOUR
    return ""


def limits(environ=None) -> tuple[int, int, str]:
    env = os.environ if environ is None else environ

    def number(name: str, default: int) -> int:
        try:
            return max(0, int(env.get(name, default)))
        except ValueError:
            return default
    since = env.get("MEKO_PLAY_SINCE", SINCE)
    return (number("MEKO_PLAY_DAILY", DAILY), number("MEKO_PLAY_BUDGET", BUDGET),
            since if re.fullmatch(r"\d{4}-\d{2}-\d{2}", since) else SINCE)


def counted(metrics: dict, day: str, since: str) -> tuple[int, int]:
    """The datapack's context searches (`hybrid` in Meko's daily activity, its last 30 days) on `day`, and since
    `since`."""
    days = [d for d in metrics.get("daily_activity") or [] if isinstance(d, dict)]
    n = lambda d: int(d.get("hybrid") or 0)  # noqa: E731
    return (sum(n(d) for d in days if str(d.get("date", ""))[:10] == day),
            sum(n(d) for d in days if str(d.get("date", ""))[:10] >= since))


def _wording(text: str) -> str:
    """A case without its phone number. Meko holds L6 with the number it was written with on 1 Dec; on 13 Dec the repo
    changed that number for one nobody can have."""
    return re.sub(r"\+\d[\d ]{6,}\d", "+", text or "")


def matched(items: list[dict]) -> dict[str, str]:
    """Memory id -> confirmed case, matched by text but for the phone number; all 16 cases must be there."""
    by_text = {_wording(c["text"]): case for case, c in cases().items()}
    ids = {str(i["id"]): by_text[w] for i in items if i.get("id") and (w := _wording(i.get("data"))) in by_text}
    if missing := set(by_text.values()) - set(ids.values()):
        raise Missing(f"not in Meko: {', '.join(sorted(missing))}")
    return ids


def ranked(hits: list[tuple], ids: dict[str, str]) -> list[tuple[str, float]]:
    """The confirmed cases (this visit's own too, if `ids` names them) in the order Meko ranked their memories, each
    once; other memories are left out."""
    out, seen = [], set()
    for hid, score, meta in hits:
        case = ids.get(str(hid)) or (meta or {}).get("case")
        if (case in cases() or str(hid) in ids) and case not in seen:
            seen.add(case)
            out.append((case, round(float(score), 4)))
    return out[:5]


def _halt(s: _State, e: Exception, now: datetime) -> str:
    """Stop asking for as long as Meko Cloud's error `e` says; the reason, for the page."""
    if isinstance(e, Stop):
        s.stop_until = datetime.combine(now.date() + timedelta(days=1), datetime.min.time(), timezone.utc)
        s.why = "Meko Cloud asked the demo to stop for today"
    else:
        s.stop_until, s.why = now + PAUSE, ("Meko Cloud asked the demo to wait a few minutes" if isinstance(e, Busy)
                                            else "Meko Cloud did not answer")
    return s.why


def _slow(e: Exception) -> bool:
    """A call that timed out: a new client would only make the visitor wait as long again."""
    return "Timeout" in type(e).__name__


@lru_cache(maxsize=1)
def _recording() -> dict[str, dict]:
    return {e["text"]: e for e in json.loads(RECORDING.read_text(encoding="utf-8"))["emails"]}


def recorded_on() -> datetime:
    """When real Meko answered the demo's own emails."""
    return min(datetime.fromisoformat(e["at"]) for e in _recording().values())


def recorded(text: str, visit: dict, note: str) -> Answer:
    """No live answer, because of `note`. If `text` is one of the demo's own emails, with the verdict real Meko gave it
    when it was recorded; the one that comes `after` another only if this visit had that other one confirmed."""
    e = _recording().get(text)
    if e is None or e["after"] and visit.get("yours", {}).get("Y1", {}).get("text") != e["after"]:
        return Answer(note=note)
    return Answer(dict(ranked=e["ranked"], top=e["top"], flagged=e["flagged"], quality=e["quality"]), note=note,
                  at=datetime.fromisoformat(e["at"]), recorded=True)


def _again(s: _State, do: Callable[[Cloud], object]):
    """What `do` asks of Meko Cloud, once more with a new client if it fails (Meko Cloud may have closed the MCP
    session since the last call)."""
    try:
        return do(s.cloud)
    except (Stop, Busy):
        raise
    except Exception as e:                                 # noqa: BLE001 - any other failure
        if _slow(e):
            raise
        s.cloud = FACTORY(s.key)
        return do(s.cloud)


def _tidy(s: _State, now: datetime) -> None:
    """Delete the visitors' emails stored for longer than `KEEP`. What fails is tried again the next time, for another
    `KEEP`; if it is still there after that, the next process deletes it."""
    if s.stop_until and now < s.stop_until:
        return
    for memory in [m for m, at in s.stored.items() if now - at >= KEEP]:
        try:
            _again(s, lambda cloud: cloud.forget(s.datapack, memory))
        except Exception:                                  # noqa: BLE001 - it keeps no visitor from an answer
            if now - s.stored[memory] >= 2 * KEEP:
                del s.stored[memory]
            return
        del s.stored[memory]


def tidy() -> None:
    """`_tidy` on its own, for the timer that `remember` starts: it works without another visitor."""
    with _LOCK:
        _tidy(_STATE, datetime.now(timezone.utc))


def _later() -> None:
    timer = threading.Timer(KEEP.total_seconds() + 5, tidy)
    timer.daemon = True
    timer.start()


def yours(visit: dict) -> dict[str, str]:
    """The emails of this visit that Meko has stored as confirmed scams, one of ours `as_recorded` among them: a name for
    each, and its text."""
    return {name: y["text"] for name, y in visit.get("yours", {}).items()
            if y["id"] in _STATE.stored or y["id"] == AS_RECORDED}


def as_recorded(visit: dict) -> datetime | None:
    """When Meko stored this visit's email in the recording, if it did not store it now."""
    return next((datetime.fromisoformat(_recording()[y["text"]]["at"]) for y in visit.get("yours", {}).values()
                 if y["id"] == AS_RECORDED), None)


def remember(text: str, visit: dict, now: datetime | None = None, environ=None) -> str:
    """Store in Meko the email this visit got through with, as a scam a person confirmed: its next searches count it
    among the confirmed cases (`visit["yours"]`). Nothing if it is stored, else why not. If Meko does not store the one
    of ours that got through once, the visit goes on `as_recorded`."""
    now = now or datetime.now(timezone.utc)
    why_not = _remember(text, visit, now, environ)
    if why_not and not visit.get("yours") and any(e["after"] == text for e in _recording().values()):
        visit["yours"] = {"Y1": dict(id=AS_RECORDED, text=text, at=now)}
        return ""
    return why_not


def _remember(text: str, visit: dict, now: datetime, environ) -> str:
    if not available(now, environ):
        return "live searches are off"
    if not _LOCK.acquire(timeout=WAIT):
        return "another visitor's search was still running"
    try:
        s, mine, day = _STATE, visit.setdefault("yours", {}), now.date().isoformat()
        if any(y["text"] == text and y["id"] in s.stored for y in mine.values()):
            return ""
        if s.stop_until and now < s.stop_until:
            return s.why
        today = s.stored_day[1] if s.stored_day[0] == day else 0
        if len(mine) >= STORED_VISIT or today >= STORED_DAILY:
            return "no more emails fit in its memory " + ("today" if len(mine) < STORED_VISIT else "in this visit")
        if s.datapack is None:
            return "Meko Cloud did not answer"
        try:
            memory = _again(s, lambda cloud: cloud.remember(s.datapack, text))
        except Exception as e:                             # noqa: BLE001 - any failure: nothing is stored
            return _halt(s, e, now)
        s.stored[memory], s.stored_day = now, (day, today + 1)
        mine[f"Y{len(mine) + 1}"] = dict(id=memory, text=text, at=now)
        _later()
        return ""
    finally:
        _LOCK.release()


def ask(text: str, visit: dict, now: datetime | None = None, environ=None) -> Answer:
    """Meko's verdict on the email `text` (`own_email.Own.text`), live, or why there is none (with the `recorded` one, if
    the email is ours). `visit` counts this visit's searches (`visit["live"]`) and names the emails Meko stored for it
    (`visit["yours"]`, `remember`)."""
    now = now or datetime.now(timezone.utc)
    if not available(now, environ):
        return Answer(note="live searches are off")
    if as_recorded(visit):
        if (answer := recorded(text, visit, "Meko Cloud did not store your earlier email this time")).verdict:
            return answer
        del visit["yours"]                  # an email of the visitor's own: Meko has only the 16 cases to compare it with
    if not _LOCK.acquire(timeout=WAIT):
        return recorded(text, visit, "another visitor's search was still running")
    try:
        answer = _ask(_STATE, key(environ), text, visit, now, environ)
    finally:
        _LOCK.release()
    return answer if answer.verdict else recorded(text, visit, answer.note)


def _ask(s: _State, k: str, text: str, visit: dict, now: datetime, environ) -> Answer:
    _tidy(s, now)
    own = {y["id"]: name for name, y in visit.get("yours", {}).items() if y["id"] in s.stored}
    print_ = hashlib.sha256("\0".join([text, *own]).encode("utf-8")).hexdigest()
    if print_ in s.kept:
        return s.kept[print_]
    if s.stop_until and now < s.stop_until:
        return Answer(note=s.why)
    if visit.get("live", 0) >= PER_VISIT:
        return Answer(note=f"this visit has made its {PER_VISIT} live searches")
    s.times = [t for t in s.times if now - t < timedelta(hours=1)]
    if len(s.times) >= HOURLY:
        return Answer(note=USED_HOUR)
    daily, budget, since = limits(environ)
    day = now.date().isoformat()
    if s.day != day:
        s.day, s.today, s.spent = day, 0, ""
    again = s.cloud is not None and s.key == k          # a client kept from before: one more try with a new one
    while True:
        try:
            if s.cloud is None or s.key != k:
                if s.key != k:
                    s.datapack, s.ids, s.conversation, s.stored = None, {}, None, {}
                s.cloud, s.key = FACTORY(k), k
            if s.datapack is None:
                s.datapack = s.cloud.datapack(DATAPACK)
                if not s.datapack:
                    raise Missing(f"no {DATAPACK} on this account")
            today, total = counted(s.cloud.metrics(s.datapack), day, since)
            total += max(0, s.today - today)              # this process's searches the metrics do not show yet
            left = max(0, min(daily - max(today, s.today), budget - total))
            if not left:
                s.spent = USED_UP if total >= budget else USED_TODAY
                return Answer(note=s.spent)
            if not s.ids:
                listed = s.cloud.memories(s.datapack)
                s.ids = matched(listed)
                for i in listed:                           # a visitor's, from a process that ended: its hour is over
                    if i.get("agent_id") == VISITOR:
                        s.stored.setdefault(str(i["id"]), now - KEEP)
            if s.conversation is None:
                s.conversation = s.cloud.conversation(s.datapack)
            _tidy(s, now)
            hits, quality = s.cloud.search(s.datapack, s.conversation, text)
            break
        except (Stop, Busy) as e:
            return Answer(note=_halt(s, e, now))
        except Missing:
            s.datapack, s.ids = None, {}
            s.stop_until, s.why = now + PAUSE, "the 16 confirmed cases were not all found on Meko Cloud"
            return Answer(note=s.why)
        except Exception as e:                             # noqa: BLE001 - any failure: no verdict, a short pause
            s.cloud = None
            if again and not _slow(e):
                again = False
                continue
            s.conversation = None
            return Answer(note=_halt(s, e, now))
    s.today += 1
    s.times.append(now)
    visit["live"] = visit.get("live", 0) + 1
    order = ranked(hits, s.ids | own)
    if not order:
        s.stop_until, s.why = now + PAUSE, "Meko Cloud's search found none of the 16 confirmed cases"
        return Answer(note=s.why)
    top = order[0][0]
    flagged = top in own.values() or cases()[top]["label"] == "scam"
    s.kept[print_] = Answer(dict(ranked=[list(x) for x in order], top=top, flagged=flagged, quality=quality), at=now,
                            left=left - 1)
    while len(s.kept) > KEPT:
        del s.kept[next(iter(s.kept))]
    return s.kept[print_]

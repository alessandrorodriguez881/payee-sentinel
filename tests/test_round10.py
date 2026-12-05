"""Round 10: real login fingerprints (the RBA dataset) and the portal agent's memory of countries."""
import json
import re
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from payee_sentinel import agents
from payee_sentinel.agents import Memory, PortalAgent
from payee_sentinel.context.local import LocalMeko
from payee_sentinel.evaluate import run
from payee_sentinel.scenario import LOGIN_ATTACKS, Event, generate, load_book, load_logins

DATA = Path(__file__).resolve().parents[1] / "data"
T0 = datetime(2026, 3, 2, 9)


def _portal(memory_on: bool, events: list[tuple]) -> list[str]:
    """Feed portal events to a fresh portal agent; return the signal types it wrote."""
    world = generate(1)
    v = next(iter(world.vendors.values()))
    old = agents.COUNTRY_MEMORY
    agents.COUNTRY_MEMORY = memory_on
    try:
        agent = PortalAgent(Memory(LocalMeko(), "shared", world.vendors))
        for k, (minutes, kind, device, country, extra) in enumerate(events):
            data = dict(device=v.devices[0] if device == "known" else device, country=v.country if country == "home"
                        else country, **extra)
            agent.on_event(Event(f"T{k}", T0 + timedelta(minutes=minutes), "portal", kind, v.id, data))
    finally:
        agents.COUNTRY_MEMORY = old
    return [s.type for s in agent.emitted]


TAKEOVER_ON_A_KNOWN_DEVICE = [
    (0, "password_reset", "known", "XX", {}),
    (5, "login", "known", "XX", dict(success=True)),
    (30, "contact_change", "known", "XX", dict(field="email", old="ap@supplier.example", new="c@mail.test")),
]


def test_a_known_device_in_a_new_country_raises_the_country_signals():
    assert _portal(True, TAKEOVER_ON_A_KNOWN_DEVICE) == [
        "portal.reset_new_country", "portal.new_country", "portal.contact_change_new_country"]


def test_as_built_the_portal_misses_a_known_device_in_a_new_country():
    assert _portal(False, TAKEOVER_ON_A_KNOWN_DEVICE) == ["portal.contact_change"]


def test_on_a_new_device_the_device_signals_fire_as_before():
    events = [(0, "password_reset", "dev-ffffff", "XX", {}), (5, "login", "dev-ffffff", "XX", dict(success=True)),
              (30, "contact_change", "dev-ffffff", "XX", dict(field="email", old="ap@supplier.example", new="c@mail.test"))]
    expected = ["portal.reset_new_device", "portal.new_device_foreign", "portal.contact_change_new_device"]
    assert _portal(True, events) == _portal(False, events) == expected


def test_a_country_is_new_only_once_and_only_for_72_hours():
    events = [(0, "login", "known", "XX", dict(success=True)),
              (60, "login", "known", "XX", dict(success=True)),          # already logged in from XX
              (4 * 24 * 60, "password_reset", "known", "XX", {}),       # XX first seen 4 days ago
              (4 * 24 * 60 + 5, "login", "known", "home", dict(success=True))]
    assert _portal(True, events) == ["portal.new_country"]


def test_the_invented_worlds_never_raise_a_country_signal():
    """Why rounds 1-9 cannot change: no invented event puts a known device in a new country (H29a)."""
    for seed in (1, 2, 3):
        result = run(generate(seed), "learning2")
        assert not any("new_country" in t for t in result.legit_portal_signals)
    world = generate(3)
    for e in world.events:
        if e.channel == "portal" and e.data.get("device") in world.vendors[e.vendor_id].devices:
            assert e.data["country"] in world.vendors[e.vendor_id].usual_countries


def test_the_login_profile_holds_counts_only():
    text = (DATA / "rba_login_profile.json").read_text(encoding="utf-8")
    assert not re.search(r"\b\d{1,3}(\.\d{1,3}){3}\b", text)              # no IP address
    assert not re.search(r"Mozilla|AppleWebKit|-?\d{12,}", text)          # no user agent, no user id
    d = json.loads(text)
    assert "CC BY 4.0" in d["source"]["licence"] and "10.1145/3546069" in d["source"]["citation"]
    for a in d["ato"]:
        assert set(a) >= {"new_combo", "new_country", "failed_prior_hour"} and not set(a) & {"user", "ip", "time"}
    ok = d["legit"]["legit_successful"]
    assert 0 <= ok["both"] <= min(ok["new_combo"], ok["new_country"]) and ok["logins"] > 1_000_000
    assert ok["new_country_known_combo"] == ok["new_country"] - ok["both"]


def test_a_round10_world_changes_only_the_portal_fingerprints():
    book = load_book(DATA / "madrid_2025_book.csv")
    logins = load_logins(DATA / "rba_login_profile.json")
    before, after = generate(7, book=book), generate(7, book=book, logins=logins)
    assert (before.vop, before.policy_draw) == (after.vop, after.policy_draw)
    old = {e.id: e for e in before.events}
    for e in after.events:
        if e.channel != "portal" and e.kind != "bank_change_request":
            assert (e.ts, e.data) == (old[e.id].ts, old[e.id].data)
    by_id = {e.id: e for e in after.events}
    for case in after.attacks:
        if case.kind in LOGIN_ATTACKS:
            portal = [by_id[i] for i in case.event_ids if by_id[i].channel == "portal"]
            assert len({(e.data["device"], e.data["country"]) for e in portal}) == 1    # one session, one fingerprint


@pytest.mark.parametrize("seed", [5, 77])
def test_the_silo_lanes_cannot_see_the_portal(seed):
    """H29b's reason: silos never read what the portal saw, so real fingerprints change none of their decisions."""
    book = load_book(DATA / "madrid_2025_book.csv")
    logins = load_logins(DATA / "rba_login_profile.json")
    a = run(generate(seed, book=book), "siloed", None, True)
    b = run(generate(seed, book=book, logins=logins), "siloed", None, True)
    key = lambda r: ([(x.id, x.stopped, x.stage, x.loss_eur, x.first_action_at) for x in r.attacks],
                     r.fp_holds, r.blocked_legit_changes, r.false_freezes, r.payments)
    assert key(a) == key(b)

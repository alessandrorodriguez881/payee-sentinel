"""Round 14 (docs/HYPOTHESES.md): the ledger, not the simulator, gives the number the clerk who follows the policy
dials. With the history it is the number the policy asks for; with today's record it may be the thief's."""
from datetime import datetime, timedelta

from payee_sentinel.evaluate import run
from payee_sentinel.ledger import SqliteLedger
from payee_sentinel.scenario import START, generate


def test_the_ledger_answers_as_of_a_date_and_now():
    world = generate(1)
    v = next(iter(world.vendors.values()))
    ledger = SqliteLedger("t14")
    ledger.setup(world.vendors, since=START - timedelta(days=120))
    ledger.contact_changed(v.id, "phone", "+49 171 3920099", START + timedelta(days=3), "portal test")
    assert ledger.value_now(v.id, "phone") == "+49 171 3920099"
    assert ledger.value_as_of(v.id, "phone", START + timedelta(days=2)) == v.phone
    assert ledger.value_as_of(v.id, "phone", START - timedelta(days=200)) is None


def test_history_dials_what_the_policy_asks_and_today_may_dial_the_thief():
    world = generate(2)
    oracle, history, today = (run(world, "siloed", None, True, 0.7, dial=d) for d in ("oracle", "history", "today"))
    assert [c.stage for c in history.attacks] == [c.stage for c in oracle.attacks]
    assert (history.loss, history.fp_holds) == (oracle.loss, oracle.fp_holds)
    assert history.dialed and all(x["real"] and not x["thief"] for x in history.dialed)
    changed = {a.id for a in world.attacks if any(
        e.attack_id == a.id and ((e.kind == "contact_change" and e.data.get("field") == "phone")
                                 or (e.kind == "call" and e.data.get("request") == "update_phone"))
        for e in world.events)}
    thieves = {x["attack"] for x in today.dialed if x["thief"]}
    assert thieves and thieves == {x["attack"] for x in today.dialed if x["attack"] in changed}
    assert today.ledger_queries > 0 and oracle.ledger_queries == 0

"""Round 13 (docs/HYPOTHESES.md): Meko's lane of rounds 4 and 9 on real Meko. On a store that keeps everything, each
period writes into datapacks of its own and the chain keeps its approved patterns and look-alikes; on the simulator
that must give exactly what the simulator's own chain gives, so any difference on Meko local comes from Meko."""
import pytest

from payee_sentinel.agents import Memory, Signal
from payee_sentinel.context.local import LocalMeko
from payee_sentinel.evaluate import run_chain, run_chain_on
from payee_sentinel.scenario import START, generate


def test_memory_writes_into_the_datapacks_it_is_given():
    store = LocalMeko()
    names = dict(signals="t-p1-signals", audit="t-p1-audit", patterns="t-patterns", legit="t-legit")
    mem = Memory(store, "learning2", generate(1).vendors, datapacks=names)
    assert set(names.values()) <= set(store.datapacks)
    assert "sentinel-signals" not in store.datapacks and mem.patterns_name == "t-patterns"
    assert mem.patterns_dp == store.datapacks["t-patterns"]


def test_a_case_file_holds_one_supplier_and_its_reads_get_only_that():
    store, world = LocalMeko(), generate(1)
    mem = Memory(store, "shared", world.vendors, case_files=True)
    v1, v2 = list(world.vendors)[:2]
    for v in (v1, v2):
        mem.write(Signal("contact.phone_changed", v, START, "contacts", [], f"Phone of {v} changed."))
    hits = mem._vendor_hits("payments", v1)
    assert hits and {store.memories[h.id]["conversation_id"] for h in hits} == {mem.case_file(mem.signals_dp, v1)}
    assert Memory(LocalMeko(), "shared", world.vendors).case_file("dp", v1) is None     # off by default


@pytest.mark.parametrize("case_files", [False, True])
def test_a_chain_on_one_store_gives_what_the_simulator_chain_gives(case_files):
    seeds = [1, 2, 3]
    alone = run_chain(seeds, "learning2", True, 0.7)
    log: list = []
    kept = run_chain_on(LocalMeko(), seeds, "learning2", True, 0.7, tag="t13", log=log, case_files=case_files)
    for a, b in zip(alone, kept):
        assert [(c.id, c.stage, c.loss_eur, c.hours_before_target) for c in a.attacks] == \
               [(c.id, c.stage, c.loss_eur, c.hours_before_target) for c in b.attacks]
        assert (a.fp_holds, a.blocked_legit_changes, a.false_freezes, a.patterns_promoted, a.legit_promoted) == \
               (b.fp_holds, b.blocked_legit_changes, b.false_freezes, b.patterns_promoted, b.legit_promoted)
    assert sum(r.patterns_promoted for r in kept) > 0          # the later periods did have something to carry
    assert len(log) == len(seeds) and all(log)                  # one list of calls per period

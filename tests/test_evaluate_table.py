"""`python -m payee_sentinel.evaluate` prints a table a person can read; `--json` keeps every field."""
from payee_sentinel.evaluate import readable, run, summarize
from payee_sentinel.scenario import generate


def test_the_measurement_prints_one_readable_line_per_lane():
    w = generate(1)
    table = summarize([run(w, "siloed"), run(w, "shared")])
    out = readable(table).splitlines()
    assert out[0].split() == ["lane", "stopped", "early", "lost", "(€)", "held", "call-backs", "blocked", "frozen", "steps"]
    assert out[1].split()[:4] == ["siloed", str(table["siloed"]["stopped"]), "of", str(table["siloed"]["attacks"])]
    assert out[2].split()[:4] == ["shared", str(table["shared"]["stopped"]), "of", str(table["shared"]["attacks"])]
    assert f"{table['siloed']['loss_eur']:,.0f}" in out[1]
    assert out[-1] == "lanes: siloed: each agent in its own system · shared: agents sharing memory in Meko"

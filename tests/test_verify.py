"""`python -m payee_sentinel.verify`: the README's headline numbers, recomputed. The CI runs the whole of it (rounds 4
and 8 run again); here, the quick part and the intervals."""
from payee_sentinel import verify


def test_the_quick_check_finds_every_number_it_reads_in_the_readme(capsys):
    assert verify.main(["--quick"]) == 0
    out = capsys.readouterr().out
    assert "❌" not in out and "numbers match README.md." in out


def test_exact_intervals_match_the_published_bounds():
    lo, hi = verify.exact_interval(31, 32)
    assert (round(100 * lo, 2), round(100 * hi, 2)) == (83.78, 99.92)
    lo, hi = verify.exact_interval(319, 320)
    assert (round(100 * lo, 2), round(100 * hi, 3)) == (98.27, 99.992)
    assert verify.exact_interval(0, 373)[0] == 0 and round(100 * verify.exact_interval(0, 373)[1], 3) == 0.984


def test_a_number_the_readme_does_not_say_is_reported(capsys):
    c = verify.Checks()
    c.says("Meko stops **318**", "a test")
    c.interval("| 320 attacks, with best practices in every team (round 4) |", 300, 320, "a test")
    assert c.report() == 1
    assert capsys.readouterr().out.count("❌") == 2


def test_half_up_rounding_as_written():
    assert verify.fixed(1.455, 2) == "1.46" and verify.fixed(0.984 * 100, 0) == "98"

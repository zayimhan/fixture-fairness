"""Circle template properties (docs/MODEL.md §3) for every even n in 4..30, round orders."""

import random

import pytest

from fixture_opt.template import check_template, circle_template, identity_order

EVEN_N = list(range(4, 31, 2))


@pytest.mark.parametrize("n", EVEN_N)
def test_every_pair_meets_once(n):
    t = circle_template(n)
    pairs = {frozenset((h, a)) for _, h, a in t.slot_games()}
    assert len(t.slot_games()) == n * (n - 1) // 2 == len(pairs)


@pytest.mark.parametrize("n", EVEN_N)
def test_every_slot_plays_once_per_week(n):
    t = circle_template(n)
    for w in range(n - 1):
        slots = [s for ww, h, a in t.slot_games() if ww == w for s in (h, a)]
        assert sorted(slots) == list(range(n))


@pytest.mark.parametrize("n", EVEN_N)
def test_n_minus_2_breaks(n):
    t = circle_template(n)
    assert t.breaks() == n - 2
    per_slot = t.slot_breaks()
    assert per_slot.count(0) == 2 and per_slot.count(1) == n - 2  # minimum: 2 slots without


@pytest.mark.parametrize("n", EVEN_N)
def test_complementary_slots(n):
    t = circle_template(n)
    assert sorted(t.comp) == list(range(n))
    for p in range(n):
        q = t.comp[p]
        assert t.comp[q] == p and q != p
        assert all(t.home[w][p] + t.home[w][q] == 1 for w in range(n - 1))


def test_template_rejects_odd_or_small_n():
    for n in (2, 3, 5, 17):
        with pytest.raises(ValueError):
            circle_template(n)


@pytest.mark.parametrize("n", [6, 8, 18])
def test_reordering_keeps_round_robin_and_complements(n):
    rng = random.Random(n)
    for _ in range(20):
        order = list(identity_order(n))
        rng.shuffle(order)
        t = circle_template(n).reorder(order)
        check_template(t)  # still a round robin; comp still opposite in every week
        assert t.breaks() >= n - 2  # n − 2 is the minimum for any round robin (de Werra)
        for w, r in enumerate(order):
            assert t.opp[w] == circle_template(n).opp[r]


def test_round_order_changes_breaks():
    """n = 4 by hand. Home slots per round: r0: {0, 1}, r1: {2, 3}, r2: {0, 2}.
    Venue sequences (1 = home) and breaks per slot:
      identity (0, 1, 2): s0 1,0,1 → 0  s1 1,0,0 → 1  s2 0,1,1 → 1  s3 0,1,0 → 0   total 2
      order    (1, 0, 2): s0 0,1,1 → 1  s1 0,1,0 → 0  s2 1,0,1 → 0  s3 1,0,0 → 1   total 2
      order    (0, 2, 1): s0 1,1,0 → 1  s1 1,0,0 → 1  s2 0,1,1 → 1  s3 0,0,1 → 1   total 4
    Complements: 0 ↔ 3, 1 ↔ 2.
    """
    t = circle_template(4)
    assert t.home == ((1, 1, 0, 0), (0, 0, 1, 1), (1, 0, 1, 0))
    assert t.comp == (3, 2, 1, 0)
    assert t.slot_breaks() == (0, 1, 1, 0)
    assert t.reorder((1, 0, 2)).slot_breaks() == (1, 0, 0, 1)
    assert t.reorder((0, 2, 1)).slot_breaks() == (1, 1, 1, 1)
    assert t.reorder((0, 2, 1)).breaks() == 4


def test_bad_round_order_is_rejected():
    with pytest.raises(ValueError, match="permutation"):
        circle_template(6).reorder((0, 1, 2, 3, 3))

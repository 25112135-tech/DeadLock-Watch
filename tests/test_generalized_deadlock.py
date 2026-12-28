import pytest

from core.generalized_deadlock import (
    detect_bracha_toueg_pq,
    find_deadlocked_p_of_q,
    find_or_knots,
)


def test_or_cycle_with_escape_is_not_deadlocked() -> None:
    edges = {"P1": ["P2", "P3"], "P2": ["P1"], "P3": []}
    thresholds = {"P1": 1, "P2": 1, "P3": 0}

    res = find_deadlocked_p_of_q(edges, thresholds)
    bt = detect_bracha_toueg_pq(edges, thresholds, "P1")

    assert res.deadlocked == frozenset()
    assert res.or_knots == ()
    assert not bt.is_deadlocked


def test_same_graph_under_and_model_deadlocks() -> None:
    edges = {"P1": ["P2", "P3"], "P2": ["P1"], "P3": []}
    thresholds = {"P1": 2, "P2": 1, "P3": 0}

    res = find_deadlocked_p_of_q(edges, thresholds)
    bt = detect_bracha_toueg_pq(edges, thresholds, "P1")

    assert res.deadlocked == frozenset({"P1", "P2"})
    assert bt.is_deadlocked


def test_or_knot_and_waiting_predecessor() -> None:
    edges = {"P0": ["P1"], "P1": ["P2"], "P2": ["P1"]}
    thresholds = {"P0": 1, "P1": 1, "P2": 1}

    res = find_deadlocked_p_of_q(edges, thresholds)
    bt_p0 = detect_bracha_toueg_pq(edges, thresholds, "P0")

    assert res.deadlocked == frozenset({"P0", "P1", "P2"})
    assert res.or_knots == (frozenset({"P1", "P2"}),)
    assert bt_p0.is_deadlocked


def test_self_loop_is_detected_as_knot() -> None:
    edges = {"P1": ["P1"]}
    thresholds = {"P1": 1}

    assert find_or_knots(edges, thresholds) == (frozenset({"P1"}),)


def test_two_of_three_unblocks_when_two_ready() -> None:
    edges = {"P1": ["P2", "P3", "P4"], "P2": [], "P3": [], "P4": ["P4"]}
    thresholds = {"P1": 2, "P2": 0, "P3": 0, "P4": 1}

    res = find_deadlocked_p_of_q(edges, thresholds)
    bt_p1 = detect_bracha_toueg_pq(edges, thresholds, "P1")
    bt_p4 = detect_bracha_toueg_pq(edges, thresholds, "P4")

    assert res.deadlocked == frozenset({"P4"})
    assert not bt_p1.is_deadlocked
    assert bt_p4.is_deadlocked
    assert bt_p1.messages_sent > 0


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        find_deadlocked_p_of_q({"P1": ["P2"]}, {"P1": 2, "P2": 0})
    with pytest.raises(ValueError):
        detect_bracha_toueg_pq({"P1": []}, {"P1": 0}, "P999")
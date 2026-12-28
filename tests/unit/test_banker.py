from __future__ import annotations

import pytest

from core.banker import Banker


def _classic_banker() -> Banker:
    available = [3, 3, 2]
    max_need = [
        [7, 5, 3],
        [3, 2, 2],
        [9, 0, 2],
        [2, 2, 2],
        [4, 3, 3],
    ]
    allocation = [
        [0, 1, 0],
        [2, 0, 0],
        [3, 0, 2],
        [2, 1, 1],
        [0, 0, 2],
    ]
    return Banker(available, max_need, allocation)


def test_init_validation_errors() -> None:
    with pytest.raises(ValueError, match="Số dòng"):
        Banker([1, 1], [[1, 1], [1, 1]], [[0, 0]])

    with pytest.raises(ValueError, match="Kích thước cột"):
        Banker([1, 1], [[1]], [[0, 0]])

    with pytest.raises(ValueError, match="Kích thước cột"):
        Banker([1, 1], [[1, 1]], [[0]])

    with pytest.raises(ValueError, match="lớn hơn max_need"):
        Banker([1, 1], [[1, 1]], [[2, 0]])


def test_is_safe_true_and_false() -> None:
    b = _classic_banker()
    safe, seq = b.is_safe()
    assert safe is True
    assert len(seq) == 5
    assert set(seq) == {0, 1, 2, 3, 4}

    unsafe_b = Banker([0, 0], [[2, 1], [1, 2]], [[1, 0], [0, 1]])
    safe2, seq2 = unsafe_b.is_safe()
    assert safe2 is False
    assert seq2 == []


def test_is_safe_boundary_need_equals_work() -> None:
    b = Banker([1, 2], [[2, 3]], [[1, 1]])
    safe, seq = b.is_safe()
    assert safe is True
    assert seq == [0]


def test_request_validation_and_rejections() -> None:
    b = _classic_banker()

    with pytest.raises(ValueError):
        b.request(-1, [0, 0, 0])
    with pytest.raises(ValueError):
        b.request(5, [0, 0, 0])
    with pytest.raises(ValueError):
        b.request(0, [0, 0])
    with pytest.raises(ValueError):
        b.request(0, [-1, 0, 0])

    ok, reason, seq = b.request(1, [2, 0, 0])
    assert (ok, reason, seq) == (False, "exceeds_max_need", [])

    ok, reason, seq = b.request(0, [4, 0, 0])
    assert (ok, reason, seq) == (False, "insufficient_available", [])

def test_request_granted_and_unsafe_rollback() -> None:
    b = _classic_banker()

    ok, reason, seq = b.request(1, [1, 0, 2])
    assert ok is True
    assert reason == "granted"
    assert len(seq) == 5
    assert b.available == [2, 3, 0]

    avail_before = list(b.available)
    alloc_before = [list(r) for r in b.allocation]
    need_before = [list(r) for r in b.need]

    ok2, reason2, seq2 = b.request(0, [0, 2, 0])
    assert (ok2, reason2, seq2) == (False, "unsafe_postponed", [])
    assert b.available == avail_before
    assert b.allocation == alloc_before
    assert b.need == need_before
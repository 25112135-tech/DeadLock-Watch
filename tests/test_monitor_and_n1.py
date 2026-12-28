"""Unit test cho monitor/ và bộ kịch bản thực nghiệm N1 (4 ca bế tắc + 1 ca an toàn)."""

from __future__ import annotations

import threading
import time
from typing import Any

from monitor.pg_watcher import PGWaitRow, build_report_from_pg_rows
from monitor.static_analyzer import analyze_source
from monitor.tracked_locks import LockMonitor, TrackedLock, TrackedRWLock


def _wait_for_deadlock(monitor: LockMonitor, timeout: float = 1.0) -> Any:
    deadline = time.monotonic() + timeout
    report = monitor.detect_deadlock()
    while not report.has_deadlock and time.monotonic() < deadline:
        time.sleep(0.01)
        report = monitor.detect_deadlock()
    return report


# ---------- 1. Unit test monitor/static_analyzer.py ----------


def test_static_analyzer_detects_lock_order_inversion() -> None:
    source = """
def task_a(lock_a, lock_b):
    with lock_a:
        with lock_b:
            pass

async def task_b(lock_a, lock_b):
    lock_b.acquire()
    try:
        lock_a.acquire()
        lock_a.release()
    finally:
        lock_b.release()
"""
    res = analyze_source(source)
    assert res.has_risk
    assert len(res.cycles) >= 1
    assert set(res.locks) >= {"lock_a", "lock_b"}


def test_static_analyzer_safe_ordered_code() -> None:
    source = """
class Bank:
    def transfer_1(self):
        with self.lock_1, self.lock_2:
            return 1

    def transfer_2(self):
        self.lock_1.acquire()
        self.lock_2.acquire()
        self.lock_2.release()
        self.lock_1.release()
"""
    res = analyze_source(source)
    assert not res.has_risk
    assert res.cycles == []
    assert len(res.edges) >= 1


# ---------- 2. Unit test monitor/pg_watcher.py ----------


def test_pg_watcher_report_deadlock_and_safe() -> None:
    empty_rep = build_report_from_pg_rows([])
    assert not empty_rep.has_deadlock
    assert empty_rep.cycle is None

    safe_rows = [
        PGWaitRow(101, 102, "rel:accounts", "UPDATE accounts SET bal=1", 0.5),
    ]
    safe_rep = build_report_from_pg_rows(safe_rows)
    assert not safe_rep.has_deadlock

    dl_rows = [
        PGWaitRow(201, 202, "row:A", "UPDATE accounts SET bal=bal-10 WHERE id=1", 12.0),
        PGWaitRow(202, 201, "row:B", "UPDATE accounts SET bal=bal-20 WHERE id=2", 1.5),
    ]
    dl_rep = build_report_from_pg_rows(dl_rows)
    assert dl_rep.has_deadlock
    assert dl_rep.cycle is not None
    assert set(dl_rep.cycle) == {201, 202}
    assert len(dl_rep.victim.victims) == 1
    assert 201 in dl_rep.queries and 202 in dl_rep.queries


# ---------- 3. Unit test monitor/tracked_locks.py ----------


def test_tracked_lock_and_rwlock_basic_api() -> None:
    monitor = LockMonitor(record_events=True)
    lock = TrackedLock("L_basic", monitor)

    with lock:
        assert threading.get_ident() in lock.current_owners("exclusive")
    assert lock.current_owners("exclusive") == set()

    # Kiểm tra non-blocking & timeout khi khóa đang bị luồng khác giữ
    entered = threading.Event()
    release_go = threading.Event()

    def holder() -> None:
        with lock:
            entered.set()
            release_go.wait(timeout=1.0)

    t = threading.Thread(target=holder)
    t.start()
    entered.wait(timeout=1.0)
    try:
        assert not lock.acquire(blocking=False)
        assert not lock.acquire(blocking=True, timeout=0.05)
    finally:
        release_go.set()
        t.join(timeout=1.0)

    # TrackedRWLock: nhiều reader đồng thời, writer độc quyền
    rw = TrackedRWLock("RW_basic", monitor)
    with rw.read_lock(timeout=0.5):
        assert threading.get_ident() in rw.current_owners("write")
        assert rw.current_owners("read") == set()
    with rw.write_lock(timeout=0.5):
        assert threading.get_ident() in rw.current_owners("read")
        assert threading.get_ident() in rw.current_owners("write")


# ---------- 4. Bộ kịch bản thực nghiệm N1 ----------


def test_n1_scenario_1_dining_philosophers_5() -> None:
    """N1-1: 5 triết gia ăn tối cầm đũa trái rồi chờ đũa phải -> chu trình 5 đỉnh."""
    monitor = LockMonitor(record_events=True)
    forks = [TrackedLock(f"fork_{i}", monitor) for i in range(5)]
    barrier = threading.Barrier(5)

    def philosopher(idx: int) -> None:
        monitor.set_thread_cost(threading.get_ident(), float(idx + 1))
        left = forks[idx]
        right = forks[(idx + 1) % 5]
        with left:
            barrier.wait(timeout=1.0)
            if right.acquire(timeout=0.6):
                right.release()

    threads = [threading.Thread(target=philosopher, args=(i,)) for i in range(5)]
    for t in threads:
        t.start()

    report = _wait_for_deadlock(monitor, timeout=0.5)
    for t in threads:
        t.join(timeout=1.5)

    assert report.has_deadlock
    assert report.cycle is not None
    assert len(set(report.cycle)) == 5
    assert len(report.victim.victims) == 1


def test_n1_scenario_2_bidirectional_transfer() -> None:
    """N1-2: Chuyển khoản 2 chiều (A->B và B->A) -> chu trình 2 đỉnh."""
    monitor = LockMonitor(record_events=True)
    acc_a = TrackedLock("acc_A", monitor)
    acc_b = TrackedLock("acc_B", monitor)
    barrier = threading.Barrier(2)

    def transfer(first: TrackedLock, second: TrackedLock, cost: float) -> None:
        monitor.set_thread_cost(threading.get_ident(), cost)
        with first:
            barrier.wait(timeout=1.0)
            if second.acquire(timeout=0.6):
                second.release()

    t1 = threading.Thread(target=transfer, args=(acc_a, acc_b, 10.0))
    t2 = threading.Thread(target=transfer, args=(acc_b, acc_a, 2.0))
    t1.start()
    t2.start()

    report = _wait_for_deadlock(monitor, timeout=0.5)
    t1.join(timeout=1.5)
    t2.join(timeout=1.5)

    assert report.has_deadlock
    assert report.cycle is not None
    assert len(set(report.cycle)) == 2
    assert report.victim.victims == [t2.ident]


def test_n1_scenario_3_cycle_of_3_locks() -> None:
    """N1-3: Chu trình 3 khóa L0 -> L1 -> L2 -> L0."""
    monitor = LockMonitor()
    locks = [TrackedLock(f"L{i}", monitor) for i in range(3)]
    barrier = threading.Barrier(3)

    def worker(i: int) -> None:
        with locks[i]:
            barrier.wait(timeout=1.0)
            if locks[(i + 1) % 3].acquire(timeout=0.6):
                locks[(i + 1) % 3].release()

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(3)]
    for t in threads:
        t.start()

    report = _wait_for_deadlock(monitor, timeout=0.5)
    for t in threads:
        t.join(timeout=1.5)

    assert report.has_deadlock
    assert report.cycle is not None
    assert len(set(report.cycle)) == 3


def test_n1_scenario_4_shared_rwlock_deadlock() -> None:
    """N1-4: Bế tắc trên khóa đọc–ghi chia sẻ (giữ read chéo rồi xin write)."""
    monitor = LockMonitor(record_events=True)
    rw1 = TrackedRWLock("RW1", monitor)
    rw2 = TrackedRWLock("RW2", monitor)
    barrier = threading.Barrier(2)

    def worker(read_first: TrackedRWLock, write_second: TrackedRWLock) -> None:
        assert read_first.acquire_read(timeout=0.5)
        try:
            barrier.wait(timeout=1.0)
            if write_second.acquire_write(timeout=0.6):
                write_second.release_write()
        finally:
            read_first.release_read()

    t1 = threading.Thread(target=worker, args=(rw1, rw2))
    t2 = threading.Thread(target=worker, args=(rw2, rw1))
    t1.start()
    t2.start()

    report = _wait_for_deadlock(monitor, timeout=0.5)
    t1.join(timeout=1.5)
    t2.join(timeout=1.5)

    assert report.has_deadlock
    assert report.cycle is not None
    assert len(set(report.cycle)) == 2


def test_n1_scenario_5_no_deadlock_with_lock_ordering() -> None:
    """N1-5: Chương trình tuân thủ Lock Ordering — 0 bế tắc, 0 báo động giả."""
    monitor = LockMonitor()
    locks = [TrackedLock(f"ordered_{i}", monitor) for i in range(4)]
    false_positives = 0

    def worker() -> None:
        nonlocal false_positives
        for _ in range(15):
            with locks[0], locks[1], locks[2]:
                if monitor.detect_deadlock().has_deadlock:
                    false_positives += 1

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=3.0)

    assert false_positives == 0
    assert not monitor.detect_deadlock().has_deadlock
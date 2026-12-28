from __future__ import annotations

import threading
import time

from monitor.tracked_locks import (
    DeadlockReport,
    LockMonitor,
    TrackedLock,
    TrackedRWLock,
)


def _poll_deadlock(monitor: LockMonitor, timeout: float = 1.5) -> DeadlockReport | None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        rep = monitor.detect_deadlock()
        if rep.has_deadlock:
            return rep
        time.sleep(0.005)
    return None


def test_dining_philosophers_deadlock() -> None:
    m = LockMonitor(record_events=True)
    n = 5
    forks = [TrackedLock(f"fork_{i}", m) for i in range(n)]
    barrier = threading.Barrier(n)
    tids: list[int] = []
    tids_lock = threading.Lock()

    def philosopher(idx: int) -> None:
        with tids_lock:
            tids.append(threading.get_ident())
        left = forks[idx]
        right = forks[(idx + 1) % n]
        with left:
            barrier.wait(timeout=1.5)
            if right.acquire(blocking=True, timeout=0.6):
                right.release()

    threads = [threading.Thread(target=philosopher, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()

    rep = _poll_deadlock(m, timeout=1.5)
    for t in threads:
        t.join(timeout=2.0)

    assert rep is not None
    assert rep.has_deadlock is True
    assert rep.cycle is not None
    assert len(rep.cycle) == n
    assert set(rep.cycle) == set(tids)
    assert len(rep.victim.victims) == 1


def test_dining_philosophers_ordered_no_deadlock() -> None:
    m = LockMonitor()
    n = 5
    forks = [TrackedLock(f"fork_{i}", m) for i in range(n)]
    done = threading.Event()
    false_positives = 0

    def watcher() -> None:
        nonlocal false_positives
        while not done.is_set():
            if m.detect_deadlock().has_deadlock:
                false_positives += 1
            time.sleep(0.002)

    def philosopher(idx: int) -> None:
        a, b = sorted((idx, (idx + 1) % n))
        first, second = forks[a], forks[b]
        for _ in range(15):
            with first, second:
                time.sleep(0.001)

    tw = threading.Thread(target=watcher)
    threads = [threading.Thread(target=philosopher, args=(i,)) for i in range(n)]
    tw.start()
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=5.0)
    done.set()
    tw.join(timeout=2.0)

    assert false_positives == 0


def test_bidirectional_transfer_deadlock() -> None:
    m = LockMonitor()
    acc_a = TrackedLock("acc_A", m)
    acc_b = TrackedLock("acc_B", m)
    barrier = threading.Barrier(2)
    tids: list[int] = []
    tids_lock = threading.Lock()

    def transfer(first: TrackedLock, second: TrackedLock) -> None:
        with tids_lock:
            tids.append(threading.get_ident())
        with first:
            barrier.wait(timeout=1.5)
            if second.acquire(blocking=True, timeout=0.6):
                second.release()

    t1 = threading.Thread(target=transfer, args=(acc_a, acc_b))
    t2 = threading.Thread(target=transfer, args=(acc_b, acc_a))
    t1.start()
    t2.start()

    rep = _poll_deadlock(m, timeout=1.5)
    t1.join(timeout=2.0)
    t2.join(timeout=2.0)

    assert rep is not None
    assert rep.has_deadlock is True
    assert set(rep.cycle or []) == set(tids)
    assert all(tid in rep.stack_traces for tid in tids)


def test_four_lock_cycle_deadlock() -> None:
    m = LockMonitor()
    n = 4
    locks = [TrackedLock(f"L{i}", m) for i in range(n)]
    barrier = threading.Barrier(n)
    tids: list[int] = []
    tids_lock = threading.Lock()

    def worker(idx: int) -> None:
        with tids_lock:
            tids.append(threading.get_ident())
        with locks[idx]:
            barrier.wait(timeout=1.5)
            if locks[(idx + 1) % n].acquire(blocking=True, timeout=0.6):
                locks[(idx + 1) % n].release()

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()

    rep = _poll_deadlock(m, timeout=1.5)
    for t in threads:
        t.join(timeout=2.0)

    assert rep is not None
    assert rep.has_deadlock is True
    assert len(rep.cycle or []) == n
    assert set(rep.cycle or []) == set(tids)


def test_shared_rwlock_deadlock() -> None:
    m = LockMonitor()
    rw = TrackedRWLock("R1", m)
    l2 = TrackedLock("R2", m)
    t1_ready = threading.Event()
    t2_ready = threading.Event()
    t3_ready = threading.Event()
    stop_t2 = threading.Event()
    tids: dict[str, int] = {}

    def reader_deadlocked() -> None:
        tids["t1"] = threading.get_ident()
        with rw.read_lock():
            t1_ready.set()
            t3_ready.wait(timeout=1.5)
            if l2.acquire(blocking=True, timeout=0.6):
                l2.release()

    def reader_passive() -> None:
        tids["t2"] = threading.get_ident()
        with rw.read_lock():
            t2_ready.set()
            stop_t2.wait(timeout=1.5)

    def writer_deadlocked() -> None:
        tids["t3"] = threading.get_ident()
        with l2:
            t3_ready.set()
            t1_ready.wait(timeout=1.5)
            t2_ready.wait(timeout=1.5)
            if rw.acquire_write(timeout=0.6):
                rw.release_write()

    t1 = threading.Thread(target=reader_deadlocked)
    t2 = threading.Thread(target=reader_passive)
    t3 = threading.Thread(target=writer_deadlocked)
    t1.start()
    t2.start()
    t3.start()

    rep = _poll_deadlock(m, timeout=1.5)
    stop_t2.set()
    t1.join(timeout=2.0)
    t2.join(timeout=2.0)
    t3.join(timeout=2.0)

    assert rep is not None
    assert rep.has_deadlock is True
    assert set(rep.cycle or []) == {tids["t1"], tids["t3"]}
    assert rep.victim.mode == "shared_bnb_exact"
    assert len(rep.victim.victims) == 1
    assert set(rep.victim.victims).issubset({tids["t1"], tids["t3"]})


def test_wait_chain_no_deadlock() -> None:
    m = LockMonitor()
    locks = [TrackedLock(f"C{i}", m) for i in range(5)]
    ready = [threading.Event() for _ in range(5)]
    release_all = threading.Event()

    def tail() -> None:
        with locks[4]:
            ready[4].set()
            release_all.wait(timeout=1.5)

    def middle(idx: int) -> None:
        with locks[idx]:
            ready[idx].set()
            if locks[idx + 1].acquire(blocking=True, timeout=1.5):
                locks[idx + 1].release()

    t_tail = threading.Thread(target=tail)
    t_tail.start()
    assert ready[4].wait(timeout=1.0)

    threads = [t_tail]
    for idx in (3, 2, 1, 0):
        t = threading.Thread(target=middle, args=(idx,))
        t.start()
        assert ready[idx].wait(timeout=1.0)
        threads.append(t)

    max_edges = 0
    false_positives = 0
    deadline = time.monotonic() + 1.0
    while time.monotonic() < deadline:
        rep = m.detect_deadlock()
        if rep.has_deadlock:
            false_positives += 1
        max_edges = max(max_edges, len(rep.edges))
        if max_edges == 4:
            break
        time.sleep(0.005)

    release_all.set()
    for t in threads:
        t.join(timeout=2.0)

    assert max_edges == 4
    assert false_positives == 0
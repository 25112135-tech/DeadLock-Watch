from __future__ import annotations

import threading
import time

import pytest

from monitor.tracked_locks import LockMonitor, TrackedLock, TrackedRWLock


def _wait_for_waiters(monitor: LockMonitor, expected: int, timeout: float = 1.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        report = monitor.detect_deadlock()
        if len(report.nodes) >= expected:
            return
        time.sleep(0.01)


def test_monitor_events_and_empty_detection() -> None:
    m_off = LockMonitor(record_events=False)
    m_off.emit("REQ", 1, "L1")
    assert m_off.events.empty()

    m_on = LockMonitor(record_events=True)
    m_on.emit("REQ", 1, "L1")
    ev = m_on.events.get_nowait()
    assert ev.kind == "REQ"
    assert ev.tid == 1
    assert ev.lock_name == "L1"

    report = m_on.detect_deadlock()
    assert report.has_deadlock is False
    assert report.nodes == []
    assert report.edges == []


def test_monitor_waiting_on_unowned_lock() -> None:
    m = LockMonitor()
    lock = TrackedLock("idle", m)
    assert lock.current_owners("exclusive") == set()

    m.register_wait(999, lock, "exclusive", "trace")
    report = m.detect_deadlock()
    assert report.has_deadlock is False
    assert report.nodes == [999]
    assert report.edges == []

    m.clear_wait(999)
    m.clear_wait(999)
    assert m.detect_deadlock().nodes == []


def test_tracked_lock_acquire_modes_and_deadlock_detection() -> None:
    m = LockMonitor(record_events=True)
    la = TrackedLock("A", m)
    lb = TrackedLock("B", m)

    with la:
        assert la.current_owners("exclusive") == {threading.get_ident()}
        assert la.acquire(blocking=False) is False

        results: list[bool] = []

        def waiter() -> None:
            got = la.acquire(blocking=True, timeout=1.0)
            results.append(got)
            if got:
                la.release()

        t = threading.Thread(target=waiter)
        t.start()
        _wait_for_waiters(m, 1)

    t.join(timeout=2.0)
    assert results == [True]

    barrier = threading.Barrier(2)
    tids: dict[str, int] = {}

    def worker_ab() -> None:
        tid = threading.get_ident()
        tids["ab"] = tid
        m.set_thread_cost(tid, 1.0)
        with la:
            barrier.wait(timeout=1.0)
            if lb.acquire(blocking=True, timeout=0.6):
                lb.release()

    def worker_ba() -> None:
        tid = threading.get_ident()
        tids["ba"] = tid
        m.set_thread_cost(tid, 10.0)
        with lb:
            barrier.wait(timeout=1.0)
            if la.acquire(blocking=True, timeout=0.6):
                la.release()

    t1 = threading.Thread(target=worker_ab)
    t2 = threading.Thread(target=worker_ba)
    t1.start()
    t2.start()

    found_report = None
    deadline = time.monotonic() + 1.0
    while time.monotonic() < deadline:
        rep = m.detect_deadlock()
        if rep.has_deadlock:
            found_report = rep
            break
        time.sleep(0.01)

    t1.join(timeout=2.0)
    t2.join(timeout=2.0)

    assert found_report is not None
    assert found_report.has_deadlock is True
    assert set(found_report.cycle or []) == {tids["ab"], tids["ba"]}
    assert found_report.victim.victims == [tids["ab"]]


def test_tracked_rwlock_multiple_readers_and_write_wait() -> None:
    m = LockMonitor(record_events=True)
    rw = TrackedRWLock("RW", m)

    assert rw.current_owners("read") == set()
    assert rw.current_owners("write") == set()

    r1_ready = threading.Event()
    r2_ready = threading.Event()
    r1_done = threading.Event()
    r2_done = threading.Event()
    reader_tids: list[int] = []

    def reader(ready: threading.Event, done: threading.Event) -> None:
        with rw.read_lock():
            reader_tids.append(threading.get_ident())
            ready.set()
            done.wait(timeout=2.0)

    t1 = threading.Thread(target=reader, args=(r1_ready, r1_done))
    t2 = threading.Thread(target=reader, args=(r2_ready, r2_done))
    t1.start()
    t2.start()
    assert r1_ready.wait(timeout=1.0)
    assert r2_ready.wait(timeout=1.0)

    assert rw.current_owners("read") == set()
    assert rw.current_owners("write") == set(reader_tids)

    writer_results: list[bool] = []

    def writer() -> None:
        got = rw.acquire_write(timeout=1.5)
        writer_results.append(got)
        if got:
            rw.release_write()

    tw = threading.Thread(target=writer)
    tw.start()
    _wait_for_waiters(m, 1)

    r1_done.set()
    t1.join(timeout=2.0)
    r2_done.set()
    t2.join(timeout=2.0)
    tw.join(timeout=2.0)

    assert writer_results == [True]


def test_tracked_rwlock_writer_blocking_readers_and_timeouts() -> None:
    m = LockMonitor()
    rw = TrackedRWLock("RW2", m)

    assert rw.acquire_write() is True
    writer_tid = threading.get_ident()
    assert rw.current_owners("read") == {writer_tid}
    assert rw.acquire_read(timeout=0.0) is False
    assert rw.acquire_write(timeout=0.0) is False

    with pytest.raises(TimeoutError), rw.read_lock(timeout=0.05):
        pass

    def wrong_releaser() -> None:
        rw.release_write()

    tr = threading.Thread(target=wrong_releaser)
    tr.start()
    tr.join(timeout=1.0)
    assert rw.current_owners("read") == {writer_tid}

    read_results: list[bool] = []

    def waiting_reader() -> None:
        got = rw.acquire_read(timeout=1.5)
        read_results.append(got)
        if got:
            rw.release_read()

    t_reader = threading.Thread(target=waiting_reader)
    t_reader.start()
    _wait_for_waiters(m, 1)

    rw.release_write()
    t_reader.join(timeout=2.0)
    assert read_results == [True]

    with rw.read_lock(), pytest.raises(TimeoutError), rw.write_lock(timeout=0.05):
        pass

    with rw.write_lock():
        assert rw.current_owners("write") == {writer_tid}
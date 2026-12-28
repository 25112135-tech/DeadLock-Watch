import threading
import time

from monitor.pg_watcher import PGWaitRow, build_report_from_pg_rows
from monitor.static_analyzer import analyze_source
from monitor.tracked_locks import LockMonitor, TrackedLock, TrackedRWLock


def test_tracked_lock_deadlock_and_victim() -> None:
    mon = LockMonitor(record_events=True)
    l1 = TrackedLock("Account_A", mon)
    l2 = TrackedLock("Account_B", mon)
    barrier = threading.Barrier(2)

    def worker(first: TrackedLock, second: TrackedLock, cost: float) -> None:
        mon.set_thread_cost(threading.get_ident(), cost)
        assert first.acquire()
        try:
            barrier.wait()
            second.acquire(timeout=0.4)
        finally:
            first.release()

    t1 = threading.Thread(target=worker, args=(l1, l2, 10.0))
    t2 = threading.Thread(target=worker, args=(l2, l1, 2.0))
    t1.start()
    t2.start()

    time.sleep(0.15)
    report = mon.detect_deadlock()
    t1.join()
    t2.join()

    assert report.has_deadlock is True
    assert report.cycle is not None and len(report.cycle) == 2
    assert report.victim.total_cost == 2.0
    assert len(report.stack_traces) == 2


def test_tracked_rwlock_deadlock() -> None:
    mon = LockMonitor()
    rw = TrackedRWLock("SharedTable", mon)
    barrier = threading.Barrier(2)

    def upgrade_worker() -> None:
        assert rw.acquire_read()
        try:
            barrier.wait()
            rw.acquire_write(timeout=0.4)
        finally:
            rw.release_read()

    t1 = threading.Thread(target=upgrade_worker)
    t2 = threading.Thread(target=upgrade_worker)
    t1.start()
    t2.start()

    time.sleep(0.15)
    report = mon.detect_deadlock()
    t1.join()
    t2.join()

    assert report.has_deadlock is True


def test_static_analyzer() -> None:
    bad_code = """
def transfer_ab(a, b):
    with a:
        with b:
            pass

def transfer_ba(a, b):
    with b:
        with a:
            pass
"""
    res_bad = analyze_source(bad_code)
    assert res_bad.has_risk is True
    assert len(res_bad.cycles) == 1

    good_code = """
def f1(a, b):
    with a:
        with b:
            pass

def f2(a, b):
    with a:
        with b:
            pass
"""
    res_good = analyze_source(good_code)
    assert res_good.has_risk is False


def test_pg_watcher_offline() -> None:
    rows = [
        PGWaitRow(101, 102, "accounts", "UPDATE accounts SET bal=0 WHERE id=2", 5.0),
        PGWaitRow(102, 101, "accounts", "UPDATE accounts SET bal=0 WHERE id=1", 1.2),
    ]
    rep = build_report_from_pg_rows(rows)
    assert rep.has_deadlock is True
    assert rep.victim.victims == [102]  
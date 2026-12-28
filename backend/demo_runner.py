from __future__ import annotations
import threading
from monitor.tracked_locks import DeadlockReport, LockMonitor, TrackedLock, TrackedRWLock


class LiveDemoManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.monitor = LockMonitor(record_events=True)
        self.active_scenario: str = "idle"
        self._threads: list[threading.Thread] = []

    def reset(self) -> None:
        with self._lock:
            self.monitor = LockMonitor(record_events=True)
            self.active_scenario = "idle"
            self._threads = []

    def get_report(self) -> DeadlockReport:
        with self._lock:
            mon = self.monitor
        return mon.detect_deadlock()

    def start_scenario(self, name: str, duration: float = 8.0) -> str:
        valid = {
            "two_way_transfer",
            "three_lock_cycle",
            "dining_philosophers",
            "rwlock_upgrade",
            "safe_ordered",
        }
        if name not in valid:
            raise ValueError(f"Kịch bản không hợp lệ. Chọn một trong: {sorted(valid)}")

        self.reset()
        with self._lock:
            mon = self.monitor
            self.active_scenario = name

        threads: list[threading.Thread] = []

        if name == "two_way_transfer":
            a, b = TrackedLock("Account_A", mon), TrackedLock("Account_B", mon)
            bar = threading.Barrier(2)

            def transfer(first: TrackedLock, second: TrackedLock, cost: float) -> None:
                mon.set_thread_cost(threading.get_ident(), cost)
                if first.acquire():
                    try:
                        bar.wait(timeout=2.0)
                        if second.acquire(timeout=duration):
                            second.release()
                    except threading.BrokenBarrierError:
                        pass
                    finally:
                        first.release()

            threads = [
                threading.Thread(target=transfer, args=(a, b, 10.0), daemon=True),
                threading.Thread(target=transfer, args=(b, a, 2.5), daemon=True),
            ]

        elif name == "three_lock_cycle":
            locks = [TrackedLock(f"Lock_{i}", mon) for i in range(3)]
            bar = threading.Barrier(3)

            def ring_worker(idx: int) -> None:
                mon.set_thread_cost(threading.get_ident(), float((idx + 1) * 3))
                first, second = locks[idx], locks[(idx + 1) % 3]
                if first.acquire():
                    try:
                        bar.wait(timeout=2.0)
                        if second.acquire(timeout=duration):
                            second.release()
                    except threading.BrokenBarrierError:
                        pass
                    finally:
                        first.release()

            threads = [threading.Thread(target=ring_worker, args=(i,), daemon=True) for i in range(3)]

        elif name == "dining_philosophers":
            n = 5
            forks = [TrackedLock(f"Fork_{i}", mon) for i in range(n)]
            bar = threading.Barrier(n)

            def philosopher(idx: int) -> None:
                mon.set_thread_cost(threading.get_ident(), float(idx + 1))
                left, right = forks[idx], forks[(idx + 1) % n]
                if left.acquire():
                    try:
                        bar.wait(timeout=2.0)
                        if right.acquire(timeout=duration):
                            right.release()
                    except threading.BrokenBarrierError:
                        pass
                    finally:
                        left.release()

            threads = [threading.Thread(target=philosopher, args=(i,), daemon=True) for i in range(n)]

        elif name == "rwlock_upgrade":
            rw = TrackedRWLock("SharedTable", mon)
            bar = threading.Barrier(2)

            def upgrader(cost: float) -> None:
                mon.set_thread_cost(threading.get_ident(), cost)
                if rw.acquire_read():
                    try:
                        bar.wait(timeout=2.0)
                        if rw.acquire_write(timeout=duration):
                            rw.release_write()
                    except threading.BrokenBarrierError:
                        pass
                    finally:
                        rw.release_read()

            threads = [
                threading.Thread(target=upgrader, args=(7.0,), daemon=True),
                threading.Thread(target=upgrader, args=(3.0,), daemon=True),
            ]

        elif name == "safe_ordered":
            a, b = TrackedLock("Lock_1", mon), TrackedLock("Lock_2", mon)

            def ordered_worker() -> None:
                for _ in range(5):
                    with a:
                        with b:
                            pass

            threads = [threading.Thread(target=ordered_worker, daemon=True) for _ in range(4)]

        for t in threads:
            t.start()
        with self._lock:
            self._threads = threads
        return name
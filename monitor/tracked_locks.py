from __future__ import annotations

import queue
import threading
import time
import traceback
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Protocol, Self

from core.graph import DirectedGraph
from core.victim import VictimResult, select_victims


@dataclass(frozen=True)
class LockEvent:
    timestamp: float
    kind: str  
    tid: int
    lock_name: str


class LockLike(Protocol):
    name: str
    def current_owners(self, wait_mode: str) -> set[int]: ...


@dataclass
class WaitEntry:
    tid: int
    lock: LockLike
    wait_mode: str  
    stack_trace: str
    since: float


@dataclass
class DeadlockReport:
    has_deadlock: bool
    nodes: list[int]
    edges: list[tuple[int, int, str]]  
    cycle: list[int] | None
    sccs: list[list[int]]
    victim: VictimResult
    stack_traces: dict[int, str] = field(default_factory=dict)


class LockMonitor:
    """Theo dõi toàn bộ khóa đang bị chờ và dựng đồ thị chờ theo thời gian thực."""

    def __init__(self, record_events: bool = False) -> None:
        self._lock = threading.Lock()
        self._waiting: dict[int, WaitEntry] = {}
        self._thread_costs: dict[int, float] = {}
        self.record_events = record_events
        self.events: queue.SimpleQueue[LockEvent] = queue.SimpleQueue()

    def set_thread_cost(self, tid: int, cost: float) -> None:
        with self._lock:
            self._thread_costs[tid] = cost

    def emit(self, kind: str, tid: int, lock_name: str) -> None:
        if self.record_events:
            self.events.put(LockEvent(time.monotonic(), kind, tid, lock_name))

    def register_wait(
        self, tid: int, lock: LockLike, wait_mode: str, stack_trace: str
    ) -> None:
        with self._lock:
            self._waiting[tid] = WaitEntry(
                tid=tid,
                lock=lock,
                wait_mode=wait_mode,
                stack_trace=stack_trace,
                since=time.monotonic(),
            )

    def clear_wait(self, tid: int) -> None:
        with self._lock:
            self._waiting.pop(tid, None)

    def detect_deadlock(self) -> DeadlockReport:
        """Dựng đồ thị chờ tức thời và chạy lõi core để phát hiện bế tắc + nạn nhân."""
        with self._lock:
            waiting_snapshot = list(self._waiting.values())
            costs = dict(self._thread_costs)

        g = DirectedGraph()
        edges: list[tuple[int, int, str]] = []
        traces: dict[int, str] = {}

        for entry in waiting_snapshot:
            g.add_node(entry.tid)
            traces[entry.tid] = entry.stack_trace
            for owner_tid in entry.lock.current_owners(entry.wait_mode):
                g.add_edge(entry.tid, owner_tid)
                edges.append((entry.tid, owner_tid, entry.lock.name))

        cycle = g.find_cycle_dfs()
        sccs = g.non_trivial_sccs()
        victim = select_victims(g, costs=costs)
        return DeadlockReport(
            has_deadlock=bool(sccs),
            nodes=g.nodes,
            edges=edges,
            cycle=cycle,
            sccs=sccs,
            victim=victim,
            stack_traces=traces,
        )


_get_ident = threading.get_ident


class TrackedLock:
    """Lớp bọc khóa độc quyền (threading.Lock) có giám sát bế tắc."""

    __slots__ = ("_monitor", "_owner", "_raw", "_raw_acquire", "_raw_release", "name")

    def __init__(self, name: str, monitor: LockMonitor) -> None:
        self.name = name
        self._monitor = monitor
        self._raw = threading.Lock()
        self._raw_acquire = self._raw.acquire
        self._raw_release = self._raw.release
        self._owner: int | None = None

    def current_owners(self, _wait_mode: str) -> set[int]:
        owner = self._owner
        return {owner} if owner is not None else set()

    def acquire(self, blocking: bool = True, timeout: float = -1.0) -> bool:
        monitor = self._monitor
        record = monitor.record_events
        tid = _get_ident()
        if record:
            monitor.emit("REQ", tid, self.name)
        if self._raw_acquire(False):
            self._owner = tid
            if record:
                monitor.emit("ACQ", tid, self.name)
            return True

        if not blocking:
            return False

        stack = "".join(traceback.format_stack()[:-1])
        monitor.register_wait(tid, self, "exclusive", stack)
        try:
            acquired = self._raw_acquire(blocking=True, timeout=timeout)
        finally:
            monitor.clear_wait(tid)

        if acquired:
            self._owner = tid
            if record:
                monitor.emit("ACQ", tid, self.name)
        return acquired

    def release(self) -> None:
        self._owner = None
        self._raw_release()
        if self._monitor.record_events:
            self._monitor.emit("REL", _get_ident(), self.name)

    def __enter__(self) -> Self:
        if not self._monitor.record_events and self._raw_acquire(False):
            self._owner = _get_ident()
            return self
        self.acquire()
        return self

    def __exit__(self, _exc_type: object, _exc: object, _tb: object) -> None:
        self._owner = None
        self._raw_release()
        if self._monitor.record_events:
            self._monitor.emit("REL", _get_ident(), self.name)


class TrackedRWLock:
    """Khóa chia sẻ đọc-ghi (nhiều luồng đọc / 1 luồng ghi) cho kịch bản N1 & T6."""

    def __init__(self, name: str, monitor: LockMonitor) -> None:
        self.name = name
        self._monitor = monitor
        self._cond = threading.Condition(threading.Lock())
        self._readers: set[int] = set()
        self._writer: int | None = None

    def current_owners(self, wait_mode: str) -> set[int]:
        owners: set[int] = set()
        if self._writer is not None:
            owners.add(self._writer)
        if wait_mode == "write":
            owners.update(self._readers)
        return owners

    def acquire_read(self, timeout: float | None = None) -> bool:
        tid = threading.get_ident()
        self._monitor.emit("REQ", tid, f"{self.name}:R")
        deadline = None if timeout is None else time.monotonic() + timeout

        with self._cond:
            if self._writer is None:
                self._readers.add(tid)
                self._monitor.emit("ACQ", tid, f"{self.name}:R")
                return True

            stack = "".join(traceback.format_stack()[:-1])
            self._monitor.register_wait(tid, self, "read", stack)
            try:
                while self._writer is not None:
                    rem = None if deadline is None else deadline - time.monotonic()
                    if rem is not None and rem <= 0:
                        return False
                    self._cond.wait(timeout=rem)
                self._readers.add(tid)
                self._monitor.emit("ACQ", tid, f"{self.name}:R")
                return True
            finally:
                self._monitor.clear_wait(tid)

    def release_read(self) -> None:
        tid = threading.get_ident()
        with self._cond:
            self._readers.discard(tid)
            if not self._readers:
                self._cond.notify_all()
        self._monitor.emit("REL", tid, f"{self.name}:R")

    def acquire_write(self, timeout: float | None = None) -> bool:
        tid = threading.get_ident()
        self._monitor.emit("REQ", tid, f"{self.name}:W")
        deadline = None if timeout is None else time.monotonic() + timeout

        with self._cond:
            if self._writer is None and not self._readers:
                self._writer = tid
                self._monitor.emit("ACQ", tid, f"{self.name}:W")
                return True

            stack = "".join(traceback.format_stack()[:-1])
            self._monitor.register_wait(tid, self, "write", stack)
            try:
                while self._writer is not None or self._readers:
                    rem = None if deadline is None else deadline - time.monotonic()
                    if rem is not None and rem <= 0:
                        return False
                    self._cond.wait(timeout=rem)
                self._writer = tid
                self._monitor.emit("ACQ", tid, f"{self.name}:W")
                return True
            finally:
                self._monitor.clear_wait(tid)

    def release_write(self) -> None:
        tid = threading.get_ident()
        with self._cond:
            if self._writer == tid:
                self._writer = None
                self._cond.notify_all()
        self._monitor.emit("REL", tid, f"{self.name}:W")

    @contextmanager
    def read_lock(self, timeout: float | None = None) -> Generator[None, None, None]:
        if not self.acquire_read(timeout=timeout):
            raise TimeoutError(f"Hết thời gian chờ khóa đọc {self.name}")
        try:
            yield
        finally:
            self.release_read()

    @contextmanager
    def write_lock(self, timeout: float | None = None) -> Generator[None, None, None]:
        if not self.acquire_write(timeout=timeout):
            raise TimeoutError(f"Hết thời gian chờ khóa ghi {self.name}")
        try:
            yield
        finally:
            self.release_write()
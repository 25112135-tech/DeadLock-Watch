from __future__ import annotations

import queue
import sys
import threading
import time
import traceback
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from types import FrameType
from typing import Protocol, Self

from core.graph import DirectedGraph
from core.victim import VictimResult, select_victims

_get_ident = threading.get_ident
_monotonic = time.monotonic


@dataclass(frozen=True)
class LockEvent:
    timestamp: float
    kind: str
    tid: int
    lock_name: str


class LockLike(Protocol):
    name: str

    def current_owners(self, wait_mode: str) -> set[int]: ...


@dataclass(slots=True)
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
            self.events.put(LockEvent(_monotonic(), kind, tid, lock_name))

    def register_wait(
        self, tid: int, lock: LockLike, wait_mode: str, stack_trace: str
    ) -> None:
        entry = WaitEntry(
            tid=tid,
            lock=lock,
            wait_mode=wait_mode,
            stack_trace=stack_trace,
            since=_monotonic(),
        )
        with self._lock:
            self._waiting[tid] = entry

    def clear_wait(self, tid: int) -> None:
        with self._lock:
            self._waiting.pop(tid, None)

    def detect_deadlock(self) -> DeadlockReport:
        with self._lock:
            waiting_snapshot = list(self._waiting.values())
            costs = dict(self._thread_costs)

        g = DirectedGraph()
        edges: list[tuple[int, int, str]] = []
        traces: dict[int, str] = {}
        frames: dict[int, FrameType] | None = None

        for entry in waiting_snapshot:
            g.add_node(entry.tid)
            if entry.stack_trace:
                traces[entry.tid] = entry.stack_trace
            else:
                if frames is None:
                    frames = sys._current_frames()
                frame = frames.get(entry.tid)
                traces[entry.tid] = (
                    "".join(traceback.format_stack(frame))
                    if frame is not None
                    else ""
                )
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


class TrackedLock:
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

    def _acquire_slow(self, tid: int, timeout: float) -> bool:
        mon = self._monitor
        mon.register_wait(tid, self, "exclusive", "")
        try:
            acquired = (
                self._raw_acquire()
                if timeout < 0
                else self._raw_acquire(True, timeout)
            )
        finally:
            mon.clear_wait(tid)

        if acquired:
            self._owner = tid
            if mon.record_events:
                mon.emit("ACQ", tid, self.name)
        return acquired

    def acquire(self, blocking: bool = True, timeout: float = -1.0) -> bool:
        tid = _get_ident()
        mon = self._monitor
        if mon.record_events:
            mon.emit("REQ", tid, self.name)
        if self._raw_acquire(False):
            self._owner = tid
            if mon.record_events:
                mon.emit("ACQ", tid, self.name)
            return True

        if not blocking:
            return False
        return self._acquire_slow(tid, timeout)

    def release(self) -> None:
        self._owner = None
        self._raw_release()
        mon = self._monitor
        if mon.record_events:
            mon.emit("REL", _get_ident(), self.name)

    def __enter__(self) -> Self:
        tid = _get_ident()
        mon = self._monitor
        if mon.record_events:
            mon.emit("REQ", tid, self.name)
        if self._raw_acquire(False):
            self._owner = tid
            if mon.record_events:
                mon.emit("ACQ", tid, self.name)
            return self
        self._acquire_slow(tid, -1.0)
        return self

    def __exit__(self, _exc_type: object, _exc: object, _tb: object) -> None:
        self._owner = None
        self._raw_release()
        mon = self._monitor
        if mon.record_events:
            mon.emit("REL", _get_ident(), self.name)


class TrackedRWLock:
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
        tid = _get_ident()
        mon = self._monitor
        if mon.record_events:
            mon.emit("REQ", tid, f"{self.name}:R")
        deadline = None if timeout is None else _monotonic() + timeout

        with self._cond:
            if self._writer is None:
                self._readers.add(tid)
                if mon.record_events:
                    mon.emit("ACQ", tid, f"{self.name}:R")
                return True

            mon.register_wait(tid, self, "read", "")
            try:
                while self._writer is not None:
                    rem = None if deadline is None else deadline - _monotonic()
                    if rem is not None and rem <= 0:
                        return False
                    self._cond.wait(timeout=rem)
                self._readers.add(tid)
                if mon.record_events:
                    mon.emit("ACQ", tid, f"{self.name}:R")
                return True
            finally:
                mon.clear_wait(tid)

    def release_read(self) -> None:
        with self._cond:
            self._readers.discard(_get_ident())
            if not self._readers:
                self._cond.notify_all()
        mon = self._monitor
        if mon.record_events:
            mon.emit("REL", _get_ident(), f"{self.name}:R")

    def acquire_write(self, timeout: float | None = None) -> bool:
        tid = _get_ident()
        mon = self._monitor
        if mon.record_events:
            mon.emit("REQ", tid, f"{self.name}:W")
        deadline = None if timeout is None else _monotonic() + timeout

        with self._cond:
            if self._writer is None and not self._readers:
                self._writer = tid
                if mon.record_events:
                    mon.emit("ACQ", tid, f"{self.name}:W")
                return True

            mon.register_wait(tid, self, "write", "")
            try:
                while self._writer is not None or self._readers:
                    rem = None if deadline is None else deadline - _monotonic()
                    if rem is not None and rem <= 0:
                        return False
                    self._cond.wait(timeout=rem)
                self._writer = tid
                if mon.record_events:
                    mon.emit("ACQ", tid, f"{self.name}:W")
                return True
            finally:
                mon.clear_wait(tid)

    def release_write(self) -> None:
        tid = _get_ident()
        with self._cond:
            if self._writer == tid:
                self._writer = None
                self._cond.notify_all()
        mon = self._monitor
        if mon.record_events:
            mon.emit("REL", tid, f"{self.name}:W")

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
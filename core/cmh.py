from __future__ import annotations

import asyncio
from dataclasses import dataclass


@dataclass(frozen=True)
class Probe:
    initiator: int
    sender: int
    receiver: int


@dataclass
class CMHResult:
    deadlock_detected: bool
    initiator: int
    probes_log: list[Probe]


async def run_cmh_and(
    wait_for: dict[int, list[int]],
    site_of: dict[int, int],
    initiator: int,
) -> CMHResult:
    """
    Chạy giao thức Chandy-Misra-Haas (mô hình AND) khởi phát từ `initiator`.
    wait_for[p] = danh sách các tiến trình mà p đang chờ.
    site_of[p]  = mã máy (nút mạng) chứa tiến trình p.
    """
    sites = set(site_of.values())
    queues: dict[int, asyncio.Queue[Probe]] = {s: asyncio.Queue() for s in sites}
    dependent: dict[int, set[int]] = {p: set() for p in site_of}
    probes_log: list[Probe] = []

    deadlock_found = False
    in_flight = 0
    done_event = asyncio.Event()

    def send(probe: Probe) -> None:
        nonlocal in_flight
        in_flight += 1
        probes_log.append(probe)
        queues[site_of[probe.receiver]].put_nowait(probe)

    async def site_worker(site_id: int) -> None:
        nonlocal deadlock_found, in_flight
        q = queues[site_id]
        while True:
            probe = await q.get()
            try:
                i, k = probe.initiator, probe.receiver
                targets = wait_for.get(k, [])
                if targets: 
                    if k == i:
                        deadlock_found = True
                    elif i not in dependent[k]:
                        dependent[k].add(i)
                        for m in targets:
                            send(Probe(initiator=i, sender=k, receiver=m))
            finally:
                in_flight -= 1
                q.task_done()
                if in_flight == 0:
                    done_event.set()

    initial_targets = wait_for.get(initiator, [])
    if not initial_targets:
        return CMHResult(False, initiator, [])

    workers = [asyncio.create_task(site_worker(s)) for s in sites]
    for target in initial_targets:
        send(Probe(initiator=initiator, sender=initiator, receiver=target))

    await done_event.wait()
    for w in workers:
        w.cancel()
    await asyncio.gather(*workers, return_exceptions=True)

    return CMHResult(deadlock_found, initiator, probes_log)
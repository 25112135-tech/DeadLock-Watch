from __future__ import annotations

import asyncio

from core.cmh import Probe, run_cmh_and


def test_cmh_no_initial_targets() -> None:
    res = asyncio.run(run_cmh_and(wait_for={0: []}, site_of={0: 1}, initiator=0))
    assert res.deadlock_detected is False
    assert res.initiator == 0
    assert res.probes_log == []


def test_cmh_detects_distributed_cycle() -> None:
    wait_for = {0: [1], 1: [2], 2: [0]}
    site_of = {0: 10, 1: 20, 2: 30}
    res = asyncio.run(run_cmh_and(wait_for, site_of, initiator=0))
    assert res.deadlock_detected is True
    assert Probe(initiator=0, sender=2, receiver=0) in res.probes_log


def test_cmh_no_deadlock_chain_and_diamond() -> None:
    wait_for = {0: [1, 2], 1: [3], 2: [3], 3: [4], 4: []}
    site_of = {0: 1, 1: 1, 2: 2, 3: 2, 4: 3}
    res = asyncio.run(run_cmh_and(wait_for, site_of, initiator=0))
    assert res.deadlock_detected is False
    assert len(res.probes_log) > 0


def test_cmh_initiator_outside_downstream_cycle() -> None:
    wait_for = {0: [1], 1: [2], 2: [1]}
    site_of = {0: 1, 1: 2, 2: 3}
    res_0 = asyncio.run(run_cmh_and(wait_for, site_of, initiator=0))
    res_1 = asyncio.run(run_cmh_and(wait_for, site_of, initiator=1))
    assert res_0.deadlock_detected is False
    assert res_1.deadlock_detected is True
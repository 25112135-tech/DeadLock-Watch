from __future__ import annotations

import asyncio
import random

from core.banker import Banker
from core.cmh import run_cmh_and
from core.graph import DirectedGraph

FIXED_SEED = 2026


def _brute_force_safe(
    available: list[int],
    allocation: list[list[int]],
    need: list[list[int]],
) -> bool:
    n = len(allocation)
    m = len(available)
    work = list(available)
    finish = [False] * n

    def dfs(done: int) -> bool:
        if done == n:
            return True
        for i in range(n):
            if not finish[i] and all(need[i][j] <= work[j] for j in range(m)):
                finish[i] = True
                for j in range(m):
                    work[j] += allocation[i][j]
                if dfs(done + 1):
                    return True
                for j in range(m):
                    work[j] -= allocation[i][j]
                finish[i] = False
        return False

    return dfs(0)


def test_banker_matches_brute_force_with_fixed_seed() -> None:
    rng = random.Random(FIXED_SEED)

    for _ in range(200):
        n = rng.randint(1, 5)
        m = rng.randint(1, 4)
        available = [rng.randint(0, 4) for _ in range(m)]
        allocation = [[rng.randint(0, 3) for _ in range(m)] for _ in range(n)]
        need = [[rng.randint(0, 5) for _ in range(m)] for _ in range(n)]
        max_need = [[allocation[i][j] + need[i][j] for j in range(m)] for i in range(n)]

        banker = Banker(available, max_need, allocation)
        safe, seq = banker.is_safe()
        expected = _brute_force_safe(available, allocation, need)
        assert safe == expected

        if safe:
            assert set(seq) == set(range(n))
            total = [
                available[j] + sum(allocation[i][j] for i in range(n))
                for j in range(m)
            ]
            pid = rng.randrange(n)
            req = [rng.randint(0, need[pid][j]) for j in range(m)]
            granted, _, _ = banker.request(pid, req)
            if granted:
                new_total = [
                    banker.available[j] + sum(banker.allocation[i][j] for i in range(n))
                    for j in range(m)
                ]
                assert new_total == total


def test_cmh_matches_centralized_scc_with_fixed_seed() -> None:
    rng = random.Random(FIXED_SEED)

    async def run_cases() -> None:
        for _ in range(200):
            num_nodes = rng.randint(2, 10)
            num_sites = rng.randint(1, 4)
            edge_prob = rng.uniform(0.1, 0.45)

            wait_for: dict[int, list[int]] = {u: [] for u in range(num_nodes)}
            site_of: dict[int, int] = {
                u: rng.randrange(num_sites) for u in range(num_nodes)
            }
            g = DirectedGraph()
            for u in range(num_nodes):
                g.add_node(u)
                for v in range(num_nodes):
                    if rng.random() < edge_prob:
                        wait_for[u].append(v)
                        g.add_edge(u, v)

            in_cycle = {u for comp in g.non_trivial_sccs() for u in comp}
            for initiator in range(num_nodes):
                res = await run_cmh_and(wait_for, site_of, initiator)
                assert res.deadlock_detected == (initiator in in_cycle)

    asyncio.run(run_cases())
import asyncio

from core.banker import Banker
from core.cmh import run_cmh_and
from core.graph import DirectedGraph
from core.pearce_kelly import PearceKellyDAG
from core.victim import select_victims


def test_core_smoke() -> None:
    g = DirectedGraph()
    for u, v in [(1, 2), (2, 3), (3, 1), (3, 4)]:
        g.add_edge(u, v)
    assert g.find_cycle_dfs() is not None
    assert len(g.non_trivial_sccs()) == 1

    pk = PearceKellyDAG()
    assert pk.add_edge(1, 2) is False
    assert pk.add_edge(2, 3) is False
    assert pk.add_edge(3, 1) is True  

    res_shared = select_victims(g, costs={1: 10.0, 2: 2.0, 3: 5.0, 4: 1.0})
    assert res_shared.victims == [2] and res_shared.certified_optimal

    b = Banker(
        available=[3, 3, 2],
        max_need=[[7, 5, 3], [3, 2, 2], [9, 0, 2], [2, 2, 2], [4, 3, 3]],
        allocation=[[0, 1, 0], [2, 0, 0], [3, 0, 2], [2, 1, 1], [0, 0, 2]],
    )
    ok, seq = b.is_safe()
    assert ok and len(seq) == 5
    granted, status, _ = b.request(1, [1, 0, 2])
    assert granted and status == "granted"

    res_cmh = asyncio.run(
        run_cmh_and(
            wait_for={1: [2], 2: [3], 3: [1]},
            site_of={1: 0, 2: 1, 3: 2},
            initiator=1,
        )
    )
    assert res_cmh.deadlock_detected is True
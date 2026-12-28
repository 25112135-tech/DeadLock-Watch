from __future__ import annotations

from core.graph import DirectedGraph
from core.victim import select_victims


def test_victim_no_deadlock() -> None:
    g = DirectedGraph()
    g.add_edge(0, 1)
    g.add_edge(1, 2)
    res = select_victims(g)
    assert res.mode == "no_deadlock"
    assert res.victims == []
    assert res.total_cost == 0.0
    assert res.certified_optimal is True


def test_victim_exclusive_linear_disjoint_cycles() -> None:
    g = DirectedGraph()
    for u, v in [(0, 1), (1, 2), (2, 0)]:
        g.add_edge(u, v)
    g.add_edge(3, 4)
    g.add_edge(4, 3)

    costs = {0: 5.0, 1: 2.0, 2: 8.0, 3: 4.0, 4: 1.5}
    res = select_victims(g, costs)
    assert res.mode == "exclusive_linear"
    assert set(res.victims) == {1, 4}
    assert res.total_cost == 3.5
    assert res.certified_optimal is True
    assert res.gap == 0.0


def test_victim_shared_bnb_improves_over_greedy() -> None:
    g = DirectedGraph()
    for leaf in (1, 2, 3, 4):
        g.add_edge(0, leaf)
        g.add_edge(leaf, 0)
    costs = {0: 10.0, 1: 2.0, 2: 2.0, 3: 2.0, 4: 2.0}

    res = select_victims(g, costs, exact_limit=10)
    assert res.mode == "shared_bnb_exact"
    assert res.certified_optimal is True
    assert set(res.victims) == {1, 2, 3, 4}
    assert res.total_cost == 8.0

    remaining = set(g.nodes) - set(res.victims)
    assert g.induced_subgraph(remaining).find_cycle_dfs() is None


def test_victim_shared_greedy_and_zero_cost_gap() -> None:
    g = DirectedGraph()
    for leaf in (1, 2, 3):
        g.add_edge(0, leaf)
        g.add_edge(leaf, 0)
    g.add_edge(3, 9)

    res = select_victims(g, costs={0: 5.0, 1: 2.0, 2: 2.0, 3: 2.0}, exact_limit=2)
    assert res.mode == "shared_greedy"
    assert res.certified_optimal is False
    assert res.lower_bound <= res.total_cost
    assert res.gap >= 0.0

    g2 = DirectedGraph()
    g2.add_edge(0, 1)
    g2.add_edge(1, 0)
    g2.add_edge(0, 2)
    g2.add_edge(2, 0)
    res_zero = select_victims(g2, costs={0: 0.0, 1: 0.0, 2: 0.0}, exact_limit=1)
    assert res_zero.mode == "shared_greedy"
    assert res_zero.gap == 0.0
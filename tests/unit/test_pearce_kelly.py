from __future__ import annotations

from core.pearce_kelly import PearceKellyDAG


def _assert_valid_topo_order(pk: PearceKellyDAG) -> None:
    for u, nbrs in pk.adj.items():
        for v in nbrs:
            assert pk.order[u] < pk.order[v]


def test_pearce_kelly_basic_self_loop_and_duplicate() -> None:
    pk = PearceKellyDAG()
    assert pk.add_edge(0, 0) is True
    assert 0 not in pk.adj[0]

    assert pk.add_edge(0, 1) is False
    assert pk.add_edge(0, 1) is False
    _assert_valid_topo_order(pk)


def test_pearce_kelly_reorder_and_cycle_rejection() -> None:
    pk = PearceKellyDAG()
    for i in range(9):
        pk.add_node(i)

    for u, v in [(1, 2), (1, 3), (2, 3), (3, 8)]:
        assert pk.add_edge(u, v) is False

    for u, v in [(0, 4), (4, 5), (4, 6), (5, 7), (6, 7)]:
        assert pk.add_edge(u, v) is False

    assert pk.add_edge(7, 1) is False
    _assert_valid_topo_order(pk)

    order_snapshot = dict(pk.order)
    assert pk.add_edge(3, 4) is True
    assert 4 not in pk.adj[3]
    assert pk.order == order_snapshot
    _assert_valid_topo_order(pk)
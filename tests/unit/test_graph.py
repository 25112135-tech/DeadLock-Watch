from __future__ import annotations

from core.graph import DirectedGraph


def test_basic_graph_operations() -> None:
    g = DirectedGraph()
    g.add_node(1)
    g.add_node(1)
    g.add_edge(1, 2)
    g.add_edge(2, 3)
    assert set(g.nodes) == {1, 2, 3}

    g.remove_edge(2, 3)
    g.remove_edge(999, 1)
    assert 3 not in g.adj[2]

    sub = g.induced_subgraph([1, 2, 999])
    assert set(sub.nodes) == {1, 2}
    assert sub.adj[1] == {2}
    assert sub.adj[2] == set()

def test_dfs_cycle_dag_diamond_and_disconnected() -> None:
    dag = DirectedGraph()
    dag.add_edge(0, 1)
    dag.add_edge(0, 2)
    dag.add_edge(1, 3)
    dag.add_edge(2, 3)
    assert dag.find_cycle_dfs() is None
    assert dag.non_trivial_sccs() == []

    g = DirectedGraph()
    g.add_edge(10, 11)
    g.add_edge(1, 2)
    g.add_edge(2, 3)
    g.add_edge(3, 1)
    cyc = g.find_cycle_dfs()
    assert cyc is not None
    assert set(cyc) == {1, 2, 3}

def test_self_loop_and_multiple_sccs_with_cross_edges() -> None:
    g = DirectedGraph()
    g.add_edge(1, 2)
    g.add_edge(2, 3)
    g.add_edge(3, 1)
    g.add_edge(2, 1)
    g.add_edge(1, 4)
    g.add_edge(4, 5)
    g.add_edge(5, 4)
    g.add_edge(6, 6)
    g.add_node(7)

    sccs = [set(c) for c in g.tarjan_scc()]
    assert {1, 2, 3} in sccs
    assert {4, 5} in sccs
    assert {6} in sccs
    assert {7} in sccs

    non_trivial = [set(c) for c in g.non_trivial_sccs()]
    assert {1, 2, 3} in non_trivial
    assert {4, 5} in non_trivial
    assert {6} in non_trivial
    assert {7} not in non_trivial

    loop_only = DirectedGraph()
    loop_only.add_edge(6, 6)
    assert loop_only.find_cycle_dfs() == [6]
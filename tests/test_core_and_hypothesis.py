"""Unit test, kiểm thử thuộc tính (Hypothesis) và mô phỏng N4 cho các mô-đun trong core/."""

from __future__ import annotations

import asyncio
import random

import networkx as nx
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from core.banker import Banker
from core.cmh import run_cmh_and
from core.generalized_deadlock import (
    detect_bracha_toueg_pq,
    find_deadlocked_p_of_q,
)
from core.graph import DirectedGraph
from core.pearce_kelly import PearceKellyDAG
from core.victim import select_victims


def _unpack_bool(result: object) -> bool:
    """Chuẩn hóa kết quả trả về dạng bool hoặc tuple (bool, ...)."""
    if isinstance(result, tuple):
        return bool(result[0])
    return bool(result)


def _pk_returns_true_on_cycle() -> bool:
    """Xác định quy ước trả về của PearceKellyDAG.add_edge khi gặp chu trình."""
    probe = PearceKellyDAG()
    probe.add_edge(0, 1)
    res = probe.add_edge(1, 0)
    return bool(res)


_PK_TRUE_MEANS_CYCLE = _pk_returns_true_on_cycle()


def _pk_edge_creates_cycle(dag: PearceKellyDAG, u: int, v: int) -> bool:
    res = bool(dag.add_edge(u, v))
    return res if _PK_TRUE_MEANS_CYCLE else (not res)


def test_directed_graph_basic_operations() -> None:
    g = DirectedGraph()
    g.add_node(10)
    g.add_edge(1, 2)
    g.add_edge(2, 3)
    g.add_edge(3, 1)
    assert set(g.nodes) == {1, 2, 3, 10}

    cycle = g.find_cycle_dfs()
    assert cycle is not None
    assert set(cycle).issubset({1, 2, 3})

    sccs = g.non_trivial_sccs()
    assert len(sccs) == 1
    assert set(sccs[0]) == {1, 2, 3}

    sub = g.induced_subgraph([1, 2])
    assert set(sub.nodes) == {1, 2}
    assert sub.find_cycle_dfs() is None

    g.remove_edge(3, 1)
    assert g.find_cycle_dfs() is None
    assert g.non_trivial_sccs() == []


def test_directed_graph_self_loop_and_disjoint_sccs() -> None:
    g = DirectedGraph()
    g.add_edge(0, 0)
    g.add_edge(1, 2)
    g.add_edge(2, 1)
    g.add_edge(2, 3)
    assert g.find_cycle_dfs() is not None
    nt_sets = [set(c) for c in g.non_trivial_sccs()]
    assert {0} in nt_sets
    assert {1, 2} in nt_sets
    all_nodes = {u for comp in g.tarjan_scc() for u in comp}
    assert all_nodes == {0, 1, 2, 3}


def test_pearce_kelly_incremental_cycle_detection() -> None:
    dag = PearceKellyDAG()
    dag.add_node(0)
    assert not _pk_edge_creates_cycle(dag, 0, 1)
    assert not _pk_edge_creates_cycle(dag, 1, 2)
    assert not _pk_edge_creates_cycle(dag, 2, 3)
    assert _pk_edge_creates_cycle(dag, 3, 1)
    assert _pk_edge_creates_cycle(dag, 2, 2)
    assert not _pk_edge_creates_cycle(dag, 4, 0)
    assert _pk_edge_creates_cycle(dag, 3, 4)


def test_banker_classic_safe_and_unsafe_requests() -> None:
    avail = [3, 3, 2]
    max_need = [
        [7, 5, 3],
        [3, 2, 2],
        [9, 0, 2],
        [2, 2, 2],
        [4, 3, 3],
    ]
    alloc = [
        [0, 1, 0],
        [2, 0, 0],
        [3, 0, 2],
        [2, 1, 1],
        [0, 0, 2],
    ]
    banker = Banker(avail, max_need, alloc)
    assert _unpack_bool(banker.is_safe())

    assert _unpack_bool(banker.request(1, [1, 0, 2]))
    assert _unpack_bool(banker.is_safe())

    assert not _unpack_bool(banker.request(4, [3, 3, 0]))
    assert _unpack_bool(banker.is_safe())

    try:
        granted = _unpack_bool(banker.request(0, [8, 0, 0]))
        assert not granted
    except ValueError:
        pass


def test_n4_banker_seeded_simulation() -> None:
    """N4: Mô phỏng chuỗi cấp phát Banker với hạt giống cố định (tái lập 100%)."""
    rng = random.Random(42)
    n_proc, n_res = 6, 3
    max_need = [[rng.randint(1, 5) for _ in range(n_res)] for _ in range(n_proc)]
    alloc = [[0] * n_res for _ in range(n_proc)]
    avail = [max(row[j] for row in max_need) + 2 for j in range(n_res)]

    banker = Banker(avail, max_need, alloc)
    assert _unpack_bool(banker.is_safe())

    granted_count = 0
    for _ in range(40):
        pid = rng.randrange(n_proc)
        req = [rng.randint(0, 2) for _ in range(n_res)]
        if _unpack_bool(banker.request(pid, req)):
            granted_count += 1
            assert _unpack_bool(banker.is_safe())
    assert granted_count > 0


def test_cmh_and_deadlock_and_safe() -> None:
    wait_for_cycle = {1: [2], 2: [3], 3: [1]}
    site_of = {1: 0, 2: 1, 3: 2}
    res = asyncio.run(run_cmh_and(wait_for_cycle, site_of, initiator=1))
    assert res.deadlock_detected
    assert res.initiator == 1
    assert len(res.probes_log) >= 1

    wait_for_dag = {1: [2], 2: [3], 3: []}
    res_safe = asyncio.run(run_cmh_and(wait_for_dag, site_of, initiator=1))
    assert not res_safe.deadlock_detected


def test_n4_cmh_seeded_multisite_simulation() -> None:
    """N4: Mô phỏng CMH trên 15 tiến trình phân bổ qua 4 site (seed cố định)."""
    rng = random.Random(2026)
    nodes = list(range(15))
    site_of = {u: u % 4 for u in nodes}
    wait_for: dict[int, list[int]] = {u: [] for u in nodes}
    wait_for[0].append(5)
    wait_for[5].append(10)
    wait_for[10].append(0)
    for u in range(1, 14):
        if u not in (5, 10) and rng.random() < 0.4:
            wait_for[u].append(u + 1)

    assert asyncio.run(run_cmh_and(wait_for, site_of, initiator=0)).deadlock_detected
    assert not asyncio.run(run_cmh_and(wait_for, site_of, initiator=1)).deadlock_detected


def test_select_victims_exclusive_and_shared_modes() -> None:
    dag = DirectedGraph()
    dag.add_edge(1, 2)
    res_empty = select_victims(dag)
    assert res_empty.victims == []
    assert res_empty.total_cost == 0.0
    assert res_empty.certified_optimal

    g_excl = DirectedGraph()
    g_excl.add_edge(1, 2)
    g_excl.add_edge(2, 1)
    g_excl.add_edge(3, 4)
    g_excl.add_edge(4, 5)
    g_excl.add_edge(5, 3)
    costs = {1: 10.0, 2: 2.0, 3: 7.0, 4: 1.5, 5: 9.0}
    res_excl = select_victims(g_excl, costs=costs)
    assert set(res_excl.victims) == {2, 4}
    assert res_excl.total_cost == pytest.approx(3.5)
    assert res_excl.certified_optimal

    g_shared = DirectedGraph()
    for u, v in [(0, 1), (1, 0), (0, 2), (2, 0), (1, 2)]:
        g_shared.add_edge(u, v)
    shared_costs = {0: 3.0, 1: 5.0, 2: 5.0}
    res_exact = select_victims(g_shared, costs=shared_costs, exact_limit=25)
    assert res_exact.victims == [0]
    assert res_exact.total_cost == pytest.approx(3.0)
    assert res_exact.lower_bound <= res_exact.total_cost <= res_exact.upper_bound

    # Ép chạy nhánh heuristic (exact_limit=1) để phủ cả nhánh greedy + bound/gap
    res_greedy = select_victims(g_shared, costs=shared_costs, exact_limit=1)
    remaining = g_shared.induced_subgraph(
        [u for u in g_shared.nodes if u not in set(res_greedy.victims)]
    )
    assert remaining.find_cycle_dfs() is None
    assert res_greedy.lower_bound <= res_greedy.total_cost <= res_greedy.upper_bound
    assert res_greedy.gap >= 0.0


@st.composite
def directed_graph_edges(draw: st.DrawFn) -> tuple[int, list[tuple[int, int]]]:
    n = draw(st.integers(min_value=1, max_value=8))
    edges = draw(
        st.lists(
            st.tuples(
                st.integers(min_value=0, max_value=n - 1),
                st.integers(min_value=0, max_value=n - 1),
            ),
            unique=True,
            max_size=n * 2,
        )
    )
    return n, edges


@settings(max_examples=100, derandomize=True)
@given(data=directed_graph_edges())
def test_prop_graph_matches_networkx_cycle_and_scc(
    data: tuple[int, list[tuple[int, int]]],
) -> None:
    n, edges = data
    g = DirectedGraph()
    nx_g = nx.DiGraph()
    for i in range(n):
        g.add_node(i)
        nx_g.add_node(i)
    for u, v in edges:
        g.add_edge(u, v)
        nx_g.add_edge(u, v)

    is_dag = nx.is_directed_acyclic_graph(nx_g)
    assert (g.find_cycle_dfs() is None) == is_dag
    assert (len(g.non_trivial_sccs()) == 0) == is_dag

    our_sccs = {frozenset(c) for c in g.tarjan_scc()}
    nx_sccs = {frozenset(c) for c in nx.strongly_connected_components(nx_g)}
    assert our_sccs == nx_sccs


@settings(max_examples=100, derandomize=True)
@given(data=directed_graph_edges())
def test_prop_pearce_kelly_matches_networkx_online(
    data: tuple[int, list[tuple[int, int]]],
) -> None:
    n, edges = data
    pk = PearceKellyDAG()
    nx_g = nx.DiGraph()
    for i in range(n):
        pk.add_node(i)
        nx_g.add_node(i)

    for u, v in edges:
        nx_g.add_edge(u, v)
        nx_creates_cycle = not nx.is_directed_acyclic_graph(nx_g)
        if nx_creates_cycle:
            nx_g.remove_edge(u, v)

        pk_creates_cycle = _pk_edge_creates_cycle(pk, u, v)
        assert pk_creates_cycle == nx_creates_cycle


@settings(max_examples=80, derandomize=True)
@given(data=directed_graph_edges())
def test_prop_select_victims_always_breaks_all_cycles(
    data: tuple[int, list[tuple[int, int]]],
) -> None:
    n, edges = data
    g = DirectedGraph()
    for i in range(n):
        g.add_node(i)
    for u, v in edges:
        g.add_edge(u, v)

    costs = {i: float(i + 1) for i in range(n)}
    res = select_victims(g, costs=costs)
    kept = [u for u in g.nodes if u not in set(res.victims)]
    after = g.induced_subgraph(kept)
    assert after.find_cycle_dfs() is None
    assert res.lower_bound <= res.total_cost + 1e-9
    assert res.total_cost <= res.upper_bound + 1e-9


@settings(max_examples=80, derandomize=True)
@given(data=directed_graph_edges())
def test_prop_cmh_detects_iff_initiator_on_cycle(
    data: tuple[int, list[tuple[int, int]]],
) -> None:
    n, edges = data
    wait_for: dict[int, list[int]] = {i: [] for i in range(n)}
    nx_g = nx.DiGraph()
    nx_g.add_nodes_from(range(n))
    for u, v in edges:
        if u != v:
            wait_for[u].append(v)
            nx_g.add_edge(u, v)

    site_of = {i: i % 3 for i in range(n)}
    initiator = 0
    on_cycle = any(
        nx.has_path(nx_g, nxt, initiator) for nxt in nx_g.successors(initiator)
    )
    res = asyncio.run(run_cmh_and(wait_for, site_of, initiator=initiator))
    assert res.deadlock_detected == on_cycle


@st.composite
def pq_graph_strategy(
    draw: st.DrawFn,
) -> tuple[dict[str, list[str]], dict[str, int]]:
    n = draw(st.integers(min_value=1, max_value=6))
    nodes = [f"P{i}" for i in range(n)]
    edges: dict[str, list[str]] = {}
    thresholds: dict[str, int] = {}
    for u in nodes:
        targets = draw(st.lists(st.sampled_from(nodes), unique=True, max_size=n))
        edges[u] = targets
        thresholds[u] = draw(st.integers(min_value=0, max_value=len(targets)))
    return edges, thresholds


@settings(max_examples=80, derandomize=True)
@given(data=pq_graph_strategy())
def test_prop_generalized_bracha_toueg_matches_centralized(
    data: tuple[dict[str, list[str]], dict[str, int]],
) -> None:
    edges, thresholds = data
    central = find_deadlocked_p_of_q(edges, thresholds)
    for node in edges:
        bt = detect_bracha_toueg_pq(edges, thresholds, node)
        assert bt.is_deadlocked == (node in central.deadlocked)

def test_pearce_kelly_duplicate_edges_and_topo_invariant() -> None:
    """Diệt các mutant cung trùng (10/14/70), bất biến tô-pô (48) và phủ 100% add_node."""
    dag = PearceKellyDAG()
    for i in range(3):
        dag.add_node(i)
    dag.add_node(0)  # phủ nhánh gọi lại add_node trên đỉnh đã tồn tại

    # Nhánh nhanh (ub < lb): kiểm tra ghi nhận adj và chèn trùng cung
    assert not _pk_edge_creates_cycle(dag, 1, 2)
    assert 2 in dag.adj[1]
    assert not _pk_edge_creates_cycle(dag, 1, 2)

    # Nhánh tái sắp xếp với |delta_f| = 1 ({0}), |delta_b| = 2 ({2, 1})
    assert not _pk_edge_creates_cycle(dag, 2, 0)
    assert 0 in dag.adj[2]
    assert not _pk_edge_creates_cycle(dag, 2, 0)

    # Xác minh bất biến thứ tự tô-pô trên mọi cung
    for u, nbrs in dag.adj.items():
        for v in nbrs:
            assert dag.order[u] < dag.order[v]

    # Cung 2 -> 1 tạo chu trình 1 -> 2 -> 1: bắt buộc phải phát hiện
    assert _pk_edge_creates_cycle(dag, 2, 1)

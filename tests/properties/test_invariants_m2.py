from __future__ import annotations

from itertools import combinations

import networkx as nx
from hypothesis import given
from hypothesis import strategies as st

from core.banker import Banker
from core.graph import DirectedGraph
from core.pearce_kelly import PearceKellyDAG
from core.victim import select_victims


@st.composite
def _graph_case(draw: st.DrawFn) -> tuple[int, list[tuple[int, int]]]:
    n = draw(st.integers(min_value=0, max_value=14))
    if n == 0:
        return 0, []
    node = st.integers(min_value=0, max_value=n - 1)
    edges = draw(st.lists(st.tuples(node, node), max_size=35))
    return n, edges


@st.composite
def _banker_case(
    draw: st.DrawFn,
) -> tuple[list[int], list[list[int]], list[list[int]], list[int]]:
    n = draw(st.integers(min_value=1, max_value=6))
    m = draw(st.integers(min_value=1, max_value=4))
    available = draw(st.lists(st.integers(min_value=0, max_value=5), min_size=m, max_size=m))
    allocation = draw(
        st.lists(
            st.lists(st.integers(min_value=0, max_value=4), min_size=m, max_size=m),
            min_size=n,
            max_size=n,
        )
    )
    extra_need = draw(
        st.lists(
            st.lists(st.integers(min_value=0, max_value=6), min_size=m, max_size=m),
            min_size=n,
            max_size=n,
        )
    )
    max_need = [
        [allocation[i][j] + extra_need[i][j] for j in range(m)]
        for i in range(n)
    ]
    perm = list(draw(st.permutations(range(n))))
    return available, max_need, allocation, perm


@st.composite
def _exclusive_graph_case(
    draw: st.DrawFn,
) -> tuple[DirectedGraph, dict[int, float]]:
    n = draw(st.integers(min_value=1, max_value=10))
    targets = draw(
        st.lists(st.integers(min_value=-1, max_value=n - 1), min_size=n, max_size=n)
    )
    weights = draw(
        st.lists(st.integers(min_value=1, max_value=20), min_size=n, max_size=n)
    )
    g = DirectedGraph()
    for u in range(n):
        g.add_node(u)
        if targets[u] != -1:
            g.add_edge(u, targets[u])
    costs = {u: float(weights[u]) for u in range(n)}
    return g, costs


@given(data=_graph_case())
def test_dfs_and_tarjan_match_networkx(data: tuple[int, list[tuple[int, int]]]) -> None:
    n, edges = data
    g = DirectedGraph()
    nx_g: nx.DiGraph[int] = nx.DiGraph()
    for u in range(n):
        g.add_node(u)
        nx_g.add_node(u)
    for u, v in edges:
        g.add_edge(u, v)
        nx_g.add_edge(u, v)

    cyc = g.find_cycle_dfs()
    has_cycle_nx = not nx.is_directed_acyclic_graph(nx_g)
    assert (cyc is not None) == (len(g.non_trivial_sccs()) > 0) == has_cycle_nx

    if cyc is not None:
        assert len(cyc) == len(set(cyc))
        for i in range(len(cyc)):
            assert cyc[(i + 1) % len(cyc)] in g.adj[cyc[i]]

    tarjan_sets = {frozenset(comp) for comp in g.tarjan_scc()}
    nx_sets = {frozenset(comp) for comp in nx.strongly_connected_components(nx_g)}
    assert tarjan_sets == nx_sets


@given(data=_graph_case())
def test_pearce_kelly_matches_dfs_and_preserves_order(
    data: tuple[int, list[tuple[int, int]]],
) -> None:
    _, edges = data
    pk = PearceKellyDAG()
    g = DirectedGraph()

    for u, v in edges:
        g.add_node(u)
        g.add_node(v)
        had_edge = v in g.adj[u]
        if not had_edge:
            g.add_edge(u, v)
        expected_cycle = g.find_cycle_dfs() is not None
        actual_cycle = pk.add_edge(u, v)
        assert actual_cycle == expected_cycle
        if expected_cycle and not had_edge:
            g.remove_edge(u, v)

        assert pk.adj == g.adj
        for src, nbrs in pk.adj.items():
            for dst in nbrs:
                assert pk.order[src] < pk.order[dst]


@given(
    n_threads=st.integers(min_value=2, max_value=8),
    owner_of=st.lists(st.integers(min_value=-1, max_value=7), min_size=1, max_size=10),
    req_choice=st.lists(st.integers(min_value=0, max_value=9), min_size=2, max_size=8),
)
def test_lock_ordering_theorem_havender(
    n_threads: int,
    owner_of: list[int],
    req_choice: list[int],
) -> None:
    n_res = len(owner_of)
    held: dict[int, list[int]] = {t: [] for t in range(n_threads)}
    normalized_owner: list[int] = []
    for r, owner in enumerate(owner_of):
        if 0 <= owner < n_threads:
            held[owner].append(r)
            normalized_owner.append(owner)
        else:
            normalized_owner.append(-1)

    g = DirectedGraph()
    for t in range(n_threads):
        g.add_node(t)
        if not held[t]:
            continue
        candidate_res = req_choice[t % len(req_choice)] % n_res
        if candidate_res > max(held[t]):
            blocker = normalized_owner[candidate_res]
            if blocker != -1:
                g.add_edge(t, blocker)

    assert g.find_cycle_dfs() is None


@given(data=_banker_case())
def test_banker_safe_seq_and_order_invariance(
    data: tuple[list[int], list[list[int]], list[list[int]], list[int]],
) -> None:
    available, max_need, allocation, perm = data
    n = len(max_need)
    m = len(available)

    b = Banker(available, max_need, allocation)
    safe, seq = b.is_safe()

    b_perm = Banker(
        available,
        [max_need[i] for i in perm],
        [allocation[i] for i in perm],
    )
    safe_perm, _ = b_perm.is_safe()
    assert safe == safe_perm

    if safe:
        assert len(seq) == n
        assert set(seq) == set(range(n))
        work = list(available)
        for pid in seq:
            assert all(b.need[pid][j] <= work[j] for j in range(m))
            for j in range(m):
                work[j] += b.allocation[pid][j]
        expected_total = [
            available[j] + sum(allocation[i][j] for i in range(n))
            for j in range(m)
        ]
        assert work == expected_total


@given(data=_exclusive_graph_case())
def test_victim_exclusive_optimal_matches_brute_force(
    data: tuple[DirectedGraph, dict[int, float]],
) -> None:
    g, costs = data
    res = select_victims(g, costs)
    assert res.certified_optimal is True

    rem = set(g.nodes) - set(res.victims)
    assert g.induced_subgraph(rem).find_cycle_dfs() is None

    active = sorted({u for comp in g.non_trivial_sccs() for u in comp})
    if not active:
        assert res.total_cost == 0.0
        return

    best_cost = sum(costs[u] for u in active)
    for k in range(1, len(active) + 1):
        for subset in combinations(active, k):
            cost = sum(costs[u] for u in subset)
            if cost >= best_cost:
                continue
            if g.induced_subgraph(set(g.nodes) - set(subset)).find_cycle_dfs() is None:
                best_cost = cost

    assert res.total_cost == best_cost
from __future__ import annotations

from dataclasses import dataclass

from core.graph import DirectedGraph


@dataclass
class VictimResult:
    victims: list[int]
    total_cost: float
    lower_bound: float
    upper_bound: float
    gap: float
    certified_optimal: bool
    mode: str


def _compute_gap(lb: float, ub: float) -> float:
    return (ub - lb) / max(1e-9, abs(ub)) if ub > 0 else 0.0


def _greedy_fvs(g: DirectedGraph, costs: dict[int, float]) -> list[int]:
    """Heuristic tham lam cho Weighted FVS."""
    remaining = set(g.nodes)
    chosen: list[int] = []

    while True:
        sub = g.induced_subgraph(remaining)
        sccs = sub.non_trivial_sccs()
        if not sccs:
            break
        in_cycle = {u for comp in sccs for u in comp}
        sub_c = sub.induced_subgraph(in_cycle)

        in_deg: dict[int, int] = {u: 0 for u in in_cycle}
        for u in in_cycle:
            for v in sub_c.adj[u]:
                in_deg[v] += 1

        # Chọn đỉnh có tỷ số chi_phí / (bậc_vào * bậc_ra) nhỏ nhất
        best = min(
            in_cycle,
            key=lambda u: costs.get(u, 1.0) / max(1, in_deg[u] * len(sub_c.adj[u])),
        )
        chosen.append(best)
        remaining.remove(best)
    return chosen


def _disjoint_cycle_lb(g: DirectedGraph, costs: dict[int, float]) -> float:
    """Cận dưới hợp lệ bằng cách đóng gói các chu trình rời đỉnh."""
    remaining = set(g.nodes)
    lb = 0.0
    while remaining:
        sub = g.induced_subgraph(remaining)
        cyc = sub.find_cycle_dfs()
        if cyc is None:
            break
        lb += min(costs.get(u, 1.0) for u in cyc)
        remaining.difference_update(cyc)
    return lb


def select_victims(
    g: DirectedGraph,
    costs: dict[int, float] | None = None,
    exact_limit: int = 25,
) -> VictimResult:
    cost_map = costs or {}
    sccs = g.non_trivial_sccs()
    if not sccs:
        return VictimResult([], 0.0, 0.0, 0.0, 0.0, True, "no_deadlock")

    if all(len(g.adj[u]) <= 1 for u in g.nodes):
        victims = [min(comp, key=lambda u: cost_map.get(u, 1.0)) for comp in sccs]
        total = sum(cost_map.get(u, 1.0) for u in victims)
        return VictimResult(victims, total, total, total, 0.0, True, "exclusive_linear")

    active = {u for comp in sccs for u in comp}
    sub_all = g.induced_subgraph(active)

    greedy_sol = _greedy_fvs(sub_all, cost_map)
    best_cost = sum(cost_map.get(u, 1.0) for u in greedy_sol)
    best_sol = list(greedy_sol)

    if len(active) <= exact_limit:
        def bnb(rem: set[int], cur_sol: list[int], cur_cost: float) -> None:
            nonlocal best_cost, best_sol
            sub = sub_all.induced_subgraph(rem)
            cyc = sub.find_cycle_dfs()
            if cyc is None:
                if cur_cost < best_cost:
                    best_cost = cur_cost
                    best_sol = list(cur_sol)
                return
            min_cyc = min(cost_map.get(u, 1.0) for u in cyc)
            if cur_cost + min_cyc >= best_cost:
                return
            for v in sorted(cyc, key=lambda x: cost_map.get(x, 1.0)):
                c = cost_map.get(v, 1.0)
                if cur_cost + c < best_cost:
                    rem.remove(v)
                    cur_sol.append(v)
                    bnb(rem, cur_sol, cur_cost + c)
                    cur_sol.pop()
                    rem.add(v)

        bnb(set(active), [], 0.0)
        return VictimResult(best_sol, best_cost, best_cost, best_cost, 0.0, True, "shared_bnb_exact")

    lb = _disjoint_cycle_lb(sub_all, cost_map)
    return VictimResult(
        best_sol, best_cost, lb, best_cost, _compute_gap(lb, best_cost), False, "shared_greedy"
    )
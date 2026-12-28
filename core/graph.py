from __future__ import annotations
from typing import Iterable

WHITE, GRAY, BLACK = 0, 1, 2


class DirectedGraph:
    def __init__(self) -> None:
        self.adj: dict[int, set[int]] = {}

    @property
    def nodes(self) -> list[int]:
        return list(self.adj.keys())

    def add_node(self, u: int) -> None:
        if u not in self.adj:
            self.adj[u] = set()

    def add_edge(self, u: int, v: int) -> None:
        self.add_node(u)
        self.add_node(v)
        self.adj[u].add(v)

    def remove_edge(self, u: int, v: int) -> None:
        if u in self.adj:
            self.adj[u].discard(v)

    def induced_subgraph(self, keep: Iterable[int]) -> DirectedGraph:
        keep_set = set(keep)
        sub = DirectedGraph()
        for u in keep_set:
            if u in self.adj:
                sub.add_node(u)
                for v in self.adj[u]:
                    if v in keep_set:
                        sub.add_edge(u, v)
        return sub

    def find_cycle_dfs(self) -> list[int] | None:
        """DFS 3 màu dạng lặp: O(|V| + |E|). Trả về 1 chu trình nếu có."""
        color: dict[int, int] = {u: WHITE for u in self.adj}
        parent: dict[int, int] = {}

        for start in self.adj:
            if color[start] != WHITE:
                continue
            color[start] = GRAY
            stack = [(start, iter(self.adj[start]))]

            while stack:
                u, it = stack[-1]
                try:
                    v = next(it)
                    if color[v] == GRAY:
                        cycle: list[int] = []
                        curr = u
                        while curr != v:
                            cycle.append(curr)
                            curr = parent[curr]
                        cycle.append(v)
                        cycle.reverse()
                        return cycle
                    if color[v] == WHITE:
                        parent[v] = u
                        color[v] = GRAY
                        stack.append((v, iter(self.adj[v])))
                except StopIteration:
                    color[u] = BLACK
                    stack.pop()
        return None

    def tarjan_scc(self) -> list[list[int]]:
        """Tarjan tìm toàn bộ thành phần liên thông mạnh dạng lặp: O(|V| + |E|)."""
        index_counter = 0
        index: dict[int, int] = {}
        lowlink: dict[int, int] = {}
        on_stack: set[int] = set()
        tarjan_stack: list[int] = []
        sccs: list[list[int]] = []

        for start in self.adj:
            if start in index:
                continue
            index[start] = lowlink[start] = index_counter
            index_counter += 1
            tarjan_stack.append(start)
            on_stack.add(start)
            call_stack = [(start, iter(self.adj[start]))]

            while call_stack:
                u, it = call_stack[-1]
                try:
                    v = next(it)
                    if v not in index:
                        index[v] = lowlink[v] = index_counter
                        index_counter += 1
                        tarjan_stack.append(v)
                        on_stack.add(v)
                        call_stack.append((v, iter(self.adj[v])))
                    elif v in on_stack:
                        if index[v] < lowlink[u]:
                            lowlink[u] = index[v]
                except StopIteration:
                    call_stack.pop()
                    if call_stack:
                        p = call_stack[-1][0]
                        if lowlink[u] < lowlink[p]:
                            lowlink[p] = lowlink[u]
                    if lowlink[u] == index[u]:
                        comp: list[int] = []
                        while True:
                            w = tarjan_stack.pop()
                            on_stack.remove(w)
                            comp.append(w)
                            if w == u:
                                break
                        sccs.append(comp)
        return sccs

    def non_trivial_sccs(self) -> list[list[int]]:
        """Lọc SCC không tầm thường (>= 2 đỉnh hoặc có khuyên tự thân)."""
        return [
            comp for comp in self.tarjan_scc()
            if len(comp) > 1 or (len(comp) == 1 and comp[0] in self.adj[comp[0]])
        ]
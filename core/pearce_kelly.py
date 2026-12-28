from __future__ import annotations


class PearceKellyDAG:
    def __init__(self) -> None:
        self.adj: dict[int, set[int]] = {}
        self.rev_adj: dict[int, set[int]] = {}
        self.order: dict[int, int] = {}
        self._next_ord: int = 0

    def add_node(self, u: int) -> None:
        if u not in self.order:
            self.adj[u] = set()
            self.rev_adj[u] = set()
            self.order[u] = self._next_ord
            self._next_ord += 1

    def add_edge(self, u: int, v: int) -> bool:
        """
        Thêm cung (u -> v).
        Trả về True nếu cung này TẠO CHU TRÌNH (không ghi nhận cung để giữ bất biến DAG).
        Trả về False nếu đồ thị vẫn không có chu trình.
        """
        self.add_node(u)
        self.add_node(v)

        if u == v:
            return True
        if v in self.adj[u]:
            return False

        lb = self.order[v]
        ub = self.order[u]

        if ub < lb:
            self.adj[u].add(v)
            self.rev_adj[v].add(u)
            return False

        delta_f: list[int] = []
        visited_f: set[int] = {v}
        stack = [v]
        while stack:
            curr = stack.pop()
            delta_f.append(curr)
            for nxt in self.adj[curr]:
                if nxt == u:
                    return True  
                if nxt not in visited_f and self.order[nxt] < ub:
                    visited_f.add(nxt)
                    stack.append(nxt)

        delta_b: list[int] = []
        visited_b: set[int] = {u}
        stack = [u]
        while stack:
            curr = stack.pop()
            delta_b.append(curr)
            for prev in self.rev_adj[curr]:
                if prev not in visited_b and self.order[prev] > lb:
                    visited_b.add(prev)
                    stack.append(prev)

        delta_b.sort(key=lambda x: self.order[x])
        delta_f.sort(key=lambda x: self.order[x])
        slots = sorted([self.order[x] for x in delta_b] + [self.order[x] for x in delta_f])
        for node, new_ord in zip(delta_b + delta_f, slots):
            self.order[node] = new_ord

        self.adj[u].add(v)
        self.rev_adj[v].add(u)
        return False
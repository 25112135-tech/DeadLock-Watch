from __future__ import annotations


class PearceKellyDAG:
    __slots__ = ("_adj_list", "_next_ord", "adj", "order", "rev_adj")

    def __init__(self) -> None:
        self.adj: dict[int, set[int]] = {}
        self.rev_adj: dict[int, list[int]] = {}
        self._adj_list: dict[int, list[int]] = {}
        self.order: dict[int, int] = {}
        self._next_ord: int = 0

    def add_node(self, u: int) -> None:
        order = self.order
        if u not in order:
            self.adj[u] = set()
            self.rev_adj[u] = []
            self._adj_list[u] = []
            order[u] = self._next_ord
            self._next_ord += 1

    def add_edge(self, u: int, v: int) -> bool:
        """
        Thêm cung (u -> v).
        Trả về True nếu cung này TẠO CHU TRÌNH (không ghi nhận cung để giữ bất biến DAG).
        Trả về False nếu đồ thị vẫn không có chu trình.
        """
        order = self.order
        if u not in order:
            self.add_node(u)
        if v not in order:
            self.add_node(v)

        if u == v:
            return True

        adj_u = self.adj[u]
        if v in adj_u:
            return False

        lb = order[v]
        ub = order[u]

        if ub < lb:
            adj_u.add(v)
            self._adj_list[u].append(v)
            self.rev_adj[v].append(u)
            return False

        adj_list = self._adj_list
        visited_f: set[int] = {v}
        visited_f_add = visited_f.add
        stack = [v]
        stack_pop = stack.pop
        stack_append = stack.append
        while stack:
            curr = stack_pop()
            for nxt in adj_list[curr]:
                ord_nxt = order[nxt]
                if ord_nxt < ub:
                    if nxt not in visited_f:
                        visited_f_add(nxt)
                        stack_append(nxt)
                elif nxt == u:
                    return True

        rev_adj = self.rev_adj
        visited_b: set[int] = {u}
        visited_b_add = visited_b.add
        stack = [u]
        stack_pop = stack.pop
        stack_append = stack.append
        while stack:
            curr = stack_pop()
            for prev in rev_adj[curr]:
                if order[prev] > lb and prev not in visited_b:
                    visited_b_add(prev)
                    stack_append(prev)

        if len(visited_f) == 1 and len(visited_b) == 1:
            order[u] = lb
            order[v] = ub
        else:
            order_get = order.__getitem__
            delta_b = sorted(visited_b, key=order_get)
            delta_f = sorted(visited_f, key=order_get)
            slots = [order[x] for x in delta_b]
            slots.extend(order[x] for x in delta_f)
            slots.sort()
            delta_b.extend(delta_f)
            for node, new_ord in zip(delta_b, slots):
                order[node] = new_ord

        adj_u.add(v)
        self._adj_list[u].append(v)
        rev_adj[v].append(u)
        return False

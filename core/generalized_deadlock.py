from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field


@dataclass(frozen=True)
class GeneralizedAnalysis:
    deadlocked: frozenset[str]
    unblocked_order: tuple[str, ...]
    or_knots: tuple[frozenset[str], ...] = ()


@dataclass(frozen=True)
class BrachaTouegResult:
    initiator: str
    is_deadlocked: bool
    free_nodes: frozenset[str]
    messages_sent: int
    message_breakdown: dict[str, int] = field(default_factory=dict)


def _normalize_graph(
    out_edges: dict[str, list[str]],
    thresholds: dict[str, int],
) -> tuple[list[str], dict[str, list[str]], dict[str, int]]:
    """Chuẩn hóa tập đỉnh, loại cạnh trùng và kiểm tra 0 <= p_u <= |D(u)|."""
    nodes_set: set[str] = set(out_edges.keys()) | set(thresholds.keys())
    for targets in out_edges.values():
        nodes_set.update(targets)
    nodes = sorted(nodes_set)

    adj: dict[str, list[str]] = {}
    p_map: dict[str, int] = {}
    for u in nodes:
        unique_targets = list(dict.fromkeys(out_edges.get(u, [])))
        adj[u] = unique_targets
        p_u = thresholds.get(u, 0)
        if p_u < 0 or p_u > len(unique_targets):
            raise ValueError(
                f"Ngưỡng p_u không hợp lệ cho đỉnh {u}: p={p_u}, |D(u)|={len(unique_targets)}"
            )
        p_map[u] = p_u
    return nodes, adj, p_map


def find_or_knots(
    out_edges: dict[str, list[str]],
    thresholds: dict[str, int],
) -> tuple[frozenset[str], ...]:
    """Tìm mọi nút thắt (knot) trong đồ thị chờ: SCC không có cung ra ngoài và không tầm thường."""
    nodes, adj, p_map = _normalize_graph(out_edges, thresholds)
    active_adj: dict[str, list[str]] = {
        u: (adj[u] if p_map[u] > 0 else []) for u in nodes
    }

    index = 0
    disc: dict[str, int] = {}
    low: dict[str, int] = {}
    on_stack: set[str] = set()
    stack: list[str] = []
    sccs: list[frozenset[str]] = []

    def strongconnect(start: str) -> None:
        nonlocal index
        call_stack: list[tuple[str, int]] = [(start, 0)]
        disc[start] = low[start] = index
        index += 1
        stack.append(start)
        on_stack.add(start)

        while call_stack:
            u, edge_idx = call_stack[-1]
            neighbors = active_adj[u]
            if edge_idx < len(neighbors):
                call_stack[-1] = (u, edge_idx + 1)
                v = neighbors[edge_idx]
                if v not in disc:
                    disc[v] = low[v] = index
                    index += 1
                    stack.append(v)
                    on_stack.add(v)
                    call_stack.append((v, 0))
                elif v in on_stack:
                    low[u] = min(low[u], disc[v])
            else:
                call_stack.pop()
                if call_stack:
                    parent = call_stack[-1][0]
                    low[parent] = min(low[parent], low[u])
                if low[u] == disc[u]:
                    comp: set[str] = set()
                    while True:
                        w = stack.pop()
                        on_stack.remove(w)
                        comp.add(w)
                        if w == u:
                            break
                    sccs.append(frozenset(comp))

    for node in nodes:
        if node not in disc:
            strongconnect(node)

    knots: list[frozenset[str]] = []
    for comp in sccs:
        has_outgoing = any(
            v not in comp for u in comp for v in active_adj[u]
        )
        if has_outgoing:
            continue
        if len(comp) >= 2:
            knots.append(comp)
        else:
            only = next(iter(comp))
            if only in active_adj[only]:
                knots.append(comp)
    knots.sort(key=lambda s: tuple(sorted(s)))
    return tuple(knots)


def find_deadlocked_p_of_q(
    out_edges: dict[str, list[str]],
    thresholds: dict[str, int],
) -> GeneralizedAnalysis:
    """Bộ giải tập trung chính xác (bất động điểm đơn điệu) cho mô hình p-trong-q.

    Quy ước: p_u = 0 nếu tiến trình đang hoạt động (không bị chặn),
             p_u = 1 là mô hình OR, p_u = |D(u)| là mô hình AND.
    """
    nodes, adj, p_map = _normalize_graph(out_edges, thresholds)
    in_adj: dict[str, list[str]] = {u: [] for u in nodes}
    for u in nodes:
        if p_map[u] > 0:
            for v in adj[u]:
                in_adj[v].append(u)

    remaining: dict[str, int] = dict(p_map)
    queue: deque[str] = deque(u for u in nodes if remaining[u] == 0)
    unblocked: list[str] = []
    seen_free: set[str] = set(queue)

    while queue:
        w = queue.popleft()
        unblocked.append(w)
        for u in in_adj[w]:
            if u in seen_free:
                continue
            remaining[u] -= 1
            if remaining[u] == 0:
                seen_free.add(u)
                queue.append(u)

    deadlocked = frozenset(u for u in nodes if u not in seen_free)
    or_knots = find_or_knots(out_edges, thresholds) if all(
        p_map[u] <= 1 for u in nodes
    ) else ()
    return GeneralizedAnalysis(
        deadlocked=deadlocked,
        unblocked_order=tuple(unblocked),
        or_knots=or_knots,
    )


def detect_bracha_toueg_pq(
    out_edges: dict[str, list[str]],
    thresholds: dict[str, int],
    initiator: str,
) -> BrachaTouegResult:
    """Mô phỏng giao thức phân tán 2 pha Bracha & Toueg (1987): NOTIFY/DONE và GRANT/ACK."""
    nodes, adj, p_map = _normalize_graph(out_edges, thresholds)
    if initiator not in adj:
        raise ValueError(f"Đỉnh khởi tạo {initiator} không tồn tại trong đồ thị.")

    notified: set[str] = set()
    free: set[str] = set()
    sent_done: set[str] = set()
    requests: dict[str, int] = {}
    parent: dict[str, str | None] = {}
    grant_parent: dict[str, str | None] = {}
    num_done: dict[str, int] = {u: 0 for u in nodes}
    num_ack: dict[str, int] = {u: 0 for u in nodes}
    waiters: dict[str, set[str]] = {u: set() for u in nodes}
    granted_to: dict[str, set[str]] = {u: set() for u in nodes}
    done_after_ack: dict[str, set[str]] = {u: set() for u in nodes}

    msg_queue: deque[tuple[str, str, str]] = deque()
    breakdown: dict[str, int] = {"NOTIFY": 0, "DONE": 0, "GRANT": 0, "ACK": 0}

    def send(src: str, dst: str, kind: str) -> None:
        breakdown[kind] += 1
        msg_queue.append((src, dst, kind))

    def maybe_finish_notify(u: str) -> None:
        if num_done[u] == 0 and num_ack[u] == 0 and u not in sent_done:
            sent_done.add(u)
            p = parent[u]
            if p is not None:
                send(u, p, "DONE")

    def make_free(u: str, cause_sender: str | None) -> None:
        free.add(u)
        grant_parent[u] = cause_sender
        targets = sorted(waiters[u])
        waiters[u].clear()
        num_ack[u] = len(targets)
        for w in targets:
            granted_to[u].add(w)
            send(u, w, "GRANT")
        if num_ack[u] == 0:
            if cause_sender is not None:
                send(u, cause_sender, "ACK")
            maybe_finish_notify(u)

    def handle_notify(src: str | None, u: str) -> None:
        if u not in notified:
            notified.add(u)
            parent[u] = src
            requests[u] = p_map[u]
            if src is not None:
                waiters[u].add(src)
            if requests[u] == 0:
                num_done[u] = 0
                make_free(u, None)
            else:
                num_done[u] = len(adj[u])
                for v in adj[u]:
                    send(u, v, "NOTIFY")
        elif src is not None:
            if u not in free:
                waiters[u].add(src)
                send(u, src, "DONE")
            elif src not in granted_to[u]:
                granted_to[u].add(src)
                done_after_ack[u].add(src)
                send(u, src, "GRANT")
            else:
                send(u, src, "DONE")

    def handle_grant(src: str, u: str) -> None:
        if u in free:
            send(u, src, "ACK")
            return
        requests[u] -= 1
        if requests[u] == 0:
            make_free(u, src)
        else:
            send(u, src, "ACK")

    def handle_ack(src: str, u: str) -> None:
        if src in done_after_ack[u]:
            done_after_ack[u].remove(src)
            send(u, src, "DONE")
            return
        num_ack[u] -= 1
        if num_ack[u] == 0:
            gp = grant_parent[u]
            if gp is not None:
                send(u, gp, "ACK")
            maybe_finish_notify(u)

    def handle_done(u: str) -> None:
        num_done[u] -= 1
        maybe_finish_notify(u)

    handle_notify(None, initiator)

    while msg_queue:
        src, dst, kind = msg_queue.popleft()
        if kind == "NOTIFY":
            handle_notify(src, dst)
        elif kind == "GRANT":
            handle_grant(src, dst)
        elif kind == "ACK":
            handle_ack(src, dst)
        elif kind == "DONE":
            handle_done(dst)

    return BrachaTouegResult(
        initiator=initiator,
        is_deadlocked=(initiator not in free),
        free_nodes=frozenset(free),
        messages_sent=sum(breakdown.values()),
        message_breakdown=breakdown,
    )
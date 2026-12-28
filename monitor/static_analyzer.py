from __future__ import annotations

import ast
from dataclasses import dataclass

from core.graph import DirectedGraph


@dataclass(frozen=True)
class LockOrderEdge:
    src: str
    dst: str
    lineno: int
    func_name: str


@dataclass
class StaticAnalysisResult:
    locks: list[str]
    edges: list[LockOrderEdge]
    cycles: list[list[str]]

    @property
    def has_risk(self) -> bool:
        return len(self.cycles) > 0


def _expr_to_lock_name(node: ast.AST) -> str | None:
    """Trích tên khóa từ biến (lock_a), thuộc tính (self.lock_a) hoặc lời gọi read_lock()."""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        if node.func.attr in {"read_lock", "write_lock"}:
            return _expr_to_lock_name(node.func.value)
        return None
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _expr_to_lock_name(node.value)
        return f"{base}.{node.attr}" if base else node.attr
    if isinstance(node, ast.Subscript):
        base = _expr_to_lock_name(node.value)
        if base:
            return f"{base}[{ast.unparse(node.slice)}]"
    return None


class _LockOrderVisitor(ast.NodeVisitor):
    def __init__(self) -> None:
        self.edges: list[LockOrderEdge] = []
        self.locks: set[str] = set()
        self._func_name = "<module>"
        self._held: list[str] = []

    def _record_acquire(self, lock_name: str, lineno: int) -> None:
        self.locks.add(lock_name)
        for held_lock in self._held:
            if held_lock != lock_name:
                self.edges.append(LockOrderEdge(held_lock, lock_name, lineno, self._func_name))
        self._held.append(lock_name)

    def _record_release(self, lock_name: str) -> None:
        for idx in range(len(self._held) - 1, -1, -1):
            if self._held[idx] == lock_name:
                self._held.pop(idx)
                break

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        prev_func, prev_held = self._func_name, self._held
        self._func_name = node.name
        self._held = []
        self.generic_visit(node)
        self._func_name, self._held = prev_func, prev_held

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        prev_func, prev_held = self._func_name, self._held
        self._func_name = node.name
        self._held = []
        self.generic_visit(node)
        self._func_name, self._held = prev_func, prev_held

    def visit_With(self, node: ast.With) -> None:
        acquired_here: list[str] = []
        for item in node.items:
            name = _expr_to_lock_name(item.context_expr)
            if name:
                self._record_acquire(name, node.lineno)
                acquired_here.append(name)
        for stmt in node.body:
            self.visit(stmt)
        for name in reversed(acquired_here):
            self._record_release(name)

    def visit_Call(self, node: ast.Call) -> None:
        if isinstance(node.func, ast.Attribute):
            lock_name = _expr_to_lock_name(node.func.value)
            if lock_name:
                if node.func.attr in {"acquire", "acquire_read", "acquire_write"}:
                    self._record_acquire(lock_name, node.lineno)
                elif node.func.attr in {"release", "release_read", "release_write"}:
                    self._record_release(lock_name)
        self.generic_visit(node)


def analyze_source(source: str) -> StaticAnalysisResult:
    """Phân tích tĩnh mã nguồn Python, trả về các chu trình thứ tự khóa gây nguy cơ bế tắc."""
    tree = ast.parse(source)
    visitor = _LockOrderVisitor()
    visitor.visit(tree)

    sorted_locks = sorted(visitor.locks)
    id_of = {name: i for i, name in enumerate(sorted_locks)}
    name_of = {i: name for name, i in id_of.items()}

    g = DirectedGraph()
    for name in sorted_locks:
        g.add_node(id_of[name])
    for e in visitor.edges:
        g.add_edge(id_of[e.src], id_of[e.dst])

    cycles: list[list[str]] = []
    for comp in g.non_trivial_sccs():
        sub = g.induced_subgraph(comp)
        cyc = sub.find_cycle_dfs()
        if cyc:
            cycles.append([name_of[u] for u in cyc])

    return StaticAnalysisResult(locks=sorted_locks, edges=visitor.edges, cycles=cycles)
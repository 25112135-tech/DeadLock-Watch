from __future__ import annotations
from dataclasses import dataclass

from core.graph import DirectedGraph
from core.victim import VictimResult, select_victims

PG_WAIT_QUERY = """
SELECT
    blocked.pid AS waiting_pid,
    blocker.pid AS blocking_pid,
    COALESCE(blocked_locks.relation::regclass::text, blocked_locks.locktype) AS resource,
    COALESCE(blocked.query, '') AS waiting_query,
    EXTRACT(EPOCH FROM (now() - blocked.xact_start))::float8 AS tx_age_sec
FROM pg_catalog.pg_locks blocked_locks
JOIN pg_catalog.pg_stat_activity blocked
    ON blocked.pid = blocked_locks.pid
JOIN pg_catalog.pg_locks blocking_locks
    ON blocking_locks.locktype = blocked_locks.locktype
    AND blocking_locks.database IS NOT DISTINCT FROM blocked_locks.database
    AND blocking_locks.relation IS NOT DISTINCT FROM blocked_locks.relation
    AND blocking_locks.page IS NOT DISTINCT FROM blocked_locks.page
    AND blocking_locks.tuple IS NOT DISTINCT FROM blocked_locks.tuple
    AND blocking_locks.virtualxid IS NOT DISTINCT FROM blocked_locks.virtualxid
    AND blocking_locks.transactionid IS NOT DISTINCT FROM blocked_locks.transactionid
    AND blocking_locks.classid IS NOT DISTINCT FROM blocked_locks.classid
    AND blocking_locks.objid IS NOT DISTINCT FROM blocked_locks.objid
    AND blocking_locks.objsubid IS NOT DISTINCT FROM blocked_locks.objsubid
    AND blocking_locks.pid != blocked_locks.pid
JOIN pg_catalog.pg_stat_activity blocker
    ON blocker.pid = blocking_locks.pid
WHERE NOT blocked_locks.granted
  AND blocking_locks.granted;
"""


@dataclass(frozen=True)
class PGWaitRow:
    waiting_pid: int
    blocking_pid: int
    resource: str
    waiting_query: str
    tx_age_sec: float


@dataclass
class PGDeadlockReport:
    has_deadlock: bool
    edges: list[tuple[int, int, str]]
    cycle: list[int] | None
    sccs: list[list[int]]
    victim: VictimResult
    queries: dict[int, str]


def build_report_from_pg_rows(rows: list[PGWaitRow]) -> PGDeadlockReport:
    """Dựng đồ thị chờ từ kết quả pg_locks; dùng tuổi giao dịch làm chi phí chọn nạn nhân."""
    g = DirectedGraph()
    edges: list[tuple[int, int, str]] = []
    costs: dict[int, float] = {}
    queries: dict[int, str] = {}

    for r in rows:
        g.add_edge(r.waiting_pid, r.blocking_pid)
        edges.append((r.waiting_pid, r.blocking_pid, r.resource))
        costs[r.waiting_pid] = max(0.01, r.tx_age_sec)
        queries[r.waiting_pid] = r.waiting_query

    cycle = g.find_cycle_dfs()
    sccs = g.non_trivial_sccs()
    victim = select_victims(g, costs=costs)
    return PGDeadlockReport(
        has_deadlock=bool(sccs),
        edges=edges,
        cycle=cycle,
        sccs=sccs,
        victim=victim,
        queries=queries,
    )


def inspect_postgres(dsn: str) -> PGDeadlockReport:
    """Truy vấn trực tiếp PostgreSQL (cần cài `pip install psycopg[binary]`)."""
    try:
        import psycopg  # pyright: ignore[reportMissingImports]
    except ImportError as exc:
        raise RuntimeError(
            "Cần cài đặt psycopg[binary] để sử dụng inspect_postgres()"
        ) from exc

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(PG_WAIT_QUERY)
            raw_rows = cur.fetchall()

    rows = [
        PGWaitRow(
            waiting_pid=int(r[0]),
            blocking_pid=int(r[1]),
            resource=str(r[2]),
            waiting_query=str(r[3]),
            tx_age_sec=float(r[4] or 0.01),
        )
        for r in raw_rows
    ]
    return build_report_from_pg_rows(rows)
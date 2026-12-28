"""Benchmark N2 & R8: Quy mô đồ thị (10^5 đỉnh, 10^6 cung) và overhead theo dõi khóa."""

from __future__ import annotations

import argparse
import cProfile
import io
import pstats
import random
import statistics
import threading
import time
from collections.abc import Callable

from core.pearce_kelly import PearceKellyDAG
from monitor.tracked_locks import LockMonitor, TrackedLock


def summarize_median_iqr(samples: list[float]) -> tuple[float, float]:
    """Trả về (median, IQR = Q3 - Q1) từ mẫu đo."""
    med = statistics.median(samples)
    if len(samples) < 4:
        return med, max(samples) - min(samples)
    qs = statistics.quantiles(samples, n=4, method="inclusive")
    return med, qs[2] - qs[0]


def generate_dag_edges(
    num_nodes: int, num_edges: int, seed: int
) -> list[tuple[int, int]]:
    """Sinh đồ thị DAG thưa có thứ tự tô-pô ẩn + 5% cung ngược kiểm thử."""
    rng = random.Random(seed)
    order = list(range(num_nodes))
    rng.shuffle(order)
    edges: list[tuple[int, int]] = []
    for _ in range(num_edges):
        a = rng.randrange(num_nodes - 1)
        span = min(num_nodes - 1 - a, 64)
        b = a + rng.randint(1, span)
        if rng.random() < 0.05:
            edges.append((order[b], order[a]))
        else:
            edges.append((order[a], order[b]))
    return edges


def bench_pearce_kelly(
    num_nodes: int, num_edges: int, runs: int, enable_profile: bool
) -> None:
    print(f"\n[1] Benchmark PearceKellyDAG: V={num_nodes:,}, E={num_edges:,}, runs={runs}")
    edges = generate_dag_edges(num_nodes, num_edges, seed=42)
    times: list[float] = []

    def run_once() -> None:
        dag = PearceKellyDAG()
        for i in range(num_nodes):
            dag.add_node(i)
        for u, v in edges:
            dag.add_edge(u, v)

    for r in range(runs):
        t0 = time.perf_counter()
        if enable_profile and r == 0:
            pr = cProfile.Profile()
            pr.enable()
            run_once()
            pr.disable()
            buf = io.StringIO()
            pstats.Stats(pr, stream=buf).sort_stats("tottime").print_stats(10)
            print("--- cProfile (Top 10 hàm tốn thời gian nhất - PearceKellyDAG) ---")
            print(buf.getvalue())
        else:
            run_once()
        times.append(time.perf_counter() - t0)

    med, iqr = summarize_median_iqr(times)
    throughput = num_edges / med
    print(
        f"  Median: {med:.4f}s | IQR: {iqr:.4f}s | Thông lượng: {throughput:,.0f} cạnh/giây"
    )


def _run_lock_workload(
    n_threads: int,
    ops_per_thread: int,
    make_lock: Callable[[int], object],
) -> float:
    locks = [make_lock(i) for i in range(n_threads)]
    barrier = threading.Barrier(n_threads)

    def worker(idx: int) -> None:
        lk = locks[idx]
        barrier.wait()
        for _ in range(ops_per_thread):
            with lk:  # type: ignore[attr-defined]
                pass

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n_threads)]
    t0 = time.perf_counter()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return time.perf_counter() - t0


def bench_lock_overhead(
    n_threads: int, ops_per_thread: int, runs: int, enable_profile: bool
) -> None:
    total_ops = n_threads * ops_per_thread
    print(
        f"\n[2] Benchmark Overhead khóa: {n_threads} luồng x {ops_per_thread} ops "
        f"= {total_ops:,} sự kiện khóa (runs={runs})"
    )
    raw_times: list[float] = []
    tracked_times: list[float] = []

    for r in range(runs):
        raw_times.append(
            _run_lock_workload(n_threads, ops_per_thread, lambda _: threading.Lock())
        )
        monitor = LockMonitor(record_events=False)
        if enable_profile and r == 0:
            pr = cProfile.Profile()
            pr.enable()
            dt = _run_lock_workload(
                n_threads,
                ops_per_thread,
                lambda i, m=monitor: TrackedLock(f"L{i}", m),
            )
            pr.disable()
            tracked_times.append(dt)
            buf = io.StringIO()
            pstats.Stats(pr, stream=buf).sort_stats("tottime").print_stats(10)
            print("--- cProfile (Top 10 hàm tốn thời gian nhất - TrackedLock) ---")
            print(buf.getvalue())
        else:
            tracked_times.append(
                _run_lock_workload(
                    n_threads,
                    ops_per_thread,
                    lambda i, m=monitor: TrackedLock(f"L{i}", m),
                )
            )

    raw_med, raw_iqr = summarize_median_iqr(raw_times)
    trk_med, trk_iqr = summarize_median_iqr(tracked_times)
    overhead_pct = ((trk_med - raw_med) / raw_med) * 100.0 if raw_med > 0 else 0.0
    print(f"  threading.Lock : Median={raw_med:.4f}s | IQR={raw_iqr:.4f}s")
    print(f"  TrackedLock    : Median={trk_med:.4f}s | IQR={trk_iqr:.4f}s")
    print(
        f"  Overhead       : {overhead_pct:+.2f}% | "
        f"Tốc độ TrackedLock: {total_ops / trk_med:,.0f} sự kiện/giây"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark N2/R8 cho DeadlockWatch")
    parser.add_argument(
        "--full",
        action="store_true",
        help="Chạy quy mô đầy đủ N2 (10^5 đỉnh / 10^6 cung & 1.000 luồng / 10^5 sự kiện)",
    )
    parser.add_argument(
        "--profile",
        action="store_true",
        help="In bảng cProfile để xác định điểm nghẽn cho vòng tối ưu R8",
    )
    args = parser.parse_args()

    if args.full:
        bench_pearce_kelly(
            num_nodes=100_000, num_edges=1_000_000, runs=5, enable_profile=args.profile
        )
        bench_lock_overhead(
            n_threads=1_000, ops_per_thread=100, runs=5, enable_profile=args.profile
        )
    else:
        bench_pearce_kelly(
            num_nodes=10_000, num_edges=50_000, runs=5, enable_profile=args.profile
        )
        bench_lock_overhead(
            n_threads=100, ops_per_thread=500, runs=5, enable_profile=args.profile
        )


if __name__ == "__main__":
    main()

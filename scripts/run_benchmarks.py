from __future__ import annotations

import argparse
import json
import os
import platform
import random
import statistics
import threading
import time
from pathlib import Path
from typing import Any

from core.graph import DirectedGraph
from core.pearce_kelly import PearceKellyDAG
from monitor.tracked_locks import LockMonitor, TrackedLock

FIXED_SEED = 2026


def get_machine_info() -> dict[str, Any]:
    ram_gb: float | None = None
    meminfo = Path("/proc/meminfo")
    if meminfo.exists():
        for line in meminfo.read_text(encoding="utf-8").splitlines():
            if line.startswith("MemTotal:"):
                parts = line.split()
                if len(parts) >= 2 and parts[1].isdigit():
                    ram_gb = round(int(parts[1]) / (1024 * 1024), 2)
                break
    return {
        "os": platform.platform(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "cpu_count": os.cpu_count(),
        "ram_gb": ram_gb,
    }


def summarize(samples: list[float]) -> dict[str, float]:
    median = statistics.median(samples)
    if len(samples) < 2:
        q1 = samples[0]
        q3 = samples[0]
    else:
        qs = statistics.quantiles(samples, n=4)
        q1 = qs[0]
        q3 = qs[2]
    return {
        "median": median,
        "q1": q1,
        "q3": q3,
        "iqr": q3 - q1,
        "min": min(samples),
        "max": max(samples),
    }


def _run_lock_load(
    use_tracked: bool,
    num_threads: int,
    ops_per_thread: int,
    num_locks: int,
) -> float:
    monitor = LockMonitor(record_events=False)
    locks: list[Any]
    if use_tracked:
        locks = [TrackedLock(f"L{i}", monitor) for i in range(num_locks)]
    else:
        locks = [threading.Lock() for _ in range(num_locks)]

    ready_count = 0
    ready_cond = threading.Condition()
    go_event = threading.Event()

    def worker(idx: int) -> None:
        nonlocal ready_count
        lock = locks[idx % num_locks]
        with ready_cond:
            ready_count += 1
            if ready_count == num_threads:
                ready_cond.notify()
        go_event.wait()
        for _ in range(ops_per_thread):
            with lock:
                pass

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(num_threads)]
    for t in threads:
        t.start()

    with ready_cond:
        while ready_count < num_threads:
            ready_cond.wait()

    t0 = time.perf_counter()
    go_event.set()
    for t in threads:
        t.join()
    return time.perf_counter() - t0


def bench_monitor_overhead(
    num_threads: int,
    ops_per_thread: int,
    num_locks: int,
    runs: int,
    warmup: int,
) -> dict[str, Any]:
    for _ in range(warmup):
        _run_lock_load(False, num_threads, ops_per_thread, num_locks)
        _run_lock_load(True, num_threads, ops_per_thread, num_locks)

    base_samples: list[float] = []
    mon_samples: list[float] = []
    for _ in range(runs):
        base_samples.append(_run_lock_load(False, num_threads, ops_per_thread, num_locks))
        mon_samples.append(_run_lock_load(True, num_threads, ops_per_thread, num_locks))

    base_stats = summarize(base_samples)
    mon_stats = summarize(mon_samples)
    overhead_pct = (
        ((mon_stats["median"] - base_stats["median"]) / base_stats["median"]) * 100.0
        if base_stats["median"] > 0
        else 0.0
    )
    total_events = num_threads * ops_per_thread * 2
    return {
        "num_threads": num_threads,
        "ops_per_thread": ops_per_thread,
        "num_locks": num_locks,
        "total_events": total_events,
        "baseline_sec": base_stats,
        "monitored_sec": mon_stats,
        "baseline_events_per_sec": total_events / max(1e-9, base_stats["median"]),
        "monitored_events_per_sec": total_events / max(1e-9, mon_stats["median"]),
        "overhead_pct": overhead_pct,
    }


def generate_edge_stream(
    num_nodes: int,
    num_edges: int,
    seed: int,
) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    rng = random.Random(seed)
    edges: list[tuple[int, int]] = []
    dag_edges: list[tuple[int, int]] = []
    for _ in range(num_edges):
        u = rng.randrange(num_nodes - 1)
        if rng.random() < 0.005:
            step = rng.randint(1, min(10, num_nodes - 1 - u))
            v = u + step
            edges.append((v, u))
            dag_edges.append((u, v))
        else:
            step = rng.randint(1, min(200, num_nodes - 1 - u))
            v = u + step
            edges.append((u, v))
            dag_edges.append((u, v))
    return edges, dag_edges


def _run_pearce_kelly(num_nodes: int, edges: list[tuple[int, int]]) -> tuple[float, int]:
    pk = PearceKellyDAG()
    for i in range(num_nodes):
        pk.add_node(i)
    cycles = 0
    t0 = time.perf_counter()
    for u, v in edges:
        if pk.add_edge(u, v):
            cycles += 1
    return time.perf_counter() - t0, cycles


def _measure_full_dfs(
    num_nodes: int,
    dag_edges: list[tuple[int, int]],
    sample_calls: int,
) -> list[float]:
    g = DirectedGraph()
    for i in range(num_nodes):
        g.add_node(i)
    for u, v in dag_edges:
        g.add_edge(u, v)
    samples: list[float] = []
    for _ in range(sample_calls):
        t0 = time.perf_counter()
        g.find_cycle_dfs()
        samples.append(time.perf_counter() - t0)
    return samples


def bench_graph_scaling(
    target_nodes: int,
    target_edges: int,
    seed: int,
    runs: int,
    warmup: int,
) -> list[dict[str, Any]]:
    candidates = [
        (1_000, 5_000),
        (5_000, 25_000),
        (10_000, 100_000),
        (target_nodes, target_edges),
    ]
    sizes: list[tuple[int, int]] = []
    for pair in candidates:
        if pair[0] <= target_nodes and pair[1] <= target_edges and pair not in sizes:
            sizes.append(pair)

    results: list[dict[str, Any]] = []
    for n, m in sizes:
        edges, dag_edges = generate_edge_stream(n, m, seed)
        pk_runs = runs if n < target_nodes else max(1, min(runs, 5))
        pk_warmup = warmup if n < target_nodes else min(warmup, 1)

        for _ in range(pk_warmup):
            _run_pearce_kelly(n, edges)

        pk_samples: list[float] = []
        cycles_found = 0
        for _ in range(pk_samples_count := pk_runs):
            elapsed, cycles_found = _run_pearce_kelly(n, edges)
            pk_samples.append(elapsed)

        dfs_samples = _measure_full_dfs(n, dag_edges, sample_calls=min(5, max(2, pk_samples_count)))
        pk_stats = summarize(pk_samples)
        dfs_single_stats = summarize(dfs_samples)
        results.append(
            {
                "num_nodes": n,
                "num_edges": m,
                "cycles_rejected": cycles_found,
                "pearce_kelly_total_sec": pk_stats,
                "dfs_single_call_sec": dfs_single_stats,
                "dfs_estimated_total_sec": dfs_single_stats["median"] * m,
            }
        )
    return results


def save_plots(data: dict[str, Any], plot_dir: Path) -> None:
    import matplotlib.pyplot as plt

    plot_dir.mkdir(parents=True, exist_ok=True)
    mon = data["monitor_overhead"]
    labels = ["threading.Lock", "TrackedLock"]
    medians = [mon["baseline_sec"]["median"], mon["monitored_sec"]["median"]]
    iqrs = [mon["baseline_sec"]["iqr"], mon["monitored_sec"]["iqr"]]

    fig, ax = plt.subplots(figsize=(6, 4))
    ax.bar(labels, medians, yerr=iqrs, capsize=6)
    ax.set_ylabel("Thời gian (giây)")
    ax.set_title(
        f"Overhead giám sát: {mon['overhead_pct']:.2f}% ({mon['num_threads']} luồng)"
    )
    fig.tight_layout()
    fig.savefig(plot_dir / "monitor_overhead.png", dpi=150)
    plt.close(fig)

    scaling = data["graph_scaling"]
    xs = [row["num_nodes"] for row in scaling]
    pk_ys = [row["pearce_kelly_total_sec"]["median"] for row in scaling]
    dfs_ys = [row["dfs_estimated_total_sec"] for row in scaling]

    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.loglog(xs, pk_ys, marker="o", label="Pearce-Kelly (thực đo)")
    ax.loglog(xs, dfs_ys, marker="s", linestyle="--", label="DFS toàn bộ (ước tính)")
    ax.set_xlabel("Số đỉnh |V|")
    ax.set_ylabel("Tổng thời gian (giây)")
    ax.set_title("So sánh Pearce-Kelly vs. chạy lại DFS toàn bộ")
    ax.grid(True, which="both", alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(plot_dir / "graph_scaling.png", dpi=150)
    plt.close(fig)


def compare_results(before_path: Path, after_path: Path) -> None:
    before = json.loads(before_path.read_text(encoding="utf-8"))
    after = json.loads(after_path.read_text(encoding="utf-8"))

    b_mon = before["monitor_overhead"]
    a_mon = after["monitor_overhead"]
    b_t = b_mon["monitored_sec"]["median"]
    a_t = a_mon["monitored_sec"]["median"]
    mon_speedup = b_t / max(1e-9, a_t)

    b_pk = before["graph_scaling"][-1]["pearce_kelly_total_sec"]
    a_pk = after["graph_scaling"][-1]["pearce_kelly_total_sec"]
    pk_speedup = b_pk["median"] / max(1e-9, a_pk["median"])

    print("| Hạng mục | Trước (Median ± IQR) | Sau (Median ± IQR) | Speedup |")
    print("| :--- | :--- | :--- | :--- |")
    print(
        f"| Monitor overhead (%) | {b_mon['overhead_pct']:.2f}% | {a_mon['overhead_pct']:.2f}% | - |"
    )
    print(
        f"| TrackedLock (s) | {b_t:.4f} ± {b_mon['monitored_sec']['iqr']:.4f} "
        f"| {a_t:.4f} ± {a_mon['monitored_sec']['iqr']:.4f} | {mon_speedup:.2f}x |"
    )
    print(
        f"| Pearce-Kelly ({before['graph_scaling'][-1]['num_nodes']} đỉnh, s) "
        f"| {b_pk['median']:.4f} ± {b_pk['iqr']:.4f} "
        f"| {a_pk['median']:.4f} ± {a_pk['iqr']:.4f} | {pk_speedup:.2f}x |"
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=FIXED_SEED)
    parser.add_argument("--threads", type=int, default=1_000)
    parser.add_argument("--ops-per-thread", type=int, default=100)
    parser.add_argument("--num-locks", type=int, default=100)
    parser.add_argument("--nodes", type=int, default=100_000)
    parser.add_argument("--edges", type=int, default=1_000_000)
    parser.add_argument("--runs", type=int, default=15)
    parser.add_argument("--warmup", type=int, default=2)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--plot-dir", type=Path, default=None)
    parser.add_argument("--profile-only", action="store_true")
    parser.add_argument("--compare", nargs=2, type=Path, default=None)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.compare:
        compare_results(args.compare[0], args.compare[1])
        return

    runs = 1 if args.profile_only else args.runs
    warmup = 0 if args.profile_only else args.warmup
    nodes = min(args.nodes, 50_000) if args.profile_only else args.nodes
    edges = min(args.edges, 200_000) if args.profile_only else args.edges

    results: dict[str, Any] = {
        "seed": args.seed,
        "machine": get_machine_info(),
        "monitor_overhead": bench_monitor_overhead(
            num_threads=args.threads,
            ops_per_thread=args.ops_per_thread,
            num_locks=args.num_locks,
            runs=runs,
            warmup=warmup,
        ),
        "graph_scaling": bench_graph_scaling(
            target_nodes=nodes,
            target_edges=edges,
            seed=args.seed,
            runs=runs,
            warmup=warmup,
        ),
    }

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(results, indent=2), encoding="utf-8")

    if args.plot_dir:
        save_plots(results, args.plot_dir)

    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
    
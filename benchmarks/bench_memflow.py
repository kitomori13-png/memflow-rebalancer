import multiprocessing as mp
import pickle
import time
import tracemalloc
from dataclasses import dataclass
from memflow_rebalancer import SharedArena, ZeroCopyRing, MemoryGuard, GuardConfig


@dataclass
class BenchResult:
    method: str
    num_messages: int
    message_size: int
    duration_sec: float
    throughput_msg_per_sec: float
    throughput_mb_per_sec: float
    peak_memory_mb: float
    avg_memory_mb: float


def benchmark_pickle_queue(num_messages: int, message_size: int) -> BenchResult:
    queue = mp.Queue()
    test_data = b'X' * message_size

    tracemalloc.start()
    start = time.monotonic()

    for i in range(num_messages):
        queue.put(test_data)

    for i in range(num_messages):
        _ = queue.get()

    duration = time.monotonic() - start
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    throughput_msg = num_messages / duration if duration > 0 else 0
    throughput_mb = (num_messages * message_size) / (1024 * 1024 * duration) if duration > 0 else 0

    return BenchResult(
        method="pickle_queue",
        num_messages=num_messages,
        message_size=message_size,
        duration_sec=duration,
        throughput_msg_per_sec=throughput_msg,
        throughput_mb_per_sec=throughput_mb,
        peak_memory_mb=peak / (1024 * 1024),
        avg_memory_mb=current / (1024 * 1024),
    )


def benchmark_zerocopy_ring(num_messages: int, message_size: int) -> BenchResult:
    arena = SharedArena(capacity=10 * 1024 * 1024)
    ring = ZeroCopyRing(arena=arena, max_capacity=num_messages * 2)
    test_data = b'X' * message_size

    tracemalloc.start()
    start = time.monotonic()

    for i in range(num_messages):
        block = arena.allocate(message_size)
        block.write(test_data)
        ring.enqueue(block)

    for i in range(num_messages):
        block = ring.dequeue()
        if block:
            _ = block.read()
            block.free()

    duration = time.monotonic() - start
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    throughput_msg = num_messages / duration if duration > 0 else 0
    throughput_mb = (num_messages * message_size) / (1024 * 1024 * duration) if duration > 0 else 0

    arena._mm.close()

    return BenchResult(
        method="zerocopy_ring",
        num_messages=num_messages,
        message_size=message_size,
        duration_sec=duration,
        throughput_msg_per_sec=throughput_msg,
        throughput_mb_per_sec=throughput_mb,
        peak_memory_mb=peak / (1024 * 1024),
        avg_memory_mb=current / (1024 * 1024),
    )


def benchmark_memoryguard_arena(num_messages: int, message_size: int) -> BenchResult:
    guard_config = GuardConfig(max_memory_bytes=50 * 1024 * 1024, ttl_seconds=300)
    guard = MemoryGuard(config=guard_config)
    test_data = b'X' * message_size

    tracemalloc.start()
    start = time.monotonic()

    for i in range(num_messages):
        arena = guard.acquire_arena(10 * 1024 * 1024)
        block = arena.allocate(message_size)
        block.write(test_data)
        _ = block.read()
        block.free()

    duration = time.monotonic() - start
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    throughput_msg = num_messages / duration if duration > 0 else 0
    throughput_mb = (num_messages * message_size) / (1024 * 1024 * duration) if duration > 0 else 0

    return BenchResult(
        method="memoryguard_arena",
        num_messages=num_messages,
        message_size=message_size,
        duration_sec=duration,
        throughput_msg_per_sec=throughput_msg,
        throughput_mb_per_sec=throughput_mb,
        peak_memory_mb=peak / (1024 * 1024),
        avg_memory_mb=current / (1024 * 1024),
    )


def print_results(results: list[BenchResult]) -> None:
    print("\n" + "="*120)
    print(f"{'Method':<25} {'Messages':<12} {'Size(B)':<12} {'Duration(s)':<15} {'Msg/s':<15} {'MB/s':<15} {'Peak(MB)':<15} {'Avg(MB)':<15}")
    print("="*120)
    for r in results:
        print(f"{r.method:<25} {r.num_messages:<12} {r.message_size:<12} {r.duration_sec:<15.6f} {r.throughput_msg_per_sec:<15.2f} {r.throughput_mb_per_sec:<15.2f} {r.peak_memory_mb:<15.2f} {r.avg_memory_mb:<15.2f}")
    print("="*120)


def main():
    print("memflow-rebalancer Benchmark Suite")
    print("====================================\n")

    test_configs = [
        (1000, 1024),
        (1000, 10240),
        (100, 1024 * 1024),
    ]

    for num_msg, msg_size in test_configs:
        print(f"\nRunning benchmarks for {num_msg} messages of {msg_size}B each...")
        results = []

        try:
            result = benchmark_pickle_queue(num_msg, msg_size)
            results.append(result)
            print(f"  ✓ pickle_queue: {result.duration_sec:.6f}s, {result.throughput_mb_per_sec:.2f} MB/s")
        except Exception as e:
            print(f"  ✗ pickle_queue: {e}")

        try:
            result = benchmark_zerocopy_ring(num_msg, msg_size)
            results.append(result)
            print(f"  ✓ zerocopy_ring: {result.duration_sec:.6f}s, {result.throughput_mb_per_sec:.2f} MB/s")
        except Exception as e:
            print(f"  ✗ zerocopy_ring: {e}")

        try:
            result = benchmark_memoryguard_arena(num_msg, msg_size)
            results.append(result)
            print(f"  ✓ memoryguard_arena: {result.duration_sec:.6f}s, {result.throughput_mb_per_sec:.2f} MB/s")
        except Exception as e:
            print(f"  ✗ memoryguard_arena: {e}")

        print_results(results)

        if len(results) >= 2:
            speedup = results[1].throughput_mb_per_sec / results[0].throughput_mb_per_sec
            print(f"\n  Speedup (zerocopy vs pickle): {speedup:.2f}x")
            mem_reduction = (results[0].peak_memory_mb - results[1].peak_memory_mb) / results[0].peak_memory_mb * 100
            print(f"  Memory reduction: {mem_reduction:.1f}%")


if __name__ == "__main__":
    main()

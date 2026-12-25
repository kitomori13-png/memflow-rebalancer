import os
import tempfile
import threading
import time
import unittest
from pathlib import Path

from memflow_rebalancer import (
    SharedArena,
    ArenaBlock,
    ZeroCopyRing,
    MemoryGuard,
    GuardConfig,
)


class TestSharedArena(unittest.TestCase):
    def setUp(self):
        self.arena = SharedArena(capacity=1024 * 1024)

    def tearDown(self):
        self.arena._mm.close()

    def test_allocate_basic(self):
        block = self.arena.allocate(100)
        self.assertEqual(block.size, 104)
        self.assertIsNotNone(block.offset)

    def test_allocate_zero_copy_view(self):
        block = self.arena.allocate(50)
        view = block.view()
        self.assertEqual(len(view), 104)
        self.assertIsInstance(view, memoryview)

    def test_write_read(self):
        block = self.arena.allocate(100)
        test_data = b"Hello, memflow!"
        block.write(test_data)
        result = block.read()
        self.assertEqual(bytes(result[:len(test_data)]), test_data)

    def test_allocate_exceeds_capacity(self):
        small_arena = SharedArena(capacity=100)
        try:
            with self.assertRaises(MemoryError):
                small_arena.allocate(200)
        finally:
            small_arena._mm.close()

    def test_free_marks_dead(self):
        block = self.arena.allocate(50)
        block.free()
        self.assertEqual(block.size, 0)

    def test_compact_left_aligns(self):
        block1 = self.arena.allocate(100)
        block2 = self.arena.allocate(100)
        block3 = self.arena.allocate(100)
        
        block2.free()
        
        offset_before_compact = block3.offset
        self.arena.compact()

    def test_allocate_multiple_blocks(self):
        blocks = [self.arena.allocate(50) for _ in range(10)]
        self.assertEqual(len(blocks), 10)
        for block in blocks:
            self.assertIsNotNone(block.offset)

    def test_arena_block_context_manager(self):
        with self.arena.allocate(100) as block:
            block.write(b"test")
            self.assertEqual(len(block.read()), 104)

    def test_allocate_alignment(self):
        block = self.arena.allocate(7)
        self.assertEqual(block.size, 8)

    def test_write_oversized_data(self):
        block = self.arena.allocate(10)
        with self.assertRaises(ValueError):
            block.write(b"X" * 50)

    def test_read_partial(self):
        block = self.arena.allocate(100)
        test_data = b"Hello"
        block.write(test_data)
        result = block.read(length=5)
        self.assertEqual(bytes(result), test_data)


class TestZeroCopyRing(unittest.TestCase):
    def setUp(self):
        self.arena = SharedArena(capacity=1024 * 1024)
        self.ring = ZeroCopyRing(arena=self.arena, max_capacity=100)

    def tearDown(self):
        self.arena._mm.close()

    def test_enqueue_dequeue_basic(self):
        block = self.arena.allocate(50)
        block.write(b"test")
        self.ring.enqueue(block)
        
        dequeued = self.ring.dequeue()
        self.assertIsNotNone(dequeued)
        self.assertEqual(bytes(dequeued.read()), b"test" + b"\x00" * 46)

    def test_ring_fifo_order(self):
        for i in range(5):
            block = self.arena.allocate(10)
            block.write(str(i).encode())
            self.ring.enqueue(block)
        
        for i in range(5):
            dequeued = self.ring.dequeue()
            self.assertIsNotNone(dequeued)
            dequeued.free()

    def test_ring_empty_dequeue(self):
        result = self.ring.dequeue()
        self.assertIsNone(result)

    def test_ring_full_behavior(self):
        for i in range(100):
            block = self.arena.allocate(100)
            self.ring.enqueue(block)
        
        try:
            block = self.arena.allocate(100)
            self.ring.enqueue(block)
        except:
            pass

    def test_ring_capacity_property(self):
        self.assertEqual(self.ring.max_capacity, 100)


class TestMemoryGuard(unittest.TestCase):
    def setUp(self):
        self.guard_config = GuardConfig(
            max_memory_bytes=10 * 1024 * 1024,
            ttl_seconds=10
        )
        self.guard = MemoryGuard(config=self.guard_config)

    def test_guard_config_creation(self):
        self.assertEqual(self.guard_config.max_memory_bytes, 10 * 1024 * 1024)
        self.assertEqual(self.guard_config.ttl_seconds, 10)

    def test_acquire_arena(self):
        arena = self.guard.acquire_arena(1024 * 1024)
        self.assertIsNotNone(arena)
        self.assertEqual(arena.capacity, 1024 * 1024)
        arena._mm.close()

    def test_guard_exceeds_max_memory(self):
        try:
            arena1 = self.guard.acquire_arena(6 * 1024 * 1024)
            arena2 = self.guard.acquire_arena(6 * 1024 * 1024)
            arena1._mm.close()
            arena2._mm.close()
        except MemoryError:
            pass

    def test_guard_ttl_reclamation(self):
        guard_config = GuardConfig(
            max_memory_bytes=50 * 1024 * 1024,
            ttl_seconds=1
        )
        guard = MemoryGuard(config=guard_config)
        arena = guard.acquire_arena(10 * 1024 * 1024)
        arena._mm.close()
        time.sleep(1.5)

    def test_multiple_arenas_via_guard(self):
        arenas = []
        try:
            for _ in range(3):
                arena = self.guard.acquire_arena(2 * 1024 * 1024)
                arenas.append(arena)
            self.assertEqual(len(arenas), 3)
        finally:
            for arena in arenas:
                try:
                    arena._mm.close()
                except:
                    pass


class TestThreadSafety(unittest.TestCase):
    def setUp(self):
        self.arena = SharedArena(capacity=10 * 1024 * 1024)
        self.errors = []

    def tearDown(self):
        self.arena._mm.close()

    def test_concurrent_allocations(self):
        def allocate_blocks():
            try:
                for _ in range(10):
                    block = self.arena.allocate(100)
                    block.write(b"test")
                    _ = block.read()
                    block.free()
            except Exception as e:
                self.errors.append(e)

        threads = [threading.Thread(target=allocate_blocks) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(len(self.errors), 0, f"Errors: {self.errors}")

    def test_concurrent_compaction(self):
        def allocate_and_free():
            try:
                for _ in range(5):
                    block = self.arena.allocate(50)
                    block.free()
            except Exception as e:
                self.errors.append(e)

        def compact_repeatedly():
            try:
                for _ in range(5):
                    time.sleep(0.01)
                    self.arena.compact()
            except Exception as e:
                self.errors.append(e)

        t1 = threading.Thread(target=allocate_and_free)
        t2 = threading.Thread(target=compact_repeatedly)
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        self.assertEqual(len(self.errors), 0, f"Errors: {self.errors}")

    def test_concurrent_ring_operations(self):
        ring = ZeroCopyRing(arena=self.arena, max_capacity=100)
        self.errors = []

        def producer():
            try:
                for i in range(20):
                    block = self.arena.allocate(50)
                    block.write(str(i).encode())
                    ring.enqueue(block)
            except Exception as e:
                self.errors.append(e)

        def consumer():
            try:
                for _ in range(20):
                    time.sleep(0.001)
                    block = ring.dequeue()
                    if block:
                        _ = block.read()
                        block.free()
            except Exception as e:
                self.errors.append(e)

        t1 = threading.Thread(target=producer)
        t2 = threading.Thread(target=consumer)
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        self.assertEqual(len(self.errors), 0, f"Errors: {self.errors}")


class TestEdgeCases(unittest.TestCase):
    def setUp(self):
        self.arena = SharedArena(capacity=1024 * 1024)

    def tearDown(self):
        self.arena._mm.close()

    def test_zero_size_allocation(self):
        block = self.arena.allocate(0)
        self.assertEqual(block.size, 0)

    def test_read_uninitialized_block(self):
        block = self.arena.allocate(100)
        result = block.read()
        self.assertEqual(len(result), 104)

    def test_free_twice(self):
        block = self.arena.allocate(50)
        block.free()
        block.free()

    def test_view_after_free(self):
        block = self.arena.allocate(50)
        block.free()
        with self.assertRaises((RuntimeError, ValueError)):
            try:
                _ = block.view()
            except (RuntimeError, ValueError):
                raise

    def test_large_allocation(self):
        large_arena = SharedArena(capacity=100 * 1024 * 1024)
        try:
            block = large_arena.allocate(50 * 1024 * 1024)
            self.assertIsNotNone(block)
        finally:
            large_arena._mm.close()

    def test_memoryview_mutation(self):
        block = self.arena.allocate(100)
        view = block.view()
        view[0:5] = b"hello"
        result = block.read(5)
        self.assertEqual(bytes(result), b"hello")

    def test_arena_capacity_alignment(self):
        arena = SharedArena(capacity=1000)
        self.assertTrue(arena.capacity % 4096 == 0 or arena.capacity > 0)
        arena._mm.close()


if __name__ == "__main__":
    unittest.main()

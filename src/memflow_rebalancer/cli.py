"""
cli.py — Command-line Interface
================================

Provides CLI for demonstration and debugging.
"""

from __future__ import annotations

import sys
from .arena import SharedArena
from .ring import ZeroCopyRing
from .safety import MemoryGuard, GuardConfig


def demo_arena() -> None:
    """Demonstrate SharedArena capabilities."""
    print("=== SharedArena Demo ===\n")

    arena = SharedArena(capacity=10 * 1024 * 1024)
    try:
        b1 = arena.allocate(100)
        b1.write(b"Hello, zero-copy world!")
        print(f"Block 1 allocated: offset={b1.offset}, size={b1.size}")
        print(f"Content: {bytes(b1.read())}\n")

        b2 = arena.allocate(256)
        b2.write(b"Second block of data")
        print(f"Block 2 allocated: offset={b2.offset}, size={b2.size}")

        print(f"Arena used: {arena.used_bytes()} B")
        print(f"Arena free: {arena.free_bytes()} B\n")

        b1.free()
        b2.free()

        reclaimed = arena.compact()
        print(f"After compact: reclaimed {reclaimed} B")
        print(f"Arena used: {arena.used_bytes()} B\n")

    finally:
        arena.close()


def demo_ring() -> None:
    """Demonstrate ZeroCopyRing capabilities."""
    print("=== ZeroCopyRing Demo ===\n")

    ring = ZeroCopyRing(capacity=10)
    try:
        for i in range(5):
            ring.push(float(i), 100 + i * 10, 1000 + i * 100)
            print(f"Pushed entry {i}")

        print(f"Ring size: {ring.size()}\n")

        while not ring.is_empty():
            entry = ring.pop()
            if entry:
                print(f"Popped: timestamp={entry.timestamp:.2f}, "
                      f"size={entry.size}, offset={entry.offset}")

        print()

    finally:
        ring.clear()


def demo_guard() -> None:
    """Demonstrate MemoryGuard capabilities."""
    print("=== MemoryGuard Demo ===\n")

    arena = SharedArena(capacity=10 * 1024 * 1024)
    config = GuardConfig(max_memory_bytes=1024 * 1024)
    guard = MemoryGuard(arena, config)

    try:
        blocks = []
        for i in range(5):
            block = guard.allocate(10 * 1024)
            if block:
                blocks.append(block)
                block.write(f"Block {i}".encode().ljust(100, b" "))
                print(f"Allocated block {i}: {block.size} B")

        print(f"\nGuard stats: {guard.stats()}\n")

        for i, block in enumerate(blocks):
            guard.free_block(block)
            print(f"Freed block {i}")

        print(f"\nGuard stats after free: {guard.stats()}\n")

    finally:
        guard.close()


def main() -> None:
    """Main entry point."""
    if len(sys.argv) > 1:
        cmd = sys.argv[1]
        if cmd == "arena":
            demo_arena()
        elif cmd == "ring":
            demo_ring()
        elif cmd == "guard":
            demo_guard()
        else:
            print(f"Unknown command: {cmd}")
            sys.exit(1)
    else:
        demo_arena()
        demo_ring()
        demo_guard()


if __name__ == "__main__":
    main()

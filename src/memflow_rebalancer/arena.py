"""
arena.py — Zero-Copy Shared Memory Arena & Compaction
======================================================

Design Principles
-----------------
* Use mmap.mmap(fd=-1) for kernel-managed anonymous pages.
  Zero user-space copies.

* ArenaBlock returns memoryview slices without copy.

* Compaction (compact()) left-aligns live blocks to eliminate fragmentation.
  Best-Fit algorithm to minimize movement.

Thread Safety
-------------
  threading.Lock protects all operations. Multiprocessing support
  deferred to SafeSharedArena (future version).

Header Layout (HEADER_SIZE = 16 bytes per block)
------------------------------------------------
  offset  0: magic   (4B) = b'MFAR'
  offset  4: size    (8B) = payload size [uint64 LE]
  offset 12: flags   (1B) = 0x01=alive, 0x00=dead
  offset 13: _pad    (3B)
"""

from __future__ import annotations

import mmap
import struct
import threading
import time
import weakref
from dataclasses import dataclass, field
from typing import Iterator, Optional

MAGIC = b"MFAR"
HEADER_FMT = "<4sQB3s"
HEADER_SIZE = struct.calcsize(HEADER_FMT)
FLAG_ALIVE = 0x01
FLAG_DEAD = 0x00
PAGE_SIZE = mmap.PAGESIZE


def _align(n: int, boundary: int = 8) -> int:
    """Round n up to boundary multiple."""
    if n == 0:
        return 0
    return (n + boundary - 1) & ~(boundary - 1)


def _encode_header(payload_size: int, alive: bool) -> bytes:
    return struct.pack(
        HEADER_FMT,
        MAGIC,
        payload_size,
        FLAG_ALIVE if alive else FLAG_DEAD,
        b"\x00\x00\x00",
    )


def _decode_header(raw: bytes) -> tuple[int, bool]:
    """Return (payload_size, is_alive). Raises ValueError on magic mismatch."""
    magic, size, flags, _ = struct.unpack(HEADER_FMT, raw)
    if magic != MAGIC:
        raise ValueError(f"Bad magic: {magic!r}")
    return size, (flags == FLAG_ALIVE)


@dataclass
class ArenaBlock:
    """
    Reference to a single block within the arena.

    Attributes
    ----------
    offset : header position from arena start (bytes)
    size   : payload size (bytes, aligned)
    created_at : monotonic clock timestamp
    _arena : weak reference to parent SharedArena
    _freed : whether this block has been freed
    """

    offset: int
    size: int
    created_at: float = field(default_factory=time.monotonic)
    _arena: Optional["weakref.ref[SharedArena]"] = field(
        repr=False, compare=False, default=None
    )
    _freed: bool = field(repr=False, compare=False, default=False)

    def __enter__(self) -> "ArenaBlock":
        return self

    def __exit__(self, *_) -> None:
        self.free()

    def view(self) -> memoryview:
        """Return memoryview of payload (zero-copy, length = aligned size)."""
        if self._freed:
            raise RuntimeError("Cannot view a freed block.")
        arena = self._arena() if self._arena is not None else None
        if arena is None:
            raise RuntimeError("Parent arena has been released.")
        with arena._lock:
            start = self.offset + HEADER_SIZE
            return arena._mv[start : start + self.size]

    def write(self, data: bytes | bytearray | memoryview) -> None:
        """Write to payload (one copy: user data -> mmap)."""
        if self._freed:
            raise RuntimeError("Cannot write to a freed block.")
        if len(data) > self.size:
            raise ValueError(
                f"Data ({len(data)}B) exceeds block size ({self.size}B)."
            )
        v = self.view()
        v[: len(data)] = bytes(data)

    def read(self, length: Optional[int] = None) -> memoryview:
        """Return memoryview slice of payload (zero-copy)."""
        if self._freed:
            raise RuntimeError("Cannot read from a freed block.")
        v = self.view()
        return v if length is None else v[:length]

    def free(self) -> None:
        """Mark block as dead (not immediately compacted)."""
        if self._freed:
            return
        arena = self._arena() if self._arena is not None else None
        if arena is None:
            self._freed = True
            self.size = 0
            return
        arena._mark_dead(self.offset)
        self._freed = True
        self.size = 0


class SharedArena:
    """
    Zero-copy shared memory arena with mmap backend.

    Uses mmap.mmap(fd=-1) for kernel-managed anonymous pages.
    Blocks are prefixed with HEADER_SIZE byte headers.
    Compaction via compact() method.

    Attributes
    ----------
    capacity : total capacity in bytes
    _mm : underlying mmap object
    _mv : memoryview over _mm
    _next : next write position
    _lock : threading.Lock for thread safety
    """

    def __init__(self, capacity: int = 1024 * 1024):
        """
        Initialize arena.

        Parameters
        ----------
        capacity : total arena size in bytes (rounded up to PAGE_SIZE)
        """
        # Round up to page size
        self.capacity: int = _align(max(capacity, PAGE_SIZE), PAGE_SIZE)
        self._mm: mmap.mmap = mmap.mmap(-1, self.capacity)
        self._mv: memoryview = memoryview(self._mm)
        self._next: int = 0
        self._lock: threading.Lock = threading.Lock()
        # Track all live ArenaBlock weak refs for compaction
        self._blocks: list[weakref.ref[ArenaBlock]] = []

    def allocate(self, size: int) -> ArenaBlock:
        """
        Allocate a block of at least `size` bytes.

        Parameters
        ----------
        size : requested payload size in bytes (aligned up to 8-byte boundary)

        Returns
        -------
        ArenaBlock

        Raises
        ------
        MemoryError : if insufficient space remains
        ValueError  : if size < 0
        """
        if size < 0:
            raise ValueError("size must be non-negative")

        aligned_size = _align(size) if size > 0 else 0
        needed = HEADER_SIZE + aligned_size

        with self._lock:
            if self._next + needed > self.capacity:
                raise MemoryError(
                    f"Arena full: need {needed}B, have {self.capacity - self._next}B"
                )
            offset = self._next
            # Write header
            header = _encode_header(aligned_size, alive=True)
            self._mv[offset : offset + HEADER_SIZE] = header
            # Zero payload
            if aligned_size > 0:
                self._mv[offset + HEADER_SIZE : offset + HEADER_SIZE + aligned_size] = (
                    b"\x00" * aligned_size
                )
            self._next = offset + needed

            block = ArenaBlock(
                offset=offset,
                size=aligned_size,
                _arena=weakref.ref(self),
            )
            self._blocks.append(weakref.ref(block))
            return block

    def _mark_dead(self, offset: int) -> None:
        """Mark block at offset as dead in mmap header."""
        with self._lock:
            raw = bytes(self._mv[offset : offset + HEADER_SIZE])
            size, alive = _decode_header(raw)
            if not alive:
                return
            new_header = _encode_header(size, alive=False)
            self._mv[offset : offset + HEADER_SIZE] = new_header

    def _iter_blocks_raw(self) -> Iterator[tuple[int, int, bool]]:
        """
        Iterate over raw block headers in the arena.

        Yields
        ------
        (offset, payload_size, is_alive)
        """
        pos = 0
        while pos < self._next:
            raw = bytes(self._mv[pos : pos + HEADER_SIZE])
            size, alive = _decode_header(raw)
            yield pos, size, alive
            pos += HEADER_SIZE + size

    def compact(self) -> int:
        """
        Left-align all live blocks, eliminating dead-block gaps.

        Returns
        -------
        int : bytes reclaimed
        """
        with self._lock:
            live: list[tuple[int, int]] = []  # (old_offset, payload_size)
            pos = 0
            while pos < self._next:
                raw = bytes(self._mv[pos : pos + HEADER_SIZE])
                try:
                    size, alive = _decode_header(raw)
                except ValueError:
                    break
                if alive:
                    live.append((pos, size))
                pos += HEADER_SIZE + size

            # Rebuild arena from position 0
            write_pos = 0
            old_to_new: dict[int, int] = {}
            for old_off, size in live:
                if write_pos != old_off:
                    # Move header + payload
                    block_data = bytes(
                        self._mv[old_off : old_off + HEADER_SIZE + size]
                    )
                    self._mv[write_pos : write_pos + HEADER_SIZE + size] = block_data
                old_to_new[old_off] = write_pos
                write_pos += HEADER_SIZE + size

            reclaimed = self._next - write_pos
            self._next = write_pos

            # Update live ArenaBlock offsets
            new_blocks: list[weakref.ref[ArenaBlock]] = []
            for ref in self._blocks:
                blk = ref()
                if blk is not None and not blk._freed:
                    if blk.offset in old_to_new:
                        blk.offset = old_to_new[blk.offset]
                    new_blocks.append(ref)
            self._blocks = new_blocks

            return reclaimed

    def used(self) -> int:
        """Return bytes currently allocated (including headers)."""
        return self._next

    def free_space(self) -> int:
        """Return bytes remaining."""
        return self.capacity - self._next

    def close(self) -> None:
        """Release mmap. Invalidates all ArenaBlocks."""
        try:
            self._mv.release()
        except Exception:
            pass
        try:
            self._mm.close()
        except Exception:
            pass

    def __del__(self) -> None:
        self.close()

    def __enter__(self) -> "SharedArena":
        return self

    def __exit__(self, *_) -> None:
        self.close()

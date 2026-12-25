"""
ring.py — Zero-Copy Ring Buffer backed by SharedArena
======================================================

ZeroCopyRing provides a FIFO queue of ArenaBlock references.
No data is copied on enqueue/dequeue; only the ArenaBlock handle
is transferred.

Thread Safety
-------------
threading.Lock protects all ring operations.
"""

from __future__ import annotations

import threading
from collections import deque
from typing import Optional

from .arena import ArenaBlock, SharedArena


class ZeroCopyRing:
    """
    FIFO ring buffer of ArenaBlock references.

    Parameters
    ----------
    arena        : SharedArena backing store (kept for API compatibility)
    max_capacity : maximum number of blocks the ring can hold
    """

    def __init__(self, arena: Optional[SharedArena] = None, max_capacity: int = 1024):
        self._arena = arena
        self._max_capacity = max_capacity
        self._queue: deque[ArenaBlock] = deque()
        self._lock = threading.Lock()

    @property
    def max_capacity(self) -> int:
        return self._max_capacity

    def enqueue(self, block: ArenaBlock) -> None:
        """
        Add a block to the tail of the ring.

        Parameters
        ----------
        block : ArenaBlock to enqueue

        Raises
        ------
        OverflowError : if ring is at max_capacity
        """
        with self._lock:
            if len(self._queue) >= self._max_capacity:
                raise OverflowError(
                    f"Ring full: capacity={self._max_capacity}"
                )
            self._queue.append(block)

    def dequeue(self) -> Optional[ArenaBlock]:
        """
        Remove and return the head block, or None if empty.

        Returns
        -------
        ArenaBlock or None
        """
        with self._lock:
            if not self._queue:
                return None
            return self._queue.popleft()

    def __len__(self) -> int:
        with self._lock:
            return len(self._queue)

    def is_empty(self) -> bool:
        with self._lock:
            return len(self._queue) == 0

    def is_full(self) -> bool:
        with self._lock:
            return len(self._queue) >= self._max_capacity

"""
safety.py — Autonomous Memory Safety Guard
==========================================

MemoryGuard enforces:
  1. max_memory_bytes hard cap across all managed arenas
  2. TTL-based orphan block reclamation
  3. OOM prevention (raises MemoryError before kernel OOM killer)

GuardConfig
-----------
  max_memory_bytes : hard memory cap (default 512 MiB)
  ttl_seconds      : block TTL for orphan reclamation (default 300 s)
  check_interval   : guard sweep interval in seconds (default 30 s)
"""

from __future__ import annotations

import threading
import time
import weakref
from dataclasses import dataclass, field
from typing import List, Optional

from .arena import ArenaBlock, SharedArena


@dataclass
class GuardConfig:
    """Configuration for MemoryGuard."""

    max_memory_bytes: int = 512 * 1024 * 1024  # 512 MiB
    ttl_seconds: float = 300.0
    check_interval: float = 30.0


class MemoryGuard:
    """
    Autonomous memory safety guard.

    Manages one or more SharedArena instances, enforcing memory caps
    and TTL-based reclamation.

    Parameters
    ----------
    config : GuardConfig (optional, uses defaults if not provided)
    arena  : optional pre-existing SharedArena to manage
    """

    def __init__(
        self,
        config: Optional[GuardConfig] = None,
        arena: Optional[SharedArena] = None,
    ):
        self.config: GuardConfig = config if config is not None else GuardConfig()
        self._arenas: list[SharedArena] = []
        self._lock = threading.Lock()
        self._total_allocated: int = 0

        if arena is not None:
            self._arenas.append(arena)
            self._total_allocated += arena.used()

    def acquire_arena(self, capacity: int) -> SharedArena:
        """
        Create and register a new SharedArena under this guard.

        Parameters
        ----------
        capacity : requested arena capacity in bytes

        Returns
        -------
        SharedArena

        Raises
        ------
        MemoryError : if adding capacity would exceed max_memory_bytes
        """
        with self._lock:
            if self._total_allocated + capacity > self.config.max_memory_bytes:
                raise MemoryError(
                    f"Guard cap exceeded: {self._total_allocated + capacity} > "
                    f"{self.config.max_memory_bytes}"
                )
            arena = SharedArena(capacity=capacity)
            self._arenas.append(arena)
            self._total_allocated += arena.capacity
            return arena

    def reclaim_expired(self) -> int:
        """
        Free all blocks older than config.ttl_seconds across managed arenas.

        Returns
        -------
        int : number of blocks reclaimed
        """
        now = time.monotonic()
        cutoff = now - self.config.ttl_seconds
        reclaimed = 0

        with self._lock:
            for arena in self._arenas:
                expired: list[ArenaBlock] = []
                for ref in list(arena._blocks):
                    blk = ref()
                    if blk is not None and not blk._freed:
                        if blk.created_at < cutoff:
                            expired.append(blk)
                for blk in expired:
                    blk.free()
                    reclaimed += 1
                if expired:
                    arena.compact()

        return reclaimed

    def total_memory(self) -> int:
        """Return total bytes across all managed arenas (capacity sum)."""
        with self._lock:
            return sum(a.capacity for a in self._arenas)

    def release_arena(self, arena: SharedArena) -> None:
        """
        Remove arena from guard management and close it.

        Parameters
        ----------
        arena : SharedArena to release
        """
        with self._lock:
            if arena in self._arenas:
                self._arenas.remove(arena)
                self._total_allocated -= arena.capacity
            arena.close()

    def close(self) -> None:
        """Close all managed arenas."""
        with self._lock:
            for arena in self._arenas:
                arena.close()
            self._arenas.clear()
            self._total_allocated = 0

    def __enter__(self) -> "MemoryGuard":
        return self

    def __exit__(self, *_) -> None:
        self.close()

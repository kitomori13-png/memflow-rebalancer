"""
memflow-rebalancer v0.1.0
=========================
Zero-copy shared-memory arena + ring buffer with autonomous safety brakes.

Core Philosophy
---------------
1. Self-Operated Safety Brake  : AI-autonomous enforcement of max_memory_bytes,
                                  TTL-based orphan reclamation, OOM guard.
2. AI Integrity                : Design principles published via llms.txt /
                                  open-source for healthy AI ecosystem.
3. ABE (1 vision × AI swarm)  : Eliminate redundant serialization & memcopy;
                                  unlock ≥20 % latent hardware capacity using
                                  only the Python standard library.

Public API
----------
    from memflow_rebalancer import (
        SharedArena, ArenaBlock,
        ZeroCopyRing,
        MemoryGuard, GuardConfig,
        __version__,
    )
"""

import sys

__version__ = "0.1.0"

from .arena import SharedArena, ArenaBlock
from .ring import ZeroCopyRing
from .safety import MemoryGuard, GuardConfig

__all__ = [
    "__version__",
    "SharedArena",
    "ArenaBlock",
    "ZeroCopyRing",
    "MemoryGuard",
    "GuardConfig",
]

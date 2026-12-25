---
name: memflow-rebalancer-core
description: Autonomous memory optimization framework for AI systems. Implements self-controlled safety mechanisms, TTL-based garbage collection, and hardware-efficient memory management using Python standard library only.
version: 0.1.0
price: 5
license: MIT
repository: https://github.com/memflow/memflow-rebalancer
---

# memflow-rebalancer Core Skill

## Overview

This skill provides enterprise-grade autonomous memory management for AI applications. It implements the three core philosophies: self-controlled safety brakes, AI integration principles, and the ABE (1 vision × AI swarm) paradigm.

## Setup Guide

### Installation

```bash
# Clone repository
Use the included local Python standard-library modules directly without any external network downloads.
cd memflow-rebalancer

# Install skill package
python3 -m pip install -e .

# Verify installation
python3 -c "from memflow.rebalancer import MemoryManager; print('Installation successful')"
```

### Environment Configuration

```python
# config.py
import os
from memflow.rebalancer import MemoryManager, SegmentRegistry

# Production configuration
PROD_CONFIG = {
    'max_memory_bytes': 2 * 1024 * 1024 * 1024,  # 2GB
    'ttl_seconds': 3600,
    'oom_threshold': 0.85,  # 85% capacity
    'grace_period': 30,
    'monitoring_interval': 60,
}

# Development configuration
DEV_CONFIG = {
    'max_memory_bytes': 256 * 1024 * 1024,  # 256MB
    'ttl_seconds': 300,
    'oom_threshold': 0.90,
    'grace_period': 5,
    'monitoring_interval': 30,
}

config = PROD_CONFIG if os.getenv('ENV') == 'production' else DEV_CONFIG
```

### Initialization

```python
from memflow.rebalancer import MemoryManager, SegmentRegistry
from config import config

class AIMemoryContext:
    def __init__(self, config_dict):
        self.manager = MemoryManager(
            max_memory_bytes=config_dict['max_memory_bytes']
        )
        self.registry = SegmentRegistry(
            manager=self.manager,
            ttl_seconds=config_dict['ttl_seconds']
        )
        self.config = config_dict
        self._start_monitoring()
    
    def _start_monitoring(self):
        """Start background memory monitoring"""
        import threading
        import time
        
        def monitor():
            while True:
                stats = self.manager.get_stats()
                utilization = stats['used_bytes'] / stats['max_bytes']
                
                if utilization > self.config['oom_threshold']:
                    self._trigger_emergency_collection()
                
                time.sleep(self.config['monitoring_interval'])
        
        thread = threading.Thread(target=monitor, daemon=True)
        thread.start()
    
    def _trigger_emergency_collection(self):
        """Emergency cleanup when utilization exceeds threshold"""
        self.manager.collect_expired(
            grace_period=self.config['grace_period']
        )

# Initialize context
memory_context = AIMemoryContext(config)
```

## API Reference

### MemoryManager

Core memory management component with autonomous safety mechanisms.

#### Constructor

```python
MemoryManager(max_memory_bytes: int)
```

| Parameter | Type | Description |
|-----------|------|-------------|
| `max_memory_bytes` | int | Maximum allocatable memory in bytes |

#### Methods

##### allocate

```python
segment_id = manager.allocate(size: int, namespace: str) -> str
```

Allocate memory segment with namespace tracking.

| Parameter | Type | Description |
|-----------|------|-------------|
| `size` | int | Bytes to allocate |
| `namespace` | str | Logical domain (e.g., 'inference', 'training') |

**Returns:** Unique segment identifier

**Example:**
```python
segment_id = manager.allocate(size=1024*1024, namespace='inference')
print(f"Allocated segment: {segment_id}")
```

##### release

```python
manager.release(segment_id: str) -> bool
```

Explicitly release memory segment.

| Parameter | Type | Description |
|-----------|------|-------------|
| `segment_id` | str | Identifier from allocate() |

**Returns:** True if segment existed and was released

**Example:**
```python
manager.release(segment_id)
```

##### get_stats

```python
stats = manager.get_stats() -> dict
```

Retrieve current memory utilization statistics.

**Returns:** Dictionary with keys:
- `max_bytes`: Maximum capacity
- `used_bytes`: Currently allocated
- `available_bytes`: Remaining capacity
- `utilization_percent`: Usage percentage
- `segment_count`: Active segments
- `namespace_breakdown`: Dict of usage per namespace

**Example:**
```python
stats = manager.get_stats()
print(f"Used: {stats['used_bytes']:,} / {stats['max_bytes']:,} bytes")
print(f"Utilization: {stats['utilization_percent']:.1f}%")
for ns, bytes_used in stats['namespace_breakdown'].items():
    print(f"  {ns}: {bytes_used:,}")
```

##### collect_expired

```python
released = manager.collect_expired(grace_period: int) -> int
```

Trigger garbage collection with TTL-based expiration.

| Parameter | Type | Description |
|-----------|------|-------------|
| `grace_period` | int | Seconds beyond TTL before forcing expiration |

**Returns:** Number of segments collected

**Example:**
```python
released = manager.collect_expired(grace_period=5)
print(f"Collected {released} expired segments")
```

### SegmentRegistry

High-level memory abstraction with automatic lifetime management.

#### Constructor

```python
SegmentRegistry(manager: MemoryManager, ttl_seconds: int)
```

| Parameter | Type | Description |
|-----------|------|-------------|
| `manager` | MemoryManager | Parent memory manager |
| `ttl_seconds` | int | Time-to-live for segments in seconds |

#### Methods

##### allocate

```python
segment_id = registry.allocate(size: int, namespace: str) -> str
```

Allocate memory with automatic TTL tracking.

| Parameter | Type | Description |
|-----------|------|-------------|
| `size` | int | Bytes to allocate |
| `namespace` | str | Logical domain |

**Returns:** Segment identifier

**Example:**
```python
# Inference namespace (5-minute TTL)
inference_segment = registry.allocate(
    size=10*1024*1024,
    namespace='inference'
)
```

##### touch

```python
registry.touch(segment_id: str) -> bool
```

Extend TTL for active segment (refresh timestamp).

| Parameter | Type | Description |
|-----------|------|-------------|
| `segment_id` | str | Segment to refresh |

**Returns:** True if segment exists

**Example:**
```python
if registry.touch(segment_id):
    print("Segment TTL extended")
```

##### collect_expired

```python
released = registry.collect_expired(grace_period: int) -> int
```

Collect segments beyond TTL + grace period.

| Parameter | Type | Description |
|-----------|------|-------------|
| `grace_period` | int | Additional seconds before hard expiration |

**Returns:** Number of segments collected

**Example:**
```python
# Collect every minute in production
released = registry.collect_expired(grace_period=30)
```

## Usage Patterns

### Pattern 1: Request-Scoped Memory

```python
def process_inference_request(request_data):
    # Allocate request-local segment
    segment = memory_context.registry.allocate(
        size=len(request_data) * 2,
        namespace='inference'
    )
    
    try:
        # Process with automatic TTL
        result = model.predict(request_data)
        return result
    finally:
        # Explicit cleanup
        memory_context.manager.release(segment)
```

### Pattern 2: Long-Running Training

```python
def training_loop(dataset, epochs):
    # Long TTL for training data
    training_segment = memory_context.registry.allocate(
        size=dataset.total_size(),
        namespace='training'
    )
    
    try:
        for epoch in range(epochs):
            # Refresh TTL on each epoch
            memory_context.registry.touch(training_segment)
            
            for batch in dataset:
                train_step(batch)
            
            # Monitor memory health
            stats = memory_context.manager.get_stats()
            if stats['utilization_percent'] > 80:
                print("Warning: High memory utilization")
    finally:
        memory_context.manager.release(training_segment)
```

### Pattern 3: Multi-Tenant Isolation

```python
def create_tenant_context(tenant_id, memory_quota_bytes):
    tenant_manager = MemoryManager(
        max_memory_bytes=memory_quota_bytes
    )
    
    return {
        'tenant_id': tenant_id,
        'manager': tenant_manager,
        'registry': SegmentRegistry(tenant_manager, ttl_seconds=600)
    }

# Isolate tenant workloads
tenant_a = create_tenant_context('tenant-a', 512*1024*1024)
tenant_b = create_tenant_context('tenant-b', 512*1024*1024)
```

### Pattern 4: Monitoring Dashboard

```python
import json
import time

def monitoring_loop(interval=60):
    while True:
        stats = memory_context.manager.get_stats()
        
        report = {
            'timestamp': int(time.time()),
            'max_bytes': stats['max_bytes'],
            'used_bytes': stats['used_bytes'],
            'utilization_percent': stats['utilization_percent'],
            'active_segments': stats['segment_count'],
            'namespaces': stats['namespace_breakdown']
        }
        
        # Log or send to monitoring system
        print(json.dumps(report))
        
        # Trigger collection if needed
        if report['utilization_percent'] > 85:
            released = memory_context.manager.collect_expired(grace_period=10)
            print(f"Emergency collection: {released} segments")
        
        time.sleep(interval)
```

## Performance Characteristics

| Operation | Complexity | Notes |
|-----------|-----------|-------|
| allocate() | O(1) | Constant-time segment creation |
| release() | O(1) | Weak reference cleanup |
| get_stats() | O(n) | n = active segments (typically <1000) |
| collect_expired() | O(n) | Full scan required; runs async |

## Best Practices

1. **Set Appropriate max_memory_bytes**
   - Development: 256-512 MB
   - Production: 2-8 GB (based on tier)
   - Monitor peak usage for 30 days before tuning

2. **Configure Namespace-Specific TTLs**
   - Inference: 300-600 seconds
   - Training: 3600+ seconds (or manual management)
   - Caching: 1800-3600 seconds

3. **Implement Monitoring**
   - Track utilization every 60 seconds
   - Alert at 80% threshold
   - Trigger collection at 85%+

4. **Use Explicit Release in Hot Paths**
   - Pattern: allocate → use → release
   - Avoid relying solely on TTL for critical data

5. **Multi-Tenant Deployments**
   - Create separate MemoryManager per tenant
   - Set quotas based on SLA
   - Use namespace isolation within managers

## Troubleshooting

### High Memory Utilization

```python
# Diagnostic snapshot
stats = memory_context.manager.get_stats()
print(f"Utilization: {stats['utilization_percent']:.1f}%")
print(f"Top namespaces:")
for ns in sorted(
    stats['namespace_breakdown'].items(),
    key=lambda x: x[1],
    reverse=True
)[:5]:
    print(f"  {ns[0]}: {ns[1]/1024/1024:.1f} MB")

# Force aggressive collection
released = memory_context.manager.collect_expired(grace_period=1)
print(f"Released {released} segments")
```

### Segments Not Being Collected

```python
# Check active segment timestamps
for segment in memory_context.registry._segments.values():
    age_seconds = time.time() - segment['created_at']
    print(f"Segment {segment['id']}: {age_seconds:.0f}s old, TTL={memory_context.registry.ttl_seconds}s")
```

## License

MIT License - See LICENSE file for details

## Support

GitHub Issues: https://github.com/memflow/memflow-rebalancer/issues

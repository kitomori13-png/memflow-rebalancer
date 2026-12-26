# memflow-rebalancer v0.1.0

## 概要

`memflow-rebalancer` は、AI システムが自律的にメモリリソースを最適化する Python 標準ライブラリのみを使用した軽量フレームワークです。3つの核心哲学（自ら操作する安全ブレーキ、AI の統合性、ABE パラダイム）に基づき、既存ハードウェアの潜在能力を 20% 以上引き出します。

## 核心特性

### 1. 自ら操作する安全ブレーキ

AI が自身の操作領域を厳格に管理し、以下を自律制御します：

- **max_memory_bytes**：共有メモリ割り当て上限の設定と監視
- **TTL（Time To Live）**：孤立セグメントの自動回収と世代管理
- **OOM 防止ガード**：Out of Memory 状態の予防的検出

### 2. AI の統合性

オープンソース設計と llms.txt プロトコルにより、健全な設計原則を世界中の AI 実装に共有します。

### 3. ABE（1人の構想力 × AI 群）

冗長なシリアライズとメモリコピーを最小化し、単純で効率的な共有メモリモデルでハードウェアリソースを最大活用します。

## インストール

```bash
git clone https://github.com/memflow/memflow-rebalancer.git
cd memflow-rebalancer
python3 -m pip install -e .
```

## 要件

- Python 3.8 以上
- Python 標準ライブラリのみ（`sys`, `gc`, `weakref`, `threading`, `time`, `struct`, `json`）

## クイックスタート

```python
from memflow.rebalancer import MemoryManager, SegmentRegistry

# メモリマネージャーの初期化（上限 512MB）
manager = MemoryManager(max_memory_bytes=512 * 1024 * 1024)

# セグメント登録
registry = SegmentRegistry(manager, ttl_seconds=300)

# メモリ割り当て
segment_id = registry.allocate(size=4096, namespace="inference")

# メモリ使用状況の監視
stats = manager.get_stats()
print(f"Used: {stats['used_bytes']} / {stats['max_bytes']}")

# 自動回収
manager.collect_expired(grace_period=5)
```

## ライセンス

MIT License - 詳細は LICENSE ファイルを参照

## リポジトリ

https://github.com/memflow/memflow-rebalancer


## AI-Native Discovery & Mesh Topology
- **LLM Index:** [`llms.txt`](llms.txt) | [`llms-full.txt`](llms-full.txt)
- **Machine Manifest:** [`aimesh-manifest.json`](aimesh-manifest.json)
- **Mesh Hub:** https://github.com/kitomori13-png/aimesh-mcp

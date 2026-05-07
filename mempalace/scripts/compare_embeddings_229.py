#!/usr/bin/env python3
"""
compare_embeddings_229.py — Compare three embedding models on chaiting chunks.
Runs on 229 server, GPU 1 (RTX 5090, 32GB), CUDA_VISIBLE_DEVICES=1.

Models compared:
    1. Qwen3-0.6B             — 1024-dim, mean pooling,      ~600M params
    2. Qwen3-Embedding-4B     — 2560-dim, last-token pooling, ~4B params (dedicated)
    3. Qwen3-Embedding-8B     — 4096-dim, last-token pooling, ~8B params (dedicated)

Usage:
    CUDA_VISIBLE_DEVICES=1 python scripts/compare_embeddings_229.py [--sample N]
"""

import argparse
import json
import time
import gc
from pathlib import Path

import torch
import numpy as np
import chromadb
from transformers import AutoTokenizer, AutoModel

# ── Paths (229 server) ────────────────────────────────────────────────────────

MODELS_ROOT  = Path("/data/public/models")
CHUNKS_FILE  = Path("/data/wangjiahao/wjh_project/mempalace/scripts/output/chaiting-chunks.jsonl")
PALACE_DIR   = Path("/data/wangjiahao/wjh_project/mempalace/scripts/output/compare-palace-229")

MODEL_CONFIGS = [
    {
        "name":         "Qwen3-0.6B",
        "path":         str(MODELS_ROOT / "Qwen3-0.6B"),
        "pooling":      "mean",
        "dim":          1024,
        "max_length":   512,
        "batch_size":   64,
        "query_prefix": "",
    },
    {
        "name":         "Qwen3-Embedding-4B",
        "path":         str(MODELS_ROOT / "Qwen3-Embedding-4B"),
        "pooling":      "last_token",
        "dim":          2560,
        "max_length":   512,
        "batch_size":   32,
        "query_prefix": "Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery: ",
    },
    {
        "name":         "Qwen3-Embedding-8B",
        "path":         str(MODELS_ROOT / "Qwen3-Embedding-8B"),
        "pooling":      "last_token",
        "dim":          4096,
        "max_length":   512,
        "batch_size":   16,
        "query_prefix": "Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery: ",
    },
]

TEST_QUERIES = [
    "Marcus kommt nach Hause zurück",
    "Ich liebe dich und vermisse dich so sehr",
    "Warum bist du so weit weg von mir?",
    "Was passiert heute Abend mit uns?",
    "Du bist mein Ein und Alles",
]

DEVICE = "cuda:0"   # GPU 1 appears as cuda:0 under CUDA_VISIBLE_DEVICES=1


# ── Pooling helpers ───────────────────────────────────────────────────────────

def mean_pool(hidden: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
    expanded = mask.unsqueeze(-1).expand(hidden.size()).float()
    return torch.sum(hidden * expanded, dim=1) / torch.clamp(expanded.sum(1), min=1e-9)


def last_token_pool(hidden: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
    """Last non-padding token embedding (for left-padded sequences)."""
    last_idx = mask.sum(dim=1) - 1
    batch_idx = torch.arange(hidden.size(0), device=hidden.device)
    return hidden[batch_idx, last_idx]


def l2_normalize(v: torch.Tensor) -> torch.Tensor:
    return torch.nn.functional.normalize(v, p=2, dim=1)


# ── Embedder ──────────────────────────────────────────────────────────────────

class Embedder:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        name = cfg["name"]
        print(f"\n{'='*60}")
        print(f"  Loading {name}")
        print(f"  Path:    {cfg['path']}")
        print(f"  Pooling: {cfg['pooling']}  |  dim: {cfg['dim']}")

        self.tokenizer = AutoTokenizer.from_pretrained(cfg["path"])
        if cfg["pooling"] == "last_token":
            # Left-pad so the last real token sits at the rightmost position
            self.tokenizer.padding_side = "left"

        self.model = AutoModel.from_pretrained(
            cfg["path"],
            dtype=torch.float16,
            device_map={"": DEVICE},
        )
        self.model.eval()

        vram = torch.cuda.memory_allocated(0) / 1024**3
        print(f"  Loaded. VRAM after load: {vram:.2f} GB")

    def _forward(self, texts: list[str]) -> np.ndarray:
        batch_size = self.cfg["batch_size"]
        pooling = self.cfg["pooling"]
        max_len = self.cfg["max_length"]
        all_vecs = []

        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            enc = self.tokenizer(
                batch,
                padding=True,
                truncation=True,
                max_length=max_len,
                return_tensors="pt",
            ).to(DEVICE)

            with torch.no_grad():
                out = self.model(**enc)

            hidden = out.last_hidden_state
            if pooling == "mean":
                vecs = mean_pool(hidden, enc["attention_mask"])
            else:
                vecs = last_token_pool(hidden, enc["attention_mask"])

            vecs = l2_normalize(vecs).cpu().float().numpy()
            all_vecs.append(vecs)

        return np.vstack(all_vecs)

    def embed_docs(self, texts: list[str]) -> np.ndarray:
        """Embed documents (no instruction prefix)."""
        return self._forward(texts)

    def embed_query(self, query: str) -> np.ndarray:
        """Embed a single query (with instruction prefix if applicable)."""
        prefix = self.cfg.get("query_prefix", "")
        return self._forward([prefix + query])

    def unload(self):
        del self.model
        del self.tokenizer
        gc.collect()
        torch.cuda.empty_cache()
        print(f"  Unloaded. VRAM now: {torch.cuda.memory_allocated(0)/1024**3:.2f} GB")


# ── ChromaDB ──────────────────────────────────────────────────────────────────

def get_collection(palace_dir: Path, model_name: str, dim: int):
    col_name = f"embed_{model_name.replace('-', '_').replace('.', '_')}"
    client = chromadb.PersistentClient(path=str(palace_dir / model_name))
    col = client.get_or_create_collection(
        col_name,
        metadata={"hnsw:space": "cosine", "dim": dim},
        embedding_function=None,
    )
    return col


def upsert_chunks(col, chunks: list, embeddings: np.ndarray, batch_size: int = 512):
    for i in range(0, len(chunks), batch_size):
        cb = chunks[i : i + batch_size]
        eb = embeddings[i : i + batch_size]
        col.upsert(
            ids=[c["chunk_id"] for c in cb],
            embeddings=eb.tolist(),
            documents=[c["text"] for c in cb],
            metadatas=[{
                "convo_index": c["convo_index"],
                "chunk_index": c["chunk_index"],
                "global_index": c["global_index"],
                "room":        c["room"],
                "char_count":  c["char_count"],
            } for c in cb],
        )


def query_col(col, qvec: np.ndarray, n: int = 3) -> list:
    res = col.query(
        query_embeddings=[qvec[0].tolist()],
        n_results=n,
        include=["documents", "distances"],
    )
    return [(round(1 - d, 4), doc)
            for d, doc in zip(res["distances"][0], res["documents"][0])]


# ── Data loading ──────────────────────────────────────────────────────────────

def load_chunks(path: Path, limit: int) -> list:
    chunks = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            if limit and len(chunks) >= limit:
                break
            chunks.append(json.loads(line))
    return chunks


# ── Per-model run ─────────────────────────────────────────────────────────────

def run_model(cfg: dict, chunks: list) -> dict:
    torch.cuda.reset_peak_memory_stats(0)

    embedder = Embedder(cfg)
    texts = [c["text"] for c in chunks]

    print(f"  Embedding {len(texts)} chunks (batch={cfg['batch_size']}) ...")
    t0 = time.time()
    embeddings = embedder.embed_docs(texts)
    elapsed = time.time() - t0
    throughput = len(chunks) / elapsed
    vram_peak = torch.cuda.max_memory_allocated(0) / 1024**3

    print(f"  Done: {elapsed:.1f}s | {throughput:.1f} samples/s | peak VRAM {vram_peak:.2f} GB")

    # Store in ChromaDB
    print("  Storing in ChromaDB ...")
    col = get_collection(PALACE_DIR, cfg["name"], cfg["dim"])
    upsert_chunks(col, chunks, embeddings)

    # Retrieval test
    query_results = {}
    for q in TEST_QUERIES:
        qvec = embedder.embed_query(q)
        query_results[q] = query_col(col, qvec, n=3)

    embedder.unload()

    return {
        "name":         cfg["name"],
        "dim":          cfg["dim"],
        "n_chunks":     len(chunks),
        "elapsed_s":    round(elapsed, 1),
        "throughput":   round(throughput, 1),
        "vram_peak_gb": round(vram_peak, 2),
        "query_results": query_results,
    }


# ── Report ────────────────────────────────────────────────────────────────────

def print_report(stats_list: list):
    print(f"\n\n{'='*70}")
    print("  EMBEDDING COMPARISON REPORT")
    print(f"{'='*70}")

    print(f"\n{'Model':<26} {'Dim':>6} {'Samples/s':>11} {'Time(s)':>9} {'VRAM(GB)':>10}")
    print("-" * 70)
    for s in stats_list:
        print(f"  {s['name']:<24} {s['dim']:>6} "
              f"{s['throughput']:>9.1f}/s "
              f"{s['elapsed_s']:>9.1f} "
              f"{s['vram_peak_gb']:>10.2f}")

    print(f"\n{'─'*70}")
    print("  RETRIEVAL COMPARISON (top-3 per query, similarity score)")
    print(f"{'─'*70}")

    for q in TEST_QUERIES:
        print(f"\n  Query: \"{q}\"")
        for s in stats_list:
            hits = s["query_results"].get(q, [])
            print(f"\n    [{s['name']}]")
            for rank, (sim, doc) in enumerate(hits, 1):
                preview = doc.replace("\n", " ")[:100]
                print(f"      #{rank} sim={sim:.4f}  {preview}")

    # Similarity score summary per model
    print(f"\n{'─'*70}")
    print("  AVG TOP-1 SIMILARITY PER MODEL")
    print(f"{'─'*70}")
    for s in stats_list:
        sims = [hits[0][0] for hits in s["query_results"].values() if hits]
        avg = sum(sims) / len(sims) if sims else 0
        print(f"  {s['name']:<26}  avg top-1 sim = {avg:.4f}")


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", type=int, default=500,
                        help="Number of chunks to embed per model (0 = all)")
    args = parser.parse_args()

    if not torch.cuda.is_available():
        print("ERROR: No CUDA device found. Run with CUDA_VISIBLE_DEVICES=1")
        return

    gpu_name = torch.cuda.get_device_name(0)
    total_mem = torch.cuda.get_device_properties(0).total_memory / 1024**3
    print(f"GPU: {gpu_name}  ({total_mem:.1f} GB)")

    PALACE_DIR.mkdir(parents=True, exist_ok=True)

    n = args.sample
    print(f"\nLoading {'all' if n == 0 else n} chunks from:\n  {CHUNKS_FILE}")
    chunks = load_chunks(CHUNKS_FILE, n)
    print(f"Loaded {len(chunks)} chunks.\n")

    all_stats = []
    for cfg in MODEL_CONFIGS:
        stats = run_model(cfg, chunks)
        all_stats.append(stats)

    print_report(all_stats)

    report_path = PALACE_DIR / "comparison_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(all_stats, f, ensure_ascii=False, indent=2)
    print(f"\nReport saved: {report_path}")


if __name__ == "__main__":
    main()

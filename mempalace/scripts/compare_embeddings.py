#!/usr/bin/env python3
"""
compare_embeddings.py — Compare three embedding models on chaiting chunks.

Models compared:
    1. all-MiniLM-L6-v2      — 384-dim,  mean pooling,      ~22M params  (ChromaDB default)
    2. Qwen3-0.6B             — 1024-dim, mean pooling,      ~600M params (lightweight LLM)
    3. Qwen3-Embedding-8B     — 4096-dim, last-token pooling, ~8B params  (dedicated embedding)

For each model this script:
    - Embeds SAMPLE_SIZE chunks from chaiting-chunks.jsonl
    - Measures throughput (samples/sec) and VRAM peak
    - Stores vectors in a separate ChromaDB collection
    - Runs TEST_QUERIES and shows top-3 results per model
    - Prints a side-by-side comparison summary

Usage:
    python scripts/compare_embeddings.py
"""

import json
import time
import gc
from pathlib import Path

import torch
import numpy as np
import chromadb
from transformers import AutoTokenizer, AutoModel

# ── Config ────────────────────────────────────────────────────────────────────

CHUNKS_FILE = Path(__file__).parent / "output" / "chaiting-chunks.jsonl"
PALACE_DIR  = Path(__file__).parent / "output" / "compare-palace"

SAMPLE_SIZE = 500    # chunks to embed per model (full run: set to 0 for all)
BATCH_SIZE  = 32     # tokens batch per forward pass

MODEL_CONFIGS = [
    {
        "name":       "all-MiniLM-L6-v2",
        "path":       "/data/public/models/all-MiniLM-L6-v2",
        "pooling":    "mean",
        "dim":        384,
        "max_length": 256,
        "query_prefix": "",
    },
    {
        "name":       "Qwen3-0.6B",
        "path":       "/data/public/models/Qwen3-0.6B",
        "pooling":    "mean",
        "dim":        1024,
        "max_length": 512,
        "query_prefix": "",
    },
    {
        "name":       "Qwen3-Embedding-8B",
        "path":       "/data/public/models/Qwen3-Embedding-8B",
        "pooling":    "last_token",
        "dim":        4096,
        "max_length": 512,
        # Document prompt is empty; query uses instruction prefix
        "query_prefix": "Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery: ",
    },
]

TEST_QUERIES = [
    "Marcus kommt nach Hause zurück",
    "Ich liebe dich und vermisse dich",
    "Warum bist du so weit weg?",
    "Was passiert heute Abend?",
]

DEVICE = "cuda" if torch.cuda.is_available() else "cpu"


# ── Pooling helpers ───────────────────────────────────────────────────────────

def mean_pool(token_embeddings: torch.Tensor, attention_mask: torch.Tensor) -> torch.Tensor:
    """Weighted mean of token embeddings, ignoring padding tokens."""
    mask = attention_mask.unsqueeze(-1).expand(token_embeddings.size()).float()
    return torch.sum(token_embeddings * mask, dim=1) / torch.clamp(mask.sum(dim=1), min=1e-9)


def last_token_pool(token_embeddings: torch.Tensor, attention_mask: torch.Tensor) -> torch.Tensor:
    """Take the last non-padding token's embedding (right-padding safe)."""
    # Sum of mask per row gives index of last real token
    seq_len = attention_mask.sum(dim=1) - 1          # (batch,)
    batch_idx = torch.arange(token_embeddings.size(0), device=token_embeddings.device)
    return token_embeddings[batch_idx, seq_len]       # (batch, hidden)


def normalize(embeddings: torch.Tensor) -> torch.Tensor:
    return torch.nn.functional.normalize(embeddings, p=2, dim=1)


# ── Embedding engine ──────────────────────────────────────────────────────────

class Embedder:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        print(f"\n{'='*60}")
        print(f"  Loading {cfg['name']} ...")
        print(f"  Path: {cfg['path']}")

        self.tokenizer = AutoTokenizer.from_pretrained(cfg["path"])
        # Set padding side for last-token pooling (pad on left so last real token is rightmost)
        if cfg["pooling"] == "last_token":
            self.tokenizer.padding_side = "left"

        self.model = AutoModel.from_pretrained(
            cfg["path"],
            torch_dtype=torch.float16,
            device_map="auto",
        )
        self.model.eval()
        print(f"  Ready on {next(self.model.parameters()).device}")

    def embed(self, texts: list[str]) -> np.ndarray:
        """Embed a list of texts, return (N, dim) float32 numpy array."""
        all_vecs = []
        for i in range(0, len(texts), BATCH_SIZE):
            batch = texts[i : i + BATCH_SIZE]
            enc = self.tokenizer(
                batch,
                padding=True,
                truncation=True,
                max_length=self.cfg["max_length"],
                return_tensors="pt",
            ).to(DEVICE)

            with torch.no_grad():
                out = self.model(**enc)

            hidden = out.last_hidden_state   # (B, T, D)

            if self.cfg["pooling"] == "mean":
                vecs = mean_pool(hidden, enc["attention_mask"])
            else:
                vecs = last_token_pool(hidden, enc["attention_mask"])

            vecs = normalize(vecs).cpu().float().numpy()
            all_vecs.append(vecs)

        return np.vstack(all_vecs)

    def embed_query(self, query: str) -> np.ndarray:
        prefix = self.cfg.get("query_prefix", "")
        return self.embed([prefix + query])

    def unload(self):
        del self.model
        del self.tokenizer
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()


# ── ChromaDB helpers ──────────────────────────────────────────────────────────

def get_collection(palace_dir: Path, model_name: str, dim: int):
    """Get or create a ChromaDB collection for a given model."""
    col_name = f"embed_{model_name.replace('-', '_').replace('.', '_')}"
    client = chromadb.PersistentClient(path=str(palace_dir / model_name))
    # embedding_function=None → we supply pre-computed embeddings
    col = client.get_or_create_collection(
        col_name,
        metadata={"hnsw:space": "cosine", "dim": dim},
        embedding_function=None,
    )
    return col


def upsert_batch(col, chunk_batch: list, embeddings: np.ndarray):
    col.upsert(
        ids=[c["chunk_id"] for c in chunk_batch],
        embeddings=embeddings.tolist(),
        documents=[c["text"] for c in chunk_batch],
        metadatas=[{
            "convo_index": c["convo_index"],
            "chunk_index": c["chunk_index"],
            "global_index": c["global_index"],
            "room": c["room"],
            "char_count": c["char_count"],
        } for c in chunk_batch],
    )


def query_collection(col, query_vec: np.ndarray, n: int = 3) -> list:
    results = col.query(
        query_embeddings=[query_vec[0].tolist()],
        n_results=n,
        include=["documents", "distances"],
    )
    docs = results["documents"][0]
    dists = results["distances"][0]
    return [(round(1 - d, 4), doc) for d, doc in zip(dists, docs)]


# ── Main ──────────────────────────────────────────────────────────────────────

def load_chunks(path: Path, limit: int) -> list:
    chunks = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            if limit and len(chunks) >= limit:
                break
            chunks.append(json.loads(line))
    return chunks


def vram_used_gb() -> float:
    if not torch.cuda.is_available():
        return 0.0
    return sum(
        torch.cuda.memory_allocated(i)
        for i in range(torch.cuda.device_count())
    ) / 1024**3


def run_model(cfg: dict, chunks: list, palace_dir: Path) -> dict:
    """Embed chunks with one model, store in ChromaDB, return stats."""
    texts = [c["text"] for c in chunks]

    embedder = Embedder(cfg)
    torch.cuda.reset_peak_memory_stats()
    vram_before = vram_used_gb()

    t0 = time.time()
    embeddings = embedder.embed(texts)
    elapsed = time.time() - t0

    vram_peak = max(
        torch.cuda.max_memory_allocated(i)
        for i in range(torch.cuda.device_count())
    ) / 1024**3 if torch.cuda.is_available() else 0.0

    throughput = len(chunks) / elapsed

    print(f"\n  Embedded {len(chunks)} chunks in {elapsed:.1f}s "
          f"({throughput:.1f} samples/s) | peak VRAM {vram_peak:.2f} GB")

    # Store in ChromaDB
    col = get_collection(palace_dir, cfg["name"], cfg["dim"])
    for i in range(0, len(chunks), BATCH_SIZE):
        upsert_batch(col, chunks[i:i+BATCH_SIZE], embeddings[i:i+BATCH_SIZE])

    # Run test queries
    query_results = {}
    for q in TEST_QUERIES:
        qvec = embedder.embed_query(q)
        hits = query_collection(col, qvec, n=3)
        query_results[q] = hits

    embedder.unload()

    return {
        "name":        cfg["name"],
        "dim":         cfg["dim"],
        "n_chunks":    len(chunks),
        "elapsed_s":   round(elapsed, 1),
        "throughput":  round(throughput, 1),
        "vram_peak_gb": round(vram_peak, 2),
        "query_results": query_results,
    }


def print_report(stats_list: list):
    print(f"\n\n{'='*70}")
    print("  EMBEDDING COMPARISON REPORT")
    print(f"{'='*70}")

    # Speed & resource table
    print(f"\n{'Model':<28} {'Dim':>6} {'Throughput':>12} {'Time(s)':>9} {'VRAM(GB)':>10}")
    print("-" * 70)
    for s in stats_list:
        print(f"  {s['name']:<26} {s['dim']:>6} "
              f"{s['throughput']:>10.1f}/s "
              f"{s['elapsed_s']:>9.1f} "
              f"{s['vram_peak_gb']:>10.2f}")

    # Query results comparison
    print(f"\n{'─'*70}")
    print("  RETRIEVAL RESULTS (top-3 per query)")
    print(f"{'─'*70}")

    for q in TEST_QUERIES:
        print(f"\n  Query: \"{q}\"")
        for s in stats_list:
            hits = s["query_results"].get(q, [])
            print(f"\n    [{s['name']}]")
            for rank, (sim, doc) in enumerate(hits, 1):
                preview = doc.replace("\n", " ")[:100]
                print(f"      #{rank} sim={sim:.4f}  {preview}")


def main():
    PALACE_DIR.mkdir(parents=True, exist_ok=True)

    n = SAMPLE_SIZE if SAMPLE_SIZE > 0 else None
    print(f"Loading {'all' if not n else n} chunks from {CHUNKS_FILE} ...")
    chunks = load_chunks(CHUNKS_FILE, n or 0)
    print(f"Loaded {len(chunks)} chunks.")

    all_stats = []
    for cfg in MODEL_CONFIGS:
        stats = run_model(cfg, chunks, PALACE_DIR)
        all_stats.append(stats)

    print_report(all_stats)

    # Save report
    report_path = PALACE_DIR / "comparison_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(all_stats, f, ensure_ascii=False, indent=2)
    print(f"\nFull report saved to: {report_path}")


if __name__ == "__main__":
    main()

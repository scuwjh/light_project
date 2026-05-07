#!/usr/bin/env python3
"""
compare_embeddings_gpu0.py — Compare Qwen3-0.6B vs Qwen3-Embedding-4B on GPU 0.

Run with:
    CUDA_VISIBLE_DEVICES=0 python scripts/compare_embeddings_gpu0.py [--sample N]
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

# ── Paths ─────────────────────────────────────────────────────────────────────

MODELS_ROOT = Path("/data/public/models")
CHUNKS_FILE = Path(__file__).parent / "output" / "chaiting-chunks.jsonl"
PALACE_DIR  = Path(__file__).parent / "output" / "compare-palace-gpu0"

MODEL_CONFIGS = [
    {
        "name":         "Qwen3-0.6B",
        "path":         str(MODELS_ROOT / "Qwen3-0.6B"),
        "pooling":      "mean",
        "dim":          1024,
        "max_length":   512,
        "batch_size":   32,
        "query_prefix": "",
    },
    {
        "name":         "Qwen3-Embedding-4B",
        "path":         str(MODELS_ROOT / "Qwen3-Embedding-4B"),
        "pooling":      "last_token",
        "dim":          2560,
        "max_length":   512,
        "batch_size":   8,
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

DEVICE = "cuda:0"


# ── Pooling ───────────────────────────────────────────────────────────────────

def mean_pool(hidden: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
    expanded = mask.unsqueeze(-1).expand(hidden.size()).float()
    return torch.sum(hidden * expanded, 1) / torch.clamp(expanded.sum(1), min=1e-9)


def last_token_pool(hidden: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
    last_idx = mask.sum(dim=1) - 1
    batch_idx = torch.arange(hidden.size(0), device=hidden.device)
    return hidden[batch_idx, last_idx]


def l2_normalize(v: torch.Tensor) -> torch.Tensor:
    return torch.nn.functional.normalize(v, p=2, dim=1)


# ── Embedder ──────────────────────────────────────────────────────────────────

class Embedder:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        print(f"\n{'='*60}")
        print(f"  Loading {cfg['name']}  (dim={cfg['dim']}, pooling={cfg['pooling']})")

        self.tokenizer = AutoTokenizer.from_pretrained(cfg["path"])
        if cfg["pooling"] == "last_token":
            self.tokenizer.padding_side = "left"

        self.model = AutoModel.from_pretrained(
            cfg["path"],
            dtype=torch.float16,
            device_map={"": DEVICE},
        )
        self.model.eval()
        vram = torch.cuda.memory_allocated(0) / 1024**3
        print(f"  Ready. VRAM after load: {vram:.2f} GB")

    def _embed(self, texts: list) -> np.ndarray:
        all_vecs = []
        bs = self.cfg["batch_size"]
        for i in range(0, len(texts), bs):
            batch = texts[i : i + bs]
            enc = self.tokenizer(
                batch,
                padding=True,
                truncation=True,
                max_length=self.cfg["max_length"],
                return_tensors="pt",
            ).to(DEVICE)
            with torch.no_grad():
                hidden = self.model(**enc).last_hidden_state
            if self.cfg["pooling"] == "mean":
                vecs = mean_pool(hidden, enc["attention_mask"])
            else:
                vecs = last_token_pool(hidden, enc["attention_mask"])
            all_vecs.append(l2_normalize(vecs).cpu().float().numpy())
        return np.vstack(all_vecs)

    def embed_docs(self, texts: list) -> np.ndarray:
        return self._embed(texts)

    def embed_query(self, query: str) -> np.ndarray:
        return self._embed([self.cfg["query_prefix"] + query])

    def unload(self):
        del self.model, self.tokenizer
        gc.collect()
        torch.cuda.empty_cache()
        print(f"  Unloaded. VRAM now: {torch.cuda.memory_allocated(0)/1024**3:.2f} GB")


# ── ChromaDB ──────────────────────────────────────────────────────────────────

def get_collection(model_name: str, dim: int):
    col_name = f"embed_{model_name.replace('-','_').replace('.','_')}"
    client = chromadb.PersistentClient(
        path=str(PALACE_DIR / model_name)
    )
    return client.get_or_create_collection(
        col_name,
        metadata={"hnsw:space": "cosine"},
        embedding_function=None,
    )


def upsert_all(col, chunks: list, embeddings: np.ndarray, bs: int = 512):
    for i in range(0, len(chunks), bs):
        cb, eb = chunks[i:i+bs], embeddings[i:i+bs]
        col.upsert(
            ids=[c["chunk_id"] for c in cb],
            embeddings=eb.tolist(),
            documents=[c["text"] for c in cb],
            metadatas=[{
                "convo_index": c["convo_index"],
                "chunk_index": c["chunk_index"],
                "global_index": c["global_index"],
                "room": c["room"],
                "char_count": c["char_count"],
            } for c in cb],
        )


def query_col(col, qvec: np.ndarray, n: int = 3):
    res = col.query(
        query_embeddings=[qvec[0].tolist()],
        n_results=n,
        include=["documents", "distances"],
    )
    return [(round(1 - d, 4), doc)
            for d, doc in zip(res["distances"][0], res["documents"][0])]


# ── Run one model ─────────────────────────────────────────────────────────────

def run_model(cfg: dict, chunks: list) -> dict:
    torch.cuda.reset_peak_memory_stats(0)
    embedder = Embedder(cfg)

    print(f"  Embedding {len(chunks)} chunks (batch={cfg['batch_size']}) ...")
    t0 = time.time()
    embeddings = embedder.embed_docs([c["text"] for c in chunks])
    elapsed = time.time() - t0
    throughput = len(chunks) / elapsed
    vram_peak = torch.cuda.max_memory_allocated(0) / 1024**3
    print(f"  {elapsed:.1f}s | {throughput:.1f} samples/s | peak VRAM {vram_peak:.2f} GB")

    print("  Storing in ChromaDB ...")
    col = get_collection(cfg["name"], cfg["dim"])
    upsert_all(col, chunks, embeddings)

    query_results = {}
    for q in TEST_QUERIES:
        query_results[q] = query_col(col, embedder.embed_query(q))

    embedder.unload()

    return {
        "name": cfg["name"], "dim": cfg["dim"],
        "n_chunks": len(chunks),
        "elapsed_s": round(elapsed, 1),
        "throughput": round(throughput, 1),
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
    print("  RETRIEVAL RESULTS (top-3, cosine similarity)")
    print(f"{'─'*70}")
    for q in TEST_QUERIES:
        print(f"\n  Query: \"{q}\"")
        for s in stats_list:
            hits = s["query_results"].get(q, [])
            print(f"\n    [{s['name']}]")
            for rank, (sim, doc) in enumerate(hits, 1):
                preview = doc.replace("\n", " ")[:100]
                print(f"      #{rank} sim={sim:.4f}  {preview}")

    print(f"\n{'─'*70}")
    print("  AVG TOP-1 SIMILARITY")
    print(f"{'─'*70}")
    for s in stats_list:
        sims = [v[0][0] for v in s["query_results"].values() if v]
        avg = sum(sims) / len(sims) if sims else 0
        print(f"  {s['name']:<26}  {avg:.4f}")


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", type=int, default=500,
                        help="Chunks to embed per model (0 = all 360k)")
    args = parser.parse_args()

    gpu = torch.cuda.get_device_name(0)
    mem = torch.cuda.get_device_properties(0).total_memory / 1024**3
    free = torch.cuda.mem_get_info(0)[0] / 1024**3
    print(f"GPU 0: {gpu}  total={mem:.1f}GB  free={free:.1f}GB")

    PALACE_DIR.mkdir(parents=True, exist_ok=True)

    n = args.sample
    print(f"Loading {'all' if n == 0 else n} chunks ...")
    chunks = []
    with open(CHUNKS_FILE, "r") as f:
        for line in f:
            if n and len(chunks) >= n:
                break
            chunks.append(json.loads(line))
    print(f"Loaded {len(chunks)} chunks.\n")

    all_stats = []
    for cfg in MODEL_CONFIGS:
        all_stats.append(run_model(cfg, chunks))

    print_report(all_stats)

    report_path = PALACE_DIR / "comparison_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(all_stats, f, ensure_ascii=False, indent=2)
    print(f"\nReport saved: {report_path}")


if __name__ == "__main__":
    main()

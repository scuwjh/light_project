#!/usr/bin/env python3
"""
vectorize_all.py — Embed all 360k chunks with Qwen3-Embedding-4B → ChromaDB.

Features:
  - Resume: checks existing IDs in ChromaDB, skips already embedded chunks
  - Progress: logs every LOG_INTERVAL batches with rate and ETA
  - OOM guard: halves batch_size on OOM and retries automatically
  - Final verify: reports total count in collection

Run:
    CUDA_VISIBLE_DEVICES=0 nohup python scripts/vectorize_all.py \
        > /tmp/vectorize_all.log 2>&1 &
    tail -f /tmp/vectorize_all.log
"""

import json
import logging
import sys
import time
from datetime import timedelta
from pathlib import Path

import numpy as np
import torch
import chromadb
from transformers import AutoTokenizer, AutoModel

# ── Config ────────────────────────────────────────────────────────────────────

MODEL_PATH   = "/data/public/models/Qwen3-Embedding-4B"
CHUNKS_FILE  = Path(__file__).parent / "output" / "chaiting-chunks.jsonl"
PALACE_PATH  = Path(__file__).parent / "output" / "chaiting-palace"
COLLECTION   = "mempalace_drawers"

BATCH_SIZE   = 16      # chunks per GPU forward pass
UPSERT_EVERY = 512     # flush to ChromaDB every N embedded chunks
LOG_INTERVAL = 50      # log every N batches
MAX_LENGTH   = 512
DEVICE       = "cuda:0"

# ── Logging ───────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(message)s",
    datefmt="%H:%M:%S",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger()

# ── Embedding helpers ─────────────────────────────────────────────────────────

def last_token_pool(hidden: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
    """Pick the last non-padding token (requires left-padding)."""
    last_idx = mask.sum(dim=1) - 1
    return hidden[torch.arange(hidden.size(0), device=hidden.device), last_idx]


def embed_texts(tokenizer, model, texts: list, max_length: int, batch_size: int) -> np.ndarray:
    """Embed a list of texts, return (N, 2560) float32 array."""
    all_vecs = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        enc = tokenizer(
            batch,
            padding=True,
            truncation=True,
            max_length=max_length,
            return_tensors="pt",
        ).to(DEVICE)
        with torch.no_grad():
            hidden = model(**enc).last_hidden_state
        vecs = last_token_pool(hidden, enc["attention_mask"])
        vecs = torch.nn.functional.normalize(vecs, p=2, dim=1)
        all_vecs.append(vecs.cpu().float().numpy())
    return np.vstack(all_vecs)

# ── ChromaDB helpers ──────────────────────────────────────────────────────────

def open_collection(palace_path: Path) -> chromadb.Collection:
    palace_path.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(palace_path))
    return client.get_or_create_collection(
        COLLECTION,
        metadata={"hnsw:space": "cosine"},
        embedding_function=None,
    )


def get_existing_ids(col) -> set:
    log.info("Fetching existing IDs from ChromaDB ...")
    result = col.get(include=[])   # IDs only, no vectors/docs
    ids = set(result["ids"])
    log.info(f"Already embedded: {len(ids):,}")
    return ids


def upsert_buffer(col, chunks: list, vecs: list):
    mat = np.vstack(vecs)
    col.upsert(
        ids=[c["chunk_id"] for c in chunks],
        embeddings=mat.tolist(),
        documents=[c["text"] for c in chunks],
        metadatas=[{
            "convo_index":  c["convo_index"],
            "chunk_index":  c["chunk_index"],
            "global_index": c["global_index"],
            "room":         c["room"],
            "char_count":   c["char_count"],
            "source_file":  c["source_file"],
        } for c in chunks],
    )

# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    # GPU info
    log.info(f"GPU:  {torch.cuda.get_device_name(0)}")
    log.info(f"VRAM: {torch.cuda.get_device_properties(0).total_memory / 1024**3:.1f} GB total  "
             f"/ {torch.cuda.mem_get_info(0)[0] / 1024**3:.1f} GB free")

    # Count total
    log.info(f"Counting chunks in {CHUNKS_FILE} ...")
    with open(CHUNKS_FILE) as f:
        total_chunks = sum(1 for _ in f)
    log.info(f"Total chunks: {total_chunks:,}")

    # ChromaDB
    col = open_collection(PALACE_PATH)
    existing_ids = get_existing_ids(col)
    remaining = total_chunks - len(existing_ids)
    log.info(f"Remaining:    {remaining:,}")

    if remaining == 0:
        log.info("All chunks already embedded. Nothing to do.")
        log.info(f"Collection '{COLLECTION}': {col.count():,} records in {PALACE_PATH}")
        return

    # Load model
    log.info(f"Loading model from {MODEL_PATH} ...")
    tokenizer = AutoTokenizer.from_pretrained(MODEL_PATH)
    tokenizer.padding_side = "left"   # required for last-token pooling
    model = AutoModel.from_pretrained(
        MODEL_PATH,
        dtype=torch.float16,
        device_map={"": DEVICE},
    )
    model.eval()
    log.info(f"Model ready. VRAM used: {torch.cuda.memory_allocated(0) / 1024**3:.2f} GB")
    log.info("=" * 60)

    # Embedding loop
    # upsert_buf holds (chunk, vec) pairs — chunk and vec stay in sync,
    # cleared together only after a successful upsert.
    batch_size = BATCH_SIZE
    embed_pending: list = []        # chunks accumulating toward next forward pass
    upsert_buf:   list = []         # (chunk, vec) pairs ready to write to ChromaDB
    n_done    = 0
    n_batches = 0
    t_start   = time.time()

    def flush():
        if not upsert_buf:
            return
        chunks_to_write = [item[0] for item in upsert_buf]
        vecs_to_write   = [item[1] for item in upsert_buf]
        upsert_buffer(col, chunks_to_write, vecs_to_write)
        upsert_buf.clear()

    with open(CHUNKS_FILE) as f:
        for line in f:
            chunk = json.loads(line)
            if chunk["chunk_id"] in existing_ids:
                continue

            embed_pending.append(chunk)
            if len(embed_pending) < batch_size:
                continue

            # Embed this batch
            texts = [c["text"] for c in embed_pending]
            try:
                vecs = embed_texts(tokenizer, model, texts, MAX_LENGTH, batch_size)
            except torch.OutOfMemoryError:
                batch_size = max(1, batch_size // 2)
                log.warning(f"OOM — batch_size → {batch_size}, retrying ...")
                torch.cuda.empty_cache()
                vecs = embed_texts(tokenizer, model, texts, MAX_LENGTH, batch_size)

            for c, v in zip(embed_pending, vecs):
                upsert_buf.append((c, v))
            n_done    += len(embed_pending)
            n_batches += 1
            embed_pending.clear()

            # Flush to ChromaDB
            if len(upsert_buf) >= UPSERT_EVERY:
                flush()

            # Progress
            if n_batches % LOG_INTERVAL == 0:
                elapsed = time.time() - t_start
                rate    = n_done / elapsed
                eta     = str(timedelta(seconds=int((remaining - n_done) / rate)))
                vram    = torch.cuda.memory_allocated(0) / 1024**3
                log.info(
                    f"  {n_done:>7,}/{remaining:,} ({n_done/remaining*100:5.1f}%)  "
                    f"{rate:5.1f} samples/s  ETA {eta}  VRAM {vram:.2f}GB"
                )

    # Last partial batch
    if embed_pending:
        vecs = embed_texts(tokenizer, model,
                           [c["text"] for c in embed_pending],
                           MAX_LENGTH, batch_size)
        for c, v in zip(embed_pending, vecs):
            upsert_buf.append((c, v))
        n_done += len(embed_pending)
        embed_pending.clear()

    flush()

    elapsed = time.time() - t_start
    log.info("=" * 60)
    log.info(f"Done. {n_done:,} chunks embedded in {timedelta(seconds=int(elapsed))}")
    log.info(f"Throughput: {n_done / elapsed:.1f} samples/s")
    log.info(f"Collection '{COLLECTION}': {col.count():,} total records")
    log.info(f"Palace path: {PALACE_PATH}")


if __name__ == "__main__":
    main()

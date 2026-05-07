"""
Export all facts from Qdrant across all collections.

Usage:
    .venv/bin/python export_qdrant_facts.py [options]

Options:
    --host              Qdrant host (default: 127.0.0.1)
    --port              Qdrant port (default: 16335)
    --output            Output JSON file path (default: tmp/qdrant_facts_export.json)
    --batch-size        Scroll batch size per request (default: 1000)
    --limit             Max records per collection, for preview/testing (default: no limit)
"""

import argparse
import json
import os

from qdrant_client import QdrantClient


def export_facts(host: str, port: int, batch_size: int, limit_per_collection: int | None) -> list[dict]:
    client = QdrantClient(host=host, port=port)

    collections = client.get_collections().collections
    print(f"Found {len(collections)} collection(s): {[c.name for c in collections]}")

    results = []

    for col in collections:
        name = col.name
        offset = None
        col_count = 0

        while True:
            fetch_limit = batch_size
            if limit_per_collection is not None:
                remaining = limit_per_collection - col_count
                if remaining <= 0:
                    break
                fetch_limit = min(batch_size, remaining)

            points, next_offset = client.scroll(
                collection_name=name,
                offset=offset,
                limit=fetch_limit,
                with_payload=True,
                with_vectors=False,
            )

            for point in points:
                text = (point.payload or {}).get("data")
                if text:
                    results.append({"text": text, "collection_name": name})
                    col_count += 1

            print(f"  [{name}] fetched {col_count} records so far...")

            if next_offset is None:
                break
            offset = next_offset

        print(f"  [{name}] done: {col_count} records with text field")

    return results


def main():
    parser = argparse.ArgumentParser(description="Export Qdrant facts to JSON")
    parser.add_argument("--host", default="127.0.0.1", help="Qdrant host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=16335, help="Qdrant port (default: 16335)")
    parser.add_argument("--output", default="tmp/qdrant_facts_export.json", help="Output file path (default: tmp/qdrant_facts_export.json)")
    parser.add_argument("--batch-size", type=int, default=1000, dest="batch_size", help="Scroll batch size (default: 1000)")
    parser.add_argument("--limit", type=int, default=None, help="Max records per collection, for testing (default: no limit)")
    args = parser.parse_args()

    facts = export_facts(
        host=args.host,
        port=args.port,
        batch_size=args.batch_size,
        limit_per_collection=args.limit,
    )

    os.makedirs(os.path.dirname(args.output), exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(facts, f, ensure_ascii=False, indent=2)

    print(f"\nExported {len(facts)} records -> {args.output}")


if __name__ == "__main__":
    main()

from qdrant_client import QdrantClient
from qdrant_client.http.models import *

client = QdrantClient(url="http://localhost:6333")   # 本地 Docker 默认

# 4 种 distance 对应的 collection（必须和 YAML 里的 db_label 完全一致）
configs = [
    ("qdrant-openai50k-cosine",     Distance.COSINE),
    ("qdrant-openai50k-dot",        Distance.DOT),
    ("qdrant-openai50k-euclid",     Distance.EUCLID),
    ("qdrant-openai50k-manhattan",  Distance.MANHATTAN),
]

for collection_name, distance_type in configs:
    # 删除旧 collection（防止参数冲突）
    if client.collection_exists(collection_name):
        client.delete_collection(collection_name)
        print(f"🗑️  已删除旧 collection: {collection_name}")
    else:
        print(f"ℹ️  collection {collection_name} 不存在，无需删除")
    client.create_collection(
        collection_name=collection_name,
        vectors_config=VectorParams(
            size=1536,                    # Small OpenAI 1536 维
            distance=distance_type,
            on_disk=True
        ),
        hnsw_config=HnswConfigDiff(
            m=16,                         # 你之前常用的 m 值
            ef_construct=200,             # 你之前常用的 ef_construct
            payload_m=32
        ),
        quantization_config=ScalarQuantization(   # 可选 INT8 量化
            scalar=ScalarQuantizationConfig(
                type=ScalarType.INT8,
                quantile=0.99,
                always_ram=True
            )
        ),
        shard_number=2,
        on_disk_payload=True
    )
    print(f"✅ 已成功创建: {collection_name}（distance={distance_type.value}）")
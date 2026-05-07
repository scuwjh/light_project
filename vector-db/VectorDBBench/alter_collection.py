from qdrant_client import QdrantClient
from qdrant_client.http.models import *

# ================== 请根据你的实际情况修改 ==================
client = QdrantClient(
    url="http://localhost:6333",      # ← 改成你的实际端口（Docker 默认是 6333）
    # api_key="xxxxx"                 # ← 本地 Docker 默认不需要，删掉或注释掉
)

collection_name = "qdrant-label-filter-1M"   # ← 推荐和 YAML 里的 db_label 保持一致

# 删除旧 collection（可选）
client.delete_collection(collection_name)

# 创建带自定义 HNSW 参数的 collection
client.create_collection(
    collection_name=collection_name,
    vectors_config=VectorParams(
        size=1536,                     # ← OpenAI 1536dim，必须和你的 dataset 一致
        distance=Distance.COSINE,
        on_disk=True
    ),
    hnsw_config=HnswConfigDiff(
        m=16,                         # ← 你想要的 m 值
        ef_construct=200,             # ← 你想要的 ef_construct
        payload_m=32                  # ← payload 索引参数
    ),
    quantization_config=ScalarQuantization(   # ← 可选：开启 INT8 标量量化
        scalar=ScalarQuantizationConfig(
            type=ScalarType.INT8,
            quantile=0.99,
            always_ram=True
        )
    ),
    shard_number=2,               # ← 可根据机器资源调整
    on_disk_payload=True
)

print(f"✅ 已成功创建 collection: {collection_name}（带自定义 HNSW 参数）")

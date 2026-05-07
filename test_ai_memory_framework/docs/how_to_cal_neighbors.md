在 VDBench（即 VectorDBBench）中，neighbors.parquet 的“真值”（ground truth）定义如下：
每个 test.parquet 中的 test item（query 向量），对应一组 neighbors_id，这就是该 query 在 train.parquet（base/train 向量集）中的精确 top-k 最近邻居 ID 列表。
具体是怎么计算/定义的？

精确 brute-force 计算（不是近似搜索）：
使用 FAISS 的 IndexFlatL2（L2 欧氏距离，brute-force 暴力搜索）构建索引。
对每个 query 向量，在所有 train 向量上计算距离。
取出距离最近的 top-k 个 train 向量的 id（来自 train.parquet 的 id 列），按距离从小到大（或相似度从高到低）排序。

核心代码（官方教程里的 compute_ground_truth 函数）：

Pythonimport faiss
import numpy as np

def compute_ground_truth(train_vectors: np.ndarray, test_vectors: np.ndarray, top_k: int = 10):
    dim = train_vectors.shape[1]
    index = faiss.IndexFlatL2(dim)      # L2 距离（欧氏距离）
    index.add(train_vectors)            # 把所有 base/train 向量加进索引
    _, indices = index.search(test_vectors, top_k)   # 对每个 query 搜索 top-k
    return indices                      # 返回 shape = (num_queries, top_k) 的 ID 矩阵
然后把结果保存成 neighbors.parquet：

列1：id → test/query 的 ID（和 test.parquet 里的 id 对应）
列2：neighbors_id → array[int]（就是上面算出的 top-k 邻居 ID 列表）

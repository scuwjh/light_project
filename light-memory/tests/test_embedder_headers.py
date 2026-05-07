"""验证 OpenAI embedder 的 default_headers 配置是否生效。

直接使用 openai 客户端调用外部 embedding 服务，检查 x-app-id header 能否正常携带。
"""

from openai import OpenAI

API_KEY = "cky_dlRKJtagX3Vq2G27mWRy"
BASE_URL = "https://api-chat.charaboard.com/external/v1"
MODEL = "Qwen/Qwen3-Embedding-8B"
APP_ID = "4"

TEST_CASES = [
    ("4096维（默认）", 4096),
    ("2560维（截断）", 2560),
]


def test_embedding_with_headers(dims: int) -> list[float]:
    client = OpenAI(
        api_key=API_KEY,
        base_url=BASE_URL,
        default_headers={"x-app-id": APP_ID},
    )
    resp = client.embeddings.create(
        input=["这是一段测试文本，用于验证向量服务是否正常。"],
        model=MODEL,
        dimensions=dims,
    )
    return resp.data[0].embedding


def main() -> None:
    for label, dims in TEST_CASES:
        print(f"\n[{label}]")
        embedding = test_embedding_with_headers(dims)
        actual_dims = len(embedding)
        assert actual_dims == dims, f"期望 {dims} 维，实际返回 {actual_dims} 维"
        print(f"  维度: {actual_dims} ✓")
        print(f"  前5个值: {embedding[:5]}")
    print("\n所有测试通过 ✓")


if __name__ == "__main__":
    main()

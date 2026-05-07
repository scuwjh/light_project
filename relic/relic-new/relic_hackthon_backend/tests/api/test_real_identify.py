"""
测试脚本：调用 /api/v1/sessions/identify 接口进行文物识别

使用方式:
    python -m tests.api.test_real_identify

环境变量:
    CHARABOARD_API_KEY: Charaboard API 密钥
    CHARABOARD_BASE_URL: API 基础 URL (可选)
    LLM_IDENTIFY_GPT_TYPE: 识别模型类型 (可选，默认 8602)
"""

import base64
import os
import sys
from pathlib import Path

# 将项目根目录添加到 Python 路径
project_root = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(project_root))

from fastapi.testclient import TestClient

from relic_backend.main import create_app


def load_image_as_base64(image_path: str) -> str:
    """读取图片并转换为 base64 字符串"""
    with open(image_path, "rb") as f:
        image_data = f.read()
    return base64.b64encode(image_data).decode("utf-8")


def main():
    # 图片路径
    image_path = project_root / "Snipaste_2026-02-24_16-02-57.png"

    if not image_path.exists():
        print(f"错误: 图片不存在 {image_path}")
        sys.exit(1)

    print(f"读取图片: {image_path}")
    image_base64 = load_image_as_base64(str(image_path))
    print(f"图片 base64 长度: {len(image_base64)}")

    # 检查环境变量
    api_key = os.environ.get("CHARABOARD_API_KEY")
    if not api_key:
        print("警告: CHARABOARD_API_KEY 未设置，将使用本地回退逻辑")

    # 创建测试客户端
    print("\n创建 FastAPI 测试客户端...")
    app = create_app(database_url="sqlite+pysqlite:///:memory:")
    client = TestClient(app)

    # 调用识别接口
    print("\n调用 /api/v1/sessions/identify 接口...")
    headers = {"Device-ID": "test-device-001"}

    response = client.post(
        "/api/v1/sessions/identify",
        headers=headers,
        json={"image_base64": image_base64},
    )

    print(f"\n响应状态码: {response.status_code}")
    print(f"响应内容:")

    if response.status_code == 200:
        body = response.json()
        print(f"  session_id: {body.get('session_id')}")
        print(f"  relic_info:")
        print(f"    id: {body.get('relic_info', {}).get('id')}")
        print(f"    name: {body.get('relic_info', {}).get('name')}")
        print(f"  first_message: {body.get('first_message')}")
    else:
        print(f"  {response.text}")

    # 获取会话消息
    if response.status_code == 200:
        session_id = response.json().get("session_id")
        print(f"\n获取会话消息: /api/v1/sessions/{session_id}/messages")

        messages_resp = client.get(
            f"/api/v1/sessions/{session_id}/messages",
            headers=headers,
        )

        if messages_resp.status_code == 200:
            messages = messages_resp.json()
            print(f"消息数量: {len(messages)}")
            for msg in messages:
                print(f"  - type: {msg.get('message_type')}, sender: {msg.get('sender_id')}")
                if msg.get("message_type") == "identify_raw":
                    print(f"    content: {msg.get('content', '')[:200]}...")


if __name__ == "__main__":
    main()

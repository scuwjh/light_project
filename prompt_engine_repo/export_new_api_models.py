#!/usr/bin/env python3
"""
查询 NEW API 服务支持的所有模型
请求 /v1/models 端点并保存结果到 JSON 文件
"""

import os
import json
import requests
from datetime import datetime


def fetch_available_models(base_url: str, api_key: str) -> dict:
    """
    从 OpenAI 兼容 API 获取可用模型列表

    Args:
        base_url: API 基础 URL (例如: http://192.168.12.226:7000/v1/)
        api_key: API 密钥

    Returns:
        dict: 包含模型列表的响应数据
    """
    models_endpoint = f"{base_url.rstrip('/')}/models"

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }

    print(f"🔍 正在请求模型列表: {models_endpoint}")

    try:
        response = requests.get(models_endpoint, headers=headers, timeout=30)
        response.raise_for_status()

        data = response.json()
        print(f"✅ 成功获取 {len(data.get('data', []))} 个模型")
        return data

    except requests.exceptions.RequestException as e:
        print(f"❌ 请求失败: {e}")
        raise


def extract_model_names(models_data: dict) -> list:
    """
    从 API 响应中提取模型名称列表

    Args:
        models_data: API 返回的模型数据

    Returns:
        list: 模型名称列表（按字母顺序排序）
    """
    if 'data' not in models_data:
        return []

    model_names = [model.get('id') for model in models_data['data'] if 'id' in model]
    return sorted(model_names)


def save_models_to_file(models_data: dict, output_file: str):
    """
    保存模型数据到 JSON 文件

    Args:
        models_data: 完整的 API 响应数据
        output_file: 输出文件路径
    """
    # 确保输出目录存在
    output_dir = os.path.dirname(output_file)
    if output_dir and not os.path.exists(output_dir):
        os.makedirs(output_dir, exist_ok=True)

    # 添加元数据
    # result = {
    #     "fetched_at": datetime.now().isoformat(),
    #     "total_models": len(models_data.get('data', [])),
    #     "model_names": extract_model_names(models_data),
    #     "raw_data": models_data
    # }
    result = extract_model_names(models_data)
    result.sort()


    # 保存到文件
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"💾 结果已保存到: {output_file}")


def main():
    """主函数"""
    # 从环境变量读取配置
    api_key = os.getenv("LOCAL_NEW_API_KEY")
    if not api_key:
        print("❌ 错误: 环境变量 LOCAL_NEW_API_KEY 未设置")
        print("请先设置: export LOCAL_NEW_API_KEY='your-api-key'")
        return 1

    # 配置参数
    base_url = "http://192.168.12.226:7000/v1/"
    output_file = "./data/new_api_support_models.json"

    print("=" * 60)
    print("🚀 NEW API 模型查询工具")
    print("=" * 60)
    print(f"API 地址: {base_url}")
    print(f"输出文件: {output_file}")
    print("=" * 60)

    try:
        models_data = fetch_available_models(base_url, api_key)
        save_models_to_file(models_data, output_file)
        return 0

    except Exception as e:
        print(f"❌ 执行失败: {e}")
        return 1


if __name__ == "__main__":
    exit(main())

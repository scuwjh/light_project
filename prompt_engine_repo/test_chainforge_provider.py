#!/usr/bin/env python3
"""
ChainForge Local Provider 测试脚本
并发调用 LocalDeepSeekCompletion 函数测试所有配置的模型
"""

import os
import sys
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, Tuple
import time

# 导入要测试的 provider 函数和模型列表
from chainforge_local_provider import LocalDeepSeekCompletion, MODELS_TO_TEST


TEST_PROMPT = "你好，请用一句话介绍你自己。"
MAX_WORKERS = 7  # 并发数，等于模型数量


def test_single_model(model: str) -> Tuple[str, bool, str, Dict]:
    """
    测试单个模型

    Args:
        model: 模型名称

    Returns:
        (模型名, 成功标志, 响应内容或错误信息, 元数据)
    """
    print(f"🧪 开始测试: {model}")

    start_time = time.time()

    try:
        response = LocalDeepSeekCompletion(
            prompt=TEST_PROMPT,
            model=model,
            temperature=0.7,
            max_tokens=500
        )

        elapsed = round(time.time() - start_time, 2)

        print(f"✅ {model} - 成功 ({elapsed}s)")

        return model, True, response, {
            "elapsed_time": elapsed,
            "response_length": len(response)
        }

    except Exception as e:
        elapsed = round(time.time() - start_time, 2)
        error_msg = str(e)

        print(f"❌ {model} - 失败 ({elapsed}s): {error_msg[:100]}")

        return model, False, error_msg, {
            "elapsed_time": elapsed,
            "error_type": type(e).__name__
        }


def run_concurrent_tests() -> Dict:
    """
    并发运行所有模型测试

    Returns:
        测试结果汇总
    """
    # 检查环境变量
    api_key = os.getenv("LOCAL_NEW_API_KEY")
    if not api_key:
        print("❌ 错误: 环境变量 LOCAL_NEW_API_KEY 未设置！")
        print("请先设置: export LOCAL_NEW_API_KEY='your-api-key'")
        sys.exit(1)

    print("="*70)
    print("🚀 ChainForge Local Provider 并发测试")
    print("="*70)
    print(f"📝 测试提示词: {TEST_PROMPT}")
    print(f"🎯 待测试模型: {len(MODELS_TO_TEST)} 个")
    print(f"⚡ 并发数: {MAX_WORKERS}")
    print(f"⏰ 开始时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*70)
    print()

    results = {
        "timestamp": datetime.now().isoformat(),
        "total": len(MODELS_TO_TEST),
        "success": 0,
        "failed": 0,
        "models": {}
    }

    overall_start = time.time()

    # 使用线程池并发测试
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        # 提交所有任务
        future_to_model = {
            executor.submit(test_single_model, model): model
            for model in MODELS_TO_TEST
        }

        # 收集结果
        for future in as_completed(future_to_model):
            model_name, success, response, metadata = future.result()

            results["models"][model_name] = {
                "success": success,
                "response": response[:200] if success else response[:500],
                "metadata": metadata
            }

            if success:
                results["success"] += 1
            else:
                results["failed"] += 1

    overall_elapsed = round(time.time() - overall_start, 2)
    results["total_elapsed"] = overall_elapsed

    return results


def print_summary(results: Dict):
    """
    打印测试结果汇总
    """
    print("\n" + "="*70)
    print("📊 测试结果汇总")
    print("="*70)
    print(f"⏰ 完成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"⏱️  总耗时: {results['total_elapsed']}s")
    print(f"🎯 总计: {results['total']} 个模型")
    print(f"✅ 成功: {results['success']} 个")
    print(f"❌ 失败: {results['failed']} 个")
    print(f"📈 成功率: {results['success']/results['total']*100:.1f}%")
    print("="*70)

    # 成功的模型
    success_models = sorted(
        [(m, r) for m, r in results["models"].items() if r["success"]],
        key=lambda x: x[1]["metadata"]["elapsed_time"]
    )

    if success_models:
        print("\n✅ 可用模型列表 (按响应时间排序):")
        for model, result in success_models:
            metadata = result["metadata"]
            response = result["response"]
            print(f"\n  📦 {model}")
            print(f"     ⏱️  耗时: {metadata['elapsed_time']}s")
            print(f"     📏 响应长度: {metadata['response_length']} 字符")
            print(f"     💬 响应预览: {response[:80]}...")

    # 失败的模型
    failed_models = [(m, r) for m, r in results["models"].items() if not r["success"]]

    if failed_models:
        print("\n❌ 不可用模型列表:")
        for model, result in failed_models:
            metadata = result["metadata"]
            error = result["response"]
            print(f"\n  📦 {model}")
            print(f"     ⏱️  耗时: {metadata['elapsed_time']}s")
            print(f"     ⚠️  错误类型: {metadata.get('error_type', 'Unknown')}")
            print(f"     💬 错误信息: {error[:150]}...")

    print("\n" + "="*70)

    return 0 if results["failed"] == 0 else 1


def main():
    """
    主函数
    """
    try:
        results = run_concurrent_tests()
        exit_code = print_summary(results)
        sys.exit(exit_code)
    except KeyboardInterrupt:
        print("\n\n⚠️  测试被用户中断")
        sys.exit(130)
    except Exception as e:
        print(f"\n\n❌ 测试脚本执行失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()

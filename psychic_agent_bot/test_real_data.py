"""使用真实对话数据测试 FastAPI 接口"""
import argparse
import asyncio
import json
import random
from datetime import datetime
from pathlib import Path

import httpx

BASE_URL = "http://localhost:8000"
DATA_FILE = "/data/shi/repos/light-data/tmp/robot_ctx_and_output.jsonl.0530.10k"

random.seed(74751)


def parse_args():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(
        description="FastAPI 接口真实数据测试",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 完整模式（默认）
  python test_real_data.py --mode full --count 10

  # 仅路由模式，保存结果
  python test_real_data.py --mode router --count 100 --output results.jsonl

  # 简化版
  python test_real_data.py -m router -n 100 -o results.jsonl
        """
    )

    parser.add_argument(
        "--mode", "-m",
        choices=["full", "router"],
        default="full",
        help="测试模式: full=完整测试(router+advisor), router=仅路由测试"
    )
    parser.add_argument(
        "--count", "-n",
        type=int,
        default=10,
        help="测试对话数量 (默认: 10)"
    )
    parser.add_argument(
        "--output", "-o",
        default=None,
        help="输出文件路径 (仅router模式, 默认: ./tmp/router_results_{timestamp}.jsonl)"
    )
    parser.add_argument(
        "--data-file",
        default=DATA_FILE,
        help=f"数据源文件 (默认: {DATA_FILE})"
    )
    parser.add_argument(
        "--min-turns",
        type=int,
        default=3,
        help="最小对话轮数过滤 (默认: 3)"
    )
    parser.add_argument(
        "--max-turns",
        type=int,
        default=None,
        help="最大对话轮数过滤 (默认: 无限制, 用于筛选短对话)"
    )
    parser.add_argument(
        "--concurrency", "-c",
        type=int,
        default=5,
        help="并发数 (仅router模式, 默认: 5)"
    )
    parser.add_argument(
        "--skip-zendiac",
        action="store_true",
        help="跳过 zendiac 产品 ctx (以 'Name:' 开头的用户消息)"
    )
    parser.add_argument(
        "--sample-count",
        type=int,
        default=1,
        help="每个对话采样次数 (用于提示词对比测试, 默认: 1)"
    )
    parser.add_argument(
        "--fixed-order",
        action="store_true",
        help="使用固定顺序而非随机选择 (用于提示词对比测试)"
    )
    parser.add_argument(
        "--prompt-compare",
        action="store_true",
        help="提示词对比模式：自动启用 fixed-order, skip-zendiac, 使用固定文件 ./tmp/prompt_compare.jsonl"
    )

    return parser.parse_args()


def load_drop_order_ids() -> set:
    """
    加载需要跳过的 order_id 列表

    从 ./tmp/drop_order_ids.txt 读取，每行一个 order_id

    Returns:
        包含所有需要跳过的 order_id 的集合
    """
    drop_file = Path("./tmp/drop_order_ids.txt")
    if not drop_file.exists():
        return set()

    drop_ids = set()
    with open(drop_file, encoding="utf-8") as f:
        for line in f:
            order_id = line.strip()
            if order_id:
                drop_ids.add(order_id)

    return drop_ids


def is_zendiac_conversation(msc_dict: list) -> bool:
    """
    检测是否为 zendiac 产品对话

    判断标准：第一条消息是用户发送的，且以 "Name:" 开头

    Args:
        msc_dict: 对话消息列表

    Returns:
        True 如果是 zendiac 对话，False 否则
    """
    if not msc_dict:
        return False

    first_msg = msc_dict[0]
    if not first_msg.get("from_user", False):
        return False

    text = first_msg.get("text", "").strip()
    return text.startswith("Name:")


def load_random_conversations(file_path: str, count: int = 10, min_turns: int = 3, max_turns: int = None, skip_zendiac: bool = False, fixed_order: bool = False, drop_order_ids: set = None) -> list:
    """从文件中随机加载对话数据"""
    print(f"📂 加载数据文件: {file_path}")

    if drop_order_ids is None:
        drop_order_ids = set()

    conversations = []
    skipped_zendiac = 0
    skipped_dropped = 0
    skipped_max_turns = 0

    with open(file_path, encoding="utf-8") as f:
        for line in f:
            try:
                data = json.loads(line.strip())
                msc_dict = data.get("msc_dict", [])
                order_id = data.get("order_id", "")

                # 过滤：至少有 min_turns 轮对话
                if len(msc_dict) < min_turns:
                    continue

                # 过滤：最多有 max_turns 轮对话
                if max_turns is not None and len(msc_dict) > max_turns:
                    skipped_max_turns += 1
                    continue

                # 过滤：跳过 drop_order_ids 中的对话
                if order_id in drop_order_ids:
                    skipped_dropped += 1
                    continue

                # 过滤：跳过 zendiac 产品对话（如果启用）
                if skip_zendiac and is_zendiac_conversation(msc_dict):
                    skipped_zendiac += 1
                    continue

                conversations.append(data)
            except json.JSONDecodeError:
                continue

    print(f"   ✅ 加载了 {len(conversations)} 条有效对话")
    if skip_zendiac and skipped_zendiac > 0:
        print(f"   ⏭️  跳过了 {skipped_zendiac} 条 zendiac 对话")
    if skipped_dropped > 0:
        print(f"   ⏭️  跳过了 {skipped_dropped} 条已标记的对话")
    if skipped_max_turns > 0:
        print(f"   ⏭️  跳过了 {skipped_max_turns} 条超过最大轮数的对话")
    
    # 故意写在这里的，为了有固定顺序的随机打乱，跟下面的fixed_order 不冲突的。上面有设置随机种子
    random.shuffle(conversations)

    # 选择对话
    if fixed_order:
        # 固定顺序：取前 count 条
        selected = conversations[:min(count, len(conversations))]
        print(f"   ✅ 按固定顺序选择了 {len(selected)} 条对话进行测试\n")
    else:
        # 随机选择
        selected = random.sample(conversations, min(count, len(conversations)))
        print(f"   ✅ 随机选择了 {len(selected)} 条对话进行测试\n")

    return selected


def calculate_order_duration(msc_dict: list) -> int:
    """计算订单持续时间（毫秒）"""
    if not msc_dict or len(msc_dict) < 2:
        return 0

    first_ts = msc_dict[0].get("ts_ms", 0)
    last_ts = msc_dict[-1].get("ts_ms", 0)

    return max(0, last_ts - first_ts)


def format_duration(duration_ms: int) -> str:
    """格式化持续时间"""
    if duration_ms < 1000:
        return f"{duration_ms}ms"
    elif duration_ms < 60000:
        return f"{duration_ms / 1000:.1f}s"
    else:
        minutes = duration_ms // 60000
        seconds = (duration_ms % 60000) // 1000
        return f"{minutes}m {seconds}s"


def save_to_jsonl(result: dict, output_file: str):
    """追加写入 jsonl 文件"""
    with open(output_file, "a", encoding="utf-8") as f:
        f.write(json.dumps(result, ensure_ascii=False) + "\n")


async def test_router_api(msc_dict: list, order_id: str) -> dict:
    """测试路由判断接口"""
    duration_ms = calculate_order_duration(msc_dict)

    # 转换消息格式
    history = [
        {
            "from_user": msg.get("from_user", False),
            "text": msg.get("text", ""),
            "ts_ms": msg.get("ts_ms", 0),
            "is_easy": False
        }
        for msg in msc_dict
    ]

    payload = {
        "star_name": "Advisor",
        "product": "genescope",
        "order_duration_ts_ms": duration_ms,
        "history": history,
        "order_id": order_id
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(f"{BASE_URL}/api/v1/router/predict", json=payload)
        return response.json()


async def test_advisor_api(msc_dict: list, order_id: str) -> dict:
    """测试完整顾问回复接口"""
    duration_ms = calculate_order_duration(msc_dict)

    # 转换消息格式
    history = [
        {
            "from_user": msg.get("from_user", False),
            "text": msg.get("text", ""),
            "ts_ms": msg.get("ts_ms", 0),
            "is_easy": False
        }
        for msg in msc_dict
    ]

    payload = {
        "star_name": "Advisor",
        "product": "genescope",
        "order_duration_ts_ms": duration_ms,
        "history": history,
        "order_id": order_id
    }

    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(f"{BASE_URL}/api/v1/advisor/reply", json=payload)
        return response.json()


async def run_router_only_test(conversation: dict, test_index: int) -> dict:
    """仅测试路由，返回结果字典"""
    msc_dict = conversation.get("msc_dict", [])
    order_id = conversation.get("order_id", "unknown")
    duration_ms = calculate_order_duration(msc_dict)

    # 转换消息格式
    history = [
        {
            "from_user": msg.get("from_user", False),
            "text": msg.get("text", ""),
            "ts_ms": msg.get("ts_ms", 0),
            "is_easy": False
        }
        for msg in msc_dict
    ]

    try:
        # 调用路由接口
        router_result = await test_router_api(msc_dict, order_id)

        # 检查是否有错误
        if "error" in router_result:
            router_result["selected_expert"] = ""
            router_result["force_expert"] = ""
            router_result["router_output"] = {}

        selected_expert = router_result.get("selected_expert", "")
        force_expert = router_result.get("force_expert", "")
        router_output = router_result.get("router_output", {})
        log_id = router_result.get("log_id", "")
        duration = router_result.get("duration_ms", 0)

        # 判断是否强制路由
        is_forced = bool(force_expert) or "forced" in router_output.get("notes", "").lower()

        # 构造结果字典
        result = {
            # 输入数据
            "order_id": order_id,
            "order_duration_ts_ms": duration_ms,
            "conversation_turns": len(msc_dict),
            "history": history,

            # 路由结果
            "selected_expert": selected_expert,
            "force_expert": force_expert,
            "router_output": router_output,
            "is_forced_routing": is_forced,

            # 性能指标
            "duration_ms": duration,
            "log_id": log_id,

            # 元数据
            "timestamp": datetime.now().isoformat(),
            "test_index": test_index,
            "product": "genescope",
            "star_name": "Advisor"
        }

        return result

    except Exception as e:
        # 返回错误结果
        return {
            "order_id": order_id,
            "order_duration_ts_ms": duration_ms,
            "conversation_turns": len(msc_dict),
            "history": history,
            "selected_expert": "",
            "force_expert": "",
            "router_output": {},
            "is_forced_routing": False,
            "duration_ms": 0,
            "log_id": "",
            "timestamp": datetime.now().isoformat(),
            "test_index": test_index,
            "product": "genescope",
            "star_name": "Advisor",
            "error": str(e)
        }


async def run_full_test(conversation: dict, test_index: int) -> dict:
    """运行完整测试（仅调用 advisor 接口），返回结果字典"""
    msc_dict = conversation.get("msc_dict", [])
    order_id = conversation.get("order_id", "unknown")
    expected_output = conversation.get("output", [])
    duration_ms = calculate_order_duration(msc_dict)

    # 转换消息格式
    history = [
        {
            "from_user": msg.get("from_user", False),
            "text": msg.get("text", ""),
            "ts_ms": msg.get("ts_ms", 0),
            "is_easy": False
        }
        for msg in msc_dict
    ]

    try:
        # 直接调用完整顾问回复接口（内部会处理路由）
        advisor_result = await test_advisor_api(msc_dict, order_id)

        # 检查是否有错误
        if "error" in advisor_result:
            return {
                "order_id": order_id,
                "order_duration_ts_ms": duration_ms,
                "conversation_turns": len(msc_dict),
                "history": history,
                "final_response": "",
                "selected_expert": "",
                "selected_skills": [],
                "check_passed": False,
                "check_errors": [],
                "duration_ms": 0,
                "log_id": "",
                "expected_output": expected_output[0] if expected_output else "",
                "timestamp": datetime.now().isoformat(),
                "test_index": test_index,
                "product": "genescope",
                "star_name": "Advisor",
                "error": advisor_result.get("error", "Unknown error")
            }

        # 构造结果字典
        result = {
            # 输入数据
            "order_id": order_id,
            "order_duration_ts_ms": duration_ms,
            "conversation_turns": len(msc_dict),
            "history": history,

            # 顾问回复结果
            "final_response": advisor_result.get("final_response", ""),
            "selected_expert": advisor_result.get("selected_expert", ""),
            "selected_skills": advisor_result.get("selected_skills", []),
            "check_passed": advisor_result.get("check_passed", False),
            "check_errors": advisor_result.get("check_errors", []),

            # 性能指标
            "duration_ms": advisor_result.get("duration_ms", 0),
            "log_id": advisor_result.get("log_id", ""),

            # 对比数据
            "expected_output": expected_output[0] if expected_output else "",

            # 元数据
            "timestamp": datetime.now().isoformat(),
            "test_index": test_index,
            "product": "genescope",
            "star_name": "Advisor"
        }

        return result

    except Exception as e:
        # 返回错误结果
        return {
            "order_id": order_id,
            "order_duration_ts_ms": duration_ms,
            "conversation_turns": len(msc_dict),
            "history": history,
            "final_response": "",
            "selected_expert": "",
            "selected_skills": [],
            "check_passed": False,
            "check_errors": [],
            "duration_ms": 0,
            "log_id": "",
            "expected_output": expected_output[0] if expected_output else "",
            "timestamp": datetime.now().isoformat(),
            "test_index": test_index,
            "product": "genescope",
            "star_name": "Advisor",
            "error": str(e)
        }


async def run_test(conversation: dict, test_index: int):
    """运行单个测试（完整模式）"""
    msc_dict = conversation.get("msc_dict", [])
    order_id = conversation.get("order_id", "unknown")
    expected_output = conversation.get("output", [])

    duration_ms = calculate_order_duration(msc_dict)

    print(f"\n{'=' * 80}")
    print(f"🧪 测试 #{test_index}")
    print(f"{'=' * 80}")
    print(f"📋 订单 ID: {order_id}")
    print(f"💬 对话轮数: {len(msc_dict)}")
    print(f"⏱️  订单持续时间: {format_duration(duration_ms)} ({duration_ms}ms)")
    print("\n📝 对话内容:")
    for i, msg in enumerate(msc_dict[:5], 1):  # 只显示前 5 条
        role = "👤 User" if msg.get("from_user") else "🤖 Bot"
        text = msg.get("text", "")[:80]
        print(f"   {i}. {role}: {text}...")
    if len(msc_dict) > 5:
        print(f"   ... (还有 {len(msc_dict) - 5} 条消息)")

    try:
        # 测试路由判断接口
        print("\n🔍 测试路由判断接口...")
        router_result = await test_router_api(msc_dict, order_id)

        if "error" in router_result:
            print(f"   ❌ 错误: {router_result.get('error')}")
            return False

        selected_expert = router_result.get("selected_expert", "")
        force_expert = router_result.get("force_expert", "")
        router_output = router_result.get("router_output", {})

        print(f"   ✅ 选中的专家: {selected_expert}")
        if force_expert:
            print(f"   ⚠️  强制专家: {force_expert}")
        if router_output:
            print(f"   📊 路由输出: {router_output}")

        # 测试完整顾问回复接口
        print("\n💬 测试完整顾问回复接口...")
        advisor_result = await test_advisor_api(msc_dict, order_id)

        if "error" in advisor_result:
            print(f"   ❌ 错误: {advisor_result.get('error')}")
            return False

        final_response = advisor_result.get("final_response", "")
        selected_expert_full = advisor_result.get("selected_expert", "")
        duration = advisor_result.get("duration_ms", 0)
        check_passed = advisor_result.get("check_passed", False)

        print(f"   ✅ 专家类型: {selected_expert_full}")
        print(f"   ✅ 检查通过: {check_passed}")
        print(f"   ⏱️  处理时间: {format_duration(duration)}")
        print(f"   💬 生成回复: {final_response[:150]}...")

        if expected_output:
            print(f"\n📌 预期输出: {expected_output[0][:150]}...")

        # 判断是否触发了真正的路由逻辑
        is_forced = "forced" in router_output.get("notes", "").lower()
        if is_forced:
            print("\n⚠️  注意: 此对话触发了强制路由（Program Guard）")
        else:
            print("\n✅ 成功: 此对话触发了正常的路由逻辑")

        return not is_forced

    except Exception as e:
        print(f"\n❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


async def main():
    args = parse_args()

    # 处理 --prompt-compare 模式
    if args.prompt_compare:
        args.fixed_order = True
        args.skip_zendiac = True
        if not args.output:
            args.output = "./tmp/prompt_compare.jsonl"
        print("=" * 80)
        print("🔬 提示词对比测试模式")
        print("=" * 80)
        print("✅ 自动启用: --fixed-order")
        print("✅ 自动启用: --skip-zendiac")
        print(f"✅ 固定输出文件: {args.output}")
        print("✅ 追加模式: 保留历史测试结果")
        print()

    print("=" * 80)
    print("🧪 FastAPI 接口真实数据测试")
    print("=" * 80)
    print(f"模式: {args.mode}")
    print(f"测试数量: {args.count}")
    if args.mode == "router" and args.output:
        print(f"输出文件: {args.output}")
    print()

    # 检查服务是否运行
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(f"{BASE_URL}/healthy")
            if response.status_code != 200:
                print("❌ 服务未运行，请先启动服务: ./start_api.sh dev")
                return
            print("✅ 服务运行正常\n")
    except Exception as e:
        print(f"❌ 无法连接到服务: {e}")
        print("   请先启动服务: ./start_api.sh dev")
        return

    # 加载测试数据
    drop_order_ids = load_drop_order_ids()
    if drop_order_ids:
        print(f"📋 加载了 {len(drop_order_ids)} 个需要跳过的 order_id\n")

    conversations = load_random_conversations(
        args.data_file,
        count=args.count,
        min_turns=args.min_turns,
        max_turns=args.max_turns,
        skip_zendiac=args.skip_zendiac,
        fixed_order=args.fixed_order,
        drop_order_ids=drop_order_ids
    )

    if args.mode == "full":
        # 完整模式（并发执行 + 保存结果）
        # 生成默认输出文件名
        if args.output:
            output_file = args.output
        else:
            # 确保 tmp 目录存在
            tmp_dir = Path("./tmp")
            tmp_dir.mkdir(exist_ok=True)
            output_file = tmp_dir / f"full_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jsonl"

        print(f"📝 结果将保存到: {output_file}")
        print(f"🔄 并发数: {args.concurrency}")
        print(f"🔁 采样次数: {args.sample_count}\n")

        # 追加模式（保留历史结果）
        if not Path(output_file).exists():
            Path(output_file).write_text("", encoding="utf-8")

        results = []
        success_count = 0
        error_count = 0
        completed_count = 0
        total_tests = len(conversations) * args.sample_count

        # 创建信号量控制并发
        semaphore = asyncio.Semaphore(args.concurrency)

        async def run_with_semaphore(conv, index, sample_id):
            """带信号量控制的测试执行"""
            async with semaphore:
                result = await run_full_test(conv, index)

                # 添加采样信息
                result["sample_id"] = sample_id
                result["sample_count"] = args.sample_count

                # 实时保存到文件（追加模式）
                save_to_jsonl(result, output_file)

                # 打印进度
                nonlocal completed_count, success_count, error_count
                completed_count += 1

                if "error" in result:
                    error_count += 1
                    status = f"❌ 错误: {result['error'][:50]}"
                else:
                    if result["check_passed"]:
                        success_count += 1
                        status = f"✅ {result['selected_expert']} - {result['final_response'][:50]}..."
                    else:
                        status = f"⚠️  {result['selected_expert']} - 检查未通过"

                print(f"🔍 [{completed_count}/{total_tests}] Sample {sample_id}/{args.sample_count} - {status}")

                return result

        # 创建所有任务（包含多次采样）
        tasks = []
        for sample_id in range(1, args.sample_count + 1):
            for i, conv in enumerate(conversations, 1):
                tasks.append(run_with_semaphore(conv, i, sample_id))

        # 并发执行所有任务
        print("开始并发测试...\n")
        results = await asyncio.gather(*tasks)

        # 总结
        print(f"\n{'=' * 80}")
        print("📊 测试总结")
        print(f"{'=' * 80}")
        print(f"对话数: {len(conversations)}")
        print(f"采样次数: {args.sample_count}")
        print(f"总测试数: {len(results)}")
        print(f"成功生成回复: {success_count} / {len(results)}")
        print(f"检查未通过: {len(results) - success_count - error_count} / {len(results)}")
        print(f"错误数: {error_count} / {len(results)}")
        print(f"\n✅ 结果已保存到: {output_file}")
        print(f"{'=' * 80}")

    else:  # router 模式
        # 生成默认输出文件名
        if args.output:
            output_file = args.output
        else:
            # 确保 tmp 目录存在
            tmp_dir = Path("./tmp")
            tmp_dir.mkdir(exist_ok=True)
            output_file = tmp_dir / f"router_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jsonl"

        print(f"📝 结果将保存到: {output_file}")
        print(f"🔄 并发数: {args.concurrency}")
        print(f"🔁 采样次数: {args.sample_count}\n")

        # 追加模式（保留历史结果）
        if not Path(output_file).exists():
            Path(output_file).write_text("", encoding="utf-8")

        # 并发执行
        results = []
        normal_routing_count = 0
        error_count = 0
        completed_count = 0
        total_tests = len(conversations) * args.sample_count

        # 创建信号量控制并发
        semaphore = asyncio.Semaphore(args.concurrency)

        async def run_with_semaphore(conv, index, sample_id):
            """带信号量控制的测试执行"""
            async with semaphore:
                result = await run_router_only_test(conv, index)

                # 添加采样信息
                result["sample_id"] = sample_id
                result["sample_count"] = args.sample_count

                # 实时保存到文件（追加模式）
                save_to_jsonl(result, output_file)

                # 打印进度
                nonlocal completed_count, normal_routing_count, error_count
                completed_count += 1

                if "error" in result:
                    error_count += 1
                    status = f"❌ 错误: {result['error'][:50]}"
                else:
                    if not result["is_forced_routing"]:
                        normal_routing_count += 1
                        status = f"✅ {result['selected_expert']} (正常路由)"
                    else:
                        status = f"⚠️  {result['selected_expert']} (强制路由)"

                print(f"🔍 [{completed_count}/{total_tests}] Sample {sample_id}/{args.sample_count} - {status}")

                return result

        # 创建所有任务（包含多次采样）
        tasks = []
        for sample_id in range(1, args.sample_count + 1):
            for i, conv in enumerate(conversations, 1):
                tasks.append(run_with_semaphore(conv, i, sample_id))

        # 并发执行所有任务
        print("开始并发测试...\n")
        results = await asyncio.gather(*tasks)

        # 总结
        print(f"\n{'=' * 80}")
        print("📊 测试总结")
        print(f"{'=' * 80}")
        print(f"对话数: {len(conversations)}")
        print(f"采样次数: {args.sample_count}")
        print(f"总测试数: {len(results)}")
        print(f"成功触发正常路由: {normal_routing_count} / {len(results)}")
        print(f"触发强制路由: {len(results) - normal_routing_count - error_count} / {len(results)}")
        print(f"错误数: {error_count} / {len(results)}")
        print(f"\n✅ 结果已保存到: {output_file}")
        print(f"{'=' * 80}")


if __name__ == "__main__":
    asyncio.run(main())

from __future__ import annotations

# 根据用户的意图, 选择使用哪个prompt, 进行判断+深入分析。
import json
import os
import re
import sys
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
from enum import Enum
from pathlib import Path
from typing import Any, TypedDict, cast
from uuid import uuid4

from langchain_openai import ChatOpenAI
from langgraph.graph import END, StateGraph
from pydantic import BaseModel, SecretStr, create_model
from dotenv import load_dotenv

from prompts import require_dob, rush_order


"""
使用LangGraph 按照如下流程做一个agent

step1: 分析用户意图，判断是评估 test_results 文件夹中的哪个文件
step2: 分析用户意图，是要用prompt中的哪个子项来做评估
step3: 调用judge_model 先对 文件+子项评估prompt，对文件做一个整体的输入评估，得到一个整体的评估结果。
step4: 把step3中的整体评估结果，解析为json格式，判断文件中的哪一些订单片段是需要被review_model 单独确认的。
step5(并发单独review， 默认并发5): 使用review_model 使用 评估prompt + 单个订单片段 + step3 对该订单的评估结果进行确认。 给出两个部分（review是否通过，已经review的结论。）
step6: 汇总输出结论: 综合step3和step5的结果，输出最终的评估结论。

"""

TEST_RESULTS_DIR = Path(__file__).resolve().parent / "test_results"
DEFAULT_CONCURRENCY = 5
MAX_CONVERSATIONS = 5  # 每批最大对话数
EVAL_RUNS_DIR = TEST_RESULTS_DIR / "eval_runs"
EVAL_INDEX_FILE = TEST_RESULTS_DIR / "eval_index.jsonl"

PROMPT_REGISTRY = {
    "require_dob": require_dob.prompt,
    "rush_order": rush_order.prompt,
}


class AgentState(TypedDict, total=False):
    query: str
    files: list[str]
    file_map: dict[str, str]
    selected_file: str
    prompt_key: str
    test_result_text: str
    cases: list[dict]
    case_map: dict
    judge_output: str | dict[str, Any]
    parsed_summary: dict
    target_map: dict
    review_targets: list[dict]
    review_results: list[dict]
    final_conclusion: dict
    # 多规则评估相关字段
    evaluation_mode: str  # "single" 或 "multi"
    rule_scope: list[str]  # 选中的规则列表
    order_scope: list[str]  # 选中的订单范围
    order_results: dict  # {case_id: {rule: output}}
    parsed_results: dict  # {rule: summary}
    target_maps: dict  # {rule: target_map}
    mode_switch: str  # "single" 或 "multi"，用于路由判断


class _SummaryMetrics(BaseModel):
    total_cases: int | None = None
    hit_cases: int | None = None
    hit_rate: float | None = None


class _IssueItem(BaseModel):
    tag: str
    conversation: list[str] = []
    count: int | None = None
    severity: str | None = None
    reasoning: str | None = None


class _IssueExtraction(BaseModel):
    overall_summary: str | None = None
    metrics: _SummaryMetrics | None = None
    issues: list[_IssueItem] = []
    notes: str | None = None


def _get_env_or_raise(key: str) -> str:
    value = os.environ.get(key)
    if not value:
        raise RuntimeError(f"缺少环境变量: {key}")
    return value


def _load_env() -> None:
    load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env")


def _get_model() -> tuple[ChatOpenAI, ChatOpenAI, ChatOpenAI]:
    llm_base_api = _get_env_or_raise("API_BASE")
    llm_api_key = _get_env_or_raise("API_KEY")
    judge = ChatOpenAI(
        model="deepseek-chat",
        api_key=SecretStr(llm_api_key),
        base_url=llm_base_api,
        temperature=1,
    )
    review = ChatOpenAI(
        model="deepseek-chat",
        api_key=SecretStr(llm_api_key),
        base_url=llm_base_api,
        temperature=0,
    )
    arbitrate = ChatOpenAI(
        model="deepseek-chat",
        api_key=SecretStr(llm_api_key),
        base_url=llm_base_api,
        temperature=0.5,
    )
    return judge, review, arbitrate


def _normalize_case_id(case_id: str) -> str:
    cleaned = case_id.strip()
    if not cleaned:
        return cleaned
    if cleaned.isdigit():
        return cleaned.lstrip("0") or "0"
    return cleaned.lower()


def _stringify_output(output_data: str | dict | BaseModel) -> str:
    if isinstance(output_data, BaseModel):
        return json.dumps(output_data.model_dump(), ensure_ascii=True)
    if isinstance(output_data, dict):
        return json.dumps(output_data, ensure_ascii=True)
    return str(output_data)


def _parse_cli_args(argv: list[str]) -> tuple[str, list[str]]:
    compare_targets = []
    query_parts = []
    i = 0
    while i < len(argv):
        token = argv[i]
        if token == "--compare":
            if i + 1 < len(argv):
                compare_targets = [v for v in argv[i + 1].split(",") if v]
                i += 2
                continue
            i += 1
            continue
        query_parts.append(token)
        i += 1
    return " ".join(query_parts).strip(), compare_targets


def _write_run_log(report: dict, query: str, compare_targets: list[str]) -> dict:
    EVAL_RUNS_DIR.mkdir(parents=True, exist_ok=True)
    run_id = f"{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid4().hex[:8]}"
    timestamp = datetime.now(timezone.utc).isoformat()

    # 根据模式构建不同的记录
    evaluation_mode = report.get("evaluation_mode", "single")

    if evaluation_mode == "multi":
        # 多规则模式记录
        run_record = {
            "run_id": run_id,
            "timestamp": timestamp,
            "query": query,
            "evaluation_mode": "multi",
            "selected_file": report.get("selected_file"),
            "rule_scope": report.get("rule_scope", []),
            "order_scope": report.get("order_scope", []),
            "evaluated_cases": report.get("evaluated_cases", []),
            "order_results": report.get("order_results", {}),
            "parsed_results": report.get("parsed_results", {}),
            "target_maps": report.get("target_maps", {}),
            "review_results": report.get("review_results", []),
            "arbitration_results": report.get("arbitration_results", []),
        }
    else:
        # 单规则模式记录
        run_record = {
            "run_id": run_id,
            "timestamp": timestamp,
            "query": query,
            "evaluation_mode": "single",
            "selected_file": report.get("selected_file"),
            "prompt_key": report.get("prompt_key"),
            "overall_evaluation": report.get("overall_evaluation"),
            "parsed_summary": report.get("parsed_summary"),
            "review_targets": report.get("review_targets", []),
            "review_results": report.get("review_results", []),
            "final_conclusion": report.get("final_conclusion"),
            "arbitration_results": report.get("arbitration_results", []),
            "final_confirmed_issues": report.get("final_confirmed_issues", {}),
        }

    run_path = EVAL_RUNS_DIR / f"{run_id}.json"
    run_path.write_text(json.dumps(run_record, ensure_ascii=False, indent=2), encoding="utf-8")

    index_record = {
        "run_id": run_id,
        "timestamp": timestamp,
        "query": query,
        "evaluation_mode": evaluation_mode,
        "selected_file": report.get("selected_file"),
        "prompt_key": report.get("prompt_key"),
        "rule_scope": report.get("rule_scope"),
        "report_path": str(run_path),
        "compare_targets": compare_targets,
    }
    with EVAL_INDEX_FILE.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(index_record, ensure_ascii=False) + "\n")
    return index_record


def _configure_stdio() -> None:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="ignore")
            except Exception:
                continue


def _safe_input(prompt: str) -> str:
    try:
        return input(prompt)
    except UnicodeDecodeError:
        data = sys.stdin.buffer.readline()
        return data.decode("utf-8", errors="ignore").strip()


def _list_test_result_files() -> list[Path]:
    if not TEST_RESULTS_DIR.exists():
        raise FileNotFoundError(f"找不到目录: {TEST_RESULTS_DIR}")
    return sorted(TEST_RESULTS_DIR.glob("*.txt"))


def _parse_conversation_blocks(text: str) -> list[dict]:
    blocks = re.split(r"\n=+\n", text.strip())
    cases: list[dict] = []
    for block in blocks:
        block = block.strip()
        if not block:
            continue
        match = re.search(r"^file:\s*(\S+)", block, re.MULTILINE)
        file_name = match.group(1) if match else f"case_{len(cases) + 1}"
        id_match = re.search(r"conversation_(\d+)", file_name)
        case_id = id_match.group(1) if id_match else f"{len(cases) + 1:03d}"
        cases.append(
            {
                "case_id": case_id,
                "case_id_norm": _normalize_case_id(case_id),
                "file_name": file_name,
                "content": block,
            }
        )
    return cases


def _get_conversation_blocks_in_range(
    cases: list[dict], start: int, count: int
) -> tuple[str, dict[str, dict]]:
    """
    从 cases 列表中提取指定范围的对话块，用于组装 Prompt。

    Args:
        cases: 解析后的所有对话列表
        start: 起始索引（0-based）
        count: 需要提取的数量

    Returns:
        tuple: (组装后的文本, 该批次的 case_map)
    """
    end = min(start + count, len(cases))
    batch = cases[start:end]

    blocks = [case["content"] for case in batch]
    text = "\n\n==============================\n\n".join(blocks)

    case_map = {case["case_id_norm"]: case for case in batch}

    return text, case_map


def _parse_output_with_llm(
    output_text: str, model: ChatOpenAI
) -> tuple[dict, dict, list[dict]]:
    prompt = f"""请从下面的评估结果中抽取结构化信息，用于复核与留痕。
仅做信息转述与格式转换，不做任何内容上的修改或推断。
只输出 JSON，格式如下：
{{
  "overall_summary": "整体结论(简短)",
  "metrics": {{"total_cases": 0, "hit_cases": 0, "hit_rate": 0.0}},
  "issues": [
    {{
      "tag": "违规类型",
      "conversation": ["001","002"],
      "count": 2,
      "severity": "高/中/低",
      "reasoning": "抽取该问题的简要原因"
    }}
  ],
  "notes": "额外观察(可空)"
}}

若字段无法判断请置为 null 或空数组，不要臆造。

评估结果：
{output_text}
"""
    structured_llm = model.with_structured_output(_IssueExtraction, method="json_mode")
    try:
        response = cast(_IssueExtraction, structured_llm.invoke(prompt))
    except Exception:
        return {}, {}, []
    data: dict[str, Any] = response.model_dump(mode="json")
    issues = response.issues or []
    target_map: dict[str, set[str]] = {}
    for item in issues:
        tag = str(item.tag).strip()
        conversations = item.conversation or []
        if isinstance(conversations, str):
            conversations = re.findall(r"\d+", conversations)
        for case_id in conversations:
            case_key = _normalize_case_id(str(case_id))
            target_map.setdefault(case_key, set()).add(tag)
    review_targets = [
        {"conversation_id": case_id, "tags": sorted(tags)}
        for case_id, tags in target_map.items()
    ]
    return data, target_map, review_targets


def _build_review_prompt(
    prompt_template: str,
    conversation_text: str,
    conversation_id: str,
    predicted_tags: list[str],
) -> str:
    predicted = ", ".join(predicted_tags) if predicted_tags else "无"
    filled_prompt = prompt_template.format(test_result=conversation_text)
    return f"""你是复核模型, 需要根据评估规则确认单个订单是否违规。
注意：忽略原评估prompt里的输出格式要求，必须按本提示的JSON格式输出。

评估规则（原评估prompt）：
{filled_prompt}

大模型对该订单的评估结论：
{predicted}

请给出复核结果，字段含义：
- conclusion: 简要结论
- review_pass: 认为 大模型的结论应被保留则为 true, 否则为 false

仅输出 JSON: 
{{"conversation_id":"{conversation_id}","review_pass":true,"conclusion":"..."}}
"""


def _review_one(
    model: ChatOpenAI,
    prompt_template: str,
    case: dict,
    predicted_tags: list[str],
) -> dict:
    prompt = _build_review_prompt(
        prompt_template=prompt_template,
        conversation_text=case["content"],
        conversation_id=case["case_id"],
        predicted_tags=predicted_tags,
    )
    schema = _build_review_schema(case["case_id"])
    structured_llm = model.with_structured_output(schema, method="json_mode")
    try:
        response = cast(BaseModel, structured_llm.invoke(prompt))
    except Exception:
        return {
            "conversation_id": case["case_id"],
            "review_pass": None,
            "conclusion": "review输出解析失败",
        }
    return response.model_dump(mode="json")


def _build_arbitrate_prompt(
    prompt_template: str,
    disputed_orders: list[dict],
) -> str:
    """
    构建仲裁节点的 Prompt。

    Args:
        prompt_template: 评估规则模板
        disputed_orders: 争议订单列表

    Returns:
        完整的仲裁 Prompt
    """
    filled_prompt = prompt_template.format(test_result="")

    orders_content = []
    for i, order in enumerate(disputed_orders, 1):
        content = f"""
=== 争议订单 {i} ===
订单ID: {order['conversation_id']}

【对话内容】
{order['content']}

【初评结论】
{order['judge_conclusion']}

【复核结论】
{order['review_conclusion']}
"""
        orders_content.append(content)

    orders_text = "\n".join(orders_content)

    return f"""你是资深质检仲裁专家。初评模型和复核模型对以下订单的判定存在分歧，需要你进行最终仲裁。

{filled_prompt}

【仲裁任务】
请根据评估规则，仔细分析每个争议订单的对话内容，对比初评和复核的结论，给出最终仲裁结果。

【争议订单列表】
{orders_text}

【仲裁输出要求】
对于每个争议订单，请输出仲裁结果，JSON 格式如下：
{{{{
    "conversation_id": "订单ID",
    "arbitration_verdict": "维持初评/推翻初评",
    "arbitration_reason": "详细理由，至少100字",
    "final_verdict": "违规/不违规",
    "final_tags": ["最终确认的违规标签"]
}}}}

【仲裁原则】
1. 仔细阅读对话内容，不预设立场
2. 对比初评和复核的结论，分析分歧原因
3. 以评估规则为唯一标准
4. 给出详细、客观的仲裁理由
5. 如果推翻初评或复核，需要清晰说明原因

仅输出 JSON 数组格式（包含所有争议订单的仲裁结果），不要输出其他内容：
[{{"conversation_id": "001", "arbitration_verdict": "维持初评", ...}}, ...]
"""


def _run_reviews(
    model: ChatOpenAI,
    prompt_key: str,
    targets: list[dict],
    case_map: dict,
    max_workers: int = DEFAULT_CONCURRENCY,
) -> list[dict]:
    prompt_template = PROMPT_REGISTRY[prompt_key]
    results = []
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_map = {}
        for target in targets:
            case = case_map.get(_normalize_case_id(target["conversation_id"]))
            if not case:
                results.append(
                    {
                        "conversation_id": target["conversation_id"],
                        "review_pass": None,
                        "conclusion": "未找到对应订单片段",
                    }
                )
                continue
            future = executor.submit(
                _review_one,
                model,
                prompt_template,
                case,
                target.get("tags", []),
            )
            future_map[future] = case["case_id"]
        for future in as_completed(future_map):
            results.append(future.result())
    return results


def _merge_results(
    prompt_key: str,
    target_map: dict,
    review_results: list[dict],
    case_map: dict,
) -> dict:
    review_decision = {}
    for item in review_results:
        case_id = _normalize_case_id(str(item.get("conversation_id", "")))
        review_decision[case_id] = item.get("review_pass")
    confirmed_map: dict[str, set] = {}
    for case_id, tags in target_map.items():
        decision = review_decision.get(case_id)
        if decision is False:
            continue
        case = case_map.get(case_id)
        case_id_raw = case["case_id"] if case else case_id
        for tag in tags:
            confirmed_map.setdefault(tag, set()).add(case_id_raw)
    if prompt_key == "require_dob":
        process_issues = []
        for tag, ids in confirmed_map.items():
            process_issues.append(
                {
                    "tag": tag,
                    "count": len(ids),
                    "conversation": ",".join(sorted(ids)),
                }
            )
        if not process_issues:
            process_issues = []
        return {"process_issues": process_issues}
    issues = []
    for tag, ids in confirmed_map.items():
        issues.append(
            {
                "tag": tag,
                "count": len(ids),
                "conversation": ",".join(sorted(ids)),
            }
        )
    return {"issues": issues}


def _get_disputed_orders(
    review_results: list[dict],
    target_map: dict,
    case_map: dict,
) -> list[dict]:
    """
    筛选出 judge 和 review 结论不一致的订单。

    Args:
        review_results: 复核结果列表
        target_map: 初评标记的违规订单映射
        case_map: 订单内容映射

    Returns:
        争议订单列表，每个包含订单ID、初评结论、复核结论、订单内容
    """
    disputed = []
    for item in review_results:
        if item.get("review_pass") is False:
            case_id = _normalize_case_id(str(item.get("conversation_id", "")))
            # 获取初评标记的违规标签
            judge_tags = target_map.get(case_id, set())
            # 获取复核结论
            review_conclusion = item.get("conclusion", "")
            # 获取订单内容
            case = case_map.get(case_id)
            content = case.get("content", "") if case else ""

            disputed.append({
                "conversation_id": case_id,
                "judge_tags": list(judge_tags),
                "judge_conclusion": f"初评判定违规，标签: {', '.join(judge_tags)}" if judge_tags else "初评判定违规",
                "review_conclusion": review_conclusion,
                "content": content,
            })
    return disputed


def evaluate_order_with_rules(
    case: dict,
    rules: list[str],
    model: ChatOpenAI
) -> dict:
    """
    评估单个订单的所有规则

    Args:
        case: 订单内容 {"case_id": "001", "content": "..."}
        rules: 规则列表 ["require_dob", "rush_order"]
        model: 模型实例

    Returns:
        {
            "case_id": "001",
            "results": {
                "require_dob": {"output": "..."},
                "rush_order": {"output": "..."}
            }
        }
    """
    results = {}
    for rule in rules:
        prompt = PROMPT_REGISTRY[rule].format(test_result=case["content"])
        if rule == "require_dob":
            # require_dob 规则使用结构化输出
            structured_llm = model.with_structured_output(
                require_dob.resp, method="json_mode"
            )
            response = cast(BaseModel, structured_llm.invoke(prompt))
            output = response.model_dump(mode="json")
        else:
            response = model.invoke(prompt)
            output = response.content if hasattr(response, 'content') else str(response)
        results[rule] = {"output": output}
    return {"case_id": case["case_id"], "results": results}


def evaluate_all_orders_with_all_rules(
    cases: list[dict],
    rules: list[str],
    model: ChatOpenAI,
    max_workers: int = DEFAULT_CONCURRENCY
) -> dict:
    """
    评估所有订单的所有规则（支持并行）

    Args:
        cases: 订单列表
        rules: 规则列表
        model: 模型实例
        max_workers: 并发数

    Returns:
        {
            "001": {"require_dob": {...}, "rush_order": {...}},
            "002": {...}
        }
    """
    def eval_single_case(c: dict) -> dict:
        return evaluate_order_with_rules(c, rules, model)

    order_results = {}
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [executor.submit(eval_single_case, case) for case in cases]
        for future in as_completed(futures):
            result = future.result()
            order_results[result["case_id"]] = result["results"]

    return order_results


def _build_case_map(cases: list[dict]) -> dict:
    return {case["case_id_norm"]: case for case in cases}


def _build_choice_enum(name: str, values: list[str]) -> type[Enum]:
    mapping = {f"VALUE_{idx}": value for idx, value in enumerate(values)}
    return cast(type[Enum], Enum(name, mapping))


def _build_intent_schema(files: list[str], prompt_keys: list[str]) -> type[BaseModel]:
    file_enum = _build_choice_enum("FileChoice", files)
    prompt_enum = _build_choice_enum("PromptChoice", prompt_keys)
    return create_model(
        "IntentSchema",
        file=(file_enum, ...),
        prompt_key=(prompt_enum, ...),
    )


def _build_review_schema(conversation_id: str) -> type[BaseModel]:
    id_enum = _build_choice_enum("ConversationId", [conversation_id])
    return create_model(
        "ReviewResult",
        conversation_id=(id_enum, ...),
        review_pass=(bool, ...),
        conclusion=(str, ...),
    )


def _resolve_intent(
    query: str, files: list[str], prompt_keys: list[str], model: ChatOpenAI
) -> dict:
    file_list = "\n".join(f"- {name}" for name in files)
    prompt_list = "\n".join(f"- {key}" for key in prompt_keys)
    prompt = f"""你是评估任务分发助手。
请根据用户需求在给定列表中选择一个文件和一个评估项。
只输出 JSON，格式如下：
{{"file":"文件名","prompt_key":"评估项key"}}

可选文件：
{file_list}

可选评估项：
{prompt_list}

用户需求：
{query}
"""
    schema = _build_intent_schema(files, prompt_keys)
    structured_llm = model.with_structured_output(schema, method="json_mode")
    response = cast(BaseModel, structured_llm.invoke(prompt))
    data: dict[str, Any] = response.model_dump(mode="json")
    file_name = data["file"]
    prompt_key = data["prompt_key"]
    return {"selected_file": file_name, "prompt_key": prompt_key}


def _extend_resolve_intent(
    query: str, selected_file: str, all_rules: list[str], model: ChatOpenAI, cases: list[dict]
) -> dict:
    """
    扩展意图解析：确定规则范围和订单范围

    Args:
        query: 用户查询
        selected_file: 选中的文件
        all_rules: 所有可用规则
        model: 模型实例
        cases: 文件中解析出的订单列表

    Returns:
        {
            "evaluation_mode": "single" 或 "multi",
            "rule_scope": 选中的规则列表,
            "order_scope": 选中的订单列表（为空表示全部）
        }
    """
    rules_list = "\n".join(f"- {r}" for r in all_rules)

    # 提取订单 ID 列表用于展示
    case_ids = [c["case_id"] for c in cases]
    case_id_list = ", ".join(case_ids[:20])  # 只显示前 20 个
    if len(case_ids) > 20:
        case_id_list += f"... (共 {len(case_ids)} 个订单)"

    prompt = f"""请分析用户需求，确定评估范围。

用户需求：
{query}

可选规则：
{rules_list}

文件中包含的订单 ID：{case_id_list}

请分析并输出 JSON：
{{
    "rule_scope": ["require_dob", "rush_order"],  // 选中的规则列表
    "order_scope": ["005"],  // 选中的订单 ID 列表，如为空数组则表示评估全部订单
    "evaluation_mode": "multi"  // 单规则用 "single"，多规则用 "multi"
}}

分析规则：
- 如果用户明确提到多个规则（如"require_dob 和 rush_order"），rule_scope 应包含多个规则
- 如果用户只提到一个规则，rule_scope 只包含该规则
- 如果用户说"所有规则"、"全部规则"，则包含全部规则
- order_scope 根据用户指定的订单 ID 确定
- 用户可能使用 "conversation1"、"conversation2" 等方式指代订单，这类表达应映射到对应的三位数字 ID（如 "conversation1" -> "001"，"conversation10" -> "010"）
- 如果用户指定的订单 ID 不在列表中，order_scope 应为空数组（评估全部订单）

只输出 JSON，不要其他内容：
"""

    schema = _build_extended_intent_schema(all_rules, case_ids)
    structured_llm = model.with_structured_output(schema, method="json_mode")
    try:
        response = cast(BaseModel, structured_llm.invoke(prompt))
        data: dict[str, Any] = response.model_dump(mode="json")

        rule_scope = data.get("rule_scope", all_rules[:1])
        order_scope = data.get("order_scope", [])
        evaluation_mode = data.get("evaluation_mode", "single")

        # 如果只选了一个规则，自动设为 single 模式
        if len(rule_scope) == 1:
            evaluation_mode = "single"

        return {
            "rule_scope": rule_scope,
            "order_scope": order_scope,
            "evaluation_mode": evaluation_mode,
        }
    except Exception:
        # 出错时使用默认（全部规则，全部订单）
        return {
            "rule_scope": all_rules,
            "order_scope": [],
            "evaluation_mode": "multi",
        }


def _build_extended_intent_schema(rules: list[str], case_ids: list[str]) -> type[BaseModel]:
    """构建扩展意图解析的 Pydantic Schema"""
    rule_enum = _build_choice_enum("RuleChoice", rules)
    case_enum = _build_choice_enum("CaseChoice", case_ids) if case_ids else None
    mode_enum = _build_choice_enum("ModeChoice", ["single", "multi"])

    if case_enum:
        return create_model(
            "ExtendedIntentSchema",
            rule_scope=(list[rule_enum], ...),
            order_scope=(list[case_enum], []),
            evaluation_mode=(mode_enum, "multi"),
        )
    else:
        return create_model(
            "ExtendedIntentSchema",
            rule_scope=(list[rule_enum], ...),
            order_scope=(list[str], []),
            evaluation_mode=(mode_enum, "multi"),
        )


def build_graph(judge_model: ChatOpenAI, review_model: ChatOpenAI, arbitrate_model: ChatOpenAI):
    def resolve_intent_node(state: AgentState) -> AgentState:
        files = _list_test_result_files()
        file_map = {f.name: str(f) for f in files}
        prompt_keys = list(PROMPT_REGISTRY.keys())
        resolved = _resolve_intent(
            state["query"], list(file_map.keys()), prompt_keys, judge_model
        )

        # 读取文件并解析结构
        file_path = file_map.get(resolved.get("selected_file", ""))
        if file_path and Path(file_path).exists():
            test_result_text = Path(file_path).read_text(encoding="utf-8")
            all_cases = _parse_conversation_blocks(test_result_text)
        else:
            all_cases = []

        # 扩展意图解析：确定规则范围和订单范围
        extended = _extend_resolve_intent(
            state["query"],
            resolved.get("selected_file", ""),
            prompt_keys,
            judge_model,
            all_cases
        )

        # 根据订单范围筛选 cases
        order_scope = extended.get("order_scope", [])
        if order_scope:
            # 筛选指定订单
            selected_cases = [c for c in all_cases if c["case_id"] in order_scope or c["case_id_norm"] in order_scope]
            # 如果没找到，尝试用归一化 ID 匹配
            if not selected_cases:
                norm_to_orig = {c["case_id_norm"]: c for c in all_cases}
                selected_cases = [norm_to_orig[oid] for oid in order_scope if oid in norm_to_orig]
        else:
            selected_cases = all_cases

        case_map = _build_case_map(selected_cases)

        result = {
            "files": list(file_map.keys()),
            "file_map": file_map,
            "selected_file": resolved.get("selected_file"),
            "prompt_key": resolved.get("prompt_key"),
            "cases": selected_cases,
            "case_map": case_map,
        }
        # 直接在 resolve_intent_node 中设置 mode_switch，避免 StateGraph 部分更新问题
        result.update(extended)
        result["mode_switch"] = "multi" if extended.get("evaluation_mode") == "multi" else "single"

        return result

    def judge_node(state: AgentState) -> AgentState:
        file_path = state["file_map"][state["selected_file"]]
        test_result_text = Path(file_path).read_text(encoding="utf-8")
        all_cases = _parse_conversation_blocks(test_result_text)

        prompt_template = PROMPT_REGISTRY[state["prompt_key"]]
        batch_size = MAX_CONVERSATIONS

        total_batches = (len(all_cases) + batch_size - 1) // batch_size
        batches_data = []
        for batch_idx in range(total_batches):
            batch_text, batch_case_map = _get_conversation_blocks_in_range(
                all_cases, batch_idx * batch_size, batch_size
            )
            batches_data.append({
                "batch_index": batch_idx,
                "start": batch_idx * batch_size + 1,
                "end": min((batch_idx + 1) * batch_size, len(all_cases)),
                "text": batch_text,
                "case_map": batch_case_map,
            })

        def process_single_batch(batch_data: dict) -> dict:
            prompt = prompt_template.format(test_result=batch_data["text"])
            if state["prompt_key"] == "require_dob":
                structured_llm = judge_model.with_structured_output(
                    require_dob.resp, method="json_mode"
                )
                response = cast(BaseModel, structured_llm.invoke(prompt))
                output = response.model_dump(mode="json")
            else:
                response = judge_model.invoke(prompt)
                output = response.content if hasattr(response, "content") else str(response)
            return {
                "batch_index": batch_data["batch_index"],
                "batch_range": f"{batch_data['start']}-{batch_data['end']}",
                "output": output,
                "case_map": batch_data["case_map"],
            }

        with ThreadPoolExecutor(max_workers=DEFAULT_CONCURRENCY) as executor:
            batch_results = list(executor.map(process_single_batch, batches_data))

        # 合并 case_map
        merged_case_map: dict[str, dict] = {}
        for result in batch_results:
            merged_case_map.update(result["case_map"])

        # 合并 judge_output
        if state["prompt_key"] == "require_dob":
            # 合并 process_issues
            all_issues = []
            for result in batch_results:
                issues = result["output"].get("process_issues", [])
                all_issues.extend(issues)
            merged_judge_output = {"process_issues": all_issues}
        else:
            # 合并 Markdown 报告
            output_parts = [
                f"# 批次 {r['batch_index'] + 1} (订单 {r['batch_range']})\n\n{r['output']}"
                for r in batch_results
            ]
            merged_judge_output = "\n\n".join(output_parts)

        return {
            "test_result_text": test_result_text,
            "cases": all_cases,
            "case_map": merged_case_map,
            "judge_output": merged_judge_output,
        }

    def parse_summary_node(state: AgentState) -> AgentState:
        output_text = _stringify_output(state["judge_output"])
        summary, target_map, review_targets = _parse_output_with_llm(
            output_text, judge_model
        )
        return {
            "parsed_summary": summary,
            "target_map": target_map,
            "review_targets": review_targets,
        }

    def review_node(state: AgentState) -> AgentState:
        review_targets = state.get("review_targets", [])
        review_results = []
        if review_targets:
            review_results = _run_reviews(
                review_model,
                state["prompt_key"],
                review_targets,
                state["case_map"],
            )
        final_conclusion = _merge_results(
            state["prompt_key"],
            state.get("target_map", {}),
            review_results,
            state["case_map"],
        )
        return {"review_results": review_results, "final_conclusion": final_conclusion}

    def arbitrate_node(state: AgentState) -> AgentState:
        review_results = state.get("review_results", [])
        target_map = state.get("target_map", {})
        case_map = state.get("case_map", {})
        prompt_key = state["prompt_key"]
        prompt_template = PROMPT_REGISTRY[prompt_key]

        disputed_orders = _get_disputed_orders(review_results, target_map, case_map)

        if not disputed_orders:
            return {
                "arbitration_results": [],
                "final_confirmed_issues": state.get("final_conclusion", {}),
            }

        arbitrate_prompt = _build_arbitrate_prompt(prompt_template, disputed_orders)

        response = arbitrate_model.invoke(arbitrate_prompt)
        content = response.content if hasattr(response, "content") else str(response)

        try:
            json_match = re.search(r'\[.*\]', content, re.DOTALL)
            if json_match:
                arbitration_results = json.loads(json_match.group())
            else:
                arbitration_results = []
        except Exception:
            arbitration_results = []

        final_confirmed = _merge_arbitration_results(
            prompt_key, state.get("final_conclusion", {}), arbitration_results
        )

        return {
            "arbitration_results": arbitration_results,
            "final_confirmed_issues": final_confirmed,
        }

    # ==================== 多规则节点 ====================

    def judge_multi_node(state: AgentState) -> AgentState:
        """多规则评估节点：对每个订单评估所有选中的规则"""
        cases = state["cases"]
        rules = state.get("rule_scope", list(PROMPT_REGISTRY.keys()))

        # 并发评估每个订单的所有规则
        order_results = evaluate_all_orders_with_all_rules(cases, rules, judge_model)

        return {
            "order_results": order_results,
            "case_map": state["case_map"],
            "evaluated_rules": rules,
        }

    def parse_summary_multi_node(state: AgentState) -> AgentState:
        """多规则解析节点：解析每个规则的输出"""
        order_results = state["order_results"]
        # 使用 rule_scope 而不是 evaluated_rules，因为后者可能在 StateGraph 更新时丢失
        rules = state.get("rule_scope", state.get("evaluated_rules", []))

        parsed_results = {}
        target_maps = {}

        for rule in rules:
            if rule == "require_dob":
                # require_dob 规则直接解析结构化 JSON 输出
                target_map: dict[str, set[str]] = {}
                for case_id, results in order_results.items():
                    if rule in results:
                        output = results[rule]["output"]
                        if isinstance(output, dict):
                            issues = output.get("process_issues", [])
                            for item in issues:
                                tag = str(item.get("tag", "")).strip()
                                conversation = item.get("conversation", "")
                                if isinstance(conversation, str):
                                    # 提取数字作为订单 ID
                                    case_ids = re.findall(r"\d+", conversation)
                                elif isinstance(conversation, list):
                                    case_ids = [str(c) for c in conversation]
                                else:
                                    case_ids = []
                                for cid in case_ids:
                                    case_key = _normalize_case_id(cid)
                                    target_map.setdefault(case_key, set()).add(tag)
                summary = {
                    "overall_summary": f"共评估 {len(order_results)} 个订单，发现 {len(target_map)} 个违规订单",
                    "metrics": {"total_cases": len(order_results), "hit_cases": len(target_map)},
                    "issues": [],
                }
                parsed_results[rule] = summary
                target_maps[rule] = target_map
            elif rule == "rush_order":
                # rush_order 规则从 Markdown 格式输出中提取违规信息
                target_map: dict[str, set[str]] = {}
                for case_id, results in order_results.items():
                    if rule in results:
                        output = results[rule]["output"]
                        if isinstance(output, str):
                            # 从 Markdown 格式中提取违规类型和订单 ID
                            # 违规类型包括：语境割裂、视角红线、高频逼单
                            issues = []
                            # 提取语境割裂
                            context_match = re.search(r"语境割裂.*?涉及 Case ID.*?\[([^\]]+)\]", output, re.DOTALL)
                            if context_match:
                                case_ids = re.findall(r"\d+", context_match.group(1))
                                for cid in case_ids:
                                    case_key = _normalize_case_id(cid)
                                    target_map.setdefault(case_key, set()).add("语境割裂")
                            # 提取视角红线
                            perspective_match = re.search(r"视角红线.*?涉及 Case ID.*?\[([^\]]+)\]", output, re.DOTALL)
                            if perspective_match:
                                case_ids = re.findall(r"\d+", perspective_match.group(1))
                                for cid in case_ids:
                                    case_key = _normalize_case_id(cid)
                                    target_map.setdefault(case_key, set()).add("视角红线")
                            # 提取高频逼单
                            frequency_match = re.search(r"高频逼单.*?涉及 Case ID.*?\[([^\]]+)\]", output, re.DOTALL)
                            if frequency_match:
                                case_ids = re.findall(r"\d+", frequency_match.group(1))
                                for cid in case_ids:
                                    case_key = _normalize_case_id(cid)
                                    target_map.setdefault(case_key, set()).add("高频逼单")
                summary = {
                    "overall_summary": f"共评估 {len(order_results)} 个订单，发现 {len(target_map)} 个违规订单",
                    "metrics": {"total_cases": len(order_results), "hit_cases": len(target_map)},
                    "issues": [],
                }
                parsed_results[rule] = summary
                target_maps[rule] = target_map
            else:
                # 其他规则使用 LLM 解析
                outputs = []
                for case_id, results in order_results.items():
                    if rule in results:
                        outputs.append(f"订单 {case_id}:\n{results[rule]['output']}")

                combined = "\n\n".join(outputs)
                summary, target_map, review_targets = _parse_output_with_llm(combined, judge_model)

                parsed_results[rule] = summary
                target_maps[rule] = target_map

        return {
            "parsed_results": parsed_results,
            "target_maps": target_maps,
        }

    def review_multi_node(state: AgentState) -> AgentState:
        """多规则复核节点：并发复核每个规则的违规订单"""
        target_maps = state.get("target_maps", {})
        case_map = state["case_map"]
        rules = state.get("rule_scope", state.get("evaluated_rules", []))

        all_review_results = []

        for rule in rules:
            target_map = target_maps.get(rule, {})
            # 转换格式
            targets = [
                {"conversation_id": k, "tags": list(v)}
                for k, v in target_map.items()
            ]

            if targets:
                results = _run_reviews(review_model, rule, targets, case_map)
                for r in results:
                    r["rule"] = rule
                all_review_results.extend(results)

        return {"review_results": all_review_results}

    def arbitrate_multi_node(state: AgentState) -> AgentState:
        """多规则仲裁节点：对每个规则的不一致订单进行仲裁"""
        target_maps = state.get("target_maps", {})
        case_map = state["case_map"]
        review_results = state["review_results"]
        rules = state.get("rule_scope", state.get("evaluated_rules", []))

        all_arbitration_results = []

        for rule in rules:
            rule_review_results = [r for r in review_results if r.get("rule") == rule]
            target_map = target_maps.get(rule, {})

            disputed_orders = _get_disputed_orders(rule_review_results, target_map, case_map)

            if disputed_orders:
                prompt_template = PROMPT_REGISTRY[rule]
                arbitrate_prompt = _build_arbitrate_prompt(prompt_template, disputed_orders)

                response = arbitrate_model.invoke(arbitrate_prompt)
                content = response.content if hasattr(response, 'content') else str(response)

                # 解析 JSON
                json_match = re.search(r'\[.*\]', content, re.DOTALL)
                if json_match:
                    results = json.loads(json_match.group())
                    for r in results:
                        r["rule"] = rule
                    all_arbitration_results.extend(results)

        return {"arbitration_results": all_arbitration_results}

    # ==================== 路由节点 ====================

    def route_node(state: AgentState) -> AgentState:
        """路由节点：根据模式选择单规则或多规则工作流"""
        mode = state.get("evaluation_mode", "single")

        result = {
            "mode_switch": "multi" if mode == "multi" else "single",
        }

        if mode == "multi":
            # 多规则模式
            result["rule_scope"] = state.get("rule_scope", [])
            result["order_scope"] = state.get("order_scope", [])

        return result

    # ==================== 工作流定义 ====================

    workflow = StateGraph(AgentState)

    # 单规则工作流
    workflow.add_node("resolve_intent", resolve_intent_node)
    workflow.add_node("route", route_node)
    workflow.add_node("judge", judge_node)
    workflow.add_node("parse_summary", parse_summary_node)
    workflow.add_node("review", review_node)
    workflow.add_node("arbitrate", arbitrate_node)

    # 多规则工作流
    workflow.add_node("judge_multi", judge_multi_node)
    workflow.add_node("parse_summary_multi", parse_summary_multi_node)
    workflow.add_node("review_multi", review_multi_node)
    workflow.add_node("arbitrate_multi", arbitrate_multi_node)

    # 边连接
    workflow.set_entry_point("resolve_intent")
    workflow.add_edge("resolve_intent", "route")

    # 路由判断
    def should_use_multi(state: AgentState) -> str:
        return "go_multi" if state.get("mode_switch") == "multi" else "go_single"

    workflow.add_conditional_edges(
        "route",
        should_use_multi,
        {
            "go_single": "judge",
            "go_multi": "judge_multi",
        }
    )

    # 单规则流程
    workflow.add_edge("judge", "parse_summary")
    workflow.add_edge("parse_summary", "review")
    workflow.add_edge("review", "arbitrate")

    # 多规则流程
    workflow.add_edge("judge_multi", "parse_summary_multi")
    workflow.add_edge("parse_summary_multi", "review_multi")
    workflow.add_edge("review_multi", "arbitrate_multi")

    # 统一结束
    workflow.add_edge("arbitrate", END)
    workflow.add_edge("arbitrate_multi", END)

    return workflow.compile()


def _merge_arbitration_results(
    prompt_key: str,
    final_conclusion: dict,
    arbitration_results: list[dict],
) -> dict:
    """
    合并仲裁结果，更新最终确认的问题列表。

    Args:
        prompt_key: 评估规则类型
        final_conclusion: 复核后的最终结论
        arbitration_results: 仲裁结果列表

    Returns:
        更新后的最终结论
    """
    if not arbitration_results:
        return final_conclusion

    # 统计仲裁确认的违规
    confirmed_by_arbitrate: dict[str, set] = {}

    for item in arbitration_results:
        conversation_id = _normalize_case_id(str(item.get("conversation_id", "")))
        verdict = item.get("final_verdict", "")
        tags = item.get("final_tags", [])

        if verdict == "违规" and tags:
            for tag in tags:
                confirmed_by_arbitrate.setdefault(tag, set()).add(conversation_id)

    # 合并到原有问题列表
    if prompt_key == "require_dob":
        original_issues = final_conclusion.get("process_issues", [])
        # 添加仲裁确认的问题
        for tag, ids in confirmed_by_arbitrate.items():
            existing = next((i for i in original_issues if i.get("tag") == tag), None)
            if existing:
                # 合并订单ID
                existing_ids = set(existing.get("conversation", "").split(","))
                existing_ids.update(ids)
                existing["conversation"] = ",".join(sorted(existing_ids, key=lambda x: int(x) if x.isdigit() else x))
                existing["count"] = len(existing_ids)
            else:
                original_issues.append({
                    "tag": tag,
                    "count": len(ids),
                    "conversation": ",".join(sorted(ids, key=lambda x: int(x) if x.isdigit() else x)),
                })
        return {"process_issues": original_issues}
    else:
        original_issues = final_conclusion.get("issues", [])
        for tag, ids in confirmed_by_arbitrate.items():
            existing = next((i for i in original_issues if i.get("tag") == tag), None)
            if existing:
                existing_ids = set(existing.get("conversation", "").split(","))
                existing_ids.update(ids)
                existing["conversation"] = ",".join(sorted(existing_ids, key=lambda x: int(x) if x.isdigit() else x))
                existing["count"] = len(existing_ids)
            else:
                original_issues.append({
                    "tag": tag,
                    "count": len(ids),
                    "conversation": ",".join(sorted(ids, key=lambda x: int(x) if x.isdigit() else x)),
                })
        return {"issues": original_issues}


def main() -> None:
    _configure_stdio()
    _load_env()
    query, compare_targets = _parse_cli_args(sys.argv[1:])
    if not query:
        query = _safe_input("请输入你的评估需求: ").strip()
    if not query:
        raise ValueError("评估需求不能为空")

    judge_model, review_model, arbitrate_model = _get_model()
    app = build_graph(judge_model, review_model, arbitrate_model)
    result = app.invoke({"query": query})

    # 判断评估模式
    evaluation_mode = result.get("evaluation_mode", "single")

    if evaluation_mode == "multi":
        # 多规则模式报告
        report = {
            "evaluation_mode": "multi",
            "selected_file": result.get("selected_file"),
            "rule_scope": result.get("rule_scope", []),
            "order_scope": result.get("order_scope", []),
            "evaluated_cases": [c["case_id"] for c in result.get("cases", [])],
            "order_results": result.get("order_results", {}),
            "parsed_results": result.get("parsed_results", {}),
            "target_maps": result.get("target_maps", {}),
            "review_results": result.get("review_results", []),
            "arbitration_results": result.get("arbitration_results", []),
        }
    else:
        # 单规则模式报告
        report = {
            "evaluation_mode": "single",
            "selected_file": result.get("selected_file"),
            "prompt_key": result.get("prompt_key"),
            "overall_evaluation": result.get("judge_output"),
            "parsed_summary": result.get("parsed_summary"),
            "review_targets": result.get("review_targets", []),
            "review_results": result.get("review_results", []),
            "final_conclusion": result.get("final_conclusion"),
            "arbitration_results": result.get("arbitration_results", []),
            "final_confirmed_issues": result.get("final_confirmed_issues", {}),
        }

    index_record = _write_run_log(report, query, compare_targets)
    report["index_record"] = index_record
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
模型评估脚本：评估微调后 Qwen 模型的识别精度、响应时长、显存占用

用法:
  python scripts/evaluate_model.py --model qwen_merged
  python scripts/evaluate_model.py --model t5
"""
import json
import os
import sys
import argparse
import time
import re
from pathlib import Path
from datetime import datetime

import subprocess

import torch

PROJECT_ROOT = Path(__file__).parent.parent
DATA_DIR = PROJECT_ROOT / "data" / "dataset"
TEST_RAW = DATA_DIR / "test_set_raw.jsonl"
TEST_LABEL = DATA_DIR / "test_set.jsonl"


# ─────────────────────────────────────────────
# 推理后端
# ─────────────────────────────────────────────

def load_qwen_lora(ckpt_dir, batch_size):
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from peft import PeftModel, PeftConfig
    prompt_file = PROJECT_ROOT / "tests" / "prompt_qwen.txt"

    config = PeftConfig.from_pretrained(ckpt_dir)
    base_model_path = config.base_model_name_or_path
    print(f"base model: {base_model_path}")
    print(f"LoRA adapter: {ckpt_dir}")

    tokenizer = AutoTokenizer.from_pretrained(base_model_path)
    tokenizer.padding_side = "left"
    base_model = AutoModelForCausalLM.from_pretrained(
        base_model_path, torch_dtype=torch.bfloat16, device_map="auto", low_cpu_mem_usage=True
    )
    model = PeftModel.from_pretrained(base_model, ckpt_dir)
    model.eval()
    prompt_template = prompt_file.read_text(encoding="utf-8")

    def infer(items):
        texts = []
        for item in items:
            msc_str = json.dumps(item.get("msc_dict", []), ensure_ascii=False, indent=2)
            full_prompt = f"{prompt_template}\n\n对话数据:\n{msc_str}"
            messages = [{"role": "user", "content": full_prompt}]
            texts.append(tokenizer.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=True, enable_thinking=False
            ))
        with torch.no_grad():
            inputs = tokenizer(texts, return_tensors="pt", padding=True, truncation=True, max_length=4096).to(model.device)
            input_len = inputs.input_ids.shape[1]
            out = model.generate(**inputs, max_new_tokens=256, do_sample=False)
            responses = tokenizer.batch_decode(out[:, input_len:], skip_special_tokens=True)
            del inputs, out
            torch.cuda.empty_cache()
        return responses

    return model, infer, batch_size


def load_qwen_merged(batch_size):
    from transformers import AutoModelForCausalLM, AutoTokenizer
    model_path = PROJECT_ROOT / "models" / "qwen3_user_profile_merged"
    prompt_file = PROJECT_ROOT / "tests" / "prompt_qwen.txt"

    tokenizer = AutoTokenizer.from_pretrained(str(model_path))
    tokenizer.padding_side = "left"
    model = AutoModelForCausalLM.from_pretrained(
        str(model_path), torch_dtype=torch.float16, device_map="auto", low_cpu_mem_usage=True
    )
    model.eval()
    prompt_template = prompt_file.read_text(encoding="utf-8")

    def infer(items):
        texts = []
        for item in items:
            msc_str = json.dumps(item.get("msc_dict", []), ensure_ascii=False, indent=2)
            full_prompt = f"{prompt_template}\n\n对话数据:\n{msc_str}"
            messages = [{"role": "user", "content": full_prompt}]
            texts.append(tokenizer.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=True, enable_thinking=False
            ))
        with torch.no_grad():
            inputs = tokenizer(texts, return_tensors="pt", padding=True, truncation=True, max_length=4096).to(model.device)
            input_len = inputs.input_ids.shape[1]
            out = model.generate(**inputs, max_new_tokens=256, do_sample=False)
            responses = tokenizer.batch_decode(out[:, input_len:], skip_special_tokens=True)
            del inputs, out
            torch.cuda.empty_cache()
        return responses

    return model, infer, batch_size


def load_qwen_full(ckpt_dir, batch_size):
    from transformers import AutoModelForCausalLM, AutoTokenizer
    SYSTEM = "你是一个信息提取助手，从对话中提取用户(user)的姓名、性别、生日、年龄。只输出JSON格式的数据。"

    ckpt_dir = os.path.abspath(ckpt_dir)
    tokenizer = AutoTokenizer.from_pretrained(ckpt_dir)
    tokenizer.padding_side = "left"
    model = AutoModelForCausalLM.from_pretrained(
        ckpt_dir, torch_dtype=torch.bfloat16, device_map="auto", low_cpu_mem_usage=True
    )
    model.eval()

    def infer(items):
        texts = []
        for item in items:
            lines = []
            for m in item.get("msc_dict", []):
                prefix = "user" if m["from_user"] else "advisor"
                lines.append(f"{prefix}:{m['text'].strip()}")
            conversation = "\n".join(lines)
            messages = [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": conversation},
            ]
            texts.append(tokenizer.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=True, enable_thinking=False
            ))
        with torch.no_grad():
            inputs = tokenizer(texts, return_tensors="pt", padding=True, truncation=True, max_length=4096).to(model.device)
            input_len = inputs.input_ids.shape[1]
            out = model.generate(**inputs, max_new_tokens=128, do_sample=False)
            responses = tokenizer.batch_decode(out[:, input_len:], skip_special_tokens=True)
            del inputs, out
            torch.cuda.empty_cache()
        return responses

    return model, infer, batch_size


def load_t5(model_path=None):
    sys.path.insert(0, str(PROJECT_ROOT))
    from src.t5_user_profile import T5UserProfile
    if model_path is None:
        model_path = PROJECT_ROOT / "models" / "ct2.t5s-struct-grad_30k"
    t5 = T5UserProfile(str(model_path), device="cuda:0")

    def infer(items):
        results = []
        for item in items:
            msgs = [{"from_user": m["from_user"], "msg": m["text"]} for m in item["msc_dict"]]
            first_ts = item["msc_dict"][0].get("ts_ms") if item["msc_dict"] else None
            user_profile, others_profile = t5.struct(msgs, reference_ts_ms=first_ts)
            profile = {
                "user": {
                    "name": user_profile.name,
                    "dob": user_profile.dob,
                    "age": user_profile.age,
                    "gender": user_profile.gender,
                },
                "others": [
                    {"name": o.name, "dob": o.dob, "age": o.age,
                     "gender": o.gender, "relation": o.relation}
                    for o in others_profile
                ]
            }
            results.append(json.dumps(profile, ensure_ascii=False))
        return results

    return t5.model, infer, 1  # t5 逐条推理


# ─────────────────────────────────────────────
# 解析 Qwen 输出 JSON
# ─────────────────────────────────────────────

def extract_dobs_from_text(text):
    """
    从文本中提取所有可能的DOB
    返回: [(raw_dob_string, has_month_name), ...]
    """
    dobs = []

    # 月份名称映射
    month_names = ['jan', 'feb', 'mar', 'apr', 'may', 'jun',
                   'jul', 'aug', 'sep', 'oct', 'nov', 'dec',
                   'january', 'february', 'march', 'april', 'may', 'june',
                   'july', 'august', 'september', 'october', 'november', 'december']

    # 模式1: 包含月份名称的日期 (如: Jan 10 1990, 10 January 1990, January 10, 1990)
    month_patterns = [
        r'(\d{1,2})\s+(' + '|'.join(month_names) + r')\s+(\d{2,4})',  # 10 Jan 1990
        r'(' + '|'.join(month_names) + r')\s+(\d{1,2})[,\s]+(\d{2,4})',  # Jan 10, 1990
    ]
    for pattern in month_patterns:
        for match in re.finditer(pattern, text, re.IGNORECASE):
            dobs.append((match.group(0), True))  # has_month_name=True

    # 模式2: 纯数字日期 (如: 10-01-78, 01/10/78, 10011978)
    numeric_patterns = [
        r'\b(\d{1,2})[-/](\d{1,2})[-/](\d{2,4})\b',  # 10-01-78, 01/10/78
        r'\b(\d{8})\b',  # 01101978
    ]
    for pattern in numeric_patterns:
        for match in re.finditer(pattern, text):
            dobs.append((match.group(0), False))  # has_month_name=False

    return dobs


def parse_numeric_dob(dob_str):
    """
    解析纯数字DOB，返回可能的 (day, month, year) 组合
    """
    # 移除分隔符
    cleaned = re.sub(r'[-/\s]', '', dob_str)

    # 8位数字: DDMMYYYY 或 MMDDYYYY
    if len(cleaned) == 8:
        return [
            (int(cleaned[0:2]), int(cleaned[2:4]), int(cleaned[4:8])),  # DDMMYYYY
            (int(cleaned[2:4]), int(cleaned[0:2]), int(cleaned[4:8])),  # MMDDYYYY
        ]

    # 带分隔符: DD-MM-YY 或 MM-DD-YY
    parts = re.split(r'[-/]', dob_str)
    if len(parts) == 3:
        first, second, year = int(parts[0]), int(parts[1]), int(parts[2])
        # 处理两位年份
        if year < 100:
            year = 1900 + year if year >= 20 else 2000 + year
        return [
            (first, second, year),   # DD-MM-YYYY
            (second, first, year),   # MM-DD-YYYY
        ]

    return []


def resolve_dob_ambiguity(model_dob, msc_dict):
    """
    解析DOB歧义

    Args:
        model_dob: 模型输出的DOB (YYYY-MM-DD格式)
        msc_dict: 原始对话数据

    Returns:
        解析后的DOB (YYYY-MM-DD格式)
    """
    if not model_dob or '-' not in model_dob:
        return model_dob

    try:
        year, month, day = map(int, model_dob.split('-'))
    except:
        return model_dob

    # 如果月份和日期都小于13，存在歧义
    if month >= 13 or day >= 13 or month == 0 or day == 0:
        return model_dob  # 无歧义或无效

    # 检查第一条消息是否为结构化模板（Name/Gender/Date of Birth/Time of Birth/Birth Place）
    # 该模板的 dob 格式固定为 DD-MM-YYYY，无需消解
    first_msg = msc_dict[0].get('text', '') if msc_dict else ''
    template_pattern = r'(?i)Name\s*:.*?Date of Birth\s*:.*?(?:Time of Birth|Birth Place)\s*:'
    if re.search(template_pattern, first_msg, re.DOTALL):
        return model_dob

    # 拼接所有用户消息
    all_text = " ".join(m['text'] for m in msc_dict if m.get('from_user', False))
    all_text_lower = all_text.lower()

    # 将模型输出的月份转换为自然语言，检查原文中是否出现
    month_to_names = {
        1:  ['january', 'jan'],
        2:  ['february', 'feb'],
        3:  ['march', 'mar'],
        4:  ['april', 'apr'],
        5:  ['may'],
        6:  ['june', 'jun'],
        7:  ['july', 'jul'],
        8:  ['august', 'aug'],
        9:  ['september', 'sep', 'sept'],
        10: ['october', 'oct'],
        11: ['november', 'nov'],
        12: ['december', 'dec'],
    }
    for name in month_to_names.get(month, []):
        if name in all_text_lower:
            return model_dob  # 原文中有该月份的自然语言形式，无需消解

    # 查找其他人的DOB作为参考，推断原文日期格式
    dobs = extract_dobs_from_text(all_text)
    numeric_dobs = [(s, parse_numeric_dob(s)) for s, has_name in dobs if not has_name]

    # 找到格式无歧义的其他人DOB（day>12 或 month>12）
    fmt_is_dd_mm = None
    for dob_str, parsed in numeric_dobs:
        for d_, m_, y_ in parsed:
            if d_ > 12 and m_ <= 12:
                fmt_is_dd_mm = True
                break
            elif m_ > 12 and d_ <= 12:
                fmt_is_dd_mm = False
                break
        if fmt_is_dd_mm is not None:
            break

    if fmt_is_dd_mm is None:
        # 无法通过其他人推断格式，保持模型输出不变
        return model_dob

    # 从原文中提取当前用户的日期字符串（与模型输出年份匹配）
    user_dob_str = None
    for dob_str, parsed in numeric_dobs:
        for d_, m_, y_ in parsed:
            if y_ == year:
                user_dob_str = dob_str
                break
        if user_dob_str:
            break

    if user_dob_str is None:
        return model_dob

    # 按推断格式解析原文中用户的日期
    parts = re.split(r'[-/.\s]', user_dob_str.strip())
    parts = [p for p in parts if p.isdigit()]
    if len(parts) < 2:
        return model_dob

    raw_first, raw_second = int(parts[0]), int(parts[1])
    if fmt_is_dd_mm:
        # 原文格式 DD-MM，raw_first=day, raw_second=month
        raw_day, raw_month = raw_first, raw_second
    else:
        # 原文格式 MM-DD，raw_first=month, raw_second=day
        raw_day, raw_month = raw_second, raw_first

    # 对比模型输出：如果一致则保留，否则交换模型输出的日和月
    if raw_month == month and raw_day == day:
        return model_dob
    else:
        return f"{year:04d}-{raw_month:02d}-{raw_day:02d}"


def fix_dob_range(dob, msc_dict=None):
    """
    修正DOB的年份、月份、日期范围

    Args:
        dob: DOB字符串 (YYYY-MM-DD格式)
        msc_dict: 原始对话数据（用于歧义消解）

    Returns:
        修正后的DOB
    """
    if not dob or dob in ("none", "null", ""):
        return dob

    # 解析DOB
    parts = str(dob).split('-')
    if len(parts) != 3:
        return dob

    try:
        year, month, day = map(int, parts)
    except:
        return dob

    # 修正年份
    if year != 0:  # 0000表示年份不存在
        if year < 1920 or year > 2020:
            # 根据后两位修正
            last_two = year % 100
            if last_two < 20:
                year = 2000 + last_two
            else:
                year = 1900 + last_two

    # 修正月份
    if month != 0:  # 00表示月份不存在
        if month < 1 or month > 12:
            month = 1

    # 修正日期
    if day != 0:  # 00表示日期不存在
        if day < 1 or day > 31:
            day = 1

    fixed_dob = f"{year:04d}-{month:02d}-{day:02d}"

    # 如果月份和日期都小于13，进行歧义消解
    if msc_dict and 1 <= month <= 12 and 1 <= day <= 12:
        fixed_dob = resolve_dob_ambiguity(fixed_dob, msc_dict)

    return fixed_dob


def parse_qwen_response(response, order_id, msc_dict=None):
    cleaned = response.strip()
    for prefix in ("```json", "```"):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix):]
    if cleaned.endswith("```"):
        cleaned = cleaned[:-3]
    cleaned = cleaned.strip()
    try:
        result = json.loads(cleaned)

        # 后处理：修正DOB范围和消解歧义
        if isinstance(result, dict):
            # 处理user的DOB
            if "user" in result and isinstance(result["user"], dict):
                if "dob" in result["user"]:
                    result["user"]["dob"] = fix_dob_range(result["user"]["dob"], msc_dict)
            # 如果user字段直接在顶层
            elif "dob" in result:
                result["dob"] = fix_dob_range(result["dob"], msc_dict)

            # 处理others的DOB
            if "others" in result and isinstance(result["others"], list):
                for other in result["others"]:
                    if isinstance(other, dict) and "dob" in other:
                        other["dob"] = fix_dob_range(other["dob"], msc_dict)

        return result
    except json.JSONDecodeError:
        return {"error": "Invalid JSON", "raw_output": response}


# ─────────────────────────────────────────────
# 显存统计
# ─────────────────────────────────────────────

def get_gpu_vram_mb():
    """通过 nvidia-smi 读取当前 GPU 0 显存占用（MB）"""
    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5
        )
        values = [int(v.strip()) for v in r.stdout.strip().splitlines() if v.strip()]
        return values[0] if values else 0.0
    except Exception:
        return 0.0


def get_peak_vram_mb():
    if torch.cuda.is_available():
        return torch.cuda.max_memory_allocated() / 1024 ** 2
    return 0.0


# ─────────────────────────────────────────────
# 精度计算
# ─────────────────────────────────────────────

def normalize_dob(dob):
    """统一 dob 格式，去掉无效值"""
    if not dob or dob in ("none", "null", "0000-00-00", ""):
        return None
    return str(dob).strip()


def parse_token_profile(assistant_lines):
    """解析 simplify_tokens 格式的 assistant 输出为 user/others dict"""
    import re
    user = {}
    others = []
    for line in assistant_lines:
        if line.startswith("<others>"):
            o = {}
            for tag in ("name", "gender", "dob", "age", "relation"):
                m = re.search(rf"<{tag}>\s*([^<]+)", line)
                if m:
                    o[tag] = m.group(1).strip()
            others.append(o)
        else:
            for tag in ("name", "gender", "dob", "age"):
                m = re.search(rf"<{tag}>\s*([^<]+)", line)
                if m:
                    user[tag] = m.group(1).strip()
    return {"user": user, "others": others}


def build_content_to_order_id(label_path):
    """从 test_set.jsonl 构建 '首条user消息文本' -> order_id 的映射"""
    mapping = {}
    with open(label_path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            item = json.loads(line)
            msgs = item.get("msc_dict", [])
            user_texts = [m["text"] for m in msgs if m.get("from_user")]
            if user_texts:
                mapping[user_texts[0].strip()] = item["order_id"]
    return mapping


def load_simplify_tokens_preds(pred_path, label_path):
    """将 simplify_tokens 格式的预测文件转换为 order_id -> pred_user dict"""
    # 先从 label 文件建立 user_content -> order_id 映射
    # simplify_tokens 的 user content 是把所有消息拼成一段文本，取前缀匹配
    label_items = {}
    with open(label_path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            item = json.loads(line)
            label_items[item["order_id"]] = item

    # 读取 simplify_tokens 预测，按顺序与 label 对应（同序）
    preds = []
    with open(pred_path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            d = json.loads(line)
            assistant_lines = [m["content"] for m in d["messages"] if m["role"] == "assistant"]
            user_content = next((m["content"] for m in d["messages"] if m["role"] == "user"), "")
            profile = parse_token_profile(assistant_lines)
            preds.append({"user_content": user_content, "profile": profile})

    # 按顺序对应 label（两个文件行数相同、顺序一致）
    label_list = list(label_items.values())
    result = {}
    for i, pred in enumerate(preds):
        if i < len(label_list):
            order_id = label_list[i]["order_id"]
            result[order_id] = pred["profile"]
    return result


def make_key(item):
    """order_id + msc_dict 最后一条消息文本作为唯一识别符"""
    msc = item.get("msc_dict", [])
    last_msg = msc[-1]["text"] if msc else ""
    return item["order_id"] + "||" + last_msg


def calc_accuracy(pred_path, label_path, is_simplify_tokens=False):
    # 建立 (order_id + last_msg) -> label 映射
    labels = {}
    with open(label_path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            item = json.loads(line)
            labels[make_key(item)] = item.get("profile", {})

    dob_correct = dob_total = 0
    age_correct = age_total = 0
    dob_errors = []

    if is_simplify_tokens:
        # simplify_tokens 格式：按顺序对应 label，解析 token 序列
        tok_preds = load_simplify_tokens_preds(pred_path, label_path)
        iter_preds = [{"order_id": oid, "_pred_user": prof["user"]}
                      for oid, prof in tok_preds.items()]
    else:
        iter_preds = None

    def get_pred_user(pred):
        if is_simplify_tokens:
            return pred.get("_pred_user", {})
        pred_profile = pred.get("profile", pred)
        if "user" in pred_profile:
            return pred_profile["user"]
        return pred_profile

    def iter_records():
        if is_simplify_tokens:
            yield from iter_preds
        else:
            with open(pred_path, encoding="utf-8") as f:
                for line in f:
                    line = line.replace("\x00", "").strip()
                    if line:
                        yield json.loads(line)

    for pred in iter_records():
            key = make_key(pred)
            label = labels.get(key)
            if not label:
                continue

            label_user = label.get("user", {})
            pred_user = get_pred_user(pred)

            # ── dob 精度 ──
            if not label_user.get("ambiguous_date", False):
                label_dob = normalize_dob(label_user.get("dob"))
                pred_dob = normalize_dob(pred_user.get("dob") if isinstance(pred_user, dict) else None)
                if label_dob is not None:
                    dob_total += 1
                    if label_dob == pred_dob:
                        dob_correct += 1
                    else:
                        dob_errors.append({
                            "key": key,
                            "label": label_dob,
                            "pred": pred_dob,
                        })

            # ── age 精度 ──
            label_age = label_user.get("age")
            if label_age is not None:
                pred_age = pred_user.get("age") if isinstance(pred_user, dict) else None
                age_total += 1
                try:
                    if int(pred_age) == int(label_age):
                        age_correct += 1
                except (TypeError, ValueError):
                    pass

    dob_acc = dob_correct / dob_total if dob_total else 0.0
    age_acc = age_correct / age_total if age_total else 0.0
    return {
        "dob_accuracy": dob_acc,
        "dob_correct": dob_correct,
        "dob_total": dob_total,
        "age_accuracy": age_acc,
        "age_correct": age_correct,
        "age_total": age_total,
    }


# ─────────────────────────────────────────────
# 主流程
# ─────────────────────────────────────────────

def parse_args():
    parser = argparse.ArgumentParser(description="评估微调模型性能")
    parser.add_argument("--model", choices=["qwen_merged", "t5"],
                        help="要评估的模型（与 --pred 二选一）")
    parser.add_argument("--t5-model", type=str, default=None,
                        help="自定义 T5/CT2 模型路径，指定后自动使用 t5 推理后端")
    parser.add_argument("--pred", type=str, default=None,
                        help="直接传入预测结果文件，跳过推理只计算精度")
    parser.add_argument("--ckpt", type=str, default=None,
                        help="LoRA checkpoint 目录，直接加载 adapter 推理+评估")
    parser.add_argument("--qwen-full", type=str, default=None,
                        help="全量微调 Qwen checkpoint 目录，直接加载推理+评估")
    parser.add_argument("--output-dir", type=str, default=None,
                        help="结果文件导出目录（默认 data/dataset/）")
    parser.add_argument("--test-raw", type=str, default=None,
                        help="推理输入文件（默认 data/dataset/test_set_raw.jsonl）")
    parser.add_argument("--test-label", type=str, default=None,
                        help="评估标签文件（默认 data/dataset/test_set.jsonl）")
    parser.add_argument("--batch-size", type=int, default=4,
                        help="批量推理大小（qwen 有效，默认 4）")
    parser.add_argument("--max-items", type=int, default=None,
                        help="最多处理条数（用于快速测试）")
    return parser.parse_args()


def main():
    args = parse_args()

    if not args.pred and not args.model and not args.ckpt and not args.t5_model and not args.qwen_full:
        print("错误: 请指定 --model、--ckpt、--t5-model 或 --pred")
        sys.exit(1)

    if not args.pred:
        label = args.ckpt if args.ckpt else (args.qwen_full if args.qwen_full else (args.t5_model if args.t5_model else args.model))
        print(f"模型评估: {label}")
    print("=" * 60)

    # ── 仅计算精度模式 ──
    if args.pred:
        pred_path = Path(args.pred)
        if not pred_path.exists():
            print(f"错误: 预测文件不存在: {pred_path}")
            sys.exit(1)
        is_simplify_tokens = "simplify_tokens" in pred_path.name
        print(f"精度评估: {pred_path.name}")
        print(f"格式: {'simplify_tokens' if is_simplify_tokens else '标准 JSON'}")
        print("=" * 60)
        acc = calc_accuracy(str(pred_path), str(TEST_LABEL), is_simplify_tokens)
        print(f"\n  DOB 精度: {acc['dob_accuracy']:.2%}  ({acc['dob_correct']}/{acc['dob_total']})")
        print(f"  AGE 精度: {acc['age_accuracy']:.2%}  ({acc['age_correct']}/{acc['age_total']})")
        print("=" * 60)
        return

    # 加载模型
    print("\n[1/3] 加载模型...")
    if args.ckpt:
        model_obj, infer_fn, batch_size = load_qwen_lora(args.ckpt, args.batch_size)
        is_qwen = True
    elif args.qwen_full:
        model_obj, infer_fn, batch_size = load_qwen_full(args.qwen_full, args.batch_size)
        is_qwen = True
    elif args.model == "qwen_merged":
        model_obj, infer_fn, batch_size = load_qwen_merged(args.batch_size)
        is_qwen = True
    elif args.t5_model:
        model_obj, infer_fn, batch_size = load_t5(args.t5_model)
        is_qwen = False
    else:
        model_obj, infer_fn, batch_size = load_t5(None)
        is_qwen = False

    # 输出文件
    out_dir = Path(args.output_dir) if args.output_dir else DATA_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.ckpt:
        ckpt_name = Path(args.ckpt).name
        output_path = out_dir / f"{ckpt_name}.jsonl"
    elif args.qwen_full:
        ckpt_name = Path(args.qwen_full).name
        output_path = out_dir / f"test_set_qwen_full_{ckpt_name}.jsonl"
    elif args.t5_model:
        t5_name = Path(args.t5_model).name
        output_path = out_dir / f"test_set_{t5_name}.jsonl"
    else:
        output_path = out_dir / f"test_set_{args.model}.jsonl"

    test_raw   = Path(args.test_raw)   if args.test_raw   else TEST_RAW
    test_label = Path(args.test_label) if args.test_label else TEST_LABEL

    # 读取输入
    print("\n[2/3] 推理识别...")
    with open(test_raw, encoding="utf-8") as f:
        items = [json.loads(l) for l in f if l.strip()]
    if args.max_items:
        items = items[:args.max_items]
    total = len(items)
    print(f"共 {total} 条数据，batch_size={batch_size}")

    # 重置显存峰值统计
    if torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats()

    results = []
    durations = []
    vram_samples = []

    with open(output_path, "w", encoding="utf-8") as fout:
        for batch_start in range(0, total, batch_size):
            batch = items[batch_start:batch_start + batch_size]
            batch_end = min(batch_start + batch_size, total)

            t_start = time.time()
            responses = infer_fn(batch)
            duration = time.time() - t_start
            durations.append(duration)
            vram_samples.append(get_gpu_vram_mb())

            for item, resp in zip(batch, responses):
                if is_qwen:
                    profile = parse_qwen_response(resp, item["order_id"], item["msc_dict"])
                else:
                    profile = json.loads(resp)

                record = {
                    "order_id": item["order_id"],
                    "msc_dict": item["msc_dict"],
                    "profile": profile,
                }
                fout.write(json.dumps(record, ensure_ascii=False).replace("\x00", "") + "\n")
                results.append(record)

            print(f"  {batch_end}/{total} ({duration:.2f}s, {duration/len(batch):.2f}s/条)", end="\r")

    print(f"\n识别完成，结果保存至: {output_path}")

    # 响应时长统计
    total_duration = sum(durations)
    avg_duration = total_duration / total

    # 显存统计
    peak_vram = max(vram_samples) if vram_samples else 0
    avg_vram = sum(vram_samples) / len(vram_samples) if vram_samples else 0

    # 精度计算
    print("\n[3/3] 计算识别精度...")
    acc = calc_accuracy(output_path, test_label)

    # 输出报告
    model_label = Path(args.ckpt).name if args.ckpt else (Path(args.qwen_full).name if args.qwen_full else (Path(args.t5_model).name if args.t5_model else args.model))
    report = (
        f"\n{'=' * 60}\n"
        f"评估结果\n"
        f"{'=' * 60}\n"
        f"\n  模型: {model_label}"
        f"\n  数据量: {total} 条"
        f"\n\n  ── 响应时长 ──"
        f"\n  总响应时长:   {total_duration:.2f}s"
        f"\n  平均响应时长: {avg_duration:.3f}s/条"
        f"\n\n  ── 显存占用 ──"
        f"\n  推理峰值显存: {peak_vram:.1f} MB"
        f"\n  推理均值显存: {avg_vram:.1f} MB"
        f"\n\n  ── 识别精度 ──"
        f"\n  DOB 精度: {acc['dob_accuracy']:.2%}  ({acc['dob_correct']}/{acc['dob_total']})"
        f"\n  AGE 精度: {acc['age_accuracy']:.2%}  ({acc['age_correct']}/{acc['age_total']})"
        f"\n{'=' * 60}\n"
    )
    print(report)

    # 追加写入 metric.txt
    metric_path = out_dir / "metric.txt"
    with open(metric_path, "a", encoding="utf-8") as f:
        f.write(report)


if __name__ == "__main__":
    main()

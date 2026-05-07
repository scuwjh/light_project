import json
from typing import List, Dict, Any


def parse_jsonl_file(file_path: str) -> List[Dict[str, Any]]:
    """Parse JSONL file and return list of records"""
    records = []
    with open(file_path, 'r', encoding='utf-8') as f:
        for line_number, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
                # Extract fields from nested structure
                if "fields" in data:
                    record = data["fields"]
                else:
                    record = data
                records.append(record)
            except json.JSONDecodeError as e:
                print(f"Error parsing line {line_number}: {e}")
                continue
    return records


def convert_str_to_bool(value: str) -> bool:
    """Convert string boolean to actual boolean"""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.lower() == "true"
    return False


def process_records(records: List[Dict[str, Any]], upload_filename: str) -> List[Dict[str, Any]]:
    """处理解析后的记录"""
    processed_records = []

    for record in records:
        try:
            # Convert string booleans to actual booleans
            is_badcase = convert_str_to_bool(record.get("is_badcase", False))
            is_es_order = convert_str_to_bool(record.get("is_es_order", False))

            # 创建处理后的记录
            processed_record = {
                "order_id": record.get("order_id", ""),
                "is_badcase": is_badcase,
                "问题定位": record.get("问题定位", ""),
                "model_id": record.get("model_id", ""),
                "问题类型": record.get("问题类型", []),
                "stage": record.get("stage", ""),
                "备注": record.get("备注", ""),
                "product": record.get("product", ""),
                "msg_idx": record.get("msg_idx"),
                "anno_by": record.get("anno_by", ""),
                "is_es_order": is_es_order,
                "order_date": record.get("order_date", ""),
                "anno_date": record.get("anno_date", ""),
                "ab_test_baseline": record.get("ab_test_baseline", ""),
                "ab_test_es_reply": record.get("ab_test_es_reply", ""),
                "ab_test_reward": record.get("ab_test_reward", ""),
                "候选集链接": record.get("候选集链接"),
                "LS链接": record.get("LS链接"),
                "upload_filename": upload_filename,
            }

            processed_records.append(processed_record)

        except Exception as e:
            print(f"Error processing record: {e}")
            continue

    return processed_records

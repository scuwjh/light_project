#!/usr/bin/env python3
"""
对比 LLM 和 T5 模型的用户画像识别结果

对比 test_set_llm_result.jsonl 和 test_set_t5_result.jsonl 中的 user 部分，
找出有差异的数据并输出到 llm_t5_diff.jsonl。

对比字段: name, dob, age, gender (name 和 gender 忽略大小写)
"""
import hashlib
import json
import os


def generate_item_id(order_id, msc_dict):
    """
    根据 order_id 和 msc_dict 最后一条消息的 text 生成唯一的 item_id
    """
    last_msg_text = ""
    if msc_dict and len(msc_dict) > 0:
        last_msg = msc_dict[-1]
        last_msg_text = last_msg.get('text', '')

    # 使用 order_id + last_msg_text 生成哈希
    content = f"{order_id}_{last_msg_text}"
    item_id = hashlib.md5(content.encode('utf-8')).hexdigest()
    return item_id


def normalize_value(value, ignore_case=False):
    """标准化值用于比较"""
    if value is None:
        return None
    if ignore_case and isinstance(value, str):
        return value.lower().strip()
    return value


def compare_user_profiles(llm_user, t5_user):
    """
    对比两个 user profile，返回是否有差异

    对比字段: name, dob, age, gender
    name 和 gender 忽略大小写（大小写不同不视为差异）
    """
    # 提取需要对比的字段（name 和 gender 忽略大小写）
    llm_name = normalize_value(llm_user.get('name'), ignore_case=True)
    t5_name = normalize_value(t5_user.get('name'), ignore_case=True)

    llm_dob = normalize_value(llm_user.get('dob'))
    t5_dob = normalize_value(t5_user.get('dob'))

    llm_age = llm_user.get('age')
    t5_age = t5_user.get('age')

    llm_gender = normalize_value(llm_user.get('gender'), ignore_case=True)
    t5_gender = normalize_value(t5_user.get('gender'), ignore_case=True)

    # 检查是否有任何差异（name 和 gender 已经转为小写比较，所以大小写不同不算差异）
    has_diff = (
        llm_name != t5_name or
        llm_dob != t5_dob or
        llm_age != t5_age or
        llm_gender != t5_gender
    )

    return has_diff


def main():
    # 文件路径
    data_dir = "data/dataset"
    llm_file = os.path.join(data_dir, "test_set_llm_result.jsonl")
    t5_file = os.path.join(data_dir, "test_set_t5_result.jsonl")
    output_file = os.path.join(data_dir, "llm_t5_diff.jsonl")

    print(f"读取 LLM 结果: {llm_file}")
    print(f"读取 T5 结果: {t5_file}")

    # 读取 LLM 结果（使用 item_id 作为键）
    llm_data = {}
    with open(llm_file, 'r', encoding='utf-8') as f:
        for line in f:
            item = json.loads(line)
            order_id = item.get('order_id')
            msc_dict = item.get('msc_dict', [])
            item_id = generate_item_id(order_id, msc_dict)
            llm_data[item_id] = item

    print(f"LLM 数据量: {len(llm_data)}")

    # 读取 T5 结果（使用 item_id 作为键）
    t5_data = {}
    with open(t5_file, 'r', encoding='utf-8') as f:
        for line in f:
            item = json.loads(line)
            order_id = item.get('order_id')
            msc_dict = item.get('msc_dict', [])
            item_id = generate_item_id(order_id, msc_dict)
            t5_data[item_id] = item

    print(f"T5 数据量: {len(t5_data)}")

    # 找出共同的 item_id
    common_item_ids = set(llm_data.keys()) & set(t5_data.keys())
    only_in_llm = set(llm_data.keys()) - set(t5_data.keys())
    only_in_t5 = set(t5_data.keys()) - set(llm_data.keys())

    print(f"共同数据量: {len(common_item_ids)}")
    if only_in_llm:
        print(f"仅在 LLM 中: {len(only_in_llm)} 条")
    if only_in_t5:
        print(f"仅在 T5 中: {len(only_in_t5)} 条")

    # 对比并找出差异
    diff_count = 0
    diff_data = []

    for item_id in common_item_ids:
        llm_item = llm_data[item_id]
        t5_item = t5_data[item_id]

        llm_user = llm_item.get('profile', {}).get('user', {})
        t5_user = t5_item.get('profile', {}).get('user', {})

        # 对比 user 部分
        if compare_user_profiles(llm_user, t5_user):
            diff_count += 1

            # 构建输出数据
            diff_item = {
                "order_id": llm_item.get('order_id'),
                "msc_dict": llm_item.get('msc_dict', []),
                "llm_user": {
                    "name": llm_user.get('name'),
                    "dob": llm_user.get('dob'),
                    "age": llm_user.get('age'),
                    "gender": llm_user.get('gender')
                },
                "t5_user": {
                    "name": t5_user.get('name'),
                    "dob": t5_user.get('dob'),
                    "age": t5_user.get('age'),
                    "gender": t5_user.get('gender')
                }
            }
            diff_data.append(diff_item)

    # 保存差异数据
    print(f"\n发现差异数据: {diff_count} 条")
    print(f"保存到: {output_file}")

    with open(output_file, 'w', encoding='utf-8') as f:
        for item in diff_data:
            f.write(json.dumps(item, ensure_ascii=False) + '\n')

    # 创建 llm_t5_diff 目录并分别保存各字段差异
    diff_dir = os.path.join("data", "llm_t5_diff")
    os.makedirs(diff_dir, exist_ok=True)

    # 分别收集各字段差异数据
    name_diff_data = []
    dob_diff_data = []
    age_diff_data = []
    gender_diff_data = []

    for item in diff_data:
        llm_user = item['llm_user']
        t5_user = item['t5_user']

        has_name_diff = normalize_value(llm_user.get('name'), ignore_case=True) != normalize_value(t5_user.get('name'), ignore_case=True)
        has_dob_diff = llm_user.get('dob') != t5_user.get('dob')
        has_age_diff = llm_user.get('age') != t5_user.get('age')
        has_gender_diff = normalize_value(llm_user.get('gender'), ignore_case=True) != normalize_value(t5_user.get('gender'), ignore_case=True)

        if has_name_diff:
            name_diff_data.append(item)
        if has_dob_diff:
            dob_diff_data.append(item)
        if has_age_diff:
            age_diff_data.append(item)
        if has_gender_diff:
            gender_diff_data.append(item)

    # 保存各字段差异文件
    field_files = {
        'name.jsonl': name_diff_data,
        'dob.jsonl': dob_diff_data,
        'age.jsonl': age_diff_data,
        'gender.jsonl': gender_diff_data
    }

    for filename, data in field_files.items():
        filepath = os.path.join(diff_dir, filename)
        with open(filepath, 'w', encoding='utf-8') as f:
            for item in data:
                f.write(json.dumps(item, ensure_ascii=False) + '\n')
        print(f"保存 {filename}: {len(data)} 条")

    # 统计差异类型
    print(f"\n=== 差异统计 ===")
    name_diff = 0
    dob_diff = 0
    age_diff = 0
    gender_diff = 0

    for item in diff_data:
        llm_user = item['llm_user']
        t5_user = item['t5_user']

        if normalize_value(llm_user.get('name'), ignore_case=True) != normalize_value(t5_user.get('name'), ignore_case=True):
            name_diff += 1
        if llm_user.get('dob') != t5_user.get('dob'):
            dob_diff += 1
        if llm_user.get('age') != t5_user.get('age'):
            age_diff += 1
        if normalize_value(llm_user.get('gender'), ignore_case=True) != normalize_value(t5_user.get('gender'), ignore_case=True):
            gender_diff += 1

    print(f"Name 差异: {name_diff} 条")
    print(f"DOB 差异: {dob_diff} 条")
    print(f"Age 差异: {age_diff} 条")
    print(f"Gender 差异: {gender_diff} 条")

    # 显示前几个差异示例
    if diff_data:
        print(f"\n=== 前3个差异示例 ===")
        for i, item in enumerate(diff_data[:3], 1):
            print(f"\n示例 {i} - Order: {item['order_id'][:30]}...")
            print(f"  LLM: name={item['llm_user']['name']}, dob={item['llm_user']['dob']}, age={item['llm_user']['age']}, gender={item['llm_user']['gender']}")
            print(f"  T5:  name={item['t5_user']['name']}, dob={item['t5_user']['dob']}, age={item['t5_user']['age']}, gender={item['t5_user']['gender']}")

    print(f"\n完成！")


if __name__ == "__main__":
    main()

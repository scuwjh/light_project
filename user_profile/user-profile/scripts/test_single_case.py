#!/usr/bin/env python3
"""
使用指定 T5 ct2 模型识别单条数据，打印原始输出和结构化输出
覆盖多种边界情况测试用例

用法:
  python scripts/test_single_case.py --model models/profile.t5-small.full.19k.lr1e-3.ct2
  python scripts/test_single_case.py --model models/profile.t5-small.full.19k.lr1e-3.ct2 --case 3
"""
import sys
import argparse
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.t5_user_profile import T5UserProfile
from src import dataset


# 测试用例集合
def get_test_cases():
    return [
        {
            "id": 1,
            "name": "标准情况 - YYYY-MM-DD格式",
            "msgs": [{"from_user": True, "msg": "Hello, my name is Luke. I was born on 1998-06-12 and I'm 27 years old."}],
            "expected": {"name": "luke", "dob": "1998-06-12", "gender": "male"},
        },
        {
            "id": 2,
            "name": "DD-MM-YYYY格式（欧洲格式）",
            "msgs": [{"from_user": True, "msg": "Hi I'm Emma, born on 15-03-1995."}],
            "expected": {"name": "emma", "dob": "1995-03-15"},
        },
        {
            "id": 3,
            "name": "MM-DD-YYYY格式（美国格式）",
            "msgs": [{"from_user": True, "msg": "My name is John, DOB is 03/15/1995."}],
            "expected": {"name": "john"},
        },
        {
            "id": 4,
            "name": "歧义日期 - 01-02-1998（可能是1月2日或2月1日）",
            "msgs": [{"from_user": True, "msg": "Name: Alex, DOB: 01-02-1998"}],
            "expected": {"name": "alex"},
        },
        {
            "id": 5,
            "name": "无效日期 - day超出范围",
            "msgs": [{"from_user": True, "msg": "My name is Test, dob is 1998-06-33"}],
            "expected": {"name": "test", "dob": None},
        },
        {
            "id": 6,
            "name": "只有姓名，无DOB",
            "msgs": [{"from_user": True, "msg": "Hello, my name is Sarah. Nice to meet you!"}],
            "expected": {"name": "sarah", "dob": None},
        },
        {
            "id": 7,
            "name": "多人信息 - user + others",
            "msgs": [
                {"from_user": True, "msg": "My name is Mike, born 1990-01-15. My wife Jane was born 1992-05-20."},
            ],
            "expected": {"name": "mike", "others_count": 1},
        },
        {
            "id": 8,
            "name": "模板格式 - 结构化输入",
            "msgs": [{"from_user": True, "msg": "Name: Tom Smith\nGender: Male\nDate of Birth: 25-12-1985\nTime of Birth: 10:30 AM\nBirth Place: London"}],
            "expected": {"name": "tom smith", "dob": "1985-12-25", "gender": "male"},
        },
        {
            "id": 9,
            "name": "性别推断 - 女性名字",
            "msgs": [{"from_user": True, "msg": "Hi I'm Jennifer, born 1995-08-20."}],
            "expected": {"name": "jennifer", "gender": "female"},
        },
        {
            "id": 10,
            "name": "超长对话历史",
            "msgs": [
                {"from_user": True, "msg": "Hi there!"},
                {"from_user": False, "msg": "Hello! How can I help you?"},
                {"from_user": True, "msg": "I want to know about my career."},
                {"from_user": False, "msg": "Sure, I need some info first."},
                {"from_user": True, "msg": "My name is David, born on 1988-04-10."},
                {"from_user": False, "msg": "Thank you!"},
            ],
            "expected": {"name": "david", "dob": "1988-04-10"},
        },
        {
            "id": 11,
            "name": "空消息或极简输入",
            "msgs": [{"from_user": True, "msg": "Hi"}],
            "expected": {"name": None, "dob": None},
        },
        {
            "id": 12,
            "name": "复杂日期 - 带月份名称",
            "msgs": [{"from_user": True, "msg": "I'm Robert, born on 15 August 1990."}],
            "expected": {"name": "robert", "dob": "1990-08-15"},
        },
        {
            "id": 13,
            "name": "两位年份 - 90年代",
            "msgs": [{"from_user": True, "msg": "Name: Kevin, DOB: 05-10-90"}],
            "expected": {"name": "kevin"},
        },
        {
            "id": 14,
            "name": "无效年份 - 未来日期",
            "msgs": [{"from_user": True, "msg": "My name is Future, born 2050-01-01"}],
            "expected": {"name": "future", "dob": None},
        },
        {
            "id": 15,
            "name": "姓名含特殊字符",
            "msgs": [{"from_user": True, "msg": "I'm Jean-Luc, born 1975-03-12."}],
            "expected": {"name": "jean-luc", "dob": "1975-03-12"},
        },
    ]


def run_single_case(t5, case):
    """运行单个测试用例"""
    print(f"\n{'='*70}")
    print(f"【测试用例 {case['id']}】{case['name']}")
    print(f"{'='*70}")
    print(f"输入消息: {case['msgs']}")

    # 获取原始模型输出
    prompt = dataset.build_content_prompt(case['msgs'])
    prompts = [
        dataset.user_profile_prefix + prompt,
        dataset.other_profile_prefix + prompt,
    ]

    tokenizer = t5.tokenizer
    model = t5.model
    input_tokens = [
        tokenizer.convert_ids_to_tokens(tokenizer.encode(i)) for i in prompts
    ]
    results = model.translate_batch(input_tokens)
    output_tokens = [i.hypotheses[0] for i in results]
    output_text = tokenizer.batch_decode(
        [tokenizer.convert_tokens_to_ids(each) for each in output_tokens]
    )

    print(f"\n【模型原始输出】")
    print(f"  User:   {output_text[0]}")
    print(f"  Others: {output_text[1]}")

    # 获取 API 结构化输出
    user_profile, others_profile = t5.struct(case['msgs'], reference_ts_ms=None)

    print(f"\n【API 结构化输出】")
    print(f"  User:")
    print(f"    name:   {user_profile.name}")
    print(f"    gender: {user_profile.gender}")
    print(f"    dob:    {user_profile.dob}")
    print(f"    age:    {user_profile.age}")

    if others_profile:
        print(f"\n  Others ({len(others_profile)} 人):")
        for i, o in enumerate(others_profile):
            print(f"    [{i}] name: {o.name}, gender: {o.gender}, dob: {o.dob}, age: {o.age}, relation: {o.relation}")
    else:
        print(f"\n  Others: 无")

    # 简单验证
    expected = case.get('expected', {})
    print(f"\n【验证】")
    checks = []
    if 'name' in expected:
        exp_name = expected['name']
        if exp_name is None:
            match = user_profile.name is None
        else:
            match = (user_profile.name or '').lower() == exp_name
        checks.append(f"name: {user_profile.name} vs {exp_name} {'✓' if match else '✗'}")
    if 'dob' in expected:
        match = user_profile.dob == expected['dob']
        checks.append(f"dob: {user_profile.dob} vs {expected['dob']} {'✓' if match else '✗'}")
    if 'gender' in expected:
        match = user_profile.gender == expected['gender']
        checks.append(f"gender: {user_profile.gender} vs {expected['gender']} {'✓' if match else '✗'}")
    if 'others_count' in expected:
        match = len(others_profile) == expected['others_count']
        checks.append(f"others_count: {len(others_profile)} vs {expected['others_count']} {'✓' if match else '✗'}")
    print(f"  {' | '.join(checks) if checks else '  (无明确期望值)'}")


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=str, default="models/profile.t5-small.full.19k.lr1e-3.ct2",
                        help="CT2 模型路径")
    parser.add_argument("--case", type=int, default=None,
                        help="指定运行单个测试用例 ID (默认运行全部)")
    return parser.parse_args()


def main():
    args = parse_args()

    print(f"模型: {args.model}")
    print("=" * 70)

    # 加载模型
    print("加载模型中...")
    t5 = T5UserProfile(args.model, device="cuda:0")
    print("模型加载完成")

    # 获取测试用例
    test_cases = get_test_cases()

    if args.case:
        # 运行单个用例
        case = next((c for c in test_cases if c['id'] == args.case), None)
        if case:
            run_single_case(t5, case)
        else:
            print(f"错误: 未找到测试用例 {args.case}")
            print(f"可用用例: {[c['id'] for c in test_cases]}")
    else:
        # 运行全部用例
        for case in test_cases:
            run_single_case(t5, case)

        print(f"\n{'='*70}")
        print(f"全部 {len(test_cases)} 个测试用例运行完成")
        print(f"{'='*70}")


if __name__ == "__main__":
    main()

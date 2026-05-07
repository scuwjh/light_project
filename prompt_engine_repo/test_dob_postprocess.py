#!/usr/bin/env python3
"""
测试DOB后处理逻辑
"""
import sys
sys.path.insert(0, '/data/wangjiahao/wjh_project/user_profile/user-profile/scripts')

from evaluate_model import fix_dob_range, resolve_dob_ambiguity

# 测试用例
test_cases = [
    {
        "name": "年份超范围 - 后两位<20",
        "dob": "2095-10-01",
        "msc_dict": [],
        "expected": "1995-10-01"
    },
    {
        "name": "年份超范围 - 后两位>=20",
        "dob": "2078-10-01",
        "msc_dict": [],
        "expected": "1978-10-01"
    },
    {
        "name": "月份超范围",
        "dob": "1990-15-01",
        "msc_dict": [],
        "expected": "1990-01-01"
    },
    {
        "name": "日期超范围",
        "dob": "1990-10-35",
        "msc_dict": [],
        "expected": "1990-10-01"
    },
    {
        "name": "歧义消解 - 有月份名称",
        "dob": "1978-10-01",
        "msc_dict": [
            {"from_user": True, "text": "My dob is Oct 1, 1978"}
        ],
        "expected": "1978-10-01"  # 无歧义，保持原样
    },
    {
        "name": "歧义消解 - 通过其他人DOB (日>12)",
        "dob": "1978-10-01",
        "msc_dict": [
            {"from_user": True, "text": "My dob is 01/10/78 and my partner is 29/8/80"}
        ],
        "expected": "1978-01-10"  # 根据29/8/80推断格式为DD/MM/YY，交换月日
    },
    {
        "name": "歧义消解 - 选择更早日期",
        "dob": "1978-10-01",
        "msc_dict": [
            {"from_user": True, "text": "My dob is 01/10/78"}
        ],
        "expected": "1978-01-10"  # 1月10日比10月1日更早
    },
    {
        "name": "无歧义 - 日期>12",
        "dob": "1978-10-15",
        "msc_dict": [
            {"from_user": True, "text": "My dob is 15/10/78"}
        ],
        "expected": "1978-10-15"  # 日期>12，无歧义
    },
]

print("=" * 80)
print("DOB后处理逻辑测试")
print("=" * 80)

passed = 0
failed = 0

for i, case in enumerate(test_cases, 1):
    result = fix_dob_range(case["dob"], case["msc_dict"])
    status = "✅ PASS" if result == case["expected"] else "❌ FAIL"

    if result == case["expected"]:
        passed += 1
    else:
        failed += 1

    print(f"\n测试 {i}: {case['name']}")
    print(f"  输入DOB: {case['dob']}")
    print(f"  期望输出: {case['expected']}")
    print(f"  实际输出: {result}")
    print(f"  状态: {status}")

print("\n" + "=" * 80)
print(f"测试结果: {passed} 通过, {failed} 失败")
print("=" * 80)

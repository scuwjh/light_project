#!/usr/bin/env python3
"""
测试DOB后处理逻辑（独立版本）
"""
import re
from datetime import datetime

# 复制后处理函数
def extract_dobs_from_text(text):
    """从文本中提取所有可能的DOB"""
    dobs = []
    month_names = ['jan', 'feb', 'mar', 'apr', 'may', 'jun',
                   'jul', 'aug', 'sep', 'oct', 'nov', 'dec',
                   'january', 'february', 'march', 'april', 'may', 'june',
                   'july', 'august', 'september', 'october', 'november', 'december']

    month_patterns = [
        r'(\d{1,2})\s+(' + '|'.join(month_names) + r')\s+(\d{2,4})',
        r'(' + '|'.join(month_names) + r')\s+(\d{1,2})[,\s]+(\d{2,4})',
    ]
    for pattern in month_patterns:
        for match in re.finditer(pattern, text, re.IGNORECASE):
            dobs.append((match.group(0), True))

    numeric_patterns = [
        r'\b(\d{1,2})[-/](\d{1,2})[-/](\d{2,4})\b',
        r'\b(\d{8})\b',
    ]
    for pattern in numeric_patterns:
        for match in re.finditer(pattern, text):
            dobs.append((match.group(0), False))

    return dobs


def parse_numeric_dob(dob_str):
    """解析纯数字DOB"""
    cleaned = re.sub(r'[-/\s]', '', dob_str)

    if len(cleaned) == 8:
        return [
            (int(cleaned[0:2]), int(cleaned[2:4]), int(cleaned[4:8])),
            (int(cleaned[2:4]), int(cleaned[0:2]), int(cleaned[4:8])),
        ]

    parts = re.split(r'[-/]', dob_str)
    if len(parts) == 3:
        first, second, year = int(parts[0]), int(parts[1]), int(parts[2])
        if year < 100:
            year = 1900 + year if year >= 20 else 2000 + year
        return [
            (first, second, year),
            (second, first, year),
        ]

    return []


def resolve_dob_ambiguity(model_dob, msc_dict):
    """解析DOB歧义"""
    if not model_dob or '-' not in model_dob:
        return model_dob

    try:
        year, month, day = map(int, model_dob.split('-'))
    except:
        return model_dob

    if month >= 13 or day >= 13 or month == 0 or day == 0:
        return model_dob

    all_text = " ".join(m['text'] for m in msc_dict if m.get('from_user', False))
    dobs = extract_dobs_from_text(all_text)

    for dob_str, has_month_name in dobs:
        if has_month_name:
            return model_dob

    other_dobs = []
    for dob_str, has_month_name in dobs:
        if not has_month_name:
            parsed = parse_numeric_dob(dob_str)
            other_dobs.extend(parsed)

    for other_day, other_month, other_year in other_dobs:
        if other_day > 12 and other_month <= 12:
            if day <= 12 and month <= 12:
                return f"{year:04d}-{day:02d}-{month:02d}"
        elif other_month > 12 and other_day <= 12:
            return model_dob

    try:
        date1 = datetime(year, month, day)
        date2 = datetime(year, day, month)
        now = datetime.now()

        if (now - date1) > (now - date2):
            return model_dob
        else:
            return f"{year:04d}-{day:02d}-{month:02d}"
    except ValueError:
        return model_dob


def fix_dob_range(dob, msc_dict=None):
    """修正DOB的年份、月份、日期范围"""
    if not dob or dob in ("none", "null", ""):
        return dob

    parts = str(dob).split('-')
    if len(parts) != 3:
        return dob

    try:
        year, month, day = map(int, parts)
    except:
        return dob

    if year != 0:
        if year < 1920 or year > 2020:
            last_two = year % 100
            if last_two < 20:
                year = 2000 + last_two
            else:
                year = 1900 + last_two

    if month != 0:
        if month < 1 or month > 12:
            month = 1

    if day != 0:
        if day < 1 or day > 31:
            day = 1

    fixed_dob = f"{year:04d}-{month:02d}-{day:02d}"

    if msc_dict and 1 <= month <= 12 and 1 <= day <= 12:
        fixed_dob = resolve_dob_ambiguity(fixed_dob, msc_dict)

    return fixed_dob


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
        "expected": "1978-10-01"
    },
    {
        "name": "歧义消解 - 通过其他人DOB (日>12)",
        "dob": "1978-10-01",
        "msc_dict": [
            {"from_user": True, "text": "My dob is 01/10/78 and my partner is 29/8/80"}
        ],
        "expected": "1978-01-10"
    },
    {
        "name": "歧义消解 - 选择更早日期",
        "dob": "1978-10-01",
        "msc_dict": [
            {"from_user": True, "text": "My dob is 01/10/78"}
        ],
        "expected": "1978-01-10"
    },
    {
        "name": "无歧义 - 日期>12",
        "dob": "1978-10-15",
        "msc_dict": [
            {"from_user": True, "text": "My dob is 15/10/78"}
        ],
        "expected": "1978-10-15"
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

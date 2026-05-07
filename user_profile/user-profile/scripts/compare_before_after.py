#!/usr/bin/env python3
"""
对比重构前后的识别差异
"""
import sys
import re
import logging
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# 测试用例
def get_test_cases():
    return [
        {"id": 1, "name": "YYYY-MM-DD标准格式", "msgs": [{"from_user": True, "msg": "Hello, my name is Luke. I was born on 1998-06-12."}]},
        {"id": 2, "name": "DD-MM-YYYY格式", "msgs": [{"from_user": True, "msg": "Hi I'm Emma, born on 15-03-1995."}]},
        {"id": 3, "name": "歧义日期01-02-1998", "msgs": [{"from_user": True, "msg": "Name: Alex, DOB: 01-02-1998"}]},
        {"id": 4, "name": "无效日期day=33", "msgs": [{"from_user": True, "msg": "My name is Test, dob is 1998-06-33"}]},
        {"id": 5, "name": "月份名称格式", "msgs": [{"from_user": True, "msg": "I'm Robert, born on 15 August 1990."}]},
        {"id": 6, "name": "模板格式", "msgs": [{"from_user": True, "msg": "Name: Tom Smith\nGender: Male\nDate of Birth: 25-12-1985\nTime of Birth: 10:30 AM"}]},
        {"id": 7, "name": "两位年份", "msgs": [{"from_user": True, "msg": "Name: Kevin, DOB: 05-10-90"}]},
        {"id": 8, "name": "未来日期", "msgs": [{"from_user": True, "msg": "My name is Future, born 2050-01-01"}]},
        {"id": 9, "name": "超长对话历史", "msgs": [
            {"from_user": True, "msg": "Hi there!"},
            {"from_user": False, "msg": "Hello!"},
            {"from_user": True, "msg": "My name is David, born on 1988-04-10."},
        ]},
    ]


# ========== 旧版代码（简化版）==========

def old_parse_and_validate_dob(raw_dob, force_dd_mm=False):
    """旧版日期解析（简化版）"""
    if not raw_dob:
        return None

    date_str = raw_dob.strip()
    month_names = {
        'january': 1, 'jan': 1, 'february': 2, 'feb': 2, 'march': 3, 'mar': 3,
        'april': 4, 'apr': 4, 'may': 5, 'june': 6, 'jun': 6,
        'july': 7, 'jul': 7, 'august': 8, 'aug': 8, 'september': 9, 'sep': 9,
        'october': 10, 'oct': 10, 'november': 11, 'nov': 11, 'december': 12, 'dec': 12
    }

    # 格式1: DD Month YYYY
    match = re.match(r'(\d{1,2})\s+([a-zA-Z]+)\s+(\d{4})', date_str, re.IGNORECASE)
    if match:
        day, month_name, year = match.groups()
        month = month_names.get(month_name.lower())
        if month and 1900 <= int(year) <= datetime.now().year:
            return f"{year}-{month:02d}-{int(day):02d}"

    # 格式2: Month DD, YYYY
    match = re.match(r'([a-zA-Z]+)\s+(\d{1,2}),?\s+(\d{4})', date_str, re.IGNORECASE)
    if match:
        month_name, day, year = match.groups()
        month = month_names.get(month_name.lower())
        if month and 1900 <= int(year) <= datetime.now().year:
            return f"{year}-{month:02d}-{int(day):02d}"

    # 格式3: YYYY-MM-DD (新版才有)
    # 旧版没有专门的 YYYY-MM-DD 处理，会走到下面的逻辑

    # 格式4: DD-MM-YYYY 或 MM-DD-YYYY
    date_str = re.sub(r'[-/]', '-', date_str)
    match = re.match(r'(\d{1,2})-(\d{1,2})-(\d{4})', date_str)
    if match:
        first, second, year = map(int, match.groups())
        if 1900 <= year <= datetime.now().year:
            # 旧版歧义处理更简单
            if first > 12:
                return f"{year}-{second:02d}-{first:02d}"  # DD-MM-YYYY
            elif second > 12:
                return f"{year}-{first:02d}-{second:02d}"  # MM-DD-YYYY
            else:
                # 歧义时默认 DD-MM
                return f"{year}-{second:02d}-{first:02d}"

    return None


# ========== 新版代码（从当前模块导入）==========

from src.t5_user_profile import date_parser


def compare_dob_parsing():
    """对比DOB解析差异"""
    test_dates = [
        "1998-06-12",        # YYYY-MM-DD
        "15-03-1995",        # DD-MM-YYYY
        "03-15-1995",        # MM-DD-YYYY
        "01-02-1998",        # 歧义日期
        "1998-06-33",        # 无效日期
        "15 August 1990",    # DD Month YYYY
        "August 15, 1990",   # Month DD, YYYY
        "05-10-90",          # 两位年份
        "2050-01-01",        # 未来日期
        "32-01-1990",        # 无效day
    ]

    print("=" * 80)
    print("DOB 解析对比")
    print("=" * 80)
    print(f"{'输入':<20} {'旧版输出':<15} {'新版输出':<15} {'差异':<10}")
    print("-" * 80)

    for date_str in test_dates:
        old_result = old_parse_and_validate_dob(date_str)
        new_result = date_parser.parse(date_str)
        diff = "✗" if old_result != new_result else "✓"
        print(f"{date_str:<20} {str(old_result):<15} {str(new_result):<15} {diff:<10}")


def compare_full_pipeline():
    """对比完整流程差异（需要实际模型）"""
    from src.t5_user_profile import T5UserProfile

    model_path = "models/profile.t5-small.full.19k.lr1e-3.ct2"

    try:
        t5 = T5UserProfile(model_path, device="cuda:0")
    except Exception as e:
        print(f"模型加载失败: {e}")
        return

    test_cases = get_test_cases()

    print("\n" + "=" * 80)
    print("完整流程对比（使用新代码）")
    print("=" * 80)

    for case in test_cases:
        user_profile, others_profile = t5.struct(case['msgs'], reference_ts_ms=None)

        print(f"\n【用例 {case['id']}】{case['name']}")
        print(f"  Input: {case['msgs']}")
        print(f"  Output: name={user_profile.name}, dob={user_profile.dob}, gender={user_profile.gender}, age={user_profile.age}")


if __name__ == "__main__":
    # 1. 对比DOB解析
    compare_dob_parsing()

    # 2. 对比完整流程
    compare_full_pipeline()

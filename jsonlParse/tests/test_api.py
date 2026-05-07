#!/usr/bin/env python3
"""
JSONL数据分析系统 - 后端API自动化测试脚本
包含35个测试用例，覆盖所有筛选和查询功能
"""

import requests
import json
from typing import Dict, List, Any
from datetime import datetime
import sys

# 测试配置
BASE_URL = "http://127.0.0.1:8888"
API_PREFIX = f"{BASE_URL}/api/v1/records"

# 测试结果统计
test_results = {
    "total": 0,
    "passed": 0,
    "failed": 0,
    "errors": []
}

def log_test(test_id: str, description: str, passed: bool, message: str = ""):
    """记录测试结果"""
    test_results["total"] += 1
    if passed:
        test_results["passed"] += 1
        status = "✅ PASS"
    else:
        test_results["failed"] += 1
        test_results["errors"].append(f"{test_id}: {description} - {message}")
        status = "❌ FAIL"

    print(f"{status} | {test_id} - {description}")
    if message and not passed:
        print(f"    └─ {message}")

def test_health_check():
    """TC001 - 健康检查"""
    try:
        response = requests.get(f"{BASE_URL}/health", timeout=5)
        passed = response.status_code == 200 and response.json().get("status") == "healthy"
        log_test("TC001", "健康检查", passed, "" if passed else f"返回: {response.json()}")
    except Exception as e:
        log_test("TC001", "健康检查", False, str(e))

def test_get_statistics():
    """TC002 - 获取统计信息"""
    try:
        response = requests.get(f"{API_PREFIX}/statistics", timeout=5)
        data = response.json()
        passed = (response.status_code == 200 and
                 "total_records" in data and
                 "badcase_count" in data)
        log_test("TC002", "获取统计信息", passed, "" if passed else f"缺少必要字段")
    except Exception as e:
        log_test("TC002", "获取统计信息", False, str(e))

def test_get_field_stats():
    """TC003 - 获取字段统计"""
    try:
        response = requests.get(f"{API_PREFIX}/field-stats", timeout=5)
        data = response.json()
        passed = (response.status_code == 200 and
                 "statistics" in data and
                 len(data["statistics"]) > 0)
        log_test("TC003", "获取字段统计", passed, "" if passed else "统计数据为空")
    except Exception as e:
        log_test("TC003", "获取字段统计", False, str(e))

def test_get_uploaded_files():
    """TC004 - 获取已上传文件列表"""
    try:
        response = requests.get(f"{API_PREFIX}/uploads", timeout=5)
        data = response.json()
        passed = response.status_code == 200 and "files" in data
        log_test("TC004", "获取已上传文件列表", passed)
    except Exception as e:
        log_test("TC004", "获取已上传文件列表", False, str(e))

def test_basic_pagination():
    """TC005 - 基础分页查询"""
    try:
        response = requests.get(f"{API_PREFIX}/records?page=1&page_size=20", timeout=5)
        data = response.json()
        passed = (response.status_code == 200 and
                 len(data["data"]) <= 20 and
                 data["total"] > 0)
        log_test("TC005", "基础分页查询", passed)
    except Exception as e:
        log_test("TC005", "基础分页查询", False, str(e))

def test_badcase_filter_true():
    """TC006 - Badcase筛选（是）"""
    try:
        response = requests.get(f"{API_PREFIX}/records?is_badcase=true&page_size=50", timeout=5)
        data = response.json()
        all_badcase = all(record["is_badcase"] == True for record in data["data"])
        passed = response.status_code == 200 and all_badcase
        log_test("TC006", "Badcase筛选（是）", passed, "" if passed else "存在非badcase记录")
    except Exception as e:
        log_test("TC006", "Badcase筛选（是）", False, str(e))

def test_badcase_filter_false():
    """TC007 - Badcase筛选（否）"""
    try:
        response = requests.get(f"{API_PREFIX}/records?is_badcase=false&page_size=50", timeout=5)
        data = response.json()
        all_not_badcase = all(record["is_badcase"] == False for record in data["data"])
        passed = response.status_code == 200 and all_not_badcase
        log_test("TC007", "Badcase筛选（否）", passed, "" if passed else "存在badcase记录")
    except Exception as e:
        log_test("TC007", "Badcase筛选（否）", False, str(e))

def test_product_filter():
    """TC008 - 产品筛选"""
    try:
        response = requests.get(f"{API_PREFIX}/records?product=healux&page_size=50", timeout=5)
        data = response.json()
        all_healux = all(record.get("product") == "healux" for record in data["data"])
        passed = response.status_code == 200 and all_healux
        log_test("TC008", "产品筛选", passed, "" if passed else "存在非healux产品")
    except Exception as e:
        log_test("TC008", "产品筛选", False, str(e))

def test_问题定位_filter():
    """TC009 - 问题定位筛选"""
    try:
        response = requests.get(f"{API_PREFIX}/records?问题定位=gpt&page_size=50", timeout=5)
        data = response.json()
        all_gpt = all(record.get("问题定位") == "gpt" for record in data["data"])
        passed = response.status_code == 200 and all_gpt
        log_test("TC009", "问题定位筛选", passed, "" if passed else "存在非gpt定位")
    except Exception as e:
        log_test("TC009", "问题定位筛选", False, str(e))

def test_multi_field_filter():
    """TC010 - 多字段组合筛选"""
    try:
        response = requests.get(f"{API_PREFIX}/records?is_badcase=true&product=healux&page_size=50", timeout=5)
        data = response.json()
        all_match = all(
            record["is_badcase"] == True and record.get("product") == "healux"
            for record in data["data"]
        )
        passed = response.status_code == 200 and all_match
        log_test("TC010", "多字段组合筛选", passed, "" if passed else "存在不符合条件的记录")
    except Exception as e:
        log_test("TC010", "多字段组合筛选", False, str(e))

def test_search_function():
    """TC011 - 搜索功能（订单ID）"""
    try:
        response = requests.get(f"{API_PREFIX}/records?search=1764&page_size=50", timeout=5)
        data = response.json()
        has_results = len(data["data"]) > 0
        passed = response.status_code == 200 and has_results
        log_test("TC011", "搜索功能", passed, "" if passed else "搜索无结果")
    except Exception as e:
        log_test("TC011", "搜索功能", False, str(e))

def test_stage_filter():
    """TC012 - 阶段筛选"""
    try:
        response = requests.get(f"{API_PREFIX}/records?stage=sft&page_size=50", timeout=5)
        data = response.json()
        all_sft = all(record.get("stage") == "sft" for record in data["data"])
        passed = response.status_code == 200 and all_sft
        log_test("TC012", "阶段筛选", passed, "" if passed else "存在非sft阶段")
    except Exception as e:
        log_test("TC012", "阶段筛选", False, str(e))

def test_empty_filter():
    """TC013 - 空值筛选"""
    try:
        response = requests.get(f"{API_PREFIX}/records?问题定位=&page_size=50", timeout=5)
        data = response.json()
        all_empty = all(record.get("问题定位", "") == "" for record in data["data"])
        passed = response.status_code == 200 and all_empty
        log_test("TC013", "空值筛选", passed, "" if passed else "存在非空值")
    except Exception as e:
        log_test("TC013", "空值筛选", False, str(e))

def test_advanced_equals():
    """TC014 - EQUALS操作符"""
    try:
        payload = {
            "conditions": [{"field": "product", "operator": "equals", "value": "healux"}],
            "logic": "and",
            "page": 1,
            "page_size": 50
        }
        response = requests.post(f"{API_PREFIX}/advanced-filter", json=payload, timeout=5)
        data = response.json()
        all_healux = all(record.get("product") == "healux" for record in data["data"])
        passed = response.status_code == 200 and all_healux
        log_test("TC014", "EQUALS操作符", passed)
    except Exception as e:
        log_test("TC014", "EQUALS操作符", False, str(e))

def test_advanced_not_equals():
    """TC015 - NOT_EQUALS操作符"""
    try:
        payload = {
            "conditions": [{"field": "product", "operator": "not_equals", "value": "healux"}],
            "logic": "and",
            "page": 1,
            "page_size": 50
        }
        response = requests.post(f"{API_PREFIX}/advanced-filter", json=payload, timeout=5)
        data = response.json()
        none_healux = all(record.get("product") != "healux" for record in data["data"])
        passed = response.status_code == 200 and none_healux
        log_test("TC015", "NOT_EQUALS操作符", passed)
    except Exception as e:
        log_test("TC015", "NOT_EQUALS操作符", False, str(e))

def test_advanced_contains():
    """TC016 - CONTAINS操作符"""
    try:
        payload = {
            "conditions": [{"field": "order_id", "operator": "contains", "value": "1764"}],
            "logic": "and",
            "page": 1,
            "page_size": 50
        }
        response = requests.post(f"{API_PREFIX}/advanced-filter", json=payload, timeout=5)
        data = response.json()
        all_contain = all("1764" in record.get("order_id", "") for record in data["data"])
        passed = response.status_code == 200 and all_contain
        log_test("TC016", "CONTAINS操作符", passed)
    except Exception as e:
        log_test("TC016", "CONTAINS操作符", False, str(e))

def test_advanced_not_contains():
    """TC017 - NOT_CONTAINS操作符"""
    try:
        payload = {
            "conditions": [{"field": "备注", "operator": "not_contains", "value": "test"}],
            "logic": "and",
            "page": 1,
            "page_size": 50
        }
        response = requests.post(f"{API_PREFIX}/advanced-filter", json=payload, timeout=5)
        data = response.json()
        none_contain = all("test" not in record.get("备注", "") for record in data["data"])
        passed = response.status_code == 200 and none_contain
        log_test("TC017", "NOT_CONTAINS操作符", passed)
    except Exception as e:
        log_test("TC017", "NOT_CONTAINS操作符", False, str(e))

def test_advanced_is_empty():
    """TC018 - IS_EMPTY操作符"""
    try:
        payload = {
            "conditions": [{"field": "问题定位", "operator": "is_empty"}],
            "logic": "and",
            "page": 1,
            "page_size": 50
        }
        response = requests.post(f"{API_PREFIX}/advanced-filter", json=payload, timeout=5)
        data = response.json()
        all_empty = all(not record.get("问题定位") for record in data["data"])
        passed = response.status_code == 200 and all_empty
        log_test("TC018", "IS_EMPTY操作符", passed)
    except Exception as e:
        log_test("TC018", "IS_EMPTY操作符", False, str(e))

def test_advanced_is_not_empty():
    """TC019 - IS_NOT_EMPTY操作符"""
    try:
        payload = {
            "conditions": [{"field": "问题定位", "operator": "is_not_empty"}],
            "logic": "and",
            "page": 1,
            "page_size": 50
        }
        response = requests.post(f"{API_PREFIX}/advanced-filter", json=payload, timeout=5)
        data = response.json()
        all_not_empty = all(record.get("问题定位") for record in data["data"])
        passed = response.status_code == 200 and all_not_empty
        log_test("TC019", "IS_NOT_EMPTY操作符", passed)
    except Exception as e:
        log_test("TC019", "IS_NOT_EMPTY操作符", False, str(e))

def test_advanced_and_logic():
    """TC020 - AND逻辑组合"""
    try:
        payload = {
            "conditions": [
                {"field": "is_badcase", "operator": "equals", "value": True},
                {"field": "product", "operator": "equals", "value": "healux"}
            ],
            "logic": "and",
            "page": 1,
            "page_size": 50
        }
        response = requests.post(f"{API_PREFIX}/advanced-filter", json=payload, timeout=5)
        data = response.json()
        all_match = all(
            record["is_badcase"] == True and record.get("product") == "healux"
            for record in data["data"]
        )
        passed = response.status_code == 200 and all_match
        log_test("TC020", "AND逻辑组合", passed)
    except Exception as e:
        log_test("TC020", "AND逻辑组合", False, str(e))

def test_advanced_or_logic():
    """TC021 - OR逻辑组合"""
    try:
        payload = {
            "conditions": [
                {"field": "product", "operator": "equals", "value": "healux"},
                {"field": "product", "operator": "equals", "value": "genescope"}
            ],
            "logic": "or",
            "page": 1,
            "page_size": 50
        }
        response = requests.post(f"{API_PREFIX}/advanced-filter", json=payload, timeout=5)
        data = response.json()
        all_match = all(
            record.get("product") in ["healux", "genescope"]
            for record in data["data"]
        )
        passed = response.status_code == 200 and all_match
        log_test("TC021", "OR逻辑组合", passed)
    except Exception as e:
        log_test("TC021", "OR逻辑组合", False, str(e))

def test_simple_group_by_product():
    """TC022 - 按产品分组"""
    try:
        response = requests.get(f"{API_PREFIX}/grouped?group_by=product", timeout=5)
        data = response.json()
        passed = (response.status_code == 200 and
                 "groups" in data and
                 len(data["groups"]) > 0)
        log_test("TC022", "按产品分组", passed)
    except Exception as e:
        log_test("TC022", "按产品分组", False, str(e))

def test_simple_group_by_问题定位():
    """TC023 - 按问题定位分组"""
    try:
        response = requests.get(f"{API_PREFIX}/grouped?group_by=问题定位", timeout=5)
        data = response.json()
        has_empty_group = any(g["group_value"] == "(空)" for g in data["groups"])
        passed = response.status_code == 200 and has_empty_group
        log_test("TC023", "按问题定位分组", passed, "" if passed else "未正确处理空值")
    except Exception as e:
        log_test("TC023", "按问题定位分组", False, str(e))

def test_group_with_filter():
    """TC024 - 分组+筛选组合"""
    try:
        response = requests.get(f"{API_PREFIX}/grouped?group_by=product&is_badcase=true", timeout=5)
        data = response.json()
        all_badcase = all(
            all(r["is_badcase"] == True for r in group["records"])
            for group in data["groups"]
        )
        passed = response.status_code == 200 and all_badcase
        log_test("TC024", "分组+筛选组合", passed)
    except Exception as e:
        log_test("TC024", "分组+筛选组合", False, str(e))

def test_group_with_sort():
    """TC025 - 分组+排序"""
    try:
        response = requests.get(f"{API_PREFIX}/grouped?group_by=product&sort_by=id&sort_order=asc", timeout=5)
        data = response.json()
        # 检查第一个分组内的记录是否按ID升序
        if data["groups"] and data["groups"][0]["records"]:
            records = data["groups"][0]["records"]
            sorted_correctly = all(
                records[i]["id"] <= records[i+1]["id"]
                for i in range(len(records)-1)
            )
        else:
            sorted_correctly = True
        passed = response.status_code == 200 and sorted_correctly
        log_test("TC025", "分组+排序", passed)
    except Exception as e:
        log_test("TC025", "分组+排序", False, str(e))

def test_multi_level_group_single():
    """TC026 - 单级分组（multi-level-group API）"""
    try:
        payload = {
            "group_configs": [{"field": "product", "order": "asc"}],
            "page": 1,
            "page_size": 50
        }
        response = requests.post(f"{API_PREFIX}/multi-level-group", json=payload, timeout=5)
        data = response.json()
        has_group_level = all("group_level_1" in record for record in data["data"])
        passed = response.status_code == 200 and has_group_level
        log_test("TC026", "单级分组", passed)
    except Exception as e:
        log_test("TC026", "单级分组", False, str(e))

def test_multi_level_group_two():
    """TC027 - 二级分组"""
    try:
        payload = {
            "group_configs": [
                {"field": "product", "order": "asc"},
                {"field": "问题定位", "order": "desc"}
            ],
            "page": 1,
            "page_size": 50
        }
        response = requests.post(f"{API_PREFIX}/multi-level-group", json=payload, timeout=5)
        data = response.json()
        has_both_levels = all(
            "group_level_1" in record and "group_level_2" in record
            for record in data["data"]
        )
        passed = response.status_code == 200 and has_both_levels
        log_test("TC027", "二级分组", passed)
    except Exception as e:
        log_test("TC027", "二级分组", False, str(e))

def test_multi_level_group_three():
    """TC028 - 三级分组"""
    try:
        payload = {
            "group_configs": [
                {"field": "product", "order": "asc"},
                {"field": "问题定位", "order": "asc"},
                {"field": "stage", "order": "desc"}
            ],
            "page": 1,
            "page_size": 50
        }
        response = requests.post(f"{API_PREFIX}/multi-level-group", json=payload, timeout=5)
        data = response.json()
        has_all_levels = all(
            "group_level_1" in record and
            "group_level_2" in record and
            "group_level_3" in record
            for record in data["data"]
        )
        passed = response.status_code == 200 and has_all_levels
        log_test("TC028", "三级分组", passed)
    except Exception as e:
        log_test("TC028", "三级分组", False, str(e))

def test_multi_level_group_pagination():
    """TC029 - 多级分组分页"""
    try:
        payload = {
            "group_configs": [{"field": "product", "order": "asc"}],
            "page": 2,
            "page_size": 20
        }
        response = requests.post(f"{API_PREFIX}/multi-level-group", json=payload, timeout=5)
        data = response.json()
        correct_page = data["page"] == 2 and len(data["data"]) <= 20
        passed = response.status_code == 200 and correct_page
        log_test("TC029", "多级分组分页", passed)
    except Exception as e:
        log_test("TC029", "多级分组分页", False, str(e))

def test_multi_level_group_sort_order():
    """TC030 - 多级分组排序验证"""
    try:
        payload = {
            "group_configs": [{"field": "product", "order": "asc"}],
            "page": 1,
            "page_size": 50
        }
        response = requests.post(f"{API_PREFIX}/multi-level-group", json=payload, timeout=5)
        data = response.json()
        # 验证第1级分组按升序排列
        products = [r["group_level_1"] for r in data["data"]]
        is_sorted = all(products[i] <= products[i+1] for i in range(len(products)-1))
        passed = response.status_code == 200 and is_sorted
        log_test("TC030", "多级分组排序验证", passed)
    except Exception as e:
        log_test("TC030", "多级分组排序验证", False, str(e))

def test_sort_ascending():
    """TC031 - 升序排序"""
    try:
        response = requests.get(f"{API_PREFIX}/records?sort_by=id&sort_order=asc&page_size=10", timeout=5)
        data = response.json()
        ids = [r["id"] for r in data["data"]]
        is_ascending = all(ids[i] <= ids[i+1] for i in range(len(ids)-1))
        passed = response.status_code == 200 and is_ascending
        log_test("TC031", "升序排序", passed)
    except Exception as e:
        log_test("TC031", "升序排序", False, str(e))

def test_sort_descending():
    """TC032 - 降序排序"""
    try:
        response = requests.get(f"{API_PREFIX}/records?sort_by=id&sort_order=desc&page_size=10", timeout=5)
        data = response.json()
        ids = [r["id"] for r in data["data"]]
        is_descending = all(ids[i] >= ids[i+1] for i in range(len(ids)-1))
        passed = response.status_code == 200 and is_descending
        log_test("TC032", "降序排序", passed)
    except Exception as e:
        log_test("TC032", "降序排序", False, str(e))

def test_pagination_boundary():
    """TC033 - 分页边界测试"""
    try:
        response = requests.get(f"{API_PREFIX}/records?page=999999&page_size=50", timeout=5)
        data = response.json()
        passed = response.status_code == 200 and len(data["data"]) == 0
        log_test("TC033", "分页边界测试", passed)
    except Exception as e:
        log_test("TC033", "分页边界测试", False, str(e))

def test_invalid_field_filter():
    """TC034 - 无效字段筛选"""
    try:
        response = requests.get(f"{API_PREFIX}/records?invalid_field=test&page_size=10", timeout=5)
        passed = response.status_code == 200
        log_test("TC034", "无效字段筛选", passed)
    except Exception as e:
        log_test("TC034", "无效字段筛选", False, str(e))

def test_large_page_size():
    """TC035 - 超大page_size"""
    try:
        response = requests.get(f"{API_PREFIX}/records?page_size=1000", timeout=5)
        data = response.json()
        # 检查是否被限制为500
        limited = len(data["data"]) <= 500
        passed = response.status_code == 200 and limited
        log_test("TC035", "超大page_size", passed, "" if passed else f"返回{len(data['data'])}条，未限制")
    except Exception as e:
        log_test("TC035", "超大page_size", False, str(e))

def generate_report():
    """生成测试报告"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    pass_rate = (test_results["passed"] / test_results["total"] * 100) if test_results["total"] > 0 else 0

    report = f"""
{'='*60}
JSONL数据分析系统 - API测试报告
{'='*60}
测试时间: {timestamp}
测试环境: {BASE_URL}

【测试摘要】
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
总测试用例: {test_results['total']}
通过: {test_results['passed']} ✅
失败: {test_results['failed']} ❌
通过率: {pass_rate:.1f}%

"""

    if test_results["failed"] > 0:
        report += "\n【失败用例详情】\n" + "━"*60 + "\n"
        for error in test_results["errors"]:
            report += f"❌ {error}\n"
    else:
        report += "🎉 所有测试用例均通过！\n"

    report += "\n" + "="*60 + "\n"

    return report

def main():
    """主测试函数"""
    print("\n" + "="*60)
    print("JSONL数据分析系统 - 后端API自动化测试")
    print("="*60 + "\n")
    print(f"测试目标: {BASE_URL}")
    print(f"开始时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

    print("【A. 基础功能测试】")
    test_health_check()
    test_get_statistics()
    test_get_field_stats()
    test_get_uploaded_files()
    test_basic_pagination()

    print("\n【B. 简单筛选测试】")
    test_badcase_filter_true()
    test_badcase_filter_false()
    test_product_filter()
    test_问题定位_filter()
    test_multi_field_filter()
    test_search_function()
    test_stage_filter()
    test_empty_filter()

    print("\n【C. 高级筛选测试】")
    test_advanced_equals()
    test_advanced_not_equals()
    test_advanced_contains()
    test_advanced_not_contains()
    test_advanced_is_empty()
    test_advanced_is_not_empty()
    test_advanced_and_logic()
    test_advanced_or_logic()

    print("\n【D. 简单分组测试】")
    test_simple_group_by_product()
    test_simple_group_by_问题定位()
    test_group_with_filter()
    test_group_with_sort()

    print("\n【E. 多级分组测试】")
    test_multi_level_group_single()
    test_multi_level_group_two()
    test_multi_level_group_three()
    test_multi_level_group_pagination()
    test_multi_level_group_sort_order()

    print("\n【F. 排序和分页测试】")
    test_sort_ascending()
    test_sort_descending()
    test_pagination_boundary()

    print("\n【G. 边界和异常测试】")
    test_invalid_field_filter()
    test_large_page_size()

    # 生成并打印报告
    report = generate_report()
    print(report)

    # 保存报告到文件
    report_path = "/data/wangjiahao/jsonlParse/tests/api_test_report.md"
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report)
    print(f"📄 测试报告已保存至: {report_path}\n")

    # 返回退出码
    return 0 if test_results["failed"] == 0 else 1

if __name__ == "__main__":
    sys.exit(main())

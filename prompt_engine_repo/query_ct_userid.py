"""
专门用于查询 ct-UserId 和 route_current_action_from 的脚本
"""

from t import query_with_jql
import json
import time

# 基础认证信息
credentials = {
    "userName": "lake_api_test.19f5a4.mp-service-account",
    "apiSecret": "5mSTudNTa2sa3k4V5hkDKgVevhcPOZnM",
}

project_id = "2850685"

# 方案1：查询所有属性的第一条记录，用于调试
print("=" * 70)
print("方案1：查询一条完整记录，查看所有属性")
print("=" * 70)

jql_script_full = """
function main() {
    return Events({
        from_date: '2025-08-01',
        to_date: '2025-08-02',
        event_selectors: [{event: "CreateOrderSuccess"}]
    })
    .groupBy([], function(events) {
        // 只返回第一条事件的完整属性
        var first = events[0];
        if (first) {
            return {
                properties: first.properties,
                property_keys: Object.keys(first.properties)
            };
        }
        return {};
    });
}
"""

jql_data_full = {
    "crediential": credentials,
    "query": {
        "projectId": project_id,
        "script": jql_script_full
    }
}

print("\n等待API速率限制恢复...")
time.sleep(10)

result_full = query_with_jql(jql_data_full)
if result_full:
    print(f"\n✓ 查询成功，返回 {len(result_full)} 条")
    print("\n完整数据:")
    print(json.dumps(result_full, indent=2, ensure_ascii=False)[:3000])

    # 保存完整结果
    with open("./tmp/mixpanel_full_properties.json", "w", encoding="utf-8") as f:
        json.dump(result_full, f, ensure_ascii=False, indent=2)
    print("\n✓ 完整属性已保存到: ./tmp/mixpanel_full_properties.json")
else:
    print("✗ 查询失败")

# 方案2：分组查询 ct-UserId
print("\n" + "=" * 70)
print("方案2：按 ct-UserId 分组查询")
print("=" * 70)

jql_script_grouped = """
function main() {
    return Events({
        from_date: '2025-08-01',
        to_date: '2025-08-02',
        event_selectors: [{event: "CreateOrderSuccess"}]
    })
    .groupBy(['properties.$user_id', 'properties.route_current_action_from'], mixpanel.reducer.count())
    .map(function(row) {
        return {
            'user_id': row.key[0],
            'route_current_action_from': row.key[1],
            'count': row.value
        };
    });
}
"""

jql_data_grouped = {
    "crediential": credentials,
    "query": {
        "projectId": project_id,
        "script": jql_script_grouped
    }
}

print("\n等待API速率限制恢复...")
time.sleep(10)

result_grouped = query_with_jql(jql_data_grouped)
if result_grouped:
    print(f"\n✓ 分组查询成功，返回 {len(result_grouped)} 条")
    print("\n前5条数据:")
    for i, item in enumerate(result_grouped[:5], 1):
        print(f"  [{i}] user_id: {item.get('user_id', 'N/A')}, route: {item.get('route_current_action_from', 'N/A')}, count: {item.get('count', 0)}")

    # 保存结果
    with open("./tmp/mixpanel_grouped_result.json", "w", encoding="utf-8") as f:
        json.dump(result_grouped, f, ensure_ascii=False, indent=2)
    print("\n✓ 分组数据已保存到: ./tmp/mixpanel_grouped_result.json")
else:
    print("✗ 分组查询失败")

print("\n" + "=" * 70)

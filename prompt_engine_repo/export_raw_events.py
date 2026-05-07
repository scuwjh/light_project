"""
使用 Export API 导出原始事件数据，然后提取 ct-UserId 字段
"""

import requests
import json
import base64
from datetime import datetime

# 配置
USER_NAME = "lake_api_test.19f5a4.mp-service-account"
API_SECRET = "5mSTudNTa2sa3k4V5hkDKgVevhcPOZnM"
PROJECT_ID = "2850685"
FROM_DATE = "2025-08-01"
TO_DATE = "2025-08-02"

# 生成认证token
def get_auth_token(user_name: str, api_secret: str) -> str:
    if not user_name or not api_secret:
        raise ValueError("userName and apiSecret are required")
    raw_token = f"{user_name}:{api_secret}"
    encoded_bytes = base64.b64encode(raw_token.encode("utf-8"))
    return encoded_bytes.decode("utf-8")

# Export API配置
EXPORT_URL = "https://data.mixpanel.com/api/2.0/export/"

token = get_auth_token(USER_NAME, API_SECRET)

params = {
    "project_id": PROJECT_ID,
    "from_date": FROM_DATE,
    "to_date": TO_DATE,
    "event": '["CreateOrderSuccess"]'  # 指定事件类型
}

headers = {
    "Authorization": f"Basic {token}",
}

print("=" * 70)
print("使用 Export API 导出原始事件数据")
print("=" * 70)
print(f"项目ID: {PROJECT_ID}")
print(f"时间范围: {FROM_DATE} ~ {TO_DATE}")
print(f"事件类型: CreateOrderSuccess")
print()

try:
    print("发送请求...")
    resp = requests.get(EXPORT_URL, params=params, headers=headers, timeout=120)
    resp.raise_for_status()

    # Export API 返回JSONL格式（每行一个JSON对象）
    events = []
    ct_userid_route_pairs = []

    print("解析响应数据...")
    for line_num, line in enumerate(resp.text.strip().split('\n'), 1):
        if not line.strip():
            continue

        try:
            event_data = json.loads(line)
            events.append(event_data)

            # 提取 ct-UserId 和 route_current_action_from
            properties = event_data.get('properties', {})

            # 尝试多种可能的字段名
            ct_user_id = (
                properties.get('ct-UserId') or
                properties.get('ct_UserId') or
                properties.get('ctUserId') or
                properties.get('$user_id') or
                event_data.get('distinct_id')
            )

            route = properties.get('route_current_action_from')

            ct_userid_route_pairs.append({
                'ct-UserId': ct_user_id,
                'route_current_action_from': route
            })

            if line_num <= 3:
                print(f"\n事件 {line_num}:")
                print(f"  distinct_id: {event_data.get('distinct_id')}")
                print(f"  ct-UserId: {ct_user_id}")
                print(f"  route: {route}")
                print(f"  所有属性键: {list(properties.keys())[:15]}")

        except json.JSONDecodeError as exc:
            print(f"警告: 第{line_num}行解析失败: {exc}")
            continue

    print(f"\n" + "=" * 70)
    print(f"✓ 导出完成！")
    print(f"✓ 总计 {len(events)} 条事件")
    print(f"=" * 70)

    # 保存完整事件数据
    with open("./tmp/mixpanel_export_raw_events.json", "w", encoding="utf-8") as f:
        json.dump(events, f, ensure_ascii=False, indent=2)
    print(f"\n✓ 完整事件数据已保存到: ./tmp/mixpanel_export_raw_events.json")

    # 保存提取的字段
    with open("./tmp/mixpanel_export_ct_userid_route.json", "w", encoding="utf-8") as f:
        json.dump(ct_userid_route_pairs, f, ensure_ascii=False, indent=2)
    print(f"✓ 提取的字段已保存到: ./tmp/mixpanel_export_ct_userid_route.json")

    # 统计信息
    non_null_ct_userid = sum(1 for item in ct_userid_route_pairs if item['ct-UserId'])
    non_null_route = sum(1 for item in ct_userid_route_pairs if item['route_current_action_from'])

    print(f"\n统计信息:")
    print(f"  - 有 ct-UserId 的记录: {non_null_ct_userid} ({non_null_ct_userid/len(events)*100:.1f}%)")
    print(f"  - 有 route 的记录: {non_null_route} ({non_null_route/len(events)*100:.1f}%)")

except requests.exceptions.RequestException as exc:
    print(f"✗ 请求失败: {exc}")
except Exception as exc:
    print(f"✗ 发生错误: {exc}")

print("\n" + "=" * 70)

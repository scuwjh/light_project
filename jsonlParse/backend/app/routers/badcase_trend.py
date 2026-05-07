from fastapi import APIRouter, Query, Body
from typing import Optional, Literal, List, Dict, Any
from datetime import datetime, timedelta
from collections import defaultdict

from app.utils import storage
from app.utils.advanced_filter import FilterCondition, AdvancedFilter, LogicOperator, MatchOperator

router = APIRouter()


@router.get("/badcase-trend")
def get_badcase_trend(
    granularity: Literal["day", "week"] = Query("day", description="Time granularity: day or week"),
    level: Literal["order", "context"] = Query("order", description="Statistics level: order (order level) or context (context level)"),
    upload_filename: Optional[str] = Query(None, description="File name filter"),
    group_by: Optional[str] = Query(None, description="分组字段（用于Multi-level grouping场景）"),
    # 简单筛选参数
    stage: Optional[str] = Query(None, description="stage filter"),
    product: Optional[str] = Query(None, description="product filter"),
    anno_by: Optional[str] = Query(None, description="annotator filter"),
    msg_idx: Optional[str] = Query(None, description="msg_idx filter"),
    is_es_order: Optional[bool] = Query(None, description="is es order"),
    ab_test_es_reply: Optional[str] = Query(None, description="ab_test_es_reply filter"),
    ab_test_reward: Optional[str] = Query(None, description="ab_test_reward filter"),
    order_date_start: Optional[str] = Query(None, description="订单start date"),
    order_date_end: Optional[str] = Query(None, description="订单end date"),
    anno_date_start: Optional[str] = Query(None, description="标注start date"),
    anno_date_end: Optional[str] = Query(None, description="标注end date"),
    search: Optional[str] = Query(None, description="Search keyword")
):
    """
    Get badcase rate trend

    level='order': 订单级badcase率 = containsbadcase的订单数 / 总订单数
    level='context': 上下文级badcase率 = containsbadcase的上下文数 / 总上下文数
                     (context = combination of order_id + msg_idx)

    group_by: If specified, group by this field and show multiple trend lines
    """
    # Load all records
    all_records = storage.load_records()

    # Apply filter conditions
    all_records = _apply_filters(
        all_records,
        upload_filename=upload_filename,
        stage=stage,
        product=product,
        anno_by=anno_by,
        msg_idx=msg_idx,
        is_es_order=is_es_order,
        ab_test_es_reply=ab_test_es_reply,
        ab_test_reward=ab_test_reward,
        order_date_start=order_date_start,
        order_date_end=order_date_end,
        anno_date_start=anno_date_start,
        anno_date_end=anno_date_end,
        search=search
    )

    # If group_by is not specified, return single trend line
    if not group_by:
        time_groups = _calculate_time_groups(all_records, level, granularity)
        result = _build_trend_data(time_groups)
        return {
            'granularity': granularity,
            'level': level,
            'grouped': False,
            'data': result
        }

    # If group_by is specified, group by this field and return multiple trend lines
    # Group records by grouping field
    group_records = defaultdict(list)
    for record in all_records:
        group_value = record.get(group_by)
        if group_value is None or group_value == '':
            group_value = '(空)'
        # Handle array type fields
        elif isinstance(group_value, list):
            group_value = ', '.join(str(v) for v in group_value) if group_value else '(空)'
        else:
            group_value = str(group_value)
        group_records[group_value].append(record)

    # Calculate trend data for each group
    series = []
    for group_value in sorted(group_records.keys()):
        records = group_records[group_value]
        time_groups = _calculate_time_groups(records, level, granularity)
        trend_data = _build_trend_data(time_groups)
        series.append({
            'group_value': group_value,
            'data': trend_data
        })

    return {
        'granularity': granularity,
        'level': level,
        'grouped': True,
        'group_by': group_by,
        'series': series
    }


def _calculate_time_groups(records: List[Dict], level: str, granularity: str) -> Dict:
    """计算时间分组数据"""
    if level == "order":
        # 订单级别统计
        time_groups = defaultdict(lambda: {'units': set(), 'badcase_units': set()})

        for record in records:
            order_date = record.get('order_date')
            if not order_date:
                continue

            order_id = record.get('order_id')
            if not order_id:
                continue

            # 计算时间键
            time_key = _calculate_time_key(order_date, granularity)
            if not time_key:
                continue

            # 记录该时间段的订单
            time_groups[time_key]['units'].add(order_id)

            # 如果是badcase，记录到badcase订单集合
            if record.get('is_badcase') == True:
                time_groups[time_key]['badcase_units'].add(order_id)

    else:  # level == "context"
        # 上下文级别统计 (order_id + msg_idx)
        time_groups = defaultdict(lambda: {'units': set(), 'badcase_units': set()})

        for record in records:
            order_date = record.get('order_date')
            if not order_date:
                continue

            order_id = record.get('order_id')
            msg_idx = record.get('msg_idx')
            if not order_id:
                continue

            # 构建上下文ID
            ctx_id = f"{order_id}_{msg_idx if msg_idx is not None else 'none'}"

            # 计算时间键
            time_key = _calculate_time_key(order_date, granularity)
            if not time_key:
                continue

            # 记录该时间段的上下文
            time_groups[time_key]['units'].add(ctx_id)

            # 如果是badcase，记录到badcase上下文集合
            if record.get('is_badcase') == True:
                time_groups[time_key]['badcase_units'].add(ctx_id)

    return time_groups


def _build_trend_data(time_groups: Dict) -> List[Dict]:
    """构建趋势数据"""
    result = []
    for time_key in sorted(time_groups.keys()):
        group = time_groups[time_key]
        total_units = len(group['units'])
        badcase_units = len(group['badcase_units'])

        badcase_rate = (badcase_units / total_units * 100) if total_units > 0 else 0

        result.append({
            'date': time_key,
            'total': total_units,
            'badcase': badcase_units,
            'badcase_rate': round(badcase_rate, 2)
        })

    return result


@router.post("/badcase-trend-advanced")
def get_badcase_trend_advanced(
    granularity: Literal["day", "week"] = Query("day", description="Time granularity: day or week"),
    level: Literal["order", "context"] = Query("order", description="Statistics level: order (order level) or context (context level)"),
    upload_filename: Optional[str] = Query(None, description="File name filter"),
    group_by: Optional[str] = Query(None, description="分组字段（用于Multi-level grouping场景）"),
    filter_config: Dict[str, Any] = Body(..., description="Advanced filter configuration")
):
    """
    Get badcase rate trend（支持高级筛选和分组）
    """
    # Load all records
    all_records = storage.load_records()

    # 按File name filter
    if upload_filename:
        all_records = [r for r in all_records if r.get('upload_filename') == upload_filename]

    # Apply advanced filter
    if filter_config and filter_config.get('conditions'):
        conditions = []
        for cond in filter_config['conditions']:
            conditions.append(FilterCondition(
                field=cond['field'],
                operator=MatchOperator(cond['operator']),
                value=cond.get('value')
            ))

        logic = LogicOperator(filter_config.get('logic', 'and'))
        advanced_filter = AdvancedFilter(conditions, logic)
        all_records = advanced_filter.filter_records(all_records)

    # If group_by is not specified, return single trend line
    if not group_by:
        time_groups = _calculate_time_groups(all_records, level, granularity)
        result = _build_trend_data(time_groups)
        return {
            'granularity': granularity,
            'level': level,
            'grouped': False,
            'data': result
        }

    # If group_by is specified, group by this field and return multiple trend lines
    group_records = defaultdict(list)
    for record in all_records:
        group_value = record.get(group_by)
        if group_value is None or group_value == '':
            group_value = '(空)'
        elif isinstance(group_value, list):
            group_value = ', '.join(str(v) for v in group_value) if group_value else '(空)'
        else:
            group_value = str(group_value)
        group_records[group_value].append(record)

    # Calculate trend data for each group
    series = []
    for group_value in sorted(group_records.keys()):
        records = group_records[group_value]
        time_groups = _calculate_time_groups(records, level, granularity)
        trend_data = _build_trend_data(time_groups)
        series.append({
            'group_value': group_value,
            'data': trend_data
        })

    return {
        'granularity': granularity,
        'level': level,
        'grouped': True,
        'group_by': group_by,
        'series': series
    }


def _apply_filters(records: List[Dict], **filters) -> List[Dict]:
    """应用简单筛选条件"""
    filtered = records

    # File name filter
    if filters.get('upload_filename'):
        filtered = [r for r in filtered if r.get('upload_filename') == filters['upload_filename']]

    # 字段精确匹配
    for field in ['stage', 'product', 'anno_by', 'ab_test_es_reply', 'ab_test_reward']:
        if filters.get(field):
            filtered = [r for r in filtered if r.get(field) == filters[field]]

    # msg_idx 筛选（支持字符串和数字）
    if filters.get('msg_idx') is not None:
        msg_idx_value = filters['msg_idx']
        filtered = [r for r in filtered if str(r.get('msg_idx')) == str(msg_idx_value)]

    # is_es_order 布尔筛选
    if filters.get('is_es_order') is not None:
        filtered = [r for r in filtered if r.get('is_es_order') == filters['is_es_order']]

    # 日期范围筛选
    if filters.get('order_date_start'):
        filtered = [r for r in filtered if r.get('order_date', '') >= filters['order_date_start']]
    if filters.get('order_date_end'):
        filtered = [r for r in filtered if r.get('order_date', '') <= filters['order_date_end']]

    if filters.get('anno_date_start'):
        filtered = [r for r in filtered if r.get('anno_date', '') >= filters['anno_date_start']]
    if filters.get('anno_date_end'):
        filtered = [r for r in filtered if r.get('anno_date', '') <= filters['anno_date_end']]

    # Search keyword（在多个字段中搜索）
    if filters.get('search'):
        search_term = filters['search'].lower()
        search_fields = ['order_id', 'conv_id', '备注']
        filtered = [
            r for r in filtered
            if any(search_term in str(r.get(field, '')).lower() for field in search_fields)
        ]

    return filtered


def _calculate_time_key(order_date: str, granularity: str) -> Optional[str]:
    """计算时间键"""
    if granularity == "day":
        return order_date  # YYYY-MM-DD
    else:  # week
        # 计算所属周（ISO周，周一为第一天）
        try:
            date_obj = datetime.strptime(order_date, '%Y-%m-%d')
            # 获取该日期所在周的周一
            week_start = date_obj - timedelta(days=date_obj.weekday())
            return week_start.strftime('%Y-%m-%d')
        except:
            return None

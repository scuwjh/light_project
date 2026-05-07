from fastapi import APIRouter, Query, Body
from typing import Optional, List, Dict, Any
from collections import Counter

from app.utils import storage
from app.utils.advanced_filter import FilterCondition, AdvancedFilter, LogicOperator, MatchOperator

router = APIRouter()


@router.get("/field-distribution")
def get_field_distribution(
    field: str = Query(..., description="统计的字段名：问题定位、问题类型、stage"),
    level: str = Query("context", description="Statistics level: order (order level) or context (context level)"),
    upload_filename: Optional[str] = Query(None, description="File name filter"),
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
    获取字段分布统计（占比）

    返回指定字段的值分布及其占比
    支持订单级和上下文级统计
    包含空值统计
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

    # 根据level参数统计字段分布
    field_values = []
    null_count = 0  # 空值计数

    if level == "order":
        # 订单级统计：按order_id分组，每个订单只统计一次
        order_field_values = {}  # order_id -> set of field values
        order_has_null = set()  # 记录有空值字段的order_id

        for record in all_records:
            order_id = record.get('order_id')
            if not order_id:
                continue

            value = record.get(field)
            if value is not None and value != '':
                if order_id not in order_field_values:
                    order_field_values[order_id] = set()

                # Handle array type fields
                if isinstance(value, list):
                    order_field_values[order_id].update(value)
                else:
                    order_field_values[order_id].add(str(value))
            else:
                # 记录该订单的字段为空
                order_has_null.add(order_id)

        # 展开所有订单的字段值
        for order_values in order_field_values.values():
            field_values.extend(order_values)

        # 空值数量 = 有空值的订单数
        null_count = len(order_has_null)
    else:
        # 上下文级统计：直接统计所有记录
        for record in all_records:
            value = record.get(field)
            if value is not None and value != '':
                # Handle array type fields
                if isinstance(value, list):
                    field_values.extend(value)
                else:
                    field_values.append(str(value))
            else:
                null_count += 1

    # 计数
    counter = Counter(field_values)
    total = len(field_values) + null_count

    # 构建结果
    result = []
    for value, count in counter.most_common():
        percentage = (count / total * 100) if total > 0 else 0
        result.append({
            'name': value,
            'count': count,
            'percentage': round(percentage, 2)
        })

    # 添加空值统计
    if null_count > 0:
        percentage = (null_count / total * 100) if total > 0 else 0
        result.append({
            'name': '(空值)',
            'count': null_count,
            'percentage': round(percentage, 2)
        })

    return {
        'field': field,
        'level': level,
        'total': total,
        'data': result
    }


@router.post("/field-distribution-advanced")
def get_field_distribution_advanced(
    field: str = Query(..., description="统计的字段名：问题定位、问题类型、stage"),
    level: str = Query("context", description="Statistics level: order (order level) or context (context level)"),
    upload_filename: Optional[str] = Query(None, description="File name filter"),
    filter_config: Dict[str, Any] = Body(..., description="Advanced filter configuration")
):
    """
    获取字段分布统计（支持高级筛选）
    支持订单级和上下文级统计
    包含空值统计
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

    # 根据level参数统计字段分布
    field_values = []
    null_count = 0  # 空值计数

    if level == "order":
        # 订单级统计：按order_id分组，每个订单只统计一次
        order_field_values = {}  # order_id -> set of field values
        order_has_null = set()  # 记录有空值字段的order_id

        for record in all_records:
            order_id = record.get('order_id')
            if not order_id:
                continue

            value = record.get(field)
            if value is not None and value != '':
                if order_id not in order_field_values:
                    order_field_values[order_id] = set()

                # Handle array type fields
                if isinstance(value, list):
                    order_field_values[order_id].update(value)
                else:
                    order_field_values[order_id].add(str(value))
            else:
                # 记录该订单的字段为空
                order_has_null.add(order_id)

        # 展开所有订单的字段值
        for order_values in order_field_values.values():
            field_values.extend(order_values)

        # 空值数量 = 有空值的订单数
        null_count = len(order_has_null)
    else:
        # 上下文级统计：直接统计所有记录
        for record in all_records:
            value = record.get(field)
            if value is not None and value != '':
                # Handle array type fields
                if isinstance(value, list):
                    field_values.extend(value)
                else:
                    field_values.append(str(value))
            else:
                null_count += 1

    # 计数
    counter = Counter(field_values)
    total = len(field_values) + null_count

    # 构建结果
    result = []
    for value, count in counter.most_common():
        percentage = (count / total * 100) if total > 0 else 0
        result.append({
            'name': value,
            'count': count,
            'percentage': round(percentage, 2)
        })

    # 添加空值统计
    if null_count > 0:
        percentage = (null_count / total * 100) if total > 0 else 0
        result.append({
            'name': '(空值)',
            'count': null_count,
            'percentage': round(percentage, 2)
        })

    return {
        'field': field,
        'level': level,
        'total': total,
        'data': result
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

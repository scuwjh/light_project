from fastapi import APIRouter, Query, Body
from typing import Optional, List, Dict, Any
from collections import defaultdict, Counter

from app.utils import storage
from app.utils.advanced_filter import FilterCondition, AdvancedFilter, LogicOperator, MatchOperator

router = APIRouter()


@router.post("/order-check")
def get_order_check_report(
    order_date_start: str = Query(..., description="订单start date"),
    order_date_end: str = Query(..., description="订单end date"),
    product: Optional[str] = Query(None, description="Product filter"),
    filter_config: Optional[Dict[str, Any]] = Body(None, description="Advanced filter configuration")
):
    """
    Get order check report

    Return order check statistics within specified date range
    """
    # Load all records
    all_records = storage.load_records()

    # Filter by date range
    filtered_records = [
        r for r in all_records
        if r.get('order_date', '') >= order_date_start
        and r.get('order_date', '') <= order_date_end
    ]

    # 按Product filter（如果指定了产品）
    if product and product != '总订单':
        filtered_records = [r for r in filtered_records if r.get('product') == product]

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
        filtered_records = advanced_filter.filter_records(filtered_records)

    # Group by order
    orders = defaultdict(list)
    for record in filtered_records:
        order_id = record.get('order_id')
        if order_id:
            orders[order_id].append(record)

    # Count total orders
    total_orders = len(orders)

    # 统计containsbadcase的订单
    badcase_orders = {}
    for order_id, records in orders.items():
        # Check if order contains badcase
        has_badcase = any(r.get('is_badcase') == True for r in records)
        if has_badcase:
            badcase_orders[order_id] = records

    total_badcase_orders = len(badcase_orders)

    # Categorize statistics (each order can only belong to one category)
    es_interpretation_errors = {}  # ES interpretation errors
    process_errors = {}  # Process errors
    other_errors = {}  # Other issues

    for order_id, records in badcase_orders.items():
        # Get badcase records
        badcase_records = [r for r in records if r.get('is_badcase') == True]

        # Collect all badcase information for this order
        order_issues = []
        has_interpretation_stage = False
        has_process_stage = False

        for record in badcase_records:
            stage = record.get('stage', '')
            problem_location = record.get('问题定位', '')
            problem_types = record.get('问题类型', [])
            model_id = record.get('model_id', '')
            remark = record.get('备注', '')

            order_issues.append({
                'stage': stage,
                'problem_types': problem_types if isinstance(problem_types, list) else [problem_types] if problem_types else [],
                'problem_location': problem_location,
                'model_id': model_id,
                'remark': remark
            })

            # 标记该订单contains的阶段类型
            if stage == '解读':
                has_interpretation_stage = True
            elif stage == '走流程':
                has_process_stage = True

        # 根据阶段将订单分类（订单可以同时出现在多个分类中）
        # 如果订单contains解读阶段的错误，加入ES interpretation errors
        if has_interpretation_stage:
            es_interpretation_errors[order_id] = [
                {
                    'problem_types': issue['problem_types'],
                    'problem_location': issue['problem_location'],
                    'model_id': issue['model_id'],
                    'remark': issue['remark']
                }
                for issue in order_issues if issue['stage'] == '解读'
            ]

        # 如果订单contains走流程阶段的错误，加入Process errors
        if has_process_stage:
            process_errors[order_id] = [
                {
                    'problem_types': issue['problem_types'],
                    'problem_location': issue['problem_location'],
                    'model_id': issue['model_id'],
                    'remark': issue['remark']
                }
                for issue in order_issues if issue['stage'] == '走流程'
            ]

        # 如果订单既没有解读也没有走流程阶段的错误，归入Other issues
        if not has_interpretation_stage and not has_process_stage:
            other_errors[order_id] = [
                {
                    'problem_types': issue['problem_types'],
                    'problem_location': issue['problem_location'],
                    'model_id': issue['model_id'],
                    'remark': issue['remark']
                }
                for issue in order_issues
            ]

    # 统计问题类型
    def aggregate_problem_types(error_dict):
        """聚合问题类型统计（按订单数量统计）"""
        type_stats = defaultdict(lambda: {'orders': set(), 'reasons': Counter()})

        # 按订单统计，每个订单只计数一次
        for order_id, issues in error_dict.items():
            # 收集该订单的所有问题类型和原因
            order_problem_types = set()
            order_reasons = defaultdict(set)

            for issue in issues:
                problem_types = issue['problem_types']
                reason = f"{issue['problem_location']}+{issue['model_id']}"

                if problem_types:
                    for ptype in problem_types:
                        if ptype:
                            order_problem_types.add(ptype)
                            order_reasons[ptype].add(reason)
                else:
                    # 没有问题类型，使用备注
                    remark = issue['remark'] or '无'
                    order_problem_types.add(remark)
                    order_reasons[remark].add(reason)

            # 为该订单的每个问题类型计数（每个订单只计数一次）
            for ptype in order_problem_types:
                type_stats[ptype]['orders'].add(order_id)
                for reason in order_reasons[ptype]:
                    type_stats[ptype]['reasons'][reason] += 1

        # 转换为列表格式
        result = []
        for ptype, data in type_stats.items():
            reasons = [{'reason': r, 'count': c} for r, c in data['reasons'].items()]
            result.append({
                'problem_type': ptype,
                'count': len(data['orders']),  # 订单数量
                'reasons': reasons
            })

        return sorted(result, key=lambda x: x['count'], reverse=True)

    # 生成报告
    report = {
        'date_range': {
            'start': order_date_start,
            'end': order_date_end
        },
        'summary': {
            'total_orders': total_orders,
            'total_badcase_orders': total_badcase_orders,
            'badcase_rate': round(total_badcase_orders / total_orders * 100, 2) if total_orders > 0 else 0
        },
        'es_interpretation_errors': {
            'count': len(es_interpretation_errors),
            'percentage': round(len(es_interpretation_errors) / total_orders * 100, 2) if total_orders > 0 else 0,
            'details': aggregate_problem_types(es_interpretation_errors)
        },
        'process_errors': {
            'count': len(process_errors),
            'percentage': round(len(process_errors) / total_orders * 100, 2) if total_orders > 0 else 0,
            'details': aggregate_problem_types(process_errors)
        },
        'other_errors': {
            'count': len(other_errors),
            'percentage': round(len(other_errors) / total_orders * 100, 2) if total_orders > 0 else 0,
            'details': aggregate_problem_types(other_errors)
        }
    }

    return report

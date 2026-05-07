from typing import List, Dict, Any, Optional
from enum import Enum


class MatchOperator(str, Enum):
    """Match operators for filtering"""
    EQUALS = "equals"  # equals
    NOT_EQUALS = "not_equals"  # not equals
    CONTAINS = "contains"  # contains
    NOT_CONTAINS = "not_contains"  # does not contain
    IS_EMPTY = "is_empty"  # is empty
    IS_NOT_EMPTY = "is_not_empty"  # is not empty


class LogicOperator(str, Enum):
    """Logic operators for combining conditions"""
    AND = "and"  # meet all conditions
    OR = "or"  # meet any condition


class FilterCondition:
    """Single filter condition"""
    def __init__(self, field: str, operator: MatchOperator, value: Any = None):
        self.field = field
        self.operator = operator
        self.value = value

    def match(self, record: Dict[str, Any]) -> bool:
        """Check if record matches this condition"""
        # Handle date range fields
        if self.field.endswith('_start') or self.field.endswith('_end'):
            # Extract actual field name (remove _start or _end suffix)
            if self.field.endswith('_start'):
                actual_field = self.field[:-6]  # remove '_start'
                is_start = True
            else:
                actual_field = self.field[:-4]  # remove '_end'
                is_start = False

            # Only process date fields
            if actual_field in ['order_date', 'anno_date']:
                field_value = record.get(actual_field)
                if field_value is None or field_value == '':
                    return False

                # Date range comparison
                if is_start:
                    # _start: record date >= start date
                    return field_value >= self.value
                else:
                    # _end: record date <= end date
                    return field_value <= self.value

        # Normal field processing
        field_value = record.get(self.field)

        if self.operator == MatchOperator.IS_EMPTY:
            return field_value is None or field_value == '' or (isinstance(field_value, list) and len(field_value) == 0)

        if self.operator == MatchOperator.IS_NOT_EMPTY:
            return not (field_value is None or field_value == '' or (isinstance(field_value, list) and len(field_value) == 0))

        # Other operators require a value
        if self.operator == MatchOperator.EQUALS:
            # Special handling: if value is __EMPTY__ or (empty), filter for empty values
            if self.value == "__EMPTY__" or self.value == "(空)":
                return field_value is None or field_value == '' or (isinstance(field_value, list) and len(field_value) == 0)

            # Handle array fields: check if value is in array
            if isinstance(field_value, list):
                return str(self.value) in [str(item) for item in field_value]
            # Handle regular fields
            return str(field_value) == str(self.value) if field_value is not None and self.value is not None else field_value == self.value

        if self.operator == MatchOperator.NOT_EQUALS:
            # Special handling: if value is __EMPTY__ or (empty), filter for non-empty values
            if self.value == "__EMPTY__" or self.value == "(空)":
                return not (field_value is None or field_value == '' or (isinstance(field_value, list) and len(field_value) == 0))

            # Handle array fields: check if value is not in array
            if isinstance(field_value, list):
                return str(self.value) not in [str(item) for item in field_value]
            # Handle regular fields
            return str(field_value) != str(self.value) if field_value is not None and self.value is not None else field_value != self.value

        if self.operator == MatchOperator.CONTAINS:
            # Handle multiple values (self.value is array): any match is ok (OR logic)
            if isinstance(self.value, list):
                for search_val in self.value:
                    # Special handling: if multi-select value includes __EMPTY__ or (empty), check if field is empty
                    if search_val == "__EMPTY__" or search_val == "(空)":
                        if field_value is None or field_value == '' or (isinstance(field_value, list) and len(field_value) == 0):
                            return True
                        continue  # Skip empty check, continue checking other values

                    # If field is empty, cannot contain non-empty values
                    if field_value is None or field_value == '' or (isinstance(field_value, list) and len(field_value) == 0):
                        continue

                    # Handle array fields
                    if isinstance(field_value, list):
                        if any(str(search_val).lower() in str(item).lower() for item in field_value):
                            return True
                    # Handle string fields
                    elif str(search_val).lower() in str(field_value).lower():
                        return True
                return False

            # Handle single value
            # Special handling: if value is __EMPTY__ or (empty), filter for empty values
            if self.value == "__EMPTY__" or self.value == "(空)":
                return field_value is None or field_value == '' or (isinstance(field_value, list) and len(field_value) == 0)

            # If field is empty, cannot contain any non-empty values
            if field_value is None or field_value == '' or (isinstance(field_value, list) and len(field_value) == 0):
                return False

            # Handle array fields
            if isinstance(field_value, list):
                return any(str(self.value).lower() in str(item).lower() for item in field_value)
            # Handle string fields
            return str(self.value).lower() in str(field_value).lower()

        if self.operator == MatchOperator.NOT_CONTAINS:
            # Handle multiple values (self.value is array): all values must not match to return True (AND logic)
            if isinstance(self.value, list):
                for search_val in self.value:
                    # 特殊处理：如果多选值中contains __EMPTY__ 或 (空)，检查字段是否is empty
                    if search_val == "__EMPTY__" or search_val == "(空)":
                        if field_value is None or field_value == '' or (isinstance(field_value, list) and len(field_value) == 0):
                            return False  # 字段is empty，不满足"不contains空值"
                        continue  # Skip empty check, continue checking other values

                    # 如果字段is empty，不contains任何非空值
                    if field_value is None or field_value == '' or (isinstance(field_value, list) and len(field_value) == 0):
                        continue

                    # Handle array fields
                    if isinstance(field_value, list):
                        if any(str(search_val).lower() in str(item).lower() for item in field_value):
                            return False
                    # Handle string fields
                    elif str(search_val).lower() in str(field_value).lower():
                        return False
                return True

            # Handle single value
            # Special handling: if value is __EMPTY__ or (empty), filter for non-empty values
            if self.value == "__EMPTY__" or self.value == "(空)":
                return not (field_value is None or field_value == '' or (isinstance(field_value, list) and len(field_value) == 0))

            # 如果字段is empty，不contains任何非空值（满足"不contains"条件）
            if field_value is None or field_value == '' or (isinstance(field_value, list) and len(field_value) == 0):
                return True

            # Handle array fields
            if isinstance(field_value, list):
                return not any(str(self.value).lower() in str(item).lower() for item in field_value)
            # Handle string fields
            return str(self.value).lower() not in str(field_value).lower()

        return False


class AdvancedFilter:
    """Advanced filter"""
    def __init__(self, conditions: List[FilterCondition], logic: LogicOperator = LogicOperator.AND):
        self.conditions = conditions
        self.logic = logic

    def filter_records(self, records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Filter records"""
        if not self.conditions:
            return records

        filtered = []
        for record in records:
            if self.logic == LogicOperator.AND:
                # All conditions satisfied
                if all(condition.match(record) for condition in self.conditions):
                    filtered.append(record)
            else:  # OR
                # Any condition satisfied
                if any(condition.match(record) for condition in self.conditions):
                    filtered.append(record)

        return filtered


class GroupConfig:
    """Group configuration"""
    def __init__(self, field: str, order: str = 'asc'):
        self.field = field
        self.order = order  # 'asc' or 'desc'


class MultiLevelGrouper:
    """Multi-level grouper"""
    def __init__(self, group_configs: List[GroupConfig]):
        self.group_configs = group_configs[:3]  # 最多3级

    def group_records(self, records: List[Dict[str, Any]], page: int = 1, page_size: int = 50) -> Dict[str, Any]:
        """Multi-level grouping"""
        if not self.group_configs:
            # No grouping, return with pagination
            total = len(records)
            start = (page - 1) * page_size
            end = start + page_size
            return {
                'total': total,
                'page': page,
                'page_size': page_size,
                'data': records[start:end],
                'grouped': False
            }

        # 执行Multi-level grouping
        grouped_data = self._recursive_group(records, 0)

        # Flatten grouped data for pagination
        flat_data = self._flatten_groups(grouped_data)

        # Extract all group values (for frontend dropdowns)
        level1_values = set()
        level2_values = set()
        level3_values = set()

        for record in flat_data:
            if record.get('group_level_1'):
                level1_values.add(str(record['group_level_1']))
            if record.get('group_level_2'):
                level2_values.add(str(record['group_level_2']))
            if record.get('group_level_3'):
                level3_values.add(str(record['group_level_3']))

        # Pagination
        total = len(flat_data)
        start = (page - 1) * page_size
        end = start + page_size
        paginated_data = flat_data[start:end]

        return {
            'total': total,
            'page': page,
            'page_size': page_size,
            'data': paginated_data,
            'grouped': True,
            'group_levels': len(self.group_configs),
            'group_fields': [gc.field for gc in self.group_configs],
            'available_values': {
                'level_1': sorted(list(level1_values)) if level1_values else [],
                'level_2': sorted(list(level2_values)) if level2_values else [],
                'level_3': sorted(list(level3_values)) if level3_values else []
            }
        }

    def _recursive_group(self, records: List[Dict[str, Any]], level: int) -> List[Dict[str, Any]]:
        """Recursive grouping"""
        if level >= len(self.group_configs):
            return records

        config = self.group_configs[level]
        from collections import defaultdict
        groups = defaultdict(list)

        # Group by current level field
        for record in records:
            group_value = record.get(config.field)
            if group_value is None or group_value == '':
                group_value = '(空)'
            # Handle list values (convert to string for hashability)
            elif isinstance(group_value, list):
                group_value = ', '.join(str(v) for v in group_value) if group_value else '(空)'
            groups[group_value].append(record)

        # Sort groups
        sorted_groups = sorted(groups.items(), reverse=(config.order == 'desc'))

        # Build grouping result
        result = []
        for group_value, group_records in sorted_groups:
            # If there's next level grouping, process recursively
            if level + 1 < len(self.group_configs):
                sub_groups = self._recursive_group(group_records, level + 1)
                result.append({
                    f'group_level_{level + 1}': str(group_value),
                    'count': len(group_records),
                    'sub_groups': sub_groups
                })
            else:
                # Last level, return records directly
                result.append({
                    f'group_level_{level + 1}': str(group_value),
                    'count': len(group_records),
                    'records': group_records
                })

        return result

    def _flatten_groups(self, grouped_data: List[Dict[str, Any]], prefix: str = '') -> List[Dict[str, Any]]:
        """展平分组数据用于Pagination"""
        flat = []
        for group in grouped_data:
            group_info = {k: v for k, v in group.items() if k not in ['sub_groups', 'records']}

            if 'records' in group:
                # Last level, add all records
                for record in group['records']:
                    flat.append({
                        **group_info,
                        **record
                    })
            elif 'sub_groups' in group:
                # Has sub-groups, flatten recursively
                sub_flat = self._flatten_groups(group['sub_groups'])
                for item in sub_flat:
                    flat.append({
                        **group_info,
                        **item
                    })

        return flat

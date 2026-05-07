#!/usr/bin/env python3
"""
Script to replace Chinese comments with English translations in backend code
"""

import os
import re

# Translation mappings from Chinese to English
TRANSLATIONS = {
    # Common phrases
    "匹配操作符": "Match operators for filtering",
    "等于": "equals",
    "不等于": "not equals",
    "包含": "contains",
    "不包含": "does not contain",
    "为空": "is empty",
    "不为空": "is not empty",
    "逻辑操作符": "Logic operators for combining conditions",
    "满足所有条件": "meet all conditions",
    "满足任一条件": "meet any condition",
    "单个筛选条件": "Single filter condition",
    "判断记录是否匹配该条件": "Check if record matches this condition",
    "处理日期范围字段": "Handle date range fields",
    "提取实际字段名（去掉_start或_end后缀）": "Extract actual field name (remove _start or _end suffix)",
    "去掉": "remove",
    "只处理日期字段": "Only process date fields",
    "日期范围比较": "Date range comparison",
    "记录日期": "record date",
    "开始日期": "start date",
    "结束日期": "end date",
    "正常字段处理": "Normal field processing",
    "其他操作符需要有值": "Other operators require a value",
    "特殊处理：如果值是 __EMPTY__ 或 (空)，表示筛选空值": "Special handling: if value is __EMPTY__ or (empty), filter for empty values",
    "特殊处理：如果值是 __EMPTY__ 或 (空)，表示筛选非空值": "Special handling: if value is __EMPTY__ or (empty), filter for non-empty values",
    "处理数组字段：检查值是否在数组中": "Handle array fields: check if value is in array",
    "处理数组字段：检查值是否不在数组中": "Handle array fields: check if value is not in array",
    "处理普通字段": "Handle regular fields",
    "处理多选值（self.value是数组）：任一值匹配即可（OR逻辑）": "Handle multiple values (self.value is array): any match is ok (OR logic)",
    "处理多选值（self.value是数组）：所有值都不匹配才返回True（AND逻辑）": "Handle multiple values (self.value is array): all values must not match to return True (AND logic)",
    "特殊处理：如果多选值中包含 __EMPTY__ 或 (空)，检查字段是否为空": "Special handling: if multi-select value includes __EMPTY__ or (empty), check if field is empty",
    "跳过空值检查，继续检查其他值": "Skip empty check, continue checking other values",
    "如果字段为空，不能包含非空值": "If field is empty, cannot contain non-empty values",
    "如果字段为空，不能包含任何非空值": "If field is empty, cannot contain any non-empty values",
    "如果字段为空，不包含任何非空值（满足\"不包含\"条件）": "If field is empty, does not contain any non-empty values (meets 'not contains' condition)",
    "处理数组字段": "Handle array fields",
    "处理字符串字段": "Handle string fields",
    "处理单个值": "Handle single value",
    "高级筛选器": "Advanced filter",
    "筛选记录": "Filter records",
    "所有条件都满足": "All conditions satisfied",
    "任一条件满足": "Any condition satisfied",
    "分组配置": "Group configuration",
    "多级分组器": "Multi-level grouper",
    "多级分组": "Multi-level grouping",
    "无分组，直接分页返回": "No grouping, return with pagination",
    "执行多级分组": "Execute multi-level grouping",
    "展平分组数据以支持分页": "Flatten grouped data for pagination",
    "提取所有分组值（用于前端下拉框）": "Extract all group values (for frontend dropdowns)",
    "分页": "Pagination",
    "递归分组": "Recursive grouping",
    "按当前级别字段分组": "Group by current level field",
    "排序分组": "Sort groups",
    "构建分组结果": "Build grouping result",
    "如果还有下一级分组，递归处理": "If there's next level grouping, process recursively",
    "最后一级，直接返回记录": "Last level, return records directly",
    "展平分组数据用于分页": "Flatten grouped data for pagination",
    "最后一级，添加所有记录": "Last level, add all records",
    "还有子分组，递归展平": "Has sub-groups, flatten recursively",

    # Query parameter descriptions
    "时间粒度：day 或 week": "Time granularity: day or week",
    "统计级别：order(订单级) 或 context(上下文级)": "Statistics level: order (order level) or context (context level)",
    "文件名筛选": "File name filter",
    "分组字段（用于多级分组场景）": "Group field (for multi-level grouping scenarios)",
    "stage筛选": "stage filter",
    "product筛选": "product filter",
    "标注人筛选": "annotator filter",
    "msg_idx筛选": "msg_idx filter",
    "是否es订单": "is es order",
    "ab_test_es_reply筛选": "ab_test_es_reply filter",
    "ab_test_reward筛选": "ab_test_reward filter",
    "订单开始日期": "Order start date",
    "订单结束日期": "Order end date",
    "标注开始日期": "Annotation start date",
    "标注结束日期": "Annotation end date",
    "搜索关键词": "Search keyword",
    "产品筛选": "Product filter",
    "高级筛选配置": "Advanced filter configuration",

    # Docstrings
    "获取badcase率趋势": "Get badcase rate trend",
    "订单级badcase率 = 包含badcase的订单数 / 总订单数": "Order-level badcase rate = orders with badcase / total orders",
    "上下文级badcase率 = 包含badcase的上下文数 / 总上下文数": "Context-level badcase rate = contexts with badcase / total contexts",
    "上下文 = order_id + msg_idx 的组合": "context = combination of order_id + msg_idx",
    "如果指定，则按该字段分组显示多条趋势线": "If specified, group by this field and show multiple trend lines",
    "加载所有记录": "Load all records",
    "应用筛选条件": "Apply filter conditions",
    "如果没有指定group_by，返回单条趋势线": "If group_by is not specified, return single trend line",
    "如果指定group_by，按该字段分组返回多条趋势线": "If group_by is specified, group by this field and return multiple trend lines",
    "按分组字段分组记录": "Group records by grouping field",
    "处理数组类型字段": "Handle array type fields",
    "为每个分组计算趋势数据": "Calculate trend data for each group",
    "获取订单检查报告": "Get order check report",
    "返回指定日期范围内的订单检查统计信息": "Return order check statistics within specified date range",
    "按日期范围筛选": "Filter by date range",
    "按产品筛选（如果指定了产品）": "Filter by product (if product is specified)",
    "应用高级筛选": "Apply advanced filter",
    "按订单分组": "Group by order",
    "统计订单总数": "Count total orders",
    "统计包含badcase的订单": "Count orders with badcase",
    "检查订单中是否有badcase": "Check if order contains badcase",
    "分类统计（每个订单只能属于一个分类）": "Categorize statistics (each order can only belong to one category)",
    "ES解读错误": "ES interpretation errors",
    "走流程错误": "Process errors",
    "其他问题": "Other issues",
    "获取badcase记录": "Get badcase records",
    "收集该订单所有badcase信息": "Collect all badcase information for this order",
    "标记该订单包含的阶段类型": "Mark the stage types included in this order",

    # Startup/migration
    "应用启动时执行的初始化任务": "Initialize tasks to run on application startup",
    "执行数据迁移：为现有文件创建元数据": "Execute data migration: create metadata for existing files",
    "迁移现有文件：扫描uploads目录，为没有元数据的文件创建元数据": "Migrate existing files: scan uploads directory and create metadata for files without metadata",
    "确保uploads目录存在": "Ensure uploads directory exists",
    "获取已有的元数据": "Get existing metadata",
    "扫描uploads目录": "Scan uploads directory",
    "为没有元数据的文件创建元数据": "Create metadata for files without metadata",
    "从storage获取记录数": "Get record count from storage",
    "创建元数据": "Create metadata",

    # Schema docstrings
    "预设ID，如果提供则从预设加载筛选条件": "Preset ID, if provided load filter conditions from preset",
    "单个筛选条件请求": "Single filter condition request",
    "高级筛选请求": "Advanced filter request",
    "分组配置请求": "Group configuration request",
    "多级分组请求": "Multi-level group request",
    "字段统计信息": "Field statistics",
    "字段统计信息响应": "Field statistics response",
}

def replace_chinese(text):
    """Replace Chinese text with English translations"""
    result = text
    for chinese, english in TRANSLATIONS.items():
        result = result.replace(chinese, english)
    return result

def process_file(filepath):
    """Process a single file to replace Chinese comments"""
    print(f"Processing: {filepath}")

    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()

        original_content = content
        content = replace_chinese(content)

        if content != original_content:
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(content)
            print(f"  ✓ Updated: {filepath}")
            return True
        else:
            print(f"  - No changes: {filepath}")
            return False
    except Exception as e:
        print(f"  ✗ Error processing {filepath}: {e}")
        return False

def main():
    """Main function to process all backend Python files"""
    backend_dir = '/data/wangjiahao/jsonlParse/backend/app'

    python_files = []
    for root, dirs, files in os.walk(backend_dir):
        for file in files:
            if file.endswith('.py'):
                python_files.append(os.path.join(root, file))

    print(f"Found {len(python_files)} Python files to process\n")

    updated_count = 0
    for filepath in sorted(python_files):
        if process_file(filepath):
            updated_count += 1

    print(f"\n=== Summary ===")
    print(f"Total files: {len(python_files)}")
    print(f"Updated files: {updated_count}")
    print(f"No changes: {len(python_files) - updated_count}")

if __name__ == '__main__':
    main()
